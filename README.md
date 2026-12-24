<div align="center">

# Cowriter Studio

### Think critically. Write independently.

**An open-source workspace for scientific writing, critical review, and manuscript preparation.**

[Download the Windows preview](https://github.com/daveabiy/cowriter/releases) · [Getting started](#quickstart) · [Explore the demo](demo/README.md) · [Documentation](docs/README.md)

</div>

Turn a Jupyter notebook into an editable LaTeX manuscript, or open a paper or thesis you’re already writing. Follow a result from the figure that shows it to the equation that explains it and the claim you make in your discussion.

Cowriter’s optional AI reviewer asks questions grounded in your manuscript. Where does an assumption enter the derivation? Does the evidence support the conclusion? You decide what to investigate and how to revise the argument in your own words.

**Work directly with your files. Choose your AI model. Keep control of your research.**

<img src="demo/figures/palette-scholar-midnight.jpg" alt="Cowriter Research workspace with the manuscript, explorer and passage guide" width="100%"/>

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

[Find your way around](#find-your-way-around) · [Explore the demo](#explore-the-demo) · [Detailed guide](docs/README.md)

## Quickstart

[Desktop installation and verification](docs/desktop.md) · [Windows release guide](https://github.com/daveabiy/cowriter/releases/tag/v0.4.1.dev0) · [Privacy](PRIVACY.md) · [Code signing](CODE_SIGNING.md)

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

## Find your way around

The **Research workspace** brings the explorer, manuscript and passage guide together. Select a layout and palette in the bottom bar. The **Classic** layout keeps the expanded passage controls visible. The interface adapts to narrow windows.

| Task | Where to start |
| --- | --- |
| Find a file or passage | Expand folders in **Thesis explorer**, then select a file and passage. |
| Navigate or search | Use **‹ / ›** for passages, **« / »** for sections, the passage number, **Search**, or **Commands**. Ctrl+< and Ctrl+> move between passages. Escape closes Search. |
| Choose a reading size | Select **Paragraph** in the bottom bar or choose Section, Passage or Paragraph under **View**. |
| Edit the manuscript | Open **•••** for passage controls and select **Edit**, or open **LaTeX** for the source beside the manuscript. Passage tabs retain unsaved drafts while you move around. Save your changes. |
| Understand and review | Use **Explain**, **Review** or **Discuss** beside the current passage. Preview the material and model before generating. |
| Trace evidence | Open **Knowledge graph**, build the saved-file index and select **Trace claim**. Check candidate connections in their original passages. |
| Inspect figures and references | Open **Figures** for zoom and panel selection, or **References** to inspect citations. |
| See ongoing work | Use **Problems**, **Output**, **Tasks**, **Transcript**, **Changes**, **Activity** or **History** in the bottom panel. |
| Compile a document | Open **PDF**, choose a scope and select **Compile PDF**. File and full-document builds use saved source. |
| Try voice or an agent | Open **Discuss** or **Agent** and review the connection, provider and access scope. Voice requires the optional audio dependencies. |

[Workspace controls and voice](docs/workspace-v2.md) · [Agent permissions](docs/agent-environment.md) · [Demo walkthrough](demo/README.md)

## Explore the demo

The bundled guide combines a software tour with a synthetic moving-average exercise. Its 51 captured views show layouts, palettes, research tools and bottom panels. The images document the interface at the time of capture. Your layout and theme may differ.

![Research workspace in Scholar Midnight](demo/figures/palette-scholar-midnight.jpg)

Choose a passage and inspect its source, equations and references. In the example, smoothing reduces a peak from 7 to 4. The example asks whether that observation alone supports a claim of improved accuracy.

![Knowledge graph built from the demo manuscript](demo/figures/live-graph-built.jpg)

The local knowledge graph follows saved manuscript relationships. Trace claim surfaces passages to investigate, and the researcher assesses whether the evidence supports the claim.

![Explain request preview with the selected source and settings](demo/figures/live-explain-preview.jpg)

Explain provides a request preview before generation. Review supports questions and saved answers. Discuss and Agent provide passage-centered assistance with explicit access controls. See the [complete screenshot catalogue](demo/README.md#screenshot-catalogue) and [verification report](demo/VERIFICATION.md) for what was exercised and the remaining limits.

The [advanced LaTeX example](demo/examples/advanced/main.tex) explores a theorem, custom macros and figures. The [research example](demo/examples/research/main.tex) explores regularization and a numerical counterexample. Both are separate projects with their own compilation roots.

---

## 🤖 Pick Your AI Backend

Open **Tools → Models** to configure a provider:

<img src="demo/figures/live-models.jpg" alt="Model with the model connection settings" width="100%"/>

| Backend | Best for | Privacy / Cost |
| :--- | :--- | :--- |
| **Ollama (default)** | Local `qwen3:1.7b` | Runs on your machine with no paid API calls |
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

