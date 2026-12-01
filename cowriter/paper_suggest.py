"""Suggest relevant papers for a thesis paragraph from a local CSV corpus.

Stdlib only. The corpus is a folder of per-year CSV files with at least the
columns `id`, `year`, `title`, `abstract` (the OpenAlex export used for the
phase-retrieval survey). Ranking is BM25 over title + abstract, and every hit is
flagged when it already appears in references.bib. Nothing here writes to the
thesis or to references.bib.
"""

from __future__ import annotations

import csv
import difflib
import math
import re
import threading
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_STOP = frozenset("""
a about above after again all also am an and any are as at be because been before being below between both but by can could
did do does doing down during each few for from further had has have having he her here hers him his how i if in into is it
its just me more most my no nor not now of off on once only or other our out over own same she should so some such than that
the their them then there these they this those through to too under until up very was we were what when where which while who
whom why will with would you your paper propose proposed present presents show shows using use used based method methods
approach results result new novel study work however thus also within via
""".split())

_WORD = re.compile(r"[a-z][a-z0-9]{2,}")
_MATH = re.compile(r"\$\$.*?\$\$|\$[^$]*\$|\\\[.*?\\\]|\\begin\{(equation|align|eqnarray)\*?\}.*?\\end\{\1\*?\}", re.S)
_CMD_WITH_ARG = re.compile(r"\\(?:cite[a-z]*|ref|eqref|autoref|Cref|cref|label|includegraphics|input|include|url)\*?(?:\[[^\]]*\])*\{[^}]*\}")
_CMD = re.compile(r"\\[A-Za-z]+\*?")
_COMMENT = re.compile(r"(?<!\\)%.*")


def _stem(word: str) -> str:
    for suffix in ("ations", "ation", "ings", "ing", "ies", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> List[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOP]


def latex_to_prose(tex: str) -> str:
    """Drop comments, math, citation/ref commands and macro names; keep the words."""
    text = _COMMENT.sub(" ", tex)
    text = _MATH.sub(" ", text)
    text = _CMD_WITH_ARG.sub(" ", text)
    text = _CMD.sub(" ", text)
    return re.sub(r"[{}~]", " ", text)


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"\\[a-zA-Z]+|[{}]", "", title.lower())).strip()


class PaperIndex:
    K1 = 1.5
    B = 0.75

    def __init__(self, papers: List[Dict[str, Any]]):
        self.papers = papers
        self.doc_tf: List[Counter] = []
        self.doc_len: List[int] = []
        df: Counter = Counter()
        for paper in papers:
            tokens = tokenize(paper["title"]) * 2 + tokenize(paper["abstract"])  # title weighs double
            tf = Counter(tokens)
            self.doc_tf.append(tf)
            self.doc_len.append(len(tokens))
            df.update(tf.keys())
        n = max(len(papers), 1)
        self.avg_len = (sum(self.doc_len) / n) or 1.0
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.postings: Dict[str, List[int]] = {}
        for i, tf in enumerate(self.doc_tf):
            for term in tf:
                self.postings.setdefault(term, []).append(i)

    def search(self, query_text: str, limit: int = 8, min_year: Optional[int] = None) -> List[Tuple[float, int, List[str]]]:
        q_terms = Counter(t for t in tokenize(query_text) if t in self.idf)
        if not q_terms:
            return []
        scores: Dict[int, float] = {}
        matched: Dict[int, Dict[str, float]] = {}
        for term, qtf in q_terms.items():
            weight = self.idf[term] * (1 + math.log(qtf))
            for i in self.postings.get(term, ()):
                tf = self.doc_tf[i][term]
                norm = tf * (self.K1 + 1) / (tf + self.K1 * (1 - self.B + self.B * self.doc_len[i] / self.avg_len))
                gain = weight * norm
                scores[i] = scores.get(i, 0.0) + gain
                matched.setdefault(i, {})[term] = gain
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        out: List[Tuple[float, int, List[str]]] = []
        for i, score in ranked:
            if min_year and _year(self.papers[i]) < min_year:
                continue
            terms = [t for t, _ in sorted(matched[i].items(), key=lambda kv: kv[1], reverse=True)[:5]]
            out.append((score, i, terms))
            if len(out) >= limit:
                break
        return out


