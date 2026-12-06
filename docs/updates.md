# Updates

Studio looks for new versions in this repository's GitHub Releases. See
[ADR 0005](adr/0005-auto-update-from-github-releases.md) for the design.

- **Flatpak / PyPI installs** are told when a new version exists and shown how to update.
- **Windows / macOS installers** can download, verify (SHA-256) and install the update after you confirm.
- Turn checks off, or opt into pre-releases, in Settings → Updates (`updates.check`, `updates.prerelease`).
