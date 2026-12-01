"""Conservative, source-preserving grouping for academic LaTeX review cards.

This module does not tokenize, expand macros, or rewrite TeX.  The underlying
parser owns those tasks; this layer combines a section heading and the first
prose paragraph into one *review span* while retaining the original source
coordinates and the paragraph's existing block identity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


RawSpan = Tuple[int, int, str]


@dataclass(frozen=True)
class ReviewSpan:
    start_line: int
    end_line: int
    kind: str
    source_index: int
    heading_start_line: Optional[int] = None
    heading_end_line: Optional[int] = None
    heading_source_index: Optional[int] = None
    role: Optional[str] = None


_SECTION_CMD = re.compile(
    r"\\(?:part|chapter|section|subsection|subsubsection|paragraph|subparagraph)\b"
)
_SAFE_LINE = re.compile(r"\s*(?:\\label\s*\{[^{}]*\}\s*)*(?:%.*)?$")
_METADATA_COMMAND = re.compile(r"\\label\s*\{[^{}]*\}")

# Environments that stay one review card, so blank lines inside never split them.
ROLE_ENVIRONMENTS = {
    "abstract": "abstract",
    "proof": "proof",
    **{name: "theorem" for name in (
        "theorem", "lemma", "proposition", "corollary", "definition",
        "remark", "claim", "conjecture", "assumption", "example",
    )},
}
_ROLE_BEGIN = re.compile(r"\\begin\s*\{([A-Za-z]+)\*?\}")
_FRONTMATTER_CMD = re.compile(
    r"\\(?:title|author|date|maketitle|affil|affiliation|address|email|"
    r"institute|keywords|thanks)\b"
)


def detect_role(chunk_text: str) -> Optional[str]:
    """Classify a chunk as abstract/theorem/proof/frontmatter from its first code line."""
    for line in chunk_text.splitlines():
        code = line.split("%", 1)[0].strip() if "\\%" not in line else line.strip()
        if not code:
            continue
        begin = _ROLE_BEGIN.match(code)
        if begin:
            return ROLE_ENVIRONMENTS.get(begin.group(1))
        if _FRONTMATTER_CMD.match(code):
            return "frontmatter"
        return None
    return None


def _skip_space(value: str, i: int) -> int:
    while i < len(value) and value[i].isspace():
        i += 1
    return i


def _after_balanced(value: str, i: int, opening: str, closing: str) -> Optional[int]:
    """Find a balanced TeX argument boundary without splitting nested braces."""
    if i >= len(value) or value[i] != opening:
        return None
    depth = 0
    for pos in range(i, len(value)):
        ch = value[pos]
        if ch in (opening, closing) and pos > 0:
            backslashes = 0
            previous = pos - 1
            while previous >= 0 and value[previous] == "\\":
                backslashes += 1
                previous -= 1
            if backslashes % 2:
                continue
        if ch == opening:
            depth += 1
        elif ch == closing:
            depth -= 1
            if depth == 0:
                return pos + 1
    return None


def _parse_heading(raw_heading: str) -> Optional[Tuple[str, int, int]]:
    """Return the section command's braced title span, including nested braces."""
    # Ignore leading blank or comment-only lines; a comment inside the command
    # is otherwise kept unchanged for the existing parser to interpret.
    beginning = re.sub(r"\A(?:\s*%[^\n]*\n|\s*\n)*", "", raw_heading)
    match = _SECTION_CMD.match(beginning.lstrip())
    if not match:
        return None
    value = beginning.lstrip()
    i = match.end()
    i = _skip_space(value, i)
    if i < len(value) and value[i] == "*":
        i = _skip_space(value, i + 1)
    if i < len(value) and value[i] == "[":
        end = _after_balanced(value, i, "[", "]")
        if end is None:
            return None
        i = _skip_space(value, end)
    end = _after_balanced(value, i, "{", "}")
    if end is None:
        return None
    return value, i, end


