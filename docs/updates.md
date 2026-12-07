# Updates

Studio looks for new versions in this repository's GitHub Releases. See
[ADR 0005](adr/0005-auto-update-from-github-releases.md) for the design.

- **Flatpak / PyPI installs** are told when a new version exists and shown how to update.
- **Windows / macOS installers** are told too and sent to the release page. Downloading, verifying and installing from inside Studio is built only as far as the verified download, and is not offered yet.
- Turn checks off, or opt into pre-releases, in Settings → Updates (`updates.check`, `updates.prerelease`).

## Internals

`domain` defines `ReleaseInfo`, `ReleaseAsset`, the `UpdateAvailable` event and the `UpdateSource` and `UpdateInstaller` ports. `application.UpdateService` checks once on start and then every `updates.interval_hours` (default 24), compares versions with `packaging.version`, hides pre-releases unless `updates.prerelease` is true, does nothing when `updates.check` is false, and logs source failures instead of raising them. It announces each new version once. `Studio.updates` is built by `build_studio` but not started by `Studio.start()`. Only the Qt Quick UI (`ubx-gui-qml`), which has the switch to turn checks off, starts periodic checks. The older widget UI (`ubx-gui`) never checks.

`infrastructure.updates.GitHubReleaseSource` reads `GET https://api.github.com/repos/<repo>/releases` without a token, sends only `ultrabarx-studio/<version>` as User-Agent, follows no redirects, reuses its cache on `304 Not Modified`, skips drafts and raises `UpdateError` for rate limits, other statuses, timeouts and malformed bodies. The cache lasts for the life of the process.

`InstallChannel` (`flatpak`, `installer`, `pypi`, `dev`) is detected by `infrastructure.updates.detect_channel`: `FLATPAK_ID` or `/.flatpak-info`, then `sys.frozen`, then a `src/` checkout with a `pyproject.toml`, otherwise PyPI. The channel decides whether Studio may install by itself (installers only) and which upgrade hint to show. Development checkouts never check or prompt.

`infrastructure.updates.AssetDownloader.download(release, name)` accepts only `https://github.com/<repo>/releases/download/...` assets, follows redirects only to GitHub's own download hosts, streams into a private temporary folder with a size limit (600 MiB), publishes `UpdateDownloadProgress`, and returns the file only if its SHA-256 matches the release's `SHA256SUMS` (matched by file name; a name listed with two different digests never verifies). Any failure or cancellation removes the folder. It never executes anything.

## Release asset names

`deploy.yml` publishes `SHA256SUMS`, `UltraBarXStudio-windows-x64.exe`, `UltraBarXStudio-macos-arm64`, `ultrabarx-studio.flatpak` and the Python distributions. `scripts/check_release_assets.py` runs before upload and fails the release if a required file is missing, an installer is named differently, two files share a name or a file is not listed in `SHA256SUMS`. `infrastructure.updates.installer_asset_name()` returns the matching name for this computer; there is no installer for Intel Macs or Windows on ARM.

## Where to see it

- Qt Quick UI, Settings page (Updates section): current version and channel, automatic checks on/off, pre-releases, Check now, status, upgrade hint and release notes (always rendered as plain text).
- CLI: `ubx update` (or `ubx update --check`) looks now, even with automatic checks off; `ubx update --no-auto` / `--auto` sets automatic checks.

Installer builds are told to download from the release page until self-install exists (A06). The tray tooltip names an available update.

## Verification

A downloaded file is used only if **both** hold:

1. its SHA-256 matches the release's `SHA256SUMS`;
2. GitHub holds an attestation for that digest whose Sigstore signature verifies, was issued to
   `.github/workflows/deploy.yml` of this repository running on that release's tag, and states
   build provenance for exactly that file (`infrastructure/updates/attestation.py`).

There is no way to skip the second check, and anything that prevents it (no attestation,
network trouble, no trust root) refuses the file. Installer builds include the `verify` extra
and `--self-test` fails a frozen build that cannot verify. GitHub returns bundles as
Snappy-compressed files, decoded by `updates/snappy.py`.

**Protects against:** a release file swapped or uploaded by hand, a stolen token that can edit
releases, a tampered download. **Does not protect against:** someone who can push a malicious
commit or workflow change and tag it, or a compromise of GitHub Actions or Sigstore themselves.
Branch and tag protection are the defence for the first (ticket F10).

Renaming `deploy.yml`, moving the attest step to another workflow or changing the repository
name breaks updates for already-installed copies.
