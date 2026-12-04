#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Clone (or update) an Overleaf project via Overleaf Git and start Cowriter on it.
#
# Usage: scripts/open_overleaf.sh <overleaf-project-url-or-id> [target-dir] [run.sh-args...]
#   e.g. scripts/open_overleaf.sh https://www.overleaf.com/project/<project-id>
#   e.g. scripts/open_overleaf.sh 6aabe6a0b34331f9a568aa5c "" --port 8766
#   e.g. scripts/open_overleaf.sh 6aabe6a0b34331f9a568aa5c "" --fg
#
# Authentication:
#   1. Script prompts interactively if no OVERLEAF_GIT_TOKEN env var is set.
#   2. Optionally set OVERLEAF_GIT_TOKEN for non-interactive use:
#      export OVERLEAF_GIT_TOKEN=<your-git-token>
#      scripts/open_overleaf.sh <project-id>
#   3. Or use git credentials store:
#      git config --global credential.helper store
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

# Ensure TeX Live (Maxwell / HPC) is loaded
if [ -f /etc/profile.d/modules.sh ]; then
    source /etc/profile.d/modules.sh
    module load maxwell texlive 2>/dev/null || module load texlive 2>/dev/null || true
fi
if [ -d "/opt/texlive/2022/bin/x86_64-linux" ] && [[ ":$PATH:" != *":/opt/texlive/2022/bin/x86_64-linux:"* ]]; then
    export PATH="/opt/texlive/2022/bin/x86_64-linux:$PATH"
fi

case "$DIR" in
    "$ROOT"|"$ROOT"/*) echo "ERROR: target must be outside the Cowriter repo ($ROOT)." >&2; exit 2 ;;
esac

# Build git URL: use token if provided via env var
# If not provided, prompt interactively for it (cleaner than git's username/password prompt)
if [[ -z "${OVERLEAF_GIT_TOKEN:-}" ]]; then
    echo ""
    echo "Overleaf Git requires authentication."
    echo "Get your token at: Account Settings → Git Integration"
    echo ""
    read -rsp "Paste your Overleaf Git token: " OVERLEAF_GIT_TOKEN
    echo ""
    if [[ -z "$OVERLEAF_GIT_TOKEN" ]]; then
        echo "ERROR: No token provided." >&2
        exit 1
    fi
fi

GIT_URL="https://git@git.overleaf.com/$ID"
ASKPASS_SCRIPT="$(mktemp)"
chmod 700 "$ASKPASS_SCRIPT"
trap 'rm -f "$ASKPASS_SCRIPT"' EXIT
cat > "$ASKPASS_SCRIPT" <<'EOF'
#!/usr/bin/env sh
printf '%s\n' "$OVERLEAF_GIT_TOKEN"
EOF

export OVERLEAF_GIT_TOKEN
export GIT_ASKPASS="$ASKPASS_SCRIPT"
export GIT_TERMINAL_PROMPT=0

if [[ -d "$DIR/.git" ]]; then
    git -c core.hooksPath=/dev/null -c protocol.file.allow=never -C "$DIR" pull --ff-only
else
    mkdir -p "$(dirname "$DIR")"
    git -c core.hooksPath=/dev/null -c protocol.file.allow=never clone -- "$GIT_URL" "$DIR"
fi
unset OVERLEAF_GIT_TOKEN GIT_ASKPASS
rm -f "$ASKPASS_SCRIPT"

echo "Project ready in $DIR"
COWRITER_PROJECT="$DIR" exec "$ROOT/run.sh" "${@:3}"
