# SPDX-License-Identifier: AGPL-3.0-or-later
"""Conservative, source-linked manuscript review. Unmatched patterns are not facts."""

import hashlib
import re
from collections import Counter

import journal_blocks
from parser import extract_citations, extract_labels, extract_refs, segment_lines
from parser.tokenizer import MATH_ENVIRONMENTS, find_all_macro_calls, split_comment

SCOPES = ("paragraph", "section", "chapter", "thesis")
PERSPECTIVES = ("advisor", "referee", "reader", "reproducibility", "editor", "physics", "strengths", "argument")
TONES = ("neutral", "direct", "supportive", "socratic", "custom")
HEADING = re.compile(r"\\(chapter|section|subsection|subsubsection)\*?\b")
DISPLAY_ENVS = "|".join(re.escape(name) for name in sorted(MATH_ENVIRONMENTS)
                        if name.rstrip("*") in {"equation", "align", "alignat", "flalign", "gather",
                                                "multline", "displaymath", "eqnarray"})
MATH = re.compile(
    rf"\\begin\{{(?P<env>{DISPLAY_ENVS})\}}.*?\\end\{{(?P=env)\}}"
    r"|(?<!\\)\$\$.+?(?<!\\)\$\$|(?<!\\)\$(?!\$).+?(?<!\\)\$"
    r"|\\\[.*?\\\]|\\\(.*?\\\)", re.S,
)
ATOM = r"(?:\\(?:alpha|beta|gamma|delta|epsilon|varepsilon|zeta|eta|theta|vartheta|iota|kappa|lambda|mu|nu|xi|pi|varpi|rho|varrho|sigma|varsigma|tau|upsilon|phi|varphi|chi|psi|omega|Gamma|Delta|Theta|Lambda|Xi|Pi|Sigma|Upsilon|Phi|Psi|Omega)(?![A-Za-z])|[A-Za-z])"
SYMBOL = rf"(?:\\(?:vec|mathbf|boldsymbol)\s*\{{{ATOM}\}}|{ATOM})(?:_(?:\{{[^{{}}]+\}}|{ATOM}|\d))?"
MATH_TOKEN = re.compile(rf"(?P<symbol>{SYMBOL})|(?P<command>\\[A-Za-z]+)(?:_(?:\{{[^{{}}]+\}}|{ATOM}|\d))?|\\.")
NON_SYMBOL = re.compile(r"\\(?:begin|end|label|ref|eqref|text|operatorname|mathrm|mathsf)\*?\s*\{(?:[^{}]|\{[^{}]*\})*\}|(?<![A-Za-z\\])(?:sin|cos|tan|log|exp|lim|max|min)(?![A-Za-z])")
MATH_COMMANDS = frozenset('frac dfrac tfrac sqrt sum prod int lim sin cos tan log exp min max cdot times div pm mp '
                          'le leq ge geq neq approx sim in left right big Big bigg Bigg mid lvert rvert lVert rVert '
                          'partial nabla infty quad qquad hat bar overline tilde mathcal mathbb mathit'.split())
PARAMETER = re.compile(rf"(?<![A-Za-z\\])(?P<symbol>{SYMBOL})\s*=\s*(?P<value>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?![\w.])")
CHOICE = re.compile(r"\b(?:take|set|choose|chose|chosen|select(?:ed|ion)?|fix(?:ed)?|use[ds]?)\b", re.I)
REASON = re.compile(r"\b(?:because|so that|in order to|based on|chosen to|selected to|"
                    r"to match|to minimize|to balance|criterion (?:was|is)|rationale (?:was|is)|"
                    r"to keep|to make|to avoid)\b", re.I)
NEGATED_REASON = re.compile(r"\b(?:unknown|unstated|not (?:given|known|reported|documented|specified|chosen|selected|used))\b", re.I)
ASSUMPTION = re.compile(r"\b(?:assume[ds]?|assumption|suppose|neglect(?:ed)?)\b", re.I)
CLAIM = re.compile(r"\b(?:suggests?|indicates?|shows?|demonstrates?|improves?|reduces?|supports?|increases?|"
                   r"conclude[ds]?|attribute[ds]?|interpret(?:s|ed)?)\b", re.I)
