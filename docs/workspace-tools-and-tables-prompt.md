# Implementation prompt: clearer tools, restored appearance, and real tables

## Current figure and review-note specification

This section supersedes earlier proposals for figures in a right-hand drawer or
captions in either margin. **Images stay in the main manuscript column; captions
are directly underneath at every viewport size.** Only review questions use
the right margin, with the same manuscript scroll and an inline narrow-screen
fallback. Do not reserve empty horizontal space for captions.
When the manuscript shifts left or changes width, move its stepping stones,
progress/recovery area, neighboring passages and bottom action bar with it.
Use one shared reading-stack width/alignment rather than centering these parts
independently.

### Illustrated first-user guide

Write connected prose under short descriptive headings. Begin each lesson with
an actual interface control, one action, and its visible result. Keep the main
text understandable with question notes closed. Preserve scientific meaning,
LaTeX commands, citations, labels, and cross-references.

Use only supplied/project assets, near their meaningful prose references.
Reuse the image and caption from each LaTeX figure, retaining their semantic
`figure`/`figcaption` association and useful alt text. Fit the image without
distorting its aspect ratio; allow enlargement for fine detail. Keep captions
smaller but readable, explaining what to notice rather than repeating the prose.
Retain an existing number when available; do not invent document-wide figure
numbers from local block order. Preserve source labels and PDF numbering.
An unavailable image leaves a compact error and the original caption.

### Interactive figure inspection

Reconnect existing Figure Studio and zoom/pan logic rather than adding an
independent viewer. The normal view exposes **Inspect figure**; clicking the
image or using Enter also enables inspection in place. Provide **Zoom out**,
percentage, **Zoom in**, **200%**, **Fit**, and **Open Figure Studio**.
Zoom only the image, never its caption or surrounding text. Ctrl+wheel keeps the
point under the pointer fixed; ordinary scrolling remains available. Dragging
and arrow keys pan; Fit restores the complete image. Keep selected panels
and controls independent of AI figure analysis.

Use panel descriptions from manuscript captions, with filenames as fallback.
Selecting a panel updates its image and selected caption control. A composite
image without separate panel assets must not acquire invented crops.
Studio reuses the active figure/panel. Escape or Close returns keyboard focus
and the manuscript scroll position. Keep the studio usable at narrow widths.

### Exact implementation entry points

- `cowriter/index.html`: `renderFigureProjection`, `loadVisibleFigurePreviews`,
  `initializeInlineFigure`, and `figurePanelDescriptions` project LaTeX figures.
  `adjustFigZoom`, `onFigStageWheel`, `onFigStageMouseDown`,
  `onFigStageMouseMove`, `onFigStageKey`, `selectFigureImageIdx`, and
  `renderFigureLightbox` implement shared inspection controls.
- `cowriter/server.py`: `resolve_figure_files` and `render_figure_preview`
  resolve source-relative assets and compile local vector/procedural previews.
  Multiple supplied image assets are returned as selectable panels, without AI.
- `cowriter/calm.css`: manuscript figure, inspection toolbar, question margin,
  and responsive studio styles.
- `cowriter/index.html`: `exactQuestionSentence` and `renderReadingMargin`
  anchor local questions conservatively. `cowriter/calm.js` owns answer recovery
  and revision-checked saving; do not introduce a second answer store.
- `demo/ch2_Body/main.tex`: the stepping-stones example question and two
  supplied screenshots in `fig:inspection-demo` teach these interactions.
- `tests/test_calm.cjs`, `tests/test_manuscript.cjs`, and `tests/test_demo.py`:
  browser geometry/interactions, source projection, and real local compilation.

### Acceptance

With the normal demo launcher, open the two supplied screenshot panels.
Select (a), inspect at 200%, and pan with pointer and keyboard. Confirm that
the caption stays underneath at its original font size and position. Select
(b), choose Fit, and verify the whole image. Open Studio and close with Escape;
verify panel, focus, and reading-position preservation. Repeat at narrow width.
Test a missing asset, caption retention, and zero implicit AI calls.
The spider-hair/human-tooth assets are not present in this checkout; validate
those specific scientific images separately when they are supplied.

