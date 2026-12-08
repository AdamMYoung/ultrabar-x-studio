# UltraBar X Studio

[![CI](https://github.com/AdamMYoung/ultrabar-x-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/AdamMYoung/ultrabar-x-studio/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

An open source, cross-platform manager and controller for the **Sanyron UltraBarX**.
Linux ([Bazzite](https://bazzite.gg) first), macOS and Windows.

> **Status: pre-alpha.** The architecture, plugin API and quality gates are in place;
> links to a real bar work but are lightly tested.

## Connecting your bar

1. Put the Core on the same network as your computer and start Studio.
2. **Pair:** choose your Core, press Pair, then approve UltraBar X Studio on the Core's screen.
3. **Set up this bar:** Studio assigns every key and knob to itself, then you power the Core off
   and on.

> **Warning:** setting up replaces the layouts and module list on the Core, and Studio cannot
> bring back what was there.

Over this connection turning any KnobKey counts as the first one, and only KnobKeys and DotKeys
are supported. If that matters, choose **Connect over ADB instead** on the Device page and
restart Studio. ADB needs `adb` (Android SDK platform-tools) and ADB over Wi-Fi switched on in
the Core's developer options; while it is on, anyone on your network can take full control of
the Core.

Try Studio without hardware with `ubx-gui --demo`. On Linux, see
[connecting from Linux](docs/linux.md).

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
