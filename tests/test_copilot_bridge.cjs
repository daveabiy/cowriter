/* Exercise the loopback HTTP bridge with a mocked VS Code language model. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const vm = require("node:vm");

async function main() {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "cowriter-bridge-"));
  const commands = new Map();
  let listener;
  let selections = 0;
  let requests = 0;
  let diagnostics = [];
  class CancellationTokenSource {
    constructor() { this.token = { cancelled: false }; }
    cancel() { this.token.cancelled = true; }
    dispose() {}
  }
  const mini = {
    id: "copilot/gpt-4o-mini",
    family: "gpt-4o-mini",
    vendor: "copilot",
    async sendRequest(messages, options, token) {
      requests++;
      return {
        text: (async function* () {
          await new Promise(resolve => setImmediate(resolve));
          assert.equal(token.cancelled, false);
          yield "OK";
        })(),
      };
    },
  };
  const haiku = {
    id: "copilot/claude-haiku-4.5",
    family: "claude-haiku-4.5",
    vendor: "copilot",
    async sendRequest(messages, options, token) {
      requests++;
      return {
        text: (async function* () {
          await new Promise(resolve => setImmediate(resolve));
          assert.equal(token.cancelled, false);
          yield "OK";
        })(),
      };
    },
  };
  const vscode = {
    workspace: { getConfiguration: () => ({ get: () => 0 }) },
    commands: { registerCommand: (id, callback) => commands.set(id, callback) },
    window: {
      createStatusBarItem: () => ({ show() {} }),
      showInformationMessage() {},
      showErrorMessage: message => diagnostics.push(message),
    },
    StatusBarAlignment: { Right: 1 },
    lm: {
      selectChatModels: async ({ vendor }) => {
        assert.equal(vendor, "copilot");
        selections++;
        return [mini, haiku];
      },
    },
    LanguageModelChatMessage: { User: text => ({ text }), Assistant: text => ({ text }) },
    CancellationTokenSource,
  };
  const bridgeModule = { exports: {} };
  const source = fs.readFileSync(path.join(__dirname, "../bridge/extension.js"), "utf8");
  vm.runInNewContext(source, {
    module: bridgeModule, Buffer, console, process, URL,
    setTimeout: () => 0,
    clearTimeout: () => {},
    require(name) {
      if (name === "vscode") return vscode;
      if (name === "os") return { homedir: () => temp };
      if (name === "http") return {
        createServer(handler) {
          const server = http.createServer(handler);
          listener = server;
          const listen = server.listen.bind(server);
          server.listen = (port, host, callback) => listen(0, host, callback);
          return server;
        },
      };
      return require(name);
    },
  });
  const bridge = bridgeModule.exports;
  try {
    await bridge.activate({ subscriptions: [] });
    const state = JSON.parse(fs.readFileSync(path.join(temp, ".cowriter_copilot_bridge.json")));
    const endpoint = "http://127.0.0.1:" + listener.address().port + "/v1";
    const headers = { Authorization: "Bearer " + state.token };
    const list = async () => (await fetch(endpoint + "/models", { headers })).json();
    const chat = model => fetch(endpoint + "/chat/completions", {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify({ model, messages: [{ role: "user", content: "Hi" }] }),
    });

    assert.equal((await list()).data.length, 2);
    assert.equal(selections, 1);
    await commands.get("cowriterBridge.authorize")();
    assert.deepEqual(diagnostics, []);
    assert.equal(selections, 2);
    assert.equal(requests, 1);
    assert.equal((await list()).data[0].id, mini.id);
    assert.equal((await list()).data[1].id, haiku.id);

    const success = await chat(haiku.id);
    assert.equal(success.status, 200);
    assert.equal((await success.json()).model, haiku.id);
    const unavailable = await chat("unknown");
    assert.equal(unavailable.status, 500);
    assert.match((await unavailable.json()).error.message, /unavailable/);
    assert.equal(requests, 2);
    console.log("Copilot bridge consent, model discovery, and explicit model routing passed.");
  } finally {
    bridge.deactivate();
    fs.rmSync(temp, { recursive: true, force: true });
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
