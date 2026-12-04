# SPDX-License-Identifier: AGPL-3.0-or-later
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
    # Raw parser chunk indexes of every prose chunk folded into this span, first
    # one is the span's own id (`source_index`). The heading chunk is not included.
    member_indexes: Tuple[int, ...] = ()


_SECTION_CMD = re.compile(
    r"\\(?:part|chapter|section|subsection|subsubsection|paragraph|subparagraph)\b"
)
_TOP_SECTION_CMD = re.compile(r"\\(?:part|chapter|section)\b")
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


def _chunk_words(chunk: RawSpan, lines: Sequence[str]) -> int:
    start, end, _ = chunk
    return sum(
        len(re.findall(r"\w+", ln))
        for ln in lines[start - 1:end] if not ln.lstrip().startswith("%")
    )


# How many blocks stay together on one review card.
# - zoomed: one block per card (standalone headings attach to their first paragraph)
# - normal: consecutive plain paragraphs merged up to ~300 words; figures/tables/roles stay separate
# - eagle: whole top-level section (or whole file if no \section/\chapter), including figures/tables
DEFAULT_MODE = "normal"
MAX_NORMAL_PARAGRAPHS = 2
GROUPING_MODES = {
    # id: (short label, target words after which a card is closed; None = unlimited)
    "eagle": ("Eagle", None),
    "normal": ("Normal", 150),
    "zoomed": ("Zoomed", None),
}
_LEGACY_MODE_ALIASES = {
    "fine": "zoomed",
    "heading_paragraph": "zoomed",
    "short": "normal",
    "medium": "normal",
    "section": "eagle",
}


def normalize_mode(mode: Optional[str]) -> str:
    if mode in GROUPING_MODES:
        return mode
    if mode in _LEGACY_MODE_ALIASES:
        return _LEGACY_MODE_ALIASES[mode]
    return DEFAULT_MODE


def _is_top_section_heading(chunk: RawSpan, lines: Sequence[str]) -> bool:
    if chunk[2] != "heading":
        return False
    start, end, _ = chunk
    if not (1 <= start <= end <= len(lines)):
        return False
    raw = "\n".join(lines[start - 1:end])
    beginning = re.sub(r"\A(?:\s*%[^\n]*\n|\s*\n)*", "", raw).lstrip()
    return bool(_TOP_SECTION_CMD.match(beginning))


def _group_eagle(chunks: Sequence[RawSpan], lines: Sequence[str]) -> List[ReviewSpan]:
    """Merge each top-level section (including figures, tables, subsections) into one card."""
    n = len(chunks)
    if n == 0:
        return []
    starts = [0]
    for idx in range(1, n):
        if _is_top_section_heading(chunks[idx], lines):
            starts.append(idx)
    starts.append(n)
    # A comment-only banner at the top of a file belongs to the first section card.
    if len(starts) > 2 and all(c[2] == "comment" for c in chunks[starts[0]:starts[1]]):
        del starts[1]

    result: List[ReviewSpan] = []
    for seg_start, seg_end in zip(starts, starts[1:]):
        last = seg_end - 1
        first_chunk = chunks[seg_start]
        heading = None
        if first_chunk[2] == "heading" and seg_start < last:
            heading = (first_chunk[0], first_chunk[1], seg_start)
            members = list(range(seg_start + 1, seg_end))
            primary = next(
                (m for m in members if chunks[m][2] not in ("heading", "comment")),
                members[0],
            )
            result.append(ReviewSpan(
                start_line=first_chunk[0],
                end_line=chunks[last][1],
                kind="paragraph",
                source_index=primary,
                heading_start_line=heading[0],
                heading_end_line=heading[1],
                heading_source_index=heading[2],
                member_indexes=tuple(members),
            ))
        elif seg_start == last:
            s, e, k = first_chunk
            role = (
                detect_role("\n".join(lines[s - 1:e]))
                if k == "paragraph" and 1 <= s <= e <= len(lines)
                else None
            )
            result.append(ReviewSpan(s, e, k, seg_start, role=role, member_indexes=(seg_start,)))
        else:
            members = list(range(seg_start, seg_end))
            primary = next(
                (m for m in members if chunks[m][2] not in ("heading", "comment")),
                seg_start,
            )
            result.append(ReviewSpan(
                start_line=first_chunk[0],
                end_line=chunks[last][1],
                kind="paragraph",
                source_index=primary,
                member_indexes=tuple(members),
            ))
    return result


