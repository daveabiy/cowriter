# Cowriter Studio — Release Checklist

Before tagging and publishing a new release (e.g. `v0.2.0`):

1. **Tests & CI**
   - Run full test suite (`python3 -m pytest -q`) including `tests/test_security.py` and `tests/test_licensing.py`.
   - Confirm CI workflow passes on the release commit.
2. **Licensing & IP Compliance**
   - Confirm `LICENSE` (root, `AGPL-3.0-or-later`), `cowriter/parser/LICENSE` (`Apache-2.0`), `LICENSES/AGPL-3.0-or-later.txt`, `LICENSES/Apache-2.0.txt`, and `NOTICE` are present and unmodified from canonical texts.
   - Confirm `CITATION.cff`, `bridge/package.json`, `README.md`, and source `SPDX-License-Identifier` headers match the hybrid license boundary.
   - Confirm `CONTRIBUTOR_CLA.md` is present and all substantive external PRs included CLA acceptance.
   - Verify prior release Apache-2.0 notices (`v0.1.0` and earlier) remain intact in `NOTICE` and Git history.
3. **Security & Privacy**
   - Confirm no secrets, tokens, or private institutional paths appear in tracked files.
   - Review `SECURITY.md` for accuracy against current defaults (loopback-only bind, `bwrap` fail-closed compilation, `-no-shell-escape`).
4. **Changelog & Tag**
   - Move `Unreleased` items in `CHANGELOG.md` under the new version heading with release date.
   - Create annotated tag (`git tag -a vX.Y.Z -m "Cowriter X.Y.Z"`) and publish release notes.