## Objective

Refine the current manuscript-first Cowriter implementation, rather than replacing
it. Keep the rendered manuscript as the primary writing surface while making AI
review, context, citations, source, and PDF workflows easy to distinguish.
Restore the missing color choices, use the lower workspace more effectively,
and render supported LaTeX tables as tables rather than flattened source.

Work in the current checkout. It already contains uncommitted manuscript-first
changes: inspect and preserve them. Do not reset the worktree or reimplement the
previous iteration. Create a short implementation plan, implement the changes,
and verify the actual UI before reporting completion.

This document is the implementation specification; its creation alone does not
authorize starting that implementation in the prompt-writing session.

## Visual direction: Tufte-inspired, not a Tufte CSS clone

Use [Tufte CSS](https://edwardtufte.github.io/tufte-css/) as the primary reference
for the manuscript's reading presentation: thoughtful typography, restrained
decoration, information placed near its referent, and graphics integrated with
the argument. Adapt those principles to an interactive editor, not a static
article. Do not import its stylesheet wholesale or reproduce its page layout.

### Required visual treatment

- **Manuscript first, interface second.** Give the rendered manuscript a book-like
  serif face using existing fonts or a local fallback such as Palatino/Georgia.
  Keep navigation, buttons and status text in the existing UI sans-serif and
  LaTeX source in monospace. Do not require downloaded fonts or add a font selector.
- **Comfortable reading measure.** Aim for roughly 60-70ch prose with a starting
  line-height of 1.55-1.7 at the existing 18px desktop default. Adapt to available
  width without squeezing text to accommodate optional annotations. Keep title
  and heading hierarchy clear, but preserve all source heading levels; do not
  copy the reference's restricted heading hierarchy into a thesis editor.
- **Paper-like light appearance, not a compulsory theme.** Use restrained warm
  surfaces and dark text where appropriate to the existing light/Parchment
  palettes. Apply the same hierarchy to Black, Forest and Midnight rather than
  forcing an ivory page inside every theme. Preserve the user's saved choice.
- **Less decorative chrome.** Prefer spacing, typography and fine separators
  over repeated card outlines, heavy shadows and filled badges. Keep a clear
  active-passage indicator, visible edit affordances, and unmistakable keyboard
  focus. Reading links should remain recognizable, for example by underlining;
  tool controls still need hover, focus, selected and disabled states.
- **Evidence beside the argument.** Keep figures, readable tables, equations and
  their captions in the manuscript flow near the text that discusses them.
  Tools > Figures is an analysis destination, not a prerequisite for seeing an
  existing figure. Let wide evidence exceed the prose measure within the content
  pane; do not shrink plots, equations or table text simply to fit 70ch.
- **Useful whitespace, not reserved emptiness.** Whitespace that separates ideas
  is valuable. Empty hidden-pane columns, oversized top offsets and padded
  footers are not. Do not copy a static article's large page margins if they push
  the title exercise or opening paragraph below the first viewport.

Implement this treatment through the existing manuscript styling in
`cowriter/calm.css` and directly dependent rules in `cowriter/index.html`.
Scope selectors to the manuscript and its related tools; avoid global article,
paragraph or figure overrides that accidentally restyle menus and the PDF viewer.

### Optional enhancement: contextual margin notes

Tufte's sidenotes are a useful model for short citation details and existing
anchored review notes. This is a bounded enhancement, not a prerequisite for the
navigation, source and table fixes:

- If it fits using existing metadata, show the currently selected citation or
  review-note excerpt beside its passage, with a link to the full existing tool.
  Do not add a new annotation store or generate AI commentary automatically.
- Use a margin only when the manuscript pane itself has enough width for both
  readable prose and the note. Do not add a permanent fourth column beside
  Outline, manuscript and inspector. An open inspector takes priority.
- On narrow layouts, use a labelled inline disclosure at the reference. Keep
  the information reachable by keyboard and touch, not hover alone. Use native
  disclosure elements or buttons with expanded-state semantics, rather than
  copying the reference's checkbox-based layout technique.
- Retain source citation/anchor identities and logical reading order. Render the
  note once, avoid overlapping notes and captions, and never inject annotation
  text into the saved LaTeX. Long discussions remain in AI Review.
- Hide side panels must also release any optional margin-note column, while
  preserving access through inline disclosures and existing primary tools.

The table styling below is a Cowriter adaptation of these information-design
principles; the reference page does not supply a LaTeX table renderer.

## 1. Start from the actual implementation

Use these verified entry points, checking their current definitions before editing:

| Area | Current location |
| --- | --- |
| Header, Workspace View menu, card footer, inspector tabs | `cowriter/index.html` |
| Palette persistence and selection | `setFocusTheme`, `toggleTheme`, `focusThemeSelect` in `cowriter/index.html` |
| Legacy palette styles | `body.spotlight-focus[data-focus-theme=...]` rules in `cowriter/index.html` |
| Current reduced-controls toggle | `toggleZenMode` in `cowriter/index.html`; `.manuscript-first.calm-mode` in `cowriter/calm.css` |
| Tool routing and PDF return position | `setInspector`, `setPartnerSubTab`, `toggleInspector`, `closePdf` |
| AI review, related passages, figure analysis, planning and model settings | `renderPartnerInspector` and its `partnerSubTab` branches |
| Reading projection and source edits | `latexToReadableHtml`, `renderInteractiveProseHtml`, `latexCommands`, `onEditorInput`, `getEffectiveCurrentTex` |
| Passage navigation and classification | `renderSteppingStones`, `renderOutline`, `applyFilter`, `renderContextCards` |
| Recovery, answers, saved preferences and rendering wrappers | `cowriter/calm.js`, especially `RefinerUX.install` |
| Source segmentation and grouped review spans | `cowriter/parser/segmenter.py`, `cowriter/journal_blocks.py`, `parse_tex_into_blocks` in `cowriter/server.py` |
| Demo table and figure | `demo/ch2_Body/main.tex`, particularly `tab:samples` and `fig:peak` |
| Relevant existing regression tests | `tests/test_calm.cjs`, `tests/test_manuscript.cjs`, `tests/test_demo.py`, `tests/test_journal_blocks.py`, `tests/test_journal_integration.py` |

Known causes to address, not just disguise:

- The palette selector remains a `.focus-only-btn`, and palette CSS still
  requires `.spotlight-focus`. The replacement toggle applies `.calm-mode`.
  Merely relocating the selector will not make those palettes work.
- Current Calm styling uses `visibility: hidden` for peripheral panes. This
  reserves their space and can leave apparently unused columns. Workspace View
  options also disappear, although appearance is not a reading-mode feature.
- `renderSteppingStones` explicitly combines `figure` and `table` into `isFig`
  and assigns both the label `F`. The parser already distinguishes their kinds.
- The Figures filter also currently includes tables. Audit labels and filtering
  together rather than changing only one character.
- The inspector retains Live Render markup, while `setInspector("render")`
  closes the inspector. The central manuscript already supplies that preview.
- The header and inspector both expose PDF entry points.
- Bottom space is affected by `.focus-pane` bottom padding, `.active-footer`
  padding, and absolutely positioned voice controls. Measure these before
  deciding that more controls should simply be added.

The prior plan is in `docs/manuscript-first-plan.md`. Preserve its source,
recovery, review-anchor, and PDF-target safeguards.

## 2. Establish one clear navigation structure

Use the following proposed labels as the implementation defaults. These labels
describe actions and destinations rather than internal component names.

### Primary header destinations

Keep a compact primary action group near **Tools**:

**LaTeX Source · AI Review · Models & Activity · Context · Citations · PDF · Tools · Workspace View**

Keep Outline and project/document navigation available on the other side.
Do not reproduce all these destinations as another row of inspector tabs.
All tool choices toggle: clicking the active choice closes the right-hand panel;
clicking another switches to it. Apply this to primary tools, Notes, and Tools
menu items. Retain drafts and expose expanded state on the primary buttons.
Use `toggleInspector` for these user choices, keeping `setInspector` as an
explicit open operation for contextual/programmatic actions.
At 1366px, AI Review, Citations and Tools must be visible without opening a menu.
Use text labels with restrained icons; an AI icon alone is not sufficient.

| Destination | Purpose |
| --- | --- |
| **LaTeX Source** | Edit the shared active-passage draft beside the manuscript |
| **AI Review** | Open the current passage's questions, answers and discussion directly |
| **Models & Activity** | Model/provider configuration and existing activity logs |
| **Context** | Find and compare related manuscript passages using the existing Similar workflow |
| **Citations** | Inspect citations in the active passage and their bibliography entries |
| **PDF** | Open the existing scoped compilation/preview workspace; do not compile implicitly |
| **Tools** | Open secondary writing, analysis and maintenance functions |
| **Workspace View** | Appearance, layout, grouping, and existing workspace preferences |

Use one active-destination indicator. Opening AI Review must not make Tools look
selected. Give the open tool a clear heading, active passage/file context, and
an accessible Close action. Closing it returns focus to its invoking control.
Switching tools must preserve draft text, unsaved answers and source selection.

### Tools contents

Move the existing secondary functions here without deleting their capabilities:

- **Figures**
- **Revision Plan** (the existing Plan functionality)
- **Grammar**
- **LaTeX Diagnostics** (the existing LaTeX Fix functionality)
- Existing tasks and backups

Put **Notes** in the bottom action bar and reuse the active passage's existing
note storage and recovery. Close header dropdowns on outside click, outside
focus, or Escape; keep their own controls usable.

Render figures inline, including figures inside grouped passages. Display
ordinary images directly and compile procedural/vector figures locally using
the project preamble and existing sandbox, then convert with Poppler. Never
invoke AI automatically. Place captions underneath at all widths.
Preserve exact source and show actionable dependency,
server-version, and compiler errors with an explicit retry.

Models & Activity must retain model/provider selection, connection diagnostics,
usage information and existing logs. Distinguish model activity from saved
review answers inside that destination; do not collapse or discard either.

Remove the duplicate PDF item from Tools/inspector navigation. Existing
contextual actions such as a compile-error link or Show in PDF may still route
to the single PDF workspace. They are contextual shortcuts, not separate viewers.

Keep internal identifiers such as `interview`, `similar`, and `latex_fix` where
useful for compatibility. Changing visible labels does not require migrating
all stored state or renaming every internal function.

## 3. Make AI review a first-class writing activity

Rename the visible **Interview** destination to **AI Review**. Within it, use
clear section labels such as **Review questions**, **Your answer**, and
**Discuss this passage**. Do not turn the entire tool into an unstructured chat.

- A header click opens the existing passage-specific workflow directly, not an
  umbrella AI menu that requires another click.
- Retain reviewer perspectives, pinned/dismissed questions, sentence anchors,
  answer drafts, saved answers, dictation and discussion history.
- Explain the action before it runs: for example, **Review this passage** or
  **Ask about selected text**. Reuse existing backend operations.
- Show which passage or selected text will be sent. Use selected-text actions
  only where the current backend can honor that scope; otherwise label the
  passage scope honestly.
- Provider/model availability belongs beside the action that needs it, with
  a shortcut to Models & Activity. Do not put an oversized model
  dashboard above the manuscript.
- Opening the pane, switching themes or navigating a passage must not trigger
  inference. AI requests remain explicit, with existing cancellation, duplicate
  request protection and stale-result handling preserved.
- An AI suggestion does not silently replace manuscript text. Preserve the
  existing explicit review/apply/save boundary.

Rename **Similar** to **Context**, with explanatory text such as
"Related passages in this manuscript." Preserve source locations,
side-by-side comparisons, and Back/return navigation. Distinguish local
similarity lookup from an optional AI comparison; do not imply that this tool
searches external literature or understands the whole project automatically.

## 4. Replace the vague Calm mode with an explicit layout action

Remove **Calm mode** as a top-level named mode. Put a concrete action under
**Workspace View > Layout**:

- **Hide side panels**
- **Restore side panels** when those panels have been temporarily hidden

This is a layout toggle, not another editor, palette, or application mode.
Keep Alt+Z as its documented keyboard shortcut if it remains unambiguous.

The action must actually release side-panel space, rather than making panels
invisible while retaining empty columns. Preserve the bounded prose measure
so reclaimed space does not turn paragraphs into very long lines. Tables and
source may use the additional width.

Capture and restore the prior pane arrangement, active passage, editor selection,
and reading anchor. Prefer a viewport-relative passage/selection anchor over
blindly restoring a scrollTop value after geometry changes. Do not recreate
focused editors solely to toggle layout. If wrapping must change on a narrow
viewport, preserve the reader's place rather than promising identical pixels.

Keep Workspace View and its appearance controls reachable in both states. Hidden
panels must not retain keyboard-focusable controls. Explicitly opening an AI,
citation or source tool should reveal that requested tool, not silently reopen
all previously hidden panels.

## 5. Restore color options independently of layout

Use **Workspace View > Appearance** as the single authoritative color selector.
Do not hide it in an obsolete focus-only toolbar or create another color dashboard
at the bottom.

Restore the existing choices with understandable names:

- Follow Light/Dark (the existing `continuity` preference)
- White
- Black
- Forest
- Midnight
- Parchment

Preserve the existing stored palette value, including
`phd_refiner_focus_palette`; migrate it only if necessary. Define how an explicit
palette interacts with the Light/Dark toggle, so two competing controls cannot
silently override each other. Do not introduce a new "System" mode unless
OS-theme following is actually implemented.

Apply palette variables to the normal manuscript workspace and all auxiliary
tools, including tables, source, menus, source disclosures and focus indicators.
Do not reactivate the old spotlight layout merely to make palette CSS apply.
Check the cascade against `.manuscript-first` accent overrides.

Persist selection across reloads. Changing palette must not alter content,
panel state, caret, reading position or review state. Meet WCAG AA text contrast
for normal text and keep active states and focus visible without relying only
on color.

## 6. Use the bottom of the workspace purposefully

Borrow the compact status/action strip of an editor, not a second dashboard.
Make the main workspace use the viewport's remaining height with clear scrolling
ownership. Let manuscript content and tools extend into the available lower area.

Rework the existing card footer into a compact action bar associated with the
manuscript pane:

- Previous / next passage
- Concise location or review progress
- Saved / unsaved / saving / failed state
- Save and mark-reviewed actions
- Existing read-aloud/dictation controls only if they fit without crowding;
  otherwise expose them through a small, labelled overflow control

Prefer a grid/flex layout with a content row and a reserved footer row, or an
equivalently safe sticky footer. Do not place controls over the final text,
equation, table row, source line or browser PDF controls.

Remove redundant bottom padding and overlapping absolute positioning after
the replacement is in place. Do not artificially stretch short prose or enlarge
cards merely to fill the screen. Reveal useful neighboring content when it exists.
Avoid duplicating the same progress/status information above and below the paper.

At 1366 x 768, target one compact action row of approximately 40-48px. On narrow
screens or at increased zoom, allow wrapping/overflow rather than clipping or
shrinking text. The last content line must remain fully scrollable above the bar.

## 7. Replace the duplicate Live Render pane with LaTeX Source

Keep rendered reading and live preview in the main manuscript. Repurpose the
auxiliary Live Render destination as **LaTeX Source**, opened before AI Review in the header.

The default source scope is the **active passage**, not an ambiguously labelled
whole file. Display the full relative file path and exact source line range.
If full-file source access already exists, preserve that as a clearly separate
existing action; do not build a new full-file editing subsystem for this task.

- Show literal, selectable/editable LaTeX in a comfortable monospace editor,
  not another rendered copy of the passage and not HTML-encoded markup.
- Reuse the current draft and normal source-save mechanism. Quick Edit, title
  editing and this pane must not create divergent unsaved copies of one block.
- Edits update the main preview while the source editor keeps focus and caret.
- Preserve comments, whitespace, commands, labels, citation keys and exact
  source boundaries; opening the pane must not rewrite anything.
- Support the existing save, Undo and recovery semantics consistently. State
  whether changes are local drafts or saved source.
- Navigating or switching tools must not write a draft into the newly selected
  file/block. Preserve or explicitly recover the draft at its original location.
- Avoid rendering a second active editor for the same draft unless both truly
  share state. Do not silently close the source pane whenever Quick Edit starts.

Syntax highlighting is optional only if existing lightweight infrastructure
supports it. Correct source preservation and responsive typing take priority
over adopting a new editor dependency.

## 8. Give tables real rendering and a distinct identity

### Classification and navigation

- Use **T** for table blocks and **F** for figure blocks.
- Preserve the type indicator when a block is reviewed or needs work; show
  review status separately rather than replacing T/F with a check mark.
- Supply accessible names such as "Table: Interior samples, unreviewed" and
  "Figure: Raw and smoothed values, reviewed."
- Update stepping stones, outline badges, filters and contextual labels
  consistently. Add a Tables filter or clearly split the existing combined
  Figures filter; do not quietly change which content it includes.
- A mixed Eagle/grouped section is still a section, not automatically a figure
  or table. Use meaningful secondary type indicators for contained structures
  without changing grouped block identities.
- Route tables to table/source interactions, not figure-image zoom or figure
  analysis controls.

### Supported reading presentation

Implement a bounded, source-preserving table renderer. The minimum supported
subset is a `table`/`table*` float containing a single `tabular`, with:

- Caption and label retained as metadata, with a readable visible caption
- `l`, `c`, `r` columns and basic `p{...}` paragraph columns
- Cell separators `&` and row separators `\\`
- Horizontal rules such as `\hline`, plus basic booktabs rules
- Basic text formatting, inline math and existing citation/reference rendering
  inside cells

Use semantic HTML table markup with a caption. Do not guess that every first row
is a header; infer headers only from supported structure or use neutral cells.
Preserve the real number/order of rows and cells and respect column alignment.
Keep the table wider than the prose measure where useful, with horizontal
scrolling confined to a labelled table wrapper on small screens.

Use a restrained, publication-like presentation: readable cell spacing, subtle
horizontal rules, no decorative outer card or unnecessary added vertical grid,
and captions close to the data. Use tabular numerals where supported without
changing the source's column alignment. Do not discard explicit source rules,
reformat values or apply zebra striping by default. This is a reading projection,
not a promise to reproduce the compiled PDF's exact typesetting.

Parse separators with awareness of balanced braces, escaped characters, math
and nested environments. Do not split `\&`, a nested math-array row break, or
a command argument into table boundaries using a flat regex.
Search for existing parser helpers and reuse their rules where practical.
Do not invoke TeX compilation or AI for local live table preview.

For unsupported `\multirow`, complex `\multicolumn`, nested tables, custom column
macros, longtable/tabularx variants or malformed drafts, either implement a tested
subset explicitly or show a localized fallback:

**"This table needs source or PDF view."**

Keep its caption and exact source available. Do not fabricate cells, silently drop
rows, or break the surrounding readable paragraphs. Label approximate rendering
honestly; do not claim a complete TeX layout engine.

Add **Show LaTeX** beneath a supported table. Reveal its exact environment while
the rendered table remains visible. Editing should use the existing passage
workflow, retain neighboring prose and preserve review anchors.

Use the real demo table as an acceptance fixture:

| Sample | Raw | Smoothed |
| --- | --- | --- |
| 2 | 2 | 3 |
| 3 | 7 | 4 |
| 4 | 3 | 10/3 |

Its neighboring moving-average figure must remain a figure with F. Do not
change the scientific values to fit the renderer.

## 9. Preserve the successful first iteration

Do not regress:

- Root-title/abstract startup and the local Edit title exercise
- Byte-exact title save/Undo and original source boundaries
- Heading-based included-file navigation and saved Resume destinations
- Recovery drafts, answer revisions, review questions and sentence anchors
- Explicit AI actions and no inference on idle/open/navigation
- Include-aware PDF targets, distinct file/block/document scopes, failed-build
  isolation, late-result protection and return-to-passage behavior
- Readable 18px prose and approximately 15px disclosed source as desktop defaults,
  without overriding browser zoom or existing user preferences

Keep source truth, draft identity, review identity, tool selection and appearance
as separate concerns. Avoid a new state-management framework or parallel workflow
when the existing mechanisms can be extended safely.

## 10. Verification and delivery

First capture the current state; then implement in coherent stages:

1. Navigation/labels and a single tool-selection state
2. Independent appearance preferences and explicit side-panel layout actions
3. Bottom action bar and source-pane integration
4. Table rendering/classification
5. Regression tests, demo/documentation updates and screenshots

Use a disposable demo copy. The normal launcher has an existing cross-instance
cleanup issue: starting another instance can terminate other Cowriter processes.
Do not run competing launchers on a shared environment without isolating that
behavior. Do not quietly expand this UI task into a launcher rewrite.

Run relevant existing tests and add focused regressions that would fail before
these changes. At minimum verify:

| Scenario | Acceptance |
| --- | --- |
| Fresh desktop, 1366 x 768, 100% | Title, complete opening paragraph and Edit title remain visible; primary AI/Citations controls are discoverable; no duplicate rendered pane |
| Reading typography | Serif manuscript, sans-serif controls and monospace source remain distinct; prose measure is bounded; headings retain their semantic hierarchy |
| Integrated evidence | Figures, equations, tables and captions are readable in context without opening a tool; wider content stays within the manuscript pane |
| Optional margin notes, if implemented | Notes never overlap text or tools; narrow layouts expose the same content through keyboard/touch disclosures; source bytes remain unchanged |
| Lower workspace | Available content area is used; footer fits without overlap; final source line/table row remains reachable |
| Appearance | Every restored palette applies outside any focus mode, persists after reload, and leaves source/selection unchanged |
| Layout action | Hide/Restore side panels releases space and restores the previous arrangement and reading anchor |
| AI Review | One top-level action opens review questions/discussion; no AI request fires merely from opening it |
| Context | Existing related-passage lookup and comparison work under the new label, with correct return navigation |
| Tool switching | Unsaved source and answers survive switching among AI Review, Context, Citations, Source and PDF |
| LaTeX Source | Exact active-passage source is shown; typing updates the main preview; save/Undo preserves unrelated file bytes |
| Demo table | All headers/data rows, caption and fraction value are legible; T is distinct from neighboring F |
| Table edge cases | Escaped ampersand, nested braces/math, empty cells and unsupported syntax do not corrupt rows or surrounding prose |
| Review/grouping | T/F labels coexist with review status; Normal/Zoomed/Eagle keep existing source IDs and sentence anchors |
| PDF | Exactly one primary PDF destination; no implicit compile; target and stale/error behavior remain correct |
| Keyboard | Primary actions, menus, source, table disclosure and layout toggle work with visible focus and sensible return focus |
| Narrow/zoomed | Test 700px width and desktop browser zoom at 200%; controls remain reachable and panels/footer do not obscure active content |

Update the current demo instructions and directly related documentation to use
AI Review, Context, LaTeX Source, Workspace View > Appearance, and the new layout action.
Keep historical screenshots identified as historical until replaced.

Deliver the implemented changes, changed-file summary, tests actually executed,
before/after screenshots at matching sizes, and explicit rendering limitations.
Do not call the work complete solely because it builds: inspect the real UI.

## Design inspiration and scope boundaries

Borrow specific interactions, not entire products:

- **[Tufte CSS](https://edwardtufte.github.io/tufte-css/):** the primary reading
  reference for typography, restrained decoration and evidence near its referent;
  not a replacement stylesheet, fixed light theme, or reason to hide controls.
- **VS Code:** a compact, truthful status strip and one shared source editor state.
- **Overleaf:** distinct source, manuscript/PDF and project targets.
- **Typora:** rendered content with exact source disclosed beside it.
- **Academic review workflows:** questions attached to evidence, not an ambiguous
  interview metaphor or an always-running generic chat.

Useful small additions are a passage-scope label in AI Review, a clear unsaved
indicator in Source, and table captions plus type-specific navigation labels.
Do not add autonomous agents, a new paper-search service, a second chat system,
an AI table generator, collaboration infrastructure, or a full TeX engine.
