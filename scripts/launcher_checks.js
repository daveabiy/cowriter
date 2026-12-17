// SPDX-License-Identifier: AGPL-3.0-or-later
async function checkWorkspace(project) {
  const checks = {};
  function check(name, value) {
    if (!value) throw Error(name);
    checks[name] = value;
  }
  async function until(predicate, description) {
    const deadline = Date.now() + 15000;
    while (!predicate()) {
      if (Date.now() > deadline) throw Error(description);
      await new Promise(resolve => setTimeout(resolve, 100));
    }
  }
  async function api(route, body) {
    const response = await fetch('/api/' + route, body ? {
      method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)
    } : {});
    const result = await response.json();
    if (!response.ok || result.error) throw Error(route + ' ' + (result.error || response.status));
    return result;
  }
  try {
    check('startup', !!getActiveBlock());
    const setup = document.getElementById('desktopSetup');
    if (setup) {
      await until(() => setup.open, 'Setup did not open');
      const original = getActiveBlock();
      setup.querySelector('[data-action=folder]').click();
      await until(() => currentProjectInfo?.project_path === project &&
        getActiveBlock() && getActiveBlock() !== original, 'Native folder selection failed');
    } else {
      await submitLocalProject(project);
    }
    check('switch', currentProjectInfo.project_path === project && !!getActiveBlock());
    check('chapters', chapters.length);
    check('files', document.querySelector('#fileSelect').options.length);
    const structure = await api('structure');
    check('bibliography', structure.bib_count);
    check('graph', !!(await api('project/graph')));
    check('templates', Array.isArray((await api('templates')).templates));
    check('questions', (await api('all_questions')).ok);
    check('diagnostics', Array.isArray((await api('llm_diagnostics')).calls));
    const reply = await api('llm_chat', {file: currentFile, block_index:getActiveBlock().index, message:'Review this example'});
    check('local chat fixture', reply.reply === 'Local test reply');
    const explainBlock = getActiveBlock().id;
    await Explain.open(getActiveBlock(),currentProjectInfo.project_name);
    await until(() => document.querySelector('#inspectorContent #explainBranches summary'), 'Explain topic map');
    document.getElementById('explainGenerate').click();
    await until(() => document.getElementById('explainGenerate').textContent === 'Generate', 'Explain preview');
    document.getElementById('explainGenerate').click();
    await until(() => document.querySelector('#explainArticle p')?.textContent === 'Local test reply', 'Explain saved reader');
    document.getElementById('explainClose').click();
    check('Explain round trip', (document.getElementById('inspectorPane').classList.contains('collapsed') || partnerSubTab !== 'explain' || inspectorTab !== 'partner') && getActiveBlock().id === explainBlock);
    const first = currentFile;
    await openAdjacentSection(1);
    check('navigate', first !== currentFile && !!getActiveBlock());
    await openAdjacentSection(-1);
    check('return', first === currentFile);
    toggleTheme();
    check('preferences', workspaceStorage.getItem('cowriter_dark') !== null);
    toggleTheme();
    document.getElementById('writingFocusSetup').requestSubmit();
    await until(() => WritingFocus.hasSession(), 'Start writing timer');
    document.getElementById('writingFocusEnd').click();
    await until(() => !WritingFocus.hasSession(), 'Stop writing timer');
    check('timer', document.getElementById('writingFocusError').hidden);
    const tasks = {project: structure.repository_id};
    const created = await api('writing_tasks', {...tasks, action:'create', title:'Check references'});
    check('planner', (await api('writing_tasks', {...tasks, action:'list'})).tasks.some(t => t.id === created.task.id));
    const figure = await api('figure_preview', {file:'main.tex', source:String.raw`\begin{figure}\includegraphics{figures/current-focus.png}\caption{Test}\end{figure}`});
    check('figure', !!figure.preview_url && (await fetch(figure.preview_url)).ok);
    draftContent += ' % ParityMarker';
    await saveCurrentBlock();
    check('saved', (await api('project/search', {query:'ParityMarker'})).matches === 1);
    check('backup', (await api('backups')).backups.length > 0);
    const pdf = await api('compile', {mode:'chapter', file:'main.tex'});
    check('compile', pdf.success || false);
    const documentPdf = await (await fetch(pdf.pdf_url)).blob();
    check('pdf', documentPdf.type === 'application/pdf' && documentPdf.size > 0);
    const inspected = await fetch('/api/pdf_import/inspect?title=Demo', {
      method:'POST', headers:{'Content-Type':'application/pdf'}, body:documentPdf
    });
    const inspection = await inspected.json();
    check('pdf inspection', !!inspection.id);
    const imported = await api('pdf_import/convert', {id:inspection.id, pages:'1', title:'Demo'});
    check('pdf import', imported.editable_blocks > 0);
    check('pdf export', (await fetch('/api/pdf_import/archive?id=' + inspection.id)).ok);
    await openProjectModal();
    document.getElementById('notebookSource').value = 'example.ipynb';
    updateNotebookDestination();
    await convertSelectedNotebook();
    check('notebook', currentProjectInfo.project_path.endsWith('example_latex') && !!getActiveBlock());
  } catch (error) {
    checks.error = String(error) + ' ' + error.stack;
  }
  window.checkResult = checks;
}
