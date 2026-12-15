# make help    lists the targets. Every target runs inside the repo's .venv via uv.
# Settings in .env (copy .env.example) are passed to every target.
-include .env
export

SEED ?= 42
# The Media Studio uses the model set in .env unless MEDIA_MODEL=0; no MODEL_PROVIDER means offline
MEDIA_MODEL ?= $(if $(MODEL_PROVIDER),1,0)
SAMPLE := examples/sample_reviews
SAMPLE_DATA_DIR ?= $(SAMPLE)/data/out
# The input of the FAST pipelines (dummy data, in git)
FAST_IN ?= data/out/in
ARGS ?=

.PHONY: help setup check format data refresh-fast args check-blocks eval collect run-fast run-predict run-trends blocks media-api ui sample-data sample-eval sample-demo demo ablate graph clean

help:
	@echo "make data SEED=42    rebuild the archive tables of data/out/in from a seed (see data/generate_in.py)"
	@echo "make refresh-fast   rerun FAST with the agent off and refresh data/out/output (the current results)"
	@echo "make args          every argument each step passes to its block (no run)"
	@echo "make check-blocks  the connection rule: inputs wired, settings valid, no shared library"
	@echo "make graph        the knowledge graph of the archive -> graph/graph.json"
	@echo "make ablate       each technique with and without it -> research/ablation.md (ARGS=--offline: no model)"
	@echo "make demo         data check, the three pipelines, the checks, then the website (leaves the data as it was)"
	@echo "make setup         create .venv and install everything (uv)"
	@echo "make check         format check, lint, types, tests (run before you push)"
	@echo "make format        apply ruff formatting and safe lint fixes"
	@echo ""
	@echo "The pipelines (usecase/*.yaml; each is also a pipeline in the Studio):"
	@echo "  make run-fast      FAST channels: themes, week, ads, for the channels of one language (data/out/in -> runs/fast/run)"
	@echo "  make run-predict   Predict: the themes to lean on around coming festivals (reads the FAST run)"
	@echo "  make run-trends    Trends: builds data/out/trends.csv from the saved collection in data/out/live"
	@echo "  make collect       the live MCP collection: last 10 days of Tamil and Telugu trends -> data/out/live/*.csv"
	@echo "  make eval          run the three pipelines and check their rules -> research/results.json + scorecard.md"
	@echo "                     (agent off; make eval ARGS=--agent lets the agent decide and costs money)"
	@echo "  make blocks        write the manifests and defaults of the blocks again after a settings change"
	@echo ""
	@echo "make media-api     the Studio backend (port MEDIA_PORT, default 8010)"
	@echo "make ui            Roizor Studio on http://localhost:5173"
	@echo "make sample-data | sample-eval | sample-demo   the same for the worked sample"

setup:
	uv sync --all-extras

collect:
	uv run python -m scout.trends --languages ta te --days 10 --out data/out/live

# Tests never call a real model: MODEL_PROVIDER is cleared for pytest.
check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	MODEL_PROVIDER= uv run pytest

format:
	uv run ruff format .
	uv run ruff check --fix .

data:  # rebuilds the archive tables of data/out/in from the seed (SEED=42 gives the committed ones)
	uv run python data/generate_in.py --seed $(SEED)

demo:
	@sh scripts/demo.sh

graph:  # the knowledge graph of the archive -> graph/graph.json (the pipelines do not read it)
	uv run python -m scripts.make_graph

ablate:  # each technique with and without it -> research/ablation.md (ARGS=--offline skips the rows that ask the model)
	uv run python -m research.ablate $(ARGS)

refresh-fast:  # the current results of data/out/output, with the agent off
	uv run python -m scripts.refresh_fast

args:  # every argument each step passes to its block
	uv run python -m scripts.show_args

check-blocks:  # the rule that connects every block
	uv run python -m scripts.check_blocks

eval:
	uv run python -m research.eval $(ARGS)

run-fast:
	uv run python -m usecase.run usecase/usecase.yaml --dry-run --data-dir $(FAST_IN)

run-predict:
	rm -rf runs/predict/run  # a run folder keeps its copy of the input, so start fresh
	uv run python -m usecase.run usecase/predict.yaml --dry-run --data-dir $(FAST_IN)

run-trends:
	uv run python -m usecase.run usecase/trends.yaml --dry-run --data-dir $(FAST_IN)

blocks:
	uv run python scripts/make_blocks.py

# The Studio's backend (the macOS/Linux version of scripts/start-media-api.ps1).
MEDIA_PORT ?= 8010
media-api:
	set -a; . config/media-local.env.example; set +a; \
	MEDIA_ENABLE_MODEL=$(if $(filter 1,$(MEDIA_MODEL)),1,0) \
	uv run --group demo --group assistant python -m demo.media_api.server --port $(MEDIA_PORT)

ui:
	cd frontend/roizor-studio && npm install && SPOC_MEDIA_API=http://127.0.0.1:$(MEDIA_PORT) npm run dev

sample-data:
	uv run python $(SAMPLE)/data/generate.py --seed $(SEED) --out $(SAMPLE_DATA_DIR)

sample-eval:
	uv run python -m examples.sample_reviews.research.eval --data-dir $(SAMPLE_DATA_DIR)

sample-demo:
	uv run python -m usecase.run $(SAMPLE)/usecase.yaml --dry-run --data-dir $(SAMPLE_DATA_DIR)

clean:
	rm -rf runs outbox $(SAMPLE)/outbox .mypy_cache .ruff_cache .pytest_cache
