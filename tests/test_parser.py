"""Comprehensive Unit Tests for Cowriter's Lossless LaTeX Parser and Document Graph."""

import tempfile
from pathlib import Path
import pytest

from cowriter.parser.ast import Block, DocumentGraph
from cowriter.parser.tokenizer import (
    extract_balanced_group,
    extract_macro_call,
    find_all_macro_calls,
    is_escaped,
    split_comment,
)
from cowriter.parser.extractor import (
    extract_caption,
    extract_citations,
    extract_graphics,
    extract_inline_comments,
    extract_labels,
    extract_refs,
    extract_subpanels,
)
from cowriter.parser.segmenter import segment_lines
from cowriter.parser.bib import parse_bibtex
from cowriter.parser.resolver import build_document_graph, parse_tex_file_blocks


def test_is_escaped():
    text = r"Normal \% and \\% and \\\% done"
    # % at index 8: preceded by \ (escaped)
    idx1 = text.find(r"\%") + 1
    assert is_escaped(text, idx1) is True

    # % at index 18: preceded by \\ (escaped backslash, so % is NOT escaped)
    idx2 = text.find(r"\\%") + 2
    assert is_escaped(text, idx2) is False

    # % at index 28: preceded by \\\ (escaped backslash + backslash, so % IS escaped)
    idx3 = text.find(r"\\\%") + 3
    assert is_escaped(text, idx3) is True


def test_split_comment():
    # 1. Plain line
    assert split_comment("Normal text here") == ("Normal text here", None)
    # 2. Plain comment
    assert split_comment("Code % this is comment") == ("Code ", "% this is comment")
    # 3. Escaped percent
    assert split_comment(r"Value is 100\% correct") == (r"Value is 100\% correct", None)
    # 4. Escaped percent with trailing comment
    assert split_comment(r"100\% done % comment") == (r"100\% done ", "% comment")


def test_extract_balanced_group():
    text = r"Prefix {\textbf{bold and \emph{italic}} and more} suffix"
    res = extract_balanced_group(text, 0)
    assert res is not None
    content, start, end = res
    assert content == r"\textbf{bold and \emph{italic}} and more"
    assert text[end:] == " suffix"

    # Escaped braces inside
    text2 = r"Data \{with\} {actual {group}} end"
    res2 = extract_balanced_group(text2, 0)
    assert res2 is not None
    assert res2[0] == "actual {group}"


def test_extract_caption_nested():
    raw_tex = r"\caption[Short title]{Full caption with \textbf{bold text} and \eqref{eq:one}}."
    short_c, full_c = extract_caption(raw_tex)
    assert short_c == "Short title"
    assert full_c == r"Full caption with \textbf{bold text} and \eqref{eq:one}"


def test_extract_citations_and_refs():
    tex = r"""
    As demonstrated in \cite{goodfellow2014, ronneberger2015}, and later in
    \citep[see][p.~22]{kingma2013}, we refer to \cref{fig:arch,sec:results}
    and equation \eqref{eq:loss}.
    """
    cites = extract_citations(tex)
    assert "goodfellow2014" in cites
    assert "ronneberger2015" in cites
    assert "kingma2013" in cites
    assert len(cites) == 3

    refs = extract_refs(tex)
    assert "fig:arch" in refs
    assert "sec:results" in refs
    assert "eq:loss" in refs
    assert len(refs) == 3


def test_extract_subpanels():
    cap = "Reconstruction results: (a) Ground truth, (b) FBP, (c) Proposed."
    text = "In panel (a) and (b) we observe severe artifacts, whereas (c) is artifact-free."
    panels = extract_subpanels(cap, text)
    letters = [p["letter"] for p in panels]
    assert letters == ["a", "b", "c"]
    assert all(p["inCaption"] and p["inText"] for p in panels)


