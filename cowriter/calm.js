// SPDX-License-Identifier: AGPL-3.0-or-later
/* Progressive enhancement for the classic Refiner UI. No automatic AI requests. */
window.RefinerUX = (() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const esc = text => String(text ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  let repo = "", db = null, storageWarning = "", writeChain = Promise.resolve();
  let storageKey = "", persistTimer = null, otherCopies = [], applyingTranscript = false, transcriptToken = 0;
  let saved = {drafts: {}, fields: {}, resume: null, transcript: null, prefs: {}};
  let autosaveTimer = null;
  let resumeCandidate = null, rendered = null, renderEpoch = 0, lastView = "", deferred = false;
  let lastActivity = Date.now(), reminderDue = Infinity, reminderVisible = false;
  let interaction = false, loadingFile = 0, serial = 0, speechToken = 0;
  const tasks = new Map(), compileState = new Map(), chapterProgress = new Map();
  let questionAudio = null, questionAudioUrl = null, speechController = null;
  let recording = null, speechQueue = [], lastSpeech = null, recorderPending = false;

  function origin(b, q = null) {
    return {file: b.file, block: b.id, index: b.index, hash: b.content_hash,
      question: q?.id || null, revision: q?.answer_revision || 0};
  }
  function key(ctx) { return JSON.stringify([ctx.file, ctx.block, ctx.question || "editor"]); }
  function sameBlock(ctx) { const b = getActiveBlock(); return b && currentFile === ctx.file && b.id === ctx.block; }
  function sameInput(op) { return sameBlock(op.ctx) && getEffectiveCurrentTex(getActiveBlock()) === op.input; }
  function viewKey() { return [currentFile, getActiveBlock()?.id, inspectorTab, partnerSubTab].join("|"); }
  function activeInput() { return document.activeElement?.matches("textarea,input:not([type=checkbox])"); }
  function message(text) { $("calmStatus").textContent = text; }

  async function init(repositoryId) {
    clearTimeout(autosaveTimer);
    toolPositions.clear();
    WholeThesisReview.setProject(repositoryId);
    for (const [id, op] of tasks) if (op.task === "similarity") {
      op.controller.abort();
      tasks.delete(id);
    }
    WritingPlanner.setProject(repositoryId);
    repo = repositoryId || location.pathname;
    saved = {drafts: {}, fields: {}, resume: null, transcript: null, prefs: {}};
    try {
      db = await new Promise((resolve, reject) => {
        const request = indexedDB.open("thesis-refiner-calm", 1);
        request.onupgradeneeded = () => request.result.createObjectStore("workspace");
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
        request.onblocked = () => reject(new Error("Recovery storage blocked by another tab"));
      });
      const copies = await new Promise((resolve, reject) => {
        const store = db.transaction("workspace").objectStore("workspace");
        const keys = store.getAllKeys(), values = store.getAll();
        values.onsuccess = () => resolve(values.result.map((state, i) => ({id: keys.result[i], state})).filter(c => c.id === repo || String(c.id).startsWith(repo + ":")));
        values.onerror = () => reject(values.error);
      });
      otherCopies = copies.sort((a, b) => (b.state._savedAt || 0) - (a.state._savedAt || 0));
      const state = otherCopies[0]?.state;
      if (state?.version === 1) saved = {...saved, ...state, prefs: state.prefs || {}};
      // Each page owns a separate snapshot, including duplicated tabs. Never overwrite another tab's recovery.
      storageKey = repo + ":" + (globalThis.crypto?.randomUUID?.() || Date.now() + "-" + Math.random());
    } catch (error) {
      storageWarning = "Browser recovery unavailable. Keep this tab open and save/export your work.";
    }
    resumeCandidate = saved.resume?.file && saved.resume?.block ? saved.resume : null;
    if (resumeCandidate) {
      try {
        const response = await fetch("/api/file?path=" + encodeURIComponent(resumeCandidate.file));
        if (!response.ok) throw new Error("Saved destination is unavailable; recovery copies remain in preferences.");
        const data = await response.json();
        const blocks = data.blocks || [];
        const match = blocks.find(b => b.id === resumeCandidate.block);
        const block = match || blocks.find(b => b.kind !== "comment") || blocks[0];
        if (!block) throw new Error("Saved passage is unavailable. Recovery copies are still available.");
        if (!match || block.content_hash !== resumeCandidate.hash) {
          resumeCandidate = {...resumeCandidate, ...origin(block), position: null};
          message(match ? "The passage changed since your last visit. Resume will open the passage." :
            "The saved passage moved. Resume will open the section.");
        }
        resumeCandidate.label = manuscriptLabel(block);
      } catch (error) {
        resumeCandidate = null;
        message(error.message);
      }
    }
    applyPreferences(true); $("passageAutosave").checked = Boolean(saved.prefs.autosave);
    renderRail(); scheduleReminder();
  }
  function persist() {
    clearTimeout(persistTimer);
    persistTimer = setTimeout(flushPersistence, 120);
  }
  function flushPersistence() {
    clearTimeout(persistTimer); persistTimer = null;
    if (!db || !storageKey) return writeChain;
    const snapshot = JSON.parse(JSON.stringify({...saved, version: 1, _savedAt: Date.now()}));
    writeChain = writeChain.catch(() => {}).then(() => new Promise((resolve, reject) => {
      const tx = db.transaction("workspace", "readwrite");
      tx.objectStore("workspace").put(snapshot, storageKey);
      tx.oncomplete = () => {
        for (const [id, record] of Object.entries(snapshot.drafts)) {
          if (record.ctx.question && record.state === "local" && sameBlock(record.ctx) && saved.drafts[id]?.text === record.text) {
            setAnswerStatus(record.ctx.question, "Answer draft · local recovery saved");
          }
        }
        resolve();
      };
      tx.onerror = () => reject(tx.error); tx.onabort = () => reject(tx.error);
    })).catch(() => {
      storageWarning = "Recovery copy could not be stored. Save or export before leaving.";
      $("calmStorage").textContent = storageWarning;
      $("calmStorageWarning").textContent = storageWarning;
    });
    return writeChain;
  }
  function fieldId(id, ctx = rendered) { return ctx ? `${ctx.file}|${ctx.block}|${id}` : ""; }
  function answerRecord(b, q) {
    const ctx = origin(b, q), k = key(ctx), old = saved.drafts[k];
    if (old) return old;
    return {ctx, text: q.answer || "", baseAnswer: q.answer || "", state: "saved", updated: Date.now()};
  }
  function captureAnswer(element, b = getActiveBlock(), userInput = false) {
    if (!b) return;
    const qid = element.id.slice(6), q = b.questions?.find(q => q.id === qid);
    if (!q) return;
    const record = answerRecord(b, q);
    if (userInput) remember(b, qid);
    if (record.text === element.value) {
      const selection = [element.selectionStart, element.selectionEnd];
      if (saved.drafts[key(record.ctx)] && JSON.stringify(record.selection) !== JSON.stringify(selection)) { record.selection = selection; persist(); }
      return;
    }
    record.text = element.value; record.updated = Date.now();
    record.selection = [element.selectionStart, element.selectionEnd];
    if (record.state !== "conflict") record.state = record.text.trim() === (q.answer || "").trim() ? "saved" : "local";
    saved.drafts[key(record.ctx)] = record;
    setAnswerStatus(qid, record.state === "saved" ? "Answer saved" : "Answer draft · recovery copy pending");
    persist();
  }
  function captureInputs() {
    document.querySelectorAll("#readingMargin textarea[id^=q_ans_]").forEach(el => {
      const b = allBlocks.find(b => b.id === el.dataset.block && b.file === el.dataset.file);
      if (b) captureAnswer(el, b);
    });
    const b = rendered && allBlocks.find(b => b.id === rendered.block && b.file === rendered.file);
    if (!b) return;
    document.querySelectorAll("#inspectorContent textarea[id], #inspectorContent input[id]").forEach(el => {
      if (el.id.startsWith("q_ans_")) captureAnswer(el, b);
      else if (el.id !== "sourceEditor" && el.type !== "checkbox" && saved.fields[fieldId(el.id)] !== el.value) { saved.fields[fieldId(el.id)] = el.value; persist(); }
    });
  }
  function setAnswerStatus(id, text) {
    const el = $("q_ans_" + id)?.closest(".q-card")?.querySelector(".calm-answer-status");
    if (el) el.textContent = text;
  }
  function prepareReadingAnswers() {
    const b = getActiveBlock();
    document.querySelectorAll("#readingMargin textarea[id^=q_ans_]").forEach(el => {
      const q = b?.questions?.find(q => "q_ans_" + q.id === el.id);
      if (!q) return;
      const record = answerRecord(b, q);
      el.dataset.draftKey = key(record.ctx); el.dataset.block = b.id; el.dataset.file = b.file;
      el.value = record.text;
      el.setAttribute("aria-label", "Your answer: " + q.question);
      setAnswerStatus(q.id, record.state === "conflict" ? "Conflict - draft retained" :
        record.state === "saved" ? "Save logs the answer, not thesis prose." : "Unsaved answer - recovery copy retained");
    });
  }
  function remember(b = getActiveBlock(), question = null) {
    if (!interaction || !b || !repo) return;
    saved.resume = {...origin(b), question: question || saved.resume?.block === b.id && saved.resume?.question || null,
      position: captureManuscriptPosition(),
      pane: $("inspectorPane").classList.contains("collapsed") ? null :
        sourcePaneVisible() ? "source" : inspectorTab === "pdf" ? "pdf" :
        inspectorTab === "partner" && partnerSubTab === "interview" ? "review" : null,
      label: manuscriptLabel(b), mode: activeMode, updated: Date.now(), note: saved.resume?.note || ""};
    persist();
  }
  function captureEditor(value, add = false, deferAutosave = false) {
    const b = getActiveBlock(); if (!b) return;
    const ctx = origin(b); if (add) ctx.question = "add-editor";
    if (!add && value === b.content) delete saved.drafts[key(ctx)];
    else saved.drafts[key(ctx)] = {ctx, text: value, state: "local", updated: Date.now(), mode: activeMode};
    remember(b); persist(); renderChecks();
    if (deferAutosave) clearTimeout(autosaveTimer);
    else if (!add) scheduleAutosave(b);
  }

  function scheduleAutosave(block = getActiveBlock()) {
    clearTimeout(autosaveTimer);
    if (!saved.prefs.autosave || !block || !draftContent.trim() || draftContent === block.content ||
        ["add", "rewrite"].includes(activeMode)) return;
    const project = repo;
    autosaveTimer = setTimeout(() => {
      if (project === repo && getActiveBlock() === block) void saveCurrentBlock(block.status, false, true);
    }, 3500);
  }

  function setAutosave(enabled) {
    saved.prefs.autosave = enabled;
    persist();
    scheduleAutosave();
  }
  function renderChecks() {
    const b = getActiveBlock(); if (!b) { updateSourceStatus(); return; }
    const save = tasks.get(`save:${b.id}`);
    for (const id of ["savePassage", "needsWorkPassage", "markPassageReviewed"]) $(id).disabled = activeMode === "add" || Boolean(save?.running);
    updateSourceStatus(save?.running ? "Saving..." : save?.failed ? "Save failed - draft retained" : undefined);
    const dirty = getEffectiveCurrentTex(b) !== b.content;
    const check = compileState.get(b.file);
    const currentCheck = check?.blocks?.get(b.id) === b.content_hash && !dirty;
    $("calmReview").hidden = !check?.result || check.result.success;
    $("calmReview").disabled = !currentCheck;
    $("calmAskAI").hidden = !check?.result || check.result.success;
    $("calmAskAI").disabled = !currentCheck;
  }

  function beginTask(task, b, input = getEffectiveCurrentTex(b)) {
    const id = `${task}:${b.id}`;
    if (tasks.get(id)?.running) return null;
    const op = {id, task, ctx: origin(b), input, token: ++serial, running: true, controller: new AbortController()};
    tasks.set(id, op); updateTasks(); return op;
  }
  function endTask(op, text) {
    op.running = false; op.status = text; updateTasks();
  }
  function updateTasks() {
    const b = getActiveBlock();
    const current = [...tasks.values()].filter(op => op.ctx.block === b?.id && op.ctx.file === currentFile);
    const holder = $("calmTasks");
    holder.replaceChildren();
    current.filter(op => !(op.task === "save" && !op.running && op.status === "saved to thesis")).forEach(op => {
      const span = document.createElement("span"); span.className = "calm-task";
      span.textContent = `${op.task}: ${op.running ? "working in background" : op.status || "ready"}`;
      if (op.running) {
        const button = document.createElement("button"); button.textContent = "Stop waiting";
        button.onclick = () => { op.controller.abort(); endTask(op, "Stopped waiting; server work may still finish. Reload to retrieve saved results."); };
        span.append(button);
      }
      holder.append(span);
    });
    const names = {runPartnerQuestions: "questions", sendPartnerChat: "chat", runPartnerGrammarCheck: "grammar", runPartnerFigureAnalysis: "figure", runPartnerSimilarSearch: "similarity"};
    document.querySelectorAll("#inspectorContent button[onclick]").forEach(button => {
      for (const [fn, task] of Object.entries(names)) {
        if (button.getAttribute("onclick").includes(fn + "(")) button.disabled = current.some(op => op.task === task && op.running);
      }
    });
  }
  async function jsonPost(url, body, signal) {
    const response = await fetch(url, {method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(body), signal});
    const out = await response.json();
    if (!response.ok || out.error) throw Object.assign(new Error(out.error || `Request failed (${response.status})`), {status: response.status, result: out});
    return out;
  }
  function markReady(op) {
    if (!sameInput(op) || op.controller.signal.aborted) return;
    const input = document.activeElement;
    if (activeInput()) {
      deferred = true; $("calmRefresh").hidden = false;
    } else renderInspector();
  }
  async function partnerTask(task, url, extras, consume) {
    const b = getActiveBlock(); if (!b) return;
    captureInputs();
    const record = window.StudioHistory?.capture(b);
    const op = beginTask(task, b); if (!op) return;
    try {
      const out = await jsonPost(url, {file: b.file, block_index: b.index, draft: op.input, ...extras}, op.controller.signal);
      if (op.controller.signal.aborted) return;
      if (!out.cached && task === "questions") record?.("Review questions generated · "+(out.new_question_ids?.length ?? out.questions?.length ?? 0));
      if (task === "chat") record?.("Research discussion generated");
      // Generation persists at its origin, but stale analysis must not be presented as current.
      if (!sameInput(op)) { endTask(op, "Finished for earlier input. Return/reload its saved results."); return; }
      consume(out, b, op);
      if (task === "questions" && !activeInput()) renderActiveCard();
      endTask(op, out.cached ? "cached · no AI request" : "ready"); markReady(op);
    } catch (error) {
      if (!op.controller.signal.aborted) endTask(op, error.message);
    } finally { if (op.running) endTask(op, "Stopped waiting; saved server results may still arrive."); }
  }

  async function searchContext(withLlm = false) {
    const block = getActiveBlock();
    if (!block) return;
    captureInputs();
    const op = beginTask("similarity", block);
    if (!op) return;
    try {
      const out = await jsonPost("/api/find_similar", {file:block.file, block_index:block.index,
        draft:op.input, run_llm_synthesis:withLlm}, op.controller.signal);
      if (!Array.isArray(out.matches)) throw new Error("The server did not return a passage list");
      if (!sameInput(op) || op.controller.signal.aborted) {
        endTask(op, "Results are for an earlier passage or draft");
        if (!op.controller.signal.aborted && sameBlock(op.ctx) && inspectorTab === "partner" &&
            partnerSubTab === "similar" && !$("inspectorPane").classList.contains("collapsed")) void renderInspector();
        return;
      }
      similarCache[block.id] = {...out, input:op.input};
      endTask(op, "ready");
      if (inspectorTab === "partner" && partnerSubTab === "similar") markReady(op);
    } catch (error) {
      if (op.controller.signal.aborted) return;
      endTask(op, error.message);
      if (sameInput(op)) {
        similarCache[block.id] = {...currentContextResult(block), input:op.input, error:error.message};
        if (inspectorTab === "partner" && partnerSubTab === "similar") markReady(op);
      }
    }
  }

  async function saveAnswer(qid, silent = false) {
    const b = getActiveBlock(), element = $("q_ans_" + qid);
    const q = b?.questions?.find(q => q.id === qid);
    if (element && q) captureAnswer(element, b);
    const record = element?.dataset.draftKey && saved.drafts[element.dataset.draftKey] || (q && answerRecord(b, q));
    if (!record || record.state === "saved" && silent) return;
    const id = `answer:${key(record.ctx)}`;
    if (tasks.get(id)?.running) return;
    const text = record.text, ctx = {...record.ctx};
    saved.drafts[key(record.ctx)] = record;
    const op = {id, task: "answer", ctx, running: true, controller: new AbortController()}; tasks.set(id, op);
    setAnswerStatus(qid, "Saving answer…");
    try {
      const recorded = window.StudioHistory?.capture(allBlocks.find(b=>b.id===ctx.block && b.file===ctx.file) || null);
      const out = await jsonPost("/api/save_question_answer", {block_id: ctx.block, question_id: ctx.question, answer: text,
        file: ctx.file, block_index: ctx.index, expected_revision: ctx.revision, expected_source_hash: ctx.hash});
      recorded?.("Review answer saved");
      const revision = out.updated_revision;
      record.ctx.revision = revision; record.baseAnswer = text;
      record.state = record.text === text ? "saved" : "local";
      const liveBlock = allBlocks.find(b => b.id === ctx.block && b.file === ctx.file);
      const live = liveBlock?.questions?.find(q => q.id === ctx.question);
      if (live) { live.answer = text; live.answer_revision = revision; }
      setAnswerStatus(qid, record.state === "saved" ? "Answer saved" : "Newer answer draft · save again");
      if (!silent) message("Answer saved. Your thesis text was not changed.");
      if (out.export_warning) message(out.export_warning);
      return record.state === "saved";
    } catch (error) {
      record.state = error.status === 409 ? "conflict" : "local";
      record.conflict = error.result || null;
      setAnswerStatus(qid, error.status === 409 ? "Conflict · draft kept; compare below" : "Not saved to server · draft kept locally");
      message(error.message); renderRecovery();
    } finally { op.running = false; persist(); }
  }

  let speakingQuestionId = null;

  function updateVoiceButtons() {
    document.querySelectorAll(".calm-speak-btn").forEach(btn => {
      const isSpeaking = speakingQuestionId === btn.dataset.qid;
      btn.textContent = isSpeaking ? "⏹" : "🔊";
      btn.title = isSpeaking ? "Stop reading" : "Read question";
      btn.setAttribute("aria-label", btn.title);
      btn.classList.toggle("active-speech", Boolean(isSpeaking));
    });
    document.querySelectorAll(".calm-mic-btn").forEach(btn => {
      const isRec = recording?.ctx.question === btn.dataset.qid;
      btn.textContent = isRec ? "⏹" : "🎤";
      btn.title = isRec ? "Stop recording & transcribe" : "Answer with microphone";
      btn.setAttribute("aria-label", btn.title);
      btn.classList.toggle("recording", Boolean(isRec));
    });
  }

  function decorateQuestions() {
    const b = getActiveBlock(); if (!b || inspectorTab !== "partner" || partnerSubTab !== "interview") return;
    const pane = $("inspectorContent");
    const oldPref = pane.querySelector(".calm-question-preferences");
    if (oldPref) oldPref.remove();

    pane.querySelectorAll("textarea[id^=q_ans_]").forEach(el => {
      const q = b.questions?.find(q => "q_ans_" + q.id === el.id); if (!q) return;
      const card = el.closest(".q-card"); if (!card) return;
      const record = answerRecord(b, q), draftKey = key(record.ctx);
      el.dataset.draftKey = draftKey; el.setAttribute("aria-label", "Your answer: " + q.question);
      el.value = record.text;
      el.placeholder = "Rough notes are welcome. Type or dictate; Save logs the answer, not thesis prose.";

      // 1. Speaker button beside question text
      const qText = card.querySelector(".rendered-prose");
      if (qText && !card.querySelector(".calm-speak-btn")) {
        const speakBtn = document.createElement("button");
        speakBtn.type = "button";
        speakBtn.className = "calm-speak-btn";
        speakBtn.dataset.qid = q.id;
        speakBtn.setAttribute("aria-label", "Read question");
        speakBtn.title = "Read question";
        speakBtn.textContent = speakingQuestionId === q.id ? "⏹" : "🔊";
        speakBtn.onclick = (e) => {
          e.stopPropagation();
          if (speakingQuestionId === q.id) {
            stopQuestionSpeech();
          } else {
            readQuestions([q], origin(b, q));
          }
        };
        const qRow = document.createElement("div");
        qRow.className = "calm-question-row";
        qText.before(qRow);
        qRow.append(speakBtn, qText);
      }

      // 2. Mic button next to answer section
      if (!card.querySelector(".calm-mic-btn")) {
        const ansRow = document.createElement("div");
        ansRow.className = "calm-answer-row";
        el.before(ansRow);
        ansRow.append(el);
        const micBtn = document.createElement("button");
        micBtn.type = "button";
        micBtn.className = "calm-mic-btn";
        micBtn.dataset.qid = q.id;
        micBtn.setAttribute("aria-label", "Answer with microphone");
        micBtn.title = "Answer with microphone";
        micBtn.textContent = (recording?.ctx.question === q.id) ? "⏹" : "🎤";
        micBtn.onclick = (e) => {
          e.stopPropagation();
          if (recording?.ctx.question === q.id) {
            stopRecording(false);
          } else {
            startQuestionRecording(b, q);
          }
        };
        ansRow.append(micBtn);

        const status = document.createElement("span");
        status.className = "calm-answer-status";
        status.setAttribute("role", "status");
        if (record.ctx.hash !== b.content_hash) {
          status.textContent = "Source changed · review answer";
        }
        ansRow.after(status);
      }
    });
    updateVoiceButtons();
    updateTasks();
  }

  function stopQuestionSpeech() {
    speakingQuestionId = null;
    speechToken++; speechController?.abort(); speechController = null; speechQueue = [];
    if (questionAudio) { questionAudio.pause(); questionAudio.onended = null; questionAudio.removeAttribute("src"); questionAudio.load(); }
    if (questionAudioUrl) URL.revokeObjectURL(questionAudioUrl);
    questionAudioUrl = null;
    updateVoiceButtons();
  }
  async function readQuestions(questions, ctx) {
    if (recording || recorderPending || voiceRecorder || voiceBusy || tasks.get("transcription")?.running) { message("Finish recording or transcription before listening."); return; }
    stopSectionReader(); stopQuestionSpeech();
    speakingQuestionId = ctx.question || questions[0]?.id || null;
    updateVoiceButtons();
    const token = speechToken; speechController = new AbortController();
    speechQueue = [...questions]; lastSpeech = {questions, ctx};
    async function next() {
      const q = speechQueue.shift();
      if (!q || token !== speechToken || !sameBlock(ctx)) {
        if (token === speechToken) stopQuestionSpeech();
        return;
      }
      speakingQuestionId = q.id;
      updateVoiceButtons();
      const text = latexToSpokenProse(q.question || "").replace(/[*#`]/g, "");
      if (!text || text.length > 6000) { message("This question has no readable prose or is too long."); stopQuestionSpeech(); return; }
      message("Preparing question speech locally…");
      try {
        let blob = readerBlobCache.get(text);
        if (!blob) {
          const response = await fetch("/api/voice/narrate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({text}), signal: speechController.signal});
          if (!response.ok) throw new Error((await response.json()).error || "Local voice unavailable");
          blob = await response.blob();
          if (token !== speechToken) return;
          readerBlobCache.set(text, blob);
          if (readerBlobCache.size > 64) readerBlobCache.delete(readerBlobCache.keys().next().value);
        }
        if (token !== speechToken || !sameBlock(ctx)) { stopQuestionSpeech(); return; }
        questionAudio ||= new Audio();
        if (questionAudioUrl) URL.revokeObjectURL(questionAudioUrl);
        questionAudioUrl = URL.createObjectURL(blob); questionAudio.src = questionAudioUrl;
        questionAudio.playbackRate = saved.prefs.speed || 1;
        questionAudio.onended = () => {
          if (speechQueue.length) next();
          else stopQuestionSpeech();
        };
        message("Reading question · local Piper · no AI request");
        await questionAudio.play();
      } catch (error) {
        if (token === speechToken) {
          message(error.message);
          stopQuestionSpeech();
        }
      }
    }
    await next();
  }
  function captureDestination(b, q) {
    const record = answerRecord(b, q);
    return {...record.ctx, questionText: q.question, startedAnswer: record.text, recordedAt: Date.now()};
  }
  function freeMicrophone(session) {
    clearTimeout(session.timer); session.stream?.getTracks().forEach(track => track.stop());
    if (recording === session) recording = null;
    updateVoiceButtons();
  }
  async function startQuestionRecording(b, q) {
    if (recording) { stopRecording(); return; }
    if (window.StudioVoice?.active() || recorderPending || voiceRecorder || voiceBusy || tasks.get("transcription")?.running) { message("Another microphone or transcription operation is active."); return; }
    if (saved.transcript) { message("Review or discard the pending transcript before recording another answer."); return; }
    const element = $("q_ans_" + q.id); if (element) captureAnswer(element, b);
    const ctx = captureDestination(b, q);
    stopSectionReader(); stopQuestionSpeech();
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { message("Microphone needs a secure localhost/HTTPS page. Type or upload audio instead."); return; }
    recorderPending = true; renderRecording();
    let session;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio:true});
      session = {ctx, stream, chunks: [], cancelled: false};
      const recorder = new MediaRecorder(stream); session.recorder = recorder; recording = session;
      recorder.ondataavailable = event => { if (event.data.size) session.chunks.push(event.data); };
      recorder.onerror = () => { session.cancelled = true; freeMicrophone(session); renderRecording(); message("Recording failed; your existing answer is unchanged."); };
      recorder.onstop = () => {
        freeMicrophone(session); renderRecording();
        if (!session.cancelled) transcribeAnswer(new Blob(session.chunks, {type:recorder.mimeType}), ctx);
      };
      recorder.start(); session.timer = setTimeout(stopRecording, 180000);
    } catch (error) { if (session) freeMicrophone(session); message("Microphone unavailable. Check permission, or type/upload your answer."); }
    finally { recorderPending = false; renderRecording(); }
  }
  function stopRecording(discard = false) {
    const session = recording; if (!session) return;
    session.cancelled = discard;
    if (session.recorder.state !== "inactive") session.recorder.stop();
  }
  function renderRecording() {
    updateVoiceButtons();
    const holder = $("calmRecording"); holder.replaceChildren();
    if (!recording && !recorderPending) return;
    const label = document.createElement("span"); label.textContent = recorderPending ? "Waiting for microphone permission…" : `● Recording answer for: ${recording.ctx.questionText}`;
    holder.append(label);
    if (recording) {
      for (const [text, discard] of [["Stop & transcribe", false], ["Discard recording", true]]) {
        const btn = document.createElement("button"); btn.textContent = text; btn.onclick = () => stopRecording(discard); holder.append(btn);
      }
    }
  }
  async function transcribeAnswer(audio, ctx) {
    if (recording || recorderPending || voiceRecorder || voiceBusy) { message("Finish the active microphone operation before uploading audio."); return; }
    if (saved.transcript || tasks.get("transcription")?.running) { message("Finish reviewing the current transcript first."); return; }
    if (!audio.size || audio.size > 20 * 1024 * 1024) { message("Use a nonempty audio file under 20 MB."); return; }
    stopQuestionSpeech(); stopSectionReader();
    const op = {id:"transcription", ctx, task:"transcription", running:true, controller:new AbortController()}; tasks.set(op.id, op); updateTasks();
    message("Transcribing your answer locally. You can navigate; its destination is fixed.");
    try {
      const response = await fetch("/api/voice/transcribe", {method:"POST", headers:{"Content-Type":"application/octet-stream"}, body:audio, signal:op.controller.signal});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Transcription failed");
      if (op.controller.signal.aborted) return;
      saved.transcript = {ctx, text: result.text || "", updated:Date.now()};
      persist(); renderTranscript(); message("Transcript ready. Review it before adding it to the original answer.");
      endTask(op, "Transcript ready");
    } catch (error) { if (!op.controller.signal.aborted) { message(error.message); endTask(op, error.message); } }
    finally { op.running = false; updateTasks(); }
  }
  function renderTranscript() {
    const panel = $("calmTranscript"), item = saved.transcript;
    panel.hidden = !item;
    if (!item) { panel.replaceChildren(); return; }
    if (panel.querySelector("textarea")) return;
    panel.innerHTML = `<h3>Review dictated answer</h3><p class="calm-destination"></p>
      <label for="calmTranscriptText">Editable transcript · not yet in your answer or thesis</label>
      <textarea id="calmTranscriptText" rows="4"></textarea>
      <div class="calm-actions"><button data-transcript="append">Append to original answer</button><button data-transcript="replace">Replace original answer</button>
      <button data-transcript="return">Return to question</button><button data-transcript="copy">Copy transcript</button><button data-transcript="discard">Discard</button></div>`;
    panel.querySelector(".calm-destination").textContent = `${item.ctx.file} · ${item.ctx.questionText}`;
    const text = $("calmTranscriptText"); text.value = item.text;
    text.oninput = () => { item.text = text.value; persist(); };
    panel.querySelectorAll("button").forEach(button => button.onclick = () => applyTranscript(button.dataset.transcript));
  }
  async function locate(ctx, requireQuestion = true) {
    const response = await fetch("/api/file?path=" + encodeURIComponent(ctx.file));
    if (!response.ok) throw new Error("Original file is unavailable. Keep/copy the transcript.");
    const data = await response.json();
    const b = data.blocks?.find(b => b.id === ctx.block && b.content_hash === ctx.hash);
    if (!b || requireQuestion && !b.questions?.some(q => q.id === ctx.question)) throw new Error("Original paragraph/question changed or was removed. Your text is retained for manual recovery; it was not reassigned.");
    return b;
  }
  async function applyTranscript(action) {
    const item = saved.transcript; if (!item) return;
    if (action === "discard") {
      if (item.text && !confirm("Discard this transcript? Your existing answer will not change.")) return;
      transcriptToken++;
      saved.transcript = null; persist(); renderTranscript(); return;
    }
    if (action === "copy") { try { await navigator.clipboard.writeText(item.text); message("Transcript copied."); } catch { message("Select the transcript and copy it manually."); } return; }
    if (applyingTranscript) return;
    applyingTranscript = true;
    const token = ++transcriptToken;
    $("calmTranscript").querySelectorAll("button[data-transcript=append],button[data-transcript=replace]").forEach(b => b.disabled = true);
    try {
      const b = await locate(item.ctx), q = b.questions.find(q => q.id === item.ctx.question);
      if (token !== transcriptToken || saved.transcript !== item) return;
      if (action === "return") { await goToOrigin(item.ctx); return; }
      const record = answerRecord(b, q);
      if (record.ctx.hash !== b.content_hash || record.ctx.revision !== (q.answer_revision || 0)) throw new Error("Answer changed on the server. Your transcript is retained; reload/compare before applying.");
      if (action === "replace" && record.text !== item.ctx.startedAnswer && !confirm("This answer changed since recording began. Replace it with the transcript?")) return;
      record.text = action === "append" ? [record.text.trim(), item.text.trim()].filter(Boolean).join("\n\n") : item.text;
      record.state = "local"; record.updated = Date.now(); saved.drafts[key(record.ctx)] = record;
      saved.transcript = null; persist(); renderTranscript();
      if (sameBlock(record.ctx)) {
        const element = $("q_ans_" + q.id); if (element) element.value = record.text;
        setAnswerStatus(q.id, "Dictated answer draft · click Save & Log Answer");
      }
      message("Added only to the original answer draft. Save the answer when ready; thesis text is unchanged.");
    } catch (error) { message(error.message); }
    finally { applyingTranscript = false; $("calmTranscript").querySelectorAll("button").forEach(b => b.disabled = false); }
  }
  async function goToOrigin(ctx) {
    const b = await locate(ctx, Boolean(ctx.question));
    const chapterIdx = chapters.findIndex(c => c.files.includes(ctx.file));
    if (chapterIdx < 0) throw new Error("Original chapter is unavailable");
    captureInputs(); stopQuestionSpeech();
    currentChapter = chapters[chapterIdx]; $("chapterSelect").value = String(chapterIdx);
    $("fileSelect").innerHTML = currentChapter.files.map(file => `<option value="${esc(file)}">${esc(file)}</option>`).join("");
    $("fileSelect").value = ctx.file; currentFile = ctx.file;
    blockFilter = "all"; await reloadCurrentFile(b.index);
    if (ctx.question) {
      questionScopeFilter = "all"; activeSentIdx = null; setInspector("partner"); partnerSubTab = "interview";
      await renderInspector();
      const element = $("q_ans_" + ctx.question), selection = saved.drafts[key(ctx)]?.selection;
      element?.focus(); if (element && selection) element.setSelectionRange(...selection);
    }
  }

  function scheduleReminder() {
    reminderDue = saved.prefs.reminders ? Date.now() + (saved.prefs.interval || 30) * 60000 : Infinity;
    reminderVisible = false;
    $("calmReminder").hidden = true;
  }
  function tickReminder(now = Date.now()) {
    if (!saved.prefs.reminders || recording || recorderPending || now < reminderDue) return;
    const interval = (saved.prefs.interval || 30) * 60000;
    // Do not interrupt an active writing/answering spell or fire a burst after sleep.
    if (now - lastActivity < Math.min(interval, 5 * 60000)) { reminderDue = now + interval; return; }
    reminderDue = now + interval; reminderVisible = true; $("calmReminder").hidden = false;
    if (saved.prefs.desktop && document.hidden && "Notification" in window && Notification.permission === "granted") {
      const notification = new Notification("A small writing step?", {body:"Your workspace is ready when you are. One sentence or one answer is enough.", tag:"refiner-writing"});
      notification.onclick = () => { window.focus(); notification.close(); };
    }
  }
  function updateDesktopPreference() {
    const permission = window.Notification?.permission;
    const enabled = permission === "granted" && saved.prefs.desktop;
    const action = $("calmDesktop");
    action.hidden = !permission || permission === "denied";
    action.textContent = enabled ? "Disable desktop alerts" : "Enable desktop alerts";
    $("calmDesktopStatus").textContent = !permission ? "Desktop alerts are unavailable in this browser."
      : permission === "denied" ? "Desktop alerts are blocked. To allow them, change this site's browser permissions."
      : enabled ? "Desktop alerts are enabled for writing reminders while this page is open in the background."
      : "Desktop alerts are off. If enabled, writing reminders appear in this page while it is open.";
  }
  function applyPreferences(restorePanels = false) {
    $("calmBoldOpenings").checked = saved.prefs.boldOpenings ?? true;
    $("manuscriptPane").classList.toggle("bold-paragraph-openings", $("calmBoldOpenings").checked);
    $("calmReminders").checked = Boolean(saved.prefs.reminders);
    $("calmInterval").value = String(saved.prefs.interval || 30);
    $("calmProgressScope").value = saved.prefs.progressScope || "section";
    $("calmNextNote").value = saved.resume?.note || "";
    if (restorePanels && saved.prefs.outlineCollapsed !== undefined) $("outlinePane").classList.toggle("collapsed", saved.prefs.outlineCollapsed);
    if (restorePanels && saved.prefs.inspectorCollapsed !== undefined) $("inspectorPane").classList.toggle("collapsed", saved.prefs.inspectorCollapsed || inspectorTab === "render");
    document.body.classList.toggle("calm-hide-context", Boolean(saved.prefs.hideContext));
    $("calmHideContext").checked = Boolean(saved.prefs.hideContext);
    updateDesktopPreference();
  }
  function progressCounts(blocks) {
    const eligible = blocks.filter(b => ["paragraph", "figure", "table", "algorithm"].includes(b.kind));
    const reviewed = eligible.filter(b => b.status === "verified").length;
    return {total: eligible.length, reviewed, percent: eligible.length ? Math.round(reviewed / eligible.length * 100) : 0};
  }
  async function renderRing(refresh = false) {
    const scope = saved.prefs.progressScope || "section", chapter = currentChapter?.id;
    let blocks = allBlocks;
    if (scope === "chapter" && chapter) {
      if (!chapterProgress.has(chapter) || refresh) {
        $("calmProgressDetail").textContent = "Loading chapter review counts…";
        try {
          const response = await fetch("/api/chapter_overview?chapter=" + encodeURIComponent(chapter));
          if (!response.ok) throw new Error("Counts unavailable");
          const data = await response.json(); chapterProgress.set(chapter, (data.sections || []).flatMap(s => s.blocks));
        } catch { $("calmProgressDetail").textContent = "Chapter counts unavailable. Choose section or retry."; return; }
      }
      if (currentChapter?.id !== chapter || saved.prefs.progressScope !== "chapter") return;
      blocks = chapterProgress.get(chapter);
    }
    const count = progressCounts(blocks), ring = $("calmRing");
    ring.style.setProperty("--progress", count.percent + "%");
    ring.setAttribute("aria-valuenow", String(count.percent));
    ring.setAttribute("aria-valuetext", `${count.reviewed} of ${count.total} content blocks marked author reviewed in this ${scope}`);
    $("calmPercent").textContent = count.total ? count.percent + "%" : "—";
    $("calmProgressDetail").textContent = `${count.reviewed} / ${count.total} content blocks marked reviewed · ${scope}`;
  }
  function renderRecovery() {
    const holder = $("calmRecovery");
    const entries = Object.entries(saved.drafts).filter(([, d]) => d.state !== "saved");
    const alternatives = otherCopies.filter(c => Object.values(c.state.drafts || {}).some(d => d.state !== "saved") || c.state.transcript);
    holder.hidden = !entries.length && !alternatives.length;
    const summary = holder.querySelector("summary"); summary.textContent = `Recovery drafts (${entries.length}) · earlier tab copies (${alternatives.length})`;
    const body = holder.querySelector(".calm-recovery-list"); body.replaceChildren();
    for (const [id, record] of entries) {
      const row = document.createElement("div");
      const label = document.createElement("p"); label.textContent = `${record.ctx.file} · ${record.ctx.question || "paragraph draft"} · ${record.state}`;
      const textarea = document.createElement("textarea"); textarea.value = record.text; textarea.readOnly = true; textarea.setAttribute("aria-label", "Recoverable text");
      const remove = document.createElement("button"); remove.textContent = "Discard this recovery copy";
      remove.onclick = () => { if (confirm("Discard this local recovery copy? Server text is not changed.")) { delete saved.drafts[id]; persist(); renderRecovery(); } };
      row.append(label, textarea);
      if (record.ctx.question) {
        const rebase = document.createElement("button"); rebase.textContent = "Compare with current question/source";
        rebase.onclick = async () => {
          try {
            const response = await fetch("/api/file?path=" + encodeURIComponent(record.ctx.file));
            if (!response.ok) throw new Error("Source unavailable");
            const data = await response.json(), b = data.blocks?.find(b => b.id === record.ctx.block);
            const q = b?.questions?.find(q => q.id === record.ctx.question);
            if (!q) throw new Error("Question no longer exists here. Copy your recovered text manually.");
            if (!confirm(`Review current source and question before reattaching this draft. Positional paragraphs can move.\n\n${b.content}\n\nQuestion: ${q.question}\n\nServer answer: ${q.answer || "(empty)"}\n\nKeep this local answer draft for this question?`)) return;
            record.ctx = origin(b, q); record.state = "local"; record.conflict = null;
            saved.drafts[key(record.ctx)] = record; persist(); renderRecovery();
            message("Draft reattached after your review. Return to the question and explicitly save when ready.");
          } catch (error) { message(error.message); }
        };
        row.append(rebase);
      }
      if (record.conflict) {
        const conflict = document.createElement("p"); conflict.textContent = "Server answer: " + (record.conflict.current_answer || ""); row.append(conflict);
        if (record.ctx.question && record.conflict.current_revision !== undefined) {
          const retry = document.createElement("button"); retry.textContent = "Keep local answer as draft against current revision";
          retry.onclick = () => { record.ctx.revision = record.conflict.current_revision; record.state = "local"; record.conflict = null; persist(); renderRecovery(); message("Local answer kept. Compare first, then explicitly save it from its question."); };
          row.append(retry);
        }
      }
      row.append(remove); body.append(row);
    }
    for (const copy of alternatives) {
      const box = document.createElement("details"), label = document.createElement("summary");
      label.textContent = "Earlier/other-tab recovery · " + new Date(copy.state._savedAt || 0).toLocaleString(); box.append(label);
      for (const d of Object.values(copy.state.drafts || {}).filter(d => d.state !== "saved").concat(copy.state.transcript ? [{...copy.state.transcript, state:"transcript"}] : [])) {
        const p = document.createElement("p"); p.textContent = `${d.ctx.file} · ${d.ctx.question || "source"} · ${d.state}`;
        const text = document.createElement("textarea"); text.readOnly = true; text.value = d.text; text.setAttribute("aria-label", "Earlier tab recovery text"); box.append(p, text);
      }
      body.append(box);
    }
  }
  function renderRail() {
    if (!$("calmRail")) return;
    $("calmStorage").textContent = storageWarning || "Recovery copies stay in this browser profile; raw recordings are not stored.";
    $("calmStorageWarning").textContent = storageWarning;
    $("calmResume").hidden = !resumeCandidate;
    $("resumePassage").hidden = !resumeCandidate;
    $("writingResumeBadge").hidden = !resumeCandidate;
    if (resumeCandidate) {
      $("calmResumeText").textContent = resumeCandidate.label || resumeCandidate.file;
      $("calmResumeText").title = `${resumeCandidate.file} · ${resumeCandidate.note || ""}`;
      $("resumePassage").title = `Continue where you left off: ${resumeCandidate.label || resumeCandidate.file}`;
    }
    renderTranscript(); renderRecovery(); updateTasks(); renderChecks(); renderRing();
  }

  function install() {
    const rail = document.createElement("section"); rail.id = "calmRail"; rail.setAttribute("aria-label", "Writing continuity and status");
    rail.innerHTML = `<div id="calmReminder" hidden><strong>A small writing step?</strong> One sentence or one answer is enough. <button id="calmReminderWrite">Write now</button> <button id="calmSnooze">Snooze 15 min</button><button id="calmReminderDismiss">Dismiss</button></div>
      <div id="calmTasks" aria-live="polite"></div><div id="calmRecording" role="status"></div>
      <div class="calm-statusline"><span id="calmStatus" role="status" aria-live="polite"></span> <button id="calmRefresh" hidden>Show ready updates</button>
      <button id="calmReview" hidden>Review compile issue</button><button id="calmAskAI" hidden>Ask AI for help</button></div>
      <div id="calmStorageWarning" role="status"></div>
      <section id="calmTranscript" aria-label="Transcript review" hidden></section>`;
    $("writingSession").innerHTML = `
      <div id="writingPlanner"></div>
      <section id="writingContinuity" aria-label="Writing continuity">
      <div id="calmResume" hidden><strong>Continue where you left off</strong><p id="calmResumeText"></p><button id="calmResumeGo">Resume</button> <button id="calmResumeDismiss">Dismiss</button></div>
      <label for="calmNextNote">Leave a note for next time</label><textarea id="calmNextNote" rows="2" maxlength="600" placeholder="For example: explain why this comparison matters."></textarea>
      <button type="button" id="writingConvertNote">Turn into a task</button>
      <details><summary>Daily review target</summary><p>Counts blocks marked reviewed today.</p><button id="calmSetGoal">Set target</button></details>
      <details><summary>Writing reminders</summary><div class="calm-actions">
      <label><input type="checkbox" id="calmReminders"> Gentle writing reminders</label><label>After inactivity <select id="calmInterval"><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">60 minutes</option></select></label>
      <button id="calmDesktop" hidden>Enable desktop alerts</button></div><p id="calmDesktopStatus"></p></details>
      <details><summary>Review progress</summary>
      <div class="calm-topline"><div id="calmRing" role="progressbar" aria-label="Author review progress" aria-valuemin="0" aria-valuemax="100"><span id="calmPercent">—</span></div>
      <div><label for="calmProgressScope">Scope</label> <select id="calmProgressScope"><option value="section">This section</option><option value="chapter">This chapter</option></select>
      <div id="calmProgressDetail" role="status">No content loaded</div></div></div>
      <p><small>Counts marked content blocks, not thesis quality or writing completeness.</small></p>
      <button id="calmRefreshProgress">Refresh counts</button></details>
      <details><summary>Recovery</summary><p><small id="calmStorage"></small></p>
      <details id="calmRecovery" hidden><summary>Recovery drafts</summary><div class="calm-recovery-list"></div></details>
      <button id="calmForget">Clear local recovery, resume and preferences</button></details></section>`;
    $("sideBySideDock").before(rail);
    WritingPlanner.install();
    $("calmProgressScope").onchange = e => { saved.prefs.progressScope = e.target.value; persist(); renderRing(); };
    $("calmRefreshProgress").onclick = () => renderRing(true);
    $("resumePassage").onclick = $("calmResumeGo").onclick = async () => {
      if (!resumeCandidate || $("resumePassage").disabled) return;
      $("resumePassage").disabled = $("calmResumeGo").disabled = true;
      try {
        const destination = resumeCandidate;
        await goToOrigin(destination);
        if (!destination.question) {
          if (destination.pane === "source" || destination.pane === "pdf") setInspector(destination.pane);
          else if (destination.pane === "review") openPartnerTool("interview");
          else closeInspector(false);
        }
        restoreManuscriptPosition(destination.position);
        resumeCandidate = null;
        renderRail();
      } catch (error) {
        message(error.message);
      } finally {
        $("resumePassage").disabled = $("calmResumeGo").disabled = false;
      }
    };
    $("calmResumeDismiss").onclick = () => { resumeCandidate = null; saved.resume = null; persist(); renderRail(); };
    $("calmNextNote").oninput = e => { saved.resume ||= getActiveBlock() ? origin(getActiveBlock()) : {}; saved.resume.note = e.target.value; persist(); };
    $("calmSetGoal").onclick = () => adjustDailyGoal();
    $("calmBoldOpenings").onchange = e => { saved.prefs.boldOpenings = e.target.checked; persist(); applyPreferences(); };
    $("calmHideContext").onchange = e => { saved.prefs.hideContext = e.target.checked; persist(); applyPreferences(); renderContextCards(); };
    $("calmReminders").onchange = e => { saved.prefs.reminders = e.target.checked; persist(); scheduleReminder(); };
    $("calmInterval").onchange = e => { saved.prefs.interval = Number(e.target.value); persist(); scheduleReminder(); };
    $("calmDesktop").onclick = async () => {
      if (!window.Notification || Notification.permission === "denied") { updateDesktopPreference(); return; }
      try {
        saved.prefs.desktop = Notification.permission === "granted" ? !saved.prefs.desktop : await Notification.requestPermission() === "granted";
        persist(); updateDesktopPreference();
      }
      catch { message("Desktop permission unavailable. In-app reminders remain available."); }
    };
    window.addEventListener("focus", updateDesktopPreference);
    const dismissReminder = minutes => { reminderDue = Date.now() + minutes * 60000; reminderVisible = false; $("calmReminder").hidden = true; };
    $("calmSnooze").onclick = () => dismissReminder(15);
    $("calmReminderDismiss").onclick = () => dismissReminder(saved.prefs.interval || 30);
    $("calmReminderWrite").onclick = () => { dismissReminder(saved.prefs.interval || 30); (document.querySelector("#inspectorContent textarea") || $("latexEditor") || $("activeCardEl")).focus(); };
    $("calmForget").onclick = () => {
      if (!confirm("Clear this repository's local recovery drafts, pending transcript, return note and preferences? Server/source content is unchanged.")) return;
      clearTimeout(persistTimer);
      if (db) {
        const tx = db.transaction("workspace", "readwrite"), store = tx.objectStore("workspace");
        otherCopies.forEach(c => store.delete(c.id)); store.delete(storageKey);
      }
      otherCopies = [];
      saved = {drafts:{}, fields:{}, resume:null, transcript:null, prefs:{}}; resumeCandidate = null;
      $("passageAutosave").checked = false; clearTimeout(autosaveTimer);
      persist(); applyPreferences(); renderContextCards(); scheduleReminder(); renderRail();
    };
    $("calmRefresh").onclick = () => { captureInputs(); deferred = false; $("calmRefresh").hidden = true; document.activeElement?.blur(); renderInspector(); };
    $("calmReview").onclick = () => {
      const check = compileState.get(currentFile); if (!check?.result) return;
      lastPdfResult = check.result; pdfErrorDiagnosis = null; partnerSubTab = "latex_fix"; setInspector("partner");
    };
    $("calmAskAI").onclick = () => { const check = compileState.get(currentFile); if (check?.result) { lastPdfResult = check.result; requestPdfErrorDiagnosis(check.ctx.file, check.ctx.index, check.input, true); } };

    // Replace mutation/inference entry points, not the existing question bank/layout.
    saveQuestionAnswer = saveAnswer;
    requestPdfErrorDiagnosis = async (file = "", index = null, draft = "", force = false) => {
      const b = getActiveBlock(), result = lastPdfResult;
      if (!b || !result || result.success || result.loading) return;
      const op = beginTask("diagnosis", b); if (!op) return;
      const pending = {loading:true}; pdfErrorDiagnosis = pending; markReady(op);
      try {
        const out = await jsonPost("/api/llm_diagnose_compile_error", {file:file || result.file || b.file,
          block_index:index ?? b.index, draft:draft || op.input, log:result.log || "", error_info:result.error_info || null, force}, op.controller.signal);
        if (sameInput(op) && lastPdfResult === result && !op.controller.signal.aborted) { pdfErrorDiagnosis = out; markReady(op); }
        else if (pdfErrorDiagnosis === pending) pdfErrorDiagnosis = null;
        endTask(op, "ready for requested source version");
      } catch (error) { if (pdfErrorDiagnosis === pending) pdfErrorDiagnosis = null; endTask(op, error.message); }
    };
    runPartnerQuestions = (lens = "all", append = true) => {
      const extras = {lens_focus:lens, append_mode:append};
      if (lens === "personalized") {
        const input = $("personalizedReviewPrompt");
        input.setCustomValidity(input.value.trim() ? "" : "Enter your review prompt.");
        if (!input.reportValidity()) return;
        extras.custom_prompt = input.value.trim();
      }
      return partnerTask("questions", "/api/llm_questions", extras, (out, b, op) => {
        b.questions = out.questions || b.questions; b.removed_questions = out.removed_questions || [];
        if (saved.prefs.autoRead && inspectorTab === "partner" && partnerSubTab === "interview") {
          const ids = new Set(out.new_question_ids || []); readQuestions(b.questions.filter(q => ids.has(q.id)), op.ctx);
        }
      });
    };
    runPartnerGrammarCheck = () => partnerTask("grammar", "/api/llm_grammar", {}, (out,b) => { b.grammar_suggestions = out.suggestions || []; });
    runPartnerFigureAnalysis = () => partnerTask("figure", "/api/llm_analyze_figure",
      {figure_source:selectedFigureSource(getActiveBlock()) || undefined}, (out,b) => { b.figure_analysis = out; });
    sendPartnerChat = (mode = "discuss") => {
      const input = $("partnerChatInput"), text = input?.value.trim() || "";
      if (mode === "discuss" && !text) return;
      return partnerTask("chat", "/api/llm_chat", {message:text, action_mode:mode}, (out,b) => {
        b.chat_history = out.chat_history || b.chat_history;
        if (input?.value.trim() === text) { input.value = ""; delete saved.fields[fieldId("partnerChatInput", origin(b))]; persist(); }
      });
    };

    const originalRender = renderInspector;
    renderInspector = async function() {
      captureInputs();
      const view = viewKey();
      if (view === lastView && activeInput() && $("inspectorContent").contains(document.activeElement)) {
        deferred = true; $("calmRefresh").hidden = false; updateTasks(); return;
      }
      const epoch = ++renderEpoch;
      lastView = view;
      // Provider status is loaded at startup, never awaited during an answer-panel render.
      llmStatus ||= {online:false, config:{}, available_models:[]};
      await originalRender();
      if (epoch !== renderEpoch || view !== viewKey()) return;
      rendered = getActiveBlock() ? origin(getActiveBlock()) : null;
      document.querySelectorAll("#inspectorContent input[id], #inspectorContent textarea[id]").forEach(el => {
        const value = saved.fields[fieldId(el.id)]; if (el.id !== "sourceEditor" && !el.id.startsWith("q_ans_") && el.type !== "checkbox" && value !== undefined) el.value = value;
      });
      decorateQuestions(); updateTasks(); renderChecks();
      const block = getActiveBlock();
      if (block && inspectorTab === "partner" && partnerSubTab === "similar" &&
          !$("inspectorPane").classList.contains("collapsed") && !currentContextResult(block)) {
        void searchContext();
      }
    };
    let rememberPositionTimer;
    $("manuscriptPane").addEventListener("scroll", () => {
      clearTimeout(rememberPositionTimer);
      const block = getActiveBlock();
      rememberPositionTimer = setTimeout(() => { if (block === getActiveBlock()) remember(block); }, 200);
    }, {passive: true});

    const originalAll = renderAll;
    renderAll = function() { originalAll(); renderRail(); };
    const originalSync = syncDraftFromActive;
    syncDraftFromActive = function() {
      stopQuestionSpeech(); captureInputs(); originalSync();
      const b = getActiveBlock();
      if (b) {
        const record = saved.drafts[key(origin(b))];
        if (record && record.ctx.hash === b.content_hash) {
          draftContent = record.text;
          activeMode = sourcePaneVisible() ? "view" : record.mode === "view" ? "edit" : record.mode || "edit";
        }
        const add = saved.drafts[key({...origin(b), question:"add-editor"})];
        addDraftContent = add?.ctx.hash === b.content_hash ? add.text : "";
        remember(b);
      }
    };
    const originalEdit = onEditorInput, originalAdd = onAddEditorInput;
    onEditorInput = (value, {deferAutosave = false} = {}) => {
      originalEdit(value);
      captureEditor(value, false, deferAutosave);
    };
    onAddEditorInput = value => { originalAdd(value); captureEditor(value, true); };
    const originalReload = reloadCurrentFile;
    reloadCurrentFile = async function(index = null, verifiedData = null) {
      const token = ++loadingFile, file = currentFile;
      captureInputs();
      let data = verifiedData;
      if (!data) {
        const response = await fetch("/api/file?path=" + encodeURIComponent(file));
        if (!response.ok) { message("Could not load section. Recovery copies are retained."); return; }
        data = await response.json();
      }
      if (token !== loadingFile || file !== currentFile) return;
      allBlocks = data.blocks || []; fileCitations = data.citations || {};
      currentCompileTarget = data.compile_target || file;
      const titleBlock = allBlocks.find(b => latexCommands(b.content).some(c => c.name === "title"));
      if (titleBlock && manuscriptFiles[file]) manuscriptFiles[file].label = manuscriptLabel(titleBlock);
      if (data.grouping) renderGroupingControls(data.grouping);
      applyFilter(index);
    };
    const originalSectionReader = toggleSectionReader, originalVoice = toggleVoiceRecording;
    const originalVoiceOperation = runVoiceOperation;
    runVoiceOperation = function(status, operation) {
      if (window.StudioVoice?.active() || recording || recorderPending || tasks.get("transcription")?.running) { voiceStatus("Finish the question recording/transcription first."); return; }
      stopQuestionSpeech(); return originalVoiceOperation(status, operation);
    };
    toggleSectionReader = function() { if (window.StudioVoice?.active() || recording || recorderPending || tasks.get("transcription")?.running) { message("Finish the question recording/transcription first."); return; } stopQuestionSpeech(); return originalSectionReader(); };
    toggleVoiceRecording = function() { if (window.StudioVoice?.active() || recording || recorderPending || tasks.get("transcription")?.running) { message("Use Stop & transcribe in the question recording bar first."); return; } stopQuestionSpeech(); return originalVoice(); };
    for (const [fn, getter, pref] of [["outline", () => $("outlinePane"), "outlineCollapsed"], ["inspector", () => $("inspectorPane"), "inspectorCollapsed"]]) {
      const original = fn === "outline" ? toggleOutline : toggleInspector;
      const wrap = (...args) => { original(...args); saved.prefs[pref] = getter().classList.contains("collapsed"); persist(); };
      if (fn === "outline") toggleOutline = wrap; else toggleInspector = wrap;
    }

    // Local checks never open panels or call AI. One active compile per file; newest queued check wins.
    verifySectionPdfAfterSave = async function(file, index, start, end, draft) {
      const previous = compileState.get(file);
      if (previous?.running) { previous.next = [file,index,start,end,draft]; return; }
      const check = {ctx:{file,index}, input:draft, blocks:new Map(), running:true}; compileState.set(file, check); renderChecks();
      try {
        const before = await fetch("/api/file?path=" + encodeURIComponent(file));
        if (!before.ok) throw new Error("Cannot verify saved source version");
        const snapshot = (await before.json()).blocks || [];
        const result = await jsonPost("/api/compile", {file, mode:"section", start_line:start, end_line:end, highlight_mode:pdfHighlightMode});
        check.result = result;
        const after = await fetch("/api/file?path=" + encodeURIComponent(file));
        if (!after.ok) throw new Error("Cannot confirm checked source version");
        const final = (await after.json()).blocks || [];
        if (JSON.stringify(snapshot.map(b => [b.id,b.content_hash])) === JSON.stringify(final.map(b => [b.id,b.content_hash]))) {
          check.blocks = new Map(snapshot.map(b => [b.id,b.content_hash]));
        } else check.error = "Source changed during check; check again for this version";
        if (currentFile === file && !check.next) message(result.success ? "Saved section PDF checked." : "Saved source has a compile issue. Review it when ready.");
      } catch (error) { check.error = error.message; }
      finally {
        check.running = false; renderChecks();
        if (check.next) verifySectionPdfAfterSave(...check.next);
      }
    };
    saveCurrentBlock = async function(status, advance = false, auto = false) {
      clearTimeout(autosaveTimer);
      const b = getActiveBlock(); if (!b || activeMode === "add") return;
      if (auto && (activeMode === "rewrite" || draftContent === b.content || tasks.get(`save:${b.id}`)?.failed)) return;
      const op = beginTask("save", b); if (!op) return;
      const project = repo;
      renderChecks();
      const text = auto ? draftContent : getEffectiveCurrentTex(b);
      try {
        const note = $("userCommentInput")?.value ?? b.comment;
        const recorded = window.StudioHistory?.capture(b);
        const out = await jsonPost("/api/save_block", {file:b.file,start_line:b.start_line,end_line:b.end_line,content:text,status:status || b.status, source_only:auto, project,
          block_id:b.id,expected_source_hash:b.content_hash,comment:$("userCommentInput")?.value ?? b.comment,prof_comment:$("profCommentInput")?.value ?? b.prof_comment,
          prof_resolved:$("profResolvedCheck")?.checked ?? b.prof_resolved});
        if (!out.ok) throw new Error("Source was not saved");
        if (project !== repo) { endTask(op, "saved to thesis"); return true; }
        if (!auto && note !== b.comment) recorded?.(note ? "Passage note saved" : "Passage note removed");
        if (!auto && status && status !== b.status) recorded?.(status==="verified" ? "Passage reviewed" : "Review status changed");
        // Rebase untouched blocks' line coordinates without rerendering focused editors.
        let refresh, fresh = [];
        try {
          refresh = await fetch("/api/file?path=" + encodeURIComponent(b.file));
          if (refresh.ok && currentFile === b.file) fresh = (await refresh.json()).blocks || [];
        } finally {
          if (text !== b.content && project === repo) {
            const updated = fresh.find(item=>item.id===b.id && item.content.trim()===text.trim());
            recorded?.(auto ? "Manuscript autosaved" : "Manuscript edited",updated);
          }
        }
        if (refresh.ok && currentFile === b.file) {
          if (project !== repo) { endTask(op, "saved to thesis"); return true; }
          if (auto && allBlocks.includes(b)) {
            const next = fresh.find(item => item.id === b.id);
            if (!next || next.content.trim() !== text.trim()) {
              if (!sameBlock(op.ctx) || draftContent !== text) {
                throw new Error("Passage boundaries changed. Reload the file before saving your newer edits.");
              }
              const position = captureManuscriptPosition();
              delete saved.drafts[key(op.ctx)];
              persist();
              await reloadCurrentFile(b.index);
              restoreManuscriptPosition(position);
              endTask(op, "saved to thesis");
              renderChecks();
              return true;
            }
            if (!sameBlock(op.ctx)) {
              const recovery = saved.drafts[key(op.ctx)];
              if (recovery?.text === text) delete saved.drafts[key(op.ctx)];
            }
            Object.assign(b, next);
            if (sameBlock(op.ctx)) {
              if (draftContent === text) draftContent = next.content;
              captureEditor(draftContent);
            }
            persist();
          }
          allBlocks.forEach(old => {
            const next = fresh.find(item => item.id === old.id && item.content_hash === old.content_hash);
            if (next) { old.start_line = next.start_line; old.end_line = next.end_line; }
          });
        }
        delete fullTextChapterCache[b.file.split("/")[0]]; chapterProgress.delete(b.file.split("/")[0]);
        if (auto) {
          if (!refresh.ok) throw new Error("Autosaved source. Reload the file to continue saving.");
          endTask(op, "saved to thesis");
          renderChecks();
          return true;
        }
        if (status === "verified" && b.status !== "verified") incrementDailyCount();
        if (sameInput(op)) {
          delete saved.drafts[key(origin(b))]; persist();
          await reloadCurrentFile(b.index);
          if (advance && sameBlock(op.ctx)) stepBlock(1);
        } else {
          message("Earlier draft saved. Newer local edits remain in recovery; reload before saving again if source positions changed.");
        }
        endTask(op, "saved to thesis");
        renderChecks();
        verifySectionPdfAfterSave(b.file,b.index,b.start_line,b.end_line,text);
        return true;
      } catch (error) { op.failed = true; endTask(op,error.message); renderChecks(); message("Save failed: " + error.message); return false; }
    };

    document.addEventListener("input", event => {
      interaction = true; lastActivity = Date.now();
      const el = event.target;
      if (el.id?.startsWith("q_ans_")) captureAnswer(el, getActiveBlock(), true);
      else if (el.id && el.id !== "sourceEditor" && $("inspectorContent").contains(el) && el.type !== "checkbox") { saved.fields[fieldId(el.id)] = el.value; persist(); }
    });
    document.addEventListener("pointerdown", () => { interaction = true; }, {passive:true});
    document.addEventListener("keydown", event => { interaction = true; if (event.key === "Escape") stopQuestionSpeech(); });
    document.addEventListener("focusin", event => { if (event.target.id?.startsWith("q_ans_")) remember(getActiveBlock(), event.target.id.slice(6)); });
    document.addEventListener("visibilitychange", () => { captureInputs(); flushPersistence(); });
    window.addEventListener("beforeunload", event => {
      stopQuestionSpeech();
      if (recording || recorderPending || storageWarning && Object.values(saved.drafts).some(d => d.state !== "saved")) { event.preventDefault(); event.returnValue = ""; }
    });
    setInterval(() => tickReminder(), 30000);
    renderRail();
  }
  return {microphoneBusy: () => Boolean(recording || recorderPending || tasks.get("transcription")?.running), install, init, setAutosave, remember, stopQuestionSpeech, readQuestions, startQuestionRecording, transcribeAnswer,
    applyTranscript, saveAnswer, tickReminder, progressCounts, flushPersistence, captureInputs, prepareReadingAnswers, searchContext,
    // Testable state, never contains raw audio. No telemetry or automatic inference.
    debug: () => ({saved,tasks,recording,compileState,storageWarning,writeChain})};
})();
