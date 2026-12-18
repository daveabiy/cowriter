import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import knowledge
import server as app
from scripts import evaluate_retrieval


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


def test_trace(research):
    graph = knowledge.build(research, 'main.tex')
    claim = next(node for node in graph['nodes'] if 'whenever' in node['text'])
    result = knowledge.query(graph, 'check_claim', anchor=claim['id'])
    assert 'distribution' in result['items'][0]['text']
    assert {'sections/methods.tex', 'appendix_rationale/main.tex'} <= {item['file'] for item in result['items']}
    assert any(item['kind'] == 'table' for item in result['items'])
    assert any(item['kind'] == 'figure' and item['grouped'] for item in result['items'])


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


def test_control(tmp_path):
    root = shutil.copytree(DEMO, tmp_path / 'demo')
    graph = knowledge.build(root, 'main.tex')
    assert len(graph['files']) == 5 and not graph['warnings']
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
    assert len(cases) == len(rows) == 4 * 6 * 3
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
                detail.get_by_text('sections/methods.tex:10').click()
                detail.get_by_text('Open passage').click()
                playwright.expect(page.locator('#kgStatus')).to_contain_text('Unsaved draft')
                page.locator('#kgClose').click()
                page.locator('#navSource').click()
                assert editor.input_value() == 'Unsaved test draft'
                editor.fill(saved)
                page.locator('#projectSelectBtn').click()
                page.locator('#kgProjectOpen').click()
                page.locator('#kgSearch').fill('whenever')
                playwright.expect(detail).to_contain_text('distribution')
                page.locator('#kgTrace').click()
                branch = page.locator('#kgMap button').filter(has_text='Possible rationale').first
                branch.press('Enter')
                playwright.expect(detail).to_contain_text('appendix_rationale/main.tex')
                assert page.locator('#kgMap button').count() <= 40
                page.screenshot(path=tmp_path / 'trace.png')
                detail.get_by_text('Open passage').click()
                playwright.expect(page.locator('#fileSelect')).to_have_value('appendix_rationale/main.tex')
                page.locator('#kgReturn').click()
                playwright.expect(detail).to_contain_text('appendix_rationale/main.tex')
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