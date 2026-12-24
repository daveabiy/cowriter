# Demo verification

The illustrated demo comprises 13 LaTeX source files in three standalone projects. The screenshot catalogue contains 51 JPEG captures made during a live browser session on 23 December 2026. The screenshots are historical interface records. Palette, layout and connection status can differ in another session.

## Live session reported on 23 December

The session exercised ten layout presets, six palettes and seven bottom panels. It built the local knowledge graph, explored claim tracing and citation identification, inspected figure zoom and panel selection, and opened source navigation, the command palette and an Explain request preview. The three document roots compiled through Cowriter.

The browser PDF viewer displayed a blank page, so the session did not establish that the generated pages rendered correctly in that viewer. A local Qwen explanation request was cancelled before it returned an answer. Voice controls and agent controls were inspected, but a voice session, remote model generation and autonomous manuscript edits were not exercised. No paid model was activated during that session.

The original live run used a separate Windows checkout. Its demonstration sources and captures are now included in this checkout. The live-session results above describe that run and are not a claim that every feature was retested here.

## Compilation check in this checkout

The demo compilation tests ran against temporary copies using `pdflatex` with shell escape disabled and BibTeX. All three roots built successfully and their logs contained no unresolved citations or references.

| Document | Build result | Pages |
| --- | --- | --- |
| `demo/main.tex` | Passed | 21 |
| `demo/examples/advanced/main.tex` | Passed | 2 |
| `demo/examples/research/main.tex` | Passed | 3 |

A thumbnail inspection of all 21 pages of the main guide confirmed that the PDF contains text, tables and screenshots. This was a page overview and did not verify every detail at reading resolution. It does not resolve the earlier in-app PDF viewer issue. The advanced and research PDFs were checked for successful builds, bibliography generation and resolved references, without a visual page inspection.

The isolated picture-figure preview and research-fragment preview tests passed with Bubblewrap outside the restricted sandbox. The sandboxed attempt could not initialize the required namespaces.

## Rebuild

From the repository root, use a temporary copy when practicing edits. Each of these files is a standalone compilation root. Included chapter and section files are fragments.

```bash
for dir in demo demo/examples/advanced demo/examples/research; do
  (
    cd "$dir" &&
    pdflatex -no-shell-escape -halt-on-error main.tex &&
    bibtex main &&
    pdflatex -no-shell-escape -halt-on-error main.tex &&
    pdflatex -no-shell-escape -halt-on-error main.tex
  ) || exit 1
done
```

Open the resulting PDFs in a reader to inspect figure clarity, page breaks, cross-references and bibliography. See the [walkthrough](README.md) for a disposable project copy and the [screenshot catalogue](README.md#screenshot-catalogue) for the captured views.
