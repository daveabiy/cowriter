# SPDX-License-Identifier: AGPL-3.0-or-later
"""Convert saved Jupyter Notebook content into an editable LaTeX project."""

from __future__ import annotations

import argparse
import base64
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any


_IMAGE_MIMES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "application/pdf": ".pdf",
}
_MIME_PRIORITY = ("application/pdf", "image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml")
_MANIFEST = "manifest.json"
_UNICODE_MATH_TEX = {
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta",
    "ε": r"\varepsilon", "ϵ": r"\epsilon", "ζ": r"\zeta", "η": r"\eta",
    "θ": r"\theta", "ϑ": r"\vartheta", "ι": r"\iota", "κ": r"\kappa",
    "λ": r"\lambda", "μ": r"\mu", "ν": r"\nu", "ξ": r"\xi",
    "ο": "o", "π": r"\pi", "ϖ": r"\varpi", "ρ": r"\rho",
    "ϱ": r"\varrho", "σ": r"\sigma", "ς": r"\varsigma", "τ": r"\tau",
    "υ": r"\upsilon", "φ": r"\phi", "ϕ": r"\varphi", "χ": r"\chi",
    "ψ": r"\psi", "ω": r"\omega", "Γ": r"\Gamma", "Δ": r"\Delta",
    "Θ": r"\Theta", "Λ": r"\Lambda", "Ξ": r"\Xi", "Π": r"\Pi",
    "Σ": r"\Sigma", "Υ": r"\Upsilon", "Φ": r"\Phi", "Ψ": r"\Psi",
    "Ω": r"\Omega", "×": r"\times", "±": r"\pm", "≈": r"\approx",
    "≤": r"\leq", "≥": r"\geq", "≠": r"\neq", "∼": r"\sim",
    "∞": r"\infty", "∈": r"\in", "∝": r"\propto", "√": r"\sqrt{}",
    "∑": r"\sum", "∫": r"\int", "∂": r"\partial", "∇": r"\nabla",
    "−": "-", "…": r"\ldots",
}


def _source(value: Any) -> str:
    return "".join(value) if isinstance(value, list) else str(value or "")


def _slug(value: str, fallback: str = "item", limit: int = 56) -> str:
    value = re.sub(r"\\(?:label|ref)\{[^}]*\}", " ", value)
    value = re.sub(r"\$[^$]*\$", " ", value)
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")[:limit].strip("-")
    return slug or fallback


def _label(value: str, prefix: str) -> str:
    value = value.strip()
    value = re.sub(r"^" + re.escape(prefix) + r":", "", value)
    return f"{prefix}:{_slug(value, 'item')}"


def _escape_latex(value: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}", "#": r"\#", "$": r"\$", "%": r"\%",
        "&": r"\&", "_": r"\_", "{": r"\{", "}": r"\}",
        "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    }
    return "".join(
        r"\ensuremath{" + _UNICODE_MATH_TEX[character] + "}" if character in _UNICODE_MATH_TEX
        else replacements.get(character, character)
        for character in value
    )


def _escape_wrappable(value: str, max_token: int) -> str:
    return re.sub(
        r"\S+|\s+",
        lambda match: (
            _escape_latex(match[0]) if len(match[0]) <= max_token or match[0].isspace()
            else r"\allowbreak{}".join(_escape_latex(part) for part in re.split(r"(?<=[_/=;.,(|])", match[0]))
        ),
        value,
    )


def _plain_output_tex(text: str) -> str:
    paragraphs = re.split(r"\n\s*\n", text.strip())
    return "\n\n".join(
        r"{\raggedright\noindent " + _escape_wrappable(re.sub(r"\s+", " ", paragraph.strip()), 16) + r"\par}"
        for paragraph in paragraphs if paragraph.strip()
    )


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self.caption = ""
        self.in_table = False
        self.in_row = False
        self.in_cell = False
        self.in_caption = False
        self.cell: list[str] = []
        self.row: list[str] = []
        self.in_header = False
        self.header_rows = 0
        self._span = (1, 1)
        self._occupied: dict[int, int] = {}
        self.table_attributes: dict[str, str] = {}

    @staticmethod
    def _span_size(value: str) -> int:
        return min(1000, max(1, int(value))) if re.fullmatch(r"[0-9]{1,5}", value) else 1

    def _fill_occupied(self) -> None:
        while self._occupied.get(len(self.row), 0) > len(self.rows):
            self.row.append("")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: value or "" for key, value in attrs}
        if tag == "table" and not self.in_table:
            self.in_table = True
            self.table_attributes = attrs_dict
        elif tag == "thead" and self.in_table:
            self.in_header = True
        elif tag == "tr" and self.in_table:
            self.in_row, self.row = True, []
        elif tag in ("td", "th") and self.in_row:
            self.in_cell, self.cell = True, []
            self._span = (self._span_size(attrs_dict.get("rowspan", "")),
                          self._span_size(attrs_dict.get("colspan", "")))
        elif tag == "caption" and self.in_table:
            self.in_caption = True
        elif self.in_cell and tag == "br":
            self.cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self.in_cell:
            self._fill_occupied()
            height, width = self._span
            if height > 1:
                for column in range(len(self.row), len(self.row) + width):
                    self._occupied[column] = len(self.rows) + height
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
            self.row.extend([""] * (width - 1))
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            self._fill_occupied()
            if self.row:
                self.rows.append(self.row)
                if self.in_header:
                    self.header_rows = len(self.rows)
            self.in_row = False
        elif tag == "thead":
            self.in_header = False
        elif tag == "caption":
            self.in_caption = False
        elif tag == "table" and self.in_table:
            self.in_table = False

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.cell.append(data)
        if self.in_caption:
            self.caption += data


