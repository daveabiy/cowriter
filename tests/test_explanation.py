import json
import io
import shutil
import threading
from pathlib import Path

import pytest

import explanation
import thesis_review
import server as app


def test_scoped_cross_file_grounding():
    methods = "\\section{Method A}\n$s$ denotes distance.\n\nUse $y=sx$ by \\ref{thm:scale}.\n\n\\section{Method B}\n$s$ denotes noise."
    theory = "\\section{Theory}\n\\begin{theorem}\\label{thm:scale}\nThe map is invertible.\n\\end{theorem}\n\nAssume the scale is positive."
    nodes = thesis_review.index('a.tex','Methods','demo-a',methods) + thesis_review.index('b.tex','Theory','demo-b',theory)
    records, symbols, missing, _ = explanation.ground([{'file':'a.tex','start_line':4,'end_line':4}],nodes)
    assert any('thm:scale' in ref.get('labels', []) for ref in records)
    assert any('positive' in ref['excerpt'] for ref in records)
    assert {binding['meaning'] for binding in symbols if binding['symbol']=='s'} == {'distance'}
    assert not missing and not any('noise' in ref['excerpt'] for ref in records)


def test_question_connections_exclude_filler_and_explain_citations(workspace, monkeypatch):
    source, request = workspace
    source.write_text(r'\section{Method}'+'\n'+'Unrelated observations. '*500+'\n\n'+r'The scale anchor corrects gain drift~\cite{calibration2020}.')
    root = source.parents[1]
    (root/'ch3_Conclusion/main.tex').write_text(r'\section{Conclusion}'+'\n'+r'Other measurements~\cite{calibration2020}.')
    (root/'detached.tex').write_text(r'\section{Detached} Gain drift~\cite{calibration2020}.')
    monkeypatch.setattr(app,'get_grouping_mode',lambda *args:'eagle')
    block=next(entry for entry in app.parse_tex_into_blocks('ch2_Body/main.tex',{}) if 'gain drift' in entry['content'])
    fields=dict(block=block['id'],hash=block['content_hash'],question='How does the scale anchor correct drift?',depth='Deep')
    broad=request('preview',**fields); focused=request('preview',**fields,question_focus=True)
    records=focused['packet']['evidence']; assert focused['estimated_input'] < broad['estimated_input']
    assert any('gain drift' in ref['excerpt'] and 'active passage' in ref['relation'] for ref in records)
    assert any('shared citation key (not independent evidence)' in ref['relation'] for ref in records)
    assert all(ref['file']!='detached.tex' and 'Unrelated observations' not in ref['excerpt'] for ref in records)
    context=next(entry for entry in app.parse_tex_into_blocks('ch3_Conclusion/main.tex',{}) if 'Other measurements' in entry['content'])
    comparison=request('preview',**dict(fields,question='Compare calibration2020 measurements'),question_focus=True,
                       related=[{'id':context['id'],'hash':context['content_hash']}])
    assert any('selected Context passage' in ref.get('relation','') for ref in comparison['packet']['evidence'])
    calls=[];monkeypatch.setattr(app,'call_local_llm',lambda messages,**options:calls.append(messages) or 'See [S1].')
    saved=request('start',token=focused['token'],**fields,question_focus=True)
    assert request('run',**saved)['status']=='completed' and json.loads(calls[0][-1]['content'])==focused['packet']
    assert request('locate',**saved,alias='S1')['file']==source.relative_to(root).as_posix()
    with pytest.raises(ValueError,match='No indexed passage'):
        request('preview',**dict(fields,question='unmatchedword'),question_focus=True)


def test_preview_is_bounded_and_pins_source_and_destination():
    block = {"id": "main.tex::block_1", "file": "main.tex", "start_line": 3, "end_line": 4,
             "section": "Scale", "content": "$A=ru$" * 1000, "content_hash": "current", "refs": []}
    body = {"project": "demo", "block": block["id"], "hash": "current", "depth": "Mathematical"}
    config = {"provider": "local_vllm", "model": "fixture", "base_url": "http://localhost:8001/v1"}
    packet, messages, token = explanation.prepare([block], body, config)
    assert json.loads(messages[1]["content"]) == packet
    assert packet["depth"] == "Mathematical" and packet["evidence"][0]["truncated"]
    assert len(packet["evidence"][0]["excerpt"].encode()) <= 3200
    assert explanation.prepare([block], body, dict(config, model="other"))[2] != token
    with pytest.raises(ValueError, match="changed"):
        explanation.prepare([block], dict(body, hash="old"), config)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = tmp_path / "demo"
    shutil.copytree(Path(__file__).resolve().parents[1] / "demo", root)
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "local_vllm", "model": "fixture", "api_key": "test-secret"})
    file = "ch2_Body/main.tex"
    block = next(block for block in app.parse_tex_into_blocks(file, {}) if block["kind"] == "equation" or "\\begin{equation" in block["content"])
    def request(action, **fields):
        return app.explanation_request({"action": action, "project": app.repository_id(), "block": block["id"],
                                        "hash": block["content_hash"], "depth": "Mathematical", **fields})
    return root / file, request


