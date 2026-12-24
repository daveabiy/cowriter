import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import knowledge
import server as app
from scripts import evaluate_math, evaluate_retrieval


DEMO = Path(__file__).resolve().parents[1] / 'demo'


@pytest.fixture
def research(tmp_path):
    return shutil.copytree(DEMO / 'examples/research', tmp_path / 'research')


def test_inventory(research):
    graph = knowledge.build(research, 'main.tex')
    assert graph['files'] == ['main.tex', 'notation.tex', 'sections/methods.tex',
                              'sections/results.tex', 'appendix_rationale/main.tex']
    assert not graph['warnings']
    assert graph['audit'][0]['status'] == 'matched'
    assert len(graph['audit']) == 1
    assert graph['audit'][0]['key'] == 'hoerl1970'
    assert graph['audit'][0]['uses'][0]['line'] == 10
    assert graph['labels']['eq:ridge'][0]['line'] == 8
    assert graph == knowledge.build(research, 'main.tex')
    assert all(edge['source'] != edge['target'] for edge in graph['edges'])


def test_citation_network(research):
    graph = knowledge.build(research, 'main.tex')
    result = knowledge.query(graph, 'citation_network')
    assert result['items'][0]['label'] == 'Hoerl, 1970'
    assert result['edges'] == [dict(source='file:sections/methods.tex', target='cite:hoerl1970',
                                    relation='cites', basis='explicit')]
    graph['audit'].extend(dict(key=f'other{index}', entries=[], uses=[], status='missing') for index in range(25))
    last = knowledge.query(graph, 'citation_network', offset=result['limit'])
    assert last['total'] == 26 and len(last['items']) == 2 and not last['edges']
    assert last['items'][0]['label'] == 'other23'


def test_trace(research):
    graph = knowledge.build(research, 'main.tex')
    claim = next(node for node in graph['nodes'] if 'whenever' in node['text'])
    result = knowledge.query(graph, 'check_claim', anchor=claim['id'])
    assert 'distribution' in result['items'][0]['text']
    assert {'sections/methods.tex', 'appendix_rationale/main.tex'} <= {item['file'] for item in result['items']}
    assert any(item['kind'] == 'table' for item in result['items'])
    assert any(item['kind'] == 'figure' and item['grouped'] for item in result['items'])
    kinds = {item['id']: item['kind'] for item in result['items']}
    assert any(kinds[edge['source']] == 'figure' and kinds[edge['target']] == 'table'
               and edge['relation'] == 'references' for edge in result['edges'])


def test_snapshot(research, tmp_path, monkeypatch):
    monkeypatch.setenv('COWRITER_HOME', str(tmp_path / 'profile'))
    before = {path: path.read_bytes() for path in research.rglob('*') if path.is_file()}
    output = subprocess.check_output([sys.executable, 'scripts/create_kg.py', '--project', str(research),
                                      '--offline', '--json'], cwd=DEMO.parent)
    store = knowledge.Store(research, 'main.tex')
    original = store.read()
    assert json.loads(output)['revision'] == original['revision']
    assert knowledge.current(research, original)
    with store.writer(), pytest.raises(ValueError, match='in progress'):
        store.publish()

    def interrupt(stage, count):
        if stage == 'Publishing':
            raise knowledge.Cancelled()

    with pytest.raises(knowledge.Cancelled):
        store.publish(interrupt)
    assert store.read() == original
    assert before == {path: path.read_bytes() for path in research.rglob('*') if path.is_file()}
    (research / 'notation.tex').unlink()
    assert not knowledge.current(research, original)
    assert store.publish()['warnings']
    with pytest.raises(ValueError):
        store.remove(original['revision'])
    store.remove(store.read()['revision'])
    assert store.read() is None


def test_section_expansion(tmp_path):
    (tmp_path / 'main.tex').write_text('\\section{Same}\n\n' + '\n\n'.join(f'Paragraph {number}.' for number in range(45)) +
                                      '\n\n\\section{Same}\n\nFinal passage.')
    graph = knowledge.build(tmp_path, 'main.tex')
    def expand(**options):
        return knowledge.query(graph, 'network', file='main.tex', **options)
    hub, first, second = expand()['items']
    assert first['title'] == second['title'] and first['id'] != second['id']
    page = expand(anchor=first['id'])
    assert len(page['items']) == 40 and page['items'][0]['id'] == first['id']
    last = expand(anchor=first['id'], offset=page['limit'])
    assert len(last['items']) + 38 == first['count']
    assert expand(anchor=second['id'])['items'][-1]['text'] == 'Final passage.'
    with pytest.raises(ValueError, match='section'):
        expand(anchor=hub['id'])


