# SPDX-License-Identifier: Apache-2.0
"""Deep Macro, Citation, Reference, Caption, and Subpanel Extractor for LaTeX."""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .tokenizer import (
    extract_balanced_group,
    extract_macro_call,
    find_all_macro_calls,
    is_escaped,
    split_comment,
)

CITE_COMMANDS = {
    "cite",
    "citep",
    "citet",
    "citeauthor",
    "citeyear",
    "citedate",
    "parencite",
    "textcite",
    "autocite",
    "footcite",
    "supercite",
    "fullcite",
}

REF_COMMANDS = {
    "ref",
    "eqref",
    "autoref",
    "cref",
    "Cref",
    "nameref",
    "pageref",
}


def extract_citations(text: str) -> List[str]:
    """
    Extracts all citation keys from LaTeX text using balanced brace parsing.
    Handles multiple keys e.g. \\cite{key1, key2} and optional arguments.
    """
    citations: List[str] = []
    seen: Set[str] = set()

    for cmd in CITE_COMMANDS:
        calls = find_all_macro_calls(text, cmd)
        for call in calls:
            req = call.get("req_arg", "")
            if not req:
                continue
            for raw_k in req.split(","):
                k = raw_k.strip()
                if k and not k.startswith("#") and k not in seen:
                    seen.add(k)
                    citations.append(k)

    return citations


def extract_refs(text: str) -> List[str]:
    """
    Extracts all cross-reference targets (e.g. \\ref{sec:intro}, \\cref{fig1,fig2}).
    """
    refs: List[str] = []
    seen: Set[str] = set()

    for cmd in REF_COMMANDS:
        calls = find_all_macro_calls(text, cmd)
        for call in calls:
            req = call.get("req_arg", "")
            if not req:
                continue
            for raw_r in req.split(","):
                r = raw_r.strip()
                # Ignore macro parameter placeholders like #1
                if r and not r.startswith("#") and r not in seen:
                    seen.add(r)
                    refs.append(r)

    return refs


def extract_labels(text: str) -> List[str]:
    """Extracts all \\label{...} target names."""
    labels: List[str] = []
    seen: Set[str] = set()

    calls = find_all_macro_calls(text, "label")
    for call in calls:
        req = call.get("req_arg", "").strip()
        if req and req not in seen:
            seen.add(req)
            labels.append(req)

    return labels


def extract_caption(text: str) -> Tuple[str, str]:
    """
    Extracts (short_caption, full_caption) from \\caption[short]{full}.
    Correctly handles arbitrary nested braces e.g. \\caption{A \\textbf{sample \\emph{test}}}.
    Returns ("", "") if no caption is found.
    """
    call = extract_macro_call(text, "caption")
    if not call:
        return "", ""
    short_cap = (call.get("opt_arg") or "").strip()
    full_cap = (call.get("req_arg") or "").strip()
    return short_cap, full_cap


def extract_graphics(text: str) -> List[Dict[str, str]]:
    """
    Extracts all \\includegraphics[options]{path} calls.
    Returns list of dicts with {'path': ..., 'options': ...}.
    """
    graphics = []
    calls = find_all_macro_calls(text, "includegraphics")
    for call in calls:
        raw_path = call.get("req_arg", "").strip()
        opt = call.get("opt_arg", "")
        if raw_path:
            graphics.append({"path": raw_path, "options": opt or ""})
    return graphics


def extract_subpanels(caption_text: str, main_text: str = "") -> List[Dict[str, Any]]:
    """
    Identifies subpanel references (a), (b), (c) etc. in caption and main text.
    """
    subpanel_pat = re.compile(r"\(([a-zA-Z0-9]{1,2})\)")
    cap_panels = set(subpanel_pat.findall(caption_text or ""))
    text_panels = set(subpanel_pat.findall(main_text or ""))
    all_letters = sorted(list(cap_panels | text_panels), key=lambda x: (len(x), x.lower()))

    results = []
    for letter in all_letters:
        results.append({
            "letter": letter,
            "inCaption": letter in cap_panels,
            "inText": letter in text_panels,
        })
    return results


def extract_inline_comments(text: str) -> List[str]:
    """Extracts line-level comment annotations (e.g. % TODO: check this)."""
    comments = []
    for line in text.splitlines():
        _, comment = split_comment(line)
        if comment:
            clean = comment.lstrip("%").strip()
            if clean:
                comments.append(clean)
    return comments
