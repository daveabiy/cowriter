// SPDX-License-Identifier: AGPL-3.0-or-later
const WholeThesisReview = (() => {
  let project, data, timer, error = "", revision = 0, busy = false;
  let targetQuestion = null;
  let passageQuestions = null, scope = "project", status = "all", generationOpen = false;
  const drafts = new Map();
  const $ = id => document.getElementById(id);
  const visible = () => inspectorTab === "thesisReview" && !$("inspectorPane").classList.contains("collapsed");

  function update() {
    const button = $("wholeThesisReview");
    button.textContent = data ? `Project review · ${data.count}` : "Project review";
    button.setAttribute("aria-label", data ? `Project review; ${data.count} cross-passage questions` : "Project review");
    if (visible() && !document.activeElement?.matches(".thesis-review-list textarea")) render($("inspectorContent"));
    if (!visible() && inspectorTab === "partner" && partnerSubTab === "interview") {
      const links = $("wholeThesisPrimaryLinks");
      if (links) links.innerHTML = linksFor(getActiveBlock());
    }
  }

  async function request(action, fields = {}) {
    clearTimeout(timer);
    const stamp = ++revision, current = project;
    if (!current) return;
    if (action !== "status") {
      busy = true;
      update();
    }
    try {
      const response = await fetch("/api/thesis_review", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({project:current, action, ...fields})});
      if (!response.headers.get("Content-Type")?.includes("application/json")) {
        throw new Error("Project review is unavailable. Restart Cowriter and reload.");
      }
      const result = await response.json();
      if (!response.ok || result.error) throw new Error(result.error || `Review request failed (${response.status}).`);
      if (stamp !== revision) return;
      data = result;
      if (action === "inventory") passageQuestions = result.passage_questions;
      error = "";
      if (action === "answer") drafts.delete(fields.id);
    } catch (failure) {
      if (stamp === revision) error = failure.message;
    } finally {
      if (stamp === revision) {
        busy = false;
        update();
        if (data?.run?.running && !error) timer = setTimeout(() => { void request("status"); }, 1000);
      }
    }
  }

  function setProject(id) {
    if (id === project) return;
    clearTimeout(timer);
    project = id;
    revision++;
    data = null;
    passageQuestions = null;
    scope = "project";
    status = "all";
    generationOpen = false;
    targetQuestion = null;
    error = "";
    busy = false;
    drafts.clear();
    update();
    void request("status");
  }

  function linksFor(block) {
    if (!block) return "";
    return (data?.questions || []).filter(({sources:[ref]}) => ref.file === block.file &&
      block.start_line <= ref.start_line && block.end_line >= ref.end_line && block.content.includes(ref.quote))
      .map(q => `<button type="button" data-id="${escapeHtml(q.id)}" onclick="WholeThesisReview.showQuestion(this.dataset.id)">Open saved thesis question</button>`).join("");
  }

  function showQuestion(id) {
    targetQuestion = id;
    open("project");
  }

  function toggle() {
    if (visible()) closeInspector();
    else open("project");
  }

  function open(nextScope) {
    scope = nextScope;
    status = "all";
    setInspector("thesisReview");
    if (!busy) void request("inventory");
  }

  async function openSource(item, passageReview = false) {
    const current = project;
    if (!item) return;
    try {
      const response = await fetch("/api/file?" + new URLSearchParams({path:item.file, project:current}));
      if (!response.ok) throw new Error("The linked passage is unavailable.");
      const fileData = await response.json();
      if (project !== current || !visible()) return;
      const block = fileData.blocks?.find(b => b.start_line <= item.start_line && b.end_line >= item.end_line && b.content.includes(item.quote));
      if (!block) throw new Error("The linked passage changed. Run a new review to locate its current source.");
      RefinerUX.captureInputs();
      setFilter("all", false);
      await jumpToThesisBlock(item.file, block.index, true, fileData);
      if (passageReview && project === current && visible()) openPartnerTool("interview");
    } catch (failure) {
      if (project === current) { error = failure.message; update(); }
    }
  }

  function render(pane) {
    const run = data?.run;
    const active = getActiveBlock();
    const entries = [
      ...(passageQuestions || []).map(item => ({...item, origin:"passage"})),
      ...(data?.questions || []).map(item => ({...item, origin:"comparison", category:"Cross-passage review"}))
    ].filter(item => scope === "project" || item.sources.some(ref => ref.file === active?.file &&
      (scope === "file" || scope === "section" && ref.section === active.section ||
       scope === "passage" && ref.start_line <= active.end_line && ref.end_line >= active.start_line)));
    const answered = item => Boolean(item.answer.trim());
    const rows = status === "all" ? entries : entries.filter(item => status === "pinned" ? item.pinned : answered(item) === (status === "answered"));
    const groups = new Map();
    for (const [index, item] of rows.entries()) {
      const file = item.sources[0].file;
      if (!groups.has(file)) groups.set(file, []);
      groups.get(file).push({item, index});
    }
    const location = ref => `${ref.section ? ref.section + " · " : ""}line${ref.start_line !== ref.end_line ? "s" : ""} ${ref.start_line}${ref.start_line !== ref.end_line ? `–${ref.end_line}` : ""}`;
    const choices = (values, value) => Object.entries(values).map(([key,label]) =>
      `<option value="${key}" ${key === value ? "selected" : ""}>${label}</option>`).join("");
    pane.innerHTML = `<div class="cite-card">
      <h3>Question summary</h3>
      <p>Browse saved passage and cross-passage questions. Browsing does not use a model.</p>
      <div class="calm-actions"><div><label for="projectReviewScope">Scope</label> <select id="projectReviewScope">${choices({project:"Entire project", file:"Current file", section:"Current section", passage:"Current passage"}, scope)}</select></div>
      <div><label for="projectReviewStatus">Status</label> <select id="projectReviewStatus">${choices({all:"All questions", open:"Open", answered:"Answered", pinned:"Pinned"}, status)}</select></div>
      <button type="button" data-action="inventory" ${busy ? "disabled" : ""}>Refresh list</button>
      <button type="button" id="projectReviewTools">Generation options${run?.running ? " · Running" : ""}</button></div>
      <p role="status">${error ? escapeHtml(error) : passageQuestions === null ? "Loading saved questions…" :
        `${entries.length} saved · ${entries.filter(q => !answered(q)).length} open · ${entries.filter(answered).length} answered`}</p>
      ${passageQuestions !== null && !rows.length ? "<p>No saved questions match this view.</p>" : ""}
    </div>
    <div class="thesis-review-list">${[...groups].map(([file, items]) => `<section>
      <h3 class="project-review-file">${escapeHtml(file)} <small>(${items.length})</small></h3>
      ${items.sort((a,b) => a.item.sources[0].start_line - b.item.sources[0].start_line).map(({item:q, index}) => `<article class="cite-card" data-id="${escapeHtml(q.id ?? "")}" data-origin="${q.origin}">
        <p class="project-review-meta">${escapeHtml(location(q.sources[0]))} · ${escapeHtml(q.category)} · ${answered(q) ? "Answered" : "Open"}${q.pinned ? " · Pinned" : ""}</p>
        <h4 class="rendered-prose review-question-text" tabindex="-1">${latexToReadableHtml(q.question, false, file)}</h4>
        ${q.why ? `<p>${escapeHtml(q.why)}</p>` : ""}
        <ul>${q.sources.map((ref, i) => `<li><button type="button" data-action="open" data-source="${i}" data-row="${index}">${q.origin === "passage" ? "Open in AI Review" : i ? "Related passage" : "Primary passage"}</button>
          <small>${i ? `${escapeHtml(ref.file)} · ` : ""}${escapeHtml(location(ref))}</small></li>`).join("")}</ul>
        ${q.origin === "comparison" ? `<p>Relationship: ${escapeHtml(q.relationship)}</p>
        <label for="thesisAnswer_${q.id}">Your answer</label>
        <textarea id="thesisAnswer_${q.id}" class="editor-textarea" rows="2" maxlength="12000">${escapeHtml(drafts.get(q.id) ?? q.answer)}</textarea>
        <div class="calm-actions">
          ${[["answer","Save answer"],["pin",q.pinned ? "Unpin" : "Pin"],["dismiss","Unnecessary"],
             ...(q.relationship === "inferred" ? [["confirm","Confirm connection"],["reject","Reject connection"]] : [])]
            .map(([action,label]) => `<button type="button" data-action="${action}" ${busy ? "disabled" : ""}>${label}</button>`).join("")}
        </div>` : answered(q) ? `<details><summary>Read answer</summary><p>${escapeHtml(q.answer)}</p></details>` : ""}
      </article>`).join("")}
    </section>`).join("")}</div>
    <details id="projectReviewGeneration" class="cite-card" ${generationOpen ? "open" : ""}>
      <summary>Generate cross-passage questions</summary>
      <p>Compare related passages from saved LaTeX across the project. Unsaved edits are not included.</p>
      ${data ? `<p><strong>Selected model:</strong> ${escapeHtml(data.model || "None")} (${escapeHtml(data.provider)})</p>
        <p>Only relevant excerpts and their source IDs are sent. Per run: up to ${data.limits.input.toLocaleString()} estimated input and
        ${data.limits.output.toLocaleString()} reserved output tokens.
        Per request: up to ${data.limits.call_input.toLocaleString()} estimated input and
        ${data.limits.call_output.toLocaleString()} reserved output tokens within a ${data.context.toLocaleString()}-token context ceiling.
        Images and the full manuscript are not sent.</p>` : ""}
      ${data && !data.supported ? "<p>Select a vLLM-compatible endpoint or OpenRouter; the other connections cannot guarantee this output budget.</p>" : ""}
      <div class="calm-actions">
        <button type="button" data-action="start" class="primary" ${!data?.supported || busy || run?.running ? "disabled" : ""}>Generate questions</button>
        ${run?.running ? `<button type="button" data-action="stop" ${busy || run.stop ? "disabled" : ""}>Stop</button>` : ""}
        <button type="button" data-action="status" ${busy ? "disabled" : ""}>Refresh</button>
      </div>
      <div role="status">${run ? `<p><strong>${escapeHtml(run.phase)}</strong> · ${run.indexed}/${run.files} files indexed ·
        ${run.checked}/${run.candidates} comparisons checked · ${run.added} questions saved this run.</p>
        ${run.model !== data.model ? `<p>Run model: ${escapeHtml(run.model)}</p>` : ""}
        <p>${run.input.toLocaleString()} estimated input tokens · ${run.output.toLocaleString()} output tokens reserved across ${run.calls} calls.</p>
        ${Object.keys(run.reported).length ? `<p>Provider reported: ${run.reported.input_tokens ?? "—"} input · ${run.reported.output_tokens ?? "—"} output tokens.</p>` : ""}
        ${run.excluded.length ? `<p>Excluded files: ${escapeHtml(run.excluded.join(", "))}</p>` : ""}
        ${!run.running && run.checked < run.candidates ? `<p>${run.candidates - run.checked} comparisons were not checked.</p>` : ""}
        ${run.skipped ? `<p>${run.skipped} comparisons did not fit the remaining input or context budget.</p>` : ""}
        ${run.stale || run.invalid ? `<p>${run.stale} stale and ${run.invalid} invalid results were not saved.</p>` : ""}
        ${run.stop && run.running ? "<p>No new comparisons will start. The current model request may still finish.</p>" : ""}
        ${run.error ? `<p>${escapeHtml(run.error)}</p>` : ""}` : ""}</div>
    </details>`;
    $("projectReviewScope").onchange = event => { scope = event.target.value; render(pane); $("projectReviewScope").focus(); };
    $("projectReviewStatus").onchange = event => { status = event.target.value; render(pane); $("projectReviewStatus").focus(); };
    $("projectReviewTools").onclick = () => {
      const tools = $("projectReviewGeneration");
      tools.open = generationOpen = true;
      tools.querySelector("summary").focus();
    };
    $("projectReviewGeneration").ontoggle = event => { if (event.target.isConnected) generationOpen = event.target.open; };
    pane.querySelectorAll("[data-action]").forEach(button => {
      button.onclick = () => {
        if (busy) return;
        const {action} = button.dataset;
        if (action === "open") {
          const row = rows[Number(button.dataset.row)];
          void openSource(row.sources[Number(button.dataset.source)], row.origin === "passage");
          return;
        }
        const card = button.closest("article");
        const q = data?.questions.find(item => item.id === card?.dataset.id);
        if (!q) {
          void request(action, action === "start" ? {expected_provider:data.provider, expected_model:data.model} : {});
          return;
        }
        void request(action, {id:q.id, revision:q.revision, answer:card.querySelector("textarea").value});
      };
    });
    pane.querySelectorAll(".thesis-review-list textarea").forEach(input => {
      input.oninput = () => drafts.set(input.closest("article").dataset.id, input.value);
    });
    typesetMath(pane);
    if (targetQuestion) {
      [...pane.querySelectorAll("article")].find(el => el.dataset.id === targetQuestion)?.querySelector("h4").focus();
      targetQuestion = null;
    }
  }

  return {setProject, render, showQuestion, toggle, open, primaryLink: block => `<div id="wholeThesisPrimaryLinks">${linksFor(block)}</div>`};
})();
