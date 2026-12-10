# SPDX-License-Identifier: AGPL-3.0-or-later
"""Blind and score paired scientific review trials. No network or model calls."""

import argparse
import json
import random
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median


WORKFLOWS = ("paragraph", "trace")
ARMS = ("native", "matched")
OUTCOMES = ("questions", "abstained", "failed")


def prepare(study):
    cases = study["cases"]
    exploratory = study.get("mode") == "exploratory"
    if exploratory and (study["provider"] != "chatgpt" or study["output_cap"] is not None):
        raise ValueError("Exploratory mode requires ChatGPT sign-in and no claimed output cap.")
    for field in (("display_cap",) if exploratory else ("display_cap", "output_cap")):
        if type(study[field]) is not int or study[field] < 1:
            raise ValueError(f"{field} must be a positive integer.")
    if not cases or not any(case["silence"] for case in cases.values()):
        raise ValueError("Include at least one case where no question should be asked.")
    expected = set(product(cases, ARMS, WORKFLOWS))
    rows = {}
    for run in study["runs"]:
        key = (run["case"], run["arm"], run["workflow"])
        if key not in expected or key in rows:
            raise ValueError(f"Unknown or duplicate trial: {key}")
        rows[key] = run
        if (run["provider"], run["model"], run["output_cap"]) != (
                study["provider"], study["model"], study["output_cap"]):
            raise ValueError(f"Provider, actual model, or output cap differs: {key}")
        if run["outcome"] not in OUTCOMES:
            raise ValueError(f"Unknown outcome: {key}")
        questions = run["questions"]
        if (bool(questions) != (run["outcome"] == "questions")
                or len(questions) > study["display_cap"]):
            raise ValueError(f"Outcome or display cap does not match displayed questions: {key}")
        for excerpt in run["received"]:
            if not excerpt["text"].strip() or excerpt["text"] not in cases[key[0]]["sources"].get(excerpt["source"], ""):
                raise ValueError(f"Recorded excerpt does not match the saved case: {key}")
    if set(rows) != expected:
        raise ValueError(f"Missing trials: {sorted(expected - rows)}")
    for case in cases:
        a, b = (rows[case, "matched", workflow]["received"] for workflow in WORKFLOWS)
        if not a or a != b:
            raise ValueError(f"Matched trials must receive the same ordered excerpts: {case}")

    randomized = sorted(rows)
    random.Random(study["seed"]).shuffle(randomized)
    return {f"T{i:03d}": rows[key] for i, key in enumerate(randomized, 1)}


def blind(study, rows):
    return {
        "sources": {case: item["sources"] for case, item in study["cases"].items()},
        "trials": {key: {field: trial[field] for field in ("case", "questions")}
                   for key, trial in rows.items() if trial["questions"]},
    }


def score(study, rows, ratings):
    expected = {key for key, run in rows.items() if run["questions"]}
    if set(ratings) != expected:
        raise ValueError("Rate every displayed trial, and only displayed trials.")
    groups = {}
    for key, run in rows.items():
        case = study["cases"][run["case"]]
        counts, times = groups.setdefault((run["arm"], run["workflow"]), (Counter(), []))
        counts["trials"] += 1
        counts["question_trials" if run["questions"] else run["outcome"]] += 1
        counts["questions"] += len(run["questions"])
        if case["silence"]:
            counts["silence_trials"] += 1
            counts["correct_silences"] += run["outcome"] == "abstained"
        if not run["questions"]:
            continue
        rating = ratings[key]
        seconds = rating["seconds"]
        if type(seconds) not in (int, float) or not 0 <= seconds < float("inf"):
            raise ValueError(f"Enter a finite, nonnegative review time: {key}")
        times.append(seconds)
        judgments = rating["questions"]
        if len(judgments) != len(run["questions"]):
            raise ValueError(f"Rate each displayed question in order: {key}")
        seen = set()
        for question, judgment in zip(run["questions"], judgments):
            issue = judgment["issue"]
            if issue is not None and (not isinstance(issue, str) or not issue.strip() or case["silence"]):
                raise ValueError(f"Use a nonempty issue ID for a valid issue, or null: {key}")
            counts["false_alarms"] += issue is None
            counts["duplicates"] += issue is not None and issue in seen
            if issue is not None:
                seen.add(issue)
            links, relevant = question["links"], judgment["relevant_links"]
            if len(links) != len(relevant) or any(type(value) is not bool for value in relevant):
                raise ValueError(f"Rate relevance of each link in order: {key}")
            for link, is_relevant in zip(links, relevant):
                exact = bool(link["quote"].strip()) and link["quote"] in case["sources"].get(link["source"], "")
                counts["evidence_links"] += 1
                counts["exact_links"] += exact
                counts["accurate_links"] += exact and is_relevant
            counts["questions_without_links"] += not links
            improved = judgment["revision_improved"]
            if improved is not None:
                if type(improved) is not bool:
                    raise ValueError(f"Revision rating must be true, false or null: {key}")
                counts["revisions_assessed"] += 1
                counts["revisions_improved"] += improved
        counts["valid_issues"] += len(seen)
    metrics = ("trials", "question_trials", "questions", "abstained", "failed", "silence_trials", "correct_silences",
               "valid_issues", "false_alarms", "duplicates", "evidence_links", "exact_links",
               "accurate_links", "questions_without_links", "revisions_assessed", "revisions_improved")
    return {f"{arm}/{workflow}": {**{metric: counts[metric] for metric in metrics},
                                 "median_review_seconds": median(times) if times else None}
            for (arm, workflow), (counts, times) in sorted(groups.items())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--ratings", type=Path, help="Without ratings, emit the blinded review packet instead.")
    args = parser.parse_args()
    try:
        study = json.loads(args.study.read_text(encoding="utf-8"))
        rows = prepare(study)
        result = (score(study, rows, json.loads(args.ratings.read_text(encoding="utf-8")))
                  if args.ratings else blind(study, rows))
        if args.ratings and study.get("mode") == "exploratory":
            result = {"mode": "exploratory", "output_cap": None, "results": result}
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Invalid review study: {error}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
