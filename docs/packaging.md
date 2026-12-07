# Packaging & releases

Publishing a **GitHub release** (tag `vX.Y.Z`) runs `.github/workflows/deploy.yml`:
gate (`ci.yml`) → wheel/sdist → PyPI, or TestPyPI for a pre-release (trusted publishing) · Flatpak bundle · Windows/macOS
PyInstaller builds → everything + `SHA256SUMS` attached to the release.

- **Bazzite**: install the Flatpak bundle (`flatpak install ultrabarx-studio.flatpak`) or
  `uv tool install "ultrabarx-studio[gui]"` inside a distrobox.
- Wi-Fi ADB needs `--share=network` only, no USB/udev rules. `adb` itself is **not** bundled yet (ticket K01), so a packaged build cannot reach a real bar until it is.

## Building locally

`make build-linux` (builds the wheel, then the Flatpak into `dist/ultrabarx-studio.flatpak`; needs
`org.flatpak.Builder`, on Bazzite `flatpak install --user flathub org.flatpak.Builder`; `make build-linux-run` also installs and launches it),
`make build-mac` and `make build-windows` (PyInstaller; must run on that OS). `make build-native` picks
the one for your OS. CI does the same per OS on every release.

## Volume control per platform

- **Linux / Flatpak:** Spotify control needs `--talk-name=org.mpris.MediaPlayer2.spotify` (that player only).
- **Linux / Flatpak:** volume (including dial steps) and mute use `pactl`, which talks to PipeWire/PulseAudio. The Flatpak manifest must grant `--socket=pulseaudio`. Opening websites goes through the desktop portal; launching host programs from inside a sandbox is limited and is documented as unsupported unless the user grants `--talk-name=org.freedesktop.Flatpak`.
- **macOS:** `osascript`.
- **Windows:** the Core Audio endpoint through `pycaw`; install with `pip install "ultrabarx-studio[windows]"`. The PyInstaller build includes it.

After changing dependencies run `make flatpak-deps`.

## Repository settings

Set on GitHub (not in the code), 2026-12-07:

- `main`: merges need every CI check; no force push or deletion. Admins are exempt.
- Tags `v*` cannot be moved or deleted (ruleset "Protect release tags").
- Environment `pypi`: deployable from `v*` tags only.
- Dependabot alerts and security updates enabled; secret scanning with push protection was already on.

Renaming a CI job means updating the required checks. To publish to PyPI, the project owner must
add a *trusted publisher* in their PyPI account: project `ultrabarx-studio`, owner `AdamMYoung`,
repository `ultrabar-x-studio`, workflow `deploy.yml`, environment `pypi`.
For the pre-release dry run, add the same publisher on test.pypi.org with environment `testpypi`.

## Frozen builds (Windows, macOS)

`packaging/pyinstaller/studio.spec` builds one file from `entry.py`. It drops the Qt Quick modules Studio does not import (web engine, 3D, charts, PDF, virtual keyboard, other control styles), which halves the size; after changing that list, open every page and both backup file dialogs in a frozen build, because a missing module only fails there. Icons come from the Flatpak SVG through `scripts/make_icons.py`. There is no macOS `.app`/dmg or Windows installer yet, and builds are unsigned.

## Releasing

1. Add a `<release version="X.Y.Z" date="YYYY-MM-DD">` entry to the Flatpak metainfo and commit.
2. Dry run: publish a GitHub **pre-release** tagged `vX.Y.ZrcN`. It goes to TestPyPI, and installed
   copies ignore it unless "Include pre-releases" is on.
3. Publish the full release tagged `vX.Y.Z`. A version can never be uploaded to PyPI twice.

Release notes are shown inside Studio as plain text, so write them without Markdown tables or
links. Template:

```text
What's new
- ...

Fixed
- ...

Known limits
- Which hardware features work, and which still use the built-in demo device.
- Windows and macOS builds are not code-signed.
```

## ADB

The real device link needs `adb` (Android platform-tools). It is not bundled yet, so people install it themselves; the Flatpak will need to bundle it, since a sandbox cannot run the host's copy.
