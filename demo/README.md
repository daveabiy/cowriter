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

## Additional projects

Launch each example separately from the repository root with its directory
as the project.

| Project directory | Material to review |
| --- | --- |
| [examples/research](examples/research/main.tex) | A regularized inverse problem with explicit assumptions, synthetic results, and a claim to challenge |
| [examples/advanced](examples/advanced/main.tex) | Nested inputs, a theorem and proof, custom notation, subfigures, a Unicode word, and verbatim text |

Use the same direct compilation sequence from within either directory.
The advanced example uses the TeX Live subcaption package.

## Save and recover a practice edit

Open **Tools**, select a card in the outline, and try **Zoomed** for an
individual block. Use **Live Render** and **Citations** to inspect the worked
example. The citation key should resolve to the entry for Savitzky and Golay.
Select the discussion card, revise its accuracy claim, and choose **Save
Draft**. Reopen the card to confirm the revision. Cowriter keeps backups in
the project’s state directory. See the [backup guide](../docs/README.md#privacy-security--backups)
before restoring a version. Open **Run PDF** and choose **Full Chapter**
from the root file to preview the assembled starter.
