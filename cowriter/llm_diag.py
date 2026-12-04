# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sanitized inference diagnostics: one record per model call, metadata only.

Never stores prompts, thesis text, keys or tokens. Records live in a bounded in-memory ring
(lost on restart by design). ``last()`` returns the most recent record of the calling thread so
callers can attach provenance without changing ``call_local_llm``'s return type.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List

_ALLOWED = (
    "task", "provider", "requested_model", "actual_model", "substituted", "prompt_version",
    "context_hash", "input_chars", "temperature", "max_tokens", "max_tokens_used", "retried",
    "finish_reason", "input_tokens", "output_tokens", "reasoning_tokens", "output_chars",
    "reasoning_present", "quality_mode", "latency_ms", "error", "json_ok", "fallback", "note",
)
_RING: Deque[Dict[str, Any]] = deque(maxlen=200)
_LOCK = threading.Lock()
_TLS = threading.local()


def context_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", errors="replace")).hexdigest()[:10]


def _clean_error(value: Any) -> str:
    text = str(value)
    text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._\-]+", "Bearer <redacted>", text)
    text = re.sub(r"\b(sk|or|gh[pousr])[-_][A-Za-z0-9_\-]{8,}", "<key>", text)
    text = re.sub(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]*", "<jwt>", text)
    return text[:300]


def record(**fields: Any) -> Dict[str, Any]:
    rec: Dict[str, Any] = {"ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    for key in _ALLOWED:
        if key in fields and fields[key] is not None:
            rec[key] = _clean_error(fields[key]) if key == "error" else fields[key]
    with _LOCK:
        _RING.append(rec)
    _TLS.last = rec
    return rec


def last() -> Dict[str, Any]:
    return getattr(_TLS, "last", None) or {}


def annotate_last(**fields: Any) -> None:
    """Add later-known facts (JSON parse result, fallback use) to the thread's last record."""
    rec = last()
    for key, value in fields.items():
        if key in _ALLOWED and value is not None:
            rec[key] = _clean_error(value) if key == "error" else value


def recent(n: int = 50) -> List[Dict[str, Any]]:
    with _LOCK:
        return list(_RING)[-n:][::-1]


def clear() -> None:
    with _LOCK:
        _RING.clear()
    _TLS.last = None
