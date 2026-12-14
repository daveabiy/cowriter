# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versioned LaTeX layout templates applied to independent project copies."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import zipfile

try:
    from cowriter.parser.tokenizer import split_comment
except ModuleNotFoundError:
    from parser.tokenizer import split_comment

GENERIC_CLASSES = {"article": "article", "thesis": "report", "report": "report", "book": "book"}
BUILTINS = {
    f"generic-{name}": {
        "id": f"generic-{name}", "name": f"Generic {name}", "version": "1",
        "class": document_class, "options": "", "packages": [], "source": "Built-in LaTeX class",
    }
    for name, document_class in GENERIC_CLASSES.items()
}
OFFICIAL_SOURCES = [
    {"name": "ICML 2026", "url": "https://icml.cc/Conferences/2026/AuthorInstructions"},
    {"name": "ECCV 2026", "url": "https://eccv.ecva.net/Conferences/2026/SubmissionPolicies"},
    {"name": "Optica Publishing Group", "url": "https://opg.optica.org/content/author/portal/item/templates-default/"},
]
MAX_TEMPLATE_BYTES = 16 * 1024 * 1024
MAX_PROJECT_BYTES = 512 * 1024 * 1024
SAFE_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
SAFE_OPTIONS = r"[A-Za-z0-9 ._=:\-/,+]*"
CLASS = re.compile(r"(?m)^[ \t]*(\\documentclass(?:\s*\[([^\[\]{}\\%]*)\])?\s*\{(" + SAFE_NAME + r")\})")
PACKAGES = re.compile(r"(?m)^[ \t]*\\usepackage(?:\[([^\[\]{}\\%]*)\])?\{([A-Za-z0-9_., -]+)\}")
BEGIN = re.compile(r"(?m)^[ \t]*\\begin\s*\{document\}")
ALLOWED_SUFFIXES = {".tex", ".cls", ".sty", ".bst", ".bib", ".def", ".cfg", ".clo", ".bbx",
                    ".cbx", ".lbx", ".fd", ".tikz", ".pdf", ".png", ".jpg", ".jpeg", ".eps", ".txt", ".md"}
EXCLUDED_DIRS = {".git", ".svn", ".venv", "__pycache__", "node_modules"}


def class_declaration(document_class: str, options: str = "", columns: str = "template") -> str:
    if not re.fullmatch(SAFE_NAME, document_class) or not re.fullmatch(SAFE_OPTIONS, options):
        raise ValueError("The template uses unsupported class options.")
    if columns not in {"template", "one", "two"}:
        raise ValueError("Choose template defaults, one column, or two columns.")
    parts = [part.strip() for part in options.split(",") if part.strip()]
    if columns != "template":
        parts = [part for part in parts if part not in {"onecolumn", "twocolumn"}]
        parts.append({"one": "onecolumn", "two": "twocolumn"}[columns])
    option_text = f"[{','.join(parts)}]" if parts else ""
    return rf"\documentclass{option_text}{{{document_class}}}"


def _preamble(text: str):
    clean = "\n".join(split_comment(line)[0].ljust(len(line)) for line in text.split("\n"))
    start = BEGIN.search(clean)
    match = CLASS.search(clean, 0, start.start() if start else len(clean))
    if not start or not match:
        raise ValueError("Select a standalone root with a recognizable LaTeX document class.")
    return clean[:start.start()], match


def describe_root(path: Path) -> dict:
    _, match = _preamble(path.read_text(encoding="utf-8"))
    return {"class": match[3], "options": match[2] or ""}


