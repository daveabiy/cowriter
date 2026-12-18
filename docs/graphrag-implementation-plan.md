# Cowriter knowledge graph: implementation plan

**Status: first offline implementation, phases 0–3.** The [feasibility study](graphrag-feasibility.md) records the baseline. The [interactive research example](research-graph.html) remains a fixed-data prototype. The live browser renders a force-directed network from the saved index. The design sections below also describe future work.

![Live network for the four-chapter public demo, showing 40 nodes and the map controls](images/live-knowledge-network.png)

### Live network

1. **Network** starts with up to 24 TeX files per page, adds up to eight cited keys, then fills the remaining space with non-heading passages, prioritizing linked sources. Each view shows at most 40 nodes. File and citation pages count files and keys respectively, not all circles. Select a file or search **Passages** for sources outside the sample.
2. **Trace claim** shows indexed links between retrieved passages and the path to additional candidates. Solid lines show explicit relationships such as inclusion, containment or a reference. Dashed lines are inferred; dotted lines are candidates. Select a circle to inspect direction, provenance and connected sources. Circle size reflects visible neighbors with extra weight for file hubs, not evidential strength. Red flags conflicting notation.
3. **Citations** shows up to 24 keys per page and the most frequent citing files that fit, reporting omitted files. Labels use local first-author and year metadata when available, otherwise the key. Isolated keys have no visible use. File-to-key links record mentions, not support or paper-to-paper citations.

Hover or focus a passage for its full source. Drag circles to rearrange, drag the background to pan, or use the toolbar to switch to a list, fit the map, center the selection or zoom. At distant scales, file and selected labels remain visible. Zoom in or use the list to see the rest.

The [renderer](../cowriter/knowledge-network.js) runs 160 stopped simulation ticks and draws straight SVG edges beneath keyboard-accessible buttons. The [local bundle](../cowriter/knowledge-vendor.min.js) includes D3 Force 3.0.0 and Lucide 0.468.0, bundled with esbuild 0.25.12 and upstream notices. Rendering requires no CDN, model or literature service. Restart an older server and reload the browser for the new queries; existing schema-3 indexes need no rebuild for this layout.

### Argument comparison

The graph docks on the right and can expand to full width. Select a file, **Expand file**, then **Expand section** to page through its passages. Each expansion has one parent and up to 39 children. Headings are grouped by position, not title. A cross-section edge represents an indexed link between members of the two groups. Hover or focus a passage for typeset text and equations, or expand **Exact source**.

From Explain choose **Compare with GraphRAG**, or choose **Argument** in the graph. The first passage is the saved anchor. Leave the question empty to ask the model to propose and answer one question per arm. For a controlled same-question comparison, type a shared question instead. **Preview comparison** is local. Both arms use the same instructions and 4,096-byte source-record ceiling. Passage only uses the anchor alone; GraphRAG adds compatible trace excerpts. The exact outbound payload uses aliases; the file and line mapping stays local. Review the text itself for identifying details.

Each **Generate argument** is a separate confirmed request to the displayed destination. The reader shows provisional interpretations, source roles and a limiting-case check. For two supplied affine estimates of a known target, the browser computes the estimates and absolute errors locally from numeric coefficients. It never executes model code. Results are temporary and are not inserted into the manuscript or added to the index. A preview change requires fresh confirmation. ChatGPT plan usage has no enforced output cap.

### Try the current implementation

Open [the public research folder](../demo/examples/research) as the project. Select **Context > Knowledge graph** or **Project > Knowledge graph**, check `main.tex` and choose **Build knowledge graph**. No index is built on launch. Search for `whenever`, then choose **Trace claim**. Follow the equation reference to Methods and the inferred rationale to the appendix. The nearby table is a candidate, and its figure may reuse the same data. **Open passage** verifies the current saved source; **Back to graph** returns to the trace. **Citations** distinguishes key matching from scientific support.

The equivalent command from the repository root is:

```sh
.venv/bin/python scripts/create_kg.py --project demo/examples/research --root main.tex --offline --json
```

Use the same project directory, relative root and profile in both interfaces. The [CLI](../scripts/create_kg.py) and [browser service](../cowriter/server.py) share the [offline engine](../cowriter/knowledge.py). Private JSON snapshots contain manuscript text under `COWRITER_HOME/knowledge` (default `~/.cowriter/knowledge`). Do not upload them. **Remove index** deletes the selected snapshot only. Refresh reuses a complete unchanged index; changed or partial inputs are reprocessed as a whole. **Rebuild** or `--rebuild` bypasses reuse. CLI build outcomes: 0 complete, 2 partial, 1 failure, 130 interrupted. `--offline` is always in effect.

