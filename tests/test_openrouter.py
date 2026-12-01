import base64
import hashlib
import json
import stat
import urllib.parse

import pytest

import server


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STATE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "review_state.json")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    server._OPENROUTER_PENDING.clear()
    return tmp_path


def test_pkce_challenge_matches_verifier():
    verifier, challenge = server.openrouter_pkce_pair()
    digest = hashlib.sha256(verifier.encode()).digest()
    assert challenge == base64.urlsafe_b64encode(digest).decode().rstrip("=")
    assert 43 <= len(verifier) <= 128


def test_login_start_builds_auth_url(isolated):
    res = server.openrouter_login_start("http://127.0.0.1:59518")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(res["auth_url"]).query)
    assert res["auth_url"].startswith("https://openrouter.ai/auth?")
    assert q["code_challenge_method"] == ["S256"]
    assert q["callback_url"][0].startswith("http://127.0.0.1:59518/api/openrouter/callback?s=")
    assert len(server._OPENROUTER_PENDING) == 1


def test_key_file_is_private_and_not_in_config(isolated):
    server._save_openrouter_key("sk-or-secret")
    mode = stat.S_IMODE((isolated / "openrouter_key.json").stat().st_mode)
    assert mode == 0o600
    cfg = server.get_effective_llm_config()
    assert cfg["openrouter_logged_in"] is True
    assert "sk-or-secret" not in json.dumps(cfg)
    server._clear_openrouter_key()
    assert server._openrouter_key() == ""


def test_config_resolves_openrouter(isolated):
    server.save_state({"blocks": {}, "citations": {}, "global_todos": [],
                       "llm_settings": {"provider": "openrouter", "openrouter_model": "anthropic/claude-sonnet-4"}})
    cfg = server.get_effective_llm_config()
    assert cfg["base_url"] == "https://openrouter.ai/api/v1"
    assert cfg["model"] == "anthropic/claude-sonnet-4"


def test_login_finish_exchanges_code(isolated, monkeypatch):
    start = server.openrouter_login_start("http://localhost:1")
    nonce = urllib.parse.parse_qs(urllib.parse.urlparse(start["callback_url"]).query)["s"][0]
    seen = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"key": "sk-or-new"}'

    def fake_urlopen(req, timeout=0):
        seen["body"] = json.loads(req.data)
        return Resp()

    monkeypatch.setattr(server.urllib.request, "urlopen", fake_urlopen)
    server.openrouter_login_finish(nonce, "abc")
    assert seen["body"]["code"] == "abc" and seen["body"]["code_verifier"]
    assert server._openrouter_key() == "sk-or-new"


def test_login_finish_rejects_unknown_nonce(isolated):
    with pytest.raises(RuntimeError):
        server.openrouter_login_finish("nope", "abc")