def test_control(tmp_path):
    root = shutil.copytree(DEMO, tmp_path / 'demo')
    graph = knowledge.build(root, 'main.tex')
    assert len(graph['files']) == 5 and not graph['warnings']
    network = knowledge.query(graph, 'network')
    ids = {item['id'] for item in network['items']}
    assert len(ids) == len(network['items']) <= 40
    assert {item['file'] for item in network['items'] if item['kind'] == 'file'} == set(graph['files'])
    assert all({edge['source'], edge['target']} <= ids for edge in network['edges'])
    items = knowledge.query(graph, 'check_claim', file='ch3_Conclusion/main.tex', line=9)['items']
    assert any('(2+7+3)/3=4' in item['text'] for item in items)
    assert any('noise-free reference' in item['text'] for item in items)
    assert any(item['grouped'] for item in items)


def test_coverage_and_keys(research):
    (research / 'main.tex').write_text(r'''\input{notation}\input{notation}\include{main}
\input{absent}\bibliography{references}\cite{hoerl1970,unknown} % \cite{ignored}
\nocite{ordered}\label{duplicate}\label{duplicate}''')
    with (research / 'references.bib').open('a') as stream:
        stream.write('@book{hoerl1970,year={1970}}\n@book{ordered,year={2020}}')
    graph = knowledge.build(research, 'main.tex')
    assert graph['files'] == ['main.tex', 'notation.tex']
    assert len(graph['includes']) == 5
    assert len(graph['warnings']) == 3
    assert {row['key']: row['status'] for row in graph['audit']} == {
        'hoerl1970': 'ambiguous', 'unknown': 'unchecked', 'ordered': 'nocite'}


@pytest.fixture
def session(research, tmp_path, monkeypatch):
    monkeypatch.setattr(app, 'THESIS_ROOT', research)
    monkeypatch.setattr(app, '_DATA_BASE', tmp_path / 'profile')
    monkeypatch.setattr(app, 'STATE_FILE', tmp_path / 'state.json')
    return dict(project=app.repository_id(), root='main.tex')


def test_jobs(session, monkeypatch):
    started, release, finished = threading.Event(), threading.Event(), threading.Event()
    original = knowledge.build

    def hold(*args):
        started.set()
        try:
            assert release.wait(5)
            return original(*args)
        finally:
            finished.set()

    monkeypatch.setattr(knowledge, 'build', hold)
    assert app.knowledge_request('status', session)['index'] is None
    job = app.knowledge_request('build', session)['job']
    assert started.wait(5)
    assert app.knowledge_request('build', session)['job']['id'] == job['id']
    operation = 'jobs/' + job['id']
    with pytest.raises(ValueError):
        app.knowledge_request(operation, {**session, 'root': 'notation.tex'})
    assert app.knowledge_request(operation + '/cancel', session)['job']['state'] == 'cancelling'
    release.set()
    assert finished.wait(5)
    assert app.knowledge_request('status', session)['index'] is None


def argument_fixture():
    return json.dumps(dict(question='Which estimate is closer?', claim='The result depends on noise.',
        explanation='The estimates respond differently to noise [S1].', qualification='One case is insufficient.',
        check='Change the second component.', outcome='Compare the absolute errors.',
        links=[dict(source='S1', role='Claim to test')], experiment=dict(input='Noise', min=-0.1, max=0.1, target=1,
        methods=[dict(name='Direct', intercept=1, slope=10), dict(name='Penalized', intercept=0.5, slope=5)])))


def test_argument_preview(session, research, monkeypatch):
    graph = knowledge.Store(research, session['root'], app._DATA_BASE).publish()
    anchor = next(node['id'] for node in graph['nodes'] if 'whenever' in node['text'])
    calls = []
    config = dict(provider='local_vllm', model='fixture', base_url='http://localhost')
    monkeypatch.setattr(app, 'get_effective_llm_config', lambda: config)
    monkeypatch.setattr(app, '_call_review_model', lambda messages, *_: calls.append(messages) or argument_fixture())
    body = dict(session, revision=graph['revision'], anchor=anchor, action='argument_preview', mode='graph')
    graph_arm = app.explanation_request(body)
    passage = app.explanation_request(dict(body, mode='passage'))
    assert not calls and graph_arm['sources'][0] == passage['sources'][0]
    assert len(graph_arm['sources']) > len(passage['sources']) == 1
    assert graph_arm['messages'][0] == passage['messages'][0]
    assert '.tex' not in str(graph_arm['messages'])
    run = dict(body, action='argument_run', token=graph_arm['token'], confirm=True)
    for change in [dict(confirm=False), dict(mode='passage'), dict(question='Changed?'), dict(token='invalid')]:
        with pytest.raises(ValueError):
            app.explanation_request(dict(run, **change))
    assert not calls
    assert app.explanation_request(run)['answer']['experiment']['target'] == 1
    assert calls == [graph_arm['messages']]
    with monkeypatch.context() as patch:
        patch.setitem(config, 'provider', 'chatgpt')
        patch.setattr(app.chatgpt_auth.MANAGER, 'status', lambda: {'state':'usage_limit'})
        blocked = app.explanation_request(body)
        assert not blocked['supported'] and 'usage limit' in blocked['reason']
        with pytest.raises(ValueError, match='usage limit'):
            app.explanation_request(run)
    with pytest.raises(ValueError, match='unknown evidence'):
        app.explanation.argument_answer(argument_fixture().replace('S1','S99'), graph_arm['sources'])
    (research / 'notation.tex').write_text('Changed')
    with pytest.raises(ValueError, match='Refresh'):
        app.explanation_request(run)
    assert len(calls) == 1


