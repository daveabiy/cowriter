# Plan: task counts and current Cowriter screenshots

## 1. Make collected tasks easy to find

- Put a count on the passage toolbar's **Tasks** button: **Tasks · 3** means
  three open tasks in this project. The button still opens **Planned** and
  still closes the panel when selected again. Do not add a separate task store
  or a third planner view.
- Show **My Day · 2** and **Planned · 3** in the writing-session panel.
  **My Day** counts open tasks selected for today; **Planned** counts all
  open project tasks, with or without a due date. Keep finished tasks in the
  existing **Completed** disclosure and yesterday's suggestions separate
  until the user chooses them.
- Use the task list and local-day logic already in
  [the planner](../cowriter/writing-planner.js). Update counts after a
  successful add, complete, reopen, delete, Undo, or refresh. Do not increment
  on a failed save. Reset the display on project switch so another project's
  count never flashes. Show **0** only after a successful load; distinguish
  it from a loading state or a failed refresh.
- After adding a task, keep the current view. Make the new task easy to locate
  with a confirmation such as **Task added · View in Planned** that opens the
  list and focuses the new task. Do not automatically switch away from the
  author's passage. Give count labels accessible names that state their scope.

**Verify before capturing:** Add from **My Day** and **Planned**, then complete,
undo, and delete a task. Check count definitions, reload, project switching,
local midnight, save failure, and the narrow toolbar. Use the existing planner
browser regressions in [test_calm.cjs](../tests/test_calm.cjs).

## 2. Capture screenshots from the running demo

Use an isolated copy of the bundled demo with fresh project state. Seed only
example tasks, answers, and review questions. Use an isolated loopback server
and Playwright to capture the running application; do not restart another
Cowriter instance, capture a personal project, or send manuscript data to a
model for screenshots. Use consistent theme and zoom, one desktop viewport,
and a 390 px viewport for the responsive example. Wait for assets and the
relevant control state before capturing.

| Screenshot | Procedure and visible result | Documentation destination |
| --- | --- | --- |
| Manuscript workspace | Open the demo in **Read**. Show the outline, passage toolbar, and block navigation with **Reviewed today** and **Project review**. | Refresh the hero and passage-navigation images shared by the [root README](../README.md) and [demo walkthrough](../demo/README.md). Replace outdated “Calm Mode” and “Live Math Preview” captions. |
| Tasks after adding | Add a sample passage-linked task, follow **View in Planned**, and show its card, due-date grouping, and updated counts. | [Writing session guide](README.md) and [demo walkthrough](../demo/README.md). |
| My Day and focus | Add the task to **My Day**, choose **Focus on task**, and start the timer. Capture the active task and countdown beside block navigation. | [Writing session guide](README.md). |
| Calendar export | Select **Schedule session** and fill a date, time, and duration. Show the time-zone preview and **Download calendar event** action. Use a separate image from the timer. | [Writing session guide](README.md). |
| AI Review and anchored question | Open **AI Review** to show **Review questions**, **Personalized**, and an example saved question. Capture a separate view of a sentence marker and its reading-margin answer workflow if one frame cannot show both clearly. | Replace the old “Interview” screenshot and captions in the [root README](../README.md) and [demo walkthrough](../demo/README.md). |
| Project review | Open **Project review** and show questions grouped by file, section/line locations, statuses, and a source link. Keep **Generation options** collapsed. | [AI Review guide](README.md) and [demo walkthrough](../demo/README.md). |
| Figure inspection | Open a multi-panel figure, select a panel and show **Inspect figure**, the caption below, and **Figure review**. | [Demo walkthrough](../demo/README.md). |
| Citations and model setup | Open **Citations** on a cited passage; capture **Models & Activity** separately with example settings and no secrets. | Refresh the shared citation and model screenshots in the [root README](../README.md) and [demo walkthrough](../demo/README.md). |
| Narrow layout | At 390 px, open **Tasks** with the count visible and a task card readable without horizontal scrolling. | [Writing session guide](README.md). |

## 3. Publish and verify

- Save approved screenshots in [docs/images](images/). Before replacing an
  existing image path, check whether any bundled manuscript references it as
  a figure. Use new descriptive filenames if replacing it would change a
  demo figure or make a LaTeX caption inaccurate.
- Pair each screenshot with a short instruction and its visible result in
  text. Update image links, captions, and alt text in every affected guide.
  Keep setup instructions readable without the images.
- Verify image links, check for blank previews or clipped controls, and confirm
  that screenshots show the current labels rather than old UI or private
  project data. Leave unrelated assets untouched.
