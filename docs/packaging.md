# Packaging & releases

Publishing a **GitHub release** (tag `vX.Y.Z`) runs `.github/workflows/deploy.yml`:
gate (`ci.yml`) → wheel/sdist → PyPI (trusted publishing) · Flatpak bundle · Windows/macOS
PyInstaller builds → everything + `SHA256SUMS` attached to the release.

- **Bazzite**: install the Flatpak bundle (`flatpak install ultrabarx-studio.flatpak`) or
  `uv tool install "ultrabarx-studio[gui]"` inside a distrobox.
- Flatpak bundles Android `adb`; Wi-Fi ADB needs `--share=network` only, no USB/udev rules.

## Building locally

`make build-linux` (Flatpak; needs `flatpak-builder`, on Bazzite `flatpak install flathub org.flatpak.Builder`),
`make build-mac` and `make build-windows` (PyInstaller; must run on that OS). `make build-native` picks
the one for your OS. CI does the same per OS on every release.
