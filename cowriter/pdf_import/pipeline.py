# SPDX-License-Identifier: AGPL-3.0-or-later
"""Create an isolated, editable LaTeX project from selected PDF pages."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

try:
    from cowriter.notebook_to_latex import _escape_latex
except ModuleNotFoundError:
    from notebook_to_latex import _escape_latex

from .extract import Extractor
from .reconstruct import reading_order, reconstruct

try:
    from cowriter.academic_templates import GENERIC_CLASSES as PROFILES, class_declaration
except ModuleNotFoundError:
    from academic_templates import GENERIC_CLASSES as PROFILES, class_declaration
MODES = {"semantic", "style", "layout", "selective"}


def selected_pages(selection: str, count: int) -> list[int]:
    if not selection.strip():
        return list(range(1, count + 1))
    result = set()
    for item in selection.split(","):
        match = re.fullmatch(r"\s*(\d{1,3})(?:\s*-\s*(\d{1,3}))?\s*", item)
        if not match:
            raise ValueError("Enter page numbers or ranges, for example 1-3, 5.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"Select pages from 1 to {count}.")
        result.update(range(first, last + 1))
    return sorted(result)


def _latex_text(value: str) -> str:
    # Unsupported characters remain verbatim in source-map.json and in the PDF.
    # An explicit marker lets pdfLaTeX compile without inventing a substitute.
    out = []
    for char in value:
        tex = _escape_latex(char)
        if tex == char and not (32 <= ord(char) <= 126 or 160 <= ord(char) <= 255):
            tex = r"\texttt{[U+" + f"{ord(char):04X}" + "]}"
        out.append(tex)
    return "".join(out)


def convert(directory: Path, *, title: str, profile: str = "article", mode: str = "semantic",
            selection: str = "", columns: str = "one", trusted: bool = False) -> dict:
    if profile not in PROFILES or mode not in MODES:
        raise ValueError("Choose a supported document profile and conversion mode.")
    if columns not in {"one", "two"}:
        raise ValueError("Choose one or two output columns.")
    if mode == "layout":
        columns = "one"
    if mode == "selective" and not selection.strip():
        raise ValueError("Choose the pages to import in selective mode.")
    extractor = Extractor(directory, trusted=trusted)
    info = extractor.inspect()
    selected = selected_pages(selection, info["pages"])
    source = directory / "source.pdf"
    with source.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
    stage = Path(tempfile.mkdtemp(prefix="build-", dir=directory))
    doc_class = PROFILES[profile]
    sections = []
    diagnostics = []
    mappings = []
    image_bytes = 0
    try:
        (stage / "sections").mkdir()
        (stage / "assets").mkdir()
        first_page = None
        style_pages = []
        for page in extractor.pages(selected):
            if first_page is None:
                first_page = page
            blocks, warnings = reconstruct(page)
            if page.regions:
                style_pages.append({
                    "page": page.number, "width_bp": page.width, "height_bp": page.height,
                    "columns": "two" if reading_order(page)[1] else "one",
                })
            if info["tagged"] and page.number == selected[0]:
                warnings.append("Tagged structure is present. This import uses native text geometry.")
            visual = mode == "layout" or page.number in info["image_pages"] or not blocks or any(
                block.kind in {"caption", "scientific"} or "[U+" in _latex_text(block.text) for block in blocks)
            if visual:
                asset = f"assets/page-{page.number:03d}.png"
                extractor.image(page.number, f"{stage.name}/{asset}")
                image_bytes += (stage / asset).stat().st_size
                if image_bytes > 384 * 1024 * 1024:
                    raise ValueError("Page images exceeded the project size limit. Import a smaller page range.")
            content = [f"% Reconstructed from PDF page {page.number}"]
            source_file = f"sections/page-{page.number:03d}.tex"
            for index, block in enumerate(blocks, 1):
                state = "preserved visually" if mode == "layout" else "needs review"
                text = _latex_text(block.text)
                if "[U+" in text:
                    warning = "Some characters need Unicode review. The source map retains their extracted text."
                    if warning not in warnings:
                        warnings.append(warning)
                if mode != "layout":
                    anchor = f"pdf:p{page.number}:b{index}"
                    first_line = sum(item.count("\n") + 1 for item in content) + 1
                    content.append(f"% PDF source {anchor}")
                    if block.kind == "heading":
                        number = re.match(r"^(\d+(?:\.\d+)*)\b", block.text)
                        depth = number[1].count(".") if number else 0
                        command = ("section", "subsection", "subsubsection")[min(depth, 2)]
                        if doc_class in {"report", "book"} and re.match(r"^Chapter\s+\d+", block.text, re.I):
                            command = "chapter"
                        content.append(f"\\{command}*{{{text}}}")
                    elif block.kind in {"caption", "statement"}:
                        content.append(r"\noindent\textbf{" + text + r"}\par")
                    else:
                        content.append(text)
                    content.append("")
                    location = {"file": source_file, "line": first_line}
                else:
                    location = {"file": source_file, "line": 2}
                mappings.append({**asdict(block), "page": page.number, "state": state, **location})
            if visual:
                image = rf"\includegraphics[width=\linewidth,height=.82\textheight,keepaspectratio]{{{asset}}}"
                content.append(f"% Original page image for comparison. Page {page.number}.")
                if columns == "two":
                    content.extend([r"\begin{figure*}[p]", r"\centering", image,
                                    rf"\par Original PDF page {page.number}", r"\end{figure*}"])
                else:
                    content.extend([r"\begin{center}", image, r"\end{center}"])
            if mode == "layout":
                content.append(r"\clearpage")
            (stage / source_file).write_text("\n".join(content) + "\n", encoding="utf-8")
            sections.append(r"\input{" + source_file + "}")
            diagnostics.extend({"page": page.number, "message": message} for message in warnings)
            if visual:
                diagnostics.append({"page": page.number, "message": "Original page image retained for comparison."})
        geometry = ""
        if mode == "style" and first_page:
            width, height = first_page.width, first_page.height
            if 150 <= width <= 1600 and 150 <= height <= 1600:
                geometry = rf"\usepackage[paperwidth={width:.2f}bp,paperheight={height:.2f}bp,margin=0.1\paperwidth]{{geometry}}" + "\n"
            diagnostics.append({"page": selected[0], "message": "Page size is approximated from the first selected page. Typography and margins use LaTeX defaults."})
        declaration = class_declaration(doc_class, columns="two" if columns == "two" else "template")
        latex = (declaration + "\n" + r"\usepackage[T1]{fontenc}" + "\n" +
                 r"\usepackage{amsmath,amssymb,graphicx}" + "\n" + geometry +
                 "\\begin{document}\n" +
                 (f"\\section*{{{_latex_text(title)}}}\n" if title and mode != "layout" else "") +
                 "\n".join(sections) + "\n\\end{document}\n")
        (stage / "main.tex").write_text(latex, encoding="utf-8")
        report = {"inspection": info, "fingerprint": fingerprint, "selected_pages": selected,
                  "profile": profile, "mode": mode, "columns": columns, "detected_blocks": len(mappings),
                  "editable_blocks": len(mappings) if mode != "layout" else 0,
                  "visually_preserved_pages": len(list((stage / "assets").glob("*.png"))),
                  "diagnostics": diagnostics, "blocks": mappings, "page_style": style_pages}
        (stage / "source-map.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        destination = directory / "project"
        stage.rename(destination)
        return report
    finally:
        if stage.exists():
            shutil.rmtree(stage)
