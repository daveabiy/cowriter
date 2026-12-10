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


def test_chatgpt_review_requires_consent_and_pins_the_model(project, monkeypatch):
    _, query = project
    monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "chatgpt", "model": "exact-sol"})
    calls = []

    def model(messages, *, model):
        calls.append(model)
        item = ridge_item(json.loads(messages[-1]["content"]))
        return json.dumps([item] if item else [])

    monkeypatch.setattr(app, "_call_chatgpt", model)
    assert query()["supported"]
    with pytest.raises(ValueError, match="Confirm ChatGPT"):
        query("start")
    with pytest.raises(ValueError, match="selected model changed"):
        query("start", allow_chatgpt=True, expected_model="wrong")
    assert not calls
    query("start", allow_chatgpt=True, expected_provider="chatgpt", expected_model="exact-sol")
    result = wait(query)
    assert calls and set(calls) == {"exact-sol"}
    assert result["count"] == 1
    assert result["run"]["provider"] == "chatgpt" and result["run"]["output"] == 0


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


def test_project_question_export_is_opt_in_and_tracks_saved_answers(project, monkeypatch):
    root, query = project
    monkeypatch.setattr(app, "STATE_DIR", root.parent)
    monkeypatch.setattr(app, "export_chapter_qa_log_markdown", lambda *args: "")
    target = root / app.REVIEW_EXPORT_FILE

    def model(messages, **kwargs):
        if kwargs["task"] == "questions":
            return json.dumps([{"question": "Why this parameter?", "target_quote": r"\lambda=0.01"}])
        item = ridge_item(json.loads(messages[-1]["content"]))
        return json.dumps([item] if item else [])

    monkeypatch.setattr(app, "call_local_llm", model)
    file = "sections/methods.tex"
    card = next(b for b in app.parse_tex_into_blocks(file, app.load_state()) if r"\lambda=0.01" in b["content"])
    assert query("inventory")["auto_export_questions"] is False
    assert not target.exists()
    assert query("set_auto_export", enabled=True)["auto_export_questions"]
    passage, = app.generate_block_questions(file, card["index"])["questions"]
    app.save_interview_answer(card["id"], passage["id"], "See the appendix.")
    query("start")
    comparison, = wait(query)["questions"]
    query("answer", id=comparison["id"], revision=0, answer="I will add a reference.")
    rows = json.loads(target.read_text())["questions"]
    assert {row["kind"]: row["answer"] for row in rows} == {
        "passage": "See the appendix.", "cross-passage": "I will add a reference.",
    }
    for row in rows:
        assert all(set(ref) == {"file", "section", "start_line", "end_line"} for ref in row["sources"])
        assert all(not Path(ref["file"]).is_absolute() for ref in row["sources"])
    query("set_auto_export", enabled=False)
    query("dismiss", id=comparison["id"], revision=1)
    assert len(json.loads(target.read_text())["questions"]) == 2
    assert query("export")["export_result"] == {"path": app.REVIEW_EXPORT_FILE, "count": 1}
    assert query("export")["export_result"]["count"] == 1
    target.write_text("{}")
    assert "not a Cowriter export" in query("export")["export_result"]["error"]
    assert target.read_text() == "{}"


