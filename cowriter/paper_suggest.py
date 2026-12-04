# SPDX-License-Identifier: AGPL-3.0-or-later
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


def load_corpus(directory_or_file: Optional[Path]) -> List[Dict[str, Any]]:
    if not directory_or_file:
        return []
    papers: List[Dict[str, Any]] = []
    seen = set()

    if directory_or_file.is_file() and directory_or_file.suffix.lower() == ".csv":
        csv_files = [directory_or_file]
    elif directory_or_file.is_dir():
        csv_files = sorted(directory_or_file.glob("*.csv"))
    else:
        return []

    for path in csv_files:
        try:
            with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
                for row in csv.DictReader(handle):
                    pid = (
                        row.get("id")
                        or row.get("openalex_id")
                        or row.get("doi")
                        or ""
                    ).strip()
                    title = (row.get("title") or "").strip()
                    if not title:
                        continue
                    norm = normalize_title(title)
                    dedup_key = pid if pid else norm
                    if dedup_key in seen:
                        continue
                    seen.add(dedup_key)

                    doi = (row.get("doi") or "").strip()
                    openalex_id = (row.get("openalex_id") or ("" if not pid.startswith("W") else pid)).strip()
                    if pid.startswith("http://") or pid.startswith("https://"):
                        web_id = pid
                    elif openalex_id:
                        web_id = f"https://openalex.org/{openalex_id}"
                    elif doi:
                        web_id = f"https://doi.org/{doi}"
                    else:
                        web_id = pid or norm

                    papers.append({
                        "id": web_id,
                        "openalex_id": openalex_id,
                        "doi": doi,
                        "year": (row.get("year") or "").strip(),
                        "title": title,
                        "abstract": (row.get("abstract") or "").strip(),
                        "authors": (row.get("authors") or row.get("author") or row.get("first_author") or "").strip(),
                        "venue": (row.get("venue") or row.get("journal") or "").strip(),
                        "review_status": (row.get("review_status") or "").strip(),
                        "norm_title": norm,
                        "from_bib": False,
                    })
        except Exception:
            continue
    return papers


def bib_to_corpus(bib: Dict[str, Dict[str, str]]) -> List[Dict[str, Any]]:
    """Convert parsed bibliography entries into searchable corpus papers."""
    papers: List[Dict[str, Any]] = []
    for key, entry in bib.items():
        title = entry.get("title", "").strip("{} \t\r\n")
        if not title or title.lower().startswith("placeholder"):
            continue
        raw_abstract = entry.get("abstract", "").strip()
        aux = [
            entry.get("keywords", ""),
            entry.get("journal", "") or entry.get("booktitle", ""),
            entry.get("author", ""),
        ]
        abstract_text = raw_abstract if raw_abstract else " ".join(p for p in aux if p).strip()
        doi = entry.get("doi", "").strip()
        url = entry.get("url", "").strip()
        paper_id = url or (f"https://doi.org/{doi}" if doi else key)

        papers.append({
            "id": paper_id,
            "openalex_id": "",
            "doi": doi,
            "year": entry.get("year", "").strip(),
            "title": title,
            "abstract": abstract_text,
            "authors": entry.get("author", "").strip(),
            "venue": entry.get("journal", "") or entry.get("booktitle", ""),
            "review_status": "in_bibliography",
            "norm_title": normalize_title(title),
            "bib_key": key,
            "from_bib": True,
        })
    return papers


_CACHE_LOCK = threading.Lock()
_CACHE: Dict[str, Any] = {"sig": None, "index": None}


def get_index(directory: Optional[Path], extra_papers: Optional[List[Dict[str, Any]]] = None) -> PaperIndex:
    csv_files = []
    if directory:
        if directory.is_file() and directory.suffix.lower() == ".csv":
            csv_files = [directory]
        elif directory.is_dir():
            csv_files = sorted(directory.glob("*.csv"))

    sig = (
        tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in csv_files),
        len(extra_papers) if extra_papers else 0,
    )
    with _CACHE_LOCK:
        if _CACHE["sig"] != sig or _CACHE["index"] is None:
            corpus = load_corpus(directory) if csv_files else []
            if extra_papers:
                seen_norm = {p["norm_title"] for p in corpus if p.get("norm_title")}
                for bp in extra_papers:
                    if bp["norm_title"] not in seen_norm:
                        corpus.append(bp)
                        seen_norm.add(bp["norm_title"])
                    else:
                        for cp in corpus:
                            if cp.get("norm_title") == bp["norm_title"]:
                                cp["bib_key"] = bp.get("bib_key", "")
            _CACHE["index"] = PaperIndex(corpus)
            _CACHE["sig"] = sig
        return _CACHE["index"]


def match_cited(paper: Dict[str, Any], bib: Dict[str, Dict[str, str]]) -> Optional[str]:
    """Return the bib key when the paper is already in references.bib (title match)."""
    if paper.get("bib_key"):
        return paper["bib_key"]
    target = paper.get("norm_title")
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
    directory: Optional[Path],
    block_text: str,
    bib: Dict[str, Dict[str, str]],
    limit: int = 8,
    min_year: Optional[int] = None,
    exclude_cited: bool = False,
    marks: Optional[Dict[str, str]] = None,
    include_bib: bool = True,
) -> Dict[str, Any]:
    marks = marks or {}
    has_csv = False
    if directory:
        if directory.is_file() and directory.suffix.lower() == ".csv":
            has_csv = True
        elif directory.is_dir() and any(directory.glob("*.csv")):
            has_csv = True

    bib_papers = bib_to_corpus(bib) if (include_bib and bib) else []

    if not has_csv and not bib_papers:
        return {"ok": False, "error": f"Paper corpus not found: {directory}", "suggestions": []}

    index = get_index(directory if has_csv else None, extra_papers=bib_papers)
    if not index.papers:
        return {"ok": False, "error": f"Paper corpus is empty: {directory}", "suggestions": []}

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
            "from_bib": bool(paper.get("from_bib", False)),
            "openalex_id": paper.get("openalex_id", ""),
            "doi": paper.get("doi", ""),
            "authors": paper.get("authors", ""),
            "venue": paper.get("venue", ""),
        })
        if len(suggestions) >= limit:
            break
    return {"ok": True, "suggestions": suggestions, "corpus_size": len(index.papers), "query_terms": len(set(tokenize(query)))}