DEFINITION = re.compile(r"\s*(?:denotes|represents|is defined as|is the|means)\s+([^.;]+)", re.I)
UNITS = re.compile(r"\s*(?:\(([^()]+)\)|\\si\{([^{}]+)\})\s*$")
STOP = set("this that these those where which with from have were then over into under section chapter observe equation".split())
MACRO_DEFINITION = re.compile(r"\\(?:newcommand|renewcommand|providecommand|DeclareMathOperator|"
                              r"(?:New|Renew|Provide|Declare)DocumentCommand|(?:g|e|x)?def|let)\b")
LITERAL_LABEL = re.compile(r"[^\\{}#\s]+")


def _sentences(text):
    # Do not split decimal values or LaTeX commands into false sentence boundaries.
    return [match.strip() for match in re.split(r"(?<=[.!?])\s+(?=[A-Z\\])", text) if match.strip()]


def _prose(text):
    clean = MATH.sub(" ", text)
    clean = re.sub(r"\\(?:cite\w*|label|(?:eq|[cC])?ref|begin|end|section|subsection)\*?(?:\[[^]]*\])?\{[^{}]*\}", " ", clean)
    return re.sub(r"\s+", " ", clean).strip()


def _keywords(text):
    words = re.findall(r"[A-Za-z][A-Za-z\-]{3,}", _prose(text).lower())
    return [word for word, _ in Counter(w for w in words if w not in STOP).most_common(6)]


def _digest(*parts):
    return hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest()[:24]


def source(node, quote=None):
    return {"node": node["id"], "file": node["file"], "start_line": node["start_line"],
            "end_line": node["end_line"], "quote": quote or node["text"]}


def index_file(file, chapter, text):
    lines = text.splitlines()
    section = "Root"
    section_path = []
    scope_headings = []
    document_chapter = chapter
    duplicates = Counter()
    nodes = []
    for start, end, kind in segment_lines(lines):
        if kind == "comment":
            continue
        original = "\n".join(lines[start - 1:end]).strip()
        body = "\n".join(split_comment(line)[0] for line in lines[start - 1:end]).strip()
        opaque = bool(MACRO_DEFINITION.search(body))
        heading = HEADING.match(body)
        if heading:
            title = journal_blocks.section_heading_title(body)
            if title:
                section = title
                level = ("chapter", "section", "subsection", "subsubsection").index(heading[1])
                section_path = [(depth, ident) for depth, ident in section_path if depth < level]
                section_path.append((level, f"{file}:{start}"))
                scope_headings = [(depth, name) for depth, name in scope_headings if depth < level]
                scope_headings.append((level, body))
                if heading[1] == "chapter":
                    document_chapter = f"{chapter}/{file}:{start}"
        signature = _digest(file, original)
        duplicates[signature] += 1
        sentences = _sentences(body)
        summary = next((re.sub(r"\s+", " ", s) for s in sentences if re.search(r"\b\w+\s+\w+", _prose(s))), "")
        nodes.append({"id": f"{signature}-{duplicates[signature]}", "file": file,
                      "start_line": start, "end_line": end, "chapter": document_chapter,
                      "section": section, "section_path": [f"{file}:root", *(ident for _, ident in section_path)],
                      "scope_headings": [name for _, name in scope_headings],
                      "kind": kind, "text": original,
                      "summary": summary, "keywords": [] if opaque else _keywords(body),
                      "sentences": [] if opaque else sentences, "opaque": opaque, "body": body,
                      "labels": [] if opaque else [key for call in find_all_macro_calls(body, "label")
                                                   if LITERAL_LABEL.fullmatch(key := call["req_arg"].strip())],
                      "refs": [] if opaque else [key for key in extract_refs(body) if LITERAL_LABEL.fullmatch(key)],
                      "citations": [] if opaque else extract_citations(body),
                      "math": [] if opaque else list(MATH.finditer(body))})
    return nodes


def _symbol_key(symbol):
    return re.sub(r"[\s{}]", "", symbol)