def test_learning_path_scope_and_continuation(workspace, monkeypatch):
    source, request = workspace
    root = source.parents[1]
    (root/'detached.tex').write_text(r'\section{Disconnected}')
    refs = root/'ch4_References/main.tex'
    refs.write_text(refs.read_text()+'\n'+'\n'.join(r'\section{Appendix %d}' % index for index in range(40)))
    manifest = root/'main.tex'
    manifest.write_text(manifest.read_text().replace(r'\input{ch1_Intro/main}', r'\input{missing}'+'\n'+r'\input{ch1_Intro/main}'))
    first = request('learning_path'); second = request('learning_path', offset=32)
    third = request('learning_path', offset=64)
    assert len(first['steps']) == 32 and len(second['steps']) == 32
    assert sum(len(page['steps']) for page in (first, second, third)) == first['total']
    assert first['coverage']['partial'] and first['coverage']['missing_includes']==1
    chapters = list(dict.fromkeys(step['file'] for step in first['steps']+second['steps']+third['steps']))
    assert chapters == [f'ch{index}_{name}/main.tex' for index,name in enumerate(('Intro','Body','Conclusion','References'), 1)]
    step = next(step for step in first['steps'] if step['file']==chapters[2])
    fields = dict(step=step['id'],root='main.tex'); entry=request('learning_step',**fields)
    scope=dict(block=entry['block']['id'],hash=entry['block']['content_hash'],learning_root='main.tex',
               related=[dict(id=entry['section']['id'],hash=entry['section']['content_hash'])])
    calls=[]
    monkeypatch.setattr(app,'call_local_llm',lambda messages,**options:calls.append(messages) or 'Tutorial [S1]')
    preview=request('preview',**scope); assert not calls and not entry['saved']
    assert any('observed peak' in ref['excerpt'] for ref in preview['packet']['evidence'])
    saved=request('start',token=preview['token'],**scope); assert request('run',**saved)['status']=='completed'
    assert request('learning_step',**fields)['saved']==[saved['id']] and len(calls)==1
    with pytest.raises(ValueError,match='root changed'):
        request('preview',**dict(scope,learning_root='detached.tex'))
    with pytest.raises(ValueError,match='outline changed'):
        request('learning_step',step='invented',root='main.tex')


def test_saved_explanation_followup_and_staleness(workspace, monkeypatch):
    source, request = workspace
    original = source.read_bytes()
    calls = []
    def model(messages, **options):
        calls.append(json.loads(messages[-1]["content"]))
        assert options["bounded_config"]["model"] == "fixture"
        return "# Worked example\n$$A=ru$$"
    monkeypatch.setattr(app, "call_local_llm", model)
    def generate(**options):
        preview = request("preview", **options)
        assert preview["supported"] and "test-secret" not in json.dumps(preview)
        saved = request("start", token=preview["token"], **options)
        assert request("run", **saved)["status"] == "completed"
        return saved
    first = generate()
    second = generate(parent=first["id"], question="Why?")
    assert calls[1]["previous_answer_excerpt"] == "# Worked example\n$$A=ru$$"
    assert request("get", **second)["source_status"] == "current" and len(request("list")["items"]) == 2
    assert source.read_bytes() == original and "test-secret" not in app.STATE_FILE.read_text()
    source.write_text("Changed passage")
    assert request("get", **first)["source_status"] in {"source changed", "unresolved"}
    assert request("get", **first)["item"]["content"].startswith("# Worked")
    with pytest.raises(ValueError, match="Project changed"):
        request("list", project="another")
    with pytest.raises(ValueError, match="unavailable"):
        request("preview", block="../outside.tex::block_0")