def test_locate_and_stale(session, research):
    store = knowledge.Store(research, session['root'], app._DATA_BASE)
    graph = store.publish()
    request = dict(**session, revision=graph['revision'], intent='check_claim', file='sections/results.tex', line=25)
    source = app.knowledge_request('query', request)['items'][1]
    request['anchor'] = source['id']
    assert app.knowledge_request('locate', request)['file'] == 'sections/methods.tex'
    (research / 'notation.tex').write_text('Changed')
    with pytest.raises(ValueError, match='Refresh'):
        app.knowledge_request('locate', request)
    with pytest.raises(ValueError, match='Project'):
        app.knowledge_request('status', dict(session, project='other'))


def test_recovery_and_ambiguity(session, research):
    store = knowledge.Store(research, 'main.tex', app._DATA_BASE)
    previous = store.publish()
    (research / 'main.tex').write_bytes(b'\xff')
    with pytest.raises(ValueError):
        store.publish()
    assert store.read() == previous
    store.path.write_text('{}')
    assert 'Rebuild' in app.knowledge_request('status', session)['notice']
    (research / 'main.tex').write_text('Repeated claim.\n\nRepeated claim.\n\n\\cite{missing}')
    graph = store.publish()
    assert graph['warnings'] and graph['audit'][0]['status'] == 'unchecked'
    assert graph['files'] == ['main.tex']
    with pytest.raises(ValueError, match='ambiguous'):
        app.knowledge_request('locate', dict(session, revision=graph['revision'], anchor=graph['nodes'][0]['id']))


def test_bibliography_states(tmp_path):
    (tmp_path / 'main.tex').write_text(r'\cite{known,absent}\bibliography{works}')
    (tmp_path / 'works.bib').write_text('@book{known, title={One}}\n@book{other, title={Two}}')
    graph = knowledge.build(tmp_path, 'main.tex')
    assert {entry['key']: entry['status'] for entry in graph['audit']} == {
        'known': 'matched', 'absent': 'missing', 'other': 'uncited'}
    assert knowledge.query(graph, 'passage', file='main.tex', line=1)['items'][0]['file'] == 'main.tex'


def test_equal_evidence_budgets():
    rows = evaluate_retrieval.evaluate()
    cases = {(row['case'], row['method'], row['limit']): row for row in rows}
    assert len(cases) == len(rows) == 4 * 8 * 3
    for row in rows:
        baseline = cases[row['case'], 'selection', row['limit']]
        assert row['ids'][0] == baseline['ids'][0]
        assert row['required'] == baseline['required']
        assert row['used'] <= row['limit']
        assert len(row['ids']) == len(set(row['ids']))
        assert not set(row['ids']).intersection(row['excluded'])
        assert all((ident in row['ids']) == (role not in row['missing'])
                   for role, ident in row['required'].items())
        if row['minimum'] > row['limit']:
            assert row['missing']
    assert 'rationale' in cases['ridge', 'review', 2048]['not_retrieved']
    assert 'rationale' not in cases['ridge', 'paths', 2048]['missing']
    assert not cases['ridge', 'hybrid', 2048]['missing']
    assert cases['peak', 'hybrid', 4096]['reused']
    for name in ('peak', 'qualified', 'ridge', 'late'):
        assert not cases[name, 'prioritized', 2048]['missing']
        assert not cases[name, 'formula', 2048]['missing']
        assert not cases[name, 'prioritized', 4096]['reused']
    assert cases['late', 'hybrid', 1024]['locations'][-1] == 'main.tex:131'
    assert cases['late', 'context', 1024]['distractor']
    assert all(row['total'] == 11 for row in evaluate_retrieval.summary(rows))


def test_packet_counts_utf8_and_skips_oversized_evidence():
    anchor = dict(id='anchor', file='main.tex', line=1, end_line=1, text='\u03bb')
    large = dict(anchor, id='large', text='x' * 500)
    caveat = dict(anchor, id='limit', text='No independent reference.')
    limit = len(json.dumps([anchor, caveat], ensure_ascii=False, separators=(',', ':')).encode())
    packet, excluded = evaluate_retrieval.pack([anchor, anchor, large, caveat], limit)
    assert packet == [anchor, caveat] and excluded == ['large']
    assert evaluate_retrieval.pack([anchor, caveat], limit - 1)[0] == [anchor]
    with pytest.raises(ValueError, match='anchor'):
        evaluate_retrieval.pack([anchor], 1)