def section_heading_title(raw_heading: str) -> str:
    """Extract a heading title, including nested commands and optional titles."""
    parsed = _parse_heading(raw_heading)
    if parsed is None:
        return ""
    value, start, end = parsed
    return value[start + 1:end - 1].strip()


def _heading_is_standalone(raw_heading: str) -> bool:
    """Recognize sectioning, but not a run-in heading with prose after it."""
    parsed = _parse_heading(raw_heading)
    if parsed is None:
        return False
    value, _, end = parsed
    suffix = _METADATA_COMMAND.sub("", value[end:])
    return all(not ln.strip() or ln.lstrip().startswith("%") for ln in suffix.splitlines())


def _safe_gap(lines: Sequence[str], last_heading_line: int, first_para_line: int) -> bool:
    gap = lines[last_heading_line:first_para_line - 1]
    # A distant paragraph should not silently become part of the title card.
    return len(gap) <= 12 and all(_SAFE_LINE.fullmatch(ln) for ln in gap)


def group_heading_with_first_paragraph(
    chunks: Sequence[RawSpan], lines: Sequence[str]
) -> List[ReviewSpan]:
    """Compose display/edit spans from lossless parser spans.

    A heading is grouped only with the immediately following *prose* block.
    Never merge across figures, equations, lists, other headings, or any
    unknown construct.  Sectioning source coordinates remain available as
    heading_* metadata for outlines and downstream semantic analysis.
    """
    result: List[ReviewSpan] = []
    i = 0
    while i < len(chunks):
        start, end, kind = chunks[i]
        if kind == "heading" and i + 1 < len(chunks):
            next_start, next_end, next_kind = chunks[i + 1]
            heading_tex = "\n".join(lines[start - 1:end])
            if (
                next_kind == "paragraph"
                and 1 <= start <= end < next_start <= next_end <= len(lines)
                and _heading_is_standalone(heading_tex)
                and _safe_gap(lines, end, next_start)
                and detect_role("\n".join(lines[next_start - 1:next_end])) is None
            ):
                result.append(ReviewSpan(
                    start_line=start,
                    end_line=next_end,
                    kind="paragraph",
                    source_index=i + 1,  # Retain saved first-paragraph state.
                    heading_start_line=start,
                    heading_end_line=end,
                    heading_source_index=i,
                ))
                i += 2
                continue
        role = None
        if kind == "paragraph" and 1 <= start <= end <= len(lines):
            role = detect_role("\n".join(lines[start - 1:end]))
        result.append(ReviewSpan(start, end, kind, i, role=role))
        i += 1
    return result


def replace_line_span_preserving_endings(
    original_text: str, start_line: int, end_line: int, new_content: str
) -> Tuple[str, str]:
    """Replace an exact 1-based line range without normalizing untouched text.

    Returns ``(new_file_text, old_block_text)``. All characters outside the
    requested span, including CRLF and a missing final newline, are retained.
    The edited span adopts its original line-ending convention.
    """
    source_lines = original_text.splitlines(keepends=True)
    if start_line < 1 or end_line > len(source_lines) or start_line > end_line:
        raise ValueError("Line range out of bounds; please reload file.")
    old_lines = source_lines[start_line - 1:end_line]
    old_chunk = "\n".join(line.rstrip("\r\n") for line in old_lines)
    newline = next(
        ("\r\n" if line.endswith("\r\n") else "\n"
         for line in old_lines + source_lines if line.endswith(("\r\n", "\n"))),
        "\n",
    )
    replacement = new_content.replace("\r\n", "\n").replace("\r", "\n").replace("\n", newline)
    if old_lines[-1].endswith(("\r\n", "\n")) and not replacement.endswith(("\r\n", "\n")):
        replacement += newline
    return (
        "".join(source_lines[:start_line - 1]) + replacement + "".join(source_lines[end_line:]),
        old_chunk,
    )