def test_document_evidence_in_preview_and_followup(workspace, monkeypatch):
    source, _ = workspace
    source.write_text("\\section{Methods}\n\\subsection{Other}\nNOT_SELECTED refers to \\ref{private}.\n\\subsection{Chosen}\nUse $y=\\custom{sx}$ by \\ref{thm:scale}.\n\\input{missing}")
    theory = app.THESIS_ROOT / 'ch1_Intro/main.tex'
    theory.write_text("\\section{Theory}\n\\begin{theorem}\\label{thm:scale}\nInvertible.\\end{theorem}\n\nAssume positive scale.")
    (app.THESIS_ROOT / 'paper.tex').write_text("\\section{Separate}\\label{private}\nPRIVATE_DOCUMENT.")
    monkeypatch.setattr(app, 'get_grouping_mode', lambda *args: 'eagle')
    block, = app.parse_tex_into_blocks('ch2_Body/main.tex', {})
    def request(action, **fields):
        return app.explanation_request(dict(action=action, project=app.repository_id(), block=block['id'], hash=block['content_hash'], **fields))
    chosen = request('topics')['subsections'][1]
    section = next(entry for entry in request('outline')['sections'] if entry['section'] == 'Chosen')
    assert section['prerequisites'][0]['label'] == 'thm:scale'
    outline = request('preview', related=[{'id':section['id'], 'hash':section['content_hash']}])
    assert 'NOT_SELECTED' not in json.dumps(outline['packet']) and 'Assume positive scale' in json.dumps(outline['packet'])
    fields = {'related':[{'id':chosen['id'], 'hash':chosen['content_hash']}]}
    preview = request('preview', **fields)
    assert preview['packet']['coverage']['root'] == 'main.tex'
    assert preview['packet']['coverage']['partial'] and preview['packet']['coverage']['missing_includes']
    assert any('\\custom' in diagnostic for diagnostic in preview['packet']['unresolved'])
    assert 'Assume positive scale' in json.dumps(preview['packet']) and 'NOT_SELECTED' not in json.dumps(preview['packet'])
    assert 'PRIVATE_DOCUMENT' not in json.dumps(preview['packet'])
    assert preview['estimated_input'] + preview['reserved_output'] <= preview['context_limit']
    calls = []
    def model(messages, **kwargs):
        assert messages[0]['role'] == 'system' and 'Never infer absence across the thesis' in messages[0]['content']
        calls.append(json.loads(messages[-1]['content']))
        return 'See [S2].'
    monkeypatch.setattr(app, 'call_local_llm', model)
    saved = request('start', token=preview['token'], **fields)
    request('run', **saved)
    assert calls == [preview['packet']]
    theorem = next(ref for ref in preview['packet']['evidence'] if 'thm:scale' in ref.get('labels', []))
    assert request('locate', **saved, alias=theorem['alias'])['file'] == 'ch1_Intro/main.tex'
    with pytest.raises(ValueError, match='Unresolved'):
        request('locate', **saved, alias='S99')
    assert request('preview', parent=saved['id'])['packet']['evidence'] == preview['packet']['evidence']
    assert request('preview', **fields)['existing'] == saved['id']
    with monkeypatch.context() as budget:
        estimate = preview['estimated_input']
        budget.setenv('COWRITER_EXPLAIN_CONTEXT_TOKENS', str(estimate + min(2000, estimate // 2) - 3))
        bounded = request('preview', **fields)
        assert bounded['packet']['omitted'] > preview['packet']['omitted']
        assert bounded['supported'] and bounded['estimated_input'] + bounded['reserved_output'] <= bounded['context_limit']
        budget.setenv('COWRITER_EXPLAIN_CONTEXT_TOKENS', '1024')
        oversized = request('preview', **fields)
        assert oversized['estimated_input'] + oversized['reserved_output'] > oversized['context_limit']
        assert not oversized['supported'] and 'exceeds' in oversized['reason']
        with pytest.raises(ValueError, match='budget changed'):
            request('start', token=oversized['token'], **fields)
    theory.write_text(theory.read_text().replace('positive', 'nonzero'))
    assert request('get', **saved)['source_status'] == 'context changed'
    with pytest.raises(ValueError, match='changed evidence'):
        request('locate', **saved, alias=theorem['alias'])
    assert request('get', **saved)['item']['content'] == 'See [S2].'
    with pytest.raises(ValueError, match='Supporting evidence'):
        request('preview', parent=saved['id'])


def test_cancel_error_and_provider_change(workspace, monkeypatch):
    _, request = workspace
    preview = request("preview")
    saved = request("start", token=preview["token"])
    def cancelled(*args, **kwargs):
        request("cancel", **saved)
        return "Late answer"
    monkeypatch.setattr(app, "call_local_llm", cancelled)
    assert request("run", **saved)["status"] == "partial"
    assert not request("get", **saved)["item"]["content"]
    def failed(*args, **kwargs):
        raise TimeoutError("private transport details")
    monkeypatch.setattr(app, "call_local_llm", failed)
    saved = request("start", token=preview["token"])
    assert request("run", **saved)["status"] == "error"
    assert "private transport" not in app.STATE_FILE.read_text()
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "vscode_bridge", "model": "other"})
    assert not request("preview")["supported"]
    with pytest.raises(ValueError, match="Preview"):
        request("start", token=preview["token"])


@pytest.mark.parametrize(('finish', 'status'), [('stop', 'completed'), ('length', 'partial')])
def test_slow_loopback_transport(workspace, monkeypatch, finish, status):
    _, request = workspace
    monkeypatch.setattr(app.llm_diag, 'record', lambda **fields: None)
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "local_vllm", "model": "fixture", "api_key": "local", "base_url": "http://127.0.0.1:8001/v1"})
    response = {"choices": [{"message": {"content": "A derivation"}, "finish_reason": finish}]}
    timeouts = []
    def slow_response(req, timeout):
        timeouts.append(timeout)
        if timeout < 180:
            raise TimeoutError('Simulated slow local inference')
        return io.BytesIO(json.dumps(response).encode())
    monkeypatch.setattr(app, "_safe_urlopen", slow_response)
    saved = request("start", token=request("preview")["token"])
    assert request("run", **saved)["status"] == status
    assert request("get", **saved)["item"]["content"] == "A derivation"
    assert timeouts == [600]


