import base64
import json
import struct
import tempfile
import shutil
import subprocess
import unittest
import zlib
from pathlib import Path

from cowriter.notebook_to_latex import convert_notebook


def _png() -> str:
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"\x00\xff\x00\x00\xff"
    content = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 1, 1, 8, 6, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return base64.b64encode(content).decode("ascii")


def _notebook():
    png = _png()
    return {
        "nbformat": 4,
        "metadata": {},
        "cells": [
            {"cell_type": "markdown", "id": "intro", "source": [
                "# Reconstruction Notes\n",
                "\n",
                "The estimate uses 95% of the samples.\n",
                "\n",
                "$$x_i = \\alpha_i$$\n",
                "\n",
                "The second paragraph remains in its place.\n",
                "\n",
                "The phase result appears in Figure~\\ref{fig:phase-reconstruction}.\n",
                "\n",
                "![micrograph](assets/picture.png \"Photomicrograph\") {#fig:micrograph}\n",
                "\n",
                '<img src="assets/picture.png" alt="HTML image">\n',
            ]},
            {"cell_type": "markdown", "id": "attachment-cell", "source": "![attached image](attachment:attached.png)", "attachments": {"attached.png": {"image/png": png}}},
            {"cell_type": "code", "id": "plot-cell", "source": "# phase reconstruction\nplot_results()\n", "outputs": [
                {"output_type": "display_data", "id": "phase-a", "data": {"image/png": png}},
                {"output_type": "display_data", "id": "phase-b", "data": {"image/png": png}},
                {"output_type": "stream", "id": "progress", "name": "stdout", "text": "Fresnel number: 7.79e-05"},
            ]},
            {"cell_type": "code", "id": "table-cell", "source": "display(metrics)\n", "outputs": [
                {"output_type": "display_data", "id": "metrics", "data": {
                    "text/html": '<table border="1" class="dataframe"><caption>Reconstruction metrics</caption><thead><tr><th></th><th>score</th><th>corr(|φ|,A)</th></tr></thead><tbody><tr><th>run A</th><td>0.010</td><td>0.90</td></tr></tbody></table>',
                    "text/plain": "       score corr(|φ|,A)\nrun A  0.010  0.90",
                }},
                {"output_type": "display_data", "id": "styled", "data": {
                    "text/html": '<style>#T_x td { background: linear-gradient(90deg, red 20%, white 20%); }</style><table id="T_x"><tr><th>metric</th><th>value</th></tr><tr><td>error</td><td>0.20</td></tr></table>',
                    "image/png": png,
                    "text/plain": "metric value\nerror 0.20",
                }},
            ]},
            {"cell_type": "code", "id": "bad-cell", "source": "raise RuntimeError()", "outputs": [
                {"output_type": "error", "ename": "RuntimeError", "evalue": "saved failure"},
            ]},
        ],
    }


class NotebookToLatexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.notebook = self.root / "analysis.ipynb"
        self.notebook.parent.mkdir(parents=True, exist_ok=True)
        (self.root / "assets").mkdir()
        (self.root / "assets" / "picture.png").write_bytes(base64.b64decode(_png()))
        self.write_notebook(_notebook())
        self.output = self.root / "latex"

    def tearDown(self):
        self.tmp.cleanup()

    def write_notebook(self, notebook):
        self.notebook.write_text(json.dumps(notebook), encoding="utf-8")

    def test_saved_content_exports_once_with_stable_keys_and_relative_assets(self):
        result = convert_notebook(self.notebook, self.output)
        main = (self.output / "main.tex").read_text(encoding="utf-8")
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(main.count(r"\maketitle"), 1)
        self.assertEqual(main.count(r"\title{Reconstruction Notes}"), 1)
        self.assertIn(r"95\% of the samples", main)
        self.assertIn(r"$$x_i = \alpha_i$$", main)
        self.assertIn(r"\label{fig:micrograph}", main)
        self.assertIn(r"Figure~\ref{fig:phase-reconstruction}", main)
        self.assertIn(r"\ensuremath{\phi}", (self.output / manifest["tables"][0]["path"]).read_text())
        self.assertIn(r"\noindent Fresnel number:", main)
        self.assertNotIn(r"\begin{verbatim}", main)
        self.assertIn("Photomicrograph", main)
        self.assertGreaterEqual(main.count("[Edit figure caption]"), 2)
        self.assertEqual(main.count(r"\input{tables/"), 2)
        self.assertEqual(len(manifest["figures"]), 5)
        self.assertEqual(len({entry["path"] for entry in manifest["figures"]}), 5)
        self.assertEqual(len(manifest["tables"]), 2)
        self.assertEqual(len(manifest["scripts"]), 3)
        self.assertIn("# phase reconstruction", (self.output / manifest["scripts"][0]["path"]).read_text())
        self.assertIn("0.010", (self.output / manifest["tables"][0]["path"]).read_text(encoding="utf-8"))
        self.assertTrue((self.output / "images" / "picture.png").is_file())
        self.assertEqual(manifest["tables"][0]["label"], "tab:reconstruction-metrics")
        self.assertTrue(result["main_tex"].endswith("main.tex"))
        self.assertTrue(any("Saved cell error" in warning["message"] for warning in result["warnings"]))
        for item in manifest["figures"] + manifest["tables"] + manifest["scripts"]:
            self.assertTrue((self.output / item["path"]).is_file())

    def test_appendix_hidden_and_unrelated_insert_preserve_keys(self):
        before = convert_notebook(self.notebook, self.output)
        original_labels = [entry["label"] for entry in json.loads(Path(before["manifest"]).read_text())["figures"]]
        notebook = json.loads(self.notebook.read_text())
        notebook["cells"].insert(0, {"cell_type": "markdown", "source": "An unrelated inserted note."})
        self.write_notebook(notebook)
        convert_notebook(self.notebook, self.output, code="appendix")
        appendix_main = (self.output / "main.tex").read_text()
        after_labels = [entry["label"] for entry in json.loads((self.output / "manifest.json").read_text())["figures"]]
        self.assertEqual(original_labels, after_labels)
        self.assertLess(appendix_main.index(r"\includegraphics"), appendix_main.index(r"\appendix"))
        self.assertIn(r"\appendix", appendix_main)
        convert_notebook(self.notebook, self.output, code="hidden")
        hidden_main = (self.output / "main.tex").read_text()
        self.assertNotIn(r"\lstinputlisting", hidden_main)
        self.assertIn(r"\includegraphics", hidden_main)
        self.assertEqual(hidden_main.count(r"\input{tables/"), 2)

    def test_reexport_preserves_edits_and_emits_sibling_drafts(self):
        convert_notebook(self.notebook, self.output)
        manifest = json.loads((self.output / "manifest.json").read_text())
        (self.output / "main.tex").write_text("% author manuscript edit\n", encoding="utf-8")
        table = self.output / manifest["tables"][0]["path"]
        table.write_text("% author caption edit\n", encoding="utf-8")
        script = self.output / manifest["scripts"][0]["path"]
        script.write_text("# author script edit\n", encoding="utf-8")
        result = convert_notebook(self.notebook, self.output)
        self.assertIn("author manuscript edit", (self.output / "main.tex").read_text())
        self.assertIn("author caption edit", table.read_text())
        self.assertIn("author script edit", script.read_text())
        self.assertTrue((self.output / "main.draft.tex").is_file())
        self.assertTrue(table.with_name(table.stem + ".draft" + table.suffix).is_file())
        self.assertTrue(script.with_name(script.stem + ".draft" + script.suffix).is_file())
        self.assertTrue(any("hand edits" in warning["message"] for warning in result["warnings"]))
        draft = self.output / "main.draft.tex"
        draft.write_text("% author draft edit\n", encoding="utf-8")
        convert_notebook(self.notebook, self.output)
        self.assertEqual(draft.read_text(), "% author draft edit\n")
        self.assertTrue((self.output / "main.draft-2.tex").is_file())

    def test_export_refuses_unmanaged_destination(self):
        self.output.mkdir()
        main = self.output / "main.tex"
        main.write_text("Unrelated author work", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Choose an empty folder"):
            convert_notebook(self.notebook, self.output)
        self.assertEqual(main.read_text(), "Unrelated author work")

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_pdf_build_includes_unicode_listing_without_changing_source(self):
        notebook = _notebook()
        source = "# α coefficient\nα = 0.5\n\n"
        notebook["cells"][2]["source"] = source
        self.write_notebook(notebook)
        result = convert_notebook(self.notebook, self.output, code="appendix")
        script = json.loads(Path(result["manifest"]).read_text())["scripts"][0]
        self.assertEqual((self.output / script["path"]).read_bytes(), source.encode("utf-8"))
        build = subprocess.run(["pdflatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode",
                                "main.tex"], cwd=self.output, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=60)
        self.assertEqual(build.returncode, 0, build.stdout.decode(errors="replace"))
        self.assertTrue((self.output / "main.pdf").is_file())

    def test_explicit_table_image_override_uses_saved_png(self):
        result = convert_notebook(self.notebook, self.output, tables="latex", table_image=["table-cell:styled"])
        manifest = json.loads(Path(result["manifest"]).read_text())
        styled = next(table for table in manifest["tables"] if table["output_id"] == "styled")
        self.assertEqual(styled["representation"], "image")
        self.assertTrue(any(item["path"].endswith(".png") for item in manifest["figures"]))
        self.assertTrue((self.output / styled["image_path"]).is_file())

    def test_merged_dataframe_headers_and_index_preserve_column_alignment(self):
        notebook = _notebook()
        notebook["cells"][3]["outputs"][0]["data"]["text/html"] = (
            '<table><thead><tr><th rowspan="2">Run</th><th colspan="2">Scores</th></tr>'
            '<tr><th>Start</th><th>End</th></tr></thead><tbody>'
            '<tr><th rowspan="2">A</th><td>1</td><td>2</td></tr>'
            '<tr><td>3</td><td>4</td></tr></tbody></table>'
        )
        self.write_notebook(notebook)
        result = convert_notebook(self.notebook, self.output)
        table = json.loads(Path(result["manifest"]).read_text())["tables"][0]
        fragment = (self.output / table["path"]).read_text()
        self.assertIn("\n".join([
            r"Run & Scores &  \\",
            r" & Start & End \\",
            r"\midrule",
            r"A & 1 & 2 \\",
            r" & 3 & 4 \\",
        ]), fragment)

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_wide_multipage_table_does_not_overflow(self):
        notebook = _notebook()
        headings = ["model ratio (start)", "model ratio (end)", "effective ratio (end)", "SSIM(|φ|,A)"] * 2
        header = "<tr>" + "".join(f"<th>{heading}</th>" for heading in headings) + "</tr>"
        row = "<tr>" + "<td>5.000e-05</td>" * len(headings) + "</tr>"
        notebook["cells"][3]["outputs"][0]["data"]["text/html"] = (
            f"<table><thead>{header}</thead><tbody>{row * 60}</tbody></table>"
        )
        self.write_notebook(notebook)
        convert_notebook(self.notebook, self.output, code="hidden", tables="latex")
        build = subprocess.run(["pdflatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode",
                                "main.tex"], cwd=self.output, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=60)
        log = build.stdout.decode(errors="replace")
        self.assertEqual(build.returncode, 0, log)
        self.assertNotIn(r"Overfull \hbox", log)

    def test_truncated_dataframe_keeps_ellipsis_and_reports_it(self):
        notebook = json.loads(self.notebook.read_text())
        output = notebook["cells"][3]["outputs"][0]["data"]
        output["text/html"] = output["text/html"].replace("0.010", "…")
        output["text/plain"] = output["text/plain"].replace("0.010", "...")
        self.write_notebook(notebook)
        result = convert_notebook(self.notebook, self.output)
        table = self.output / json.loads(Path(result["manifest"]).read_text())["tables"][0]["path"]
        self.assertIn(r"\ensuremath{\ldots}", table.read_text(encoding="utf-8"))
        self.assertTrue(any("truncated" in warning["message"] for warning in result["warnings"]))

    def test_old_cell_ids_title_override_and_failed_run_are_stable(self):
        notebook = json.loads(self.notebook.read_text())
        for cell in notebook["cells"]:
            cell.pop("id", None)
        self.write_notebook(notebook)
        first = convert_notebook(self.notebook, self.output)
        initial = json.loads(Path(first["manifest"]).read_text())
        keys = [item["label"] for item in initial["figures"] + initial["tables"]]
        notebook["cells"].insert(0, {"cell_type": "markdown", "source": "Unrelated note."})
        self.write_notebook(notebook)
        convert_notebook(self.notebook, self.output, title="Custom document title")
        main = (self.output / "main.tex").read_text()
        second = json.loads((self.output / "manifest.json").read_text())
        self.assertEqual(keys, [item["label"] for item in second["figures"] + second["tables"]])
        self.assertEqual(main.count(r"\maketitle"), 1)
        self.assertIn(r"\title{Custom document title}", main)
        self.assertIn(r"\section{Reconstruction Notes}", main)
        previous = (self.output / "main.tex").read_bytes()
        self.notebook.write_text("{invalid json", encoding="utf-8")
        with self.assertRaises(ValueError):
            convert_notebook(self.notebook, self.output)
        self.assertEqual((self.output / "main.tex").read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
