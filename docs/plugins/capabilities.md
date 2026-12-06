# Capabilities

| Capability | Grants |
| --- | --- |
| `metrics` | `ctx.register_metric_source` |
| `actions` | `ctx.register_action` |
| `device:read` | `ctx.device.device`, `ctx.device.modules()` |
| `device:control` | `ctx.device.send(command)` |
| `network:lan` | Declares LAN access (informational today; sandboxed in Flatpak via `--share=network`) |
| `secrets` | `ctx.secrets` (OS keychain, namespaced per plugin) |
| `platform` | `ctx.platform` (open URL, launch program, volume) |

Settings (`ctx.settings`) and the event bus (`ctx.bus`) are always available. Capabilities are
enforced by the host; they are a trust boundary for *honest* plugins and an audit surface for
users, not an OS sandbox. Only install plugins you trust.

## `network:lan` enforcement (honest limits)

`ctx.lan_client()` returns an HTTP client that refuses requests to anything but private, loopback or link-local IPs and local-only names (`.local`, `.lan`, single-label hosts); it does no DNS lookup, so a name that resolves to a public address through a local resolver is not caught. Plugins run in-process and are **not sandboxed**: a plugin that imports its own HTTP library bypasses this. Capabilities are a review and honesty mechanism, not a security boundary against malicious code; only install plugins you trust.

## PC actions

Besides opening websites and programs and controlling volume, `pc.delay` waits up to 60 s and `pc.sequence` runs up to 20 of the PC actions in order from a JSON `steps` list (it cannot contain itself). Programs are always started without a shell.

## Home Assistant connection

`HomeAssistantPlugin.configure(url, token, verify_tls=True)` stores the URL and `verify_tls` flag in the plugin's settings and the long-lived token in the secret store, then (re)starts a WebSocket stream (`stream.py`) that loads all states and follows `state_changed` events. The stream reconnects with backoff (1, 2, 5, 15, 30 s); a rejected token stops it and is reported in `status()["error"]` instead of retrying. `verify_tls=False` exists for self-signed LAN installs and must be chosen explicitly.

### Home Assistant allow-list and levels

Only entities on the plugin's allow-list (`allowed` setting, managed with `set_allowed`) can be controlled; an empty list allows nothing, and a non-listed entity is rejected before any request is sent. `search_entities(query)` lists entities for pickers. `home_assistant.set_level` sets a light's brightness or a cover's position, after checking from the entity's attributes that it supports that.

`home_assistant.adjust_level` changes brightness or position by a signed step. Bind one binding per knob direction (for example `TURN_CW` with `step=10` and `TURN_CCW` with `step=-10`) for relative control; the result is clamped to 0-100.
