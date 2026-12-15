# The FAST pipelines

Three pipelines, each a chain of blocks (`blocks/`) described in a use case (`usecase/`). All three run from the Studio (`make media-api`,
`make ui`) or from the command line. The input is dummy data; every number a pipeline uses is a setting a person can see and change.

| Pipeline | Use case | Reads | Writes |
|---|---|---|---|
| **FAST channels** | `usecase/usecase.yaml` | `data/out/in` (a run copies it) | `runs/fast/<run>/out/`: themes, 7-day week, ads, ladder, for each channel of one language |
| **Predict** | `usecase/predict.yaml` | a finished FAST run, or the current data | `runs/predict/<run>/predict/`: one CSV for each channel |
| **Trends** | `usecase/trends.yaml` | the saved collection `data/out/live` | `data/out/trend/trends.csv` and `trend_themes.csv` |

`data/out/output/` and `data/out/predict/` hold the current results of the FAST and Predict pipelines (the Studio's "Current data").

## FAST channels (`fast_*` blocks)

`load_prompts`, then: filter the themes (trend themes and the festival/ceremony/national calendar themes: a code filter, then an agent),
split the movies among the themes, find the best time slots, split the titles by channel and rights, pause poorly performing titles (the
ladder), choose the themes of each channel (a theme must fill at least 20% of the week), plan the week day by day (an agent, with a rule
builder when it cannot), plan the ads of every break (gold, silver, bronze). `channel_language` (ta, te, ml, kn) chooses the channels.

## Predict (`predict_*` blocks)

`load_prompts`, find the coming events of each channel, read the themes each channel holds, match by words (the checked baseline), ask the
agent, decide (the agent's checked answer, else the rule match, else none), write.

## Trends (`trends_*` blocks)

`load_prompts`, load the topics, news, Google searches, YouTube videos and trending lists of the saved collection, build one record for each,
tag the records with a theme (a model; saved answers and `config/theme_avoid.json` apply), check the tags (an agent), write `trends.csv`.
The collection itself is made by `make collect` (MCP: trendzeist and Apify, allow-listed, cached, spend-capped; see `config/scout_mcp.yaml`).

## Where things are

| What | Where |
|---|---|
| The blocks (code, manifest, test) | `blocks/<name>/` |
| The code the FAST blocks share (stages, run folders, the settings table) | `fastlib/` |
| The agents' instructions | `prompts/*.md`, handed on by the `load_prompts` block; a run may use its own text (`overrides`) |
| Every changeable number | `fastlib/settings_spec.py` (one table); shipped defaults in `fastlib/defaults.json`; the values a run used are in its own `in/*.json` |
| Dummy input | `data/out/in/` (in git). Small tools that edit it: `data/enrich_titles.py`, `rewrite_rights.py`, `channel_telecast.py`, `channel_episodes.py` |
| The Studio's API | `demo/media_api/` (`/api/media/...`) |

## Commands

```bash
make run-fast | run-predict | run-trends     # a pipeline from the command line (dry run)
make collect                                 # the live MCP collection into data/out/live
make eval                                    # run the three pipelines, check their rules -> research/scorecard.md (agent off)
make eval ARGS=--agent                       # the same with the agent deciding (costs money)
make blocks                                  # after changing a variable in fastlib/settings_spec.py: manifests and defaults again
make check                                   # format, lint, types, tests
```

`make eval` checks: every planned channel has a valid week, each weekend opens prime time with a film, no retired or resting title is
scheduled, ads + promos fill every break and the tiers add up; Predict suggests only themes the channel holds, within the limit; Trends
has the known columns, unique ids and a theme on every row.
