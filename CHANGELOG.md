# Changelog

## Unreleased

- Adaptive card view (**Eagle** / **Normal** / **Zoomed**) as an always-visible toolbar toggle
  with an **All files / This file** scope button:
  - **Eagle:** merges each top-level section (including figures, tables, subsections, and comments).
  - **Normal (default):** merges consecutive prose paragraphs up to ~300 words while keeping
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
