"""Journal article segmentation regression tests (no external dependencies)."""

import unittest

from journal_blocks import (
    group_chunks,
    group_heading_with_first_paragraph,
    normalize_mode,
    replace_line_span_preserving_endings,
    section_heading_title,
)


class HeadingIntroGroupingTests(unittest.TestCase):
    def test_section_is_combined_with_first_paragraph_only(self):
        lines = [
            r"\section{Introduction}", "", "Opening scientific claim.", "",
            r"\begin{equation}", "x=y", r"\end{equation}",
        ]
        spans = group_heading_with_first_paragraph(
            [(1, 1, "heading"), (3, 3, "paragraph"), (5, 7, "equation")], lines,
        )
        self.assertEqual(len(spans), 2)
        self.assertEqual((spans[0].start_line, spans[0].end_line, spans[0].kind),
                         (1, 3, "paragraph"))
        self.assertEqual(spans[0].source_index, 1)
        self.assertEqual((spans[0].heading_start_line, spans[0].heading_end_line), (1, 1))
        self.assertEqual(spans[1].source_index, 2)

    def test_optional_title_nested_braces_and_label(self):
        lines = [
            r"\subsection[Short]{Long \textbf{nested} title}",
            r"\label{sec:nested}", "", "% Reviewer comment", "First paragraph.",
        ]
        spans = group_heading_with_first_paragraph(
            [(1, 2, "heading"), (5, 5, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].end_line, 5)
        self.assertEqual(section_heading_title(lines[0]), r"Long \textbf{nested} title")

    def test_run_in_heading_already_containing_prose_not_merged(self):
        lines = [r"\paragraph{Motivation} The existing first sentence.", "Next paragraph."]
        spans = group_heading_with_first_paragraph(
            [(1, 1, "heading"), (2, 2, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 2)

    def test_never_cross_a_figure_or_other_heading(self):
        lines = [
            r"\section{Results}", r"\begin{figure}", r"\end{figure}",
            "Discussion of figure.", r"\subsection{Analysis}", "Analysis paragraph.",
        ]
        spans = group_heading_with_first_paragraph(
            [(1, 1, "heading"), (2, 3, "figure"), (4, 4, "paragraph"),
             (5, 5, "heading"), (6, 6, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 4)
        self.assertEqual(spans[0].kind, "heading")
        self.assertEqual(spans[3].kind, "paragraph")
        self.assertEqual(spans[3].heading_start_line, 5)

    def test_document_frontmatter_is_not_a_section(self):
        lines = [r"\title{The Paper}", "Body text."]
        spans = group_heading_with_first_paragraph(
            [(1, 1, "heading"), (2, 2, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 2)

    def test_gap_with_nonmetadata_command_is_not_merged(self):
        lines = [r"\section{Methods}", r"\clearpage", "The methods."]
        spans = group_heading_with_first_paragraph(
            [(1, 1, "heading"), (3, 3, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 2)

    def test_multiline_headings_are_supported(self):
        lines = [r"\section{A very", r"long {nested} heading}", "", "Opening paragraph."]
        spans = group_heading_with_first_paragraph(
            [(1, 2, "heading"), (4, 4, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].start_line, 1)
        self.assertEqual(spans[0].end_line, 4)

    def test_comment_only_separator_is_safe(self):
        lines = [r"\section*{Related Work}", "% editorial comment", "", "A review."]
        spans = group_heading_with_first_paragraph(
            [(1, 1, "heading"), (4, 4, "paragraph")], lines,
        )
        self.assertEqual(len(spans), 1)

    def test_edit_preserves_crlf_and_unaffected_lines(self):
        source = "\\section{Intro}\r\n\r\nOld text.\r\nNext text.\r\n"
        edited, old_text = replace_line_span_preserving_endings(
            source, 1, 3, "\\section{Intro}\n\nNew text."
        )
        self.assertEqual(old_text, "\\section{Intro}\n\nOld text.")
        self.assertEqual(edited, "\\section{Intro}\r\n\r\nNew text.\r\nNext text.\r\n")

    def test_edit_preserves_missing_final_newline(self):
        source = "First line\nSecond line"
        edited, _ = replace_line_span_preserving_endings(source, 2, 2, "Changed line")
        self.assertEqual(edited, "First line\nChanged line")

    def test_edit_rejects_bad_line_range(self):
        with self.assertRaises(ValueError):
            replace_line_span_preserving_endings("one\n", 1, 2, "bad")

    def test_heading_attaches_across_comment_chunk(self):
        lines = [r"\section{Intro}", "% note", "", "First paragraph."]
        spans = group_chunks(
            [(1, 1, "heading"), (2, 2, "comment"), (4, 4, "paragraph")], lines, "zoomed"
        )
        self.assertEqual(len(spans), 1)
        self.assertEqual((spans[0].start_line, spans[0].end_line, spans[0].source_index), (1, 4, 2))
        self.assertEqual(spans[0].member_indexes, (1, 2))

    def test_eagle_merges_section_including_figures_and_subsections(self):
        lines = [
            r"\section{One}", "Intro.", r"\begin{figure}", r"\end{figure}",
            r"\subsection{Sub}", "Sub text.", r"\section{Two}", "Second.",
        ]
        chunks = [
            (1, 1, "heading"), (2, 2, "paragraph"), (3, 4, "figure"),
            (5, 5, "heading"), (6, 6, "paragraph"), (7, 7, "heading"), (8, 8, "paragraph"),
        ]
        spans = group_chunks(chunks, lines, "eagle")
        self.assertEqual(len(spans), 2)
        self.assertEqual((spans[0].start_line, spans[0].end_line, spans[0].source_index), (1, 6, 1))
        self.assertEqual(spans[0].member_indexes, (1, 2, 3, 4))
        self.assertEqual((spans[1].start_line, spans[1].end_line, spans[1].source_index), (7, 8, 6))

    def test_legacy_mode_aliases(self):
        self.assertEqual(normalize_mode("fine"), "zoomed")
        self.assertEqual(normalize_mode("heading_paragraph"), "zoomed")
        self.assertEqual(normalize_mode("short"), "normal")
        self.assertEqual(normalize_mode("medium"), "normal")
        self.assertEqual(normalize_mode("section"), "eagle")
        self.assertEqual(normalize_mode("unknown"), "normal")


if __name__ == "__main__":
    unittest.main()
