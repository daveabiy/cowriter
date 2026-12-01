"""Journal-block grouping against the real segmenter and server write paths."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import journal_blocks
import server as app
from parser import segmenter

FILE = "ch/test.tex"


class JournalFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("THESIS_ROOT", "STATE_DIR", "BACKUP_DIR", "LOGS_DIR", "CACHE_DIR"):
            value = self.root if name == "THESIS_ROOT" else self.root / name.lower()
            value.mkdir(exist_ok=True)
            self._patch(name, value)
        self._patch("STATE_FILE", app.STATE_DIR / "review_state.json")
        self._patch("export_chapter_qa_log_markdown", return_value="test_qa.md")
        (self.root / "ch").mkdir()
        self.path = self.root / FILE

    def _patch(self, name, value=None, **kwargs):
        p = patch.object(app, name, **kwargs) if kwargs else patch.object(app, name, value)
        p.start()
        self.addCleanup(p.stop)

    def write(self, text, newline="\n"):
        self.path.write_bytes(text.replace("\n", newline).encode("utf-8"))

    def blocks(self):
        return app.parse_tex_into_blocks(FILE, app.load_state())


class JournalIntegrationTests(JournalFixture):
    def test_role_environments_match_segmenter(self):
        self.assertEqual(set(journal_blocks.ROLE_ENVIRONMENTS), segmenter.ATOMIC_ENVS)

    def test_heading_merges_with_first_paragraph_and_keeps_raw_id(self):
        self.write("\\section{Intro}\n\\label{sec:i}\n\nFirst.\n\nSecond.\n")
        first, second = self.blocks()
        self.assertEqual((first["id"], first["index"]), (FILE + "::block_1", 0))
        self.assertEqual((second["id"], second["index"]), (FILE + "::block_2", 1))
        self.assertEqual(first["section"], "Intro")
        self.assertTrue(first["heading_content"].startswith("\\section{Intro}"))
        self.assertEqual(first["source_block_index"], 1)
        self.assertEqual(second["section"], "Intro")

    def test_nested_title_is_balanced(self):
        self.write("\\section{A \\textbf{bold} title}\nBody.\n")
        self.assertEqual(self.blocks()[0]["section"], "A \\textbf{bold} title")

    def test_abstract_with_blank_lines_is_one_block(self):
        self.write("\\begin{abstract}\nOne.\n\nTwo.\n\\end{abstract}\n\nAfter.\n")
        abstract, after = self.blocks()
        self.assertEqual(abstract["role"], "abstract")
        self.assertEqual((abstract["start_line"], abstract["end_line"]), (1, 5))
        self.assertIsNone(after["role"])

    def test_theorem_proof_and_frontmatter_roles(self):
        self.write("\\title{T}\n\\author{A}\n\n\\section{S}\n\n"
                   "\\begin{theorem}\nX.\n\nY.\n\\end{theorem}\n\n"
                   "\\begin{proof}\nZ.\n\\end{proof}\n")
        roles = [(b["kind"], b["role"]) for b in self.blocks()]
        self.assertEqual(roles, [("paragraph", "frontmatter"), ("heading", None),
                                 ("paragraph", "theorem"), ("paragraph", "proof")])

    def test_questions_on_old_heading_or_raw_id_land_on_merged_card(self):
        self.write("\\section{S}\n\nFirst.\n\nSecond.\n")
        q = {"id": "q1", "question": "Why?", "answer": ""}
        app.save_state({"blocks": {FILE + "::block_2": {"questions": [q]}}, "citations": {}})
        first, second = self.blocks()
        self.assertEqual(first["questions"], [])
        self.assertEqual([x["id"] for x in second["questions"]], ["q1"])
        self.assertEqual(second["questions"][0]["block_index"], 1)

    def test_save_answer_checks_card_index_not_id_suffix(self):
        self.write("\\section{S}\n\nFirst.\n\nSecond.\n")
        block_id = FILE + "::block_2"
        app.save_state({"blocks": {block_id: {"questions": [
            {"id": "q1", "question": "Why?", "answer": ""}]}}, "citations": {}})
        ok = app.save_interview_answer(block_id, "q1", "a", rel_file=FILE, block_index=1)
        self.assertTrue(ok["ok"])
        with self.assertRaises(app.InterviewAnswerError) as ctx:
            app.save_interview_answer(block_id, "q1", "b", rel_file=FILE, block_index=2)
        self.assertEqual(ctx.exception.status, 409)

    def test_update_preserves_crlf_and_missing_final_newline(self):
        self.write("\\section{S}\n\nFirst.\n\nLast.", "\r\n")
        card = self.blocks()[1]
        app.update_block_in_file(
            FILE, card["start_line"], card["end_line"], "Edited.\nTwo lines.",
            "reviewed", "", [], card["id"], expected_source_hash=card["content_hash"],
        )
        self.assertEqual(self.path.read_bytes(),
                         b"\\section{S}\r\n\r\nFirst.\r\n\r\nEdited.\r\nTwo lines.")

    def test_update_conflict_when_file_changed(self):
        self.write("\\section{S}\n\nFirst.\n")
        card = self.blocks()[0]
        self.write("\\section{S}\n\nChanged elsewhere.\n")
        with self.assertRaises(app.SourceConflictError) as ctx:
            app.update_block_in_file(
                FILE, card["start_line"], card["end_line"], "Mine.",
                "reviewed", "", [], card["id"], expected_source_hash=card["content_hash"],
            )
        self.assertEqual(ctx.exception.status, 409)
        self.assertIn(b"Changed elsewhere.", self.path.read_bytes())

    def test_insert_preserves_crlf(self):
        self.write("One.\n\nTwo.\n", "\r\n")
        app.insert_block_in_file(FILE, 1, "New.")
        self.assertEqual(self.path.read_bytes(), b"One.\r\n\r\nNew.\r\n\r\n\r\nTwo.\r\n")


WORDS = " ".join(["word"] * 100)
SAMPLE = (
    "\\section{S}\n\n" + WORDS + " one.\n\n" + WORDS + " two.\n\n" + WORDS + " three.\n\n"
    "\\begin{figure}\nX\n\\end{figure}\n\nAfter figure.\n"
)


class AdaptiveGroupingTests(JournalFixture):
    def cards(self, mode=None, **kwargs):
        if mode:
            app.set_grouping(mode, **kwargs)
        return self.blocks()

    def test_card_counts_per_mode(self):
        self.write(SAMPLE)
        counts = {m: len(self.cards(m)) for m in journal_blocks.GROUPING_MODES}
        # fine: heading, 3 paragraphs, figure, paragraph
        self.assertEqual(counts, {"fine": 6, "heading_paragraph": 5, "short": 4,
                                  "medium": 3, "section": 3})

    def test_ids_stay_first_paragraph_and_figure_is_a_boundary(self):
        self.write(SAMPLE)
        cards = self.cards("section")
        self.assertEqual(cards[0]["id"], FILE + "::block_1")
        self.assertEqual(cards[0]["member_ids"], [FILE + f"::block_{i}" for i in (1, 2, 3)])
        self.assertEqual(cards[1]["kind"], "figure")
        self.assertEqual(cards[2]["content"], "After figure.")

    def test_file_override_and_reset(self):
        self.write(SAMPLE)
        app.set_grouping("section")
        app.set_grouping("fine", FILE)
        self.assertEqual(len(self.blocks()), 6)
        self.assertTrue(app.grouping_info(app.load_state(), FILE)["file_override"])
        app.set_grouping(None, FILE, reset=True)
        self.assertEqual(len(self.blocks()), 3)
        with self.assertRaises(ValueError):
            app.set_grouping("nope")

    def test_status_is_lowest_and_save_propagates_to_members(self):
        self.write(SAMPLE)
        app.save_state({"blocks": {
            FILE + "::block_1": {"status": "verified"},
            FILE + "::block_2": {"status": "needs_work", "comment": "tighten this"},
        }, "citations": {}})
        card = self.cards("section")[0]
        self.assertEqual(card["status"], "unreviewed")  # block_3 has no state yet
        self.assertEqual(card["comment"], "tighten this")
        app.update_block_in_file(
            FILE, card["start_line"], card["end_line"], card["content"], "verified",
            card["comment"] + "\nalso merge", [], card["id"],
            expected_source_hash=card["content_hash"],
        )
        card = self.blocks()[0]
        self.assertEqual(card["status"], "verified")
        self.assertEqual(card["comment"], "tighten this\nalso merge")
        fine = self.cards("fine")
        self.assertEqual({b["status"] for b in fine[:4]} - {"verified"}, {"unreviewed"})  # heading only
        self.assertEqual([b["status"] for b in fine[1:4]], ["verified"] * 3)
        self.assertEqual(sum(1 for b in fine if b["comment"]), 1)

    def test_member_questions_land_on_the_card_once(self):
        self.write(SAMPLE)
        q = {"id": "q9", "question": "Why?", "answer": ""}
        app.save_state({"blocks": {FILE + "::block_3": {"questions": [q]}}, "citations": {}})
        card = self.cards("section")[0]
        self.assertEqual([x["id"] for x in card["questions"]], ["q9"])

    def test_summarize_questions_llm_and_local_fallback(self):
        self.write(SAMPLE)
        app.save_state({"blocks": {FILE + "::block_1": {"questions": [
            {"id": "a", "question": "Define x?", "answer": "done", "category": "clarity"},
            {"id": "b", "question": "Why this unit?", "answer": "", "category": "units"},
        ]}}, "citations": {}})
        app.set_grouping("section")
        with patch.object(app, "call_local_llm", return_value="Theme summary"):
            out = app.summarize_questions(FILE, "card", 0)
        self.assertEqual((out["source"], out["summary"], out["count"], out["open"]),
                         ("llm", "Theme summary", 2, 1))
        with patch.object(app, "call_local_llm", side_effect=RuntimeError("offline")):
            out = app.summarize_questions(FILE, "file")
        self.assertEqual(out["source"], "local")
        self.assertIn("[open] card 1: Why this unit?", out["summary"])
        self.assertEqual(app.summarize_questions(FILE, "card", 1)["count"], 0)


if __name__ == "__main__":
    unittest.main()