def group_chunks(
    chunks: Sequence[RawSpan], lines: Sequence[str], mode: Optional[str] = DEFAULT_MODE,
) -> List[ReviewSpan]:
    """Compose display/edit spans from lossless parser spans.

    - ``zoomed``: one block per card, attaching standalone headings to the
      immediately following prose paragraph (even across pure comment chunks).
    - ``normal``: attaches standalone headings and merges consecutive plain
      prose paragraphs (skipping comment chunks) up to ~300 words, stopping at
      figures, tables, headings, or role blocks.
    - ``eagle``: merges each top-level section (everything between \\chapter or
      \\section headings, or the whole file if none), including figures, tables,
      subsections, comments, and role blocks.
    """
    mode = normalize_mode(mode)
    if mode == "eagle":
        return _group_eagle(chunks, lines)

    target_words = GROUPING_MODES[mode][1]
    n = len(chunks)
    in_bounds = lambda c: 1 <= c[0] <= c[1] <= len(lines)  # noqa: E731

    def is_plain(k: int) -> bool:
        c = chunks[k]
        return (c[2] == "paragraph" and in_bounds(c)
                and detect_role("\n".join(lines[c[0] - 1:c[1]])) is None)

    result: List[ReviewSpan] = []
    i = 0
    while i < n:
        start, end, kind = chunks[i]
        first = None      # index of the first prose chunk of a grouped card
        heading = None    # (start, end, chunk index) when a heading leads the card
        lead_comments: List[int] = []
        if kind == "heading":
            j = i + 1
            while j < n and chunks[j][2] == "comment":
                lead_comments.append(j)
                j += 1
            if j < n and is_plain(j):
                next_start = chunks[j][0]
                heading_tex = "\n".join(lines[start - 1:end]) if in_bounds(chunks[i]) else ""
                if (end < next_start and _heading_is_standalone(heading_tex)
                        and _safe_gap(lines, end, next_start)):
                    first, heading = j, (start, end, i)
        elif mode == "normal" and is_plain(i):
            first = i

        if first is not None:
            members = lead_comments + [first]
            last = first
            words = _chunk_words(chunks[first], lines)
            paragraphs = 1
            while (mode == "normal" and paragraphs < MAX_NORMAL_PARAGRAPHS
                   and (target_words is None or words < target_words)):
                j = last + 1
                skipped = []
                while j < n and chunks[j][2] == "comment":
                    skipped.append(j)
                    j += 1
                if j >= n or not is_plain(j):
                    break
                members.extend(skipped + [j])
                words += _chunk_words(chunks[j], lines)
                paragraphs += 1
                last = j
            result.append(ReviewSpan(
                start_line=heading[0] if heading else chunks[first][0],
                end_line=chunks[last][1],
                kind="paragraph",
                source_index=first,  # Retain saved first-paragraph state.
                heading_start_line=heading[0] if heading else None,
                heading_end_line=heading[1] if heading else None,
                heading_source_index=heading[2] if heading else None,
                member_indexes=tuple(members),
            ))
            i = last + 1
            continue
        role = None
        if kind == "paragraph" and in_bounds(chunks[i]):
            role = detect_role("\n".join(lines[start - 1:end]))
        result.append(ReviewSpan(start, end, kind, i, role=role, member_indexes=(i,)))
        i += 1
    return result


def group_heading_with_first_paragraph(
    chunks: Sequence[RawSpan], lines: Sequence[str]
) -> List[ReviewSpan]:
    """Zoomed grouping: a standalone heading with its first prose paragraph."""
    return group_chunks(chunks, lines, "zoomed")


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
