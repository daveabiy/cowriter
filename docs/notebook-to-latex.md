# Notebook to LaTeX

Cowriter can export a notebook's saved content without starting its kernel or
importing the notebook's Python dependencies:

```sh
python notebook_to_latex.py \
  "/path/to/ablations/ablation_spider.ipynb" \
  --output spider_latex --code appendix --tables latex
```

Run the command from the Cowriter checkout, or use the full path to the CLI
script. Markdown image paths are resolved
relative to the notebook; generated LaTeX asset paths remain relative to
`main.tex`. The Cowriter project dialog also offers **Convert notebook to
LaTeX** for `.ipynb` files in the root of the active project. Open the
`ablations` folder itself to find the ablation notebooks. That action calls the same
converter as the CLI, changes the active project to the output folder, and
opens its `main.tex` in the normal editing and compile flow.

Options:

```text
--title "Document title"
--code inline|appendix|hidden
--tables auto|latex|image
--table-image CELL:OUTPUT
```

Code defaults to inline; `appendix` moves only listings, while figures and
tables stay in notebook order. `hidden` keeps script files but omits their
listings. `auto` prefers editable tables and uses a saved static image for
styled tables where available. `--table-image` can force an individual output,
for example `--table-image table-cell:metrics-output`.

The exporter uses Python's standard library. SVG-to-PNG conversion uses the
optional `cairosvg` package. When an image is requested for a saved HTML table
but the notebook has no static image, HTML rendering uses optional Playwright
and its Chromium browser (`pip install playwright` followed by
`python -m playwright install chromium`). If that renderer is unavailable or
fails, the exporter reports the affected cell and keeps an editable LaTeX
table instead. Unsupported saved SVG-only figures remain in the project and
are reported; install `cairosvg` or provide a PDF/PNG representation for
portable `pdflatex` builds.

Each export includes `main.tex`, `preamble.tex`, `manifest.json`, and only the
needed `images/`, `code/`, and `tables/` directories. DataFrame tables are
separate `tables/*.tex` fragments, each owning its caption, label, and
environment. Python cell sources are separate scripts used by
`\lstinputlisting` and are preserved verbatim. Common Unicode math symbols in
listings are printable with `pdflatex`; other Unicode characters may show as
`U+…` placeholders with warnings, without changing the script. Editable
tables wrap headings and preserve column positions under merged DataFrame
headers; covered cells are left blank rather than visually merged. Very wide
tables may still need manual layout or an image. Markdown conversion supports
common constructs but is not a complete Markdown renderer.

### Protecting edits

Choose an empty directory or an existing Cowriter notebook export; the
converter refuses to write into unrelated nonempty directories. The manifest
stores hashes for generated project files. On re-export, an
unchanged generated file can be refreshed. If a managed file was edited, that
file is preserved and the new generated version is written beside it as
`<name>.draft<extension>`; if that draft was also edited, a numbered draft is
created. The policy covers `main.tex`, the preamble, table fragments, scripts,
and exported assets. Export is staged before publishing so conversion failures
do not replace the previous successful project. Review and merge draft changes
into the manuscript as needed, especially when a draft needs a corresponding
preamble change.

### Example `main.tex`

```tex
\documentclass[11pt]{article}
\input{preamble}
\title{Reconstruction Metrics}
\author{}
\date{}
\begin{document}
\maketitle

\section{Results}
The reconstruction uses 95\% of the samples.

The estimated phase is shown in Figure~\ref{fig:phase-reconstruction}.
\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.9\linewidth]{images/phase-reconstruction.png}
  \caption{[Edit figure caption]}
  \label{fig:phase-reconstruction}
\end{figure}

\input{tables/reconstruction-metrics.tex}
\lstinputlisting[language=Python,label=lst:reconstruct-phase]{code/reconstruct-phase.py}
\end{document}
```
