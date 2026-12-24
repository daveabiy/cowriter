// SPDX-License-Identifier: AGPL-3.0-or-later
// Private browser history. No manuscript contents, audio, prompts or answers.
window.StudioHistory = (() => {
  const max = 600;
  let key = "", entries = [], last = "", volatile = false, filter = "", generation = 0;
  function read() {
    if (!key || volatile) return entries;
    try {
      const value = JSON.parse(localStorage.getItem(key) || "[]");
      return Array.isArray(value) ? value.filter(e=>e && typeof e.action==="string" && Number.isFinite(e.time)).slice(0,max) : [];
    } catch { volatile=true;return entries; }
  }
  function save() {
    if (!volatile) try {localStorage.setItem(key,JSON.stringify(entries));} catch {volatile=true;}
    document.dispatchEvent(new Event("cowriter-history"));
  }
  function project(id) {
    generation++;
    key=id?"cowriter.work.v1."+id:"";
    entries=[];last="";filter="";volatile=false;
    entries=read();
  }
  function capture(b=getActiveBlock()) {
    const token=generation;
    const origin=b ? {file:b.file,block:b.id,hash:b.content_hash,line:b.start_line,index:b.index} : {};
    return (action,updated)=>{
      if(!key || token!==generation)return;
      entries=read();
      if(updated && updated.file===origin.file && updated.id===origin.block) {
        origin.hash=updated.content_hash;
        origin.line=updated.start_line;
        origin.index=updated.index;
      }
      entries.unshift({...origin,time:Date.now(),action});
      entries.length=Math.min(entries.length,max);
      save();
    };
  }
  function visit(){
    const b=getActiveBlock();
    if(!key || !b || b.file!==currentFile || last===JSON.stringify([b.file,b.id]))return;
    last=JSON.stringify([b.file,b.id]);
    capture(b)("Passage opened");
  }
  async function locate(e) {
    const token=generation, b=getActiveBlock();
    const clean=()=>token===generation && getActiveBlock()===b && activeMode!=="add" && !titleEdit &&
      (!b || draftContent===b.content);
    if(!clean())return showToast("Finish your draft before leaving this passage.");
    if(!chapters.some(c=>c.files.includes(e.file)))return showToast("This file is no longer in the project.");
    try {
      const query=new URLSearchParams({path:e.file,project:key.slice("cowriter.work.v1.".length)});
      const response=await fetch("/api/file?"+query);
      if(!response.ok)throw Error();
      const data=await response.json();
      if(!clean())return;
      const matches=data.blocks.filter(x=>x.content_hash===e.hash);
      const target=matches.find(x=>x.id===e.block) || (matches.length===1 && matches[0]);
      if(!target)return showToast("This passage has changed. Check its line in Backups.");
      setFilter("all",false);
      await jumpToThesisBlock(e.file,target.index,true,data);
    } catch {showToast("Could not locate the saved passage.");}
  }
  function render(out) {
    const element=(parent,tag,value)=>{
      const el=document.createElement(tag);el.textContent=value;parent.append(el);return el;
    };
    out.replaceChildren();
    const tools=element(out,"div","");
    tools.className="historyControls";
    const select=element(tools,"select","");
    select.setAttribute("aria-label","History filter");
    for(const label of ["All activity","Writing and research","Navigation"])select.add(new Option(label,label));
    select.value=filter||"All activity";
    select.onchange=()=>{filter=select.value;render(out);};
    element(tools,"button","Backups and Git").onclick=()=>setInspector("git");
    element(tools,"button","Clear history").onclick=()=>{
      if(!confirm("Clear this project's activity on this browser? Documents and saved answers will be kept."))return;
      generation++;entries=[];last="";save();
    };
    element(tools,"small",volatile?"Memory only · history will be lost on reload":"Local to this browser · latest "+max+" events");
    const items=entries.filter(e=>filter==="Navigation"?e.action==="Passage opened":
      filter==="Writing and research"?e.action!=="Passage opened":true);
    if(!items.length)element(out,"p","No matching work recorded yet.");
    for(const e of items){
      const row=element(out,"div","");
      row.className="historyRow";
      element(row,"time",new Date(e.time).toLocaleString());
      element(row,"strong",e.action);
      if(e.file && e.hash){
        const link=element(row,"button",e.file+(Number.isInteger(e.index)?" · ¶ "+(e.index+1):"")+" · line "+e.line);
        link.onclick=()=>locate(e);
      }
    }
  }
  window.addEventListener("storage",e=>{
    if(key && e.key===key){entries=read();document.dispatchEvent(new Event("cowriter-history"));}
  });
  return {project,visit,capture,render};
})();
