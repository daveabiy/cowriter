# Cowriter starter manuscript

This guide introduces Cowriter Studio and uses a moving-average exercise with
synthetic data for practice. The example uses original text and a figure drawn in LaTeX. The demo
sources are provided under AGPL-3.0-or-later.

From the repository root, activate the project's Python environment and launch
Cowriter with the demo as its project.

```bash
source .venv/bin/activate
COWRITER_PROJECT="$PWD/demo" ./run.sh --fg
```

Open the URL printed by the launcher. Start with `main.tex` and use the outline
to find setup, navigation, the exercise, and the bibliography.
Try following the equation and table references, inspecting the exercise
citation, and revising the accuracy claim in the discussion. What would you
measure to decide whether smoothing improved accuracy? These steps need no AI
account. Use a copy of the demo if you want to save practice edits separately.

| File | Role |
| --- | --- |
| `main.tex` | Document entry point, title, abstract, and inputs |
| `ch1_Intro/main.tex` | Purpose, installation, and launch |
| `ch2_Body/main.tex` | Navigation, equation, citation, table, and figure |
| `ch3_Conclusion/main.tex` | Review, editing, and PDF preview |
| `ch4_References/main.tex` | Bibliography configuration |
| `ch4_References/references.bib` | BibTeX entries |

To build the whole manuscript, select the root `main.tex` for Cowriter's PDF
preview with its [compilation prerequisites](../docs/README.md). To compile this
trusted bundled source directly with pdfLaTeX and BibTeX, run the following
from the repository root.

```bash
cd demo
pdflatex -no-shell-escape -halt-on-error main.tex
bibtex main
pdflatex -no-shell-escape -halt-on-error main.tex
pdflatex -no-shell-escape -halt-on-error main.tex
```

The resulting `main.pdf` contains the complete manuscript with resolved
references.
