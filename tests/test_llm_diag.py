import io
import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cowriter"))

import llm_diag
import server as app


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def reply(content, finish="stop", usage=None, msg_extra=None):
    msg = {"content": content}
    msg.update(msg_extra or {})
    return FakeResp(json.dumps({
        "choices": [{"message": msg, "finish_reason": finish}],
        "usage": usage or {},
    }).encode())


CFG = {"provider": "openrouter", "base_url": "https://x/v1", "model": "m1", "api_key": "k",
       "max_tokens": 1000, "temperature": 0.3, "routine_model": "auto"}


class CallLlmTests(unittest.TestCase):
    def setUp(self):
        llm_diag.clear()
        self.p = [
            patch.object(app, "get_effective_llm_config", return_value=dict(CFG)),
            patch.object(app, "probe_local_llm_models", return_value={"config": dict(CFG), "models": []}),
            patch.object(app, "load_state", return_value={"llm_settings": {}}),
            patch.object(app, "_openrouter_key", return_value="sk-or-secret1234567890"),
        ]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_length_retry_doubles_budget(self):
        seen = []

        def fake(req, timeout=0):
            seen.append(json.loads(req.data)["max_tokens"])
            return reply("", "length") if len(seen) == 1 else reply("ok", "stop", {"prompt_tokens": 5, "completion_tokens": 7})

        with patch("urllib.request.urlopen", fake):
            out = app.call_local_llm([{"role": "user", "content": "hi"}], task="questions")
        self.assertEqual(out, "ok")
        self.assertEqual(seen, [1000, 2000])
        rec = llm_diag.last()
        self.assertTrue(rec["retried"])
        self.assertEqual(rec["output_tokens"], 7)

    def test_reasoning_only_empty_output_raises(self):
        with patch("urllib.request.urlopen", lambda req, timeout=0: reply("", "length")), \
                patch.object(app, "MAX_OUTPUT_TOKENS_CAP", 1000):
            with self.assertRaises(RuntimeError):
                app.call_local_llm([{"role": "user", "content": "hi"}])
        self.assertIn("budget", llm_diag.last()["error"])

    def test_quality_mode_sets_reasoning_and_budget(self):
        payloads = []

        def fake(req, timeout=0):
            payloads.append(json.loads(req.data))
            return reply("ok")

        with patch.object(app, "load_state", return_value={"llm_settings": {"quality_mode": "deep"}}), \
                patch("urllib.request.urlopen", fake):
            app.call_local_llm([{"role": "user", "content": "hi"}])
        self.assertEqual(payloads[0]["reasoning"], {"effort": "high"})
        self.assertEqual(payloads[0]["max_tokens"], 4000)

    def test_explicit_missing_bridge_model_raises(self):
        cfg = dict(CFG, provider="vscode_bridge", model="gpt-x")
        with patch.object(app, "get_effective_llm_config", return_value=cfg), \
                patch.object(app, "probe_local_llm_models", return_value={"config": cfg, "models": ["a", "b"]}), \
                patch.object(app, "load_state", return_value={"llm_settings": {"copilot_model": "gpt-x"}}):
            with self.assertRaises(RuntimeError):
                app.call_local_llm([{"role": "user", "content": "hi"}])

    def test_unconfigured_model_substitution_is_flagged(self):
        cfg = dict(CFG, provider="local_vllm", model="gone")
        with patch.object(app, "get_effective_llm_config", return_value=cfg), \
                patch.object(app, "probe_local_llm_models", return_value={"config": cfg, "models": ["real"]}), \
                patch("urllib.request.urlopen", lambda req, timeout=0: reply("ok")):
            app.call_local_llm([{"role": "user", "content": "hi"}])
        rec = llm_diag.last()
        self.assertTrue(rec["substituted"])
        self.assertEqual(rec["actual_model"], "real")

    def test_diagnostics_hold_no_prompt_or_secret(self):
        def boom(req, timeout=0):
            raise RuntimeError("bad Bearer sk-or-secret1234567890 token")

        with patch("urllib.request.urlopen", boom):
            with self.assertRaises(RuntimeError):
                app.call_local_llm([{"role": "user", "content": "SECRET THESIS TEXT"}])
        dump = json.dumps(llm_diag.recent(10))
        self.assertNotIn("sk-or-secret", dump)
        self.assertNotIn("SECRET THESIS TEXT", dump)


if __name__ == "__main__":
    unittest.main()
