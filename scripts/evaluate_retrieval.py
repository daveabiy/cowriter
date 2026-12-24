"""Compare saved-source retrieval on bundled and synthetic manuscripts only."""

import argparse
import json
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EVALUATION_DEMO = ROOT / "tests/fixtures/knowledge-demo"
sys.path.insert(0, str(ROOT / 'cowriter'))

import knowledge
import manuscript_review
import thesis_review


BUDGETS = (1024, 2048, 4096)
BODY = 'ch2_Body/main.tex'
CONCLUSION = 'ch3_Conclusion/main.tex'
RESULTS = 'sections/results.tex'


def fixtures(folder):
    demo = shutil.copytree(EVALUATION_DEMO, folder / 'demo')
    yield 'ridge', demo / 'examples/research', (RESULTS, 25), {
        'objective': ('sections/methods.tex', 8), 'rationale': ('appendix_rationale/main.tex', 4),
        'measurements': (RESULTS, 6), 'caveat': (RESULTS, 27)}, (RESULTS, 22)
    for name, line, other in [('peak', 4, 9), ('qualified', 9, 4)]:
        yield name, demo, (CONCLUSION, line), {
            'calculation': (BODY, 90), 'measurements': (BODY, 105), 'caveat': (CONCLUSION, other)}, (BODY, 122)
    synthetic = folder / 'late'
    synthetic.mkdir()
    paragraphs = [r'\section{Calibration}',
                  r'The violet calibration improves every reading in the trial \cite{shared}.',
                  r'\section{Separate study}',
                  r'The violet calibration improves every reading in the trial of unrelated dyes \cite{shared}.',
                  r'\section{Instrument checks}']
    paragraphs.extend(f'Instrument {number} received a routine inspection before storage.' for number in range(60))
    paragraphs.extend(['The violet calibration failed for cold readings; the trial excluded these measurements.',
                       r'\bibliography{refs}'])
    (synthetic / 'main.tex').write_text('\n\n'.join(paragraphs), encoding='utf-8')
    (synthetic / 'refs.bib').write_text('@book{shared, title={Calibration}}', encoding='utf-8')
    yield 'late', synthetic, ('main.tex', 3), {'caveat': ('main.tex', 131)}, None


def holdouts(folder):
    advanced = shutil.copytree(EVALUATION_DEMO / 'examples/advanced', folder / 'advanced')
    theory, comparison = 'sections/theory.tex', 'sections/comparison.tex'
    yield 'scaling', advanced, (theory, 3), {
        'premise_and_proof': (theory, 14), 'measurements': (comparison, 24),
        'boundary': (comparison, 14)}, (comparison, 39)
    root = folder / 'timing'
    root.mkdir()
    paragraphs = [r'\section{Transit times}',
                  r'The shorter transit time in Table~\ref{tab:time} suggests the new route is faster in all seasons.',
                  'The transit time display uses minutes and a separate column for each route.',
                  'The new route and original route were marked on the map in different colors.',
                  'The transit time comparison assumes that the departure times were identical.',
                  r'The transit time difference is $36-29=7$ minutes for the summer trips.',
                  r'''\begin{table}
\caption{Transit times in minutes}\label{tab:time}
\begin{tabular}{lr}Old & 36\\ New & 29\end{tabular}
\end{table}''',
                  r'''\begin{figure}
\caption{Transit times from Table~\ref{tab:time}.}
\end{figure}''',
                  'However, the new route was slower in winter; the transit time rose to 48 minutes.']
    (root / 'main.tex').write_text('\n\n'.join(paragraphs), encoding='utf-8')
    yield 'timing', root, ('main.tex', 3), {
        'assumption': ('main.tex', 9), 'calculation': ('main.tex', 11),
        'measurements': ('main.tex', 13), 'caveat': ('main.tex', 22)}, ('main.tex', 18)


def at(nodes, location):
    file, line = location
    node, = [item for item in nodes if item['file'] == file and item['line'] <= line <= item['end_line']]
    return node


size = knowledge.packet_size


def pack(candidates, limit):
    result = knowledge.select_evidence(candidates, limit, prioritize=False)
    return result['packet'], result['excluded']


