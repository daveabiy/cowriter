# Security Policy

## Supported Security Boundary

Cowriter Studio is a **local-first, single-user** LaTeX writing and review studio designed to run on loopback (`127.0.0.1` / `localhost` / `[::1]`).

### Key Controls
- **Loopback-only by default:** The HTTP server binds to `127.0.0.1` and refuses non-loopback binds unless `COWRITER_ALLOW_PUBLIC=1` is explicitly set. Use SSH port forwarding (`ssh -L 8765:127.0.0.1:8765 user@host`) for remote access rather than exposing the port on a network interface.
- **Host, Origin, and CSRF protection:** `Host` headers are validated against loopback on both `GET` and `POST` requests to mitigate DNS rebinding. `POST` endpoints reject cross-site `Origin` / `Sec-Fetch-Site` headers, non-JSON form content types, malformed JSON, and oversized bodies (>4 MiB).
- **Canonical project-root confinement:** File reads, writes, insertions, backups, backup restores, figure previews, parser `\input` resolution, and QA log exports are confined to their respective canonical root directories using resolved path containment checks (blocking `..` traversal, absolute paths, prefix collisions, and symlink escapes).
- **Sandboxed LaTeX compilation (fail-closed):** `pdflatex` and `bibtex` are invoked directly without `bash -c` and with `-no-shell-escape`, `openin_any=p`, `openout_any=p`, resource limits, and OS-level `bubblewrap` (`bwrap`) isolation (read-only project mount, network unshared, isolated `/tmp`). If `bwrap` is unavailable, compilation fails closed unless `COWRITER_TRUSTED_COMPILE=1` is explicitly set for a trusted project. Shell escape requires both `COWRITER_TRUSTED_COMPILE=1` and `COWRITER_ALLOW_SHELL_ESCAPE=1`.
- **Safe Git and credential handling:** Overleaf tokens are passed via a short-lived `0700` `GIT_ASKPASS` helper (never embedded in git URLs or CLI arguments). Git operations disable repository hooks (`core.hooksPath=/dev/null`) and local `file://` transport (`protocol.file.allow=never`). Private state directories use `0700` and state/key files use `0600`.
- **Outbound URL and AI boundaries:** Outbound requests reject non-HTTP(S) schemes and cloud metadata endpoints (`169.254.169.254`, etc.) and strip `Authorization`/`Cookie` headers on cross-origin redirects. Manuscript text, bibliography entries, and retrieved abstracts are treated as untrusted data; model outputs never directly modify files or execute commands.
- **Frontend hardening:** Dynamic values are HTML-escaped, third-party KaTeX CDN assets are pinned with Subresource Integrity (`sha384`), and responses include CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.

### Trusted-Project Assumptions & Remaining Limitations
- Cowriter is not a multi-tenant web service. Anyone with local access to the running loopback port or user account can interact with the active project.
- Cloud AI providers (OpenRouter, ChatGPT, GitHub Copilot) receive the active block context when selected; use local vLLM/Ollama/LM Studio for strictly confidential manuscripts.
- The browser UI still uses inline event handlers (`'unsafe-inline'` in CSP `script-src`); eliminating inline handlers would require refactoring the single-file frontend.

## Licensing

Cowriter Studio is licensed under `AGPL-3.0-or-later` (`LICENSE`) with the standalone LaTeX parser (`cowriter/parser/`) under `Apache-2.0` (`cowriter/parser/LICENSE`). See `NOTICE` and `CONTRIBUTOR_CLA.md` for full terms.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for suspected security vulnerabilities.

1. Use GitHub's **Private Vulnerability Reporting** ("Report a vulnerability" under the repository's **Security** tab), or contact the repository maintainer directly.
2. Include a clear description, reproduction steps or proof-of-concept using synthetic data, affected commit/version, and potential impact.
3. We aim to acknowledge reports within 5 business days and coordinate a fix before public disclosure.