def test_selection_preserves_direct_links_and_contrary_displays():
    def passage(ident, text, **fields):
        return dict(id=ident, text=text, file='main.tex', line=1, end_line=1, kind='paragraph', **fields)

    anchor = passage('claim', 'All cases improve.')
    direct = passage('table', 'Recorded results.', basis='explicit', parent='claim')
    contrary = passage('contrary', 'However, this failed when cold.')
    repeated = passage('repeated', 'Recorded results.')
    display = passage('display', 'Same data.', grouped=True, parent='table')
    exception = passage('exception', 'However, two cases failed.', grouped=True, parent='table')
    candidates = [anchor, contrary, direct, repeated, display, exception]
    limit = knowledge.packet_size(evaluate_retrieval.pack([anchor, direct], 4096)[0])
    assert [item['id'] for item in knowledge.select_evidence(candidates, limit)['packet']] == ['claim', 'table']
    result = knowledge.select_evidence(candidates, 4096)
    assert set(result['redundant']) == {'repeated', 'display'}
    assert result['roles']['exception'] == ['counterevidence']
    assert 'exception' in {item['id'] for item in result['packet']}
    assert result['used'] == knowledge.packet_size(result['packet'])


def test_math_excerpts_preserve_spans_and_conditions(tmp_path):
    padding = 'Unrelated historical background. ' * 30
    definition = 'Let $t$ be remaining time.'
    equation = 'We obtain $y=2t$.\nHowever, this fails at noon.'
    text = '\n\n'.join([padding + '\n' + definition, padding + '\n' + equation, 'We use $t$ here.'])
    (tmp_path / 'main.tex').write_text(text)
    graph = knowledge.build(tmp_path, 'main.tex')
    nodes = graph['nodes']
    candidates = [nodes[-1], *nodes[:-1]]
    result = knowledge.select_evidence(candidates, 650)
    anchor, *records = result['packet']
    assert anchor['text'] == nodes[-1]['text']
    assert {record['text'] for record in records} == {definition, equation}
    for record in records:
        assert text[record['start']:record['end']] == record['text']
        assert record['line'] == 1 + text.count('\n', 0, record['start'])
        assert record['end_line'] == 1 + text.count('\n', 0, record['end'])
    assert result['used'] == knowledge.packet_size(result['packet']) <= 650
    assert len(knowledge.select_evidence(candidates, 650, prioritize=False)['packet']) == 1


def test_formula_candidates(tmp_path):
    for name, root, location, targets, _ in evaluate_retrieval.holdouts(tmp_path):
        graph = knowledge.build(root, 'main.tex')
        anchor = evaluate_retrieval.at(graph['nodes'], location)
        target = evaluate_retrieval.at(graph['nodes'], targets['boundary' if name == 'scaling' else 'calculation'])
        items = knowledge.query(graph, 'check_claim', anchor=anchor['id'])['items']
        match, = [node for node in items if node['id'] == target['id']]
        assert match['basis'] == 'candidate' and 'formula' in match['reason'].lower()
        assert match['parent'] in {node['id'] for node in items}


def test_scoped_formula_candidates(tmp_path):
    paragraphs = [r'\section{System}', '$s$ denotes distance.', r'\subsection{Sensor}',
                  '$s$ denotes sensitivity.', 'We evaluate $s$ here.']
    paragraphs.extend(f'We evaluate the sensor here for routine inspection {number}.' for number in range(18))
    paragraphs.extend(['$z=3s+1$.', '$Z=3S+1$.', r'\subsection{Other}', '$s$ denotes speed.', '$q=s+2$.'])
    source = tmp_path / 'main.tex'
    source.write_text('\n\n'.join(paragraphs))

    def trace():
        graph = knowledge.build(tmp_path, 'main.tex')
        return knowledge.query(graph, 'check_claim', file='main.tex', line=9)['items']

    items = trace()
    assert [node['text'] for node in items if node['reason'].startswith('Scoped definition')] == [paragraphs[3]]
    assert [node['text'] for node in items if 'formula' in node['reason'].lower()] == ['$z=3s+1$.']
    paragraphs.insert(5, '$s$ denotes slope.')
    source.write_text('\n\n'.join(paragraphs))
    assert [item['line'] for item in trace() if item['reason'].startswith('Scoped definition')] == [7]
    assert not any('formula' in item['reason'].lower() for item in trace())
    paragraphs[4:6] = ['$s$ denotes slope. We evaluate $s$ here.']
    source.write_text('\n\n'.join(paragraphs))
    assert not any(node['reason'].startswith('Scoped definition') or 'formula' in node['reason'].lower()
                   for node in trace())