def _archive_files(name: str, data: bytes) -> dict[str, bytes]:
    if len(data) > MAX_TEMPLATE_BYTES:
        raise ValueError("The template exceeds the size limit.")
    if Path(name).suffix.lower() != ".zip":
        if not re.fullmatch(SAFE_NAME, name) or Path(name).suffix.lower() not in {".tex", ".cls", ".sty", ".bst"}:
            raise ValueError("Choose a ZIP, .tex, .cls, .sty, or .bst file.")
        return {name: data}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = archive.infolist()
        if len(files) > 256 or sum(item.file_size for item in files) > MAX_TEMPLATE_BYTES:
            raise ValueError("The template archive is too large.")
        result = {}
        for item in files:
            path = PurePosixPath(item.filename)
            if (path.is_absolute() or "\\" in item.filename or
                    any(part == ".." or ":" in part for part in path.parts) or
                    stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("The template archive contains an unsafe path or link.")
            if item.is_dir() or any(part.startswith(".") or part == "__MACOSX" for part in path.parts):
                continue
            if path.suffix.lower() not in ALLOWED_SUFFIXES:
                continue
            if path.as_posix() in result:
                raise ValueError("The template archive contains duplicate paths.")
            result[path.as_posix()] = archive.read(item)
        return result


def import_template(registry: Path, filename: str, data: bytes, name: str, entry: str = "") -> dict:
    files = _archive_files(filename, data)
    roots = {}
    for path, content in files.items():
        if PurePosixPath(path).suffix.lower() != ".tex":
            continue
        try:
            roots[path] = _preamble(content.decode("utf-8"))
        except (UnicodeError, ValueError):
            continue
    if entry and entry not in roots:
        raise ValueError("The chosen template root is unavailable. Use its path inside the archive.")
    if not entry and len(roots) > 1:
        raise ValueError("Enter the template root path. Choices: " + ", ".join(sorted(roots)))
    entry = entry or next(iter(roots), "")
    packages = []
    options = ""
    if entry:
        preamble, match = roots[entry]
        document_class, options = match[3], match[2] or ""
        root = PurePosixPath(entry).parent
        for match in PACKAGES.finditer(preamble):
            for package in match[2].split(","):
                if not re.fullmatch(SAFE_NAME, package.strip()) or not re.fullmatch(SAFE_OPTIONS, match[1] or ""):
                    raise ValueError("The template uses unsupported package options.")
                packages.append({"name": package.strip(), "options": match[1] or ""})
    else:
        classes = [path for path in files if PurePosixPath(path).suffix == ".cls"]
        if len(classes) > 1 or not files:
            raise ValueError("Include a standalone example .tex or a single .cls in the archive.")
        standalone = PurePosixPath(classes[0] if classes else next(iter(files)))
        root = standalone.parent
        document_class = standalone.stem if classes else ""
        if not classes and len(files) == 1 and standalone.suffix == ".sty":
            packages = [{"name": standalone.stem, "options": ""}]
        elif not classes and (len(files) != 1 or standalone.suffix != ".bst"):
            raise ValueError("Include a standalone example .tex or a single .cls in the archive.")
    if document_class:
        class_declaration(document_class, options)
    fingerprint = hashlib.sha256(data).hexdigest()
    variant = hashlib.sha256(f"{filename}\0{entry}\0{name}".encode()).hexdigest()[:12]
    identifier = f"custom-{fingerprint[:24]}-{variant}"
    record = {"id": identifier, "name": name or PurePosixPath(filename).stem, "version": fingerprint[:12],
              "class": document_class, "options": options, "packages": packages, "source": "User import",
              "entry": entry, "checksum": fingerprint}
    registry.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = registry / identifier
    if target.is_dir():
        return json.loads((target / "template.json").read_text())
    with tempfile.TemporaryDirectory(dir=registry) as temporary:
        stage = Path(temporary) / "template"
        stage.mkdir()
        (stage / "template.json").write_text(json.dumps(record, ensure_ascii=False))
        (stage / "original").write_bytes(data)
        for path, content in files.items():
            member = PurePosixPath(path)
            if member.as_posix() in roots or member.suffix.lower() in {".bib", ".txt", ".md"}:
                continue
            if not member.is_relative_to(root):
                continue
            destination = stage / "assets" / member.relative_to(root)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        stage.rename(target)
    return record


def save_pdf_style(registry: Path, source_map: Path, name: str) -> dict:
    report = json.loads(source_map.read_text())
    pages = report.get("page_style", [])
    if not pages:
        raise ValueError("This import has no measured text layout. Reconstruct a PDF with selectable text first.")
    first = pages[0]
    width, height = first["width_bp"], first["height_bp"]
    if not 150 <= width <= 1600 or not 150 <= height <= 1600:
        raise ValueError("The reference page size is outside the supported range.")
    dimension_key = (round(width, 2), round(height, 2))
    matching = [page for page in pages
                if (round(page["width_bp"], 2), round(page["height_bp"], 2)) == dimension_key]
    two = sum(page["columns"] == "two" for page in matching)
    columns = "two" if two > len(matching) / 2 else "one"
    options = f"paperwidth={width:.2f}bp,paperheight={height:.2f}bp"
    signature = hashlib.sha256(f"{name}\0{options}\0{columns}".encode()).hexdigest()
    identifier = "custom-pdf-" + signature[:32]
    record = {"id": identifier, "name": name, "version": signature[:12], "class": "",
              "options": "", "packages": [{"name": "geometry", "options": options}],
              "default_columns": columns, "source": "Measured PDF layout"}
    registry.mkdir(parents=True, mode=0o700, exist_ok=True)
    target = registry / identifier
    if not target.is_dir():
        with tempfile.TemporaryDirectory(dir=registry) as temporary:
            stage = Path(temporary) / "template"
            stage.mkdir()
            (stage / "template.json").write_text(json.dumps(record, ensure_ascii=False))
            stage.rename(target)
    return record


def registry_entries(registry: Path) -> list[dict]:
    entries = list(BUILTINS.values())
    for path in sorted(registry.glob("custom-*/template.json")):
        try:
            entries.append(json.loads(path.read_text()))
        except (OSError, ValueError):
            continue
    return entries


def _copy_project(source: Path, destination: Path) -> None:
    total = 0
    count = 0
    for folder, dirs, names in os.walk(source):
        parent = Path(folder)
        dirs[:] = [name for name in dirs if name not in EXCLUDED_DIRS and not name.startswith(".")]
        for name in [*dirs, *names]:
            item = parent / name
            if item.is_symlink() and not name.startswith("."):
                raise ValueError(f"Resolve the project symlink before copying: {item.relative_to(source)}.")
        for name in names:
            if name.startswith("."):
                continue
            item = parent / name
            file_stat = item.stat()
            if not stat.S_ISREG(file_stat.st_mode):
                raise ValueError(f"Unsupported project file: {item.relative_to(source)}.")
            total += file_stat.st_size
            count += 1
            if total > MAX_PROJECT_BYTES or count > 10000:
                raise ValueError("The project exceeds the template copy limit.")
            output = destination / item.relative_to(source)
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, output)