Static extraction does not execute TeX. Review coverage warnings and check macro-generated references manually. Limits: 512 inputs, 64 levels, 4 MiB per file and 16 MiB total, UTF-8. Stale and ambiguous passages cannot be opened as verified targets. The [browser](../cowriter/knowledge.js) keeps drafts out of requests and pauses navigation until they are saved. [Regression tests](../tests/test_knowledge.py) cover the two demos, cancellation across tabs, failed publication, stale inputs, duplicate keys and quotes, source return and mobile layout.

**Local measurement:** Linux x86-64, Python 3.14.4, synthetic 100-file / 5,000-passage project with repeated short prose. First progress callback 1.3 ms, cold publication 1.44 s, one-file refresh 1.02 s, peak process RSS 62 MiB. Twenty local claim traces including JSON load and freshness checks: median 66 ms, nearest-rank p95 83 ms. This excludes HTTP and rendering. Pages show at most 40 nodes. Polling is limited to visible builds. Idle CPU, larger heterogeneous projects and native desktop parity remain unmeasured. Phases 4–6 are future work.

### Equal-budget retrieval results

**Decision: retain the hybrid for local exploration; do not yet replace Context or Review.** On four fixed selections the hybrid ranked required evidence earlier than keyword search alone at 2,048 bytes. Graph paths alone did not recover unlinked evidence. Neither the graph nor a shared citation establishes scientific support.

Run `.venv/bin/python scripts/evaluate_retrieval.py` from the repository root. The [offline evaluator](../scripts/evaluate_retrieval.py) emits JSON with ordered IDs, source locations, required IDs, missing roles, budget exclusions and actual bytes for 96 packets, including separate prioritized and formula-aware arms. It uses temporary demo copies and one synthetic case. No model, remote metadata or private project is needed.

| Ranking | 1,024 bytes | 2,048 bytes | 4,096 bytes | Caveats at 2,048 | Complete cases at 2,048 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selection alone | 1/11 | 1/11 | 1/11 | 1/4 | 0/4 |
| Context, local similarity | 4/11 | 5/11 | 5/11 | 4/4 | 1/4 |
| Review, Trace evidence | 1/11 | 2/11 | 2/11 | 1/4 | 0/4 |
| Keyword ranking | 5/11 | 7/11 | 10/11 | 3/4 | 1/4 |
| Two-hop paths only | 2/11 | 3/11 | 3/11 | 1/4 | 0/4 |
| Hybrid claim trace | 5/11 | 9/11 | 11/11 | 4/4 | 2/4 |
| Prioritized hybrid | 5/11 | 11/11 | 11/11 | 4/4 | 4/4 |
| Formula-aware hybrid | 5/11 | 11/11 | 11/11 | 4/4 | 4/4 |

**Scoring.** Count required passage IDs, not mentions or links. The research anchor already contains one caveat, so the hybrid recovered 8/10 additional targets at 2,048 bytes, Context 4/10 and Review 1/10. These are equal ceilings, not equal spend. Each ranking starts with the same saved paragraph and uses the same root files. Context runs in Zoomed mode with full matches mapped to passages; Review uses `trace_packets` with a 12,000 native input ceiling and its four-pair limit. The evaluator checks native Review evidence and allowed IDs, then repacks all methods identically. Paths retain only connected non-candidate branches of `check_claim`. Keyword uses the engine's lexical ranker. Each compact UTF-8 JSON array includes IDs, files, line bounds and full text, deduplicated in order. Skip whole passages that do not fit and continue. This compares retrieval, not actual prompts, billed tokens or latency.

