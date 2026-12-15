#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Publish only the two Windows files from the reviewed build, once.
set -euo pipefail
cd "$(dirname "$0")/.."
export GH_REPO=daveabiy/cowriter
tag=v0.4.1.dev0
source_sha=3e92fe537ec3366ca76c9987d4c7d9a214b1424f
run=49572870339
artifact=16893884780
digest=0cd3439885e2da5ad1792b91eb2d71c47863edb6bf22661e800cf6a8c24a56c0
exe=Cowriter-Studio-0.4.1.dev0-Windows-x64-Setup.exe
zip=Cowriter-Studio-0.4.1.dev0-Windows-x64-Portable.zip
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp docs/releases/SHA256SUMS "$work/expected.sha256"
cp PRIVACY.md CODE_SIGNING.md docs/releases/windows-0.4.1.dev0.md "$work"
cd "$work"
api="repos/$GH_REPO"
gh api "$api/actions/runs/$run" | jq -e --arg sha "$source_sha" \
  '.head_sha == $sha and .conclusion == "success" and .event == "push"' >/dev/null
gh api "$api/actions/artifacts/$artifact" | jq -e --argjson run "$run" \
  '.workflow_run.id == $run and .name == "native-Windows" and .expired == false' >/dev/null
gh api "$api/actions/artifacts/$artifact/zip" > build.zip
echo "$digest  build.zip" | sha256sum -c -
unzip -q build.zip "$exe" "$zip"
test "$(head -c 2 "$exe")" = MZ
unzip -tq "$zip"
unzip -Z1 "$zip" > files.txt
grep -Fxq 'Cowriter/Cowriter.exe' files.txt
grep -Fxq 'Cowriter/_internal/cowriter/index.html' files.txt
sha256sum "$exe" "$zip" | tee SHA256SUMS
cmp expected.sha256 SHA256SUMS
sha256sum -c SHA256SUMS
# A duplicate tag or published release must never be repointed or overwritten.
gh api "$api/git/matching-refs/tags/$tag" | jq -e --arg tag "refs/tags/$tag" 'all(.[]; .ref != $tag)' >/dev/null
gh release create "$tag" --target "$source_sha" --draft --prerelease \
  --title 'Cowriter Studio 0.4.1.dev0 · First Windows desktop preview (unsigned)' \
  --notes-file windows-0.4.1.dev0.md "$exe" "$zip" SHA256SUMS PRIVACY.md CODE_SIGNING.md
gh release download "$tag" --dir verify
for file in "$exe" "$zip" SHA256SUMS PRIVACY.md CODE_SIGNING.md; do
  cmp "$file" "verify/$file"
done
gh release edit "$tag" --draft=false --prerelease --latest=false
gh release view "$tag" --json isDraft,isPrerelease,url,assets
