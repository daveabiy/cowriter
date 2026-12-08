# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only local readiness checks for Cowriter Studio."""

from __future__ import annotations

import argparse
import ctypes.util
import errno
import importlib.util
import os
import re
import shutil
import socket
import sys
from pathlib import Path

from .latex_env import probe_compile_sandbox


def find_entry_points(project: Path) -> list[Path]:
    pattern = re.compile(r"(?m)^\s*\\documentclass\b")
    preferred = {"main", "paper", "article", "thesis"}
    candidates = []
    for path in project.rglob("*.tex"):
        relative = path.relative_to(project)
        if any(part.startswith(".") for part in relative.parts):
            continue
        try:
            if not path.resolve().is_relative_to(project):
                continue
            if pattern.search(path.read_text(encoding="utf-8", errors="replace")):
                candidates.append(relative)
        except OSError:
            continue
    return sorted(candidates, key=lambda p: (len(p.parts), p.stem not in preferred, p))


def check_port(port: int) -> tuple[bool, str]:
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            return False, "port is already in use. Try another --port."
        return False, "could not bind a loopback socket. Check host or container permissions."
    return True, "available on loopback"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(os.environ.get("COWRITER_PROJECT") or "."))
    parser.add_argument("--port", type=int, default=os.environ.get("COWRITER_PORT", "8765"))
    parser.add_argument("--probe-local-ai", action="store_true",
                        help="Check TCP connectivity to the configured loopback inference endpoint.")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    project = args.project.expanduser().resolve()
    print("Cowriter Doctor")
    print(f"Python {sys.version.split()[0]} ({sys.executable})")
    python_ok = sys.version_info >= (3, 12)
    if not python_ok:
        print("Python: use Python 3.12 or later.")
    environment = sys.prefix != sys.base_prefix or bool(os.environ.get("CONDA_PREFIX"))
    print("Environment:", "venv or Conda active" if environment else "system interpreter")
    project_ok = project.is_dir() and os.access(project, os.R_OK | os.X_OK)
    entries = find_entry_points(project) if project_ok else []
    print(f"Project: {project}")
    if not project_ok:
        print("Project: unreadable or missing. Pass a readable directory with --project.")
    elif not os.access(project, os.W_OK):
        print("Project: directory is not writable. Reading may work; check permissions before editing.")
    print("LaTeX entry points:", ", ".join(map(str, entries)) or "none detected; check the project path and root document")

    data = Path(os.environ.get("COWRITER_HOME") or Path.home() / ".cowriter").expanduser().resolve()
    parent = next((p for p in (data, *data.parents) if p.exists()), data)
    data_ok = parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)
    print(f"State and backups: {data}")
    if not data_ok:
        print("State and backups: choose a writable COWRITER_HOME.")
    port_ok, port_status = check_port(args.port)
    print(f"Port {args.port}: {port_status}")

    for name in ("pdflatex", "bibtex", "xelatex", "lualatex", "biber"):
        print(f"{name}:", "available" if shutil.which(name) else "missing; install the corresponding TeX Live package if needed")
    sandbox_ok, message = probe_compile_sandbox()
    print(f"Sandbox: {message}")
    gs_ok = bool(shutil.which("gs") or ctypes.util.find_library("gs"))
    print("Ghostscript:", "available" if gs_ok else "optional; install Ghostscript for EPS conversion")
    for package, feature in (("cryptography", "experimental ChatGPT sign-in"),
                             ("faster_whisper", "dictation"), ("piper", "read-aloud")):
        print(f"{feature}:", "dependency available" if importlib.util.find_spec(package)
              else "optional dependency missing; see the installation guide")

    provider = os.environ.get("LLM_PROVIDER", "local_vllm")
    recognized = provider in ("local_vllm", "vscode_bridge", "openrouter", "chatgpt")
    print("AI backend (process environment):",
          provider if recognized else "unrecognized provider; check LLM_PROVIDER")
    print("Saved UI settings, credentials, and provider eligibility were not checked.")
    if args.probe_local_ai:
        from urllib.parse import urlsplit

        try:
            endpoint = urlsplit(os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11434/v1"))
            if endpoint.scheme not in ("http", "https") or endpoint.hostname not in ("localhost", "127.0.0.1", "::1"):
                print("Local AI: use a loopback HTTP(S) endpoint for this probe.")
            else:
                host = "127.0.0.1" if endpoint.hostname == "localhost" else endpoint.hostname
                port = endpoint.port or (443 if endpoint.scheme == "https" else 80)
                with socket.create_connection((host, port), timeout=2):
                    print("Local AI: TCP connection established; model readiness is untested.")
        except (ValueError, OSError):
            print("Local AI: connection unavailable; check the local inference server.")

    core_ok = python_ok and project_ok and data_ok and port_ok
    print("Core Studio:", "ready" if core_ok else "check configuration above")
    if not shutil.which("bibtex"):
        print("Bibliographies: install BibTeX to resolve citations in PDF previews.")
    print("PDF preview:", "prerequisites available" if entries and sandbox_ok and shutil.which("pdflatex")
          else "blocked under the default isolation policy; editing can continue")
    return 0 if core_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