def test_compare_nested_topics_with_selected_question_and_chatgpt_consent(workspace, monkeypatch):
    source, _ = workspace
    source.write_text(r"\section{Models}" + "\n" + r"\subsection{First method}" + "\nA scalar product $A=ru$.\n"
                      + r"\subsection{Second method}" + "\nA weighted product $B=Pv$.\n")
    monkeypatch.setattr(app, "get_grouping_mode", lambda *args: "eagle")
    file = "ch2_Body/main.tex"
    block, = app.parse_tex_into_blocks(file, {})
    with app.state_transaction() as state:
        state["blocks"][block["id"]] = {"questions": [{"id": "review-1", "question": "Is the product identifiable?"}]}
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "chatgpt", "model": "selected"})
    monkeypatch.setattr(app.chatgpt_auth.MANAGER, "status", lambda: {"state": "usage_authorized"})
    def request(action, **fields):
        return app.explanation_request({"action": action, "project": app.repository_id(), "block": block["id"],
                                        "hash": block["content_hash"], "depth": "Deep", **fields})
    topics = request("topics")
    assert len(topics["subsections"]) == 2 and topics["questions"][0]["id"] == "review-1"
    assert "topics" in request("context")
    selection = {"related": [{"id": node["id"], "hash": node["content_hash"]} for node in topics["subsections"]], "questions": ["review-1"]}
    preview = request("preview", **selection)
    assert preview["supported"] and preview["packet"]["review_questions"] == topics["questions"]
    assert [entry["section"] for entry in preview["packet"]["evidence"][-2:]] == ["First method", "Second method"]
    with pytest.raises(ValueError, match="Confirm ChatGPT"):
        request("start", token=preview["token"], **selection)
    def model(messages, *, model):
        assert model == "selected" and json.loads(messages[-1]["content"]) == preview["packet"]
        return "Worked comparison"
    monkeypatch.setattr(app, "_call_chatgpt", model)
    saved = request("start", token=preview["token"], expected_model="selected", allow_chatgpt=True, **selection)
    assert request("run", **saved)["status"] == "completed"
    assert request("get", **saved)["item"]["output_limit"] is None


def test_public_fresnel_comparison_packet(workspace, monkeypatch):
    source, request = workspace
    fixture = Path(__file__).resolve().parents[1] / 'docs/example/fresnel-scalar-explanation.tex'
    shutil.copyfile(fixture, source)
    monkeypatch.setattr(app, 'get_grouping_mode', lambda *args: 'eagle')
    blocks = app.parse_tex_into_blocks('ch2_Body/main.tex', {})
    block = blocks[0]
    fields = {'block': block['id'], 'hash': block['content_hash'], 'depth': 'Deep'}
    preview = request('preview', **fields)
    packet = preview['packet']
    serialized = json.dumps(packet)
    assert 'fixed-polarisation' in serialized or 'Fresnel' in serialized


def scientific_components():
    return [dict(id='law', type='equation', title='Unit product', latex='u=1/r', source_ids=['S1']),
            dict(id='samples', type='table', title='Scale samples', headers=['Ratio', 'Map'], rows=[['2', '0.5']]),
            dict(id='curve', type='function_plot', title='Unit product scaling', function='reciprocal', domain=[1, 3],
                 x_label='Ratio', x_unit='1', y_label='Map', y_unit='1'),
            dict(id='array', type='matrix', title='Identity', values=[[1, 0], [0, 1]]),
            dict(id='flow', type='diagram', title='Scale dependence', nodes=['Ratio', 'Map'], edges=[['Ratio', 'Map']]),
            dict(id='invalid', type='interactive_plot', title='Not supported')]


