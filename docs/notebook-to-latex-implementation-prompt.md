# Notebook-to-LaTeX implementation prompt

Implement a dependable Jupyter Notebook-to-LaTeX exporter in Cowriter. The
exported project must read like an editable, hand-authored manuscript, compile
outside the source notebook's environment, and be usable through both a
standalone Python CLI and Cowriter's existing project workflow.

## Repository reconnaissance and integration

Before editing, inspect the repository's project-opening and project-switching
flow, LaTeX root detection, preview/compile API, dependency policy, and tests.
Reuse existing components where possible. Pinpoint integration locations with
the available code-knowledge/search tools and cite exact file/line positions in
the implementation report. Do not claim graph results if no graph provider is
available; use direct source evidence instead.

The current Cowriter codebase uses a standard-library Python backend. Its active
project root is switched by `set_project_root` in `cowriter/server.py`, the
compile API routes through `/api/compile`, and `document_compile_target`
chooses the LaTeX root for included fragments. Preserve the existing compile
flow and make the generated `main.tex` the selected root after conversion.

## Standalone CLI and shared conversion API

Provide a standalone entry point, adapting its location to repository
conventions, with at least this workflow:

```sh
python notebook_to_latex.py qr.ipynb --output qr_latex
```

The CLI and Cowriter action must invoke the same conversion function. Read
saved notebook JSON outputs directly: do not start a Jupyter kernel, import
notebook scientific dependencies, rerun cells, or require access to datasets or
a GPU. Resolve notebook-relative assets against the notebook directory,
independent of the command's current directory.

Use the supplied `jupyter_images_save_png.py` as prior art for image extraction:
copy/adapt its MIME decoding, notebook-output and Markdown-attachment scanning,
base64 handling, and collision-safe writes into the exporter. Keep the supplied
attachment read-only. Improve it for export needs: deterministic descriptive
names, output identity, MIME-representation selection, multiple images per
output, local Markdown/HTML image references, and manifest provenance.

## Project layout and transactional safety

Generate only needed folders, using portable relative paths:

```text
qr_latex/
  main.tex
  preamble.tex
  images/
  code/
  tables/
  manifest.json
```

Do not overwrite author work. Record hashes for files managed by an earlier
successful export; when a managed file has changed, preserve it and create a
sibling draft for the new generated version, with a clear deterministic naming
policy. Apply the policy to `main.tex`, table fragments/captions, extracted
scripts, and other generated files. Build in a temporary sibling directory and
publish only after all conversion steps succeed, so a failed run leaves the
previous project usable.

The manifest must record source notebook, stable cell identity, output identity
when available, generated relative path, LaTeX label/key, selected
representation, and relevant warnings. Keep naming deterministic across
repeat exports. Document identity precedence and limits: prefer explicit
notebook names/keys, then meaningful caption/name/filename/source context,
then cell ID, and use a deterministic index fallback for older notebooks
without cell IDs. Inserting an unrelated cell should not change existing figure
and table keys. Disambiguate collisions, including equal source filenames in
different directories.

## Figures and image extraction

Collect images from:

* Saved code-cell output MIME bundles (including multiple distinct figures
  emitted by one cell).
* Markdown-cell `attachment:` references.
* Local image references in Markdown and HTML tags, resolving paths relative
  to the notebook.
* Inline base64 image data where present.

Preserve image placement in notebook order, including inline Markdown images
between surrounding prose. Do not confuse Markdown alt text with a caption;
preserve explicit captions and use an editable caption placeholder only for a
standalone figure with no caption.

For alternate MIME images representing one output, write one appropriate
representation: prefer vector PDF when supplied for a vector plot, preserve an
original JPEG photograph, and use PNG for raster plots. Handle SVG via an
available conversion path or static fallback and report the exact missing
optional dependency and fallback. Keep raster resolution unchanged.

Emit normal LaTeX figure environments, e.g.

```tex
\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.9\linewidth]{images/phase-reconstruction.png}
  \caption{<editable caption>}
  \label{fig:phase-reconstruction}
\end{figure}
```

Every key must be usable in `\ref{...}` and map to its exact source in the
manifest.

## Python code cells

Write each nonempty Python cell to its own `code/<name>.py`, preserving source,
indentation, comments, blank lines, Unicode, and order. Prefer an explicit cell
name, then a meaningful code/section-derived name, then a stable fallback.
Keep script filenames distinct from LaTeX listing labels. Include listings with
`\lstinputlisting` so edits to scripts are reflected on the next build.

