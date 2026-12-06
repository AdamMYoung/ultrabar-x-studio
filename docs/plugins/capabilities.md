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
