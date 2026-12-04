# SPDX-License-Identifier: Apache-2.0
"""Lossless Block Segmenter for LaTeX files.

Partitions a LaTeX document into semantic, contiguous blocks:
- Headings (\\chapter, \\section, ...) + optional attached \\label
- Floats (figure, table, algorithm) with nested sub-environment tracking
- Comments (multi-line comment banners or standalone notes)
- Paragraphs with embedded math and lists
"""

import re
from typing import List, Tuple

from .tokenizer import (
    MATH_ENVIRONMENTS,
    STRUCTURAL_FLOAT_ENVIRONMENTS,
    extract_balanced_group,
)

HEADING_NAMES = (
    "chapter",
    "section",
    "subsection",
    "subsubsection",
    "paragraph",
    "subparagraph",
    "part",
)

FLOAT_ENVS = set(STRUCTURAL_FLOAT_ENVIRONMENTS) | {
    "figure*",
    "table*",
    "algorithm*",
    "sidewaysfigure",
    "sidewaystable",
    "wrapfigure",
    "wraptable",
}

LIST_ENVS = {"itemize", "enumerate", "description"}

# Environments whose body may contain blank lines but must remain a single block.
# Keep in sync with journal_blocks.ROLE_ENVIRONMENTS (checked by a test).
ATOMIC_ENVS = {
    "abstract", "proof", "theorem", "lemma", "proposition", "corollary",
    "definition", "remark", "claim", "conjecture", "assumption", "example",
}


def segment_lines(lines: List[str]) -> List[Tuple[int, int, str]]:
    """
    Scans a list of lines and partitions them into (start_line_1based, end_line_1based, kind).
    kind is one of: 'heading', 'figure', 'table', 'algorithm', 'comment', 'paragraph'.
    """
    raw_chunks: List[Tuple[int, int, str]] = []
    n = len(lines)
    i = 0

    heading_pat = re.compile(
        rf"^\s*\\({'|'.join(HEADING_NAMES)})\*?\s*(\[|\{{)"
    )
    env_begin_pat = re.compile(r"\\begin\{([a-zA-Z0-9*]+)\}")
    env_end_pat = re.compile(r"\\end\{([a-zA-Z0-9*]+)\}")

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Skip blank lines between blocks
        if not stripped:
            i += 1
            continue

        # 1. Multi-line comment banner or commented-out block
        if stripped.startswith("%"):
            start = i
            while i < n and lines[i].strip().startswith("%"):
                i += 1
            raw_chunks.append((start + 1, i, "comment"))
            continue

        # 2. Structural environment (figure, table, algorithm)
        # Check if line begins a float environment
        float_match = None
        for match in env_begin_pat.finditer(line):
            env_name = match.group(1)
            if env_name in FLOAT_ENVS or env_name.startswith("figure") or env_name.startswith("table"):
                float_match = env_name
                break

        if float_match:
            start = i
            depth = 1
            target_env = float_match.rstrip("*")  # handle base name for matching
            i += 1
            while i < n and depth > 0:
                cur = lines[i]
                for end_m in env_end_pat.finditer(cur):
                    if end_m.group(1).rstrip("*") == target_env:
                        depth -= 1
                for beg_m in env_begin_pat.finditer(cur):
                    if beg_m.group(1).rstrip("*") == target_env:
                        depth += 1
                i += 1

            kind = "figure" if "figure" in target_env else ("table" if "table" in target_env else "algorithm")
            raw_chunks.append((start + 1, i, kind))
            continue

        # 3. Section / Chapter heading (+ optional multi-line title and optional immediate \label)
        hm = heading_pat.match(line)
        if hm:
            start = i
            # Check if heading title braces close on the same line or subsequent lines
            joined = line
            cur_idx = i
            while cur_idx < n and "{" in joined:
                brace_res = extract_balanced_group(joined, joined.find("{"), "{", "}")
                if brace_res:
                    break
                cur_idx += 1
                if cur_idx < n:
                    joined += "\n" + lines[cur_idx]
            i = max(i + 1, cur_idx + 1) if cur_idx < n else i + 1

            # Check if immediate next non-empty line is a \label{...}
            if i < n and lines[i].strip().startswith("\\label{"):
                i += 1

            raw_chunks.append((start + 1, i, "heading"))
            continue

        # 4. Regular paragraph (including inline math, display equation, or lists)
        start = i
        math_or_list_depth = 0
        tracked_envs = MATH_ENVIRONMENTS | LIST_ENVS | ATOMIC_ENVS

        while i < n:
            cur = lines[i]
            cur_s = cur.strip()

            # If we hit an empty line and depth is 0, end paragraph
            if not cur_s and math_or_list_depth <= 0:
                break

            # If we encounter a new float or heading at depth 0, end paragraph before it
            if i > start and math_or_list_depth <= 0:
                if heading_pat.match(cur):
                    break
                # Float check
                is_new_float = False
                for match in env_begin_pat.finditer(cur):
                    if match.group(1) in FLOAT_ENVS or match.group(1).startswith("figure") or match.group(1).startswith("table"):
                        is_new_float = True
                        break
                if is_new_float:
                    break
                # Multi-line comment banner
                if cur_s.startswith("%") and i + 1 < n and lines[i + 1].strip().startswith("%"):
                    break

            # Update math / list depth
            for beg_m in env_begin_pat.finditer(cur):
                if beg_m.group(1) in tracked_envs:
                    math_or_list_depth += 1
            for end_m in env_end_pat.finditer(cur):
                if end_m.group(1) in tracked_envs:
                    math_or_list_depth = max(0, math_or_list_depth - 1)

            i += 1

        raw_chunks.append((start + 1, i, "paragraph"))

    return raw_chunks
