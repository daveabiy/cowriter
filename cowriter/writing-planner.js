// SPDX-License-Identifier: AGPL-3.0-or-later
window.WritingPlanner = (() => {
  "use strict";
  const $ = id => document.getElementById(id);
  let project, tab = "day", visible = false, loaded = false, busy = false;
  let tasks = [], editing = null, pendingLink, undo = null, midnightTimer, addedTask;
  let countState = "loading";

  function dayKey(offset = 0, now = new Date()) {
    const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset);
    return [day.getFullYear(), day.getMonth() + 1, day.getDate()].map(n => String(n).padStart(2, "0")).join("-");
  }

  function report(text, taskId = null) {
    $("writingTaskStatus").textContent = text;
    addedTask = taskId;
    $("writingViewAdded").hidden = !addedTask;
  }

  async function request(action, fields = {}) {
    if (!project) throw new Error("The project is not ready. Reload Cowriter and try again.");
    const origin = project;
    const response = await fetch("/api/writing_tasks", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({project:origin, action, ...fields})
    });
    if (!response.headers.get("Content-Type")?.includes("application/json")) {
      throw new Error("The planner API is unavailable. Restart Cowriter with the updated server and retry.");
    }
    const result = await response.json();
    if (!response.ok || result.error) throw new Error(result.error || `Planner request failed (${response.status}).`);
    if (origin !== project) throw new Error("The project changed during the request.");
    return result;
  }

  async function run(work) {
    if (busy) return;
    const origin = project;
    busy = true;
    $("writingPlanner").setAttribute("aria-busy", "true");
    try {
      report("");
      await work();
    } catch (error) {
      if (origin === project) report(error.message);
    } finally {
      busy = false;
      $("writingPlanner").removeAttribute("aria-busy");
      if (origin !== project && project) refresh();
    }
  }

  function rememberTask(task) {
    const index = tasks.findIndex(t => t.id === task.id);
    if (task.deleted_at) {
      if (index !== -1) tasks.splice(index, 1);
    } else if (index === -1) tasks.push(task);
    else tasks[index] = task;
  }

  function refresh() {
    return run(async () => {
      if (!loaded) report("Loading project tasks…");
      const origin = project;
      let result;
      try {
        result = await request("list");
        if (!Array.isArray(result.tasks)) throw new Error("The server did not return a project task list.");
      } catch (error) {
        if (origin === project) { countState = "unavailable"; renderCounts(); }
        throw error;
      }
      tasks = result.tasks;
      loaded = true;
      countState = "ready";
      render();
      if (editing && tasks.find(t => t.id === editing.id)?.revision !== editing.revision) {
        report("The saved task changed. Your edits are still here; copy them before closing the editor to open the saved version.");
      } else report("Project tasks are up to date.");
    });
  }

  function select(next) {
    if (next !== "focus") setWritingFocusMode(false);
    tab = next;
    $("writingMyDay").setAttribute("aria-pressed", String(tab === "day"));
    $("writingPlanned").setAttribute("aria-pressed", String(tab === "planned"));
    $("writingFocusTab").setAttribute("aria-pressed", String(tab === "focus"));
    $("writingTaskPane").hidden = tab === "focus";
    $("writingFocusPane").hidden = tab !== "focus";
    $("writingContinuity").hidden = tab !== "day";
    render();
    if (visible) updateToolNavigation();
  }

  function togglePlanned() {
    if (visible && tab !== "planned") {
      select("planned");
      $("toolsMenu").open = false;
      $("writingPlanned").focus();
      return;
    }
    select("planned");
    toggleInspector("writing");
  }

  function toggle() {
    if (!visible) select(WritingFocus.hasSession() || !$("writingFocusWarning").hidden ? "focus" : "day");
    toggleInspector("writing");
  }

  function openFocus(event) {
    if (event && document.body.classList.contains("writing-focus-mode")) {
      positionWritingTimer();
      return;
    }
    event?.preventDefault();
    select("focus");
    setWritingFocusMode(true);
    positionWritingTimer();
    $("writingTimerPopover").showPopover({source:$("writingTimerBadge")});
  }

  function sync(open) {
    if (!$("writingPlanner")) return;
    if (open && !visible) refresh();
    visible = open;
    if (open) renderChapterTodo();
    clearTimeout(midnightTimer);
    if (open) scheduleMidnight();
  }

  function scheduleMidnight() {
    const now = new Date();
    const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    midnightTimer = setTimeout(() => { render(); scheduleMidnight(); }, next - now);
  }

  function renderCounts(today = dayKey()) {
    const open = tasks.filter(task => !task.completed_at);
    for (const [id, label, count, scope] of [
      ["passageTasks", "Tasks", open.length, "in this project"],
      ["writingPlanned", "Planned", open.length, "in this project"],
      ["writingMyDay", "My Day", open.filter(task => task.my_day === today).length, "selected for today"]
    ]) {
      const button = $(id);
      if (!button) continue;
      const detail = countState === "ready" ? `${count} open ${count === 1 ? "task" : "tasks"} ${scope}`
        : countState === "loading" ? "loading task count" : "task count unavailable; refresh project tasks";
      button.textContent = countState === "ready" ? `${label} · ${count}` : label;
      button.title = detail;
      button.setAttribute("aria-label", `${label}, ${detail}`);
    }
  }

  function renderChapterTodo() {
    $("writingChapterTodo").hidden = tab !== "planned";
    $("writingChapterLabel").textContent = currentChapter?.id ? `Chapter ${currentChapter.id} · read-only` : "No chapter selected";
    $("writingChapterText").textContent = currentChapter?.todo_md || "No TODO.md content in this chapter.";
  }

  function actionButton(task, action, label, attrs = "") {
    return `<button type="button" data-task="${escapeHtml(task.id)}" data-action="${action}" ${attrs}>${label}</button>`;
  }

  function card(task, suggestion, today) {
    const complete = Boolean(task.completed_at);
    const count = task.steps.filter(s => s.done).length;
    return `<li class="writing-task">
      <strong>${escapeHtml(task.title)}</strong>
      ${task.due ? `<small>Due <time datetime="${escapeHtml(task.due)}">${escapeHtml(task.due)}</time></small>` : ""}
      ${task.sessions?.length ? `<small>${task.sessions.length} scheduled ${task.sessions.length === 1 ? "session" : "sessions"}</small>` : ""}
      ${task.steps.length ? `<small>${count === task.steps.length ? "All steps checked" : `${count} of ${task.steps.length} steps checked`}</small>` : ""}
      ${task.passage ? `<small>Linked to ${escapeHtml(task.passage.file)}</small>` :
        task.legacy && !task.legacy.link_reviewed ? "<small>Passage changed — choose where this task belongs in Details.</small>" : ""}
      <div class="calm-actions">
        ${suggestion ? actionButton(task, "my_day", "Add to My Day") : `
          ${actionButton(task, complete ? "reopen" : "complete", complete ? "Reopen" : "Complete")}
          ${!complete ? actionButton(task, "my_day", task.my_day === today ? "Remove from My Day" : "Add to My Day") : ""}
          ${actionButton(task, "important", task.important ? "★ Important" : "☆ Important", `aria-pressed="${task.important}" aria-label="Important"`)}
          ${actionButton(task, "details", "Details", `aria-expanded="${editing?.id === task.id}" aria-controls="writingTaskEditor"`)}
          ${!complete ? actionButton(task, "focus", "Focus on task") : ""}
          ${actionButton(task, "schedule", "Schedule session")}
          ${task.passage ? actionButton(task, "open", "Open linked passage") : ""}`}
      </div></li>`;
  }

  function render() {
    if (!$("writingTaskList")) return;
    const now = new Date(), today = dayKey(0, now);
    renderCounts(today);
    $("writingPlannerTitle").textContent = tab === "day" ? `My Day · ${today}` : "Planned";
    $("writingTaskUndo").hidden = !undo;
    if (undo) $("writingTaskUndo").textContent = undo.action === "restore" ? "Undo deletion" : "Undo completion";
    const list = $("writingTaskList");
    const focus = document.activeElement?.closest("button[data-task]");
    const completedOpen = $("writingCompleted")?.open;
    const selected = tasks.filter(t => tab === "planned" || t.my_day === today);
    const active = selected.filter(t => !t.completed_at);
    const completed = selected.filter(t => t.completed_at);
    const suggestions = tab === "day" ? tasks.filter(t => !t.completed_at && t.my_day === dayKey(-1, now)) : [];
    const cards = items => `<ul>${items.map(t => card(t, false, today)).join("")}</ul>`;
    const dated = active.filter(t => t.due).sort((a, b) => a.due.localeCompare(b.due));
    const undated = active.filter(t => !t.due);
    list.innerHTML = !loaded ? "" : `
      ${active.length ? (tab === "day" ? cards(active) : `
        ${dated.length ? `<section><h4>Due dates</h4>${cards(dated)}</section>` : ""}
        ${undated.length ? `<section><h4>No due date</h4>${cards(undated)}</section>` : ""}`) :
        `<p>${tab === "day" ? "No tasks chosen for today. Add a task or choose one from Planned." : "No open project tasks."}</p>`}
      ${suggestions.length ? `<section><h4>Suggestions for today</h4><p>Unfinished tasks you chose yesterday.</p>
        <ul>${suggestions.map(t => card(t, true, today)).join("")}</ul></section>` : ""}
      ${completed.length ? `<details id="writingCompleted"${completedOpen ? " open" : ""}>
        <summary>Completed (${completed.length})</summary>${cards(completed)}</details>` : ""}`;
    if (focus && visible) {
      const replacement = [...list.querySelectorAll("button[data-task]")].find(b => b.dataset.task === focus.dataset.task && b.dataset.action === focus.dataset.action);
      (replacement && !replacement.closest("details:not([open])") ? replacement : $("writingPlannerTitle")).focus({preventScroll:true});
    }
    renderChapterTodo();
  }

  function appendStep(step = {title:"", done:false}) {
    const steps = $("writingSteps");
    if (steps.children.length >= 50) {
      report("Use at most 50 steps per task.");
      return;
    }
    const row = document.createElement("div");
    row.className = "writing-step";
    row.innerHTML = `<input type="checkbox" aria-label="Step checked"><input type="text" required maxlength="300" aria-label="Step text"><button type="button">Remove step</button>`;
    const [box, input, remove] = row.children;
    box.checked = step.done;
    box.setAttribute("aria-label", step.title ? `Step checked: ${step.title}` : "Step checked");
    input.value = step.title;
    input.oninput = () => box.setAttribute("aria-label", input.value ? `Step checked: ${input.value}` : "Step checked");
    remove.onclick = () => { row.remove(); $("writingAddStep").focus(); };
    steps.append(row);
    return input;
  }

  function renderLinkLabel() {
    const ref = pendingLink === undefined ? editing?.passage : pendingLink;
    $("writingLinkLabel").textContent = ref ? `Linked passage: ${ref.file}` : "No verified passage selected.";
    $("writingUnlink").hidden = !ref && (!editing?.legacy || editing.legacy.link_reviewed || pendingLink === null);
  }

  function edit(task) {
    if (editing?.id === task.id) { $("writingEditTitle").focus(); return; }
    if (editing) {
      report("Save or close the current task editor before opening another task.");
      $("writingEditTitle").focus();
      return;
    }
    editing = task;
    pendingLink = undefined;
    $("writingEditTitle").value = task.title;
    $("writingEditNotes").value = task.notes;
    $("writingEditDue").value = task.due || "";
    $("writingSteps").replaceChildren();
    task.steps.forEach(appendStep);
    renderLinkLabel();
    $("writingTaskEditor").hidden = false;
    render();
    $("writingEditTitle").focus();
  }

  function closeEditor() {
    editing = null;
    $("writingTaskEditor").hidden = true;
    render();
    $("writingPlannerTitle").focus({preventScroll:true});
  }

  async function openPassage(task) {
    const currentProject = project;
    const {passage, index} = await request("open", {id:task.id});
    const query = new URLSearchParams({path:passage.file, project:currentProject});
    const response = await fetch("/api/file?" + query);
    if (response.status === 409 || currentProject !== project) throw new Error("The active project changed. Reload Cowriter.");
    if (!response.ok) throw new Error("Could not load the linked passage. Retry or choose where this task belongs.");
    const data = await response.json();
    const target = data.blocks?.find(b => b.id === passage.block && b.index === index && b.content_hash === passage.hash);
    if (!target || !chapters.some(c => c.files.includes(passage.file))) {
      throw new Error("Passage changed — choose where this task belongs.");
    }
    if (!visible || currentProject !== project) return;
    RefinerUX.captureInputs();
    setFilter("all", false);
    await jumpToThesisBlock(passage.file, index, true, data);
    report("Opened linked passage.");
  }

  function editFields() {
    const fields = {title:$("writingEditTitle").value, notes:$("writingEditNotes").value, due:$("writingEditDue").value || null,
      steps:[...$("writingSteps").children].map(row => ({title:row.children[1].value, done:row.children[0].checked}))};
    if (pendingLink !== undefined) fields.passage = pendingLink;
    return fields;
  }

  function change(task, action, fields = {}) {
    return run(async () => {
      const {task:updated} = await request(action, {id:task.id, revision:task.revision, ...fields});
      rememberTask(updated);
      const newerEdits = action === "edit" && JSON.stringify(fields) !== JSON.stringify(editFields());
      if (action === "delete" || (action === "edit" && !newerEdits)) closeEditor();
      else if (editing?.id === task.id && editing.revision === task.revision) editing = updated;
      if (action === "complete" || action === "delete") {
        undo = {task:updated, action:action === "complete" ? "reopen" : "restore"};
      } else if (undo?.task.id === task.id) undo = null;
      render();
      report(({edit:newerEdits ? "Task details saved. Newer edits are still unsaved." : "Task details saved.", complete:"Task completed.", reopen:"Task reopened.", delete:"Task deleted.",
        restore:"Task restored.", important:"Importance updated.", my_day:fields.day ? "Added to My Day." : "Removed from My Day."})[action]);
    });
  }

  function returnToTask(task) {
    if (!task) return;
    if (!visible) setInspector("writing");
    select("planned");
    const button = [...$("writingTaskList").querySelectorAll('button[data-action="details"]')].find(el => el.dataset.task === task.id);
    if (button) {
      const group = button.closest("details");
      if (group) group.open = true;
      button.focus();
    } else {
      report("The original task is not in this list. Refresh project tasks to check whether it still exists.");
      $("writingPlannerTitle").focus();
    }
  }

  function install() {
    $("writingPlanner").innerHTML = `
      <nav class="calm-actions" aria-label="Writing planner">
        <button type="button" id="writingMyDay">My Day</button>
        <button type="button" id="writingPlanned">Planned</button>
        <button type="button" id="writingFocusTab">Focus</button>
      </nav>
      <section id="writingFocusPane" aria-label="Focus" hidden></section>
      <div id="writingTaskPane">
      <h3 id="writingPlannerTitle" tabindex="-1"></h3>
      <form id="writingTaskAdd" class="writing-form">
        <label for="writingNewTask">Add a writing task</label>
        <input id="writingNewTask" required maxlength="600" placeholder="Explain the comparison in Results">
        <button type="submit" class="primary">Add task</button>
      </form>
      <div class="calm-actions"><button type="button" id="writingTaskRefresh">Refresh project tasks</button>
        <button type="button" id="writingTaskUndo" hidden>Undo</button>
        <button type="button" id="writingViewAdded" hidden>View in Planned</button></div>
      <p id="writingTaskStatus" role="status"></p>
      <form id="writingTaskEditor" class="writing-form" aria-label="Task details" hidden>
        <h4>Task details</h4>
        <label for="writingEditTitle">Title</label><input id="writingEditTitle" required maxlength="600">
        <label for="writingEditNotes">Notes</label><textarea id="writingEditNotes" rows="3" maxlength="4000"></textarea>
        <label for="writingEditDue">Due date</label><input id="writingEditDue" type="date">
        <fieldset><legend>Small steps</legend><div id="writingSteps"></div>
          <button type="button" id="writingAddStep">Add step</button></fieldset>
        <p id="writingLinkLabel"></p>
        <div class="calm-actions">
          <button type="button" id="writingLink">Link to current passage</button>
          <button type="button" id="writingUnlink">Remove passage link</button>
        </div>
        <div class="calm-actions"><button type="submit" class="primary">Save task details</button>
          <button type="button" id="writingCloseTask">Close details</button>
          <button type="button" id="writingDelete">Delete task</button></div>
      </form>
      <div id="writingTaskList"></div>
      <details id="writingChapterTodo" hidden><summary>Chapter TODO.md</summary>
        <p id="writingChapterLabel"></p><pre id="writingChapterText"></pre></details></div>`;
    WritingFocus.install($("writingFocusPane"), returnToTask, () => {
      if (!visible) setInspector("writing");
      select("day");
      $("calmNextNote").focus();
    });
    WritingCalendar.install(async (task, session) => {
      const result = await request("schedule", {id:task.id, revision:task.revision, session});
      const updated = result.task;
      rememberTask(updated);
      if (editing?.id === task.id && editing.revision === task.revision) editing = updated;
      render();
      return result;
    });
    $("writingMyDay").onclick = () => select("day");
    $("writingPlanned").onclick = () => select("planned");
    $("writingFocusTab").onclick = () => openFocus();
    $("writingTaskRefresh").onclick = refresh;
    $("writingTaskUndo").onclick = () => { if (undo) change(undo.task, undo.action); };
    $("writingViewAdded").onclick = () => {
      select("planned");
      const target = [...$("writingTaskList").querySelectorAll('button[data-action="details"]')]
        .find(button => button.dataset.task === addedTask);
      (target || $("writingPlannerTitle")).focus();
    };
    $("writingConvertNote").onclick = () => {
      const input = $("writingNewTask"), note = $("calmNextNote").value.trim();
      if (!note) { report("Write a return note first."); $("calmNextNote").focus(); return; }
      if (input.value.trim()) { report("Save or clear the task title already entered before using the note."); input.focus(); return; }
      input.value = note;
      report("Review the title, then choose Add task. Your return note stays here.");
      input.focus();
    };
    $("writingTaskAdd").onsubmit = e => {
      e.preventDefault();
      const input = $("writingNewTask"), title = input.value;
      run(async () => {
        const {task} = await request("create", {title, day:tab === "day" ? dayKey() : null});
        rememberTask(task);
        if (input.value === title) input.value = "";
        render();
        report("Writing task added.", task.id);
        if (visible && document.activeElement === e.submitter) input.focus();
      });
    };
    $("writingTaskList").onclick = e => {
      const button = e.target.closest("button[data-task]");
      const task = button && tasks.find(t => t.id === button.dataset.task);
      if (!task || busy) return;
      const action = button.dataset.action;
      if (action === "details") edit(task);
      else if (action === "focus") { WritingFocus.choose(task); openFocus(); }
      else if (action === "schedule") WritingCalendar.open(task, button);
      else if (action === "open") run(() => openPassage(task));
      else if (action === "my_day") change(task, action, {day:task.my_day === dayKey() ? null : dayKey()});
      else change(task, action);
    };
    $("writingLink").onclick = () => {
      const block = getActiveBlock();
      if (!block || block.kind === "comment") { report("Select a manuscript passage before linking."); return; }
      pendingLink = {file:block.file, block:block.id, hash:block.content_hash};
      renderLinkLabel();
      report("Passage selected. Save task details to verify and attach it.");
    };
    $("writingUnlink").onclick = () => { pendingLink = null; renderLinkLabel(); };
    $("writingAddStep").onclick = () => appendStep()?.focus();
    $("writingCloseTask").onclick = () => { if (!busy) closeEditor(); };
    $("writingDelete").onclick = () => { if (editing) change(editing, "delete"); };
    $("writingTaskEditor").onsubmit = e => {
      e.preventDefault();
      if (!editing || busy) return;
      change(editing, "edit", editFields());
    };
    window.addEventListener("focus", () => { if (visible) { sync(true); render(); } });
    select(tab);
  }

  function setProject(id) {
    if (project === id) return;
    project = id;
    WritingFocus.setProject(id);
    WritingCalendar.close();
    tasks = []; loaded = false; undo = null; countState = "loading";
    if ($("writingTaskEditor")) {
      closeEditor();
      $("writingNewTask").value = "";
      report("");
      if (project) refresh();
    }
  }

  return {install, setProject, sync, toggle, togglePlanned, openFocus, isPlanned:() => tab === "planned"};
})();
