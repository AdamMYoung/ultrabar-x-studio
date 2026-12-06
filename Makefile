.PHONY: install lint fmt typecheck layers test coverage docs build clean

# `--fix` locally, empty in CI (`make lint RUFF_FIX=`): a gate must fail on a fixable
# finding, not silently rewrite a tree it is about to discard.
RUFF_FIX ?= --fix

install:
	uv sync --all-extras

lint:
	uv run ruff check $(RUFF_FIX) .
	uv run ruff format --check .
	uv run ty check src
	uv run lint-imports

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
