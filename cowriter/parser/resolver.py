# SPDX-License-Identifier: Apache-2.0
"""Cross-file Include Resolver and Semantic Document Graph Builder for LaTeX."""

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .ast import (
    Block,
    CitationUsage,
    DiagnosticIssue,
    DocumentGraph,
    FigureUsage,
    LabelDef,
    RefUsage,
)
from .bib import parse_bibtex_file
from .extractor import (
    extract_caption,
    extract_citations,
    extract_graphics,
    extract_inline_comments,
    extract_labels,
    extract_refs,
    extract_subpanels,
)
from .segmenter import segment_lines
from .tokenizer import extract_macro_call, find_all_macro_calls

INCLUDE_COMMANDS = ("input", "include", "subfile")
BIB_COMMANDS = ("bibliography", "addbibresource")


def resolve_include_path(raw_target: str, parent_file: Path, project_root: Path) -> Optional[Path]:
    """
    Resolves an \\input or \\include target to an existing absolute Path
    strictly confined within project_root.
    Handles omission of the .tex extension and paths relative to parent or root.
    """
    clean_target = raw_target.strip()
    if not clean_target or "\x00" in clean_target or Path(clean_target).is_absolute():
        return None
    root_resolved = project_root.resolve()
    candidates = []

    # Try as given and with .tex appended
    variants = [clean_target]
    if not clean_target.endswith(".tex"):
        variants.append(clean_target + ".tex")

    for v in variants:
        # 1. Relative to parent file directory
        p1 = (parent_file.parent / v).resolve()
        candidates.append(p1)
        # 2. Relative to project root
        p2 = (root_resolved / v).resolve()
        candidates.append(p2)

    for c in candidates:
        if c.is_file() and c.is_relative_to(root_resolved):
            return c

    return None


