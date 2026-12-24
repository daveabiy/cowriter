# Cowriter Studio privacy notice

15 December 2026 · Windows desktop preview 0.4.1.dev0

You can edit a local manuscript and convert saved notebook outputs without creating a Cowriter account. The desktop app runs a server on your computer's loopback interface. Cowriter has no built-in usage analytics or automatic crash reporting in this preview.

## What stays on the computer

* Saving edits changes your selected project. Notebook conversion creates files in the chosen destination. Files on shared drives or in cloud-synced folders follow that service's access and sync settings.
* The app records the last project path, setup choices and window size under `%APPDATA%\Cowriter Studio`. The writable example, project state, backups, writing tasks, review history, logs and build files are under `%LOCALAPPDATA%\Cowriter Studio`. Logs and backups can contain paths and document text.
* Optional sign-in can store tokens on disk. OpenRouter keys can be kept in project state outside the manuscript. ChatGPT profiles default to `~/.config/cowriter/chatgpt` unless configured otherwise. The interface can save an Overleaf token in web storage. Do not rely on Windows Credential Manager or encrypted storage in this preview. Use a private computer account.
* The source/browser edition also uses browser storage for drafts and preferences and normally keeps project state under `~/.cowriter`. Browser recovery data may be unavailable after a desktop restart. The optional History timeline stores recent event names, timestamps, relative source locations and content hashes per project in browser storage. Clear History in the workspace or clear browser storage to remove it. See [workspace history](docs/workspace-v2.md#reading-and-history) for its limits.

## Connections and controls

| Feature | What can leave your device | How to limit it |
| --- | --- | --- |
| Updates | GitHub receives a request for the latest release, including ordinary network metadata such as your IP address. The check sends no manuscript, project path or provider credentials. | Manual by default. Choose Disabled under Setup to prevent checks. |
| Models and sign-in | Connection tests and status checks can contact configured endpoints. AI requests can include prompts, manuscript context, citations or selected images. Providers also receive authentication and connection information. A local bridge may forward requests to a cloud service. | Skip sign-in and remote models. Verify where a model runs before using it with confidential material. |
| Literature tools | OpenAlex and Crossref can receive search queries, publication titles and identifiers such as DOIs. | Avoid online lookups for sensitive work. |
| Repository sync | Git or Overleaf servers receive authentication information and project data according to the operation. | Use local folders without sync. |
| External resources | Opening links contacts the destination. The source web interface can fetch math assets from jsDelivr. The desktop preview removes those CDN tags. | Avoid external links and use local resources. |

GitHub handles release downloads. Windows, WebView2 and other installed software may make their own network requests. External services apply their own privacy and retention policies. For sensitive work, confirm institutional requirements before using online features.

## Removing data and reporting concerns

Save your work, disconnect providers and revoke credentials at the provider. Close Cowriter before deleting local state. Uninstalling leaves your projects and profile in place. Copy the example and any backups you want to keep before removing the directories above. Clear browser storage separately where applicable. Removing local files does not delete copies held by third parties.

For a suspected data exposure, use [GitHub private vulnerability reporting](https://github.com/daveabiy/cowriter/security/advisories/new) if enabled. Never post credentials, private manuscripts or unredacted logs in a public issue.
