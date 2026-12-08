# Cowriter demo walkthrough

Start with the included manuscript about moving averages. You'll inspect an
equation and a real citation, revise a claim about synthetic measurements,
and preview the revised manuscript. You can complete the walkthrough without
an AI account. The original demo sources are licensed under AGPL-3.0-or-later.

## 1. Launch a practice copy

From the repository root, activate the Python environment, copy the demo
to a temporary directory, and start Cowriter. The copy lets you edit and
restore files during the tutorial.

```bash
source .venv/bin/activate
practice_dir=$(mktemp -d)
cp -R demo/. "$practice_dir"
python -m cowriter.doctor --project "$practice_dir"
COWRITER_PROJECT="$practice_dir" ./run.sh --fg
```

If you haven't created `.venv` yet, start with the
[repository quickstart](../README.md#quickstart). Open the URL printed by
the launcher. Stop the foreground server with Ctrl+C when finished.

## 2. Open the manuscript and inspect the evidence

1. Open **Main Document** and select the root `main.tex`. This is the file
   that assembles the title, abstract, chapters, and references.
2. Use **Tools** to open Full Studio. Select `ch2_Body/main.tex` from the
   outline and find **Practice with a synthetic example**. Switch between
   **Eagle** for wider groupings and **Zoomed** to focus on one block.
3. Open **Live Render** and inspect the equation. At sample 3 the average
   is $(2 + 7 + 3) / 3 = 4$. Compare that with the raw peak of 7 in the
   results table.
4. Choose the paragraph containing `\cite{savitzky1964}` and open
   **Citations**. The key should resolve to Savitzky and Golay's paper on
   polynomial smoothing. This exercise uses a simpler moving average.
   Citation details come from `ch4_References/references.bib`.

The screenshots in this guide come from the main README and show an example
project. Use the filenames above when working with the moving-average demo.

![Cowriter Full Studio with the document outline, LaTeX editor, and live math preview](../docs/images/hero_workspace.png)

*Full Studio brings the outline, editor, and inspector together. The
Interview panel can save your questions, answers, and discussion.*

![Cowriter Calm Mode showing one focused card and live math preview](../docs/images/stepping_stones_view.png)

*Calm Mode focuses on one card at a time. Use the stepping stones to move
between cards and the live preview to inspect mathematical notation.*

![Cowriter Citations panel showing bibliography details and citation suggestions](../docs/images/citations_panel.png)

*Citations checks keys against your BibTeX file. The panel also shows
paper suggestions and lets you copy a citation command.*

## 3. Revise the discussion and restore a backup

1. Open `ch3_Conclusion/main.tex` and select the paragraph that claims
   smoothing made the measurements more accurate. Ask what reference would
   establish accuracy and what repeated measurements would tell you.
2. Replace the claim with a statement supported by the example, such as
   “Smoothing reduced the observed peak from 7 to 4. We would need a known
   reference signal to assess accuracy.” Click **Save Draft** and reopen the
   card to confirm the revision.
3. Open **Backups** in Full Studio. Find the snapshot for the edited file
   and check its timestamp before restoring it. Reopen the card and confirm
   that the original claim is back.
   [Backup and restore guide](../docs/README.md#privacy-security--backups)

To try the optional AI workflow, select the same paragraph and open
**AI Partner → Interview**. Compare the questions with the evidence in
the manuscript. Use a configured local model if you want to keep inference
on your machine. [Ollama setup](../docs/README.md#set-up-ollama-on-linux-or-wsl2)

![Cowriter Log & Model panel showing the AI backend selector](../docs/images/model_setup.png)

*In Log & Model, choose a backend and check that Cowriter can reach it
before requesting questions.*

![Cowriter Interview example showing questions linked to passages and space for author responses](../docs/images/socratic_partner_drawer.png)

*Interview links questions to specific sentences, shows reviewer personas,
and keeps your answers available when you return to the card.*

## 4. Preview the PDF

Select the root `main.tex` and choose **Run PDF → Full Chapter**.
Check that the preview contains the abstract, exercise, discussion, and
bibliography. Use **Section** for the selected source file or **Block**
for a short preview of the selected block. If preview fails, open the
**Build log** and check the first reported error. A blocked Bubblewrap
sandbox prevents Cowriter's default PDF build while editing stays
available. [PDF prerequisites](../docs/README.md#installation-options)

In the PDF, compare the solid and outlined bars at sample 3, then find the
accuracy claim in the discussion.

To build the trusted starter directly from your practice directory with
pdfLaTeX and BibTeX, run the following in a terminal where
`practice_dir` is still set.

```bash
(
  cd "$practice_dir" &&
  pdflatex -no-shell-escape -halt-on-error main.tex &&
  bibtex main &&
  pdflatex -no-shell-escape -halt-on-error main.tex &&
  pdflatex -no-shell-escape -halt-on-error main.tex
)
```

The resulting `main.pdf` is in the practice directory.
It assembles the LaTeX chapters into an illustrated user guide with a
table of contents. The same five screenshots used in the repository
README are bundled in [figures/](figures/) so the PDF can be built from
the practice copy.

## Find the source file

| File | Role |
| --- | --- |
| [main.tex](main.tex) | Document entry point, title, abstract, and inputs |
| [ch1_Intro/main.tex](ch1_Intro/main.tex) | Purpose, installation, and launch |
| [ch2_Body/main.tex](ch2_Body/main.tex) | Navigation, equation, citation, table, and figure |
| [ch3_Conclusion/main.tex](ch3_Conclusion/main.tex) | Review, editing, and PDF preview |
| [ch4_References/main.tex](ch4_References/main.tex) | Bibliography configuration |
| [ch4_References/references.bib](ch4_References/references.bib) | BibTeX entries |

## Additional projects

Each example has its own `main.tex`. Stop the starter server first, then
launch one project from the repository root with the environment activated.

| Project | Exercise |
| --- | --- |
| [Research workflow](examples/research/main.tex) | Inspect the inverse problem in [methods.tex](examples/research/sections/methods.tex). In [results.tex](examples/research/sections/results.tex), test the claim about noisy measurements by considering a negative perturbation. |
| [Advanced LaTeX](examples/advanced/main.tex) | Follow the theorem and proof in [theory.tex](examples/advanced/sections/theory.tex) into [comparison.tex](examples/advanced/sections/comparison.tex), then inspect the table, subfigures, and verbatim text. The PDF requires the TeX Live `subcaption` package. |

```bash
COWRITER_PROJECT="$PWD/demo/examples/research" ./run.sh --fg
# Or, after stopping the research server:
COWRITER_PROJECT="$PWD/demo/examples/advanced" ./run.sh --fg
```

For either example, select the root `main.tex` before choosing
**Run PDF → Full Chapter**.
