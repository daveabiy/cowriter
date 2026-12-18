# Cowriter Studio desktop preview

These unsigned development builds are for testing with copies of manuscripts. See the [Windows preview installation guide](releases/windows-0.4.1.dev0.md), [privacy notice](../PRIVACY.md) and [signing policy](../CODE_SIGNING.md). Use the [source instructions](../README.md#quickstart) for an established workflow.

## First session

* On Windows x64, run Setup or extract the entire portable ZIP before opening Cowriter.exe. Keep the adjacent _internal folder. The installer checks for Microsoft Edge WebView2. The Windows runner built both packages. Clean-machine testing is pending.
* On Linux x86-64, open the Debian package with your package manager, or mark the AppImage executable in file properties and launch it. Both need GTK 3, WebKitGTK 4.1 and their GObject introspection data. The local candidates were built on Ubuntu 26.04 and may require newer libraries than your distribution provides.
* Choose **Explore the example manuscript**, select **Edit title**, change the title and save. Use **Setup** or Ctrl+, to return to setup. **Reset example** archives the old folder. Save first.
* Use Ctrl+O to choose a project directory. To try the notebook converter, open the example and choose **Project**. Select example.ipynb and convert its saved output. Cowriter does not execute notebook code.
* Save before closing. Reopening restores the last selected directory if it still exists. Browser recovery storage is tied to a temporary origin. Unsaved drafts may be lost on exit or a crash. Back up the project and user data before upgrades.
* Update checks default to manual. Select startup checks or disable checks in Setup. Review stable release notes and verify the checksum independently before installing a newer package. The app does not download or replace binaries.

## Test the Linux desktop from source

Close the old desktop process before starting the updated launcher. From the repository root with the desktop dependencies in .venv and matching system GTK bindings, run

```bash
PYTHONPATH=/usr/lib/python3/dist-packages .venv/bin/python cowriter/desktop/launcher.py
```

Choose **Setup → Open a LaTeX project** and select the directory containing the root .tex file. Both chapter and file selectors should populate. Test editing with the example before working on an original. In private WebKit windows without browser storage, the editor keeps layout preferences, recent folders and the focus timer in memory for the page lifetime. Save manuscript edits explicitly. The desktop profile still remembers the last opened folder.

### Compare with ./run.sh

The comparison needs Linux, the desktop dependencies listed below, Playwright with Chromium, TeX Live including latex-extra, Ghostscript, Poppler utilities, util-linux and working bubblewrap namespaces. With these installed, run

```bash
PYTHONPATH=/usr/lib/python3/dist-packages timeout 180 xvfb-run -a .venv/bin/python scripts/check_launcher_parity.py
```

This runs the checkout's shell script in a temporary directory without the checkout .env. Chromium opens the shell server. The private GTK window uses the desktop server and opens a second demo copy through the native folder picker. Both run the same checks. A failed assertion or timeout means the comparison failed. Neither launcher should modify your actual project. The shorter `--gui-smoke` check opens a disposable demo and requires populated selectors and a manuscript block.

| Coverage | What the comparison checks |
| --- | --- |
| Editor | Startup, project switching, chapter and file lists, navigation, preferences, save, search and backup |
| Research tools | Bibliography count, graph, template and question endpoints, planner task, focus timer and figure retrieval |
| Conversion | Sandboxed PDF compilation, PDF retrieval, inspection, first-page conversion, archive download and notebook conversion |
| AI | Diagnostics and one chat request to a temporary local OpenAI-compatible test endpoint. No live model or external account is needed. |

This comparison does not test external sign-in, Overleaf sync, speech hardware, real model output, GPU clusters, platform-specific installers or recovery after a crash. The shell's sharing, port control, SSH and background process flags are separate server administration features. Desktop keeps loopback-only access and does not source the shell .env. Browser CDN equation rendering and persistent browser storage also differ.

## PDF and AI options

The unsigned Windows **0.4.1.dev1** candidate includes the source-linked
Explain reader and exports, offline knowledge graph, interactive manuscript
graphs, rendered evidence, argument comparisons and Preserve Layout.
WebView2 asks where to save downloads. Use **Project → Import PDF → Open
Preserve Layout** with a trusted PDF. Windows asks for confirmation for each
upload before parsing it. The bundled PyMuPDF worker runs in a separate
process **without a sandbox**. Cancel if you do not trust the file. The
original upload stays in the local profile. Export edits before closing.
Windows does not provide the Linux PDF-to-LaTeX reconstruction pipeline.

Linux isolated PDF builds require working bubblewrap namespaces and TeX. Install [TeX Live](https://tug.org/texlive/) using your distribution, then check Setup again. Select a trusted directory containing pdflatex and restart for a custom installation. The chosen directory is added to the process search path. Never point it at an untrusted project. Install missing classes and packages through your TeX package manager or obtain the original local files from the author. Keep the original compiler choice for publisher templates.

Windows discovery covers PATH, common [MiKTeX](https://miktex.org/download) locations and TeX Live under C:\texlive. Windows lacks the existing Linux build sandbox. Leave isolated compilation blocked and use a supported Linux environment for PDF builds. Tectonic is listed when found. Its resource cache, bibliography workflow and package compatibility have not been validated. No managed compiler downloads are implemented.

AI is optional. From **Setup → Models & Activity**, select an existing provider, configure the endpoint and use **Save & Probe**. For a shared vLLM server, forward its port from a trusted machine, for example with `ssh -N -L 8001:127.0.0.1:8001 user@cluster`, and configure `http://127.0.0.1:8001/v1`. Remote providers can receive manuscript content and charge for usage. Existing provider storage and sign-in mechanisms remain in place. OS keychain integration and desktop callback testing are outstanding. Keep credentials out of manuscripts.

For WSL, HPC, Maxwell modules and remote browser access, continue using [run.sh and the source workflow](../README.md#quickstart). Leave the server on loopback and forward its printed port over SSH. Desktop startup ignores the browser launcher's bind address and port.

## Architecture and data

The CLI uses the working directory, a checkout-relative demo and .env, port-specific history and optional Bash and Git tools. The desktop entry point configures the environment before importing the same server. It serves the same editor with a small setup script, removes remote KaTeX tags and uses a random loopback port. Math source remains editable, but offline typeset equation previews need local KaTeX assets. The launcher checks the HTML before opening pywebview. A private session cookie, exact Host and POST Origin checks protect local operations. No application Python object is exposed to JavaScript. Treat local processes as trusted. Loopback cookies are shared across ports within a browser profile.

The desktop profile stores settings in %APPDATA%/Cowriter Studio or XDG_CONFIG_HOME/cowriter. Demo copies, project history and per-project state use %LOCALAPPDATA%/Cowriter Studio or XDG_DATA_HOME/cowriter. Linux defaults are ~/.config and ~/.local/share respectively. Existing ~/.cowriter state is left in place. Automatic migration, independent log and build-cache placement and multi-instance coordination are incomplete. Removing the application leaves the profile and manuscripts intact.

A PyInstaller directory bundle keeps the interpreter and assets together without single-file extraction. Nuitka would add a native compiler toolchain. pywebview uses system rendering engines and avoids an Electron Chromium distribution or a Tauri Rust build. Inno Setup provides per-user shortcuts, upgrade identity and uninstall support with less packaging machinery than a WiX MSI. AppImage supports portable use. Debian packages declare system libraries. Neither Linux format guarantees compatibility with older glibc versions.

## Reproduce from the checkout root

Use a native x64 builder. The version comes from cowriter/desktop/__init__.py. The release workflow compares tags against that value. It only uploads candidates. Direct dependencies are pinned, transitive dependencies still need a lock.

Windows PowerShell with Python 3.12, Inno Setup 6 on PATH and WebView2 installed

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r packaging/requirements.txt pytest
.venv\Scripts\python.exe -m pytest -q tests/test_desktop.py
.venv\Scripts\python.exe scripts/build_desktop.py
Get-FileHash dist\*.exe,dist\*.zip -Algorithm SHA256
```

Ubuntu with system Python 3.12 or newer matching python3-gi

```bash
sudo apt-get install python3-venv python3-gi python3-gi-cairo gir1.2-webkit2-4.1 squashfs-tools curl xvfb xauth
/usr/bin/python3 -m venv .venv
.venv/bin/python -m pip install -r packaging/requirements.txt pytest
.venv/bin/python -m pytest -q
PYTHONPATH=/usr/lib/python3/dist-packages .venv/bin/python scripts/build_desktop.py
(cd dist && sha256sum *.AppImage *.deb > SHA256SUMS && sha256sum -c SHA256SUMS)
dist/*.AppImage --appimage-extract-and-run --smoke
timeout 60 xvfb-run -a dist/Cowriter/Cowriter --gui-smoke
```

The build verifies a pinned digest for the [AppImage runtime](https://github.com/AppImage/type2-runtime/releases). If the continuous release changes, provide a matching binary through APPIMAGE_RUNTIME or review the new release before changing the digest. For Chromium acceptance testing, install Playwright in .venv, run `.venv/bin/python -m playwright install chromium`, then `.venv/bin/python scripts/check_desktop_browser.py`. For startup failures, run the unpacked executable with --smoke to isolate backend and resource loading, then inspect build/Cowriter/warn-Cowriter.txt for missing GUI modules.

## Distribution review

Keep LICENSE, NOTICE and LICENSES with the bundle. Provide matching source for each distributed revision. Review the [PyInstaller license exception](https://pyinstaller.org/en/stable/license.html), [pywebview license](https://github.com/r0x0r/pywebview), [platform dependencies](https://pywebview.flowrl.com/guide/installation.html), [WebView2 runtime detection](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution), [Inno Setup notice requirements](https://jrsoftware.org/files/is/license.txt), [AppDir layout](https://docs.appimage.org/packaging-guide/manual.html) and [Debian copyright guidance](https://www.debian.org/doc/debian-policy/ch-docs.html). Complete a bundled library and runtime notice audit, sign the packages and validate installations, upgrades and removal before public distribution.
