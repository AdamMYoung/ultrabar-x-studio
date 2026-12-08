# Connecting from Linux

The usual connection needs nothing installed: pair from Studio and approve on the Core (see
"Connecting your bar" in the README). The token is kept in your desktop keyring.

## What ADB needs

Only for the advanced ADB connection. Read the README's warning first: ADB over Wi-Fi gives
anyone on the network full control of the Core.

- ADB over Wi-Fi switched on in the Core's developer options. Wi-Fi needs no USB cable, udev rule
  or extra group.
- `adb` from Android platform-tools. On immutable systems such as Bazzite, unpack Google's zip
  rather than layering a package:

  ```bash
  mkdir -p ~/.local/share/android
  unzip platform-tools-latest-linux.zip -d ~/.local/share/android
  ```

  Studio uses, in order: the path set in `device/adb_path`; `adb` on your `PATH`; then
  `$ANDROID_HOME`, `$ANDROID_SDK_ROOT`, `~/.local/share/android/platform-tools` and
  `~/Android/Sdk/platform-tools`.

## Network

| Purpose | Protocol and port |
|---|---|
| Search for the Core | UDP to 5319; the reply comes back to a random port on this computer |
| Paired connection | TCP to 7431 on the Core |
| ADB connection | TCP to 5555 on the Core |

The computer and the Core must be on the same network. Guest Wi-Fi often blocks devices from
seeing each other.

If the search finds nothing, type the Core's address on the Device page instead. Search replies
need incoming UDP to be allowed: Fedora's default `FedoraWorkstation` firewall zone allows it,
stricter zones (for example `public`) are likely to drop the replies.

## SELinux and containers

On Bazzite with SELinux enforcing, no policy change was needed. Running Studio inside distrobox
has not been tried. The Flatpak cannot run the host's `adb`; see [packaging](packaging.md).

## Related desktop features

Volume uses `pactl`, Spotify uses `gdbus`; both are present on common desktops.
