import json
import subprocess
import sys
from itertools import product
from pathlib import Path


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
