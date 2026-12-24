"""Offline agent integration with a disposable manuscript and a simulated site-tool host."""
import threading
import json

import pytest

import server as app


@pytest.fixture
def manuscript(tmp_path, monkeypatch):
    root = tmp_path / "synthetic"
    root.mkdir()
    paper = root / "main.tex"
    paper.write_text(r"""\documentclass{book}
\begin{document}
\chapter{Chapter 2}
$s$ denotes distance. See \cite{demo}.

\chapter{Method}
We compare $s$ and $t$ in the model \cite{demo}.

\chapter{Distractor}
$s$ denotes noise.
\end{document}
""")
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "state.json")
    backups = tmp_path / "backups"
    backups.mkdir()
    monkeypatch.setattr(app, "BACKUP_DIR", backups)
    monkeypatch.setattr(app, "get_grouping_mode", lambda *args: "eagle")
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider":"local_vllm","model":"offline-fixture"})
    monkeypatch.setattr(app, "_thesis_review_run", None)
    monkeypatch.setattr(app, "call_local_llm", lambda *a, **k: pytest.fail("unexpected model call"))
    return paper


def test_read_contract(manuscript):
    b = next(b for b in app.parse_tex_into_blocks("main.tex", {}) if "We compare" in b["content"])
    body = dict(project=app.repository_id(), file=b["file"], block=b["id"], hash=b["content_hash"])
    def read(**args):
        return app.agent_observation({**body, "tool":"validate", **args})
    assert read(project="old") == {"error":"PROJECT_CHANGED"}
    assert read(hash="old") == {"error":"SOURCE_CHANGED"}
    assert read(file="../other.tex") == {"error":"PASSAGE_NOT_FOUND"}
    assert read(tool="resolve", passage_id="unknown") == {"error":"SOURCE_CHANGED"}
    for args in [dict(tool="delete"),dict(tool="search_context",query="x",limit=500),
                 dict(tool="inspect_definitions",lines=[-1,2])]:
        with pytest.raises(ValueError):
            read(**args)
    assert read(tool="structure")["headings"]
    definitions = read(tool="inspect_definitions",lines=[7,7])
    assert "t" in definitions["unresolved"]
    assert any("distance" in m["meaning"] for m in definitions["matches"])
    assert all(m["reason"] == "comparison only" for m in definitions["matches"] if "noise" in m["meaning"])
    assert read(tool="inspect_citations",lines=[7,7])["citations"][0]["key"] == "demo"


