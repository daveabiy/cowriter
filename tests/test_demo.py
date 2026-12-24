"""Compile the trusted example sources in temporary workspaces."""
import re
import shutil
import subprocess
import struct
from pathlib import Path

import pytest

from cowriter.parser.resolver import build_document_graph


DEMO = Path(__file__).resolve().parents[1] / "demo"


def test_local_figure_resolves_beside_source_without_ai_or_tex(monkeypatch, tmp_path):
    import server

    monkeypatch.setattr(server, "THESIS_ROOT", tmp_path)
    (tmp_path / "chapter").mkdir()
    (tmp_path / "chapter/main.tex").write_text("Figure source.")
    (tmp_path / "chapter/plot.png").write_bytes(b"fixture")
    monkeypatch.setattr(server, "run_pdflatex_isolated", lambda *args, **kwargs: pytest.fail("Raster image must not compile"))
    result = server.render_figure_preview("chapter/main.tex", r"\begin{figure}\includegraphics{plot}\caption{Local}\end{figure}")
    assert result["preview_url"] == "/api/figure/chapter/plot.png"
    (tmp_path / "chapter/second.png").write_bytes(b"fixture")
    result = server.render_figure_preview("chapter/main.tex", r"\begin{figure}\includegraphics{plot}\includegraphics{second}\caption{Two panels}\end{figure}")
    assert [panel["path"] for panel in result["panels"]] == ["chapter/plot.png", "chapter/second.png"]
    assert result["preview_url"] == result["panels"][0]["url"]
    with pytest.raises(ValueError, match="complete figure"):
        server.render_figure_preview("chapter/main.tex", r"\begin{figure}Unfinished")


def test_picture_figure_has_local_cropped_preview(monkeypatch, tmp_path):
    import server
    from cowriter.latex_env import probe_compile_sandbox

    available, message = probe_compile_sandbox()
    if not available or not all(map(shutil.which, ("pdflatex", "pdftoppm"))):
        pytest.skip(f"Requires TeX, Poppler and bubblewrap. {message}")
    monkeypatch.setattr(server, "THESIS_ROOT", DEMO)
    monkeypatch.setattr(server, "BUILD_DIR", tmp_path / "build")
    monkeypatch.setattr(server, "FIG_PREVIEW_DIR", tmp_path / "figures")
    monkeypatch.delenv("COWRITER_TRUSTED_COMPILE", raising=False)
    source = (DEMO / "ch2_Body/main.tex").read_text()
    picture = source.index(r"\begin{picture}")
    figure = source[source.rfind(r"\begin{figure}", 0, picture):source.index(r"\end{figure}", picture) + len(r"\end{figure}")]
    result = server.render_figure_preview("ch2_Body/main.tex", figure)
    assert result["ok"], result
    png = (server.FIG_PREVIEW_DIR / result["preview_url"].rsplit("/", 1)[-1]).read_bytes()
    assert png.startswith(b"\x89PNG")
    width, height = struct.unpack(">II", png[16:24])
    assert width == 1600 and 100 < height < 650, (width, height)
    assert (DEMO / "ch2_Body/main.tex").read_text() == source


def test_starter_links_and_bibliography_resolve():
    graph = build_document_graph(DEMO / "main.tex")
    assert len({block.file for block in graph.blocks.values()}) == 5
    assert graph.references
    assert graph.citations
    assert not graph.diagnostics


def test_document_targets_follow_includes_not_duplicate_basenames(monkeypatch, tmp_path):
    import server

    monkeypatch.setattr(server, "THESIS_ROOT", tmp_path)
    for folder in ("first", "second"):
        chapter = tmp_path / folder
        chapter.mkdir()
        (chapter / "main.tex").write_text(r"\section{" + folder + "} Text.")
    (tmp_path / "main.tex").write_text(
        r"\documentclass{article}\begin{document}\input{first/main}\input{second/main}\end{document}"
    )
    (tmp_path / "unrelated.tex").write_text(
        r"\documentclass{article}\begin{document}Unrelated.\end{document}"
    )
    for folder in ("first", "second"):
        assert server.document_compile_target(f"{folder}/main.tex") == "main.tex"
    assert server.document_compile_target("unrelated.tex") == "unrelated.tex"
    info = server.manuscript_file_info("main.tex")
    assert [link["file"] for link in info["includes"]] == ["first/main.tex", "second/main.tex"]
    assert server.manuscript_file_info("second/main.tex")["label"] == "second"


def test_nested_document_keeps_its_own_compile_root(monkeypatch, tmp_path):
    import server

    monkeypatch.setattr(server, "THESIS_ROOT", tmp_path)
    nested = tmp_path / "paper"
    nested.mkdir()
    (nested / "main.tex").write_text(
        r"\documentclass{article}\begin{document}\input{body}\end{document}"
    )
    (nested / "body.tex").write_text("Nested manuscript.")
    (tmp_path / "main.tex").write_text(
        r"\documentclass{article}\begin{document}Different document.\end{document}"
    )
    assert server.document_compile_target("paper/body.tex") == "paper/main.tex"
    assert server.document_compile_target("paper/main.tex") == "paper/main.tex"


@pytest.mark.skipif(not all(map(shutil.which, ("pdflatex", "bibtex"))),
                    reason="requires TeX Live with pdflatex and BibTeX")
@pytest.mark.parametrize("project", (".", "examples/research", "examples/advanced"))
def test_demo_compiles(project, tmp_path):
    source = DEMO / project
    work = tmp_path / "paper"
    shutil.copytree(source, work, ignore=shutil.ignore_patterns("examples"))

    tex = ["pdflatex", "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
    for cmd in (tex, ["bibtex", "main"], tex, tex):
        result = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr

    assert (work / "main.pdf").read_bytes().startswith(b"%PDF-")
    assert "\\bibitem" in (work / "main.bbl").read_text()
    assert not re.search(r"(undefined (references|citations)|(?:Reference|Citation).+undefined)",
                         (work / "main.log").read_text())


def test_research_fragment_compiles_with_parent_notation(monkeypatch, tmp_path):
    import server
    from cowriter.latex_env import probe_compile_sandbox

    available, message = probe_compile_sandbox()
    if not available or not all(map(shutil.which, ("pdflatex", "bibtex"))):
        pytest.skip(f"Requires pdflatex, BibTeX, and bubblewrap. {message}")
    monkeypatch.setattr(server, "THESIS_ROOT", DEMO)
    monkeypatch.setattr(server, "BUILD_DIR", tmp_path / "build")
    monkeypatch.delenv("COWRITER_TRUSTED_COMPILE", raising=False)

    source = "examples/research/sections/methods.tex"
    result = server.run_pdflatex_isolated("section", source)
    assert result["success"], result["log"]
    assert result["source_file"] == source
    bibliography = (server.BUILD_DIR / "section_preview.bbl").read_text()
    assert re.search(r"\\bibitem(?:\[[^]]*\])?\{hoerl1970\}", bibliography)
