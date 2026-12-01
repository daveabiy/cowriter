<div align="center">

# 🖋️ Cowriter Studio
### *Socratic Co-Writing & Semantic Analysis Studio for LaTeX Theses and Research Papers*

[![Python Version](https://img.shields.io/badge/python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![LaTeX Engine](https://img.shields.io/badge/LaTeX-TeX%20Live%202022+-008080?style=for-the-badge&logo=latex&logoColor=white)](https://www.tug.org/texlive/)
[![Test Suite](https://img.shields.io/badge/test%20suite-69%2F69%20passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
[![Architecture](https://img.shields.io/badge/core-zero--dependency%20stdlib-blueviolet?style=for-the-badge)](#-system-architecture)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20DESY%20Maxwell-orange?style=for-the-badge)](#track-c-desy-maxwell--hpc-cluster-setup)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue?style=for-the-badge)](LICENSE)

<br/>

> **"Write in your own authentic voice. Let AI ask the probing questions a rigorous thesis committee would ask."**

Cowriter is a question-driven co-authoring studio and semantic LaTeX parser. It decomposes dense thesis chapters and manuscripts into **lossless, paragraph-sized stepping stones**, challenging your writing with Socratic critique, cross-referencing literature via OpenAlex and BibTeX, and verifying mathematical rigor—**without hallucinating or overwriting your prose**.

---

[Key Highlights](#-key-highlights) •
[Quickstart](#-reproducible-quickstart) •
[UI Walkthrough](#-visual-workspace-walkthrough) •
[CLI Linter](#-standalone-latex-parser--cli-toolkit) •
[Paper Recommender](#-dual-source-literature-engine) •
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
| ❌ Requires bloated NodeJS/Rust/Electron build environments | ✅ **Zero-Dependency Standard Library**: Pure Python 3.9+ runs on laptops and HPC clusters |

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

Cowriter requires **Python >= 3.9** and **pdflatex / bibtex**. Choose the workflow that matches your environment:

### Track A: Conda / Mamba Environment (Recommended)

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
*Now navigate to **`http://127.0.0.1:8765`** in your browser.*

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
mamba activate smrl

# Run Cowriter specifying the cluster thesis directory
COWRITER_PROJECT=/data/hereon/wp/user/$USER/git_folders/paper_selfphish/thesis/my_phd_thesis ./run.sh --fg
```

---

## 🖥️ Visual Workspace Walkthrough

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│  🖋️ Cowriter Studio   [Chapter 2: Absorption-Aware Phase Retrieval]          Progress: 14/22 Verified  │
├───────────────┬───────────────────────────────────────────────────────────────────────┬────────────────┤
│ 📑 OUTLINE    │  🎯 FOCUS STEPPING STONES (Chunk ~2 mins)                            │ 🔍 INSPECTOR   │
│               │  [✓ Sec 2.1] ─── [● Sec 2.2 Active] ─── [○ Sec 2.3] ─── [○ Sec 2.4]  │                │
│ • Abstract    ├───────────────────────────────────────────────────────────────────────┤ [✨ Live Render]│
│ • Ch 1 Intro  │ ┌─ 💬 PREVIOUS CONTEXT ─────────────────────────────────────────────┐ │ [🧠 AI Partner] │
│ • Ch 2 Theory │ │ "Phase retrieval from single-distance holograms remains ill-posed"│ │ [📚 Citations] │
│   ├─ 2.1 Paga │ └───────────────────────────────────────────────────────────────────┘ │ [▶ Run PDF]    │
│   ├─ 2.2 TIE  │ ┌─ ✏️ ACTIVE STEP (Lines 45-58) ───────────────────────────────────┐ │ [📝 Notes]     │
│   └─ 2.3 Alg  │ │ \begin{equation}                                                  │ ├────────────────┤
│ • Ch 3 Experi │ │   \nabla_\perp \cdot [I_0 \nabla_\perp \phi] = -\frac{2\pi}{\lambda} │ 🧠 Socratic:  │
│ • References  │ │ \end{equation}                                                    │ "How does your   │
│               │ └───────────────────────────────────────────────────────────────────┘ │ boundary cond. │
│ ⚙️ Diagnostics│   [← Previous]     [ Save Draft ]   [ Come Back Later ]   [✓ Complete]│ handle noise?" │
└───────────────┴───────────────────────────────────────────────────────────────────────┴────────────────┘
```

### 1. Duolingo-Style "Stepping Stone" Path
* **Momentum without overwhelm:** Rather than confronting an intimidating 80-page document, documents are broken into 2-minute actionable blocks.
* **Non-destructive status tracking:** Every paragraph transitions through explicit review states (`unreviewed` $\rightarrow$ `needs_work` $\rightarrow$ `verified`).
* **Visual Continuity:** Themes include *Crisp White*, *Midnight Indigo*, *Pure Black*, and *Warm Parchment*.

```
   [ Screenshot: Central Stepping Stones Path & Active Paragraph Card ]
   Path: docs/images/stepping_stones_view.png
   Caption: The Duolingo-style milestone path breaking dense LaTeX into achievable steps.
```

### 2. Multi-Persona Socratic Reviewers
Cowriter provides real-time scholarly challenge through distinct persona viewpoints:
* **🎓 The Thesis Advisor:** Identifies logical gaps, weak problem statements, and missing caveats.
* **⚔️ The Harsh Reviewer:** Probes experimental limitations, assumptions, and counterexamples.
* **🤝 The Friendly Peer:** Identifies dense phrasing that impedes readability.
* **🧑‍🔬 The Curious Student:** Flags undefined symbols, jargon, or unstated intuition.
* **📰 The Journal Editor:** Scans for consistency in terminology, citation formatting, and style.

```
   [ Screenshot: Multi-Persona Socratic Reviewer Drawer ]
   Path: docs/images/socratic_partner_drawer.png
   Caption: Socratic AI generating targeted questions tied to exact equations and lines.
```

### 3. Dual KaTeX Math & Live PDF Synchronization
* Real-time KaTeX rendering previews equations instantly as you type.
* Synchronized `pdflatex` compilation produces a 1-to-1 PDF preview with line-specific compilation error diagnostics and automated repair suggestions.

```
   [ Screenshot: Real-time KaTeX & PDF Live Synchronizer ]
   Path: docs/images/katex_pdf_split.png
   Caption: Side-by-side KaTeX mathematical verification and synchronized PDF render.
```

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
* **LLM Data Privacy:** Text is sent *only* to the LLM backend configured in your local `.env`. If using local vLLM or Ollama, zero data leaves your workstation or cluster.
* **OpenRouter (optional third backend):** In the Partner tab choose *OpenRouter* and click *Log in with OpenRouter* (OAuth PKCE), or paste an API key. This gives access to ChatGPT, Claude, Gemini and others, and text then leaves your machine for OpenRouter. The key is stored in `state/openrouter_key.json` (mode 0600) and is never returned to the browser; `OPENROUTER_API_KEY` overrides it. If OpenRouter rejects the localhost callback URL, paste a key instead. CLI: `--provider openrouter --model anthropic/claude-sonnet-4`.

---

## 🧪 Test Suite & Quality Assurance

Cowriter includes a comprehensive automated test suite covering AST parsing, macro expansion, BibTeX parsing, TeX Live compiler detection, and action layers:

```bash
# Execute full test suite with pytest
module load maxwell mamba && mamba activate smrl
PYTHONPATH=cowriter python3 -m pytest tests/
```

```
================================ test session starts =================================
platform linux -- Python 3.12.9, pytest-8.3.5
collected 69 items

tests/test_action_layer.py .............                                       [ 18%]
tests/test_efficiency.py .......                                               [ 28%]
tests/test_interview.py ..........................                             [ 66%]
tests/test_latex_env.py ...                                                    [ 71%]
tests/test_paper_suggest.py ........                                           [ 82%]
tests/test_parser.py .........                                                 [ 95%]
tests/test_project_api.py ...                                                  [100%]

================================= 69 passed in 0.35s =================================
```

---

## 📜 License & Academic Attribution

Cowriter is distributed under the **Apache License 2.0** with an accompanying `NOTICE` file. If you use Cowriter to assist in preparing a doctoral dissertation, academic paper, or scientific monograph, please cite the project:

```bibtex
@software{cowriter2026,
  author    = {Dawit Hailu},{LLM}
  title     = {Cowriter: Socratic Co-Writing and Lossless Semantic Studio for LaTeX},
  year      = {2026},
  publisher = {GitHub},
  url       = {https://github.com/daveabiy/cowriter}
}
```

<div align="center">
  <sub>Built with ❤️ for PhD candidates, researchers, and LaTeX authors worldwide.</sub>
</div>