def test_site_tools(manuscript, monkeypatch):
    pw = pytest.importorskip("playwright.sync_api")
    original = manuscript.read_bytes()
    def worker(run, *args):
        run.update(running=False, phase="Completed")
    monkeypatch.setattr(app,"_run_thesis_review",worker)
    with app.ThreadedHTTPServer(("127.0.0.1",0),app.RefinerHandler) as server:
        server.project_history_enabled = True
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with pw.sync_playwright() as runtime:
                browser = runtime.chromium.launch()
                page = browser.new_page(viewport={"width":1440,"height":900})
                page.set_default_timeout(4000)
                errors = []
                page.on("pageerror",lambda e: errors.append(str(e)))
                page.route("https://**", lambda route: route.abort())
                page.route("**/api/llm_status", lambda route: route.fulfill(json={"online":True,"config":{"model":"offline-fixture"}}))
                page.add_init_script("""window.tools = new Map();
                  Object.defineProperty(window,'toolManager',{value:{registerTool(t,{signal}){
                    window.tools.set(t.name,t);
                    signal.addEventListener('abort',()=>window.tools.delete(t.name));
                  }}})""")
                page.goto(f"http://127.0.0.1:{server.server_port}")
                page.wait_for_function("() => typeof allBlocks !== 'undefined' && allBlocks.some(b => b.content.includes('We compare'))")
                page.evaluate("() => jumpToThesisBlock(currentFile,allBlocks.find(b => b.content.includes('We compare')).index)")
                page.click("#navSource")
                editor = page.locator("#sourceEditor")
                editor.wait_for()
                assert page.evaluate("tools.size") == 0
                def select():
                    editor.evaluate("""e=>{const i=e.value.indexOf('We compare');
                      if(i<0) throw Error(e.value);e.setSelectionRange(i,e.value.indexOf('.',i)+1)}""")
                def enable(level):
                    page.click("#toolsBtn")
                    page.click("#navAgent")
                    page.select_option("#agentScope",str(level))
                    page.click("#agentConnect")
                    page.wait_for_function(f"() => tools.size === {2 if level == 1 else 12}")
                    page.click("#agentClose")
                def raw(name, **args):
                    return page.evaluate("([name,args])=>tools.get(name).execute(args)",[name,args])
                def call(name, **args):
                    result = raw(name,**args)
                    assert result["ok"],result
                    return result["data"]
                select()
                enable(1)
                assert page.evaluate("tools.size") == 2
                assert call("get_active_passage")["text"].startswith("We compare")
                page.evaluate("window.oldTool=tools.get('get_active_passage')")
                page.click("#agentIndicator")
                page.click("#agentDisconnect")
                page.click("#agentClose")
                assert not page.evaluate("oldTool.execute({})")["ok"]
                select()
                enable(3)
                assert len(call("get_workspace_state")["tools"]) == 12
                assert call("get_document_structure")["headings"]
                assert not raw("search_context",query="distance",path="/tmp")["ok"]
                ref = call("search_context",query="distance")["matches"][0]
                assert "t" in call("inspect_definitions")["unresolved"]
                assert call("inspect_citations")["citations"][0]["key"] == "demo"
                assert call("get_review_findings")["questions"] == []
                page.once("dialog",lambda d:d.dismiss())
                assert raw("create_review_task")["error"]["code"] == "APPROVAL_REQUIRED"
                page.once("dialog",lambda d:d.accept())
                task = call("create_review_task")
                assert call("get_task_status",task_id=task["task_id"])["phase"] == "Completed"
                passage = call("get_active_passage")
                args = dict(passage_id=passage["passage_id"],replacement="Check $s$.",rationale="<b>Check evidence</b>",
                            evidence_refs=[ref["passage_id"]])
                first = call("propose_revision",**args)
                page.click("#agentIndicator")
                assert page.locator("#agentProposals b").count() == 0
                page.get_by_role("button",name="Reject",exact=True).click()
                page.click("#agentClose")
                assert call("get_proposal_outcome",proposal_id=first["proposal_id"])["status"] == "rejected"
                stale = call("propose_revision",**args)
                manuscript.write_bytes(original.replace(b"We compare", b"We now compare"))
                assert call("get_proposal_outcome",proposal_id=stale["proposal_id"])["status"] == "stale"
                assert raw("propose_revision",**args)["error"]["code"] == "SOURCE_CHANGED"
                manuscript.write_bytes(original)
                page.evaluate("""() => {const e=document.getElementById('passageAutosave');
                  if(!e.checked) e.click()}""")
                accepted = call("propose_revision",**args)
                page.click("#agentIndicator")
                page.get_by_role("button",name="Accept into draft",exact=True).last.click()
                page.wait_for_function("() => draftContent.includes('Check $s$.')")
                assert call("get_proposal_outcome",proposal_id=accepted["proposal_id"])["status"] == "accepted_into_draft"
                assert raw("navigate_to_passage",passage_id=ref["passage_id"])["error"]["code"] == "NAVIGATION_BLOCKED"
                page.wait_for_timeout(3800)  # exceed the editor's 3.5s autosave interval
                assert manuscript.read_bytes() == original
                page.evaluate("() => onEditorInput(getActiveBlock().content)")
                assert call("navigate_to_passage",passage_id=ref["passage_id"])["located"]
                assert manuscript.read_bytes() == original
                page.click("#agentIndicator")
                page.click("#agentDisconnect")
                page.select_option("#agentMode","manual")
                page.click("#agentConnect")
                page.locator("#agentPrompt").fill('{"name":"get_workspace_state","args":{}}')
                page.click("#agentAsk")
                pw.expect(page.locator("#agentMessages")).to_contain_text('"direct_write":false')
                page.click("#agentDisconnect")
                packets = []
                def model(messages, **kwargs):
                    packet = json.loads(messages[-1]["content"])
                    packets.append(packet)
                    if len(packets) == 1:
                        return json.dumps({"calls":[{"name":"get_active_passage","args":{}}]})
                    return json.dumps({"answer":"Synthetic response"})
                monkeypatch.setattr(app,"call_local_llm",model)
                page.select_option("#agentMode","chat")
                page.click("#agentConnect")
                page.locator("#agentPrompt").fill("Read this passage")
                page.once("dialog",lambda d:d.dismiss())
                page.click("#agentAsk")
                assert not packets
                page.once("dialog",lambda d:d.accept())
                page.click("#agentAsk")
                pw.expect(page.locator("#agentMessages")).to_contain_text("Synthetic response")
                assert len(packets) == 2 and "distance" in packets[1]["observations"][0]["result"]["data"]["text"]
                page.locator("#agentPrompt").fill("And now?")
                page.once("dialog",lambda d:d.accept())
                page.click("#agentAsk")
                pw.expect(page.locator("#agentAsk")).to_be_enabled()
                assert packets[-1]["history"][0]["answer"] == "Synthetic response"
                assert page.evaluate("tools.size") == 0
                page.evaluate("window.CowriterAgent.setProject(null)")
                assert page.locator("#agentMessages").text_content() == ""
                assert page.evaluate("tools.size") == 0
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()
