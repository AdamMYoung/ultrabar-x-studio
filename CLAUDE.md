# UltraBar X Studio

Open source (Apache-2.0) Python/PySide6 manager for the Sanyron UltraBarX. Layered, SOLID,
plugin-first: read [docs/architecture.md](docs/architecture.md) first.

**Clean-room:** `../ultrabar-studio` is proprietary. Never copy or paraphrase its code; use it
only to learn behaviour and public interoperability facts, recorded in our own words.

## Commands
`make lint` (ruff + ty + import-linter) · `make test` · `make coverage` (CI gate: 85% overall,
95% domain+application) · `make docs`. Run `make lint coverage` before committing.

## Rules
- Layer rules live in `[tool.importlinter]`; do not weaken a contract to make a change pass.
- Only `app.py` constructs concrete adapters. Only `ui/` imports Qt.
- Built-in plugins may import only `plugins.api` and `domain`.
- Docs are part of the change; update `docs/` and any skill in `.claude/skills/` you touched.

Local planning material (untracked): `tickets/` (start at `tickets/README.md`) and
`.claude/skills/` (load the relevant `ubx-*` skill before working an area).
