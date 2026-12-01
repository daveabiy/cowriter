# Changelog

## Unreleased

- Adaptive grouping: choose how many paragraphs form one review card (fine, heading + first
  paragraph, short ~120 words, medium ~300 words, whole section). Set it for the whole project
  and override it per file. Figures, tables, headings and abstract/theorem/proof blocks always
  stay separate.
- A merged card shows the questions, notes and TODOs of all its paragraphs; its status is the
  least complete one, and saving it updates every paragraph.
- "Σ Questions" summarizes the questions of a card, section or file (AI summary, or a plain
  grouped list if no AI backend is reachable).

## 0.1.0

First tagged release.

- Lossless LaTeX block segmenter and parser CLI (`check`, `blocks`, `bib-check`, `roundtrip`).
- Review cards with Socratic questions, notes and live PDF check.
- Journal-aware cards: a section heading and its first paragraph form one card (the block id stays the paragraph's); abstracts, theorem-like environments and proofs stay one card with a `role`.
- Saves change only the card's lines, keep CRLF and the final newline, write atomically, and make a backup first. If the file changed on disk, the save is refused with a reload prompt.
- AI backends: OpenRouter (OAuth login or pasted key), GitHub Copilot bridge, local vLLM/Ollama/LM Studio.
- Continuous integration runs the test suite on Python 3.12.
