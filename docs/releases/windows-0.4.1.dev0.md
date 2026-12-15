# Cowriter Studio 0.4.1.dev0 · First Windows desktop preview

**Unsigned experimental build for Windows x64.** Windows may show “Unknown publisher” or block installation. Keep SmartScreen enabled. If Windows blocks the app, stop and consult your administrator. Test with copies of your work. Clean-machine installation and upgrade testing are incomplete.

Cowriter is a local scientific manuscript editor with LaTeX project navigation, a practice manuscript and saved-output notebook conversion. Editing does not require Python, Git, TeX or an AI account. Windows PDF compilation lacks the Linux isolation mechanism and is blocked by default. Save before closing. Unsaved drafts may be lost.

## Install

1. Download **one** Windows asset and **SHA256SUMS** from this release. The automatically generated source archives are for developers.
2. Compare the SHA-256 digest of your download with the matching line in SHA256SUMS. In PowerShell, from the download folder, run the command below for your file. Stop if the values differ. A match does not establish a trusted publisher.
3. For **Setup.exe**, open the installer and follow the per-user installation prompts. For **Portable.zip**, extract the entire archive and open Cowriter.exe inside the Cowriter folder. Keep the adjacent _internal directory. Both options require the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).
4. Choose **Explore the example manuscript**, edit the title, save and reopen the app. Use Ctrl+O to choose another folder. Under Project, select example.ipynb to try conversion. AI and update checks are optional.
5. Remove the installed edition in Windows Settings → Apps → Installed apps, or delete the extracted portable folder after closing Cowriter. Back up the writable example before deleting any profile data.

```powershell
Get-FileHash .\Cowriter-Studio-0.4.1.dev0-Windows-x64-Setup.exe -Algorithm SHA256
Get-FileHash .\Cowriter-Studio-0.4.1.dev0-Windows-x64-Portable.zip -Algorithm SHA256
```

[Matching source](https://github.com/daveabiy/cowriter/tree/3e92fe537ec3366ca76c9987d4c7d9a214b1424f) · [Build and tests](https://github.com/daveabiy/cowriter/actions/runs/49572870339) · [Privacy](https://github.com/daveabiy/cowriter/releases/download/v0.4.1.dev0/PRIVACY.md) · [Signing policy](https://github.com/daveabiy/cowriter/releases/download/v0.4.1.dev0/CODE_SIGNING.md)

Cowriter Studio is licensed under AGPL-3.0-or-later. See the matching source for licenses, notices and build scripts.
