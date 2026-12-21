.PHONY: check sync-skills codex-plugin claude-plugin hermes-plugin hermes-catalog-plugin marketplace
CODEX_PLUGIN_DIR ?= dist/codex
CLAUDE_PLUGIN_DIR ?= dist/claude
HERMES_PLUGIN_DIR ?= dist/hermes
HERMES_PLUGIN_ARCHIVE ?= dist/dreaming-lens-hermes.zip
HERMES_CATALOG_DIR ?= dist/hermes-catalog
PLUGIN_PYTHON ?= $(or $(wildcard .venv/bin/python),$(wildcard .venv/Scripts/python.exe),python3)
CHECK_SCRIPTS = scripts/sync_skills.py scripts/build_plugins.py scripts/build_hermes_catalog.py skills/setup/scripts/setup.py $(wildcard scripts/publication/*.py scripts/publication_gate.py)
CATALOG_PYTHON = $(wildcard packaging/hermes_catalog/*.py)
check:
	uv run --no-sync shellcheck skills/setup/scripts/setup.sh
	uv run --no-sync ruff check src tests $(CHECK_SCRIPTS) $(CATALOG_PYTHON)
	uv run --no-sync ruff format --check src tests $(CHECK_SCRIPTS) $(CATALOG_PYTHON)
	uv run --no-sync mypy
	uv run --no-sync mypy --strict $(CHECK_SCRIPTS)
	uv run --no-sync mypy --strict $(CATALOG_PYTHON)
	npm run check
	uv run --no-sync pytest

sync-skills:
	uv run --no-sync python scripts/sync_skills.py

codex-plugin:
	python3 scripts/build_plugins.py codex "$(CODEX_PLUGIN_DIR)"

claude-plugin:
	python3 scripts/build_plugins.py claude "$(CLAUDE_PLUGIN_DIR)"

marketplace:
	python3 scripts/build_plugins.py both "$(or $(MARKETPLACE_DIR),dist/marketplace)"

hermes-plugin:
	python3 scripts/build_plugins.py hermes "$(HERMES_PLUGIN_DIR)" --archive "$(HERMES_PLUGIN_ARCHIVE)"

hermes-catalog-plugin:
	"$(PLUGIN_PYTHON)" scripts/build_hermes_catalog.py "$(HERMES_CATALOG_DIR)"
