"""Reconstruct real PDFs without giving the extractor the original LaTeX."""
import json
from pathlib import Path
import shutil
import subprocess
import threading

import pytest

from cowriter.pdf_import.extract import Extractor, Page, Region
from cowriter.pdf_import.pipeline import convert, selected_pages
from cowriter.pdf_import.reconstruct import reading_order

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("pdflatex", "pdfinfo", "pdftotext", "pdftoppm", "pdfimages", "prlimit")
requires_pdf_tools = pytest.mark.skipif(not all(shutil.which(x) for x in TOOLS), reason="requires TeX Live, Poppler and util-linux")


def compile_tex(root):
    result = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error",
                             "-no-shell-escape", "main.tex"], cwd=root, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout.decode(errors="replace")
    return root / "main.pdf"


def test_selection_and_reading_order():
    assert selected_pages("2-4, 1, 3", 5) == [1, 2, 3, 4]
    with pytest.raises(ValueError):
        selected_pages("2-6", 5)
    regions = [
        Region("Heading", (20, 10, 570, 40), 30),
        Region("Right first", (320, 70, 570, 90), 20),
        Region("Left second", (20, 100, 280, 150), 20),
        Region("Left first", (20, 60, 280, 95), 20),
    ]
    blocks, columns = reading_order(Page(1, 600, 800, regions))
    assert columns
    assert [r.text for r in blocks] == ["Heading", "Left first", "Left second", "Right first"]


@requires_pdf_tools
@pytest.mark.parametrize("demo", ["demo", "demo/examples/advanced", "demo/examples/research"])
def test_demo_round_trip(tmp_path, demo):
    authoring = tmp_path / "authoring"
    shutil.copytree(ROOT / demo, authoring)
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    shutil.copyfile(compile_tex(authoring), incoming / "source.pdf")
    columns = "two" if demo.endswith("/advanced") else "one"
    report = convert(incoming, title="Reconstructed", columns=columns, trusted=True)
    assert report["columns"] == columns
    generated = incoming / "project"
    main_tex = (generated / "main.tex").read_text()
    assert (r"\documentclass[twocolumn]{article}" in main_tex) == (columns == "two")
    if columns == "two":
        assert any(r"\begin{figure*}" in page.read_text() for page in (generated / "sections").glob("*.tex"))
    assert report["editable_blocks"] > 0
    assert all(block["page"] > 0 and len(block["bounds"]) == 4 for block in report["blocks"])
    assert json.loads((generated / "source-map.json").read_text()) == json.loads(json.dumps(report))
    page = generated / "sections/page-001.tex"
    page.write_text(page.read_text() + "\nAn additional paragraph added after import.\n")
    output = compile_tex(generated)
    text = subprocess.check_output(["pdftotext", str(output), "-"], text=True)
    assert "An additional paragraph added after import." in text
    print(f"{demo}: {len(report['selected_pages'])} pages, {report['editable_blocks']} editable blocks, "
          f"{report['visually_preserved_pages']} page images; generated LaTeX compiled after editing")


@requires_pdf_tools
def test_layout_preserves_selected_page_as_an_image(tmp_path):
    authoring = tmp_path / "authoring"
    authoring.mkdir()
    (authoring / "main.tex").write_text(r"""\documentclass{article}
\begin{document}
First page
\newpage
Second page
\end{document}
""")
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    shutil.copyfile(compile_tex(authoring), incoming / "source.pdf")
    report = convert(incoming, title="", mode="layout", selection="2", columns="two", trusted=True)
    assert report["columns"] == "one"
    assert report["editable_blocks"] == 0
    assert report["selected_pages"] == [2]
    assert (incoming / "project/assets/page-002.png").read_bytes().startswith(b"\x89PNG")
    assert compile_tex(incoming / "project").is_file()


@requires_pdf_tools
def test_malformed_pdf_fails_before_writing_project(tmp_path):
    (tmp_path / "source.pdf").write_bytes(b"%PDF-1.6\ninvalid")
    with pytest.raises(ValueError, match="could not read"):
        Extractor(tmp_path, trusted=True).inspect()
    assert not (tmp_path / "project").exists()


