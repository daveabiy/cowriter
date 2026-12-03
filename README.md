<div align="center">

# 🖋️ Cowriter Studio
### *Socratic Co-Writing & Semantic Analysis Studio for LaTeX Theses and Research Papers*

[![Python Version](https://img.shields.io/badge/python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![LaTeX Engine](https://img.shields.io/badge/LaTeX-TeX%20Live%202022+-008080?style=for-the-badge&logo=latex&logoColor=white)](https://www.tug.org/texlive/)
[![Test Suite](https://img.shields.io/badge/test%20suite-115%20passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
[![Architecture](https://img.shields.io/badge/core-zero--dependency%20stdlib-blueviolet?style=for-the-badge)](#-system-architecture)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20DESY%20Maxwell-orange?style=for-the-badge)](#track-c-desy-maxwell--hpc-cluster-setup)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue?style=for-the-badge)](LICENSE)

<br/>

> **"Write in your own authentic voice. Let AI ask the probing questions a rigorous thesis committee would ask."**

Cowriter is a question-driven co-authoring studio and semantic LaTeX parser. It decomposes dense thesis chapters and manuscripts into **lossless, paragraph-sized stepping stones**, challenging your writing with Socratic critique, cross-referencing literature via OpenAlex and BibTeX, and verifying mathematical rigor—**without hallucinating or overwriting your prose**.

<br/>

<img src="docs/images/hero_workspace.png" alt="Cowriter Studio 3-pane workspace showing document outline, LaTeX stepping-stone editor, and live KaTeX math preview" width="100%"/>

<br/>

---

[Quickstart](#-reproducible-quickstart) •
[What to Click](#-how-to-use-cowriter-what-to-click-for-each-task) •
[Visual Walkthrough](#-visual-workspace-walkthrough) •
[AI Backends](#-choose-an-ai-backend) •
[Configuration](#-configuration-reference) •
[Troubleshooting](#-troubleshooting) •
[CLI Linter](#-standalone-latex-parser--cli-toolkit) •
[Overleaf Sync](#-overleaf-git-synchronization) •
[Testing](#-test-suite--quality-assurance)

---

</div>

<br/>

## 🌟 Key Highlights

| Traditional LLM Assistants | Cowriter Socratic Studio |
| :--- | :--- |
| ❌ Overwrites user paragraphs with generic corporate AI prose | ✅ **Preserves author voice**: Prompts with Socratic questions; author writes the prose |
| ❌ Destroys LaTeX comments, spacing, and macro definitions | ✅ **100% Bit-for-Bit Lossless CST**: Edits strictly within exact line bounds `[start, end]` |
| ❌ Confined to raw text prompts without document context | ✅ **Project Semantic Graph**: Understands `\input` trees, `\label` $\leftrightarrow$ `\ref` pairs, and figures |
| ❌ Hallucinates fake papers and phantom citations | ✅ **Grounded BM25 Recommender**: Queries local OpenAlex exports + project `references.bib` |
| ❌ Requires bloated NodeJS/Rust/Electron build environments | ✅ **Zero-Dependency Standard Library**: Pure Python (tested on 3.12) runs on laptops and HPC clusters |

---

## 🏛️ System Architecture

Cowriter is engineered around two decoupled layers: a **Zero-Dependency Concrete Syntax Tree (CST) Parser** and a **Reactive Web Studio** communicating over local HTTP and JSON-RPC.

```mermaid
flowchart TB
    subgraph Storage ["📁 Local Storage & LaTeX Source (100% Private)"]
        TEX["📄 Thesis / Paper Source<br/>(main.tex + chapters/*.tex)"]
        BIB["📚 Bibliography<br/>(references.bib)"]
        CORPUS["📑 Literature Corpus<br/>(OpenAlex CSV Exports)"]
        STATE["💾 User State & Backups<br/>(~/.cowriter/&lt;project&gt;-&lt;hash&gt;/)"]
    end

    subgraph Parser ["⚡ Lossless CST & Semantic Graph Engine (cowriter/parser/)"]
        LEXER["Stateful Lexer &amp; Tokenizer<br/>(Arbitrary Bracing &amp; Verbatim Guard)"]
        SEGMENTER["Lossless Block Segmenter<br/>(Line Bounds [s, e] &amp; Hashes)"]
        RESOLVER["Recursive Include Resolver<br/>(\input Trees &amp; Cycle Guard)"]
        GRAPH["Semantic Document Graph<br/>(Label-Ref Pairs &amp; BibTeX AST)"]
    end

    subgraph Studio ["🖥️ Cowriter Web Studio (http://127.0.0.1:8765)"]
        OUTLINE["📑 Left Outline Pane<br/>(Progress &amp; Chapter Ticks)"]
        FOCUS["🎯 Center Stepping Stones<br/>(Micro-Goals &amp; Socratic Cards)"]
        INSPECTOR["🔍 Right Inspector Pane<br/>(KaTeX, PDF Sync, AI Partner)"]
    end

    subgraph Intelligence ["🧠 Pluggable LLM Backends (OpenAI Compatible)"]
        VLLM["vLLM / Maxwell Cluster"]
        OLLAMA["Local Ollama / LM Studio"]
        BRIDGE["VS Code Copilot Bridge"]
        OPENROUTER["OpenRouter (ChatGPT / Claude / Gemini)"]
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

## 🚀 Reproducible Quickstart

**You need:** Python 3.12 (the version this project is tested with; the server itself uses only the standard library) and a TeX Live install providing `pdflatex` and `bibtex` (only needed for the PDF preview). An AI backend is optional for browsing and editing, and required for the Socratic questions; see [Choose an AI Backend](#-choose-an-ai-backend).

**Fastest path to a running studio** (about 3 commands, using the bundled demo project):

```bash
git clone https://github.com/daveabiy/cowriter.git && cd cowriter
python3 -m venv .venv && source .venv/bin/activate
COWRITER_PROJECT=$PWD/demo ./run.sh --fg
```
Then open **http://127.0.0.1:8765**. To work on your own thesis, set `COWRITER_PROJECT` to the folder that contains your `main.tex`.

Other setups:

### Track A: Conda / Mamba Environment

```bash
# 1. Clone repository
git clone https://github.com/daveabiy/cowriter.git
cd cowriter

# 2. Create and activate environment with python 3.12 or later
mamba env create -f environment.yml  
mamba activate refiner

# 3. Launch on bundled demo project
COWRITER_PROJECT=$PWD/demo ./run.sh --fg
```
*Now navigate to **`http://127.0.0.1:8765`** in your browser.* The environment also installs the optional voice features (`faster-whisper`, `piper-tts`).

`./run.sh` without `--fg` starts the server in the background; stop it with `./run.sh --stop`. If port 8765 is busy, it tries the next five ports and prints the one it chose.

---

### Track B: Pure Python Standard Library Virtual Environment

Because Cowriter's core server and parser use **only Python standard library modules**, you can run without third-party pip dependencies:

```bash
# 1. Create clean virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Launch directly with python3
export COWRITER_PROJECT=/path/to/my_phd_thesis
PYTHONPATH=cowriter python3 cowriter/server.py --port 8765
```

---

### Track C: DESY Maxwell / HPC Cluster Setup

On RHEL / Slurm cluster nodes (e.g., DESY Maxwell), Cowriter automatically locates and loads the high-performance TeX Live modules:

```bash
# Load module environment
module load maxwell mamba
module load maxwell texlive
mamba activate refiner

# Run Cowriter specifying the cluster thesis directory
COWRITER_PROJECT=/data/hereon/wp/user/$USER/git_folders/paper_selfphish/thesis/my_phd_thesis ./run.sh --fg
```

**Remote machine or cluster login node?** The server only listens on `127.0.0.1`. Forward the port instead of opening it, either with VS Code (Ports panel, forward 8765) or `ssh -L 8765:127.0.0.1:8765 user@host`, then open `http://127.0.0.1:8765` locally.

---

## � How to Use Cowriter (What to Click for Each Task)

When you first open `http://127.0.0.1:8765`, Cowriter starts in **Calm Mode** (a distraction-free view focused on one paragraph at a time). Use this cheat sheet to find every workflow:

| What you want to do | Where to click | What happens |
| :--- | :--- | :--- |
| **Switch between Calm Mode and Full Studio** | Top-right **`Tools`** button | Opens or hides the left file outline, stepping-stone path, and full inspector toolbar. |
| **Pick a chapter or jump to a block** | Left sidebar **Outline** or top stepping-stone bubbles (`✓` / `●` / `○`) | Jumps directly to that section or paragraph without losing unsaved edits elsewhere. |
| **Change how much text is in one card** | Top bar **🦅 Eagle** / **📖 Normal** / **🔍 Zoomed** | Switches between whole-section cards (*Eagle*), ~2-paragraph cards (*Normal*), or single-block cards (*Zoomed*). |
| **Connect an AI backend** | Right pane **🧠 AI Partner** → **📓 Log & Model** | Pick *OpenRouter*, *Continue with ChatGPT*, *GitHub Copilot*, or *Local vLLM*, paste your key or sign in, and pick a model. |
| **Get Socratic questions & record answers** | Right pane **🧠 AI Partner** → **💬 Interview** | Generates persona-based questions anchored to exact sentences. Type your answer in the box and click **💾 Save & Log Answer** (or blur to auto-save). |
| **Check equations & preview formatted text** | Right pane **✨ Live Render** | Renders LaTeX math with KaTeX in real time as you edit the active block. |
| **Compile & view the real PDF** | Right pane **Run PDF** → **Recompile PDF** | Runs `pdflatex` + `bibtex` and shows compilation status, errors, and PDF preview. |
| **Verify citations or find papers to cite** | Right pane **Citations** | Verifies every `\cite{...}` against your `.bib` file and suggests relevant papers with 1-click **Copy `\citep{key}`**. |
| **Save edits safely & track progress** | Bottom of center card: **Save Draft** / **Come Back Later** / **✓ Complete** | Writes *only* the active block's exact line range, creates a timestamped backup under **Backups**, and updates block status. |

---
## 🖥️ Visual Workspace Walkthrough

### 1. Calm Focus Mode vs. Full 3-Pane Studio
Cowriter opens in **Calm Mode** so you can read and refine one stepping stone at a time without visual clutter. Click **`Tools`** in the top-right bar whenever you want the full 3-pane Studio (outline, stepping-stone progress path, and full inspector tabs).

* **Momentum without overwhelm:** Dense chapters are broken into 2-minute actionable blocks.
* **Non-destructive status tracking:** Every block moves through `unreviewed` $\rightarrow$ `needs_work` $\rightarrow$ `verified`.
* **Adaptive card size:** Switch between **🦅 Eagle** (whole section), **📖 Normal** (default, ~2 paragraphs), and **🔍 Zoomed** (single block) at any time.

![Cowriter Calm Mode showing a focused stepping-stone card with live KaTeX preview](docs/images/stepping_stones_view.png)
*Calm Mode (default view): one focused stepping-stone card, progress controls, and live KaTeX math rendering.*

---

### 2. Multi-Persona Socratic Partner
Open **🧠 AI Partner → 💬 Interview** to challenge the active paragraph from distinct scholarly viewpoints:
* **🎓 Advisor:** Spots logical gaps, missing validity boundaries, and weak problem statements.
* **😈 Harsh Critic:** Probes assumptions, edge cases, and experimental counterexamples.
* **🤝 Friendly Peer / 🧑‍🔬 Curious Student:** Flags dense phrasing, undefined symbols, and missing intuition.
* **✒️ Scientific Editor:** Checks notation consistency, citation formatting, and precision.

Each question is anchored to a specific sentence (`Highlight S1`), can be pinned (`⭐ Pinned`) or dismissed (`✕ Unnecessary`), and stores your own handwritten answers alongside the block without ever overwriting your `.tex` prose.

![Cowriter AI Partner drawer showing anchored Socratic questions and saved author answers](docs/images/socratic_partner_drawer.png)
*AI Partner drawer: sentence-anchored Socratic questions, persona badges, and saved author answers.*

---

### 3. Pluggable AI Backend Setup (**Partner → 📓 Log & Model**)
Switch between **Local vLLM / Ollama**, **OpenRouter**, **Continue with ChatGPT**, and **VS Code Copilot Bridge** at any time without restarting the server.

![Cowriter Log & Model panel showing AI backend selector and connection settings](docs/images/model_setup.png)
*Partner → Log & Model: configure your provider, endpoint URL, model ID, or API key directly in the UI.*

---

### 4. Grounded Citations & Literature Suggestions (**Citations** Tab)
Open the **Citations** tab to verify every `\cite{...}` in the active paragraph against your project's `.bib` files and get BM25-ranked suggestions from both your existing bibliography and local OpenAlex exports—with 1-click **Copy `\citep{key}`**.

![Cowriter Citations panel showing BibTeX verification and ranked paper suggestions](docs/images/citations_panel.png)
*Citations tab: live BibTeX verification and 1-click citation copy grounded in your actual `.bib` and OpenAlex corpus.*

---
## �🤖 Choose an AI Backend

Cowriter talks to any OpenAI-compatible chat endpoint. Pick **one** of the following; you can switch at any time in the web UI (**Partner** tab, **Log & Model** sub-tab, section *Model Connection*, or the small provider dropdown at the top of the Partner tab).

| Backend | Best for | Cost / privacy | Setup |
| :--- | :--- | :--- | :--- |
| **OpenRouter** | Easiest start from a laptop. Access to ChatGPT, Claude, Gemini and many others with one key. | Pay per use. Your text is sent to OpenRouter and the model vendor. | Create a key at openrouter.ai, then see below |
| **Continue with ChatGPT** | You have a ChatGPT Plus/Pro/Business plan and run Cowriter locally for your own project. | Uses your ChatGPT plan limits (no API billing). Text goes to OpenAI. | `pip install cryptography`, then see below |
| **GitHub Copilot bridge** | You already have Copilot in VS Code. | Subject to your Copilot plan and terms. | Install the VS Code extension in [`bridge/`](bridge/) and click Allow once |
| **Local vLLM / Ollama / LM Studio** | Sensitive text, or you have a GPU or cluster. | Nothing leaves your machine or cluster. | Point `LLM_BASE_URL` in `.env` at the server |

### OpenRouter (step by step)

1. Create an account and an API key at [openrouter.ai](https://openrouter.ai) (Keys page; add credit if you want paid models).
2. Start Cowriter (see Quickstart) and open the browser UI. Reload the page with `Ctrl+Shift+R` if you updated Cowriter.
3. Right sidebar: **Partner** tab, then **📓 Log & Model**.
4. Set *Active LLM Backend* to **OpenRouter**. A new box appears.
5. Either click **Log in with OpenRouter**, or paste your key into the password field and click **Save key**.
6. Choose a model from the dropdown (for example `anthropic/claude-sonnet-4` or `openai/gpt-4o`). `openrouter/auto` lets OpenRouter pick.

Headless alternatives, no UI needed:

```bash
export OPENROUTER_API_KEY=sk-or-v1-...        # takes priority over a saved key
./run.sh --fg --provider openrouter --model anthropic/claude-sonnet-4
```

The key is stored in `~/.cowriter/<project>-<hash>/state/openrouter_key.json` with owner-only permissions (0600) and is never sent back to the browser. **Log out** in the same box deletes it. If the OAuth login is rejected on a forwarded or non-standard port, use the paste-a-key route; it behaves the same.

### Continue with ChatGPT (your plan)

Uses OpenAI's documented OAuth Authorization Code + PKCE + OIDC flow ("Sign in with ChatGPT", plan usage for open-source local apps). You sign in only on OpenAI's site; Cowriter never sees your password or cookies. It calls the public `https://api.openai.com/v1/responses` route with `store:false` and streaming, and discovers models from `/v1/models`. It never uses undocumented ChatGPT web endpoints and never falls back to another paid provider when your plan limit is reached (the UI shows **Manage usage**).

1. `pip install cryptography` (needed to verify the ID-token signature; Cowriter says so if it is missing).
2. **Partner > Log & Model**, backend **Continue with ChatGPT**, click **Continue with ChatGPT**, sign in and allow plan usage.
3. Pick a model from the list. Headless: `./run.sh --provider chatgpt`.

Credentials are stored in `~/.config/cowriter/chatgpt/` (override with `COWRITER_CHATGPT_DIR`): directory 0700, files 0600, outside your LaTeX project and Git, never sent to the browser, logs or prompts. **Sign out** revokes the refresh token at OpenAI and clears the tokens locally.

**Remote host (Maxwell/VM).** The sign-in redirects to `http://127.0.0.1:<port>/auth/callback`, which reaches the machine running your browser. Either:

- forward the port: `ssh -L 1455:127.0.0.1:1455 maxwell` (the UI shows the actual port and an authorization link), then click the button; or
- sign in on your laptop: copy `cowriter/chatgpt_auth.py` and `cowriter/chatgpt_login.py` there, run `python chatgpt_login.py USER@maxwell`, and run the printed `scp` commands. The server keeps its own host id and owns token refresh from then on.

Limitations: eligibility is for open-source and local personal projects; hosted or paid deployments need OpenAI's approval, and Cowriter's eligibility is not confirmed. Usage of a transferred session cannot yet be attributed or revoked per host. Temperature and output-length controls are not supported on this route. Structured output relies on prompting. Figure analysis works only if the chosen model accepts images. Live behaviour has not been verified in CI; the tests are mocked. Manual check: sign in, list models, run one question, sign out, confirm the session is gone at chatgpt.com.

### GitHub Copilot bridge

1. In VS Code, install the extension from [`bridge/`](bridge/) (it is an unpublished add-on, so package or load it as a development extension).
2. Run **Cowriter: Authorize & Test GitHub Copilot Bridge** from the command palette and click **Allow**.
3. Start with `./run.sh --fg --copilot`, or select *GitHub Copilot* in the UI.

### Local vLLM, Ollama or LM Studio

```bash
cp .env.example .env        # then edit LLM_BASE_URL, LLM_MODEL, LLM_API_KEY
./run.sh --fg --vllm
```
To serve a model yourself with vLLM, see `serve_llm.sh` (needs a Python environment with `vllm` and a GPU).

Already-downloaded models are read from a models folder, so nothing is downloaded and several users can share one copy:

```bash
./serve_llm.sh --models-dir /path/to/models --list            # show available models
MODEL=Qwen/Qwen3-32B TP=2 GPU=0,1 ./serve_llm.sh --models-dir /path/to/models
```
The folder can also be set with `MODELS_DIR` / `VLLM_MODELS_DIR` (or in `.env`). Both layouts are auto-detected: a
Hugging Face cache (`models--Org--Name/`, optionally inside a `hub/` folder) or plain model folders each containing a
`config.json`. Offline mode is on by default (`VLLM_OFFLINE=0` to allow downloads). To share a folder with a group, make
it readable: `chmod -R g+rX /path/to/models`.

**Sharing one vLLM server across cluster nodes.** By default `serve_llm.sh` binds only to `127.0.0.1`. To let colleagues on other nodes of the same cluster connect without SSH access to the GPU node, start it with `--share`:

```bash
MODEL=Qwen/Qwen3-32B TP=2 GPU=0,1 ./serve_llm.sh --share
```

`--share` binds `0.0.0.0`, requires an API key, and generates (or reuses) a `0600` key file in `~/.cowriter/vllm_api_key` (never inside the repository). The key is passed to vLLM via `VLLM_API_KEY` rather than command-line arguments so it stays hidden from `ps`. Colleagues on another cluster node point Cowriter at `http://<gpu-node>:8001/v1` and enter the key in **Partner > Log & Model** (or in their git-ignored `.env` as `LLM_BASE_URL` and `LLM_API_KEY`). Never commit internal hostnames or API keys to Git.

---

## ⚙️ Configuration Reference

Copy `.env.example` to `.env` (git-ignored). Everything is optional.

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `COWRITER_PROJECT` | current directory | LaTeX project folder (contains `main.tex`) |
| `COWRITER_HOME` | `~/.cowriter` | Where review state, backups, logs and the OpenRouter key are stored |
| `COWRITER_HOST` / `COWRITER_PORT` | `127.0.0.1` / `8765` | Listen address and port |
| `COWRITER_CONTACT` | unset | Contact email sent to OpenAlex/Crossref (polite pool) |
| `TEXLIVE_BIN` | from `PATH` | Folder containing `pdflatex` and `bibtex` |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | `http://localhost:8001/v1`, `local`, `local-model` | Local OpenAI-compatible endpoint |
| `LLM_MAX_TOKENS`, `LLM_TEMPERATURE` | `1400`, `0.25` | Generation limits |
| `OPENROUTER_API_KEY` | unset | OpenRouter key; overrides one saved in the UI |

Command line options for `run.sh`: `--fg`, `--stop`, `--port N`, `--copilot`, `--vllm`, `--provider local_vllm|vscode_bridge|openrouter`, `--model ID`, `--base-url URL`.

---

## 🩺 Troubleshooting

| Symptom | Fix |
| :--- | :--- |
| Page does not open | Check the terminal for the URL and port. On a remote machine, forward the port (see Track C). |
| `Address already in use` | Another Cowriter is running. `./run.sh --stop`, or use `--port 8770`. |
| The OpenRouter box is missing | Select **OpenRouter** in *Active LLM Backend* first; the box is hidden for other backends. If the option itself is missing, you are running an old server: stop and restart it, then `Ctrl+Shift+R`. |
| Badge says *vLLM Offline* | No local model server at `LLM_BASE_URL`. Switch to OpenRouter or Copilot, or start your server. |
| *OpenRouter: log in* badge after saving a key | The key was rejected or has no credit. Check it on openrouter.ai. |
| Questions or grammar checks fail with a model error | The selected model ID is not available for your backend. Pick one from the dropdown. |
| PDF preview fails with `pdflatex not found` | Install TeX Live, or `module load maxwell texlive` on Maxwell, or set `TEXLIVE_BIN`. |
| Changes not picked up after `git pull` | Restart the server; Python code is loaded once at start. |

---



## 🛠️ Standalone LaTeX Parser & CLI Toolkit

Cowriter contains a high-performance, standalone LaTeX semantic parser (`cowriter.parser`) with zero external dependencies. You can run it directly in CI/CD pipelines, pre-commit hooks, or terminal workflows:

### 1. Project-Wide Cross-Reference & Citation Linter (`check`)
Audits all `\input` trees, verifying every `\ref`, `\eqref`, `\cite`, and `\label` across files:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli check /path/to/thesis
```

```
🔍 Analyzing LaTeX project: main.tex (root: /path/to/my_phd_thesis)

📊 Summary:
  • Source files parsed: 14
  • Semantic blocks:     210
  • Labels defined:      17
  • References used:     20
  • Citations used:      8
  • BibTeX entries:      102 (from 1 .bib files)

✅ No issues found! Project cross-references and citations are clean.
```

If dangling references or missing citations exist, the CLI reports exact line locations:
```
🚨 Issues Found (1 errors, 1 warnings):
  [ERROR] ch2_absorption/ch2.tex:42 [UNRESOLVED_REFERENCE] Reference '\ref{sec:missing}' is not defined.
  [WARNING] ch1_selfphish/ch1.tex:89 [UNRESOLVED_CITATION] Citation '\cite{smith2025}' missing from .bib.
```

---

### 2. Lossless Block Segmenter & JSON Export (`blocks`)
Examines or serializes document blocks with exact 1-based line bounds:

```bash
# Pretty-printed table of semantic blocks
PYTHONPATH=cowriter python3 -m cowriter.parser.cli blocks ch2_absorption/ch2.tex

# Structured JSON export for LLM pipelines or scripts
PYTHONPATH=cowriter python3 -m cowriter.parser.cli blocks ch2_absorption/ch2.tex --json
```

In the review UI, a section heading and its first prose paragraph form one card (the card keeps the paragraph's block id, so saved review state stays valid). Abstracts, theorem-like environments and proofs stay a single card with a `role` (`abstract`, `theorem`, `proof`, `frontmatter`). Saves only touch the card's exact lines, preserve CRLF/final-newline, and are rejected with a "changed on disk" prompt if the file was edited elsewhere.

---

### 3. BibTeX Validator & Macro Resolver (`bib-check`)
Validates nested braces, `@string` macros, and required fields:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli bib-check references.bib
```

```
📚 BibTeX File: references.bib
Total entries: 102

✅ All entries contain basic required fields (title, author, year).
```

---

### 4. 100% Bit-for-Bit Lossless Round-Trip Guarantee (`roundtrip`)
Proves mathematically that segmenting a file accounts for every character, comment, and newline:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli roundtrip main.tex
```

```
✅ Lossless verification PASSED for main.tex (41 lines, 11 blocks).
   Every single non-blank line is accounted for with exact 1-based bounds.
```

---

## 📚 Dual-Source Literature Engine

Cowriter features a dual-source literature recommendation engine powered by BM25 scoring. It actively monitors your draft prose and suggests relevant literature from two complementary sources:

```mermaid
graph LR
    P[Active Draft Prose] --> BM25((BM25 Ranker))
    BIB[Project references.bib<br/>102 verified entries] -->|Index Titles & Abstracts| BM25
    CSV[OpenAlex CSV Export<br/>Domain survey corpus] -->|Index Titles & Abstracts| BM25
    BM25 --> SUGG[Ranked Literature Cards]
    SUGG --> CITE["Copy \\citep{key}"]
    SUGG --> ADD["+ Add to references.bib"]
```

1. **Thesis Bibliography (`references.bib`)**:
   - Indexes titles, authors, and abstract metadata already in your project.
   - Highlights papers with a green `in references.bib` badge and provides a **1-click Copy `\citep{key}`** button.
2. **OpenAlex CSV Corpus**:
   - Indexes external literature exports (e.g. `jobs/ch2_openalex_papers.csv`).
   - Displays match scores, highlighted shared terms, and provides a **`+ Add to references.bib`** button that queries OpenAlex via API and writes formatted BibTeX entries automatically.

---

## 🔄 Overleaf Git Synchronization

Cowriter works locally on your filesystem. You can connect it seamlessly to Overleaf via Overleaf's Git bridge:

```bash
# 1. Open interactive Overleaf clone utility
scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>

# 2. Paste your Overleaf Git Token when prompted
# (Found in Overleaf: Account Settings -> Git Integration)
```

### Git Credential Helper (One-Time Setup)
To cache your Overleaf token securely so you never have to re-enter it:
```bash
git config --global credential.helper store
```

### Recommended Writing Workflow
```bash
# 1. Pull latest co-author updates from Overleaf
git -C ~/cowriter-projects/<project-id> pull --rebase

# 2. Launch Cowriter Studio
COWRITER_PROJECT=~/cowriter-projects/<project-id> ./run.sh --fg

# 3. Work through paragraph stepping stones and save verified blocks
# 4. Push updates back to Overleaf
git -C ~/cowriter-projects/<project-id> commit -am "Refine Chapter 2 phase retrieval formulation"
git -C ~/cowriter-projects/<project-id> push origin main
```

---

## 🔒 Privacy, Security & Data Safety

* **Localhost Binding:** Binds strictly to `127.0.0.1` by default. No external ports are opened.
* **Zero Repo Pollution:** All review states, LLM chat histories, question logs, and rolling backups are saved in `~/.cowriter/<project>-<hash>/`, never inside your Git repository.
* **Atomic Mutations with Pre-Save Conflict Guards:**
  - Before writing to disk, Cowriter compares the expected source hash against the live file.
  - An automatic timestamped backup is generated in `state/backups/` prior to every modification.
  - **Restoring a backup:** backups are named `YYYYMMDD_HHMMSS__<path with / written as __>` inside `~/.cowriter/<project>-<hash>/state/backups/` (the newest 50 per file are kept). Copy the one you want over the file in your project.
* **LLM Data Privacy:** Text is sent *only* to the LLM backend configured in your local `.env`. If using local vLLM or Ollama, zero data leaves your workstation or cluster.
* **OpenRouter and Copilot send text off-machine:** Only choose these for text you are comfortable sharing with those providers. The OpenRouter key is stored with 0600 permissions and never returned to the browser (details in [Choose an AI Backend](#-choose-an-ai-backend)).

---

## 🧪 Test Suite & Quality Assurance

Cowriter includes a comprehensive automated test suite covering AST parsing, macro expansion, BibTeX parsing, TeX Live compiler detection, and action layers:

```bash
# Execute full test suite with pytest (any environment with pytest installed)
module load maxwell mamba && mamba activate refiner   # Maxwell only; otherwise activate your own env
python3 -m pytest
```

```
================================ test session starts =================================
platform linux -- Python 3.12.16, pytest-9.2.0
.............................................................. [ 82%]
.............                                                    [100%]
96 passed in 0.44s
```

---

## 📜 License & Academic Attribution

Cowriter is distributed under the **Apache License 2.0** with an accompanying `NOTICE` file. See [CONTRIBUTING.md](CONTRIBUTING.md) to contribute and [CHANGELOG.md](CHANGELOG.md) for releases. If you use Cowriter to assist in preparing a doctoral dissertation, academic paper, or scientific monograph, please cite the project:

```bibtex
@software{cowriter2026,
  author    = {Dawit Hailu},
  title     = {Cowriter: Socratic Co-Writing and Lossless Semantic Studio for LaTeX},
  year      = {2026},
  publisher = {GitHub},
  url       = {https://github.com/daveabiy/cowriter}
}
```

<div align="center">
  <sub>Built with ❤️ for PhD candidates, researchers, and LaTeX authors worldwide.</sub>
</div>

