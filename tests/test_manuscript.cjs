/* Source-preserving reading projection and PDF request regressions, without a browser. */
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const html = fs.readFileSync(__dirname + '/../cowriter/index.html', 'utf8');
const script = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]).join('\n');
new vm.Script(script);
const nodes = new Map();
const context = {
  console, window: {addEventListener() {}},
  document: {getElementById: id => {
    if (!nodes.has(id)) nodes.set(id, {hidden:true, value:'', focus() {}});
    return nodes.get(id);
  }},
  showToast() {}, renderInspector() {}, setInspector() {}, sourcePaneVisible() { return false; },
  _buildPdfSectionTabs() { return ''; },
  escapeHtml: s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),
};
vm.createContext(context);
vm.runInContext(`
  let manuscriptFiles = {}, currentFile = 'main.tex', fileCitations = {}, KATEX_MACROS = {};
  let titleEdit = null, draftContent = '', allBlocks = [], pdfRequestSerial = 0;
  let pdfScope = 'chapter', lastPdfResult = null, pdfErrorDiagnosis = null, pdfHighlightMode = 'none';
  let activeSentIdx = null, readerFile = '', readerQueue = [], readerIndex = -1;
  const draftHistory = new Map();
  function getActiveBlock() { return allBlocks[0]; }
  function getEffectiveCurrentTex() { return draftContent; }
  function onEditorInput(value) { draftContent = value; }
`, context);
vm.runInContext(script.slice(script.indexOf('  function latexCommands('), script.indexOf('  function setPartnerSubTab(')), context);
vm.runInContext(script.slice(script.indexOf('  function renderSectionHeadings('), script.indexOf('  function renderAll(')), context);
vm.runInContext(script.slice(script.indexOf('  function splitLatexIntoSentences('), script.indexOf('  function onSentenceClick(')), context);
vm.runInContext(script.slice(script.indexOf('  function getQuestionScope('), script.indexOf('  function getScopeBadgeHtml(')), context);
vm.runInContext(script.slice(script.indexOf('  async function compileLatex('), script.indexOf('  // ============================================================================', script.indexOf('  async function compileLatex('))), context);
vm.runInContext(script.slice(script.indexOf('  function renderPdfStatusHtml('), script.indexOf('  async function requestPdfErrorDiagnosis(')), context);

const source = String.raw`% \title{Not a title}
\documentclass{article}\title % keep this comment
{A \textbf{nested {title}}\\A Worked Example}\author{}\date{}
\begin{document}
\maketitle
\begin{abstract}A complete paragraph.\end{abstract}
\unknown{recover me}
\end{document}`;
const title = context.latexCommands(source).find(c => c.name === 'title');
assert.equal(title.value, String.raw`A \textbf{nested {title}}\\A Worked Example`);
context.source = source;
vm.runInContext("draftContent = source; allBlocks = [{id:'root::1', file:'main.tex', content:source, content_hash:'v1'}];", context);
context.editTitle();
const exactTitle = nodes.get('titleEditor').value;
assert.equal(exactTitle, source.slice(title.start, title.end));
context.onTitleInput(exactTitle.replace('Worked Example', 'My First Draft'));
assert.equal(vm.runInContext('draftContent', context), source.replace('Worked Example', 'My First Draft'));
assert.equal(vm.runInContext("draftHistory.get('root::1')[0]", context), source);
const rendered = context.latexToReadableHtml(source);
assert.match(rendered, /class="document-title"/);
assert.match(rendered, /class="subtitle"/);
assert.match(rendered, /<h2>Abstract<\/h2>/);
assert.match(rendered, /Document setup/);
assert.match(rendered, /source-fallback.*\\unknown/);
assert.doesNotMatch(rendered, /class="manuscript-author"/);
assert.ok(context.latexToReadableHtml('Kept% comment\nnext').includes('Kept'), 'inline comments must not eat preceding prose');
const sameLineSetup = context.latexToReadableHtml(String.raw`\documentclass{article}\newcommand{\thing}{setup only}\title{Visible}\begin{document}Readable.\end{document}`);
assert.ok(!sameLineSetup.split('<details')[0].includes('setup only'), 'macro definitions must not leak into title prose');
assert.equal(context.latexCommands(String.raw`\begin{verbatim}\title{example}\end{verbatim}`).filter(c => c.name === 'title').length, 0);
const equation = String.raw`\begin{equation}x=1 \label{eq:x}% retained
\end{equation}`;
assert.ok(context.latexToReadableHtml(equation).includes(context.escapeHtml(equation)), 'disclosure preserves exact equation, labels and comments');
const reviewed = String.raw`\title{Title}\begin{document}First claim. Second claim.\end{document}`;
const sentences = context.splitLatexIntoSentences(reviewed);
const question = {target_quote:'Second claim.', question:'What supports this claim?'};
const anchor = context.matchQuestionToSentenceIdx(question, sentences);
const anchored = context.renderInteractiveProseHtml(reviewed, {index:0, kind:'paragraph', questions:[question]});
assert.ok(anchored.includes(`data-reader-sentence="${anchor}"`));
assert.match(anchored, new RegExp(`id="prose_sent_${anchor}"[^>]*>[\\s\\S]*?Second claim`));

