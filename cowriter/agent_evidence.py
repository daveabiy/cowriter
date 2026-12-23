# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded projections of the saved Explain index. No model or write operations."""
from collections import defaultdict
import hashlib

import manuscript_review as review


def reference(node):
    # A parser node can move between sections without changing its text.
    key = (node["file"], node["start_line"], node["section_path"], node["text"])
    return hashlib.sha256(repr(key).encode()).hexdigest()[:24]


def excerpt(node, reason, term=""):
    text = node["body"]
    offset = max(0, text.casefold().find(term.casefold()) - 120)
    return dict(passage_id=reference(node), chapter=node["chapter"].split("/")[0],
                section=node["section"][:160], line=node["start_line"], reason=reason,
                excerpt=text[offset:offset+640], shortened=len(text) > 640)


def inspect(body, nodes, block, bib):
    tool = body["tool"]
    limit = body.get("limit", 6)
    if type(limit) is not int or not 1 <= limit <= 12:
        raise ValueError
    nodes = [n for n in nodes if not n["opaque"]]
    start, end = body.get("lines", [block["start_line"], block["end_line"]])
    if not (type(start) is type(end) is int and block["start_line"] <= start <= end <= block["end_line"]):
        raise ValueError
    active = [n for n in nodes if n["file"] == block["file"] and
              n["start_line"] <= end and n["end_line"] >= start]
    result = {}
    matches = []
    if tool == "search_context":
        term = body.get("query")
        if not isinstance(term, str) or not 1 <= len(term.strip()) <= 200:
            raise ValueError
        for node in nodes:
            if body.get("chapter_id") and node["chapter"].split("/")[0] != body["chapter_id"]:
                continue
            if term.casefold() in node["body"].casefold():
                matches.append(excerpt(node, "literal match", term))
                if len(matches) > limit:
                    break
    elif tool == "inspect_citations":
        keys = set(k for n in active for k in n["citations"])
        refs = set(k for n in active for k in n["refs"])
        result["citations"] = [dict(key=k[:160], resolved=k in bib) for k in sorted(keys)[:32]]
        result["references"] = [k[:160] for k in sorted(refs)[:32]]
        result["keys_truncated"] = len(keys) > 32 or len(refs) > 32
        for node in nodes:
            if refs.intersection(node["labels"]):
                matches.append(excerpt(node, "explicit reference"))
            elif keys.intersection(node["citations"]) and node not in active:
                matches.append(excerpt(node, "shared citation only"))
            if len(matches) > limit:
                break
    elif tool == "inspect_definitions":
        definitions = defaultdict(list)
        by_id = {}
        uses = []
        active_ids = {n["id"] for n in active}
        for node in nodes:
            by_id[node["id"]] = node
            for fact in review.node_facts(node):
                if fact["kind"] == "variable":
                    definitions[tuple(fact["scope"]), fact["symbol"]].append(fact)
                if node["id"] in active_ids:
                    uses.extend((symbol, node, fact["position"]) for symbol in fact.get("symbols", []))
        symbols = list(dict.fromkeys(symbol for symbol, _, _ in uses))
        result["symbols"] = symbols[:32]
        result["symbols_truncated"] = len(symbols) > 32
        result["unresolved"] = []
        result["ambiguous"] = []
        seen = set()
        for symbol in symbols[:32]:
            _, node, position = next(use for use in uses if use[0] == symbol)
            scoped = review.scoped_definitions(definitions, node, symbol, position)
            if not scoped:
                result["unresolved"].append(symbol)
            if len(scoped) > 1:
                result["ambiguous"].append(symbol)
            for fact in scoped[:limit+1]:
                seen.add(id(fact))
                matches.append(definition(by_id, fact, "scoped definition"))
        # Other chapters are comparison candidates, never implicit bindings.
        for (_, symbol), facts in definitions.items():
            if symbol in symbols[:32]:
                for fact in facts:
                    if id(fact) not in seen:
                        matches.append(definition(by_id, fact, "comparison only"))
                    if len(matches) > limit:
                        break
            if len(matches) > limit:
                break
    else:
        raise ValueError
    return dict(result, matches=matches[:limit], truncated=len(matches) > limit, inference_used=False)


def definition(by_id, fact, reason):
    node = by_id[fact["source"]["node"]]
    return dict(excerpt(node, reason, fact["symbol"]), symbol=fact["symbol"][:128],
                meaning=fact["meaning"][:300], evidence_type="explicit")