def test_bibtex_parser_advanced():
    bib_data = r"""
    @string{IEEE_TMI = "IEEE Transactions on Medical Imaging"}

    @article{ronneberger2015,
        author = {Olaf Ronneberger and Philipp Fischer and Thomas Brox},
        title = {U-Net: {Convolutional} Networks for {Biomedical} Image Segmentation},
        journal = IEEE_TMI,
        year = {2015},
        volume = {9351},
        pages = {234--241}
    }

    @book(goodfellow2016,
        author = "Ian Goodfellow and Yoshua Bengio",
        title = "Deep Learning",
        publisher = "MIT Press",
        year = 2016
    )
    """
    entries = parse_bibtex(bib_data)
    assert "ronneberger2015" in entries
    u_net = entries["ronneberger2015"]
    assert u_net["type"] == "article"
    assert "U-Net" in u_net["title"]
    assert u_net["journal"] == "IEEE Transactions on Medical Imaging"
    assert u_net["year"] == "2015"

    assert "goodfellow2016" in entries
    dl = entries["goodfellow2016"]
    assert dl["type"] == "book"
    assert dl["publisher"] == "MIT Press"
    assert dl["year"] == "2016"


def test_segment_lines_lossless():
    doc = """% Document Banner
% Authors: Research Group

\\section{Introduction}
\\label{sec:intro}

First paragraph discussing background with math:
\\begin{equation}
\\label{eq:one}
E = mc^2
\\end{equation}
and concluding sentence.

\\begin{figure}[htbp]
\\centering
\\includegraphics{figures/test.png}
\\caption{A test figure with \\textbf{nested} markup.}
\\label{fig:test}
\\end{figure}

Final paragraph with conclusion.
"""
    lines = doc.splitlines()
    raw_chunks = segment_lines(lines)

    # 1. Verify blocks partition the non-empty lines properly
    assert len(raw_chunks) == 5
    assert raw_chunks[0][2] == "comment"
    assert raw_chunks[1][2] == "heading"
    assert raw_chunks[2][2] == "paragraph"
    assert raw_chunks[3][2] == "figure"
    assert raw_chunks[4][2] == "paragraph"

    # 2. Verify all non-blank lines are fully covered
    last_end = 0
    for s_line, e_line, kind in raw_chunks:
        # Check skipped gap
        gap = lines[last_end : s_line - 1]
        assert all(line.strip() == "" for line in gap)
        # Check chunk content is non-empty
        chunk = lines[s_line - 1 : e_line]
        assert len(chunk) > 0
        last_end = e_line
    assert all(line.strip() == "" for line in lines[last_end:])


def test_document_graph_diagnostics(tmp_path: Path):
    # Set up a mini multi-file project with broken reference and broken cite
    main_tex = tmp_path / "main.tex"
    sub_tex = tmp_path / "section.tex"
    bib_file = tmp_path / "refs.bib"

    bib_file.write_text(r"""
    @article{valid_key,
        author = {Author, A.},
        title = {Valid Paper},
        year = {2024}
    }
    """)

    main_tex.write_text(r"""
    \documentclass{article}
    \bibliography{refs.bib}
    \begin{document}
    \input{section.tex}
    \section{Conclusion}
    \label{sec:conclusion}
    See \ref{sec:missing} and cite \cite{missing_key}.
    \end{document}
    """)

    sub_tex.write_text(r"""
    \section{Section 1}
    \label{sec:one}
    Valid cite \cite{valid_key} and ref \ref{sec:conclusion}.
    """)

    graph = build_document_graph(main_tex, tmp_path)

    # Check parsed counts
    assert len(graph.labels) == 2
    assert "sec:one" in graph.labels
    assert "sec:conclusion" in graph.labels
    assert len(graph.bib_entries) == 1
    assert "valid_key" in graph.bib_entries

    # Check diagnostics
    codes = {d.code for d in graph.diagnostics}
    assert "UNRESOLVED_REFERENCE" in codes
    assert "UNRESOLVED_CITATION" in codes
