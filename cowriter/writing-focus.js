// SPDX-License-Identifier: AGPL-3.0-or-later
window.WritingFocus = (() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const timed = state => state?.phase === "focusing" || state?.phase === "break";
  const live = state => timed(state) || state?.phase === "paused";
  const label = {focusing:"Focusing", paused:"Paused", focus_finished:"Focus finished",
    break:"On break", break_finished:"Break finished", finished:"Finished"};
  let key, state = null, target = null, observedDeadline = null, failedDeadline = null, ticking = false;
  let returnToTask;

  function minutes(id) {
    const input = $(id);
    if (!input.reportValidity()) throw new Error("Enter a whole number from 1 to 720 minutes.");
    return input.valueAsNumber;
  }

  function read(storageKey) {
    const raw = localStorage.getItem(storageKey);
    if (raw === null) return null;
    const value = JSON.parse(raw);
    if (!value || value.version !== 1 || typeof value.id !== "string" || !Object.hasOwn(label, value.phase) ||
        !Number.isInteger(value.breakMinutes) || value.breakMinutes < 1 || value.breakMinutes > 720 ||
        (timed(value) && !Number.isFinite(value.deadline)) ||
        (value.phase === "paused" && (!Number.isFinite(value.remaining) || value.remaining <= 0 ||
          !["focusing","break"].includes(value.resumePhase)))) {
      throw new Error("The saved timer could not be read. Reset the browser’s timer for this project to start again.");
    }
    return value;
  }

  function write(storageKey, value) {
    try {
      if (value === null) localStorage.removeItem(storageKey);
      else localStorage.setItem(storageKey, JSON.stringify(value));
    } catch (cause) {
      throw new Error("Could not save the timer in browser storage. Check storage access and retry.", {cause});
    }
  }

  function error(message) {
    if ($("writingFocusError").textContent !== message) $("writingFocusError").textContent = message;
    $("writingFocusError").hidden = !message;
    $("writingFocusReset").hidden = !message;
    $("writingFocusRetry").hidden = !message;
    $("writingFocusWarning").hidden = !message;
  }

  function clock(ms) {
    const seconds = Math.ceil(Math.max(0, ms) / 1000);
    return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  }

  function renderClock() {
    const phase = state?.phase || "ready";
    const remaining = timed(state) ? state.deadline - Date.now() : phase === "paused" ? state.remaining : null;
    const badge = $("writingTimerBadge");
    const badgeText = remaining === null ? "" : `${phase === "paused" ? "Paused" : phase === "break" ? "Break" : "Focus"} ${clock(remaining)}`;
    if (badge.textContent !== badgeText) badge.textContent = badgeText;
    badge.hidden = remaining === null;
    $("writingFocusClock").hidden = remaining === null;
    const clockText = remaining === null ? "" : clock(remaining);
    if ($("writingFocusClock").textContent !== clockText) $("writingFocusClock").textContent = clockText;
    if (remaining !== null && phase === "paused") $("writingFocusClock").setAttribute("aria-label", `${clock(remaining)} remaining`);
    else $("writingFocusClock").removeAttribute("aria-label");
  }

  function render() {
    const phase = state?.phase || "ready";
    renderClock();
    $("writingFocusState").textContent = label[phase] || "Ready";
    $("writingFocusTask").textContent = (state && phase !== "finished" ? state.task : target)?.title || "Unassigned session";
    for (const [id, phases] of Object.entries({
      writingFocusSetup:["ready","finished"], writingFocusUnassign:["ready","finished"],
      writingFocusPause:["focusing","break"], writingFocusResume:["paused"],
      writingFocusEnd:["focusing","break","paused"], writingFocusStartBreak:["focus_finished"],
      writingFocusExtend:["focus_finished"], writingFocusFinish:["focus_finished","break_finished"],
      writingFocusReturn:["break_finished"], writingFocusNote:["focus_finished","break_finished","finished"]
    })) {
      $(id).hidden = !phases.includes(phase) ||
        (id === "writingFocusReturn" && !state?.task) || (id === "writingFocusUnassign" && !target);
    }
    if (phase !== "focus_finished") {
      $("writingFocusExtension").hidden = true;
      $("writingFocusExtend").setAttribute("aria-expanded", "false");
    }
  }

  function sync(next) {
    if (state?.id !== next?.id || (timed(next) && state?.phase !== next.phase)) $("writingFocusAnnouncement").textContent = "";
    state = next;
    if (!timed(next)) observedDeadline = null;
    else if (next.deadline > Date.now()) observedDeadline = next.deadline;
    render();
  }

  async function transaction(update) {
    const storageKey = key;
    if (!storageKey) throw new Error("Open a project to use the timer.");
    if (!navigator.locks?.request) throw new Error("This browser cannot coordinate the timer across tabs. Try a regular browser.");
    return navigator.locks.request(storageKey, () => {
      if (key !== storageKey) throw new Error("The active project changed.");
      return update(storageKey);
    });
  }

  function safely(work) {
    return Promise.resolve().then(work).catch(cause => {
      error(cause instanceof Error ? cause.message : "Timer state could not be saved.");
    });
  }

  async function expire() {
    if (!timed(state) || ticking || failedDeadline === state.deadline || Date.now() < state.deadline || !navigator.locks?.request) return;
    const deadline = state.deadline;
    const storageKeyAtStart = key;
    ticking = true;
    try {
      await transaction(storageKey => {
        const current = read(storageKey);
        if (!timed(current) || current.deadline > Date.now()) {
          sync(current);
          return;
        }
        const phase = current.phase === "focusing" ? "focus_finished" : "break_finished";
        const next = {...current, phase, deadline:null};
        write(storageKey, next);
        const announce = observedDeadline === current.deadline;
        sync(next);
        if (announce) $("writingFocusAnnouncement").textContent = phase === "focus_finished"
          ? "Focus time is up. Start a break or keep writing." : "Break finished.";
        error("");
      });
    } catch (cause) {
      if (key === storageKeyAtStart) {
        failedDeadline = deadline;
        error(`The timer ended, but Cowriter could not save the result: ${cause.message}`);
      }
    } finally {
      ticking = false;
    }
  }

  function restore() {
    if (!key) return;
    failedDeadline = null;
    try {
      sync(read(key));
      error("");
      expire();
    } catch (cause) {
      error(cause.message);
    }
  }

  function transition(current, action, config, now) {
    const phase = current?.phase || "ready";
    switch (action) {
      case "start":
        if (phase === "ready" || phase === "finished") return {version:1, id:crypto.randomUUID(), phase:"focusing", task:config.task,
          breakMinutes:config.breakMinutes, deadline:now + config.minutes * 60000};
        break;
      case "pause":
        if (timed(current) && current.deadline > now) return {...current, phase:"paused", deadline:null,
          resumePhase:phase, remaining:current.deadline - now};
        break;
      case "resume":
        if (phase === "paused") return {...current, phase:current.resumePhase, deadline:now + current.remaining,
          remaining:null, resumePhase:null};
        break;
      case "break":
        if (phase === "focus_finished") return {...current, phase:"break", deadline:now + current.breakMinutes * 60000};
        break;
      case "extend":
        if (phase === "focus_finished") return {...current, phase:"focusing", deadline:now + config.minutes * 60000};
        break;
      case "finish":
        if (current && phase !== "finished") return {...current, phase:"finished", deadline:null, remaining:null, resumePhase:null};
        break;
    }
    throw new Error("The timer changed. Review its current state and try again.");
  }

  async function update(action, config) {
    const expected = state;
    await transaction(storageKey => {
      const current = read(storageKey);
      if (expected?.id !== current?.id || expected?.phase !== current?.phase || expected?.deadline !== current?.deadline ||
          expected?.remaining !== current?.remaining) {
        sync(current);
        throw new Error("The timer changed in another tab. Review its current state and try again.");
      }
      const next = transition(current, action, config, Date.now());
      write(storageKey, next);
      if (action === "finish") {
        target = null;
        $("writingFocusNotice").textContent = "";
      }
      $("writingFocusAnnouncement").textContent = "";
      sync(next);
      error("");
    });
  }

  function setProject(id) {
    if (key === (id ? `cowriter:focus:${id}` : null)) return;
    key = id ? `cowriter:focus:${id}` : null;
    state = target = observedDeadline = failedDeadline = null;
    $("writingFocusMinutes").value = 25;
    $("writingBreakMinutes").value = 5;
    $("writingFocusAnnouncement").textContent = "";
    $("writingFocusNotice").textContent = "";
    error("");
    render();
    restore();
  }

  function choose(task) {
    if (state && state.phase !== "finished") {
      $("writingFocusNotice").textContent = state.task?.id === task?.id ? "" :
        "A session is already open. Finish it before starting one for a different task.";
      return;
    }
    $("writingFocusNotice").textContent = "";
    target = task ? {id:task.id, title:task.title} : null;
    render();
  }

  async function beforeProjectSwitch(name) {
    if (!key) return true;
    restore();
    if (!live(state)) return true;
    const dialog = $("writingFocusSwitch");
    if (dialog.open) return false;
    $("writingFocusKeep").textContent = `Keep ${state.phase === "paused" ? "paused" : "running"} for ${name || "this project"}`;
    $("writingFocusSwitchPause").hidden = state.phase === "paused";
    const decision = await new Promise(resolve => {
      dialog.returnValue = "cancel";
      dialog.addEventListener("close", () => resolve(dialog.returnValue), {once:true});
      dialog.showModal();
    });
    if (decision === "keep") return true;
    if (decision !== "pause") return false;
    try {
      await update("pause");
      return true;
    } catch (cause) {
      error(cause.message);
      showToast("Project not switched. " + cause.message);
      return false;
    }
  }

  function install(container, navigate, openNote) {
    returnToTask = navigate;
    container.innerHTML = `
      <div class="writing-focus">
        <p><strong id="writingFocusState"></strong> · <span id="writingFocusTask"></span></p>
        <p id="writingFocusNotice" role="status"></p>
        <output id="writingFocusClock" role="timer" aria-live="off" hidden></output>
        <form id="writingFocusSetup" class="writing-form">
          <label for="writingFocusMinutes">Writing minutes</label><input id="writingFocusMinutes" type="number" min="1" max="720" step="1" value="25" required>
          <label for="writingBreakMinutes">Break minutes</label><input id="writingBreakMinutes" type="number" min="1" max="720" step="1" value="5" required>
          <button type="submit" class="primary">Start focus session</button>
        </form>
        <div class="calm-actions">
          <button type="button" id="writingFocusUnassign" hidden>Use no task</button>
          <button type="button" id="writingFocusPause" hidden>Pause</button>
          <button type="button" id="writingFocusResume" hidden>Resume timer</button>
          <button type="button" id="writingFocusEnd" hidden>End session</button>
          <button type="button" id="writingFocusStartBreak" hidden>Start break</button>
          <button type="button" id="writingFocusExtend" aria-controls="writingFocusExtension" aria-expanded="false" hidden>Continue writing</button>
          <button type="button" id="writingFocusReturn" hidden>Return to task</button>
          <button type="button" id="writingFocusFinish" hidden>Finish session</button>
          <button type="button" id="writingFocusNote" hidden>Leave a note for next time</button>
        </div>
        <form id="writingFocusExtension" class="writing-form" hidden>
          <label for="writingExtensionMinutes">Extension in minutes</label>
          <input id="writingExtensionMinutes" type="number" min="1" max="720" step="1" value="5" required>
          <button type="submit">Start extension</button>
        </form>
        <p id="writingFocusError" role="alert" hidden></p>
        <div class="calm-actions"><button type="button" id="writingFocusRetry" hidden>Retry timer storage</button>
          <button type="button" id="writingFocusReset" hidden>Reset timer for this project</button></div>
        <p>Timer state is stored in this browser. Cowriter does not send timer alerts after the page closes or mark tasks complete.</p>
      </div>`;
    const switchDialog = document.createElement("dialog");
    switchDialog.id = "writingFocusSwitch";
    switchDialog.setAttribute("aria-labelledby", "writingFocusSwitchTitle");
    switchDialog.innerHTML = `<h2 id="writingFocusSwitchTitle">Switch projects during a focus session?</h2>
      <p>The timer belongs to the current project and will not move to the next one.</p>
      <form method="dialog" class="calm-actions">
        <button value="cancel" autofocus>Cancel switch</button>
        <button value="keep" id="writingFocusKeep">Keep running</button>
        <button value="pause" id="writingFocusSwitchPause">Pause before switching</button>
      </form>`;
    const announcement = document.createElement("div");
    announcement.id = "writingFocusAnnouncement";
    announcement.setAttribute("role", "status");
    document.body.append(switchDialog);
    $("calmRail").prepend(announcement);
    for (const [id, action] of Object.entries({writingFocusPause:"pause", writingFocusResume:"resume", writingFocusEnd:"finish",
      writingFocusStartBreak:"break", writingFocusFinish:"finish"})) $(id).onclick = () => safely(() => update(action));
    $("writingFocusSetup").onsubmit = e => {
      e.preventDefault();
      safely(() => update("start", {task:target, minutes:minutes("writingFocusMinutes"), breakMinutes:minutes("writingBreakMinutes")}));
    };
    $("writingFocusExtension").onsubmit = e => {
      e.preventDefault();
      safely(() => update("extend", {minutes:minutes("writingExtensionMinutes")}));
    };
    $("writingFocusExtend").onclick = () => {
      const form = $("writingFocusExtension");
      form.hidden = !form.hidden;
      $("writingFocusExtend").setAttribute("aria-expanded", String(!form.hidden));
      if (!form.hidden) $("writingExtensionMinutes").focus();
    };
    $("writingFocusUnassign").onclick = () => choose(null);
    $("writingFocusNote").onclick = openNote;
    $("writingFocusRetry").onclick = restore;
    $("writingFocusReturn").onclick = () => safely(async () => {
      const task = state?.task;
      await update("finish");
      returnToTask(task);
    });
    $("writingFocusReset").onclick = () => {
      if (!confirm("Reset this project’s timer? Tasks and manuscript files will not change.")) return;
      safely(() => transaction(storageKey => {
        write(storageKey, null);
        sync(null);
        error("");
      }));
    };
    window.addEventListener("storage", e => { if (e.key === key || e.key === null) restore(); });
    window.addEventListener("focus", restore);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) restore(); });
    setInterval(() => { if (timed(state)) { expire(); renderClock(); } }, 250);
    render();
  }

  return {install, choose, setProject, beforeProjectSwitch, hasSession:() => Boolean(state && state.phase !== "finished")};
})();
