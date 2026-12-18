# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded Poppler extraction into a source-coordinate model."""
from dataclasses import dataclass
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tempfile
from xml.etree import ElementTree

MAX_BYTES = 48 * 1024 * 1024
MAX_PAGES = 500
EXPORT_TIMEOUT = 120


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
        return self._run(tool, [program, *args])

    def layout(self, edits: list, *, page: int | None = None) -> bytes:
        spec = importlib.util.find_spec("pymupdf")
        if not spec or not spec.origin or getattr(sys, "frozen", False):
            raise ValueError("Preserve Layout requires Cowriter from source with PyMuPDF installed.")
        if not (self.directory / "source.pdf").is_file():
            raise ValueError("Upload a PDF first.")
        worker = Path(__file__).with_name("layout.py").resolve()
        package = Path(spec.origin).resolve().parent
        mounts = []
        if self.sandbox:
            mounts = ["--ro-bind", str(worker), "/worker/layout.py",
                      "--ro-bind", str(package), "/worker/pymupdf"]
            worker = Path("/worker/layout.py")
            package = Path("/worker/pymupdf")
        argv = [str(Path(sys.executable).resolve()), "-I", "-S", str(worker), str(package.parent)]
        request = json.dumps({"page": page, "edits": edits}).encode()
        data = self._run("Preserve Layout", argv, mounts=mounts, request=request,
                         export=page is None,
                         max_output=(16 if page is not None else 64) * 1024 * 1024)
        return layout_result(data, export=page is None)

    def _run(self, tool: str, argv: list[str], *, mounts=(), request=None, export=False,
             max_output: int = 8 * 1024 * 1024) -> bytes:
        limit = shutil.which("prlimit")
        if not limit:
            raise ValueError("PDF import requires prlimit from util-linux.")
        if self.sandbox:
            system = [part for path in ("/usr", "/lib", "/lib64", "/bin", "/etc/fonts",
                                       "/etc/localtime", "/var/cache/fontconfig", "/opt", "/software")
                      if Path(path).exists() for part in ("--ro-bind", path, path)]
            argv = [self.sandbox, "--unshare-net", "--die-with-parent", "--new-session",
                    "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", *system, *mounts,
                    "--ro-bind", str(self.directory / "source.pdf"), "/work/source.pdf", "--chdir", "/work", "--", *argv]
        seconds = EXPORT_TIMEOUT if export else 25
        argv = [limit, "--as=1073741824", "--fsize=67108864", f"--cpu={seconds}", "--core=0", "--", *argv]
        try:
            timeout = min(seconds, self.deadline - time.monotonic())
            if timeout <= 0:
                raise TimeoutError
            # Regular files keep parser diagnostics out of unbounded Python pipes.
            with tempfile.TemporaryFile() as output:
                proc = subprocess.run(argv, cwd=self.directory, input=request,
                                      stdin=subprocess.DEVNULL if request is None else None,
                                      stdout=output, stderr=subprocess.DEVNULL, timeout=timeout,
                                      env={"PATH": os.defpath, "LC_ALL": "C", "HOME": "/tmp"})
                if proc.returncode:
                    raise ValueError(f"{tool} could not read this PDF. Check the file, access restrictions, and sandbox setup.")
                output.seek(0)
                data = output.read(max_output + 1)
                if len(data) > max_output:
                    raise ValueError("PDF extraction exceeded the per-step output limit.")
                return data
        except (subprocess.TimeoutExpired, TimeoutError) as error:
            if export:
                raise ValueError("PDF export timed out. Keep the editor open; your edits are still available. Retry export.") from error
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


def layout_result(data, *, export):
    if not data.startswith(b"%PDF-"):
        result = json.loads(data)
        if "error" in result:
            raise ValueError(result["error"])
        if export:
            raise ValueError("Unable to export the edited PDF.")
    return data


def _windows_worker(source, request, output):
    from .layout import run
    with output:
        output.send_bytes(run(source, request))


def windows_layout(directory, request):
    """Run only after native confirmation. Process separation is not a sandbox."""
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    reader, writer = context.Pipe(duplex=False)
    worker = context.Process(target=_windows_worker, args=(directory / "source.pdf", request, writer))
    export = request is not None and request["page"] is None
    with reader, writer:
        worker.start()
        writer.close()
        try:
            if not reader.poll(25):
                raise ValueError("PDF processing timed out.")
            data = reader.recv_bytes((64 if export else 16) * 1024 * 1024)
        except (EOFError, OSError) as error:
            raise ValueError("The Windows PDF worker failed or exceeded its output limit.") from error
        finally:
            worker.join(timeout=1)
            if worker.is_alive():
                worker.terminate()
                worker.join()
            worker.close()
    return layout_result(data, export=export)
