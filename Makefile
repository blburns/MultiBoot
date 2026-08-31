# Multi-Netboot — install, test, render, and run via venv/ (not .venv).
#   make help
#   make install
#   make run              # control plane + site agent (run.py)

PYTHON  ?= ./venv/bin/python
PIP     ?= ./venv/bin/pip
SITE    ?= lab
HOST    ?= 127.0.0.1
CONTROL_PORT ?= 8743
AGENT_PORT   ?= 8744

.DEFAULT_GOAL := help

.PHONY: help install test lint fmt check validate render apply apply-restart \
	run serve agent bundles bundles-fetch assets assets-fetch sites machines daemons version clean

help:
	@echo "Multi-Netboot (venv/, site=$(SITE))"
	@echo
	@echo "  make install         create venv/ and pip install -e '.[dev]'"
	@echo "  make test            pytest"
	@echo "  make lint            ruff check"
	@echo "  make fmt             ruff format"
	@echo "  make check           lint + test + validate"
	@echo "  make validate        validate catalogs + site overlay"
	@echo "  make render          generate iPXE, unattended, daemon configs"
	@echo "  make apply           render (daemons not restarted)"
	@echo "  make apply-restart   render and reload daemons (ALLOW_CONTROL=1)"
	@echo "  make run             control plane + agent (python run.py)"
	@echo "  make serve           control plane only (:$(CONTROL_PORT))"
	@echo "  make agent           site agent only (:$(AGENT_PORT))"
	@echo "  make bundles         dry-run bundle fetch"
	@echo "  make bundles-fetch   fetch iPXE NBPs and copy simple-* bins"
	@echo "  make assets          kernel/initrd readiness for SITE"
	@echo "  make assets-fetch    dry-run kernel/initrd fetch plan"
	@echo "  make sites           list site ids"
	@echo "  make machines        list machines for SITE"
	@echo "  make daemons         SimpleDaemons status for SITE"
	@echo "  make version         print package version"
	@echo "  make clean           pytest cache, build artifacts, var/"
	@echo
	@echo "Overrides:  make run SITE=dc1 HOST=0.0.0.0"

venv/bin/python:
	python3 -m venv venv

venv/bin/multi-netboot: venv/bin/python pyproject.toml
	$(PIP) install -e ".[dev]"
	@touch venv/bin/multi-netboot

install: venv/bin/multi-netboot

test: venv/bin/multi-netboot
	$(PYTHON) -m pytest -q

lint: venv/bin/multi-netboot
	$(PYTHON) -m ruff check src tests run.py

fmt: venv/bin/multi-netboot
	$(PYTHON) -m ruff format src tests run.py

validate: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot validate --site $(SITE)

render: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot render --site $(SITE)

apply: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot apply --site $(SITE)

apply-restart: venv/bin/multi-netboot
	MULTI_NETBOOT_ALLOW_CONTROL=1 $(PYTHON) -m multi_netboot apply --site $(SITE) --restart

run: venv/bin/multi-netboot
	$(PYTHON) run.py --site $(SITE) --host $(HOST) \
		--control-port $(CONTROL_PORT) --agent-port $(AGENT_PORT)

serve: venv/bin/multi-netboot
	$(PYTHON) run.py --control-only --site $(SITE) --host $(HOST) \
		--control-port $(CONTROL_PORT)

agent: venv/bin/multi-netboot
	$(PYTHON) run.py --agent-only --site $(SITE) --host $(HOST) \
		--agent-port $(AGENT_PORT)

bundles: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot bundles fetch --dry-run

bundles-fetch: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot bundles fetch

assets: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot assets-status --site $(SITE)

assets-fetch: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot assets-fetch --site $(SITE)

machines: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot machines list --site $(SITE)

daemons: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot daemons status --site $(SITE)

sites: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot sites

version: venv/bin/multi-netboot
	$(PYTHON) -m multi_netboot version

check: lint test validate

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache build *.egg-info src/*.egg-info
	rm -rf var
	find src tests -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find src tests -type f -name '*.py[cod]' -delete 2>/dev/null || true
