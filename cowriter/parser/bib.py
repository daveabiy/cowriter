# SPDX-License-Identifier: Apache-2.0
"""Robust BibTeX Parser.

Features:
- Handles both @entry{key, ...} and @entry(key, ...)
- Arbitrary brace nesting inside fields: {A {B} C}
- Quoted strings with escaped quotes: "Value with \"quote\""
- String constants / macros: @string{IEEE_TMI = "IEEE Transactions on Medical Imaging"}
- String concatenation with '#'
- Safe standard-library implementation without external dependencies
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .tokenizer import is_escaped


def _strip_outer_delimiters(val: str) -> str:
    """Strips enclosing braces or quotes if present."""
    val = val.strip()
    if (val.startswith("{") and val.endswith("}")) or (val.startswith('"') and val.endswith('"')):
        return val[1:-1].strip()
    return val


def clean_bibtex_value(val: str) -> str:
    """Cleans LaTeX formatting braces and normalizes whitespace."""
    if not val:
        return ""
    # Remove protective braces {Title} -> Title
    cleaned = re.sub(r"[{}]", "", val)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_bibtex(text: str, *, occurrences=None) -> Dict[str, Dict[str, Any]]:
    """
    Parses BibTeX text into a dictionary mapping citation keys to entry dicts.
    Resolves @string macros across entries.
    """
    entries: Dict[str, Dict[str, Any]] = {}
    strings: Dict[str, str] = {}

    # Entry pattern: @type{ or @type(
    entry_start_pat = re.compile(r"@([a-zA-Z0-9_-]+)\s*([{(])", re.MULTILINE)
    pos = 0
    n = len(text)

    while pos < n:
        m = entry_start_pat.search(text, pos)
        if not m:
            break

        entry_type = m.group(1).lower()
        open_delim = m.group(2)
        close_delim = "}" if open_delim == "{" else ")"
        start_idx = m.start()
        body_start = m.end()

        # Find matching close_delim with balance tracking
        depth = 1
        i = body_start
        while i < n and depth > 0:
            ch = text[i]
            if not is_escaped(text, i):
                if ch == open_delim:
                    depth += 1
                elif ch == close_delim:
                    depth -= 1
                    if depth == 0:
                        break
            i += 1

        end_idx = i
        pos = end_idx + 1

        if depth != 0:
            continue  # unmatched delimiter, skip or proceed

        raw_entry = text[start_idx : end_idx + 1]
        entry_content = text[body_start:end_idx].strip()

        # Handle @comment: ignore
        if entry_type == "comment":
            continue

        # Handle @string{NAME = "value"}
        if entry_type == "string":
            eq_idx = entry_content.find("=")
            if eq_idx != -1:
                s_name = entry_content[:eq_idx].strip().lower()
                s_val = _strip_outer_delimiters(entry_content[eq_idx + 1:].strip())
                strings[s_name] = s_val
            continue

        # Handle normal entries: first item before comma is the key
        comma_idx = entry_content.find(",")
        if comma_idx == -1:
            key = entry_content.strip()
            fields_body = ""
        else:
            key = entry_content[:comma_idx].strip()
            fields_body = entry_content[comma_idx + 1:]

        if not key:
            continue

        fields: Dict[str, Any] = {
            "key": key,
            "type": entry_type,
            "raw": raw_entry.strip(),
        }

        # Parse key-value pairs in fields_body
        field_pat = re.compile(r"([a-zA-Z0-9_-]+)\s*=\s*", re.MULTILINE)
        fpos = 0
        fb_len = len(fields_body)

        while fpos < fb_len:
            fm = field_pat.search(fields_body, fpos)
            if not fm:
                break
            field_name = fm.group(1).lower()
            val_start = fm.end()

            # Skip leading spaces
            while val_start < fb_len and fields_body[val_start].isspace():
                val_start += 1

            if val_start >= fb_len:
                break

            # Parse possibly concatenated tokens: tok1 # tok2 # ...
            # A token can be {brace}, "quote", or bare word / number
            tokens: List[str] = []
            curr = val_start

            while curr < fb_len:
                while curr < fb_len and fields_body[curr].isspace():
                    curr += 1
                if curr >= fb_len or fields_body[curr] in (",", close_delim):
                    break

                if fields_body[curr] == "{":
                    bdepth = 1
                    j = curr + 1
                    while j < fb_len and bdepth > 0:
                        if not is_escaped(fields_body, j):
                            if fields_body[j] == "{":
                                bdepth += 1
                            elif fields_body[j] == "}":
                                bdepth -= 1
                                if bdepth == 0:
                                    break
                        j += 1
                    tokens.append(fields_body[curr + 1 : j])
                    curr = j + 1
                elif fields_body[curr] == '"':
                    j = curr + 1
                    while j < fb_len:
                        if fields_body[j] == '"' and not is_escaped(fields_body, j):
                            break
                        j += 1
                    tokens.append(fields_body[curr + 1 : j])
                    curr = j + 1
                else:
                    # Bare identifier or number
                    j = curr
                    while j < fb_len and fields_body[j] not in ("#", ",", "}", ")", "\n", "\r", "\t", " "):
                        j += 1
                    bare = fields_body[curr:j].strip()
                    if bare:
                        tokens.append(strings.get(bare.lower(), bare))
                    curr = j

                # Skip spaces and check if next is '#'
                while curr < fb_len and fields_body[curr].isspace():
                    curr += 1
                if curr < fb_len and fields_body[curr] == "#":
                    curr += 1
                else:
                    break

            combined_val = "".join(tokens)
            fields[field_name] = re.sub(r"\s+", " ", combined_val).strip()
            # Advance past comma
            comma_loc = fields_body.find(",", curr)
            if comma_loc != -1:
                fpos = comma_loc + 1
            else:
                fpos = curr + 1

        if occurrences is not None and entry_type != 'preamble':
            occurrences.append((key, start_idx, end_idx + 1))
        entries[key] = fields

    return entries


def parse_bibtex_file(bib_path: Path) -> Dict[str, Dict[str, Any]]:
    """Loads and parses a .bib file from disk."""
    if not bib_path.exists():
        return {}
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    return parse_bibtex(text)
