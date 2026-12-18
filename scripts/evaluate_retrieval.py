"""Compare saved-source retrieval on bundled and synthetic manuscripts only."""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'cowriter'))

import knowledge
import manuscript_review
import thesis_review


BUDGETS = (1024, 2048, 4096)
BODY = 'ch2_Body/main.tex'
CONCLUSION = 'ch3_Conclusion/main.tex'
RESULTS = 'sections/results.tex'


def fixtures(folder):
    demo = shutil.copytree(ROOT / 'demo', folder / 'demo')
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


def at(nodes, location):
    file, line = location
    node, = [item for item in nodes if item['file'] == file and item['line'] <= line <= item['end_line']]
    return node


def size(packet):
    return len(json.dumps(packet, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def pack(candidates, limit):
    packet, excluded, seen = [], [], set()
    for node in candidates:
        if node['id'] in seen:
            continue
        seen.add(node['id'])
        record = {key: node[key] for key in ('id', 'file', 'line', 'end_line', 'text')}
        if size([*packet, record]) <= limit:
            packet.append(record)
        elif not packet:
            raise ValueError('Budget cannot accommodate the anchor')
        else:
            excluded.append(node['id'])
    return packet, excluded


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
    quote = quote.split('.\n')[0].rstrip('.') + '.'
    assert active['text'].count(quote) == 1
    pairs, request = thesis_review.trace_packets(active, quote, indexed, 12000)
    by_id = {node['id']: node for node in nodes}
    review = [anchor, *(by_id[other['id']] for _, _, other in pairs)]
    if request:
        payload = json.loads(request[-1]['content'])
        assert thesis_review.estimated_tokens(request) <= 12000
        assert set(payload['EVIDENCE']) == {node['id'] for node in review}
        assert payload['allowed_pairs'] == [[anchor['id'], node['id']] for node in review[1:]]
        assert [link['related_source_id'] for link in payload['retrieval_links']] == [node['id'] for node in review[1:]]
    hybrid = knowledge.query(graph, 'check_claim', anchor=anchor['id'])['items']
    paths = [anchor]
    reachable = {anchor['id']}
    for node in hybrid[1:]:
        if node['basis'] != 'candidate' and node['parent'] in reachable:
            paths.append(node)
            reachable.add(node['id'])
    return {'selection': [anchor], 'context': context, 'review': review,
            'keyword': [anchor, *knowledge.ranked(nodes, anchor['text'])], 'paths': paths, 'hybrid': hybrid}


def evaluate():
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        cases = list(fixtures(folder))
        with patch.dict(os.environ, COWRITER_HOME=str(folder / 'profile'), COWRITER_PROJECT=str(folder / 'demo')):
            import server as app
        for name, root, location, targets, figure in cases:
            graph = knowledge.build(root, 'main.tex')
            assert not graph['warnings'], name
            nodes = graph['nodes']
            anchor = at(nodes, location)
            gold = {role: at(nodes, span)['id'] for role, span in targets.items()}
            minimum = size(pack([anchor, *(at(nodes, span) for span in targets.values())], sys.maxsize)[0])
            display = at(nodes, figure)['id'] if figure else None
            distractor = at(nodes, ('main.tex', 7))['id'] if name == 'late' else None
            with patch.object(app, 'THESIS_ROOT', root), patch.object(app, 'STATE_FILE', folder / 'empty.json'), \
                    patch.object(app, 'get_grouping_mode', return_value='zoomed'), \
                    patch.object(app, 'call_local_llm', side_effect=AssertionError('Unexpected inference')):
                methods = rankings(app, root, graph, anchor)
            for method, candidates in methods.items():
                for limit in BUDGETS:
                    packet, excluded = pack(candidates, limit)
                    ids = [item['id'] for item in packet]
                    missing = [role for role, ident in gold.items() if ident not in ids]
                    rows.append(dict(case=name, method=method, limit=limit, used=size(packet), minimum=minimum, ids=ids,
                                     required=gold, missing=missing, excluded=excluded,
                                     not_retrieved=[role for role in missing if gold[role] not in excluded],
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
            yield dict(limit=limit, method=method, hits=total-misses, total=total,
                       complete=sum(not row['missing'] for row in group),
                       caveats=sum('caveat' not in row['missing'] for row in group),
                       not_retrieved=absent, over_budget=misses-absent,
                       distractors=sum(row['distractor'] for row in group),
                       reused=sum(row['reused'] for row in group), bytes=sum(row['used'] for row in group))


if __name__ == '__main__':
    results = evaluate()
    print(json.dumps({'summary': list(summary(results)), 'runs': results}, indent=2))