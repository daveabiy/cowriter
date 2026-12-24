// SPDX-License-Identifier: AGPL-3.0-or-later
// Half-duplex turns. Capture is released before transcription, inference and playback.
window.StudioVoice = (() => {
  const $ = id=>document.getElementById(id);
  const main=$("studioVoice"), talk=$("studioTalk"), mute=$("studioMute"), interrupt=$("studioInterrupt");
  let session;
  function state(text) {
    $("studioSpeechState").textContent=text;
    const active=!!session;
    main.setAttribute("aria-pressed",active);
    main.textContent=active ? "End voice" : "Voice Mode";
    main.title=text;
    main.setAttribute("aria-description",text);
    talk.textContent=active ? "End voice" : "Voice Mode";
    mute.hidden=interrupt.hidden=!active || session.dictate;
    mute.textContent=session?.paused?"Resume":"Mute";
    $("studioDictate").textContent=session?.dictate?"Finish":"Dictate";
    $("studioDictate").disabled=active&&!session.dictate;
  }
  function release(s) {
    clearInterval(s.timer);
    s.stream?.getTracks().forEach(t=>t.stop());
    s.stream=null;
    s.context?.close().catch(()=>{});
    s.context=null;
  }
  function end(message="Voice off") {
    const s=session;
    session=null;
    if(s){
      s.abort.abort();
      if(s.question)$("agentStop").click();
      s.silence?.();
      if(s.recorder?.state==="recording")s.recorder.stop();
      release(s);
    }
    state(message);
  }
  async function speak(s,text) {
    if(!text || s.paused || s.discard || s!==session)return;
    const spoken=latexToSpokenProse(text).slice(0,2500);
    if(!spoken)return;
    state("Preparing local narration…");
    const response=await fetch("/api/voice/narrate",{method:"POST",signal:s.abort.signal,
      headers:{"Content-Type":"application/json"},body:JSON.stringify({text:spoken})});
    if(!response.ok)throw Error("Local narration unavailable. Check Piper and the selected voice.");
    const blob=await response.blob();
    if(s!==session || s.paused || s.discard)return;
    const url=URL.createObjectURL(blob), audio=new Audio(url);
    state("Speaking…");
    try {
      await new Promise((resolve,reject)=>{
        s.silence=()=>{audio.pause();resolve();};
        audio.onended=resolve;
        audio.onerror=()=>reject(Error("Narration playback failed."));
        audio.play().catch(reject);
      });
    } finally {s.silence=null;URL.revokeObjectURL(url);}
  }
  const shortcuts=new Map([
    ["show latex","LaTeX"],["open latex","LaTeX"],["show the latex","LaTeX"],
    ["open source","LaTeX"],["show pdf","PDF"],["show the pdf","PDF"],
    ["open review","Review"],["show context","Context"],["open notes","Notes"],
    ["show changes","Show Changes"],["show transcript","Show Transcript"],
    ["show tasks","Show Tasks"],["split below","Split below"],["split beside","Split beside"],
    ["enter focus mode","Focus writing"],["next passage","Next passage"],["previous passage","Previous passage"],
    ["open manuscript","Manuscript"],["open discussion","Discuss"],["open explain","Explain"]
  ]);
  async function route(s,text) {
    const cmd=text.toLowerCase().replace(/[.!?,]+$/,"").trim();
    const b=getActiveBlock();
    if(["end voice","stop listening","end voice mode"].includes(cmd))return end();
    if(cmd==="mute"){s.paused=true;state("Muted");return;}
    if(["read selection","read this paragraph","read this passage"].includes(cmd)) {
      const field=[$("sourceEditor"),$("latexEditor")].find(e=>e?.getClientRects().length && e.selectionEnd>e.selectionStart);
      return speak(s,field?field.value.slice(field.selectionStart,field.selectionEnd):draftContent);
    }
    const chapter=cmd.match(/^(?:go to|open) chapter (\d+)$/);
    const action=shortcuts.get(cmd) || [...StudioWorkspace.commands.keys()].find(k=>k.toLowerCase()===cmd);
    if(chapter || action) {
      if(b && (draftContent!==b.content || activeMode==="add" || titleEdit))throw Error("Finish the current draft before a voice navigation command.");
      if(chapter) {
        const idx=chapters.findIndex(c=>[c.title,c.id].some(t=>new RegExp("^(?:ch|chapter)[ _-]*0*"+Number(chapter[1])+"(?:\\D|$)","i").test(t)));
        if(idx<0)throw Error("Could not identify that chapter. Choose it in the outline.");
        $("chapterSelect").value=String(idx);
        await onChapterChange();
      } else await StudioWorkspace.commands.get(action)();
      return;
    }
    const ready=await StudioWorkspace.discuss();
    if(s!==session)return;
    if(!ready)return end("Select a model under Tools → Models for discussion.");
    const input=$("agentPrompt");
    if(input.value.trim() || $("agentAsk").disabled)throw Error("Finish the typed question first. The spoken text is in Transcript.");
    input.value=text;
    state("Waiting for Cowriter…");
    s.question=true;
    const answer=await $("agentAsk").onclick();
    s.question=false;
    if(s!==session)return;
    if(!answer)return end("Voice paused. Review the question or model status.");
    StudioWorkspace.transcript("Cowriter",answer);
    await speak(s,answer);
  }

  async function listen(s) {
    if(s!==session || s.paused || s.busy)return;
    s.busy=true;
    s.discard=false;
    try {
      if(!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)throw Error("Microphone unavailable. Use localhost or HTTPS.");
      if(voiceRecorder || voiceBusy || RefinerUX.microphoneBusy())throw Error("Finish the current recording first.");
      stopSectionReader();RefinerUX.stopQuestionSpeech();
      state("Waiting for microphone…");
      const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}});
      if(s!==session || s.paused || s.discard){stream.getTracks().forEach(t=>t.stop());return;}
      s.stream=stream;
      const rec=s.recorder=new MediaRecorder(stream), chunks=[];
      const done=new Promise((resolve,reject)=>{
        rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
        rec.onerror=()=>reject(Error("Recording failed."));
        rec.onstop=resolve;
      });
      const started=Date.now();
      let heard=0, analyzer, samples;
      if(!s.dictate) {
        const ctx=s.context=new AudioContext();
        analyzer=ctx.createAnalyser();
        ctx.createMediaStreamSource(stream).connect(analyzer);
        samples=new Float32Array(analyzer.fftSize);
      }
      rec.start();
      state(s.dictate?"Dictating… Select Finish when done.":"Listening… Pause to send a turn.");
      s.timer=setInterval(()=>{
        const now=Date.now();
        if(analyzer) {
          analyzer.getFloatTimeDomainData(samples);
          if(samples.some(x=>Math.abs(x)>.035))heard=now;
        }
        if(rec.state==="recording" && ((heard && now-heard>1100)||now-started>60000))rec.stop();
      },100);
      await done;
      release(s);
      if(s!==session || s.paused || s.discard)return;
      if(!heard&&!s.dictate)return end("No speech detected. Voice off.");
      state("Transcribing locally…");
      const response=await fetch("/api/voice/transcribe",{method:"POST",signal:s.abort.signal,
        headers:{"Content-Type":"application/octet-stream"},body:new Blob(chunks,{type:rec.mimeType})});
      const data=await response.json();
      if(s!==session || s.paused || s.discard)return;
      if(!response.ok || !data.text?.trim())throw Error(data.error||"No speech detected.");
      const text=data.text.trim();
      StudioWorkspace.transcript("You",text);
      if(s.dictate) {
        $("agentPrompt").value=[$("agentPrompt").value,text].filter(Boolean).join(" ");
        return end("Dictation ready for review.");
      }
      await route(s,text);
    } catch(error) {
      if(s===session) {
        const msg=error.name==="NotAllowedError"?"Microphone permission denied. Type instead.":error.message;
        end(msg);showToast(msg);
      }
    } finally {
      s.busy=false;
      if(session===s && !s.paused)setTimeout(()=>listen(s),200);
    }
  }
  async function start(dictate) {
    if(session)return end();
    const s=session={dictate,abort:new AbortController()};
    state("Starting…");
    if(!dictate)StudioWorkspace.idleDiscussion();
    const ready=!dictate || await StudioWorkspace.discuss();
    if(session!==s)return;
    if(dictate&&!ready)return end("Connect the Cowriter assistant before dictating.");

    listen(s);
  }
  main.onclick=talk.onclick=()=>start(false);
  $("studioDictate").onclick=()=>{if(session?.dictate){if(session.recorder?.state==="recording")session.recorder.stop();else end();}else start(true);};
  mute.onclick=()=>{
    if(!session)return;
    session.paused=!session.paused;
    if(session.paused){
      session.discard=true;
      if(session.recorder?.state==="recording")session.recorder.stop();
      session.silence?.();release(session);state("Muted");
    }else listen(session);
  };
  interrupt.onclick=()=>session?.silence?.();
  window.addEventListener("pagehide",()=>end());
  document.addEventListener("visibilitychange",()=>{if(document.hidden)end();});
  return {end,active:()=>!!session};
})();
