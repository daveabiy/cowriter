# Cowriter

A local, question-driven co-writing studio for LaTeX theses and papers. Cowriter works on one paragraph at a time and is designed to **ask questions, not to write your text**. You stay the author.

## Features

- **Views:** outline, sections, figures, full-text map, live PDF render, focus mode.
- **Interview:** Socratic questions from different personas (advisor, harsh critic, positive reader, clarification reader, student, editor) and from the section and whole-document perspective. It also asks whether a passage resembles other parts of your document.
- **Checks:** grammar and LaTeX compile checks, with optional AI help to fix compile errors.
- **Figures:** questions generated from figures, plus an action plan per question (run an experiment, fix consistency, add a citation, no action).
- **Citations:** suggests papers for a block via Crossref/OpenAlex/arXiv and asks "have you seen this?".
- **Voice:** dictate answers and have text read aloud (optional, local).
- **LLM:** any OpenAI-compatible local server (vLLM, Ollama, LM Studio), or optionally GitHub Copilot through the VS Code bridge in `bridge/`.

## Quick start

```bash
git clone https://github.com/daveabiy/cowriter.git && cd cowriter
cp .env.example .env              # optional; edit the LLM endpoint
COWRITER_PROJECT=$PWD/demo ./run.sh --fg
# open http://127.0.0.1:8765
```

Point `COWRITER_PROJECT` at your own LaTeX project to use it for real. Requires Python >= 3.9 and `pdflatex`/`bibtex` (set `TEXLIVE_BIN` if they are not on `PATH`). Environment name for conda/mamba users: `mamba env create -f environment.yml && mamba activate refiner`.

Optional local LLM: `MODEL=<hf-model-id> ./serve_llm.sh` (needs vLLM).
Optional voice: `pip install faster-whisper piper-tts && scripts/get_voice.sh`.

## Privacy

- Cowriter runs locally and binds to `127.0.0.1` by default.
- Your project is never copied into this repository. State, backups, caches and question logs live in `~/.cowriter/<project>-<hash>/` (override with `COWRITER_HOME`).
- Your text is sent only to the LLM endpoint you configure. Citation lookup contacts Crossref, OpenAlex and arXiv with paper titles/DOIs.
- Never commit `.env` or anything from `~/.cowriter`.

## Copilot bridge (optional)

`bridge/` is a small VS Code extension that exposes your Copilot models on `127.0.0.1` behind a random bearer token. Use is subject to GitHub Copilot's terms; do not share access.

## Tests

```bash
PYTHONPATH=cowriter python3 -m unittest discover -s tests
```

## License and citation

Apache-2.0 with a `NOTICE` file: derivative works must keep the attribution. Academic users are asked to cite the software; see `CITATION.cff`.