def node_facts(node):
    facts = []
    for match in node["math"]:
        latex = match[0]
        content = NON_SYMBOL.sub(" ", latex)
        tokens = list(MATH_TOKEN.finditer(content))
        symbols = list(dict.fromkeys(_symbol_key(token['symbol']) for token in tokens if token['symbol']))
        opaque_commands = sorted({token['command'] for token in tokens if token['command'] and token['command'][1:] not in MATH_COMMANDS})
        facts.append({"kind": "equation", "position": match.start(), "latex": latex, "labels": extract_labels(latex), "symbols": symbols,
                  "opaque_commands": opaque_commands,
                      "source": source(node, latex)})
    cursor = 0
    for sentence in node["sentences"]:
        offset = node["body"].index(sentence, cursor)
        cursor = offset + len(sentence)
        for match in MATH.finditer(sentence):
            tail = sentence[match.end():]
            math = match[0][2:-2] if match[0].startswith((r"\(", r"\[", "$$")) else match[0][1:-1]
            symbol = re.fullmatch(SYMBOL, math.strip())
            reset = re.match(r"\s*(?:now (?:denotes|represents|means)|is redefined as)\s+([^.;]+)", tail, re.I)
            if re.search(r"\blet\s*$", sentence[:match.start()], re.I):
                reset = re.match(r"\s*be\s+([^.;]+)", tail, re.I)
            definition = reset or DEFINITION.match(tail)
            if symbol and definition:
                meaning = definition[1].strip()
                units = UNITS.search(meaning)
                facts.append({"kind": "variable", "symbol": _symbol_key(symbol[0]), "meaning": meaning,
                              "units": next((g for g in units.groups() if g), None) if units else None,
                              "chapter": node["chapter"], "section": node["section"],
                              "scope": node["section_path"], "source": source(node, sentence),
                              "position": offset + match.start(), "reset": bool(reset)})
            for value in PARAMETER.finditer(match[0]):
                if CHOICE.search(sentence):
                    facts.append({"kind": "parameter", "symbol": _symbol_key(value["symbol"]), "value": value["value"],
                                  "latex": value[0], "position": offset + match.start(), "source": source(node, sentence)})
        if ASSUMPTION.search(_prose(sentence)) or re.search(r"\\begin\{assumption\*?\}", sentence):
            facts.append({"kind": "assumption", "source": source(node, sentence)})
        if CLAIM.search(_prose(sentence)):
            facts.append({"kind": "claim", "refs": extract_refs(sentence), "citations": extract_citations(sentence),
                          "source": source(node, sentence)})
    return facts


def scoped_definitions(definitions, node, symbol, position=0):
    path = node["section_path"]
    for depth in range(len(path), 0, -1):
        found = []
        for item in definitions.get((tuple(path[:depth]), symbol), ()):
            if (item["source"]["start_line"], item["position"]) > (node["start_line"], position):
                continue
            if item["reset"]:
                found.clear()
            found.append(item)
        if found:
            return found
    return []


def build(nodes):
    passages = [node for node in nodes if node["kind"] == "paragraph"]
    facts = [fact for node in nodes for fact in node_facts(node)]
    labels = {}
    for node in nodes:
        for label in node["labels"]:
            labels.setdefault(label, []).append(node)
    links = []
    for node in nodes:
        for ref in node["refs"]:
            targets = labels.get(ref, [])
            if len(targets) == 1:
                links.append({"kind": "references", "from": source(node), "to": source(targets[0]),
                              "label": ref, "confidence": "explicit"})
    explicit = list(links)
    by_id = {node["id"]: node for node in nodes}
    definitions = {}
    for fact in facts:
        if fact["kind"] == "variable":
            definitions.setdefault((tuple(fact["scope"]), fact["symbol"]), []).append(fact)
    for fact in facts:
        if fact["kind"] == "parameter":
            for rationale in _rationale(fact, facts, by_id, definitions):
                links.append({"kind": "explains choice", "from": fact["source"], "to": rationale,
                              "topic": (fact["symbol"], fact["value"]), "confidence": "inferred"})
        elif fact["kind"] == "equation":
            for link in explicit:
                if link["label"] in fact["labels"] and link["to"]["node"] == fact["source"]["node"]:
                    links.append({**link, "kind": "applies", "to": fact["source"], "confidence": "inferred"})
            fact["bindings"] = {}
            for symbol in fact["symbols"]:
                found = scoped_definitions(definitions, by_id[fact["source"]["node"]], symbol, fact["position"])
                if found:
                    fact["bindings"][symbol] = found[0]["source"]["node"] if len(found) == 1 else None
                if len(found) == 1 and found[0]["source"]["node"] != fact["source"]["node"]:
                    links.append({"kind": "defines", "from":fact["source"], "to":found[0]["source"],
                                  "topic":symbol, "confidence":"inferred"})
        elif fact["kind"] == "claim":
            for link in explicit:
                if link["from"]["node"] == fact["source"]["node"] and link["label"] in fact["refs"]:
                    links.append({**link, "kind": "claim references", "from": fact["source"]})
    return {"passages": passages, "facts": facts, "links": links}


