# SPDX-License-Identifier: AGPL-3.0-or-later
"""LaTeX Environment and TeX Live Management for Cowriter.

Ensures the correct TeX Live distribution (such as DESY Maxwell's `module load maxwell texlive`
or `/opt/texlive/2022/bin/x86_64-linux`) is detected, loaded, and available for PDF compilation.
"""

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

KNOWN_TEXLIVE_PATHS = [
    "/opt/texlive/2024/bin/x86_64-linux",
    "/opt/texlive/2023/bin/x86_64-linux",
    "/opt/texlive/2022/bin/x86_64-linux",
    "/software/opt/texlive/2022/bin/x86_64-linux",
    "/usr/local/texlive/2024/bin/x86_64-linux",
    "/usr/local/texlive/2023/bin/x86_64-linux",
    "/usr/local/texlive/2022/bin/x86_64-linux",
]


def ensure_texlive_env() -> Dict[str, Any]:
    """
    Ensures modern TeX Live (Maxwell or local) is active in os.environ['PATH'].
    Returns status info about the detected pdflatex compiler.
    """
    # 1. Check if user specified TEXLIVE_BIN explicitly
    custom = os.environ.get("TEXLIVE_BIN", "").strip()
    if custom and os.path.isdir(custom):
        _prepend_path(custom)
        if shutil.which("pdflatex", path=custom):
            return get_latex_status()

    if os.name == "nt" and not shutil.which("pdflatex"):
        roots = [Path(os.getenv("ProgramFiles", "C:/Program Files")), Path.home() / "AppData/Local/Programs"]
        candidates = [root / "MiKTeX/miktex/bin/x64" for root in roots]
        candidates.extend(sorted(Path("C:/texlive").glob("*/bin/windows"), reverse=True))
        for directory in candidates:
            if (directory / "pdflatex.exe").is_file():
                _prepend_path(str(directory))
                break

    # 2. Check known HPC / Maxwell TeX Live directories
    for cand in KNOWN_TEXLIVE_PATHS:
        if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "pdflatex")):
            _prepend_path(cand)
            break

    # 3. If pdflatex is still missing or points to older system /usr/bin, try module load maxwell texlive
    pdflatex_path = shutil.which("pdflatex")
    if not pdflatex_path or pdflatex_path == "/usr/bin/pdflatex":
        loaded_dir = _try_module_load_texlive()
        if loaded_dir:
            _prepend_path(loaded_dir)

    return get_latex_status()


def _prepend_path(directory: str) -> None:
    current = os.environ.get("PATH", "")
    parts = current.split(os.pathsep)
    if directory not in parts:
        os.environ["PATH"] = f"{directory}{os.pathsep}{current}"


def _try_module_load_texlive() -> Optional[str]:
    """Attempts to run module load maxwell texlive via bash and extract the resulting PATH."""
    modules_sh = "/etc/profile.d/modules.sh"
    if not os.path.exists(modules_sh):
        return None

    cmd = (
        f"source {modules_sh} && "
        "(module load maxwell texlive 2>/dev/null || module load texlive 2>/dev/null || true) && "
        "which pdflatex 2>/dev/null"
    )
    try:
        res = subprocess.run(
            ["bash", "-c", cmd],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            found = res.stdout.strip()
            if os.path.isfile(found):
                return str(Path(found).parent)
    except Exception:
        pass
    return None


def get_latex_status() -> Dict[str, Any]:
    """Returns compiler version, binary paths, and environment diagnostics."""
    pdflatex_path = shutil.which("pdflatex") or ""
    bibtex_path = shutil.which("bibtex") or ""
    version_line = ""
    is_maxwell = False

    if pdflatex_path:
        if "/opt/texlive" in pdflatex_path or "/software/opt/texlive" in pdflatex_path:
            is_maxwell = True
        try:
            res = subprocess.run(
                [pdflatex_path, "--version"],
                capture_output=True,
                text=True,
                timeout=4,
            )
            if res.stdout:
                first_line = res.stdout.splitlines()[0] if res.stdout.splitlines() else ""
                version_line = first_line.strip()
        except Exception as e:
            version_line = f"Error querying version: {e}"

    return {
        "ok": bool(pdflatex_path),
        "pdflatex": pdflatex_path,
        "bibtex": bibtex_path,
        "version": version_line,
        "is_maxwell": is_maxwell,
    }


def get_tex_shell_preamble(thesis_root: Path, build_dir: Path) -> str:
    """
    Returns bash snippet that sets up module load maxwell texlive, PATH, TEXINPUTS and BIBINPUTS
    for isolated subprocess runs.
    """
    texinputs = f"{thesis_root.as_posix()}:{build_dir.as_posix()}:"
    bibinputs = f"{thesis_root.as_posix()}:{build_dir.as_posix()}:$BIBINPUTS"

    return f"""
    export TEXINPUTS="{texinputs}$TEXINPUTS"
    export BIBINPUTS="{bibinputs}"
    if [ -f /etc/profile.d/modules.sh ]; then
        source /etc/profile.d/modules.sh
        module load maxwell texlive 2>/dev/null || module load texlive 2>/dev/null || true
    fi
    if [ -d "/opt/texlive/2022/bin/x86_64-linux" ]; then
        export PATH="/opt/texlive/2022/bin/x86_64-linux:$PATH"
    fi
    """


def probe_compile_sandbox() -> tuple[bool, str]:
    """Exercise the mount and network namespaces used by isolated builds."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return False, "Install bubblewrap (bwrap)."
    if not os.path.isfile("/usr/bin/true"):
        return False, "Sandbox probe requires /usr/bin/true on a supported Linux host."
    mounts = []
    for path in ("/usr", "/lib", "/lib64", "/bin"):
        if os.path.exists(path):
            mounts.extend(("--ro-bind", path, path))
    try:
        proc = subprocess.run(
            [bwrap, "--unshare-net", "--die-with-parent", "--new-session",
             "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
             *mounts, "--", "/usr/bin/true"],
            capture_output=True, timeout=5, env={"LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, "Bubblewrap could not start or timed out."
    if proc.returncode:
        return False, "Bubblewrap could not initialize its namespaces. Check host/container support."
    return True, "Bubblewrap initialized the required namespaces."


def discover_tools():
    """Report engines separately from the ability to run isolated builds."""
    names = ("pdflatex", "xelatex", "lualatex", "latexmk", "tectonic", "bibtex", "biber", "kpsewhich")
    return {name: shutil.which(name) for name in names}