def _decode_mime(value: Any, mime: str) -> bytes:
    if isinstance(value, list):
        value = "".join(value)
    if not isinstance(value, str):
        raise ValueError(f"Unsupported saved image payload for {mime}")
    if mime == "image/svg+xml" and not re.fullmatch(r"[A-Za-z0-9+/=\s]+", value):
        return value.encode("utf-8")
    return base64.b64decode(value, validate=False)


def _stable_cell_id(cell: dict[str, Any], index: int, duplicates: dict[str, int]) -> str:
    cell_id = str(cell.get("id") or "").strip()
    if cell_id:
        return _slug(cell_id, f"cell-{index + 1}")
    digest = hashlib.sha1(_source(cell.get("source")).encode("utf-8")).hexdigest()[:10]
    duplicates[digest] = duplicates.get(digest, 0) + 1
    suffix = f"-{duplicates[digest]}" if duplicates[digest] > 1 else ""
    return f"cell-{digest}{suffix}"


def _unique_name(directory: Path, stem: str, suffix: str) -> str:
    base = _slug(stem)
    name = f"{base}{suffix}"
    number = 2
    while (directory / name).exists():
        name = f"{base}-{number}{suffix}"
        number += 1
    return name


class _Converter:
    def __init__(
        self,
        notebook_path: Path,
        notebook: dict[str, Any],
        code_mode: str,
        tables_mode: str,
        title: str | None,
        table_image_overrides: set[str],
    ) -> None:
        self.notebook_path = notebook_path.resolve()
        self.notebook_dir = self.notebook_path.parent
        self.notebook = notebook
        self.code_mode = code_mode
        self.tables_mode = tables_mode
        self.requested_title = title
        self.table_image_overrides = table_image_overrides
        self._table_image_overrides_used: set[str] = set()
        self.warnings: list[dict[str, str]] = []
        self.figures: list[dict[str, Any]] = []
        self.tables: list[dict[str, Any]] = []
        self.scripts: list[dict[str, Any]] = []
        self.images_dir = Path("images")
        self.tables_dir = Path("tables")
        self.code_dir = Path("code")
        self._used_names: set[str] = set()
        self._used_labels: set[str] = set()
        self._cell_hints: dict[str, str] = {}
        self._needs_longtable = False
        self._needs_graphics = False
        self._needs_listings = False
        self._needs_booktabs = False
        self._needs_appendix = code_mode == "appendix"
        self._needs_math = False
        self._needs_amssymb = False
        self.work_dir = Path(".")
        self._title, self._consume_heading = self._choose_title()

    def _warn(self, cell_id: str, message: str, asset: str = "") -> None:
        warning = {"cell_id": cell_id, "message": message}
        if asset:
            warning["asset"] = asset
        self.warnings.append(warning)

    def _choose_title(self) -> tuple[str, tuple[str, str] | None]:
        metadata = self.notebook.get("metadata") or {}
        metadata_title = str(metadata.get("title") or (metadata.get("notebook_metadata") or {}).get("title") or "").strip()
        first_heading: tuple[str, str] | None = None
        for cell in self.notebook.get("cells", []):
            if cell.get("cell_type") != "markdown":
                continue
            for line in _source(cell.get("source")).splitlines():
                match = re.match(r"^\s*#\s+(.+?)\s*#*\s*$", line)
                if match:
                    first_heading = (str(cell.get("id") or ""), match.group(1).strip())
                    break
                if line.strip():
                    break
            if first_heading:
                break
        if self.requested_title:
            title = self.requested_title
            consume = first_heading if first_heading and first_heading[1].casefold() == title.casefold() else None
        elif metadata_title:
            title = metadata_title
            consume = first_heading if first_heading and first_heading[1].casefold() == title.casefold() else None
        elif first_heading:
            title = first_heading[1]
            consume = first_heading
        else:
            title = re.sub(r"[-_]+", " ", self.notebook_path.stem).strip().title()
            consume = None
        return title, consume

    def _new_key(self, candidate: str, prefix: str, cell_id: str) -> str:
        candidate = candidate.strip()
        if candidate.startswith(prefix + ":"):
            base = _label(candidate, prefix)
        else:
            base = _label(candidate or cell_id, prefix)
        key, index = base, 2
        while key in self._used_labels:
            key = f"{base}-{_slug(cell_id, 'cell')}" if index == 2 else f"{base}-{_slug(cell_id, 'cell')}-{index}"
            index += 1
        self._used_labels.add(key)
        return key

    def _write_asset(self, directory: Path, candidate: str, suffix: str, content: bytes) -> str:
        target_dir = self.work_dir / directory
        stem = _slug(candidate)
        filename = f"{stem}{suffix}"
        if filename in self._used_names:
            digest = hashlib.sha1(content).hexdigest()[:8]
            filename = f"{stem}-{digest}{suffix}"
            number = 2
            while filename in self._used_names or (target_dir / filename).exists():
                filename = f"{stem}-{digest}-{number}{suffix}"
                number += 1
        self._used_names.add(filename)
        (target_dir / filename).write_bytes(content)
        return (directory / filename).as_posix()

    def _save_image(self, content: bytes, suffix: str, name: str, cell_id: str, source: str) -> dict[str, str]:
        if suffix == ".svg":
            try:
                import cairosvg  # type: ignore[import-not-found]
                content = cairosvg.svg2png(bytestring=content)
                suffix = ".png"
            except ImportError:
                self._warn(cell_id, "SVG kept as SVG; a PDF/PNG fallback is unavailable. Install cairosvg for static PNG conversion, or use an SVG-capable TeX workflow.", source)
        elif suffix in {".gif", ".webp"}:
            try:
                from PIL import Image
                with Image.open(io.BytesIO(content)) as raster:
                    buffer = io.BytesIO()
                    raster.convert("RGB" if suffix == ".webp" else "RGBA").save(buffer, format="PNG")
                    content = buffer.getvalue()
                suffix = ".png"
            except ImportError:
                self._warn(cell_id, f"{suffix[1:].upper()} raster conversion needs optional Pillow; the original format was retained.", source)
        generated = self._write_asset(self.images_dir, name, suffix, content)
        return {"path": generated, "source": source, "suffix": suffix}

    def _image_from_bundle(self, data: dict[str, Any], name: str, cell_id: str, source: str) -> dict[str, str] | None:
        for mime in _MIME_PRIORITY:
            if mime not in data:
                continue
            try:
                image = self._save_image(_decode_mime(data[mime], mime), _IMAGE_MIMES[mime], name, cell_id, source)
                return image
            except (ValueError, OSError) as exc:
                self._warn(cell_id, f"Could not decode saved {mime} image: {exc}", source)
        return None

    def _figure_tex(self, image: dict[str, str], caption: str, key: str) -> str:
        self._needs_graphics = True
        supported = {".pdf", ".png", ".jpg", ".jpeg"}
        graphic = (f"\\includegraphics[width=0.9\\linewidth]{{{image['path']}}}"
                   if image["suffix"] in supported
                   else r"\fbox{\parbox{0.85\linewidth}{Static preview unavailable; see manifest.json for the required image conversion.}}")
        return (
            "\\begin{figure}[htbp]\n"
            "  \\centering\n"
            f"  {graphic}\n"
            f"  \\caption{{{caption}}}\n"
            f"  \\label{{{key}}}\n"
            "\\end{figure}\n"
        )

    def _image_from_markdown(self, cell: dict[str, Any], cell_id: str, target: str, alt: str, title: str, explicit_key: str) -> tuple[str, str]:
        attachments = cell.get("attachments") or {}
        image: dict[str, str] | None = None
        source = target
        if target.startswith("attachment:"):
            attachment_name = target[len("attachment:"):]
            bundle = attachments.get(attachment_name)
            if isinstance(bundle, dict):
                image = self._image_from_bundle(bundle, Path(attachment_name).stem or alt or "figure", cell_id, f"attachment:{attachment_name}")
        elif target.startswith("data:"):
            match = re.match(r"data:(image/[^;,]+);base64,(.*)", target, re.S)
            if match:
                mime = match.group(1)
                try:
                    image = self._save_image(base64.b64decode(match.group(2)), _IMAGE_MIMES[mime], alt or "figure", cell_id, "inline data URI")
                except (KeyError, ValueError):
                    self._warn(cell_id, "Unsupported or invalid inline image data URI.", target)
        else:
            raw_path = target.split("#", 1)[0].split("?", 1)[0]
            path = (self.notebook_dir / raw_path).resolve()
            try:
                if path.is_file():
                    suffix = path.suffix.lower()
                    if suffix not in _IMAGE_MIMES.values():
                        self._warn(cell_id, "Unsupported local image format.", target)
                    else:
                        image = self._save_image(path.read_bytes(), suffix, path.stem or alt or "figure", cell_id, target)
                else:
                    self._warn(cell_id, "Markdown image asset was not found relative to the notebook.", target)
            except OSError as exc:
                self._warn(cell_id, f"Could not read Markdown image: {exc}", target)
        if image is None:
            return _escape_latex(alt or target), ""
        caption = _escape_latex(title) if title else _escape_latex("[Edit figure caption]")
        key = self._new_key(explicit_key or title or Path(target).stem or alt or cell_id, "fig", cell_id)
        self.figures.append({"cell_id": cell_id, "output_id": "", "path": image["path"], "label": key, "representation": "markdown-image", "source": source, "alt_text": alt, "warnings": []})
        return self._figure_tex(image, caption, key), key

    def _inline(self, text: str, cell: dict[str, Any], cell_id: str) -> str:
        placeholders: list[str] = []

        def hold(value: str) -> str:
            token = f"ZXQPLACEHOLDER{len(placeholders)}QXZ"
            placeholders.append(value)
            return token

        text = re.sub(r"(`+)(.+?)\1", lambda m: hold(r"\texttt{" + _escape_latex(m.group(2)) + "}"), text)
        text = re.sub(r"~(?=\\(?:cite|citep|citet|autocite|ref|eqref|autoref|cref|Cref)\b)", lambda _: hold("~"), text)
        text = re.sub(
            r"\\(?:cite|citep|citet|autocite|ref|eqref|autoref|cref|Cref)\*?(?:\[[^\]]*\])?\{[^{}]*\}",
            lambda match: hold(match.group(0)),
            text,
        )
        if re.search(r"\$|\\\(|\\\[", text):
            self._needs_math = True
        if re.search(r"\\(?:mathbb|mathfrak|mathcal)\b", text):
            self._needs_amssymb = True
        text = re.sub(r"(\$\$.*?\$\$|\$[^$\n]+\$|\\\(.*?\\\)|\\\[.*?\\\])", lambda m: hold(m.group(0)), text, flags=re.S)

        def html_image(match: re.Match[str]) -> str:
            attrs = dict(re.findall(r"([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*[\"']([^\"']*)[\"']", match.group(1)))
            src = attrs.get("src", "")
            alt = attrs.get("alt", "")
            title = attrs.get("title", "")
            return f'![{alt}]({src}' + (f' "{title}"' if title else "") + ")"

        text = re.sub(r"<img\b([^>]*)/?>", html_image, text, flags=re.I)
        image_or_link = re.compile(r"(!?)\[([^\]]*)\]\(([^ )]+)(?:\s+\"([^\"]*)\")?\)(?:\s*\{#(fig:[A-Za-z0-9:_.-]+)\})?")

        def replace_link(match: re.Match[str]) -> str:
            if match.group(1):
                tex, _ = self._image_from_markdown(cell, cell_id, match.group(3), match.group(2), match.group(4) or "", match.group(5) or "")
                return hold(tex) if tex.startswith("\\begin{figure}") else tex
            label = _escape_latex(match.group(2))
            return hold(rf"\href{{{match.group(3)}}}{{{label}}}")

        text = image_or_link.sub(replace_link, text)
        text = re.sub(r"\*\*(.+?)\*\*", lambda match: hold(r"\textbf{" + _escape_latex(match.group(1)) + "}"), text)
        text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", lambda match: hold(r"\emph{" + _escape_latex(match.group(1)) + "}"), text)
        text = re.sub(r"__(.+?)__", lambda match: hold(r"\textbf{" + _escape_latex(match.group(1)) + "}"), text)
        text = re.sub(r"(?<!_)_([^_]+)_(?!_)", lambda match: hold(r"\emph{" + _escape_latex(match.group(1)) + "}"), text)
        text = _escape_latex(text)
        for index, value in enumerate(placeholders):
            text = text.replace(f"ZXQPLACEHOLDER{index}QXZ", value)
        return text

    def _markdown(self, source: str, cell: dict[str, Any], cell_id: str) -> str:
        lines = source.splitlines()
        blocks: list[str] = []
        paragraph: list[str] = []
        index = 0

        def flush() -> None:
            if paragraph:
                blocks.append(self._inline(" ".join(line.strip() for line in paragraph), cell, cell_id))
                paragraph.clear()

        while index < len(lines):
            line = lines[index]
            if not line.strip():
                flush()
                index += 1
                continue
            if line.startswith("```") or line.startswith("~~~"):
                flush()
                marker = line[:3]
                index += 1
                code_lines = []
                while index < len(lines) and not lines[index].startswith(marker):
                    code_lines.append(lines[index])
                    index += 1
                index += index < len(lines)
                code = "\n".join(code_lines)
                blocks.append("\\begin{verbatim}\n" + code + "\n\\end{verbatim}")
                continue
            if line.strip().startswith("$$"):
                flush()
                self._needs_math = True
                if re.search(r"\\(?:mathbb|mathfrak|mathcal)\b", "\n".join(lines[index:])):
                    self._needs_amssymb = True
                math = [line.strip()]
                if line.strip() != "$$":
                    while index + 1 < len(lines) and "$$" not in lines[index]:
                        index += 1
                        math.append(lines[index].strip())
                else:
                    while index + 1 < len(lines) and lines[index + 1].strip() != "$$":
                        index += 1
                        math.append(lines[index])
                    if index + 1 < len(lines):
                        index += 1
                        math.append(lines[index].strip())
                blocks.append("\n".join(math))
                index += 1
                continue
            heading = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
            if heading:
                flush()
                level, text = len(heading.group(1)), heading.group(2).strip()
                if self._consume_heading == (str(cell.get("id") or ""), text):
                    index += 1
                    continue
                command = ("section", "subsection", "subsubsection")[min(level, 3) - 1]
                blocks.append(f"\\{command}{{{self._inline(text, cell, cell_id)}}}")
                index += 1
                continue
            if line.lstrip().startswith(">"):
                flush()
                quote_lines = []
                while index < len(lines) and lines[index].lstrip().startswith(">"):
                    quote_lines.append(lines[index].lstrip()[1:].strip())
                    index += 1
                blocks.append("\\begin{quote}\n" + self._inline(" ".join(quote_lines), cell, cell_id) + "\n\\end{quote}")
                continue
            if re.match(r"^\s*[-+*]\s+", line) or re.match(r"^\s*\d+[.)]\s+", line):
                flush()
                ordered = bool(re.match(r"^\s*\d+[.)]\s+", line))
                env = "enumerate" if ordered else "itemize"
                items = []
                while index < len(lines) and (re.match(r"^\s*[-+*]\s+", lines[index]) or re.match(r"^\s*\d+[.)]\s+", lines[index])):
                    items.append(re.sub(r"^\s*(?:[-+*]|\d+[.)])\s+", "", lines[index]))
                    index += 1
                blocks.append(f"\\begin{{{env}}}\n" + "\n".join("\\item " + self._inline(item, cell, cell_id) for item in items) + f"\n\\end{{{env}}}")
                continue
            if "|" in line and index + 1 < len(lines) and re.match(r"^\s*\|?[\s:|-]+\|?\s*$", lines[index + 1]):
                flush()
                rows = [line]
                index += 2
                while index < len(lines) and "|" in lines[index] and lines[index].strip():
                    rows.append(lines[index])
                    index += 1
                parsed = [[part.strip() for part in row.strip().strip("|").split("|")] for row in rows]
                blocks.append(self._markdown_table(parsed))
                continue
            paragraph.append(line)
            index += 1
        flush()
        return "\n\n".join(block for block in blocks if block)

    def _markdown_table(self, rows: list[list[str]]) -> str:
        if not rows:
            return ""
        width = max(len(row) for row in rows)
        self._needs_booktabs = True
        body = ["\\begin{table}[htbp]\\centering", "\\begin{tabular}{" + "l" * width + "}", "\\toprule"]
        for index, row in enumerate(rows):
            row += [""] * (width - len(row))
            body.append(" & ".join(_escape_latex(item) for item in row) + r" \\")
            if index == 0:
                body.append("\\midrule")
        body.extend(["\\bottomrule", "\\end{tabular}", "\\end{table}"])
        return "\n".join(body)

    def _write_table(self, cell_id: str, output_id: str, data: dict[str, Any], html_text: str, plain_text: str, metadata: dict[str, Any]) -> str:
        parser = _TableParser()
        parser.feed(html_text)
        rows = parser.rows
        styled = bool(re.search(r"(background|linear-gradient|bar-gradient|color:)", html_text, re.I))
        key_text = str(metadata.get("latex_label") or metadata.get("table_key") or metadata.get("key") or parser.caption or self._cell_hints.get(cell_id) or cell_id)
        label = self._new_key(key_text, "tab", cell_id)
        table_name = _slug(str(metadata.get("name") or parser.caption or f"{self._cell_hints.get(cell_id, cell_id)}-metrics"))
        filename = _unique_name(self.work_dir / self.tables_dir, table_name, ".tex")
        generated_path = (self.tables_dir / filename).as_posix()
        source = f"{cell_id}:{output_id}"
        want_image = self.tables_mode == "image" or source in self.table_image_overrides or (self.tables_mode == "auto" and styled)
        if source in self.table_image_overrides:
            self._table_image_overrides_used.add(source)
        saved_png = self._image_from_bundle(data, table_name, cell_id, source) if want_image and any(m in data for m in _IMAGE_MIMES) else None
        representation = "latex"
        content = ""
        if want_image and not saved_png:
            saved_png = self._render_html_table(html_text, table_name, cell_id, source)
        if want_image and saved_png:
            representation = "image"
            self._needs_graphics = True
            graphic = (f"\\includegraphics[width=\\linewidth]{{{saved_png['path']}}}"
                       if saved_png["suffix"] in {".pdf", ".png", ".jpg", ".jpeg"}
                       else r"\fbox{\parbox{0.85\linewidth}{Static preview unavailable; see manifest.json for the required image conversion.}}")
            content = ("\\begin{table}[htbp]\n\\centering\n" + graphic + "\n"
                       f"\\caption{{{_escape_latex(parser.caption or '[Edit table caption]')}}}\n"
                       f"\\label{{{label}}}\n\\end{{table}}")
        elif want_image:
            self._warn(cell_id, "No saved static table image is available and saved HTML could not be rendered; falling back to editable LaTeX. Install the optional `playwright` Python package and Chromium (`python -m playwright install chromium`) to enable HTML screenshots.", generated_path)
        if representation == "latex":
            if not rows and plain_text:
                # Preserve the notebook's visible plain representation if HTML is missing or malformed.
                visible = plain_text.splitlines()
                rows = [[line] for line in visible if line.strip()]
            if not rows:
                self._warn(cell_id, "Table output had no readable saved HTML/text representation.", source)
                return ""
            width = max(len(row) for row in rows)
            rows = [row + [""] * (width - len(row)) for row in rows]
            self._needs_booktabs = True
            is_long = len(rows) > 36
            column_width = rf"\dimexpr(\linewidth+4pt)/{width}-4pt\relax"
            columns = rf"@{{}}*{{{width}}}{{>{{\raggedright\arraybackslash\hspace{{0pt}}}}p{{{column_width}}}}}@{{}}"
            layout = [r"\setlength{\tabcolsep}{2pt}"]
            if width > 1:
                layout.append(r"\small")
            if is_long:
                self._needs_longtable = True
                body = ["\\begingroup", *layout, f"\\begin{{longtable}}{{{columns}}}", f"\\caption{{{_escape_latex(parser.caption or '[Edit table caption]')}}}\\label{{{label}}}\\\\", "\\toprule"]
            else:
                body = ["\\begin{table}[htbp]", "\\centering", f"\\caption{{{_escape_latex(parser.caption or '[Edit table caption]')}}}", f"\\label{{{label}}}", *layout, f"\\begin{{tabular}}{{{columns}}}", "\\toprule"]
            for index, row in enumerate(rows):
                body.append(" & ".join(_escape_wrappable(value, 8) for value in row) + r" \\")
                if index + 1 == (parser.header_rows or 1):
                    body.append("\\midrule")
            body.append("\\bottomrule")
            body.append("\\end{longtable}\n\\endgroup" if is_long else "\\end{tabular}\n\\end{table}")
            content = "\n".join(body)
            if re.search(r"\.{3,}|…", plain_text) or "..." in html_text:
                self._warn(cell_id, "Saved DataFrame representation appears truncated; exported the visible rows/columns and ellipsis.", generated_path)
        (self.work_dir / self.tables_dir / filename).write_text(content + "\n", encoding="utf-8")
        self.tables.append({"cell_id": cell_id, "output_id": output_id, "path": generated_path, "image_path": saved_png["path"] if representation == "image" and saved_png else "", "label": label, "representation": representation, "source": source, "warnings": []})
        return rf"\input{{{generated_path}}}"

    def _render_html_table(self, html_text: str, name: str, cell_id: str, source: str) -> dict[str, str] | None:
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import sync_playwright
        except ImportError:
            return None
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    page = browser.new_page(java_script_enabled=False, offline=True)
                    page.route("**/*", lambda route: route.abort())
                    page.set_content(f"<html><body>{html_text}</body></html>", wait_until="load")
                    screenshot = page.locator("table").first.screenshot(type="png")
                finally:
                    browser.close()
            return self._save_image(screenshot, ".png", name, cell_id, source)
        except (PlaywrightError, OSError) as error:
            self._warn(cell_id, f"Could not render saved table HTML with Playwright/Chromium ({error}); falling back to editable LaTeX.", source)
            return None

    def _code_file(self, cell: dict[str, Any], cell_id: str, source: str) -> str:
        first_comment = next((line.lstrip("# ").strip() for line in source.splitlines() if line.strip().startswith("#") and len(line.strip()) > 1), "")
        explicit = str((cell.get("metadata") or {}).get("name") or "").strip()
        cell_metadata = cell.get("metadata") or {}
        vscode_metadata = cell_metadata.get("vscode") or {}
        language = str(vscode_metadata.get("languageId") or cell_metadata.get("language") or "python").lower()
        mixed = bool(re.search(r"(?m)^\s*%%(?:bash|sh|javascript|html)\b", source) or language not in {"python", "ipython"})
        candidate = explicit or first_comment or next(iter(re.findall(r"(?:def|class)\s+([A-Za-z_]\w*)", source)), "")
        candidate = candidate or f"cell-{cell_id}"
        name = _slug(candidate)
        suffix = ".txt" if mixed else ".py"
        filename = f"{name}{suffix}"
        if filename in self._used_names:
            stem = f"{name}-{_slug(cell_id)}"
            filename = f"{stem}{suffix}"
            counter = 2
            while filename in self._used_names:
                filename = f"{stem}-{counter}{suffix}"
                counter += 1
        self._used_names.add(filename)
        path = self.work_dir / self.code_dir / filename
        path.write_bytes(source.encode("utf-8"))
        relative_path = self.code_dir / filename
        magic = bool(re.search(r"(?m)^\s*(?:%|!)", source))
        if mixed:
            self._warn(cell_id, "Mixed-language/IPython cell preserved as text; it is not a standalone Python program.")
        elif magic:
            self._warn(cell_id, "IPython magic or shell command preserved verbatim; this listing may depend on notebook state.")
        if re.search(r"\b(?:df|data|result|model|fig|ax)\b", source) and not re.search(r"(?m)^\s*(?:import|from)\s+", source):
            self._warn(cell_id, "Code appears to use notebook state; exported source is not guaranteed to run independently.")
        key = self._new_key(candidate, "lst", cell_id)
        entry = {"cell_id": cell_id, "path": relative_path.as_posix(), "label": key, "representation": "script", "source": "notebook cell source", "warnings": []}
        self.scripts.append(entry)
        self._needs_listings = self.code_mode != "hidden"
        language_option = "language=Python," if not mixed else ""
        listing = rf"\lstinputlisting[{language_option}label={key}]{{{relative_path.as_posix()}}}"
        return listing

    def _cell_outputs(self, cell: dict[str, Any], cell_id: str) -> str:
        blocks: list[str] = []
        outputs = cell.get("outputs") or []
        for output_index, output in enumerate(outputs):
            output_type = output.get("output_type", "")
            output_id = str(output.get("id") or f"output-{output_index + 1}")
            data = output.get("data") or {}
            source_id = f"{cell_id}:{output_id}"
            images = {mime: value for mime, value in data.items() if mime in _IMAGE_MIMES}
            has_table = "text/html" in data and "<table" in _source(data["text/html"]).lower()
            if has_table:
                table_tex = self._write_table(cell_id, output_id, data, _source(data["text/html"]), _source(data.get("text/plain")), output.get("metadata") or {})
                if table_tex:
                    blocks.append(table_tex)
                continue
            if images:
                metadata = output.get("metadata") or {}
                image_name = str(metadata.get("filename") or metadata.get("name") or metadata.get("caption") or f"{cell_id}-{output_id}")
                image = self._image_from_bundle(data, image_name, cell_id, source_id)
                if image:
                    caption_text = str(metadata.get("caption") or metadata.get("title") or "")
                    key_text = str(metadata.get("latex_label") or metadata.get("figure_key") or metadata.get("key") or metadata.get("name") or caption_text or self._cell_hints.get(cell_id) or cell_id)
                    caption = _escape_latex(caption_text or "[Edit figure caption]")
                    label = self._new_key(key_text, "fig", cell_id)
                    blocks.append(self._figure_tex(image, caption, label))
                    self.figures.append({"cell_id": cell_id, "output_id": output_id, "path": image["path"], "label": label, "representation": image["suffix"].lstrip("."), "source": source_id, "warnings": []})
                continue
            if output_type == "error":
                self._warn(cell_id, f"Saved cell error: {output.get('ename', 'Error')}: {output.get('evalue', '')}")
                continue
            text = _source(data.get("text/plain"))
            if output_type == "stream":
                text = _source(output.get("text"))
                if output.get("name") == "stderr":
                    self._warn(cell_id, "Saved stderr output was omitted from the manuscript.")
                    continue
                if re.search(r"(?i)(?:^|\n)(?:download(?:ing)?|progress|loading)\b.*(?:\d+%|\.{3})", text):
                    continue
            elif "application/javascript" in data or any(mime.startswith("application/vnd.jupyter.widget") for mime in data):
                self._warn(cell_id, "Interactive-only output has no saved static representation.")
                continue
            if text.strip():
                blocks.append(_plain_output_tex(text))
        return "\n\n".join(blocks)

    def convert(self) -> tuple[str, dict[str, Any]]:
        body: list[str] = []
        duplicates: dict[str, int] = {}
        code_appendix: list[str] = []
        cell_records: list[dict[str, Any]] = []
        for index, cell in enumerate(self.notebook.get("cells", [])):
            cell_id = _stable_cell_id(cell, index, duplicates)
            cell_type = cell.get("cell_type", "")
            cell_body: list[str] = []
            if cell_type == "markdown":
                converted = self._markdown(_source(cell.get("source")), cell, cell_id)
                if converted:
                    cell_body.append(converted)
            elif cell_type == "code":
                source = _source(cell.get("source"))
                metadata = cell.get("metadata") or {}
                first_comment = next((line.lstrip("# ").strip() for line in source.splitlines() if line.strip().startswith("#") and len(line.strip()) > 1), "")
                self._cell_hints[cell_id] = str(metadata.get("name") or first_comment or next(iter(re.findall(r"(?:def|class)\s+([A-Za-z_]\w*)", source)), "") or cell_id)
                if source.strip():
                    listing = self._code_file(cell, cell_id, source)
                    if self.code_mode == "inline":
                        cell_body.append(listing)
                    elif self.code_mode == "appendix":
                        code_appendix.append(listing)
                output_tex = self._cell_outputs(cell, cell_id)
                if output_tex:
                    cell_body.append(output_tex)
            if cell_body:
                body.append("\n\n".join(cell_body))
            cell_records.append({"cell_id": cell_id, "source_cell_id": str(cell.get("id") or ""), "cell_type": cell_type})

        title_tex = f"\\title{{{_escape_latex(self._title)}}}\n\\author{{}}\n\\date{{}}\n\\begin{{document}}\n\\maketitle\n"
        if self.code_mode == "appendix" and code_appendix:
            body.append("\\appendix\n\\section{Code listings}\n" + "\n\n".join(code_appendix))
        packages = ["\\usepackage[utf8]{inputenc}", "\\usepackage[T1]{fontenc}"]
        if self._needs_math:
            packages.append("\\usepackage{amsmath}")
        if self._needs_amssymb:
            packages.append("\\usepackage{amssymb}")
        if self._needs_graphics:
            packages.append("\\usepackage{graphicx}")
        if self._needs_booktabs:
            packages.append("\\usepackage{array,booktabs}")
        if self._needs_longtable:
            packages.append("\\usepackage{longtable}")
        if self._needs_listings:
            packages.append("\\usepackage{listings}")
        if any("\\href{" in part for part in body):
            packages.append("\\usepackage{hyperref}")
        main = (
            "\\documentclass[11pt]{article}\n"
            + "\\input{preamble}\n"
            + title_tex
            + "\n\\begin{abstract}\n\\end{abstract}\n"
            + "\n\n".join(body)
            + "\n\\end{document}\n"
        )
        # Keep the preamble concise and avoid a redundant empty abstract.
        main = main.replace("\\begin{abstract}\n\\end{abstract}\n", "")
        manifest = {
            "version": 1,
            "source_notebook": self.notebook_path.name,
            "source_identity_policy": "explicit cell id; otherwise SHA-1 of cell source with duplicate ordinal; figures/tables use explicit key, descriptive source/caption, then cell identity",
            "warnings": self.warnings,
            "cells": cell_records,
            "figures": self.figures,
            "tables": self.tables,
            "scripts": self.scripts,
            "managed_hashes": {},
        }
        unused_overrides = self.table_image_overrides - self._table_image_overrides_used
        for override in sorted(unused_overrides):
            self._warn("", f"Per-output image override did not match a saved DataFrame output: {override}.")
        preamble = "\n".join(packages) + "\n"
        if self._needs_listings:
            preamble += "\\lstset{basicstyle=\\ttfamily\\small,breaklines=true,columns=fullflexible}\n"
            mappings = {**_UNICODE_MATH_TEX, "–": "-", "—": "---", "→": r"\rightarrow"}
            chars = sorted({c for script in self.scripts
                            for c in (self.work_dir / script["path"]).read_text(encoding="utf-8") if not c.isascii()})
            if chars:
                entries = []
                for char in chars:
                    if char in mappings:
                        glyph = rf"\ensuremath{{{mappings[char]}}}"
                    else:
                        glyph = rf"\texttt{{[U+{ord(char):04X}]}}"
                        self._warn("", f"Code listing displays {char!r} as U+{ord(char):04X}; the exported source preserves the character.")
                    entries.append(f"{{{char}}}{{{{{glyph}}}}}1")
                preamble += "\\lstset{literate=\n  " + "\n  ".join(entries) + "\n}\n"
        return main, manifest, preamble


