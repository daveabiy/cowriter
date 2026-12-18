window.CowriterKnowledge = (() => {
  const get = name => document.getElementById('kg' + name);
  const dialog = document.getElementById('knowledge');
  const root = get('Root'), map = get('Map'), detail = get('Detail'), search = get('Search');
  let project, index, job, timer, pendingMode, selected, lastButton;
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
    generation++; sequence++; clearTimeout(timer);
    index = job = selected = lastButton = null;
    stale = false; search.value = '';
    get('Coverage').replaceChildren(); map.replaceChildren(); detail.replaceChildren();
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
      overview();
    }
    progress();
  }
  async function open() {
    root.replaceChildren(); reset(); dialog.showModal();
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
    view = name; sequence++;
    for (const id of ['Overview','Passages','Trace','Audit']) get(id).setAttribute('aria-pressed',id === name);
    search.placeholder = name === 'Audit' ? 'Filter citation keys' : 'Search passages';
    map.replaceChildren(); detail.replaceChildren(); get('Pages').replaceChildren();
    map.scrollTop = 0;
  }
  function branch(container, label, description, action, basis='explicit', tone='var(--accent)') {
    const row = document.createElement('li');
    row.dataset.basis = basis;
    const control = button(label, async () => {
      for (const other of map.querySelectorAll('button')) other.setAttribute('aria-pressed',other === control);
      lastButton = control;
      await action();
    });
    control.className = 'kgNode'; control.style.setProperty('--tone',tone);
    control.append(make('small',description));
    const children = document.createElement('ul');
    row.append(control,children); container.append(row);
    return children;
  }
  function pages(total,offset,render) {
    const bar = get('Pages');
    if (offset) bar.append(button('Previous',() => render(offset - 40)));
    if (total > 40) bar.append(make('small',`${offset+1}–${Math.min(total,offset+40)} of ${total}`));
    if (total > offset + 40) bar.append(button('Next',() => render(offset + 40)));
  }
  const counts = () => Object.entries(index.citations).map(([key,count]) => `${count} ${key}`).join(' · ') || 'No citation keys indexed';
  function overview(offset=0) {
    switchView('Overview'); selected = null; search.value = '';
    const tree = document.createElement('ol'); map.append(tree);
    const branches = new Map(), files = [...index.files,...index.bibliographies];
    for (const file of files.slice(offset,offset+40)) {
      const parent = index.includes.find(site => site.target === file)?.file;
      const bib = index.bibliographies.includes(file);
      branches.set(file,branch(branches.get(parent) || tree,file,
        bib ? 'Declared bibliography' : file === index.root ? 'Main document' : `Included by ${parent}`,
        () => bib ? show('Audit') : show('Passages',{file}),'explicit',bib ? '#855595' : 'var(--accent)'));
    }
    pages(files.length,offset,overview);
    detail.append(make('h3','Manuscript'),make('p',`${index.links} passage links · ${index.includes.length} source declarations`),
      make('h3','Citation coverage'),make('p',counts()),button('Inspect citations',() => show('Audit')));
    if (getActiveBlock()) detail.append(button('Trace current passage',() => trace()));
  }
  function preview(node) {
    selected = node;
    detail.replaceChildren(make('h3',`${node.file}:${node.line}`),make('small',node.section || node.kind));
    if (node.reason) detail.append(make('p',node.reason + ' · ' + node.basis));
    const source = document.createElement('pre');
    node.text.split('\n').forEach((text, position) => {
      const row = document.createElement('span');
      row.append(make('i',node.line + position),document.createTextNode(text));source.append(row);
    });
    detail.append(source);
    const jump = button('Open passage',() => locate(node));
    jump.disabled = stale || !chapters.some(chapter => chapter.files.includes(node.file));
    detail.append(jump,button('Trace this passage',() => trace(node)));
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
    for (const entry of item.entries) detail.append(make('small',`${entry.file}:${entry.line}`),make('pre',entry.text));
  }
  async function show(name, options={}, offset=0) {
    switchView(name); selected = null;
    const serial = sequence;
    const intent = name === 'Audit' ? 'citation_audit' : name === 'Trace' ? 'check_claim' : 'overview';
    const result = await request('query',{intent,revision:index.revision,offset,terms:search.value,...options});
    if (serial !== sequence) return;
    stale = result.stale;
    if (stale) status('Saved files changed. Refresh before opening sources.');
    if (name === 'Audit') map.append(make('strong',counts()));
    if (name === 'Trace') map.append(make('small','Solid: explicit link · Dashed: candidate or inference'));
    const tree = document.createElement('ol'); map.append(tree);
    const branches = new Map();
    for (const node of result.items) {
      if (name === 'Audit') {
        branch(tree,node.key,`${node.status} · ${node.uses.length} uses`,() => citation(node),'explicit','#855595');
        continue;
      }
      const display = ['table','figure','equation'].includes(node.kind);
      const caption = display && node.text.match(/\\caption\{([^{}]+)\}/)?.[1];
      const title = display ? `${node.kind} · ${caption || node.section || node.file}` : (node.summary || node.text || node.kind);
      const label = title.length > 96 ? title.slice(0,96).replace(/\s+\S*$/,'') + '…' : title;
      const reason = node.reason ? node.reason + ' · ' : '';
      const tone = node.grouped ? '#855595' : node.kind === 'table' ? '#3161a1' : ['candidate','inferred'].includes(node.basis) ? '#aa6821' : 'var(--accent)';
      branches.set(node.id,branch(branches.get(node.parent) || tree,label,`${reason}${node.file}:${node.line}`,
        () => { preview(node); if (matchMedia('(max-width:760px)').matches) detail.focus(); },node.basis,tone));
    }
    if (!result.items.length) map.append(make('p','No indexed matches in this scope.'));
    else if (name === 'Audit') citation(result.items[0]);
    else preview(result.items[0]);
    tree.querySelector('button')?.setAttribute('aria-pressed','true');
    pages(result.total,offset,next => show(name,options,next));
  }
  function trace(node) {
    const block = getActiveBlock();
    search.value = '';
    return show('Trace',node?.id ? {anchor:node.id} : {file:block?.file,line:block?.start_line});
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
  get('Overview').onclick = () => overview();
  get('Passages').onclick = guarded(() => { search.value = ''; return show('Passages'); });
  get('Trace').onclick = guarded(() => trace(selected));
  get('Audit').onclick = guarded(() => { search.value = ''; return show('Audit'); });
  search.oninput = guarded(() => show(view === 'Audit' ? 'Audit' : 'Passages'));
  return {open:guarded(open), resume:guarded(async () => {
    dialog.showModal();
    const result = await request('status');
    if (result.index?.revision !== index?.revision || result.stale) await load();
    else { job = result.job; progress(); lastButton?.focus(); }
  }),setProject(value) {
    if (value !== project) {
      project = value; dialog.close(); reset();
    }
  }};
})();