Support:

```text
--code inline       list at the cell's original position (default)
--code appendix     put listings in an appendix, not their figures/tables
--code hidden       retain files but omit printed listings
```

All modes must keep figures and tables at their original notebook positions.
Preserve IPython magics, shell escapes, and `%%bash`; flag mixed-language cells
and do not misrepresent them as standalone Python programs. Record dependencies
on notebook state when evident without claiming scripts run independently.

## Markdown, document title, and readable LaTeX

Use a structured Markdown parser or existing conversion utility; do not use
nbconvert's complete LaTeX template. Keep optional dependencies optional and
report exact requirements/fallbacks. Choose the title in this order:
`--title`, recognized notebook title metadata, opening document-level heading,
then readable notebook filename. Consume the opening heading only if it is the
document title; retain it as a section if a distinct title is supplied.

Generate exactly one `\title{...}` and `\maketitle`. Convert heading depth
consistently to `\section`, `\subsection`, and `\subsubsection`. Treat Markdown
cell boundaries as paragraph boundaries, not automatic `\paragraph` headings.
Preserve wording and order; do not invent transitions, conclusions, captions,
or scientific interpretations.

Preserve paragraphs, inline/display math, lists, emphasis, links, citations,
block quotes, fenced code, and Markdown tables. Escape LaTeX-sensitive prose
characters contextually (`95%` becomes `95\%`, while math and Python identifiers
retain their syntax). Generate a concise preamble with only packages and
definitions actually used.

## Saved outputs and tables

Treat MIME alternatives from a single output as one output. Keep execution
counters, syntax-highlighting macro dumps, duplicate MIME representations, and
routine progress output out of the manuscript. Preserve meaningful standalone
text output. Report saved error outputs and interactive-only outputs by cell ID.

Support:

```text
--tables auto       editable LaTeX for ordinary DataFrames; image for styled
                    tables when their visual encoding matters
--tables latex      request editable LaTeX
--tables image      request static image
```

Use the saved representation, not a live computation. Preserve displayed
strings and trailing zeros, scientific notation, missing markers, row/column
labels, multi-level headers, booktabs, and longtable where needed. For truncated
HTML/plain representations, keep the visible ellipsis and warn about
truncation. Give every table its own `tables/<name>.tex`, including its caption,
label, and environment; insert only one readable line such as
`\input{tables/reconstruction-metrics.tex}` in `main.tex`.

Prefer a saved static representation for image mode. If rendering saved HTML
requires an optional dependency, name it precisely and make fallback behavior
explicit. Add a per-output override so one styled DataFrame can be exported as
an image while all other tables remain editable. Use the same stable identity
and source mapping regardless of representation.

## Cowriter action

When an `.ipynb` project is selected in Cowriter, offer a clearly labeled
“Convert notebook to LaTeX” action. Let the author choose/display destination,
code mode, and table mode. After success, open the generated `main.tex` through
Cowriter's existing LaTeX editing and preview flow, and ensure compilation
targets that root. Keep the original notebook untouched. Surface warnings with
the affected cell or asset. If the current API has a genuine integration
constraint, identify the exact file/API and still finish the independent CLI.

## Regression and end-to-end verification

Use `qr.ipynb` if available. If only `qr.tex` exists, use a representative
notebook fixture and identify it as a fixture. The fixture should contain a
title, two prose paragraphs, an equation, commented Python, two figures from
one cell, a Markdown image, an ordinary DataFrame, and a styled or truncated
DataFrame.

Run the exporter and inspect `main.tex`, all generated references/assets, and a
rendered result. Verify:

* The title occurs once and heading hierarchy is correct.
* Prose/equations retain meaning and order.
* Every image, listing, and table reference resolves.
* Every distinct output occurs once despite multiple outputs/MIME forms.
* Appendix and hidden-code modes preserve figure/table positions.
* Inserting an unrelated cell preserves existing figure/table keys.
* A re-export after manual edits preserves those edits.
* Export works with saved outputs only.
* Compilation from the export directory succeeds with an installed TeX engine,
  with no missing assets or unresolved references; otherwise state exactly
  which checks ran and what could not be verified.

Add focused regression tests. Deliver implementation, tests, exact CLI command
for `qr.ipynb`, a short `main.tex` example, optional dependency/fallback notes,
and precise Cowriter integration locations.
