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


SCHEMA = 1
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
    edges = []
    for link in manuscript_review.build(indexed)['links']:
        source, target = link['from']['node'], link['to']['node']
        if source != target and ('label' not in link or len(labels[link['label']]) == 1):
            edges.append(dict(source=source, target=target, relation=link['kind'], basis=link['confidence'],
                              label=link.get('label', '')))
    manifest = dict(schema=SCHEMA, project=project_id(project), root=main.relative_to(project).as_posix(),
                    inputs=inputs, files=files, includes=includes, warnings=warnings)
    revision = digest(json.dumps(manifest, sort_keys=True).encode())
    return dict(**manifest, revision=revision, audit=audit, labels=dict(labels), refs=dict(refs),
                nodes=nodes, edges=edges)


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


def query(graph, intent, *, anchor='', terms='', offset=0, file='', line=0):
    if not isinstance(terms, str) or len(terms) > 512 or not isinstance(offset, int) or offset < 0:
        raise ValueError('Invalid search or page.')
    nodes = graph['nodes']
    by_id = {node['id']: node for node in nodes}
    edges = graph['edges']
    results = []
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
        results = list(found.values())
    else:
        raise ValueError('Unknown knowledge query.')
    page = results[offset:offset + 40]
    return dict(items=page, total=len(results), offset=offset, revision=graph['revision'])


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
    return {key: graph[key] for key in ('project', 'root', 'revision', 'files', 'warnings', 'built')} | {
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
        if not isinstance(graph, dict) or graph.get('schema') != SCHEMA or any(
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