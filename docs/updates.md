# Updates

Studio looks for new versions in this repository's GitHub Releases. See
[ADR 0005](adr/0005-auto-update-from-github-releases.md) for the design.

- **Flatpak / PyPI installs** are told when a new version exists and shown how to update.
- **Windows / macOS installers** can download, verify (SHA-256) and install the update after you confirm.
- Turn checks off, or opt into pre-releases, in Settings → Updates (`updates.check`, `updates.prerelease`).

## Internals

`domain` defines `ReleaseInfo`, `ReleaseAsset`, the `UpdateAvailable` event and the `UpdateSource` and `UpdateInstaller` ports. `application.UpdateService` checks once on start and then every `updates.interval_hours` (default 24), compares versions with `packaging.version`, hides pre-releases unless `updates.prerelease` is true, does nothing when `updates.check` is false, and logs source failures instead of raising them. It announces each new version once. It is not wired into `build_studio` yet: that waits for the GitHub source (A02).
