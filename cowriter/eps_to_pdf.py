#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Convert EPS images to PDFs alongside the originals."""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from latex_repair import _convert_eps


def convert(source: Path, bwrap: str | None) -> Path:
    if source.suffix.lower() != ".eps" or not source.is_file():
        raise ValueError(f"Not an EPS file: {source}")
    output = source.with_suffix(".pdf")
    source = source.resolve()
    with tempfile.TemporaryDirectory(prefix="cowriter_eps_") as directory:
        build = Path(directory)
        converted = build / "image.pdf"

        def wrap(argv: list[str]) -> list[str]:
            if not bwrap:
                return argv
            cmd = [bwrap, "--unshare-net", "--die-with-parent", "--new-session",
                   "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
            for path in ("/usr", "/lib", "/lib64", "/bin", "/etc", "/opt", "/software", "/var/lib/texmf"):
                if os.path.exists(path):
                    cmd.extend(["--ro-bind", path, path])
            return cmd + ["--ro-bind", str(source), str(source), "--bind", str(build), str(build),
                          "--chdir", str(build), "--", *argv]

        error = _convert_eps(
            source, converted, device="pdfwrite", wrap_cmd=wrap, cwd=build,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/tmp", "LC_ALL": "C"},
            timeout=120,
        )
        if error:
            raise RuntimeError(error)
        with tempfile.NamedTemporaryFile(dir=output.parent) as temporary:
            with converted.open("rb") as image:
                shutil.copyfileobj(image, temporary)
            temporary.flush()
            os.link(temporary.name, output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="EPS files to convert")
    args = parser.parse_args()
    bwrap = shutil.which("bwrap")
    if not bwrap and os.environ.get("COWRITER_TRUSTED_COMPILE") != "1":
        parser.exit(1, "EPS conversion requires bubblewrap (bwrap).\n")
    failed = False
    for source in args.files:
        try:
            print(f"Created {convert(source, bwrap)}")
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"{source}: {exc}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
