import io
import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "cowriter"))

import pytest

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


def test_default_ollama_does_not_send_prompt_to_another_model():
    cfg = dict(CFG, provider="local_vllm", base_url=app.DEFAULT_LOCAL_LLM_BASE_URL,
               model=app.DEFAULT_LOCAL_LLM_MODEL)
    with patch.object(app, "get_effective_llm_config", return_value=cfg), \
         patch.object(app, "load_state", return_value={}), \
         patch.object(app, "probe_local_llm_models", return_value={"config": cfg, "models": ["cloud-model"]}), \
         patch.object(app, "_safe_urlopen") as send:
        with pytest.raises(RuntimeError, match="ollama pull"):
            app.call_local_llm([{"role": "user", "content": "hi"}])
    send.assert_not_called()


@pytest.mark.parametrize(("requested", "routine"), [(app.DEFAULT_COPILOT_MODEL, "auto"), ("manually-selected", "selected")])
def test_copilot_accepts_family_id_for_triage(requested, routine):
    cfg = dict(CFG, provider="vscode_bridge", model=requested, routine_model=routine)
    actual = "copilot/" + requested
    status = {
        "config": cfg,
        "online": True,
        "copilot_models": ["claude-haiku-5.5", actual],
        "copilot_model_details": [{"id": actual, "family": requested}],
    }
    with patch.object(app, "get_effective_llm_config", return_value=cfg), \
         patch.object(app, "load_state", return_value={}), \
         patch.object(app, "probe_local_llm_models", return_value=status), \
         patch.object(app, "_bridge_token", return_value="bridge-token"), \
         patch.object(app, "_safe_urlopen", return_value=reply("ok")) as send:
        assert app.call_local_llm([{"role": "user", "content": "hi"}], task="triage") == "ok"
    request = send.call_args.args[0]
    assert json.loads(request.data)["model"] == ("claude-haiku-5.5" if routine == "auto" else actual)


def test_auto_triage_does_not_send_to_premium_only_model():
    cfg = dict(CFG, provider="vscode_bridge", model="claude-opus-5.5", routine_model="auto")
    with patch.object(app, "get_effective_llm_config", return_value=cfg), \
         patch.object(app, "load_state", return_value={}), \
         patch.object(app, "probe_local_llm_models", return_value={"config": cfg, "models": [cfg["model"]]}), \
         patch.object(app, "_safe_urlopen") as send:
        with pytest.raises(RuntimeError, match="Choose a routine model"):
            app.call_local_llm([], task="triage")
        send.assert_not_called()


def test_copilot_bridge_requires_authorized_models(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "load_state", lambda: {"llm_settings": {"provider": "vscode_bridge"}})
    monkeypatch.setattr(app, "LOCAL_ENV_PATH", tmp_path / ".env")
    monkeypatch.setattr(app, "_bridge_token", lambda: "bridge-token")
    monkeypatch.setattr(app, "_probe_openai_endpoint", lambda *args, **kwargs: (True, [], [], None))
    result = app.probe_local_llm_models()
    assert not result["online"]
    assert not result["copilot_online"]
    assert "Authorize & Test GitHub Copilot Bridge" in result["error"]


def test_bridge_probe_uses_registered_port_over_stale_project_url(monkeypatch):
    monkeypatch.delenv("COPILOT_BRIDGE_URL", raising=False)
    monkeypatch.delenv("COPILOT_BRIDGE_TOKEN", raising=False)
    monkeypatch.setattr(app, "load_state", lambda: {"llm_settings": {
        "provider": "vscode_bridge", "copilot_base_url": "https://previous.invalid/v1",
    }})
    registered = {"base_url": "http://127.0.0.1:8007/v1", "token": "test-token"}
    monkeypatch.setattr(app, "_bridge_state", lambda: registered)
    with patch.object(app, "_probe_openai_endpoint", return_value=(True, [], [], None)) as probe:
        status = app.probe_local_llm_models()
        probe.assert_called_with(registered["base_url"], "test-token", timeout=5.0)
        assert status["config"]["base_url"] == registered["base_url"]
        monkeypatch.setenv("COPILOT_BRIDGE_URL", "https://previous.invalid/v1")
        probe.reset_mock()
        assert "loopback" in app.probe_local_llm_models()["copilot_error"]
        assert probe.call_count == 1  # local model probe only

if __name__ == "__main__":
    unittest.main()


@pytest.mark.parametrize("model", ["qwen3:1.7b", "qwen3:0.6b", "qwen3.5:4b"])
def test_qwen3_default_requests_non_thinking_without_mutating_messages(model):
    cfg = dict(CFG, provider="local_vllm", base_url=app.DEFAULT_LOCAL_LLM_BASE_URL,
               model=model)
    messages = [{"role": "system", "content": "Be concise."},
                {"role": "user", "content": "Explain the passage."}]
    with patch.object(app, "get_effective_llm_config", return_value=cfg), \
         patch.object(app, "load_state", return_value={}), \
         patch.object(app, "probe_local_llm_models", return_value={"config": cfg, "models": [cfg["model"]], "online": True}), \
         patch.object(app, "_safe_urlopen", return_value=reply("ok")) as send:
        assert app.call_local_llm(messages) == "ok"
    payload = json.loads(send.call_args.args[0].data)
    assert payload["model"] == model
    assert payload["reasoning_effort"] == "none"
    assert payload["messages"][-1]["content"] == "Explain the passage."
    assert messages[-1]["content"] == "Explain the passage."
