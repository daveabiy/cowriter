import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import action_layer as al
import server as app


class ActionLayerTests(unittest.TestCase):
    def test_defaults_do_not_mutate_and_fill_fields(self):
        original = {"id": "q1", "question": "Why?"}
        filled = al.with_action_defaults(original)
        self.assertEqual(original, {"id": "q1", "question": "Why?"})
        self.assertEqual(filled["status"], "open")
        self.assertEqual(filled["evidence_refs"], [])

    def test_validate_updates_whitelist_and_errors(self):
        self.assertEqual(al.validate_updates({"status": "done", "answer": "ignored"}), {"status": "done"})
        with self.assertRaises(ValueError):
            al.validate_updates({"action": "delete_everything"})
        with self.assertRaises(ValueError):
            al.validate_updates({"evidence_refs": "not-a-list"})

    def test_heuristic_action(self):
        self.assertEqual(al.heuristic_action({"question": "Should we re-run the ablation with fewer iterations?"}), "run_experiment")
        self.assertEqual(al.heuristic_action({"question": "Is the notation consistent across chapters?"}), "fix_consistency")
        self.assertEqual(al.heuristic_action({"question": "Which prior work showed this?"}), "cite")

    def test_clustering_groups_duplicates_within_one_file_only(self):
        a = {"id": "a", "file": "f1", "question": "How does this paragraph bridge the optimisation problem to the solution?", "target_quote": "volume"}
        b = {"id": "b", "file": "f1", "question": "How does this paragraph bridge the optimisation problem and the solution?", "target_quote": "volume"}
        c = {"id": "c", "file": "f2", "question": "How does this paragraph bridge the optimisation problem to the solution?", "target_quote": "volume"}
        d = {"id": "d", "file": "f1", "question": "What detector pixel size was used?", "target_quote": "pixel"}
        clusters = al.cluster_questions([a, b, c, d])
        self.assertEqual(clusters["b"], "a")
        self.assertEqual(clusters["c"], "c")
        self.assertEqual(clusters["d"], "d")

    def test_triage_survives_llm_failure(self):
        def boom(_messages):
            raise RuntimeError("bridge down")
        result = al.triage_questions([{"id": "q", "question": "Define the symbol"}], boom, lambda t: None)
        self.assertEqual(result["suggestions"]["q"]["source"], "heuristic")
        self.assertIn("bridge down", result["llm_error"])

    def test_triage_llm_overrides_only_valid_actions(self):
        questions = [{"id": "q1", "question": "x y z"}, {"id": "q2", "question": "p q r"}]
        reply = json.dumps({"q1": "cite", "q2": "nonsense", "ghost": "cite"})
        result = al.triage_questions(questions, lambda m: reply, json.loads)
        self.assertEqual(result["suggestions"]["q1"]["action"], "cite")
        self.assertEqual(result["suggestions"]["q1"]["source"], "llm")
        self.assertNotEqual(result["suggestions"]["q2"]["action"], "nonsense")
        self.assertNotIn("ghost", result["suggestions"])

    def test_scope_ordering(self):
        qs = [{"id": "l", "scope": "local"}, {"id": "t", "scope": "thesis"}, {"id": "s", "scope": "section"}]
        self.assertEqual([q["id"] for q in al.order_by_scope(qs)], ["t", "s", "l"])