const spaced = 'First claim. Second sentence.\n \nNext paragraph.';
const latexSource = String.raw`\textbf{Text} \cite[see]{author:key} \ref{fig:setup} $E = mc^2$ \% % <literal>`;
const coloredSource = context.highlightLatexSource(latexSource);
assert.match(coloredSource, /class="latex-command">\\textbf<\/span>\{Text\}/);
assert.match(coloredSource, /class="latex-key">author:key<\/span>/);
assert.match(coloredSource, /class="latex-key">fig:setup<\/span>/);
assert.match(coloredSource, /class="latex-math">\$E = mc\^2\$<\/span>/);
assert.match(coloredSource, /class="latex-command">\\%<\/span> <span class="latex-comment">% &lt;literal&gt;<\/span>/);
const spacedBlock = {index:0, kind:'paragraph', questions:[]};
for (const interactive of [true, false]) {
  const projection = context.renderInteractiveProseHtml(spaced, spacedBlock, interactive);
  assert.deepEqual([...projection.matchAll(/class="prose-opening">([^<]+)/g)].map(match => match[1]), ['First', 'Next']);
  assert.equal((projection.match(/class="prose-paragraph-gap"/g) || []).length, 1);
  assert.match(projection, /Second sentence\./);
}

const demo = fs.readFileSync(__dirname + '/../demo/ch2_Body/main.tex', 'utf8');
const demoTable = demo.slice(demo.indexOf('\\begin{table}'), demo.indexOf('\\end{table}') + '\\end{table}'.length);
const tableHtml = context.latexToReadableHtml(demoTable);
assert.equal((tableHtml.match(/<tr>/g) || []).length, 4);
assert.equal((tableHtml.match(/<td /g) || []).length, 12);
assert.match(tableHtml, /<caption>Interior samples/);
assert.match(tableHtml, /\$10\/3\$/);
assert.ok(tableHtml.includes(context.escapeHtml(demoTable)), 'exact table source is retained');
const escapedTable = String.raw`\begin{tabular}{|l|p{3cm}|r|}
R\&D & \textbf{A {nested} label} & $x+\begin{array}{c}1\\2\end{array}$ \\
Empty & & $3$ \\
\end{tabular}`;
const escapedHtml = context.latexToReadableHtml(escapedTable);
assert.equal((escapedHtml.match(/<td /g) || []).length, 6);
assert.match(escapedHtml, /R&amp;D/);
assert.match(escapedHtml, /paragraph-cell/);
assert.match(escapedHtml, /border-left:1px solid/);
for (const supported of [String.raw`\begin{tabular}{cc}\multicolumn{2}{c}{Merged}\\\end{tabular}`, String.raw`\begin{tabularx}{\linewidth}{XX}A&B\\\end{tabularx}`]) assert.match(context.latexToReadableHtml(supported), /<td /);
for (const unsupported of [
  String.raw`\begin{tabular}{cc}Only one cell\\\end{tabular}`,
  String.raw`\begin{tabular}{cc}Unclosed & {group\\\end{tabular}`,
  String.raw`\begin{table}\begin{tabular}{c}One\\\end{tabular}`,
]) {
  const result = context.latexToReadableHtml(unsupported);
  assert.match(result, /This table needs source or PDF view/);
  assert.ok(result.includes(context.escapeHtml(unsupported)));
  assert.doesNotMatch(result, /<td /);
}
const mixedSource = `A first claim.\n\n${demoTable}\n\nThe final claim.`;
const mixedQuestion = {question:'Why?',target_quote:'The final claim.'};
const finalIndex = context.matchQuestionToSentenceIdx(mixedQuestion, context.splitLatexIntoSentences(mixedSource));
const mixedHtml = context.renderInteractiveProseHtml(mixedSource, {kind:'paragraph',index:0,questions:[mixedQuestion]});
assert.equal((mixedHtml.match(/<table /g) || []).length, 1);
assert.match(mixedHtml, new RegExp(`id="prose_sent_${finalIndex}"[^>]*>[\\s\\S]*?The final claim`));
assert.ok(context.blockContainsKind({kind:'paragraph',content:mixedSource}, 'table'));
assert.ok(!context.blockContainsKind({kind:'paragraph',content:'% \\begin{table}'}, 'table'));
console.log('PASS real table cells, caption, nested math, escaped delimiters, fallback and stable mixed-passage anchors');

