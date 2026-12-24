// SPDX-License-Identifier: AGPL-3.0-or-later
const vscode = require("vscode");
const http = require("http");
const fs = require("fs");
const path = require("path");
const os = require("os");
const crypto = require("crypto");

let server = null;
const DEFAULT_PORT = 8003;
const DEFAULT_MODEL = "gpt-4o-mini";
let activePort = DEFAULT_PORT;
let statusBarItem = null;
// Random per-session bearer token; Cowriter reads it from the state file.
const BRIDGE_TOKEN = crypto.randomBytes(24).toString("hex");

function getStateFilePaths() {
  return [path.join(os.homedir(), ".cowriter_copilot_bridge.json")];
}

function writeBridgeState(port, models) {
  const payload = JSON.stringify(
    {
      port,
      token: BRIDGE_TOKEN,
      base_url: `http://127.0.0.1:${port}/v1`,
      pid: process.pid,
      updated_at: new Date().toISOString(),
      models: models.map((m) => ({
        id: m.id,
        name: m.name,
        family: m.family,
        vendor: m.vendor,
        maxInputTokens: m.maxInputTokens,
      })),
    },
    null,
    2
  );
  for (const p of getStateFilePaths()) {
    try {
      fs.writeFileSync(p, payload, { encoding: "utf8", mode: 0o600 });
      fs.chmodSync(p, 0o600);
    } catch (_) {}
  }
}

let authorizedModels = [];

function pickModel(requestedId = DEFAULT_MODEL) {
  if (authorizedModels.length === 0) {
    throw new Error("Run 'Cowriter: Authorize & Test GitHub Copilot Bridge' in VS Code and allow access.");
  }
  const exact = authorizedModels.find((model) => model.id === requestedId);
  const family = authorizedModels.find((model) => model.family === requestedId);
  if (exact || family) return exact || family;
  throw new Error("Copilot model '" + requestedId + "' is unavailable. Select an available model in Cowriter.");
}

function pickRoutineModel() {
  if (authorizedModels.length === 0) {
    throw new Error("Run 'Cowriter: Authorize & Test GitHub Copilot Bridge' in VS Code and allow access.");
  }
  const candidates = [
    (model) => String(model.id || "").toLowerCase().includes("haiku-3.5"),
    (model) => String(model.family || "").toLowerCase().includes("haiku-3.5"),
    (model) => String(model.id || "").toLowerCase().includes("haiku-4.5"),
    (model) => String(model.family || "").toLowerCase().includes("haiku-4.5"),
    (model) => String(model.id || "").toLowerCase().includes("haiku-5.5"),
    (model) => String(model.family || "").toLowerCase().includes("haiku-5.5"),
    (model) => String(model.id || "").toLowerCase().includes("haiku"),
    (model) => String(model.family || "").toLowerCase().includes("haiku"),
    (model) => String(model.id || "").toLowerCase().includes("gpt-4o-mini"),
    (model) => String(model.family || "").toLowerCase().includes("gpt-4o-mini"),
  ];
  for (const candidate of candidates) {
    const model = authorizedModels.find(candidate);
    if (model) return model;
  }
  throw new Error("No supported Haiku or GPT-4o-mini Copilot model is available.");
}

function extractTextContent(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content
      .map((part) => {
        if (typeof part === "string") return part;
        if (part && part.type === "text" && typeof part.text === "string") {
          return part.text;
        }
        return "";
      })
      .filter(Boolean)
      .join("\n");
  }
  return String(content || "");
}

function buildLmMessages(rawMessages) {
  const out = [];
  const systemParts = [];

  for (const m of rawMessages || []) {
    const role = (m.role || "user").toLowerCase();
    const text = extractTextContent(m.content);
    if (!text) continue;
    if (role === "system" || role === "developer") {
      systemParts.push(text);
    } else if (role === "assistant") {
      if (systemParts.length > 0) {
        out.push(vscode.LanguageModelChatMessage.User(systemParts.join("\n\n")));
        systemParts.length = 0;
      }
      out.push(vscode.LanguageModelChatMessage.Assistant(text));
    } else {
      const combined =
        systemParts.length > 0 ? `${systemParts.join("\n\n")}\n\n${text}` : text;
      systemParts.length = 0;
      out.push(vscode.LanguageModelChatMessage.User(combined));
    }
  }

  if (systemParts.length > 0) {
    out.push(vscode.LanguageModelChatMessage.User(systemParts.join("\n\n")));
  }
  if (out.length === 0) {
    out.push(vscode.LanguageModelChatMessage.User("Hello"));
  }
  return out;
}

