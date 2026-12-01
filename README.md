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

**Demo project (included):**
```bash
git clone https://github.com/daveabiy/cowriter.git && cd cowriter
cp .env.example .env              # optional; edit the LLM endpoint
COWRITER_PROJECT=$PWD/demo ./run.sh --fg
# open http://127.0.0.1:8765
```

**Your Overleaf project:**
```bash
cd /path/to/cowriter
scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>
```

**Requirements:** Python >= 3.9, `pdflatex`/`bibtex` on PATH (or set `TEXLIVE_BIN`). For conda/mamba: `mamba env create -f environment.yml && mamba activate refiner`.

**Optional:** voice dictation and read-aloud (`pip install faster-whisper piper-tts && scripts/get_voice.sh`), or local LLM (`MODEL=<hf-model-id> ./serve_llm.sh` with vLLM).

## Using your own Overleaf project

Cowriter edits a local folder, so an Overleaf project must first be available as a local git clone.

**Quickest way (Overleaf Git, non-interactive):**
Get your Overleaf Git token from Account Settings → Git Integration, then:
```bash
export OVERLEAF_GIT_TOKEN=<your-git-token>
scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>
```
The project clones to `~/cowriter-projects/<project-id>` and Cowriter starts automatically.

**Alternative (interactive prompt):**
```bash
scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>
# When prompted for password, paste your Overleaf Git token (Account Settings → Git Integration)
```

**Git credentials store (remember token):**
```bash
git config --global credential.helper store
# Then run the script; it will store your token for future use
```

**Alternative routes:**
1. **Overleaf -> GitHub -> VS Code:** Menu → Sync → GitHub, then `git clone` your GitHub repo and run `COWRITER_PROJECT=... ./run.sh`.
2. **Manual Overleaf Git:** `git clone https://git.overleaf.com/<project-id>`, then `COWRITER_PROJECT=... ./run.sh`.

**Workflow:** `git pull` before each session, work in Cowriter, then commit and push (and sync back to Overleaf). Cowriter never pushes for you and keeps state outside the project, so nothing extra ends up in your repo. Make a backup branch first.

Optional local LLM: `MODEL=<hf-model-id> ./serve_llm.sh` (needs vLLM).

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
