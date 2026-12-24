/* Optional real-browser regressions. Requires playwright; no live server/model calls. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const hash = text => crypto.createHash('sha1').update(text.trim()).digest('hex').slice(0,10);
const file = 'chapter_test/sections/test.tex';
const referenceFile = 'chapter_test/sections/reference.tex';
const block = (index, content, status = 'unreviewed') => ({id:`${file}::block_${index}`,index,file,content,content_hash:hash(content),
  start_line:index*3+1,end_line:index*3+1,kind:'paragraph',status,comment:'',prof_comment:'',todos:[],citations:[],labels:[],refs:[],
  questions:[{id:`q${index}`,question:`Why does paragraph ${index+1} matter?`,answer:'',answer_revision:0,scope:'local',category:'Reader'}],
  removed_questions:[],chat_history:[],grammar_suggestions:[]});
const blocks = [block(0,'The first paragraph explains phase retrieval.','verified'),block(1,'The second paragraph explains absorption.')];
const referenceBlocks = [Object.assign(block(0,'The reference file contains independent evidence.'), {
  id:`${referenceFile}::block_0`, file:referenceFile,
})];
const calls = [], errors = [];
let questionRelease = null, lookupRelease = null, delayLookup = false, logRelease = null, delayLog = true;
let modelSettingsSaved = null;
let failSave = false, failAnswer = false;
let failTaskSave = false, projectTasks = [], projectId = 'isolated-browser-test';
let contextResult = 'matches';
const contextRequests = [];
let figureReply = 'missing';
let linkedPdfRequest = null;
let linkPdfFixture = false;
let thesisQuestions = [];
let autoExportQuestions = false;
let thesisProvider = 'local_vllm';
let traceFindsQuestion = false;
const thesisActions = [];
let onLogStarted;
const logStarted = new Promise(resolve => onLogStarted = resolve);
const server = http.createServer((req,res) => {
  const filename = req.url === '/' ? 'index.html' : req.url.slice(1).split('?')[0];
  if (!['index.html','calm.js','calm.css','writing-planner.js','writing-focus.js','writing-calendar.js','thesis-review.js','pdf-layout.js','explanation.js','explanation.css','agent-environment.js','agent-webmcp.js','agent-panel.css','agent-chat.js','workspace.js','workspace-voice.js','workspace.css','studio-history.js','vendor/explain/markdown-it.min.js','vendor/explain/katex.min.js'].includes(filename)) {res.writeHead(404);res.end();return;}
  res.setHeader('Content-Type', filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html');
  res.end(fs.readFileSync(path.join(__dirname, '..', 'cowriter', filename)));
});
async function main() {
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const browser = await chromium.launch({headless:true,args:['--no-sandbox']});
  const context = await browser.newContext({viewport:{width:1600,height:1100},reducedMotion:'reduce',timezoneId:'America/New_York'});
  await context.route('**/api/**', async route => {
    const url = new URL(route.request().url()), body = route.request().postDataJSON?.bind(route.request());
    calls.push(url.pathname);
    let data = {};
    if (url.pathname === '/api/structure') data = {repository_id:projectId,chapters:[{id:'chapter_test',files:[file,referenceFile],todo_md:'A read-only chapter checklist.'}]};
    else if (url.pathname === '/api/project') data = {
      project_name:projectId === 'isolated-browser-test' ? 'Fixture manuscript' : 'Other manuscript',
      project_path:projectId === 'isolated-browser-test' ? 'return-project' : 'switch-project',
      has_tex:true,
      remember_projects:true,
    };
    else if (url.pathname === '/api/project/open') projectId = body().path === 'return-project' ? 'isolated-browser-test' : 'other-browser-project';
    else if (url.pathname === '/api/project/search') {
      const request = body();
      assert.equal(request.query, 'phase');
      assert.equal(request.replacement, 'amplitude');
      assert.equal(request.whole_word, true);
      if (request.preview_token) {
        assert.equal(request.preview_token, 'checked-preview');
        data = {matches: 2, file_count: 1, changed_files: [file]};
      } else {
        data = {token: 'checked-preview', matches: 2, file_count: 1, skipped: 0,
          files: [{file, count: 2, samples: [{line: 1, before:'phase', after:'amplitude'}]}]};
      }
    }
    else if (url.pathname === '/api/llm_status') data = {online:true,available_models:['fixture'],config:{model:'fixture'}};
    else if (url.pathname === '/api/explain') {
      const {action}=body();
      assert.ok(['list','topics'].includes(action));
      data=action==='list'?{items:[]}:{subsections:[],questions:[],topics:[]};
    }
    else if (url.pathname === '/api/llm_settings') {
      modelSettingsSaved = body();
      data = {online:true,vllm_online:true,available_models:[modelSettingsSaved.model],
        config:modelSettingsSaved,copilot_online:false,copilot_error:'Copilot bridge unavailable'};
    }
    else if (url.pathname === '/api/llm_diagnostics' && route.request().method() === 'GET') data = {calls:[],quality_mode:'fast'};
    else if (url.pathname === '/api/thesis_review') {
      const input = body();
      assert.equal(input.project,projectId);
      thesisActions.push(input.action);
      if (input.action === 'start') {
        assert.equal(input.allow_chatgpt, thesisProvider === 'chatgpt' ? true : undefined);
        const ref = b => ({file:b.file,start_line:b.start_line,end_line:b.end_line,quote:b.content});
        thesisQuestions = [{id:'q-thesis',question:'Would a forward reference help?',why:'The next passage has the rationale.',
          relationship:'inferred',pinned:false,revision:0,answer:'',sources:blocks.slice(0,2).map(ref)}];
      } else if (input.action === 'dismiss') thesisQuestions = [];
      if (input.action === 'set_auto_export') autoExportQuestions = input.enabled;
      data = {count:thesisQuestions.length,questions:thesisQuestions,run:null,provider:thesisProvider,model:'fixture',supported:true,context:4096,
        limits:{input:96000,output:16000,call_input:3400,call_output:682,calls:8},auto_export_questions:autoExportQuestions};
      if (input.action === 'export') data.export_result = {path:'cowriter-questions.json',count:1};
      if (input.action === 'trace') {
        assert.equal(input.quote,'The stepping stone represents a paragraph.');
        assert.equal(input.hash, blocks[0].content_hash);
        const question = traceFindsQuestion ? {
          id:'q-trace',question:'Where is the paragraph mapping established?',why:'The related passage describes navigation.',
          relationship:'inferred',pinned:false,revision:0,answer:'',
          target_quote:input.quote,
          sources:blocks.slice(0,2).map(b => ({file:b.file,start_line:b.start_line,end_line:b.end_line,quote:b.content}))
        } : null;
        if (question) thesisQuestions = [question];
        data = {question,checked:1,excluded:[]};
      } else if (input.action === 'trace_tone') {
        assert.equal(input.instruction,'Use a gentle tone.');
        assert.deepEqual(Object.keys(input).sort(),['action','instruction','project']);
        data = {tone:'supportive'};
      }
      if (input.action === 'inventory') data.passage_questions = [{id:'q0',question:'Where is the evidence?',
        answer:'See the next passage.',category:'Reader',sources:[{file:blocks[0].file,section:'Methods',
          start_line:blocks[0].start_line,end_line:blocks[0].end_line,quote:blocks[0].content}]}];
    }
    else if (url.pathname === '/api/file') {
      if (delayLookup) {delayLookup = false;await new Promise(resolve => lookupRelease = resolve);}
      data = {blocks:structuredClone(url.searchParams.get('path') === referenceFile ? referenceBlocks : blocks),citations:{}};
    } else if (url.pathname === '/api/llm_questions') {
      assert.equal(body().lens_focus,'personalized');
      assert.equal(body().custom_prompt,'Ask for the evidence behind my claim.');
      await new Promise(resolve => questionRelease = resolve);
      data = {questions:structuredClone(blocks[0].questions),new_question_ids:[],source_hash:blocks[0].content_hash};
    } else if (url.pathname === '/api/voice/transcribe') data = {text:'A deliberately rough spoken answer.'};
    else if (url.pathname === '/api/save_block') {
      const input = body(), b = blocks.find(b => b.id === input.block_id);
      assert.equal(input.expected_source_hash, b.content_hash);
      if (failSave) data = {ok:false,error:'Fixture save refused'};
      else {
        b.original_snapshot ||= b.content;
        b.content = input.content;
        b.content_hash = hash(input.content);
        if (!input.source_only) b.status = input.status;
        data = {ok:true};
      }
    }
    else if (url.pathname === '/api/writing_tasks') {
      const input = body(), {action} = input;
      assert.equal(input.project, projectId);
      const task = projectTasks.find(t => t.id === input.id);
      if (action === 'list') data = {tasks:projectTasks.filter(t => !t.deleted_at)};
      else if (action === 'create') {
        if (failTaskSave) {await route.fulfill({status:500,json:{error:'Fixture task write failed. Retry.'}});return;}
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
        else if (action === 'schedule') {
          const {id, start_ms, minutes} = input.session;
          assert.deepEqual(Object.keys(input.session).sort(),['id','minutes','start_ms']);
          task.sessions ||= [];
          const session = {id:id || crypto.randomBytes(16).toString('hex'),start_ms,minutes,updated_at:'2026-12-10T12:00:00Z'};
          task.sessions = task.sessions.filter(s => s.id !== id).concat(session);
          task.revision++;
          await route.fulfill({json:{task,session}});return;
        }
        else throw new Error('Unexpected task action: '+action);
        task.revision++;data = {task};
      }
    }
    else if (url.pathname === '/api/llm_analyze_figure') {
      assert.match(body().draft,/\\label\{fig:inspection\}/);
      assert.match(body().figure_source,/^\\begin\{figure\}.*\\end\{figure\}$/);
      data = {review_mode:'text', used_llm:true, figure_source:body().figure_source,
        analysis:'### 1. Clarifying questions\n\n- What should readers notice first?\n### 2. Caption completeness\n\n% Look for the **answer area**.\n### 3. Main-text alignment\n% Add `Figure~\\ref{fig:inspection}`. <img src="bad">'};
    }
    else if (url.pathname === '/api/find_similar') {
      const input = body();
      contextRequests.push(input);
      if (contextResult === 'error') {
        await route.fulfill({status:503,json:{error:'Fixture lookup unavailable'}});return;
      }
      const target = blocks.find(b => b.index !== input.block_index);
      data = {matches: contextResult === 'empty' || !target ? [] : [{file:target.file,block_index:target.index,
        start_line:target.start_line,end_line:target.end_line,section:'Fixture section',score:0.65,
        snippet:target.content,full_content:target.content,shared_terms:['explains']}]};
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
    } else if (url.pathname === '/api/compile') {
      if (linkPdfFixture) {
        linkedPdfRequest = body();
        data = {success:true,file,mode:linkedPdfRequest.mode,pdf_url:'/fixture.pdf',elapsed_sec:1,
          ...(linkedPdfRequest.mode === 'section' ? {active_page:3,total_pages:4} : {})};
      } else data = {success:false,file,mode:'section',log:'Fixture compile issue',error_info:{message:'Fixture error'}};
    }
    else if (url.pathname === '/api/qa_log') {if (delayLog) {await new Promise(resolve => {logRelease = resolve;onLogStarted();});delayLog=false;} data = {markdown:'Late log'};}
    else if (url.pathname === '/api/chapter_overview') data = {sections:[{blocks}]};
    else if (url.pathname === '/api/daily_progress') data = {count:0,goal:5};
    else if (url.pathname.includes('llm_')) throw new Error('Unexpected inference: '+url.pathname);
    await route.fulfill({json:data});
  });
  const page = await context.newPage();
  page.on('pageerror', e => errors.push(e.message));
  let dismissNextDialog = false;
  page.on('dialog', dialog => {
    const dismiss = dismissNextDialog;
    dismissNextDialog = false;
    return dismiss ? dialog.dismiss() : dialog.accept();
  });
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
    await page.selectOption('#studioLayout','Classic');
    await page.getByRole('button',{name:'Search project',exact:true}).click();
    const projectSearch = page.getByRole('dialog',{name:'Search project',exact:true});
    await projectSearch.getByLabel('Find',{exact:true}).fill('phase');
    await projectSearch.getByLabel('Replace with').fill('amplitude');
    await projectSearch.getByLabel('Whole word').check();
    assert.ok(await projectSearch.getByRole('button',{name:'Replace all',exact:true}).isDisabled());
    await projectSearch.getByRole('button',{name:'Search',exact:true}).click();
    await projectSearch.getByText('2 matches in 1 file.',{exact:true}).waitFor();
    await projectSearch.getByRole('button',{name:'Replace all',exact:true}).click();
    await projectSearch.getByText('Replaced 2 matches in 1 file.',{exact:true}).waitFor();
    await projectSearch.getByRole('button',{name:'Close project search'}).click();
    assert.equal(await page.locator('#dailyReviewTarget').textContent(),'Reviewed today: 0 / 5');
    await page.waitForFunction(() => document.getElementById('passageTasks').textContent === 'Tasks · 0');
    assert.deepEqual(await page.locator('.action-tabs button').allTextContents(),
      ['Read','Edit','Grammar','Tasks · 0','Context']);
    await page.locator('#tab_edit').click();
    assert.equal(await page.locator('#latexEditor').isVisible(),true);
    await page.locator('#tab_view').click();
    for (const [button, heading] of [['navReview','AI Review'],['passageGrammar','Grammar'],['passageTasks','Writing session']]) {
      await page.locator('#'+button).click();
      assert.equal(await page.locator('#inspectorHeading').textContent(),heading);
      assert.equal(await page.locator('#'+button).getAttribute('aria-expanded'),'true');
      await page.locator('#'+button).click();
      assert.equal(await page.locator('#inspectorPane').isVisible(),false);
    }
    const thesisButton = page.locator('#wholeThesisReview');
    const focusButton = page.getByRole('button',{name:'focus',exact:true});
    const focusCountdown = focusButton.locator('#writingTimerTime');
    assert.ok(await focusButton.evaluate(el => el.previousElementSibling.matches('.workspace-options')));
    const toolbarRows = await page.locator('body > header').evaluate(header => {
      const tools = header.querySelectorAll(':scope > button, #writingTimerBadge, #navPdf, #fileSelect');
      return [...tools].filter(el => el.getClientRects().length).map(el => {
        const {top, height} = el.getBoundingClientRect();
        return top + height / 2;
      });
    });
    assert.ok(Math.max(...toolbarRows) - Math.min(...toolbarRows) < 3, JSON.stringify(toolbarRows));
    assert.equal(await focusCountdown.isVisible(),false);
    await focusButton.click();
    await page.getByRole('button',{name:'Start focus'}).waitFor();
    assert.equal(await page.getByText('Timer state is stored in this browser.',{exact:false}).count(),0);
    assert.ok(await focusButton.evaluate(el => el.parentElement.matches('.writing-focus-view-actions')));
    assert.equal(await page.evaluate(() => document.fullscreenElement),null);
    assert.equal(await focusButton.getAttribute('aria-expanded'),'true');
    assert.equal(await focusCountdown.isVisible(),false);
    assert.ok(await page.locator('body').evaluate(el => el.classList.contains('writing-focus-mode')));
    assert.equal(await page.locator('body > header').isVisible(),false);
    assert.ok(await page.locator('#activeCardEl').isVisible());
    const timerPopover = page.locator('#writingTimerPopover');
    assert.ok(await timerPopover.isVisible());
    const timerBox = await timerPopover.boundingBox();
    const timerButtonBox = await focusButton.boundingBox();
    assert.ok(Math.abs(timerBox.x + timerBox.width - timerButtonBox.x - timerButtonBox.width) < 2);
    assert.equal(await page.locator('#inspectorPane').isVisible(),false);
    const focusBody = page.locator('#activeBody');
    await focusBody.click({position:{x:20,y:20}});
    assert.equal(await timerPopover.isVisible(),false);
    const splitView = page.locator('#navSource');
    await splitView.click();
    const focusEditor = page.locator('#sourceEditor');
    const originalFocusDraft = await focusEditor.inputValue();
    await focusEditor.fill(originalFocusDraft + ' A split view edit.');
    await page.locator('#proseContainer').getByText(/A split view edit/).waitFor();
    const highlighting = page.locator('.source-code-mirror');
    await focusEditor.press('End');
    await focusEditor.press('Enter');
    await focusEditor.pressSequentially(String.raw`\cite{focus:reference}`);
    await highlighting.locator('.latex-command').getByText(String.raw`\cite`, {exact:true}).waitFor();
    await highlighting.locator('.latex-key').getByText('focus:reference',{exact:true}).waitFor();
    assert.ok((await focusEditor.inputValue()).endsWith(String.raw`\cite{focus:reference}`));
    await focusEditor.fill(originalFocusDraft);
    assert.equal(await highlighting.getByText('focus:reference',{exact:true}).count(),0);
    const editorBox = await focusEditor.boundingBox();
    const manuscriptBox = await page.locator('#manuscriptPane').boundingBox();
    assert.ok(editorBox.x >= manuscriptBox.x + manuscriptBox.width - 1);
    await focusButton.click();
    assert.ok(await timerPopover.isVisible());
    await page.keyboard.press('Escape');
    assert.equal(await timerPopover.isVisible(),false);
    assert.ok(await focusEditor.isVisible());
    await splitView.click();
    assert.equal(await focusEditor.isVisible(),false);
    const focusReview = page.locator('#navReview');
    await focusReview.click();
    assert.equal(await focusReview.getAttribute('aria-expanded'),'true');
    assert.ok(await page.locator('#activeCardEl').isVisible());
    await page.getByRole('button',{name:/^(Add review questions|Review this passage)$/}).waitFor();
    const reviewOptions = page.locator('#focusReviewOptions');
    const reviewSummary = reviewOptions.locator('summary').first();
    const reviewLens = reviewOptions.getByRole('button',{name:/Harsh Critic/});
    assert.equal(await reviewLens.isVisible(),false);
    await reviewSummary.click();
    assert.ok(await reviewLens.isVisible());
    await page.keyboard.press('Escape');
    assert.equal(await reviewLens.isVisible(),false);
    assert.equal(await focusReview.getAttribute('aria-expanded'),'true');
    await reviewSummary.click();
    await focusBody.click({position:{x:(await focusBody.boundingBox()).width - 20,y:20}});
    assert.equal(await reviewLens.isVisible(),false);
    assert.equal(await focusReview.getAttribute('aria-expanded'),'true');
    await page.getByRole('button',{name:'Close AI Review',exact:true}).click();
    await page.getByRole('button',{name:'Exit focus',exact:true}).click();
    assert.ok(await page.locator('body > header').isVisible());
    assert.ok(await focusButton.evaluate(el => el.previousElementSibling.matches('.workspace-options')));
    assert.equal(await focusButton.getAttribute('aria-expanded'),'false');
    await page.locator('#reviewProgress > summary').click();
    await thesisButton.getByText('Project review · 0',{exact:true}).waitFor({state:'attached'});
    await thesisButton.click();
    await page.getByRole('heading',{name:'Project review',exact:true}).waitFor();
    await page.getByRole('heading',{name:'Where is the evidence?'}).waitFor();
    await page.getByText(/Methods · lines? .* · Reader · Answered/).waitFor();
    await page.getByLabel('Status',{exact:true}).selectOption('open');
    assert.equal(await page.getByRole('heading',{name:'Where is the evidence?'}).count(),0);
    await page.getByLabel('Status',{exact:true}).selectOption('all');
    assert.deepEqual([...new Set(thesisActions)],['status','inventory']);
    await page.getByText('Share questions with Git',{exact:true}).click();
    await page.getByRole('button',{name:'Export now',exact:true}).click();
    await page.getByText('Saved 1 questions to cowriter-questions.json.',{exact:true}).waitFor();
    await page.getByRole('button',{name:'Enable auto-export',exact:true}).click();
    await page.getByRole('button',{name:'Disable auto-export',exact:true}).waitFor();
    assert.equal(autoExportQuestions,true);
    await page.getByRole('button',{name:'Generation options',exact:true}).click();
    thesisProvider = 'chatgpt';
    const generation = page.locator('#projectReviewGeneration');
    await generation.getByRole('button',{name:'Refresh',exact:true}).click();
    await generation.getByText(/ChatGPT uses your plan and does not enforce/).waitFor();
    dismissNextDialog = true;
    await generation.getByRole('button',{name:'Generate questions'}).click();
    assert.equal(thesisActions.includes('start'),false);
    await generation.getByRole('button',{name:'Generate questions'}).click();
    await thesisButton.getByText('Project review · 1',{exact:true}).waitFor({state:'attached'});
    thesisProvider = 'local_vllm';
    await page.getByRole('heading',{name:'Would a forward reference help?'}).waitFor();
    await page.setViewportSize({width:390,height:768});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
    assert.ok(await page.locator('#reviewProgress > summary').isHidden());
    assert.ok(await page.locator('.narrow-tool-switcher').isVisible());
    assert.ok(await focusButton.isVisible());
    await page.getByRole('button',{name:'Unnecessary',exact:true}).click();
    await thesisButton.getByText('Project review · 0',{exact:true}).waitFor({state:'attached'});
    await page.getByRole('button',{name:'Close tool',exact:true}).click();
    await page.setViewportSize({width:1600,height:1100});
    const viewMenu = page.locator('.workspace-options > summary');
    const reference = page.locator('#referencePane');
    const referenceContent = reference.locator('#referenceContent');
    assert.equal(await viewMenu.textContent(),'View');
    assert.equal(await viewMenu.evaluate(el => el.parentElement.nextElementSibling.id),'writingTimerBadge');
    assert.equal(await page.locator('#toolsMenu #restartServerBtn').count(), 1);
    await viewMenu.click();
    assert.deepEqual(await page.locator('#viewModeGroup button').allTextContents(),['Section','Passage','Paragraph']);
    await page.getByRole('button',{name:'Two-pane',exact:true}).click();
    await referenceContent.getByText(blocks[1].content).waitFor();
    const activeCard = page.locator('#activeCardEl');
    assert.ok((await reference.boundingBox()).x >= (await activeCard.boundingBox()).x + (await activeCard.boundingBox()).width - 1);
    await reference.getByText('Choose block',{exact:true}).click();
    await reference.getByLabel('File',{exact:true}).selectOption(referenceFile);
    await reference.getByRole('button',{name:'Pin block',exact:true}).click();
    await referenceContent.getByText(referenceBlocks[0].content).waitFor();
    assert.equal(await page.locator('#fileSelect').inputValue(),file);
    await page.locator('#fileSelect').selectOption(referenceFile);
    await activeCard.getByText(referenceBlocks[0].content).waitFor();
    await reference.getByRole('heading',{name:'Pinned block'}).waitFor();
    await page.locator('#fileSelect').selectOption(file);
    await activeCard.getByText(blocks[0].content).waitFor();
    const fontPicker = page.getByLabel('Font', {exact:true});
    assert.ok(await fontPicker.evaluate(el => el.previousElementSibling.id === 'navContext'));
    await fontPicker.selectOption('georgia');
    assert.match(await activeCard.locator('#proseContainer').evaluate(el => getComputedStyle(el).fontFamily), /^Georgia/);
    assert.equal(await page.evaluate(() => localStorage.getItem('cowriter_prose_font')), 'georgia');
    await fontPicker.selectOption('lora');
    const arrowPosition = await page.evaluate(() => {
      const pane = document.getElementById('manuscriptPane');
      const body = document.getElementById('activeBody');
      body.style.minHeight = '2500px';
      const bounds = pane.getBoundingClientRect();
      const arrow = document.getElementById('nextBlockFooter');
      const before = arrow.getBoundingClientRect();
      pane.scrollTop = 600;
      const after = arrow.getBoundingClientRect();
      const position = {
        scroll:pane.scrollTop,
        drift:after.y - before.y,
        visible:after.top >= bounds.top && after.bottom <= bounds.bottom,
        grouped: [...arrow.parentElement.children].map(button => button.id),
      };
      body.style.removeProperty('min-height');
      pane.scrollTop = 0;
      return position;
    });
    assert.ok(arrowPosition.scroll > 0);
    assert.ok(arrowPosition.visible && Math.abs(arrowPosition.drift) < 2, JSON.stringify(arrowPosition));
    assert.deepEqual(arrowPosition.grouped, ['prevSectionFooter','prevBlockFooter','nextBlockFooter','nextSectionFooter']);
    const sectionIcon = await page.locator('#nextSectionFooter svg').boundingBox();
    const passageIcon = await page.locator('#nextBlockFooter svg').boundingBox();
    assert.ok(sectionIcon.width > passageIcon.width);
    assert.ok(await page.locator('#prevBlock').isDisabled());
    assert.ok(await page.locator('#prevBlockFooter').isDisabled());
    await page.locator('#nextBlockFooter').click();
    await referenceContent.getByText(referenceBlocks[0].content).waitFor();
    await activeCard.getByRole('button',{name:'Edit',exact:true}).click();
    assert.equal(await page.locator('#latexEditor').inputValue(),blocks[1].content);
    assert.equal(await reference.locator('textarea,[contenteditable=true]').count(),0);
    await activeCard.getByRole('button',{name:'Read',exact:true}).click();
    await page.setViewportSize({width:700,height:768});
    assert.ok((await reference.boundingBox()).y >= (await activeCard.boundingBox()).y + (await activeCard.boundingBox()).height - 1);
    await reference.getByRole('button',{name:'Follow next block',exact:true}).click();
    await referenceContent.getByText(/No next block/).waitFor();
    await page.locator('#prevBlock').click();
    await referenceContent.getByText(blocks[1].content).waitFor();
    await page.setViewportSize({width:1600,height:1100});
    await viewMenu.click();
    await page.getByRole('button',{name:'Single pane',exact:true}).click();
    assert.equal(await reference.isVisible(),false);
    console.log('PASS View placement, Restart in Tools, next block, cross-file pin, single editor and stacked reading');
    await viewMenu.click();
    await page.getByRole('button',{name:'Σ Questions',exact:true}).click();
    await page.getByRole('heading',{name:'Where is the evidence?'}).waitFor();
    assert.equal(await page.locator('#inspectorContent').getByLabel('Scope',{exact:true}).inputValue(),'passage');
    await page.getByRole('button',{name:'Open in AI Review',exact:true}).click();
    await page.locator('#q_ans_q0').waitFor();
    const review = page.getByRole('region',{name:'Review questions'});
    await page.locator('#focusReviewOptions > summary').click();
    await review.waitFor();
    assert.equal(await page.locator('#inspectorContent .review-question-text').first().evaluate(el => getComputedStyle(el).fontSize),'18px');
    assert.equal(await page.getByRole('region',{name:'Graph-informed questions'}).count(),0);
    assert.equal(await review.getByText('Add Saved Options by Lens:').count(),0);
    await review.getByRole('button',{name:'Personalized',exact:true}).click();
    const generate = review.getByRole('button',{name:'Generate personalized questions'});
    await generate.click();
    await review.getByLabel('Your review prompt').fill('Ask for the evidence behind my claim.');
    assert.equal(await page.locator('#q_ans_q0').count(),1);
    assert.equal(await page.locator('#calmReminders').isChecked(),false);
    assert.equal(await page.locator('#calmPercent').textContent(),'50%');
    assert.equal(calls.filter(p => p.includes('llm_') && p !== '/api/llm_status').length,0);
    assert.equal(contextRequests.length,0);
    console.log('PASS idle UI: no inference/audio; review ring and opt-in defaults');

    await generate.click();
    await page.evaluate(() => {runPartnerQuestions('personalized');});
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

    await page.evaluate(() => {
      llmStatus = {online:false,vllm_online:false,error:'HTTP Error 401: Unauthorized',
        config:{provider:'local_vllm',base_url:'http://127.0.0.1:8001/v1',model:'fixture'}};
      openPartnerTool('log');
    });
    await page.getByText('The configured endpoint rejected the credentials.',{exact:false}).waitFor();
    await page.getByRole('button',{name:'Use local Ollama defaults'}).click();
    assert.equal(await page.locator('#llmBaseUrlInput').inputValue(),'http://127.0.0.1:11434/v1');
    assert.equal(await page.locator('#llmModelInput').inputValue(),'qwen3:1.7b');
    assert.equal(modelSettingsSaved,null);
    await page.getByRole('button',{name:'Save & Probe'}).click();
    await page.getByText('Local model: Online',{exact:true}).waitFor();
    assert.equal(modelSettingsSaved.base_url,'http://127.0.0.1:11434/v1');
    assert.equal(modelSettingsSaved.model,'qwen3:1.7b');
    assert.equal(Object.hasOwn(modelSettingsSaved,'api_key'),false);
    assert.equal(await page.getByText('Copilot bridge unavailable',{exact:false}).count(),0);
    console.log('PASS local Ollama defaults and provider-specific connection errors');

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
    assert.equal(await page.locator('#writingResumeBadge').evaluate(el => el.hidden),false);
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#calmResume').isVisible(),true);
    await page.locator('#navReview').click();
    const resumePassage = page.locator('#resumePassage');
    assert.ok(await resumePassage.evaluate(el => el.closest('header')));
    await page.evaluate(() => stepBlock(1));
    await resumePassage.click();
    await page.waitForFunction(id => getActiveBlock()?.id === id && document.getElementById('resumePassage').hidden, blocks[0].id);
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

    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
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

    await page.getByRole('button',{name:'LaTeX',exact:true}).click();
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
    await page.locator('#discussionReader #explainQuestion').fill('Keep this discussion draft.');
    await page.locator('#navContext').click();
    assert.equal(await page.locator('#inspectorHeading').textContent(),'Context');
    assert.equal(await page.locator('#toolsBtn').getAttribute('aria-current'),null);
    await page.getByText('65% Match',{exact:true}).waitFor();
    assert.equal(contextRequests.at(-1).run_llm_synthesis,false);
    assert.equal(contextRequests.at(-1).draft,changed);
    contextResult = 'error';
    await page.getByRole('button',{name:'Find related passages',exact:true}).click();
    await page.getByText(/Context lookup failed: Fixture lookup unavailable/).waitFor();
    contextResult = 'empty';
    await page.getByRole('button',{name:'Find related passages',exact:true}).click();
    await page.getByText('No related passages found for this passage.').waitFor();
    contextResult = 'matches';
    await page.locator('#navReview').click();
    assert.equal(await page.locator('#discussionReader #explainQuestion').inputValue(),'Keep this discussion draft.');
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

    await page.locator('.workspace-options > summary').click();
    assert.ok(await page.locator('.workspace-options').getAttribute('open') !== null);
    const notesButton = page.getByRole('group',{name:'Manuscript tools'}).getByRole('button',{name:'Notes',exact:true});
    await notesButton.click();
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
    assert.equal(await page.locator('#readingMargin .reading-question-text').first().evaluate(el => getComputedStyle(el).fontSize),'20px');
    assert.equal(thesisActions.includes('trace'),false);
    await page.getByRole('button',{name:'Trace evidence',exact:true}).click();
    await page.getByText('No grounded issue found in the passages checked. 1 comparison checked.',{exact:true}).waitFor();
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
    await page.locator('#prose_sent_0').click();
    await page.locator('#readingMargin').waitFor();
    assert.equal(await page.locator('#navReview').getAttribute('aria-expanded'),'true');
    await page.locator('#reading-answer-margin-one').click();
    assert.equal(await page.locator('#q_ans_margin-one').count(),1);
    assert.equal(await page.locator('#q_ans_margin-one').evaluate(el => el === document.activeElement),true);
    await page.locator('#navSource').click();
    const sourceEditor = page.locator('#sourceEditor');
    const divider = page.getByRole('separator',{name:'Manuscript width'});
    const width = () => page.locator('#manuscriptPane').evaluate(el => el.clientWidth);
    const defaultWidth = await width();
    await divider.press('ArrowRight');
    assert.ok(await width() >= defaultWidth + 50);
    const bounds = await divider.boundingBox();
    const dragX = bounds.x + bounds.width / 2, dragY = bounds.y + 100;
    await page.mouse.move(dragX, dragY);
    await page.mouse.down();
    const wide = await width();
    await page.mouse.move(dragX - 100, dragY, {steps:4});
    await page.mouse.up();
    assert.ok(Math.abs(await width() - (wide - 100)) <= 2);
    const customWidth = await width();
    await page.locator('#navSource').click();
    assert.equal(await divider.isVisible(),false);
    await page.locator('#navSource').click();
    await divider.waitFor();
    await page.waitForFunction(expected => Math.abs(manuscriptPane.clientWidth - expected) <= 2, customWidth);
    await page.setViewportSize({width:700,height:768});
    assert.equal(await divider.isVisible(),false);
    await page.setViewportSize({width:1600,height:1100});
    await page.waitForFunction(expected => Math.abs(manuscriptPane.clientWidth - expected) <= 2, customWidth);
    await divider.press('Enter');
    assert.equal(await width(),defaultWidth);
    console.log('PASS manuscript resizing by drag or keyboard, with mobile fallback');
    await sourceEditor.fill(blocks[0].content + ' An unsaved source edit.');
    await page.locator('#prose_sent_0').click();
    const closeMargin = page.getByRole('button',{name:'Close reading margin'});
    await closeMargin.waitFor();
    assert.equal(await page.locator('#navSource').getAttribute('aria-expanded'),'true');
    assert.match(await sourceEditor.inputValue(),/An unsaved source edit\.$/);
    await closeMargin.press('Escape');
    assert.equal(await page.locator('#readingMargin').count(),0);
    assert.equal(await page.locator('#inspectorPane').isVisible(),true);
    await sourceEditor.fill(blocks[0].content);
    await page.locator('#navSource').click();
    console.log('PASS sentence selection preserves AI Review and LaTeX');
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

    traceFindsQuestion = true;
    await marker.click();
    const trace = page.locator('#readingMargin');
    await trace.getByRole('button',{name:'Trace evidence',exact:true}).click();
    await trace.getByText('Where is the paragraph mapping established?',{exact:true}).waitFor();
    const tone = trace.getByLabel('Question tone');
    await tone.selectOption('direct');
    await trace.getByText('Please address this directly:',{exact:true}).waitFor();
    assert.equal(thesisActions.includes('trace_tone'),false);
    await tone.selectOption('custom');
    await trace.getByLabel('Framing instructions').fill('Use a gentle tone.');
    await trace.getByRole('button',{name:'Apply tone',exact:true}).click();
    await trace.getByText('To help readers follow your reasoning:',{exact:true}).waitFor();
    await trace.getByText('Where is the paragraph mapping established?',{exact:true}).waitFor();
    await trace.getByText('Evidence trail',{exact:true}).click();
    await trace.getByRole('button',{name:'Open related passage',exact:true}).waitFor();
    await trace.getByRole('button',{name:'Open in Project review',exact:true}).click();
    const savedTrace = page.locator('#inspectorPane article[data-id="q-trace"]');
    await savedTrace.getByText('Where is the paragraph mapping established?',{exact:true}).waitFor();
    assert.equal(await savedTrace.getByLabel('Answer scope').inputValue(),'These linked passages');
    await page.evaluate(() => closeInspector());
    await marker.click();
    await trace.getByRole('button',{name:'Trace evidence',exact:true}).click();
    await trace.getByText('Evidence trail',{exact:true}).click();
    await trace.getByRole('button',{name:'Open related passage',exact:true}).click();
    await page.waitForFunction(id => getActiveBlock()?.id === id, blocks[1].id);
    console.log('PASS selected evidence trace, abstention, canonical Project review, and source navigation');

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
    const captionReview = figure.getByRole('button',{name:'AI Review',exact:true});
    assert.equal(await captionReview.isVisible(),false);
    await figure.getByRole('button',{name:'Inspect figure',exact:true}).click();
    await captionReview.waitFor();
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
    const priorFigureCalls = calls.filter(call => call === '/api/llm_analyze_figure').length;
    await captionReview.click();
    await page.getByRole('heading',{name:'Figures',exact:true}).waitFor();
    await page.locator('#inspectorPane').getByText('Figure & caption review',{exact:true}).waitFor();
    assert.equal(calls.filter(call => call === '/api/llm_analyze_figure').length,priorFigureCalls);
    await page.getByRole('button',{name:/Analyze Figure & Caption/}).click();
    const feedback = page.getByRole('region',{name:'Figure feedback'});
    await feedback.getByRole('heading',{name:'Clarifying questions'}).waitFor();
    assert.deepEqual(await feedback.getByRole('listitem').allTextContents(), [
      'What should readers notice first?', 'Look for the answer area.',
      'Add Figure~\\ref{fig:inspection}. <img src="bad">'
    ]);
    assert.equal(await feedback.locator('img').count(),0);
    await feedback.getByText('Text-only review. No image was sent with this result.').waitFor();
    await page.getByRole('button',{name:'Close tool',exact:true}).click();
    await focusButton.click();
    await timerPopover.waitFor();
    await focusButton.click();
    await stage.press('Enter');
    await captionReview.click();
    await page.locator('#inspectorPane').getByText('Figure & caption review',{exact:true}).waitFor();
    assert.ok(await page.locator('body').evaluate(el => el.classList.contains('writing-focus-mode')));
    assert.equal(calls.filter(call => call === '/api/llm_analyze_figure').length,priorFigureCalls + 1);
    await page.getByRole('button',{name:'Exit focus',exact:true}).click();
    await page.evaluate(() => {allBlocks = allBlocks.slice(1); setFilter('table');});
    assert.equal(await page.locator('#steppingStones button').count(),0);
    assert.match(await page.locator('#activeBody').textContent(),/No blocks/);
    assert.ok(await page.locator('#savePassage').isDisabled());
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
      if (['navModels','navCitations'].includes(id)) await page.locator('#toolsBtn').click();
      await page.locator('#'+id).click();
      assert.equal(await page.locator('#inspectorPane').isVisible(),true,id);
      assert.equal(await page.locator('#'+id).getAttribute('aria-expanded'),'true',id);
      if (['navModels','navCitations'].includes(id)) await page.locator('#toolsBtn').click();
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
    await page.locator('.workspace-options > summary').click();
    await page.locator('#calmHideContext').check();
    assert.equal(await page.locator('#nextPreview').isVisible(),false);
    await page.locator('#calmHideContext').uncheck();
    await page.locator('.workspace-options > summary').click();
    await page.evaluate(()=>setMode('edit'));
    const editor = page.locator('#latexEditor');
    await editor.fill('An unsaved manuscript draft.');
    await editor.evaluate(el=>el.setSelectionRange(3,10));
    const location = () => page.evaluate(()=>({
      block:getActiveBlock().id, scroll:document.querySelector('.focus-pane').scrollTop,
      selection:[latexEditor.selectionStart,latexEditor.selectionEnd],
    }));
    const beforeWriting = await location();
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#navWriting').getAttribute('aria-expanded'),'true');
    await page.locator('#calmNextNote').fill('Explain the neighboring proof.');
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#navWriting').getAttribute('aria-expanded'),'false');
    assert.equal(await editor.inputValue(),'An unsaved manuscript draft.');
    assert.deepEqual(await location(),beforeWriting);
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').press('Enter');
    assert.equal(await page.locator('#calmNextNote').inputValue(),'Explain the neighboring proof.');
    await page.getByRole('button',{name:'Close tool',exact:true}).click();
    assert.deepEqual(errors,[]);
    console.log('PASS compact navigation, on-demand previews, Writing session draft preservation and 390px layout');
    await page.setViewportSize({width:1366,height:900});
    await page.clock.install({time:new Date('2026-12-10T23:59:45-05:00')});
    await page.evaluate(async file => {setMode('view'); await jumpToThesisBlock(file,0);},file);
    const saves = calls.filter(p => p === '/api/save_block').length;
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    assert.equal(await page.locator('#inspectorContent').isVisible(),false);
    assert.equal(await page.locator('#writingSession').isVisible(),true);
    await page.getByRole('button',{name:'Turn into a task'}).click();
    assert.equal(await page.locator('#writingNewTask').inputValue(),'Explain the neighboring proof.');
    failTaskSave = true;
    await page.locator('#writingNewTask').press('Enter');
    await page.getByText('Fixture task write failed. Retry.',{exact:true}).waitFor();
    assert.equal(await page.locator('#passageTasks').textContent(),'Tasks · 0');
    failTaskSave = false;
    await page.locator('#writingNewTask').press('Enter');
    const task = page.locator('.writing-task').filter({hasText:'Explain the neighboring proof.'});
    await task.waitFor();
    assert.equal(await page.locator('#passageTasks').textContent(),'Tasks · 1');
    assert.equal(await page.locator('#writingMyDay').textContent(),'My Day · 1');
    assert.equal(await page.locator('#writingPlanned').textContent(),'Planned · 1');
    await page.getByRole('button',{name:'View in Planned'}).click();
    assert.equal(await task.getByRole('button',{name:'Details'}).evaluate(el=>el===document.activeElement),true);
    await page.locator('#writingMyDay').click();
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
    assert.equal(await page.locator('#passageTasks').textContent(),'Tasks · 0');
    assert.equal(await page.locator('#writingCompleted').evaluate(el=>el.open),false);
    await page.getByRole('button',{name:'Undo completion'}).click();
    await task.getByRole('button',{name:'Complete',exact:true}).waitFor();
    assert.equal(await page.locator('#passageTasks').textContent(),'Tasks · 1');
    await task.getByRole('button',{name:'Details'}).click();
    await page.getByRole('button',{name:'Delete task'}).click();
    await page.getByRole('button',{name:'Undo deletion'}).click();
    await task.waitFor();

    await page.clock.fastForward(16000);
    await page.getByRole('heading',{name:'Suggestions for today'}).waitFor();
    assert.equal(await page.locator('#writingMyDay').textContent(),'My Day · 0');
    assert.equal(await task.getByRole('button',{name:'Complete',exact:true}).count(),0);
    await task.getByRole('button',{name:'Add to My Day'}).click();
    await task.getByRole('button',{name:'Complete',exact:true}).waitFor();
    assert.equal(await page.getByRole('heading',{name:'Suggestions for today'}).count(),0);

    await page.locator('#toolsBtn').click();
    await page.locator('#toolsMenu').getByRole('button',{name:'Tasks',exact:true}).click();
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
    await page.locator('#narrowSource').click();
    assert.equal(await page.locator('#writingSession').isVisible(),false);
    assert.equal(await page.locator('#inspectorContent').isVisible(),true);
    assert.deepEqual(errors,[]);
    console.log('PASS planner lifecycle, write failure, local midnight, legacy read-only chapter list, passage links, and concurrent drafts');
    await page.setViewportSize({width:1366,height:900});
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    await page.locator('#writingPlanned').click();
    await task.getByRole('button',{name:'Schedule session'}).click();
    const schedule = page.getByRole('dialog',{name:'Schedule session'});
    await schedule.getByLabel('Session date').fill('2027-03-14');
    await schedule.getByLabel('Start time').fill('02:30');
    await schedule.getByRole('button',{name:'Preview calendar event'}).click();
    await schedule.getByText(/That local time does not exist/).waitFor();
    assert.equal(await schedule.getByRole('button',{name:'Download calendar event'}).isEnabled(),false);
    await schedule.getByLabel('Session date').fill('2027-11-07');
    await schedule.getByLabel('Start time').fill('01:30');
    await schedule.getByRole('button',{name:'Preview calendar event'}).click();
    await schedule.getByText(/This clock time occurs twice/).waitFor();
    await schedule.getByLabel('Which occurrence?').selectOption({label:'2: GMT-5'});
    await schedule.getByRole('button',{name:'Preview calendar event'}).click();
    assert.equal(await schedule.locator('#writingPreviewDescription').textContent(),'None');
    assert.equal(await schedule.locator('#writingPreviewAlarm').textContent(),'None');
    assert.match(await schedule.locator('#writingPreviewEnd').textContent(),/1:55 AM/);
    const downloadEvent = async () => {
      const download = page.waitForEvent('download');
      await schedule.getByRole('button',{name:'Download calendar event'}).click();
      return fs.readFileSync(await (await download).path(),'utf8').replace(/\r\n[ \t]/g,'');
    };
    failTaskSave = true;
    await schedule.getByRole('button',{name:'Save schedule'}).click();
    await schedule.getByText('Fixture task write failed. Retry.',{exact:true}).waitFor();
    assert.equal(await schedule.getByLabel('Start time').inputValue(),'01:30');
    failTaskSave = false;
    const firstExport = await downloadEvent();
    assert.match(firstExport,/DTSTART:20271107T063000Z\r\nDTEND:20271107T065500Z/);
    assert.doesNotMatch(firstExport,/DESCRIPTION|VALARM|chapter_test|Keep this note/);
    const uid = firstExport.match(/^UID:(.+)$/m)[1];
    await schedule.getByText('Optional calendar export content',{exact:true}).click();
    await schedule.getByLabel('Include task notes').check();
    await schedule.getByLabel('Include relative passage filename').check();
    await schedule.getByLabel('Add calendar reminder').check();
    await schedule.getByRole('button',{name:'Preview calendar event'}).click();
    const secondExport = await downloadEvent();
    assert.equal(secondExport.match(/^UID:(.+)$/m)[1],uid);
    assert.match(secondExport,/DESCRIPTION:Keep this note.+chapter_test\/sections\/test.tex/);
    assert.match(secondExport,/BEGIN:VALARM\r\nTRIGGER:-PT10M/);
    // Chromium can leave focus on the document after the download button is disabled.
    await page.evaluate(() => document.activeElement.blur());
    assert.equal(await page.evaluate(() => document.activeElement === document.body),true);
    await page.keyboard.press('Escape');
    await schedule.waitFor({state:'hidden'});
    assert.ok(await page.locator('#inspectorPane').isVisible());
    const scheduleButton = task.getByRole('button',{name:'Schedule session'});
    await page.waitForFunction(el => el === document.activeElement, await scheduleButton.elementHandle());
    console.log('PASS scheduling dialog, DST choices, failed-save retry, stable downloads and export privacy');

    await task.getByRole('button',{name:'Focus on task'}).click();
    const focus = page.getByRole('region',{name:'Focus',exact:true});
    assert.equal(await focus.locator('#writingFocusMinutes').inputValue(),'25');
    assert.equal(await focus.locator('#writingBreakMinutes').inputValue(),'5');
    await focus.getByLabel('Writing minutes').fill('1');
    await focus.getByLabel('Break minutes').fill('1');
    await page.evaluate(() => {
      window.fixtureSetItem = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key,value) {
        if (key.startsWith('cowriter:focus:')) throw new DOMException('Fixture denied timer storage','QuotaExceededError');
        return window.fixtureSetItem.call(this,key,value);
      };
    });
    await focus.getByRole('button',{name:'Start focus'}).click();
    await focus.getByRole('alert').filter({hasText:'Could not save the timer in browser storage.'}).waitFor();
    assert.equal(await focusCountdown.isVisible(),false);
    assert.equal(await focus.locator('#writingFocusMinutes').inputValue(),'1');
    await page.evaluate(() => { Storage.prototype.setItem = window.fixtureSetItem; });
    await focus.getByRole('button',{name:'Start focus'}).press('Enter');
    await focus.getByText('Focusing',{exact:true}).waitFor();
    await focusCountdown.waitFor();
    assert.match(await focusCountdown.textContent(),/^0[01]:/);
    assert.ok(await focusCountdown.evaluate(el => parseFloat(getComputedStyle(el).fontSize) >= 18));
    assert.ok(await focus.getByRole('timer').evaluate(el => parseFloat(getComputedStyle(el).fontSize) >= 40));
    await page.clock.fastForward(15000);
    await focus.getByRole('button',{name:'Pause',exact:true}).click();
    await focus.getByText('Paused',{exact:true}).waitFor();
    const remaining = await focus.getByRole('timer').textContent();
    assert.equal(await focusCountdown.textContent(),remaining);
    await focusButton.getByText('Paused',{exact:true}).waitFor();
    await page.clock.fastForward(3600000);
    assert.equal(await focus.getByRole('timer').textContent(),remaining);
    await page.getByRole('button',{name:'Exit focus',exact:true}).click();
    assert.equal(await focusCountdown.textContent(),remaining);
    await focusButton.click();
    assert.equal(await focus.getByRole('timer').textContent(),remaining);
    await focus.getByRole('button',{name:'Resume timer'}).click();
    await focus.getByText('Focusing',{exact:true}).waitFor();
    await page.reload();
    await page.waitForFunction(() => getActiveBlock() && !document.getElementById('writingTimerTime').hidden);
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    await focus.getByText('Focusing',{exact:true}).waitFor();

    const twin = await context.newPage();
    twin.on('pageerror', e => errors.push(e.message));
    const now = await page.evaluate(()=>Date.now());
    await twin.clock.install({time:now});
    await twin.goto(url);
    await twin.waitForFunction(() => getActiveBlock() && !document.getElementById('writingTimerTime').hidden);
    await twin.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await twin.locator('#navWriting').click();
    const twinFocus = twin.getByRole('region',{name:'Focus',exact:true});
    await twinFocus.getByText('Focusing',{exact:true}).waitFor();
    await Promise.all([page.clock.fastForward(60000),twin.clock.fastForward(60000)]);
    await Promise.all([focus.getByText('Focus finished',{exact:true}).waitFor(),twinFocus.getByText('Focus finished',{exact:true}).waitFor()]);
    assert.equal([await page.locator('#writingFocusAnnouncement').textContent(),await twin.locator('#writingFocusAnnouncement').textContent()].filter(Boolean).length,1);
    assert.equal(await focus.getByRole('button',{name:'Start break'}).isVisible(),true);
    assert.equal(projectTasks[0].completed_at,null);

    await page.reload();
    await page.waitForFunction(() => getActiveBlock());
    await page.locator('#toolsMenu').evaluate(el => {el.open = true;});
    await page.locator('#navWriting').click();
    await focus.getByText('Focus finished',{exact:true}).waitFor();
    assert.equal(await page.locator('#writingFocusAnnouncement').textContent(),'');
    await focus.getByRole('button',{name:'Continue writing'}).click();
    await focus.getByLabel('Extension in minutes').fill('2');
    await focus.getByRole('button',{name:'Start extension'}).click();
    await focus.getByText('Focusing',{exact:true}).waitFor();
    assert.match(await focus.getByRole('timer').textContent(),/^0[12]:/);
    const projectRequests = () => calls.filter(route => route === '/api/project/open').length;
    const beforeSwitch = projectRequests();
    await page.evaluate(() => { window.fixtureProjectSwitch = submitLocalProject('switch-project'); });
    const switchDialog = page.getByRole('dialog',{name:'Switch projects during a focus?'});
    await switchDialog.getByRole('button',{name:'Cancel switch'}).click();
    await page.evaluate(() => window.fixtureProjectSwitch);
    assert.equal(projectRequests(),beforeSwitch);
    await page.evaluate(() => { window.fixtureProjectSwitch = submitLocalProject('switch-project'); });
    await switchDialog.getByRole('button',{name:'Pause before switching'}).click();
    await page.evaluate(() => window.fixtureProjectSwitch);
    assert.equal(projectRequests(),beforeSwitch+1);
    assert.equal(await focus.locator('#writingFocusState').textContent(),'Ready', await page.locator('#toast').textContent());
    await page.locator('#projectSelectBtn').click();
    await page.getByRole('region',{name:'Recent projects'}).getByRole('button',{name:/Fixture manuscript/}).click();
    await focus.getByText('Paused',{exact:true}).waitFor();
    await focus.getByRole('button',{name:'Resume timer'}).click();
    await focus.getByText('Focusing',{exact:true}).waitFor();
    await page.evaluate(() => { window.fixtureProjectSwitch = submitLocalProject('switch-project'); });
    await switchDialog.getByRole('button',{name:'Keep running for Fixture manuscript'}).click();
    await page.evaluate(() => window.fixtureProjectSwitch);
    assert.equal(await focus.locator('#writingFocusState').textContent(),'Ready');
    assert.ok(await focusButton.isVisible());
    assert.equal(await focusCountdown.isVisible(),false);
    await page.evaluate(() => submitLocalProject('return-project'));
    await focus.getByText('Focusing',{exact:true}).waitFor();
    await page.clock.fastForward(121000);
    await focus.getByRole('button',{name:'Start break'}).click();
    await focus.getByText('On break',{exact:true}).waitFor();
    await page.clock.fastForward(61000);
    await focus.getByRole('button',{name:'Return to task'}).click();
    await page.getByRole('heading',{name:'Planned',exact:true}).waitFor();
    assert.equal(projectTasks[0].completed_at,null);
    await twin.close();
    await page.evaluate(async () => {
      const target = allBlocks.findIndex(block => block.status !== 'verified');
      if (target === -1) throw new Error('Expected an unreviewed fixture passage');
      jumpToFilteredPos(filteredIndices.indexOf(target));
      await saveCurrentBlock('verified');
    });
    assert.equal(await page.locator('#dailyReviewTarget').textContent(),'Reviewed today: 1 / 5');
    console.log('PASS deadline timer, reload, pause/resume, explicit extensions and breaks, single expiry across tabs, and project switching');
    await page.locator('#navSource').click();
    const linkedEditor = page.locator('#sourceEditor');
    const savedTex = await page.evaluate(() => getActiveBlock().content);
    const linkedTex = 'Repeated sentence.\nRepeated sentence. A final sentence.';
    const secondStart = linkedTex.lastIndexOf('Repeated sentence.');
    await linkedEditor.fill(linkedTex);
    await linkedEditor.evaluate((el, offset) => el.setSelectionRange(offset + 2,offset + 2), secondStart);
    await page.getByRole('button',{name:'Show in Live Render'}).click();
    const linkedSentence = page.locator('#prose_sent_1');
    assert.ok(await linkedSentence.evaluate(el => el.classList.contains('linked-source-location')));
    await linkedSentence.dblclick();
    await page.waitForFunction(([start,end]) => {
      const el = document.getElementById('sourceEditor');
      return el === document.activeElement && el.selectionStart === start && el.selectionEnd === end;
    }, [secondStart, secondStart + 'Repeated sentence.'.length]);
    linkPdfFixture = true;
    await page.locator('.live-render-links').getByRole('button',{name:'Show passage in PDF'}).click();
    await page.locator('#focusPdfOptions > summary').click();
    await page.getByText('PDF from draft',{exact:true}).waitFor();
    assert.equal(linkedPdfRequest.mode,'snippet');
    assert.equal(linkedPdfRequest.snippet,linkedTex);
    await page.getByRole('button',{name:'Go to Live Render',exact:true}).click();
    await page.waitForFunction(() => document.getElementById('prose_sent_1')?.classList.contains('linked-source-location'));
    assert.equal(await linkedEditor.inputValue(),linkedTex);
    await linkedEditor.fill(savedTex);
    await page.locator('#inspectorContent').getByRole('button',{name:'Show passage in PDF'}).click();
    await page.locator('#pdfViewerIframe[src$="#page=3&view=FitH"]').waitFor();
    assert.equal(linkedPdfRequest.mode,'section');
    await page.locator('#inspectorContent').getByRole('button',{name:'LaTeX view',exact:true}).click();
    await linkedEditor.waitFor();
    assert.equal(await linkedEditor.inputValue(),savedTex);
    assert.deepEqual(errors,[]);
    console.log('PASS bidirectional Live Render and LaTeX jumps, draft PDF and saved PDF page navigation');
    await page.getByRole('button',{name:'Close tool',exact:true}).click();
    await focusButton.click();
    await timerPopover.waitFor();
    const focusPdf = page.locator('#navPdf');
    await focusPdf.click();
    await page.getByRole('button',{name:'Compile PDF',exact:true}).click();
    const focusPdfFrame = page.locator('#pdfViewerIframe[src$="#page=3&view=FitH"]');
    await focusPdfFrame.waitFor();
    const focusManuscript = await page.locator('#manuscriptPane').boundingBox();
    assert.ok((await focusPdfFrame.boundingBox()).x >= focusManuscript.x + focusManuscript.width - 1);
    assert.equal(await focusPdf.getAttribute('aria-expanded'),'true');
    const pdfOptions = page.locator('#focusPdfOptions > summary');
    assert.equal(await page.locator('#pdfScope').isVisible(),false);
    await pdfOptions.click();
    assert.ok(await page.locator('#pdfScope').isVisible());
    await pdfOptions.click();
    await page.getByRole('button',{name:'LaTeX view',exact:true}).click();
    assert.equal(await linkedEditor.inputValue(),savedTex);
    await focusPdf.click();
    await focusPdfFrame.waitFor();
    await page.getByRole('button',{name:'Exit focus',exact:true}).click();
    assert.equal(await focusPdfFrame.isVisible(),true);
    await page.getByRole('button',{name:'Close PDF',exact:true}).click();
    blocks[0].status = 'needs_work';
    const lastBlock = blocks.at(-1);
    lastBlock.status = 'verified';
    await page.evaluate(index => reloadCurrentFile(index), lastBlock.index);
    const nextBlock = page.locator('#nextBlock');
    const previousSection = page.locator('#prevSectionFooter');
    const followingSection = page.locator('#nextSectionFooter');
    assert.ok(await nextBlock.isDisabled());
    assert.ok(await previousSection.isDisabled());
    await page.keyboard.press('Alt+ArrowDown');
    assert.equal(await page.locator('#fileSelect').inputValue(),file);
    await followingSection.click();
    await page.locator('#activeCardEl').getByText(referenceBlocks[0].content).waitFor();
    assert.ok(await followingSection.isDisabled());
    await previousSection.click();
    await page.waitForFunction(path => getActiveBlock()?.file === path && activePos === 0, file);
    assert.equal(await page.locator('#fileSelect').inputValue(),file);
    blocks[0].status = 'verified';
    lastBlock.status = 'unreviewed';
    await page.evaluate(index => reloadCurrentFile(index), lastBlock.index);
    await page.getByRole('button',{name:'Mark reviewed →',exact:true}).click();
    await nextBlock.filter({hasText:/^Next section$/}).waitFor();
    assert.equal(await page.locator('#nextBlockFooter').getAttribute('aria-label'), 'Next section');
    assert.equal(await page.locator('#fileSelect').inputValue(),file);
    await nextBlock.click();
    await page.locator('#activeCardEl').getByText(referenceBlocks[0].content).waitFor();
    assert.equal(await page.locator('#fileSelect').inputValue(),referenceFile);
    assert.ok(await nextBlock.isDisabled());
    console.log('PASS Next section requires all blocks reviewed, waits for an explicit click, and stops at the end');
    const focusPreviousSection = page.locator('#prevSectionFooter');
    const focusNextSection = page.locator('#nextSectionFooter');
    assert.ok(await focusPreviousSection.isVisible());
    await focusButton.click();
    await timerPopover.waitFor();
    await focusButton.click();
    assert.ok(await focusNextSection.isDisabled());
    await focusPreviousSection.click();
    await page.waitForFunction(path => getActiveBlock()?.file === path && activePos === 0, file);
    assert.ok(await focusPreviousSection.isDisabled());
    await focusNextSection.click();
    await page.waitForFunction(path => getActiveBlock()?.file === path && activePos === 0, referenceFile);
    assert.equal(await page.locator('#nextBlockFooter').getAttribute('aria-label'),'Next passage');
    await page.getByRole('button',{name:'Exit focus',exact:true}).click();
    await page.screenshot({path:'/tmp/refiner-ui-test/calm-ui.png',fullPage:true});
    await page.evaluate(async () => { await jumpToThesisBlock(chapters[0].files[0], 0); closeInspector(false); });
    const options = page.locator('#editingOptions > summary');
    const autosave = page.locator('#passageAutosave');
    await options.click();
    assert.equal(await autosave.isChecked(), false);
    await autosave.check();
    await options.click();
    await page.locator('#navSource').click();
    const autosaveEditor = page.locator('#sourceEditor');
    const autosaveText = await autosaveEditor.inputValue() + '\n% Autosave regression';
    const originalReviewStatus = blocks[0].status;
    await autosaveEditor.fill(autosaveText);
    await autosaveEditor.evaluate(el => el.setSelectionRange(3, 5));
    await page.waitForFunction(value => getActiveBlock()?.content === value, autosaveText);
    assert.deepEqual(await autosaveEditor.evaluate(el => [el.selectionStart, el.selectionEnd]), [3, 5]);
    assert.equal(blocks[0].status, originalReviewStatus);
    assert.equal(await page.locator('#liveRenderVersion').textContent(), 'Saved source');
    await options.click();
    await page.getByRole('button', {name:'Track changes', exact:true}).click();
    assert.match(await page.locator('#passageChanges ins').textContent(), /Autosave regression/);
    await page.locator('#passageChanges button').click();
    console.log('PASS opt-in autosave retains LaTeX selection and review state, and tracks edits against original source');
    console.log('All calm UI browser regressions passed.');
  } finally {await browser.close();server.close();}
}
main().catch(error => {console.error(error);server.close();process.exitCode=1;});
