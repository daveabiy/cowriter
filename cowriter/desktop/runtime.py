"""Desktop state is independent of the working directory and installation."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import uuid

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


class Profile:
    def __init__(self):
        home = Path.home()
        if os.name == "nt":
            self.data = Path(os.environ["LOCALAPPDATA"]) / "Cowriter Studio"
            config = Path(os.environ["APPDATA"]) / "Cowriter Studio"
            self.cache = self.data / "cache"
        else:
            self.data = Path(os.getenv("XDG_DATA_HOME", home / ".local/share")) / "cowriter"
            config = Path(os.getenv("XDG_CONFIG_HOME", home / ".config")) / "cowriter"
            self.cache = Path(os.getenv("XDG_CACHE_HOME", home / ".cache")) / "cowriter"
        for path in (self.data, config, self.cache):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = config / "desktop.json"
        self.lock = threading.Lock()
        try:
            self.settings = json.loads(self.file.read_text("utf8"))
            if not isinstance(self.settings, dict):
                raise ValueError
        except (FileNotFoundError, ValueError):
            self.settings = {}
        self.demo = self.data / "Example manuscript"
        self.prepare_demo()

    def prepare_demo(self, reset=False):
        with self.lock:
            if self.demo.exists() and not reset:
                return
            with tempfile.TemporaryDirectory(dir=self.data) as tmp:
                new = Path(tmp) / "copy"
                shutil.copytree(ROOT / "demo", new, copy_function=shutil.copyfile)
                if reset and self.demo.exists():
                    self.demo.rename(self.data / ("Previous example " + uuid.uuid4().hex))
                new.rename(self.demo)

    def save(self, **changes):
        with self.lock:
            self.settings.update(changes)
            with tempfile.NamedTemporaryFile(mode="w", dir=self.file.parent, delete=False) as out:
                json.dump(self.settings, out)
            os.replace(out.name, self.file)

    def configure(self):
        project = Path(self.settings.get("project") or self.demo)
        os.environ.update(COWRITER_PROJECT=str(project if project.is_dir() else self.demo),
                          COWRITER_HOME=str(self.data / "projects"),
                          COWRITER_ENV=str(self.file.with_name("providers.env")))
        if self.settings.get("tex"):
            os.environ["TEXLIVE_BIN"] = self.settings["tex"]
