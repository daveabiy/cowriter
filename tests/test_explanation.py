import json
import io
import shutil
from pathlib import Path

import pytest

import server as app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = tmp_path / "demo"
    shutil.copytree(Path(__file__).resolve().parents[1] / "demo", root)
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "local_vllm", "model": "fixture", "api_key": "test-secret"})
    file = "ch2_Body/main.tex"
    block = next(block for block in app.parse_tex_into_blocks(file, {}) if block["kind"] == "equation" or "\\begin{equation" in block["content"])
    def request(action, **fields):
        return app.explanation_request({"action": action, "project": app.repository_id(), "block": block["id"],
                                        "hash": block["content_hash"], "depth": "Mathematical", **fields})
    return root / file, request


def test_cancel_error_and_provider_change(workspace, monkeypatch):
    _, request = workspace
    preview = request("preview")
    saved = request("start", token=preview["token"])
    def cancelled(*args, **kwargs):
        request("cancel", **saved)
        return "Late answer"
    monkeypatch.setattr(app, "call_local_llm", cancelled)
    assert request("run", **saved)["status"] == "partial"
    assert not request("get", **saved)["item"]["content"]
    def failed(*args, **kwargs):
        raise TimeoutError("private transport details")
    monkeypatch.setattr(app, "call_local_llm", failed)
    saved = request("start", token=preview["token"])
    assert request("run", **saved)["status"] == "error"
    assert "private transport" not in app.STATE_FILE.read_text()
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "vscode_bridge", "model": "other"})
    assert not request("preview")["supported"]
    with pytest.raises(ValueError, match="Preview"):
        request("start", token=preview["token"])


@pytest.mark.parametrize(('finish', 'status'), [('stop', 'completed'), ('length', 'partial')])
def test_slow_loopback_transport(workspace, monkeypatch, finish, status):
    _, request = workspace
    monkeypatch.setattr(app.llm_diag, 'record', lambda **fields: None)
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "local_vllm", "model": "fixture", "api_key": "local", "base_url": "http://127.0.0.1:8001/v1"})
    response = {"choices": [{"message": {"content": "A derivation"}, "finish_reason": finish}]}
    timeouts = []
    def slow_response(req, timeout):
        timeouts.append(timeout)
        if timeout < 180:
            raise TimeoutError('Simulated slow local inference')
        return io.BytesIO(json.dumps(response).encode())
    monkeypatch.setattr(app, "_safe_urlopen", slow_response)
    saved = request("start", token=request("preview")["token"])
    assert request("run", **saved)["status"] == status
    assert request("get", **saved)["item"]["content"] == "A derivation"
    assert timeouts == [600]
