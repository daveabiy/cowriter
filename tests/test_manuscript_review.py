import shutil
from pathlib import Path

import pytest

import manuscript_review as review
import server as app


@pytest.fixture
def ridge(tmp_path, monkeypatch):
    root = tmp_path / "research"
    shutil.copytree(Path(__file__).resolve().parents[1] / "demo" / "examples" / "research", root)
    monkeypatch.setattr(app, "THESIS_ROOT", root)
    monkeypatch.setattr(app, "STATE_FILE", tmp_path / "review_state.json")
    file = "sections/methods.tex"
    block = next(b for b in app.parse_tex_into_blocks(file, app.load_state()) if r"\lambda=0.01" in b["content"])

    def query(**fields):
        return app.graph_review_request({**dict(project=app.repository_id(), file=file, block=block["id"],
            hash=block["content_hash"], action="find", scope="paragraph", perspective="reproducibility"), **fields})

    return root, query


def test_ridge_scope_and_tone_preserve_the_source_and_finding(ridge):
    _, query = ridge
    local = query()["issue"]
    assert local["status"] == "open"
    assert local["evidence"] == []
    assert r"$\lambda=0.01$" in local["source"]["quote"]
    for tone, start in (("direct", "Why did"), ("supportive", "What guided"), ("socratic", "If a reader")):
        rephrased = query(action="rephrase", issue=local["id"], finding=local["finding"], tone=tone)["issue"]
        assert rephrased["question"].startswith(start)
        assert {k: v for k, v in rephrased.items() if k != "question"} == {k: v for k, v in local.items() if k != "question"}
    custom = query(action="rephrase", issue=local["id"], finding=local["finding"], tone="custom",
                   custom="Use my notation. Ask what observation or constraint motivated the choice.")["issue"]
    assert custom["question"].startswith("What observation or constraint")

    assert query(scope="chapter")["issue"]["status"] == "open"
    whole = query(scope="thesis")["issue"]
    assert whole["id"] == local["id"]
    assert whole["status"] == "answered"
    assert whole["question"] is None
    assert whole["evidence"][0]["file"] == "appendix_rationale/main.tex"
    assert "squared smaller singular value" in whole["evidence"][0]["quote"]
    assert query(scope="thesis", action="rephrase", issue=whole["id"], finding=whole["finding"], tone="direct")["issue"] == whole


def test_author_correction_is_not_a_missing_search_result(ridge):
    root, query = ridge
    whole = query(scope="thesis")["issue"]
    common = dict(scope="thesis", issue=whole["id"], evidence=whole["evidence"][0]["id"])
    confirmed = query(action="confirm", finding=whole["finding"], **common)["issue"]
    assert confirmed["evidence"][0]["confidence"] == "confirmed"
    with pytest.raises(ValueError, match="finding changed"):
        query(action="rephrase", finding=whole["finding"], **common)
    rejected = query(action="reject", finding=confirmed["finding"], **common)["issue"]
    assert rejected["status"] == "open"
    assert rejected["evidence"] == []
    documented = query(action="undocumented", scope="thesis", issue=rejected["id"], finding=rejected["finding"])["issue"]
    assert documented["status"] == "author_confirmed_undocumented"
    assert query()["issue"]["status"] == "author_confirmed_undocumented"
    assert "squared smaller singular value" in (root / "appendix_rationale/main.tex").read_text()


def test_graph_keeps_uncertainty_scoped_symbols_and_exact_source():
    origin = review.index_file("ch1/main.tex", "ch1", r"""
\section{Methods}
The trend suggests a small decrease, but does not establish causality.

$x$ denotes displacement (mm).

Assume zero drift when computing $z=x^2$.

\begin{equation}
  y=x^2
  \label{eq:square}
\end{equation}
""".strip())
    other = review.index_file("ch2/main.tex", "ch2", r"""
$x$ denotes time (s).

The comparison supports the result in \eqref{eq:square}.
""".strip())
    graph = review.build(origin + other)
    assert graph["passages"][0]["summary"] == "The trend suggests a small decrease, but does not establish causality."
    assert any(f["kind"] == "assumption" and "zero drift" in f["source"]["quote"] for f in graph["facts"])
    assert {f["units"] for f in graph["facts"] if f["kind"] == "variable"} == {"mm", "s"}
    assert any(f["kind"] == "equation" and f["latex"] == "$z=x^2$" for f in graph["facts"])
    assert any(l["kind"] == "applies" and l["from"]["file"] == "ch2/main.tex" and l["to"]["file"] == "ch1/main.tex"
               for l in graph["links"])
    origins = [l for l in graph["links"] if l["kind"] == "defines" and "$z=x^2$" == l["from"]["quote"]]
    assert len(origins) == 1 and "displacement" in origins[0]["to"]["quote"]
    assert not review.issues(other[0], other, "reproducibility", {})


def test_unrelated_rationale_does_not_resolve_a_choice():
    nodes = review.index_file("main.tex", "chapter", r"Take $\lambda=0.01$ and hold the first component at zero to avoid adding noise.")
    issue = review.issues(nodes[0], nodes, "reproducibility", {})[0]
    assert issue["status"] == "open"


def test_rationale_does_not_cross_between_conflicting_symbol_definitions():
    source = review.index_file("ch1/main.tex", "ch1", "$x$ denotes displacement (mm).\n\nSet $x=1$.")
    other = review.index_file("ch2/main.tex", "ch2", "$x$ denotes time (s).\n\nWe set $x=1$ to keep the exposure short.")
    issue, = review.issues(source[-1], source + other, "reproducibility", {})
    assert issue["status"] == "open"
    assert not issue["evidence"]


def test_reader_can_ask_about_late_placement_without_changing_the_evidence():
    nodes = review.index_file("main.tex", "chapter", r"""
Set $\lambda=0.01$.

We chose $\lambda=0.01$ because it controls noise in this example.
""".strip())
    reader, = review.issues(nodes[0], nodes, "reader", {})
    reproducibility, = review.issues(nodes[0], nodes, "reproducibility", {})
    assert reader["id"] == reproducibility["id"]
    assert reader["evidence"] == reproducibility["evidence"]
    assert reader["status"] == "placement"
    assert "earlier explanation" in review.phrase(reader, "neutral")
    assert reproducibility["status"] == "answered"