function sendJson(res, status, obj) {
  const body = Buffer.from(JSON.stringify(obj), "utf8");
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": body.length,
  });
  res.end(body);
}

function isAuthorized(req) {
  if (req.headers.origin) return false; // block browser-originated requests
  const auth = String(req.headers.authorization || "");
  const given = Buffer.from(auth);
  const want = Buffer.from(`Bearer ${BRIDGE_TOKEN}`);
  return given.length === want.length && crypto.timingSafeEqual(given, want);
}

async function handleRequest(req, res) {
  if (!isAuthorized(req)) {
    sendJson(res, 401, { error: { message: "Unauthorized" } });
    return;
  }

  const url = new URL(req.url || "/", `http://127.0.0.1:${activePort}`);

  if (req.method === "GET" && (url.pathname === "/v1/models" || url.pathname === "/models")) {
    try {
      const models = authorizedModels;
      const data = models.map((m) => ({
        id: m.id || m.family,
        object: "model",
        created: Math.floor(Date.now() / 1000),
        owned_by: m.vendor || "copilot",
        name: m.name || m.id || m.family,
        family: m.family || m.id,
        max_input_tokens: m.maxInputTokens || 64000,
      }));
      sendJson(res, 200, { object: "list", data });
    } catch (err) {
      sendJson(res, 500, { error: { message: String(err.message || err) } });
    }
    return;
  }

  if (
    req.method === "POST" &&
    (url.pathname === "/v1/chat/completions" || url.pathname === "/chat/completions")
  ) {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", async () => {
      try {
        const body = JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
        const model = await pickModel(body.model);
        const lmMessages = buildLmMessages(body.messages || []);
        const cts = new vscode.CancellationTokenSource();
        const cancel = () => { if (!res.writableEnded) cts.cancel(); };
        res.once("close", cancel);
        try {
          const response = await model.sendRequest(
            lmMessages,
            {
              justification:
                "Cowriter uses GitHub Copilot as your scientific Socratic writing partner, grammar/notation checker, and figure auditor.",
            },
            cts.token
          );

          let text = "";
          for await (const fragment of response.text) {
            text += fragment;
          }

          sendJson(res, 200, {
            id: `chatcmpl-copilot-${Date.now()}`,
            object: "chat.completion",
            created: Math.floor(Date.now() / 1000),
            model: model.id || model.family,
            choices: [
              {
                index: 0,
                message: { role: "assistant", content: text },
                finish_reason: "stop",
              },
            ],
          });
        } finally {
          res.off("close", cancel);
          cts.dispose();
        }
      } catch (err) {
        const msg = String(err && err.message ? err.message : err);
        const hint =
          msg.toLowerCase().includes("permission") ||
          msg.toLowerCase().includes("consent") ||
          msg.toLowerCase().includes("user action")
            ? " (In VS Code, run command 'Cowriter: Authorize & Test GitHub Copilot Bridge' via Ctrl+Shift+P and click Allow.)"
            : "";
        sendJson(res, 500, {
          error: {
            message: msg + hint,
            code: err && err.code ? err.code : "copilot_bridge_error",
          },
        });
      }
    });
    return;
  }

  sendJson(res, 404, { error: { message: "Not found" } });
}

function startBridgeServer(portToTry, maxRetries = 10) {
  return new Promise((resolve, reject) => {
    const srv = http.createServer(handleRequest);
    srv.on("error", (err) => {
      if (err.code === "EADDRINUSE" && maxRetries > 0) {
        resolve(startBridgeServer(portToTry + 1, maxRetries - 1));
      } else {
        reject(err);
      }
    });
    srv.listen(portToTry, "127.0.0.1", () => {
      activePort = portToTry;
      resolve(srv);
    });
  });
}

