window.CowriterKnowledge = (() => {
  const get = name => document.getElementById('kg' + name);
  const dialog = document.getElementById('knowledge');
  const pane = document.getElementById('inspectorPane');
  const expand = get('Expand');
  expand.append(CowriterPlot.createElement(CowriterPlot.Maximize));
  expand.onclick = () => {
    const full = dialog.classList.toggle('kgFull');
    expand.setAttribute('aria-pressed',full);
    expand.title = full ? 'Dock right' : 'Full width';
    expand.setAttribute('aria-label',expand.title);
  };
  function fitPane() {
    const width = pane.getBoundingClientRect().width;
    dialog.style.setProperty('--pane-width',width ? `${width}px` : '55vw');
  }
  const paneObserver = new ResizeObserver(fitPane);
  dialog.addEventListener('close',() => paneObserver.disconnect());
  function showWindow() {
    fitPane(); paneObserver.observe(pane); dialog.showModal();
  }
  const peek = document.createElement('aside');
  peek.id = 'kgPeek'; peek.hidden = true; peek.setAttribute('role','tooltip');
  dialog.append(peek);
  let peekAnchor, dismissTimer;
  function hidePeek() {
    clearTimeout(dismissTimer);
    peekAnchor?.removeAttribute('aria-describedby');
    peekAnchor = null; peek.hidden = true; peek.replaceChildren();
  }
  function dismissSoon() { clearTimeout(dismissTimer); dismissTimer = setTimeout(hidePeek,220); }
  peek.onpointerenter = () => clearTimeout(dismissTimer);
  peek.onpointerleave = dismissSoon;
  window.addEventListener('resize',hidePeek);
  dialog.addEventListener('scroll',event => { if (!peek.contains(event.target)) hidePeek(); },true);
  dialog.addEventListener('close',hidePeek);
  dialog.addEventListener('keydown',event => {
    if (event.key === 'Escape' && peekAnchor) { event.preventDefault(); hidePeek(); }
  });
  function compactLabel(node) {
    const label = node.text.match(/\\label\s*\{([^{}\s]+)\}/)?.[1];
    const variable = node.text.match(/(?:\$|\\\()([^$\n]{1,24}?)(?:\$|\\\))\s+(?:denotes|means|represents|is defined as|is redefined as|be\b)/i)?.[1];
    const title = label || variable || (node.section !== 'Root' && node.section) || node.kind;
    return `${title.length > 30 ? title.slice(0,29) + '…' : title} · L${node.line}`;
  }
  function renderedPassage(node) {
    const body = make('div','');
    body.className = 'kgRendered';
    try {
      body.innerHTML = latexToReadableHtml(node.text,node.kind === 'figure',node.file,true);
      body.querySelectorAll('.source-disclosure').forEach(disclosure => disclosure.remove());
      for (const ref of body.querySelectorAll('.ref-chip')) {
        const key = ref.textContent;
        if (key.startsWith('#')) { ref.remove(); continue; }
        ref.title = key;
        if (key.startsWith('ref:')) ref.textContent = key.slice(4).replace(/^(eq|tab|fig|sec):/i,'').replace(/[-_]+/g,' ');
      }
      typesetMath(body,{...KATEX_MACROS,...index.macros});
      if (!body.textContent.trim() && !body.querySelector('img,table,math')) body.textContent = 'Preview unavailable. See exact source.';
    } catch { body.textContent = 'Preview unavailable. See exact source.'; }
    return body;
  }
  function bibliographyEntry(entry) {
    const row = make('div','');
    if (entry.title) row.append(renderedPassage({text:entry.title,file:entry.file}));
    const byline = [entry.author,entry.venue,entry.year].filter(Boolean).join(' · ');
    if (byline) row.append(make('small',byline));
    const raw = document.createElement('details'); raw.className = 'kgExact';
    raw.append(make('summary',`BibTeX · ${entry.file}:${entry.line}`),make('pre',entry.text));
    row.append(raw); return row;
  }
  function attachPeek(control,node) {
    function showPeek() {
      hidePeek(); peekAnchor = control;
      control.setAttribute('aria-describedby',peek.id);
      peek.append(make('strong',node.label || compactLabel(node)),make('small',node.line ? `${node.file}:${node.line}–${node.end_line}` : node.description));
      if (node.text) {
        const raw = document.createElement('details');
        raw.append(make('summary','Exact source'),make('pre',node.text));
        peek.append(renderedPassage(node),raw);
      } else if (node.entries?.length) {
        for (const entry of node.entries) peek.append(bibliographyEntry(entry));
      } else peek.append(make('div',node.file || node.status));
      const rect = control.getBoundingClientRect(), below = innerHeight - rect.bottom;
      peek.style.maxHeight = `${Math.min(innerHeight * .44,Math.max(rect.top,below)-12)}px`;
      peek.hidden = false; peek.scrollTop = 0;
      if (rect.left >= peek.offsetWidth + 16) {
        peek.style.left = `${rect.left-peek.offsetWidth-5}px`;
        peek.style.top = `${Math.max(8,Math.min(rect.top-30,innerHeight-peek.offsetHeight-8))}px`;
        return;
      }
      peek.style.left = `${Math.max(8,Math.min(rect.left,innerWidth-peek.offsetWidth-8))}px`;
      peek.style.top = `${below >= peek.offsetHeight+6 ? rect.bottom+4 : rect.top-peek.offsetHeight-4}px`;
    }
    control.onpointerenter = event => { if (event.pointerType !== 'touch') showPeek(); };
    control.onpointerleave = dismissSoon;
    control.onfocus = showPeek;
    control.onblur = hidePeek;
    control.addEventListener('click',hidePeek);
  }
  const root = get('Root'), map = get('Map'), detail = get('Detail'), search = get('Search'), chapterNav = get('Chapters');
  map.addEventListener('wheel',hidePeek,{passive:true});
  map.addEventListener('pointermove',event => { if (event.buttons) hidePeek(); });
  let project, index, job, timer, pendingMode, selected, lastButton, graphObserver;
  let pendingExplanation, argumentSource, interpretation;
  const comparison = get('Comparison'), question = get('Question');
  let generation = 0, sequence = 0, view = 'Overview', stale = false;
  const status = message => { get('Status').textContent = message; };
  const running = () => ['running','cancelling'].includes(job?.state);
  function dirty() {
    const block = getActiveBlock();
    return activeMode === 'add' || (block && (draftContent !== block.content || getEffectiveCurrentTex(block) !== block.content));
  }
  function guarded(action) {
    return async () => {
      try { await action(); }
      catch (error) { if (error.name !== 'AbortError') status(error.message); }
    };
  }
  function make(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }
  function button(label, action) {
    const control = make('button',label);
    control.onclick = guarded(action);
    return control;
  }
  async function request(operation, data) {
    const version = generation, scope = {project,root:root.value};
    const response = await fetch('/api/knowledge/' + operation + (data ? '' : '?' + new URLSearchParams(scope)),
      data ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({...scope,...data})} : {cache:'no-store'});
    const result = await response.json();
    if (!dialog.open || version !== generation) throw new DOMException('Closed','AbortError');
    if (!response.ok || result.error) throw new Error(result.error || 'Graph unavailable.');
    return result;
  }
  function reset() {
    hidePeek();
    pendingExplanation = null;
    question.value = '';
    clearComparison();
    generation++; sequence++; clearTimeout(timer);
    graphObserver?.disconnect();
    index = job = selected = lastButton = null;
    stale = false; search.value = '';
    get('Coverage').replaceChildren(); map.replaceChildren(); detail.replaceChildren(); chapterNav.replaceChildren();
    get('Return').hidden = get('Draft').hidden = true;
    controls(); status('');
  }
  function controls() {
    get('Build').textContent = index ? 'Refresh' : 'Build knowledge graph';
    get('Build').disabled = !root.value || running();
    get('Rebuild').hidden = get('Remove').hidden = !index || running();
    get('Cancel').hidden = !running();
    get('Cancel').disabled = job?.state === 'cancelling';
    get('Workspace').hidden = !index;
  }
  function progress() {
    controls(); clearTimeout(timer);
    if (!running()) return;
    const elapsed = Math.max(0, Math.floor(Date.now()/1000 - job.started));
    status(`${job.state === 'cancelling' ? 'Cancelling' : job.stage} · ${job.count} files · ${elapsed}s`);
    if (document.hidden) return;
    timer = setTimeout(guarded(async () => {
      job = (await request('jobs/' + job.id)).job;
      if (running()) progress(); else await load();
    }), 850);
  }
  async function load() {
    if (!root.value) return controls();
    const result = await request('status');
    job = result.job; index = result.index; stale = result.stale;
    status(result.notice || job?.message || (job?.state === 'cancelled' ? 'Build cancelled.' : ''));
    const coverage = get('Coverage');
    coverage.replaceChildren();
    if (index) {
      const date = new Date(index.built * 1000).toLocaleString();
      const count = (number, singular) => `${number} ${singular}${number === 1 ? '' : 's'}`;
      coverage.append(make('strong',`${stale ? 'Out of date · ' : ''}${index.warnings.length ? 'Partial' : 'Ready'} · ${count(index.files.length,'TeX file')} · ${count(index.passages,'passage')} · ${count(index.uses,'citation use')}`),
        make('small',`${index.revision.slice(0,8)} · ${date}`));
      if (index.warnings.length) {
        const gaps = document.createElement('details');
        gaps.append(make('summary',`${index.warnings.length} coverage warnings`));
        for (const warning of index.warnings) gaps.append(make('div',warning));
        coverage.append(gaps);
      }
      controls();
      const pending = pendingExplanation;
      if (pending && !stale && index.files.includes(pending.file)) {
        pendingExplanation = null;
        question.value = pending.question;
        await show('Argument',{file:pending.file,line:pending.line});
      } else await overview();
    }
    progress();
  }
  async function open(pending=null) {
    root.replaceChildren(); reset(); showWindow();
    pendingExplanation = pending;
    const result = await request('status');
    get('Project').textContent = result.name;
    root.add(new Option(result.choices.length ? 'Choose main document' : 'No saved TeX files',''));
    for (const file of result.choices) root.add(new Option(file,file));
    let remembered;
    try { remembered = localStorage.getItem('kg-root:' + project); } catch {}
    if (result.choices.includes(remembered)) root.value = remembered;
    else if (result.choices.length === 1) root.selectedIndex = 1;
    else if (result.suggested) root.value = result.suggested;
    await load();
  }
  async function build(mode) {
    get('Draft').hidden = true;
    try { localStorage.setItem('kg-root:' + project,root.value); } catch {}
    job = (await request('build',{mode})).job;
    if (running()) progress(); else await load();
  }
  function begin(mode) {
    if (!dirty()) return build(mode);
    pendingMode = mode;
    get('Save').disabled = activeMode === 'add';
    get('Draft').hidden = false;
  }
  function switchView(name) {
    hidePeek();
    clearComparison();
    get('Ask').hidden = name !== 'Argument';
    get('Check').hidden = true; get('Check').replaceChildren();
    dialog.classList.toggle('kgReasoning',name === 'Argument');
    argumentSource = null; get('Anchor').textContent = ''; get('Preview').disabled = true;
    if (name !== 'Argument') question.value = '';
    view = name; sequence++;
    graphObserver?.disconnect(); graphObserver = null;
    get('Panels').dataset.view = name;
    for (const id of ['Overview','Passages','Trace','Argument','Audit']) get(id).setAttribute('aria-pressed',id === name);
    search.placeholder = name === 'Audit' ? 'Filter citation keys' : 'Search passages';
    map.replaceChildren(); detail.replaceChildren(); get('Pages').replaceChildren();
    map.scrollTop = 0;
  }
  function branch(container, label, description, action, basis='explicit', tone='var(--accent)', source) {
    const row = document.createElement('li');
    row.dataset.basis = basis;
    const control = button(label, async () => {
      for (const other of map.querySelectorAll('button')) other.setAttribute('aria-pressed',other === control);
      lastButton = control;
      await action();
    });
    control.className = 'kgNode'; control.style.setProperty('--tone',tone);
    control.append(make('small',description));
    if (source) attachPeek(control,source);
    const children = document.createElement('ul');
    row.append(control,children); container.append(row);
    return children;
  }
  function pages(total,offset,render,limit=40) {
    const bar = get('Pages');
    if (offset) bar.append(button('Previous',() => render(offset - limit)));
    if (total > limit) bar.append(make('small',`${offset+1}–${Math.min(total,offset+limit)} of ${total}`));
    if (total > offset + limit) bar.append(button('Next',() => render(offset + limit)));
  }
  const counts = () => Object.entries(index.citations).map(([key,count]) => `${count} ${key}`).join(' · ') || 'No citation keys indexed';
  function fileTitle(file) {
    const parts = file.replace(/\.tex$/i,'').split('/');
    const name = parts.at(-1) === 'main' && parts.length > 1 ? parts.at(-2) : parts.at(-1);
    return name.replace(/^ch\d+[_-]?/i,'').replace(/[_-]+/g,' ').replace(/^./,letter => letter.toUpperCase());
  }
  function passages(file) {
    search.value = ''; return show('Passages',{file});
  }
  function renderChapterNav(activeFile='') {
    chapterNav.replaceChildren();
    for (const file of index.files) {
      if (file === index.root && index.files.length > 1) continue;
      const control = button(fileTitle(file),() => passages(file));
      control.className = 'kgChapter';
      control.title = file;
      control.setAttribute('aria-pressed',String(activeFile === file));
      chapterNav.append(control);
    }
  }
  async function overview(offset=0,file='',anchor='',back=null) {
    switchView('Overview'); selected = null; search.value = '';
    const serial = sequence;
    const result = await request('query',{revision:index.revision,intent:'network',offset,file,anchor});
    if (serial !== sequence) return;
    stale = result.stale;
    renderChapterNav(file);
    const restore = () => overview(offset,file,anchor,back);
    if (file) {
      const path = make('div',''); path.className = 'kgRow';
      path.append(button(anchor ? 'Back to sections' : 'Back to network',back),
        make('strong',anchor ? result.items[0].title : fileTitle(file)),
        make('small',`${result.total} ${anchor ? 'passages' : 'sections'}`));
      map.append(path);
    }
    network(result.items,result.edges,node => overview(0,node.file,node.kind === 'cluster' ? node.id : '',restore));
    pages(result.total,offset,next => overview(next,file,anchor,back),result.limit);
  }
  function preview(node,span=node,lead=null) {
    selected = node;
    if (lead) detail.replaceChildren(lead);
    else {
      detail.replaceChildren(make('small',`${node.file}:${node.line}–${node.end_line}`));
      if (node.kind !== 'heading') detail.append(make('h3',node.section || node.kind));
      if (node.reason) detail.append(make('small',node.reason + ' · ' + node.basis));
    }
    const body = renderedPassage(span);
    const focused = span !== node && span.offset != null;
    if (focused) {
      body.classList.add('kgMarked');
      const before = node.text.slice(0,span.offset).trim();
      if (before) detail.append(renderedPassage({...node,text:before}));
    }
    detail.append(body);
    if (focused) {
      const after = node.text.slice(span.offset+span.text.length).trim();
      if (after) detail.append(renderedPassage({...node,text:after}));
    }
    const raw = document.createElement('details'); raw.className = 'kgExact';
    const source = document.createElement('pre');
    node.text.split('\n').forEach((text, position) => {
      const row = document.createElement('span');
      if (lead && node.line+position >= span.line && node.line+position <= span.end_line) row.className = 'kgMarked';
      row.append(make('i',node.line + position),document.createTextNode(text));source.append(row);
    });
    raw.append(make('summary',`Exact source · lines ${node.line}–${node.end_line}`),source);
    detail.append(raw);
    const jump = button('Open passage',() => locate(node));
    jump.disabled = stale || !chapters.some(chapter => chapter.files.includes(node.file));
    const actions = make('div',''); actions.className = 'kgRow'; actions.append(jump);
    if (view !== 'Trace' || node.parent) actions.append(button('Trace this passage',() => trace(node)));
    if (view !== 'Argument' || node !== argumentSource) actions.append(button('Analyze argument',() => trace(node,'Argument')));
    detail.append(actions);
    if (jump.disabled) detail.append(make('p',stale ? 'Refresh to open current sources.' : 'Preview only.'));
    detail.scrollTop = 0;
  }
  function citation(item) {
    selected = null;
    detail.replaceChildren(make('h3',item.key), make('p',item.status + ' · No external support checked'));
    for (const site of [...item.uses,...item.nocite]) {
      detail.append(button(`${item.nocite.includes(site) ? 'nocite · ' : ''}${site.file}:${site.line}`, async () => {
        const serial = ++sequence;
        const result = await request('query',{revision:index.revision,intent:'passage',file:site.file,line:site.line});
        if (serial !== sequence) return;
        stale = result.stale;
        preview(result.items[0]);
      }));
    }
    for (const entry of item.entries) detail.append(bibliographyEntry(entry));
  }
  function clearComparison() {
    interpretation = null;
    get('Interpretation')?.remove();
    comparison.hidden = true; comparison.replaceChildren();
  }
  function showInterpretation() {
    get('Interpretation')?.remove();
    if (!interpretation || !selected) return;
    const {answer,sources,title} = interpretation;
    const note = make('section',''); note.id = 'kgInterpretation';
    note.append(make('small',`${title} · AI interpretation`),make('h3',answer.claim),make('p',answer.explanation),
      make('strong','Qualification'),make('p',answer.qualification));
    for (const link of answer.links) {
      const ref = sources.find(source => source.alias === link.source);
      const control = [...map.querySelectorAll('[data-source]')].find(item => item.dataset.source === ref.id);
      if (!control) continue;
      const follow = button(`${ref.alias} · ${link.role}`,() => { control.click(); control.focus(); });
      follow.setAttribute('aria-pressed',ref.id === selected.id); note.append(follow);
    }
    detail.prepend(note); typesetMath(note,{...KATEX_MACROS,...index.macros}); detail.scrollTop = 0;
  }
  async function argumentRequest(action,fields) {
    const response = await fetch('/api/explain',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action,...fields})});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Argument unavailable.');
    return result;
  }
  function sensitivity(area,experiment) {
    const {input,min,max,target,methods} = experiment;
    const slider = document.createElement('input');
    slider.type = 'range'; slider.min = min; slider.max = max; slider.step = (max-min)/100;
    slider.value = (min+max)/2; slider.setAttribute('aria-label',input);
    const value = make('output',''), outcome = make('strong',''), table = make('table','');
    const header = table.createTHead().insertRow();
    for (const label of ['Method','Estimate','Absolute error']) header.append(make('th',label));
    const rows = table.createTBody();
    const format = number => Number(number.toPrecision(5)).toString();
    slider.oninput = () => {
      value.textContent = `${input}: ${format(slider.valueAsNumber)}`; rows.replaceChildren();
      const errors = methods.map(method => {
        const estimate = method.intercept + method.slope*slider.valueAsNumber;
        const error = Math.abs(target-estimate);
        const row = rows.insertRow();
        for (const cell of [method.name,format(estimate),format(error)]) row.insertCell().textContent = cell;
        return error;
      });
      outcome.textContent = format(errors[0]) === format(errors[1]) ? 'Equal absolute error' :
        `${methods[errors[0]<errors[1] ? 0 : 1].name} has lower absolute error.`;
    };
    slider.oninput();
    area.append(make('small',`Illustrative calculation · AI parameters, not observations · target ${target}`),value,slider,table,outcome,
      make('small',methods.map(row => `${row.name}: ${row.intercept} + (${row.slope}) × ${input}`).join(' · ')));
  }
  async function previewArm(mode,title) {
    const area = make('article',''); comparison.append(area);
    const fields = {project,root:root.value,revision:index.revision,anchor:argumentSource.id,mode,question:question.value};
    const message = make('p','Preparing saved excerpts...'); message.setAttribute('role','status');
    area.append(make('h3',title),message);
    try {
      const data = await argumentRequest('argument_preview',fields);
      if (!area.isConnected || !dialog.open) return;
      const sourceList = document.createElement('details');
      sourceList.append(make('summary',`${data.sources.length} excerpt${data.sources.length === 1 ? '' : 's'} · ${data.omitted} omitted · Exact request`));
      for (const ref of data.sources) sourceList.append(make('small',`${ref.alias} · ${ref.file}:${ref.line}–${ref.end_line}`));
      for (const entry of data.messages) sourceList.append(make('pre',entry.content));
      area.append(sourceList);
      message.textContent = `${data.provider} / ${data.model || 'no model'} · ${data.host} · ${data.estimated_input} estimated input tokens`;
      if (!data.supported) { area.append(make('p',data.reason || 'Check the selected model, authorization and context limit.')); return; }
      if (data.provider === 'chatgpt') area.append(make('small','Uses ChatGPT plan credits. No enforced output cap.'));
      const run = button('Generate argument',async () => {
        run.disabled = true; run.textContent = 'Generating...';
        try {
          const {answer} = await argumentRequest('argument_run',{...fields,token:data.token,confirm:true,
            allow_chatgpt:data.provider === 'chatgpt',expected_model:data.model,expected_provider:data.provider});
          if (!area.isConnected || !dialog.open) return;
          const inspect = () => {
            interpretation = {answer,sources:data.sources,title}; showInterpretation();
            detail.scrollIntoView({block:'nearest'});
          };
          run.replaceWith(make('small','AI interpretation · unverified'),make('h3',answer.question),make('p',answer.explanation),
            make('strong','Assumption or limitation'),make('p',answer.qualification),button('Inspect argument',inspect),
            make('h3','Test the claim'),make('p',answer.check),make('strong','Expected outcome'),make('p',answer.outcome));
          if (answer.experiment) sensitivity(area,answer.experiment);
          typesetMath(area,{...KATEX_MACROS,...index.macros}); interpretation = {answer,sources:data.sources,title}; showInterpretation();
        } catch (error) { run.replaceWith(make('p',error.message)); }
      });
      area.append(run);
    } catch (error) { message.textContent = error.message; }
  }
  question.oninput = clearComparison;
  get('Preview').onclick = guarded(async () => {
    clearComparison(); comparison.hidden = false;
    await Promise.all([previewArm('passage','Passage only'),previewArm('graph','GraphRAG')]);
    if (!comparison.hidden) comparison.scrollIntoView({block:'nearest'});
  });
  function observedRows(node) {
    const table = node?.text.match(/\\begin\{tabular\}\{[lcr|]+\}([\s\S]*?)\\end\{tabular\}/)?.[1];
    if (!table) return;
    const [headers,...rows] = table.replace(/\\(?:hline|toprule|midrule|bottomrule)\b/g,'').split('\\\\')
      .filter(row => row.trim()).map(row => row.split('&').map(cell => cell.trim().replace(/^\$(.*)\$$/,'$1')));
    if (headers?.length !== 3 || rows.length < 2 || rows.some(row => row.length !== 3 ||
        row.some(cell => !/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(cell) || !Number.isFinite(Number(cell))))) return;
    return {headers,rows};
  }
  function evidenceCheck(table,caveat,inspect) {
    const check = get('Check'), data = observedRows(table);
    check.hidden = false;
    if (!data) {
      check.append(make('h3',caveat ? 'Where does the claim stop applying?' : 'What would challenge this claim?'));
      if (caveat) check.append(renderedPassage(caveat),button('Inspect qualification',() => inspect(caveat)));
      else check.append(make('p','No explicit qualification identified in this trace. Which assumption could change the result?'));
      return;
    }
    const {headers,rows} = data;
    const heading = make('div',''); heading.className = 'kgRow';
    heading.append(make('h3',`How do the reported values change with ${headers[0].toLowerCase()}?`),button(`${table.file}:${table.line}`,() => inspect(table)));
    const slider = document.createElement('input'), value = make('output','');
    slider.type = 'range'; slider.min = 0; slider.max = rows.length-1; slider.step = 1; slider.value = slider.max;
    slider.setAttribute('aria-label',`Reported row by ${headers[0]}`);
    const results = make('table',''), head = results.createTHead().insertRow(), body = results.createTBody();
    for (const label of ['Series','Reported value',`Change from ${headers[0]} = ${rows[0][0]}`]) head.append(make('th',label));
    slider.oninput = () => {
      const row = rows[slider.valueAsNumber]; body.replaceChildren();
      value.textContent = `${headers[0]}: ${row[0]}`; slider.setAttribute('aria-valuetext',value.textContent);
      for (const column of [1,2]) {
        const line = body.insertRow(), delta = Number(row[column])-Number(rows[0][column]);
        for (const cell of [headers[column],row[column],`${delta>0?'+':''}${Number(delta.toPrecision(6))}`]) line.insertCell().textContent = cell;
      }
    };
    slider.oninput(); check.append(heading,value,make('small',`${rows.length} reported rows · Changes calculated locally`),slider,results);
    typesetMath(check,{...KATEX_MACROS,...index.macros});
    if (caveat) check.append(renderedPassage(caveat));
  }
  function argumentMap(items,edges) {
    const [claim,...related] = items;
    const sentences = [...claim.text.matchAll(/\S[\s\S]*?(?:[.!?](?=\s+[A-Z]|$)|$)/g)];
    const limitation = sentences.slice(1).find(sentence => /\b(?:however|unless|only|no estimate|cannot|limited|does not|insufficient|without)\b/i.test(sentence[0]));
    const excerpt = sentence => {
      const line = claim.line + claim.text.slice(0,sentence.index).split('\n').length-1;
      return {...claim,line,offset:sentence.index,end_line:line+sentence[0].split('\n').length-1,text:sentence[0]};
    };
    const caveat = limitation ? {...excerpt(limitation),id:`qualification:${claim.id}`,basis:'candidate',reason:'Qualification in selected passage'} :
      related.find(node => node.reason === 'Nearby qualification to check');
    const table = related.find(node => node.kind === 'table' && !node.incompatible && node.parent === claim.id);
    const figures = related.filter(node => node.grouped && edges.some(edge => edge.source === node.id && edge.target === table?.id));
    const heading = make('h3','What does the evidence establish?');
    const summary = [];
    if (figures.length) summary.push('The figure cites the table, so it may repeat the same evidence.');
    if (caveat) summary.push(limitation ? limitation[0] : 'A nearby passage may qualify this claim.');
    if (!summary.length) summary.push(`${edges.filter(edge => edge.basis === 'explicit').length} explicit links in this trace. Other connections need verification.`);
    const synopsis = renderedPassage({...claim,kind:'paragraph',text:summary.join(' ')});
    map.append(heading,synopsis);
    const tree = make('div',''); tree.className = 'kgTree'; map.append(tree);
    const controls = new Map();
    function inspect(node,initial=false) {
      const control = controls.get(node.id);
      for (const other of controls.values()) other.setAttribute('aria-pressed',other === control);
      lastButton = control;
      const original = node === caveat && limitation ? claim : node;
      const span = node === claim && limitation ? excerpt(sentences[0]) : node;
      const lead = make('div',''); lead.className = 'kgLead';
      lead.append(make('small',`${control.dataset.role} · ${span.file}:${span.line}`));
      if (span.kind !== 'heading') lead.append(make('h3',control.querySelector('strong').textContent));
      if (node !== claim) lead.append(make('small',`${node.reason} · ${node.basis}`));
      preview(original,span,lead);
      const links = make('div',''); links.className = 'kgLinks';
      const targets = node === claim ? chosen : [claim];
      for (const target of targets) {
        const next = controls.get(target.id);
        const link = button(next.querySelector('strong').textContent + (target !== claim && target.basis !== 'explicit' ? ' (proposed)' : ''),() => inspect(target));
        links.append(link);
      }
      detail.querySelector('.kgExact').before(links);
      showInterpretation(); detail.scrollTop = 0;
      if (!initial && dialog.clientWidth < 810) detail.scrollIntoView({block:'nearest'});
    }
    function add(container,node,role,tone,relation='',reverse=false) {
      if (relation) {
        const connector = make('div',''); connector.className = 'kgStem'; connector.dataset.basis = node.basis;
        connector.dataset.reverse = reverse;
        connector.append(make('span',relation)); container.append(connector);
      }
      const control = button('',() => inspect(node)); control.className = 'kgIdea';
      control.dataset.source = node.id; control.dataset.role = role; control.dataset.tone = tone;
      const label = node.text.match(/\\label\s*\{([^{}]+)\}/)?.[1];
      const phrase = (node === claim ? sentences[0]?.[0] || node.text : node.text)
        .replace(/\\(?:label|ref|eqref|cite)\{[^{}]*\}|\\[a-zA-Z]+|[~${}]/g,' ').trim().replace(/\s+/g,' ').replace(/[.,;:]$/,'');
      const condition = phrase.match(/\b(?:whenever|unless|provided that|only if|when)\b.{1,38}$/i)?.[0];
      let title = label || (phrase.length <= 38 ? phrase : `Passage · L${node.line}`);
      if (node.kind === 'heading') title = node.section;
      else if (node === caveat) title = 'Qualification';
      else if (node === claim && condition) title = condition[0].toUpperCase()+condition.slice(1);
      else if (node.kind === 'figure') title = 'Figure';
      else if (node === table && observedRows(table)) title = `${observedRows(table).rows.length} reported rows`;
      else if (node.reason === 'Possible rationale') title = 'Parameter choice';
      else if (label?.startsWith('eq:')) title = label.slice(3).replace(/[-_:]+/g,' ').replace(/^./,letter => letter.toUpperCase())+' equation';
      control.append(make('small',role),make('strong',title)); attachPeek(control,node); container.append(control); controls.set(node.id,control);
    }
    add(tree,claim,'Selected claim','claim');
    const branches = make('div',''); branches.className = 'kgFork'; tree.append(branches);
    const direct = related.filter(node => node.parent === claim.id && !node.incompatible && node !== caveat && node !== table && !node.grouped);
    const chosen = [direct[0],caveat,table].filter(Boolean);
    for (const node of direct.slice(1)) if (chosen.length < 3) chosen.push(node);
    for (const node of chosen) {
      const column = make('div',''); branches.append(column);
      const edge = edges.find(link => link.source === claim.id && link.target === node.id);
      const relation = node === caveat ? 'may qualify' : node === table && node.basis !== 'explicit' ? 'compare' : edge?.relation || node.reason;
      add(column,node,node === caveat ? 'Scope' : node === table ? 'Observations' : fileTitle(node.file),node === caveat?'claim':node === table?'data':'method',relation);
      const child = node === table ? figures[0] : related.find(item => item.parent === node.id && !chosen.includes(item) && !item.incompatible);
      if (child && !controls.has(child.id)) {
        const link = edges.find(item => item.source === node.id && item.target === child.id || item.target === node.id && item.source === child.id);
        add(column,child,child.grouped ? 'Related display' : fileTitle(child.file),child.grouped?'data':'reason',link?.relation || child.reason,link?.source === child.id);
      }
    }
    const key = make('div',''); key.className = 'kgProofKey'; key.append(make('span','Explicit in source'),make('span','Interpretation to check')); map.append(key);
    const more = document.createElement('details'); more.className = 'kgMore';
    more.append(make('summary',`All trace sources (${items.length})`));
    for (const node of items) {
      if (!controls.has(node.id)) add(more,node,node.incompatible?'Conflicting notation':node.reason,'reason');
      else more.append(button(`${compactLabel(node)} · ${node.reason}`,() => inspect(node)));
    }
    map.append(more); evidenceCheck(table,caveat,inspect); inspect(claim,true); dialog.scrollTop = 0;
  }
  function network(items,edges,drill) {
    if (!items.length) {
      map.append(make('p','No indexed matches in this scope.'));
      return;
    }
    const types = {file:'File',cluster:'Section',passage:'Passage',math:'Equation',display:'Table / figure',citation:'Citation',conflict:'Conflict'};
    const nodes = items.map(item => {
      if (item.kind === 'file') return {...item,type:'file',label:fileTitle(item.file),description:item.title || item.file};
      if (item.kind === 'cluster') return {...item,type:'cluster',label:`${item.title.slice(0,13)} (${item.count})`,description:`${item.title} · ${item.count} passages`};
      if (item.kind === 'citation') return {...item,type:'citation',description:`${item.key} · ${item.status} · ${item.uses.length} uses`};
      const type = item.incompatible ? 'conflict' : ['figure','table'].includes(item.kind) ? 'display' :
        item.kind === 'equation' || /\\begin\{(?:equation|align)|\\\[|\$[^$]*=/.test(item.text) ? 'math' : 'passage';
      const short = compactLabel(item).split(' · ')[0];
      const file = fileTitle(item.file);
      const location = file.length > 7 ? `L${item.line}` : `${file}:${item.line}`;
      const label = short === item.section || short === item.kind || short.endsWith('…') ? location : short;
      return {...item,type,label,description:`${item.reason || types[type]} · ${item.file}:${item.line}`};
    });
    const legend = make('div',''); legend.className = 'kgLegend';
    for (const type of new Set(nodes.map(node => node.type))) {
      const key = make('span',types[type]); key.dataset.type = type; legend.append(key);
    }
    for (const basis of ['explicit','inferred','candidate']) {
      if (edges.some(edge => edge.basis === basis)) {
        const key = make('span',basis); key.dataset.basis = basis; legend.append(key);
      }
    }
    legend.append(make('small',`${nodes.length} nodes shown`)); map.append(legend);
    graphObserver = CowriterNetwork(map,nodes,edges,(node,control,relations) => {
      lastButton = control; selected = null; detail.replaceChildren(); detail.scrollTop = 0;
      for (const tab of chapterNav.children) tab.setAttribute('aria-pressed',tab.title === node.file);
      if (node.kind === 'cluster') {
        detail.append(make('h3',node.title),make('small',`${node.file}:${node.line}–${node.end_line} · ${node.count} passages`));
        if (node !== nodes[0]) detail.append(button('Expand section',() => drill(node)));
      } else if (node.kind === 'file') {
        const count = node.count == null ? '' : ` · ${node.count} passages`;
        detail.append(make('h3',node.title || node.label),make('small',node.file + count));
        if (drill && node.count && !nodes.some(item => item.kind === 'cluster')) detail.append(button('Expand file',() => drill(node)));
        detail.append(button('View passages',() => passages(node.file)));
        if (node.file === index.root) {
          detail.append(make('p',counts()),button('Inspect citations',() => show('Audit')));
          if (getActiveBlock()) detail.append(button('Trace current passage',() => trace()));
        }
      } else if (node.kind === 'citation') citation(node);
      else { preview(node); showInterpretation(); }
      if (node.incompatible) detail.append(make('strong','Conflicting notation'));
      if (relations.length) detail.append(make('h3','Connections'));
      for (const link of relations) {
        const direction = link.source === node.id ? '→' : '←';
        const next = button(`${direction} ${link.other.label}`,link.follow);
        next.append(make('small',`${link.relation} · ${link.basis}`));
        next.className = 'kgConnection'; detail.append(next);
      }
    },attachPeek);
  }
  async function show(name, options={}, offset=0) {
    switchView(name); selected = null;
    const serial = sequence;
    const intent = name === 'Audit' ? 'citation_network' : name === 'Passages' ? 'overview' : 'check_claim';
    const result = await request('query',{intent,revision:index.revision,offset,terms:search.value,...options});
    if (serial !== sequence) return;
    stale = result.stale;
    renderChapterNav(options.file || result.items[0]?.file);
    if (stale) status('Saved files changed. Refresh before opening sources.');
    if (name === 'Argument') {
      argumentSource = result.items[0];
      get('Anchor').textContent = `${argumentSource.file}:${argumentSource.line} · saved passage`;
      get('Preview').disabled = stale;
      argumentMap(result.items,result.edges);
      return;
    }
    if (name !== 'Passages' && result.items.length) {
      network(result.items,result.edges);
      if (result.omitted_files) get('Pages').append(make('small',`${result.omitted_files} citing files not shown`));
      pages(result.total,offset,next => show(name,options,next),result.limit);
      return;
    }
    const tree = document.createElement('ol'); map.append(tree);
    const branches = new Map();
    for (const node of result.items) {
      const label = compactLabel(node);
      const reason = node.reason ? node.reason + ' · ' : '';
      const tone = node.grouped ? '#855595' : node.kind === 'table' ? '#3161a1' : ['candidate','inferred'].includes(node.basis) ? '#aa6821' : 'var(--accent)';
      branches.set(node.id,branch(branches.get(node.parent) || tree,label,`${reason}${node.file}:${node.line}`,
        () => { preview(node); if (matchMedia('(max-width:760px)').matches) detail.focus(); },node.basis,tone,node));
    }
    if (!result.items.length) map.append(make('p','No indexed matches in this scope.'));
    else preview(result.items[0]);
    tree.querySelector('button')?.setAttribute('aria-pressed','true');
    pages(result.total,offset,next => show(name,options,next));
  }
  function trace(node,name='Trace') {
    const block = getActiveBlock();
    search.value = '';
    return show(name,node?.id ? {anchor:node.id} : {file:block?.file,line:block?.start_line});
  }
  async function locate(node) {
    const active = getActiveBlock(), version = generation, serial = sequence;
    if (dirty()) { status('Unsaved draft. Save before switching passages.'); return; }
    const target = await request('locate',{revision:index.revision,anchor:node.id});
    const response = await fetch('/api/file?' + new URLSearchParams({path:node.file,project}));
    const data = await response.json(), block = data.blocks?.[target.index];
    if (!dialog.open || generation !== version || serial !== sequence || selected !== node) return;
    if (!response.ok || !block || block.id !== target.id || block.content_hash !== target.content_hash ||
        getActiveBlock() !== active || dirty()) throw new Error('Passage changed. Refresh before navigating.');
    RefinerUX.captureInputs(); dialog.close(); setFilter('all',false);
    await jumpToThesisBlock(node.file,block.index,true,data);
    if (index) get('Return').hidden = false;
  }
  root.onchange = guarded(() => { reset(); return load(); });
  get('Close').onclick = () => dialog.close();
  dialog.onclose = () => { clearTimeout(timer); generation++; };
  dialog.onkeydown = event => event.stopPropagation();
  document.addEventListener('visibilitychange',() => { if (dialog.open && running()) progress(); });
  get('Build').onclick = guarded(() => begin(index ? 'refresh' : 'build'));
  get('Rebuild').onclick = guarded(() => begin('rebuild'));
  get('Saved').onclick = guarded(() => build(pendingMode));
  get('Save').onclick = guarded(async () => {
    const version = generation;
    if (await saveCurrentBlock(getActiveBlock().status,false) && version === generation) await build(pendingMode);
  });
  get('Abort').onclick = () => { get('Draft').hidden = true; };
  get('Cancel').onclick = guarded(async () => {
    job = (await request(`jobs/${job.id}/cancel`,{})).job;
    if (running()) progress(); else await load();
  });
  get('Remove').onclick = guarded(async () => {
    if (!confirm('Remove this local index? Manuscript files will not change.')) return;
    await request('remove',{revision:index.revision,confirm:true}); reset(); await load();
  });
  get('Overview').onclick = guarded(() => overview());
  get('Passages').onclick = guarded(() => { search.value = ''; return show('Passages'); });
  get('Trace').onclick = guarded(() => trace(selected));
  get('Argument').onclick = guarded(() => trace(selected,'Argument'));
  get('Audit').onclick = guarded(() => { search.value = ''; return show('Audit'); });
  search.oninput = guarded(() => show(view === 'Audit' ? 'Audit' : 'Passages'));
  return {open:guarded(open), explain:(source,text) => guarded(() => open({file:source.file,line:source.start_line,question:text}))(), resume:guarded(async () => {
    showWindow();
    const result = await request('status');
    if (result.index?.revision !== index?.revision || result.stale) await load();
    else { job = result.job; progress(); lastButton?.focus(); }
  }),setProject(value) {
    if (value !== project) {
      project = value; dialog.close(); reset();
    }
  }};
})();