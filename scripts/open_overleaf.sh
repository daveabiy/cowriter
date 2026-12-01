#!/usr/bin/env bash
# Clone (or update) an Overleaf project via Overleaf Git and start Cowriter on it.
#
# Usage: scripts/open_overleaf.sh <overleaf-project-url-or-id> [target-dir]
#   e.g. scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>
#
# Overleaf asks for credentials: user "git", password = your personal Overleaf Git
# token (Account Settings -> Git Integration). Type it into the prompt yourself;
# it is never stored by this script. The clone lives outside the Cowriter repo.
set -euo pipefail

ARG="${1:?Usage: $0 <overleaf-project-url-or-id> [target-dir]}"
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

if [[ -d "$DIR/.git" ]]; then
    git -C "$DIR" pull --ff-only
else
    mkdir -p "$(dirname "$DIR")"
    git clone "https://git.overleaf.com/$ID" "$DIR"
fi

echo "Project ready in $DIR"
COWRITER_PROJECT="$DIR" exec "$ROOT/run.sh" "${@:3}"
