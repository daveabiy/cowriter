// SPDX-License-Identifier: AGPL-3.0-or-later
// Tool callbacks capture a single tab grant. Never export an unrestricted executor.
window.CowriterAgent = (() => {
  const $ = id => document.getElementById(id);
  const panel = $("agentPanel"), scope = $("agentScope"), indicator = $("agentIndicator");
  const mode = $("agentMode"), siteNotice = $("agentNotice").textContent;
  let session = null, project = null;
  const text = maxLength => ({type:"string", minLength:1, maxLength});
  const limit = {type:"integer", minimum:1, maximum:12};
  function tool(level, name, description, properties = {}, required = []) {
    return {level, name, description, inputSchema:{type:"object", properties, required, additionalProperties:false}};
  }
  const registry = [
    tool(1,"get_workspace_state","Read editor status and permitted tools without manuscript text."),
    tool(1,"get_active_passage","Read the saved source selection or authorized active block. Keep passage_id for proposals."),
    tool(2,"get_document_structure","List project chapters and headings in the saved document."),
    tool(2,"navigate_to_passage","Navigate to a previously returned evidence or heading ID.",{passage_id:text(64)},["passage_id"]),
    tool(2,"search_context","Find literal terms in the saved document. Matches are not proof.",{query:text(200),chapter_id:text(180),limit},["query"]),
    tool(2,"inspect_definitions","Find symbol bindings for selected lines. Other scopes are comparison candidates.",{limit}),
    tool(2,"inspect_citations","Inspect saved citations and cross-references. Shared keys do not establish support.",{limit}),
    tool(2,"get_review_findings","Read existing project review questions without generating new ones.",{limit}),
    tool(3,"propose_revision","Suggest a replacement for the exact saved passage. Does not apply or save.",
      {passage_id:text(64),replacement:text(12000),rationale:text(1200),
       evidence_refs:{type:"array",maxItems:8,items:text(64)}},["passage_id","replacement","rationale"]),
    tool(3,"get_proposal_outcome","Read a session proposal decision.",{proposal_id:text(64)},["proposal_id"]),
    tool(3,"create_review_task","Request a whole-project model review with explicit confirmation. May consume credits."),
    tool(3,"get_task_status","Check the requested project review.",{task_id:text(64)},["task_id"])
  ];
  class Failure extends Error {}
  function requireThat(value, code) { if (!value) throw new Failure(code); }
  function valid(value, rule) {
    if (rule.type === "integer") return Number.isInteger(value) && value >= rule.minimum && value <= rule.maximum;
    if (rule.type === "array") return Array.isArray(value) && value.length <= rule.maxItems && value.every(x => valid(x,rule.items));
    return typeof value === "string" && value.trim().length && value.length <= rule.maxLength;
  }
  function authorize(s, name, args) {
    requireThat(s === session && s.project === project, "SESSION_CLOSED");
    const schema = s.tools.find(t => t.name === name)?.inputSchema;
    requireThat(schema, "PERMISSION_DENIED");
    requireThat(args && typeof args === "object" && !Array.isArray(args) &&
      schema.required.every(k => Object.hasOwn(args,k)) &&
      Object.entries(args).every(([k,v]) => Object.hasOwn(schema.properties,k) && valid(v,schema.properties[k])), "INVALID_ARGUMENT");
  }
  function dirty(b) {
    return activeMode === "add" || Boolean(titleEdit) || draftContent !== b.content ||
      getEffectiveCurrentTex(b) !== b.content;
  }
  function selection(b, selectionOnly) {
    requireThat(b && !dirty(b), "DRAFT_PRESENT");
    const editor = [$("sourceEditor"),$("latexEditor")].find(el => el && el.getClientRects().length &&
      el.value === b.content && el.selectionEnd > el.selectionStart);
    requireThat(editor || !selectionOnly, "SELECT_SOURCE_TEXT");
    const start = editor?.selectionStart ?? 0, end = editor?.selectionEnd ?? b.content.length;
    requireThat(end - start <= 12000, "SELECT_SHORTER_TEXT");
    const line = pos => b.start_line + b.content.slice(0,pos).split("\n").length - 1;
    return {block:b, start, end, text:b.content.slice(start,end), lines:[line(start),line(Math.max(start,end-1))]};
  }
  function current(s,b) {
    requireThat(session === s && project === s.project, "SESSION_CLOSED");
    requireThat(getActiveBlock() === b && currentFile === b.file, "PASSAGE_CHANGED");
  }
  async function post(s, path, body) {
    const response = await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
      signal:s.controller.signal,body:JSON.stringify({...body,project:s.project})});
    const result = await response.json();
    requireThat(session === s,"SESSION_CLOSED");
    if (!response.ok || result.error) {
      const known = ["PROJECT_CHANGED","SOURCE_CHANGED","PASSAGE_NOT_FOUND","EVIDENCE_UNAVAILABLE"];
      throw new Failure(known.includes(result.error) ? result.error : "REQUEST_FAILED");
    }
    return result;
  }
  function observe(s,b,tool,args={}) {
    return post(s,"/api/agent/observation",{...args, tool,file:b.file,block:b.id,hash:b.content_hash});
  }
  const review = (s, action, fields={}) => post(s,"/api/thesis_review",{action,...fields});
  function progress(run) {
    const {task_id,phase,indexed,files,checked,added,failed,running,stop} = run;
    return {task_id,phase,indexed,files,checked,added,failed,running,stop_requested:stop};
  }
  async function reviewAction(s,name,args) {
    const data = await review(s,"status");
    if (name === "get_review_findings") {
      const count = args.limit ?? 6;
      return {questions:data.questions.slice(0,count).map(q => ({question:String(q.question).slice(0,800),
        answered:Boolean(q.answer), stale:Boolean(q.stale)})),truncated:data.questions.length > count};
    }
    if (name === "get_task_status") {
      requireThat(data.run?.task_id === args.task_id,"TASK_NOT_FOUND");
      return progress(data.run);
    }
    if (data.run?.running) return progress(data.run);
    requireThat(data.supported,"PROVIDER_UNAVAILABLE");
    const chat = data.provider === "chatgpt";
    const prompt = "Start a whole-project review? Saved LaTeX excerpts will be sent to " +
      data.provider + " / " + data.model + ". This may consume credits. " +
      (chat ? "ChatGPT plan usage has no enforced output-token cap. " : "") +
      "Use Project review to stop it. Disconnecting site tools will not stop the review.";
    requireThat(window.confirm(prompt) && s === session,"APPROVAL_REQUIRED");
    const result = await review(s,"start",{expected_provider:data.provider,expected_model:data.model,allow_chatgpt:chat});
    WholeThesisReview.refresh();
    return progress(result.run);
  }

  async function navigate(s,b,id) {
    requireThat(s.evidence.has(id),"PASSAGE_NOT_FOUND");
    const ref = await observe(s,b,"resolve",{passage_id:id});
    const query = new URLSearchParams({project:s.project,path:ref.file});
    const response = await fetch("/api/file?"+query,{signal:s.controller.signal});
    const data = await response.json();
    const target = data.blocks?.find(x => x.start_line <= ref.line && x.end_line >= ref.end);
    requireThat(response.ok && target && target.content.includes(ref.quote),"PASSAGE_NOT_FOUND");
    requireThat(!["figure","table","comments"].includes(blockFilter),"NAVIGATION_BLOCKED");
    current(s,b);
    requireThat(!dirty(b) && !document.querySelector("dialog[open]:not(#agentPanel)") && (s.mode !== "site" || !panel.open),"NAVIGATION_BLOCKED");
    await jumpToThesisBlock(ref.file,target.index,true,data);
    requireThat(getActiveBlock()?.id === target.id,"NAVIGATION_BLOCKED");
    return {passage_id:id,located:true};
  }

  function stale(p) {
    const b = getActiveBlock();
    return !b || b.id !== p.block.id || b.content_hash !== p.block.content_hash || b.content !== p.block.content || dirty(b);
  }
  async function outcome(s,p) {
    requireThat(p,"PROPOSAL_NOT_FOUND");
    if (p.status === "pending") {
      try { await observe(s,p.block,"validate"); }
      catch (error) {
        if (error.message !== "SOURCE_CHANGED") throw error;
        p.status = "stale";
      }
      if (getActiveBlock()?.id === p.block.id && stale(p)) p.status = "stale";
    }
    return {proposal_id:p.id,status:p.status};
  }
  async function execute(s,name,args) {
    const b = getActiveBlock();
    requireThat(b && currentFile === b.file,"NO_ACTIVE_PASSAGE");
    if (name === "get_proposal_outcome") return outcome(s,s.proposals.get(args.proposal_id));
    if (["get_review_findings","get_task_status","create_review_task"].includes(name)) return reviewAction(s,name,args);
    if (name === "navigate_to_passage") return navigate(s,b,args.passage_id);
    if (name === "get_document_structure") {
      const result = await observe(s,b,"structure");
      result.chapters = chapters.slice(0,100).map(c => ({id:c.id,title:c.title,file_count:c.files.length}));
      result.truncated ||= chapters.length > 100;
      return remember(s,result);
    }
    if (["search_context","inspect_definitions","inspect_citations"].includes(name)) {
      const lines = name === "search_context" ? {} : {lines:selection(b,false).lines};
      const result = await observe(s,b,name,{...args,...lines});
      current(s,b);
      return remember(s,result);
    }
    await observe(s,b,"validate");
    current(s,b);
    if (name === "get_workspace_state") return {version:1,has_unsaved_changes:dirty(b),
      scope:s.level,tools:s.tools.map(t => t.name),direct_write:false};
    if (name === "get_active_passage") {
      const p = s.pin || selection(b,false);
      current(s,p.block);
      requireThat(!dirty(b),"DRAFT_PRESENT");
      s.target = {...p,id:crypto.randomUUID()};
      return {passage_id:s.target.id,text:p.text,lines:p.lines};
    }
    requireThat(name === "propose_revision","PERMISSION_DENIED");
    const target = s.target;
    requireThat(target?.id === args.passage_id && !stale(target),"SOURCE_CHANGED");
    requireThat(s.proposals.size < 30,"SESSION_LIMIT");
    const refs = args.evidence_refs || [];
    requireThat(refs.every(id => s.evidence.has(id)),"EVIDENCE_UNAVAILABLE");
    const p = {...target,id:crypto.randomUUID(),status:"pending",replacement:args.replacement,
      rationale:args.rationale,refs:refs.map(id => s.evidence.get(id))};
    s.proposals.set(p.id,p);
    window.StudioHistory?.capture(p.block)("Revision proposed");
    showToast("Agent revision ready. Open Agent access to review.");
    return {proposal_id:p.id,status:p.status};
  }
  function remember(s,result) {
    for (const entry of result.matches || result.headings || []) {
      s.evidence.set(entry.passage_id,entry);
      if (s.evidence.size > 300) s.evidence.delete(s.evidence.keys().next().value);
    }
    return result;
  }
  async function invoke(s,name,args={}) {
    try {
      authorize(s,name,args);
      requireThat(!s.busy,"BUSY");
      s.busy = true;
      try {
        const data = await execute(s,name,args);
        requireThat(session === s,"SESSION_CLOSED");
        return {ok:true,tool:name,data};
      } finally { s.busy = false; }
    } catch (error) {
      const code = error instanceof Failure ? error.message : "REQUEST_FAILED";
      if (code === "PROJECT_CHANGED" && session === s) disconnect();
      return {ok:false,error:{code}};
    } finally {
      if (session === s) {
        const item = document.createElement("li");
        item.textContent = new Date().toLocaleTimeString()+" · "+name;
        $("agentActivity").prepend(item);
        if ($("agentActivity").children.length > 30) $("agentActivity").lastChild.remove();
        render();
      }
    }
  }

  async function accept(s,p) {
    try {
      requireThat(p.status === "pending" && !stale(p),"SOURCE_CHANGED");
      await observe(s,p.block,"validate");
      requireThat(p.status === "pending" && !stale(p),"SOURCE_CHANGED");
      const next = p.block.content.slice(0,p.start)+p.replacement+p.block.content.slice(p.end);
      rememberDraftEdit();
      onEditorInput(next,{deferAutosave:true});
      p.status = "accepted_into_draft";
      window.StudioHistory?.capture(p.block)("Revision accepted into draft");
      panel.close();
      showToast("Revision in draft. Review LaTeX before saving.");
    } catch (error) {
      if (error.message === "SOURCE_CHANGED") p.status = "stale";
      else $("agentStatus").textContent = "Could not verify the saved source. No revision applied.";
    }
    render();
  }
  function card(s,p) {
    const article = document.createElement("article");
    function add(tag,value) {
      const el = document.createElement(tag);
      el.textContent = value;
      article.append(el);
      return el;
    }
    add("strong","Revision · "+p.status.replaceAll("_"," "));
    add("p",p.rationale);
    add("small","Original LaTeX");
    add("pre",p.text);
    add("small","Proposed LaTeX");
    add("pre",p.replacement);
    for (const ref of p.refs) add("p",ref.section+" · line "+ref.line+" · "+ref.reason+"\n"+ref.excerpt);
    if (p.status === "pending") {
      const apply = add("button","Accept into draft");
      apply.disabled = stale(p);
      if (apply.disabled) add("p","Return to the unchanged, saved passage to accept.");
      apply.onclick = () => accept(s,p);
      add("button","Reject").onclick = () => {p.status = "rejected"; window.StudioHistory?.capture(p.block)("Revision rejected"); render();};
    }
    return article;
  }
  function render() {
    const s = session;
    const pending = s ? [...s.proposals.values()].filter(p => p.status === "pending").length : 0;
    indicator.hidden = !s;
    indicator.textContent = pending ? "Agent · "+pending+" pending" : "Agent connected";
    scope.disabled = Boolean(s);
    $("agentConnect").hidden = Boolean(s);
    $("agentDisconnect").hidden = !s;
    mode.disabled = Boolean(s);
    const available = mode.value !== "site" || window.CowriterSiteTools?.available();
    $("agentConnect").textContent = mode.value === "site" ? "Enable site tools" : "Start session";
    $("agentNotice").textContent = mode.value === "site" ? siteNotice :
      mode.value === "chat" ? "Use the provider selected in Models. Tool results may include manuscript text. Each question needs confirmation." :
      "No automatic connection. Copy instructions into another chat, inspect each request here and choose which results to share.";
    $("agentConnect").disabled = !available || !project || !currentProjectInfo?.remember_projects;
    $("agentStatus").textContent = s ? s.tools.length+" tools enabled for this session." :
      !available ? "This browser does not provide WebMCP. Site tools are off." :
      !project || !currentProjectInfo?.remember_projects ? "Open a private local project first." : "Off. For selection only, select saved LaTeX in Source before enabling.";
    $("agentProposals").replaceChildren(...(s ? [...s.proposals.values()].reverse().map(p => card(s,p)) : []));
  }
  function disconnect() {
    window.StudioVoice?.end();
    const old = session;
    session = null;
    old?.controller.abort();
    $("agentActivity").replaceChildren();
    render();
  }
  $("agentConnect").onclick = async () => {
    if (session || !project || !currentProjectInfo?.remember_projects) return;
    const level = scope.value === "active" ? 1 : Number(scope.value);
    const s = {project,level,mode:mode.value,controller:new AbortController(),proposals:new Map(),evidence:new Map(),
      tools:registry.filter(t => t.level <= level)};
    try {
      if (scope.value === "1") s.pin = selection(getActiveBlock(),true);
      session = s;
      render();
      const b = getActiveBlock();
      requireThat(b,"NO_ACTIVE_PASSAGE");
      await observe(s,b,"validate");
      current(s,b);
      const execute = (name,args) => invoke(s,name,args);
      if (s.mode === "site") {
        await window.CowriterSiteTools.register(s.tools,execute,s.controller.signal);
      } else {
        await window.CowriterChat.connect({project,manual:s.mode === "manual",tools:s.tools,execute,signal:s.controller.signal});
      }
    } catch (error) {
      if (s.controller.signal.aborted || (session && session !== s)) return;
      disconnect();
      $("agentStatus").textContent = error instanceof Failure && level === 1 ?
        "Select a saved source passage up to 12,000 characters first." : s.mode === "site" ?
        "Check the saved passage and WebMCP availability. Site tools are off." : "Check the saved passage and selected provider in Models.";
    }
  };
  mode.onchange = render;
  $("agentDisconnect").onclick = disconnect;
  $("agentClose").onclick = () => panel.close();
  $("navAgent").onclick = indicator.onclick = () => {
    $("toolsMenu").open = false;
    if (!session && !window.CowriterSiteTools?.available() && mode.value === "site") mode.value = "chat";
    render();
    $("studioSettings").open = true;
    if (!panel.open) panel.show();
  };
  window.addEventListener("pagehide",disconnect);
  async function discuss() {
    if (!panel.open) panel.show();
    if (!session) {
      mode.value = "chat";
      scope.value = "active";
      await $("agentConnect").onclick();
    }
    const ready = session?.mode === "chat" && !$("agentConversation").hidden;
    $("studioSettings").open = !ready;
    if (ready) $("agentPrompt").focus({preventScroll:true});
    return ready;
  }
  return {discuss, setProject(id) { project = id; disconnect(); }};
})();
