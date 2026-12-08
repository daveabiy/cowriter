# Contributing to Cowriter

Thanks for helping. Cowriter aims for simplicity: standard library only for the server and parser, and source files are never rewritten beyond the lines you edit.

## Set up and test

```bash
git clone https://github.com/daveabiy/cowriter && cd cowriter
python3 -m venv .venv
source .venv/bin/activate
python -m pip install pytest cryptography
python -m pytest -q -rs
```

Try it on the bundled project: `COWRITER_PROJECT=$PWD/demo ./run.sh --fg`, then open http://127.0.0.1:8765.

## Ground rules

- **No new runtime dependencies** for `cowriter/server.py` or `cowriter/parser/`. Optional features may use extra packages, but must degrade cleanly when missing.
- **Lossless edits.** Saves must change only the selected line span and keep CRLF and the final newline. Add a test for any new write path.
- **Block ids.** A block id is `<file>::block_<raw parser chunk index>`; `index` is the card position. Never use the id number as a list position.
- **Keep `kind` stable** (`heading`, `figure`, `table`, `algorithm`, `comment`, `paragraph`). Add finer distinctions as a separate `role`.
- Add or update a test with every behaviour change, and run the whole suite before opening a pull request.

## Reporting a parser mistake

Use the "Parser mis-split a block" issue template. A minimal `.tex` snippet that reproduces the problem is the most useful thing you can attach; remove anything private first.

## Pull requests

Keep them small and focused, explain what changed and why, and mention how you checked it (tests, and a browser check for UI changes).

## Licensing & Contributor Agreement

Cowriter Studio uses a hybrid open-source license:

- `cowriter/parser/` is licensed under **Apache-2.0** (`SPDX-License-Identifier: Apache-2.0`).
- The rest of Cowriter Studio (`cowriter/`, `bridge/`, `scripts/`, launcher scripts) is licensed under **AGPL-3.0-or-later** (`SPDX-License-Identifier: AGPL-3.0-or-later`).

For substantive pull requests, please include this line in your PR description or a PR comment (you retain full copyright ownership):

> `I have read and agree to the Cowriter Studio Contributor License Agreement (CONTRIBUTOR_CLA.md).`

## Find a contribution

- **Documentation** and **good first issue** suit first-use walkthroughs and fixes to commands.
- **Parser** and **scientific writing** suit small LaTeX examples that reveal segmentation or citation issues.
- **User experience**, **testing**, and **reproducibility** suit preview, UI, and regression work.

For a PDF bug, include the selected source, preview mode, Doctor summary,
and the first compiler error. For a UI bug, include browser, mode, click
sequence, and the expected and observed behavior. Use a copy of the demo
or a minimal shareable project. Report vulnerabilities through [SECURITY.md](SECURITY.md).

Trivial fixes are exempt from CLA acceptance. The agreement grants relicensing
rights for substantive contributions, including commercial and dual licensing.
[Contributor License Agreement](CONTRIBUTOR_CLA.md)