def test_ordered_bindings_and_conflict_filter(tmp_path):
    paragraphs = ['Early clock $a=t$.', '$t$ denotes elapsed time.', 'First clock $x=t+1$.',
                  'For the next clock let $t$ be remaining time.', 'Next clock $y=t+2$.',
                  '$t$ denotes temperature.', 'Ambiguous clock $z=t+3$.', '$t$ now denotes age.',
                  'Last clock $w=t+4$.']
    (tmp_path / 'main.tex').write_text('\n\n'.join(paragraphs))
    graph = knowledge.build(tmp_path, 'main.tex')
    for line, expected in [(1, []), (5, [3]), (9, [7]), (13, []), (17, [15])]:
        items = knowledge.query(graph, 'check_claim', file='main.tex', line=line)['items']
        assert [item['line'] for item in items if item['reason'].startswith('Scoped definition')] == expected
        if line == 9:
            other = next(item for item in items if item['line'] == 5)
            assert other['id'] in knowledge.select_evidence(items, 4096)['incompatible']
            direct = dict(other, basis='explicit', parent=items[0]['id'])
            assert len(knowledge.select_evidence([items[0], direct], 4096)['packet']) == 2


def test_inherited_formula_and_index_refresh(tmp_path):
    source = tmp_path / 'main.tex'
    text = '\n\n'.join([r'\section{Parent}', r'$u_{i}$ denotes velocity.', r'$p=2u_i$.', r'$v=3u_j$.',
                        r'\subsection{Run}', r'The estimate uses $u_i$.', r'\section{Separate}',
                        r'$u_i$ denotes temperature.', r'The estimate uses $u_i=4$.'])
    source.write_text(text)
    store = knowledge.Store(tmp_path, 'main.tex', tmp_path / 'profile')
    old = store.publish()
    old.pop('notation')
    old['schema'] = 1
    store.path.write_text(json.dumps(old))
    assert not knowledge.current(tmp_path, store.read())
    graph = store.publish(refresh=True)
    assert knowledge.current(tmp_path, graph) and source.read_text() == text
    items = knowledge.query(graph, 'check_claim', file='main.tex', line=11)['items']
    assert [item['line'] for item in items if 'formula' in item['reason'].lower()] == [5]
    assert [item['line'] for item in items if item['reason'].startswith('Scoped definition')] == [3]


def test_held_out_evidence():
    rows = evaluate_retrieval.evaluate(held_out=True)
    assert len(rows) == 2 * 8 * 3
    assert all(row['used'] <= row['limit'] for row in rows)
    assert all(row['total'] == 7 for row in evaluate_retrieval.summary(rows))
    selected = [row for row in rows if row['method'] == 'prioritized' and row['limit'] == 2048]
    assert sum(len(row['required']) - len(row['missing']) for row in selected) >= 5
    assert not any(row['reused'] or 'caveat' in row['missing'] for row in selected)
    enhanced = [row for row in rows if row['method'] == 'formula']
    assert all(not row['not_retrieved'] for row in enhanced)
    assert all(not row['missing'] for row in enhanced if row['limit'] >= 2048)


def test_private_reference_counts_only(tmp_path):
    source = tmp_path / 'unpublished.tex'
    original = b'MarkerPrivate refers to Eq.~\\ref{eq:private}.\n\nThe value is $x=1$.\\label{eq:private}'
    source.write_bytes(original)
    report = evaluate_retrieval.local_reference_audit(source)
    assert source.read_bytes() == original
    assert set(tmp_path.iterdir()) == {source}
    assert all(secret not in json.dumps(report) for secret in ('MarkerPrivate', 'eq:private', source.name, 'main.tex'))
    for row in report['budgets'].values():
        assert row['targets'] == 1
        assert row['methods']['prioritized']['hits'] == 1


def test_math_audit_counts_links_separately():
    anchor = dict(id='start', file='part0.tex', line=1, end_line=1, text='Use $t$.', kind='paragraph')
    lexical = dict(anchor, id='other', text='Other experiment.', parent='start', reason='Shared terms')
    wrong = dict(anchor, id='wrong', text='Stale definition.', parent='start', reason='Scoped definition')
    large = dict(anchor, id='large', text='a' * 5000)
    totals = {cap: dict(anchors=0, refs=0, definitions=0, competing=0, methods={}) for cap in evaluate_math.study.BUDGETS}
    evaluate_math.score(totals, {'formula': [anchor, lexical, wrong, large]}, anchor,
                        {'large'}, {'absent'}, {'other', 'wrong'})
    for row in totals.values():
        metrics = row['methods']['formula']
        assert metrics['competing'] == 2 and metrics['competing_links'] == metrics['direct_links'] == 1
        assert metrics['missing_candidates'] == metrics['budget_exclusions'] == 1


