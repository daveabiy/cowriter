"""Reusing LaTeX templates without modifying the original manuscript."""
import io
from pathlib import Path
import shutil
import subprocess
import zipfile

import pytest

from cowriter.academic_templates import apply_template, import_template, registry_entries

BODY = b"""\\begin{document}
\\section{Experiment}\\label{sec:experiment}
Measured value: \\(x=2.15\\). See Section~\\ref{sec:experiment}.
\\input{methods}
\\end{document}
"""


def archive(files):
    handle = io.BytesIO()
    with zipfile.ZipFile(handle, "w") as packed:
        for path, content in files.items():
            packed.writestr(path, content)
    return handle.getvalue()


def manuscript(path):
    path.mkdir()
    original = b"% heading\r\n\\documentclass[11pt]{article}\r\n\\usepackage{amsmath}\r\n" + BODY
    (path / "main.tex").write_bytes(original)
    (path / "methods.tex").write_text("The sample included 20 observations.")
    return original


@pytest.mark.skipif(not shutil.which("pdflatex"), reason="requires pdflatex")
@pytest.mark.parametrize("columns", ["one", "two"])
def test_generic_template_copies_and_compiles_manuscript(tmp_path, columns):
    original = manuscript(tmp_path / "source")
    result = apply_template(tmp_path / "registry", tmp_path / "projects", "generic-report",
                            columns=columns, source=tmp_path / "source")
    copy = Path(result["project_path"])
    content = (copy / "main.tex").read_bytes()
    assert f"\\documentclass[{columns}column]{{report}}".encode() in content
    assert content.endswith(BODY)
    assert (tmp_path / "source/main.tex").read_bytes() == original
    assert (copy / "methods.tex").read_bytes() == (tmp_path / "source/methods.tex").read_bytes()
    process = subprocess.run(["pdflatex", "-halt-on-error", "-interaction=nonstopmode",
                              "-no-shell-escape", "main.tex"], cwd=copy, capture_output=True, timeout=30)
    assert process.returncode == 0, process.stdout.decode(errors="replace")
    assert (copy / "main.pdf").stat().st_size


def test_imported_template_reuses_layout_and_keeps_example_content_separate(tmp_path):
    registry = tmp_path / "registry"
    template = archive({
        "kit/example.tex": r"\documentclass[11pt,twocolumn]{design}" + "\n" +
                           r"\usepackage[hidelinks]{hyperref}" + "\n" +
                           r"\begin{document} Example only.\end{document}",
        "kit/design.cls": r"\ProvidesClass{design}\LoadClass{article}",
        "kit/example.bib": "Example bibliography.",
    })
    record = import_template(registry, "publisher.zip", template, "Publisher example")
    assert registry_entries(registry)[-1] == record
    assert (registry / record["id"] / "original").read_bytes() == template
    original = manuscript(tmp_path / "source")
    result = apply_template(registry, tmp_path / "copies", record["id"],
                            columns="template", source=tmp_path / "source")
    copy = Path(result["project_path"])
    latex = (copy / "main.tex").read_bytes()
    assert latex.endswith(BODY)
    assert b"\\documentclass[11pt,twocolumn]{design}" in latex
    assert b"\\usepackage[hidelinks]{hyperref}" in latex
    assert (copy / "design.cls").is_file()
    assert not (copy / "example.tex").exists()
    assert not (copy / "example.bib").exists()
    assert (tmp_path / "source/main.tex").read_bytes() == original


def test_archive_rejects_traversal_and_ambiguous_template_roots(tmp_path):
    with pytest.raises(ValueError, match="unsafe path"):
        import_template(tmp_path, "bad.zip", archive({"../unsafe.cls": ""}), "")
    sample = r"\documentclass{article}" + "\n" + r"\begin{document} Test\end{document}"
    data = archive({"one.tex": sample, "two.tex": sample})
    with pytest.raises(ValueError, match="root path"):
        import_template(tmp_path, "roots.zip", data, "")
    assert import_template(tmp_path, "roots.zip", data, "", "two.tex")["entry"] == "two.tex"


def test_new_project_and_standalone_class_import(tmp_path):
    registry = tmp_path / "registry"
    record = import_template(registry, "layout.cls", b"\\ProvidesClass{layout}\\LoadClass{article}", "")
    result = apply_template(registry, tmp_path / "copies", record["id"],
                            columns="template", source=None)
    copy = Path(result["project_path"])
    assert b"\\documentclass{layout}" in (copy / "main.tex").read_bytes()
    assert (copy / "layout.cls").is_file()


def test_measured_pdf_template_is_reusable_without_pdf_or_manuscript(tmp_path):
    import json
    from cowriter.academic_templates import save_pdf_style

    report = tmp_path / "source-map.json"
    report.write_text(json.dumps({"page_style": [
        {"width_bp": 620, "height_bp": 800, "columns": "two"},
        {"width_bp": 620, "height_bp": 800, "columns": "two"},
        {"width_bp": 620, "height_bp": 800, "columns": "one"},
    ], "blocks": [{"text": "Source content stays separate."}]}))
    registry = tmp_path / "registry"
    record = save_pdf_style(registry, report, "Reference layout")
    result = apply_template(registry, tmp_path / "projects", record["id"],
                            columns="template", source=None)
    rendered = (Path(result["project_path"]) / "main.tex").read_text()
    assert r"\documentclass[twocolumn]{article}" in rendered
    assert r"\usepackage[paperwidth=620.00bp,paperheight=800.00bp]{geometry}" in rendered
    assert "Source content stays separate." not in rendered