const figureTex = String.raw`\begin{figure}\begin{tabular}{c}\includegraphics{plot.png}\end{tabular}\caption{A nested layout.}\end{figure}`;
const figureHtml = context.latexToReadableHtml(figureTex, true, 'other/main.tex');
assert.match(figureHtml, /class="manuscript-figure"/);
assert.match(figureHtml, /data-figure-file="other\/main.tex"/);
assert.ok(figureHtml.includes(context.escapeHtml(figureTex)));
assert.doesNotMatch(figureHtml, /[\uE004-\uE007]/);
const figureParagraph = `First claim.\n\n${figureTex}\n\nThe final claim.`;
const figureIndex = context.matchQuestionToSentenceIdx(mixedQuestion, context.splitLatexIntoSentences(figureParagraph));
const groupedFigureHtml = context.renderInteractiveProseHtml(figureParagraph, {file:'other/main.tex',kind:'paragraph',index:0,questions:[mixedQuestion]});
assert.equal((groupedFigureHtml.match(/<figure /g) || []).length,1);
assert.match(groupedFigureHtml, new RegExp(`id="prose_sent_${figureIndex}"[^>]*>[\\s\\S]*?The final claim`));
console.log('PASS inline and grouped figure projection, source identity and captions');
assert.deepEqual(Array.from(context.figurePanelDescriptions(String.raw`\subfloat[Spider-hair sample]{\includegraphics{a}}\subfloat[Human tooth sample]{\includegraphics{b}}`)),
  ['Spider-hair sample','Human tooth sample']);

const anchoredQuestion = {scope:'local',target_quote:'A stable target'};
assert.equal(context.exactQuestionSentence(anchoredQuestion,['Inserted sentence.','A stable target remains.']),1);
assert.equal(context.exactQuestionSentence(anchoredQuestion,['A stable target.','A stable target.']),null);
assert.equal(context.exactQuestionSentence(anchoredQuestion,['A changed target.']),null);
assert.equal(context.exactQuestionSentence({...anchoredQuestion,scope:'thesis'},['A stable target.']),null);
const exampleSentence = 'The stepping stones let you move through the manuscript and see review progress.';
assert.equal(context.demoQuestionSentence({file:'ch2_Body/main.tex'},[exampleSentence]),0);
assert.equal(context.demoQuestionSentence({file:'other.tex'},[exampleSentence]),-1);
assert.equal(context.demoQuestionSentence({file:'ch2_Body/main.tex',removed_questions:[{category:'Example question'}]},[exampleSentence]),-1);
console.log('PASS quote-based anchors survive insertion and reject ambiguous, missing and thesis-wide targets');

(async () => {
  const pending = [];
  context.fetch = (_url, options) => new Promise(resolve => pending.push({resolve, body:JSON.parse(options.body)}));
  const first = context.compileLatex('section');
  const second = context.compileLatex('chapter');
  assert.equal(pending[0].body.file, 'main.tex');
  pending[1].resolve({ok:true,json:async () => ({success:true,file:'main.tex',mode:'chapter',pdf_url:'/new.pdf'})});
  await second;
  pending[0].resolve({ok:true,json:async () => ({success:true,file:'main.tex',mode:'section',pdf_url:'/old.pdf'})});
  await first;
  assert.equal(vm.runInContext('lastPdfResult.pdf_url', context), '/new.pdf');
  assert.ok(!context.renderPdfStatusHtml().includes('Earlier output:'));
  vm.runInContext("currentFile = 'other/main.tex'", context);
  assert.ok(context.renderPdfStatusHtml().includes('Earlier output:'));
  vm.runInContext("currentFile = 'main.tex'; pdfScope = 'section'", context);
  assert.ok(context.renderPdfStatusHtml().includes('Earlier output:'));
  context.fetch = async () => { throw new Error('Compiler unavailable'); };
  await context.compileLatex('snippet');
  assert.equal(vm.runInContext('lastPdfResult.pdf_url', context), null);
  assert.equal(vm.runInContext('lastPdfResult.error_info.message', context), 'Compiler unavailable');
  console.log('PASS title span preservation, source fallback, equation disclosure, stale PDF requests and errors');
})().catch(error => { console.error(error); process.exitCode = 1; });
