# Cowriter Detailed Guide & Reference

[← Back to main README](../README.md)

This guide covers full installation options, step-by-step AI backend setup, command-line tools, Overleaf sync, configuration, privacy, and troubleshooting.

---

## Contents

- [Installation Options](#installation-options)
- [Choose & Set Up an AI Backend](#choose--set-up-an-ai-backend)
- [Configuration Reference](#configuration-reference)
- [Troubleshooting](#troubleshooting)
- [System Architecture](#system-architecture)
- [Standalone LaTeX Parser & CLI](#standalone-latex-parser--cli)
- [Literature & Citation Engine](#literature--citation-engine)
- [Overleaf Git Sync](#overleaf-git-sync)
- [Privacy, Security & Backups](#privacy-security--backups)
- [Running the Test Suite](#running-the-test-suite)

---

## Installation Options

Cowriter's core server and LaTeX parser use only the Python standard library (tested on Python 3.12). A TeX Live install (`pdflatex` and `bibtex`) is only needed if you want the live PDF preview.

### Option A: Conda / Mamba (includes optional voice tools)

```bash
git clone https://github.com/daveabiy/cowriter.git
cd cowriter

mamba env create -f environment.yml
mamba activate refiner

COWRITER_PROJECT=$PWD/demo ./run.sh --fg
```

Open **`http://127.0.0.1:8765`** in your browser. This environment also installs the optional voice features (`faster-whisper` for dictation, `piper-tts` for read-aloud).

`./run.sh` without `--fg` starts the server in the background; stop it with `./run.sh --stop`. If port `8765` is busy, it tries the next five ports and prints the one it chose.

The [bundled quickstart manuscript](../demo/README.md) starts at `demo/main.tex`. Select Section PDF or Full Chapter to compile the entire document; Block PDF only compiles the selected block. Cowriter converts required EPS images in its build cache using Ghostscript (`gs` or `libgs`), without enabling LaTeX shell escape. This supports up to 16 EPS images per compile.

For documents in a subdirectory, previews and repairs also search beside the selected document for local classes, inputs, figures and bibliography files; the project root remains the first search location.

In AI Partner → LaTeX Fix, review a validated repair's diff before applying it. Cowriter retains per-project backups from before the first and latest approved isolated repairs. The restore controls can restore the latest repair's files or all AI-repaired project files; they refuse to overwrite files edited since the repair or last restore. Quick AI suggestions are placed in the draft for review rather than applied automatically; manually saved drafts do not create these repair restore points.

The same panel can install a named Python package with pip after explicit confirmation. Cowriter must itself be running in the desired virtualenv or active Conda environment; system-wide installs are not available in the interface. Python packages and TeX packages are distinct.

#### Requirements for the `refiner` Environment

| Use case | Software / packages | Hardware |
| :--- | :--- | :--- |
| **Core Studio + Voice** *(included in `environment.yml`)* | Python 3.12, `faster-whisper`, `piper-tts` | Any laptop/desktop CPU; ~2 GB RAM |
| **Continue with ChatGPT** *(optional)* | `pip install cryptography` | CPU only |
| **Live PDF & Isolated Smart Repair** *(optional)* | TeX Live (`pdflatex`, `bibtex`, optional `xelatex`/`lualatex`/`kpsewhich`) + Linux `bubblewrap` (`bwrap`) | CPU only |
| **Running test suite** *(dev)* | `pip install pytest` | CPU only |
| **Self-hosted vLLM (`serve_llm.sh`)** *(optional)* | `pip install vllm` (plus optional `flashinfer-python` for FP8/MoE kernels) | NVIDIA GPU with recent CUDA driver (e.g., 1–2× 40–80 GB GPUs for ~32B models; 4× 80–96 GB GPUs for ~235B FP8 models) |

> **Tip:** To keep `refiner` lightweight on machines that do not host local models, leave `vllm` uninstalled in `refiner` and point `VLLM_PYTHON` in `.env` to a separate GPU environment that has `vllm`.

### Option B: Pure Python Standard Library (`venv`)

Run with zero third-party packages:

```bash
python3 -m venv .venv
source .venv/bin/activate

export COWRITER_PROJECT=/path/to/your/thesis
PYTHONPATH=cowriter python3 cowriter/server.py --port 8765
```

### Option C: HPC / DESY Maxwell Cluster

On RHEL / Slurm cluster nodes (such as DESY Maxwell), Cowriter detects and loads TeX Live modules automatically:

```bash
module load maxwell mamba
module load maxwell texlive
mamba activate refiner

COWRITER_PROJECT=/path/to/your/thesis ./run.sh --fg
```

**Working on a remote machine or login node?** Cowriter listens only on `127.0.0.1`. Forward port `8765` instead of exposing it publicly—either with VS Code's **Ports** panel or via SSH:

```bash
ssh -L 8765:127.0.0.1:8765 user@host
```

Then open **`http://127.0.0.1:8765`** in your local browser.

---

## Choose & Set Up an AI Backend

Cowriter works with any OpenAI-compatible chat endpoint. Pick **one** backend below—you can switch any time in **🧠 AI Partner → 📓 Log & Model** (or from the small provider dropdown at the top of the Partner tab).

| Backend | Best for | Cost / Privacy | Setup |
| :--- | :--- | :--- | :--- |
| **OpenRouter** | Easiest laptop setup; access ChatGPT, Claude, Gemini, and more with one key | Pay per use; text is sent to OpenRouter and the model vendor | Create a key at [openrouter.ai](https://openrouter.ai) |
| **Continue with ChatGPT** | Using your existing ChatGPT Plus / Pro / Business plan locally | Uses your ChatGPT plan limits (no API billing); text goes to OpenAI | `pip install cryptography`, then sign in |
| **GitHub Copilot Bridge** | You already use Copilot inside VS Code | Covered by your Copilot plan | Install [`bridge/`](../bridge/) in VS Code and click Allow |
| **Local vLLM / Ollama / LM Studio** | Sensitive drafts, or you have a GPU / cluster | Everything stays on your machine or cluster | Point `LLM_BASE_URL` in `.env` at your server |

### OpenRouter (Step by Step)

1. Create an account and API key at [openrouter.ai](https://openrouter.ai) (Keys page; add credit for paid models).
2. Start Cowriter and open the web UI (press `Ctrl+Shift+R` if you just updated Cowriter).
3. In the right panel, open **🧠 AI Partner → 📓 Log & Model**.
4. Set *Active LLM Backend* to **OpenRouter**.
5. Click **Log in with OpenRouter**, or paste your key into the password box and click **Save key**.
6. Pick a model from the dropdown (for example `anthropic/claude-sonnet-4`, `openai/gpt-4o`, or `openrouter/auto`).

Headless launch (no UI needed):

```bash
export OPENROUTER_API_KEY=sk-or-v1-...        # takes priority over a saved key
./run.sh --fg --provider openrouter --model anthropic/claude-sonnet-4
```

Your key is stored in `~/.cowriter/<project>-<hash>/state/openrouter_key.json` with owner-only permissions (`0600`) and is never sent back to the browser. Click **Log out** in the same box to delete it. If OAuth login is rejected on a forwarded or non-standard port, paste your key directly—it works the same way.

### Continue with ChatGPT (Your Plan)

Uses OpenAI's documented OAuth Authorization Code + PKCE + OIDC flow ("Sign in with ChatGPT", plan usage for open-source local apps). You sign in only on OpenAI's website; Cowriter never sees your password or cookies. It calls `https://api.openai.com/v1/responses` with `store:false` and streaming, discovers models from `/v1/models`, never uses undocumented web endpoints, and never falls back to a paid API if your plan limit is reached (the UI shows **Manage usage**).

1. Install `cryptography` so Cowriter can verify the ID-token signature: `pip install cryptography`.
2. Open **🧠 AI Partner → 📓 Log & Model**, select **Continue with ChatGPT**, click **Continue with ChatGPT**, and allow plan usage.
3. Pick a model from the list. Headless launch: `./run.sh --provider chatgpt`.

Credentials live in `~/.config/cowriter/chatgpt/` (override with `COWRITER_CHATGPT_DIR`) with `0700` folder / `0600` file permissions, outside your LaTeX project and Git, and are never sent to the browser, logs, or prompts. **Sign out** revokes the refresh token at OpenAI and clears local tokens.

**Remote host (cluster / VM):** Sign-in redirects to `http://127.0.0.1:<port>/auth/callback` on the machine running your browser. Either:
- forward the callback port: `ssh -L 1455:127.0.0.1:1455 user@host` (the UI displays the exact port and link), then click the button; or
- sign in on your laptop: copy `cowriter/chatgpt_auth.py` and `cowriter/chatgpt_login.py` to your laptop, run `python chatgpt_login.py USER@host`, and run the printed `scp` commands.

*Notes & limits:* Intended for open-source local personal projects; temperature and max-token controls are not supported on this route; structured output relies on prompting; figure analysis works only if the selected model accepts images; CI tests are mocked (verify live with sign in → list models → one question → sign out).

### GitHub Copilot Bridge

1. In VS Code, load or package the unpublished extension in [`bridge/`](../bridge/).
2. Run **Cowriter: Authorize & Test GitHub Copilot Bridge** from the Command Palette and click **Allow**.
3. Start Cowriter with `./run.sh --fg --copilot`, or select **GitHub Copilot** in the UI.

### Local vLLM, Ollama, or LM Studio

```bash
cp .env.example .env        # edit LLM_BASE_URL, LLM_MODEL, LLM_API_KEY
./run.sh --fg --vllm
```

To serve a model yourself with vLLM on a GPU machine, use `serve_llm.sh` (requires a Python environment with `vllm`).

**Installing vLLM into `refiner` (single-environment setup on a GPU node):**

```bash
ssh <gpu-node>
mamba activate refiner
python3 -m pip install vllm
# Optional: accelerated FP8 / MoE attention kernels on Hopper/Blackwell GPUs
python3 -m pip install flashinfer-python
```

**Keeping `refiner` lightweight (separate vLLM environment):**

If `vllm` is already installed in another Python environment, leave `refiner` untouched and set `VLLM_PYTHON` in your git-ignored `.env` (or on the command line):

```bash
VLLM_PYTHON=/path/to/vllm-env/bin/python
```

**Reusing downloaded models across users:**

```bash
./serve_llm.sh --models-dir /path/to/models --list
MODEL=Qwen/Qwen3-32B TP=2 GPU=0,1 ./serve_llm.sh --models-dir /path/to/models
# Example for a large FP8 MoE model across 4 GPUs on a custom port:
VLLM_PORT=8002 MODEL=Qwen/Qwen3-235B-A22B-Instruct-2507-FP8 TP=4 GPU=0,1,2,3 \
  ./serve_llm.sh --share --models-dir /path/to/models
```

You can also set `MODELS_DIR` or `VLLM_MODELS_DIR` in `.env`. Both Hugging Face cache layouts (`models--Org--Name/`, optionally inside `hub/`) and plain model folders containing `config.json` are detected automatically. Offline mode is on by default (`VLLM_OFFLINE=0` allows downloads). To share a models folder with a group: `chmod -R g+rX /path/to/models`.

**Sharing one vLLM server across cluster nodes:** By default `serve_llm.sh` listens only on `127.0.0.1`. To let colleagues on other nodes of the same cluster connect without SSH access to the GPU node, start it with `--share`:

```bash
MODEL=Qwen/Qwen3-32B TP=2 GPU=0,1 ./serve_llm.sh --share
```

`--share` binds `0.0.0.0`, requires an API key, and creates or reuses a `0600` key file at `~/.cowriter/vllm_api_key` (never inside the repo). The key is passed via the `VLLM_API_KEY` environment variable so it stays hidden from `ps`. Colleagues point Cowriter at `http://<gpu-node>:8001/v1` and enter the key in **🧠 AI Partner → 📓 Log & Model** (or in their git-ignored `.env` as `LLM_BASE_URL` and `LLM_API_KEY`). Never commit internal hostnames or API keys to Git.

---

## Configuration Reference

Copy `.env.example` to `.env` (git-ignored). Every variable is optional.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `COWRITER_PROJECT` | current directory | Folder containing your `main.tex` |
| `COWRITER_HOME` | `~/.cowriter` | Stores review state, backups, logs, and saved keys |
| `COWRITER_HOST` / `COWRITER_PORT` | `127.0.0.1` / `8765` | Server bind address and port |
| `COWRITER_CONTACT` | unset | Contact email sent to OpenAlex / Crossref polite pool |
| `TEXLIVE_BIN` | from `PATH` | Directory containing `pdflatex` and `bibtex` |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | `http://localhost:8001/v1`, `local`, `local-model` | Local OpenAI-compatible server settings |
| `LLM_MAX_TOKENS`, `LLM_TEMPERATURE` | `1400`, `0.25` | Response length and creativity limits |
| `OPENROUTER_API_KEY` | unset | OpenRouter key (overrides a key saved in the UI) |

`run.sh` flags: `--fg`, `--stop`, `--port N`, `--copilot`, `--vllm`, `--provider local_vllm|vscode_bridge|openrouter|chatgpt`, `--model ID`, `--base-url URL`.

---

## Troubleshooting

| Problem | How to fix it |
| :--- | :--- |
| Page does not open | Check the terminal output for the active URL and port. On a remote host, forward the port via SSH or VS Code. |
| `Address already in use` | Another Cowriter instance is already running. Run `./run.sh --stop`, or launch on another port with `--port 8770`. |
| The OpenRouter box is missing | Select **OpenRouter** in *Active LLM Backend* first. If the option is missing completely, restart the server and press `Ctrl+Shift+R`. |
| Badge says *vLLM Offline* | No local model server is reachable at `LLM_BASE_URL`. Switch to OpenRouter, ChatGPT, or Copilot—or start your local server. |
| *OpenRouter: log in* badge after saving a key | The key was rejected or has no remaining credit. Check it at [openrouter.ai](https://openrouter.ai). |
| Questions or grammar checks fail with a model error | The chosen model ID is unavailable for your current backend. Pick another model from the dropdown. |
| PDF preview says `pdflatex not found` | Install TeX Live, run `module load maxwell texlive` on Maxwell, or set `TEXLIVE_BIN` in `.env`. |
| Updates not visible after `git pull` | Restart the Cowriter server; Python code is loaded once at startup. |

---

## System Architecture

Cowriter separates its **zero-dependency LaTeX parser** (`cowriter/parser/`) from the **local web app** (`cowriter/server.py`, `cowriter/index.html`, `cowriter/calm.js`).

```mermaid
flowchart TB
    subgraph Storage ["📁 Your Local Files (100% Private)"]
        TEX["📄 LaTeX Source<br/>(main.tex + chapters/*.tex)"]
        BIB["📚 Bibliography<br/>(references.bib)"]
        CORPUS["📑 Paper Corpus<br/>(OpenAlex CSV Exports)"]
        STATE["💾 Review State &amp; Backups<br/>(~/.cowriter/&lt;project&gt;-&lt;hash&gt;/)"]
    end

    subgraph Parser ["⚡ Exact-Line LaTeX Parser (cowriter/parser/)"]
        LEXER["Lexer &amp; Tokenizer<br/>(Nested Braces &amp; Verbatim Guard)"]
        SEGMENTER["Block Splitter<br/>(Exact Line Ranges [start, end])"]
        RESOLVER["Include Resolver<br/>(\\input Trees &amp; Cycle Guard)"]
        GRAPH["Project Graph<br/>(Labels, Refs &amp; BibTeX)"]
    end

    subgraph Studio ["🖥️ Cowriter Web App (http://127.0.0.1:8765)"]
        OUTLINE["📑 Outline<br/>(Chapters &amp; Progress)"]
        FOCUS["🎯 Stepping-Stone Editor<br/>(One Card at a Time)"]
        INSPECTOR["🔍 Right Panel<br/>(KaTeX, PDF, AI Partner, Citations)"]
    end

    subgraph Intelligence ["🧠 Pluggable AI Backends"]
        VLLM["Local vLLM / Cluster"]
        OLLAMA["Ollama / LM Studio"]
        BRIDGE["VS Code Copilot Bridge"]
        OPENROUTER["OpenRouter / ChatGPT"]
    end

    TEX --> LEXER
    BIB --> RESOLVER
    CORPUS --> RESOLVER
    LEXER --> SEGMENTER
    SEGMENTER --> RESOLVER
    RESOLVER --> GRAPH
    GRAPH --> Studio
    Studio <--> STATE
    INSPECTOR <--> Intelligence
```

---

## Standalone LaTeX Parser & CLI

You can run Cowriter's parser directly from the terminal or in CI pipelines with zero external packages.

### 1. Cross-Reference & Citation Check (`check`)

Follows `\input` trees and checks every `\label`, `\ref`, `\eqref`, and `\cite` across files:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli check /path/to/your/thesis
```

Example output when issues are found:

```text
🚨 Issues Found (1 errors, 1 warnings):
  [ERROR] ch2_absorption/ch2.tex:42 [UNRESOLVED_REFERENCE] Reference '\ref{sec:missing}' is not defined.
  [WARNING] ch1_selfphish/ch1.tex:89 [UNRESOLVED_CITATION] Citation '\cite{smith2025}' missing from .bib.
```

### 2. Inspect or Export Blocks (`blocks`)

```bash
# Pretty table of parsed blocks with 1-based line ranges
PYTHONPATH=cowriter python3 -m cowriter.parser.cli blocks path/to/chapter.tex

# JSON export for scripts or pipelines
PYTHONPATH=cowriter python3 -m cowriter.parser.cli blocks path/to/chapter.tex --json
```

In the web UI, a section heading is grouped with its opening paragraph so one-line titles never sit alone. Abstracts, theorems, and proofs stay together as single cards with a `role` (`abstract`, `theorem`, `proof`, `frontmatter`).

### 3. BibTeX Validator (`bib-check`)

Checks nested braces, `@string` macros, and required fields (`title`, `author`, `year`):

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli bib-check references.bib
```

### 4. Exact Round-Trip Check (`roundtrip`)

Verifies that splitting a `.tex` file accounts for every single non-blank line without dropping comments or formatting:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli roundtrip main.tex
```

---

## Literature & Citation Engine

Cowriter uses a local BM25 ranker to suggest relevant papers as you edit—combining two grounded sources so it never invents fake references:

```mermaid
graph LR
    P[Active Paragraph] --> BM25((BM25 Ranker))
    BIB[Project references.bib] -->|Titles &amp; Abstracts| BM25
    CSV[OpenAlex CSV Export] -->|Titles &amp; Abstracts| BM25
    BM25 --> SUGG[Ranked Paper Cards]
    SUGG --> CITE["Copy \\citep{key}"]
    SUGG --> ADD["+ Add to references.bib"]
```

1. **Your project bibliography (`references.bib`):** Highlights papers already in your `.bib` with a green badge and a 1-click **Copy `\citep{key}`** button.
2. **OpenAlex CSV exports:** Searches local survey exports, shows matching terms, and offers **`+ Add to references.bib`** to fetch clean BibTeX automatically.

---

## Overleaf Git Sync

Cowriter edits files directly on disk, so it pairs cleanly with Overleaf's Git bridge:

```bash
# 1. Clone your Overleaf project (paste your Overleaf Git Token when prompted)
scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>

# Optional: cache your Overleaf token once so you don't re-enter it
git config --global credential.helper store
```

Day-to-day workflow:

```bash
# Pull latest changes from Overleaf
git -C ~/cowriter-projects/<project-id> pull --rebase

# Open in Cowriter
COWRITER_PROJECT=~/cowriter-projects/<project-id> ./run.sh --fg

# Push your edits back to Overleaf
git -C ~/cowriter-projects/<project-id> commit -am "Refine Chapter 2 methods"
git -C ~/cowriter-projects/<project-id> push origin main
```

---

## Privacy, Security & Backups

- **Localhost by default:** Cowriter binds strictly to `127.0.0.1`.
- **Clean Git repo:** Review states, questions, chat logs, and rolling backups are stored in `~/.cowriter/<project>-<hash>/`, never inside your thesis folder.
- **Safe line-range saves & conflict checks:** Before saving, Cowriter verifies the file hasn't changed on disk since you loaded it. If it has, it asks before overwriting.
- **Automatic rolling backups:** Every save creates a timestamped backup in `~/.cowriter/<project>-<hash>/state/backups/` named `YYYYMMDD_HHMMSS__<path with / replaced by __>` (keeping the newest 50 per file). To restore one, copy it over the file in your project.
- **Where your text goes:** With local vLLM, Ollama, or LM Studio, nothing leaves your machine or cluster. With OpenRouter, ChatGPT, or GitHub Copilot, your active block is sent to that provider—only choose cloud backends for text you are comfortable sharing with them.

---

## Running the Test Suite

```bash
python3 -m pip install pytest
python3 -m pytest -q
```

On DESY Maxwell:

```bash
module load maxwell mamba && mamba activate refiner
python3 -m pytest -q
```

Expected output:

```text
........................................................................ [ 62%]
...........................................                              [100%]
115 passed, 1 skipped in 0.50s
```

*(The 1 skipped test runs automatically when `cryptography` is installed.)*

---

[← Back to main README](../README.md) · [Contributing](../CONTRIBUTING.md) · [Changelog](../CHANGELOG.md)