def rankings(app, root, graph, anchor):
    nodes = graph['nodes']
    file = anchor['file']
    cards = app.parse_tex_into_blocks(file, {})
    card, = [item for item in cards if item['start_line'] <= anchor['line'] <= item['end_line']]
    matches = app.find_similar_blocks_across_thesis(file, card['index'], draft_override=anchor['text'],
                                                   run_llm_synthesis=False, allowed_files=set(graph['files']))
    context = [anchor]
    for hit in matches['matches']:
        context.extend(node for node in nodes if node['file'] == hit['file'] and
                       hit['start_line'] <= node['line'] <= node['end_line'] <= hit['end_line']
                       and node['text'] in hit['full_content'])
    indexed = [node for name in graph['files'] for node in manuscript_review.index_file(
        name, name.split('/')[0], (root / name).read_text(encoding='utf-8'))]
    active, = [node for node in indexed if node['id'] == anchor['id']]
    sentences = active['text'].split('. ')
    quote = next((sentence for sentence in sentences if 'from 7 to 4' in sentence), sentences[0])
    quote = quote.split('.\n')[0]
    if quote + '.' in active['text']:
        quote += '.'
    if active['text'].count(quote) != 1:
        quote = active['text']
    assert active['text'].count(quote) == 1
    partial = any(app._unindexed_includes(root / name, name, (root / name).read_text(encoding='utf-8'),
                                          root, graph['files']) for name in graph['files'])
    pairs, request = thesis_review.trace_packets(active, quote, indexed, 12000, partial=partial)
    by_id = {node['id']: node for node in nodes}
    review = [anchor, *(by_id[other['id']] for _, _, other in pairs)]
    if request:
        payload = json.loads(request[-1]['content'])
        assert thesis_review.estimated_tokens(request) <= 12000
        assert set(payload['EVIDENCE']) == {node['id'] for node in review}
        assert payload['allowed_pairs'] == [[anchor['id'], node['id']] for node in review[1:]]
        assert [link['related_source_id'] for link in payload['retrieval_links']] == [node['id'] for node in review[1:]]
    hybrid = knowledge.query(graph, 'check_claim', anchor=anchor['id'], formulas=False)['items']
    formulas = knowledge.query(graph, 'check_claim', anchor=anchor['id'])['items']
    paths = [anchor]
    reachable = {anchor['id']}
    for node in hybrid[1:]:
        if node['basis'] != 'candidate' and node['parent'] in reachable:
            paths.append(node)
            reachable.add(node['id'])
    return {'selection': [anchor], 'context': context, 'review': review,
            'keyword': [anchor, *knowledge.ranked(nodes, anchor['text'])], 'paths': paths, 'hybrid': hybrid,
            'prioritized': hybrid, 'formula': formulas}


def local_reference_audit(source):
    if source.suffix.lower() != '.tex' or not source.is_file() or source.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('Choose one saved TeX file up to 4 MiB.')
    with tempfile.TemporaryDirectory() as temp, patch.object(socket.socket, 'connect', side_effect=RuntimeError('Offline')):
        folder = Path(temp)
        root = folder / 'sample'
        root.mkdir()
        shutil.copyfile(source, root / 'main.tex')
        graph = knowledge.build(root, 'main.tex')
        nodes = graph['nodes']
        totals = {limit: dict(oversized=0, anchors=0, targets=0, methods={}) for limit in BUDGETS}
        with patch.dict(os.environ, COWRITER_HOME=str(folder / 'profile'), COWRITER_PROJECT=str(root)):
            import server as app
        with patch.object(app, 'THESIS_ROOT', root), patch.object(app, 'STATE_FILE', folder / 'empty.json'), \
                patch.object(app, 'get_grouping_mode', return_value='zoomed'), \
                patch.object(app, 'call_local_llm', side_effect=RuntimeError('Offline')):
            for anchor in nodes:
                if anchor['kind'] != 'paragraph':
                    continue
                gold = set()
                for label, refs in graph['refs'].items():
                    sites = graph['labels'].get(label, [])
                    if len(sites) == 1 and any(anchor['start'] <= ref['start'] < anchor['end'] for ref in refs):
                        gold.update(node['id'] for node in nodes if node['start'] <= sites[0]['start'] < node['end']
                                    and node['id'] != anchor['id'])
                methods = rankings(app, root, graph, anchor)
                minimum = size(pack([anchor], sys.maxsize)[0])
                for cap, row in totals.items():
                    if minimum > cap:
                        row['oversized'] += 1
                        continue
                    row['anchors'] += 1
                    row['targets'] += len(gold)
                    for name, candidates in methods.items():
                        result = knowledge.select_evidence(candidates, cap, prioritize=name in ('prioritized', 'formula'))
                        ids = {node['id'] for node in result['packet']}
                        assert size(result['packet']) == result['used'] <= cap and anchor['id'] in ids
                        metrics = row['methods'].setdefault(name, dict(hits=0, bytes=0, redundant=0))
                        metrics['hits'] += len(ids & gold)
                        metrics['bytes'] += result['used']
                        metrics['redundant'] += len(result['redundant'])
        return dict(warnings=len(graph['warnings']), budgets=totals)


