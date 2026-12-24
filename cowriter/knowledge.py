# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline, root-scoped manuscript snapshots and evidence retrieval."""

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
import uuid
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path

import manuscript_review
from parser.bib import parse_bibtex
from parser.extractor import CITE_COMMANDS, REF_COMMANDS
from parser.resolver import INCLUDE_COMMANDS, BIB_COMMANDS, resolve_include_path
from parser.tokenizer import extract_macro_call, is_escaped, split_comment


SCHEMA = 3
COMMANDS = set(INCLUDE_COMMANDS + BIB_COMMANDS) | CITE_COMMANDS | REF_COMMANDS | {'label', 'bibitem', 'nocite'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def project_id(project):
    return digest(str(project.resolve()).encode())


def checked_path(project, name, extensions=('.tex', '.bib')):
    if not isinstance(name, str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError('Choose a relative document inside this project.')
    path = (project / name).resolve()
    if not path.is_relative_to(project) or path.suffix.lower() not in extensions or not path.is_file():
        raise ValueError('Saved document unavailable in this project.')
    return path


def commands(text):
    clean = '\n'.join(split_comment(line)[0].ljust(len(line)) for line in text.split('\n'))
    for match in re.finditer(r'\\([a-zA-Z]+)\b', clean):
        command = match[1]
        if command in COMMANDS and not is_escaped(clean, match.start()):
            call = extract_macro_call(clean, command, match.start())
            yield command, match.start(), call


def resolve(project, parent, command, target):
    if not target or '\\' in target or Path(target).is_absolute() or '\x00' in target:
        return None
    if command in INCLUDE_COMMANDS:
        path = resolve_include_path(target, parent, project)
        return path if path and path.suffix.lower() == '.tex' else None
    name = target if target.endswith('.bib') else target + '.bib'
    for directory in (parent.parent, project):
        path = (directory / name).resolve()
        if path.is_relative_to(project) and path.suffix == '.bib' and path.is_file():
            return path


def build(project, root, progress=lambda stage, count: None):
    project = project.resolve()
    main = checked_path(project, root, ('.tex',))
    files, inputs, warnings, includes, indexed = [], {}, [], [], []
    labels, refs, entries, uses, excluded = (defaultdict(list) for _ in range(5))
    remaining = 16 * 1024 * 1024

    def visit(path, ancestors):
        nonlocal remaining
        name = path.relative_to(project).as_posix()
        progress('Reading saved files', len(inputs))
        if name in ancestors:
            warnings.append(f'Circular input: {name}')
            return
        if name in inputs:
            return
        if len(ancestors) >= 64 or len(inputs) >= 512:
            warnings.append(f'Skipped at document limit: {name}')
            return
        try:
            with path.open('rb') as stream:
                data = stream.read(min(remaining, 4 * 1024 * 1024) + 1)
            if len(data) > min(remaining, 4 * 1024 * 1024):
                raise ValueError('Document exceeds the local index size limit.')
            text = data.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
        except (OSError, ValueError):
            if path == main:
                raise ValueError('Cannot read the saved root as UTF-8 within the size limit.') from None
            warnings.append(f'Unreadable or oversized input: {name}')
            return
        remaining -= len(data)
        inputs[name] = digest(data)
        starts = [0, *(match.end() for match in re.finditer('\n', text))]

        def span(start, end):
            return dict(file=name, line=bisect_right(starts, start), start=start, end=end)

        if path.suffix == '.bib':
            occurrences = []
            parse_bibtex(text, occurrences=occurrences)
            for key, start, end in occurrences:
                entries[key].append({**span(start, end), 'text': text[start:end]})
            return
        files.append(name)
        passages = manuscript_review.index_file(name, name.split('/')[0], text)
        indexed.extend(passages)
        for passage in passages:
            start = text.index(passage['text'], starts[passage['start_line'] - 1])
            passage.update(span(start, start + len(passage['text'])))
        for command, offset, call in commands(text):
            line = bisect_right(starts, offset)
            if not call or not call['req_arg'].strip():
                warnings.append(f'Unsupported {command}: {name}:{line}')
                continue
            site = span(offset, call['end'])
            for key in map(str.strip, call['req_arg'].split(',')):
                if not key:
                    continue
                if command in INCLUDE_COMMANDS + BIB_COMMANDS:
                    child = resolve(project, path, command, key)
                    target = child.relative_to(project).as_posix() if child else None
                    includes.append({**site, 'command': command, 'argument': key, 'target': target})
                    if child:
                        visit(child, ancestors + (name,))
                    else:
                        warnings.append(f'Unresolved {command}: {name}:{line}')
                elif command in CITE_COMMANDS:
                    uses[key].append(site)
                elif command == 'bibitem':
                    entries[key].append({**site, 'text': text[offset:].split('\n', 1)[0]})
                elif command == 'nocite':
                    excluded[key].append(site)
                elif command == 'label':
                    labels[key].append(site)
                elif command in REF_COMMANDS:
                    refs[key].append(site)

    visit(main, ())
    progress('Linking passages', len(inputs))
    audit = []
    has_bibliography = bool(entries) or any(file.endswith('.bib') for file in inputs)
    for key in sorted((uses.keys() | entries.keys() | excluded.keys()) - {'*'}):
        if len(entries[key]) > 1:
            status = 'ambiguous'
        elif not entries[key]:
            status = 'unchecked' if warnings or not has_bibliography else 'missing'
        elif uses[key]:
            status = 'matched'
        elif excluded[key] or '*' in excluded:
            status = 'nocite'
        else:
            status = 'unchecked' if warnings else 'uncited'
        audit.append(dict(key=key, status=status, uses=uses[key], entries=entries[key],
                          nocite=excluded[key] + (excluded.get('*', []) if entries[key] else [])))
    if any(row['status'] == 'unchecked' for row in audit) and not warnings:
        warnings.append('No readable bibliography declared for citation lookup.')
    for key in sorted(labels.keys() | refs.keys()):
        if len(labels[key]) != 1:
            warnings.append(('Duplicate label: ' if labels[key] else 'Unresolved reference: ') + key)
    nodes = [{field: item[field] for field in ('id', 'file', 'line', 'start', 'end', 'end_line', 'kind',
              'text', 'section', 'section_path', 'summary', 'scope_headings')} for item in indexed]
    review = manuscript_review.build(indexed)
    notation = {}
    for fact in review['facts']:
        if fact['kind'] not in ('equation', 'variable'):
            continue
        ident = fact['source']['node']
        entry = notation.setdefault(ident, dict(symbols=[], commands=[], definitions=[], bindings={}, formula=False))
        if fact['kind'] == 'variable':
            entry['definitions'].append(fact['symbol'])
        else:
            for symbol in fact['symbols']:
                target = fact['bindings'].get(symbol, '')
                if entry['bindings'].setdefault(symbol, target) != target:
                    entry['bindings'][symbol] = None
            entry['symbols'].extend(fact['symbols'])
            entry['commands'].extend(fact['opaque_commands'])
            if re.search(r'[=<>]|\\(?:leq?|geq?|approx|sim|propto|equiv|begin|frac)\b', fact['latex']):
                entry['formula'] = True
    for entry in notation.values():
        for key in ('symbols', 'commands'):
            entry[key] = sorted(set(entry[key]))
    edges = []
    for link in review['links']:
        source, target = link['from']['node'], link['to']['node']
        if link['kind'] == 'defines' and notation[source]['bindings'].get(link['topic']) != target:
            continue
        if source != target and ('label' not in link or len(labels[link['label']]) == 1):
            edges.append(dict(source=source, target=target, relation=link['kind'], basis=link['confidence'],
                              label=link.get('label', '')))
    manifest = dict(schema=SCHEMA, project=project_id(project), root=main.relative_to(project).as_posix(),
                    inputs=inputs, files=files, includes=includes, warnings=warnings)
    revision = digest(json.dumps(manifest, sort_keys=True).encode())
    return dict(**manifest, revision=revision, audit=audit, labels=dict(labels), refs=dict(refs),
                nodes=nodes, edges=edges, notation=notation)


def ranked(nodes, text):
    terms = list(dict.fromkeys(re.findall(r'[^\W_]{3,}', text.lower())))[:24]
    if not terms:
        return []
    database = sqlite3.connect(':memory:')
    try:
        database.execute('CREATE VIRTUAL TABLE passages USING fts5(body)')
        database.executemany('INSERT INTO passages VALUES (?)', ((node['text'],) for node in nodes))
        expression = ' OR '.join(f'"{term}"' for term in terms)
        rows = database.execute('SELECT rowid FROM passages WHERE passages MATCH ? ORDER BY rank, rowid LIMIT 80',
                                (expression,))
        return [nodes[number - 1] for number, in rows]
    except sqlite3.OperationalError:
        scores = [(len(set(terms).intersection(re.findall(r'\w+', node['text'].lower()))), pos)
                  for pos, node in enumerate(nodes)]
        return [nodes[pos] for score, pos in sorted(scores, key=lambda pair: -pair[0])[:80] if score]
    finally:
        database.close()


def _conflicts(left, right):
    first, second = left.get('bindings', {}), right.get('bindings', {})
    return any(first[key] is None or first[key] != second[key] for key in first.keys() & second.keys())


def _formula_candidates(graph, by_id, selected, found, add):
    notation = graph.get('notation', {})
    anchor = notation.get(selected['id'], {})
    includes = {(site['file'], site['target']) for site in graph['includes'] if site['target']}
    scope = selected['section_path']
    seeds = [item for item in found.values() if item['id'] in notation and
             (item['id'] == selected['id'] or item['basis'] == 'explicit' or
              (item['section_path'] == scope and notation[item['id']]['formula']))
             and item['kind'] not in ('figure', 'table') and not _conflicts(anchor, notation[item['id']])][:4]

    def words(text):
        prose = manuscript_review.MATH.sub(' ', text)
        return set(re.findall(r'\b[a-z]{4,}\b', re.sub(r'\\[a-zA-Z]+(?:\{[^{}]*\})?', ' ', prose).lower())) - manuscript_review.STOP

    terms = words(selected['text'])
    ranked_formulas = []
    for ident, entry in notation.items():
        node = by_id[ident]
        if not entry['formula'] or node['kind'] in ('figure', 'table') or ident == selected['id'] or _conflicts(anchor, entry):
            continue
        score, parent, reason = 0, selected['id'], ''
        for seed in seeds:
            if seed['id'] == ident:
                continue
            origin = notation[seed['id']]
            if _conflicts(origin, entry):
                continue
            common = sorted(origin['bindings'].keys() & entry['bindings'].keys())
            inherited = [symbol for symbol in common if origin['bindings'][symbol]]
            macro = sorted(set(origin['commands']).intersection(entry['commands']))
            linked = (seed['file'], node['file']) in includes or (node['file'], seed['file']) in includes
            if inherited and (seed['section_path'] == node['section_path'][:len(seed['section_path'])] or
                              node['section_path'] == seed['section_path'][:len(node['section_path'])]):
                strength = 6 + len(inherited)
                explanation = 'Shared definition in formula: ' + ', '.join(inherited[:4])
            elif common and seed['section_path'] == node['section_path']:
                strength = 4 + len(common)
                explanation = 'Same-scope formula: ' + ', '.join(common[:4])
            elif linked and macro and len(common) >= 2:
                strength = 4
                explanation = 'Related formula across include: ' + macro[0] + ' and ' + ', '.join(common[:4])
            else:
                continue
            if strength > score:
                score, parent, reason = strength, seed['id'], explanation
        if not score and node['section_path'] == scope:
            overlap = sorted(terms & words(node['text']))
            if len(overlap) >= 2:
                score, reason = 2, 'Same-section formula: ' + ', '.join(overlap[:4])
        if score and ident not in found:
            ranked_formulas.append((score, ident, parent, reason))
    connected = {seed['id'] for seed in seeds}
    for _, ident, parent, reason in sorted(ranked_formulas, key=lambda item: -item[0])[:5]:
        add(by_id[ident], reason, 'candidate', parent)
        connected.add(ident)
    for item in list(found.values()):
        if item['id'] not in connected:
            continue
        for symbol, target in notation[item['id']]['bindings'].items():
            if target and target != item['id']:
                add(by_id[target], 'Scoped definition: ' + symbol, 'inferred', item['id'])


def _citation_node(row):
    label = row['key']
    entries = []
    for entry in row['entries']:
        fields = parse_bibtex(entry['text']).get(row['key'], {})
        entries.append(dict(entry, title=fields.get('title', ''), author=fields.get('author', ''),
                            venue=fields.get('journal') or fields.get('booktitle', ''), year=fields.get('year', '')))
    if len(entries) == 1:
        fields = entries[0]
        author = fields.get('author', '').split(' and ')[0].strip()
        year = fields.get('year', '').strip()
        if author and re.fullmatch(r'\d{4}', year):
            family = author.split(',')[0] if ',' in author else author.split()[-1]
            if family and not re.search(r'[{}\\]', family):
                label = f'{family}, {year}'
    return dict(row, id='cite:' + row['key'], kind='citation', label=label, entries=entries)


def _expanded_network(graph, file, anchor, offset):
    if file not in graph['files']:
        raise ValueError('Unknown indexed file.')
    groups = {}
    owners = {}
    for node in graph['nodes']:
        if node['file'] != file:
            continue
        if not groups or node['kind'] == 'heading':
            cluster = 'section:' + node['id']
            groups[cluster] = []
        groups[cluster].append(node)
        owners[node['id']] = cluster
    hub = dict(id='file:' + file, file=file, kind='file', title='', count=len(owners))
    if anchor and anchor not in groups:
        raise ValueError('Unknown indexed section.')
    clusters = []
    for ident, members in groups.items():
        first = members[0]
        clusters.append(dict(id=ident, file=file, kind='cluster', title=first['section'] or 'Opening',
                             line=first['line'], end_line=members[-1]['end_line'], count=len(members)))
    if anchor:
        hub = next(item for item in clusters if item['id'] == anchor)
        children = groups[anchor]
    else:
        children = clusters
    shown = children[offset:offset + 39]
    ids = {item['id'] for item in shown}
    edges = [dict(source=hub['id'], target=item['id'], relation='contains', basis='explicit') for item in shown]
    seen = set()
    for edge in graph['edges']:
        source, target = edge['source'], edge['target']
        if not anchor:
            source, target = owners.get(source), owners.get(target)
        if source == target or source not in ids or target not in ids:
            continue
        key = (source, target, edge['relation'], edge['basis'])
        if key not in seen:
            seen.add(key)
            edges.append(dict(source=source, target=target, relation=edge['relation'], basis=edge['basis']))
    return dict(items=[hub, *shown], edges=edges, total=len(children), offset=offset, limit=39,
                revision=graph['revision'])


def _network(graph, offset):
    files = {name: dict(id='file:' + name, file=name, kind='file', count=0, title='') for name in graph['files']}
    linked = {edge[key] for edge in graph['edges'] for key in ('source', 'target')}
    for node in graph['nodes']:
        hub = files[node['file']]
        hub['count'] += 1
        if not hub['title'] and node['kind'] == 'heading':
            hub['title'] = node['section'][:80]
    hubs = list(files.values())[offset:offset+24]
    visible = {hub['file'] for hub in hubs}
    items = list(hubs)
    edges = []
    for site in graph['includes']:
        if site['file'] in visible and site['target'] in visible:
            edges.append(dict(source=files[site['file']]['id'], target=files[site['target']]['id'],
                              relation='includes', basis='explicit'))
    for row in graph['audit']:
        if len(items) >= min(40, len(hubs) + 8):
            break
        cited = sorted({site['file'] for site in row['uses']} & visible)
        if cited:
            citation = _citation_node(row)
            items.append(citation)
            edges.extend(dict(source=files[name]['id'], target=citation['id'], relation='cites', basis='explicit') for name in cited)
    passages = [node for node in graph['nodes'] if node['file'] in visible and node['kind'] != 'heading']
    passages.sort(key=lambda node: node['id'] not in linked)
    shown = passages[:40-len(items)]
    items.extend(shown)
    ids = {item['id'] for item in items}
    edges.extend(dict(source=files[node['file']]['id'], target=node['id'], relation='contains', basis='explicit')
                 for node in shown)
    edges.extend(edge for edge in graph['edges'] if edge['source'] in ids and edge['target'] in ids)
    return dict(items=items, edges=edges, total=len(files), offset=offset, limit=24, revision=graph['revision'])


def query(graph, intent, *, anchor='', terms='', offset=0, file='', line=0, formulas=True):
    if not isinstance(terms, str) or len(terms) > 512 or not isinstance(offset, int) or offset < 0:
        raise ValueError('Invalid search or page.')
    if intent == 'network':
        if file:
            return _expanded_network(graph, file, anchor, offset)
        return _network(graph, offset)
    nodes = graph['nodes']
    by_id = {node['id']: node for node in nodes}
    edges = graph['edges']
    results = []
    if intent == 'citation_network':
        rows = [row for row in graph['audit'] if terms.casefold() in row['key'].casefold()]
        items = [_citation_node(row) for row in rows[offset:offset+24]]
        sites = Counter(site['file'] for row in items for site in row['uses'])
        hubs = [dict(id='file:' + name, file=name, kind='file', title='') for name, count in sites.most_common(40-len(items))]
        edges = [dict(source=hub['id'], target=row['id'], relation='cites', basis='explicit')
                 for row in items for hub in hubs if any(site['file'] == hub['file'] for site in row['uses'])]
        return dict(items=items+hubs, edges=edges, total=len(rows), offset=offset, limit=24, revision=graph['revision'],
                    omitted_files=len(sites)-len(hubs))
    if intent == 'citation_audit':
        results = [row for row in graph['audit'] if terms.lower() in row['key'].lower()]
    elif intent == 'overview':
        results = [node for node in nodes if not file or node['file'] == file]
        if terms:
            results = [node for node in results if terms.casefold() in node['text'].casefold()]
    elif intent in ('check_claim', 'passage'):
        selected = by_id.get(anchor) if isinstance(anchor, str) else None
        if not anchor and file and isinstance(line, int):
            selected = next((node for node in nodes if node['file'] == file and node['line'] <= line <= node['end_line']), None)
        if not selected:
            raise ValueError('Select an indexed passage to trace.')
        if intent == 'passage':
            return dict(items=[selected], total=1, offset=0, revision=graph['revision'])
        found = {}

        def add(node, reason, basis, parent='', grouped=False):
            if node['id'] not in found and len(found) < 40:
                found[node['id']] = dict(node, reason=reason, basis=basis, parent=parent, grouped=grouped)

        add(selected, 'Selected passage', 'selection')
        frontier = {selected['id']}
        for depth in range(2):
            previous = set(found)
            for edge in edges:
                if edge['source'] not in frontier or len(found) >= 12 + depth * 6:
                    continue
                reason = {'explains choice': 'Possible rationale', 'defines': 'Scoped definition'}.get(
                    edge['relation'], 'Reference: ' + edge['label'] if edge['label'] else edge['relation'])
                add(by_id[edge['target']], reason, edge['basis'], edge['source'])
            frontier = set(found) - previous
        for node in nodes:
            if node['file'] != selected['file'] or node['section_path'] != selected['section_path']:
                continue
            if abs(node['line'] - selected['line']) <= 12 and re.search(
                    r'\b(?:however|cannot|limitation|accuracy|unless|insufficient|without|does not)\b', node['text'], re.I):
                add(node, 'Nearby qualification to check', 'candidate', selected['id'])
        matches = ranked(nodes, terms or selected['text'])
        for node in matches:
            if node['kind'] == 'table' and node['section_path'] == selected['section_path']:
                add(node, 'Same section and shared terms', 'candidate', selected['id'])
                break
        for node in matches[:7]:
            if node['kind'] not in ('heading', 'figure'):
                add(node, 'Shared terms', 'candidate', selected['id'])
        for edge in edges:
            source, target = by_id[edge['source']], by_id[edge['target']]
            if edge['relation'] != 'references':
                continue
            if source['kind'] == 'figure' and target['kind'] == 'table' and target['id'] in found:
                add(source, 'References table; check for reused data', 'explicit', target['id'], True)
                if source['id'] in found:
                    found[source['id']]['grouped'] = True
            elif source in matches[:7] and target['kind'] in ('equation', 'table'):
                add(target, 'Reference: ' + edge['label'], 'explicit', source['id'])
        if formulas and graph['schema'] == SCHEMA:
            _formula_candidates(graph, by_id, selected, found, add)
        notation = graph.get('notation', {})
        for item in found.values():
            if item['id'] != selected['id'] and _conflicts(notation.get(selected['id'], {}), notation.get(item['id'], {})):
                item['incompatible'] = True
        results = list(found.values())
    else:
        raise ValueError('Unknown knowledge query.')
    page = results[offset:offset + 40]
    result = dict(items=page, total=len(results), offset=offset, revision=graph['revision'])
    if intent == 'check_claim':
        visible = {item['id']: item for item in page}
        links = [dict(edge) for edge in edges if edge['source'] in visible and edge['target'] in visible]
        pairs = {(edge['source'], edge['target']) for edge in links}
        for item in page:
            parent, child = item['parent'], item['id']
            if parent not in visible or (parent, child) in pairs or (item['grouped'] and (child, parent) in pairs):
                continue
            links.append(dict(source=parent, target=child, relation=item['reason'], basis=item['basis']))
        for link in links:
            if any(visible[link[end]].get('incompatible') for end in ('source', 'target')):
                link['incompatible'] = True
        result['edges'] = links
    return result


def evidence_roles(node):
    text = node['text']
    roles = set()
    if node['kind'] == 'equation' or re.search(r'\\begin\{(?:equation|align|gather)|\$[^$]*=|\\\[[\s\S]*?=', text):
        roles.add('calculation')
    if node['kind'] == 'table' or re.search(r'\b(?:measured|observed|recorded|detected|reported)\b[^.]{0,100}\d', text, re.I):
        roles.add('measurement')
    if re.search(r'\b(?:assum\w*|provided that|conditional on|requires?|only if|only when|suppose|we set|held constant)\b', text, re.I):
        roles.add('assumption')
    if re.search(r'\b(?:however|cannot|failed|fails?|contrary|except|unless|limitation\w*|insufficient|without|'
                 r'(?:did|does|do|was|were|is|are|could) not|no (?:evidence|estimate|effect|difference|reference))\b', text, re.I):
        roles.add('counterevidence')
    return roles


def packet_size(packet):
    return len(json.dumps(packet, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def _evidence_record(node, shorten):
    record = {key: node[key] for key in ('id', 'file', 'line', 'end_line', 'text')}
    text = node['text']
    if not shorten or node['kind'] not in ('paragraph', 'equation') or 'start' not in node or '%' in text:
        return record
    math = list(manuscript_review.MATH.finditer(text))
    if not math or manuscript_review.MACRO_DEFINITION.search(text):
        return record
    masked = manuscript_review.MATH.sub(lambda match: 'M' + ' ' * (len(match[0]) - 1), text)
    boundaries = [0, *(match.end() for match in re.finditer(r'(?<=[.!?])\s+(?=[A-Z\\])', masked)), len(text)]
    spans = []
    for start, end in zip(boundaries, boundaries[1:]):
        sentence = text[start:end].rstrip()
        if (start <= math[-1].start() and end > math[0].start() or r'\label' in sentence or
                evidence_roles({'kind': 'paragraph', 'text': sentence}) or
                re.search(r'\b(?:if|when|where|provided|valid|subject to|only|but|except|limited)\b', sentence, re.I)):
            spans.append((start, start + len(sentence)))
    start, end = spans[0][0], spans[-1][1]
    excerpt = dict(record, text=text[start:end], start=node['start'] + start, end=node['start'] + end,
                   line=node['line'] + text.count('\n', 0, start), end_line=node['line'] + text.count('\n', 0, end))
    return excerpt if packet_size(excerpt) < packet_size(record) else record


def select_evidence(candidates, limit, *, prioritize=True):
    if not candidates or not isinstance(limit, int) or limit < 1:
        raise ValueError('Choose an anchor and a positive byte budget.')
    remaining = {}
    for node in candidates:
        remaining.setdefault(node['id'], node)
    order = list(remaining)
    roles = {ident: evidence_roles(node) for ident, node in remaining.items()} if prioritize else {}
    covered, included, texts = set(), set(), set()
    packet, excluded, redundant, incompatible = [], [], [], []
    used = packet_size([])

    def priority(ident):
        node = remaining[ident]
        if node.get('basis') == 'explicit' and node.get('parent') == candidates[0]['id'] and not node.get('grouped'):
            return (2,)
        new = roles[ident] - covered
        return (not node.get('grouped'), 'counterevidence' in new,
                bool(new) or node.get('reason') == 'Nearby qualification to check',
                node.get('basis') == 'explicit', len(new), bool(roles[ident]), node.get('basis') == 'inferred')

    while order:
        ident = max(order, key=priority) if prioritize and packet else order[0]
        order.remove(ident)
        node = remaining[ident]
        if prioritize and packet and node.get('incompatible') and node.get('basis') != 'explicit':
            incompatible.append(ident)
            continue
        scoped_text = (node['file'], tuple(node.get('section_path', ())), node['text'])
        if prioritize and (scoped_text in texts or
                           (node.get('grouped') and node.get('parent') in included and
                            'counterevidence' not in roles[ident])):
            redundant.append(ident)
            continue
        record = _evidence_record(node, prioritize and bool(packet))
        cost = packet_size(record) + bool(packet)
        if used + cost > limit:
            if not packet:
                raise ValueError('Budget cannot accommodate the anchor')
            excluded.append(ident)
            continue
        packet.append(record)
        used += cost
        included.add(ident)
        if prioritize:
            texts.add(scoped_text)
            covered.update(roles[ident])
    return dict(packet=packet, used=used, excluded=excluded, redundant=redundant, incompatible=incompatible,
                roles={ident: sorted(values) for ident, values in roles.items()})


class Cancelled(Exception):
    pass


def current(project, graph):
    if graph['schema'] != SCHEMA or graph['project'] != project_id(project):
        return False
    try:
        for name, fingerprint in graph['inputs'].items():
            path = checked_path(project, name)
            if path.stat().st_size > 4 * 1024 * 1024 or digest(path.read_bytes()) != fingerprint:
                return False
        for site in graph['includes']:
            child = resolve(project, project / site['file'], site['command'], site['argument'])
            if (child.relative_to(project).as_posix() if child else None) != site['target']:
                return False
    except (ValueError, OSError, RuntimeError):
        return False
    return True


def summary(graph):
    definitions = defaultdict(set)
    for node in graph['nodes']:
        if r'\newcommand' not in node['text']:
            continue
        for match in re.finditer(r'(?m)^\s*\\newcommand\s*\{(\\[A-Za-z]+)\}(?:\[[1-9]\])?\s*\{((?:[^{}\n]|\{[^{}\n]*\})+)\}\s*$', node['text']):
            if len(match[2]) <= 256:
                definitions[match[1]].add(match[2])
    macros = {key: next(iter(values)) for key, values in definitions.items() if len(values) == 1}
    return {key: graph[key] for key in ('project', 'root', 'revision', 'files', 'warnings', 'built')} | {
        'macros': dict(list(macros.items())[:128]),
        'passages': len(graph['nodes']), 'links': len(graph['edges']),
        'includes': [dict(file=site['file'], target=site['target']) for site in graph['includes']],
        'citations': dict(Counter(row['status'] for row in graph['audit'])),
        'uses': sum(len(row['uses']) for row in graph['audit']),
        'bibliographies': [name for name in graph['inputs'] if name.endswith('.bib')]}


class Store:
    def __init__(self, project, root, profile=None):
        self.project = project.resolve()
        path = checked_path(self.project, root, ('.tex',))
        self.root = path.relative_to(self.project).as_posix()
        base = Path(profile or os.environ.get('COWRITER_HOME') or Path.home() / '.cowriter').expanduser()
        directory = base / 'knowledge' / project_id(self.project)
        self.path = directory / (digest(self.root.encode()) + '.json')

    @contextmanager
    def writer(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.path.with_suffix('.lock').open('a+b') as lock:
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise ValueError('An index operation is already in progress.') from None
            for leftover in self.path.parent.glob(self.path.stem + '*.tmp'):
                leftover.unlink(missing_ok=True)
            yield

    def read(self):
        try:
            graph = json.loads(self.path.read_bytes())
        except FileNotFoundError:
            return None
        except ValueError:
            raise ValueError('Unreadable index. Rebuild from saved files.') from None
        fields = {'inputs': dict, 'files': list, 'warnings': list, 'nodes': list, 'edges': list,
                  'audit': list, 'includes': list, 'revision': str, 'built': int}
        if isinstance(graph, dict) and graph.get('schema') == SCHEMA:
            fields['notation'] = dict
        if not isinstance(graph, dict) or graph.get('schema') not in (1, 2, SCHEMA) or any(
                not isinstance(graph.get(key), kind) for key, kind in fields.items()):
            raise ValueError('Incompatible index. Rebuild from saved files.')
        if graph.get('project') != project_id(self.project) or graph.get('root') != self.root:
            raise ValueError('Index does not belong to this document.')
        return graph

    def publish(self, progress=lambda stage, count: None, refresh=False):
        with self.writer():
            progress('Checking saved files', 0)
            previous = self.read() if refresh else None
            if previous and not previous['warnings'] and current(self.project, previous):
                progress('Publishing', len(previous['inputs']))
                return previous
            graph = build(self.project, self.root, progress)
            progress('Checking sources', len(graph['inputs']))
            graph['built'] = int(time.time())
            with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix=self.path.stem, suffix='.tmp',
                                             mode='w', encoding='utf-8', delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    json.dump(graph, stream, ensure_ascii=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                except BaseException:
                    stream.close()
                    temporary.unlink(missing_ok=True)
                    raise
            try:
                if not current(self.project, graph):
                    raise ValueError('Saved files changed during indexing. Refresh to try again.')
                progress('Publishing', len(graph['inputs']))
                os.replace(temporary, self.path)
            finally:
                temporary.unlink(missing_ok=True)
            return graph

    def remove(self, revision):
        with self.writer():
            stored = self.read()
            if not stored or stored['revision'] != revision:
                raise ValueError('Index changed. Reload before removing it.')
            self.path.unlink()


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = {}

    def status(self, store, ident=None, cancel=False):
        with self.lock:
            job = self.active.get(store.path)
            if ident and (not job or job['id'] != ident):
                raise ValueError('Job no longer available. Reload the graph.')
            if cancel and job and job['state'] == 'running' and job['stage'] != 'Publishing':
                job['state'] = 'cancelling'
            return dict(job) if job else None

    def start(self, store, mode):
        if mode not in ('build', 'refresh', 'rebuild'):
            raise ValueError('Invalid index operation.')
        with self.lock:
            existing = self.active.get(store.path)
            if existing and existing['state'] in ('running', 'cancelling'):
                return dict(existing)
            if sum(job['state'] in ('running', 'cancelling') for job in self.active.values()) >= 2:
                raise ValueError('Two builds already running. Try again after one completes.')
            if len(self.active) >= 64:
                oldest = min((path for path, item in self.active.items() if item['state'] not in ('running', 'cancelling')),
                             key=lambda path: self.active[path]['started'])
                del self.active[oldest]
            job = dict(id=uuid.uuid4().hex, state='running', stage='Discovering inputs', count=0,
                       started=time.time())
            self.active[store.path] = job

        def progress(stage, count):
            with self.lock:
                if job['state'] == 'cancelling':
                    raise Cancelled()
                job.update(stage=stage, count=count)

        def work():
            try:
                graph = store.publish(progress, refresh=mode == 'refresh')
                result = dict(state='ready', revision=graph['revision'])
            except Cancelled:
                result = dict(state='cancelled')
            except ValueError as error:
                result = dict(state='failed', message=str(error))
            except Exception:
                result = dict(state='failed', message='Indexing failed. Check saved files and profile storage.')
            with self.lock:
                job.update(result)

        threading.Thread(target=work, daemon=True, name='knowledge-builder').start()
        return self.status(store)