def _managed_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _publish(output_dir: Path, generated: Path, manifest: dict[str, Any]) -> None:
    output_dir = output_dir.resolve()
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    old_manifest: dict[str, Any] = {}
    if output_dir.exists() and any(output_dir.iterdir()):
        try:
            old_manifest = json.loads((output_dir / _MANIFEST).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError("Choose an empty folder or an existing Cowriter notebook export.") from error
        if not isinstance(old_manifest, dict) or not isinstance(old_manifest.get("managed_hashes"), dict):
            raise ValueError("The existing export manifest has no valid managed file hashes.")
    old_hashes = old_manifest.get("managed_hashes", {})

    assembled = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.publish-", dir=output_dir.parent))
    backup = assembled.with_name(assembled.name + "-previous")
    moved_old = False
    try:
        if output_dir.exists():
            shutil.copytree(output_dir, assembled, dirs_exist_ok=True)
        shutil.copytree(generated, assembled, dirs_exist_ok=True)
        desired = manifest.pop("_desired_files", [])
        output_hashes = dict(old_hashes)
        for relative in desired:
            staged = generated / relative
            if not staged.is_file():
                continue
            current = output_dir / relative
            if current.is_file() and _managed_hash(current) != old_hashes.get(relative):
                preserved = assembled / relative
                preserved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(current, preserved)
                stem, suffix = current.stem, current.suffix
                relative_draft = current.with_name(f"{stem}.draft{suffix}").relative_to(output_dir).as_posix()
                counter = 2
                while ((candidate := output_dir / relative_draft).exists()
                       and (not candidate.is_file() or _managed_hash(candidate) != old_hashes.get(relative_draft))):
                    relative_draft = current.with_name(f"{stem}.draft-{counter}{suffix}").relative_to(output_dir).as_posix()
                    counter += 1
                staged_draft = assembled / relative_draft
                staged_draft.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(staged, staged_draft)
                manifest.setdefault("warnings", []).append({
                    "cell_id": "",
                    "message": f"Managed file has hand edits; preserved it and generated a sibling draft at {relative_draft}.",
                    "asset": relative,
                })
                output_hashes[relative_draft] = _managed_hash(staged_draft)
                continue
            output_hashes[relative] = _managed_hash(staged)

        manifest["managed_hashes"] = output_hashes
        (assembled / _MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if output_dir.exists():
            output_dir.replace(backup)
            moved_old = True
        assembled.replace(output_dir)
    except Exception:
        if moved_old and backup.exists() and not output_dir.exists():
            backup.replace(output_dir)
        raise
    finally:
        if generated.exists():
            shutil.rmtree(generated)
        if assembled.exists():
            shutil.rmtree(assembled)
    if backup.exists():
        shutil.rmtree(backup)


def convert_notebook(
    notebook_path: str | Path,
    output_dir: str | Path | None = None,
    *,
    code: str = "inline",
    tables: str = "auto",
    title: str | None = None,
    table_image: list[str] | None = None,
) -> dict[str, Any]:
    """Convert saved notebook content into a portable project directory."""
    source_path = Path(notebook_path).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Notebook not found: {source_path}")
    if source_path.suffix.lower() != ".ipynb":
        raise ValueError("Input must be an .ipynb notebook")
    if code not in {"inline", "appendix", "hidden"}:
        raise ValueError("code must be one of: inline, appendix, hidden")
    if tables not in {"auto", "latex", "image"}:
        raise ValueError("tables must be one of: auto, latex, image")
    try:
        notebook = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read notebook JSON: {exc}") from exc
    if not isinstance(notebook, dict) or not isinstance(notebook.get("cells", []), list):
        raise ValueError("Notebook must contain a cells array")
    destination = Path(output_dir) if output_dir else source_path.with_name(source_path.stem + "_latex")
    if not destination.is_absolute():
        destination = Path.cwd() / destination
    destination = destination.resolve()
    if destination == source_path.parent or destination in source_path.parents:
        raise ValueError("Choose an export folder that does not contain the original notebook.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    converter = _Converter(source_path, notebook, code, tables, title, set(table_image or []))

    stage = Path(tempfile.mkdtemp(prefix=f".{destination.name}.stage-", dir=destination.parent))
    try:
        for directory in ("images", "tables", "code"):
            (stage / directory).mkdir()
        converter.work_dir = stage
        main, manifest, preamble = converter.convert()
        manifest["source_notebook"] = Path(os.path.relpath(source_path, destination)).as_posix()
        (stage / "main.tex").write_text(main, encoding="utf-8")
        (stage / "preamble.tex").write_text(preamble, encoding="utf-8")
        desired = ["main.tex", "preamble.tex"]
        for group in ("images", "tables", "code"):
            desired.extend(path.relative_to(stage).as_posix() for path in (stage / group).rglob("*") if path.is_file())
        manifest["_desired_files"] = desired
        _publish(destination, stage, manifest)
    except Exception:
        if stage.exists():
            shutil.rmtree(stage)
        raise
    return {
        "output_dir": str(destination),
        "main_tex": str(destination / "main.tex"),
        "manifest": str(destination / _MANIFEST),
        "warnings": manifest.get("warnings", []),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert a saved Jupyter Notebook into an editable LaTeX project.")
    parser.add_argument("notebook", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--title")
    parser.add_argument("--code", choices=("inline", "appendix", "hidden"), default="inline")
    parser.add_argument("--tables", choices=("auto", "latex", "image"), default="auto")
    parser.add_argument("--table-image", action="append", default=[], metavar="CELL:OUTPUT",
                        help="Export this output as an image, overriding the selected table mode.")
    args = parser.parse_args(argv)
    result = convert_notebook(args.notebook, args.output, code=args.code, tables=args.tables, title=args.title, table_image=args.table_image)
    print(f"LaTeX project written to {result['output_dir']}")
    for warning in result["warnings"]:
        cell = warning.get("cell_id") or "project"
        print(f"Warning [{cell}]: {warning['message']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
