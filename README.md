<div align="center">

# Cowriter Studio

### Think critically. Write independently.

**An open-source workspace for scientific writing, critical review, and manuscript preparation.**

[Download the Windows preview](https://github.com/daveabiy/cowriter/releases) · [Getting started](#quickstart) · [Explore the demo](demo/README.md) · [Documentation](docs/README.md)

</div>

Turn a Jupyter notebook into an editable LaTeX manuscript, or open a paper or thesis you’re already writing. Follow a result from the figure that shows it to the equation that explains it and the claim you make in your discussion.

Cowriter’s optional AI reviewer asks questions grounded in your manuscript. Where does an assumption enter the derivation? Does the evidence support the conclusion? You decide what to investigate and how to revise the argument in your own words.

**Work directly with your files. Choose your AI model. Keep control of your research.**

<img src="docs/images/current-workspace.png" alt="Cowriter manuscript workspace with the outline, passage tools and review controls" width="100%"/>

## Why Cowriter?

### Better scientific writing begins with better questions.

Consider a sentence from a draft paper.

> The proposed reconstruction method significantly improves image quality under low-photon conditions.

What would a reader need to know to evaluate that claim? Here are five questions you might explore with Cowriter’s AI reviewer.

| Perspective | Illustrative review question |
| --- | --- |
| Scientific advisor | What physical mechanism could explain the improvement? |
| Critical reviewer | Does “significantly” mean a statistically significant difference? If so, which analysis supports it? |
| Curious reader | How many detected photons per pixel count as low-photon conditions in this experiment? |
| Technical reviewer | Did every method use the same input data and photon budget? |
| Scientific editor | Which image-quality metric improved, by how much, and relative to which baseline? |

You might return to the notebook to check the uncertainty, compare the methods section with the figure caption, or narrow the claim to the conditions you tested. **The researcher remains the author.**

## From computation to publication.

| Research task | What you can do in Cowriter |
| --- | --- |
| Computational publishing | [Convert a notebook](docs/notebook-to-latex.md) into a LaTeX project using saved outputs. Bring figures, tables and code into the manuscript without rerunning the analysis. |
| Scientific writing | Edit a passage alongside its LaTeX source, preview equations in the browser and compile a PDF when TeX and the sandbox are available. |
| Scientific navigation | Jump between chapters, equations, figures and tables. Pin a related passage beside the one you’re revising. |
| Literature management | Check citation keys against your bibliography, inspect the cited entries and discover related papers. |
| Critical review | Compare claims across chapters, tailor review questions to your field and revisit saved answers as the draft evolves. |
| Research organization | Link a revision task to a passage, start a focus session, export a calendar event and track what still needs review. |

Cowriter is local-first and works directly with your existing LaTeX files. You can keep using VS Code, Overleaf Git Sync or another editor. Core editing works without an AI account. For question-driven review, [choose a local or remote model](#-pick-your-ai-backend).

[What to click](#-what-to-click-for-each-task) · [Visual tour](#-visual-tour) · [Detailed guide](docs/README.md)

## Quickstart

[Windows installation guide](https://github.com/daveabiy/cowriter/releases/tag/v0.4.1.dev0) · [Privacy](https://github.com/daveabiy/cowriter/releases/download/v0.4.1.dev0/PRIVACY.md) · [Code signing](https://github.com/daveabiy/cowriter/releases/download/v0.4.1.dev0/CODE_SIGNING.md)

The first Windows preview is **unsigned**. Check [GitHub Releases](https://github.com/daveabiy/cowriter/releases) for available downloads and SHA-256 checksums.

### Source installation

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![TeX Live](https://img.shields.io/badge/LaTeX-TeX%20Live-008080?style=for-the-badge&logo=latex&logoColor=white)](https://www.tug.org/texlive/)
[![CI](https://github.com/daveabiy/cowriter/actions/workflows/ci.yml/badge.svg)](https://github.com/daveabiy/cowriter/actions/workflows/ci.yml)
[![Zero Dependencies](https://img.shields.io/badge/core-python%20stdlib%20only-blueviolet?style=for-the-badge)](docs/README.md#system-architecture)
[![License: AGPL-3.0 / Apache-2.0](https://img.shields.io/badge/license-AGPL--3.0%20%7C%20Apache--2.0-blue?style=for-the-badge)](LICENSE)

Cowriter requires Python 3.12 or newer. A virtual environment uses the interpreter
that creates it; it does not upgrade Python. The example uses `python3.12`.
If `python3 --version` already reports 3.12 or newer, you can use `python3` instead.

```bash
git clone https://github.com/daveabiy/cowriter.git &&
cd cowriter &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m cowriter.doctor --project demo &&
COWRITER_PROJECT="$PWD/demo" ./run.sh --fg
```

Open the URL printed by the launcher (normally http://127.0.0.1:8765). The demo
opens on its rendered title and abstract. Choose **Edit title** to change
"Worked Example" to "My First Draft", then **Done** to save or **Undo** to restore.
Follow the [demo walkthrough](demo/README.md) to inspect an equation, check a citation,
review the synthetic example, and save a practice edit. Core editing works without
an AI account. For PDF preview, install the [optional TeX and sandbox tools](docs/README.md#installation-options).

Stop the foreground server with Ctrl+C. To open a personal project, set
`COWRITER_PROJECT=/path/to/your/paper` when launching Cowriter.

To convert EPS images separately, run `python cowriter/eps_to_pdf.py path/to/image.eps`. The PDF is created alongside the EPS; existing PDFs are not overwritten. Ghostscript and bubblewrap are required.

To turn a notebook's saved outputs into an editable, portable LaTeX project, run `python notebook_to_latex.py qr.ipynb --output qr_latex`. Cowriter also offers **Convert notebook to LaTeX** from the project dialog when the active folder contains notebooks. See the [notebook export guide](docs/notebook-to-latex.md) for table/code options and edit-preservation behavior.

In **Tools → LaTeX Diagnostics**, review repairs before applying them and restore approved repairs to their previous or original versions. Python package installs require confirmation and run only in Cowriter's active virtualenv or Conda environment.

> Need Conda/Mamba, HPC / DESY Maxwell setup, or remote SSH port forwarding? See **[Installation Options](docs/README.md#installation-options)** in the Detailed Guide.

---

## 🧭 What to Click for Each Task

Cowriter starts with the manuscript in the center and auxiliary tools closed.
**View → Layout → Hide side panels** releases their space while retaining
your draft and reading place. **Restore side panels** brings the arrangement back.

| What you want to do | Where to click |
| :--- | :--- |
| **Hide/restore side panels without losing your place** | **View → Layout** (Alt+Z) |
| **Change colors** | **View → Appearance**; six palettes, independent of layout |
| **Open contextual tools** | Top bar: **Tools** |
| **Jump to another chapter or paragraph** | Left **Outline** or stepping stones; **T** for tables, **F** for figures, with separate review marks |
| **Change reading size** | **View → Reading size**: **Section** · **Passage** · **Single block** |
| **Read two blocks side by side** | **View → Layout → Two-pane**; **Choose block** pins a reference |
| **Connect an AI model** | **Model** |
| **Get questions & save your answers** | Top bar: **AI Review** |
| **Compare related manuscript passages** | Top bar: **Context** |
| **Edit exact passage LaTeX beside the manuscript** | **LaTeX**, sharing the **Edit** draft |
| **Preview equations live as you type** | Central manuscript; **Show LaTeX** beneath display equations |
| **Jump between source and previews** | **LaTeX → Show in Live Render** or **Show passage in PDF** |
| **Compile & view the real PDF** | **PDF** → choose scope → **Compile PDF** |
| **Start a writing timer** | **focus**, beside **Project review** |
| **Check `\cite{...}` or find real papers** | Top bar: **Citations** |
| **Save edits safely & track progress** | Bottom action strip: **Save** · **Needs work** · **Mark reviewed** |

---

## 🖼️ Visual Tour

### 1. Manuscript and workspace layout
Read and edit in the central manuscript; use **Tools** for contextual panels.
**Hide/Restore side panels** preserves your reading place and editor selection.
Tufte-inspired serif prose, integrated evidence and a compact bottom action strip
keep the manuscript central. Tables support basic `tabular` columns, math and
captions; unsupported structures retain their exact source and a PDF-view hint.
Every card retains its review status (`unreviewed` → `needs_work` → `verified`).
Use **View** for **Section**, **Passage**, and **Single block** grouping.
Select **Edit** to work on the selected passage while keeping its navigation
and review controls in reach.

<img src="docs/images/current-passage.png" alt="The selected manuscript passage in Edit mode" width="100%"/>

---

### 2. A thinking partner for scientific writing

Select **AI Review** to explore questions about the current passage.

Challenge your draft from different viewpoints—**🎓 Advisor**, **😈 Harsh Critic**, **🤝 Friendly Peer**, **🧑‍🔬 Curious Student**, and **✒️ Scientific Editor**—or chat in the live discussion box. Each question links to an exact sentence, can be pinned or dismissed, and all questions, answers, and discussions are saved cleanly to JSON outside your LaTeX folder.

<img src="docs/images/current-ai-review.png" alt="AI Review with Personalized instructions and a saved passage question" width="100%"/>

Select **Project review** to see saved questions across files without calling a model.

---

### 3. Check & Find Citations (**Citations** Tab)
Verify every `\cite{...}` against your `.bib` file and browse relevant paper suggestions from your bibliography and local OpenAlex exports—with 1-click **Copy `\citep{key}`**.

<img src="docs/images/current-citations.png" alt="Citations panel showing the bibliography entry for the active passage" width="100%"/>

*Live BibTeX checks and 1-click citation copy grounded in your actual references.*

---

## 🤖 Pick Your AI Backend

Open **Model** to switch providers any time—no restart required:

<img src="docs/images/current-models.png" alt="Model with the model connection settings" width="100%"/>

| Backend | Best for | Privacy / Cost |
| :--- | :--- | :--- |
| **Ollama (default)** | Local `qwen2.5:1.5b` | Runs on your machine with no paid API calls |
| **OpenRouter** | Easiest laptop setup (ChatGPT, Claude, Gemini with one key) | Pay-per-use; sent to OpenRouter |
| **Continue with ChatGPT** | Experimental account sign-in | Eligibility unverified; prompts go to OpenAI when enabled |
| **GitHub Copilot Bridge** | Already using Copilot inside VS Code | Depends on your GitHub Copilot account and model limits |
| **Local vLLM / Ollama / LM Studio** | Private drafts, local GPUs, or shared HPC cluster nodes | Prompts go to the configured endpoint, which may be on another host |

👉 See **[Step-by-Step AI Backend Setup](docs/README.md#choose--set-up-an-ai-backend)** (including shared cluster vLLM `--share` mode and remote ChatGPT sign-in).

---

## 📚 Want More Details?

Everything else lives in the **[Detailed Guide (`docs/README.md`)](docs/README.md)**:

- **[Installation Options](docs/README.md#installation-options)** — Conda/Mamba, pure stdlib `venv`, DESY Maxwell / HPC, SSH port forwarding
- **[AI Backend Setup](docs/README.md#choose--set-up-an-ai-backend)** — OpenRouter, Continue with ChatGPT, Copilot Bridge, local & shared vLLM
- **[Configuration Reference](docs/README.md#configuration-reference)** — `.env` variables and `run.sh` flags
- **[Troubleshooting](docs/README.md#troubleshooting)** — quick fixes for common port, model, and TeX Live issues
- **[Standalone LaTeX CLI](docs/README.md#standalone-latex-parser--cli)** — `check`, `blocks`, `bib-check`, and `roundtrip` commands
- **[Overleaf Git Sync](docs/README.md#overleaf-git-sync)** — pull, refine in Cowriter, and push back to Overleaf
- **[Privacy, Security & Backups](docs/README.md#privacy-security--backups)** — how state is stored and how to restore backups
- **[System Architecture & Tests](docs/README.md#system-architecture)** — diagrams and running `pytest`

---

## 📜 License & Citation

Cowriter uses a hybrid open-source license designed to maximize academic reuse while keeping the integrated studio open:

- **Cowriter Studio** (`cowriter/` outside the standalone parser, plus the bridge, scripts, launchers, and original demo): **GNU Affero General Public License v3.0 or later (`AGPL-3.0-or-later`)** — free for academic and commercial use; distribution and modified network services have source-sharing obligations under the license ([LICENSE](LICENSE), [LICENSES/AGPL-3.0-or-later.txt](LICENSES/AGPL-3.0-or-later.txt)).
- **Standalone LaTeX Parser** (`cowriter/parser/`): **Apache License 2.0 (`Apache-2.0`)** — permissive reuse in academic pipelines and external tools ([cowriter/parser/LICENSE](cowriter/parser/LICENSE), [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt), [NOTICE](NOTICE)).
- Prior releases (`v0.1.0` and earlier) remain available under `Apache-2.0`.

Editing a manuscript with Cowriter leaves its existing license and ownership with its rights holders.

Contributions are welcome under [CONTRIBUTING.md](CONTRIBUTING.md) and [CONTRIBUTOR_CLA.md](CONTRIBUTOR_CLA.md). See [CHANGELOG.md](CHANGELOG.md) for release history.

```bibtex
@software{cowriter2026,
  author    = {{daveabiy}},
  title     = {Cowriter: a question-driven LaTeX co-writing studio},
  year      = {2026},
  version   = {0.3.0},
  publisher = {GitHub},
  url       = {https://github.com/daveabiy/cowriter}
}
```

<div align="center">
  <sub>Built with ❤️ for PhD students, researchers, and LaTeX writers everywhere.</sub>
</div>

