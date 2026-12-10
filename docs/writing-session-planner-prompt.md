# Implementation prompt: manuscript-first layout and Writing session

## Purpose and scope

Replace the crowded **Return notes, writing reminders & recovery** disclosure
with a coherent writing-session tool. Take interaction inspiration from
[Microsoft To Do](https://www.microsoft.com/en-us/microsoft-365/microsoft-to-do-list-app):
a deliberately chosen daily list, small actionable steps, optional importance,
planned work, and reminders. Adapt these ideas to manuscript work; do not copy
Microsoft branding, artwork, or interface code.

Deliver this brief in phases. **Phase 1 gives the manuscript priority** and
moves the existing writing controls into a dedicated tool without changing their
storage. **Later phases add My Day, planned work, timers, quiet hours, and
calendar export.** Do not start task migration, add new persistence, or expose
unfinished planner controls in the layout pass.

The result must help an author answer four questions:

1. What small piece of manuscript work will I do next?
2. When will I do it, and for how long?
3. When should I stop or take a break?
4. Where is my work if I leave or something fails?

Keep planning separate from manuscript quality. A completed task, an elapsed
timer, a saved draft, a successful PDF build, and a reviewed block are different
events. Never infer one from another.

## 1. Inspect and reuse the actual implementation

Verify these entry points in the current checkout before editing:

| Area | Existing implementation |
| --- | --- |
| Header, tool selection and right inspector | `cowriter/index.html`: `toggleInspector`, `setInspector`, `closeInspector`, `updateToolNavigation`, `renderInspector` |
| Existing passage tasks | `cowriter/index.html`: `addTodo`, `removeTodo`, the `todo` inspector branch, and `b.todos` |
| Session UI and event wiring | `cowriter/calm.js`: `install`, `renderRail`, `applyPreferences` |
| Return note and remembered passage | `saved.resume`, `remember`, `goToOrigin`, `calmNextNote` |
| Recovery and answer drafts | `init`, `persist`, `flushPersistence`, `captureInputs`, `renderRecovery`, `answerRecord`, `saveAnswer` |
| Reminder scheduling | `scheduleReminder`, `tickReminder`, `lastActivity`, `reminderDue`, desktop permission handlers |
| Review counts | `progressCounts`, `renderRing`, `chapterProgress`, `calmProgressScope` |
| Daily target | `getDailyCount`, `getDailyGoal`, `incrementDailyCount`, `adjustDailyGoal` in `cowriter/index.html`; wrappers in `cowriter/calm.js` |
| Project persistence | `cowriter/server.py`: `load_state`, `state_transaction`, project-specific data directories and `RefinerHandler` |
| Reading-area alignment | `cowriter/calm.css`: `--reading-stack-width`, `.focus-pane`, `#calmRail`, `.active-footer` |
| Browser regression coverage | `tests/test_calm.cjs`: reminders, recovery, independent tabs, tool toggles, source/answer drafts and responsive geometry |
| Documentation and demo | `docs/README.md`, `demo/README.md`, `demo/ch2_Body/main.tex` |

Also trace `renderSteppingStones`, `renderContextCards`, and `renderActiveCard`
in `cowriter/index.html`, and use `tests/test_manuscript.cjs` alongside the
browser regressions.

Important implementation constraints:

- `calm.js` wraps global functions from the HTML. Preserve arguments and return
  behavior through these wrappers; changing only the original function is not
  sufficient.
- The internal `tasks` Map in `calm.js` tracks asynchronous operations. It is
  **not** the user's writing-task list; do not overload it.
- Browser recovery uses separate workspace snapshots for separate tabs. Do not
  replace this with a shared last-writer-wins object.
- Project task data must remain outside manuscript sources and the Git worktree.
- Read source hashes and existing origin checks before connecting a task to a
  passage. A positional block index is not a durable identity.
- Preserve figure inspection, captions underneath figures, question sidenotes,
  exact-source editing, save/Undo and PDF return-position behavior.

### Diagnose, do not merely relabel

Current behavior worth reproducing before replacing it:

- Desktop permission and reminder enablement are separate. Enabling desktop
  alerts does not itself enable reminders; desktop delivery also requires a
  hidden page.
- The current idle scheduler advances its deadline in intervals and only checks
  recent activity against a bounded window. This is not an exact implementation
  of “after N minutes of inactivity.”
- Both Enable and Disable desktop-alert buttons appear together.
- Planning, layout preferences, recovery deletion, review counts, and PDF/source
  statuses are mixed into one disclosure.
- Recovery is a browser-local safety copy, not a server backup or cloud sync.

Do not assume every reported control is broken. Verify each relevant behavior
and distinguish functional defects from confusing labels or placement.

## 2. Phase 1: give the manuscript priority

Reproduce the current layout with a long mathematical neighboring passage from
the demo or a repository fixture. Measure which elements push the active prose
down before changing the layout, and capture a before screenshot.

### Default reading layout

- Keep one compact navigation row above the manuscript: **Previous**,
  **Block 3 of 32** (example only; use the real current position and filtered
  total), and **Next**. Disable unavailable directions and handle an empty
  filter without inventing a block number. Preserve existing keyboard shortcuts
  and direct block navigation. Put the full stepping-stone strip behind the
  position control, or reuse the outline if it offers equivalent navigation.
  Do not leave a permanent horizontal scrollbar in the reading header.
- Keep **Read**, **Quick Edit**, **Rewrite (Own Voice)**, and **Add** on the
  card. Show its source location and review state there once. Put estimated
  reading time and word count in a **Passage details** disclosure.
- Keep neighboring prose collapsed by default, even when previews are allowed.
  Offer explicit **Preview previous passage** and **Preview next passage**
  controls, separate from navigation. Preserve the existing hide-previews
  preference and move it into **Workspace View → Layout**. Close a preview
  when changing passages; a long proof must not push the active passage below
  the first screen by default.
- Give save feedback a single home beside **Save**. Keep PDF feedback in the
  PDF tool and put recovery details in Writing session; surface actionable
  failures or available recovery without restoring a permanent status wall.

### One discoverable home: Writing session

Add a restrained clock/checklist icon with the visible label **Writing session**
beside **Workspace View**. Avoid an unexplained icon-only control.

- Use the existing right-hand inspector, not a new floating dashboard.
- Click once to open, click again to close, and click another tool to switch.
- Preserve drafts, caret, source selection and manuscript reading position.
- Match the other tools' active state, `aria-expanded`, heading and Close action.
- Do not show the question margin and a full writing dashboard simultaneously.
- At narrow widths, reuse the existing accessible inspector layout.
- Keep upper navigation, manuscript, neighboring previews and footer aligned.

In Phase 1, move the existing return note, resume action, optional daily target,
writing reminders, and recovery into this tool. Reuse their handlers and storage.
Keep destructive actions in **Recovery** with confirmation. Show just one
desktop-alert action appropriate to browser permission and Cowriter's current
setting; enabling desktop alerts must not implicitly opt the author into
writing reminders. Put review scope, exact counts, their explanation, and
**Refresh counts** in a **Review progress** disclosure in this tool. If the
reading row also shows progress, keep it to one short value such as
**0 of 32 reviewed**, using real review counts rather than navigation totals.
Do not add empty tabs or placeholders for deferred features.

As later phases land, organize the tool into four destinations:

1. **My Day** — the tasks deliberately chosen for today.
2. **Planned** — upcoming and unscheduled project tasks.
3. **Focus** — the current writing session and optional break.
4. **Recovery** — browser safety copies and resume information.

Show a discreet recovery-count badge only when recoverable work needs attention.
Do not use urgency styling for normal saved work.

When a timer is running, replace the header label with a compact status such as
**Writing session · 18:42**. Opening or closing the tool must not start, pause,
reset, or complete the timer.

## 3. Later phase: My Day and Planned

### Task behavior

Provide a simple **Add a writing task** field. On creation, accept a title;
keep optional fields behind the task's details:

- Small steps with independent checkboxes.
- **Important**, an optional star.
- **Link to current passage**, an explicit author choice.
- Notes.
- Due date, distinct from a scheduled session's start time.
- **Add to My Day**.
- A scheduled writing session and optional reminder.

Examples should use actual author actions: “Explain the comparison in Results,”
“Check the caption's panel labels,” or “Answer the reader question about sampling.”

Tasks support complete, reopen and delete. Keep completed items collapsed and
offer an immediate Undo for completion/deletion. Completing a task must never
mark source blocks reviewed, save source, or resolve questions automatically.
Finishing all steps can show “All steps checked”; task completion remains explicit.

My Day is a dated selection, not a duplicate task store:

- At the user's local date boundary, start a fresh daily selection.
- Preserve all unfinished tasks in Planned and offer yesterday's unfinished
  selections under **Suggestions for today**.
- Do not silently roll tasks forward, delete them, or call an AI service.
- Derive suggestions only from existing tasks and explicit return notes.
- Keep task importance independent of inclusion in My Day.
- Use ordinary list ordering; defer drag-and-drop ordering and rich search.

### Reconcile existing tasks and return notes

Do not create a second competing **Tools → Tasks** experience. Make that entry
open Planned in Writing session.

Before migration, inspect the existing passage `todos` representation and its
save path. Preserve duplicates where they are intentional. Import existing
passage tasks idempotently into project planning records, retaining provenance
and a verified passage reference. Keep old data until the migration is durable;
switch active callers consistently so both stores do not diverge.
Show chapter `TODO.md` as an existing read-only source/link unless the repository
already supports explicit editing; do not silently rewrite it.

Preserve **My next small step** as **Leave a note for next time** at session end.
Offer **Turn into a task** rather than automatically generating duplicate tasks.
Legacy notes remain available until the author chooses to import or discard them.

### Passage links

Capture project, relative file, block identity, source hash and a short exact
anchor excerpt using existing origin conventions. On return:

- Open an unchanged target directly.
- Reattach after movement only when a source/quote match is unique.
- Otherwise show **Passage changed — choose where this task belongs**.
- Never silently jump to a different paragraph that inherited an index.
- A missing file must not delete the task or its note.

## 4. Focus and downtime

Microsoft To Do informs task selection and gentle planning here. The timer and
break design below are Cowriter additions, not claims about Microsoft features.

Offer **Start focus session** from a selected task or an unassigned session.
Provide editable defaults of **25 minutes writing** and **5 minutes break**.
Nothing starts automatically.

States: **Ready**, **Focusing**, **Paused**, **Focus finished**, **On break**,
and **Finished**. Expose only controls that apply to the current state.

- Start, Pause, Resume and End session must have explicit effects.
- When writing time ends, show **Start break**, **Continue writing**, and
  **Finish session**. Do not start a break without the author's choice.
- **Continue writing** asks for an extension; it must not silently reset progress.
- When a break ends, offer **Return to task** or **Finish**.
- Leaving a return note is optional. No forced reflection form.
- Never automatically tick a task complete when time expires.
- Keep sounds off by default; omit sound configuration from the first version.
- Do not treat page inactivity as a break or as failure.

Timer reliability:

- Calculate remaining time from a persisted deadline, not interval tick counts.
- Pausing stores the remaining duration; resuming computes a new deadline.
- Browser throttling and device sleep cannot make the timer drift by minutes.
- After reload, restore a live deadline or show one clear finished state if it
  has elapsed. Do not replay alerts or launch several breaks.
- Only one tab owns timer notifications for a project. Other tabs display the
  current state; use existing coordination primitives or an explicit lease.
- Project switching must not apply a timer to another manuscript. Offer
  **Keep running for [project]**, **Pause**, or **Cancel switch**.
- Persistence failure must be visible; do not claim a timer is recoverable when
  its state was not stored.

### Quiet time

Treat downtime as a positive boundary, not a negative productivity score:

- Optional **Quiet hours** with start/end in the browser's displayed time zone.
- Handle overnight intervals, for example 22:00–08:00.
- Quiet hours suppress Cowriter reminders and desktop alerts, not saving,
  editing, an already-running timer's display, or recovery warnings.
- Do not emit a burst of missed alerts when quiet hours end.
- A one-off **Pause reminders until…** action is available.
- Do not add streak loss, guilt messages, wellness claims or activity surveillance.

## 5. Calendar export: .ics, not .cls

Use **Schedule session** and **Export to calendar (.ics)**.
`.cls` is a LaTeX class file and is not the calendar-export format.

Start with one-off events. The author chooses a task, local date, start time and
positive duration; show the computed end time and time-zone label before export.
Due dates do not automatically become calendar appointments.

Generate an RFC 5545-compatible download:

- `VCALENDAR`, `VERSION:2.0`, `PRODID`, and one `VEVENT`.
- Stable event `UID`, `DTSTAMP`, `DTSTART`, `DTEND`, `SUMMARY`, and optional
  `DESCRIPTION`. Re-export the same scheduled session with the same UID.
- Serialize timed instants as UTC values with `Z`, after validating local input.
  Detect invalid/nonexistent daylight-saving times and show an actionable error.
  Resolve ambiguous fall-back times explicitly rather than silently choosing.
- Escape backslashes, commas, semicolons and newlines in text properties.
  Use CRLF and fold lines at the RFC's 75-octet boundary without splitting UTF-8.
- Use a safe `.ics` filename and `text/calendar;charset=utf-8`; revoke the download
  object URL after use.
- Add a `VALARM` only when the author explicitly requests an exported reminder.
  Calendar-app behavior is independent of Cowriter notification permissions.

Preview exported content. By default include the task title and duration only.
Make notes and passage references opt-in because calendar imports can upload
content to a calendar provider. Never include manuscript text, answers, absolute
filesystem paths, credentials, or private local URLs automatically.

Say **Download calendar event**, not “Synced” or “Added,” because the author must
import it. Explain that reimport/update behavior varies by calendar application.
No OAuth, Microsoft Graph, account connection, two-way synchronization, recurrence
editor, full calendar grid, or external API is required in this version.

## 6. Reminders: explicit, testable and optional

Replace the competing toggles with:

- **Reminders:** Off / On.
- Optional task/session reminder time.
- **Delivery:** In-app; desktop if supported and explicitly permitted.
- **Test reminder** to demonstrate the selected available delivery route.
- Quiet hours and snooze.

Keep inactivity nudges under an optional **Remind me after inactivity** setting,
off by default. Measure inactivity from the last meaningful user input, not from
rendering, timer ticks, network traffic, or focus changes caused by the program.
Show at most one nudge for an idle period and respect recording, snooze and quiet
hours. Do not request notifications during startup.

Show honest desktop states: Not enabled, Permission needed, Allowed, Blocked by
browser, or Unavailable. Offer only the appropriate action for that state.
Recheck permission when returning to the page; a saved boolean is not proof that
permission remains granted.

Explain near the controls: **Cowriter reminders require this page to remain open.
Browser sleep may delay alerts. Export a calendar event for calendar-managed
reminders.** Never promise delivery after the browser closes.

## 7. Recovery is a safety tool, not a planner setting

Retain the existing independent-tab recovery and revision/source guards.
Move recovery UI into its own destination without rewriting its storage model.

For each recoverable item show:

- Relative file, passage/question context, last-updated time and state.
- Preview and **Copy text** or **Download recovery text**.
- **Compare with current version** before reattachment.
- A separate, confirmed **Discard this copy** action.

Distinguish browser recovery, project-saved data and server backups in plain
language. Keep **Tools → Backups** available for its existing server workflow.

Replace the combined clear control with separate advanced actions:

- **Reset writing preferences** — preserves drafts, transcripts and tasks.
- **Clear remembered return location** — preserves drafts and task links.
- **Discard recovery copies…** — states exactly what is lost and requires confirmation.

Ensure storage errors remain visible even when the panel is closed. Preserve the
ability to copy/export unsaved text; do not display successful recovery badges on
failed writes. Never store raw recordings.

## 8. What stays outside this panel

| Existing item | New location/behavior |
| --- | --- |
| Source Saved / Unsaved / Save failed | Bottom action bar beside Save |
| PDF checked / not checked | PDF tool, tied to the exact source version |
| Author review counts | Compact navigation indicator with section/chapter scope |
| Manual Refresh counts | Phase 1: Review progress disclosure. Later: automatic refresh after relevant changes, with explicit retry on failure |
| Hide previous/next previews | Workspace View → Layout |
| Optional daily target | Secondary Writing session preferences, off by default |
| Daily review streak | Do not add new emphasis; preserve existing preference/data |
| Recordings and background operations | Contextual status and existing stop/review controls |

If a daily target is retained, label it **Blocks reviewed today**, not “writing
completed.” Do not silently convert legacy review counts into completed tasks or
minutes worked. Do not add charts, badges or analytics for this first version.

## 9. Persistence and boundaries

Use project state transactions for durable author-created planning tasks and
scheduled sessions. Keep browser-specific preferences and recovery in their
existing browser store. Clearly label this distinction in the interface.

Planning records need stable IDs, timestamps, completion state, task steps,
importance, dated My Day membership, optional due date, optional verified passage
link and optional scheduled-event identity. Use the smallest explicit schema
that covers these requirements, with a versioned idempotent migration.

Use validated narrow task/session endpoints and optimistic revisions for
conflicting updates; do not send an entire stale project state from the browser.
Saving a planner task must not write `.tex` files or run a model. Keep task edits
on failures, display the error and offer retry. Do not log private task text
unnecessarily. Add dependencies only when existing primitives cannot satisfy
the requirements, and document the reason.

## 10. Implementation sequence

1. **Layout first:** measure the baseline, compact the reading header, make
   previews opt-in, and relocate existing controls to Writing session and
   Workspace View without losing their state. Run Phase 1 acceptance before
   changing task or timer storage.
2. **Task planning:** add project tasks, steps, My Day and Planned; migrate
   existing passage tasks safely.
3. **Focus and scheduling:** add the focus/break state machine, then one-off
   `.ics` export with explicit preview and privacy choices.
4. **Reminder and recovery refinements:** add quiet hours, improve scheduling
   and delivery states, and separate destructive recovery actions.

At each phase, update directly related documentation and demo guidance, run
targeted regressions, and report what was verified and what remains deferred.

Do not change unrelated manuscript rendering or model-provider behavior.
If implementation requires splitting work, complete a coherent tested slice and
state what is deferred rather than exposing inert controls.

## 11. Acceptance tests

Use existing test runners and focused cases that fail without the new behavior.
Prefer controlled clocks over sleeps for timer/reminder tests.

### Phase 1 release gate

| Scenario | Required outcome |
| --- | --- |
| Desktop first screen | At 1440 × 900 with no inspector open, the navigation row, card toolbar and first paragraph are visible without scrolling even when the previous block is a long proof |
| Compact block navigation | Real position and total, boundary states, keyboard navigation and direct block jumps work; no always-visible scrolling strip |
| Explicit preview | Neighboring content starts collapsed, opens on request, closes on navigation, and respects the saved hide-previews preference |
| Phone layout | At 390 px, essential controls remain keyboard- and touch-accessible with no page-wide horizontal overflow; wide equations can scroll in their own container |
| Writing session | Toggle and switch the existing inspector while preserving passage, scroll position, selection and unsaved drafts; existing return notes, reminder preferences and recovery copies remain accessible |
| Existing workflow | Review counts retain their meaning; source and answer save, Undo, and PDF return position still work |

Run `tests/test_calm.cjs` and `tests/test_manuscript.cjs`. Add focused assertions
for the compact default, explicit preview expansion, and draft preservation when
toggling Writing session. Provide matched before-and-after demo screenshots.

### Later-phase acceptance

| Scenario | Required outcome |
| --- | --- |
| Fresh project | No automatic task, timer, reminder permission request, calendar download or AI call |
| Navigation | Writing session opens, switches and toggles closed like other tools; no simultaneous dashboard and question margin |
| Recovery preservation | Opening/closing/planning never drops source or answer drafts, selection, transcript or earlier-tab copies |
| My Day rollover | Previous selections leave today's list at local midnight; unfinished tasks remain available, without duplication |
| Task lifecycle | Steps, importance, complete/reopen and Undo persist without changing manuscript/review status |
| Migration | Repeated loads do not duplicate old tasks; original data survives failed migration |
| Passage changed | Ambiguous or missing targets require author choice; no silent positional jump |
| Concurrent tabs | Conflicting task edits are surfaced; only one timer alert is delivered |
| Timer | Start, pause, reload, resume, sleep and expiry produce correct remaining time and one completion state |
| Break | Starts only on explicit choice; never completes a writing task |
| Quiet hours | Overnight and same-day windows suppress reminders without disabling saving or producing later bursts |
| Desktop notifications | Unsupported, denied, granted and revoked states are accurate; Test reminder has a visible result |
| Inactivity | Genuine input resets idle time; programmatic events do not; snooze and recording are respected |
| Calendar | Independently parsed `.ics` has correct instants/duration, escaping, UTF-8 folding, stable UID and optional alarm |
| DST and invalid input | Invalid durations and nonexistent/ambiguous local times are rejected or resolved explicitly |
| Calendar privacy | Export excludes notes, source and local paths unless the supported optional content is explicitly chosen |
| Recovery actions | Reset preferences and clear resume do not delete drafts; discard is scoped and confirmed |
| Errors | Failed persistence/API calls retain input and display actionable errors, not success-shaped defaults |
| Layout | At 1366px, 700px and 200%-equivalent reflow, controls remain reachable without page-wide horizontal scrolling |
| Accessibility | Keyboard-only task entry, timer control, export and panel dismissal work; status announcements do not fire every second |
| Regression | Existing source/answer save, Undo, figure inspection, PDF targeting and review progress tests still pass |

As the later features ship, report exact checks run and provide screenshots of
My Day, an active timer, calendar-export preview and recovery. Report closed-page
notification limitations honestly. No commits or calendar-account access unless
separately requested.