PREFERENCES = {
    "advisor": ("parameter", "claim", "assumption", "flow"),
    "referee": ("claim", "assumption", "parameter"),
    "reader": ("variable", "flow", "parameter"),
    "reproducibility": ("parameter", "assumption"),
    "editor": ("variable", "flow", "claim"),
    "physics": ("variable", "assumption", "parameter"),
    "strengths": ("strength",),
    "argument": ("flow", "claim", "parameter"),
}


def _rationale(fact, facts, by_id, definitions):
    def meanings(parameter):
        found = scoped_definitions(definitions, by_id[parameter["source"]["node"]], parameter["symbol"], parameter["position"])
        return {item["meaning"].casefold() for item in found} if len(found) <= 1 else None

    original_meanings = meanings(fact)
    if original_meanings is None:
        return []
    evidence = []
    for related in facts:
        if (related["kind"] != "parameter" or related["symbol"] != fact["symbol"] or
                related["value"] != fact["value"]):
            continue
        related_meanings = meanings(related)
        if related_meanings is None or (original_meanings and related_meanings and original_meanings.isdisjoint(related_meanings)):
            continue
        quote = related["source"]["quote"]
        # Don't assign a rationale for a neighboring, separately stated choice.
        clause = next((part for part in re.split(r";|\band\s+(?:hold|set|use|take|choose)\b", quote, flags=re.I)
                       if related["latex"] in part), "")
        prose = _prose(clause)
        if REASON.search(prose) and not NEGATED_REASON.search(prose):
            evidence.append(related["source"])
    return list({(e["node"], e["quote"]): e for e in evidence}.values())


def issues(active, nodes, perspective, decisions):
    graph = build(nodes)
    facts = [fact for fact in graph["facts"] if fact["source"]["node"] == active["id"]]
    options = []
    known = {link["label"]: link["to"] for link in graph["links"]
             if link["kind"] == "references" and link["from"]["node"] == active["id"]}

    def add(kind, quote, topic, relation=None, evidence=()):
        if quote not in active["text"]:
            return
        issue_id = _digest(active["id"], kind, quote, topic)
        entry = {"id": issue_id, "kind": kind, "topic": topic, "source": source(active, quote),
                 "status": "open", "evidence": [], "relation": relation, "confidence": None}
        decision = decisions.get(issue_id, {})
        rejected = decision.get("rejected", [])
        entry["evidence"] = [dict(item) for item in evidence if _digest(item["node"], item["quote"]) not in rejected]
        for item in entry["evidence"]:
            item["id"] = _digest(item["node"], item["quote"])
            item["confidence"] = ("confirmed" if item["id"] in decision.get("confirmed", [])
                                  else "explicit" if relation == "references" else "inferred")
        if decision.get("undocumented") and not entry["evidence"]:
            entry["status"] = "author_confirmed_undocumented"
        elif entry["evidence"]:
            entry["confidence"] = entry["evidence"][0]["confidence"]
            entry["status"] = "placement" if kind in ("parameter", "variable") and perspective in ("reader", "argument") and all(
                positions[item["node"]] > positions[active["id"]] for item in entry["evidence"]
            ) else "answered"
        entry["finding"] = _digest(issue_id, entry["status"], *[(item["id"], item["confidence"]) for item in entry["evidence"]])
        options.append(entry)

    positions = {node["id"]: i for i, node in enumerate(nodes)}
    for fact in facts:
        kind, quote = fact["kind"], fact["source"]["quote"]
        if kind == "parameter":
            evidence = [link["to"] for link in graph["links"] if link["kind"] == "explains choice"
                        and link["from"] == fact["source"] and link["topic"] == (fact["symbol"], fact["value"])]
            add(kind, quote, fact["latex"], "explains choice", evidence)
        elif kind == "assumption":
            if not REASON.search(_prose(quote)):
                add(kind, quote, "this assumption")
        elif kind == "claim":
            targets = [known[ref] for ref in fact["refs"] if ref in known]
            if not fact["refs"] and not fact["citations"]:
                add(kind, quote, "this claim")
            elif targets:
                add("strength", quote, "this link between claim and evidence", "references", targets)
    for fact in facts:
        if fact["kind"] != "equation":
            continue
        for symbol in fact["symbols"]:
            if any(f["kind"] in ("variable", "parameter") and f["symbol"] == symbol for f in facts):
                continue
            evidence = [link["to"] for link in graph["links"] if link["kind"] == "defines"
                        and link["from"] == fact["source"] and link["topic"] == symbol]
            add("variable", fact["latex"], symbol, "defines", evidence)
    for ref in active["refs"]:
        if ref in known:
            quote = next((sentence for sentence in active["sentences"] if ref in extract_refs(sentence)), "")
            if quote and known[ref]["node"] != active["id"]:
                add("flow", quote, ref, "references", [known[ref]])
    order = PREFERENCES[perspective]
    return sorted({item["id"]: item for item in options if item["kind"] in order}.values(),
                  key=lambda item: order.index(item["kind"]))


