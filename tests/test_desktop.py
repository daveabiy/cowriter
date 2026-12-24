import json
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request

import pytest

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


def test_trusted_windows_pdf_session(monkeypatch, tmp_path):
    pdf = pytest.importorskip("pymupdf")
    import server as app
    from cowriter.desktop.launcher import serve

    isolate(monkeypatch, tmp_path)
    profile = Profile()
    monkeypatch.setattr(app, "_DATA_BASE", profile.data / "projects")
    monkeypatch.setattr(app, "DEMO_DIR", profile.demo)
    monkeypatch.setattr(app, "REFINER_DIR", ROOT / "cowriter")
    monkeypatch.setattr(profile, "configure", lambda: None)
    with pdf.open() as sample:
        sample.new_page().insert_text((60, 70), "Original sentence.")
        source = sample.tobytes()
    with serve(profile) as (server, url):
        origin = url.rsplit("/", 1)[0]
        client = build_opener(ProxyHandler({}), HTTPCookieProcessor())
        client.open(url).close()
        choices = iter([False, True, False])
        server.confirm_pdf = lambda title: next(choices)

        def post(route, data, content_type="application/json"):
            request = Request(origin + "/api/pdf_import/" + route, data,
                              {"Origin": origin, "Content-Type": content_type})
            with client.open(request, timeout=30) as response:
                return response.read()

        def denied(route, data, content_type="application/json"):
            with pytest.raises(HTTPError) as error:
                post(route, data, content_type)
            assert error.value.code == 403

        denied("inspect", b"%PDF-invalid", "application/pdf")
        imports = app._DATA_BASE / "pdf-imports"
        assert not imports.exists()
        result = json.loads(post("inspect", source, "application/pdf"))
        assert result["layout_only"] and result["inspection"]["pages"] == 1
        job = result["id"]
        denied("preview", json.dumps({"id": "other-" + "0" * 32, "page": 1}).encode())
        denied("convert", json.dumps({"id": job}).encode())
        preview = json.loads(post("preview", json.dumps({"id": job, "page": 1}).encode()))
        assert preview["blocks"][0]["text"] == "Original sentence."
        edit = {"page": 1, "block": 0, "text": "Edited."}
        data = post("export", json.dumps({"id": job, "edits": [edit]}).encode())
        with pdf.open(stream=data) as result:
            assert result[0].get_text().strip() == "Edited."
        assert (imports / job / "source.pdf").read_bytes() == source
        denied("inspect", source, "application/pdf")