@pytest.fixture
def layout_pdf(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    source = tmp_path / "source.pdf"
    with pdf.open() as doc:
        page = doc.new_page()
        page.draw_rect((30, 30, 500, 140), fill=(.8, .9, 1))
        page.insert_text((60, 70), "Original sentence.\nKeep this line.", fontsize=14, color=(0, .2, .6))
        page.insert_text((60, 180), "Separate paragraph.")
        page = doc.new_page()
        page.insert_text((60, 60), "Second page.")
        doc.save(source)
    return source


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_preserve_layout_replaces_only_changed_lines(layout_pdf):
    import pymupdf as pdf

    source = layout_pdf.read_bytes()
    extractor = Extractor(layout_pdf.parent, trusted=True)
    preview = json.loads(extractor.layout([], page=1))
    block = preview["blocks"][0]
    assert block["text"] == "Original sentence.\nKeep this line."
    edit = {"page": 1, "block": 0, "text": "Revised.\nKeep this line."}
    changed = json.loads(extractor.layout([edit], page=1))
    assert changed["image"] != preview["image"]
    assert changed["blocks"] == preview["blocks"]
    data = extractor.layout([edit])
    assert layout_pdf.read_bytes() == source
    with pdf.open(stream=data) as result, pdf.open(layout_pdf) as original:
        assert len(result) == 2
        assert "Original" not in result[0].get_text()
        assert "Keep this line." in result[0].get_text()
        span = next(span for b in result[0].get_text("dict")["blocks"] for line in b["lines"]
                    for span in line["spans"] if span["text"] == "Revised.")
        assert span["origin"] == (60, 70)
        assert span["size"] == 14 and span["color"] == 0x003399
        assert span["font"] == block["font"]
        assert result[1].get_pixmap().digest == original[1].get_pixmap().digest
        for clip in [(0, 0, 595, 55), (0, 75, 595, 842), (180, 55, 595, 75)]:
            assert result[0].get_pixmap(clip=clip).digest == original[0].get_pixmap(clip=clip).digest
    with pytest.raises(ValueError, match="width"):
        extractor.layout([{**edit, "text": "This will not fit. " * 10}])
    with pytest.raises(ValueError, match="line count"):
        extractor.layout([{**edit, "text": "a\nb\nc"}])
    with pytest.raises(ValueError, match="glyphs"):
        extractor.layout([{**edit, "text": "漢"}])


@requires_pdf_tools
def test_preserve_layout_groups_typeset_words_and_exports_substitution(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    (tmp_path / "main.tex").write_text(r"""\documentclass{article}
\begin{document}
A simple example sentence that can be changed. More text follows on another
line. Word spacing may vary in real documents.
\end{document}""")
    compile_tex(tmp_path).rename(tmp_path / "source.pdf")
    extractor = Extractor(tmp_path, trusted=True)
    block = json.loads(extractor.layout([], page=1))["blocks"][0]
    assert block["text"].startswith("A simple example sentence")
    assert len(block["baselines"]) > 1
    data = extractor.layout([{"page": 1, "block": 0, "text": "New wording.", "substitute": True}])
    with pdf.open(stream=data) as edited:
        assert "New wording." in edited[0].get_text()
        assert "example" not in edited[0].get_text()


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_preserve_layout_keeps_tracking_and_word_spacing(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 70), "A sample document.", fontsize=14)
        stream = page.get_contents()[0]
        doc.update_stream(stream, doc.xref_stream(stream).replace(b"BT", b"BT 0.3 Tc 0.8 Tw"))
        doc.save(tmp_path / "source.pdf")
    data = Extractor(tmp_path, trusted=True).layout([{"page": 1, "block": 0, "text": "A better one."}])
    with pdf.open(stream=data) as edited:
        chars = edited[0].get_text("rawdict")["blocks"][0]["lines"][0]["spans"][0]["chars"]
        assert chars[1]["origin"][0] - chars[0]["bbox"][2] == pytest.approx(.3, abs=.02)
        assert chars[2]["origin"][0] - chars[1]["bbox"][2] == pytest.approx(1.1, abs=.02)


@pytest.mark.skipif(not all(shutil.which(tool) for tool in ("prlimit", "pdfinfo", "pdfimages")),
                    reason="requires util-linux and Poppler")
def test_preserve_layout_browser(layout_pdf, tmp_path, monkeypatch):
    import pymupdf as pdf
    import server as app
    playwright = pytest.importorskip("playwright.sync_api")
    root = tmp_path / "demo"
    root.mkdir()
    (root / "main.tex").write_text(r"\section{Demo} A paragraph.")
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "_DATA_BASE", tmp_path / "profile")
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setenv("COWRITER_TRUSTED_PDF_IMPORT", "1")
    with playwright.sync_playwright() as runtime, app.ThreadedHTTPServer(("127.0.0.1", 0), app.RefinerHandler) as server:
        if not Path(runtime.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        server.project_history_enabled = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = runtime.chromium.launch()
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.route("https://**", lambda route: route.abort())
            page.route("**/api/llm_status", lambda route: route.fulfill(json={"online": False}))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.locator("#projectSelectBtn").click()
            page.get_by_role("button", name="Import PDF", exact=True).click()
            page.locator("#pdfImportFile").set_input_files(layout_pdf)
            page.get_by_role("button", name="Inspect PDF").click()
            page.locator("#pdfImportMode").select_option("preserve")
            page.get_by_role("button", name="Open Preserve Layout").click()
            page.locator("#pdfSheet button").first.click()
            text = page.locator("#pdfReplacement")
            playwright.expect(text).to_have_value("Original sentence.\nKeep this line.")
            text.fill("Too long " * 15)
            page.locator("#pdfApply").click()
            playwright.expect(page.locator("#pdfLayoutStatus")).to_contain_text("width")
            playwright.expect(page.locator("#pdfExport")).to_be_disabled()
            text.fill("New.\nKeep this line.")
            page.locator("#pdfApply").click()
            page.locator("#pdfNext").click()
            playwright.expect(page.locator("#pdfPageCount")).to_have_text("2 / 2")
            page.locator("#pdfPrevious").click()
            page.locator("#pdfSheet button").first.click()
            playwright.expect(text).to_have_value("New.\nKeep this line.")
            with page.expect_download() as download:
                page.locator("#pdfExport").click()
            assert download.value.suggested_filename == "source-edited.pdf"
            with pdf.open(download.value.path()) as result:
                assert "New." in result[0].get_text()
                assert "Second page." in result[1].get_text()
            page.locator("#pdfRestore").click()
            playwright.expect(text).to_have_value("Original sentence.\nKeep this line.")
            browser.close()
        finally:
            server.shutdown()
            thread.join()