| Case | Required evidence | Minimum bytes including selection | Hybrid at 2,048 |
| --- | --- | ---: | --- |
| [Noise claim](../demo/examples/research/sections/results.tex#L25) | Objective, appendix rationale, table, acknowledged uncertainty | 1,971 | All four. Review reached Methods; Context retrieved the figure, not the table. |
| [Peak interpretation](../demo/ch3_Conclusion/main.tex#L4) | Calculation, table, narrower conclusion | 1,957 | Calculation excluded by budget. |
| [Qualified conclusion](../demo/ch3_Conclusion/main.tex#L9) | Calculation, table, missing reference or error model | 1,957 | Table excluded by budget. A lower peak is not evidence of accuracy. |
| Synthetic calibration | Contrary cold-reading result at line 131 after 60 intervening paragraphs | 338 | Found the qualification, but also an unrelated study with the same citation. |

Both peak packets could have fit all required sources. At 2,048 bytes the hybrid missed two targets in packing, whereas Context and Review never proposed six and nine respectively. At 4,096 bytes the hybrid included two table/figure pairs across the four selections. A repeated display receives no extra credit. Context, keyword and hybrid all included the synthetic distractor at every cap. This is exposure to irrelevant evidence, not a measured false-support claim. At 1,024 bytes none of the three public selections could fit all required sources.

The two peak selections share a manuscript and are not independent trials. These examples motivated the graph design; they are not a held-out evaluation. Human verification time, false scientific assertions, question novelty and answer quality remain unmeasured. Follow the [review protocol](scientific-review-evaluation.md) separately for those outcomes.

### Evidence selection and holdouts

The offline `knowledge.select_evidence` function accepts ordered claim-trace candidates and a UTF-8 byte ceiling. It keeps the anchor, protects direct explicit links, then favors new counterevidence, local qualifications and uncovered calculations, assumptions or measurements. These are heuristic cues, not scientific judgments. Exact text is deduplicated within a file and section. A grouped figure is normally omitted when its linked table fits, except when the figure contains a counterevidence cue. A reference does not prove that all data are repeated. The original graph remains available. Returned roles, redundant IDs and over-budget IDs are separate from the measured evidence array. The optional argument comparison uses this selector.

At 2,048 bytes per case, both peak cases now fit and the late qualification remains. Aggregate packet size rose from 5,825 to 6,401 bytes for the two extra hits. At 4,096 bytes, the same 11 targets took 9,682 instead of 11,008 bytes, with zero instead of two table/figure pairs. The shared-citation distractor still appears.

Run `.venv/bin/python scripts/evaluate_retrieval.py --holdout` for 48 separate packets. The [scaling example](../demo/examples/advanced/sections/theory.tex) requires the premise and proof (one passage), the zero-scale boundary and the numerical table. It has one coverage warning: the extractor interprets a literal input inside a verbatim example. The synthetic transit-time case requires an assumption, arithmetic, a table and a contrary winter observation. Neither case was used to design the initial selector. Both informed the new candidate generator, so they are now regression cases, not independent validation.

| Ranking | 1,024 bytes | 2,048 bytes | 4,096 bytes |
| --- | ---: | ---: | ---: |
| Selection alone | 0/7 | 0/7 | 0/7 |
| Context | 2/7 | 2/7 | 2/7 |
| Review | 1/7 | 1/7 | 1/7 |
| Keyword | 2/7 | 5/7 | 6/7 |
| Paths | 1/7 | 1/7 | 1/7 |
| Hybrid | 2/7 | 5/7 | 5/7 |
| Prioritized hybrid | 3/7 | 5/7 | 5/7 |
| Formula-aware hybrid | 5/7 | 7/7 | 7/7 |

The original selector recovered one more passage at the smallest cap. At 2,048 bytes, it retained five targets while using 3,072 instead of 3,244 bytes across both packets. Neither the zero-scale boundary nor the transit calculation reached the original hybrid candidate list, even at the largest budget.

### Formula-aware candidates

Choose **Refresh** on older indexes to update the notation inventory. **Trace claim** uses the candidate generator locally. The evaluator's `formula` arm uses that generator with the same selector and caps as `prioritized`; the earlier arms leave expansion off. The optional GraphRAG argument arm uses those candidates. Standard Explain, Discuss and Review requests are unchanged.

- The index retains case-sensitive math symbols, subscripts, command names and definition sites from the review parser. A nearer section definition shadows an ancestor. Conflicting definitions at the same depth do not establish a binding. An ordinary text match may still appear separately.
- A trace considers up to four notation seeds and adds up to five unlinked formula candidates within the 40-node limit. Same-section mathematical notation or two shared prose terms can surface a calculation. A common unambiguous definition can connect a parent and a child section. Across a direct file include, a shared command and at least two compatible symbols are required for a notation match. No macros are executed or assumed equivalent.
- The scaling proof now leads to the piecewise boundary expression via common notation. The transit calculation matches on same-section prose even though the arithmetic has no named variables. Both are candidates, not evidence of correctness. At 2,048 bytes the two packets contained all seven targets in 3,160 bytes combined. At 1,024 bytes the scaling proof and table did not fit. The shared-citation distractor in the original suite remains unresolved.

On a separate 100-file synthetic workload with 5,000 passages (4,999 with math), publication took 0.68 s and one-file refresh 0.72 s. Twenty local trace calls including snapshot load and freshness checks measured 92 ms median and 116 ms nearest-rank p95, with at most 13 returned nodes. This is not a direct comparison with the earlier prose workload.

For a separate structural check, run `.venv/bin/python scripts/evaluate_retrieval.py --local-file PATH` on a saved TeX file. Only that file is copied to an isolated temporary directory. Output is aggregate counts, not manuscript text, paths or IDs. Each paragraph is an anchor. Targets are distinct other passages with uniquely defined local labels referenced by that anchor. An anchor too large to fit is reported and excluded equally for every ranking. External dependencies are not resolved. This measures local reference retention, not scientific recall.

**First release goal:** A writer opens a manuscript, chooses **Context > Knowledge graph > Build knowledge graph**, and follows a claim to the original passages that explain it. No terminal, package installation, account or internet connection is required for a user already running Cowriter. Building is a deliberate action. Opening a project, visiting Context, searching or asking a question must not trigger a build, a literature search or a model call.

## 1. What the writer experiences

### First build, entirely in the browser

1. Keep the current **Similar passages** workflow. Add **Knowledge graph** beside it in Context, also reachable from the project menu when no passage is selected. Both entry points open the same view and track the same job.
2. Show the project name, proposed main document and whether a saved index exists. Suggest a single unambiguous root containing the selected file. Prefer `main.tex` only when consistent with that scope. If several documents own the file or the project has multiple plausible roots, show their relative paths and require a choice. Remember the last confirmed root per project. Do not silently index the first file in a directory.
3. Before starting, show **Saved files only · On this device · No AI request**. If a draft is open, offer **Build from saved files**, **Save first** through the existing save flow, or **Cancel**. Never save, discard or upload a draft as a side effect. Do not require a clean editor just to read saved sources.
4. **Build knowledge graph** starts a local job. Show the current stage, file count once known, elapsed time and **Cancel**. Keep writing available. Closing the panel only hides progress; returning or reloading reconnects to the same job. A second click or tab attaches to it rather than double-building.
5. Open **Overview** when ready if the writer is still waiting in the graph. Otherwise show a quiet status in Context. Never switch the active passage, steal focus or replace text. Report included files, skipped inputs, unresolved labels and citation coverage. A missing file is a visible gap, not a complete graph with zero findings.
6. The writer can search, follow a link, pin evidence, open a source or return to the map. **Refresh** is explicit after edits. **Rebuild** bypasses cached extraction. **Remove index** deletes generated data only, with a separate decision for authored notes. Keep ordinary Context usable in every state.

| Situation | What the writer sees | Recovery |
| --- | --- | --- |
| No index or no valid root | Build action or a root chooser; explain why the action is unavailable | Choose a saved TeX document or open a project |
| Building or refreshing | Discovering inputs, reading sources, linking, checking or publishing; counts, not an invented percentage | Cancel or leave the panel; keep the previous version readable |
| Ready, complete or partial | Revision, build time, coverage and any missing sources | Explore what's indexed, inspect gaps, fix inputs and refresh |
| Source changed | Earlier snapshot clearly labeled; affected paths marked out of date | Refresh before using affected evidence in an answer |
| Cancelled, interrupted or failed | Concise reason and retry; previous good version still available | Retry without deleting notes or changing source files |
| Project or root switched | Only the new scope's status and saved choice | Ignore late responses from the previous scope; never publish them into the new one |

**Important distinction:** Cowriter's browser interface already has a local Python server. The button asks that server to call a library. It does not execute shell commands in the page. A standalone HTML export is a read-only snapshot; it cannot read a manuscript directory, refresh itself or make a live editor jump.

### First useful journey

Use the [research project](../demo/examples/research/main.tex) as the first release test. The overview shows the article, notation, Methods, Results, appendix and declared bibliography. The writer selects the [Results claim](../demo/examples/research/sections/results.tex#L25) and chooses **Trace claim**.

```mermaid
flowchart LR
    Claim[Results and caveat] -->|references eq:ridge| Model[Methods]
    Model -. parameter and value .-> Why[Appendix rationale]
    Claim -. same section and terms .-> Table[Two observations]
    Figure[Figure caption] -->|references| Table
    Model -->|cites| Paper[Local BibTeX entry]
```

The claim and caveat stay together. The appendix link is inferred, the table is a search match, and the figure displays one of its rows. The paper is a formulation citation, not verified support for the claim. The writer can pin the four core passages and ask Explain why the parameter was chosen, or ask Review whether the evidence justifies "whenever". The numerical slider in the prototype is a hand-written demonstration, not a promise to derive or execute arbitrary equations.

### Visual references

These are captures of the [offline prototype](research-graph.html), not the proposed browser build controls. They show what the writer should be able to explore **after** a build.

**Overview.** Select the main article to see its four inputs and bibliography beside the numbered source. In the generated view, keep this reading order and add coverage and freshness above the map.

![Prototype overview showing the main article linked to notation, Methods, Results, appendix and bibliography](images/prototype-research-overview.png)

**Argument.** Select the claim to see its qualification, inspect the path back to Methods and compare the figure with the table. Move the slider to distinguish the reported cases from a calculated counterexample.

![Prototype argument graph with the selected Results passage and a calculated negative perturbation below the graph](images/prototype-research-argument.png)

## 2. One engine, two entry points

```mermaid
flowchart TD
    Browser[Context: Build knowledge graph] --> API[Local server: validate scope and start job]
    API --> Build[Python build service]
    CLI[Standalone CLI] --> Build
    Build --> Parse[Resolver, review facts and bibliography]
    Parse --> Check[Validate anchors, coverage and source revision]
    Check --> Cache[Private versioned snapshot]
    Cache --> Query[Local QueryEngine]
    Notes[Author decisions and saved paths] --> Query
    Query --> Views[Overview, paths, citations and notation]
    Query --> Preview[Evidence preview]
    Preview -->|Only after approval| AI[Explain, Discuss or AI Review]
```

**Proposed CLI** for advanced users and reproducible tests, from the repository root:

```bash
.venv/bin/python scripts/create_knowledge_graph.py --project demo/examples/research --root main.tex --offline
```

`--root` is relative to `--project`. Offline is the default and the only build mode in the first release. No server needs to be running. Use `--rebuild` to ignore extraction caches, `--json` for machine-readable status and an explicit `--html <output>` for a later optional export. Default output is a compact summary, not manuscript text. Document exit codes for complete, partial, cancelled and failed builds. The browser must see a CLI-built revision in the same profile, project and root without importing a file, and vice versa.

### Implementation boundaries

| Owner | Responsibility | Existing code to reuse or adapt |
| --- | --- | --- |
| Shared Python library | Build from explicit project, root, limits, progress and cancellation inputs. No server imports, mutable project globals, network clients or UI state. | [Root resolver](../cowriter/parser/resolver.py#L150), [review index](../cowriter/thesis_review.py#L45), [facts and links](../cowriter/manuscript_review.py#L167) |
| Snapshot store | Project/root identity, immutable revisions, writer lock, atomic publication, freshness, cleanup and separate decisions | [Project identity](../cowriter/server.py#L469); extract shared identity logic without starting the server from the CLI |
| QueryEngine | Local intents, lexical and exact indexes, bounded graph paths, grouping, omissions and evidence packets | [Claim trace](../cowriter/thesis_review.py#L216), [Explain grounding](../cowriter/explanation.py#L149) |
| CLI and local server | Thin adapters around the same build and query operations. The server owns authorization, job lifecycle and request validation. | [Project graph](../cowriter/server.py#L6603), [document scope](../cowriter/server.py#L473), [background job pattern](../cowriter/server.py#L7335) |
| Browser | Controls, progress, views, keyboard list, selection and navigation. Preserve the existing search and editor history. | [Context search](../cowriter/calm.js#L276), [source jump](../cowriter/index.html#L7772), [Explain reader](../cowriter/explanation.js) |

### Proposed browser contract

Keep `/api/project/graph` compatible. Use the existing authenticated local request helpers and existing desktop route policy. New operations below use the prefix `/api/knowledge`. Every request is checked against the active project and selected root. The server resolves files within that project; the client never supplies an absolute path, command, output directory, provider setting or arbitrary query language.

| Operation | Input | Result |
| --- | --- | --- |
| `GET /status` | Project identity and optional relative root | Root choices, active job, published revision, coverage, freshness and available actions. Metadata only; never builds. |
| `POST /build` | Project identity, confirmed root and `build`, `refresh` or `rebuild` | `202` and job ID, or the matching current job. An unchanged refresh may return the current revision immediately. |
| `GET /jobs/{id}` | Project/root-bound job ID | State, phase, completed and total files if known, warnings, terminal revision or recoverable error |
| `POST /jobs/{id}/cancel` | Matching job and scope | Acknowledge cancellation; distinguish requested, stopped and already published |
| `POST /query` | Root, revision, intent, optional anchor, terms, filters, pins, exclusions and budget | Bounded nodes, paths and source aliases with reasons, coverage, omissions and continuation cursor |
| `POST /locate` | Root, revision and source ID | Verified current file, block and subspan, or stale, ambiguous, missing or preview-only status |
| `POST /remove` | Root, expected revision and explicit confirmation | Remove only the generated index for this root; refuse while publication is active |

Start with polling while visible, about once per second during a build. Stop on terminal state, panel close or scope change. On reopen, request status once. Do not poll or run a layout loop while idle. Use accessible status announcements for phase changes, not for every file. Treat cancelling a fetch and cancelling server work as separate operations.

### Consistency and recovery

- Capture the canonical project, root, profile, input limits and job identity at submission. Never read a newly selected global project midway through a build. A project switch detaches the UI; isolate any finishing job in its original scope. Protect publication across CLI and browser processes with a per-scope lock. A competing process can report busy and reload the published revision when available.
- Discover reachable files from the selected root, including repeated include contexts, macro definitions and declared bibliographies. Check containment before every read, including indirect includes and symlinks. Record missing files, cycles, unsupported commands, encoding failures and size limits. No raw TeX execution. Do not scan sibling projects for evidence.
- Capture saved source fingerprints, parser version and graph schema. Recheck inputs and include membership before publishing. If the manuscript changed during indexing, keep the previous revision, mark the attempt outdated and offer refresh. A readable root with unresolved includes may yield a labeled partial snapshot; an unreadable root or invalid graph must not replace a good one.
- Write a temporary revision in private profile storage, validate node IDs, edge endpoints, quotes and coverage, then atomically switch the current revision. Keep long work outside [state transactions](../cowriter/server.py#L457). Check cancellation between files and phases and immediately before publication. Clean interrupted work on the next start. A parse failure, disk-full error or cancelled refresh must leave existing data usable.
- Initially rebuild the reachable graph on explicit refresh, reusing unchanged file extraction only where safe. Mark changed files on successful saves; check external changes on open, refresh, locate and evidence preview. Recompute affected cross-file links for label, bibliography, macro or include changes. A changed scope can invalidate an unchanged paragraph. Fall back to a full rebuild when dependencies are uncertain.

## 3. What gets indexed and queried

Start with inspectable, versioned JSON and in-memory adjacency maps. Use SQLite FTS5 in memory for prose ranking when available, with existing local text search as fallback. Keep exact, case-sensitive symbol, key and label indexes separate. Defer persistent SQLite until a larger benchmark shows that reloading or refreshing snapshots is a bottleneck. No graph database, embedding service or LlamaIndex dependency is required for the first release.

| Record | Minimum contract |
| --- | --- |
| Manifest | Schema and extractor versions, project/root identity, source revision, reachable inputs, fingerprints, missing/skipped counts and diagnostics |
| Source | Logical ID, occurrence ID, relative file, include context, heading chain, block ID, line and character offsets, exact quote and hash. Do not use line numbers alone as identity. |
| Node | Type, label, source IDs, typed properties and scope. A symbol occurrence, a definition and a numerical assignment are different records. |
| Edge | Subject, verb, object, supporting spans, original extractor and direction, basis, review state and freshness. Suppress self-evidence, not distinct relationships between the same endpoints. |
| Writer data | Decisions to accept, qualify or reject a relationship, notes, open questions and saved paths with the reviewed source hashes. Store separately from disposable indexes. |

**Retrieval rule:** start from the saved selection and explicit pins, follow exact links, then add bounded lexical candidates. Begin with two hops, cap fan-out per relation and deduplicate repeated spans and evidence families. Return the actual path, reason and uncertainty for each source. Give caveats and contrary evidence a reserved place. If required sources or pins cannot fit the budget, ask the writer to narrow scope rather than silently dropping them.

| Intent | Writer's question | Expected output |
| --- | --- | --- |
| `overview` | What does each chapter contribute? | Stable reading order, coverage, disconnected chapters, author thesis statement and links to the underlying passages |
| `check_claim` | What was actually tested? | Claim plus qualification, methods and conditions, rationale, comparison, shared displays and missing evidence |
| `trace_symbol` | Where is this defined and used? | Raw notation, scoped definitions, macro origin, values, uses and competing interpretations. Do not merge a variable with its estimate. |
| `impact` | What needs checking if this changes? | Reverse dependencies grouped by direct use and proposed downstream effect, never automatic edits |
| `citation_audit` | Which references are mentioned or available? | Sites by key, declared entries, missing, ambiguous, duplicate, uncited and unchecked counts. Separate `\nocite` and suggested prose mentions. |
| `find_evidence` | Which passages should I send to Explain? | Ranked matches and reasons, selected and excluded sources, omissions and estimated request size |

**Navigation:** preserve the prototype's colored node types, explicit solid links, proposed dashed links and numbered source preview. Add text labels and a list alternative. Start with chapters, not every token. On a narrow screen, switch between list/map and source detail instead of squeezing them side by side. Preserve selection, viewport, filters and keyboard focus on return. Resolve the current quote uniquely in scope, protect pending edits, then call `jumpToThesisBlock` with verified data. Show a read-only preview for targets outside the editor's file list. A stale or ambiguous quote must never lead to a guessed jump.

**AI boundary:** Context, Explain, Discuss and Review consume the same evidence IDs with different ranking priorities. An evidence preview freezes project, root, revision, question, source hashes, model and destination. Recheck them before generation and invalidate changed previews. Keep explicit aliases, quotations and deductions distinct. The input estimate is not a billed token count. Without an index, existing tools continue working and may offer a build, never silently start one.

**Literature boundary:** local citation coverage ships first. Later, an explicit **Find papers** action previews the approved DOI or search terms and destination. OpenAlex results are candidates; Crossref needs separate consent. Distinguish metadata, an accessible copy, a checked passage and its evidential role. Preview any bibliography change for manual approval. Never count a citation, popularity score or AI note as independent support.

## 4. Delivery sequence and acceptance

Ship the browser action with the first usable indexer. The CLI alone is an engineering checkpoint, not the first user release. Each step below ends in an independently testable result.

| Step | Work | Exit test |
| --- | --- | --- |
| 0. Freeze the baseline | Record current retrieval on public demo copies and small synthetic cases. Define expected spans and unsupported conclusions before tuning. | Reproduce the [study](graphrag-feasibility.md) and distinguish review nodes from parser blocks. |
| 1. Shared offline builder | Correct or bypass the empty `all_files` inventory, preserve order and occurrence scope, add exact citation and label spans, remove self-matches, build a versioned snapshot and CLI. | Both demo roots reach five TeX files each. The research root has one matched citation key, no missing or uncited entries and no claim of external support. Repeated builds give identical logical content. |
| 2. Browser build and recovery | Add root selection, status, build, progress, cancellation, refresh, removal and a basic overview/list. Use the same engine and profile as the CLI. | A first-time writer completes a build without a terminal. Browser and CLI see the same revision. Test reload, two tabs, cancellation, root switch, failure, retry and dirty drafts. |
| 3. First release: trace a claim | Deliver `check_claim`, `citation_audit`, path display, source preview, editor jump and return. Keep current similarity search intact. | Research claim reaches Methods, appendix and table with the caveat retained and figure grouped. The [four-chapter demo](thesis-map-plan.md) shows all chapters and the peak change from 7 to 4 without asserting greater accuracy. |
| 4. Notation and research memory | Add scoped macro and symbol tracking, `impact`, writer-reviewed edges, saved paths, notes and revision-aware refresh. | Distinguish overloaded symbols, unsupported macros and changed assumptions. Rebuilding preserves decisions and marks affected ones for recheck. |
| 5. Shared AI evidence | Integrate opt-in Context pins with Explain, Discuss and Review. Test the exact outgoing evidence with a mock transport. | Same source IDs across views, no stale previews, no silent omissions or provider calls. Compare against current retrieval under equal budgets. |
| 6. Optional research extensions | Add consent-based literature discovery, private HTML export and larger-scale retrieval experiments only after the first release is useful. | Simulated metadata failures never alter sources. Exports show a content preview, omit private paths and load offline. Adopt additional retrieval dependencies only on measured gains. |

### Test and release gates

- **Correctness:** include a missing input, a cycle, repeated includes, duplicate quotes and keys, an uncited item, an unrelated root, a disconnected chapter and a late qualifying passage. No wrong source jumps. Incomplete scope must never be reported as complete. Verify the original TeX and BibTeX bytes are unchanged after building, refreshing, cancelling and removing.
- **Experience:** test a first build, source round trip, restore after reload and return to a dirty draft with keyboard, desktop and mobile Chromium. Use temporary profiles and copied demos. Check status, selection, scroll, caret, focus and no horizontal overflow. Keep browser tests separate from any future native desktop validation.
- **Privacy:** block outbound connections during build, local queries, preview and navigation. Assert zero provider, metadata or CDN requests. Test unauthorized scope changes, stale jobs, duplicate submissions, cache deletion and no absolute paths or private text in diagnostics.
- **Performance:** record baseline machine, fixture size, cold build, one-file refresh, warm query median and p95, memory, idle CPU and visible nodes. Start with a synthetic 100-file, 5,000-block project. Provisional targets: first progress within one second, warm local query p95 below 300 ms, at most 40 visible nodes before expansion and no idle polling. Publish measured results before setting build-time guarantees.
- **Scientific utility:** compare selection only, current trace, keyword search, graph paths and the hybrid under equal budgets. Record required-source recall, caveat retention, false support, duplicate evidence and time to verify. Compare review prompts separately with identical evidence using the [review protocol](scientific-review-evaluation.md). No live inference is needed for retrieval acceptance.

### Frozen mathematical retrieval audit

**Decision: hold AI integration.** Run `.venv/bin/python scripts/evaluate_math.py` for the [fixed synthetic challenge](../scripts/evaluate_math.py). Six anchors across five new sections cover parent and child meanings, case, subscripts, a within-section redefinition, ambiguous definitions and an inherited Greek symbol. The expected and incompatible passages were specified before scoring. The graph and review parser were not tuned during this evaluation. These are authored controls, not independent human ratings.

| Ranking | Required passages recovered | Incompatible passages included (of 15) |
| --- | ---: | ---: |
| Context | 3/6 | 1 |
| Review | 4/6 | 1 |
| Keyword | 4/6 | 6 |
| Prioritized hybrid | 6/6 | 6 |
| Formula-aware hybrid | 6/6 | 6 |

Counts were the same at 1,024, 2,048 and 4,096 bytes. The six required passages comprise five definitions and one calculation. The ambiguous anchor has no required source. An incompatible passage in the packet is exposure, not necessarily a claimed binding. For the formula-aware arm, four of five direct notation links went to expected passages and one linked the wrong meaning. The second clock reintroduced a symbol with `let ... be` inside the same section. The trace linked to the earlier clock's definition even though the packet contained the correct passage. This also occurred without formula expansion. Do not pool repeated budgets as independent trials.

For an aggregate-only local audit, pass a directory as the sole argument. The evaluator copies direct, non-symlink TeX files under anonymous names into one temporary document and blocks network connections. It does not reproduce original inclusion order, external dependencies or the full document's scope. It independently scans literal references and simple definition phrases in saved passage spans. It scores uniquely resolved other passages and flags competing definitions in other scopes. Complex TeX and implicit redefinitions may escape these checks. A lack of competing definitions or direct links does not establish correctness. Check oversized anchors, warnings, candidate misses, suppressed duplicates and budget exclusions separately. The last three count distinct source IDs, since reference and definition targets may overlap.

### Position-aware retrieval

The frozen table above is historical. Refresh older snapshots to build schema 3. Within the nearest applicable heading, the parser checks the source line and math offset at each use. Explicit `let ... be`, `now denotes`, `now means`, `now represents` and `is redefined as` declarations start a new binding. Multiple ordinary definitions remain ambiguous. A later declaration does not retroactively change an earlier equation. Conflicting bindings block inferred formula matches. The prioritized selector reports incompatible suggestions separately and omits them, while explicit references remain available for comparison.

Prioritized packets keep the anchor intact. For secondary mathematical passages the selector tries a contiguous source excerpt covering the math, labels and detected qualifications. It includes absolute character offsets (zero-based, end exclusive in normalized saved text) and one-based line bounds only when the new record costs fewer UTF-8 bytes. Comments and macro definitions trigger full-text fallback. This heuristic cannot guarantee that every scientific condition has been recognized.

On the same six control anchors, the formula-aware arm retained 6/6 required passages, matched 5/5 direct links and included no labeled incompatible passages at each cap. These are now regression cases, not an independent estimate of error. The excerpt test separately checks exact source slices, a retained qualification and a 650-byte packet that otherwise fits only the anchor.

**Next evaluation:** independently annotate new cases with local rebinding, ambiguous notation and conditions outside the equation sentence. Compare excerpt meaning as well as passage IDs before enabling automatic AI integration.