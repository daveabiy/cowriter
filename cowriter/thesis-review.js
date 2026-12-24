// SPDX-License-Identifier: AGPL-3.0-or-later
const WholeThesisReview = (() => {
  let project, data, timer, error = "", revision = 0, busy = false;
  let targetQuestion = null;
  let exportMessage = "";
  let passageQuestions = null, scope = "project", status = "all", generationOpen = false;
  const drafts = new Map();
  const toneLeads = {neutral:"", direct:"Please address this directly:",
    supportive:"To help readers follow your reasoning:", socratic:"Consider how you would answer a reader who asks:"};
  const $ = id => document.getElementById(id);
  const visible = () => inspectorTab === "thesisReview" && !$("inspectorPane").classList.contains("collapsed");

  function update() {
    const button = $("wholeThesisReview");
    button.textContent = data ? `Project review · ${data.count}` : "Project review";
    button.setAttribute("aria-label", data ? `Project review; ${data.count} cross-passage questions` : "Project review");
    if (visible() && !document.activeElement?.matches(".thesis-review-list textarea, .thesis-review-list input, .thesis-review-list select")) render($("inspectorContent"));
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
      if (action==="start" || (action==="status" && data?.run?.running)) {
        const added=(result.run?.added || 0)-(action==="start"?0:data.run.added || 0);
        if(added>0)window.StudioHistory?.capture(null)("Cross-passage questions generated · "+added);
      }
      if(action==="answer")window.StudioHistory?.capture(null)("Project review answer saved");
      data = result;
      if (action === "inventory") passageQuestions = result.passage_questions;
      error = "";
      if (action === "answer") drafts.delete(fields.id);
      if (result.export_result?.error) exportMessage = result.export_result.error;
      else if (result.export_result?.path) exportMessage = `Saved ${result.export_result.count} questions to ${result.export_result.path}.`;
      else if (action === "set_auto_export") exportMessage = result.auto_export_questions ? "Auto-export enabled." : "Auto-export disabled. The existing file was not removed.";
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
    exportMessage = "";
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

  function toneControls() {
    return `<div class="trace-tone"><label>Question tone <select data-tone>
      <option value="neutral">Neutral</option><option value="direct">Direct</option>
      <option value="supportive">Supportive</option><option value="socratic">Socratic</option>
      <option value="custom">Custom prompt…</option></select></label>
      <div data-custom-tone hidden><label>Framing instructions <input maxlength="500"></label>
        <button type="button">Apply tone</button></div>
      <p data-tone-lead aria-live="polite" hidden></p><small data-tone-status role="status"></small></div>`;
  }

  function bindTone(container) {
    const select = container.querySelector("[data-tone]");
    const custom = container.querySelector("[data-custom-tone]");
    const lead = container.querySelector("[data-tone-lead]");
    const status = container.querySelector("[data-tone-status]");
    const button = custom.querySelector("button");
    const show = tone => { lead.textContent = toneLeads[tone]; lead.hidden = !lead.textContent; };
    let sequence = 0;
    select.onchange = () => {
      sequence++;
      button.disabled = false;
      status.textContent = "";
      custom.hidden = select.value !== "custom";
      show(custom.hidden ? select.value : "neutral");
    };
    button.onclick = async () => {
      const stamp = ++sequence, origin = project;
      const instruction = custom.querySelector("input").value.trim();
      if (!instruction) {
        status.textContent = "Enter a framing instruction first.";
        return;
      }
      button.disabled = true;
      status.textContent = "Choosing a framing style…";
      try {
        const response = await fetch("/api/thesis_review", {method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({project:origin, action:"trace_tone", instruction})});
        if (!response.headers.get("Content-Type")?.includes("application/json")) throw new Error("Custom tone is unavailable.");
        const result = await response.json();
        if (stamp !== sequence || origin !== project || !container.isConnected) return;
        if (!response.ok || !Object.hasOwn(toneLeads, result.tone)) throw new Error(result.error || "Could not apply the tone.");
        show(result.tone);
        status.textContent = `Applied ${result.tone} framing. The scientific question is unchanged.`;
      } catch (failure) {
        if (stamp === sequence && origin === project) status.textContent = failure.message;
      } finally {
        if (stamp === sequence) button.disabled = false;
      }
    };
  }

  function confirmChatgptReview(model) {
    return window.confirm(`Send selected excerpts from saved LaTeX to ${model} using your ChatGPT plan? ` +
      "ChatGPT sign-in does not enforce an output-token cap.");
  }

  async function trace(sentence, button) {
    const block = getActiveBlock(), origin = project;
    const output = button.nextElementSibling;
    if (!block || getEffectiveCurrentTex(block) !== block.content) {
      output.textContent = "Save the passage before tracing its evidence.";
      return;
    }
    const quote = splitLatexIntoSentences(block.content)[sentence];
    const config = llmStatus?.config;
    const fields = config?.provider && config.model ?
      {expected_provider:config.provider, expected_model:config.model} : {};
    if (config?.provider === "chatgpt") {
      if (!confirmChatgptReview(config.model)) return;
      fields.allow_chatgpt = true;
    }
    button.disabled = true;
    output.textContent = "Checking related passages…";
    try {
      const response = await fetch("/api/thesis_review", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({action:"trace", project:origin, file:block.file, block:block.id, hash:block.content_hash, quote, ...fields})});
      if (!response.headers.get("Content-Type")?.includes("application/json")) {
        throw new Error("Evidence tracing is unavailable. Restart Cowriter and reload.");
      }
      const result = await response.json();
      if (!response.ok || result.error) throw new Error(result.error || `Evidence trace failed (${response.status}).`);
      if (origin !== project) return;
      if (result.question && !busy) void request("status");
      if (!output.isConnected || getActiveBlock() !== block) return;
      const coverage = `${result.checked} comparison${result.checked === 1 ? "" : "s"} checked` +
        (result.excluded.length ? ` · ${result.excluded.length} unreadable source files` : "") +
        (result.unresolved?.length ? ` · ${result.unresolved.length} unresolved LaTeX includes` : "");
      if (!result.question) {
        output.textContent = result.checked ? `No grounded issue found in the passages checked. ${coverage}.` :
          `No related passage fit this trace. ${coverage}.`;
        return;
      }
      const q = result.question;
      output.innerHTML = `${toneControls()}<div class="rendered-prose reading-question-text">${latexToReadableHtml(q.question, false, block.file)}</div>
        <p>${escapeHtml(q.why)}</p><small>${escapeHtml(coverage)}</small>
        <details><summary>Evidence trail</summary><p>Relationship: ${escapeHtml(q.relationship)}</p>
          ${q.sources.map((ref, i) => `<p><button type="button" data-trace-source="${i}">${i ? "Open related passage" : "Open selected passage"}</button>
            <small>${escapeHtml(ref.file)} · lines ${ref.start_line}–${ref.end_line}</small></p>
            <blockquote>${escapeHtml(ref.quote)}</blockquote>`).join("")}</details>
        <button type="button" data-trace-review>Open in Project review</button>`;
      output.querySelector("[data-trace-review]").onclick = () => showQuestion(q.id);
      if (result.export_warning) showToast(result.export_warning);
      for (const link of output.querySelectorAll("[data-trace-source]")) {
        link.onclick = () => void openSource(q.sources[Number(link.dataset.traceSource)], false, output);
      }
      bindTone(output);
      typesetMath(output);
    } catch (failure) {
      if (output.isConnected && origin === project) output.textContent = failure.message;
    } finally {
      button.disabled = false;
    }
  }

  async function openSource(item, passageReview = false, margin = null) {
    const current = project;
    if (!item) return;
    try {
      const response = await fetch("/api/file?" + new URLSearchParams({path:item.file, project:current}));
      if (!response.ok) throw new Error("The linked passage is unavailable.");
      const fileData = await response.json();
      if (project !== current || !(margin ? margin.isConnected : visible())) return;
      const block = fileData.blocks?.find(b => b.start_line <= item.start_line && b.end_line >= item.end_line && b.content.includes(item.quote));
      if (!block) throw new Error("The linked passage changed. Run a new review to locate its current source.");
      RefinerUX.captureInputs();
      setFilter("all", false);
      await jumpToThesisBlock(item.file, block.index, true, fileData);
      if (passageReview && project === current && visible()) openPartnerTool("interview");
    } catch (failure) {
      if (project === current) {
        if (margin) {
          let status = margin.querySelector(".trace-link-status");
          if (!status) {
            status = document.createElement("p");
            status.className = "trace-link-status";
            margin.append(status);
          }
          status.textContent = failure.message;
        } else { error = failure.message; update(); }
      }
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
    const answered = item => !item.needs_recheck && Boolean(item.answer.trim());
    const evidenceReview = item => Boolean(item.target_quote || item.trace_dependencies);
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
    <details class="cite-card" ${exportMessage ? "open" : ""}>
      <summary>Share questions with Git</summary>
      <p>Writes <code>cowriter-questions.json</code> in the project folder with saved questions, answers, and source locations.
        Review the file before committing it. Cowriter does not push it for you.</p>
      <button type="button" data-action="export" ${busy ? "disabled" : ""}>Export now</button>
      <button type="button" data-action="set_auto_export" ${busy ? "disabled" : ""}>${data?.auto_export_questions ? "Disable" : "Enable"} auto-export</button>
      <p role="status">${escapeHtml(exportMessage)}</p>
    </details>
    <div class="thesis-review-list">${[...groups].map(([file, items]) => `<section>
      <h3 class="project-review-file">${escapeHtml(file)} <small>(${items.length})</small></h3>
      ${items.sort((a,b) => a.item.sources[0].start_line - b.item.sources[0].start_line).map(({item:q, index}) => `<article class="cite-card" data-id="${escapeHtml(q.id ?? "")}" data-origin="${q.origin}" data-revision="${q.revision ?? ""}">
        <p class="project-review-meta">${escapeHtml(location(q.sources[0]))} · ${q.target_quote ? "Evidence trace" : escapeHtml(q.category)} · ${q.needs_recheck ? "Needs recheck" : answered(q) ? evidenceReview(q) ? "Answered · manuscript revision pending" : "Answered" : "Open"}${q.pinned ? " · Pinned" : ""}</p>
        ${evidenceReview(q) ? toneControls() : ""}
        <h4 class="rendered-prose review-question-text" tabindex="-1">${latexToReadableHtml(q.question, false, file)}</h4>
        ${q.why ? `<p>${escapeHtml(q.why)}</p>` : ""}
        <ul>${q.sources.map((ref, i) => `<li><button type="button" data-action="open" data-source="${i}" data-row="${index}">${q.origin === "passage" ? "Open in AI Review" : i ? "Related passage" : "Primary passage"}</button>
          <small>${i ? `${escapeHtml(ref.file)} · ` : ""}${escapeHtml(location(ref))}</small></li>`).join("")}</ul>
        ${q.origin === "comparison" ? `<p>Relationship: ${escapeHtml(q.relationship)}</p>
        ${q.partial_index ? "<p>Generated from an incomplete index. Unreviewed passages may change the finding.</p>" : ""}
        ${q.correction ? `<p>Author correction: ${escapeHtml(q.correction.type)} · ${escapeHtml(q.correction.scope)}</p>` : ""}
        ${q.needs_recheck ? `<p>The saved evidence changed or is ambiguous. ${q.target_quote ? "Trace the current claim again." : "Run a new cross-passage review."} The previous answer is preserved below.</p>` : ""}
        ${evidenceReview(q) && q.answer ? `<p>Saved answer scope: ${escapeHtml(q.answer_scope || "These linked passages")}</p>` : ""}
        <label for="thesisAnswer_${q.id}">Your answer</label>
        <textarea id="thesisAnswer_${q.id}" class="editor-textarea" rows="2" maxlength="12000" ${q.needs_recheck ? "readonly" : ""}>${escapeHtml(q.needs_recheck ? q.answer : drafts.get(q.id)?.answer ?? q.answer)}</textarea>
        ${evidenceReview(q) && !q.needs_recheck ? `<label>Answer scope <input data-answer-scope maxlength="500"
          value="${escapeHtml(drafts.get(q.id)?.scope ?? (q.answer_scope || "These linked passages"))}"></label>` : ""}
        ${!q.needs_recheck && drafts.has(q.id) && drafts.get(q.id).revision !== q.revision ? `<p>The saved answer or decision changed. Your draft was kept. Review the saved decision before applying it.</p>
          <details><summary>Current saved answer</summary><p>${escapeHtml(q.answer || "No saved answer.")}</p></details>
          <button type="button" data-action="rebase-answer">Use draft with current revision</button>` : ""}
        ${q.history?.length ? `<details><summary>Decision history</summary>
          ${q.history.slice().reverse().map(entry => `<p>Revision ${entry.revision}: ${escapeHtml(entry.relationship)}
            ${entry.correction ? ` · ${escapeHtml(entry.correction.type)} · ${escapeHtml(entry.correction.scope)}` : ""}</p>
            ${entry.answer ? `<blockquote>${escapeHtml(entry.answer)}</blockquote><p>Scope: ${escapeHtml(entry.answer_scope || "These linked passages")}</p>` : ""}`).join("")}</details>` : ""}
        <div class="calm-actions">
          ${[...(!q.needs_recheck && (!drafts.has(q.id) || drafts.get(q.id).revision === q.revision) ? [["answer","Save answer"]] : []),
             ["pin",q.pinned ? "Unpin" : "Pin"],["dismiss","Unnecessary"],
             ...(!q.needs_recheck && (q.relationship === "inferred" || evidenceReview(q)) ?
               [["confirm","Confirm connection"],["reject","Reject connection"]].filter(([action]) =>
                 q.relationship !== (action === "confirm" ? "confirmed" : "rejected")) : [])]
            .map(([action,label]) => `<button type="button" data-action="${action}" ${busy ? "disabled" : ""}>${label}</button>`).join("")}
        </div>
        ${evidenceReview(q) && !q.needs_recheck ? `<details><summary>Correct relationship</summary>
          <label>Relationship type <select data-edge-type>${choices({"defines":"Defines","applies":"Applies",
            "depends on":"Depends on","supports":"Supports","qualifies":"Qualifies","conflicts with":"Conflicts with","other":"Other"}, q.correction?.type || "other")}</select></label>
          <label>Corrected scope <input data-edge-scope maxlength="500" value="${escapeHtml(q.correction?.scope || "")}"></label>
          <button type="button" data-action="correct" ${busy ? "disabled" : ""}>Save correction</button>
          <p>This starts a new decision revision. Any previous answer remains in history.</p></details>` : ""}` :
          answered(q) ? `<details><summary>Read answer</summary><p>${escapeHtml(q.answer)}</p></details>` : ""}
      </article>`).join("")}
    </section>`).join("")}</div>
    <details id="projectReviewGeneration" class="cite-card" ${generationOpen ? "open" : ""}>
      <summary>Generate cross-passage questions</summary>
      <p>Compare claims, assumptions, and methodological decisions from saved LaTeX across the project.
        Unsaved edits are not included. Questions are suggestions, not verification.</p>
      ${data ? `<p><strong>Selected model:</strong> ${escapeHtml(data.model || "None")} (${escapeHtml(data.provider)})</p>
        <p>Only relevant excerpts and their source IDs are sent. ${data.provider === "chatgpt" ?
          `Per run: up to ${data.limits.input.toLocaleString()} estimated input tokens and ${data.limits.calls} calls.
          ChatGPT uses your plan and does not enforce an output-token cap.` :
          `Per run: up to ${data.limits.input.toLocaleString()} estimated input and
        ${data.limits.output.toLocaleString()} reserved output tokens.
        Per request: up to ${data.limits.call_input.toLocaleString()} estimated input and
        ${data.limits.call_output.toLocaleString()} reserved output tokens within a ${data.context.toLocaleString()}-token context ceiling.`}
        Images and the full manuscript are not sent.</p>` : ""}
      ${data && !data.supported ? `<p>Select a configured local endpoint, OpenRouter, or ChatGPT sign-in in
        <button type="button" onclick="openPartnerTool('log')">Models</button>.</p>` : ""}
      <div class="calm-actions">
        <button type="button" data-action="start" class="primary" ${!data?.supported || busy || run?.running ? "disabled" : ""}>Generate questions</button>
        ${run?.running ? `<button type="button" data-action="stop" ${busy || run.stop ? "disabled" : ""}>Stop</button>` : ""}
        <button type="button" data-action="status" ${busy ? "disabled" : ""}>Refresh</button>
      </div>
      <div role="status">${run ? `<p><strong>${escapeHtml(run.phase)}</strong> · ${run.indexed}/${run.files} files indexed ·
        ${run.checked}/${run.candidates} comparisons checked · ${run.added} questions saved this run.</p>
        ${run.model !== data.model ? `<p>Run model: ${escapeHtml(run.model)}</p>` : ""}
        <p>${run.input.toLocaleString()} estimated input tokens across ${run.calls} calls · ${run.provider === "chatgpt" ?
          "ChatGPT plan; no enforced output-token cap" : `${run.output.toLocaleString()} output tokens reserved`}.</p>
        ${Object.keys(run.reported).length ? `<p>Provider reported: ${run.reported.input_tokens ?? "—"} input · ${run.reported.output_tokens ?? "—"} output tokens.</p>` : ""}
        ${run.excluded.length ? `<p>Excluded files: ${escapeHtml(run.excluded.join(", "))}</p>` : ""}
        ${run.unresolved?.length ? `<p>Unresolved LaTeX includes: ${escapeHtml(run.unresolved.join(", "))}. Reference-based comparisons were skipped.</p>` : ""}
        ${run.excluded.length && !run.unresolved?.length ? "<p>The index is incomplete. Reference-based comparisons were skipped.</p>" : ""}
        ${!run.running && run.checked < run.candidates ? `<p>${run.candidates - run.checked} comparisons were not checked.</p>` : ""}
        ${run.skipped ? `<p>${run.skipped} comparisons did not fit the remaining input or context budget.</p>` : ""}
        ${run.stale || run.invalid ? `<p>${run.stale} stale and ${run.invalid} invalid results were not saved.</p>` : ""}
        ${run.stop && run.running ? "<p>No new comparisons will start. The current model request may still finish.</p>" : ""}
        ${run.error ? `<p>${escapeHtml(run.error)}</p>` : ""}` : ""}</div>
      ${run?.export_warning ? `<p role="status">${escapeHtml(run.export_warning)}</p>` : ""}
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
        if (action === "set_auto_export") {
          void request(action, {enabled:!data?.auto_export_questions});
          return;
        }
        if (action === "open") {
          const row = rows[Number(button.dataset.row)];
          void openSource(row.sources[Number(button.dataset.source)], row.origin === "passage");
          return;
        }
        const card = button.closest("article");
        const q = data?.questions.find(item => item.id === card?.dataset.id);
        if (!q) {
          const fields = action === "start" ? {expected_provider:data.provider, expected_model:data.model} : {};
          if (action === "start" && data.provider === "chatgpt") {
            if (!confirmChatgptReview(data.model)) return;
            fields.allow_chatgpt = true;
          }
          void request(action, fields);
          return;
        }
        if (action === "rebase-answer") {
          drafts.get(q.id).revision = q.revision;
          render(pane);
          return;
        }
        const fields = {id:q.id, revision:Number(card.dataset.revision)};
        if (action === "answer") {
          fields.revision = drafts.get(q.id)?.revision ?? fields.revision;
          fields.answer = card.querySelector("textarea").value;
          fields.answer_scope = card.querySelector("[data-answer-scope]")?.value;
        }
        if (action === "correct") {
          fields.edge_type = card.querySelector("[data-edge-type]").value;
          fields.edge_scope = card.querySelector("[data-edge-scope]").value;
        }
        void request(action, fields);
      };
    });
    pane.querySelectorAll(".trace-tone").forEach(bindTone);
    pane.querySelectorAll(".thesis-review-list textarea, [data-answer-scope]").forEach(input => {
      input.oninput = () => {
        const card = input.closest("article"), q = data?.questions.find(item => item.id === card.dataset.id);
        if (!q) return;
        drafts.set(q.id, {revision:drafts.get(q.id)?.revision ?? Number(card.dataset.revision), answer:card.querySelector("textarea").value,
          scope:card.querySelector("[data-answer-scope]")?.value});
      };
    });
    typesetMath(pane);
    if (targetQuestion) {
      [...pane.querySelectorAll("article")].find(el => el.dataset.id === targetQuestion)?.querySelector("h4").focus();
      targetQuestion = null;
    }
  }

  return {setProject, refresh: () => request("status"), render, showQuestion, toggle, open, trace, primaryLink: block => `<div id="wholeThesisPrimaryLinks">${linksFor(block)}</div>`};
})();