@pytest.mark.parametrize("outcome", ["question", "abstain", "stale", "chatgpt"])
def test_trace_compares_illustrative_phase_retrieval_claim_with_scoped_assumption(project, monkeypatch, outcome):
    root, query = project
    methods = (r"Within material A, the retrieval assumes $\delta/\beta=r_A$ only in the segmented region of A"
               r" (Equation~\eqref{eq:a-ratio}).")
    claim = ("The origin of the bright band remains unresolved." if outcome == "abstain"
             else "We attribute the bright band to a physical transition layer.")
    (root / "sections/methods.tex").write_text(
        "\\section{Methods}\n\n" + methods + "\n\n"
        r"\begin{equation}\delta=r_A\beta\label{eq:a-ratio}\end{equation}" + "\n")
    file = "sections/results.tex"
    (root / file).write_text(
        "\\section{Results}\n\n" + r"The bright band at the A--B boundary appears in the reconstruction from Equation~\eqref{eq:a-ratio}. "
        + claim + "\n")
    card = next(b for b in app.parse_tex_into_blocks(file, app.load_state()) if claim in b["content"])
    calls = []

    def model(messages, **kwargs):
        calls.append(kwargs)
        packet = json.loads(messages[-1]["content"])
        assert packet["selected_claim"] == claim
        primary, related = next((a, b) for a, b in packet["allowed_pairs"] if methods in packet["EVIDENCE"][b]["latex"])
        if outcome == "stale":
            path = root / "sections/methods.tex"
            path.write_text(path.read_text().replace("only in the segmented region of A", "throughout the sample"))
        return json.dumps([] if outcome == "abstain" else [{
            "kind": "claim_evidence", "primary_source_id": primary, "related_source_id": related,
            "question": "What evidence distinguishes a physical transition layer from a reconstruction effect?",
            "why": "The constraint only applies inside A; the cause of the boundary band remains unresolved."
        }])

    monkeypatch.setattr(app, "call_local_llm", model)
    payload = dict(file=file, block=card["id"], hash=card["content_hash"], quote=claim)
    if outcome == "chatgpt":
        monkeypatch.setattr(app, "get_effective_llm_config", lambda: {"provider": "chatgpt", "model": "exact-sol"})
        monkeypatch.setattr(app, "_call_chatgpt", model)
        with pytest.raises(ValueError, match="Confirm ChatGPT"):
            query("trace", **payload)
        assert not calls
        result = query("trace", **payload, allow_chatgpt=True, expected_model="exact-sol")
        assert result["question"]["provenance"]["provider"] == "chatgpt"
        assert calls == [{"model": "exact-sol"}]
        return
    if outcome == "stale":
        with pytest.raises(app.SourceConflictError):
            query("trace", **payload)
        assert len(calls) == 1 and query()["count"] == 0
        return
    result = query("trace", **payload)
    assert len(calls) == 1 and result["checked"] >= 1
    if outcome == "abstain":
        assert result["question"] is None and query()["count"] == 0
    else:
        item = result["question"]
        assert item["target_quote"] == claim and item["relationship"] == "inferred"
        assert [s["file"] for s in item["sources"]] == [file, "sections/methods.tex"]
        assert query("trace", **payload)["question"]["id"] == item["id"]
        assert len(calls) == 1
        query("answer", id=item["id"], revision=0, answer="The origin remains unresolved.",
              answer_scope="This reconstruction only")
        assert query("trace", **payload)["question"]["answer"] == "The origin remains unresolved."
        path = root / "sections/methods.tex"
        path.write_text(path.read_text().replace(methods, "An unrelated note precedes the method.\n\n" + methods))
        current = query("inventory")["questions"][0]
        assert not current["needs_recheck"]
        assert current["sources"][1]["id"] == item["sources"][1]["id"]
        assert current["sources"][1]["start_line"] == item["sources"][1]["start_line"] + 2
        assert query("trace", **payload)["question"]["id"] == item["id"]
        assert len(calls) == 1

        corrected = query("correct", id=item["id"], revision=1, edge_type="qualifies",
                          edge_scope="Only within A")["questions"][0]
        assert corrected["relationship"] == "corrected"
        assert corrected["correction"] == {"type": "qualifies", "scope": "Only within A"}
        assert corrected["answer"] == ""
        assert corrected["history"][-1]["answer_scope"] == "This reconstruction only"
        assert corrected["history"][-1]["answer"] == "The origin remains unresolved."
        with pytest.raises(ValueError, match="Reload the review"):
            query("answer", id=item["id"], revision=1, answer="Concurrent draft")

        revised = methods.replace("only in the segmented region of A", "near the interface within A")
        path.write_text(path.read_text().replace(methods, revised))
        stale = query()["questions"][0]
        assert stale["needs_recheck"] and stale["history"][-1]["answer"] == "The origin remains unresolved."
        with pytest.raises(ValueError, match="evidence changed"):
            query("confirm", id=item["id"], revision=2)
        methods = revised
        fresh = query("trace", **payload)["question"]
        assert fresh["id"] != item["id"] and not fresh["answer"]
        assert len(calls) == 2
        query("confirm", id=fresh["id"], revision=0)
        assert query("trace", **payload)["question"]["relationship"] == "confirmed"
        query("reject", id=fresh["id"], revision=1)
        assert query("trace", **payload)["question"] is None
        assert len(calls) == 2


def test_custom_tone_only_sends_the_framing_instruction(project, monkeypatch):
    _, query = project

    def model(messages, **kwargs):
        assert messages[-1] == {"role": "user", "content": "Use a gentle tone."}
        assert kwargs["max_tokens"] == 32
        return "supportive"

    monkeypatch.setattr(app, "call_local_llm", model)
    assert query("trace_tone", instruction="Use a gentle tone.") == {"tone": "supportive"}
    assert query()["count"] == 0
    monkeypatch.setattr(app, "call_local_llm", lambda *a, **kw: "An alternate scientific question?")
    with pytest.raises(ValueError, match="question is unchanged"):
        query("trace_tone", instruction="Use a gentle tone.")


