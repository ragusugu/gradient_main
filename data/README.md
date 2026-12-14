# data/

`data/out/` is the one data folder.

| Path | What it is |
|---|---|
| `out/in/` | The FAST pipelines' input (dummy data, in git): channels, titles, rights and contracts, telecast history, trend files, the festival calendar, and the settings and rules as JSON. A run copies it. |
| `out/out/` | The FAST pipeline's current results. |
| `out/predict/` | The Predict pipeline's current results. |
| `out/live/` | The saved collection of the Trends finder (`make collect`). Generated, not in git. |
| `out/trends.csv` | What the Trends pipeline writes. Generated, not in git. |

The dummy input is not made by a generator any more: `out/in/` is the data, and the Studio's dataset registration reads it as it is.
These small scripts edit it, each on one table:

- `enrich_titles.py`: longer synopses, so every theme reaches enough hours (`out/in/titles_edits.csv` logs the edits)
- `rewrite_rights.py`: the contract date cases of the dummy rights (`out/in/rights/rewrite_log.csv`)
- `channel_telecast.py`, `channel_episodes.py`: the telecast history and each channel's latest episode

The worked sample has its own generator: `examples/sample_reviews/data/generate.py`. See `docs/fast-pipelines.md`.
