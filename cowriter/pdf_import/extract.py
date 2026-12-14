# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded Poppler extraction into a source-coordinate model."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import tempfile
from xml.etree import ElementTree

MAX_BYTES = 48 * 1024 * 1024
MAX_PAGES = 500


@dataclass(frozen=True)
class Region:
    text: str
    bounds: tuple[float, float, float, float]
    line_height: float


@dataclass(frozen=True)
class Page:
    number: int
    width: float
    height: float
    regions: list[Region]


class Extractor:
    def __init__(self, directory: Path, *, trusted: bool = False):
        self.directory = directory.resolve()
        self.deadline = time.monotonic() + 180
        self.sandbox = None if trusted else shutil.which("bwrap")
        if not trusted and not self.sandbox:
            raise ValueError("PDF import requires bubblewrap. Install it and run Cowriter Doctor.")

    def run(self, tool: str, *args: str) -> bytes:
        program = shutil.which(tool)
        if not program:
            raise ValueError(f"PDF import requires {tool} from Poppler.")
        limit = shutil.which("prlimit")
        if not limit:
            raise ValueError("PDF import requires prlimit from util-linux.")
        argv = [program, *args]
        if self.sandbox:
            mounts = [part for path in ("/usr", "/lib", "/lib64", "/bin", "/etc/fonts",
                                       "/etc/localtime", "/var/cache/fontconfig", "/opt", "/software")
                      if Path(path).exists() for part in ("--ro-bind", path, path)]
            argv = [self.sandbox, "--unshare-net", "--die-with-parent", "--new-session",
                    "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", *mounts,
                    "--ro-bind", str(self.directory / "source.pdf"), "/work/source.pdf", "--chdir", "/work", "--", *argv]
        argv = [limit, "--as=1073741824", "--fsize=67108864", "--cpu=25", "--core=0", "--", *argv]
        try:
            timeout = min(25, self.deadline - time.monotonic())
            if timeout <= 0:
                raise TimeoutError
            # Regular files keep parser diagnostics out of unbounded Python pipes.
            with tempfile.TemporaryFile() as output:
                proc = subprocess.run(argv, cwd=self.directory, stdin=subprocess.DEVNULL,
                                      stdout=output, stderr=subprocess.DEVNULL, timeout=timeout,
                                      env={"PATH": os.defpath, "LC_ALL": "C", "HOME": "/tmp"})
                if proc.returncode:
                    raise ValueError(f"{tool} could not read this PDF. Check the file, access restrictions, and sandbox setup.")
                output.seek(0)
                data = output.read(8 * 1024 * 1024 + 1)
                if len(data) > 8 * 1024 * 1024:
                    raise ValueError("PDF extraction exceeded the per-step output limit.")
                return data
        except (subprocess.TimeoutExpired, TimeoutError) as error:
            raise ValueError("PDF processing timed out. Try importing a smaller selection.") from error

    def inspect(self) -> dict:
        if not (self.directory / "source.pdf").is_file():
            raise ValueError("Upload a PDF first.")
        raw = self.run("pdfinfo", "source.pdf").decode("utf-8", errors="replace")
        fields = dict(re.findall(r"^([^:\n]+):[ \t]*(.*)$", raw, re.MULTILINE))
        count = int(fields.get("Pages", "0"))
        if not 1 <= count <= MAX_PAGES:
            raise ValueError(f"PDF import supports 1–{MAX_PAGES} pages.")
        if fields.get("Encrypted", "").startswith("yes"):
            raise ValueError("This PDF is encrypted. Use a copy that you are authorized to import without encryption.")
        images = self.run("pdfimages", "-list", "source.pdf").decode("utf-8", errors="replace")
        image_pages = sorted({int(m[1]) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+image\b", images, re.M)})
        return {"pages": count, "image_pages": image_pages, "title": fields.get("Title", ""), "tagged": fields.get("Tagged") == "yes",
                "page_size": fields.get("Page size", ""), "form": fields.get("Form", ""),
                "creator": fields.get("Creator", "")}

    def pages(self, selection: list[int]):
        for number in selection:
            raw = self.run("pdftotext", "-f", str(number), "-l", str(number),
                           "-enc", "UTF-8", "-bbox-layout", "source.pdf", "-")
            root = ElementTree.fromstring(raw)
            page = root.find(".//{*}page")
            if page is None:
                raise ValueError(f"No layout information for page {number}.")
            regions = []
            for block in page.findall(".//{*}block"):
                lines = []
                for line in block.findall("{*}line"):
                    words = ["".join(word.itertext()) for word in line.findall("{*}word")]
                    if words:
                        lines.append(" ".join(words))
                if lines:
                    bounds = tuple(float(block.attrib[key]) for key in ("xMin", "yMin", "xMax", "yMax"))
                    regions.append(Region("\n".join(lines), bounds, (bounds[3] - bounds[1]) / len(lines)))
            yield Page(number, float(page.attrib["width"]), float(page.attrib["height"]), regions)

    def image(self, page: int, relative_path: str) -> None:
        png = self.run("pdftoppm", "-f", str(page), "-l", str(page), "-scale-to", "1800", "-png",
                       "-singlefile", "source.pdf")
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"Could not preserve the page {page} image.")
        (self.directory / relative_path).write_bytes(png)
