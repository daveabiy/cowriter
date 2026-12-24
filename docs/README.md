# Cowriter Detailed Guide & Reference

[← Back to main README](../README.md)

This guide covers full installation options, step-by-step AI backend setup, command-line tools, Overleaf sync, configuration, privacy, and troubleshooting.

---

## Contents

- [Worked Explain example: Options 2 and 4](#worked-explain-example-options-2-and-4)
- [Workspace and demo](#workspace-and-demo)
- [Installation Options](#installation-options)
- [Choose & Set Up an AI Backend](#choose--set-up-an-ai-backend)
- [Configuration Reference](#configuration-reference)
- [Troubleshooting](#troubleshooting)
- [System Architecture](#system-architecture)
- [Standalone LaTeX Parser & CLI](#standalone-latex-parser--cli)
- [Literature & Citation Engine](#literature--citation-engine)
- [Overleaf Git Sync](#overleaf-git-sync)
- [Privacy, Security & Backups](#privacy-security--backups)
- [Running the Test Suite](#running-the-test-suite)

---

## Worked Explain example: Fresnel propagation

Open [the public scalar Fresnel discussion](example/fresnel-scalar-explanation.tex)
and [the appendix properties](example/appendix_theory.tex) in Explain. Ask:
**Which assumptions distinguish fixed-polarisation scalar reduction, monochromaticity,
and paraxial Fresnel propagation? Which result establishes linearity and invertibility?**

Keep the answer in the selected public passage. The example is illustrative and does
not replace the underlying theory or experimental validation.

## Workspace and demo

The [illustrated demo guide](../demo/README.md) includes navigation, layouts, themes, source editing, citations, figures, Review, Explain, Discuss, the knowledge graph and PDF compilation. It includes a moving-average exercise and links to the advanced LaTeX and research examples. The [screenshot catalogue](../demo/README.md#screenshot-catalogue) shows the captured interface, and the [verification report](../demo/VERIFICATION.md) records the limits of testing.

In the desktop-width **Research workspace**, the explorer sits beside the manuscript and passage guide. Use the bottom bar for layout, palette, paragraph navigation and operational panels. The **•••** button reveals passage editing controls. **Classic** exposes the expanded controls. See [Workspace 2.0](workspace-v2.md) for voice, History and panel details.

![Research workspace in Scholar Midnight](../demo/figures/palette-scholar-midnight.jpg)

## Installation Options

Cowriter's core server and LaTeX parser use only the Python standard library (tested on Python 3.12). A TeX Live install (`pdflatex` and `bibtex`) is needed for PDF and compiled figure previews.

Inline procedural/vector figure previews also require Poppler's `pdftoppm`
(`poppler-utils` on Debian/Ubuntu). They compile locally without an AI request;
ordinary raster images display directly. Images fill the main reading column,
with captions directly below at every screen size. No caption gutter is reserved.
**Inspect figure** or clicking the image enables zoom and pan without moving
the caption. Use **Zoom out**, **Zoom in**, **200%**, and **Fit**; drag or use
arrow keys to pan, and Ctrl+wheel to zoom about the pointer. Ordinary wheel
scrolling still scrolls the manuscript. **Open Figure Studio** opens the larger
split view; Escape returns focus and reading position to the same figure and panel.
Panel buttons use manuscript descriptions when available, otherwise filenames.
These controls do not depend on AI analysis. Source remains unchanged.
After backend updates, restart Cowriter as well as refreshing the browser.
If a preview reports that the running server lacks the endpoint, it is an
outdated server, not a LaTeX compilation error. Install any reported missing
dependency, then use **Refresh preview**.

### Option A: Conda / Mamba (includes optional voice tools)

```bash
git clone https://github.com/daveabiy/cowriter.git
cd cowriter

mamba env create -f environment.yml
mamba activate refiner

COWRITER_PROJECT=$PWD/demo ./run.sh --fg
```

Open **`http://127.0.0.1:8765`** in your browser. This environment also installs the optional voice features (`faster-whisper` for dictation, `piper-tts` for read-aloud).

`./run.sh` without `--fg` starts the server in the background; stop it with `./run.sh --stop`. If port `8765` is busy, it tries the next five ports and prints the one it chose.

The [bundled quickstart manuscript](../demo/README.md) opens on the rendered title
and abstract in `demo/main.tex`. **Edit title → Done** saves an exact-span edit;
**Undo** restores the preceding editing session. **PDF** opens controls
without compiling. Choose **Active block** for a draft preview, **Current file**
for the saved file with its own or inherited preamble, or **Full document / chapter**
to follow the include ancestry to its root. Check the editing and compilation
paths, then choose **Compile PDF**. File/document builds exclude unsaved drafts.
**Close PDF** restores your passage and scroll position. Failed builds do not
display an older PDF as their result; the manuscript preview stays usable without TeX.
Cowriter converts required EPS images in its build cache using Ghostscript
(`gs` or `libgs`), without enabling LaTeX shell escape (up to 16 images per build).

For documents in a subdirectory, previews and repairs also search beside the selected document for local classes, inputs, figures and bibliography files; the project root remains the first search location.

In Tools → LaTeX Diagnostics, review a validated repair's diff before applying it. Cowriter retains per-project backups from before the first and latest approved isolated repairs. The restore controls can restore the latest repair's files or all AI-repaired project files; they refuse to overwrite files edited since the repair or last restore. Quick AI suggestions are placed in the draft for review rather than applied automatically; manually saved drafts do not create these repair restore points.

The document tabs and activity rail provide **Review**, **Context**, **References**, **PDF**, and **Tools**. In Research workspace, use **•••** to reveal passage controls.
Click an active tool again to close its right-hand panel; click a different tool
to switch directly. Find passage-linked **Notes** beside **LaTeX**, **PDF**, and
**AI Review** above the manuscript, including in Focus mode.
Closing a panel retains unsaved drafts.
**LaTeX** edits the exact active passage, sharing **Edit**'s draft
and save/recovery behavior. **Show in Live Render** highlights the sentence at
the source caret. In Live Render, select text and choose **Go to LaTeX**, or
focus a sentence and press **Alt+Enter**, to select its source.
**Show passage in PDF** compiles the saved file or, for unsaved edits, a PDF
preview of just the draft block. Return from PDF with **Go to LaTeX** or
**Go to Live Render**. These buttons link the active passage, not arbitrary
positions clicked inside the PDF.

**Explain a saved passage.** Choose **AI Review → Explain this passage**, or choose **Explain with this passage** on a Context result. The inspector opens beside your text. In Section view, expand **Topic map → Contains subsections** to select the methods you want to compare. Include up to three related passages and four saved review questions. **Find Context matches** searches locally: overlap suggests comparison, not scientific support. Explain restricts cross-file evidence to the connected document; if ownership is ambiguous, it stays in the selected file. No review answers or unsaved edits are sent.

Choose a depth and optionally ask a question. **Preview request** shows typeset source excerpts, exact TeX, provider, model and host before **Generate**. Supported connections are local-compatible endpoints (which may themselves be remote), signed-in OpenRouter and usage-authorized ChatGPT sign-in. ChatGPT uses your plan, with no enforced output-token cap. Previewing is not a model call. Inspect any excerpt truncation before generating a comparison.

Preview reports a conservative input-size estimate, output reservation, index coverage and omissions, not actual usage or credits. **Open saved explanation** reuses a matching completed result without inference. Click a numbered citation to inspect the saved excerpt; **Open in manuscript** requires a current, verified source. Unknown citations are not links.

Open **Library** to reread a result offline. A follow-up uses the same evidence and review questions, plus a bounded excerpt from the previous answer. Choose **Current passage** to change the selection. Changed or unresolved evidence blocks follow-ups without deleting the original. Copy or export Markdown with provenance, or **Return** to the originating tool. Cancellation stops local waiting, not necessarily provider billing. Model-generated explanations are not verified findings.

The library is an additive `explanations` field in the private per-project review state, not in the LaTeX project. No migration is required. Back up the project state before downgrading; removing an installer or rolling back code is not a library backup.

**View → Appearance** offers Follow Light/Dark,
White, Black, Forest, Midnight and Parchment; selection persists independently
of **View → Layout → Hide/Restore side panels** (Alt+Z).

**View → Reading size** offers **Section**, **Passage**, and **Paragraph**.
Independently, **View → Layout → Two-pane** puts the next block alongside the
active block. Use **Choose block** to pin a read-only reference from any project
file, or **Follow next block** to resume sequential reading. The left pane
retains its normal edit and save controls. On narrow workspaces, the reference
stacks underneath it. Pins are kept while navigating in the current project,
not across project switches or reloads. **Restart** is a separate toolbar button.

Tables have **T** indicators and their own filter; figures retain **F**. The reading
projection supports common `tabular` and `tabularx` tables, standard columns, selected merged cells, captions, rules and inline math. Unsupported structures, custom column types and malformed drafts show a source/PDF fallback. **Show LaTeX** preserves the exact environment.
The [Tufte CSS](https://edwardtufte.github.io/tufte-css/) inspiration is limited to
reading typography and integrated evidence; no external stylesheet or fonts are
required.

Selecting a sentence or question marker opens a reading margin without closing
AI Review, LaTeX, or another open tool. The margin shares the manuscript's
scroll and appears below the sentence when space is tight. Figures and captions
stay in the main column. Select a marker to read its questions, choose **Answer**, then **Save answer**;
the saved answer folds under the question without changing the manuscript.
On desktop, drag the divider next to an open tool to adjust the manuscript width.
You can also focus it with Tab and use Left or Right. Double-click or press Enter
on the divider to restore the default. Cowriter remembers the split in your browser.
If AI Review already shows the answer editor, **Answer** focuses it instead of
opening a second copy. Switching tools retains the recovery draft.
**AI Review** opens with **Review questions**. Choose a built-in perspective or
select **Personalized** next to **Editor**, write what you want Cowriter to ask
about, and select **Generate personalized questions**. Cowriter sends your
prompt and passage context to the backend and model selected in **Models &
Activity**, including a configured vLLM server. Generated questions are added to
the existing question bank. Select an unmarked sentence for **Ask about this
sentence**.

Select **Project review** beside **Reviewed today** to browse saved questions
grouped by source file, with section and line locations. **Σ Questions** opens
the same list scoped to the current passage. Filter by scope or status, or
open a question's source in AI Review. Browsing does not use a model. The
toolbar count tracks saved cross-passage questions, not daily review progress.

![Project review with a question grouped under its source file](images/current-project-review.png)

### Scientific-writing skills

In **AI Review**, choose **Scientific writing skill** to use a bounded, advisory
route: planning, evidence, scientific review, explanation, editing, figures and
tables, or abstracts and communication. **Preview local request** estimates the
selected context without calling a provider. **Run skill** sends the preview
only after the normal provider confirmation and never persists proposed edits.
The research-integrity policy is applied as a shared guardrail rather than a
claim of automatic plagiarism or authorship detection.

For a targeted scientific review, select a sentence in a saved paragraph and
choose **Trace evidence** in the reading margin. Cowriter checks a small set of
related excerpts using your configured local endpoint, OpenRouter, or ChatGPT sign-in.
It saves at most one question in **Project review**, with a collapsed evidence
trail beside the sentence. Relationships are inferred, not proof of scientific
dependence. If the selected excerpts do not support a question, none is saved.

**Question tone** changes the framing, not the saved question or its evidence.
Neutral, Direct, Supportive, and Socratic work without a model call. **Custom
prompt… → Apply tone** sends only the instructions you enter and asks the model
to select the closest framing. Do not include manuscript excerpts in that field.

In **Project review**, record an answer with its scope and confirm, reject,
or correct the proposed relationship. A correction records your relationship
type and scope without changing the linked passages, and keeps prior decisions
and answers in **Decision history**. An answer is not manuscript verification.
If an evidence paragraph moves but can be uniquely located in the same heading
scope, its link follows it. If reviewed evidence changes or becomes ambiguous,
the old trace shows **Needs recheck** and retains its answer. Select the current
sentence and trace it again; old answers are not applied automatically to new
evidence. Symbol definitions found in the LaTeX are matched within the formula's
section or an enclosing section, not by symbol spelling across the project.

**Generation options** is optional: only **Generate questions** sends evidence
excerpts. Cross-passage questions keep both source links, and the author can
confirm or reject proposed relationships. Cross-passage generation and **Trace
evidence** work with a local OpenAI-compatible endpoint (such as Ollama or vLLM),
OpenRouter, or **Continue with ChatGPT**. On ChatGPT, confirm before sending
saved excerpts using your plan. Cowriter still limits input, calls, and saved
questions, but ChatGPT sign-in does not enforce an output-token cap. Custom
trace tone still requires a local endpoint or OpenRouter. The VS Code bridge
does not support cross-passage generation. Cowriter does not switch providers.
The run compares related claims, assumptions, and parameter choices in saved
LaTeX, including nested literal `\input`, `\include`, and `\subfile` targets.
Duplicate labels do not resolve to a unique passage, and Cowriter does not run
TeX to expand custom macros. If an include is missing or a file is unreadable,
the run reports partial coverage and skips reference-based comparisons. A shared
reference or a different parameter value only proposes a comparison; it does
not establish scientific support or a contradiction.
Project review allows up to 96,000 estimated input and 16,000 reserved output
tokens per run for the local endpoint, versus 32,000 and 7,200 for OpenRouter.
The default per-request context ceilings are 16,384 and 8,192 respectively.
Set `COWRITER_THESIS_REVIEW_CONTEXT_TOKENS` to your server's actual context
window if it is smaller. Passage review is unchanged.
See the [Phase 4 evaluation protocol](scientific-review-evaluation.md) for a
controlled comparison of passage questions and evidence tracing.

To share saved review questions, open **Project review → Share questions with
Git → Export now**. Cowriter writes `cowriter-questions.json` in the LaTeX
project root with questions, saved answers, and relative source locations.
**Enable auto-export** to refresh it when questions are generated or answers
are saved. Review the diff before committing and pushing, especially on a
public remote. Disabling auto-export leaves the existing file in place.
This one-way snapshot does not import questions from Git, sync review state,
or serve as input to the Phase 4 evaluator.

For a Figure block, choose **Inspect figure → Figure & caption review**, or
**Figure review** below the caption, to open **Tools → Figures** without
calling a model. Select **Analyze Figure & Caption** to get clarifying
questions, caption checks, and suggestions for connecting the figure to the
prose. Cowriter labels text-only results when the image was not sent.

This prototype places local questions only when their saved quote matches uniquely.
Insertions before the quote do not change its identity. Missing or ambiguous targets
are labelled **Passage changed**, rather than attached by guessed sentence numbers.
Reattachment controls and section-heading/document-overview placement are deferred;
section and thesis questions remain explicitly scoped in AI Review.
On narrow screens or with side panels hidden, the active note appears directly
after its sentence. Clicking the same marker or **Close** hides it.
Use **Previous** or **Next** above the manuscript, or open **Block N of M**
for a direct jump. **Passage details** shows the reading estimate and opens
neighboring previews on request. To suppress previews entirely, use
**View → Layout**. The upper navigation and bottom action bar stay
aligned with the manuscript as it shifts.

The passage toolbar offers **Read**, **Edit**, **AI Review**, **Grammar**,
**Tasks**, and **Context**. **Add passage** is in the bottom action bar.
Opening Context looks up related passages locally; **Compare with AI** is
separate. The block navigation row shows **Reviewed today** and **Focus
session** beside **Project review**. Click the review count to change its
default target of five blocks.

At the last block, **Next section** becomes available once all blocks in the
current file are marked reviewed. It opens the next file in outline order.
The large arrows in the bottom action bar move between sections in outline
order without waiting for review completion. The smaller chevrons move between passages.

Open **Writing session** in the top bar to choose a small list in
**My Day**. **Planned** (also **Tools → Tasks**) shows all project tasks, with
dated and undated work separate. The **Tasks** and **Planned** badges count
all open project tasks; **My Day** counts open tasks selected for today.
After adding a task, select **View in Planned** to jump directly to it.

![Planned with one open task, a due date, and a passage link](images/current-tasks.png)

On a narrow screen, the same counts and task actions are available.

![Narrow screen showing the task count and a Planned task card](images/current-tasks-narrow.png)

Task **Details** holds small steps, notes,
a due date, and an optional link to the current passage. Checking all steps
doesn't complete the task; use **Complete** when you're done. Completion and
deletion each offer immediate **Undo** and do not change source or review state.

My Day starts fresh at local midnight. Yesterday's unfinished selections appear
as suggestions; they aren't added automatically. Legacy passage tasks are
imported once into project data without changing manuscript files. Chapter
`TODO.md` remains read-only. If a passage link is no longer unambiguous, select
the right manuscript block and use **Details → Link to current passage**.

Your return note, review target settings, opt-in reminders, and browser
recovery remain below My Day. **Turn into a task** prefills a title for you to
review; the note itself stays in browser recovery. Click **Writing session**
again to close it without losing your draft. Review counts show marked content
blocks, not writing completeness. Desktop alerts require browser permission
and enabled reminders; Cowriter must remain open.

Open **focus** from the manuscript (or **Writing session → Focus**)
for an unassigned timer, or choose **Focus on task** from My Day or Planned.
Set writing and break lengths, then start explicitly. The manuscript button
shows the countdown and reopens the timer controls. Pause and resume work
across reloads in the same browser profile.
When writing time ends, choose a break, enter an extension, or finish. The
timer never completes a task for you. If you switch projects, you can keep the
timer with the original project, pause it, or cancel the switch. Timer-end
messages are in-app only and are not replayed after reopening the page.

![A focus started for a task, with the countdown beside manuscript navigation](images/current-focus.png)

Use a task's **Schedule session** to save a one-off appointment separately from
its due date. Choose a date, local start time, and duration. The preview shows
the time zone and end time and asks you to choose an offset if a clock time
occurs twice. **Download calendar event** saves the schedule and exports an
`.ics` file for manual import; it does not connect to a calendar. Re-exporting
the same saved session keeps its event ID, though calendar apps handle
reimports differently. Notes, the relative passage filename, and the calendar
reminder are excluded unless you opt in for that export.

![Calendar preview showing local start, time zone and the download button](images/current-calendar.png)

The same panel can install a named Python package with pip after explicit confirmation. Cowriter must itself be running in the desired virtualenv or active Conda environment; system-wide installs are not available in the interface. Python packages and TeX packages are distinct.

#### Dependencies by feature

| Use case | Software / packages | Notes |
| :--- | :--- | :--- |
| Core Studio | Python 3.12+ from a venv or Conda | Standard library |
| Launcher | Bash | Prints the active local URL |
| PDF and isolated repair | TeX Live, BibTeX, and functioning Linux bubblewrap namespaces | Install XeLaTeX, LuaLaTeX, or Biber when the manuscript needs them |
| EPS conversion | Ghostscript (executable or library) and bubblewrap | PDF figures need no EPS conversion |
| Procedural/vector figure previews | PDF prerequisites plus Poppler (`pdftoppm`) | Compiled locally for visible manuscript figures |
| Experimental ChatGPT sign-in | `cryptography` and provider authorization | Check eligibility separately |
| Other AI backends | A provider credential, authorized VS Code bridge, or compatible inference endpoint | Core editing can continue without AI |
| Voice transcription | `faster-whisper` and a transcription model | Optional |
| Read-aloud | `piper-tts` and voice files | Optional |
| Test suite | `pytest` plus the tools for each optional feature | CI reports skips |


> **Tip:** To keep `refiner` lightweight on machines that do not host local models, leave `vllm` uninstalled in `refiner` and point `VLLM_PYTHON` in `.env` to a separate GPU environment that has `vllm`.

### Option B: Pure Python Standard Library (`venv`)

Use Python 3.12 or newer. The example uses `python3.12`; substitute `python3`
only if `python3 --version` reports a supported version.

```bash
python3.12 -m venv .venv &&
source .venv/bin/activate &&
export COWRITER_PROJECT=/path/to/your/thesis &&
PYTHONPATH=cowriter python3 cowriter/server.py --port 8765
```

Activate the existing environment with `source .venv/bin/activate` and verify
it with `python -c "import sys; print(sys.executable)"`. Diagnose the demo before
launch with `python -m cowriter.doctor --project demo`. Doctor checks the active
environment and local tools. It leaves project files alone and only attempts
a loopback inference connection when asked with `--probe-local-ai`.

Linux is the reference environment. WSL2 is a candidate for the Bash workflow,
subject to the Doctor sandbox check. Native Windows and macOS have no verified
launcher and sandbox path here. On Debian/Ubuntu, install the system packages
`python3-venv` for environment creation, and `texlive-latex-recommended`,
`texlive-latex-extra` and `bubblewrap` for the example documents and PDF preview.
Install Ghostscript separately for EPS conversion.

For updates, stop Cowriter, preserve a backup of your manuscript and
`COWRITER_HOME`, and update the code checkout separately. When a stable tag
is available, use `git clone --branch TAG https://github.com/daveabiy/cowriter.git`
with the tag listed by the project.

### Option C: HPC / DESY Maxwell Cluster

On RHEL / Slurm cluster nodes (such as DESY Maxwell), Cowriter detects and loads TeX Live modules automatically:

```bash
module load maxwell mamba
module load maxwell texlive
mamba activate refiner

python --version   # Must be 3.12 or newer before launching Cowriter.
COWRITER_PROJECT=/path/to/your/thesis ./run.sh --fg
```

**Working on a remote machine or login node?** Cowriter listens only on `127.0.0.1`. Forward port `8765` instead of exposing it publicly—either with VS Code's **Ports** panel or via SSH:

```bash
ssh -L 8765:127.0.0.1:8765 user@host
```

Then open **`http://127.0.0.1:8765`** in your local browser.

From outside DESY, including when you start Cowriter in a FastX4 session, you
can ask Cowriter to print a forwarding command through a DESY SSH jump host.
Start Cowriter on the node hosting your project session:

```bash
COWRITER_PROJECT=/path/to/your/thesis ./run.sh --ssh-jump YOUR_DESY_USER@bastion.desy.de
```

Run the printed SSH command in a terminal on your own computer, keep it
running, and open the printed local browser URL. If the printed destination
hostname is unqualified, substitute the node's full hostname. Add
`--share` when you also need direct access from the trusted cluster network.
See [DESY's external access instructions](https://it.desy.de/services/uco/documentation/external_access).

---

## Choose & Set Up an AI Backend

Choose your backend and model in **Model**. Cowriter sends
model-based requests to your selected backend, including a configured vLLM
server. “OpenAI-compatible” describes the API format; it does not mean
requests go to OpenAI. AI Review also links to **Model**.

| Backend | Best for | Cost / Privacy | Setup |
| :--- | :--- | :--- | :--- |
| **OpenRouter** | Easiest laptop setup; access ChatGPT, Claude, Gemini, and more with one key | Pay per use; text is sent to OpenRouter and the model vendor | Create a key at [openrouter.ai](https://openrouter.ai) |
| **Continue with ChatGPT** | Experimental account sign-in | Eligibility unverified; inference sends prompts to OpenAI | `pip install cryptography`, then sign in |
| **GitHub Copilot Bridge** | You already use Copilot inside VS Code | Depends on your GitHub Copilot account and model limits | Install [`bridge/`](../bridge/) in VS Code and click Allow |
| **Local vLLM / Ollama / LM Studio** | Sensitive drafts, or you have a GPU / cluster | Prompts go to the configured endpoint | Point `LLM_BASE_URL` in `.env` at your server |

### OpenRouter (Step by Step)

1. Create an account and API key at [openrouter.ai](https://openrouter.ai) (Keys page; add credit for paid models).
2. Start Cowriter and open the web UI (press `Ctrl+Shift+R` if you just updated Cowriter).
3. Open **Model**.
4. Set *Active LLM Backend* to **OpenRouter**.
5. Click **Log in with OpenRouter**, or paste your key into the password box and click **Save key**.
6. Pick a model from the dropdown (for example `anthropic/claude-sonnet-4`, `openai/gpt-4o`, or `openrouter/auto`).

Headless launch (no UI needed):

```bash
export OPENROUTER_API_KEY=sk-or-v1-...        # takes priority over a saved key
./run.sh --fg --provider openrouter --model anthropic/claude-sonnet-4
```

Your key is stored in `~/.cowriter/<project>-<hash>/state/openrouter_key.json` with owner-only permissions (`0600`) and is never sent back to the browser. Click **Log out** in the same box to delete it. If OAuth login is rejected on a forwarded or non-standard port, paste your key directly—it works the same way.

### Continue with ChatGPT (experimental)

This integration uses an OAuth flow implemented in Cowriter. Provider support for
this application and account eligibility remain unverified. A ChatGPT subscription
and OpenAI API billing are separate. [OpenAI billing documentation](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform)

When this route is enabled, Cowriter sends inference requests to OpenAI and asks
the Responses API for `store:false`. The request flag alone establishes no broader
retention guarantee. This route surfaces authorization and usage-limit errors
instead of switching to a paid API key.

1. Install `cryptography` so Cowriter can verify the ID-token signature: `pip install cryptography`.
2. Open **Model**, select **Continue with ChatGPT**, click **Continue with ChatGPT**, and allow plan usage.
3. Pick a model from the list. Headless launch: `./run.sh --provider chatgpt`.

Credentials live in `~/.config/cowriter/chatgpt/` (override with `COWRITER_CHATGPT_DIR`) with `0700` folder / `0600` file permissions, outside your LaTeX project and Git, and are never sent to the browser, logs, or prompts. **Sign out** revokes the refresh token at OpenAI and clears local tokens.

**Remote host (cluster / VM):** Sign-in redirects to `http://127.0.0.1:<port>/auth/callback` on the machine running your browser. Either:
- forward the callback port: `ssh -L 1455:127.0.0.1:1455 user@host` (the UI displays the exact port and link), then click the button; or
- sign in on your laptop: copy `cowriter/chatgpt_auth.py` and `cowriter/chatgpt_login.py` to your laptop, run `python chatgpt_login.py USER@host`, and run the printed `scp` commands.

*Notes & limits:* The provider documents a flow for eligible open-source local apps.
[OpenAI sign-in documentation](https://developers.openai.com/siwc/token-sharing-open-source)

Temperature and max-token controls are unavailable on this route. Structured
output relies on prompting. Figure analysis requires an image-capable model.
The tests substitute provider responses. A live verification requires an
eligible account to sign in, list models, request a question, and sign out.

### GitHub Copilot Bridge

1. Install and sign in to **GitHub Copilot Chat** in the VS Code host that will
   run the bridge. In Remote WSL, use the WSL window and install the extensions
   on that side so the bridge and Cowriter share loopback and the home directory.
2. Open `bridge/` as a folder in the WSL VS Code window, then press **F5**
   to launch the extension in an Extension Development Host. Keep both windows
   open. For a permanent installation, package the extension as a VSIX and use
   **Extensions → ... → Install from VSIX** in the WSL window.
3. Use **Developer: Show Running Extensions** in the WSL window to verify
   **Cowriter Copilot Bridge** and **GitHub Copilot** run in the WSL host.
   The bridge is separate from Copilot Chat; installing Chat alone does not
   register the Cowriter commands. Use **Cowriter: Show Copilot Bridge Status**
   to see the actual loopback port (8003 by default, higher if busy).
4. When ready, run **Cowriter: Authorize & Test GitHub Copilot Bridge** in
that window and complete sign-in/consent. This command can send a short
live test prompt to the cheapest available supported model; just checking
status refreshes model discovery and sends no prompt.
5. Launch with `./run.sh --fg --copilot`, or choose **GitHub Copilot** in
   **Model**. Cowriter requests a selected model or detected lightweight fallback.
   Model access and usage limits depend on your account. If it is unavailable,
   select a model explicitly after checking your plan.

For Copilot triage, grammar, LaTeX fixes and voice polish, the `auto` routine
setting prefers detected Claude Haiku 3.5/4.5/5.5 models, then GPT-4o mini. If none are
advertised it stops without sending the prompt. This is a fixed preference,
not a live price comparison. `selected` uses your interview model instead.

**If it still shows offline:** A missing command means you should check
installation/enablement under **WSL: Installed**, reload that window, and
inspect **Output → Log (Remote Extension Host)** for activation errors.
Cowriter and the bridge must use the same WSL home: the extension registers
its selected port and private bearer in `~/.cowriter_copilot_bridge.json`.
Do not print, copy or share this file. Connection refused means there is no
listener at the attempted address; compare it with **Show Copilot Bridge Status**.
A 401 means a listener responded but rejected the credentials. Remove stale
`COPILOT_BRIDGE_URL` / `COPILOT_BRIDGE_TOKEN` overrides and use the registered
endpoint. Restart Cowriter if you changed its environment, then **Save & Probe**.
An authenticated empty model list means transport works but no models are
available to the bridge yet; authorize and check the account and organization
policy. A missing selected model is not a network failure: choose an advertised
model. A quota or policy rejection on a prompt is a provider error, not evidence
that a different port or bearer is needed. Ollama remains the local default.

[VS Code remote extension installation](https://code.visualstudio.com/api/advanced-topics/remote-extensions#installing-a-development-version-of-your-extension) ·
[VS Code language model consent](https://code.visualstudio.com/api/extension-guides/ai/language-model)

### Local vLLM, Ollama, or LM Studio

The default is [`qwen3:1.7b`](https://ollama.com/library/qwen3:1.7b) through Ollama on `127.0.0.1:11434`. The quantized download is approximately 1.4 GB and can run on a CPU if sufficient memory is available. Local inference does not incur provider API charges. Cowriter requests non-thinking mode for Qwen3 models on the default Ollama endpoint to keep responses within the output budget. Existing saved model choices and environment overrides are retained. For a smaller download, select `qwen3:0.6b` in Models. If you run Cowriter in WSL2,
run these commands in the same WSL distribution.

#### Set up Ollama on Linux or WSL2

On a shared cluster such as Maxwell, skip the installer below unless an
administrator has approved a system-wide install. It writes to `/usr/local`
and may request `sudo`, even inside a Python virtual environment. Check
`module avail ollama` and `command -v ollama` first. If neither finds Ollama,
ask the cluster team for a supported module or inference endpoint, or select
the Copilot bridge instead. Editing and LaTeX compilation do not require Ollama.

1. Install Ollama with the [official Linux installer](https://docs.ollama.com/linux).

   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   ```

2. Check that the local API responds.

   ```bash
   curl -fsS http://127.0.0.1:11434/api/version
   ```

   If the installer just started the service, wait a few seconds and retry.
   If the connection is still refused, check `systemctl status ollama` on
   systems that use systemd. If no service is running, run `ollama serve`
   and leave that terminal open.

3. In another terminal, download the model and send a short test prompt.

   ```bash
   ollama pull qwen3:1.7b
   ollama run qwen3:1.7b "Say hello in one sentence."
   ```

   A reply such as “Hello! How can I assist you today?” confirms local
   inference is working. Run `ollama ps` after the test to see where the
   model is loaded. **100% CPU** is expected on CPU-only machines.
   [Ollama model card](https://ollama.com/library/qwen3:1.7b) · [Ollama CPU and GPU status](https://docs.ollama.com/faq#how-can-i-tell-if-my-model-was-loaded-onto-the-gpu)

4. Start Cowriter from the repository root.

   ```bash
   source .venv/bin/activate
   COWRITER_PROJECT="$PWD/demo" ./run.sh --fg
   ```

   Open **Model** and select **Local model**. Click
   **Use local Ollama defaults** to fill in `http://127.0.0.1:11434/v1`
   and `qwen3:1.7b` without saving. Leave the API key field blank and
   click **Save & Probe**. This address is for Ollama running on the same
   machine as Cowriter. For a shared server, use its own URL and API key;
   a **401 Unauthorized** means that endpoint rejected the credentials. When the local
   model shows **Online**, select a paragraph and request a question in
   **AI Review**.

#### Connect vLLM or LM Studio

To connect an existing vLLM or LM Studio instance, set `LLM_BASE_URL` and
`LLM_MODEL` in `.env` or in the Cowriter UI. A default `serve_llm.sh`
instance uses `http://127.0.0.1:8001/v1`.

To serve a model yourself with vLLM on a GPU machine, use `serve_llm.sh` (requires a Python environment with `vllm`).

**Installing vLLM into `refiner` (single-environment setup on a GPU node):**

```bash
ssh <gpu-node>
mamba activate refiner
python3 -m pip install vllm
# Optional: accelerated FP8 / MoE attention kernels on Hopper/Blackwell GPUs
python3 -m pip install flashinfer-python
```

**Keeping `refiner` lightweight (separate vLLM environment):**

If `vllm` is already installed in another Python environment, leave `refiner` untouched and set `VLLM_PYTHON` in your git-ignored `.env` (or on the command line):

```bash
VLLM_PYTHON=/path/to/vllm-env/bin/python
```

**Reusing downloaded models across users:**

```bash
./serve_llm.sh --models-dir /path/to/models --list
MODEL=Qwen/Qwen3-32B TP=2 GPU=0,1 ./serve_llm.sh --models-dir /path/to/models
# Example for a large FP8 MoE model across 4 GPUs on a custom port:
VLLM_PORT=8002 MODEL=Qwen/Qwen3-235B-A22B-Instruct-2507-FP8 TP=4 GPU=0,1,2,3 \
  ./serve_llm.sh --share --models-dir /path/to/models
```

You can also set `MODELS_DIR` or `VLLM_MODELS_DIR` in `.env`. Both Hugging Face cache layouts (`models--Org--Name/`, optionally inside `hub/`) and plain model folders containing `config.json` are detected automatically. Offline mode is on by default (`VLLM_OFFLINE=0` allows downloads). To share a models folder with a group: `chmod -R g+rX /path/to/models`.

**Sharing one vLLM server across cluster nodes:** By default `serve_llm.sh` listens only on `127.0.0.1`. To let colleagues on other nodes of the same cluster connect without SSH access to the GPU node, start it with `--share`:

```bash
MODEL=Qwen/Qwen3-32B TP=2 GPU=0,1 ./serve_llm.sh --share
```

`--share` binds `0.0.0.0`, requires an API key, and creates or reuses a `0600` key file at `~/.cowriter/vllm_api_key` (never inside the repo). The key is passed via the `VLLM_API_KEY` environment variable so it stays hidden from `ps`. Colleagues point Cowriter at `http://<gpu-node>:8001/v1` and enter the key in **Model** (or in their git-ignored `.env` as `LLM_BASE_URL` and `LLM_API_KEY`). Never commit internal hostnames or API keys to Git.

---

## Configuration Reference

Copy `.env.example` to `.env` (git-ignored). Every variable is optional.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `COWRITER_PROJECT` | current directory | Folder containing your `main.tex` |
| `COWRITER_HOME` | `~/.cowriter` | Stores review state, backups, logs, and saved keys |
| `COWRITER_HOST` / `COWRITER_PORT` | `127.0.0.1` / `8765` | Server bind address and port |
| `COWRITER_CONTACT` | unset | Contact email sent to OpenAlex / Crossref polite pool |
| `TEXLIVE_BIN` | from `PATH` | Directory containing `pdflatex` and `bibtex` |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | `http://127.0.0.1:11434/v1`, `local`, `qwen3:1.7b` | Local OpenAI-compatible server settings |
| `LLM_MAX_TOKENS`, `LLM_TEMPERATURE` | `1400`, `0.25` | Response length and creativity limits |
| `OPENROUTER_API_KEY` | unset | OpenRouter key (overrides a key saved in the UI) |

`run.sh` flags: `--fg`, `--stop`, `--port N`, `--copilot`, `--vllm`, `--provider local_vllm|vscode_bridge|openrouter|chatgpt`, `--model ID`, `--base-url URL`.

To open two projects side by side, run these commands from the Cowriter checkout:

```bash
COWRITER_PROJECT=/path/to/project-a ./run.sh --port 8765
COWRITER_PROJECT=/path/to/project-b ./run.sh --port 2222
```

Open `http://127.0.0.1:8765` and `http://127.0.0.1:2222` in separate tabs. Use
`./run.sh --stop --port 2222` to stop the second server.

On a loopback-only server, starting without `COWRITER_PROJECT` reopens the last
project used on that port. A project configured in `.env` provides a fallback.
A `COWRITER_PROJECT` passed to the launcher takes precedence. Opening the bundled
demo keeps the last manuscript available for the next launch.
The Project menu keeps recent folders in that browser profile for that port.
Cowriter stores the startup path in its private data directory outside the
manuscript. Network-shared instances skip project history.

---

## Troubleshooting

| Problem | How to fix it |
| :--- | :--- |
| Page does not open | Check the terminal output for the active URL and port. On a remote host, forward the port via SSH or VS Code. |
| `Address already in use` | A process is already listening on that port. Stop the Cowriter instance for that port with `./run.sh --stop --port N` or choose a free port, for example `--port 8770`. |
| The OpenRouter box is missing | Select **OpenRouter** in *Active LLM Backend* first. If the option is missing completely, restart the server and press `Ctrl+Shift+R`. |
| Local model offline | Start Ollama and pull the default model, or confirm that your configured endpoint and model are available. |
| *OpenRouter: log in* badge after saving a key | The key was rejected or has no remaining credit. Check it at [openrouter.ai](https://openrouter.ai). |
| Questions or grammar checks fail with a model error | The chosen model ID is unavailable for your current backend. Pick another model from the dropdown. |
| PDF preview says `pdflatex not found` | Install TeX Live, run `module load maxwell texlive` on Maxwell, or set `TEXLIVE_BIN` in `.env`. |
| Updates not visible after `git pull` | Restart the Cowriter server; Python code is loaded once at startup. |

| Python or environment command fails | Run `python3 --version`. Install a supported interpreter and its venv package, create `.venv`, then run `source .venv/bin/activate` from the repository root. |
| Outline is empty or shows a different project | Run `python -m cowriter.doctor --project /path/to/your/paper`, check for a root document, and relaunch with that directory in `COWRITER_PROJECT`. |
| PDF shows earlier content | Check the editing path, compilation path and scope in **PDF**. Save edits before compiling a file/document. Recompile when the output is labelled earlier or the target changes. |
| BibTeX fails or citations stay unresolved | Check **Build log** for missing BibTeX, database or style files, invalid entries, or mismatched citation keys. |
| Bubblewrap is missing or installed but blocked | Run Doctor. Install the system package or use a Linux host that permits the required namespaces. Editing is still available. |
| Figure, class, or package missing | Read the first missing filename in the build log. Check project-relative paths and case. Install the corresponding TeX package or restore the project-local dependency. For EPS also check Ghostscript. |
| Undefined control sequence | Check the spelling and whether the selected document includes the preamble defining the command. Test **Full document / chapter** from the intended root. |
| ChatGPT authorization rejected | Review the displayed sign-in status and provider eligibility. Use local editing or configure a separate backend explicitly. |
| WSL project is unreadable or edits fail | Check ownership and write permissions. Reproduce in a copy on the Linux filesystem to distinguish Windows mount behavior from a project error. |

---

## System Architecture

Cowriter separates its **zero-dependency LaTeX parser** (`cowriter/parser/`) from the **local web app** (`cowriter/server.py`, `cowriter/index.html`, `cowriter/calm.js`).

```mermaid
flowchart TB
    subgraph Storage ["📁 Local Project and State"]
        TEX["📄 LaTeX<br/>(main.tex + chapters/*.tex)"]
        BIB["📚 Bibliography<br/>(references.bib)"]
        CORPUS["📑 Paper Corpus<br/>(OpenAlex CSV Exports)"]
        STATE["💾 Review State &amp; Backups<br/>(~/.cowriter/&lt;project&gt;-&lt;hash&gt;/)"]
    end

    subgraph Parser ["⚡ Exact-Line LaTeX Parser (cowriter/parser/)"]
        LEXER["Lexer &amp; Tokenizer<br/>(Nested Braces &amp; Verbatim Guard)"]
        SEGMENTER["Block Splitter<br/>(Exact Line Ranges [start, end])"]
        RESOLVER["Include Resolver<br/>(\\input Trees &amp; Cycle Guard)"]
        GRAPH["Project Graph<br/>(Labels, Refs &amp; BibTeX)"]
    end

    subgraph Studio ["🖥️ Cowriter Web App (http://127.0.0.1:8765)"]
        OUTLINE["📑 Outline<br/>(Chapters &amp; Progress)"]
        FOCUS["🎯 Stepping-Stone Editor<br/>(One Card at a Time)"]
        INSPECTOR["Right Panel<br/>(LaTeX, PDF, AI Review, Citations)"]
    end

    subgraph Intelligence ["🧠 Pluggable AI Backends"]
        VLLM["Local vLLM / Cluster"]
        OLLAMA["Ollama / LM Studio"]
        BRIDGE["VS Code Copilot Bridge"]
        OPENROUTER["OpenRouter / ChatGPT"]
    end

    TEX --> LEXER
    BIB --> RESOLVER
    CORPUS --> RESOLVER
    LEXER --> SEGMENTER
    SEGMENTER --> RESOLVER
    RESOLVER --> GRAPH
    GRAPH --> Studio
    Studio <--> STATE
    INSPECTOR <--> Intelligence
```

---

## Standalone LaTeX Parser & CLI

You can run Cowriter's parser directly from the terminal or in CI pipelines with zero external packages.

### 1. Cross-Reference & Citation Check (`check`)

Follows `\input` trees and checks every `\label`, `\ref`, `\eqref`, and `\cite` across files:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli check /path/to/your/thesis
```

Example output when issues are found:

```text
🚨 Issues Found (1 errors, 1 warnings):
  [ERROR] ch2_absorption/ch2.tex:42 [UNRESOLVED_REFERENCE] Reference '\ref{sec:missing}' is not defined.
  [WARNING] ch1_selfphish/ch1.tex:89 [UNRESOLVED_CITATION] Citation '\cite{smith2025}' missing from .bib.
```

### 2. Inspect or Export Blocks (`blocks`)

```bash
# Pretty table of parsed blocks with 1-based line ranges
PYTHONPATH=cowriter python3 -m cowriter.parser.cli blocks path/to/chapter.tex

# JSON export for scripts or pipelines
PYTHONPATH=cowriter python3 -m cowriter.parser.cli blocks path/to/chapter.tex --json
```

In the web UI, a section heading is grouped with its opening paragraph so one-line titles never sit alone. Abstracts, theorems, and proofs stay together as single cards with a `role` (`abstract`, `theorem`, `proof`, `frontmatter`).

### 3. BibTeX Validator (`bib-check`)

Checks nested braces, `@string` macros, and required fields (`title`, `author`, `year`):

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli bib-check references.bib
```

### 4. Exact Round-Trip Check (`roundtrip`)

Verifies that splitting a `.tex` file accounts for every single non-blank line without dropping comments or formatting:

```bash
PYTHONPATH=cowriter python3 -m cowriter.parser.cli roundtrip main.tex
```

---

## Literature & Citation Engine

Cowriter uses a local BM25 ranker to suggest relevant papers as you edit—combining two grounded sources so it never invents fake references:

```mermaid
graph LR
    P[Active Paragraph] --> BM25((BM25 Ranker))
    BIB[Project references.bib] -->|Titles &amp; Abstracts| BM25
    CSV[OpenAlex CSV Export] -->|Titles &amp; Abstracts| BM25
    BM25 --> SUGG[Ranked Paper Cards]
    SUGG --> CITE["Copy \\citep{key}"]
    SUGG --> ADD["+ Add to references.bib"]
```

1. **Your project bibliography (`references.bib`):** Highlights papers already in your `.bib` with a green badge and a 1-click **Copy `\citep{key}`** button.
2. **OpenAlex CSV exports:** Searches local survey exports, shows matching terms, and offers **`+ Add to references.bib`** to fetch clean BibTeX automatically.

---

## Overleaf Git Sync

Cowriter edits files directly on disk, so it pairs cleanly with Overleaf's Git bridge:

```bash
# 1. Clone your Overleaf project (paste your Overleaf Git Token when prompted)
scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>

# Optional: cache your Overleaf token once so you don't re-enter it
git config --global credential.helper store
```

Day-to-day workflow:

```bash
# Pull latest changes from Overleaf
git -C ~/cowriter-projects/<project-id> pull --rebase

# Open in Cowriter
COWRITER_PROJECT=~/cowriter-projects/<project-id> ./run.sh --fg

# Push your edits back to Overleaf
git -C ~/cowriter-projects/<project-id> commit -am "Refine Chapter 2 methods"
git -C ~/cowriter-projects/<project-id> push origin main
```

---

## Privacy, Security & Backups

- **Localhost by default:** Cowriter binds strictly to `127.0.0.1`.
- **Private working state:** Review state, the question store, chat logs, and backups stay in `~/.cowriter/<project>-<hash>/`. The optional `cowriter-questions.json` export is a separate, Git-trackable project file.
- **Safe line-range saves & conflict checks:** Before saving, Cowriter verifies the file hasn't changed on disk since you loaded it. If it has, it asks before overwriting.
- **Automatic rolling backups:** Every save creates a timestamped backup in `~/.cowriter/<project>-<hash>/state/backups/` named `YYYYMMDD_HHMMSS__<path with / replaced by __>` (keeping the newest 50 per file). To restore one, copy it over the file in your project.
- **Where your text goes:** When you request AI assistance, Cowriter sends the task
  prompt to the selected backend. A prompt can include the active text, nearby
  manuscript context, previous discussion, and an image for figure analysis.
  Local inference stays on the configured host. OpenRouter and its selected
  model provider, OpenAI, or the GitHub Copilot bridge receive the request when
  selected. Online literature searches send your query to the remote index,
  Overleaf sync exchanges files with Overleaf, and the browser fetches KaTeX
  assets from jsDelivr. Local editing and bibliography lookup work without
  enabling an AI backend. **Offline questions** are generated by built-in
  rules and are labelled separately from model output.

---

## Running the Test Suite

```bash
python3 -m pip install pytest
python3 -m pytest -q
```

On DESY Maxwell:

```bash
module load maxwell mamba && mamba activate refiner
python3 -m pytest -q
```

For optional authentication tests, install `cryptography` in the same environment.
For real builds, install TeX Live, BibTeX, and the packages used by the demos.
Sandbox integration tests also need functioning bubblewrap namespaces. The
pytest summary reports which tests were skipped and why when run with
`python -m pytest -q -rs`.

---

[← Back to main README](../README.md) · [Contributing](../CONTRIBUTING.md) · [Changelog](../CHANGELOG.md)


## Citation and archived versions

Use [CITATION.cff](../CITATION.cff) for citation metadata and the
[README example](../README.md#-license--citation) for BibTeX. For reproducible
analysis, record the tag or exact commit you ran. If the maintainers enable
Zenodo archiving, associate the repository with Zenodo, publish a versioned
GitHub release, then record the DOI Zenodo assigns to that version. Verify
the archived title, author, date, and licenses before adding the DOI to the
version's citation.

## Import a PDF

Open **Project → Import PDF**, select a PDF, and choose **Inspect PDF**.

### Preserve Layout (edit text directly)

For a Linux or WSL source install, install the optional editor in Cowriter's
environment with `.venv/bin/python -m pip install 'PyMuPDF>=1.26.5,<2'` and
the local PDF import tools listed below. Restart Cowriter. Select **Preserve
Layout → Open Preserve Layout**. No LaTeX project is generated.

Select a paragraph on the rendered page. **Smart Fit** joins soft line breaks
and wraps your replacement at word boundaries. Press Enter for a forced break.
Choose **Apply and preview** to see the fitted lines and size. Smart Fit tries
the original area, free space to the right and below, then tighter spacing.
It can reduce the font by up to 10% only if you check the option. It won't
move the next paragraph or flow to another page. If the text still doesn't
fit, shorten it or break long words. Mixed formatting can split a paragraph
into separate blocks.

**Font and style** defaults to **Automatic — regular**. It uses the original
regular font when possible and otherwise uses Helvetica Regular. Choose
**Original PDF font and style** to retain bold or italic styling, or select
Helvetica, Times or Courier in regular, bold, italic or bold italic. You can
apply a style without changing the words. The PDF preview shows the actual
result; the typing area approximates the font.

Use **Undo edit** or **Redo edit** for applied changes, or **Restore original**
to reset a block.
**Export edited PDF** prepares a separate copy with all pages. If the browser
doesn't download it automatically, click the displayed filename or use
**Save PDF as…** in supported browsers. Verify the file before closing.
The link stays available until you apply another edit or close the editor. Changes live
only in memory until export. Cowriter retains the uploaded original locally.

The editor starts with the original line positions, size and colour. Embedded font
subsets may lack a usable character map or glyphs. If the original font is
unavailable, select another font. Check the exported copy: spacing
within changed lines can differ. Scans and rotated pages are view-only.
Use unsigned drafts: edits invalidate digital signatures. This is not a
secure redaction tool.

### Reconstruct as a LaTeX project

Choose the document profile, output columns, and page range, then select **Generate LaTeX project**.
Open the result in Cowriter to edit it and use the PDF pane to compile it.
Use the report's page links to compare detected issues against your original.
The Project menu includes the original PDF, source map, and an export of the
current LaTeX project after you open it.

PDF import runs locally. Install Poppler utilities (`pdfinfo`, `pdfimages`,
`pdftotext`, and `pdftoppm`), util-linux (`prlimit`), and bubblewrap (`bwrap`).
Use Cowriter's loopback server directly or through an SSH tunnel. If a
machine cannot run bubblewrap, `COWRITER_TRUSTED_PDF_IMPORT=1` is available for
PDFs you trust. It runs the parser without filesystem and network isolation.
The regular Cowriter LaTeX toolchain handles compilation separately.

The default mode reconstructs text and infers headings and reading order.
Article, thesis, book, and report profiles select a LaTeX class. The page-size
mode also estimates the paper size. The visual mode uses page images, and the
selective mode accepts page ranges. Cowriter retains page images for scans
and pages flagged for visual review. The source map records detected blocks,
source page coordinates, generated files and their line numbers at import. Compare numbers,
symbols, and column order against the original before relying on them.

The first version supports unencrypted PDFs up to 48 MiB and 500 pages,
subject to processing limits. Scans are preserved visually. It does not yet
recover editable equations, table grids, bibliography entries, or tagged
reading order, and does not use OCR or external AI providers.

### Reuse an academic template

Open **Project → Templates** on a local Cowriter session. Choose a generic
article, report, book, or thesis template and optionally override the column
count. **Create project copy** applies the template to the current LaTeX root
in a separate folder. Open the copy and compile it for review. The original
project remains available through the Project menu. Use **Start a new manuscript**
to create an empty LaTeX document instead.

Under **Import a template**, choose a ZIP or a standalone `.tex`, `.cls`,
`.sty`, or `.bst` file smaller than 3 MiB. The import panel links to the
publishers' official sources. If a ZIP contains several standalone examples,
enter the example's path inside the archive. Cowriter retains the original
import privately and applies the detected class, supported package declarations,
and companion files. Review publisher-specific author metadata, bibliography
commands, and submission settings before compiling or submitting.

After reconstructing a PDF with selectable text, choose **Save PDF layout as
template** in its report. The resulting template reuses the measured paper
size and inferred column layout with another manuscript. It retains no
manuscript text and does not infer a publisher's formatting rules. PDF import
and the built-in Templates menu share the same generic document classes.
