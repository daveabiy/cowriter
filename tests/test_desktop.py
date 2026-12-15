import json
import subprocess
import sys

from cowriter.desktop.runtime import Profile, ROOT


def isolate(monkeypatch, tmp_path):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "LOCALAPPDATA", "APPDATA"):
        monkeypatch.setenv(name, str(tmp_path / "Writer Δ" / name))


def test_demo_survives_upgrade_and_reset(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path)
    profile = Profile()
    original = (ROOT / "demo/main.tex").read_bytes()
    (profile.demo / "main.tex").write_bytes(b"practice")
    profile.save(ready=True)
    again = Profile()
    assert again.settings["ready"]
    assert (again.demo / "main.tex").read_bytes() == b"practice"
    again.prepare_demo(reset=True)
    assert (again.demo / "main.tex").read_bytes() == original
    assert next(again.data.glob("Previous example */main.tex")).read_bytes() == b"practice"
    assert json.loads((again.demo / "example.ipynb").read_text())["cells"]


def test_desktop_session(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    subprocess.run([sys.executable, "-c", """
from cowriter.desktop.launcher import Profile, serve
from urllib.request import build_opener, ProxyHandler, HTTPCookieProcessor, Request
from urllib.error import HTTPError
with serve(Profile()) as (server, url):
    origin = url.rsplit('/', 1)[0]
    client = build_opener(ProxyHandler({}), HTTPCookieProcessor())
    def denied(request):
        try:
            client.open(request)
        except HTTPError as error:
            assert error.code == 403
        else:
            raise AssertionError('Expected access denied')
    denied(origin + '/')
    assert b'desktop.js' in client.open(url).read()
    assert b'desktopSetup' in client.open(origin + '/desktop.js').read()
    denied(Request(origin + '/desktop/ready', b'', {'Origin':'https://example.org'}))
    assert b'first' in client.open(Request(origin + '/desktop/status', b'', {'Origin':origin})).read()
assert server.fileno() == -1
"""], cwd=tmp_path, check=True, timeout=30)
