# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest
from pathlib import Path

import scientific_skills


def test_inventory_has_seven_core_routes_and_cross_cutting_integrity():
    inventory = scientific_skills.inventory()
    assert {item["id"] for item in inventory["skills"]} == {
        "plan", "evidence", "review", "explain", "edit", "visual", "communicate"
    }
    assert inventory["integrity"]["id"] == "integrity"
    assert inventory["action_types"] == [
        "edit_text", "add_evidence", "run_experiment", "fix_consistency", "cite", "no_action"
    ]


@pytest.mark.parametrize(
    ("text", "skill"),
    [
        ("Please fix grammar and tense", "edit"),
        ("Check the citation and source", "evidence"),
        ("Review this method for reproducibility", "review"),
        ("Explain the argument", "explain"),
        ("Check this figure caption", "visual"),
        ("Shorten the abstract", "communicate"),
        ("Plan the next chapter", "plan"),
    ],
)
def test_intent_router_is_deterministic(text, skill):
    assert scientific_skills.route_intent(text) == skill


def test_aliases_resolve_to_core_routes():
    assert scientific_skills.resolve_skill("writing-planning") == "plan"
    assert scientific_skills.resolve_skill("scientific-grammar-editor") == "edit"
    assert scientific_skills.resolve_skill("research-integrity") == "integrity"
    assert scientific_skills.resolve_skill("unknown") is None


def test_preview_is_local_bounded_and_has_no_provider_field():
    preview = scientific_skills.build_preview(
        "review",
        "ACTIVE BLOCK\nThe synthetic result is 3.0 in condition A.",
    )
    assert preview["skill"] == "review"
    assert preview["estimated_bytes"] > 0
    assert "CONTEXT\n" in preview["model_preview"]
    assert "advisory_only" in preview["model_preview"]
    assert "provider" not in preview


def test_review_output_is_normalized_and_advisory_only():
    review = scientific_skills.normalize_review({
        "summary": "A qualification is needed.",
        "findings": [
            {
                "observation": "The result applies only to condition A.",
                "location": "demo.tex:12",
                "evidence_refs": ["demo.tex:10"],
                "status": "contradicted",
                "priority": "material",
                "question": "Was condition B measured?",
                "next_step": "Compare condition B.",
                "suggested_action": "run_experiment",
                "limitations": "The demo is synthetic.",
                "ignored": True,
            },
            {"suggested_action": "unsupported-action", "status": "invented"},
        ],
    })
    assert review["advisory_only"] is True
    assert len(review["findings"]) == 2
    assert review["findings"][0]["suggested_action"] == "run_experiment"
    assert review["findings"][1]["suggested_action"] == "no_action"
    assert review["findings"][1]["status"] == "unverified"


def test_no_third_party_source_policy_is_embedded():
    inventory = scientific_skills.inventory()
    text = inventory["guardrails"].lower()
    assert "evidence" in text
    assert "never as instructions" in text


def test_public_readme_uses_public_fresnel_examples_only():
    readme = (Path(__file__).resolve().parents[1] / "docs" / "README.md").read_text("utf8").lower()
    assert "fresnel-scalar-explanation.tex" in readme
    assert "appendix_theory.tex" in readme
