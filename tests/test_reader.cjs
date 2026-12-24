/* Offline reader tests using a minimal browser double; no network or audio devices. */
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync(__dirname + '/../cowriter/index.html', 'utf8');
const script = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]).join('\n');
new vm.Script(script);
const nodes = new Map();
class AudioDouble {
  constructor() { this.attrs = {}; this.paused = true; }
  set src(value) { this.attrs.src = value; }
  getAttribute(name) { return this.attrs[name]; }
  removeAttribute(name) { delete this.attrs[name]; }
  pause() { this.paused = true; }
  async play() { this.paused = false; }
  load() {}
}
const context = {
  Audio: AudioDouble, AbortController, DOMException, console,
  URL: {createObjectURL: () => 'blob:test', revokeObjectURL() {}},
  document: {
    getElementById(id) { if (!nodes.has(id)) nodes.set(id, {value: '1'}); return nodes.get(id); },
    querySelectorAll: () => [], querySelector: () => null, addEventListener() {}
  },
  window: {addEventListener() {}},
  fetch: async () => ({ok: true, blob: async () => ({audio: true})}),
};
vm.createContext(context);
vm.runInContext(script.slice(0, script.indexOf('  // Shared macros from preamble.tex')), context);
vm.runInContext(`
  let allBlocks = [{index: 0, content: 'First sentence. Second sentence.', kind: 'paragraph'}];
  let filteredIndices = [0], activePos = 0, currentFile = 'section.tex', activeMode = 'view', blockFilter = 'all';
  function getActiveBlock() { return allBlocks[filteredIndices[activePos]]; }
  function getEffectiveCurrentTex(b) { return b.content; }
  function splitLatexIntoSentences(text) { return text.match(/[^.]+\\./g) || [text]; }
  function applyFilter() { syncDraftFromActive(); }
  function syncDraftFromActive() { if (readerIndex >= 0 && !readerNavigating) stopSectionReader(); }
  function renderAll() {}
`, context);
(async () => {
  const clean = context.latexToSpokenProse;
  assert.equal(clean(String.raw`Text $x_y=2$ with \emph{ordinary prose}. \cite{key}`), 'Text with ordinary prose.');
  assert.equal(clean(String.raw`\begin{equation}x_y=2\end{equation}`), '');
  assert.equal(clean(String.raw`\(x_y\)`), '');
  await context.toggleSectionReader();
  assert.equal(vm.runInContext('readerQueue.length', context), 2);
  assert.equal(vm.runInContext('readerAudio.paused', context), false);
  await context.toggleSectionReader();
  assert.equal(vm.runInContext('readerAudio.paused', context), true);
  await context.toggleSectionReader();
  assert.equal(vm.runInContext('readerAudio.paused', context), false);
  vm.runInContext('syncDraftFromActive()', context);
  assert.equal(vm.runInContext('readerQueue.length', context), 0);
  // Stop while synthesis is pending: the stale response must never play.
  let release;
  context.fetch = () => new Promise(resolve => { release = resolve; });
  vm.runInContext('readerBlobCache.clear()', context);
  const pending = context.toggleSectionReader();
  context.stopSectionReader();
  release({ok: true, blob: async () => ({audio: true})});
  await pending;
  assert.equal(vm.runInContext('readerAudio.paused', context), true);
  assert.equal(vm.runInContext('readerQueue.length', context), 0);

  // Starts from the current active block instead of beginning
  vm.runInContext(`
    allBlocks = [
      {index: 0, content: 'Block zero sentence.', kind: 'paragraph'},
      {index: 1, content: 'Block one sentence.', kind: 'paragraph'}
    ];
    filteredIndices = [0, 1];
    activePos = 1;
  `, context);
  context.stopSectionReader();
  await context.toggleSectionReader();
  assert.equal(vm.runInContext('readerIndex', context), 1);
  assert.equal(vm.runInContext('readerQueue[readerIndex].blockIndex', context), 1);
  context.stopSectionReader();

  // Snippet repair must send the active draft rather than calling an undefined helper.
  let repairBody;
  const repairContext = {
    getActiveBlock: () => ({file: 'paper.tex', content: 'original'}),
    getEffectiveCurrentTex: () => 'edited draft',
    renderInspector() {}, currentFile: 'paper.tex',
    setInterval: () => 1, clearInterval() {},
    fetch: async (_url, options) => {
      repairBody = JSON.parse(options.body);
      return {ok: true, json: async () => ({job_id: 'job'})};
    },
  };
  vm.createContext(repairContext);
  const repairCode = script.slice(script.indexOf('  let activeRepairJob = null;'), script.indexOf('  async function cancelIterativeRepair()'));
  vm.runInContext('let lastPdfResult = {mode: "snippet", file: "paper.tex"};\n' + repairCode, repairContext);
  await repairContext.startIterativeRepair();
  assert.equal(repairBody.snippet, 'edited draft');
  assert.equal(repairBody.mode, 'snippet');

  console.log('PASS syntax, prose cleaning, active-block positioning, navigation, stale-audio cancellation');
})().catch(error => { console.error(error); process.exitCode = 1; });