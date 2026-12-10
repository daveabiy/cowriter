"""Offline regression tests: never call a paid model or modify review state."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import server as app


class EfficiencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = {"blocks": {}, "citations": {}}
        self.blocks = [dict(id=f"ch/test::{i}", index=i, content=text,
                            section="Test", start_line=i + 1, end_line=i + 1,
                            kind="paragraph", questions=[], labels=[], citations=[])
                       for i, text in enumerate(["Previous context.", "The sample_transmission is measured.", "Following context."])]
        for name, value in (("THESIS_ROOT", self.root), ("CACHE_DIR", self.root),
                            ("load_state", lambda: copy.deepcopy(self.state)),
                            ("save_state", lambda state: None),
                            ("parse_tex_into_blocks", lambda *args: copy.deepcopy(self.blocks))):
            p = patch.object(app, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_minimal_and_local_context(self):
        minimal = app.build_thesis_block_context("ch/test.tex", 1, context_tier="minimal")
        self.assertIn(app.MACRO_LEGEND, minimal["context_text"])
        self.assertNotIn("Previous context", minimal["context_text"])
        self.assertNotIn("Following context", minimal["context_text"])
        local = app.build_thesis_block_context("ch/test.tex", 1)
        self.assertEqual(local["context_tier"], "local")
        self.assertIn("Previous context", local["context_text"])
        self.blocks[0]["content"] = "Neighbor " * 100
        with patch.object(app, "discover_thesis_structure", return_value=[]), \
             patch.object(app, "find_similar_blocks_across_thesis", return_value={"matches": []}):
            holistic = app.build_thesis_block_context("ch/test.tex", 1, context_tier="holistic")
        self.assertEqual(holistic["context_tier"], "holistic")
        self.assertIn(self.blocks[1]["content"], holistic["context_text"])
        self.assertNotIn(self.blocks[0]["content"], holistic["context_text"])

    def test_deterministic_fix_and_force(self):
        err = {"message": "Missing $ inserted", "source_line": 2,
               "offending_line_text": self.blocks[1]["content"]}
        with patch.object(app, "call_local_llm", return_value='{"explanation":"AI", "fixes":[]}') as llm:
            result = app.diagnose_latex_compile_error("ch/test.tex", "error", err, 1)
            llm.assert_not_called()
            self.assertFalse(result["used_llm"])
            self.assertIn(r"sample\_transmission", result["fixes"][0]["replacement"])
            app.diagnose_latex_compile_error("ch/test.tex", "error", err, 1, force=True)
            llm.assert_called_once()

    def test_math_underscore_not_changed(self):
        self.blocks[1]["content"] = r"\(sample_transmission\)"
        err = {"message": "Missing $ inserted", "source_line": 2,
               "offending_line_text": self.blocks[1]["content"]}
        with patch.object(app, "call_local_llm", return_value='{"explanation":"Inspect math", "fixes":[]}') as llm:
            result = app.diagnose_latex_compile_error("ch/test.tex", "error", err, 1)
            llm.assert_called_once()
            self.assertEqual(result["fixes"], [])

    def test_ai_package_suggestions_only_return_simple_package_names(self):
        response = json.dumps({"explanation": "Check the dependency.", "fixes": [],
                               "python_packages": ["valid-package==1.2", "--target=/tmp", "https://example.test/x", "valid-package==1.2"]})
        with patch.object(app, "call_local_llm", return_value=response):
            result = app.diagnose_latex_compile_error("ch/test.tex", "error", {"message": "Missing dependency"}, 1, force=True)
        self.assertEqual(result["python_packages"], ["valid-package==1.2"])

    def test_diagnosis_uses_actual_error_context_without_unrelated_macros(self):
        err = {
            "message": "Undefined control sequence.",
            "log_excerpt": "chapter_preview.tex:22: Undefined control sequence.\n<argument> \\blacktriangleright",
        }
        with patch.object(app, "call_local_llm", return_value='{"explanation":"Check the marker.", "fixes":[]}') as llm:
            app.diagnose_latex_compile_error("ch/test.tex", "unrelated log tail", err, 1)
        prompt = llm.call_args.kwargs["messages"][1]["content"]
        self.assertIn(err["log_excerpt"], prompt)
        self.assertNotIn(app.MACRO_LEGEND, prompt)
        self.assertIn("Do not invent missing macros", prompt)

    def test_grammar_cache_draft_and_force(self):
        with patch.object(app, "call_local_llm", return_value="[]") as llm:
            first = app.run_grammar_and_notation_check("ch/test.tex", 1)
            second = app.run_grammar_and_notation_check("ch/test.tex", 1)
            self.assertFalse(first["cached"])
            self.assertTrue(second["cached"])
            self.assertFalse(second["used_llm"])
            self.assertEqual(llm.call_count, 1)
            app.run_grammar_and_notation_check("ch/test.tex", 1, "Changed draft.")
            app.run_grammar_and_notation_check("ch/test.tex", 1, force=True)
            self.assertEqual(llm.call_count, 3)

    def test_figure_cache_invalidates_image(self):
        image = self.root / "image.png"
        image.write_bytes(b"first")
        with patch.object(app, "resolve_figure_files", return_value=["image.png"]), \
             patch.object(app, "_get_figure_png_and_base64", return_value=("/image.png", None)), \
             patch.object(app, "call_local_llm", return_value="Review") as llm:
            app.analyze_figure_block("ch/test.tex", 1)
            self.assertTrue(app.analyze_figure_block("ch/test.tex", 1)["cached"])
            self.assertEqual(llm.call_count, 1)
            image.write_bytes(b"changed")
            self.assertFalse(app.analyze_figure_block("ch/test.tex", 1)["cached"])
            self.assertEqual(llm.call_count, 2)

    def test_routing_keeps_interview_model(self):
        cfg = app.get_effective_llm_config()
        cfg.update(provider="vscode_bridge", model="frontier", routine_model="gpt-4o-mini")
        response = Mock()
        response.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        models = ["frontier", "gpt-4o-mini"]
        with patch.object(app, "get_effective_llm_config", return_value=cfg), \
             patch.object(app, "probe_local_llm_models", return_value={"config": cfg, "models": models}), \
             patch.object(app.urllib.request, "urlopen", return_value=response) as request:
            app.call_local_llm([], task="grammar")
            self.assertEqual(json.loads(request.call_args[0][0].data)["model"], "gpt-4o-mini")
            app.call_local_llm([])
            self.assertEqual(json.loads(request.call_args[0][0].data)["model"], "frontier")

    def test_ollama_probe_distinguishes_authentication_missing_model_and_unreachable(self):
        cfg = {**app.get_effective_llm_config(), "provider": "local_vllm",
               "model": app.DEFAULT_LOCAL_LLM_MODEL, "base_url": app.DEFAULT_LOCAL_LLM_BASE_URL,
               "vllm_base_url": app.DEFAULT_LOCAL_LLM_BASE_URL}
        with patch.object(app, "get_effective_llm_config", return_value=cfg), \
             patch.object(app, "_bridge_token", return_value=""), \
             patch.object(app, "_probe_openai_endpoint") as probe:
            for reachable, error, expected in [
                (False, "HTTP Error 401: Unauthorized", "401: Unauthorized"),
                (True, None, f"ollama pull {app.DEFAULT_LOCAL_LLM_MODEL}"),
                (False, "Connection refused", "Start Ollama and click Ping"),
            ]:
                with self.subTest(expected=expected):
                    probe.return_value = (reachable, [], [], error)
                    status = app.probe_local_llm_models()
                    self.assertFalse(status["online"])
                    self.assertIn(expected, status["error"])

    def test_audio_cache(self):
        with patch.object(app, "_synthesize_voice_text", return_value=b"RIFF-test") as synth:
            self.assertEqual(app.narrate_voice_text("Sentence."), b"RIFF-test")
            self.assertEqual(app.narrate_voice_text("Sentence."), b"RIFF-test")
            synth.assert_called_once()


if __name__ == "__main__":
    unittest.main()