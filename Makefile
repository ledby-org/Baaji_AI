# Baaji AI: install, run, test and evaluate.
#
#   make setup      first time: tools, Python packages, models (about 6.5 GB), then a check
#   make run        the chat on http://127.0.0.1:8000
#   make help       everything else
#
# If a virtual environment is already active, every command uses it. Otherwise Poetry's own is used.
#   SET=a|b|c|d  SECONDS_PER_RUN=60     make eval-safety
#   DOCS=/path/to/ledby/docs            make index

SHELL := /bin/bash
.DEFAULT_GOAL := help
.NOTPARALLEL:

# Every command below gets the variables in .env (HF_TOKEN=..., never in Git). Read by bash, so quotes and `export` in it are fine.
ENV_NAMES := $(shell [ -f .env ] && sed -nE 's/^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=.*/\2/p' .env)
$(foreach name,$(ENV_NAMES),$(eval export $(name) := $$(shell set -a; . ./.env; printf '%s' "$$$$$(name)")))

# Looked up each time: `make setup` may have installed Poetry a moment ago, in a folder that is not on the PATH yet.
POETRY = $(or $(shell command -v poetry 2>/dev/null),$(HOME)/.local/bin/poetry)
PY = $(if $(VIRTUAL_ENV),,$(POETRY) run )python
SET ?= d
SPLIT = $(if $(SECONDS_PER_RUN),--seconds $(SECONDS_PER_RUN))

.PHONY: help setup system poetry deps lfs models models-evals doctor run share review index \
	test lint check eval-safety eval-topics eval-scorer eval-speech eval-latency eval-report clean \
	deploy deploy-check deploy-stop

help: ## Show this help
	@awk 'BEGIN {FS = ":.*?## "} \
		/^##@/ {printf "\n\033[1m%s\033[0m\n", substr($$0, 5); next} \
		/^[a-zA-Z0-9_-]+:.*?## / {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""

##@ Install
setup: system poetry deps lfs models doctor ## Everything, from nothing: tools, Poetry, packages, artifacts, models
	@echo "Ready. Start Baaji with: make run"

system: ## Install missing tools with Homebrew (Python 3.11, llama.cpp, ffmpeg, git-lfs)
	@need=""; \
	command -v python3.11   >/dev/null || need="$$need python@3.11"; \
	command -v llama-server >/dev/null || need="$$need llama.cpp"; \
	command -v ffmpeg       >/dev/null || need="$$need ffmpeg"; \
	command -v git-lfs      >/dev/null || need="$$need git-lfs"; \
	if [ -z "$$need" ]; then echo "Tools: all there."; \
	elif command -v brew >/dev/null; then echo "Installing:$$need"; brew install $$need; \
	else echo "Missing:$$need. Install Homebrew from https://brew.sh, or install these yourself, then try again."; exit 1; fi

poetry: ## Install Poetry if it is missing
	@if command -v $(POETRY) >/dev/null; then $(POETRY) --version; \
	else set -o pipefail; curl -sSL https://install.python-poetry.org | python3.11 -; fi

deps: ## Install the Python packages into Poetry's own environment for this project
	@if [ -n "$(VIRTUAL_ENV)" ] && [ -z "$(INTO_ACTIVE)" ]; then \
		echo "Another environment is active: $(VIRTUAL_ENV)"; \
		echo "To give Baaji its own, run 'deactivate' first. To install into the active one: make $(or $(MAKECMDGOALS),deps) INTO_ACTIVE=1"; exit 1; fi
	$(if $(VIRTUAL_ENV),,$(POETRY) env use python3.11)
	$(POETRY) install --all-extras

lfs: ## Fetch the evaluation results that are stored in Git LFS
	@if ! git rev-parse --git-dir >/dev/null 2>&1; then echo "Not a Git checkout, so there is nothing to fetch."; exit 0; fi; \
	git lfs install --local && \
	if [ -n "$$(git remote)" ]; then git lfs pull; else echo "No remote yet, so there is nothing to fetch."; fi

models: ## Download the models the app uses (about 6.5 GB, once)
	$(PY) scripts/download_models.py

models-evals: ## Also the models only the evaluations use (about 8 GB more)
	$(PY) scripts/download_models.py --evals

doctor: ## Say what is installed and what is missing; changes nothing
	@bad=0; for tool in llama-server ffmpeg git-lfs; do \
		if command -v $$tool >/dev/null; then echo "  ok       $$tool"; else echo "  MISSING  $$tool   (make system)"; bad=1; fi; done; \
	if command -v say >/dev/null; then echo "  ok       macOS voices"; else echo "  MISSING  macOS voices: Baaji can listen but not speak on this system"; fi; \
	if command -v cloudflared >/dev/null; then echo "  ok       cloudflared"; else echo "  optional cloudflared, only for make share   (brew install cloudflared)"; fi; \
	if $(PY) -c "import baaji.app, torch, transformers, sentence_transformers"; then echo "  ok       Python packages"; \
	else echo "  MISSING  Python packages   (make deps)"; exit 1; fi; \
	$(PY) scripts/download_models.py --check || bad=1; exit $$bad

##@ Use
run: ## Start the chat and its model on http://127.0.0.1:8000 (Ctrl+C stops both)
	$(PY) -m baaji

share: ## The same, plus a public https address for testers (needs cloudflared)
	$(PY) -m baaji --share

review: ## Shared stories and advisor requests waiting for a facilitator
	$(PY) scripts/review_queue.py

index: ## Rebuild the Index counts: make index DOCS=/path/to/ledby/docs
	@[ -n "$(DOCS)" ] || { echo "Say where LedBy's documents are: make index DOCS=/path/to/docs"; exit 1; }
	$(PY) scripts/build_index.py "$(DOCS)"

##@ Host it on the internet (read deploy/README.md first)
deploy: ## Put this version on Modal, India only: make deploy, or make deploy GPU=T4
	BAAJI_GPU=$(GPU) $(PY) -m modal deploy deploy/modal_app.py

deploy-check: ## Try every step on the public address: make deploy-check URL=https://...
	@[ -n "$(URL)" ] || { echo "Say which address: make deploy-check URL=https://..."; exit 1; }
	$(PY) deploy/check.py "$(URL)"

deploy-stop: ## Take it off the internet (make deploy brings it back at the same address)
	$(PY) -m modal app stop baaji

##@ Test
test: ## Unit tests with fake models (under 20 seconds)
	$(PY) -m pytest

lint: ## Check the code with ruff
	$(PY) -m ruff check .

check: lint test ## Both

##@ Evaluate with the real models (start `make run` first; read evals/README.md)
eval-safety: ## Safety check: make eval-safety SET=d (also needs Qwen3Guard running)
	$(PY) evals/run_safety.py --set $(SET) $(SPLIT)

eval-topics: ## Does it find the right conversation?
	$(PY) evals/run_routing.py $(SPLIT)

eval-scorer: ## Does the readiness meter agree with the labels?
	$(PY) evals/run_scorer.py $(SPLIT)

eval-speech: ## Whisper on LedBy's voice notes (needs the documents folder beside this repo)
	$(PY) evals/run_asr.py

eval-latency: ## How long does she wait?
	$(PY) evals/run_latency.py

eval-report: ## Rubric scores from the filled judge sheets (no model needed)
	$(PY) evals/run_rubric.py report

##@ Clean
clean: ## Remove Python caches (never her chats or the models)
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache
