# Cowriter Studio release checklist

- [ ] Create a fresh Python environment on the reference platform. Run the
  README quickstart and Doctor. Verify a clean launch without provider credentials.
- [ ] Open and edit a copy of the starter in a browser. Verify navigation,
  equation rendering, citation lookup, draft save, and backup restore.
- [ ] Compile the starter with Cowriter's default sandbox enabled. Record
  TeX versions, the effective source file, and the resolved bibliography.
- [ ] Confirm CI passes and review every skip. Record real compilation and
  browser results separately from mocked tests.
- [ ] Check documentation paths, shell commands, dependency and platform
  notes, provider eligibility wording, and runtime screenshots.
- [ ] Review third-party files and network-loaded assets. Verify the licenses
  in LICENSE, LICENSES, cowriter/parser/LICENSE, NOTICE, and bridge/package.json.
  Check CLA acceptance for substantive external contributions.
- [ ] Review SECURITY.md against current defaults and check the release diff
  for secrets, private paths, and unintended artifacts.
- [ ] Reconcile the proposed version, CHANGELOG.md, CITATION.cff, and the
  repository's published tags and releases. Validate CITATION.cff.
- [ ] Draft notes covering changes, upgrade steps, and known limitations.
  Create the tag and publish only after maintainer approval.
