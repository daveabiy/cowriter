# SPDX-License-Identifier: Apache-2.0
"""Abstract Syntax Tree and Data Models for Cowriter's Lossless LaTeX Parser."""

from dataclasses import dataclass, field, asdict
import hashlib
from typing import Any, Dict, List, Optional


@dataclass
class Block:
    """A contiguous, lossless slice of a LaTeX document."""
    id: str
    index: int
    file: str
    start_line: int
    end_line: int
    kind: str  # "paragraph" | "heading" | "figure" | "table" | "algorithm" | "comment" | "preamble"
    section: str
    content: str
    content_hash: str = ""
    citations: List[str] = field(default_factory=list)
    refs: List[str] = field(default_factory=list)
    labels: List[str] = field(default_factory=list)
    figures: List[str] = field(default_factory=list)
    caption: str = ""
    subpanels: List[Dict[str, Any]] = field(default_factory=list)
    inline_comments: List[str] = field(default_factory=list)
    status: str = "unreviewed"
    comment: str = ""
    prof_comment: str = ""
    prof_resolved: bool = False
    todos: List[str] = field(default_factory=list)
    original_snapshot: str = ""
    questions: List[Dict[str, Any]] = field(default_factory=list)
    removed_questions: List[Dict[str, Any]] = field(default_factory=list)
    chat_history: List[Dict[str, Any]] = field(default_factory=list)
    grammar_suggestions: List[Dict[str, Any]] = field(default_factory=list)
    figure_analysis: Optional[Dict[str, Any]] = None
    referencing_paragraphs: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self):
        if not self.content_hash:
            self.content_hash = hashlib.sha1(self.content.encode("utf-8")).hexdigest()[:10]
        if not self.original_snapshot:
            self.original_snapshot = self.content

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Block":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class LabelDef:
    """A \\label definition site."""
    name: str
    file: Any
    line: int
    kind: str = ""
    block_id: str = ""


@dataclass
class RefUsage:
    """A \\ref, \\eqref, \\cref, or \\autoref call site."""
    key: str
    file: Any
    line: int
    block_id: str = ""
    command: str = "ref"


@dataclass
class CitationUsage:
    """A \\cite or \\citep call site."""
    key: str
    file: Any
    line: int
    block_id: str = ""
    command: str = "cite"


@dataclass
class FigureUsage:
    """An \\includegraphics reference."""
    raw_path: str
    resolved_path: Optional[str]
    file: Any
    line: int
    caption: str = ""
    subpanels: List[str] = field(default_factory=list)
    block_id: str = ""


@dataclass
class DiagnosticIssue:
    """Semantic linter diagnostic."""
    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    file: Any
    line: int
    block_id: str = ""


@dataclass
class DocumentGraph:
    """Complete semantic graph of a LaTeX project."""
    root_file: Any
    project_root: Any
    all_files: List[Any] = field(default_factory=list)
    include_tree: Dict[Any, List[Any]] = field(default_factory=dict)
    blocks: Dict[str, Block] = field(default_factory=dict)
    labels: Dict[str, LabelDef] = field(default_factory=dict)
    references: List[RefUsage] = field(default_factory=list)
    citations: List[CitationUsage] = field(default_factory=list)
    figures: List[FigureUsage] = field(default_factory=list)
    bib_files: List[Any] = field(default_factory=list)
    bib_entries: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    diagnostics: List[DiagnosticIssue] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root_file": str(self.root_file),
            "project_root": str(self.project_root),
            "all_files": [str(f) for f in self.all_files],
            "include_tree": {str(k): [str(target) for target in v] for k, v in self.include_tree.items()},
            "labels": {k: asdict(v) for k, v in self.labels.items()},
            "references": [asdict(r) for r in self.references],
            "citations": [asdict(c) for c in self.citations],
            "figures": [asdict(f) for f in self.figures],
            "diagnostics": [asdict(d) for d in self.diagnostics],
        }