def _year(paper: Dict[str, Any]) -> int:
    try:
        return int(paper.get("year") or 0)
    except ValueError:
        return 0


def load_corpus(directory: Path) -> List[Dict[str, Any]]:
    papers: List[Dict[str, Any]] = []
    seen = set()
    for path in sorted(directory.glob("*.csv")):
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
            for row in csv.DictReader(handle):
                pid = (row.get("id") or "").strip()
                title = (row.get("title") or "").strip()
                if not title or pid in seen:
                    continue
                seen.add(pid)
                papers.append({
                    "id": pid,
                    "year": (row.get("year") or "").strip(),
                    "title": title,
                    "abstract": (row.get("abstract") or "").strip(),
                    "review_status": (row.get("review_status") or "").strip(),
                    "norm_title": normalize_title(title),
                })
    return papers


_CACHE_LOCK = threading.Lock()
_CACHE: Dict[str, Any] = {"sig": None, "index": None}


def get_index(directory: Path) -> PaperIndex:
    files = sorted(directory.glob("*.csv"))
    sig = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in files)
    with _CACHE_LOCK:
        if _CACHE["sig"] != sig or _CACHE["index"] is None:
            _CACHE["index"] = PaperIndex(load_corpus(directory))
            _CACHE["sig"] = sig
        return _CACHE["index"]


def match_cited(paper: Dict[str, Any], bib: Dict[str, Dict[str, str]]) -> Optional[str]:
    """Return the bib key when the paper is already in references.bib (title match)."""
    target = paper["norm_title"]
    if not target:
        return None
    for key, entry in bib.items():
        other = normalize_title(entry.get("title", ""))
        if not other:
            continue
        if other == target or (abs(len(other) - len(target)) < 12 and difflib.SequenceMatcher(None, other, target).ratio() >= 0.93):
            return key
    return None


def suggest_papers(
    directory: Path,
    block_text: str,
    bib: Dict[str, Dict[str, str]],
    limit: int = 8,
    min_year: Optional[int] = None,
    exclude_cited: bool = False,
    marks: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    marks = marks or {}
    if not directory.is_dir() or not any(directory.glob("*.csv")):
        return {"ok": False, "error": f"Paper corpus not found: {directory}", "suggestions": []}
    index = get_index(directory)
    cited_keys = set(re.findall(r"\\cite[a-z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}", block_text))
    cited_here = {k.strip() for group in cited_keys for k in group.split(",")}
    # Cited papers in this block describe the topic well: fold their titles into the query.
    cited_titles = " ".join(bib.get(k, {}).get("title", "") for k in cited_here)
    # Papers the writer marked "relevant" for this section steer later suggestions.
    by_id = {p["id"]: p for p in index.papers}
    relevant_titles = " ".join(by_id[pid]["title"] for pid, m in marks.items() if m == "relevant" and pid in by_id)
    query = latex_to_prose(block_text) + " " + cited_titles + " " + relevant_titles
    hits = index.search(query, limit=(limit + len(marks)) * 3, min_year=min_year)
    suggestions: List[Dict[str, Any]] = []
    for score, i, terms in hits:
        paper = index.papers[i]
        mark = marks.get(paper["id"], "")
        if mark == "dismissed":
            continue
        key = match_cited(paper, bib)
        if exclude_cited and key:
            continue
        abstract = paper["abstract"]
        suggestions.append({
            "id": paper["id"],
            "title": paper["title"],
            "year": paper["year"],
            "abstract": abstract[:600] + ("..." if len(abstract) > 600 else ""),
            "score": round(score, 2),
            "matched_terms": terms,
            "cited": bool(key),
            "bib_key": key or "",
            "cited_in_this_block": bool(key and key in cited_here),
            "mark": mark,
        })
        if len(suggestions) >= limit:
            break
    return {"ok": True, "suggestions": suggestions, "corpus_size": len(index.papers), "query_terms": len(set(tokenize(query)))}
