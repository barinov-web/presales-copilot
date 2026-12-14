# the first Python 3.11+ found (macOS ships 3.9 as python3)
PY ?= $(shell for p in python3.13 python3.12 python3.11 python3; do command -v $$p >/dev/null 2>&1 && $$p -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && echo $$p && break; done)
VENV = .venv
BIN = $(VENV)/bin
PORT ?= 8000
TEST_RUN ?= test

.PHONY: setup lint test data-check eval site serve clean

setup:            ## create .venv and install the package with test tools (no keys needed)
	@test -n "$(PY)" || { echo "Python 3.11 or newer is needed (python3 --version)"; exit 1; }
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -c constraints.txt -e ".[dev]"   # exact versions from constraints.txt

lint:             ## ruff: pycodestyle, pyflakes, import order, bugbear
	$(BIN)/ruff check src tests

test:             ## offline unit tests
	$(BIN)/pytest -q

data-check:       ## the committed tenders, knowledge base, deals and calls are exactly what the generator produces
	$(BIN)/presales generate --check

eval:             ## re-run the test tenders and calls on the saved model answers (no key) and score them
	$(BIN)/presales run --split test --run replay-check --brain replay --replay-from $(TEST_RUN) --fresh
	$(BIN)/presales eval --run replay-check --split test --no-judge --name replay-check --min-mandatory 0.9

site:             ## rebuild the demo's data from saved results
	$(BIN)/presales build-site

serve: site       ## open the demo at http://localhost:8000
	@echo "Demo: http://localhost:$(PORT)"
	$(BIN)/python -m http.server $(PORT) --directory site

clean:
	rm -rf results/runs/replay-check results/evals/replay-check.json work
