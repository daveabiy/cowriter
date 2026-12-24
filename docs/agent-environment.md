# Cowriter Agent Environment v1

All three connection modes are opt-in. Browser site tools are experimental and off by default. They run in a private local Cowriter tab with a compatible WebMCP host. The feature does not install an agent, enable a microphone, expose a remote server or make a cloud browser reach localhost.

## Choose a connection

Open **Tools → Agent access** on a private local project. All modes use the same permission levels, scientific tools, activity list and revision review. Only one session runs per tab. Disconnect before switching modes.

- **Cowriter assistant** works without WebMCP. Configure a model under **Tools → Models**, select a saved Source passage or grant project access, and start a session. Ask a question and check the provider confirmation. The agent can request tools within the grant, including navigation. Each question sends the prompt, up to three recent conversation pairs and requested observations to the chosen provider. Clear conversation removes chat history. Disconnect to also clear tool grants and proposals.
- **Browser site tools** registers the selected tools with a compatible WebMCP host. Availability depends on the browser and agent. This is the only mode that registers browser tools.
- **Another chat tab** is a manual exchange. Copy the displayed instructions into another chat. Paste one proposed JSON request back into Cowriter, review it and choose **Run request**. Inspect the result before copying it out. No browser extension, public tunnel or automatic link to ChatGPT.com is installed.

For example, try `{"name":"get_active_passage","args":{}}` in manual mode.

The built-in assistant accepts strict JSON decisions from configured local OpenAI-compatible endpoints, OpenRouter or ChatGPT sign-in. Copilot routing remains separate. It limits each question to six requests, at most two tool calls per nonfinal round and a 48,000-byte model input packet per request. A change to the model, provider or endpoint requires reconnection. Stop prevents further rounds but cannot recall a sent request or stop a separate review worker. A malformed response stops the turn. No automatic provider fallback occurs.

## Try a synthetic manuscript

1. Open a disposable demo copy in a compatible browser. In Source, select a saved LaTeX paragraph. Finish editing or save the draft first.
2. Open **Tools → Agent access**. The first level pins only the current source selection. The second permits project evidence and navigation. The third adds revision proposals and requests for whole-project review. Choose the third for the full demonstration.
3. Enable site tools and close the dialog. Check which tools the browser lists. If the browser lacks WebMCP, the control remains disabled.
4. Ask the agent to read the selected paragraph, compare the variables with Chapter 2, report unresolved meanings, and propose a revision citing the returned evidence IDs. Ask it to leave the proposal pending.
5. Open the agent indicator to inspect the original and suggested LaTeX, rationale and excerpts. Reject the suggestion or accept it into the current draft. Acceptance by itself does not schedule autosave. Subsequent editing follows the ordinary autosave preference. Review the draft before saving.
6. Disconnect to revoke the callbacks and clear session records. Reloading or switching projects also ends access. Accepted drafts follow ordinary recovery rules. Stop any ongoing inference separately in Project review.

A browser agent may see rendered text and operate ordinary controls independently of site tool permissions. A confirmation inside that same browser cannot establish who clicked it. Use a disposable project for testing. Content returned to an external agent may reach its provider, even when Cowriter performs only local lookup.

## Tool contract

Calls return `{ok:true, tool, data}` or `{ok:false, error:{code}}`. Discover the live input schemas from the browser. Calls are serialized per grant. A second overlapping call returns `BUSY`.

| Tool | Scope and behaviour |
|---|---|
| `get_workspace_state` | Read grant level, allowed tools and draft state. |
| `get_active_passage` | Read saved source text up to 12,000 characters. With project access an empty selection uses the active block. The latest issued passage ID is the proposal target. |
| `get_document_structure` | List up to 100 project chapter entries and up to 100 indexed document headings. |
| `search_context` | Literal, case-insensitive search in the bounded Explain include tree. Optional chapter filter uses the project chapter ID. A TeX chapter heading inside one file can differ from a project chapter. |
| `inspect_definitions` | Inspect symbols on selected lines. Compare scoped definitions with candidates from other scopes. An unresolved symbol is not evidence that no definition exists. |
| `inspect_citations` | Check bibliography key resolution, shared keys and explicit references. A shared key alone does not establish support. |
| `navigate_to_passage` | Resolve a returned evidence or heading ID to a current editor block. Navigation is blocked during unsaved edits, restrictive filters or modal dialogs. |
| `get_review_findings` | Read saved project review questions without starting inference. |
| `propose_revision` | Supply the latest passage ID, replacement, rationale and optional evidence IDs. No tool can accept or save a revision. |
| `get_proposal_outcome` | Check pending, rejected, stale or accepted-into-draft status. Acceptance does not indicate a successful file save. |
| `create_review_task` | Request the existing whole-project review worker with provider confirmation. If already running, return its progress. This is separate from local evidence lookup. |
| `get_task_status` | Inspect the current review by task ID. Earlier runs are not archived by this adapter. |

The browser owns the live selection, tool grant and temporary proposals. The private observation route validates the current repository, discovered file, block and source hash. The existing scientific index supplies evidence. The review route retains its own project and provider checks. No generic command executor is exposed.

## Offline verification

Run from the checkout with Playwright Chromium installed and a disposable profile.

```bash
PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright" HOME="$(mktemp -d)" .venv/bin/python -m pytest -q tests/test_agent_environment.py
```

The test uses synthetic TeX, a simulated WebMCP host, a fixture conversation provider and a fixture review worker. It exercises all three connection modes. It does not certify a particular ChatGPT build, actual model output or desktop webview support.
