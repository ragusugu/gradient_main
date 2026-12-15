# Gradient starter

Build one use case as a chain of **blocks**. A block is a small, typed step with a
manifest that says what it does, what it needs and what it changes. After the event
the best blocks are plugged into the product as they are, so they must follow the
contract in `contract/` and nothing else.

## Start in 10 minutes

You need **Python 3.11+** and **[uv](https://docs.astral.sh/uv/)**
(`curl -LsSf https://astral.sh/uv/install.sh | sh`). No API key is needed to start.

```bash
make setup          # creates .venv in this folder and installs everything
make sample-data    # generates the worked sample's data
make sample-demo    # runs the sample use case (dry run) and prints its report
make sample-eval    # results.json + scorecard.md for the sample
make check          # format, lint, types, tests: must pass before you push
```

Then read `examples/sample_reviews/` end to end. It is a complete project in the
same shape as yours: data generator, graph, six blocks, use case, eval, decision note.

## Starter repo at a glance

**Folders**

| Folder | What goes there |
|---|---|
| `contract/` | the block contract, model adapters, store, graph, agent loop, scoring. Read it; do not change it. |
| `blocks/` | the 29 blocks, one folder each: `block.py`, `settings.py`, `manifest.yaml` and tests, plus the small modules the block uses (listed in `docs/micro_blocks.md`). Each block holds its own code and settings; only `usecase/*.yaml` connects them. `prompts/` holds the agents' instructions; `scripts/` the build and check tools. |
| `data/` | `out/in` is the dummy input of the FAST pipelines (in git); `out/output`, `out/predict` their current results; `out/trend` and `out/calendar` the trend files and the festival table; `out/live` the saved trend collection. Small tools that edit the dummy data. See `data/README.md` |
| `graph/` | `graph.json`, the knowledge graph of the archive that `make graph` builds from `data/out/in` (5,238 things, 29,826 links). The pipelines do not read it; notes in `README.md` |
| `docs/submission/` | the submission documentation: `Team_Prism_Submission_Documentation.pdf`, its HTML source and the screenshots |
| `usecase/` | `usecase.yaml` (FAST channels), `predict.yaml`, `trends.yaml`: one chain of blocks each; `run.py` is the runner |
| `research/` | `eval.py`: `make eval` runs the three pipelines, checks their rules and writes `results.json` and `scorecard.md` here |
| `demo/` | anything for the demo: UIs, notebooks, agent frameworks. Never plugged in. |
| `examples/sample_reviews/` | the complete worked sample |
| `tests/` | contract tests over every block in `blocks/` and `examples/*/blocks/` |

**The four commands, and when each must work**

| Command | What it does | Must work |
|---|---|---|
| `make check` | `ruff format --check`, `ruff check`, `mypy` (strict), `pytest` incl. contract tests | from the first commit, before every push |
| `make run-fast`, `run-predict`, `run-trends`, `make collect` | the three pipelines from the command line; `collect` is the live MCP collection into `data/out/live` | when you change a block |
| `make eval` | runs the three pipelines on the dummy data, checks their rules, writes `research/results.json` and `scorecard.md` (`ARGS=--agent` lets the agent decide) | before every push that changes a pipeline |
| `make demo` | checks `data/out/in` is the seed-42 data, runs the three pipelines and `make eval` with the agent off, runs `make check-blocks`, then starts the API and the Studio. It puts `data/out/trend` and `data/out/predict` back as they were. The Assistant chat still needs Postgres over the VPN | to show the whole product |
| `make eval` (no-go) | a channel whose cleared titles run out before the week is full is listed as "No-go" in the scorecard and not counted as a failed week (seen on some seeds for the niche FC05) | |
| `make graph` | builds the knowledge graph of the archive (titles, series, contracts, rights holders, states, languages, genres, actors, channels) into `graph/graph.json`. The pipelines do not read it. The micro blocks of each block are listed in `docs/micro_blocks.md` | to show the graph |
| `make ablate` | runs each technique with and without it (the week's agent, `only_unclear`, the tag check, the saved answers, evergreen themes) on throwaway folders and writes `research/ablation.md`. `ARGS=--offline` skips the rows that ask the model. About 15 minutes with a model | for the research question |
| `make blocks` | writes the manifests and defaults of the blocks again after a change in a block's `settings.py` | after such a change |

`make sample-data`, `sample-eval`, `sample-demo` do the same for the sample and work
from a fresh clone with no keys.

**Answer key** (`DATA_DIR/_key/answer_key.json`, written by your generator, never
read by your system; the store refuses `_key/`):

```json
{"statement": 3, "seed": 42,
 "records": {"cases": [{"case_id": "C0001", "late": true}]}}
```

**Results** (`research/results.json`, written by the runner from `results:` in
`usecase.yaml`; judges score this file with their own scorer):

```json
{"statement": 3,
 "records": {"cases": [{"case_id": "C0001", "late": true,
                        "evidence": [{"source": "orders", "id": "O-1042", "quote": "shipped 9 Nov"}]}]},
 "cost_usd": 0.42, "runtime_s": 31.5, "model_calls": 57}
```

Same record types and id fields as the answer key, your predicted fields, and
`evidence` on every record (`quote` may be null). `contract/scoring.py` loads both
files, joins them by id, and has accuracy, precision/recall and evidence helpers.

**Data dir**: `<table>.csv`, `<folder>/*.md` documents, `meta.json` (systems may
read it: `ctx.store.meta`), `_key/` (never). Details in `data/README.md`.

**Outbox**: files a block sends out (reports, drafted emails) go through
`ctx.outbox` into `outbox/` (the sample uses `examples/sample_reviews/outbox/`),
set by `outbox:` in `usecase.yaml`. In a dry run nothing is written; the planned
file is recorded.

**Data layers**: the runner loads `DATA_DIR` into `raw.*`. Blocks build `clean.*`
and `kpi.*` with `ctx.store.write(...)`, and later blocks query them. The store is in
memory for one run, so this works in a dry run too (`make eval`, `make run-fast`).

**Run records**: every run writes `runs/<timestamp>.json`: per block, what it read,
wrote or planned to write, model calls, tokens, cost and decisions. Each run also
adds a line to `runs/spend.csv`, so the team can see its total model spend.

**When a run fails**: a missing or empty `DATA_DIR` fails the run straight away
(exit code 1), so a typo can't pass as an empty result. If a step fails, the run
stops there, `results.json` is still written with what the earlier steps produced
(`"complete": false`, with the errors listed), and model calls made before the
failure are still counted. A model call that times out or errors reaches your
block as `ModelError`: catch it and fall back to rules, or route the case to a
person, rather than letting one slow request stop the run.

**Approvals**

| | Approval steps (and blocks with `needs_approval: true`) |
|---|---|
| `make run-fast`, `run-predict`, `run-trends`, `make sample-demo` | dry run: printed and recorded as "pending approval", not asked, nothing written |
| `make eval`, `make sample-eval` | unattended dry run: recorded as "pending approval", never waits for input, no outbox writes |
| `--no-dry-run --approve ask` | asks on the terminal; no means the run stops there |
| `--no-dry-run --approve auto` | approves without asking, and the record says so |

**.env settings** (copy `.env.example` to `.env`; plain `KEY=value`, no quotes).
Cloud ops sends each participant connection details for two models; `.env.example`
shows where each value goes:

| Model | `MODEL_PROVIDER` | Settings |
|---|---|---|
| Claude Sonnet 5.5 on AWS Bedrock | `bedrock` | `AWS_REGION`, plus `AWS_SHARED_CREDENTIALS_FILE` pointing at the credentials file you were sent (or the `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` lines from it). Model id defaults to `global.anthropic.claude-sonnet-5-5`. |
| GPT-6.2-Sol on Azure AI | `azure` | `AZURE_OPENAI_ENDPOINT` (paste it as given; a trailing `/responses` is fine) and `AZURE_OPENAI_API_KEY`. Model id defaults to the deployment name `gpt-6.2-sol`. |

`foundry`, `anthropic` and `openai` also work if you have those keys. Leave
`MODEL_PROVIDER` empty to run offline. Set `MODEL_PRICE_PER_MTOK=in,out` from the
provider's price page, or cost per run is counted at a placeholder price and
flagged. `MODEL_BUDGET_USD` caps one run (default 2.00); keep an eye on your
overall allowance from cloud ops. `MODEL_TIMEOUT_S` (default 60) limits each
request, with one retry. Claude Sonnet 5.5 rejects a non-default
temperature, so the adapters never set one. Only `contract/model.py:make_model()`
reads these settings, and only the runner calls it.

**Allowed libraries in blocks**: any pip library (`uv add <name>`), except agent
frameworks (LangChain, LangGraph, CrewAI, AutoGen, LlamaIndex and similar: `demo/`
only) and network, database or model SDK clients (requests, httpx, psycopg,
duckdb, anthropic, openai and similar). Local embeddings and a local vector index
are fine. Hosted embeddings go through a model adapter in `contract/`, never from a
block. The contract tests check the imports.

## The rules, in short

1. **A block gets everything through `ctx`**: `ctx.store` (tables, documents,
   meta), `ctx.graph`, `ctx.model`, `ctx.settings`, `ctx.dry_run`, `ctx.log`,
   `ctx.outbox`. It never opens a connection, reads an environment variable,
   imports another block or reads the answer key.
2. **Typed in, typed out.** Each block declares pydantic `input_model`,
   `output_model` and `settings_model`, and returns `ctx.result(output)`.
3. **The manifest tells the truth.** `manifest.yaml` lists the same inputs, outputs
   and setting defaults as the code (tested), the data it needs, what it `writes`
   (empty if read-only) and whether it `needs_approval`.
4. **Dry run is the default.** Nothing leaves the run: outbox files are recorded as
   planned, not written, and approvals stay pending. The clean and KPI tables are
   built as usual, because the store only lives for the run.
5. **Tests work with no model.** Use `FakeModel` in block tests so `make check`
   passes without a key. The sample also falls back to an offline method when no
   model is set; that is optional for you. Model calls are counted, priced and capped.
6. **Every result carries evidence**: the source and id it came from, and a quote
   where there is one.
7. **Frameworks only in `demo/`.**
8. **Measure, then decide.** Compare at least two methods and write the outcome in
   `research/decision_note.md`.

## Running a use case by hand

Commands run outside `make` do not read `.env`, so they run offline without saying
so. Add `--env-file .env` after `uv run` when you want your model settings:

```bash
uv run python -m usecase.run usecase/usecase.yaml                       # dry run
uv run python -m usecase.run usecase/usecase.yaml --data-dir other/data
uv run python -m usecase.run usecase/usecase.yaml --unattended --results-out research/results.json
uv run python -m usecase.run usecase/usecase.yaml --no-dry-run --approve ask
```

## The FAST pipelines (Roizor Studio), for the next person or LLM

Three pipelines (FAST channels, Predict, Trends), each a chain of blocks, run from the Studio and from the command line. The whole picture
(blocks, data, settings, prompts, commands) is in `docs/fast-pipelines.md`.

**Run it** (the Media API must see `.env`, or the agents silently run offline):

```bash
set -a; . ./.env; set +a; MEDIA_ENABLE_MODEL=1 MEDIA_PORT=8010 make media-api
make ui                                       # http://localhost:5173, sign in with any email
```

**Things that are easy to get wrong**

- Registering a dataset fingerprints file names and contents of the whole input folder; a changed setting is written into the run's own
  copy of the input and never into `data/out/in`.
- A later block's untouched default never undoes an earlier block's choice: only a value changed from the shipped default is written.
- A run of FAST or Predict writes into `runs/fast/<id>` or `runs/predict/<id>`; `data/out/output` and `data/out/predict` are the current data
  the report shows until a run is opened.
- The agents' answers change from run to run. A saved run (or `keep_saved` in the settings) keeps one answer; `make eval` runs with the
  agent off so it is repeatable.
- Git hosting rules are in `AGENTS.md`.

## Project adapters and requirement status

The contract inventory uses starter a3a89ee with the layout, manifest, scoring and store changes from GitHub main a093e5d.
Project-specific Bedrock Converse support lives in usecase/model_adapters.py; the runner delegates
all standard providers to the supplied contract factory. Optional scout tools ride on ctx.graph
(usecase/tools.py RuntimeGraph.runtime_tools()), apart from as_tools(), and reach only blocks that set
`uses_runtime_tools`. Assistant embeddings are demo code under
demo/assistant/embeddings.py.


## Where an agent is used, its cap and what happens without it

No block needs a model. Each agent step has a switch, and with the switch off, no model configured, a failed call or a used-up cap, the rules decide and the run finishes (`tests/test_model_cap.py` runs all three pipelines with a model that always fails).
Two caps apply: `MODEL_BUDGET_USD` (money, per run, default 2.00) and `max_model_calls_per_step` (calls, set at the top of each `usecase/*.yaml`, default 100).

| Block (step) | Switch | What the agent decides | Without it |
|---|---|---|---|
| `fast_filter_themes` (filter) | `use_agent` | which themes a channel keeps | the theme rules |
| `fast_schedule_week` (week) | `use_agent` | the week's plan where the rules leave a choice | the rule-based plan |
| `fast_ad_plan` (ads) | `use_agent` | the ad mix of each film | the rule-based mix |
| `predict_scan_moments` (scan) | `use_model` (off) | moments the festival table misses, saved to `data/out/predict/moments_model.csv` and reused until `refresh` | `events.csv` as built |
| `predict_ask_agent` (agent) | `use_agent` | the theme for each event | the rule match |
| `trends_tag_records` (tag) | `use_agent` | themes, English title, film and names of records with no saved answer | saved answers only |
| `trends_check_records` (check) | `use_agent` | checks the top themes | the themes are not checked |
| `trends_build_themes` (themes) | `use_agent` | the description of each theme | the saved description |

`only_unclear` (off by default) asks the agent only about cases the rules could not settle: `predict_ask_agent` skips events the word match placed (in `usecase/predict.yaml` it is on; the log says "asked about X of Y events"), and `fast_schedule_week` asks only about a day the rule-based builder cannot make valid. `fast_ad_plan` is not limited this way: the rules already give a checked mix for every film, and the agent only adjusts it.

## How the system improves from run to run

- **Titles are judged by their airings.** `fast_title_status` compares what a title's airings drew with what was expected. A title that drew less than `poor_share` of it over `poor_min_airings` airings is rested for `pause_weeks`; after `strikes_to_retire` poor results it is retired. Next week's plan starts from that status, so poor titles leave the schedule.
- **Removed themes are remembered.** `fast_filter_themes` appends every theme it removes, with the evidence and the date, to `history.csv`, so a run can be compared with the one before.
- **Trends keep their answers.** `trends_tag_records` saves the model's answer for each record (`theme_cache.json`). A rerun asks the model only about new records, so the tags stay stable and each run costs less. Answers with no English title for a non-Latin title are asked again.
- **Predict keeps its reviewed list.** `predict_scan_moments` saves the model's moments in `moments_model.csv` and reuses them until `refresh`, so a person can correct them and the correction stays.
