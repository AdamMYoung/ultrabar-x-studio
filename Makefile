.PHONY: setup install lint fmt typecheck layers test coverage docs build clean run run-cli \
	build-linux build-linux-run build-mac build-windows build-native

# `--fix` locally, empty in CI (`make lint RUFF_FIX=`): a gate must fail on a fixable
# finding, not silently rewrite a tree it is about to discard.
RUFF_FIX ?= --fix

install:
	uv sync --all-extras

# One-shot dev setup: dependencies (incl. GUI + dev group) and the git hooks.
setup: install
	uv run pre-commit install --install-hooks

flatpak-deps: ## Regenerate packaging/flatpak/python-deps.json from uv.lock
	uv run python scripts/flatpak_deps.py

flatpak: ## Build and install the Flatpak for this user (needs org.flatpak.Builder)
	rm -rf dist && uv build
	flatpak run org.flatpak.Builder --user --install --force-clean build/flatpak \
		packaging/flatpak/io.github.AdamMYoung.UltraBarXStudio.yml

lint:
	uv run ruff check $(RUFF_FIX) .
	uv run ruff format --check .
	uv run ty check src
	uv run lint-imports
	uv run python scripts/check_ui_strings.py
	uv run python scripts/flatpak_deps.py --check

# Refresh the translation template after changing UI strings.
translations:
	uv run --extra gui pyside6-lupdate -no-obsolete src/ultrabarx_studio/ui/qml/*.qml src/ultrabarx_studio/ui/viewmodel.py src/ultrabarx_studio/ui/scene_editor.py src/ultrabarx_studio/ui/tray.py -ts src/ultrabarx_studio/ui/i18n/ubx_template.ts

fmt:
	uv run ruff format .

test:
	uv run pytest

# What CI runs: branch coverage with a global floor (pyproject) plus a stricter floor for the
# pure core (domain + application).
coverage:
	QT_QPA_PLATFORM=offscreen uv run pytest --cov --cov-report=term-missing:skip-covered --cov-report=xml --cov-report=html
	uv run python scripts/check_core_coverage.py coverage/coverage.xml

docs:
	uv run mkdocs build --strict

build:
	uv build

clean:
	rm -rf dist build site coverage .coverage .pytest_cache .ruff_cache .import_linter_cache

# ---------------------------------------------------------------------------------------------
# Dev: run and build for each OS
#
# `run` launches the desktop app from source on any OS. The `build-*` targets produce a distributable
# for one OS. PyInstaller cannot cross-compile, so build-mac / build-windows must run on that OS
# (CI does exactly this on release; see .github/workflows/deploy.yml). build-linux makes a local
# Flatpak, which is how Bazzite users get Studio.
# ---------------------------------------------------------------------------------------------

FLATPAK_ID := io.github.AdamMYoung.UltraBarXStudio
FLATPAK_MANIFEST := packaging/flatpak/$(FLATPAK_ID).yml
PYINSTALLER := uv run --with pyinstaller pyinstaller packaging/pyinstaller/studio.spec --noconfirm

run: ## Launch the desktop app from source (mock device until the real transports land)
	uv run ubx-gui

run-cli: ## Print one reading of every metric through the CLI
	uv run ubx metrics

build-linux: ## Build the Flatpak into dist/ (needs flatpak-builder; on Bazzite: `flatpak install flathub org.flatpak.Builder`)
	@command -v flatpak-builder >/dev/null || command -v flatpak >/dev/null || { echo "flatpak is required"; exit 1; }
	mkdir -p dist
	flatpak run org.flatpak.Builder --force-clean --user --install-deps-from=flathub \
		--repo=dist/flatpak-repo build/flatpak $(FLATPAK_MANIFEST) \
		|| flatpak-builder --force-clean --user --install-deps-from=flathub \
		--repo=dist/flatpak-repo build/flatpak $(FLATPAK_MANIFEST)
	flatpak build-bundle dist/flatpak-repo dist/ultrabarx-studio.flatpak $(FLATPAK_ID)
	@echo "Built dist/ultrabarx-studio.flatpak  (install: flatpak install --user dist/ultrabarx-studio.flatpak)"

build-linux-run: build-linux ## Build, install and launch the Flatpak
	flatpak install --user --noninteractive --reinstall dist/ultrabarx-studio.flatpak
	flatpak run $(FLATPAK_ID)

build-mac: ## Build the macOS app (run on macOS)
	@[ "$$(uname -s)" = "Darwin" ] || { echo "build-mac must run on macOS (PyInstaller cannot cross-compile)"; exit 1; }
	uv sync --all-extras
	$(PYINSTALLER)

build-windows: ## Build the Windows exe (run on Windows, e.g. in Git Bash/MSYS with make)
	@case "$$(uname -s)" in MINGW*|MSYS*|CYGWIN*) ;; *) echo "build-windows must run on Windows (PyInstaller cannot cross-compile)"; exit 1;; esac
	uv sync --all-extras
	$(PYINSTALLER)

build-native: ## Build for the OS you are on
	@case "$$(uname -s)" in \
		Linux) $(MAKE) build-linux;; \
		Darwin) $(MAKE) build-mac;; \
		MINGW*|MSYS*|CYGWIN*) $(MAKE) build-windows;; \
		*) echo "unsupported OS"; exit 1;; esac