def test_static_document_validation():
    decoder = explanation.explanation_document.decode
    equation, table, plot, matrix, diagram, unknown = scientific_components()
    evidence = [{'excerpt': 'source', 'alias': 'S1'}]
    for bad in [unknown, dict(plot, domain=[-1, 2]), dict(matrix, values=[[float('nan')]]),
                dict(matrix, values=[[float('inf')]]), dict(matrix, values=[[0]] * 33),
                dict(diagram, edges=[['Map', 'missing']]), dict(table, rows=[['2']]), dict(equation, source_ids=['S99']),
                dict(plot, points=[[1, 123]]), dict(equation, nested={'unused': [['value']]})]:
        document = decoder(json.dumps(dict(schema_version=1, components=[bad, equation])), evidence)
        assert [item['type'] for item in document['components']] == ['unavailable', 'equation']
    for invalid in ['{', '{"schema_version":2}', '{"schema_version":true}', '{"components":' + '[' * 1200]:
        assert decoder(invalid, evidence)['components'][0]['type'] == 'unavailable'
    curve = decoder(json.dumps(dict(schema_version=1, components=[plot])), evidence)['components'][0]
    assert curve['points'][::32] == [[1, 1], [2, .5], [3, 1/3]]


@pytest.mark.parametrize('structured', [False, True], ids=['markdown', 'static-document'])
def test_offline_browser_workflow(tmp_path, monkeypatch, structured):
    playwright = pytest.importorskip("playwright.sync_api")
    root = tmp_path / "equations"
    root.mkdir()
    tex = root / "main.tex"
    tex.write_text(r"""\section{Scaling}
\subsection{Method A}
$s$ denotes distance.

Use $y=sx$. The product $A=ru$ is invariant under reciprocal scaling.
\subsection{Method B}
$s$ denotes noise.

\input{theory}""")
    (root / 'theory.tex').write_text(r"\section{Theory}" + "\nThe product is invariant under reciprocal scaling in this synthetic experiment.")
    original = tex.read_bytes()
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "local_vllm", "model": "offline-fixture"})
    monkeypatch.setattr(app, 'get_grouping_mode', lambda *args: 'eagle')
    block, = app.parse_tex_into_blocks('main.tex', {})
    question = {'id': 'scale-question', 'question': 'Which scale is identifiable?'}
    with app.state_transaction() as state:
        state['blocks'][block['id']] = {'questions': [question]}
    calls = []
    snippet = 'def scale(value):\n    return value * 2  # <source> $A$ [S1]\n'
    def model(messages, **kwargs):
        calls.append(json.loads(messages[-1]['content']))
        if len(calls) == 1:
            raise TimeoutError('synthetic first-attempt failure')
        if 'placement' in calls[-1]:
            assert 'answer in LaTeX' in messages[0]['content']
            return (r'\textbf{Attenuation.} $\atten$ stays fixed.'+'\n'+r'\begin{align} A &= ru \end{align}'
                    +'\n% [S1]\n% Python\n\\begin{verbatim}\n'+snippet+'\\end{verbatim}')
        prose = ("## Scale\n\nFor $r>0$, the following is illustrative.\n\n"
                "$$\\begin{aligned} A &= ru \\\\ &= (2r)(u/2) \\end{aligned}$$\n\n"
                "| Ratio | Value |\n|---|---|\n| Initial | 2 |\n\n```text\n$not_math$\n```\n\n"
                "Literal \\$5. <b>Untrusted markup</b> ![untrusted](https://example.invalid/image) [unknown](unknown-id) [S1] [S99]")
        prose += '\n\n```python\n'+snippet+'```'
        if not structured:
            return prose
        components = scientific_components()
        components[4].update(title='<svg>literal</svg>', nodes=['Ratio', '<a>Map</a>'], edges=[['Ratio', '<a>Map</a>']])
        components.append(dict(id='untrusted', type='equation', title='Unsupported TeX link', latex=r'\href{https://example.invalid}{link}'))
        components.extend(dict(id=template, type='interactive_plot', title=template, template=template)
                  for template in ('scale_gauge', 'ctf_null', 'flat_field'))
        return json.dumps(dict(schema_version=1, components=[dict(id='intro', type='markdown', title='Scaling', content=prose), *components]))
    monkeypatch.setattr(app, "call_local_llm", model)
    with app.ThreadedHTTPServer(("127.0.0.1", 0), app.RefinerHandler) as server:
        server.project_history_enabled = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with playwright.sync_playwright() as runtime:
                if not Path(runtime.chromium.executable_path).exists():
                    pytest.skip("Playwright Chromium is not installed")
                browser = runtime.chromium.launch()
                page = browser.new_page(viewport={"width": 1440, "height": 900}, has_touch=True)
                page.route("https://**", lambda route: route.abort())
                page.route("**/api/llm_status", lambda route: route.fulfill(json={"online": True, "config": {"model": "offline-fixture"}}))
                url = f"http://127.0.0.1:{server.server_port}"
                page.goto(url)
                page.select_option("#studioLayout", "Classic")
                page.locator("#navSource").click()
                editor = page.locator("#sourceEditor")
                editor.fill("Unsaved manuscript edit")
                editor.evaluate("element => element.setSelectionRange(2, 8)")
                page.locator("#navReview").click()
                discussion=page.locator('#discussionReader')
                playwright.expect(discussion.locator('#explainFormat')).to_have_value('tex')
                playwright.expect(discussion.locator('#explainGenerate')).to_have_text('Preview request')
                discussion.locator('#explainQuestion').fill('Keep my passage question.')
                page.locator('#navContext').click()
                page.locator('#navReview').click()
                playwright.expect(discussion.locator('#explainQuestion')).to_have_value('Keep my passage question.')
                discussion.locator('#explainQuestion').fill('')
                page.locator("#navExplain").click()
                source_button=page.locator('#explainSourceLinks button').first
                tooltip=page.get_by_role('tooltip')
                source_button.hover()
                playwright.expect(tooltip.locator('math').first).to_be_visible()
                playwright.expect(tooltip).to_contain_text('main.tex')
                source_button.focus()
                source_button.press('Escape')
                playwright.expect(tooltip).not_to_be_visible()
                source_button.tap()
                playwright.expect(tooltip.locator('math').first).to_be_visible()
                assert not calls
                page.locator("#explainDepth").select_option("Mathematical")
                picker=page.locator('#explainMap > summary')
                playwright.expect(page.locator('#explainBranches')).not_to_be_visible()
                picker.press('Enter')
                page.get_by_text('Contains subsections (2)', exact=True).click()
                method = page.get_by_role('checkbox', name='Method A', exact=False)
                method.check()
                method_id = method.get_attribute('data-related')
                page.get_by_role('checkbox', name=question['question']).check()
                playwright.expect(picker).to_contain_text('2 selected')
                page.keyboard.press('Escape')
                playwright.expect(picker).to_be_focused()
                playwright.expect(page.locator('#explainBranches')).not_to_be_visible()
                page.locator("#explainGenerate").click()
                playwright.expect(page.locator("#explainModel")).to_contain_text("offline-fixture")
                assert not calls and "Unsaved manuscript edit" not in page.locator("#explainEvidence").inner_text()
                page.locator("#explainGenerate").click()
                page.get_by_role('button', name='Preview retry', exact=True).click()
                page.get_by_role('button', name='Generate', exact=True).click()
                article = page.locator("#explainArticle")
                playwright.expect(article.locator("math")).to_have_count(4 if structured else 2)
                if structured:
                    curve = article.locator('[data-component="curve"]'); graphic = curve.locator('svg'); assert graphic.is_visible()
                    points = graphic.locator('polyline').last.get_attribute('points').split()
                    assert points[0] == '12,8' and points[-1] == '350,148' and len(points) == 65
                    assert 'Map (1)' in curve.inner_text() and 'Ratio (1)' in curve.inner_text()
                    assert curve.locator('tbody tr').nth(32).text_content() == '20.5'
                    assert article.locator('[data-component="array"] tbody tr').all_text_contents() == ['10','01']
                    assert article.locator('[data-component="samples"] tbody tr').text_content() == '20.5'
                    assert article.locator('[data-component="flow"] li').inner_text() == 'Ratio → <a>Map</a>'
                    assert article.locator('svg').count() == 4 and 'Component 7 unavailable' in article.inner_text()
                    actions = []
                    def observe(req):
                        if req.url.endswith('/api/explain'):
                            actions.append(req.post_data_json['action'])
                    page.on('request', observe)
                    gauge = article.locator('[data-component="scale_gauge"]')
                    gauge.get_by_role('slider', name='Scale factor slider').press('ArrowRight')
                    playwright.expect(gauge.get_by_role('spinbutton', name='Scale factor')).to_have_value('1.05')
                    gauge.get_by_role('button', name='Exact anchor').click()
                    assert gauge.locator('dd').all_text_contents() == ['0.02', '1', '0.02', '0.02']
                    ctf = article.locator('[data-component="ctf_null"]')
                    assert float(ctf.locator('dd').nth(4).text_content()) == pytest.approx(141.421356)
                    ctf.get_by_role('spinbutton', name='Fresnel number').fill('0.007')
                    ctf.get_by_role('button', name='Phase zero').click()
                    assert float(ctf.get_by_role('spinbutton', name='Frequency').input_value()) == pytest.approx(.007**.5, abs=1e-14)
                    assert ctf.locator('dd').nth(1).text_content() == '0'
                    ctf.get_by_role('button', name='Reset parameters').click()
                    flat = article.locator('[data-component="flat_field"]')
                    flat.get_by_role('spinbutton', name='Normalization error').fill('-1')
                    playwright.expect(flat.get_by_role('status').first).to_contain_text('within each displayed range')
                    assert not flat.locator('svg').is_visible()
                    flat.get_by_role('spinbutton', name='Normalization error').fill('-0.1')
                    flat.get_by_role('spinbutton', name='True attenuation').fill('0')
                    playwright.expect(flat.locator('dl')).to_contain_text('Undefined (zero denominator)')
                    assert 'Negative apparent attenuation' in flat.inner_text()
                    with page.expect_download() as samples:
                        gauge.get_by_role('button', name='Export samples (CSV)').click()
                    assert samples.value.path().read_text().splitlines()[1] == '0.25,8,1'
                    assert actions == [] and len(calls) == 2
                    page.remove_listener('request', observe)
                    page.locator('#explainLibrary').dispatch_event('change')
                    playwright.expect(gauge.get_by_role('spinbutton', name='Scale factor')).to_have_value('2')
                first, retry = calls
                assert [ref['id'] for ref in first['evidence'] if ref.get('relation') == 'selected subsection'] == [method_id]
                assert first['review_questions'] == [question]
                assert retry['evidence'] == first['evidence'] and retry['review_questions'] == first['review_questions']
                assert article.locator("table tbody td").first.inner_text() == "Initial"
                assert article.locator("h2").inner_text() == "Scale" and article.locator("pre code").first.inner_text().strip() == "$not_math$"
                def check_python_actions():
                    export=article.get_by_role('button',name='Export .py',exact=True)
                    assert export.count()==1
                    with page.expect_download() as downloaded:
                        export.press('Enter')
                    assert downloaded.value.suggested_filename.endswith('-1.py')
                    assert downloaded.value.path().read_bytes()==snippet.encode()
                    page.evaluate("Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>window.copiedPython=text}})")
                    article.get_by_role('button',name='Copy Python').click()
                    assert page.evaluate('window.copiedPython')==snippet
                check_python_actions()
                assert article.locator("img, a, b, script").count() == 0 and "$5" in article.inner_text()
                citation=article.get_by_role('button', name='[S1]', exact=True).first
                citation.hover()
                playwright.expect(tooltip.locator('math').first).to_be_visible()
                citation.click()
                playwright.expect(page.locator('#explainStatus')).to_contain_text('Unsaved draft')
                assert '[S99] (unresolved source reference)' in article.inner_text()
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.locator("#explainReader").evaluate("node => node.scrollWidth <= node.clientWidth + 1")
                with page.expect_download() as downloaded:
                    page.locator("#explainExport").click()
                exported = downloaded.value.path().read_text()
                assert "\\begin{aligned}" in exported and "SHA-256" in exported and "Unsaved manuscript" not in exported
                if structured:
                    assert 'Analytic: reciprocal' in exported and '2.0 | 0.5' in exported and 'Ratio -> <a>Map</a>' in exported
                    assert 'r_new = alpha*r' in exported and '497.5165%' in exported
                if not structured:
                    page.get_by_text('Whole-thesis learning path',exact=True).click()
                    page.locator('#explainStepList').get_by_role('button',name='Theory',exact=True).press('Enter')
                    playwright.expect(page.locator('#explainModel')).to_contain_text('estimated input tokens')
                    playwright.expect(page.locator('#explainPath')).to_contain_text('theory.tex')
                    assert len(calls)==2
                page.locator("#explainClose").click()
                playwright.expect(page.locator('#navExplain')).to_be_visible()
                page.locator('#narrowSource').click()
                assert editor.input_value() == "Unsaved manuscript edit"
                assert editor.evaluate("node => [node.selectionStart,node.selectionEnd]") == [2,8]
                page.close()
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.route("https://**", lambda route: route.abort())
                page.route("**/api/llm_status", lambda route: route.fulfill(json={"online": True, "config": {"model": "offline-fixture"}}))
                page.goto(url)
                article = page.locator("#explainArticle")
                page.get_by_role('button', name='AI Review', exact=True).first.click()
                page.locator("#navExplain").click()
                page.locator("#explainLibrary option").nth(1).wait_for(state="attached")
                if not structured:
                    previous=page.locator('#explainRecent').get_by_role('button',name=question['question'],exact=True)
                    previous.press('Enter')
                    playwright.expect(page.locator('#explainQuestionLabel')).to_have_text('Follow-up question')
                    playwright.expect(page.locator('#explainGenerate')).to_be_disabled()
                    assert len(calls)==2
                    page.locator('#explainLibrary').select_option(value='')
                    page.locator('#explainMap > summary').click()
                    page.get_by_text('Contains subsections (2)',exact=True).click()
                    page.get_by_role('checkbox',name='Method A',exact=False).check()
                    page.get_by_role('checkbox',name=question['question']).check()
                    page.locator('#explainGenerate').click()
                    reuse=page.get_by_role('button',name='Open saved answer',exact=True)
                    playwright.expect(reuse).to_be_focused()
                    playwright.expect(page.locator('#explainGenerate')).to_be_hidden()
                    playwright.expect(page.locator('#explainDiagnostics summary')).to_be_visible()
                    reuse.press('Enter')
                    playwright.expect(article.locator('math')).to_have_count(2)
                    assert len(calls)==2
                page.locator("#explainLibrary").select_option(index=1)
                playwright.expect(article.locator("math")).to_have_count(4 if structured else 2)
                if structured:
                    assert article.locator('[data-component="curve"] svg').is_visible()
                symbols = page.locator('#explainSymbols')
                symbols.get_by_text('s | Method A', exact=True).click()
                playwright.expect(symbols).to_contain_text('distance', use_inner_text=True)
                playwright.expect(symbols).not_to_contain_text('noise')
                assert len(calls) == 2 and tex.read_bytes() == original
                page.set_viewport_size({'width':1440,'height':900})
                page.locator('#studioCompanionTabs').get_by_role('button', name='Context').click()
                page.get_by_role('button', name='Explain with this passage').first.click()
                playwright.expect(page.locator('#explainBranches [data-related]:checked')).to_have_count(1)
                page.locator('#explainGenerate').click()
                playwright.expect(page.locator('#explainModel')).to_contain_text('estimated input tokens')
                playwright.expect(page.locator('#explainSourceLinks button').first).to_have_text('[S1]')
                playwright.expect(page.locator('#explainSourceText pre')).not_to_be_visible()
                page.locator('#explainSourceText summary').click()
                playwright.expect(page.locator('#explainSourceText pre')).to_contain_text('synthetic experiment')
                assert len(calls) == 2
                if structured:
                    assert page.evaluate('currentFile') == 'main.tex'
                    page.locator('#explainSourceLinks button[title*="theory.tex"]').first.press('Enter')
                    playwright.expect(page.locator('#fileSelect')).to_have_value('theory.tex')
                    playwright.expect(page.get_by_text('Switched to theory.tex',exact=False).last).to_be_visible()
                    assert 'synthetic experiment' in page.evaluate('getActiveBlock().content')
                    assert len(calls) == 2 and tex.read_bytes() == original
                if not structured:
                    page.get_by_text('Whole-thesis learning path',exact=True).click()
                    step=page.locator('#explainStepList').get_by_role('button',name='Theory',exact=True)
                    step.click();playwright.expect(page.locator('#explainGenerate')).to_have_text('Generate')
                    page.locator('#explainGenerate').click();playwright.expect(article.locator('math')).to_have_count(2)
                    assert len(calls)==3
                    with page.expect_response(lambda response:response.url.endswith('/api/explain') and response.request.post_data_json['action']=='get'):
                        step.click()
                    playwright.expect(page.locator('#explainStatus')).to_contain_text('Completed')
                    assert len(calls)==3 and tex.read_bytes()==original
                    page.locator('#explainLibrary').select_option(value='')
                    page.locator('#explainFormat').select_option('tex')
                    page.locator('#explainGenerate').click()
                    playwright.expect(page.locator('#explainModel')).to_contain_text('LaTeX for insertion after')
                    page.locator('#explainGenerate').click()
                    playwright.expect(article.locator('strong').first).to_have_text('Attenuation.')
                    playwright.expect(article.locator('math')).to_have_count(2)
                    tex_citation=article.get_by_role('button',name='[S1]',exact=True)
                    tex_citation.hover()
                    playwright.expect(page.get_by_role('tooltip')).to_contain_text('[S1]')
                    check_python_actions()
                    assert article.locator('math mi').first.text_content()=='A'
                    page.evaluate("Object.defineProperty(navigator,'share',{value:async data=>window.sharedAnswer=data})")
                    page.get_by_role('button',name='Share answer').click()
                    with page.expect_download() as downloaded:
                        page.get_by_role('button',name='Export LaTeX').click()
                    assert downloaded.value.suggested_filename.endswith('.tex')
                    fragment=downloaded.value.path().read_text()
                    assert '% Suggested insertion after main.tex:' in fragment and '\n% [S1]\n' in fragment
                    shared=page.evaluate('window.sharedAnswer'); assert set(shared)=={'text'} and fragment.endswith(shared['text']+'\n')
                    assert 'Unsaved manuscript edit' not in fragment and len(calls)==4 and tex.read_bytes()==original
                    page.locator('#explainClose').click()
                    page.locator('#studioRail [title=Review]').click()
                    discussion=page.locator('#discussionReader')
                    playwright.expect(discussion.locator('#explainFormat')).to_have_value('tex')
                    discussion.locator('#explainQuestion').fill('How is the section organised?')
                    discussion.locator('#explainQuestionFocus').uncheck()
                    discussion.locator('#explainGenerate').click()
                    playwright.expect(discussion.locator('#explainModel')).to_contain_text('LaTeX for insertion after')
                    discussion.locator('#explainGenerate').click()
                    playwright.expect(discussion.locator('#explainArticle math')).to_have_count(2)
                    playwright.expect(discussion.get_by_role('button',name='Export LaTeX')).to_be_enabled()
                browser.close()
        finally:
            server.shutdown()
            thread.join()