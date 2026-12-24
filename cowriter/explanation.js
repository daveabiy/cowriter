const Explain = (() => {
  'use strict';
  const dialog = document.getElementById('explainReader');
  const element = name => dialog.querySelector('#explain' + name);
  let back, contextChoice, mapVersion = 0, evidenceVersion = 0;
  let project, passage, name, selected, sourceStatus, preview, running, controller, renderer, generation = 0;
  let learningChoice, learningVersion=0;
  const source = () => selected?.source || learningChoice?.block || passage;
  const status = text => { element('Status').textContent = text; };
  const path = () => { const ref = source(); element('Path').textContent = `${ref.file} · lines ${ref.start_line}-${ref.end_line}`; };
  let inDiscussion=false;
  const visible = () => dialog.isConnected && !dialog.hidden && inspectorTab === 'partner' && partnerSubTab === (inDiscussion?'interview':'explain');
  const active = version => version === generation && visible();
  const api = async (action, fields = {}, signal) => {
    const response = await fetch('/api/explain', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({project, action, ...fields}), signal});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Explain is unavailable.');
    return data;
  };
  const settings = () => ({block:source().id, hash:source().content_hash, depth:element('Depth').value,
    output_format:element('Format').value,
    learning_root:selected ? selected.settings.learning_root : learningChoice?.root,
    question_focus:element('QuestionFocus').checked && !!element('Question').value.trim(),
    question:element('Question').value, parent:selected?.status === 'completed' ? selected.id : null,
    questions:selected ? (selected.status === 'completed' ? [] : selected.settings.questions || []) : [...dialog.querySelectorAll('[data-question]:checked')].map(input => input.dataset.question),
    related:selected ? (selected.status === 'completed' ? [] : selected.settings.related || []) : [...dialog.querySelectorAll('[data-related]:checked')].map(input => ({id:input.dataset.related,hash:input.dataset.hash}))});
  function showSymbols(symbols = []) {
    const box=element('Symbols'); box.replaceChildren();
    for (const binding of symbols) {const details=document.createElement('details'), title=document.createElement('summary');
      title.textContent=`${binding.symbol} | ${binding.section}`; details.append(title,document.createTextNode(`${binding.meaning} (${binding.file}:${binding.line})`)); box.append(details);}
  }
  function showEvidence(records) {
    hidePeek();
    ++evidenceVersion;
    const box=element('SourceLinks'); box.replaceChildren();
    element('SourceText').hidden=true; element('SourceText').open=false;
    element('Evidence').querySelector('pre').textContent = records.map(ref => `${ref.alias ? '['+ref.alias+'] ' : ''}${ref.file}:${ref.start_line}-${ref.end_line}\n${ref.excerpt}${ref.truncated ? '\n[excerpt truncated]' : ''}`).join('\n\n');
    for (const [index,ref] of records.entries()) {
      if (!ref.excerpt) continue;
      const alias=ref.alias || `S${index+1}`, button=appendText(box,'button',`[${alias}]`);
      button.type='button'; button.title=`${ref.section || ref.file} · ${ref.file}:${ref.start_line}-${ref.end_line}`;
      button.setAttribute('aria-label',`Open [${alias}] in manuscript: ${button.title}`);
      sourceRefs.set(button,{alias,ref});
      button.onclick=guarded(()=>locate(ref));
    }
  }
  function selectionCount() {
    const count=element('Branches').querySelectorAll('input:checked').length;
    element('SelectionCount').textContent=count?` (${count} selected)`:'';
  }
  document.addEventListener('click',event=>{
    const picker=element('Map');
    if (picker.open && !picker.contains(event.target)) picker.open=false;
  });
  function branch(title, entries, questions=false) {
    const group = document.createElement('details'); group.open = questions;
    const heading = document.createElement('summary'); heading.textContent = `${title} (${entries.length})`; group.append(heading);
    for (const entry of entries) {const label = document.createElement('label'), input = document.createElement('input'); input.type='checkbox';
      if (questions) input.dataset.question = entry.id; else {input.dataset.related = entry.id; input.dataset.hash = entry.content_hash;}
      if (!questions && dialog.querySelector(`[data-related="${CSS.escape(entry.id)}"]`)) continue;
      input.checked = !!entry.checked; if (input.checked) group.open=true;
      input.onchange = ()=>{selectionCount();invalidate();}; label.append(input,document.createTextNode(questions ? entry.question : `${entry.section} · ${entry.file}:${entry.start_line}${entry.score_pct == null ? '' : ` · ${entry.score_pct}% overlap`}`)); group.append(label);
      if (entry.prerequisites?.length) {const refs=document.createElement('small'); refs.textContent='References: '+entry.prerequisites.map(ref => `${ref.label} (${ref.file}:${ref.line})`).join(', '); group.append(refs);}}
    element('Branches').append(group);selectionCount();
  }
  async function topics() {const serial = ++mapVersion; element('Branches').replaceChildren(); element('Context').disabled=element('Outline').disabled=false;
    const ref=source(); element('Map').open=false;selectionCount();
    element('Map').hidden = !!selected || sourceStatus !== 'current';
    if (element('Map').hidden) return;
    if (learningChoice) branch('Learning path section',[{...learningChoice.section,checked:true}]);
    if (contextChoice) {branch('Selected from Context',[{...contextChoice,checked:true}]); contextChoice=null;}
    const data = await api('topics',{block:ref.id,hash:ref.content_hash}); if (serial !== mapVersion || !visible()) return;
    if (data.subsections.length) branch('Contains subsections',data.subsections);
    branch('Asked about this passage',data.questions,true); branch('Other sections in this file',data.topics);
  }
  let libraryItems=[];
  function recentAnswers(busy) {
    const box=element('Recent'), list=box.querySelector('ul'), ref=source();
    const entries=ref && !selected ? libraryItems.filter(item=>item.block===ref.id && item.hash===ref.content_hash && item.status==='completed').slice(0,3) : [];
    box.hidden=!entries.length;
    const ids=entries.map(item=>item.id).join(',');
    if (box.dataset.ids!==ids) {
      box.dataset.ids=ids;list.replaceChildren();
      for (const item of entries) {
        const row=appendText(list,'li',''), button=appendText(row,'button',item.asked);
        button.type='button';button.onclick=guarded(()=>read(item.id));appendText(row,'small',item.depth);
      }
    }
    for (const button of list.querySelectorAll('button')) button.disabled=busy;
  }
  function controls(busy = false) {
    recentAnswers(busy);element('Diagnostics').hidden=!preview;
    element('Steps').disabled=busy;
    for (const id of ['Depth','Format','Library','Question']) element(id).disabled = busy;
    element('QuestionFocus').disabled=busy || selected?.status==='completed';
    element('Cancel').hidden = !running;
    for (const input of dialog.querySelectorAll('[data-question],[data-related]')) input.disabled=busy;
    element('Existing').hidden = busy || !preview?.existing;
    const followup=selected?.status==='completed';
    element('QuestionLabel').textContent=followup?'Follow-up question':'Question or emphasis (optional)';
    element('Generate').hidden=!!preview?.existing;
    element('Generate').disabled = busy || sourceStatus !== 'current' || preview?.supported === false || (followup && !element('Question').value.trim());
    element('Generate').textContent = preview ? (selected?.status === 'completed' ? 'Generate follow-up' : 'Generate') :
      selected?.status === 'error' || selected?.status === 'partial' ? 'Preview retry' : 'Preview request';
    element('Share').disabled = element('Export').disabled = element('Copy').disabled = !selected?.content;
    const formatName=selected?.settings.output_format==='tex'?'LaTeX':'Markdown';
    element('Copy').textContent=`Copy ${formatName}`;element('Export').textContent=`Export ${formatName}`;
  }
  function invalidate() {preview = null; generation++; controls(); element('Model').textContent = '';}
  function loadScript(file) {
    return new Promise((resolve,reject) => {const script = document.createElement('script');
      script.src = '/vendor/explain/' + file; script.onload = resolve; script.onerror = reject; document.head.append(script);});
  }
  async function buildRenderer() {
    if (!window.markdownit) await loadScript('markdown-it.min.js');
    if (!window.katex) await loadScript('katex.min.js');
    const md = window.markdownit({html:false,linkify:false,typographer:false}).disable(['link','image','autolink']);
    const math = (tex, display) => {
      try {return window.katex.renderToString(cleanMathForKatex(tex).text,{displayMode:display,output:'mathml',trust:false,macros:{...KATEX_MACROS},
        throwOnError:true,maxExpand:200,maxSize:20,strict:'error'});}
      catch {return '<code>' + md.utils.escapeHtml(tex) + '</code>';}
    };
    md.inline.ruler.before('escape','explain_math',(state,silent) => {
      const start = state.pos;
      const delimiters = [['$$','$$'],['\\[','\\]'],['\\(','\\)'],['$','$']];
      const pair = delimiters.find(([open]) => state.src.startsWith(open,start));
      if (!pair) return false;
      const [open,close] = pair;
      let end = state.src.indexOf(close,start + open.length);
      while (end >= 0 && state.src[end-1] === '\\' && close === '$') end = state.src.indexOf(close,end+1);
      if (end <= start + open.length || end + close.length > state.posMax) return false;
      if (!silent) {const token = state.push('explain_math','',0); token.content = state.src.slice(start+open.length,end); token.markup = open;}
      state.pos = end + close.length; return true;
    });
    md.renderer.rules.explain_math = (tokens,index) => {
      const token = tokens[index], display = token.markup === '$$' || token.markup === '\\[';
      return `<span class="${display ? 'display-math' : 'inline-math'}">${math(token.content,display)}</span>`;
    };
    md.renderer.rules.text = (tokens,index,options,env) => {
      const text=md.utils.escapeHtml(tokens[index].content);
      if (!env.aliases) return text;
      return text.replace(/\[(S\d+)\]/g,(raw,alias) => env.aliases.has(alias) ? `<button type="button" data-cite="${alias}">${raw}</button>` : `${raw} (unresolved source reference)`);
    };
    return md;
  }
  function appendText(parent, tag, value) {
    const child=document.createElement(tag); child.textContent=value; parent.append(child); return child;
  }
  function pythonTools(pre,code,index,id) {
    const toolbar=document.createElement('div');toolbar.className='explain-actions';
    appendText(toolbar,'strong',`Python ${index}`);
    const copy=appendText(toolbar,'button','Copy Python');copy.type='button';
    copy.onclick=guarded(async()=>{await navigator.clipboard.writeText(code);status(`Python ${index} copied.`);});
    const download=appendText(toolbar,'button','Export .py');download.type='button';
    download.onclick=()=>downloadText(code,'text/plain;charset=utf-8',`explanation-${id}-${index}.py`);
    pre.after(toolbar);
  }
  function downloadText(content,type,name) {
    const url=URL.createObjectURL(new Blob([content],{type}));
    const link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function grid(parent, headers, rows) {
    const table=document.createElement('table'); parent.append(table);
    const heading=table.createTHead().insertRow(); headers.forEach(value=>appendText(heading,'th',value));
    const body=table.createTBody();
    for (const values of rows) {const row=body.insertRow(); values.forEach(value=>{row.insertCell().textContent=value;});}
  }
  function plot(parent, item) {
    const axisX=`${item.x_label} (${item.x_unit})`, axisY=`${item.y_label} (${item.y_unit})`;
    const [left,right]=item.domain, values=item.points.map(point=>point[1]);
    const low=Math.min(...values), high=Math.max(...values);
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 360 160'); svg.setAttribute('role','img');
    svg.setAttribute('aria-label',`${item.title}: ${axisY} versus ${axisX}`);
    const line=points=>{const shape=document.createElementNS(svg.namespaceURI,'polyline');
      shape.setAttribute('points',points); shape.setAttribute('fill','none'); shape.setAttribute('stroke','currentColor'); svg.append(shape);};
    line('12,6 12,148 350,148');
    line(item.points.map(([argument,result])=>`${12+338*((argument-left)/(right-left))},${148-140*((result-low)/(high-low))}`).join(' '));
    appendText(parent,'p',`Analytic: ${item.function} · Vertical: ${axisY}, sampled range ${low} to ${high}`);
    parent.append(svg); appendText(parent,'p',`Horizontal: ${axisX}, ${left} to ${right}. Line joins 65 samples; variation between them is not resolved.`);
    const details=document.createElement('details'); parent.append(details); appendText(details,'summary','Sampled values (65)');
    grid(details,[axisX,axisY],item.points);
  }
  function renderDocument(article, doc, md, env) {
    if (doc.schema_version!==1 || !Array.isArray(doc.components)) return;
    const fragment=document.createDocumentFragment();
    for (const item of doc.components) {
      const section=document.createElement('section'); fragment.append(section);
      appendText(section,'h3',item.title);
      if (item.type==='unavailable') continue;
      section.dataset.component=item.id;
      const attribution=appendText(section,'small',item.source_ids.length?'Cited excerpts: ':'Illustrative');
      for (const alias of item.source_ids) if (env.aliases.has(alias)) {
        const button=appendText(attribution,'button',`[${alias}]`);button.type='button';button.dataset.cite=alias;
      }
      if (item.type==='markdown' || item.type==='limitation') {
        const prose=document.createElement('div');prose.innerHTML=md.render(item.content,env);section.append(prose);
      } else if (item.type==='equation') {
        const formula=appendText(section,'div',item.latex);
        try {window.katex.render(cleanMathForKatex(item.latex).text,formula,{displayMode:true,output:'mathml',macros:{...KATEX_MACROS},trust:false,maxExpand:200,maxSize:20,strict:'error'});} catch {formula.textContent=item.latex;}
      } else if (item.type==='table') grid(section,item.headers,item.rows);
      else if (item.type==='matrix') grid(section,item.values[0].map((_,index)=>`Column ${index+1}`),item.values);
      else if (item.type==='function_plot') plot(section,item);
      else if (item.type==='interactive_plot') ExplainExperiments.mount(section,item,JSON.stringify(['explain-experiment',project,selected.id,item.id]));
      else if (item.type==='diagram') {
        appendText(section,'p',item.nodes.join(' · '));
        const list=document.createElement('ul');section.append(list);
        list.className='explain-diagram';
        for (const [from,to] of item.edges) {
          const edge=document.createElement('li');list.append(edge);
          appendText(edge,'span',from);edge.append(' → ');appendText(edge,'span',to);
        }
      }
    }
    article.replaceChildren(fragment);
  }
  function projectTex(article,text,file) {
        const template=document.createElement('template');
        const safeTags=new Set('DIV SPAN P BR H1 H2 H3 H4 H5 H6 STRONG EM CODE PRE UL OL LI TABLE THEAD TBODY TR TD TH CAPTION'.split(' '));
        function projectNode(parent,node) {
          if (node.nodeType===Node.TEXT_NODE) {
            let end=0;const text=node.textContent;
            for (const match of text.matchAll(new RegExp(MATH_RE.source,'g'))) {
              parent.append(text.slice(end,match.index));const raw=match[0], cleaned=cleanMathForKatex(raw);
              const inner=cleaned.text.replace(/^\$\$([\s\S]*)\$\$$|^\$([\s\S]*)\$$|^\\\[([\s\S]*)\\\]$|^\\\(([\s\S]*)\\\)$/,(whole,...parts)=>parts.slice(0,4).find(value=>value!==undefined));
              const math=appendText(parent,'span',raw);
              try {window.katex.render(inner,math,{displayMode:cleaned.display,output:'mathml',macros:{...KATEX_MACROS},trust:false,throwOnError:true,maxExpand:200,maxSize:20});} catch {math.textContent=raw;}
              end=match.index+raw.length;
            }
            parent.append(text.slice(end));return;
          }
          if (!safeTags.has(node.nodeName)) return;
          const target=appendText(parent,node.nodeName.toLowerCase(),'');
          for (const child of node.childNodes) projectNode(target,child);
        }
    template.innerHTML=latexToReadableHtml(text.replace(/^\s*%.*$/gm,''),false,file,true);
    for (const child of template.content.childNodes) projectNode(article,child);
  }
  const sourceRefs=new WeakMap(), peek=element('Peek');
  let peekAnchor=null, placePeek=null, hideTimer, touchPreview=false;
  function hidePeek() {
    clearTimeout(hideTimer);peekAnchor?.removeAttribute('aria-describedby');peekAnchor=null;placePeek=null;peek.hidden=true;peek.replaceChildren();
  }
  function sourceButton(target) {return target.closest?.('#explainSourceLinks button,[data-cite]');}
  async function showPeek(button) {
    if (!button) return;
    clearTimeout(hideTimer);
    if (peekAnchor===button) return;
    const alias=button.dataset.cite || sourceRefs.get(button)?.alias;
    const ref=sourceRefs.get(button)?.ref || selected?.evidence.find(entry=>entry.alias===alias);
    if (!ref?.excerpt) return;
    hidePeek();peekAnchor=button;button.setAttribute('aria-describedby',peek.id);
    appendText(peek,'strong',`[${alias}] ${ref.section || 'Manuscript passage'}`);
    appendText(peek,'small',`${ref.file} · lines ${ref.start_line}-${ref.end_line}${ref.truncated?' · excerpt':''}`);
    const body=appendText(peek,'div',ref.excerpt);
    function place() {
      const rect=button.getBoundingClientRect(), above=rect.top, below=innerHeight-rect.bottom;
      peek.style.maxHeight=`${Math.max(48,Math.min(innerHeight*.44,Math.max(above,below)-12))}px`;
      peek.style.left=`${Math.max(8,Math.min(rect.left,innerWidth-peek.offsetWidth-8))}px`;
      peek.style.top=`${below>=peek.offsetHeight+6 || below>=above?rect.bottom+4:rect.top-peek.offsetHeight-4}px`;
    }
    placePeek=place;peek.hidden=false;place();
    try {await (renderer ||= buildRenderer());if (peekAnchor!==button || !body.isConnected) return;
      body.replaceChildren();projectTex(body,ref.excerpt,ref.file);place();
    } catch {body.textContent=ref.excerpt;}
  }
  dialog.addEventListener('pointerover',event=>{if (event.pointerType!=='touch') {if (peek.contains(event.target)) clearTimeout(hideTimer);else void showPeek(sourceButton(event.target));}});
  dialog.addEventListener('pointerout',event=>{if (peekAnchor && (peek.contains(event.target) || sourceButton(event.target)) && !peek.contains(event.relatedTarget) && event.relatedTarget!==peekAnchor) hideTimer=setTimeout(hidePeek,250);});
  dialog.addEventListener('focusin',event=>{const button=sourceButton(event.target);if (button) void showPeek(button);else hidePeek();});
  dialog.addEventListener('focusout',event=>{if (event.target===peekAnchor) hidePeek();});
  dialog.addEventListener('pointerdown',event=>{const button=sourceButton(event.target);touchPreview=event.pointerType==='touch' && button && button!==peekAnchor;if (!button && !peek.contains(event.target)) hidePeek();});
  dialog.addEventListener('click',event=>{const button=sourceButton(event.target);if (!button) return;if (touchPreview) {touchPreview=false;event.stopPropagation();event.preventDefault();void showPeek(button);} else hidePeek();},true);
  dialog.addEventListener('keydown',event=>{if (event.key==='Escape' && peekAnchor) {hidePeek();event.stopPropagation();}});
  window.addEventListener('resize',hidePeek);
  document.addEventListener('scroll',event=>{
    if (!peekAnchor || peek.contains(event.target)) return;
    const rect=peekAnchor.getBoundingClientRect();
    if (rect.bottom<=0 || rect.top>=innerHeight || !peekAnchor.matches(':hover,:focus')) hidePeek();else placePeek();
  },true);
  async function render(content,version) {
    element('Article').textContent = content;
    if (!content) return;
    try {const md = await (renderer ||= buildRenderer()); if (!active(version)) return;
      const env={aliases:new Set(selected.evidence.filter(ref => ref.excerpt && ref.alias).map(ref => ref.alias))};
      if (selected.settings.output_format==='tex') {
        const article=element('Article');article.replaceChildren();
        function project(text) {
          let start=0;
          for (const note of text.matchAll(/^[ \t]*%[^\r\n]*\[S\d+\][^\r\n]*/gm)) {
            projectTex(article,text.slice(start,note.index),selected.source.file);
            for (const [,alias] of note[0].matchAll(/\[(S\d+)\]/g)) {
              if (!env.aliases.has(alias)) {article.append(`[${alias}] (unresolved source reference) `);continue;}
              const button=appendText(article,'button',`[${alias}]`);button.type='button';button.dataset.cite=alias;
            }
            start=note.index+note[0].length;
          }
          projectTex(article,text.slice(start),selected.source.file);
        }
        let offset=0,index=0;
        for (const command of latexCommands(content)) {
          if (command.name!=='verbatim') continue;
          const listing=/^\\begin\{(verbatim|lstlisting|minted)\}([^\r\n]*)\r?\n([\s\S]*)\\end\{\1\}$/.exec(command.value);
          project(content.slice(offset,command.start));offset=command.end;
          if (!listing) {projectTex(article,command.value,selected.source.file);continue;}
          const [,kind,options,code]=listing;
          const python=kind==='verbatim'?/(?:^|\n)%\s*Python\s*\r?\n[ \t]*$/i.test(content.slice(0,command.start)):
            kind==='lstlisting'?/\blanguage\s*=\s*\{?python\b/i.test(options):/\{python\}\s*$/i.test(options);
          const pre=appendText(article,'pre','');appendText(pre,'code',code);
          if (python) pythonTools(pre,code,++index,selected.id);
        }
        project(content.slice(offset));
        const exact=appendText(article,'details','');appendText(exact,'summary','LaTeX source');appendText(exact,'pre',content);
      } else if (selected.document) renderDocument(element('Article'),selected.document,md,env);
      else element('Article').innerHTML = md.render(content,env);
      if (selected.settings.output_format!=='tex') {
        let index=0;
        for (const code of element('Article').querySelectorAll('pre > code')) {
          if ([...code.classList].some(name=>/^language-(python|py|python3)$/i.test(name))) pythonTools(code.parentNode,code.textContent,++index,selected.id);
        }
      }}
    catch {renderer = null; if (active(version)) status('Renderer unavailable. Showing original Markdown and TeX.');}
  }
  function reset(choice=null) {
    element('QuestionFocus').checked=!choice;
    selected = null; learningChoice=choice; sourceStatus = 'current'; invalidate(); path(); showSymbols();
    element('Heading').textContent = 'Explain'; element('Article').replaceChildren(); element('Question').value = '';
    showEvidence(choice?[]:[{...passage,excerpt:passage.content}]); status(choice?'Preparing the selected section.':'Choose a depth and preview the saved passage. Unsaved edits are not sent.');
  }
  async function list(version) {
    const data = await api('list'); if (!active(version)) return;
    libraryItems=data.items;recentAnswers(!!running);
    const select = element('Library'); select.replaceChildren(new Option('Current passage',''));
    for (const item of data.items) select.add(new Option(`${item.title} | ${item.depth} | ${item.status}`,item.id));
    select.value = selected?.id || '';
  }
  async function read(id) {
    const version = ++generation; preview = null; controls(true);
    const {item,source_status} = await api('get',{id}); if (!active(version)) return;
    selected = item; sourceStatus = source_status; path(); showEvidence(item.evidence); showSymbols(item.symbols);
    element('Library').value = item.id;
    element('Heading').textContent = item.title; element('Depth').value = item.depth; element('Question').value = item.status === 'completed' ? '' : item.settings.question;
    element('QuestionFocus').checked=!!item.settings.question_focus;
    element('Format').value=item.settings.output_format || 'md';
    element('Model').textContent = `${item.provider} / ${item.model} | ${item.prompt_version}`;
    status(`${item.status === 'error' ? 'Provider failed or timed out. Check Log & Model, then retry.' : item.status === 'partial' ? 'Incomplete request. No complete answer received.' : 'Completed. Model-generated, not independently verified.'} Source: ${source_status}.`);
    if (item.placement) element('Status').append(` Suggested insertion after ${item.placement.file}:${item.placement.end_line} (${item.placement.section}, saved revision). Review the answer before adding it to your manuscript.`);
    controls(); await Promise.all([render(item.content,version),topics()]);
  }
  element('Argument').onclick = () => CowriterKnowledge.explain(source(),element('Question').value);
  async function generate() {
    if (preview?.existing) return read(preview.existing);
    if (selected?.status==='completed' && !element('Question').value.trim()) return;
    const version = ++generation, fields = settings(); controls(true);
    if (!preview) {
      status('Preparing evidence...'); const result = await api('preview',fields); if (!active(version)) return;
      preview = result; showEvidence(result.packet.evidence);
      const packet=result.packet, coverage=packet.coverage;
      element('Model').textContent = `${result.provider} / ${result.model || 'no model'} · ${result.host} · ${packet.evidence.filter(ref=>ref.excerpt).length} excerpts · ${result.estimated_input} estimated input tokens · ${result.reserved_output} ${result.provider === 'chatgpt' ? 'reserved (not enforced)' : 'output limit'}${coverage.partial?' · Partial coverage':''}`;
      const diagnostics=element('Diagnostics');diagnostics.open=false;diagnostics.querySelector('p').textContent=`Input is a conservative byte estimate, not billed usage. Context limit: ${result.context_limit}. ${packet.scope} ${coverage.root}: ${coverage.indexed_files} indexed files; ${packet.omitted} omitted. ${packet.unresolved.join('; ')}`;
      if (packet.placement) element('Model').append(` · LaTeX for insertion after ${packet.placement.file}:${packet.placement.end_line} (${packet.placement.section})`);
      showSymbols(packet.symbols);
      if (packet.review_questions.length) element('Evidence').querySelector('pre').textContent += '\n\nReview questions:\n'+packet.review_questions.map(entry => entry.question).join('\n');
      if (result.packet.previous_answer_excerpt) element('Evidence').querySelector('pre').textContent += '\n\nPrevious answer excerpt:\n'+result.packet.previous_answer_excerpt;
      element('SourceText').hidden = false; status(result.existing?'This request already has a saved answer. Opening it uses no model request.':result.reason || (result.provider === 'chatgpt' ? 'Generate uses your ChatGPT plan for the displayed evidence. This connection has no enforced output-token cap.' : 'Generate sends the displayed evidence and your question to this model.')); controls(); if (result.existing) element('Existing').focus(); return;
    }
    const recorded = window.StudioHistory?.capture(source());
    status('Starting request...'); const {id} = await api('start',{...fields,token:preview.token,expected_provider:preview.provider,expected_model:preview.model,allow_chatgpt:preview.provider === 'chatgpt'});
    if (!active(version)) {await api('cancel',{id}); return;}
    const abort = new AbortController(); running = id; controller = abort; preview = null; controls(true);
    status('Waiting for the model. Cancelling may not stop provider usage.');
    try {await api('run',{id},abort.signal);} finally {if (active(version)) {running = null; controller = null; controls();}}
    if (active(version)) {await list(version); if (active(version)) {element('Library').value = id; await read(id); if (selected?.id===id && selected.status==='completed') recorded?.('Explanation generated');}}
  }
  function cancel() {
    if (!running) return Promise.resolve();
    const id = running; generation++; running = null; controller?.abort(); controller = null; controls(true);
    return api('cancel',{id});
  }
  function guarded(action) {return async () => {try {await action();} catch (error) {
    if (visible() && error.name !== 'AbortError') {preview = null; controls(); status(error.message || 'Explain request failed.');}
  }};}
  function markdown() {
    const item = selected;
    if (item.settings.output_format==='tex') {
      const target=item.placement || item.source;
      const comment=text=>String(text).replace(/[\r\n]/g,' ');
      return `% Cowriter Explain: ${item.status}, model-generated; source ${sourceStatus}.\n% Suggested insertion after ${comment(target.file)}:${target.end_line} (${comment(target.section)}; saved revision).\n${item.content}\n`;
    }
    return `# ${item.title}\n\n${item.content}\n\n---\n${item.provider} / ${item.model}; ${item.depth}; ${item.prompt_version}; ${item.created}\n${item.scope}\nGeneration: ${item.status}. Source: ${sourceStatus}. Model-generated.\n` +
      item.evidence.map(ref => `- ${ref.alias ? '['+ref.alias+'] ' : ''}${ref.file}:${ref.start_line}-${ref.end_line} (${ref.id}; SHA-256 ${ref.sha256})`).join('\n');
  }
  element('Article').onclick = event => {const button=event.target.closest('[data-cite]'); if (!button || !selected) return;
    const ref=selected.evidence.find(entry => entry.alias===button.dataset.cite && entry.excerpt); if (!ref) return;
    guarded(()=>locate(ref))();
  };
  async function locate(ref) {
    const version=generation, revision=evidenceVersion, item=selected, current=getActiveBlock();
    element('SourceText').hidden=false;
    const dirty = () => !current || draftContent !== current.content || activeMode === 'add' || getEffectiveCurrentTex(current) !== current.content;
    if (dirty()) {status('Unsaved draft: the saved excerpt is available here. Save before switching passages.'); return;}
    const target=item?.evidence.includes(ref)?await api('locate',{id:item.id,alias:ref.alias}):null;
    if (!active(version) || revision!==evidenceVersion) return;
    const response=await fetch('/api/file?'+new URLSearchParams({path:ref.file,project}));
    if (!response.ok) throw new Error('The current passage is unavailable.');
    const data=await response.json(), matches=target?[data.blocks?.[target.index]]:(data.blocks || []).filter(block=>block.start_line<=ref.start_line && block.end_line>=ref.end_line && block.content.includes(ref.excerpt));
    if (!active(version) || revision!==evidenceVersion) return;
    const block=matches.length===1 && matches[0];
    if (!block || (target && (block.id!==target.id || block.content_hash!==target.content_hash))) throw new Error('Source changed or could not be located. See Exact source text.');
    if (getActiveBlock()!==current || dirty()) {status('Manuscript navigation paused: the active draft changed.'); return;}
    RefinerUX.captureInputs(); setFilter('all',false); await jumpToThesisBlock(ref.file,block.index,true,data);
  }
  element('Existing').onclick = guarded(() => read(preview.existing));
  async function learningPage(offset=0) {
    const serial=++learningVersion, origin=passage, version=generation;
    const fields={block:origin.id,hash:origin.content_hash};
    const data=await api('learning_path',{...fields,offset});
    if (serial!==learningVersion || !active(version) || passage!==origin) return;
    const box=element('StepList'), root=data.coverage.root;
    const progressKey=JSON.stringify(['explain-learning',project,root]);
    let last='';try {last=localStorage.getItem(progressKey);} catch {}
    box.replaceChildren();appendText(box,'p',`${root} · ${data.total} sections · ${data.coverage.indexed_files} indexed files${data.coverage.partial?' · Partial outline':''}${data.coverage.missing_includes?` · ${data.coverage.missing_includes} unresolved includes`:''}`);
    let group, file;
    const action=(parent,text,fn)=>{const button=appendText(parent,'button',text);button.type='button';button.onclick=guarded(fn);return button;};
    for (const step of data.steps) {
      if (step.file!==file) {file=step.file;appendText(box,'strong',file);group=document.createElement('ol');group.start=offset+data.steps.indexOf(step)+1;box.append(group);}
      const row=document.createElement('li');group.append(row);
      const button=action(row,step.section,async()=>{
        const request=++learningVersion, before=generation;
        const entry=await api('learning_step',{...fields,step:step.id,root});
        if (request!==learningVersion || !active(before) || passage!==origin) return;
        try {localStorage.setItem(progressKey,step.id);} catch {}
        for (const other of box.querySelectorAll('[aria-current]')) other.removeAttribute('aria-current');button.setAttribute('aria-current','step');
        if (entry.saved.length) {await read(entry.saved[0]);return;}
        reset({...entry,root});contextChoice=null;controls(true);element('Library').value='';
        element('Question').value=`Teach this section: ${entry.section.section}. Explain its reasoning, assumptions and limits from the supplied evidence.`;
        const current=generation;await topics();if (active(current)) await generate();
      });
      button.title=`${step.file}:${step.start_line}`;if (step.id===last) button.setAttribute('aria-current','step');
      if (step.cues.length) appendText(row,'small',` · ${step.cues.join(', ')}`);
    }
    if (offset>0) action(box,'Previous sections',()=>learningPage(Math.max(0,offset-32)));
    if (offset+data.steps.length<data.total) action(box,'Next sections',()=>learningPage(offset+32));
  }
  element('Learning').ontoggle=guarded(()=>{if (element('Learning').open && visible()) return learningPage();});
  element('Outline').onclick = guarded(async () => {const serial=mapVersion, ref=source(); element('Outline').disabled=true;
    const data=await api('outline',{block:ref.id,hash:ref.content_hash}); if (serial===mapVersion && visible()) branch(`Chapter sections${data.omitted ? `; ${data.omitted} omitted` : ''}`,data.sections);});
  element('Generate').onclick = guarded(generate);
  element('Close').onclick = () => {void cancel().catch(() => {}); generation++; if (back) {partnerSubTab=back.sub;setInspector(back.tab);} else closeInspector();};
  element('Context').onclick = guarded(async () => {const serial = mapVersion, ref = source(); element('Context').disabled=true;
    const data = await api('context',{block:ref.id,hash:ref.content_hash}); if (serial === mapVersion && visible()) branch('Context matches · similarity, not support',data.topics);});
  element('Cancel').onclick = guarded(async () => {const id = running; await cancel(); const version = generation;
    if (active(version)) {await list(version); if (active(version)) {element('Library').value = id; await read(id);}}});
  element('Format').onchange = element('QuestionFocus').onchange = element('Depth').onchange = element('Question').oninput = invalidate;
  element('Library').onchange = guarded(() => {if (element('Library').value) return read(element('Library').value); reset(); return topics();});
  element('Copy').onclick = guarded(async () => {await navigator.clipboard.writeText(markdown()); status('Answer copied.');});
  element('Export').onclick = () => {const tex=selected.settings.output_format==='tex';downloadText(markdown(),tex?'application/x-tex;charset=utf-8':'text/markdown;charset=utf-8',`explanation-${selected.id}.${tex?'tex':'md'}`);};
  element('Share').onclick = guarded(async () => {
    if (typeof navigator.share==='function') await navigator.share({text:selected.content});
    else {await navigator.clipboard.writeText(selected.content);status('Answer copied for sharing. No public link was created.');}
  });
  return {setProject(value) {if (project !== value) {void cancel().catch(() => {}); project = value; passage=null; contextChoice=null; generation++; mapVersion++;}},
    open(block,match) {if (!project || !block) return; if (!inDiscussion && visible()) {element('Close').click();return;} contextChoice=match?.id && match.content_hash ? match : null; back=document.getElementById('inspectorPane').classList.contains('collapsed') ? null : {tab:inspectorTab,sub:partnerSubTab}; openPartnerTool('explain');},
    async mount(pane,block,projectName,discussion=false) {
      if (inDiscussion===discussion && passage?.id===block.id && passage?.content_hash===block.content_hash && (discussion || pane.contains(dialog))) {
        if (!pane.contains(dialog)) pane.replaceChildren(dialog);
        return;
      }
      if (discussion || inDiscussion) element('Format').value=discussion?'tex':'md';
      inDiscussion=discussion;element('Close').hidden=discussion;
      void cancel().catch(() => {}); learningVersion++;element('Learning').open=false;element('StepList').replaceChildren();pane.replaceChildren(dialog); dialog.hidden=false; passage=block; name=projectName || 'Manuscript';
      libraryItems=[];element('Library').replaceChildren(new Option('Current passage','')); reset();
      await guarded(() => Promise.all([list(generation),topics()]))();}};
})();