# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare ./run.sh in Chromium with the private GTK launcher on disposable manuscripts."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cowriter.desktop.launcher import Profile, serve


@contextmanager
def local_model():
    """Exercise provider discovery and chat without sending any data off the host."""
    class Model(BaseHTTPRequestHandler):
        def reply(self, body):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self.reply({"data": [{"id": "test-model"}]})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path != "/v1/chat/completions" or payload.get("model") != "test-model":
                return self.send_error(400)
            self.reply({"choices": [{"message": {"content": "Local test reply"}}]})

    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as model:
        os.environ.update(LLM_BASE_URL=f"http://127.0.0.1:{model.server_port}/v1", LLM_MODEL="test-model")
        thread = threading.Thread(target=model.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            model.shutdown()
            thread.join()


@contextmanager
def shell_server(directory):
    # run.sh sources a sibling .env. Keep real credentials and project settings out.
    directory.mkdir()
    shutil.copy2(ROOT / "run.sh", directory)
    (directory / "cowriter").symlink_to(ROOT / "cowriter", target_is_directory=True)
    shutil.copytree(ROOT / "demo", directory / "demo")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    env = dict(os.environ, COWRITER_PROJECT=str(directory / "demo"),
               COWRITER_PYTHON=sys.executable, COWRITER_ENV=str(directory / ".env"))
    process = subprocess.Popen(["./run.sh", "--fg", "--port", str(port)], cwd=directory, env=env)
    try:
        until = time.monotonic() + 15
        while True:
            try:
                with urllib.request.urlopen(url, timeout=1):
                    break
            except OSError:
                if process.poll() is not None or time.monotonic() > until:
                    raise
                time.sleep(.1)
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


def exercise(evaluate, project):
    def wait_for(expression, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if evaluate(expression):
                return
            time.sleep(.1)
        raise TimeoutError(expression)

    wait_for("!!(document.querySelector('#fileSelect option') && getActiveBlock())")
    script = (ROOT / "scripts/launcher_checks.js").read_text()
    evaluate("void (\n" + script + ")(" + json.dumps(str(project)) + ")")
    wait_for("!!window.checkResult", 120)
    result = json.loads(evaluate("JSON.stringify(window.checkResult)"))
    print(result, flush=True)
    assert "error" not in result, result
    assert "ParityMarker" in (project / "main.tex").read_text()
    assert (project / "example_latex/main.tex").is_file()
    return result


def native(project):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    import webview

    def choose_project():
        # Drive only the chooser in this test process, on GTK's main thread.
        for dialog in Gtk.Window.list_toplevels():
            if isinstance(dialog, Gtk.FileChooserDialog) and dialog.get_visible():
                if dialog.get_current_folder() != str(project):
                    dialog.set_current_folder(str(project))
                elif dialog.get_filenames() == [str(project)]:
                    dialog.response(Gtk.ResponseType.OK)
                    return False
        return True

    results = []
    profile = Profile()
    with serve(profile) as (httpd, url):
        window = httpd.window = webview.create_window("Cowriter parity", url)

        def loaded():
            try:
                results.append(exercise(window.run_js, project))
            finally:
                window.destroy()

        GLib.timeout_add(200, choose_project)
        window.events.loaded += loaded
        webview.start(gui="gtk", private_mode=True)
    assert results, "GTK test stopped before completing the manuscript checks"
    assert Profile().settings["project"] == str(project / "example_latex")
    return results[0]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright"))
        for key in list(os.environ):
            if key.startswith(("COWRITER_", "OPENROUTER_", "OVERLEAF_", "REFINER_", "VLLM_", "LLM_", "COPILOT_")):
                del os.environ[key]
        for key in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
            os.environ[key] = tmp
        projects = [base / name for name in ("Browser Δ", "Desktop Δ")]
        for project in projects:
            shutil.copytree(ROOT / "demo", project)
        with local_model(), shell_server(base / "shell") as url, sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.route("https://**/*", lambda route: route.abort())
            page.goto(url)
            expected = exercise(page.evaluate, projects[0])
            browser.close()
            actual = native(projects[1])
        assert actual == expected, (actual, expected)


if __name__ == "__main__":
    main()
