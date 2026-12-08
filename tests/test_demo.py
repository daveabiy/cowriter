"""Compile the trusted example sources in temporary workspaces."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from cowriter.parser.resolver import build_document_graph


DEMO = Path(__file__).resolve().parents[1] / "demo"


def test_starter_links_and_bibliography_resolve():
    graph = build_document_graph(DEMO / "main.tex")
    assert len({block.file for block in graph.blocks.values()}) == 5
    assert graph.references
    assert graph.citations
    assert not graph.diagnostics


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
