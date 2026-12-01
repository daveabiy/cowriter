import sys
from pathlib import Path

# Add repository root and cowriter source directory to sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
COWRITER_DIR = REPO_ROOT / "cowriter"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(COWRITER_DIR) not in sys.path:
    sys.path.insert(0, str(COWRITER_DIR))
