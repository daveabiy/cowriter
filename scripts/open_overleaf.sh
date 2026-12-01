#!/usr/bin/env bash
# Clone (or update) an Overleaf project via Overleaf Git and start Cowriter on it.
#
# Usage: scripts/open_overleaf.sh <overleaf-project-url-or-id> [target-dir] [run.sh-args...]
#   e.g. scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>
#   e.g. scripts/open_overleaf.sh 6aabe6a0b34331f9a568aa5c "" --port 8766
#   e.g. scripts/open_overleaf.sh 6aabe6a0b34331f9a568aa5c "" --fg
#
# Authentication (choose one):
#   1. Set OVERLEAF_GIT_TOKEN env var (non-interactive, recommended):
#      export OVERLEAF_GIT_TOKEN=<your-git-token>
#      scripts/open_overleaf.sh <project-id>
#   2. Use git credentials store (after first time):
#      git config --global credential.helper store
#   3. Interactive prompt (fall back if no token or credentials):
#      scripts/open_overleaf.sh <project-id>
#      (enter token when prompted for password)
#
# Your Overleaf Git token is in Account Settings -> Git Integration.
# The clone lives outside the Cowriter repo.
# Additional arguments are passed to run.sh (see run.sh --help for options).
set -euo pipefail

ARG="${1:?Usage: $0 <overleaf-project-url-or-id> [target-dir] [run.sh-args...]}"
ID="${ARG##*/}"
if [[ ! "$ID" =~ ^[0-9a-f]{24}$ ]]; then
    echo "ERROR: could not find a 24-character Overleaf project id in '$ARG'." >&2
    exit 2
fi
DIR="${2:-$HOME/cowriter-projects/$ID}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

case "$DIR" in
    "$ROOT"|"$ROOT"/*) echo "ERROR: target must be outside the Cowriter repo ($ROOT)." >&2; exit 2 ;;
esac

# Build git URL: use token if provided via env var, otherwise fall back to interactive
if [[ -n "${OVERLEAF_GIT_TOKEN:-}" ]]; then
    GIT_URL="https://git:${OVERLEAF_GIT_TOKEN}@git.overleaf.com/$ID"
else
    GIT_URL="https://git.overleaf.com/$ID"
fi

if [[ -d "$DIR/.git" ]]; then
    git -C "$DIR" pull --ff-only
else
    mkdir -p "$(dirname "$DIR")"
    git clone "$GIT_URL" "$DIR"
fi
fi

echo "Project ready in $DIR"
COWRITER_PROJECT="$DIR" exec "$ROOT/run.sh" "${@:3}"
