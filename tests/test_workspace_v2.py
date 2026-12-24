"""Offline workspace checks. Browser audio and provider responses are synthetic."""
from pathlib import Path
import threading
import pytest

import server as app
from test_agent_environment import manuscript

real_grouping = app.get_grouping_mode


def test_workspace(manuscript, monkeypatch, tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    monkeypatch.setattr(app, "get_grouping_mode", real_grouping)
    manuscript.write_text(manuscript.read_text().replace(r"\end{document}", r"""
\begin{table}[htbp]
\centering\small
\begin{tabularx}{\linewidth}{lX}
\multicolumn{2}{c}{Measurements}\\
A & B\\
\end{tabularx}
\end{table}

\end{document}"""))
    nested = manuscript.parent/"chapter_one"/"sections"/"optics.tex"
    nested.parent.mkdir(parents=True)
    nested.write_text("A synthetic optics passage.")
    original = manuscript.read_bytes()
    with app.ThreadedHTTPServer(("127.0.0.1",0),app.RefinerHandler) as server:
        server.project_history_enabled = True
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with pw.sync_playwright() as runtime:
                browser = runtime.chromium.launch()
                page = browser.new_page(viewport={"width":1440,"height":920})
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror",lambda e: errors.append(str(e)))
                page.goto((Path(__file__).resolve().parents[1]/"docs/workspace-v2-prototype.html").as_uri())
                page.click("#voice")
                pw.expect(page.locator("#drawer")).to_contain_text("Explain this equation")
                page.select_option("#layouts","Writing")
                pw.expect(page.locator("#side")).to_be_hidden()
                page.route("https://**",lambda route:route.abort())
                page.route("**/api/llm_status",lambda route:route.fulfill(json={"online":True,"config":{"model":"offline-fixture"}}))
                page.add_init_script("""window.mics=0;
                  navigator.mediaDevices.getUserMedia=async()=>{mics++;
                    let closed=false;
                    return {getTracks:()=>[{stop(){if(!closed)mics--;closed=true}}]}};
                  window.MediaRecorder=class {
                    start(){this.state="recording"}
                    stop(){this.state="inactive";this.ondataavailable({data:new Blob(["synthetic"])});this.onstop()}
                  };
                  window.AudioContext=class {
                    createMediaStreamSource(){return {connect(){}}}
                    createAnalyser(){let tick=0;return {fftSize:8,getFloatTimeDomainData(a){a.fill(tick++===0?0.3:0)}}}
                    close(){return Promise.resolve()}
                  };""")
                page.goto(f"http://127.0.0.1:{server.server_port}")
                page.wait_for_function("() => typeof getActiveBlock==='function' && getActiveBlock()")
                page.wait_for_selector("#scholarGuide",state="visible")
                page.locator("#explorerFiles .outline-item").nth(2).click()
                page.screenshot(path=str(tmp_path/"research.png"))
                page.click("#scholarSearch")
                page.mouse.click(100,300)
                pw.expect(page.locator("#projectSearch")).to_be_hidden()
                page.click("#scholarSearch")
                page.press("#projectSearchQuery","Escape")
                pw.expect(page.locator("#projectSearch")).to_be_hidden()
                page.dblclick("#studioPanels button",strict=False)
                pw.expect(page.locator("#studioOutput")).to_be_hidden()
                page.click("#explorerFiles summary:text-is('chapter_one')")
                page.click("#explorerFiles summary:text-is('sections')")
                page.click("#explorerFiles button:text-is('optics.tex')")
                pw.expect(page.locator("#proseContainer")).to_contain_text("synthetic optics")
                page.click("#explorerFiles button:text-is('main.tex')")
                page.wait_for_function("() => getActiveBlock()?.file==='main.tex'")
                page.dblclick("#navNotes")
                pw.expect(page.locator("#inspectorPane")).to_be_hidden()
                page.click("#studioTabs > button:first-child")
                page.click("#writingToolsToggle")
                page.click("#quickParagraph")
                pw.expect(page.locator("#quickParagraph")).to_have_attribute("aria-pressed","true")
                page.click("#studioCommands")
                page.fill("#studioFind","hstry")
                page.keyboard.press("ArrowDown")
                page.keyboard.press("Escape")
                pw.expect(page.locator("#studioPalette")).to_be_hidden()
                page.select_option("#quickTheme","parchment")
                pw.expect(page.locator("#studioRail")).to_have_css("background-color","rgb(218, 223, 217)")
                page.select_option("#quickTheme","midnight")
                pw.expect(page.locator("#studioRail")).to_have_css("background-color","rgb(22, 28, 37)")
                page.click(".workspace-options summary")
                page.select_option("#paperInk","pine")
                page.click("#reviewProgress summary")
                page.fill("#jumpNumber",page.get_attribute("#jumpNumber","max"))
                page.press("#jumpNumber","Enter")
                pw.expect(page.locator("#dailyReviewTarget")).to_be_hidden()
                pw.expect(page.locator("#nextBlock")).to_be_hidden()
                page.click("#studioRail [title=History]")
                pw.expect(page.locator("#studioOutput")).to_contain_text("Passage opened")
                page.click("#studioMaximize")
                page.locator(".historyRow button").last.click()
                page.wait_for_function("() => activePos === 0")
                page.evaluate("()=>jumpToThesisBlock(currentFile,allBlocks.find(b=>b.content.includes('Measurements')).index)")
                table = page.locator("#proseContainer table")
                pw.expect(table.locator("td[colspan='2']")).to_have_text("Measurements")
                assert table.evaluate("""t=>{
                  const box=t.getBoundingClientRect(), parent=t.closest('#proseContainer').getBoundingClientRect();
                  return Math.abs(box.left+box.right-parent.left-parent.right)<3;
                }""")
                page.click("#studioHide")
                page.evaluate("()=>jumpToThesisBlock(currentFile,allBlocks.find(b=>b.content.includes('We compare')).index)")
                assert page.evaluate("mics") == 0
                page.click("#navNotes")
                page.fill("#userCommentInput","Private synthetic note")
                with page.expect_response(lambda response: response.url.endswith('/api/save_block')) as saved_note:
                    page.get_by_role("button",name="Save Note",exact=True).click()
                assert saved_note.value.ok, saved_note.value.text()
                page.wait_for_function("""() => getActiveBlock().comment==='Private synthetic note'""")
                page.dblclick("#manuscriptResize")
                pw.expect(page.locator("#inspectorPane")).to_be_hidden()
                page.click("#studioDiscuss")
                pw.expect(page.locator("#agentPrompt")).to_be_visible()
                assert not page.locator("#agentPanel").evaluate("el=>el.matches(':modal')")
                page.screenshot(path=str(tmp_path/"companion.png"))
                page.dblclick("#studioGrip")
                pw.expect(page.locator("#agentPanel")).to_be_hidden()
                page.click("#studioCommands")
                page.fill("#studioFind","split beside")
                page.keyboard.press("Enter")
                pw.expect(page.locator("#sourceEditor")).to_be_visible()
                page.screenshot(path=str(tmp_path/"split.png"))
                page.fill("#sourceEditor","unsaved draft")
                page.select_option("#studioLayout","Scientific review")
                page.select_option("#studioLayout","LaTeX editing")
                pw.expect(page.locator("#sourceEditor")).to_have_value("unsaved draft")
                page.evaluate("()=>onEditorInput(getActiveBlock().content)")
                page.select_option("#studioLayout","Discussion")
                page.route("**/api/voice/transcribe", lambda route:route.fulfill(json={"text":"Show changes."}))
                page.click("#studioVoice")
                pw.expect(page.locator("#studioHeading")).to_have_text("Changes")
                page.click("#studioVoice")
                assert page.evaluate("mics") == 0
                page.click("#studioDictate")
                pw.expect(page.locator("#studioSpeechState")).to_contain_text("Dictating")
                page.click("#studioDictate")
                pw.expect(page.locator("#agentPrompt")).to_have_value("Show changes.")
                page.fill("#agentPrompt","")
                page.evaluate("""() => {window.Audio=class {
                  play(){return Promise.resolve()}
                  pause(){}
                }}""")
                page.route("**/api/voice/transcribe", lambda route:route.fulfill(json={"text":"What is distance?"}))
                page.route("**/api/voice/narrate", lambda route:route.fulfill(body="synthetic",content_type="audio/wav"))
                monkeypatch.setattr(app,"call_local_llm",lambda *a,**kw:'{"answer":"A measure of separation."}')
                page.once("dialog",lambda d:d.accept())
                page.click("#studioVoice")
                pw.expect(page.locator("#studioSpeechState")).to_contain_text("Speaking")
                assert page.evaluate("mics") == 0
                page.click("#studioInterrupt")
                pw.expect(page.locator("#studioSpeechState")).to_contain_text("Listening")
                page.click("#studioMute")
                assert page.evaluate("mics") == 0
                page.click("#studioVoice")
                page.reload()
                pw.expect(page.locator("#studioLayout")).to_have_value("Discussion")
                assert page.evaluate("mics") == 0
                pw.expect(page.locator("#agentDisconnect")).to_be_hidden()
                page.click("#studioRail [title=History]")
                pw.expect(page.locator("#studioOutput")).to_contain_text("Passage note saved")
                assert not page.evaluate("""() => Object.keys(localStorage).some(k=>
                  k.startsWith('cowriter.work.v1.') && localStorage[k].includes('Private synthetic note'))""")
                page.click("#studioHide")
                page.set_viewport_size({"width":390,"height":844})
                page.screenshot(path=str(tmp_path/"narrow.png"))
                assert page.locator("#studioVoice").bounding_box()["x"] < 340
                assert not errors,errors
                assert manuscript.read_bytes()==original
                browser.close()
        finally:
            server.shutdown()


@pytest.mark.parametrize("storage_available", [True, False])
def test_passage_tabs_navigation_and_shortcuts(manuscript, monkeypatch, tmp_path, storage_available):
    pw = pytest.importorskip("playwright.sync_api")
    monkeypatch.setattr(app, "get_grouping_mode", real_grouping)
    other = manuscript.parent / "chapter_one" / "sections" / "next.tex"
    other.parent.mkdir(parents=True)
    other.write_text("A second document with a separate paragraph.\n")
    original = manuscript.read_bytes()
    with app.ThreadedHTTPServer(("127.0.0.1", 0), app.RefinerHandler) as server:
        server.project_history_enabled = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with pw.sync_playwright() as runtime:
                browser = runtime.chromium.launch()
                page = browser.new_page(viewport={"width": 1440, "height": 920})
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.route("https://**", lambda route: route.abort())
                if not storage_available:
                    page.add_init_script("Object.defineProperty(window, 'indexedDB', {get(){throw Error('Storage unavailable')}})")
                page.route("**/api/llm_status", lambda route: route.fulfill(json={"online":False,"config":{"model":"offline-fixture"}}))
                page.goto(f"http://127.0.0.1:{server.server_port}")
                page.wait_for_function("() => getActiveBlock() && window.StudioWorkspace")
                page.click("#passageNext")
                page.click("#passageNext")
                assert page.locator("#passageTabs .openPassage").count() == 1
                page.evaluate("() => jumpToThesisBlock(currentFile, allBlocks.find(b => b.content.includes('We compare')).index)")
                page.wait_for_function("() => getActiveBlock().content.includes('We compare')")
                page.click("#sectionPrevious")
                page.wait_for_function("() => getActiveBlock().section !== 'Method'")
                page.click("#sectionNext")
                page.wait_for_function("() => getActiveBlock().content.includes('We compare')")
                page.click("#navSource")
                first = page.locator("#sourceEditor").input_value() + "\nFirst unsaved edit."
                page.locator("#sourceEditor").fill(first)
                page.click("#passageNext")
                page.wait_for_function("() => !getActiveBlock().content.includes('We compare')")
                second = page.locator("#sourceEditor").input_value() + "\nSecond unsaved edit."
                page.locator("#sourceEditor").fill(second)
                tabs = page.locator("#passageTabs .openPassage")
                assert tabs.count() >= 2
                page.locator("#passageTabs button[title*='main.tex']").filter(has_text="Method").click()
                pw.expect(page.locator("#sourceEditor")).to_have_value(first)
                page.click("#passageNext")
                pw.expect(page.locator("#sourceEditor")).to_have_value(second)
                page.click("#sectionNext")
                page.wait_for_function("() => currentFile.endsWith('next.tex')")
                page.click("#sectionPrevious")
                page.wait_for_function("() => currentFile==='main.tex'")
                page.locator("#passageTabs button[title*='main.tex']").filter(has_text="Method").click()
                pw.expect(page.locator("#sourceEditor")).to_have_value(first)
                page.keyboard.press("Control+Shift+Period")
                page.wait_for_function("() => !getActiveBlock().content.includes('We compare')")
                pw.expect(page.locator("#sourceEditor")).to_have_value(second)
                page.keyboard.press("Control+Shift+Comma")
                pw.expect(page.locator("#sourceEditor")).to_have_value(first)
                page.keyboard.press("Control+o")
                pw.expect(page.locator("#projectModal")).to_be_visible()
                page.keyboard.press("Escape")
                pw.expect(page.locator("#projectModal")).to_be_hidden()
                assert manuscript.read_bytes() == original
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