def test_trace_uses_definition_in_referenced_formula_scope():
    nodes = thesis_review.index("methods.tex", "methods", "test", r"""
\section{Mechanical model}

$x$ denotes displacement (mm).

\begin{equation}y=x^2\label{eq:mechanical}\end{equation}

\section{Timing model}

$x$ denotes elapsed time (s).

We interpret the response using Equation~\eqref{eq:mechanical}.
""")
    claim = nodes[-1]["text"]
    _, request = thesis_review.trace_packets(nodes[-1], claim, nodes, 6000)
    packet = json.loads(request[-1]["content"])
    definitions = [packet["EVIDENCE"][link["related_source_id"]]["latex"] for link in packet["retrieval_links"]
                   if link["basis"] == "definition in formula scope"]
    assert definitions == ["$x$ denotes displacement (mm)."]
    assert all("elapsed time" not in entry["latex"] for entry in packet["EVIDENCE"].values())


def test_duplicate_labels_and_macro_definitions_do_not_establish_links():
    def indexed(text):
        return thesis_review.index("methods.tex", "methods", text, text)

    text = r"""
\newcommand{\fake}{\label{eq:fake}}
\renewcommand{\quantity}{y}

$x$ denotes displacement (mm).

\begin{alignat}{1}
z &= \quantity_x \label{eq:real}\\

w &= \quantity \label{eq:real}
\end{alignat}

The result suggests agreement; see \eqref{eq:real} and \ref{eq:fake}.
"""
    nodes = indexed(text)
    graph = thesis_review.manuscript_review.build(nodes)
    assert len([f for f in graph["facts"] if f["kind"] == "equation" and r"\begin{alignat}" in f["latex"]]) == 1
    assert not graph["links"]
    assert thesis_review.trace_packets(nodes[-1], nodes[-1]["text"], nodes, 6000) == ([], None)

    nodes = indexed(text.replace(r"\quantity \label{eq:real}", r"\quantity"))
    graph = thesis_review.manuscript_review.build(nodes)
    assert {(link["kind"], link["confidence"]) for link in graph["links"]} == {
        ("references", "explicit"), ("claim references", "explicit"), ("applies", "inferred"),
    }


def test_broader_review_tracks_nested_and_missing_inputs_and_preserves_qualification(project, monkeypatch):
    root, query = project
    nested = root / "sections" / "supp" / "decisions.tex"
    nested.parent.mkdir()
    earlier = r"We set $\lambda=0.01$ for the original reconstruction."
    later = r"For the original reconstruction, we instead set $\lambda=0.02$."
    qualified = r"For a separate sensitivity run, we set $\lambda=0.03$."
    nested.write_text("\\section{Saved decisions}\n\n" + "\n\n".join((earlier, later, qualified)) + "\n")
    methods = root / "sections/methods.tex"
    methods.write_text(methods.read_text() + "\n\\subfile{supp/decisions}\n\\input{supp/missing}\n")
    relevant_calls = []

    def model(messages, **kwargs):
        packet = json.loads(messages[-1]["content"])
        assert packet["partial_index"] is True
        for primary, related in packet["allowed_pairs"]:
            left, right = (packet["EVIDENCE"][source] for source in (primary, related))
            if left["latex"] == later and right["latex"] == earlier:
                relevant_calls.append("different values for the same reconstruction")
                return json.dumps([{"kind": "consistency", "primary_source_id": primary, "related_source_id": related,
                                    "question": "Which value of lambda applies to the original reconstruction?",
                                    "why": "Two passages give different values for that reconstruction."}])
        return "[]"

    monkeypatch.setattr(app, "call_local_llm", model)
    assert query("inventory")["count"] == 0 and not relevant_calls
    query("start")
    result = wait(query)
    assert result["run"]["phase"] == "Partial"
    assert result["run"]["unresolved"] == ["sections/methods.tex: supp/missing"]
    assert relevant_calls == ["different values for the same reconstruction"]
    item, = result["questions"]
    assert item["partial_index"] and item["relationship"] == "inferred"
    assert [ref["quote"] for ref in item["sources"]] == [later, earlier]
    assert {ref["file"] for ref in item["sources"]} == {"sections/supp/decisions.tex"}
    assert query("answer", id=item["id"], revision=0, answer="The first value was correct.",
                 answer_scope="Original reconstruction")["questions"][0]["answer_scope"] == "Original reconstruction"
    nested.write_text(nested.read_text().replace(later, qualified))
    assert query("inventory")["questions"][0]["needs_recheck"]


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
