# UltraBar X Studio

[![CI](https://github.com/AdamMYoung/ultrabar-x-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/AdamMYoung/ultrabar-x-studio/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

An open source, cross-platform manager and controller for the **Sanyron UltraBarX**.
Linux ([Bazzite](https://bazzite.gg) first), macOS and Windows.

> **Status: pre-alpha.** The architecture, plugin API and quality gates are in place;
> a first, listen-only link to a real bar works but is lightly tested.

## Connecting your bar

Studio currently listens to the Core over **ADB over Wi-Fi**. You need `adb` (Android SDK
platform-tools) installed, and ADB over Wi-Fi switched on in the Core's developer options.

> **Warning:** while ADB over Wi-Fi is on, anyone on your network can take full control of the
> Core, with no prompt. Use it only on a network you trust and switch it off afterwards.

Studio sends nothing to the Core, so it cannot change what the bar's screens show. The first
time, detach and attach each module so Studio can recognise it; after that it remembers them. To try Studio without a bar, start it
with `ubx-gui --demo`. On Linux, see [connecting from Linux](docs/linux.md).

## Features (MVP)

- Discover and connect to a Core, see its modules and their online state
- Live host metrics (CPU, memory, disk)
- Bind module gestures (press, turn…) to actions: open a website or program, volume, mute
- **Home Assistant** control of lights, switches and covers
- **Spotify** play, skip, volume and now playing, through the desktop app on Linux and macOS
- A real **plugin ecosystem**: built-in features use the same public SDK as yours

## Install

```bash
uv tool install "ultrabarx-studio[gui]"   # or: pipx install "ultrabarx-studio[gui]"
ubx --help          # command line
ubx-gui             # desktop app
```

Flatpak (Bazzite) and Windows/macOS installers are attached to each
[GitHub release](https://github.com/AdamMYoung/ultrabar-x-studio/releases).

The Windows and macOS builds are not code-signed yet, so Windows SmartScreen and macOS
Gatekeeper will warn before running them. Each release lists SHA-256 checksums in `SHA256SUMS`.

## Develop

```bash
make setup            # installs all dev tooling + git hooks (needs uv and make)
make lint test        # fast loop
make coverage         # what CI enforces
```

Start with [CONTRIBUTING.md](CONTRIBUTING.md), [docs/architecture.md](docs/architecture.md) and
[docs/plugins/authoring.md](docs/plugins/authoring.md).

## Independence

This is an independent community project, not affiliated with Sanyron. Use at your own risk;
see [LICENSE](LICENSE) and [NOTICE](NOTICE).
