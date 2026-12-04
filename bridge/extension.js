// SPDX-License-Identifier: AGPL-3.0-or-later
const vscode = require("vscode");
const http = require("http");
const fs = require("fs");
const path = require("path");
const os = require("os");
const crypto = require("crypto");

let server = null;
let activePort = 8002;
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

let modelsCache = { at: 0, models: [], pending: null };
const MODELS_TTL_MS = 60000;

async function fetchCopilotModels() {
  if (!vscode.lm || typeof vscode.lm.selectChatModels !== "function") {
    return [];
  }
  let models = await vscode.lm.selectChatModels({ vendor: "copilot" });
  if (!models || models.length === 0) {
    models = await vscode.lm.selectChatModels({});
  }
  return models || [];
}

async function listCopilotModels() {
  const fresh = Date.now() - modelsCache.at < MODELS_TTL_MS;
  if (modelsCache.models.length > 0) {
    if (!fresh && !modelsCache.pending) {
      modelsCache.pending = fetchCopilotModels()
        .then((m) => {
          if (m.length) modelsCache = { at: Date.now(), models: m, pending: null };
        })
        .catch(() => {})
        .finally(() => {
          modelsCache.pending = null;
        });
    }
    return modelsCache.models;
  }
  const models = await fetchCopilotModels();
  if (models.length) modelsCache = { at: Date.now(), models, pending: null };
  return models;
}

async function pickModel(requestedId) {
  const models = await listCopilotModels();
  if (models.length === 0) {
    throw new Error(
      "No GitHub Copilot chat models found in VS Code. Make sure GitHub Copilot Chat is signed in and active."
    );
  }
  if (requestedId) {
    const reqLower = String(requestedId).toLowerCase();
    const exact = models.find(
      (m) =>
        (m.id && m.id.toLowerCase() === reqLower) ||
        (m.family && m.family.toLowerCase() === reqLower) ||
        (m.name && m.name.toLowerCase() === reqLower)
    );
    if (exact) return exact;
    const partial = models.find(
      (m) =>
        (m.id && m.id.toLowerCase().includes(reqLower)) ||
        (m.family && m.family.toLowerCase().includes(reqLower)) ||
        (m.name && m.name.toLowerCase().includes(reqLower))
    );
    if (partial) return partial;
  }
  // Prefer high-capability default models when none or unknown is requested
  const preferred = [
    "gemini-4-argon",
    "claude-sonnet-5.5",
    "claude-opus-5.5",
    "gpt-6.2-sol",
    "gpt-4o",
    "claude-3.5-sonnet",
  ];
  for (const pref of preferred) {
    const found = models.find(
      (m) =>
        (m.family && m.family.toLowerCase().includes(pref)) ||
        (m.id && m.id.toLowerCase().includes(pref))
    );
    if (found) return found;
  }
  return models[0];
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
      const models = await listCopilotModels();
      writeBridgeState(activePort, models);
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
        req.on("close", () => cts.cancel());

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
    const model = await pickModel();
    const cts = new vscode.CancellationTokenSource();
    const resp = await model.sendRequest(
      [vscode.LanguageModelChatMessage.User("Reply with 'OK'.")],
      {
        justification:
          "Allow Cowriter to send Socratic writing & LaTeX review prompts to GitHub Copilot.",
      },
      cts.token
    );
    let out = "";
    for await (const chunk of resp.text) {
      out += chunk;
    }
    const models = await listCopilotModels();
    writeBridgeState(activePort, models);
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
    vscode.workspace.getConfiguration("cowriterBridge").get("port") || 8002;
  try {
    server = await startBridgeServer(Number(cfgPort));
    const models = await listCopilotModels();
    writeBridgeState(activePort, models);

    if (vscode.lm && typeof vscode.lm.onDidChangeChatModels === "function") {
      context.subscriptions.push(
        vscode.lm.onDidChangeChatModels(async () => {
          const updated = await listCopilotModels();
          writeBridgeState(activePort, updated);
        })
      );
    }

    statusBarItem = vscode.window.createStatusBarItem(
      vscode.StatusBarAlignment.Right,
      100
    );
    statusBarItem.text = `$(hubot) Refiner Copilot :${activePort}`;
    statusBarItem.tooltip = `Cowriter GitHub Copilot Bridge active at http://127.0.0.1:${activePort}/v1 (Click to authorize/test)`;
    statusBarItem.command = "cowriterBridge.authorize";
    statusBarItem.show();
    context.subscriptions.push(statusBarItem);
  } catch (err) {
    console.error("Failed to start Cowriter Copilot Bridge:", err);
  }

  context.subscriptions.push(
    vscode.commands.registerCommand(
      "cowriterBridge.authorize",
      authorizeInteractive
    ),
    vscode.commands.registerCommand("cowriterBridge.status", async () => {
      const models = await listCopilotModels();
      writeBridgeState(activePort, models);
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
