# Cowriter Studio code signing policy

## Current status

The first Windows preview, v0.4.1.dev0, is **unsigned**. Neither the Cowriter executable nor its installer has a verified Cowriter publisher signature. No signing service sponsorship or certificate is claimed. A Windows SmartScreen warning is possible. Keep security controls enabled and respect your organization's installation policy.

## Release controls

* The repository maintainer reviews source changes and authorizes public releases. Development builds are for testing. Unsigned releases must be marked as previews and disclose their signing status on the download page.
* Each public build must identify its source commit, automated build and exact downloadable files. Verify the build archive digest before extracting files. Publish SHA-256 checksums of the actual downloadable installer and portable ZIP. A matching checksum detects a difference from the published bytes. It cannot authenticate the publisher or protect against compromise of the release account.
* Do not replace published binaries in place. Withdraw affected downloads and publish a new version with a correction if necessary.

## Requirements for future signed releases

Before advertising any build as signed, restrict signing to reviewed release revisions and authorized approvers. Keep keys outside the repository and build logs. Use a protected release environment, scoped access and a timestamped signature. Never sign arbitrary uploaded binaries or run signing jobs on untrusted pull requests.

Sign Cowriter.exe before packaging, verify it inside the portable ZIP, then sign and verify the installer. Preserve third-party signatures. Check the expected publisher, certificate chain and timestamp. Stop publication on any failure. Generate checksums after signing.

If a signing identity or release credential may have been compromised, suspend publication, revoke affected access, contact the certificate provider where applicable, investigate build logs and notify users through the repository. See [SECURITY.md](SECURITY.md).
