# Architecture

Layers, enforced in CI by [import-linter](https://import-linter.readthedocs.io) (`make lint`):

```
ui, cli ──► app.py (composition root) ──► infrastructure ──► domain
                     │                                         ▲
                     └────────► application ───────────────────┘
plugins.api ──► domain          plugins.builtin ──► plugins.api
```

| Package | Responsibility | May import |
| --- | --- | --- |
| `domain` | Models, events, errors and **ports** (`typing.Protocol`s) | nothing in the project |
| `application` | Use-cases: `DeviceManager`, `ControlService`, `MetricsService`, `PluginHost`, `InProcessEventBus` | `domain`, `plugins.api` |
| `infrastructure` | Adapters: transports, OS services, settings/secret storage | `domain` |
| `plugins.api` | The public, versioned plugin SDK | `domain` |
| `plugins.builtin` | Bundled plugins (same API as third parties) | `plugins.api` |
| `ui`, `cli` | Front-ends (Qt, including Qt Quick/QML per ADR 0006, is confined to `ui`) | `app`, `application`, `domain` |
| `app` | Wires concrete adapters to ports (`build_studio`) | everything |

## SOLID in practice

- **S** each service has one job (`ControlService` routes input; it does not talk to hardware).
- **O** new device kinds, OS adapters and plugins are *added*; nothing existing is edited.
- **L** every `DeviceTransport` (mock, ADB, CoreBridge) must pass the same contract tests.
- **I** small ports (`MetricSource`, `ActionHandler`, `SecretStore`…) rather than one fat interface.
- **D** services depend on ports; only `app.py` names concrete classes.

## Data flow

`DeviceTransport.input_events` → `DeviceManager` → `InputReceived` on the bus →
`ControlService` looks up the gesture binding → `ActionRegistry` → plugin action.
Metrics: `MetricsService` polls every plugin `MetricSource` and publishes `MetricsSampled`.

## Event bus guarantees

Handlers run sequentially in registration order (exact type, then base types); `publish` returns once all have run. A handler that raises or exceeds the timeout (default 5 s) is logged and skipped. Subscribing or unsubscribing during a publish only affects later publishes.

## Ports added in D02

`Clock` (replaceable time source, `infrastructure.clock.SystemClock`) and `DeviceTransport.module_changes()` (modules going online/offline); `DeviceManager` re-reads and republishes the inventory on each change.

## Settings and secrets storage

`settings.json` is versioned (`{"version": 2, "data": {...}}`); older flat files migrate on load and are rewritten on the next save. Secrets use the OS keychain; when no usable keyring exists (e.g. headless Linux) Studio falls back to a `0600` `secrets.json` in the config dir and logs a warning that it is unencrypted.

## Connection state machine

`DeviceManager.state` moves DISCONNECTED → CONNECTING → CONNECTED. If the input stream ends while connected, it enters RECONNECTING and retries with backoff (default 1, 2, 5, 10, 30 s, repeating the last) until it succeeds or `disconnect()` is called. Every transition publishes `ConnectionStateChanged(state, attempt)`.

## System metrics sensors

`system_metrics` reports `cpu.usage`, `memory.usage`, `disk.usage` (the drive holding the user's files, or the one given to `SystemMetricsSource(disk_path)`; never `/`, which on image-based Linux is always full), plus `cpu.temperature` and `gpuN.usage|memory|temperature` where the hardware exposes them: AMD through amdgpu sysfs, NVIDIA through the optional `nvidia-ml-py` (`pynvml`) package, numbered after the AMD cards so keys stay unique. A sensor that is missing or errors is simply omitted; sampling never raises. Apple and Windows GPU readers are not implemented yet.

## Scenes

`domain/scenes.py` models a **Base** `Layer` (widget slots, VivoCube face, key bindings, knob target and press) and `Scene`s that store only the fields they override. `resolve(base, scene)` returns the effective layer, so editing the Base reaches every scene that does not override that field. `capture` builds a scene from the difference between the Base and the current setup, and both models round-trip through plain JSON. Triggers, activation and storage come in S02 to S05.

`application/scene_service.py` (`SceneService`, exposed as `Studio.scenes`) activates scenes (publishing `SceneChanged` and running each scene's enter actions through `ControlService`), previews a scene for N seconds with automatic revert (or Keep / Revert now), captures the current bar as a scene, reorders priority and keeps 20 undo steps. State is saved in the settings store under `scenes`.

### Triggers

A scene can carry triggers (`app`, `presence`, `time`, `ha`, `key`) and a hold time. `domain/triggers.decide` is the pure rule: the highest scene in the priority list whose enabled trigger matches the current context wins; the active scene's hold time stops anything else switching it away early; with no match the current scene stays. The decision carries a plain-language reason that the UI trigger simulator shows. `TriggerEngine` (`Studio.triggers`) keeps the context (`set_fact`), applies decisions through `SceneService`, and polls a `FocusSource` for the focused app. Focus adapters: X11 (`xprop`) and Windows (Win32 + psutil) first; Wayland and macOS fall back to `UnsupportedFocus`, so app-focus triggers simply never fire there until a compositor-specific plugin exists. Nothing feeds the `presence`, `time`, `ha` or `key` facts yet; those producers are future work.

### Sharing scenes

`domain/scene_io.py` exports a scene as `{"format": "ubx-scene", "version": 1, "scene": {...}}`. Import checks the format, refuses documents from a newer Studio, upgrades older versions through `MIGRATIONS[n]` (one function per format change) and lists any action ids no installed plugin provides in `ImportResult.missing_actions` instead of dropping them. `SceneService.export/import_text` give imported scenes a fresh id if theirs is taken.

## Qt Quick (QML) UI

ADR 0006 moves the UI to Qt Quick. `ui/viewmodel.py` (`StudioViewModel`) is a `QObject` that subscribes to the event bus and exposes `connected`, `status`, `modules`, `metrics` and `plugins` plus the `connectDevice`/`disconnectDevice` slots; it holds no business logic. `ui/qml/` has the shared `Theme` singleton (design tokens), `Main.qml` (navigation rail) and the Device, Metrics and Plugins pages. `ui/qml_app.py` loads them and `ubx-gui` launches the result. It also exposes the `actions` list, `actionResult` and the `runAction(id, "key=value ...")` slot for the Actions page. The earlier widget interface has been removed; `QtWidgets` is still used for the application object and tray menu. The QML files are included in the wheel and in the PyInstaller bundle.

### Shell: scene switcher and command bar

The QML shell shows a scene switcher (Base plus every scene), a preview banner with Keep/Revert while `SceneService.previewing`, and a command bar (Ctrl/Cmd+K) listing pages, scenes and actions from `StudioViewModel.commands`. Ctrl+1..8 jump to pages. `SceneService.preview` now marks itself as previewing before it publishes `SceneChanged`, so listeners see the right state. The draft-mode banner waits for S05.

The Scenes page lists scenes in priority order with trigger summary, hold time and per-field Overridden/Inherited state, and offers raise/lower, preview, copy, delete, capture-from-current and a trigger simulator that shows `decide`'s explanation. Each row also shows a text thumbnail of the resolved layer, and new scenes can start from a template (`domain.SCENE_TEMPLATES`).

The scene editor (`ui/scene_editor.py`, `SceneEditor.qml`) changes one scene at a time through `SceneService.update`, so every edit is undoable: Override/Reset per field, triggers (`domain.validate_trigger`), enter actions and hold time. Key bindings are shown as a count and cannot be edited there yet. It signals QML only when what it shows changes (`refresh`), because rebuilding the form on every app-wide update would discard half-typed text.

## Tray and background mode

`ui/tray.py` (`TrayController`, used by `ubx-gui`) shows connection and update status in the tray tooltip and offers Open, Start at login and Quit. While a system tray exists, closing the window only hides it (setting `ui.close_to_tray`, default on); without a tray, closing quits. Desktops without a tray (stock GNOME without an extension) therefore behave like a normal window.

Start at login is the `Autostart` port (`Studio.autostart`): an XDG autostart `.desktop` file on Linux, a LaunchAgent plist on macOS and a current-user `Run` registry value on Windows. The entry starts Studio with `--background` (hidden in the tray). The widget-UI builds ignore that flag.

**Flatpak:** a sandboxed app cannot write the host's autostart folder. The supported route is the XDG desktop portal `org.freedesktop.portal.Background.RequestBackground` with `autostart: true` and the command to run; the desktop may ask the user to allow it. Studio does not call the portal yet, so the menu item is disabled in Flatpak builds.

## Accessibility, theming and translation

- Every user string in the Qt Quick UI goes through `qsTr` (QML) or `self.tr` (view-model, tray). `scripts/check_ui_strings.py` enforces this in `make lint` and pre-commit.
- `make translations` refreshes `ui/i18n/ubx_template.ts`. To add a language, copy it to `ubx_<code>.ts`, translate it and compile it with `pyside6-lrelease` to `ubx_<code>.qm`; the launcher loads the file matching the system locale. No translations ship yet.
- A High contrast switch (setting `ui.high_contrast`) swaps the `Theme` palette. Rail buttons show a focus ring for keyboard users, and the window palette is derived from the theme so standard controls stay readable.
- Not translated: text that comes from plugins, devices, scene field names, trigger kinds and the trigger-decision explanations produced by the domain layer.

## Bindings editor

Automate → Keys and knobs lists every control and gesture of the attached modules (`domain.controls_for`), and saves, tests and removes bindings through `ControlService`. Control names (`key1`.., `knob`) are provisional until the real device's events are decoded (L01/L06). An action can offer values for a parameter with an optional `async suggest(param) -> list[str]` method, read through `ActionRegistry.suggestions`; the Home Assistant actions use it to list allowed entities, so the page needs no knowledge of Home Assistant.

**Pick by pressing:** `ControlService.capture(timeout)` returns the next gesture and does not run its binding; it returns `None` after the timeout (10 s) or `cancel_capture`, and a new capture replaces a pending one. Keys and knobs uses it to select the matching row; leaving the page cancels. Choosing from the list remains the fallback.

## Integrations

A plugin that connects to a service implements the `Integration` port (setup fields, health, connect/test/disconnect, resources and an allow-list); `PluginHost.integration(id)` returns it, so the UI never imports a plugin. The Integrations page lists those integrations and, separately, services marked "Not in this build". `application.usage_of` reports the scenes and bindings that run any action the plugin registered (`ActionRegistry.owned_by`); disconnecting something in use asks for a second click. When health says `needs_attention` (Home Assistant rejected the token) the page offers Reconnect, and the Bindings and Scenes pages mark affected rows. `ControlService.bindings()` lists saved bindings from an index that is maintained on `bind`/`unbind`; bindings written before the index existed are not listed until saved again. Widgets do not appear under "Used by" because there is no widget model yet.

**Library page (plugins):** shows each plugin's declared capabilities in plain language. Enabling asks the user to review them; disabling a plugin whose actions are used by scenes or bindings lists what will stop working. The choice is saved and applies at the next start. Widgets, faces and in-app installation are not in this build.

**Review before first run:** a plugin discovered from outside `plugins/builtin/` is not started until the user accepts its permissions (the Review button, or `ubx plugin enable <id>`). The acceptance (`plugins.approved`) is tied to the plugin's class and capability list, so a different class reusing the id, or an update asking for more, is held again. This is consent, not a sandbox: loading the entry point already imports the plugin's module, so installing a package still means trusting it.

## Monitor page

One tile per metric with its value, a bar history (`MetricsService.history`, last 60 readings), the plugin that reports it (`MetricsService.origin`) and the bar slot that shows it, taken from the active scene's resolved `slots`. A CPU tile is highlighted at or above the saved threshold (`monitor.cpu_threshold`, default 90). Studio has no on-screen preview of the bar, so only the tile is highlighted.

## Packaged builds

PyInstaller runs `packaging/pyinstaller/entry.py`, which only imports and calls the app: running `qml_app.py` itself as the script would put its `__file__` at the bundle root and lose the QML files. `--self-test [report-file]` (`ui/selftest.py`) starts the built-in plugins and loads the interface against a throwaway configuration without opening a window. `deploy.yml` runs it on the frozen executable and requires the "self-test passed" report, because a build that does nothing also exits successfully.

**Event loop:** both desktop interfaces start through `ui/event_loop.run_app`. Startup runs as a task inside `run_forever`; running it with qasync's `run_until_complete` let background tasks take their first step with no running loop, which broke network work such as the update check.

**Flatpak:** `packaging/flatpak/` uses the KDE runtime with the PySide base app. `python-deps.json` is generated from `uv.lock` (`make flatpak-deps`; `make lint` fails if it is stale) and the app's own wheel is installed from `dist/`. `make build-linux-run` builds, installs and launches it; `.github/workflows/flatpak.yml` builds it and runs `--self-test` inside the sandbox. A Flathub submission would need a from-source build.

## Design system (QML)

`ui/qml/Theme.qml` holds the canvas's tokens, type sizes and motion durations. `UbxStyle/` is the app's own Qt Quick Controls style, selected by `qml_app.apply_design()`, so buttons, fields, dropdowns, switches, checkboxes and spin boxes look the same on every OS (`highlighted` = primary, `flat` = quiet). Building blocks: `UText` (type roles), `SectionLabel`, `UCard`, `Pill`, `StatusDot`, `Rise`. Inter Tight and JetBrains Mono are bundled (OFL); they are variable fonts, so weight is set with `font.variableAxes`, not `font.weight`. Qt has no reduce-motion hint, so it is a Studio setting (`ui.reduce_motion`) that sets every duration to zero.

## Shell and navigation

`Main.qml` is the shell: `NavRail` (Scenes, Automate, Integrations, Library, Monitor, Device, Settings), `HeaderBar` (scene switcher, search, alerts, undo, device pill) and the preview and reconnect banners. Pages are addressed by the stable keys in `viewmodel.PAGES`, whose order must match the `StackLayout`; never navigate by a literal index. Each page change plays `Rise`. Automate combines key bindings and one-off actions; Settings holds appearance and updates. Alerts list only what Studio knows: an integration needing reconnection, a plugin awaiting review, an available update.

## Bar page

`ui/bar.py` (`BarViewModel`, QML name `barModel`) draws the Core's three slots and each attached module, edits one selected item and keeps a short gesture log. Edits go to the active scene, otherwise to the Base: slots are layer fields; a Base key or knob press is an ordinary binding; a scene's key or knob press is a layer override. At run time `SceneService.request_for` (wired into `ControlService.use_override` in `app.py`) lets the active setup replace the binding for single presses; long press, double press and turning always use bindings. `ControlService` publishes `GestureHandled` for the log. The preview is local: Studio cannot yet send a layout to the Core, and the page says so. `face` and `knob_target` are stored but have no editor here because nothing acts on them yet.

## Scenes page

A list (the Base, then scenes in priority order) beside the selected setup. `SceneCard` shows a `MiniBar` thumbnail drawn from `barModel.miniature(sceneId)` with the same `Aluminium` housing as the Bar page, trigger chips and the active badge. The editor is inline (`SceneEditor.qml`), deletion is undone from the header, and "Edit on the bar" activates the setup and opens the Bar page. Creating a scene is capture-the-current-setup or a template.

## Automate and Integrations

Keys and knobs lists every gesture as a row (control, gesture, what it runs, Test) with the editor beside it; a row says when the active scene replaces it or an integration needs reconnecting, and picking by pressing pulses while waiting and flashes the chosen row. Integrations is a card catalogue with the detail below. `StudioViewModel` exposes outcomes as state, not as text to be parsed: `bindingFailed`, `actionFailed`, `integrationBusy`, `integrationFailed` and `resourcesState` (`idle`, `loading`, `empty`, `results`, `error`). Choosing another integration clears the previous one's result and search. Module names come from `ui/names.py`.

## Library, Monitor, Device and Settings

Cards throughout; the plugin review dialog and the command bar use the app's own surfaces and fade in. Device shows searching, failure and the facts the Core reported (`connecting`, `connectFailed`, `deviceFacts`); the update card shows checking and failure (`updates.checking`, `updates.failed`). Monitor and Library have empty states.

## First run and the demo device

`FirstRun.qml` replaces the shell until `ui.onboarded` is set: find and connect a device (required), add a starting scene (skippable), connect Home Assistant (skippable), then the Bar page with a one-line hint. Settings can run it again. `PairingCard` pairs and sets up the bar there and on the Device page. `Studio.demo_device` is true when `app.py` wired the mock transport; `DemoNotice` and the Bar page say so wherever someone could mistake it for hardware.

The window is built before the asyncio loop runs, so QML must not start asynchronous work from `Component.onCompleted`; use a timer that retries, and note the view-model drops work asked for with no running loop. `tests/ui/test_first_run.py` fails on any QML warning while visiting every page.

## Settings and backups

Settings has General (start at login, run setup again), Appearance, Updates (wording depends on the install channel), Backups and Diagnostics; `ui/settings_model.py` backs the cards the main view-model does not.

A backup (`domain/backup.py`, format `ubx-backup`) holds the Base, scenes, key bindings and three preferences. It never holds secrets, integration settings, plugin approvals or allow-lists, so restoring someone else's file cannot widen what Studio may reach. It can still define actions that run, so opening one only creates a draft: the card lists every action with its parameters and the scenes that start by themselves, and nothing changes until Apply. A damaged file is rejected whole. `application/backup_service.py` keeps what Apply replaced so it can be put back until Studio closes.

Diagnostics is an allow-list (versions, OS, channel, connection state, plugin states); do not add settings, addresses or paths to it.

## Network discovery

`infrastructure/transport/discovery.py` (`UdpDiscovery`) broadcasts on each private IPv4 network and, only if nothing answers, asks at most 254 addresses on at most four networks. Replies are parsed strictly (`docs/protocols.md`). The desktop app and `ubx discover` use it; `--demo` selects the built-in device instead.

## KnobKey

The hardware has a centre key (`key1`) and a dial around it that only turns, so `knob` offers the two turn gestures and nothing else. The Bar page sends dial editing to Automate and draws the key inside the dial, and the DotKey as two stacked round keys beside an upright pill of the same width, evenly spaced (`key1` pill, `key2` bottom, `key3` top).

## Gestures

`domain/gestures.py` turns raw key states and dial amounts into `InputEvent`s with times passed in. A long press is 0.6 s; a double press needs a second press within 0.3 s, and a press is only held back for that window when a double press is bound to the key. A held key not heard from for 1 s is forgotten. Each dial report is one turn gesture whatever its size.

## ADB

`infrastructure/platform/adb_locator.py` finds `adb` (a configured path, a bundled copy, `PATH`, then usual SDK folders); Studio never downloads it. `infrastructure/transport/adb.py` runs it without a local shell, quotes every argument for the device's shell, only talks to private IPv4 addresses, puts a timeout on every command, and kills streamed commands when their block ends (checked on a Core: the remote process ends too).

## Paired device link (the default)

`infrastructure/transport/corebridge.py` is a `DeviceTransport` and a `BarPairing` over the
Core's own TLS service (`core_link.py`, `docs/protocols.md`). Pairing stores the token in the
`SecretStore` and the certificate's fingerprint in settings (`paired_cores.py`); nothing is sent
to a different certificate. `set_up` **replaces** the Core's module list and layouts
(`core_layout.py`) so every gesture comes back as a computer action, and the Core must then be
restarted. Knob turns arrive only as a volume level, so they count as the first KnobKey. The
link answers the Core's CPU, memory and storage requests from the metrics service.

`Studio.pairing` is set when this link is in use. The setting `device/link` = `adb` selects the
ADB link below at the next start. The UI must warn and get a confirmation before `set_up`.

## ADB device link (listen only)

`infrastructure/transport/adb_bus.py` is a `DeviceTransport` over `candump can0`: it identifies modules from their announcements, maps their reports to gestures, marks silent modules offline, and checks a quiet link so a dropped Wi-Fi connection ends the streams and `DeviceManager` reconnects. It never writes to the bus or the Core, so `send` is refused. Modules that joined before Studio started are unknown until reattached.
`build_studio(real_device=True)` wires the chosen link with `UdpDiscovery`; the default stays the mock so tests and tools never touch the network by accident, and `ubx-gui` asks for real hardware unless given `--demo`. The UI remembers the last Core, tries its address before searching (anything on the network can answer a search, and ADB does not prove which device answered), offers a typed address, and shows the ADB risk wherever it offers that link.

Module identities are remembered per Core (`module_memory.py`: bus address to serial and product id), and a remembered module is listed once its address is heard, which takes a few seconds. If modules are swapped while Studio is not listening and one takes another's address, it is shown wrongly until it is reattached.

`adb` shares one connection per device across the computer, so Studio drops it only when it is dead or when the user's Studio disconnects.

## Reading names

`domain/metric_names.py` names metric keys (built-ins, then what the source supplied with markup removed, then words from the key); `ui/names.py` translates the built-ins. Keys, not names, are stored.

## Slot widgets

A Core slot holds a metric key or a built-in widget id (`domain/widgets.py`: `clock.time`, `clock.datetime`). `ui/clock.py` formats them with the system locale unless Settings forces 12 or 24 hours (`ui.clock_hours`); `BarViewModel` refreshes the preview at each minute boundary. Like readings, they appear only in Studio's preview: nothing is drawn on the Core.

## Scene actions

`application/scene_actions.py` registers `scene.activate`, `scene.next`, `scene.previous` and `scene.base` at start-up (built in, not a plugin). A scene's start actions cannot switch again from within a switch. `ControlService.resolve` decides what a gesture runs: a Base key that switches scenes is only replaced by a scene that gives it another scene action. Actions may offer `label(param, value)` and `describe(params)` so pickers and previews show names.

## Dial jobs

Selecting a dial on the Bar page binds both directions at once (`ui/bar.py: DIAL_JOBS`): output volume, microphone level, a Home Assistant light, or scenes. Audio goes through `PlatformServices` (`device` empty for the default, `mic` for input): Linux can choose devices (`pactl`), macOS and Windows use the default only and refuse what they cannot do. Steps stay within 0-100 %.

One dial report is one step. Turns do not hold up other input: while a dial's action runs, only its newest turn waits (`ControlService._turn`), so a spin cannot build a backlog.

## Action forms

`ui/forms.py` turns `ParamSpec`s and suggestions into fields; `ParamForm.qml` is used by the Bar inspector, Automate, scene start actions and the run-once page. Answers are saved in the same form as before. Installed programs come from `PlatformServices.applications()` (Linux menu entries, macOS Applications folders; none on Windows yet, or inside the Flatpak, where the field is plain text).

## Spotify

The `spotify` plugin controls the running desktop app through `PlatformServices` (`now_playing`, `media_command`, `media_change_volume`): MPRIS via `gdbus` on Linux, AppleScript on macOS, not yet on Windows. No account, no network. Its reading uses `MetricSample.text`; use `sample.display()` anywhere a reading is shown.

## Module order

`domain/layout.py` orders the Core and modules left to right from `layout.order`; the Bar page moves the selected module and flashes a module when it is used. The order is not part of backups.
