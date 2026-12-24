// SPDX-License-Identifier: AGPL-3.0-or-later
// No direct editor access. The only capability passed here belongs to the active grant.
window.CowriterChat = (() => {
  const $ = id => document.getElementById(id);
  const input = $("agentPrompt"), messages = $("agentMessages"), progress = $("agentProgress");

  function line(label, text) {
    const title = document.createElement("strong"), body = document.createElement("p");
    title.textContent = label;
    body.textContent = text;
    messages.append(title,body);
    messages.scrollTop = messages.scrollHeight;
  }

  async function connect({project, tools, signal, manual, execute}) {
    let history = [], pending = null;
    const manifest = tools.map(({name,description,inputSchema}) => ({name,description,inputSchema}));
    const request = async (body, abort) => {
      const response = await fetch("/api/agent/turn", {method:"POST",signal:abort,
        headers:{"Content-Type":"application/json"},body:JSON.stringify({project,...body})});
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Model unavailable.");
      return data;
    };
    const info = manual ? null : await request({action:"destination"},signal);
    signal.throwIfAborted();
    if (info && !info.supported) throw new Error("Choose a local model, OpenRouter or ChatGPT in Models first.");
    const label = manual ? "Manual exchange" : info.provider+" / "+info.model;
    const clear = () => {
      history = [];
      input.value = "";
      messages.replaceChildren();
      progress.textContent = "";
      if (manual) line("Copy these instructions into your other chat",
        'Ask for one tool at a time using only JSON {"name":"get_active_passage","args":{}}. Wait for my result. Available tools: '+JSON.stringify(manifest));
    };
    const busy = value => {
      $("agentAsk").disabled = $("agentClear").disabled = value;
      $("agentStop").hidden = !value || manual;
    };
    const stop = () => pending?.abort();
    signal.addEventListener("abort",() => {
      stop();
      $("agentConversation").hidden = true;
      $("agentAsk").onclick = $("agentStop").onclick = $("agentClear").onclick = null;
      messages.replaceChildren();
      input.value = progress.textContent = "";
    },{once:true});
    $("agentPromptLabel").textContent = manual ? "Review and paste one JSON tool request" : "Ask "+label;
    $("agentAsk").textContent = manual ? "Run request" : "Ask";
    $("agentClear").onclick = clear;
    $("agentStop").onclick = stop;
    $("agentConversation").hidden = false;
    clear();
    busy(false);

    async function runCall(call, abort) {
      abort.throwIfAborted();
      if (!call || !manifest.some(t => t.name === call.name)) throw new Error("Tool outside this grant.");
      line("Tool",call.name);
      const result = await execute(call.name,call.args);
      abort.throwIfAborted();
      if (!result.ok) throw new Error(result.error.code);
      return result;
    }

    $("agentAsk").onclick = async () => {
      const question = input.value.trim();
      if (!question || pending || signal.aborted) return;
      if (!manual && !confirm("Send this question, recent conversation and requested tool results to "+
        label+"? Up to six model requests may consume credits."+
        (info.provider === "chatgpt" ? " ChatGPT plan usage has no enforced output-token cap." : ""))) return;
      const recorded = window.StudioHistory?.capture();
      pending = new AbortController();
      const abort = pending.signal;
      busy(true);
      try {
        if (manual) {
          const result = await runCall(JSON.parse(question),abort);
          line("Review before copying into another chat",JSON.stringify(result));
          input.value = "";
          return;
        }
        line("You",question);
        input.value = "";
        const observations = [];
        for (let round=1; round<=6; round++) {
          progress.textContent = "Waiting for "+label+" · "+round+" of 6";
          const decision = await request({action:"turn",confirmed:true,destination:info.destination,
            packet:{round,question,history,tools:manifest,observations}},abort);
          abort.throwIfAborted();
          if (decision.answer) {
            recorded?.("Assistant discussion generated");
            line("Cowriter",decision.answer);
            history = [...history,{question:question.slice(0,1200),answer:decision.answer.slice(0,2000)}].slice(-3);
            progress.textContent = "";
            return decision.answer;
          }
          for (const call of decision.calls) {
            const result = await runCall(call,abort);
            observations.push({call,result});
          }
        }
        throw new Error("Round limit reached.");
      } catch (error) {
        if (!signal.aborted) progress.textContent = abort.aborted ?
          "Stopped. An already sent request may still complete." : error.message;
      } finally {
        pending = null;
        if (!signal.aborted) busy(false);
      }
    };
  }
  return {connect};
})();
