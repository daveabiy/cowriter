# Changelog

## 0.1.0

First tagged release.

- Lossless LaTeX block segmenter and parser CLI (`check`, `blocks`, `bib-check`, `roundtrip`).
- Review cards with Socratic questions, notes and live PDF check.
- Journal-aware cards: a section heading and its first paragraph form one card (the block id stays the paragraph's); abstracts, theorem-like environments and proofs stay one card with a `role`.
- Saves change only the card's lines, keep CRLF and the final newline, write atomically, and make a backup first. If the file changed on disk, the save is refused with a reload prompt.
- AI backends: OpenRouter (OAuth login or pasted key), GitHub Copilot bridge, local vLLM/Ollama/LM Studio.
- Continuous integration runs the test suite on Python 3.12.
