import io
import json
import shutil
import threading
import time
from pathlib import Path

import pytest

import server as app
import thesis_review


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "research"
    shutil.copytree(Path(__file__).resolve().parents[1] / "demo/examples/research", root)
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "review.json")
    monkeypatch.setattr(app, "_thesis_review_run", None)
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "local_vllm", "model": "test"})
    monkeypatch.setenv("COWRITER_THESIS_REVIEW_CONTEXT_TOKENS", "2800")

    def query(action="status", **fields):
        return app.thesis_review_request({"project": app.repository_id(), "action": action, **fields})

    return root, query


def wait(query):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        result = query()
        if not result["run"]["running"]:
            return result
        time.sleep(0.01)
    pytest.fail("Whole-thesis review did not finish")


def ridge_item(packet):
    evidence = packet["EVIDENCE"]
    for primary, related in packet["allowed_pairs"]:
        if r"\lambda=0.01" in evidence[primary]["latex"] and "squared smaller singular value" in evidence[related]["latex"]:
            return {"kind": "placement", "question": "Would a forward reference help readers find the rationale?",
                    "why": "The appendix explains this selection.", "primary_source_id": primary, "related_source_id": related}


def test_budget_evidence_and_persistence(project, monkeypatch):
    _, query = project
    calls = []
    limits = query()["limits"]

    def model(messages, **kwargs):
        assert kwargs["max_tokens"] == limits["call_output"]
        assert kwargs["bounded_config"]["model"] == "test"
        calls.append(thesis_review.estimated_tokens(messages))
        packet = json.loads(messages[-1]["content"])
        item = ridge_item(packet)
        return "```json\n" + json.dumps({"questions": [item] if item else []}) + "\n```"

    monkeypatch.setattr(app, "call_local_llm", model)
    assert query()["count"] == 0 and not calls
    query("start")
    result = wait(query)
    assert result["count"] == 1, result
    assert len(calls) <= limits["calls"] and max(calls) + limits["call_output"] <= 2800
    assert sum(calls) <= limits["input"] and len(calls) * limits["call_output"] <= limits["output"]
    saved, = result["questions"]
    assert [s["file"] for s in saved["sources"]] == ["sections/methods.tex", "appendix_rationale/main.tex"]
    for ref in saved["sources"]:
        assert any(block["start_line"] <= ref["start_line"] <= ref["end_line"] <= block["end_line"]
                   and ref["quote"] in block["content"]
                   for block in app.parse_tex_into_blocks(ref["file"], app.load_state()))
    assert saved["relationship"] == "inferred"
    query("answer", id=saved["id"], revision=0, answer="I will add a forward reference.")
    query("start")
    again = wait(query)
    assert again["count"] == 1
    assert again["questions"][0]["answer"].startswith("I will")
    assert query("dismiss", id=saved["id"], revision=1)["count"] == 0
    query("start")
    assert wait(query)["count"] == 0


def test_local_and_hosted_review_have_separate_budgets():
    local, local_context = thesis_review.budget("local_vllm")
    hosted, hosted_context = thesis_review.budget("openrouter")
    assert local_context == 16384 and hosted_context == 8192
    assert (local["input"], local["output"]) == (96000, 16000)
    assert (hosted["input"], hosted["output"]) == (32000, 7200)
    for limits, context in ((local, local_context), (hosted, hosted_context), thesis_review.budget("local_vllm", "4096")):
        assert limits["call_input"] + limits["call_output"] <= context


def test_inventory_lists_passage_questions_without_inference(project, monkeypatch):
    _, query = project
    file = "sections/methods.tex"
    block = app.parse_tex_into_blocks(file, app.load_state())[1]
    app.save_state({"blocks": {block["id"]: {"questions": [
        {"id": "methods-q", "question": "Where is the rationale?", "answer": "In the appendix.", "pinned": True}
    ]}}})
    monkeypatch.setattr(app, "call_local_llm", lambda *args, **kwargs: pytest.fail("Inventory must not call a model"))
    result = query("inventory")
    item, = result["passage_questions"]
    assert item["answer"] == "In the appendix." and item["pinned"]
    ref, = item["sources"]
    assert (ref["file"], ref["start_line"], ref["quote"]) == (file, block["start_line"], block["content"])
    assert result["count"] == 0


@pytest.mark.parametrize("stop", [False, True])
def test_source_changes_or_stop_prevent_late_save(project, monkeypatch, stop):
    root, query = project
    entered = threading.Event()
    release = threading.Event()

    def model(messages, **_):
        item = ridge_item(json.loads(messages[-1]["content"]))
        if not item:
            return "[]"
        entered.set()
        assert release.wait(5)
        return json.dumps([item, {**item, "related_source_id": "invented"}])

    monkeypatch.setattr(app, "call_local_llm", model)
    query("start")
    try:
        assert entered.wait(5)
        if stop:
            query("stop")
            assert query("start")["run"]["phase"] == "Stopping"
        else:
            path = root / "appendix_rationale/main.tex"
            path.write_text(path.read_text() + "\nEdited after the snapshot.\n")
    finally:
        release.set()
    done = wait(query)
    assert done["count"] == 0
    assert done["run"]["phase"] == ("Stopped" if stop else "Partial")
    if not stop:
        assert done["run"]["stale"] == done["run"]["invalid"] == 1


def test_project_switch_does_not_attach_in_flight_results(project, monkeypatch, tmp_path):
    _, query = project
    entered = threading.Event()
    release = threading.Event()
    for name in ("DATA_DIR", "STATE_DIR", "CACHE_DIR", "BUILD_DIR", "BACKUP_DIR", "LOGS_DIR", "FIG_PREVIEW_DIR", "QUESTIONS_FILE"):
        monkeypatch.setattr(app, name, getattr(app, name))
    monkeypatch.setattr(app, "_DATA_BASE", tmp_path / "cowriter")
    monkeypatch.setenv("COWRITER_PROJECT", "")
    old_state = app.STATE_FILE

    def model(messages, **_):
        item = ridge_item(json.loads(messages[-1]["content"]))
        if not item:
            return "[]"
        entered.set()
        assert release.wait(5)
        return json.dumps([item])

    monkeypatch.setattr(app, "call_local_llm", model)
    query("start")
    original = app._thesis_review_run
    try:
        assert entered.wait(5)
        other = tmp_path / "other"
        other.mkdir()
        app.set_project_root(other)
        assert query()["run"] is None
    finally:
        release.set()
    end = time.monotonic() + 5
    while original["running"] and time.monotonic() < end:
        time.sleep(0.01)
    assert original["phase"] == "Stopped"
    assert not old_state.exists()
    assert query()["count"] == 0


def test_bounded_transport_keeps_selected_model_and_does_not_retry(monkeypatch):
    requests = []

    def open_request(request, **_):
        requests.append(json.loads(request.data))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "[{}]"},
                                                    "finish_reason": "length"}]}).encode())

    monkeypatch.setattr(app, "_safe_urlopen", open_request)
    config = {"model": "chosen", "provider": "local_vllm", "api_key": "local", "base_url": "http://127.0.0.1:8001/v1"}
    with pytest.raises(RuntimeError, match="output limit"):
        app.call_local_llm([{"role": "user", "content": "Compare these excerpts"}],
                           temperature=0.2, max_tokens=500, task="thesis_review", bounded_config=config)
    assert len(requests) == 1
    assert requests[0]["model"] == "chosen"
    assert requests[0]["max_tokens"] == 500
