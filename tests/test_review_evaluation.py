import json
import shutil
import subprocess
import sys
from itertools import product
from pathlib import Path
from unittest.mock import Mock

import pytest
import server


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/evaluate_review.py"


def test_blinded_review_scores_links_duplicates_abstentions_and_failures(tmp_path):
    quote = "The band is attributed to a physical transition layer."
    silence_quote = "Its origin is unresolved."
    cases = {"claim": {"silence": False, "sources": {"results": quote}},
             "silence": {"silence": True, "sources": {"results": silence_quote}}}
    controls = {"provider": "local_vllm", "model": "fixture", "output_cap": 500}
    question = {"text": "What supports this attribution?", "links": [{"source": "results", "quote": quote}]}
    false_alarm = {"text": "Why did the sample melt?", "links": [{"source": "results", "quote": "melted"}]}
    runs = []
    for case, arm, method in product(cases, ("native", "matched"), ("paragraph", "trace")):
        questions = ([], [question, question, false_alarm])[case == "claim"]
        runs.append({**controls, "case": case, "arm": arm, "workflow": method,
                     "outcome": "questions" if questions else "abstained" if method == "trace" else "failed",
                     "questions": questions, "received": [{"source": "results", "text": cases[case]["sources"]["results"]}]})
    study = {**controls, "seed": 42, "display_cap": 3, "cases": cases, "runs": runs}
    study_path = tmp_path / "study.json"
    study_path.write_text(json.dumps(study))

    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT), str(study_path), *map(str, args)],
                              capture_output=True, text=True)

    packet = json.loads(run().stdout)
    assert len(packet["trials"]) == 4
    assert all(set(item) == {"case", "questions"} for item in packet["trials"].values())
    ratings = {key: {"seconds": 27, "questions": [
        {"issue": issue, "relevant_links": [issue is not None], "revision_improved": improved}
        for issue, improved in (("attribution", True), ("attribution", None), (None, None))
    ]} for key in packet["trials"]}
    rating_path = tmp_path / "ratings.json"
    rating_path.write_text(json.dumps(ratings))
    result = json.loads(run("--ratings", rating_path).stdout)
    trace = result["matched/trace"]
    assert (trace["valid_issues"], trace["false_alarms"], trace["duplicates"]) == (1, 1, 1)
    assert (trace["accurate_links"], trace["evidence_links"], trace["correct_silences"]) == (2, 3, 1)
    assert (trace["revisions_improved"], trace["median_review_seconds"]) == (1, 27)
    assert result["matched/paragraph"]["failed"] == 1
    assert result["matched/paragraph"]["correct_silences"] == 0

    runs[-1]["received"][0]["text"] = "unresolved"
    study_path.write_text(json.dumps(study))
    rejected = run()
    assert rejected.returncode == 2 and "same ordered excerpts" in rejected.stderr


def test_demo_runner_builds_paired_trials_without_writing_project_state(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    from run_review_study import RESULTS, collect

    demo = tmp_path / "research"
    shutil.copytree(SCRIPT.parents[1] / "demo/examples/research", demo)
    monkeypatch.setattr(server, "THESIS_ROOT", demo)
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "private" / "review_state.json")
    calls = []

    def model(messages):
        calls.append(messages)
        if len(calls) == 1:
            return '[{"question":"What supports the conclusion?","target_quote":"should improve estimates"}]'
        if len(calls) == 2:
            return "not JSON"
        return "[]"

    study = collect(server, "fixture", 500, model)
    assert len(calls) == 8
    assert study["cases"]["qualified"]["silence"]
    assert [run["outcome"] for run in study["runs"]] == ["questions", "failed"] + ["abstained"] * 6
    for paragraph, trace in ((study["runs"][2], study["runs"][3]), (study["runs"][6], study["runs"][7])):
        assert paragraph["received"] == trace["received"]
        assert paragraph["messages"][1]["content"] == trace["messages"][-1]["content"]
    assert "only for the two perturbations shown" in (demo / RESULTS).read_text()
    assert not server.STATE_FILE.exists()


def test_chatgpt_study_uses_exact_advertised_model_without_output_cap(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    from evaluate_review import prepare
    from run_review_study import chatgpt_completion, collect

    demo = tmp_path / "research"
    shutil.copytree(SCRIPT.parents[1] / "demo/examples/research", demo)
    monkeypatch.setattr(server, "THESIS_ROOT", demo)
    monkeypatch.setattr(server, "STATE_FILE", tmp_path / "review_state.json")
    auth = Mock()
    auth.MANAGER.access_token.return_value = "fixture"
    auth.list_models.return_value = [{"slug": "gpt-6.2-sol"}]
    auth.messages_to_responses.return_value = ("rules", [])
    auth.stream_response.return_value = "[]"
    with pytest.raises(ValueError, match="does not list"):
        chatgpt_completion(auth, 120, "unavailable")
    auth.stream_response.assert_not_called()

    model = "gpt-6.2-sol"
    study = collect(server, model, None, chatgpt_completion(auth, 120, model))
    assert study["mode"] == "exploratory"
    assert study["output_cap"] is None
    assert all(run["provider"] == "chatgpt" and run["model"] == model for run in study["runs"])
    assert all(run["outcome"] == "abstained" for run in study["runs"])
    assert set(prepare(study)) == {f"T{i:03d}" for i in range(1, 9)}
    assert auth.stream_response.call_count == 8
    auth.stream_response.assert_called_with("fixture", model=model, instructions="rules", input_items=[], timeout=120)
    with pytest.raises(ValueError, match="output_cap"):
        prepare({**study, "mode": "bounded"})
