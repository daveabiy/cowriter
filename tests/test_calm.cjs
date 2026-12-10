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
let questionRelease = null, lookupRelease = null, delayLookup = false, logRelease = null, delayLog = true;
let failSave = false, failAnswer = false;
let failTaskSave = false, projectTasks = [];
let figureReply = 'missing';
let onLogStarted;
const logStarted = new Promise(resolve => onLogStarted = resolve);
const server = http.createServer((req,res) => {
  const filename = req.url === '/' ? 'index.html' : req.url.slice(1).split('?')[0];
  if (!['index.html','calm.js','calm.css','writing-planner.js'].includes(filename)) {res.writeHead(404);res.end();return;}
  res.setHeader('Content-Type', filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html');
  res.end(fs.readFileSync(path.join(__dirname, '..', 'cowriter', filename)));
});
async function main() {
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const browser = await chromium.launch({headless:true,args:['--no-sandbox']});
  const context = await browser.newContext({viewport:{width:1600,height:1100},reducedMotion:'reduce'});
  await context.route('**/api/**', async route => {
    const url = new URL(route.request().url()), body = route.request().postDataJSON?.bind(route.request());
    calls.push(url.pathname);
    let data = {};
    if (url.pathname === '/api/structure') data = {repository_id:'isolated-browser-test',chapters:[{id:'chapter_test',files:[file],todo_md:'A read-only chapter checklist.'}]};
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
    else if (url.pathname === '/api/writing_tasks') {
      const input = body(), {action} = input;
      assert.equal(input.project, 'isolated-browser-test');
      const task = projectTasks.find(t => t.id === input.id);
      if (action === 'list') data = {tasks:projectTasks.filter(t => !t.deleted_at)};
      else if (action === 'create') {
        assert.ok(input.title.trim());
        const created = {id:crypto.randomUUID(), revision:0, title:input.title, my_day:input.day,
          important:false, notes:'', steps:[], due:null, passage:null, completed_at:null, deleted_at:null};
        projectTasks.push(created);data = {task:created};
      } else if (action === 'open') {
        const target = blocks.find(b => b.id === task.passage?.block && b.content_hash === task.passage.hash);
        if (!target) {await route.fulfill({status:409,json:{error:'Passage changed — choose where this task belongs.'}});return;}
        data = {passage:task.passage,index:target.index};
      } else {
        if (failTaskSave) {await route.fulfill({status:500,json:{error:'Fixture task write failed. Retry.'}});return;}
        if (input.revision !== task.revision) {await route.fulfill({status:409,json:{error:'This task changed in another tab.'}});return;}
        if (action === 'edit') {
          const {title, notes, steps, due} = input;
          Object.assign(task,{title,notes,steps,due});
          if ('passage' in input) task.passage = input.passage;
        } else if (action === 'my_day') task.my_day = input.day;
        else if (action === 'important') task.important = !task.important;
        else if (action === 'complete' || action === 'reopen') task.completed_at = action === 'complete' ? 'completed' : null;
        else if (action === 'delete' || action === 'restore') task.deleted_at = action === 'delete' ? 'deleted' : null;
        else throw new Error('Unexpected task action: '+action);
        task.revision++;data = {task};
      }
    }
    else if (url.pathname === '/api/save_question_answer') {
      if (failAnswer) {await route.fulfill({status:409,json:{error:'Answer revision changed'}});return;}
      const input = body(), b = blocks[input.block_index], q = b.questions.find(q => q.id === input.question_id);
      assert.equal(input.expected_source_hash,b.content_hash); assert.equal(input.expected_revision,q.answer_revision);
      q.answer = input.answer; q.answer_revision++;
      data = {ok:true,updated_revision:q.answer_revision,questions:b.questions};
    } else if (url.pathname === '/api/manage_question') {
      const input = body(), b = blocks.find(b => b.id === input.block_id);
      if (input.action === 'remove') {
        b.removed_questions.push(b.questions.find(q => q.id === input.question_id));
        b.questions = b.questions.filter(q => q.id !== input.question_id);
      } else if (input.action === 'add_custom') {
        b.questions.push({id:'demo-example',question:input.question,target_quote:input.target_quote,category:input.category,scope:input.scope,answer:'',answer_revision:0});
      }
      data = {ok:true,questions:b.questions,removed_questions:b.removed_questions};
    } else if (url.pathname.startsWith('/api/mock-image/')) {
      await route.fulfill({contentType:'image/png',body:fs.readFileSync(path.join(__dirname,'../demo/figures',
        url.pathname.endsWith('/a') ? 'stepping_stones_view.png' : 'citations_panel.png'))}); return;
    } else if (url.pathname === '/api/figure_preview') {
      if (figureReply === 'missing') {
        await route.fulfill({status:404,contentType:'text/html',body:'<!DOCTYPE html><h1>Unknown endpoint</h1>'});
        return;
      }
      assert.equal(body().file,file);
      data = {ok:true,preview_url:'/api/mock-image/a',panels:[
        {path:'stepping_stones_view.png',url:'/api/mock-image/a'},
        {path:'citations_panel.png',url:'/api/mock-image/b'},
      ]};
    } else if (url.pathname === '/api/compile') data = {success:false,file,mode:'section',log:'Fixture compile issue',error_info:{message:'Fixture error'}};
    else if (url.pathname === '/api/qa_log') {if (delayLog) {await new Promise(resolve => {logRelease = resolve;onLogStarted();});delayLog=false;} data = {markdown:'Late log'};}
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
    assert.equal(calls.includes('/api/writing_tasks'),false);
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
    assert.equal(await page.locator('#writingResumeBadge').isVisible(),true);
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#calmResume').isVisible(),true);
    await page.locator('#navReview').click();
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

    await page.locator('#navWriting').click();
    await page.getByText('Writing reminders',{exact:true}).click();
    await page.locator('#calmReminders').check();
    await page.evaluate(() => RefinerUX.tickReminder(Date.now()+31*60000));
    assert.equal(await page.locator('#calmReminder').isVisible(),true);
    await page.locator('#calmSnooze').click();
    assert.equal(await page.locator('#calmReminder').isVisible(),false);
    const permission = await page.evaluate(()=>window.Notification?.permission);
    assert.match(await page.locator('#calmDesktopStatus').textContent(), !permission ? /unavailable/ : permission === 'denied' ? /blocked/ : /are off/);
    assert.equal(await page.locator('#writingSession').getByRole('button',{name:/desktop alerts/i}).count(),permission && permission !== 'denied' ? 1 : 0);
    assert.deepEqual(errors,[]);
    console.log('PASS opt-in inactivity reminder, snooze, no notification permission on load');
    await page.evaluate(() => {
      closeInspector();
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

    blocks[0] = block(0,'The stepping stone represents a paragraph. The next sentence continues the argument.');
    blocks[0].questions = [
      {id:'margin-one',question:'What does a stepping stone represent?',target_quote:'stepping stone represents',scope:'local',answer:'',answer_revision:0},
      {id:'margin-two',question:'How does that help navigation?',target_quote:'stepping stone represents',scope:'local',answer:'',answer_revision:0},
      {id:'margin-thesis',question:'What is the thesis contribution?',target_quote:'stepping stone represents',scope:'thesis',answer:'',answer_revision:0},
    ];
    await page.evaluate(async () => {await reloadCurrentFile(0);setMode('view');closeInspector();});
    const marker = page.locator('#proseContainer .review-marker');
    assert.equal(await marker.count(),1);
    await marker.focus(); await page.keyboard.press('Enter');
    assert.equal(await page.locator('#readingMargin .reading-question').count(),2);
    assert.equal(await page.locator('#inspectorPane').isVisible(),false);
    const geometry = () => page.evaluate(() => ({
      prose:proseContainer.getBoundingClientRect().width,
      note:document.querySelector('.reading-question-text').getBoundingClientRect().top,
      sentence:document.getElementById('prose_sent_0').getBoundingClientRect().top,
      right:readingMargin.getBoundingClientRect().left >= proseContainer.getBoundingClientRect().right,
      scroll:document.querySelector('.focus-pane').scrollTop,
    }));
    const initialGeometry = await geometry();
    assert.ok(initialGeometry.right);
    const stackAligned = () => page.evaluate(() => {
      const card = document.getElementById('activeCardEl').getBoundingClientRect();
      return [...document.querySelectorAll('.quest-bar,#calmRail,.active-footer,.context-card')]
        .filter(el => el.getClientRects().length).every(el => {
          const box=el.getBoundingClientRect();
          return Math.abs(box.left-card.left)<1 && Math.abs(box.right-card.right)<1;
        });
    });
    assert.ok(await stackAligned(),'Reading controls and neighboring passages align with the expanded manuscript');
    assert.ok(Math.abs(initialGeometry.note-initialGeometry.sentence)<8,JSON.stringify(initialGeometry));
    await page.locator('#reading-answer-margin-one').click();
    await page.locator('#q_ans_margin-one').fill('It represents a paragraph, not a review task.');
    await page.locator('#reading-answer-margin-two').click();
    assert.equal(await page.locator('#readingMargin textarea').count(),1);
    await page.locator('#reading-answer-margin-one').click();
    assert.equal(await page.locator('#q_ans_margin-one').inputValue(),'It represents a paragraph, not a review task.');
    failAnswer = true;
    await page.locator('#readingMargin').getByRole('button',{name:'Save answer',exact:true}).click();
    await page.waitForFunction(() => document.querySelector('#readingMargin .calm-answer-status')?.textContent.includes('Conflict'));
    assert.ok(await page.locator('#q_ans_margin-one').isVisible());
    failAnswer = false;
    await page.locator('#readingMargin').getByRole('button',{name:'Save answer',exact:true}).click();
    await page.locator('#readingMargin .saved-reading-answer').waitFor();
    assert.equal(await page.locator('#readingMargin textarea').count(),0);
    assert.equal(blocks[0].questions[0].answer,'It represents a paragraph, not a review task.');
    assert.equal(blocks[0].content,'The stepping stone represents a paragraph. The next sentence continues the argument.');
    assert.equal((await geometry()).prose, initialGeometry.prose);
    assert.equal((await geometry()).scroll, initialGeometry.scroll);
    await page.locator('#navReview').click();
    assert.equal(await page.locator('#readingMargin').count(),0);
    assert.ok(await stackAligned(),'Reading controls remain aligned when a tool replaces the margin');
    assert.equal(await page.locator('#q_ans_margin-one').inputValue(),blocks[0].questions[0].answer);
    await page.evaluate(() => closeInspector());
    await marker.click();
    await page.setViewportSize({width:700,height:768});
    await page.waitForFunction(() => document.getElementById('prose_sent_0').nextElementSibling?.id === 'readingMargin');
    await page.locator('#reading-answer-margin-two').click();
    await page.locator('#q_ans_margin-two').fill('A draft that survives switching tools.');
    await page.locator('#navSource').click();
    assert.equal(await page.locator('#readingMargin').count(),0);
    await page.evaluate(() => closeInspector());
    await marker.click();
    await page.locator('#reading-answer-margin-two').click();
    assert.equal(await page.locator('#q_ans_margin-two').inputValue(),'A draft that survives switching tools.');
    await page.setViewportSize({width:1600,height:1100});
    await page.evaluate(() => onEditorInput(getActiveBlock().content + '\n\n' + String.raw`\begin{figure}\caption{Shared margin test}\end{figure}`));
    assert.equal(await page.locator('#readingMargin').count(),1);
    assert.equal(await page.locator('#q_ans_margin-two').inputValue(),'A draft that survives switching tools.');
    await page.locator('#readingMargin [data-question="margin-two"]').getByRole('button',{name:'Dismiss',exact:true}).click();
    await page.waitForFunction(() => !getActiveBlock().questions.some(q => q.id === 'margin-two'));
    assert.ok(blocks[0].removed_questions.some(q => q.id === 'margin-two'));
    await page.evaluate(() => onEditorInput('The revised paragraph no longer contains that wording.'));
    assert.match(await page.locator('#readingMargin').textContent(),/Passage changed/);
    assert.equal(await page.locator('.review-marker').count(),0);
    await page.evaluate(() => {onEditorInput(getActiveBlock().content);closeReadingMargin();});
    console.log('PASS shared-scroll anchored questions, one answer editor, conflict retention, saved answers, narrow fallback and changed passage');

    await page.evaluate(() => {
      const base = allBlocks[0];
      allBlocks = [
        {...base,id:'table',index:0,kind:'table',status:'verified',questions:[],
          content:String.raw`\begin{table}\caption{Sample table}\begin{tabular}{cr}Sample & Value\\2 & $3$\\\end{tabular}\end{table}`},
        {...base,id:'figure',index:1,kind:'figure',status:'needs_work',questions:[],
          content:String.raw`\begin{figure}\includegraphics{figures/stepping_stones_view.png}\includegraphics{figures/citations_panel.png}\caption{(a) Manuscript navigation. (b) Citation details.}\label{fig:inspection}\end{figure}`},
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
    const figure = page.locator('#proseContainer .manuscript-figure'), stage = figure.locator('.fig-interactive-stage');
    await figure.getByRole('button',{name:'Refresh preview',exact:true}).click();
    await page.waitForFunction(() => document.querySelector('#proseContainer .figure-visual img')?.naturalWidth > 0);
    const captionBox = await figure.locator('figcaption').boundingBox(), stageBox = await stage.boundingBox();
    assert.ok(captionBox.y >= stageBox.y + stageBox.height);
    assert.ok(Math.abs(captionBox.x-stageBox.x)<2);
    await figure.getByRole('button',{name:'Inspect figure',exact:true}).click();
    await figure.getByRole('button',{name:'200%',exact:true}).click();
    const transform = () => figure.evaluate(el => {const s=inlineFigureStates.get(el);return {scale:s.scale,x:s.x,y:s.y,panel:s.activeImgIdx};});
    assert.equal((await transform()).scale,2);
    assert.deepEqual(await figure.locator('figcaption').boundingBox(),captionBox);
    const beforeZoom = await transform();
    const box = await stage.boundingBox(), point = {x:Math.round(box.x+box.width*.7),y:Math.round(box.y+box.height*.4)};
    await stage.dispatchEvent('wheel',{clientX:point.x,clientY:point.y,deltaY:-100,ctrlKey:true});
    const afterZoom = await transform();
    const pointerX = point.x-box.x-box.width/2;
    assert.ok(Math.abs((pointerX-beforeZoom.x)/beforeZoom.scale-(pointerX-afterZoom.x)/afterZoom.scale)<0.01,
      JSON.stringify({box,point,beforeZoom,afterZoom}));
    await stage.focus(); await page.keyboard.press('ArrowRight');
    assert.equal((await transform()).x,afterZoom.x-32);
    await figure.getByRole('button',{name:'(b) Citation details.',exact:true}).click();
    await figure.getByRole('button',{name:'Fit',exact:true}).click();
    assert.deepEqual(await transform(),{scale:1,x:0,y:0,panel:1});
    const studioButton = figure.getByRole('button',{name:'Open Figure Studio',exact:true});
    await studioButton.click();
    const beforeStudioScroll = await page.evaluate(()=>document.querySelector('.focus-pane').scrollTop);
    await page.locator('#figureLightboxModal [aria-pressed=true]').waitFor();
    assert.match(await page.locator('#figureLightboxModal img').getAttribute('src'),/mock-image\/b/);
    await page.keyboard.press('Escape');
    assert.ok(await studioButton.evaluate(el=>el===document.activeElement));
    assert.equal(await page.evaluate(()=>document.querySelector('.focus-pane').scrollTop),beforeStudioScroll);
    await page.setViewportSize({width:700,height:768});
    await page.waitForFunction(()=>{const f=document.querySelector('#proseContainer figure');return f.querySelector('figcaption').getBoundingClientRect().top>=f.querySelector('.figure-visual').getBoundingClientRect().bottom;});
    await stage.focus();await page.keyboard.press('+');await page.keyboard.press('ArrowDown');await page.keyboard.press('0');
    assert.deepEqual(await transform(),{scale:1,x:0,y:0,panel:1});
    await page.setViewportSize({width:1600,height:1100});
    console.log('PASS main-column image, caption below, pointer-centred zoom, keyboard pan/Fit, panel selection, studio return and narrow stacking');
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
    await page.setViewportSize({width:1600,height:1100});
    await page.evaluate(() => closeInspector());
    for (const id of ['navSource','navReview','navModels','navContext','navCitations','navPdf','navNotes']) {
      await page.locator('#'+id).click();
      assert.equal(await page.locator('#inspectorPane').isVisible(),true,id);
      assert.equal(await page.locator('#'+id).getAttribute('aria-expanded'),'true',id);
      await page.locator('#'+id).click();
      assert.equal(await page.locator('#inspectorPane').isVisible(),false,id);
      assert.equal(await page.locator('#'+id).getAttribute('aria-expanded'),'false',id);
    }
    for (const name of ['Figures','Revision Plan','Grammar','LaTeX Diagnostics','Tasks','Backups']) {
      await page.locator('#toolsBtn').click();
      await page.locator('#toolsMenu').getByRole('button',{name,exact:true}).click();
      assert.equal(await page.locator('#inspectorPane').isVisible(),true,name);
      await page.locator('#toolsBtn').click();
      await page.locator('#toolsMenu').getByRole('button',{name,exact:true}).click();
      assert.equal(await page.locator('#inspectorPane').isVisible(),false,name);
    }
    await page.locator('#navSource').click();
    const sourceToggleDraft = await page.locator('#sourceEditor').inputValue();
    await page.locator('#sourceEditor').fill(sourceToggleDraft+'\n% retained after toggling');
    await page.locator('#navSource').click();await page.locator('#navSource').click();
    assert.equal(await page.locator('#sourceEditor').inputValue(),sourceToggleDraft+'\n% retained after toggling');
    await page.locator('#sourceEditor').fill(sourceToggleDraft);
    await page.locator('#navReview').click();
    assert.equal(await page.locator('#inspectorPane').isVisible(),true);
    assert.equal(await page.locator('#inspectorHeading').textContent(),'AI Review');
    assert.equal(await page.locator('#navSource').getAttribute('aria-expanded'),'false');
    await page.locator('#navReview').click();
    assert.deepEqual(errors,[]);
    console.log('PASS all primary/menu tool choices toggle, different tools switch, source drafts survive');

    await page.setViewportSize({width:1440,height:900});
    await page.evaluate(() => {
      const template = getActiveBlock();
      allBlocks = Array.from({length:32}, (_, index) => ({
        ...template, id:`compact-${index}`, index, kind:'paragraph', questions:[],
        content:index===1 ? String.raw`\begin{equation}x = ` + '1 + '.repeat(350) + String.raw`2\end{equation}`
          : `A readable manuscript paragraph for block ${index+1}.`,
      }));
      setFilter('all'); jumpToFilteredPos(2); setMode('view');
      document.querySelector('.focus-pane').scrollTop = 0;
    });
    assert.equal(await page.locator('#blockPosIndicator').textContent(),'Block 3 of 32');
    assert.equal(await page.locator('#steppingStones').isVisible(),false);
    assert.equal(await page.locator('#prevCard').isVisible(),false);
    assert.equal(await page.locator('#prevContent').textContent(),'');
    const first = await page.locator('#proseContainer').boundingBox();
    assert.ok(first.y + first.height < 900);
    await page.locator('#blockPosIndicator').press('Enter');
    assert.ok(await page.locator('#stone_2').isVisible());
    await page.locator('#stone_2').click();
    assert.equal(await page.locator('#steppingStones').isVisible(),false);
    await page.getByText('Passage details',{exact:true}).click();
    await page.locator('#prevPreview').click();
    assert.ok(await page.locator('#prevCard').isVisible());
    await page.locator('#nextBlock').click();
    assert.equal(await page.locator('#prevCard').isVisible(),false);
    assert.equal(await page.locator('#blockPosIndicator').textContent(),'Block 4 of 32');
    await page.getByText('Workspace View',{exact:true}).click();
    await page.locator('#calmHideContext').check();
    assert.equal(await page.locator('#nextPreview').isVisible(),false);
    await page.locator('#calmHideContext').uncheck();
    await page.getByText('Workspace View',{exact:true}).click();
    await page.evaluate(()=>setMode('edit'));
    const editor = page.locator('#latexEditor');
    await editor.fill('An unsaved manuscript draft.');
    await editor.evaluate(el=>el.setSelectionRange(3,10));
    const location = () => page.evaluate(()=>({
      block:getActiveBlock().id, scroll:document.querySelector('.focus-pane').scrollTop,
      selection:[latexEditor.selectionStart,latexEditor.selectionEnd],
    }));
    const beforeWriting = await location();
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#navWriting').getAttribute('aria-expanded'),'true');
    await page.locator('#calmNextNote').fill('Explain the neighboring proof.');
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#navWriting').getAttribute('aria-expanded'),'false');
    assert.equal(await editor.inputValue(),'An unsaved manuscript draft.');
    assert.deepEqual(await location(),beforeWriting);
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
    await page.locator('#navWriting').press('Enter');
    assert.equal(await page.locator('#calmNextNote').inputValue(),'Explain the neighboring proof.');
    await page.getByRole('button',{name:'Close tool',exact:true}).click();
    assert.deepEqual(errors,[]);
    console.log('PASS compact navigation, on-demand previews, Writing session draft preservation and 390px layout');
    await page.setViewportSize({width:1366,height:900});
    await page.clock.install({time:new Date(2026,11,10,23,59,45)});
    await page.evaluate(async file => {setMode('view'); await jumpToThesisBlock(file,0);},file);
    const saves = calls.filter(p => p === '/api/save_block').length;
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#inspectorContent').isVisible(),false);
    assert.equal(await page.locator('#writingSession').isVisible(),true);
    await page.getByRole('button',{name:'Turn into a task'}).click();
    assert.equal(await page.locator('#writingNewTask').inputValue(),'Explain the neighboring proof.');
    await page.locator('#writingNewTask').press('Enter');
    const task = page.locator('.writing-task').filter({hasText:'Explain the neighboring proof.'});
    await task.waitFor();
    assert.equal(await page.locator('#calmNextNote').inputValue(),'Explain the neighboring proof.');
    await task.getByRole('button',{name:'Details'}).click();
    await page.locator('#writingEditNotes').fill('Keep this note through a failed save.');
    await page.locator('#writingEditDue').fill('2026-12-14');
    await page.getByRole('button',{name:'Add step',exact:true}).click();
    await page.getByRole('textbox',{name:'Step text'}).fill('Verify the comparison');
    await page.getByRole('checkbox',{name:'Step checked: Verify the comparison'}).check();
    await page.getByRole('button',{name:'Link to current passage'}).click();
    const linked = await page.evaluate(()=>getActiveBlock().id);
    failTaskSave = true;
    await page.getByRole('button',{name:'Save task details'}).click();
    await page.getByText('Fixture task write failed. Retry.',{exact:true}).waitFor();
    assert.equal(await page.locator('#writingEditNotes').inputValue(),'Keep this note through a failed save.');
    failTaskSave = false;
    await page.getByRole('button',{name:'Save task details'}).click();
    await task.getByText('All steps checked').waitFor();
    await task.getByRole('button',{name:'Important',exact:true}).click();
    await task.locator('[aria-pressed=true]').waitFor();
    await task.getByRole('button',{name:'Complete',exact:true}).click();
    await page.locator('#writingCompleted').waitFor();
    assert.equal(await page.locator('#writingCompleted').evaluate(el=>el.open),false);
    await page.getByRole('button',{name:'Undo completion'}).click();
    await task.getByRole('button',{name:'Complete',exact:true}).waitFor();
    await task.getByRole('button',{name:'Details'}).click();
    await page.getByRole('button',{name:'Delete task'}).click();
    await page.getByRole('button',{name:'Undo deletion'}).click();
    await task.waitFor();

    await page.clock.fastForward(16000);
    await page.getByRole('heading',{name:'Suggestions for today'}).waitFor();
    assert.equal(await task.getByRole('button',{name:'Complete',exact:true}).count(),0);
    await task.getByRole('button',{name:'Add to My Day'}).click();
    await task.getByRole('button',{name:'Complete',exact:true}).waitFor();
    assert.equal(await page.getByRole('heading',{name:'Suggestions for today'}).count(),0);

    await page.locator('#toolsBtn').click();
    await page.getByRole('button',{name:'Tasks',exact:true}).click();
    await page.getByRole('heading',{name:'Planned',exact:true}).waitFor();
    await page.getByText('Chapter TODO.md',{exact:true}).click();
    await page.getByText('A read-only chapter checklist.').waitFor();
    await page.evaluate(()=>stepBlock(1));
    await task.getByRole('button',{name:'Open linked passage'}).click();
    await page.getByText('Opened linked passage.',{exact:true}).waitFor();
    assert.equal(await page.evaluate(()=>getActiveBlock().id),linked);
    assert.equal(calls.filter(p => p === '/api/save_block').length,saves);
    await task.getByRole('button',{name:'Details'}).click();
    for (const width of [700,390]) {
      await page.setViewportSize({width,height:844});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
      assert.ok(await page.getByRole('button',{name:'Save task details'}).isVisible());
    }
    await page.locator('#writingEditNotes').fill('My unsaved concurrent edit.');
    projectTasks[0].revision++;
    await page.getByRole('button',{name:'Save task details'}).click();
    await page.getByText('This task changed in another tab.',{exact:true}).waitFor();
    assert.equal(await page.locator('#writingEditNotes').inputValue(),'My unsaved concurrent edit.');
    await page.locator('#writingTaskRefresh').click();
    await page.getByText(/The saved task changed/).waitFor();
    assert.equal(await page.locator('#writingEditNotes').inputValue(),'My unsaved concurrent edit.');
    await page.locator('#navSource').click();
    assert.equal(await page.locator('#writingSession').isVisible(),false);
    assert.equal(await page.locator('#inspectorContent').isVisible(),true);
    assert.deepEqual(errors,[]);
    console.log('PASS planner lifecycle, write failure, local midnight, legacy read-only chapter list, passage links, and concurrent drafts');
    await page.screenshot({path:'/tmp/refiner-ui-test/calm-ui.png',fullPage:true});
    console.log('All calm UI browser regressions passed.');
  } finally {await browser.close();server.close();}
}
main().catch(error => {console.error(error);server.close();process.exitCode=1;});