class LedgerTests(unittest.TestCase):
    def test_seed_flag_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notation.tex").write_text("$\\phase$ & retrieved phase \\\\\n", encoding="utf-8")
            (root / "preamble.tex").write_text("\\newcommand{\\phase}{\\varphi}  % phi\n\\newcommand{\\loss}{L}  % loss\n", encoding="utf-8")
            (root / "notation.tex").write_text("$\\phase$ & retrieved phase \\\\\n$\\loss$ & loss function \\\\\n", encoding="utf-8")
            state = root / "state"
            ledger = al.load_ledger(state, root)
            by_id = {e["id"]: e for e in ledger["entries"]}
            self.assertEqual(by_id["notation_loss"]["aliases"], [])
            self.assertEqual(al.check_text_against_ledger("L is a letter in prose", ledger), [])
            ledger["entries"] = [by_id["notation_phase"]]
            self.assertEqual(ledger["entries"][0]["canonical"], "\\phase")
            flags = al.check_text_against_ledger("the phase $\\varphi$ is smooth, $\\varphiX$ no", ledger)
            self.assertEqual(len(flags), 1)
            self.assertEqual(flags[0]["canonical"], "\\phase")
            self.assertEqual(al.check_text_against_ledger("use $\\phase$", ledger), [])
            al.upsert_ledger_entry(state, {"name": "Fresnel number", "kind": "term", "aliases": ["Fresnel-number"]}, root)
            self.assertEqual(len(al.load_ledger(state)["entries"]), 3)
            self.assertTrue(al.delete_ledger_entry(state, "term_fresnel_number"))
            self.assertFalse(al.delete_ledger_entry(state, "missing"))

    def test_upsert_rejects_bad_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                al.upsert_ledger_entry(Path(tmp), {"name": "x", "kind": "bogus"})

    def test_figure_map_parsing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "code").mkdir()
            (root / "code" / "figure_map.md").write_text(
                "| Figure (LaTeX) | Chapter | Script | Reads (results.h5) | repo commit |\n"
                "|---|---|---|---|---|\n"
                "| figures/ch1/a.pdf | ch1 | code/a.py | r/a.h5 | TBD |\n"
                "| figures/ch2/b.pdf | ch2 | code/b.py | r/b.h5 | TBD |\n", encoding="utf-8")
            self.assertEqual(len(al.list_figure_map(root)), 2)
            rows = al.list_figure_map(root, "ch2")
            self.assertEqual(rows[0]["ref"], "figure_map:figures/ch2/b.pdf")


class ServerGlueTests(unittest.TestCase):
    def test_update_action_persists_only_whitelisted_and_falls_back(self):
        existing = {"id": "q1", "question": "Why?", "answer": "keep me"}
        saved = {}

        def fake_save(rel_file, questions):
            saved["q"] = questions[0]

        with patch.object(app, "update_question_in_store", return_value=False), \
             patch.object(app, "_find_question", side_effect=[existing, {**existing, "status": "planned"}]), \
             patch.object(app, "save_file_questions", side_effect=fake_save):
            out = app.update_question_action("f.tex", "q1", {"status": "planned", "answer": "hacked"})
        self.assertEqual(saved["q"]["status"], "planned")
        self.assertEqual(saved["q"]["answer"], "keep me")
        self.assertEqual(out["status"], "planned")

    def test_plan_is_advisory_and_survives_llm_failure(self):
        question = {"id": "q1", "question": "Re-run the sweep?", "answer": ""}
        ctx = {"block": {"index": 0}, "active_tex": "text with $\\varphi$", "context_text": "ctx"}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(app, "_find_question", return_value=question), \
             patch.object(app, "build_thesis_block_context", return_value=ctx), \
             patch.object(app, "STATE_DIR", Path(tmp)), \
             patch.object(app, "THESIS_ROOT", Path(tmp)), \
             patch.object(app, "call_local_llm", side_effect=RuntimeError("offline")):
            (Path(tmp) / "consistency_ledger.json").write_text(json.dumps({"version": 1, "entries": [
                {"id": "n", "kind": "notation", "name": "\\phase", "canonical": "\\phase", "aliases": ["\\varphi"], "note": ""}]}))
            out = app.plan_question("a/b.tex", 0, "q1")
        self.assertFalse(out["ok"])
        self.assertTrue(out["advisory_only"])
        self.assertEqual(out["action"], "run_experiment")
        self.assertEqual(out["deterministic_ledger_flags"][0]["canonical"], "\\phase")

    def test_triage_task_routes_to_routine_model(self):
        status = {"config": {"model": "claude-opus-5.5", "provider": "vscode_bridge", "routine_model": "auto",
                             "base_url": "http://x/v1", "api_key": "k", "temperature": 0.2, "max_tokens": 10},
                  "models": ["claude-opus-5.5", "claude-haiku-5.5"]}
        captured = {}

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"choices":[{"message":{"content":"{}"}}]}'

        def fake_urlopen(req, timeout=0):
            captured["model"] = json.loads(req.data)["model"]
            return Resp()

        with patch.object(app, "get_effective_llm_config", return_value=status["config"]), \
             patch.object(app, "load_state", return_value={}), \
             patch.object(app, "probe_local_llm_models", return_value=status), \
             patch.object(app.urllib.request, "urlopen", fake_urlopen):
            app.call_local_llm([{"role": "user", "content": "x"}], task="triage")
            self.assertEqual(captured["model"], "claude-haiku-5.5")
            app.call_local_llm([{"role": "user", "content": "x"}], task="interview")
            self.assertEqual(captured["model"], "claude-opus-5.5")


if __name__ == "__main__":
    unittest.main()
