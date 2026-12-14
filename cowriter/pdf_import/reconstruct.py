# SPDX-License-Identifier: AGPL-3.0-or-later
"""Conservative layout classification and reading order for academic PDFs."""
from dataclasses import dataclass
import re
from statistics import median

from .extract import Page, Region


@dataclass(frozen=True)
class Block:
    kind: str
    text: str
    bounds: tuple[float, float, float, float]


SECTION = re.compile(
    r"(?:(?:\d+(?:\.\d+)*\.?|[IVX]+\.)\s+)?"
    r"(?:Abstract|Keywords|Introduction|Background|(?:Materials and )?Methods|Methodology|"
    r"Results(?: and Discussion)?|Discussion|Conclusions?|Acknowledg[e]?ments|Funding|"
    r"References|Bibliography|Data Availability|Supplementary Material|Appendix(?: [A-Z])?)",
    re.IGNORECASE,
)
CAPTION = re.compile(r"^(Figure|Fig\.|Table)\s+([A-Z]?\d+(?:\.\d+)*)\b", re.IGNORECASE)
STATEMENT = re.compile(r"^(Theorem|Lemma|Proposition|Corollary|Definition|Proof|Remark|Example|Assumption)\b")


def reading_order(page: Page) -> tuple[list[Region], bool]:
    middle = page.width / 2
    left = [r for r in page.regions if r.bounds[2] <= middle]
    right = [r for r in page.regions if r.bounds[0] >= middle]
    spanning = sorted((r for r in page.regions if r.bounds[0] < middle < r.bounds[2]),
                      key=lambda r: r.bounds[1])
    by_position = lambda r: (r.bounds[1], r.bounds[0])
    if not left or not right or not any(a.bounds[1] < b.bounds[3] and b.bounds[1] < a.bounds[3]
                                      for a in left for b in right):
        return sorted(page.regions, key=by_position), False
    ordered = []
    top = -1.0
    for separator in [*spanning, None]:
        bottom = separator.bounds[1] if separator else float("inf")
        for column in (left, right):
            ordered.extend(sorted((r for r in column if top <= r.bounds[1] < bottom), key=by_position))
        if separator:
            ordered.append(separator)
        top = bottom
    return ordered, True


def reconstruct(page: Page) -> tuple[list[Block], list[str]]:
    ordered, columns = reading_order(page)
    warnings = ["Inferred two-column reading order. Compare it with the original page."] if columns else []
    typical_height = median(r.line_height for r in ordered) if ordered else 0
    blocks = []
    for region in ordered:
        text = " ".join(region.text.split())
        if not text:
            continue
        if CAPTION.match(text):
            kind = "caption"
        elif SECTION.fullmatch(text) or (len(text) <= 95 and "\n" not in region.text
                                         and region.line_height > 1.3 * typical_height):
            kind = "heading"
        elif STATEMENT.match(text):
            kind = "statement"
        elif re.search(r"[∑∫√∂∇�]|(?:^|\s)[=≤≥≈](?:\s|$)", text):
            kind = "scientific"
        else:
            kind = "paragraph"
        blocks.append(Block(kind, text, region.bounds))
    if not blocks:
        warnings.append("No selectable text. The page was preserved visually.")
    if any(item.kind == "scientific" for item in blocks):
        warnings.append("Check scientific symbols, grouping, and numerical values against the original.")
    if any(item.kind == "caption" for item in blocks):
        warnings.append("Caption detected. The page image preserves nearby figures and tables for review.")
    return blocks, warnings
