# Manuscript-first implementation plan and precise prompt

## Verified entry points

- Launch a disposable copy of `demo/` with
  `COWRITER_PROJECT=/path/to/copy ./run.sh --fg`.
  The quickstart's `demo/main.tex`, not `demo/examples/*` or screenshots,
  is the starter document.
- `cowriter/server.py`: `discover_thesis_structure`, `parse_tex_into_blocks`,
  `/api/file`, and `run_pdflatex_isolated` own discovery, source spans, and PDF builds.
- `cowriter/parser/segmenter.py` and `cowriter/journal_blocks.py` own segmentation
  and review grouping. Preserve their block identities and line coordinates.
- `cowriter/index.html`: `initApp`, `onChapterChange`, `renderActiveCard`,
  `renderInteractiveProseHtml`, `latexToReadableHtml`, and `renderOutline` own
  startup and reading presentation. `setInspector` and `compileLatex` own PDF UI.
- `cowriter/calm.js` wraps reload, rendering, editing and saving. It owns
  IndexedDB recovery, Resume, preferences and background PDF checks.
  Changes to reload/save must account for these wrappers.
- `cowriter/calm.css` owns continuity styles; the main layout is inline in
  `cowriter/index.html`.

## Baseline diagnosis

At 1366 x 768, a fresh launch explicitly selects `ch2_Body`, then its first
block: the SPDX comment. The root currently has a comment block followed by
a paragraph spanning preamble, title and abstract, then an inputs block.
It is **not** one raw paragraph in this checkout; grouping may merge it.
This is a parsing/grouping distinction, not a reason to rewrite source.
The renderer exposes structural commands and duplicates the active passage
in the inspector. Outline labels use the first source characters, exposing
the license rather than the manuscript title. These are presentation defects.
Resume is independently read from IndexedDB while startup always selects
chapter 2: this is a startup/saved-state mismatch.

No separate user screenshots were attached. Existing documentation screenshots
are historical references, not proof of the current UI. Capture current
fresh/returning states and compare at the same viewport.

## Work plan

1. Reproduce fresh and returning states through an isolated normal launcher.
2. Select the root document and first readable block. Add source-preserving
   title/setup/abstract/include presentation using the existing Live Render
   conversion and unchanged sentence indices.
3. Give the manuscript the central workspace; move recovery/preferences out
   of its opening reading path. Keep Quick Edit, citations, AI and PDF reachable.
4. Add exact-span title editing, live preview, Done and shared draft Undo.
   Keep source fallback and equation inspection adjacent to rendered content.
5. Resolve full-document PDF targets through actual include ancestry, keep
   file/block scopes distinct, and prevent stale/failed output claiming currency.
6. Preserve geometry and selection when toggling Calm mode; verify keyboard,
   narrower viewport, saved state, source preservation and target identity.
7. Update the walkthrough; run focused Python/JavaScript/browser regressions
   and capture screenshots. Report limitations rather than claiming unrun checks.

## Updated implementation prompt

Implement a manuscript-first Cowriter experience in the entry points above.
Do not edit the supplied graph snapshot or pasted attachment. Treat
`.cowriter/code-knowledge/graph.json` as a navigation hint, not runtime truth.

Use the root document's title and abstract as the opening surface, with one
complete paragraph and **Edit title** visible without scrolling at 1366 x 768,
100% zoom. Use 18px prose with a bounded measure around 70ch, and 15px disclosed
source. Preserve the existing editable `.tex`, source spans, review IDs,
question anchors, comments, whitespace and nested command arguments.

Render title/author/date once, respecting `\\`; disclose setup and boundaries
rather than treating them as prose. Keep unsupported syntax readable and exact.
Navigate includes by their actual resolved project paths, labelled with headings
where available; unresolved inputs must be visible. Reuse Live Render and the
normal save/recovery mechanisms. Title editing replaces only the exact title
command span, keeps the rendered result visible, and supports Done and Undo.
The demo-only instruction is: Change "Worked Example" to "My First Draft".

The next substantive exercise is the existing moving average in
`demo/ch2_Body/main.tex`: at sample 3, `(2 + 7 + 3) / 3 = 4`, compared with 7.
Reveal its exact LaTeX beside the result. Keep Quick Edit and neighboring prose
visible. Use `savitzky1964` from `demo/ch4_References/references.bib` for the
citation exercise; distinguish bibliography errors from snapshot comparisons.
AI remains explicit and optional.

Consolidate PDF entry points around an explicit scope and target. Opening PDF
must not compile implicitly. Full-document compilation must follow includes,
not select by basename; retain block and file previews. Label editing and
compilation paths separately, distinguish saved source from unsaved drafts,
and reject late results from other requests. Show errors without replacing
Live Render or presenting failed/older output as current. Label location
mapping only to the precision actually supported.

Keep Resume only for a valid saved destination, labelled by heading. Retain
recovery drafts and preferences. Calm mode must not replace the editor DOM,
change prose wrapping, or lose selection/scroll position. Preserve existing
workflows, with secondary tools opened only when requested.

Verify through the launcher and targeted regressions. Record exact test commands,
before/after screenshots, and unverified limitations in the completion report.

## Implementation reference

- Startup now uses `/api/structure`'s `initial_file` and `file_info`.
- `latexCommands`, `titleControls`, `onTitleInput`, and `undoDraftEdit` in
  `cowriter/index.html` preserve exact draft spans and share the normal save path.
  The parser's block IDs and sentence indexing are unchanged.
- `document_compile_target` in `cowriter/server.py` is shared by the displayed
  `/api/file` target and actual full-document compilation. It follows include
  ancestry; a matching filename alone is insufficient.
- `cowriter/calm.js` validates Resume against the saved source hash, retains
  recovery/preferences, and consumes grouping metadata when reloading a file.
- Tests cover title/source preservation, question anchors, PDF request races,
  changed PDF file/scope, duplicate chapter basenames, and Calm selection geometry.
- The launcher walkthrough verified title save/Undo byte-for-byte, chapter Resume,
  successful root PDF compilation, failed-output isolation, and a 700px viewport.
  At 1366 x 768 the complete opening abstract ended at approximately y=621.

An existing launcher limitation was observed: its startup cleanup can stop other
Cowriter processes regardless of port. This is outside the UI change. Initial
walkthroughs used `run.sh --fg`; final simultaneous before/after captures disabled
only that cleanup function in the test harness to avoid cross-instance shutdown.