def parse_tex_file_blocks(
    full_path: Path,
    rel_path: str,
    state: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Parses a single .tex file into lossless line-span blocks with rich metadata.
    Preserves full backward compatibility with the Cowriter review state and editor UI.
    """
    if not full_path.exists():
        return []
    text = full_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    raw_chunks = segment_lines(lines)
    blocks: List[Dict[str, Any]] = []
    current_section = "Root"
    state_blocks = (state or {}).get("blocks", {})

    for idx, (s_line, e_line, kind) in enumerate(raw_chunks):
        chunk_lines = lines[s_line - 1 : e_line]
        chunk_text = "\n".join(chunk_lines)

        if kind == "heading":
            # Extract section/chapter title
            for hcmd in ("chapter", "section", "subsection", "subsubsection", "paragraph"):
                call = extract_macro_call(chunk_text, hcmd)
                if call and call.get("req_arg"):
                    current_section = call["req_arg"].strip()
                    break

        content_hash = hashlib.sha1(chunk_text.strip().encode("utf-8")).hexdigest()[:10]
        stable_key = f"{rel_path}::block_{idx}"
        saved = state_blocks.get(stable_key, {})

        citations = extract_citations(chunk_text)
        refs = extract_refs(chunk_text)
        labels = extract_labels(chunk_text)
        inline_comments = extract_inline_comments(chunk_text)
        
        short_caption, full_caption = ("", "")
        if kind in ("figure", "table"):
            short_caption, full_caption = extract_caption(chunk_text)
        caption_text = full_caption or short_caption

        # Resolve graphics paths
        graphics_info = extract_graphics(chunk_text)
        subpanels = extract_subpanels(caption_text, chunk_text) if kind == "figure" else []

        blocks.append({
            "id": stable_key,
            "index": idx,
            "file": rel_path,
            "start_line": s_line,
            "end_line": e_line,
            "kind": kind,
            "section": current_section,
            "content": chunk_text,
            "content_hash": content_hash,
            "citations": citations,
            "refs": refs,
            "labels": labels,
            "figures": graphics_info,
            "subpanels": subpanels,
            "caption": caption_text,
            "inline_comments": inline_comments,
            "status": saved.get("status", "unreviewed"),
            "comment": saved.get("comment", ""),
            "prof_comment": saved.get("prof_comment", ""),
            "prof_resolved": saved.get("prof_resolved", False),
            "todos": saved.get("todos", []),
            "original_snapshot": saved.get("original_snapshot", chunk_text),
            "questions": [{**q, "answer_revision": q.get("answer_revision", 0)} for q in saved.get("questions", [])],
            "removed_questions": [{**q, "answer_revision": q.get("answer_revision", 0)} for q in saved.get("removed_questions", [])],
            "chat_history": saved.get("chat_history", []),
            "grammar_suggestions": saved.get("grammar_fixes", []),
            "figure_analysis": saved.get("figure_analysis", None),
        })

    return blocks


def build_document_graph(
    root_file: Path,
    project_root: Optional[Path] = None,
    state: Optional[Dict[str, Any]] = None,
) -> DocumentGraph:
    """
    Recursively builds the complete project document graph starting from root_file.
    Resolves inputs, verifies labels and cross-references, links citations to BibTeX entries.
    """
    root_file = root_file.resolve()
    if project_root is None:
        project_root = root_file.parent
    else:
        project_root = project_root.resolve()

    graph = DocumentGraph(root_file=root_file, project_root=project_root)

    visited_files: Set[Path] = set()
    call_stack: List[Path] = []

    def traverse(file_path: Path):
        canonical = file_path.resolve()
        if canonical in call_stack:
            # Cycle detected
            cycle_chain = " -> ".join([p.name for p in call_stack] + [canonical.name])
            graph.diagnostics.append(
                DiagnosticIssue(
                    severity="error",
                    code="CIRCULAR_INCLUDE",
                    message=f"Circular include detected: {cycle_chain}",
                    file=canonical,
                    line=1,
                )
            )
            return

        call_stack.append(canonical)
        visited_files.add(canonical)

        try:
            rel = canonical.relative_to(project_root).as_posix()
        except ValueError:
            rel = canonical.name

        # Parse blocks
        block_dicts = parse_tex_file_blocks(canonical, rel, state)
        for bd in block_dicts:
            b_obj = Block(
                id=bd["id"],
                index=bd["index"],
                file=bd["file"],
                start_line=bd["start_line"],
                end_line=bd["end_line"],
                kind=bd["kind"],
                section=bd["section"],
                content=bd["content"],
                content_hash=bd["content_hash"],
                citations=bd["citations"],
                refs=bd["refs"],
                labels=bd["labels"],
                caption=bd.get("caption", ""),
                subpanels=bd.get("subpanels", []),
                inline_comments=bd.get("inline_comments", []),
            )
            graph.blocks[b_obj.id] = b_obj

            # Register labels
            for lbl in b_obj.labels:
                if lbl in graph.labels:
                    existing = graph.labels[lbl]
                    graph.diagnostics.append(
                        DiagnosticIssue(
                            severity="warning",
                            code="DUPLICATE_LABEL",
                            message=f"Duplicate label definition '\\label{{{lbl}}}'. Already defined in {existing.file.name}:{existing.line}.",
                            file=canonical,
                            line=b_obj.start_line,
                            block_id=b_obj.id,
                        )
                    )
                else:
                    graph.labels[lbl] = LabelDef(
                        name=lbl,
                        file=canonical,
                        line=b_obj.start_line,
                        kind=b_obj.kind,
                        block_id=b_obj.id,
                    )

            # Register refs
            for r in b_obj.refs:
                graph.references.append(
                    RefUsage(
                        key=r,
                        file=canonical,
                        line=b_obj.start_line,
                        block_id=b_obj.id,
                    )
                )

            # Register citations
            for c in b_obj.citations:
                graph.citations.append(
                    CitationUsage(
                        key=c,
                        file=canonical,
                        line=b_obj.start_line,
                        block_id=b_obj.id,
                    )
                )

        # Scan text for includes and bibliographies
        content = canonical.read_text(encoding="utf-8", errors="replace")
        
        # Check bib files
        for bib_cmd in BIB_COMMANDS:
            for call in find_all_macro_calls(content, bib_cmd):
                raw_bibs = call.get("req_arg", "")
                for raw_b in raw_bibs.split(","):
                    b_target = raw_b.strip()
                    if not b_target:
                        continue
                    if not b_target.endswith(".bib"):
                        b_target += ".bib"
                    bib_p1 = (canonical.parent / b_target).resolve()
                    bib_p2 = (project_root / b_target).resolve()
                    resolved_bib = bib_p1 if bib_p1.is_file() else (bib_p2 if bib_p2.is_file() else None)
                    if resolved_bib:
                        if resolved_bib not in graph.bib_files:
                            graph.bib_files.append(resolved_bib)
                            parsed_entries = parse_bibtex_file(resolved_bib)
                            graph.bib_entries.update(parsed_entries)
                    else:
                        graph.diagnostics.append(
                            DiagnosticIssue(
                                severity="warning",
                                code="MISSING_BIB_FILE",
                                message=f"Bibliography file '{raw_b}' not found.",
                                file=canonical,
                                line=1,
                            )
                        )

        # Check includes
        for inc_cmd in INCLUDE_COMMANDS:
            for call in find_all_macro_calls(content, inc_cmd):
                target = call.get("req_arg", "")
                if not target:
                    continue
                inc_path = resolve_include_path(target, canonical, project_root)
                if inc_path:
                    graph.include_tree.setdefault(canonical, []).append(inc_path)
                    traverse(inc_path)
                else:
                    graph.diagnostics.append(
                        DiagnosticIssue(
                            severity="error",
                            code="UNRESOLVED_INCLUDE",
                            message=f"Include file '\\{inc_cmd}{{{target}}}' could not be resolved.",
                            file=canonical,
                            line=1,
                        )
                    )

        call_stack.pop()

    # Start traversal
    traverse(root_file)

    # Cross-reference analysis: find missing labels
    for ref in graph.references:
        if ref.key not in graph.labels:
            graph.diagnostics.append(
                DiagnosticIssue(
                    severity="warning",
                    code="UNRESOLVED_REFERENCE",
                    message=f"Reference target '\\ref{{{ref.key}}}' is not defined in any document.",
                    file=ref.file,
                    line=ref.line,
                    block_id=ref.block_id,
                )
            )

    # Citation analysis: find missing bib keys
    if graph.bib_files:
        for cit in graph.citations:
            if cit.key not in graph.bib_entries:
                graph.diagnostics.append(
                    DiagnosticIssue(
                        severity="warning",
                        code="UNRESOLVED_CITATION",
                        message=f"Citation key '\\cite{{{cit.key}}}' is not defined in any bibliography file.",
                        file=cit.file,
                        line=cit.line,
                        block_id=cit.block_id,
                    )
                )

    return graph
