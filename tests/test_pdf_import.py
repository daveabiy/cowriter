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
def test_export_has_longer_budget_than_preview(layout_pdf, monkeypatch):
    def slow_worker(argv, **kwargs):
        if kwargs["timeout"] < 30 or int(next(arg for arg in argv if arg.startswith("--cpu=")).split("=")[1]) < 30:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        kwargs["stdout"].write(b"%PDF-test")
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(subprocess, "run", slow_worker)
    extractor = Extractor(layout_pdf.parent, trusted=True)
    with pytest.raises(ValueError, match="timed out"):
        extractor.layout([], page=1)
    assert extractor.layout([{"page": 1, "block": 0, "text": "Edited."}]) == b"%PDF-test"
    extractor.deadline = 0
    with pytest.raises(ValueError, match="PDF export timed out"):
        extractor.layout([])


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
        extractor.layout([{**edit, "text": "This will not fit. " * 30}])
    with pytest.raises(ValueError, match="supported PDF font"):
        extractor.layout([{**edit, "font": "missing-font"}])
    with pytest.raises(ValueError, match="glyphs"):
        extractor.layout([{**edit, "text": "漢"}])


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_smart_fit_regular_default_and_original_style(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 70), "Bold label", fontname="hebo")
        doc.save(tmp_path / "source.pdf")
    extractor = Extractor(tmp_path, trusted=True)
    edit = {"page": 1, "block": 0, "text": "New label"}
    for choice, expected in [("auto", "Helvetica"), ("original", "Helvetica-Bold"),
                             ("Times-BoldItalic", "Times-BoldItalic")]:
        with pdf.open(stream=extractor.layout([{**edit, "font": choice}])) as result:
            span = result[0].get_text("dict")["blocks"][0]["lines"][0]["spans"][0]
            assert span["font"] == expected
            assert span["text"] == "New label"


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_smart_fit_grows_into_blank_space_without_crossing_frame(layout_pdf):
    import pymupdf as pdf

    extractor = Extractor(layout_pdf.parent, trusted=True)
    text = ("A longer paragraph wraps naturally without disturbing the content below it. " * 3).strip()
    edit = {"page": 1, "block": 0, "text": text}
    preview = json.loads(extractor.layout([edit], page=1))
    fit = preview["fits"]["0"]
    assert fit["size"] == 14 and fit["lines"] > 2
    assert fit["bounds"][2] < 500 and fit["bounds"][3] < 140
    with pdf.open(stream=extractor.layout([edit])) as edited, pdf.open(layout_pdf) as source:
        assert " ".join(edited[0].get_text(clip=(30, 30, 500, 140)).split()) == text
        for clip in [(0, 139, 595, 842), (499, 0, 595, 139)]:
            assert edited[0].get_pixmap(clip=clip).digest == source[0].get_pixmap(clip=clip).digest
    with pytest.raises(ValueError, match="width or height"):
        extractor.layout([{**edit, "text": text * 3}])


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_smart_fit_respects_skewed_frame_edges_not_interior(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    source = tmp_path / "source.pdf"
    with pdf.open() as doc:
        page = doc.new_page(width=400, height=300)
        page.draw_quad(pdf.Quad((20, 36), (260, 30), (20, 176), (260, 170)), width=1.5)
        page.insert_text((40, 60), "Original paragraph.", fontsize=14)
        doc.save(source)
    extractor = Extractor(tmp_path, trusted=True)
    text = "This revised paragraph can wrap inside the frame without crossing the border."
    edit = {"page": 1, "block": 0, "text": text}
    fit = json.loads(extractor.layout([edit], page=1))["fits"]["0"]
    assert fit["lines"] > 1
    assert fit["bounds"][2] < 260 and fit["bounds"][3] < 170
    with pdf.open(stream=extractor.layout([edit])) as result, pdf.open(source) as original:
        assert " ".join(result[0].get_text().split()) == text
        assert result[0].get_drawings() == original[0].get_drawings()
    with pytest.raises(ValueError, match="width or height"):
        extractor.layout([{**edit, "text": text * 5}])


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_smart_fit_joins_continuation_and_avoids_illustration(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    with pdf.open() as doc:
        page = doc.new_page(width=310, height=320)
        page.insert_text((40, 40), "Continue this line", fontsize=12)
        page.insert_text((40, 59), "into the next one.", fontsize=12)
        page.draw_line((40, 78), (260, 78))
        picture = pdf.Pixmap(pdf.csRGB, (0, 0, 100, 100), False)
        picture.clear_with(130)
        page.insert_image((160, 20, 260, 120), pixmap=picture)
        doc.save(tmp_path / "source.pdf")
    extractor = Extractor(tmp_path, trusted=True)
    edit = {"page": 1, "block": 0, "text": "A longer title with more words."}
    preview = json.loads(extractor.layout([edit], page=1))
    block, = preview["blocks"]
    assert block["text"] == "Continue this line\ninto the next one."
    fit = preview["fits"]["0"]
    assert fit["lines"] == 2 and fit["bounds"][2] < 160
    with pytest.raises(ValueError, match="width or height"):
        extractor.layout([{**edit, "text": edit["text"] * 3}])


@pytest.mark.skipif(not shutil.which("prlimit"), reason="requires util-linux")
def test_smart_fit_only_shrinks_with_permission(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    with pdf.open() as doc:
        page = doc.new_page(width=210, height=150)
        page.insert_text((36, 40), "Label.", fontsize=12)
        page.insert_text((36, 57), "Do not move.", fontsize=12)
        doc.save(tmp_path / "source.pdf")
    extractor = Extractor(tmp_path, trusted=True)
    edit = {"page": 1, "block": 0, "text": "W" * 13}
    with pytest.raises(ValueError, match="width"):
        extractor.layout([edit])
    edit["shrink"] = True
    fit = json.loads(extractor.layout([edit], page=1))["fits"]["0"]
    assert 10.8 <= fit["size"] < 12
    with pdf.open(stream=extractor.layout([edit])) as edited:
        assert edit["text"] in edited[0].get_text()
        assert "Do not move." in edited[0].get_text()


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
    data = extractor.layout([{"page": 1, "block": 0, "text": "New wording."}])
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
            font = page.locator("#pdfFont")

            def render_edit(button):
                page.locator(button).click()
                page.locator("#pdfLayoutTools:enabled").wait_for(timeout=30000)

            playwright.expect(font).to_have_value("auto")
            playwright.expect(text).to_have_value("Original sentence. Keep this line.")
            text.fill("Too long " * 60)
            render_edit("#pdfApply")
            playwright.expect(page.locator("#pdfLayoutStatus")).to_contain_text("width")
            playwright.expect(page.locator("#pdfExport")).to_be_disabled()
            font.select_option("Times-Italic")
            text.fill("Original sentence. Keep this line.")
            render_edit("#pdfApply")
            playwright.expect(page.locator("#pdfLayoutStatus")).to_contain_text("Times-Italic")
            playwright.expect(page.locator("#pdfExport")).to_be_enabled()
            font.select_option("Courier-Bold")
            replacement = "New. This longer replacement can use the free space in the paragraph without manual wrapping."
            text.fill(replacement)
            render_edit("#pdfApply")
            playwright.expect(page.locator("#pdfLayoutStatus")).to_contain_text("Courier-Bold")
            render_edit("#pdfUndo")
            playwright.expect(text).to_have_value("Original sentence. Keep this line.")
            playwright.expect(font).to_have_value("Times-Italic")
            render_edit("#pdfRedo")
            playwright.expect(text).to_have_value(replacement)
            render_edit("#pdfNext")
            playwright.expect(page.locator("#pdfPageCount")).to_have_text("2 / 2")
            render_edit("#pdfPrevious")
            page.locator("#pdfSheet button").first.click()
            playwright.expect(text).to_have_value(replacement)
            playwright.expect(font).to_have_value("Courier-Bold")
            link = page.locator("#pdfCopyLink")
            link.evaluate("a => a.addEventListener('click', e => e.preventDefault(), {once:true})")
            render_edit("#pdfExport")
            playwright.expect(link).to_be_visible()
            with page.expect_download() as download:
                link.click()
            assert download.value.suggested_filename == "source-edited.pdf"
            with pdf.open(download.value.path()) as result:
                assert replacement in " ".join(result[0].get_text().split())
                assert any(span["font"] == "Courier-Bold" for block in result[0].get_text("dict")["blocks"]
                           for line in block["lines"] for span in line["spans"] if "New." in span["text"])
                assert "Second page." in result[1].get_text()
            render_edit("#pdfRestore")
            playwright.expect(link).to_be_hidden()
            playwright.expect(text).to_have_value("Original sentence. Keep this line.")
            playwright.expect(font).to_have_value("auto")
            browser.close()
        finally:
            server.shutdown()
            thread.join()
