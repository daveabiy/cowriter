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

1. The root `main.tex` opens automatically on its rendered title and abstract.
   Choose **Edit title** and change "Worked Example" to "My First Draft".
   The exact title command appears below its rendered result. **Done** saves
   through the normal source/backup workflow; **Undo** restores the previous
   edit in this session. Recovery drafts remain in **Return notes, writing
   reminders & recovery**. Setup and license text remain inspectable.
2. Select `ch2_Body/main.tex` from the
   outline and find **Practice with a synthetic example**. Switch between
   **Workspace View → Eagle** for wider groupings and **Zoomed** to focus on one block.
3. Inspect the typeset equation and choose **Show LaTeX** beneath it. At sample 3 the average
   is $(2 + 7 + 3) / 3 = 4$. Compare that with the raw peak of 7 in the
   results table. Its stepping stone is **T**, distinct from the neighboring **F**
   figure. **Show LaTeX** beneath the table reveals its exact source.
4. Choose the paragraph containing `\cite{savitzky1964}` and open
   **Citations** in the top bar, or click the citation in the manuscript.
   The key should resolve to Savitzky and Golay's paper on
   polynomial smoothing. This exercise uses a simpler moving average.
   Citation details come from `ch4_References/references.bib`.

The screenshots in this guide come from the main README and show an earlier
layout. Use the current control names and filenames above for this demo.

![Cowriter Full Studio with the document outline, LaTeX editor, and live math preview](../docs/images/hero_workspace.png)

*Full Studio brings the outline, editor, and inspector together. The
AI Review now provides the questions, answers, and discussion shown here.*

![Cowriter Calm Mode showing one focused card and live math preview](../docs/images/stepping_stones_view.png)

*Historical layout. Now use Workspace View → Layout → Hide/Restore side panels
(Alt+Z). Workspace View → Appearance restores the color palettes independently.*

Open **LaTeX Source** to edit the active passage beside the rendered
manuscript. It shares the Quick Edit draft and normal Save/Undo/recovery path.
**Context** finds related manuscript passages; it is not an external paper search.

Use **Block N of M** for direct navigation or **Passage details** to preview
neighboring text without leaving the active block. Open **Writing session** to
leave a next-step note, change reminder settings, or inspect browser recovery.

Try adding **Explain the comparison in Results** in **My Day**. Open the task's
**Details**, add a step, or link it to the Results passage. **Tools → Tasks**
opens **Planned**, where the same task appears alongside the chapter's read-only
`TODO.md`. Completing a task won't mark a passage reviewed.

### Try a question beside the manuscript

In `ch2_Body/main.tex`, select **Example question** beside the sentence about
stepping stones. This explicitly saves a labelled teaching question without
calling an AI model. Choose **Answer**, type a response, and **Save answer**.
The response folds under the question; the manuscript is unchanged.

Select another sentence for **Ask about this sentence**, or use **AI Review**
to generate questions with a chosen lens. Click the marker again or **Close**
to release the question margin. On narrow screens, the note opens inline
beneath its anchor.

Figures remain in the main column, with captions underneath. The **Inspect a
figure** lesson supplies two existing screenshots for practising panel selection,
**200%**, dragging or arrow-key panning, and **Fit**. **Open Figure Studio**
provides a larger view; Escape returns to the same figure and panel.

![Cowriter Citations panel showing bibliography details and citation suggestions](../docs/images/citations_panel.png)

*Citations checks keys against your BibTeX file. The panel also shows
paper suggestions and lets you copy a citation command.*

## 3. Revise the discussion and restore a backup

1. Open `ch3_Conclusion/main.tex` and select the paragraph that claims
   smoothing made the measurements more accurate. Ask what reference would
   establish accuracy and what repeated measurements would tell you.
2. Replace the claim with a statement supported by the example, such as
   “Smoothing reduced the observed peak from 7 to 4. We would need a known
   reference signal to assess accuracy.” Click **Save** and reopen the
   card to confirm the revision.
3. Open **Tools → Backups**. Find the snapshot for the edited file
   and check its timestamp before restoring it. Reopen the card and confirm
   that the original claim is back.
   [Backup and restore guide](../docs/README.md#privacy-security--backups)

To try the optional AI workflow, select the same paragraph and open
**AI Review**. Compare the questions with the evidence in
the manuscript. Use a configured local model if you want to keep inference
on your machine. [Ollama setup](../docs/README.md#set-up-ollama-on-linux-or-wsl2)

![Cowriter Log & Model panel showing the AI backend selector](../docs/images/model_setup.png)

*Historical model panel. Use Models & Activity to choose a backend
and check that Cowriter can reach it before requesting questions.*

![Cowriter Interview example showing questions linked to passages and space for author responses](../docs/images/socratic_partner_drawer.png)

*AI Review links questions to specific sentences, shows reviewer personas,
and keeps your answers available when you return to the card.*

## 4. Preview the PDF

Choose **PDF → Full document / chapter → Compile PDF**.
The control identifies both the editing file and compilation target. For an
included demo chapter, the full-document target is the root `main.tex`.
Opening PDF does not start compilation. **Close PDF** returns to the active
passage and reading position.
Check that the preview contains the abstract, exercise, discussion, and
bibliography. Use **Current file** for the selected saved source or **Active block**
for a short preview of its current draft. File/document builds use saved source,
so save your edits first. Earlier output is labelled when you change target,
passage, scope or loaded source. If preview fails, open the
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

For either example, choose **PDF → Full document / chapter → Compile PDF**.
Check the full source path displayed beside the control.
