// SPDX-License-Identifier: AGPL-3.0-or-later
const WritingCalendar = (() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const minute = 60000;
  const encoder = new TextEncoder();
  let task, save, opener, preview, busy = false;

  function localCandidates(day, time) {
    const date = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
    const clock = /^(\d{2}):(\d{2})$/.exec(time);
    if (!date || !clock) throw new Error("Choose a date and start time.");
    const [, y, m, d] = date.map(Number), [, h, min] = clock.map(Number);
    if (y < 1970 || y > 9998) throw new Error("Choose a year between 1970 and 9998.");
    const wall = Date.UTC(y, m - 1, d, h, min);
    if (new Date(wall).toISOString().slice(0, 16) !== `${day}T${time}`) throw new Error("Choose a valid date and time.");
    const matches = [];
    // Match the local clock, not Date's silent gap/fold normalization.
    for (let delta = -24 * 60; delta <= 24 * 60; delta++) {
      const instant = wall + delta * minute;
      const local = new Date(instant);
      if (local.getFullYear() === y && local.getMonth() === m - 1 && local.getDate() === d &&
          local.getHours() === h && local.getMinutes() === min && local.getSeconds() === 0) matches.push(instant);
    }
    if (!matches.length) throw new Error("That local time does not exist in this time zone. Choose a different start time.");
    return matches;
  }

  function integer(value, limit, label) {
    if (!Number.isInteger(value) || value < 1 || value > limit) {
      throw new Error(`${label} must be 1 to ${limit} whole minutes.`);
    }
    return value;
  }

  function stamp(value) {
    return new Date(value).toISOString().replace(/[-:]|\.\d{3}/g, "");
  }

  function text(value) {
    return value.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, "")
      .replace(/\\/g, "\\\\").replace(/\r\n|\r|\n/g, "\\n").replace(/[,;]/g, "\\$&");
  }

  function fold(line) {
    let bytes = 0, result = "";
    for (const ch of line) {
      const length = encoder.encode(ch).length;
      if (bytes + length > 75) {
        result += "\r\n ";
        bytes = 1;
      }
      result += ch;
      bytes += length;
    }
    return result;
  }

  function serialize(event) {
    if (!/^[a-f0-9]{32}$/.test(event.id)) throw new Error("The saved schedule did not return a valid event ID.");
    const duration = integer(event.minutes, 1440, "Duration");
    const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Cowriter//Writing session//EN", "BEGIN:VEVENT",
      `UID:${event.id}@cowriter.local`, `DTSTAMP:${stamp(event.updated_at)}`, `DTSTART:${stamp(event.start_ms)}`,
      `DTEND:${stamp(event.start_ms + duration * minute)}`, `SUMMARY:${text(event.title)}`];
    if (event.description) lines.push(`DESCRIPTION:${text(event.description)}`);
    if (event.alarm !== null && event.alarm !== undefined) {
      const alarm = integer(event.alarm, 1440, "Reminder");
      lines.push("BEGIN:VALARM", `TRIGGER:-PT${alarm}M`, "ACTION:DISPLAY", `DESCRIPTION:${text(event.title)}`, "END:VALARM");
    }
    return [...lines, "END:VEVENT", "END:VCALENDAR"].map(fold).join("\r\n") + "\r\n";
  }

  function showTime(value, zone = Intl.DateTimeFormat().resolvedOptions().timeZone) {
    return new Intl.DateTimeFormat(undefined, {timeZone:zone, dateStyle:"medium", timeStyle:"short"}).format(value);
  }

  function localOffset(value) {
    return new Intl.DateTimeFormat(undefined, {timeZoneName:"shortOffset"}).formatToParts(value)
      .find(part => part.type === "timeZoneName").value;
  }

  function report(message) {
    $("writingScheduleStatus").textContent = message;
  }

  function invalidate() {
    preview = null;
    $("writingSchedulePreview").hidden = true;
    $("writingSaveSchedule").disabled = true;
    $("writingDownloadEvent").disabled = true;
  }

  function refreshSessions(id) {
    const select = $("writingSavedSessions");
    select.replaceChildren(new Option("New session", ""));
    for (const session of task.sessions || []) {
      select.add(new Option(`${showTime(session.start_ms)} (${localOffset(session.start_ms)}) · ${session.minutes} min`, session.id));
    }
    select.value = id || "";
  }

  function resetTimeChoice() {
    $("writingScheduleOffset").replaceChildren();
    $("writingScheduleFold").hidden = true;
  }

  function loadSession() {
    const session = task.sessions?.find(s => s.id === $("writingSavedSessions").value);
    const date = new Date(session?.start_ms ?? Date.now());
    $("writingScheduleDate").value = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    $("writingScheduleTime").value = session ? `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}` : "";
    $("writingScheduleMinutes").value = session?.minutes ?? 25;
    resetTimeChoice();
    invalidate();
    report("");
  }

  function draft() {
    const matches = localCandidates($("writingScheduleDate").value, $("writingScheduleTime").value);
    const id = $("writingSavedSessions").value || null;
    const saved = task.sessions?.find(s => s.id === id);
    if (matches.length > 1) {
      const select = $("writingScheduleOffset");
      if ($("writingScheduleFold").hidden) {
        select.replaceChildren(new Option("Choose an occurrence", ""));
        matches.forEach((ms, i) => select.add(new Option(`${i + 1}: ${localOffset(ms)}`, String(ms))));
        const savedTime = matches.find(ms => ms === saved?.start_ms);
        if (savedTime !== undefined) select.value = String(savedTime);
        $("writingScheduleFold").hidden = false;
      }
      if (!select.value) throw new Error("This clock time occurs twice. Choose the intended offset and preview again.");
    }
    const start_ms = matches.length === 1 ? matches[0] : Number($("writingScheduleOffset").value);
    const minutes = integer($("writingScheduleMinutes").valueAsNumber, 1440, "Duration");
    const alarm = $("writingExportAlarm").checked ? integer($("writingAlarmMinutes").valueAsNumber, 1440, "Reminder") : null;
    const description = [
      $("writingExportNotes").checked && task.notes ? task.notes : "",
      $("writingExportPassage").checked && task.passage?.file ? `Passage file: ${task.passage.file}` : ""
    ].filter(Boolean).join("\n\n");
    return {id, start_ms, minutes, alarm, description, title:task.title};
  }

  function showPreview() {
    invalidate();
    try {
      preview = draft();
      const values = {
        writingPreviewTitle:preview.title,
        writingPreviewStart:`${showTime(preview.start_ms)} (${localOffset(preview.start_ms)})`,
        writingPreviewEnd:`${showTime(preview.start_ms + preview.minutes * minute)} (${localOffset(preview.start_ms + preview.minutes * minute)})`,
        writingPreviewLength:`${preview.minutes} minutes`,
        writingPreviewDescription:preview.description || "None",
        writingPreviewAlarm:preview.alarm === null ? "None" : `${preview.alarm} minutes before`
      };
      for (const [id, value] of Object.entries(values)) $(id).textContent = value;
      $("writingSchedulePreview").hidden = false;
      $("writingSaveSchedule").disabled = false;
      $("writingDownloadEvent").disabled = false;
      report("Calendar event preview ready.");
    } catch (error) {
      report(error.message);
    }
  }

  function download(event) {
    const blob = new Blob([serialize(event)], {type:"text/calendar;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `cowriter-session-${stamp(event.start_ms).slice(0, 8)}.ics`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function commit(exportEvent) {
    if (!preview || busy) return;
    const requestTask = task, snapshot = preview;
    busy = true;
    $("writingScheduleFields").disabled = true;
    $("writingSaveSchedule").disabled = true;
    $("writingDownloadEvent").disabled = true;
    report("Saving scheduled session…");
    try {
      const {id, start_ms, minutes} = snapshot;
      let session = requestTask.sessions?.find(s => s.id === id && s.start_ms === start_ms && s.minutes === minutes);
      if (!session) {
        const result = await save(requestTask, {id, start_ms, minutes});
        if (task !== requestTask) return;
        if (!result.session?.id) throw new Error("Cowriter did not confirm the schedule was saved. Refresh project tasks before retrying.");
        task = result.task;
        session = result.session;
      }
      refreshSessions(session.id);
      preview = {...snapshot, id:session.id};
      if (exportEvent) download({...preview, ...session});
      report(exportEvent ? "Download started. Import the .ics file in your calendar app." : "Session saved to this project.");
    } catch (error) {
      if (task === requestTask) report(error.message);
      else if (task && task.id === requestTask.id) report(error.message);
    } finally {
      busy = false;
      $("writingScheduleFields").disabled = false;
      $("writingSaveSchedule").disabled = !preview;
      $("writingDownloadEvent").disabled = !preview;
    }
  }

  function open(selected, button) {
    if (busy) return;
    task = selected;
    opener = button;
    $("writingScheduleTask").textContent = selected.title;
    $("writingScheduleZone").textContent = Intl.DateTimeFormat().resolvedOptions().timeZone;
    $("writingSchedulePrivacy").open = false;
    $("writingExportNotes").checked = $("writingExportPassage").checked = $("writingExportAlarm").checked = false;
    $("writingExportNotes").disabled = !selected.notes;
    $("writingExportPassage").disabled = !selected.passage?.file;
    $("writingAlarmMinutes").value = 10;
    $("writingAlarmMinutes").disabled = true;
    $("writingAlarmLead").hidden = true;
    refreshSessions(selected.sessions?.at(-1)?.id);
    loadSession();
    $("writingScheduleDialog").showModal();
  }

  function close() {
    task = null;
    if ($("writingScheduleDialog").open) $("writingScheduleDialog").close();
  }

  function install(saveSchedule) {
    save = saveSchedule;
    const dialog = document.createElement("dialog");
    dialog.id = "writingScheduleDialog";
    dialog.setAttribute("aria-labelledby", "writingScheduleTitle");
    dialog.innerHTML = `
      <h2 id="writingScheduleTitle">Schedule session</h2>
      <p id="writingScheduleTask"></p>
      <p>Time zone: <strong id="writingScheduleZone"></strong></p>
      <form id="writingScheduleForm" class="writing-form" novalidate>
        <fieldset id="writingScheduleFields" class="writing-form">
          <legend>Session details</legend>
          <label for="writingSavedSessions">Saved sessions</label><select id="writingSavedSessions"></select>
          <div class="writing-schedule-fields">
            <label>Session date <input id="writingScheduleDate" type="date" min="1970-01-01" max="9998-12-31" required></label>
            <label>Start time <input id="writingScheduleTime" type="time" required></label>
            <label id="writingScheduleFold" hidden>Which occurrence? <select id="writingScheduleOffset"></select></label>
            <label>Duration in minutes <input id="writingScheduleMinutes" type="number" min="1" max="1440" step="1" required></label>
          </div>
          <details id="writingSchedulePrivacy">
            <summary>Optional calendar export content</summary>
            <div class="writing-form">
              <p>A calendar service may store the information you import.</p>
              <label><input id="writingExportNotes" type="checkbox"> Include task notes</label>
              <label><input id="writingExportPassage" type="checkbox"> Include relative passage filename</label>
              <label><input id="writingExportAlarm" type="checkbox"> Add calendar reminder</label>
              <label id="writingAlarmLead" hidden>Minutes before <input id="writingAlarmMinutes" type="number" min="1" max="1440" step="1"></label>
            </div>
          </details>
          <button type="submit">Preview calendar event</button>
        </fieldset>
      </form>
      <section id="writingSchedulePreview" aria-label="Calendar event preview" hidden>
        <dl>
          <dt>Title</dt><dd id="writingPreviewTitle"></dd>
          <dt>Starts</dt><dd id="writingPreviewStart"></dd>
          <dt>Ends</dt><dd id="writingPreviewEnd"></dd>
          <dt>Duration</dt><dd id="writingPreviewLength"></dd>
          <dt>Description</dt><dd id="writingPreviewDescription"></dd>
          <dt>Calendar reminder</dt><dd id="writingPreviewAlarm"></dd>
        </dl>
      </section>
      <p id="writingScheduleStatus" role="status"></p>
      <div class="calm-actions">
        <button type="button" id="writingSaveSchedule" disabled>Save schedule</button>
        <button type="button" id="writingDownloadEvent" class="primary" disabled>Download calendar event</button>
        <button type="button" id="writingCloseSchedule">Close</button>
      </div>
      <p>Download saves the schedule and exports an .ics file; it does not add it to a calendar. Import and reimport behavior varies by calendar app.</p>`;
    document.body.append(dialog);
    $("writingScheduleForm").onsubmit = e => { e.preventDefault(); showPreview(); };
    $("writingScheduleForm").oninput = e => {
      if (["writingScheduleDate","writingScheduleTime"].includes(e.target.id)) resetTimeChoice();
      if (e.target.id === "writingExportAlarm") {
        $("writingAlarmMinutes").disabled = !$("writingExportAlarm").checked;
        $("writingAlarmLead").hidden = !$("writingExportAlarm").checked;
      }
      invalidate();
    };
    $("writingSavedSessions").onchange = loadSession;
    $("writingSaveSchedule").onclick = () => commit(false);
    $("writingDownloadEvent").onclick = () => commit(true);
    $("writingCloseSchedule").onclick = () => dialog.close();
    dialog.addEventListener("close", () => {
      if (opener?.isConnected) opener.focus();
      else if (task) {
        [...document.querySelectorAll('button[data-action="schedule"]')]
          .find(button => button.dataset.task === task.id)?.focus();
      }
      task = null;
      opener = null;
    });
  }

  return {localCandidates, serialize, install, open, close};
})();

if (typeof module !== "undefined") module.exports = WritingCalendar;