async function authorizeInteractive() {
  try {
    if (!server) throw new Error("The bridge listener could not start. Check the VS Code Extension Host log.");
    if (!vscode.lm || typeof vscode.lm.selectChatModels !== "function") {
      throw new Error("This VS Code version does not expose the language model API.");
    }
    const models = await vscode.lm.selectChatModels({ vendor: "copilot" });
    if (!models.length) {
      authorizedModels = [];
      writeBridgeState(activePort, authorizedModels);
      throw new Error("No Copilot models are available. Install GitHub Copilot Chat in this VS Code host and sign in.");
    }
    authorizedModels = models;
    const model = pickRoutineModel();
    const cts = new vscode.CancellationTokenSource();
    let out = "";
    try {
      const resp = await model.sendRequest(
        [vscode.LanguageModelChatMessage.User("Reply with 'OK'.")],
        { justification: "Allow Cowriter to send scientific review prompts to GitHub Copilot." },
        cts.token
      );
      for await (const chunk of resp.text) out += chunk;
    } finally {
      cts.dispose();
    }
    authorizedModels = models;
    writeBridgeState(activePort, authorizedModels);
    vscode.window.showInformationMessage(
      `Cowriter Copilot Bridge authorized and ready on http://127.0.0.1:${activePort}/v1 (${models.length} Copilot models available, active test: ${model.id || model.family} -> ${out.trim().slice(0, 20)})`
    );
  } catch (err) {
    vscode.window.showErrorMessage(
      `Cowriter Copilot Bridge authorization failed: ${err.message || err}`
    );
  }
}

async function activate(context) {
  const cfgPort =
    vscode.workspace.getConfiguration("cowriterBridge").get("port") || DEFAULT_PORT;
  try {
    server = await startBridgeServer(Number(cfgPort));
    try {
      if (vscode.lm && typeof vscode.lm.selectChatModels === "function") {
        authorizedModels = await vscode.lm.selectChatModels({ vendor: "copilot" });
      }
    } catch (err) {
      authorizedModels = [];
      console.warn("Cowriter Copilot model discovery needs sign-in or consent:", err);
    }
    writeBridgeState(activePort, authorizedModels);

    statusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      100
    );
    statusBarItem.text = `$(hubot) Cowriter Copilot :${activePort}`;
    statusBarItem.tooltip = `Cowriter GitHub Copilot Bridge active at http://127.0.0.1:${activePort}/v1 (Click to authorize/test)`;
    statusBarItem.command = "cowriterBridge.authorize";
    statusBarItem.show();
    context.subscriptions.push(statusBarItem);

    const refreshDiscovery = async () => {
      try {
        if (!vscode.lm || typeof vscode.lm.selectChatModels !== "function") return;
        const models = await vscode.lm.selectChatModels({ vendor: "copilot" });
        authorizedModels = models;
        writeBridgeState(activePort, models);
      } catch (_) {}
    };
    const retryTimers = [
      setTimeout(refreshDiscovery, 5000),
      setTimeout(refreshDiscovery, 30000),
    ];
    context.subscriptions.push({
      dispose: () => retryTimers.forEach(clearTimeout),
    });
  } catch (err) {
    console.error("Failed to start Cowriter Copilot Bridge:", err);
  }

  context.subscriptions.push(
    vscode.commands.registerCommand(
      "cowriterBridge.authorize",
      authorizeInteractive
    ),
    vscode.commands.registerCommand("cowriterBridge.status", async () => {
      let models = authorizedModels;
      try {
        if (vscode.lm && typeof vscode.lm.selectChatModels === "function") {
          models = await vscode.lm.selectChatModels({ vendor: "copilot" });
          authorizedModels = models;
          writeBridgeState(activePort, models);
        }
      } catch (_) {
        models = [];
        authorizedModels = [];
        writeBridgeState(activePort, []);
      }
      vscode.window.showInformationMessage(
        `Cowriter Copilot Bridge listening on http://127.0.0.1:${activePort}/v1 — ${models.length} Copilot models detected: ${models.map((m) => m.id || m.family).join(", ")}`
      );
    })
  );
}

function deactivate() {
  if (server) {
    try {
      server.close();
    } catch (_) {}
    server = null;
  }
}

module.exports = { activate, deactivate };
