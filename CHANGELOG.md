# Changelog

## Unreleased

- Added Cowriter Doctor for local project, Python, TeX, sandbox, and port diagnostics.
- Expanded the onboarding guide with standalone research and advanced LaTeX examples.
- PDF preview identifies the build source and reports bibliography and sandbox failures.
- CI installs optional authentication test dependencies and compiles the bundled examples.
- Documented experimental ChatGPT sign-in, provider data flow, and release verification.

## 0.2.0 (2026-12-04)

- **Hybrid open-source licensing:** Effective from `0.2.0` onward, the integrated Cowriter Studio (`cowriter/` excluding `cowriter/parser/`, `bridge/`, `scripts/`) is licensed under **GNU AGPL-3.0-or-later**, while the standalone LaTeX parser (`cowriter/parser/`) remains under **Apache-2.0**. Prior releases (`0.1.0` and earlier) remain available under Apache-2.0 (non-retroactive). Added `LICENSES/`, `CONTRIBUTOR_CLA.md` (non-assignment CLA), `RELEASE_CHECKLIST.md`, SPDX headers, and automated licensing compliance tests (`tests/test_licensing.py`).
- **Security hardening:** Enforced canonical project-root confinement, fail-closed `bwrap`-sandboxed LaTeX compilation with `-no-shell-escape`, safe `GIT_ASKPASS` Overleaf authentication, loopback-only Host/CSRF/body-size/CSP protections, outbound SSRF/redirect guards, frontend XSS escaping + KaTeX SRI pinning, pinned CI actions, and `SECURITY.md`.

- `serve_llm.sh` takes a models folder (`--models-dir`, `MODELS_DIR`/`VLLM_MODELS_DIR`) with automatic
  Hugging Face-cache or plain-folder detection, `--list`, a clear error listing available models, and
  offline mode by default.

- Inference diagnostics: every model call records metadata only (task, requested vs. actual model,
  finish reason, token and reasoning-token counts, latency, retry, errors; no prompts or keys) in an
  in-memory ring buffer shown in Log & Model and at `/api/llm_diagnostics`. Replies cut off by the token
  limit are retried once with a doubled budget. Quality modes Fast/Scientific/Deep scale the output
  budget and set OpenRouter reasoning effort. Model substitution is reported; an explicitly chosen but
  unavailable Copilot model is an error. Failed question generation no longer silently falls back to
  generic questions: the real error is shown and offline questions are an explicit, labelled choice.
  Questions carry provenance (model, prompt version).

- New backend **Continue with ChatGPT**: documented OAuth + PKCE + OIDC sign-in, ID-token verification
  (optional `cryptography`), rotating-token refresh, revoke on sign-out, dynamic model list, streaming
  Responses API with typed errors and no billing fallback. Credentials live outside the project
  (`~/.config/cowriter/chatgpt`, 0600). Added `chatgpt_login.py` for laptop sign-in, same-origin
  checks on POST routes, and an `/api/llm_cancel` route. Eligibility is unconfirmed; see README.

- Smarter generated questions: the model first analyses claims, assumptions and gaps, then asks 5-6
  gap-specific questions (generic ones are forbidden; personas are only a tone tag). Local context now
  includes the section outline, two preceding blocks and earlier labels, and the token budget is larger.
  The page warns when only offline fallback questions were produced.
- Live render: math is protected from prose formatting (labels, `%` comments, `\nonumber`
  stripped; label shown as a chip), more environments (gather, multline, flalign, alignat,
  eqnarray) and macros (`\bm`, `\mathds`) are typeset, and KaTeX re-renders if it loads late.
- Eagle folds a leading comment banner into the first section card.

- Adaptive card view (**Eagle** / **Normal** / **Zoomed**) as an always-visible toolbar toggle
  with an **All files / This file** scope button:
  - **Eagle:** merges each top-level section (including figures, tables, subsections, and comments).
  - **Normal (default):** merges up to 2 consecutive prose paragraphs (~150 words) while keeping
    figures, tables, and abstract/theorem/proof blocks separate.
  - **Zoomed:** one block per card, attaching standalone headings across comment lines so 1-line
    titles never sit alone.
- A merged card shows the questions, notes and TODOs of all its blocks; its status is the least
  complete one, and saving it updates every member block.
- **Σ Questions** summarizes the questions of a card, section or file (AI summary, or a plain
  grouped list if offline) and includes **＋ Add summary to this card** to save it onto the card.
- `run.sh` now stops an existing Cowriter process on the requested port before checking port
  availability, so restarts stay on port `8765`.

## 0.1.0

First tagged release.

- Lossless LaTeX block segmenter and parser CLI (`check`, `blocks`, `bib-check`, `roundtrip`).
- Review cards with Socratic questions, notes and live PDF check.
- Journal-aware cards: a section heading and its first paragraph form one card (the block id stays the paragraph's); abstracts, theorem-like environments and proofs stay one card with a `role`.
- Saves change only the card's lines, keep CRLF and the final newline, write atomically, and make a backup first. If the file changed on disk, the save is refused with a reload prompt.
- AI backends: OpenRouter (OAuth login or pasted key), GitHub Copilot bridge, local vLLM/Ollama/LM Studio.
- Continuous integration runs the test suite on Python 3.12.
