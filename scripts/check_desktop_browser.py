"""Optional Chromium acceptance check using the desktop HTTP interface."""
import os
from pathlib import Path
import sys
import tempfile
import time
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cowriter.desktop.launcher import Profile, serve

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
    for key in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA"):
        os.environ[key] = tmp
    profile = Profile()
    with serve(profile) as (_, url):
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda error: print("Browser error", error))
        page.on("response", lambda r: print(r.status, r.url.split("/")[-1]) if r.status >= 400 else None)
        page.goto(url)
        page.locator('#desktopSetup [data-action=demo]').click()
        page.locator("#fileSelect option").first.wait_for(state="attached")
        deadline = time.monotonic() + 10
        while not page.evaluate("!!getActiveBlock()"):
            assert time.monotonic() < deadline
            time.sleep(.05)
        print(page.evaluate("getActiveBlock().file"))
        page.evaluate("""async () => {
          draftContent += ' % desktop smoke test';
          await saveCurrentBlock();
        }""")
        assert any(b'desktop smoke test' in p.read_bytes() for p in profile.demo.rglob("*.tex"))
        page.reload()
        page.locator("#fileSelect option").first.wait_for(state="attached")
        deadline = time.monotonic() + 10
        while not page.evaluate("!!getActiveBlock()"):
            assert time.monotonic() < deadline
            time.sleep(.05)
        assert not page.locator('#desktopSetup').is_visible()
        page.locator('#projectSelectBtn').click()
        page.locator('#notebookSource').select_option('example.ipynb')
        page.locator('button[onclick="convertSelectedNotebook()"]').click()
        page.locator("#projectNavLabel").filter(has_text="example_latex").wait_for()
        assert (profile.demo / "example_latex/main.tex").exists()
        browser.close()
