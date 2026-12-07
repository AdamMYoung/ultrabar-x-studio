# Contributing

Thanks for helping! Setup: `uv sync --all-extras && uv run pre-commit install --install-hooks`.

## Gates (all must pass; CI runs the same)

```bash
make lint       # ruff, ruff format, ty, import-linter layer contracts
make coverage   # tests; fail under 85% overall and 95% for domain+application
```

Commits use [Conventional Commits](https://www.conventionalcommits.org) (`feat:`, `fix:`, `docs:` …).

## Run and build

```bash
make run ARGS=--demo # desktop app from source with the built-in device (omit ARGS for a real bar)
make build-linux     # local Flatpak -> dist/ultrabarx-studio.flatpak (Bazzite/Linux)
make build-linux-run # ...then install and launch it
make build-mac       # run on macOS; PyInstaller cannot cross-compile
make build-windows   # run on Windows (Git Bash/MSYS)
make build-native    # whichever applies to the OS you are on
```

## Rules of the road

- Respect the layers in [docs/architecture.md](docs/architecture.md); import-linter enforces them.
- New behaviour needs tests. Public API or behaviour change needs docs in the same PR.
- New device kinds, OS support and integrations should be **plugins or adapters**, not edits to core.

## Clean-room policy (important)

Proprietary software exists for this device (e.g. the closed-source UltraBar Studio for Windows).
**Do not copy, translate or paraphrase its code**, and do not paste it into issues or PRs. You
may use what you learn about *behaviour* and *public interoperability facts* (ports, message
fields, product ids), written up in your own words in `docs/protocols.md`. If you have read
its source, say so in your PR so a maintainer can judge whether you should work on that area.

## Releasing

Maintainers publish a GitHub release; see [docs/packaging.md](docs/packaging.md).