def test_math_audit_controls_and_privacy(tmp_path):
    controls = evaluate_math.challenge()
    assert controls['anchors'] == 6
    for row in controls['budgets'].values():
        assert (row['refs'], row['definitions'], row['competing']) == (1, 5, 15)
        formula = row['methods']['formula']
        assert (formula['refs'], formula['definitions'], formula['target_links']) == (1, 5, 5)
        assert formula['competing_links'] == formula['competing'] == 0
    source = tmp_path / 'isolated.tex'
    text = r'\section{PrivateMarker}' + '\n\n$s$ denotes depth.\n\nWe calculate $x=3s$.'
    source.write_text(text)
    (tmp_path / 'ignored.tex').symlink_to(source)
    report = evaluate_math.audit(tmp_path)
    assert report['files'] == 1 and source.read_text() == text
    assert report['budgets'][4096]['definitions'] == 1
    assert all(secret not in json.dumps(report) for secret in ('PrivateMarker', 'depth', source.name, 'part0.tex'))


def test_browser(session, research, monkeypatch, tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    original = {path: path.read_bytes() for path in research.rglob('*') if path.is_file()}
    calls, errors, builds = [], [], []
    monkeypatch.setattr(app, 'call_local_llm', lambda *args, **kwargs: calls.append('provider'))
    with app.ThreadedHTTPServer(('127.0.0.1', 0), app.RefinerHandler) as server:
        server.project_history_enabled = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with playwright.sync_playwright() as runtime:
                if not Path(runtime.chromium.executable_path).exists():
                    pytest.skip('Install Playwright Chromium to run this test')
                browser = runtime.chromium.launch()
                context = browser.new_context(viewport={'width': 1320, 'height': 900})
                page = context.new_page()
                page.set_default_timeout(5000)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.route('https://**', lambda route: route.abort())
                page.route('**/api/llm_status', lambda route: route.fulfill(json={'online': False}))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.select_option('#studioLayout', 'Classic')
                page.locator('#navSource').click()
                editor = page.locator('#sourceEditor')
                saved = editor.input_value()
                editor.fill('Unsaved test draft')
                page.locator('#navContext').click()
                page.on('request', lambda request: builds.append(request.post_data) if request.url.endswith('/knowledge/build') else None)
                page.locator('#kgOpen').click()
                playwright.expect(page.locator('#kgBuild')).to_be_enabled()
                assert not builds
                page.locator('#kgBuild').click()
                page.locator('#kgSaved').click()
                playwright.expect(page.locator('#kgCoverage')).to_contain_text('5 TeX files')
                assert len(builds) == 1 and 'Unsaved' not in builds[0]
                page.locator('#kgAudit').click()
                detail = page.locator('#kgDetail')
                playwright.expect(detail).to_contain_text('hoerl1970')
                playwright.expect(detail.locator('.kgRendered')).to_be_visible()
                playwright.expect(detail.locator('.kgExact pre')).to_be_hidden()
                playwright.expect(page.locator('.kgEdge[data-relation=cites]')).to_have_count(1)
                page.screenshot(path=tmp_path / 'citations.png')
                detail.get_by_text('sections/methods.tex:10').click()
                detail.get_by_text('Open passage').click()
                playwright.expect(page.locator('#kgStatus')).to_contain_text('Unsaved draft')
                page.locator('#kgClose').click()
                page.locator('#navSource').click()
                assert editor.input_value() == 'Unsaved test draft'
                editor.fill(saved)
                page.locator('#projectSelectBtn').click()
                page.locator('#kgProjectOpen').click()
                playwright.expect(page.locator('#kgChapters .kgChapter')).to_have_count(4)
                playwright.expect(page.locator('#kgMap .kgTraceNode[data-type=file]')).to_have_count(5)
                playwright.expect(page.locator('#kgMap .kgEdge[data-relation=includes]')).to_have_count(4)
                bounds = page.locator('#knowledge').bounding_box()
                assert bounds['height'] == 900 and bounds['x'] + bounds['width'] == 1320
                page.locator('#kgExpand').click()
                assert page.locator('#knowledge').bounding_box()['width'] == 1320
                page.locator('.kgTraceNode[data-type=file]').filter(has_text='Methods').first.click()
                detail.get_by_text('Expand file').click()
                page.locator('.kgTraceNode[data-type=cluster]').first.click()
                detail.get_by_text('Expand section').click()
                page.get_by_text('Back to sections', exact=True).click()
                page.get_by_text('Back to network', exact=True).click()
                playwright.expect(page.locator('.kgTraceNode[data-type=citation]')).to_contain_text('Hoerl, 1970')
                world = page.locator('#kgMap .kgWorld')
                original_view = world.evaluate('node => node.style.transform')
                page.locator('#kgMap').get_by_title('Zoom in').click()
                assert world.evaluate('node => node.style.transform') != original_view
                page.locator('#kgMap').get_by_title('Fit network').click()
                assert world.evaluate('node => node.style.transform') == original_view
                page.locator('#kgMap').get_by_title('List view').click()
                playwright.expect(page.locator('.kgList .kgTraceNode small').first).to_be_visible()
                page.locator('#kgMap').get_by_title('Network view').click()
                assert world.evaluate('''node => {
                    const bounds = node.parentElement.getBoundingClientRect();
                    return [...node.querySelectorAll('button')].every(button => {
                        const rect = button.getBoundingClientRect();
                        return rect.left >= bounds.left && rect.right <= bounds.right && rect.top >= bounds.top &&
                            rect.bottom <= bounds.bottom && getComputedStyle(button).borderRadius === '50%';
                    });
                }''')
                page.screenshot(path=tmp_path / 'network.png')
                surface = page.locator('.kgArgumentGraph')
                active = world.locator('button[aria-pressed=true]')
                leaf = world.locator('[data-type=citation]')
                assert active.bounding_box()['width'] > leaf.bounding_box()['width']
                line = world.locator('[data-relation=cites]')
                before = line.get_attribute('x2')
                leaf.hover()
                page.mouse.down()
                rect = leaf.bounding_box()
                page.mouse.move(rect['x'] + rect['width']/2 + 28, rect['y'] + rect['height']/2, steps=5)
                page.mouse.up()
                assert line.get_attribute('x2') != before
                assert active.get_attribute('data-type') == 'file'
                rect = surface.bounding_box()
                page.mouse.move(rect['x'] + 12, rect['y'] + 12)
                page.mouse.down()
                page.mouse.move(rect['x'] + 48, rect['y'] + 32, steps=5)
                page.mouse.up()
                assert world.evaluate('node => node.style.transform') != original_view
                surface.get_by_title('Center selection').click()
                selected = active.bounding_box()
                assert abs(selected['x'] + selected['width']/2 - rect['x'] - rect['width']/2) < 2
                page.locator('#kgChapters .kgChapter').first.click()
                playwright.expect(page.locator('#kgDetail')).to_contain_text('notation.tex')
                page.locator('#kgSearch').fill('whenever')
                playwright.expect(detail).to_contain_text('distribution')
                playwright.expect(detail.locator('.kgRendered')).to_contain_text('distribution')
                playwright.expect(detail.locator('.kgExact pre')).to_be_hidden()
                passage = page.locator('#kgMap button').first
                playwright.expect(passage).not_to_contain_text('distribution')
                passage.hover()
                peek = page.locator('#kgPeek')
                playwright.expect(peek).to_contain_text('distribution')
                page.keyboard.press('Escape')
                playwright.expect(peek).to_be_hidden()
                page.locator('#kgTrace').click()
                playwright.expect(page.locator('#kgMap .kgArgumentGraph')).to_be_visible()
                assert page.locator('#kgMap .kgTraceNode').count() >= 3
                assert page.locator('#kgMap .kgArgumentGraph').evaluate('node => node.scrollWidth <= node.parentElement.clientWidth')
                page.wait_for_function("document.querySelectorAll('#kgMap .kgEdgeLayer .kgEdge').length > 0")
                branch = page.locator('#kgMap button').filter(has_text='Possible rationale').first
                equation = page.locator('.kgTraceNode').filter(has_text='eq:ridge').first
                equation.hover()
                playwright.expect(peek).to_contain_text(r'\label{eq:ridge}')
                playwright.expect(peek.locator('.kgRendered .katex').first).to_be_visible()
                page.mouse.move(1, 1)
                page.locator('#kgArgument').click()
                playwright.expect(page.locator('.kgTree > .kgIdea')).to_be_visible()
                playwright.expect(page.locator('.kgFork > div')).to_have_count(3)
                playwright.expect(detail.locator('.kgRendered .ref-chip')).to_be_visible()
                playwright.expect(detail.locator('.kgRendered.kgMarked')).to_contain_text('whenever')
                playwright.expect(detail.locator('.kgRendered:not(.kgMarked)')).to_contain_text('distribution')
                playwright.expect(detail.locator('pre')).to_be_hidden()
                page.locator('.kgIdea').filter(has_text='Ridge equation').first.click()
                playwright.expect(detail.locator('.kgRendered .katex').first).to_be_visible()
                playwright.expect(detail.locator('pre')).to_be_hidden()
                page.screenshot(path=tmp_path / 'argument-equation.png')
                detail.locator('.kgExact summary').click()
                playwright.expect(detail.locator('.kgExact pre')).to_contain_text(r'\label{eq:ridge}')
                playwright.expect(detail.locator('.kgExact .kgMarked').first).to_be_visible()
                page.locator('.kgTree > .kgIdea').click()
                row_slider = page.locator('#kgCheck input[type=range]')
                playwright.expect(row_slider).to_be_visible()
                page.screenshot(path=tmp_path / 'argument-offline.png')
                row_slider.press('Home')
                playwright.expect(page.locator('#kgCheck output')).to_contain_text('0.0')
                page.locator('.kgIdea').filter(has_text='Qualification').first.click()
                playwright.expect(detail.locator('.kgMarked.kgRendered')).to_contain_text('distribution')
                page.locator('.kgTree > .kgIdea').click()
                with monkeypatch.context() as patch:
                    patch.setattr(app, 'get_effective_llm_config', lambda: dict(provider='local_vllm', model='fixture', base_url='http://localhost'))
                    patch.setattr(app, '_call_review_model', lambda *_: argument_fixture())
                    page.locator('#kgPreview').click()
                    arms = page.locator('#kgComparison article')
                    playwright.expect(arms.locator('button')).to_have_count(2)
                    arms.last.get_by_text('Generate argument').click()
                    playwright.expect(page.locator('#kgInterpretation')).to_contain_text('Claim to test')
                    slider = arms.last.get_by_role('slider')
                    slider.press('Home')
                    playwright.expect(arms.last).to_contain_text('Equal absolute error')
                    slider.press('End')
                    playwright.expect(arms.last).to_contain_text('Penalized has lower absolute error')
                    page.screenshot(path=tmp_path / 'argument.png')
                page.locator('#kgTrace').click()
                playwright.expect(page.locator('#kgComparison')).to_be_hidden()
                branch.focus()
                playwright.expect(peek).to_contain_text('appendix_rationale/main.tex')
                branch.press('Enter')
                playwright.expect(detail).to_contain_text('appendix_rationale/main.tex')
                playwright.expect(detail.locator('.kgRendered .katex').first).to_be_visible()
                playwright.expect(detail.locator('.kgExact pre')).to_be_hidden()
                assert page.locator('#kgMap .kgTraceNode').count() <= 40
                page.screenshot(path=tmp_path / 'trace.png')
                detail.get_by_text('Open passage').click()
                playwright.expect(page.locator('#fileSelect')).to_have_value('appendix_rationale/main.tex')
                page.locator('#kgReturn').click()
                playwright.expect(detail).to_contain_text('appendix_rationale/main.tex')
                page.locator('#kgClose').click()
                page.locator('#navReview').click()
                page.locator('#navExplain').click()
                page.locator('#explainQuestion').fill('Which assumption fixes the penalty?')
                page.locator('#explainArgument').click()
                playwright.expect(page.locator('#kgAnchor')).to_contain_text('appendix_rationale/main.tex')
                playwright.expect(page.locator('#kgQuestion')).to_have_value('Which assumption fixes the penalty?')
                playwright.expect(page.locator('#kgComparison')).to_be_hidden()
                page.set_viewport_size({'width': 375, 'height': 812})
                assert page.locator('#knowledge').evaluate('node => node.scrollWidth <= node.clientWidth')
                page.screenshot(path=tmp_path / 'mobile.png')
                started, release = threading.Event(), threading.Event()
                builder = knowledge.build

                def pause(*args):
                    started.set()
                    assert release.wait(15)
                    return builder(*args)

                monkeypatch.setattr(knowledge, 'build', pause)
                page.locator('#kgRebuild').click()
                assert started.wait(5)
                second = context.new_page()
                second.set_default_timeout(5000)
                second.route('https://**', lambda route: route.abort())
                second.route('**/api/llm_status', lambda route: route.fulfill(json={'online': False}))
                second.goto(page.url)
                second.select_option('#studioLayout', 'Classic')
                second.locator('#navContext').click()
                second.locator('#kgOpen').click()
                second.locator('#kgCancel').click()
                playwright.expect(second.locator('#kgCancel')).to_be_disabled()
                release.set()
                playwright.expect(page.locator('#kgStatus')).to_contain_text('cancelled')
                second.close()
                page.locator('#kgRoot').select_option('notation.tex')
                playwright.expect(page.locator('#kgWorkspace')).to_be_hidden()
                page.locator('#kgRoot').select_option('main.tex')
                playwright.expect(page.locator('#kgCoverage')).to_contain_text('5 TeX files')
                page.locator('#kgRebuild').click()
                playwright.expect(page.locator('#kgStatus')).to_have_text('')
                page.once('dialog', lambda prompt: prompt.accept())
                page.locator('#kgRemove').click()
                playwright.expect(page.locator('#kgWorkspace')).to_be_hidden()
                assert not errors and not calls
                browser.close()
        finally:
            server.shutdown()
    assert all(path.read_bytes() == content for path, content in original.items())