def apply_template(registry: Path, projects: Path, template_id: str, *, columns: str,
                   source: Path | None, root_file: str = "main.tex") -> dict:
    if columns not in {"template", "one", "two"}:
        raise ValueError("Choose template defaults, one column, or two columns.")
    record = next((entry for entry in registry_entries(registry) if entry["id"] == template_id), None)
    if record is None:
        raise ValueError("Choose a registered template.")
    rel = PurePosixPath(root_file)
    if rel.is_absolute() or ".." in rel.parts or rel.suffix != ".tex":
        raise ValueError("Choose a LaTeX root inside the project.")
    projects.mkdir(parents=True, mode=0o700, exist_ok=True)
    if source and projects.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose a project folder that does not contain Cowriter's private data.")
    name = re.sub(r"[^a-zA-Z0-9-]+", "-", source.name if source else "Manuscript")[:42].strip("-") or "Manuscript"
    dest = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=projects))
    warnings = []
    try:
        if source:
            _copy_project(source, dest)
            root = dest / rel
            if not root.is_file():
                raise ValueError("The manuscript root is unavailable in the copied project.")
        else:
            root = dest / "main.tex"
            root.write_text("\\documentclass{article}\n\\begin{document}\n\\section{Introduction}\n\\end{document}\n")
        original = root.read_bytes().decode("utf-8")
        preamble, match = _preamble(original)
        document_class = record["class"] or match[3]
        options = record["options"] if record["class"] else match[2] or ""
        if document_class == match[3] and record["source"] == "Built-in LaTeX class":
            options = match[2] or ""
        effective_columns = record.get("default_columns", columns) if columns == "template" else columns
        declaration = class_declaration(document_class, options, effective_columns)
        if document_class != match[3]:
            warnings.append(f"Changed the document class from {match[3]} to {document_class}. Check class-specific commands and front matter.")
        existing = {name.strip() for call in PACKAGES.finditer(preamble) for name in call[2].split(",")}
        packages = []
        if record["source"] == "User import":
            warnings.append("Imported template assets and recognized package declarations. Check publisher front matter, citation style, and submission requirements before use.")
            assets = registry / template_id / "assets"
            for file in sorted(assets.rglob("*")):
                if not file.is_file():
                    continue
                relative = file.relative_to(assets)
                output = root.parent / relative
                if output.exists():
                    if output.is_file() and file.read_bytes() == output.read_bytes():
                        continue
                    warnings.append(f"Kept existing manuscript file {relative.as_posix()} instead of the template copy.")
                    continue
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, output)
        if record["source"] == "Measured PDF layout":
            warnings.append("Applied the measured page size and inferred column layout where compatible. Check margins, fonts, and publisher formatting separately.")
        for package in record["packages"]:
            if package["name"] in existing:
                if record["source"] == "Measured PDF layout":
                    warnings.append("Kept the manuscript's existing geometry settings. Review the paper size manually.")
                continue
            options = f"[{package['options']}]" if package["options"] else ""
            packages.append(rf"\usepackage{options}{{{package['name']}}}")
            existing.add(package["name"])
        # Insert loads after the existing preamble so its package options take precedence.
        reformatted = original[:match.start(1)] + declaration + original[match.end(1):]
        if packages:
            clean = "\n".join(split_comment(line)[0].ljust(len(line)) for line in reformatted.split("\n"))
            begin = BEGIN.search(clean).start()
            eol = "\r\n" if "\r\n" in original else "\n"
            reformatted = reformatted[:begin] + eol.join(packages) + eol + reformatted[begin:]
        root.write_bytes(reformatted.encode("utf-8"))
        result = {"project_path": str(dest), "main_file": root.relative_to(dest).as_posix(),
                  "template": record, "columns": effective_columns, "warnings": warnings}
        (dest / ".cowriter-template.json").write_text(json.dumps(result, indent=2))
        return result
    except Exception:
        shutil.rmtree(dest)
        raise
