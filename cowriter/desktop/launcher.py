"""One loopback server and one private webview per desktop process."""
from contextlib import contextmanager
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
import threading
import urllib.request

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cowriter.desktop.runtime import Profile, ROOT
from cowriter.desktop import __version__


@contextmanager
def serve(profile):
    profile.configure()
    sys.path.insert(0, str(ROOT / "cowriter"))
    import server
    server.REFINER_DIR = ROOT / "cowriter"
    server.DEMO_DIR = profile.demo
    ticket = secrets.token_urlsafe(32)
    token = secrets.token_urlsafe(32)

    class Handler(server.RefinerHandler):
        _CSP_HEADER = server.RefinerHandler._CSP_HEADER.replace(" https://cdn.jsdelivr.net", "")

        def allowed(self):
            return (self.headers.get("Host") == host and
                    self.headers.get("Origin", origin) == origin and
                    self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin") and
                    cookie in self.headers.get("Cookie", "").split("; "))

        def do_GET(self):
            if self.path == "/" + ticket and self.headers.get("Host") == host:
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Set-Cookie", cookie + "; HttpOnly; SameSite=Strict; Path=/")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
            elif not self.allowed():
                self.send_error(403)
            elif self.path == "/desktop.js":
                self._send_file(ROOT / "cowriter/desktop/setup.js", "text/javascript")
            elif self.path in ("/", "/index.html"):
                html = (server.REFINER_DIR / "index.html").read_text("utf8")
                html = "\n".join(line for line in html.splitlines() if "cdn.jsdelivr.net/npm/katex" not in line)
                body = html.replace("</body>", '<script src="/desktop.js"></script></body>').encode()
                self.send_response(200)
                self._send_security_headers(is_html=True)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                super().do_GET()

        def do_POST(self):
            if not self.allowed() or self.headers.get("Origin") != origin:
                return self.send_error(403)
            if self.path.split("?")[0] in ("/api/restart", "/api/server/restart"):
                return self._send_json({"error": "Close and reopen Cowriter Studio."}, 409)
            if not self.path.startswith("/desktop/"):
                return super().do_POST()
            action = self.path[9:]
            if action == "status":
                return self._send_json({"first": not profile.settings.get("ready"),
                                        "version": __version__, "updates": profile.settings.get("updates", "manual")})
            if action == "inspect":
                tools = server.latex_env.discover_tools()
                ok, detail = server.latex_env.probe_compile_sandbox()
                return self._send_json({"tools": tools, "sandbox": ok, "detail": detail})
            if action == "ready":
                profile.save(ready=True)
            elif action == "reset":
                profile.prepare_demo(reset=True)
            elif action in ("folder", "compiler"):
                import webview
                paths = httpd.window.create_file_dialog(webview.FileDialog.FOLDER)
                if paths and action == "compiler":
                    if not any((Path(paths[0]) / name).is_file() for name in ("pdflatex", "pdflatex.exe")):
                        return self._send_json({"error": "Choose a folder containing pdfLaTeX."}, 400)
                    profile.save(tex=paths[0])
                return self._send_json({"path": paths[0] if paths else ""})
            elif action == "fullscreen":
                httpd.window.toggle_fullscreen()
            elif action in ("manual", "auto", "off"):
                profile.save(updates=action)
            elif action == "check" and profile.settings.get("updates") != "off":
                return self._send_json(check_update())
            else:
                return self.send_error(404)
            self._send_json({"ok": True})

    with server.ThreadedHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        httpd.profile = profile
        httpd.project_history_enabled = True
        host = f"127.0.0.1:{httpd.server_port}"
        origin = "http://" + host
        cookie = f"cw{httpd.server_port}={token}"
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
        thread.start()
        try:
            url = origin + "/" + ticket
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            with client.open(url, timeout=5) as response:
                if b"/desktop.js" not in response.read():
                    raise RuntimeError("Desktop interface unavailable")
            yield httpd, url
        finally:
            httpd.shutdown()
            thread.join()


def check_update():
    from packaging.version import Version
    suffix = "Windows-x64-Setup.exe" if os.name == "nt" else "Linux-x86_64.AppImage"
    try:
        with urllib.request.urlopen("https://api.github.com/repos/daveabiy/cowriter/releases/latest", timeout=5) as r:
            release = json.load(r)
        version = Version(release["tag_name"].lstrip("v"))
        if version > Version(__version__) and any(a["name"].endswith(suffix) for a in release["assets"]):
            return {"message": f"Version {version} available", "available": True}
        return {"message": "No newer compatible release found."}
    except (OSError, ValueError, KeyError):
        return {"message": "Could not check for updates."}


def main():
    if sys.stdout is None:
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if "--gui-smoke" in sys.argv:
        with tempfile.TemporaryDirectory() as home:
            for name in ("APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
                os.environ[name] = home
            run_window(Profile(), smoke=True)
    else:
        run_window(Profile())


def run_window(profile, smoke=False):
    with serve(profile) as (httpd, url):
        if "--smoke" in sys.argv:
            return
        import webview
        width, height = profile.settings.get("size", [1200, 800])
        window = httpd.window = webview.create_window("Cowriter Studio", url, width=width,
            height=height, min_size=(760, 540), confirm_close=True)
        def resized(width, height):
            profile.save(size=[width, height])
        window.events.resized += resized
        ready = threading.Event()
        if smoke:
            window.confirm_close = False

            def loaded():
                # Private WebKit can load setup even when editor initialization failed.
                # Run plain JS because the CSP disallows evaluate_js's eval wrapper.
                try:
                    deadline = time.monotonic() + 20
                    while time.monotonic() < deadline:
                        if window.run_js("""Boolean(document.getElementById('desktopSetup') &&
                                document.querySelector('#chapterSelect option') &&
                                document.querySelector('#fileSelect option') && getActiveBlock())"""):
                            ready.set()
                            break
                        time.sleep(.1)
                finally:
                    window.destroy()

            window.events.loaded += loaded
        webview.start(gui="edgechromium" if os.name == "nt" else "gtk", private_mode=True)
        if smoke and not ready.is_set():
            raise RuntimeError("The desktop editor did not load the example manuscript.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "Check WebView2 and access to your user profile.", "Cowriter Studio", 16)
        raise
