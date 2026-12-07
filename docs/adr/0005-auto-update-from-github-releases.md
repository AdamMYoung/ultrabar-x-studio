# Auto-update from GitHub Releases

**Status:** proposed (A01-A04 implemented: service, GitHub source, channel detection, verified download)

## Decision

Studio checks the repository's GitHub Releases for newer versions. What happens next depends on
how Studio was installed (the *install channel*), because the right update mechanism differs:

| Channel | Detection | Behaviour |
| --- | --- | --- |
| Flatpak (Bazzite) | `FLATPAK_ID` env / `/.flatpak-info` | **Notify only.** Flatpak/Flathub owns updates; Studio shows "update available" and points to `flatpak update`. Never self-modify `/app`. |
| Windows / macOS installer (PyInstaller) | frozen (`sys.frozen`) | **Download, verify, install.** Fetch the platform asset, verify against the release's `SHA256SUMS`, then hand off to a small updater that replaces the app after exit. |
| PyPI (`uv tool` / pipx) | none of the above | **Notify only**, showing the exact command (`uv tool upgrade ultrabarx-studio`). |

Design: `domain` port `UpdateSource` (latest release metadata) and `UpdateInstaller` per channel;
`application.UpdateService` decides *when* (startup + every 24 h, user-configurable, opt-out) and
publishes `UpdateAvailable`; `infrastructure` holds `GitHubReleaseSource` (public REST API, ETag
caching, no token, rate-limit aware) and the installers. Stable releases only unless the user opts
into pre-releases. Version comparison uses `packaging.version`.

## Security

Downloads are HTTPS from the pinned repo only, size-bounded, verified by SHA-256 against
`SHA256SUMS` from the same release, and never executed before verification. Checksums alone do not
defend against a compromised release, so ticket A05 adds signed artifacts (Sigstore/GitHub
artifact attestations, verified client-side) before installer self-update ships enabled by
default. Updates are never silent: the user confirms, and settings/drafts live outside the
program directory so an update cannot touch them.

## Consequences

Release workflow must keep publishing `SHA256SUMS` and consistent asset names
(`UltraBarXStudio-<os>-<arch>…`). A failing update check must never affect startup.