def evaluate(*, held_out=False):
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        cases = list(holdouts(folder) if held_out else fixtures(folder))
        with patch.dict(os.environ, COWRITER_HOME=str(folder / 'profile'), COWRITER_PROJECT=str(cases[0][1])):
            import server as app
        for name, root, location, targets, figure in cases:
            graph = knowledge.build(root, 'main.tex')
            if not held_out:
                assert not graph['warnings'], name
            nodes = graph['nodes']
            anchor = at(nodes, location)
            gold = {role: at(nodes, span)['id'] for role, span in targets.items()}
            assert len(set(gold.values())) == len(gold) and (not held_out or anchor['id'] not in gold.values())
            minimum = size(pack([anchor, *(at(nodes, span) for span in targets.values())], sys.maxsize)[0])
            display = at(nodes, figure)['id'] if figure else None
            distractor = at(nodes, ('main.tex', 7))['id'] if name == 'late' else None
            with patch.object(app, 'THESIS_ROOT', root), patch.object(app, 'STATE_FILE', folder / 'empty.json'), \
                    patch.object(app, 'get_grouping_mode', return_value='zoomed'), \
                    patch.object(app, 'call_local_llm', side_effect=AssertionError('Unexpected inference')):
                methods = rankings(app, root, graph, anchor)
            for method, candidates in methods.items():
                for limit in BUDGETS:
                    result = knowledge.select_evidence(candidates, limit, prioritize=method in ('prioritized', 'formula'))
                    packet, excluded = result['packet'], result['excluded']
                    ids = [item['id'] for item in packet]
                    missing = [role for role, ident in gold.items() if ident not in ids]
                    rows.append(dict(case=name, method=method, limit=limit, used=size(packet), minimum=minimum, ids=ids,
                                     required=gold, missing=missing, excluded=excluded,
                                     redundant=result['redundant'], incompatible=result['incompatible'], warnings=len(graph['warnings']),
                                     not_retrieved=[role for role in missing if gold[role] not in {node['id'] for node in candidates}],
                                     locations=[f"{item['file']}:{item['line']}" for item in packet],
                                     distractor=distractor in ids,
                                     reused=display in ids and gold.get('measurements') in ids))
    return rows


def summary(rows):
    for limit in BUDGETS:
        for method in dict.fromkeys(row['method'] for row in rows):
            group = [row for row in rows if row['method'] == method and row['limit'] == limit]
            total = sum(len(row['required']) for row in group)
            misses = sum(len(row['missing']) for row in group)
            absent = sum(len(row['not_retrieved']) for row in group)
            suppressed = sum(ident in row['redundant'] for row in group for ident in row['required'].values())
            conflicts = sum(ident in row['incompatible'] for row in group for ident in row['required'].values())
            yield dict(limit=limit, method=method, hits=total-misses, total=total,
                       complete=sum(not row['missing'] for row in group),
                       caveats=sum('caveat' in row['required'] and 'caveat' not in row['missing'] for row in group),
                       not_retrieved=absent, suppressed=suppressed, conflicts=conflicts, over_budget=misses-absent-suppressed-conflicts,
                       distractors=sum(row['distractor'] for row in group),
                       reused=sum(row['reused'] for row in group), bytes=sum(row['used'] for row in group))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--holdout', action='store_true', help='Run the separate scaling and transit-time cases')
    mode.add_argument('--local-file', type=Path, help='Audit one isolated TeX file; aggregate reference counts only')
    args = parser.parse_args()
    if args.local_file:
        try:
            print(json.dumps(local_reference_audit(args.local_file), indent=2))
        except Exception:
            parser.exit(1, 'Could not evaluate the isolated TeX file. No excerpts exported.\n')
    else:
        results = evaluate(held_out=args.holdout)
        print(json.dumps({'summary': list(summary(results)), 'runs': results}, indent=2))