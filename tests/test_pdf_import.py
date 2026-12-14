"""Reconstruct real PDFs without giving the extractor the original LaTeX."""
import json
from pathlib import Path
import shutil
import subprocess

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
