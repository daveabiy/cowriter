"""Run from the checkout root in a native build environment."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root))
from cowriter.desktop import __version__ as version

cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
       "--name", "Cowriter", "--paths", "cowriter", "--collect-data", "webview"]
for package in ("playwright", "faster_whisper", "piper", "torch", "numpy", "pytest", "IPython", "matplotlib", "scipy"):
    cmd.extend(["--exclude-module", package])
for path in ("cowriter/*.js", "cowriter/*.css", "cowriter/index.html", "cowriter/desktop/setup.js",
             "cowriter/fonts", "cowriter/vendor/explain", "demo", "LICENSE", "LICENSES", "NOTICE"):
    target = path if Path(path).is_dir() else str(Path(path).parent)
    cmd.extend(["--add-data", f"{path}:{target}"])
if sys.platform == "linux":
    import gi
    cmd.extend(["--collect-submodules", "gi.overrides", "--hidden-import", "gi._gi"])
elif sys.platform == "win32":
    cmd.extend(["--collect-all", "pymupdf", "--copy-metadata", "PyMuPDF"])
subprocess.run(cmd + ["cowriter/desktop/launcher.py"], check=True)
bundle = root / "dist/Cowriter"
with tempfile.TemporaryDirectory() as home:
    env = dict(os.environ, HOME=home, LOCALAPPDATA=home, APPDATA=home)
    for key in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME"):
        env.pop(key, None)
    subprocess.run([bundle / ("Cowriter.exe" if os.name == "nt" else "Cowriter"), "--smoke"],
                   env=env, cwd=home, check=True, timeout=30)
if os.name == "nt":
    shutil.make_archive(f"dist/Cowriter-Studio-{version}-Windows-x64-Portable", "zip", "dist", "Cowriter")
    subprocess.run(["iscc", f"/DVersion={version}", "packaging/windows/cowriter.iss"], check=True)
else:
    subprocess.run(["bash", "packaging/linux/build.sh", version], check=True)
