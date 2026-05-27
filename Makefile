# MongoDB.local 2026 — demo "Dos clientes, una plataforma"
#
# Quick reference:
#   make verify              pre-flight environment check
#   make seed                full 10k product seed (idempotent; ~40s if fresh)
#   make demo                run with auto session id (timestamp)
#   make demo SESSION=foo    run with explicit session id
#   make demo-fresh          clear that session and run
#   make reset               drop search/vector indexes (KEEPS embeddings)
#   make reset-memory        clear chat history + design decisions
#   make backup              record a backup mp4 of one full run

.PHONY: help verify seed seed-smoke demo demo-fresh reset reset-memory reset-session clean-all backup install

.DEFAULT_GOAL := help

PY     := .venv/bin/python
SESSION ?= demo_$(shell date +%Y%m%dT%H%M%S)

help:
	@echo "MongoDB.local demo — make targets:"
	@echo "  make verify              pre-flight environment check"
	@echo "  make install             create .venv and install requirements.txt"
	@echo "  make seed                full 10,000 product seed (idempotent)"
	@echo "  make seed-smoke          100 products to products_smoke (testing only)"
	@echo "  make demo SESSION=foo    run demo with given session id"
	@echo "  make demo                run demo with auto session id ($(SESSION))"
	@echo "  make demo-fresh          clear session memory then run demo"
	@echo "  make reset               drop vector + search indexes (KEEPS embeddings)"
	@echo "  make reset-memory        clear all chat history + design decisions"
	@echo "  make reset-session       clear memory for one SESSION only"
	@echo "  make backup              record an mp4 of one full demo run"
	@echo "  make clean-all           DANGER: drop both databases entirely"

install:
	test -d .venv || python3 -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

verify:
	$(PY) verify.py

seed:
	$(PY) seed/seed.py

seed-smoke:
	$(PY) seed/seed.py --smoke

demo:
	$(PY) agent/run_demo.py --session $(SESSION)

demo-fresh: reset-session reset
	$(PY) agent/run_demo.py --session $(SESSION)

reset:
	$(PY) scripts/reset_indexes.py

reset-memory:
	$(PY) scripts/reset_memory.py

reset-session:
	$(PY) scripts/reset_session.py $(SESSION)

clean-all:
	@echo "Refusing without ALLOW_CLEAN_ALL=yes. Re-seed costs 3-5 min and Voyage credit."
	ALLOW_CLEAN_ALL=$${ALLOW_CLEAN_ALL:-no} $(PY) scripts/clean_all.py

backup:
	bash record_backup.sh
