/* Optional real-browser regressions. Requires playwright; no live server/model calls. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const hash = text => crypto.createHash('sha1').update(text.trim()).digest('hex').slice(0,10);
const file = 'chapter_test/sections/test.tex';
const block = (index, content, status = 'unreviewed') => ({id:`${file}::block_${index}`,index,file,content,content_hash:hash(content),
  start_line:index*3+1,end_line:index*3+1,kind:'paragraph',status,comment:'',prof_comment:'',todos:[],citations:[],labels:[],refs:[],
  questions:[{id:`q${index}`,question:`Why does paragraph ${index+1} matter?`,answer:'',answer_revision:0,scope:'local',category:'Reader'}],
  removed_questions:[],chat_history:[],grammar_suggestions:[]});
const blocks = [block(0,'The first paragraph explains phase retrieval.','verified'),block(1,'The second paragraph explains absorption.')];
const calls = [], errors = [];
let questionRelease = null, lookupRelease = null, delayLookup = false, logRelease = null;
let failSave = false;
let figureReply = 'missing';
let onLogStarted;
const logStarted = new Promise(resolve => onLogStarted = resolve);
const server = http.createServer((req,res) => {
  const filename = req.url === '/' ? 'index.html' : req.url.slice(1).split('?')[0];
  if (!['index.html','calm.js','calm.css'].includes(filename)) {res.writeHead(404);res.end();return;}
  res.setHeader('Content-Type', filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html');
  res.end(fs.readFileSync(path.join(__dirname, '..', 'cowriter', filename)));
});
async function main() {
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const browser = await chromium.launch({headless:true,args:['--no-sandbox']});
  const context = await browser.newContext({viewport:{width:1600,height:1100}});
  await context.route('**/api/**', async route => {
    const url = new URL(route.request().url()), body = route.request().postDataJSON?.bind(route.request());
    calls.push(url.pathname);
    let data = {};
    if (url.pathname === '/api/structure') data = {repository_id:'isolated-browser-test',chapters:[{id:'chapter_test',files:[file]}]};
    else if (url.pathname === '/api/llm_status') data = {online:true,available_models:['fixture'],config:{model:'fixture'}};
    else if (url.pathname === '/api/llm_diagnostics' && route.request().method() === 'GET') data = {calls:[],quality_mode:'fast'};
    else if (url.pathname === '/api/file') {
      if (delayLookup) {delayLookup = false;await new Promise(resolve => lookupRelease = resolve);}
      data = {blocks:structuredClone(blocks),citations:{}};
    } else if (url.pathname === '/api/llm_questions') {
      await new Promise(resolve => questionRelease = resolve);
      data = {questions:structuredClone(blocks[0].questions),new_question_ids:[],source_hash:blocks[0].content_hash};
    } else if (url.pathname === '/api/voice/transcribe') data = {text:'A deliberately rough spoken answer.'};
    else if (url.pathname === '/api/save_block') {
      const input = body(), b = blocks.find(b => b.id === input.block_id);
      assert.equal(input.expected_source_hash, b.content_hash);
      if (failSave) data = {ok:false,error:'Fixture save refused'};
      else { b.content = input.content; b.content_hash = hash(input.content); b.status = input.status; data = {ok:true}; }
    }
    else if (url.pathname === '/api/save_question_answer') {
      const input = body(), b = blocks[input.block_index], q = b.questions.find(q => q.id === input.question_id);
      assert.equal(input.expected_source_hash,b.content_hash); assert.equal(input.expected_revision,q.answer_revision);
      q.answer = input.answer; q.answer_revision++;
      data = {ok:true,updated_revision:q.answer_revision,questions:b.questions};
    } else if (url.pathname === '/api/figure_preview') {
      if (figureReply === 'missing') {
        await route.fulfill({status:404,contentType:'text/html',body:'<!DOCTYPE html><h1>Unknown endpoint</h1>'});
        return;
      }
      assert.equal(body().file,file);
      data = {ok:true,preview_url:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6vWQAAAAASUVORK5CYII='};
    } else if (url.pathname === '/api/compile') data = {success:false,file,mode:'section',log:'Fixture compile issue',error_info:{message:'Fixture error'}};
    else if (url.pathname === '/api/qa_log') {await new Promise(resolve => {logRelease = resolve;onLogStarted();}); data = {markdown:'Late log'};}
    else if (url.pathname === '/api/chapter_overview') data = {sections:[{blocks}]};
    else if (url.pathname === '/api/daily_progress') data = {count:0,goal:5};
    else if (url.pathname.includes('llm_')) throw new Error('Unexpected inference: '+url.pathname);
    await route.fulfill({json:data});
  });
  const page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  page.on('dialog', dialog => dialog.accept());
  await page.addInitScript(() => {
    window.__micRequests = 0;
    Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async () => {window.__micRequests++;return {getTracks:() => [{stop(){}}]};}}});
    window.MediaRecorder = class {
      constructor(){this.state='inactive';this.mimeType='audio/webm';}
      start(){this.state='recording';}
      stop(){this.state='inactive';this.ondataavailable?.({data:new Blob(['mock audio'])});queueMicrotask(() => this.onstop?.());}
    };
  });
  const url = `http://127.0.0.1:${server.address().port}/`;
  try {
    await page.goto(url);
    await page.waitForFunction(() => typeof getActiveBlock === 'function' && getActiveBlock());
    await page.evaluate(() => {partnerSubTab='interview';setInspector('partner');});
    await page.locator('#q_ans_q0').waitFor();
    assert.equal(await page.locator('#calmReminders').isChecked(),false);
    assert.equal(await page.locator('#calmPercent').textContent(),'50%');
    assert.equal(calls.filter(p => p.includes('llm_') && p !== '/api/llm_status').length,0);
    console.log('PASS idle UI: no inference/audio; review ring and opt-in defaults');

    await page.evaluate(() => {runPartnerQuestions();runPartnerQuestions();});
    await page.waitForFunction(() => RefinerUX.debug().tasks.get('questions:' + getActiveBlock().id)?.running);
    await page.locator('#q_ans_q0').fill('Keep typing through background work.');
    await page.locator('#q_ans_q0').evaluate(el => {el.focus();el.setSelectionRange(5,5);});
    questionRelease();
    await page.waitForFunction(() => !RefinerUX.debug().tasks.get('questions:' + getActiveBlock().id)?.running);
    assert.equal(await page.locator('#q_ans_q0').inputValue(),'Keep typing through background work.');
    assert.equal(await page.locator('#q_ans_q0').evaluate(el => el.selectionStart),5);
    assert.equal(calls.filter(p => p === '/api/llm_questions').length,1);
    console.log('PASS duplicate task guard and answer caret retained');

    await page.locator('.calm-mic-btn').first().click();
    await page.waitForFunction(() => Boolean(RefinerUX.debug().recording));
    // Upload while recording is rejected before transcription and does not lose the mic session.
    await page.evaluate(() => RefinerUX.transcribeAnswer(new Blob(['upload']),{}));
    assert.equal(calls.filter(p => p === '/api/voice/transcribe').length,0);
    await page.evaluate(() => stepBlock(1));
    await page.locator('#q_ans_q1').waitFor();
    await page.getByRole('button',{name:'Stop & transcribe',exact:true}).click();
    await page.locator('#calmTranscriptText').waitFor();
    assert.equal(await page.locator('#q_ans_q1').inputValue(),'');
    delayLookup = true;
    const append = page.evaluate(() => {RefinerUX.applyTranscript('append');RefinerUX.applyTranscript('append');});
    await append;
    await page.waitForFunction(() => document.querySelector('[data-transcript=append]').disabled);
    lookupRelease();
    await page.locator('#calmTranscript').waitFor({state:'hidden'});
    const draft = await page.evaluate(() => Object.values(RefinerUX.debug().saved.drafts).find(d => d.ctx.question==='q0').text);
    assert.equal(draft.split('A deliberately rough spoken answer.').length-1,1);
    assert.equal(await page.locator('#q_ans_q1').inputValue(),'');
    assert.equal(blocks[0].content,'The first paragraph explains phase retrieval.');
    console.log('PASS captured mic destination and single Append; thesis untouched');

    await page.evaluate(() => RefinerUX.transcribeAnswer(new Blob(['upload']),{file:getActiveBlock().file,block:getActiveBlock().id,index:1,hash:getActiveBlock().content_hash,question:'q1',revision:0,questionText:'Q2',startedAnswer:''}));
    delayLookup = true;
    await page.evaluate(() => {void RefinerUX.applyTranscript('append');});
    await page.waitForFunction(() => document.querySelector('[data-transcript=append]').disabled);
    await page.evaluate(() => RefinerUX.applyTranscript('discard'));
    lookupRelease();
    await page.locator('#calmTranscript').waitFor({state:'hidden'});
    assert.equal(await page.locator('#q_ans_q1').inputValue(),'');
    console.log('PASS Discard cancels an in-flight transcript application');

    await page.evaluate(() => {partnerSubTab='log';void renderInspector();});
    await logStarted;
    await page.evaluate(() => {partnerSubTab='interview';void renderInspector();});
    await page.locator('#q_ans_q1').waitFor();
    assert.ok(logRelease,'Log request started'); logRelease();
    await page.evaluate(() => new Promise(requestAnimationFrame));
    assert.equal(await page.locator('#q_ans_q1').count(),1);
    console.log('PASS late Log response cannot replace Interview');

    await page.evaluate(() => compileLatex('section'));
    assert.equal(calls.filter(p => p === '/api/llm_diagnose_compile_error').length,0);
    await page.evaluate(() => {openLatexFixInPartner();});
    assert.equal(calls.filter(p => p === '/api/llm_diagnose_compile_error').length,0);
    console.log('PASS compile failure and opening Fix panel do not invoke AI');

    await page.evaluate(() => {partnerSubTab='interview';stepBlock(-1);});
    await page.locator('#q_ans_q0').waitFor();
    const revisionBeforeSave = blocks[0].questions[0].answer_revision;
    await page.evaluate(() => saveQuestionAnswer('q0'));
    assert.equal(blocks[0].questions[0].answer,draft);
    assert.equal(blocks[0].questions[0].answer_revision,revisionBeforeSave+1);
    await page.locator('#q_ans_q0').fill('Recovery must survive reloading.');
    await page.evaluate(() => RefinerUX.flushPersistence());
    await page.reload();
    await page.waitForFunction(() => Boolean(getActiveBlock()));
    await page.evaluate(() => {partnerSubTab='interview';setInspector('partner');});
    await page.locator('#q_ans_q0').waitFor();
    assert.equal(await page.locator('#q_ans_q0').inputValue(),'Recovery must survive reloading.');
    assert.equal(await page.locator('#calmResume').isVisible(),true);
    console.log('PASS revision-checked answer save and reload recovery');

    const second = await context.newPage();
    await second.goto(url);await second.waitForFunction(() => Boolean(getActiveBlock()));
    await second.evaluate(() => {partnerSubTab='interview';setInspector('partner');});
    await second.locator('#q_ans_q0').fill('Independent second tab draft.');
    await second.evaluate(() => RefinerUX.flushPersistence());
    await page.locator('#q_ans_q0').fill('Independent first tab draft.');
    await page.evaluate(() => RefinerUX.flushPersistence());
    const copies = await page.evaluate(() => new Promise(resolve => {
      const request = indexedDB.open('thesis-refiner-calm',1);
      request.onsuccess = () => {const db=request.result,read=db.transaction('workspace').objectStore('workspace').getAll();read.onsuccess=()=>{resolve(read.result);db.close();};};
    }));
    const texts = copies.flatMap(s => Object.values(s.drafts).map(d => d.text));
    assert.ok(texts.includes('Independent second tab draft.'));assert.ok(texts.includes('Independent first tab draft.'));
    await second.close();
    console.log('PASS independent tabs cannot overwrite each other’s recovery');

    await page.locator('#calmPreferences > summary').click();
    await page.locator('#calmReminders').check();
    await page.evaluate(() => RefinerUX.tickReminder(Date.now()+31*60000));
    assert.equal(await page.locator('#calmReminder').isVisible(),true);
    await page.locator('#calmSnooze').click();
    assert.equal(await page.locator('#calmReminder').isVisible(),false);
    assert.equal(await page.locator('#calmDesktopStatus').textContent(),'Desktop alerts off. In-app reminders work while this page is open.');
    assert.deepEqual(errors,[]);
    console.log('PASS opt-in inactivity reminder, snooze, no notification permission on load');
    await page.evaluate(() => {
      document.getElementById('calmPreferences').open = false;
      setMode('edit');
      onEditorInput(String.raw`An explanation. \begin{equation}x=1 \label{eq:test}\end{equation} Another sentence.`);
    });
    const source = page.locator('#proseContainer details').filter({has:page.getByText('Show LaTeX',{exact:true})});
    await source.locator('summary').click();
    assert.ok(await source.getAttribute('open') !== null);
    assert.ok((await source.locator('pre').textContent()).includes('\\label{eq:test}'));
    await page.locator('#latexEditor').evaluate(el => {el.focus();el.setSelectionRange(2,7);});
    const position = () => page.evaluate(() => ({
      width:document.getElementById('proseContainer').getBoundingClientRect().width,
      scroll:document.querySelector('.focus-pane').scrollTop,
      selection:[latexEditor.selectionStart,latexEditor.selectionEnd]
    }));
    const originalPosition = await position();
    await page.keyboard.press('Alt+z');
    await page.keyboard.press('Alt+z');
    assert.deepEqual(await position(), originalPosition);
    assert.deepEqual(errors,[]);
    console.log('PASS equation source disclosure and panel restoration/caret preservation');

    await page.getByRole('button',{name:'LaTeX Source',exact:true}).click();
    await page.locator('#sourceEditor').waitFor({state:'visible'});
    const sourceIndex = await page.evaluate(() => getActiveBlock().index);
    const sourceBefore = await page.locator('#sourceEditor').inputValue();
    const changed = sourceBefore + '\n% Exact source draft & preserved spacing  ';
    await page.locator('#sourceEditor').fill(changed);
    await page.locator('#sourceEditor').evaluate(el => {el.focus();el.setSelectionRange(4,9);});
    assert.equal(await page.locator('#latexEditor').count(),0);
    assert.equal(await page.locator('#sourceSaveStatus').textContent(),'Unsaved draft');
    for (const palette of ['white','black','forest','midnight','parchment','continuity']) {
      await page.evaluate(value => setFocusTheme(value), palette);
      assert.equal(await page.locator('body').getAttribute('data-focus-theme'),palette);
      assert.equal(await page.locator('#sourceEditor').inputValue(),changed);
      assert.deepEqual(await page.locator('#sourceEditor').evaluate(el => [el.selectionStart,el.selectionEnd]),[4,9]);
    }
    await page.keyboard.press('Alt+z');
    assert.equal(await page.locator('#inspectorPane').isVisible(),false);
    await page.keyboard.press('Alt+z');
    assert.equal(await page.locator('#sourceEditor').isVisible(),true);
    assert.deepEqual(await page.locator('#sourceEditor').evaluate(el => [el.selectionStart,el.selectionEnd]),[4,9]);
    const inferenceBefore = calls.filter(p => p.startsWith('/api/llm_') && p !== '/api/llm_status').length;
    await page.locator('#navReview').click();
    await page.locator('#partnerChatInput').fill('Keep this discussion draft.');
    await page.locator('#navContext').click();
    assert.equal(await page.locator('#inspectorHeading').textContent(),'Context');
    assert.equal(await page.locator('#toolsBtn').getAttribute('aria-current'),null);
    await page.locator('#navReview').click();
    assert.equal(await page.locator('#partnerChatInput').inputValue(),'Keep this discussion draft.');
    assert.equal(calls.filter(p => p.startsWith('/api/llm_') && p !== '/api/llm_status').length,inferenceBefore);
    await page.evaluate(() => setInspector('source'));
    assert.equal(await page.locator('#sourceEditor').inputValue(),changed);
    await page.evaluate(() => {const delta = activePos === 0 ? 1 : -1; stepBlock(delta); stepBlock(-delta);});
    assert.equal(await page.locator('#sourceEditor').inputValue(),changed);
    failSave = true;
    assert.equal(await page.evaluate(() => saveCurrentBlock('unreviewed')),false);
    assert.match(await page.locator('#sourceSaveStatus').textContent(),/Save failed/);
    assert.equal(await page.locator('#sourceEditor').inputValue(),changed);
    failSave = false;
    assert.equal(await page.evaluate(() => saveCurrentBlock('unreviewed')),true);
    assert.equal(blocks[sourceIndex].content,changed);
    await page.evaluate(() => undoDraftEdit());
    assert.equal(blocks[sourceIndex].content,changed, 'reopening source starts a new edit checkpoint, not a divergent draft');
    await page.locator('#sourceEditor').fill(changed + '\nSecond edit.');
    await page.evaluate(() => undoDraftEdit());
    assert.equal(blocks[sourceIndex].content,sourceBefore, 'Undo restores the prior shared editing session exactly');
    await page.evaluate(() => setFocusTheme('parchment'));
    await page.reload();
    await page.waitForFunction(() => getActiveBlock());
    assert.equal(await page.locator('body').getAttribute('data-focus-theme'),'parchment');
    console.log('PASS source draft identity, explicit save failure, shared Undo, palettes and primary AI navigation');

    await page.getByText('Workspace View',{exact:true}).click();
    assert.ok(await page.locator('.workspace-options').getAttribute('open') !== null);
    await page.locator('#navNotes').click();
    assert.equal(await page.locator('.workspace-options').getAttribute('open'),null);
    await page.getByText('Tools',{exact:true}).click();
    await page.locator('#navSource').click();
    assert.equal(await page.locator('#toolsMenu').getAttribute('open'),null);
    await page.locator('#navNotes').click();
    await page.locator('#userCommentInput').fill('Note attached to this passage.');
    await page.locator('#navReview').click();
    await page.locator('#navNotes').click();
    assert.equal(await page.locator('#userCommentInput').inputValue(),'Note attached to this passage.');
    await page.evaluate(() => {const delta=activePos===0?1:-1;stepBlock(delta);});
    assert.notEqual(await page.locator('#userCommentInput').inputValue(),'Note attached to this passage.');
    console.log('PASS outside-click menus and passage-linked Notes action');

    await page.evaluate(() => {
      const base = allBlocks[0];
      allBlocks = [
        {...base,id:'table',index:0,kind:'table',status:'verified',questions:[],
          content:String.raw`\begin{table}\caption{Sample table}\begin{tabular}{cr}Sample & Value\\2 & $3$\\\end{tabular}\end{table}`},
        {...base,id:'figure',index:1,kind:'figure',status:'needs_work',questions:[],
          content:String.raw`\begin{figure}\caption{Sample figure}\end{figure}`},
      ];
      setFilter('table');
    });
    assert.equal(await page.locator('#steppingStones button').count(),1);
    assert.equal(await page.locator('#steppingStones button').textContent(),'T✓');
    assert.match(await page.locator('#steppingStones button').getAttribute('aria-label'),/^Table:/);
    assert.equal(await page.locator('#proseContainer table tr').count(),2);
    await page.evaluate(() => setFilter('figure'));
    assert.equal(await page.locator('#steppingStones button').textContent(),'F!');
    await page.evaluate(() => closeInspector());
    await page.waitForFunction(() => document.querySelector('#proseContainer .figure-visual')?.textContent.includes('Restart Cowriter'));
    assert.doesNotMatch(await page.locator('#proseContainer .figure-visual').textContent(),/Unexpected token|DOCTYPE/);
    figureReply = 'image';
    await page.locator('#proseContainer').getByRole('button',{name:'Refresh preview',exact:true}).click();
    await page.waitForFunction(() => document.querySelector('#proseContainer .figure-visual img')?.naturalWidth > 0);
    assert.ok(await page.evaluate(() => {
      const figure = document.querySelector('#proseContainer figure');
      return figure.querySelector('figcaption').getBoundingClientRect().right <= figure.querySelector('img').getBoundingClientRect().left;
    }));
    console.log('PASS stale-backend HTML error, successful preview retry and left caption');
    await page.evaluate(() => {allBlocks = allBlocks.slice(1); setFilter('table');});
    assert.equal(await page.locator('#steppingStones button').count(),0);
    assert.match(await page.locator('#activeBody').textContent(),/No blocks/);
    assert.ok(await page.locator('.active-footer').getByRole('button',{name:'Save',exact:true}).isDisabled());
    await page.evaluate(() => setFilter('all'));
    console.log('PASS distinct T/F, separate review status and honest empty table filter');

    await page.setViewportSize({width:700,height:768});
    await page.evaluate(() => setInspector('source'));
    assert.ok(await page.getByRole('button',{name:'Close tool',exact:true}).isVisible());
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
    await page.getByRole('button',{name:'Close tool',exact:true}).click();
    assert.equal(await page.locator('#inspectorPane').isVisible(),false);
    await page.setViewportSize({width:683,height:384});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
    assert.ok(await page.locator('#navReview').isVisible());
    assert.deepEqual(errors,[]);
    console.log('PASS narrow and 200%-equivalent reflow; no browser errors');
    await page.screenshot({path:'/tmp/refiner-ui-test/calm-ui.png',fullPage:true});
    console.log('All calm UI browser regressions passed.');
  } finally {await browser.close();server.close();}
}
main().catch(error => {console.error(error);server.close();process.exitCode=1;});