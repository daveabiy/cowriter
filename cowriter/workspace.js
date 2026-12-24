// SPDX-License-Identifier: AGPL-3.0-or-later
// One manuscript editor. Layout changes move the companion, never the draft.
window.StudioWorkspace = (() => {
  const $ = id => document.getElementById(id);
  const dock = $("agentPanel"), shell = document.querySelector(".workspace");
  const layout = $("studioLayout"), palette = $("studioPalette"), drawer = $("studioDrawer");
  const out = $("studioOutput"), filter = $("studioFind"), outline = $("outlinePane");
  const settings = $("studioSettings"), inspector = $("inspectorPane");
  const log = [];
  let key, saved = {}, current = "", output = "", restoring = false;
  shell.append(dock);
  function button(parent,title,fn) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = title;
    b.onclick = fn;
    parent.append(b);
    return b;
  }
  function inspect(tab) {
    if (dock.open && (innerWidth < 1440 || !["source","pdf"].includes(tab))) dock.close();
  }
  function prepareDock() {
    document.body.classList.remove("pdf-full-window","outline-mobile-open");
    if (innerWidth < 1440 || !["source","pdf"].includes(inspectorTab)) closeInspector(false);
    if (innerWidth < 1150) outline.classList.add("collapsed");
    refresh();
  }
  function idleDiscussion() {
    prepareDock();
    if (!dock.open) dock.show();
    if ($("agentDisconnect").hidden) {
      $("agentMode").value="chat";
      $("agentScope").value="active";
      $("agentMode").onchange();
      settings.open=false;
      $("studioStartChat").hidden=false;
      $("studioHint").hidden=false;
    }
  }
  $("studioStartChat").onclick=()=>discuss();
  async function discuss() {
    prepareDock();
    const ready=await CowriterAgent.discuss();
    refresh();
    return ready;
  }
  function agent() {
    prepareDock();
    $("navAgent").click();
    settings.open = true;
  }
  function view(name) {
    if (name === "Manuscript") {
      dock.close();
      closeInspector(false);
    } else if (name === "Explain") {
      if (getActiveBlock()) Explain.open(getActiveBlock());
    } else if (name === "Discuss") return discuss();
    else if (name === "Agent") agent();
    else if (name === "Review") openPartnerTool("interview");
    else if (name === "Context") openPartnerTool("similar");
    else setInspector({LaTeX:"source",PDF:"pdf",Notes:"comment"}[name]);
  }
  const views = ["Manuscript","LaTeX","PDF","Review","Explain","Discuss","Context","Agent","Notes"];
  const commands = new Map(views.map(k=>[k,()=>view(k)]));
  for (const [id,names] of [["studioTabs",["Manuscript"]],["studioCompanionTabs",views.slice(3,8)],["studioChatTabs",views.slice(3,8)]]) {
    for (const name of names) button($(id),name,commands.get(name)).setAttribute("aria-label",name+" · "+$(id).getAttribute("aria-label"));
  }
  $("studioTabs").append($("manuscriptTools"));
  const guide=$("scholarGuide"), panels=$("studioPanels"), desktop=matchMedia("(min-width: 901px)");
  const controls=button($("studioTabs"),"•••",()=>{
    const expanded=document.body.classList.toggle("showWritingTools");
    controls.setAttribute("aria-expanded",expanded);
  });
  controls.id="writingToolsToggle";
  controls.title="Writing controls, navigation and audio";
  controls.setAttribute("aria-label",controls.title);
  controls.setAttribute("aria-expanded","false");
  const selectors=document.createElement("div");
  selectors.id="explorerFiles";
  const folderState=new Map();
  let shownFile="";
  function explorer(){
    if(!document.body.classList.contains("scholar"))return;
    const entries=[...outline.querySelectorAll(".outline-item")];
    const changed=currentFile!==shownFile;
    shownFile=currentFile;
    selectors.replaceChildren();
    const heading=document.createElement("strong");
    heading.textContent="Thesis explorer";
    selectors.append(heading);
    const folders=new Map(), seen=new Set();
    chapters.forEach((chapter,i)=>{
      for(const file of chapter.files){
        if(seen.has(file))continue;
        seen.add(file);
        let container=selectors,path="";
        const parts=file.split("/");
        const name=parts.pop();
        for(const part of parts){
          path+=part+"/";
          if(!folders.has(path)){
            const node=document.createElement("details"), label=document.createElement("summary");
            label.textContent=part;
            node.append(label);
            const id=path;
            node.open=(changed && currentFile.startsWith(id)) || (folderState.get(id) ?? currentFile.startsWith(id));
            node.ontoggle=()=>{if(node.isConnected)folderState.set(id,node.open);};
            container.append(node);
            folders.set(path,node);
          }
          container=folders.get(path);
        }
        const fileButton=button(container,name,()=>{
          if(file===currentFile){
            const expanded=fileButton.getAttribute("aria-expanded")!=="true";
            fileButton.setAttribute("aria-expanded",expanded);
            for(const item of entries)item.hidden=!expanded;
            return;
          }
          if(!beforeNavigate())return;
          $("chapterSelect").value=i;
          onChapterChange(file);
        });
        fileButton.title=file;
        if(file===currentFile){
          fileButton.setAttribute("aria-expanded","true");
          for(const item of entries){
            item.title=item.dataset.passage;
            item.setAttribute("aria-label",item.dataset.passage);
          }
          container.append(...entries);
        }
      }
    });
    outline.prepend(selectors);
  }
  const search=$("projectSearch");
  for(const modal of [search,palette,$("knowledge")]){
    modal.addEventListener("click",event=>{
      if(event.target!==modal)return;
      const r=modal.getBoundingClientRect();
      if(event.clientX<r.left || event.clientX>r.right || event.clientY<r.top || event.clientY>r.bottom)modal.close();
    });
    modal.addEventListener("dblclick",e=>{if(e.target.closest(".project-search-header,#kgTitle"))modal.close();});
  }
  window.addEventListener("keydown",event=>{
    if(event.key==="Escape" && search.open){
      event.preventDefault();event.stopImmediatePropagation();search.close();
    }
  },true);
  // Only panel launchers participate. Never replay a form submission or an edit.
  document.addEventListener("click",e=>{
    if(e.detail!==2)return;
    if(e.target.closest("#explorerFiles button[aria-expanded]")){
      e.preventDefault();e.stopImmediatePropagation();
      const file=e.target.closest("button");
      file.setAttribute("aria-expanded","false");
      for(const row of selectors.querySelectorAll(".outline-item"))row.hidden=true;
      return;
    }
    const tool=e.target.closest("#studioRail button,#studioTabs button,#studioChatTabs button,#studioCompanionTabs button,#studioPanels button,#studioDiscuss,#scholarGuide nav button,#navContext,#passageGrammar,#passageTasks,#toolsMenu summary,.workspace-options summary");
    if(!tool)return;
    e.preventDefault();e.stopImmediatePropagation();
    if(tool.closest("#studioPanels") || tool.title==="History")showOutput("");
    else if(tool.id==="writingToolsToggle"){
      document.body.classList.remove("showWritingTools");controls.setAttribute("aria-expanded","false");
    }else if(tool.title==="Explorer")outline.classList.add("collapsed");
    else if(tool.title==="Settings" || tool.matches("summary"))(tool.closest("details")||menu).open=false;
    else if(tool.title==="Search")search.close();
    else {
      dock.close();
      closeInspector(false);
      document.body.classList.add("guideClosed");
    }
  },true);
  $("studioTabs").firstElementChild.addEventListener("click",()=>document.body.classList.remove("guideClosed"));
  const bounds=new ResizeObserver(()=>document.body.style.setProperty("--drawer-start",outline.offsetWidth+$("studioRail").offsetWidth+"px"));
  bounds.observe(outline);
  bounds.observe($("studioRail"));
  function arrange(){
    const enabled=desktop.matches && (!current || current==="Research workspace") && !!key;
    document.body.classList.toggle("scholar",enabled);
    if(enabled){
      explorer();
      drawer.prepend(panels);
    }else{
      if(selectors.isConnected)renderOutline();
      $("studioSaved").before(panels);
    }
    refresh();
  }
  desktop.addEventListener("change",arrange);
  const ask=guide.querySelector("input");
  function explainQuestion(question){
    if(!getActiveBlock())return;
    Explain.open(getActiveBlock());
    $("explainQuestion").value=question;
    $("explainQuestion").dispatchEvent(new Event("input",{bubbles:true}));
    $("explainQuestion").focus();
  }
  for(const item of guide.querySelectorAll("section:first-of-type button"))
    item.onclick=()=>explainQuestion("Explain the "+item.textContent.toLowerCase()+" of this passage.");
  guide.querySelector("form").onsubmit=e=>{e.preventDefault();explainQuestion(ask.value);};
  guide.ondblclick=e=>{
    if(!e.target.closest("button,input"))document.body.classList.add("guideClosed");
  };
  const rail = [
    ["Explorer","M3 5h7l2 3h9v12H3Z",toggleOutline],
    ["Search","M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6",openProjectSearch],
    ["Knowledge graph","M7 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M21 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M14 19a2 2 0 1 1-4 0 2 2 0 1 1 4 0M6 8l5 9m2 0 5-8M7 6l10 1",()=>CowriterKnowledge.open()],
    ["References","M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",()=>setInspector("cite")],
    ["Review","M6 4h13v17H5V4Zm2 8 3 3 6-6"],
    ["Figures","M3 4h18v16H3ZM3 17l6-6 4 4 3-3 5 5M16 8h1",()=>openPartnerTool("figure")],
    ["Discuss","M4 4h16v13H9l-5 4ZM8 9h8m-8 4h5"],
    ["History","M3 10a9 9 0 1 1 2 8M3 4v6h6M12 7v5l4 2",()=>showOutput("History")],
    ["Agent","M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2Z"],
    ["Settings","M4 7h5m5 0h6M4 17h10m4 0h2M9 5h5v4H9Zm5 10h4v4h-4Z",()=>document.querySelector(".workspace-options summary").click()]
  ];
  for (const [name,path,fn] of rail) {
    if (fn) commands.set(name,fn);
    const b = button($("studioRail"),"",commands.get(name));
    b.title = name;
    b.setAttribute("aria-label",name);
    b.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+path+'"/></svg>';
  }
  function updateOutput() {
    if (!output) return;
    if (output==="History") return StudioHistory.render(out);
    const debug = RefinerUX.debug();
    const lines = [...debug.tasks.values()].map(t=>[t.task || t.ctx?.file || "Task",t.running?"running":t.status || "finished"].join(" · "));
    const check = debug.compileState.get(currentFile);
    const contents = {
      Transcript:log.join("\n\n"),
      Activity:[...$("agentActivity").children].map(el=>el.textContent).join("\n"),
      Changes:[...$("agentProposals").querySelectorAll("article")].map(el=>[...el.children].filter(c=>c.tagName!=="BUTTON").map(c=>c.textContent).join("\n")).join("\n\n"),
      Problems:check?.error || check?.result?.error || (check?.result?.success===false ? "Compilation failed. Open LaTeX diagnostics." : ""),
      Tasks:lines.join("\n"),
      Output:[$("readerStatus")?.textContent,$("agentProgress").textContent,check?.result && (check.result.success?"Compilation succeeded":"Compilation failed")].filter(Boolean).join("\n")
    };
    out.textContent = contents[output] || (output==="Problems" ?
      (check?.result?.success?"Latest compilation succeeded.":"No diagnostics yet. Check the current LaTeX source.") : "No entries yet.");
    const links = {Changes:["Review proposals",agent],Problems:["LaTeX diagnostics",()=>openPartnerTool("latex_fix")],
      Tasks:["Writing tasks",()=>WritingPlanner.togglePlanned()],Output:["Model log",()=>openPartnerTool("log")]};
    if (links[output]) button(out,...links[output]);
  }
  function showOutput(name) {
    output = name;
    drawer.hidden = !name && !document.body.classList.contains("scholar");
    document.body.classList.toggle("drawerClosed",!name);
    if (!name) maximize(false);
    $("studioHeading").textContent = name;
    updateOutput();
    refresh();
  }
  function transcript(who,text) {
    log.push(new Date().toLocaleTimeString()+" · ¶ "+((getActiveBlock()?.index ?? -1)+1)+" · "+who+" · "+text);
    if (log.length>60) log.shift();
    if (output==="Transcript") updateOutput();
  }
  for (const name of ["Problems","Output","Tasks","Transcript","Changes","Activity","History"]) {
    commands.set("Show "+name,()=>showOutput(name));
    button($("studioPanels"),name,()=>showOutput(output===name?"":name));
  }
  $("studioHide").onclick=()=>showOutput("");
  $("studioDiscuss").onclick=discuss;
  function maximize(value) {
    drawer.classList.toggle("maximized",value);
    $("studioMaximize").setAttribute("aria-label",value?"Restore panel":"Maximize panel");
  }
  $("studioMaximize").onclick=()=>maximize(!drawer.classList.contains("maximized"));
  $("studioDrawerBar").ondblclick=$("studioMaximize").onclick;
  document.addEventListener("cowriter-history",()=>{if(output==="History")updateOutput();});
  const jump=$("jumpNumber"), theme=$("quickTheme"), menu=document.querySelector(".workspace-options");
  theme.innerHTML=$("focusThemeSelect").innerHTML;
  theme.value=$("focusThemeSelect").value;
  theme.onchange=()=>{setFocusTheme(theme.value);menu.open=false;};
  $("focusThemeSelect").addEventListener("change",()=>menu.open=false);
  document.addEventListener("pointerdown",e=>{if(!menu.contains(e.target))menu.open=false;},true);
  for(const id of ["paperInk","paperSize","paperSpacing"]){
    const control=$(id), pref="cowriter."+id;
    const value=workspaceStorage.getItem(pref);
    if(value)control.value=value;
    function applyReading(){
      document.body.dataset.ink=$("paperInk").value;
      document.body.style.setProperty("--reading-size",$("paperSize").value+"px");
      document.body.style.setProperty("--reading-spacing",$("paperSpacing").value/10);
    }
    control.oninput=()=>{applyReading();workspaceStorage.setItem(pref,control.value);};
    applyReading();
  }
  $("quickParagraph").onclick=()=>setViewMode(lastGroupingState?.mode==="zoomed"?"normal":"zoomed");
  jump.onkeydown=e=>{
    if(e.key!=="Enter")return;
    e.preventDefault();e.stopPropagation();
    if(!jump.value || !jump.reportValidity())return;
    if(!beforeNavigate())return;
    const pos=jump.valueAsNumber-1;
    jump.blur();
    jumpToFilteredPos(pos);
    $("manuscriptPane").scrollTop=0;
  };
  jump.onblur=()=>refresh();
  const passageTabs=$('passageTabs');
  let openPassages=[], openingPassage=false, tabProject=null;
  function identity(b) {return JSON.stringify([b.file,b.id]);}
  function beforeNavigate(){
    if(titleEdit || activeMode==='add') {
      showToast('Finish or cancel the title or new passage before navigating.');
      return false;
    }
    RefinerUX.captureInputs();
    return true;
  }
  function isDraft(tab){
    const b=getActiveBlock();
    if(b && identity(b)===tab.key)return draftContent!==b.content;
    const records=RefinerUX.debug().saved.drafts;
    return Boolean(records[JSON.stringify([tab.file,tab.id,'editor'])]);
  }
  async function openPassage(tab){
    if(openingPassage || !beforeNavigate())return;
    const token=tabProject, origin=getActiveBlock(), file=currentFile;
    openingPassage=true;
    try {
      const response=await fetch('/api/file?path='+encodeURIComponent(tab.file));
      if(!response.ok)throw Error('Could not open this file.');
      const data=await response.json();
      if(token!==tabProject || origin!==getActiveBlock() || currentFile!==file)return;
      const block=data.blocks?.find(b=>b.id===tab.id);
      if(!block || (isDraft(tab) && block.content_hash!==tab.hash)){
        showToast('This passage changed. Its draft remains in recovery.');return;
      }
      setFilter('all',false);
      await jumpToThesisBlock(tab.file,block.index,true,data);
    } catch {showToast('Could not open this passage.');}
    finally {openingPassage=false;}
  }
  function renderPassageTabs(b){
    if(!key || !b || b.file!==currentFile)return;
    const id=identity(b);
    // Keep unsaved passages available and reuse one tab for ordinary navigation.
    openPassages=openPassages.filter(t=>t.key===id || isDraft(t));
    let tab=openPassages.find(t=>t.key===id);
    if(!tab){tab={key:id,id:b.id,file:b.file,hash:b.content_hash,index:b.index};openPassages.push(tab);}
    tab.hash=b.content_hash;tab.index=b.index;
    tab.label=manuscriptLabel(b);
    passageTabs.replaceChildren();
    for(const entry of openPassages){
      const box=document.createElement('span');box.className='openPassage';
      const select=button(box,(isDraft(entry)?'● ':'')+entry.label,()=>openPassage(entry));
      select.title=entry.file+' · passage '+(entry.index+1)+(isDraft(entry)?' · unsaved draft':'');
      select.setAttribute('aria-current',String(entry.key===id));
      const close=button(box,'×',()=>{
        if(isDraft(entry) && !confirm('Close this tab? Its unsaved draft remains in local recovery.'))return;
        if(entry.key===id && openPassages.length>1){
          const next=openPassages.find(t=>t!==entry);
          openPassages=openPassages.filter(t=>t!==entry);void openPassage(next);
        }else if(entry.key!==id){openPassages=openPassages.filter(t=>t!==entry);renderPassageTabs(getActiveBlock());}
      });
      close.setAttribute('aria-label','Close '+entry.label);
      box.append(select,close);passageTabs.append(box);
    }
  }
  function adjacentHeading(direction){
    const blocks=filteredIndices.map(i=>allBlocks[i]);
    if(!blocks[activePos])return null;
    const section=blocks[activePos].section || '';
    let i=activePos;
    if(direction>0){
      while(i<blocks.length && (blocks[i].section || '')===section)i++;
      return i<blocks.length?i:null;
    }
    while(i>=0 && (blocks[i].section || '')===section)i--;
    if(i<0)return null;
    const previous=blocks[i].section || '';
    while(i>0 && (blocks[i-1].section || '')===previous)i--;
    return i;
  }
  function stepSection(direction){
    const target=adjacentHeading(direction);
    if(target!==null){jumpToFilteredPos(target);$('manuscriptPane').scrollTop=0;}
    else void openAdjacentSection(direction);
  }
  for(const [id,direction,section] of [['sectionPrevious',-1,true],['passagePrevious',-1,false],['passageNext',1,false],['sectionNext',1,true]])
    $(id).onclick=()=>section?stepSection(direction):stepBlock(direction);
  function refresh() {
    const b = getActiveBlock();
    if (!$("agentDisconnect").hidden || settings.open) {
      $("studioStartChat").hidden=true;
      $("studioHint").hidden=true;
    }
    renderPassageTabs(b);
    $('passagePosition').textContent=b?(activePos+1)+' / '+filteredIndices.length:'0 / 0';
    $('passagePrevious').disabled=!b || activePos<=0;
    $('passageNext').disabled=!b || activePos>=filteredIndices.length-1;
    $('sectionPrevious').disabled=!b || (adjacentHeading(-1)===null && !adjacentSectionFile(-1)) || sectionNavigationPending;
    $('sectionNext').disabled=!b || (adjacentHeading(1)===null && !adjacentSectionFile(1)) || sectionNavigationPending;
    const styled=document.body.classList.contains("scholar");
    drawer.hidden=!styled && !output;
    if(styled){
      document.body.classList.toggle("editingPassage",activeMode!=="view" || !!titleEdit);
      $("guidePosition").textContent="Active passage · "+(b?activePos+1:0)+" / "+filteredIndices.length;
      if(ask.dataset.block!==b?.id){ask.value="";ask.dataset.block=b?.id||"";}
    }
    jump.max=filteredIndices.length;
    jump.disabled=!b;
    if(document.activeElement!==jump)jump.value=b?activePos+1:"";
    $("jumpCount").textContent="/"+filteredIndices.length;
    $("quickParagraph").setAttribute("aria-pressed",lastGroupingState?.mode==="zoomed");
    const selected=dock.open?(settings.open?"Agent":"Discuss"):!inspector.classList.contains("collapsed")?
      ({cite:"References",partner:partnerSubTab==="figure"?"Figures":partnerSubTab==="interview"?"Review":""})[inspectorTab]:"";
    for(const item of $("studioRail").children)item.setAttribute("aria-pressed",
      item.title===selected || (item.title==="History" && output==="History") ||
      (item.title==="Explorer" && !outline.classList.contains("collapsed")));
    $("studioSaved").textContent = !b ? "No passage" : draftContent !== b.content || activeMode==="add" ? "Draft" : "Saved";
    $("studioTarget").textContent = !b ? "No passage" : ($("agentScope").value==="1" && !$("agentDisconnect").hidden ?
      "Pinned source selection" : (currentChapter?.title || currentChapter?.id || "Manuscript")+" · Passage "+(b.index+1));
    for (const b of $("studioPanels").children) b.setAttribute("aria-pressed",b.textContent===output);
    const active = inspector.classList.contains("collapsed") ? "Manuscript" : ({source:"LaTeX",pdf:"PDF"})[inspectorTab];
    $("studioTabs").firstElementChild.setAttribute("aria-pressed",active==="Manuscript");
    for (const tab of $("studioChatTabs").children) tab.setAttribute("aria-pressed",tab.textContent===(settings.open?"Agent":"Discuss"));
  }
  settings.addEventListener("toggle", refresh);
  dock.addEventListener("close",refresh);
  new MutationObserver(refresh).observe($("agentDisconnect"),{attributes:true,attributeFilter:["hidden"]});
  new MutationObserver(refresh).observe(inspector,{attributes:true,attributeFilter:["class"]});
  new MutationObserver(()=>{if(output) updateOutput();}).observe($("agentProposals"),{childList:true});
  new MutationObserver(()=>{if(output==="Activity") updateOutput();}).observe($("agentActivity"),{childList:true});
  for(const name of ["calmTasks","readerStatus","agentProgress"]) {
    if($(name))new MutationObserver(()=>{if(["Tasks","Output","Problems"].includes(output))updateOutput();}).observe($(name),{childList:true,subtree:true});
  }
  $("navAgent").addEventListener("click",prepareDock);
  $("agentIndicator").addEventListener("click",prepareDock);
  function resize(handle,property,axis,min,max) {
    const set = n => shell.parentElement.style.setProperty(property,Math.max(min,Math.min(max(),n))+"px");
    handle.onpointerdown=e=>{
      handle.setPointerCapture(e.pointerId);
      handle.onpointermove=event=>set(axis==="x"?innerWidth-event.clientX:drawer.getBoundingClientRect().bottom-event.clientY);
    };
    handle.onlostpointercapture=()=>handle.onpointermove=null;
    handle.onkeydown=e=>{
      if(!e.key.startsWith("Arrow"))return;
      e.preventDefault();
      set((axis==="x"?dock.offsetWidth:drawer.offsetHeight)+(["ArrowLeft","ArrowUp"].includes(e.key)?20:-20));
    };
  }
  const grip=document.createElement("div");
  grip.id="studioGrip"; grip.tabIndex=0;
  grip.setAttribute("role","separator");grip.setAttribute("aria-label","Companion width");grip.setAttribute("aria-orientation","vertical");
  dock.before(grip);
  grip.title="Double-click to collapse";
  grip.ondblclick=()=>dock.close();
  for(const bar of [$("studioChatTabs"),$("studioCompanionTabs"),document.querySelector(".inspector-tabs")]){
    bar.ondblclick=e=>{
      if(!e.target.closest("button"))dock.contains(bar)?dock.close():closeInspector(false);
    };
  }
  new MutationObserver(refresh).observe(dock,{attributes:true,attributeFilter:["open"]});
  new MutationObserver(refresh).observe(outline,{attributes:true,attributeFilter:["class"]});
  resize(grip,"--studio-width","x",310,()=>innerWidth*.45);
  resize($("studioDrawerBar"),"--studio-height","y",95,()=>innerHeight*.45);
  const presets = {
    "Research workspace":["Manuscript","Problems"],
    Classic:["Manuscript",""],
    Writing:["Manuscript","",true],"LaTeX editing":["LaTeX","Problems"],
    "Scientific review":["Review","Changes"],Research:["Context",""],
    Discussion:["Discuss","Transcript"],"Thesis defence":["Discuss","Transcript",true],
    "PDF editing":["PDF",""],"Literature review":["PDF","",false]
  };
  function options() {
    layout.replaceChildren(new Option("Layout",""));
    for(const name of [...Object.keys(presets),...Object.keys(saved.custom||{})])layout.add(new Option(name,name));
    layout.add(new Option("Save layout…","save"));
    layout.add(new Option("Reset layout","reset"));
    layout.value=current || (desktop.matches?"Research workspace":"");
  }
  function store() {
    if(key)workspaceStorage.setItem(key,JSON.stringify({...saved,current}));
  }
  function apply(name) {
    const spec = presets[name] || saved.custom?.[name];
    if (!Array.isArray(spec) || !views.includes(spec[0])) return;
    current=name;
    arrange();
    document.body.classList.remove("guideClosed","showWritingTools");
    controls.setAttribute("aria-expanded","false");
    if(!restoring && name==="Research workspace")setFocusTheme("midnight");
    if(restoring && name==="Classic"){
      layout.value=name;
      return;
    }
    const [tab,bottom,hide,width,height,stack] = spec;
    document.body.style.setProperty("--studio-width",width||"");
    document.body.style.setProperty("--studio-height",height||"");
    shell.classList.toggle("studioStack",Boolean(stack));
    outline.classList.toggle("collapsed",!!hide || innerWidth<1000);
    dock.close();
    if(tab==="Discuss" && restoring) {
      // Restore placement only. Never reactivate an authorization on reload.
      idleDiscussion();
    } else view(tab);
    showOutput(bottom);
    current=name;
    layout.value=current || (desktop.matches?"Research workspace":"");
    store();
  }
  layout.onchange=()=>{
    const name=layout.value;
    if(name==="reset"){
      saved={}; current=""; options(); apply("Writing");return;
    }
    if(name==="save"){
      const title=prompt("Name this workspace layout")?.trim().slice(0,48);
      if(!title || title in presets || ["save","reset"].includes(title)){layout.value=current;return;}
      const tab=dock.open?"Discuss":inspector.classList.contains("collapsed")?"Manuscript":
        ({source:"LaTeX",pdf:"PDF",comment:"Notes",partner:partnerSubTab==="similar"?"Context":"Review"})[inspectorTab] || "Manuscript";
      const size=k=>document.body.style.getPropertyValue(k);
      saved.custom={...saved.custom,[title]:[tab,output,outline.classList.contains("collapsed"),size("--studio-width"),size("--studio-height"),shell.classList.contains("studioStack")]};
      current=title; options();store();return;
    }
    apply(name);
  };
  for (const name of Object.keys(presets)) commands.set("Layout · "+name,()=>apply(name));
  commands.set("Split below",()=>{shell.classList.add("studioStack");view("LaTeX");});
  commands.set("Split beside",()=>{shell.classList.remove("studioStack");view("LaTeX");});
  commands.set("Voice Mode",()=>$("studioVoice").click());
  commands.set("Focus writing",()=>apply("Writing"));
  commands.set("Next passage",()=>stepBlock(1));
  commands.set("Previous passage",()=>stepBlock(-1));
  commands.set("Backups and Git",()=>setInspector("git"));
  commands.set("Toggle paragraph view",()=>$("quickParagraph").click());
  commands.set("Jump to passage",()=>jump.focus());
  const list=$("studioResults");
  function results() {
    list.replaceChildren();
    const query=filter.value.trim().toLowerCase();
    const recent=Array.isArray(saved.recent)?saved.recent:[];
    const names=new Set([...recent,...commands.keys()]);
    const fuzzy=[];
    function add(name){
      button(list,name,()=>{
        palette.close();
        saved.recent=[name,...recent.filter(n=>n!==name)].slice(0,6);
        store();
        commands.get(name)();
      });
    }
    for(const name of names){
      if(!commands.has(name))continue;
      const label=name.toLowerCase();
      if(label.includes(query))add(name);
      else {
        let i=0;
        for(const c of label)if(c===query[i])i++;
        if(i===query.length)fuzzy.push(name);
      }
    }
    fuzzy.forEach(add);
  }
  filter.oninput=results;
  window.addEventListener("keydown",e=>{
    if(!palette.open)return;
    if(e.key==="Escape"){e.preventDefault();e.stopImmediatePropagation();palette.close();}
    if(e.key==="Enter" && e.target===filter){e.preventDefault();list.firstChild?.click();}
    if(["ArrowDown","ArrowUp"].includes(e.key)){
      e.preventDefault();
      const items=[filter,...list.children];
      items[(items.indexOf(e.target)+(e.key==="ArrowDown"?1:-1)+items.length)%items.length].focus();
    }
  },true);
  $("studioCommands").onclick=()=>{filter.value="";results();palette.showModal();filter.focus();};
  document.addEventListener("keydown",event=>{
    if(event.defaultPrevented || document.querySelector('dialog[open], [popover]:popover-open') || projectModalOpen || figLightboxOpen || fullTextMapOpen)return;
    if((event.ctrlKey||event.metaKey) && !event.altKey && ['<','>'].includes(event.key)){
      event.preventDefault();stepBlock(event.key==='<'?-1:1);return;
    }
    if((event.ctrlKey||event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase()==='o'){
      if(document.getElementById('desktopSetup'))return;
      event.preventDefault();openProjectModal();return;
    }
    if((event.ctrlKey||event.metaKey)&&event.shiftKey&&event.key.toLowerCase()==="p"){
      event.preventDefault();$("studioCommands").click();
    }
  });
  options();
  return {explorer,refresh,beforeNavigate,inspect,transcript,discuss,idleDiscussion,showOutput,commands,
    reset(){
      window.StudioVoice?.end();dock.close();log.length=0;showOutput("");key=null;
      folderState.clear();shownFile="";openPassages=[];tabProject=null;passageTabs.replaceChildren();saved={};current="";arrange();options();shell.classList.remove("studioStack");
      for(const prop of ["--studio-width","--studio-height"])document.body.style.removeProperty(prop);
    },
    project(id){
      key="cowriter_workspace_v2_"+id;
      tabProject=id;openPassages=[];
      try{saved=JSON.parse(workspaceStorage.getItem(key))||{};}catch{saved={};}
      options();
      if(!saved.current || !Array.isArray(presets[saved.current] || saved.custom?.[saved.current])){
        arrange();
        if(desktop.matches)showOutput("Problems");
      }
      else {
        restoring=true;
        try{apply(saved.current);}finally{restoring=false;}
      }
    }};
})();
