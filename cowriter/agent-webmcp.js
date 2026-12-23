// SPDX-License-Identifier: AGPL-3.0-or-later
// Keep browser API differences out of the editor and tool policy.
window.CowriterSiteTools = (() => {
  function host() {
    if (window.toolManager?.registerTool) return window.toolManager;
    return [document.modelContext, navigator.modelContext].find(api => api?.registerTool);
  }

  async function register(tools, execute, signal) {
    const api = host();
    if (!api) throw new Error("WebMCP unavailable");
    for (const {name, description, inputSchema} of tools) {
      if (signal.aborted) return;
      if (api === window.toolManager) {
        await api.registerTool({name, naturalLanguageProperties: {description, inputSchema},
          execute: args => execute(name, args)}, {signal});
      } else {
        await api.registerTool({name, description, inputSchema, async execute(args) {
          const result = await execute(name, args);
          return {content: [{type: "text", text: JSON.stringify(result)}], isError: !result.ok};
        }}, {signal});
        if (api.unregisterTool) {
          const remove = () => {
            try { Promise.resolve(api.unregisterTool(name)).catch(() => {}); } catch { /* already removed */ }
          };
          if (signal.aborted) remove();
          else signal.addEventListener("abort", remove, {once:true});
        }
      }
    }
  }
  return {available: () => Boolean(host()), register};
})();
