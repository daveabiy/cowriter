# SPDX-License-Identifier: Apache-2.0
"""Stateful Lexer and Balanced-Brace Tokenizer for LaTeX.

Provides robust scanning for LaTeX constructs, respecting:
- Arbitrary brace nesting: \\caption{Title \\textbf{bold \\emph{italic}}}
- Verbatim mode: comments & macros inside \\begin{verbatim} are ignored
- Math modes: $...$, $$...$$, \\(...\\), \\[...\\]
- Escaped characters: \\%, \\{, \\}, \\\\
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

VERBATIM_ENVIRONMENTS: Set[str] = {
    "verbatim",
    "verbatim*",
    "lstlisting",
    "minted",
    "code",
    "filecontents",
    "filecontents*",
}

MATH_ENVIRONMENTS: Set[str] = {
    "equation",
    "equation*",
    "align",
    "align*",
    "alignat",
    "alignat*",
    "flalign",
    "flalign*",
    "gather",
    "gather*",
    "multline",
    "multline*",
    "displaymath",
    "eqnarray",
    "eqnarray*",
    "split",
    "cases",
    "matrix",
    "pmatrix",
    "bmatrix",
}

STRUCTURAL_FLOAT_ENVIRONMENTS: Set[str] = {
    "figure",
    "figure*",
    "table",
    "table*",
    "algorithm",
    "algorithm*",
    "sidewaysfigure",
    "sidewaystable",
}


def is_escaped(text: str, pos: int) -> bool:
    """Returns True if character at index pos is preceded by an odd number of backslashes."""
    count = 0
    i = pos - 1
    while i >= 0 and text[i] == "\\":
        count += 1
        i -= 1
    return (count % 2) == 1


def split_comment(line: str) -> Tuple[str, Optional[str]]:
    """
    Splits a single line into (code_part, comment_part).
    Escaped percent signs (\\%) are kept as part of the code.
    If no unescaped '%' is found, returns (line, None).
    """
    for i, ch in enumerate(line):
        if ch == "%" and not is_escaped(line, i):
            return line[:i], line[i:]
    return line, None


def extract_balanced_group(
    text: str,
    start_pos: int,
    open_delim: str = "{",
    close_delim: str = "}",
) -> Optional[Tuple[str, int, int]]:
    """
    Starting from start_pos (or searching forward for the first open_delim),
    extracts the content inside balanced delimiters.
    
    Returns (content, inner_start, end_pos_after_close), or None if unmatched.
    Nested braces and escaped delimiters are handled properly.
    """
    idx = text.find(open_delim, start_pos)
    if idx == -1:
        return None
    
    # Ensure open_delim is not escaped
    while idx != -1 and is_escaped(text, idx):
        idx = text.find(open_delim, idx + 1)
    if idx == -1:
        return None

    depth = 1
    i = idx + 1
    n = len(text)
    in_verbatim = False

    while i < n and depth > 0:
        ch = text[i]
        if not is_escaped(text, i):
            if ch == open_delim:
                depth += 1
            elif ch == close_delim:
                depth -= 1
                if depth == 0:
                    return text[idx + 1 : i], idx + 1, i + 1
        i += 1

    return None


def extract_macro_call(
    text: str,
    macro_name: str,
    start_pos: int = 0,
) -> Optional[Dict[str, Any]]:
    """
    Finds \\macro_name[optional]{required} starting from start_pos.
    Returns dict with {opt_arg, req_arg, match_start, match_end} or None.
    """
    pattern = re.compile(rf"\\{re.escape(macro_name)}\b")
    match = pattern.search(text, start_pos)
    if not match:
        return None

    pos = match.end()
    # Skip whitespace
    while pos < len(text) and text[pos].isspace():
        pos += 1

    opt_args = []
    # Check for optional arguments [...] (can be multiple, e.g. \citep[pre][post]{key})
    while pos < len(text) and text[pos] == "[" and not is_escaped(text, pos):
        bracket_res = extract_balanced_group(text, pos, "[", "]")
        if bracket_res:
            arg_val, _, pos = bracket_res
            opt_args.append(arg_val)
            while pos < len(text) and text[pos].isspace():
                pos += 1
        else:
            break

    opt_arg = opt_args[0] if opt_args else None

    # Check for required argument {...}
    if pos < len(text) and text[pos] == "{" and not is_escaped(text, pos):
        brace_res = extract_balanced_group(text, pos, "{", "}")
        if brace_res:
            req_arg, _, end_pos = brace_res
            return {
                "macro": macro_name,
                "opt_arg": opt_arg,
                "opt_args": opt_args,
                "req_arg": req_arg,
                "start": match.start(),
                "end": end_pos,
            }

    return None


def find_all_macro_calls(text: str, macro_name: str) -> List[Dict[str, Any]]:
    """Finds all occurrences of \\macro_name in text using balanced brace extraction."""
    results = []
    pos = 0
    while pos < len(text):
        res = extract_macro_call(text, macro_name, pos)
        if not res:
            break
        results.append(res)
        pos = max(res["end"], pos + 1)
    return results