def phrase(issue, tone, custom=""):
    if issue["status"] == "answered" and issue["kind"] not in ("strength", "flow"):
        return None
    kind, topic = issue["kind"], issue["topic"]
    if kind in ("parameter", "variable"):
        topic = f"${topic}$"
    if issue["status"] == "placement":
        wording = (f"Would an earlier explanation of {topic} help readers?",
                   f"Why is {topic} only explained later?",
                   f"Could you point readers to the later explanation of {topic} here?",
                   f"What would a reader need to know about {topic} before reaching its explanation?")
    else:
        wording = {
            "parameter": (f"What criterion determined the choice of {topic}?", f"Why did you choose {topic}?",
                          f"What guided your choice of {topic} in this example?",
                          f"If a reader repeated this example, how would they decide to use {topic}?"),
            "variable": (f"What does {topic} denote here?", f"How is {topic} defined here?",
                         f"Could you clarify what {topic} denotes here?", f"What would help a reader interpret {topic} here?"),
            "assumption": ("What justifies this assumption?", "Why is this assumption valid here?",
                           "What motivated this assumption?", "What observation would make a reader accept this assumption?"),
            "claim": ("What evidence supports this claim?", "Which result supports this claim?",
                      "Could you point readers to the evidence behind this claim?", "What would a reader check to assess this claim?"),
            "strength": ("What makes this link between claim and evidence effective?",
                         "What does the cited evidence make clear here?",
                         "What works well in the way you connect this claim to its evidence?",
                         "What can a reader verify because you made this link explicit?"),
            "flow": (f"How does the passage at {topic} contribute to this argument?",
                     f"What does {topic} add to the argument here?",
                     f"Could you clarify what readers gain by following {topic}?",
                     f"What would a first-time reader learn by following {topic} at this point?"),
        }[kind]
    if tone != "custom":
        return wording[TONES.index(tone)]
    style = custom.casefold()
    if kind == "parameter" and issue["status"] != "placement" and re.search(r"\b(observation|constraint)\b", style):
        return f"What observation or constraint motivated your choice of {topic}?"
    if re.search(r"\b(short|brief|concise|direct)\b", style):
        return wording[1]
    if re.search(r"\b(supportive|gentle|encouraging)\b", style):
        return wording[2]
    if re.search(r"\b(socratic|first-time reader|repeated)\b", style):
        return wording[3]
    if re.search(r"\b(neutral|notation)\b", style):
        return wording[0]
    raise ValueError("Custom tone supports short/direct, supportive, Socratic, neutral, original notation, or asking what observation or constraint motivated a choice.")
