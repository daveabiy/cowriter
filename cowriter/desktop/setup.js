(() => {
  const panel = document.createElement('dialog');
  panel.id = 'desktopSetup';
  panel.setAttribute('aria-labelledby', 'desktopTitle');
  panel.style.cssText = 'background:var(--card,#fffaf3);color:inherit;border:1px solid var(--border);border-radius:16px;padding:26px;width:min(520px,85vw);line-height:1.55';
  panel.innerHTML = `
    <h2 id="desktopTitle">Cowriter Studio</h2>
    <p>A question-first writing environment for scientific manuscripts.</p>
    <p><button class="primary" data-action="demo">Explore the example manuscript</button></p>
    <p><button data-action="folder">Open a LaTeX project…</button>
       <button data-action="notebook">Convert a notebook…</button></p>
    <details><summary>Installation &amp; Setup</summary>
      <p>Editor, parser, bibliography and notebook conversion are ready offline.</p>
      <strong>PDF compilation</strong>
      <p id="pdfReady"></p>
      <p>Editing works without TeX. For isolated builds use Linux with bubblewrap and
      <a target="_blank" rel="noopener" href="https://tug.org/texlive/">TeX Live</a>.
      Windows can detect <a target="_blank" rel="noopener" href="https://miktex.org/download">MiKTeX</a>
      but lacks the Linux sandbox.</p>
      <button data-action="compiler">Choose trusted pdfLaTeX bin folder…</button>
      <button data-action="inspect">Check again</button>
      <pre style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
      <strong>AI assistance · optional</strong>
      <p>Use a local model or a university endpoint. Cloud providers may receive manuscript text and charge for usage.</p>
      <button data-action="models">Models &amp; Activity</button>
      <p><label>Updates <select><option value="manual">Manual</option><option value="auto">At startup</option><option value="off">Disabled</option></select></label>
      <button data-action="check">Check now</button></p>
      <button data-action="reset">Reset example…</button>
    </details>
    <p role="status"></p><button data-action="continue">Continue writing</button>`;
  document.body.append(panel);
  const find = selector => panel.querySelector(selector);
  const status = find('[role=status]');
  const call = async action => {
    const response = await fetch('/desktop/' + action, {method:'POST'});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Please try again.');
    return result;
  };
  async function inspect() {
    find('#pdfReady').textContent = 'Checking tools…';
    const {tools, sandbox, detail} = await call('inspect');
    find('#pdfReady').textContent = tools.pdflatex && sandbox ? 'pdfLaTeX and sandbox detected' : 'Optional setup · ' + (sandbox ? 'Install pdfLaTeX.' : detail);
    find('pre').textContent = Object.entries(tools).filter(([,path]) => path).map(([name,path]) => name + ' · ' + path).join('\n');
  }
  const settings = document.createElement('button');
  settings.textContent = 'Setup';
  settings.title = 'Installation & Setup (Ctrl+,)';
  document.querySelector('#projectSelectBtn').after(settings);
  settings.onclick = () => { find('details').open = true; panel.showModal(); inspect(); };
  find('select').onchange = async event => {
    await call(event.target.value);
    find('[data-action=check]').disabled = event.target.value === 'off';
  };
  async function act(action) {
    if (action === 'inspect') return inspect();
    if (action === 'check') {
      const result = await call(action);
      status.textContent = result.message;
      if (result.available) {
        const link = document.createElement('a');
        link.href = 'https://github.com/daveabiy/cowriter/releases/latest';
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = ' View release notes';
        status.append(link);
      }
      return;
    }
    if (action === 'compiler') {
      if ((await call(action)).path) status.textContent = 'Reopen Cowriter to use this folder.';
      return;
    }
    let path;
    if (action === 'folder') {
      path = (await call(action)).path;
      if (!path) return;
    }
    if (action === 'reset') {
      if (!confirm('Save your changes first. Archive the example folder and restore the original?')) return;
      await call(action);
    }
    await call('ready');
    panel.close();
    if (path) await submitLocalProject(path);
    if (action === 'demo' || action === 'reset') await loadDemoProject();
    if (action === 'notebook') await openProjectModal();
    if (action === 'models') openPartnerTool('log');
  }
  panel.onclick = event => {
    const action = event.target.dataset.action;
    if (action) act(action).catch(error => status.textContent = error.message);
  };
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented) return;
    if (event.key === 'F11') { event.preventDefault(); call('fullscreen'); }
    if (event.ctrlKey && [',','o'].includes(event.key)) {
      event.preventDefault();
      if (event.key === ',') settings.click();
      else act('folder').catch(error => showToast(error.message));
    }
  });
  call('status').then(({first, version, updates}) => {
    find('select').value = updates;
    find('[data-action=check]').disabled = updates === 'off';
    status.textContent = 'Cowriter Studio ' + version;
    if (first) { panel.showModal(); inspect(); }
    if (updates === 'auto') act('check').then(() => {
      if (status.querySelector('a')) settings.textContent = 'Update available';
    });
  });
})();
