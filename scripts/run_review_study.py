# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run a paired review study on an isolated copy of Cowriter's research demo."""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from evaluate_review import prepare

ROOT = Path(__file__).resolve().parents[1]
RESULTS = "sections/results.tex"
CLAIM = r"Equation~\ref{eq:ridge} should improve estimates whenever measurements" "\n" "are noisy."
QUALIFIED = r"Equation~\ref{eq:ridge} is evaluated here only for the two perturbations shown."


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_completion(port, timeout, model, cap):
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def call(messages):
        request = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                          json.dumps({"model": model, "max_tokens": cap, "temperature": 0,
                                      "messages": messages}).encode(),
                          {"Content-Type": "application/json"})
        with opener.open(request, timeout=timeout) as response:
            result = json.load(response)
        if result["model"] != model:
            raise ValueError("The endpoint returned a different model.")
        choice = result["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError(f"Completion did not finish normally: {choice['finish_reason']}")
        return choice["message"]["content"]

    return call


def chatgpt_completion(auth, timeout, model):
    token = auth.MANAGER.access_token()
    models = auth.list_models(token)
    if model not in {entry["slug"] for entry in models}:
        raise ValueError(f"ChatGPT sign-in does not list {model!r}. Choose the exact model ID shown in Models & Activity.")

    def call(messages):
        instructions, items = auth.messages_to_responses(messages)
        try:
            return auth.stream_response(auth.MANAGER.access_token(), model=model, instructions=instructions,
                                        input_items=items, timeout=timeout)
        except auth.ChatGPTError as error:
            raise RuntimeError(f"ChatGPT ({error.code}): {error}") from error

    return call


def collect(app, model, cap, call):
    exploratory = cap is None
    controls = {"provider": "chatgpt" if exploratory else "local_vllm", "model": model, "output_cap": cap}
    study = {**controls, "seed": 42, "display_cap": 1, "cases": {}, "runs": []}
    if exploratory:
        study["mode"] = "exploratory"
    path = app.THESIS_ROOT / RESULTS
    original = path.read_text(encoding="utf-8")
    if original.count(CLAIM) != 1:
        raise ValueError("The demo Results anchor changed; update the evaluation fixture.")
    for case, claim in (("overclaim", CLAIM), ("qualified", QUALIFIED)):
        path.write_text(original.replace(CLAIM, claim), encoding="utf-8")
        files = {file: chapter["id"] for chapter in app.discover_thesis_structure() for file in chapter["files"]}
        nodes = [node for file, chapter in files.items() for node in app.manuscript_review.index_file(
            file, chapter, (app.THESIS_ROOT / file).read_text(encoding="utf-8"))]
        active, = (node for node in nodes if node["file"] == RESULTS and claim in node["text"])
        pairs, trace = app.thesis_review.trace_packets(active, claim, nodes, 8192)
        if not trace:
            raise ValueError(f"No trace comparison was retrieved for {case}.")
        packet = json.loads(trace[-1]["content"])
        sources = {ref["id"]: ref for _, a, b in pairs for ref in (a, b)}
        card, = (card for card in app.parse_tex_into_blocks(RESULTS, {}) if claim in card["content"])
        context = app.build_thesis_block_context(RESULTS, card["index"])
        paragraph = app.block_question_messages(context, "all")
        paragraph[-1]["content"] += ("\nEvaluation override: Return at most one question, about this exact sentence. "
                                      "Return [] if no issue is grounded:\n" + claim)
        matched_paragraph = [paragraph[0], {"role": "system", "content": trace[-1]["content"]},
                             {"role": "user", "content": paragraph[-1]["content"] +
                              "\nFor this replay, use the supplied evidence rather than relying on immediate neighbors."}]
        source_texts = {key: ref["quote"] for key, ref in sources.items()}
        source_texts[active["id"]] = card["content"]
        study["cases"][case] = {"silence": case == "qualified", "sources": source_texts,
                                "locations": {key: {field: ref[field] for field in ("file", "start_line", "end_line")}
                                              for key, ref in sources.items()}}
        evidence = []
        for key, entry in packet["EVIDENCE"].items():
            text = entry["latex"]
            chunks = [text] if text in source_texts[key] else text.splitlines()
            evidence.extend({"source": key, "text": chunk} for chunk in chunks if chunk.strip())
        for arm, workflow, messages, received in (
            ("native", "paragraph", paragraph, [{"source": active["id"], "text": card["content"]}]),
            ("native", "trace", trace, evidence),
            ("matched", "paragraph", matched_paragraph, evidence),
            ("matched", "trace", trace, evidence),
        ):
            row = {**controls, "case": case, "arm": arm, "workflow": workflow, "received": received,
                   "messages": messages, "outcome": "failed", "questions": []}
            try:
                raw = call(messages)
                row["raw_response"] = raw
                parsed = app._extract_json_from_llm(raw)
                if isinstance(parsed, dict):
                    parsed = parsed.get("questions")
                if not isinstance(parsed, list):
                    raise ValueError("Expected a JSON question list.")
                if not parsed:
                    row["outcome"] = "abstained"
                elif workflow == "trace":
                    if len(parsed) != 1 or not (accepted := app.thesis_review.accepted(parsed, pairs)):
                        raise ValueError("Expected one question using an allowed evidence pair.")
                    item = accepted[0]
                    row["questions"] = [{"text": item["question"],
                                         "links": [{"source": ref["id"], "quote": ref["quote"]} for ref in item["sources"]]}]
                else:
                    item = next((q for q in parsed if isinstance(q, dict) and isinstance(q.get("question"), str)
                                 and q["question"].strip()), None)
                    if not item:
                        raise ValueError("The reply contained no usable question.")
                    quote = app._resolve_best_quote_in_block(card["content"], item["question"], item.get("target_quote") or "")
                    row["questions"] = [{"text": item["question"].strip(),
                                         "links": [{"source": active["id"], "quote": quote}] if quote else []}]
                if row["questions"]:
                    row["outcome"] = "questions"
            except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError) as error:
                row["error"] = str(error)
            study["runs"].append(row)
            reason = f" ({row['error']})" if "error" in row else ""
            print(f"{case}/{arm}/{workflow}: {row['outcome']}{reason}", file=sys.stderr)
    prepare(study)
    return study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("local_vllm", "chatgpt"), default="local_vllm",
                        help="ChatGPT sends only bundled demo excerpts and runs without an enforced output cap.")
    parser.add_argument("--model", help="Exact served model ID (local default: qwen2.5:1.5b)")
    parser.add_argument("--port", type=int, help="Local OpenAI-compatible port on 127.0.0.1 (default: 11434)")
    parser.add_argument("--output-cap", type=int, help="Output-token cap for local runs (default: 500)")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    if ((args.port is not None and not 1 <= args.port <= 65535) or
            (args.output_cap is not None and args.output_cap < 1) or args.timeout < 1):
        parser.error("Choose a valid port and positive output cap and timeout.")
    if args.provider == "chatgpt" and (not args.model or args.port is not None or args.output_cap is not None):
        parser.error("ChatGPT requires --model and does not support --port or --output-cap.")
    try:
        with tempfile.TemporaryDirectory(prefix="cowriter-review-study-") as directory:
            demo = Path(directory) / "research"
            shutil.copytree(ROOT / "demo/examples/research", demo)
            os.environ.update(COWRITER_PROJECT=str(demo), COWRITER_HOME=str(Path(directory) / "private"))
            sys.path.insert(0, str(ROOT / "cowriter"))
            import server

            if args.provider == "chatgpt":
                auth = server.chatgpt_auth
                try:
                    call = chatgpt_completion(auth, args.timeout, args.model)
                except auth.ChatGPTError as error:
                    raise ValueError(f"ChatGPT ({error.code}): {error}") from error
                print("ChatGPT exploratory run: no enforced output-token cap.", file=sys.stderr)
                study = collect(server, args.model, None, call)
            else:
                model, cap = args.model or "qwen2.5:1.5b", args.output_cap or 500
                study = collect(server, model, cap, local_completion(args.port or 11434, args.timeout, model, cap))
        print(json.dumps(study, indent=2, ensure_ascii=False))
    except (OSError, ValueError) as error:
        parser.exit(2, f"Could not run demo review study: {error}\n")


if __name__ == "__main__":
    main()
