# data/

`data/out/` is the one data folder.

| Path | What it is |
|---|---|
| `out/in/` | The FAST pipelines' input (dummy data, in git): channels, titles, rights and contracts, telecast history, and the edit logs. A run copies it. |
| `out/output/` | The FAST pipeline's current results, one folder for each stage (`stage1_themes`, `stage3_movies`, `stage4_slots`, `stage5_rights`, `stage6_schedule`, `stage7_ads`). `fastlib/stages.py` says where a file goes. |
| `out/settings/` | The six settings and rules files (`schedule_settings.json`, `break_rules.json`, `ad_demand.json`, `ad_tiers.json`, `time_demand.json`, `drop_categories.json`). A run copies them into its own `in/`, so a change on the Studio setup page changes only that run. Edit them here to change the defaults. |
| `out/trend/` | The trend files the FAST pipeline reads: `theme_mapping.csv` (written by hand), `trend_themes.csv`, `trends.csv`. |
| `out/calendar/` | `festivals.csv`: the table of festivals and ceremonies you edit. |
| `out/predict/` | `events.csv`, built by the Predict pipeline's first step (`predict_build_events`) from `out/calendar/festivals.csv` and the archive's actors. Edit `festivals.csv`, not `events.csv`. |
| `out/live/` | The saved collection of the Trends finder (`make collect`). Generated, not in git. |

`make data SEED=42` (`generate_in.py`) rebuilds the archive tables of `out/in/` from the seed: titles, regional titles, viewing hours,
contracts (`rights/`) and the rights decisions. Seed 42 gives the committed files byte for byte (a test checks it). It uses
`regional.py`, `regional_canon.py`, `contracts_gen.py` and the text pool in `templates/`. The two edit logs, the cast and director edits and the
`live` part of `meta.json` are carried over from the folder that is there, and only when the seed is the same. `channel/` is not made by it.
These small scripts edit `out/in/` after it is made, each on one table:

- `enrich_titles.py`: longer synopses, so every theme reaches enough hours (`out/in/titles_edits.csv` logs the edits)
- `rewrite_rights.py`: the contract date cases of the dummy rights (`out/in/rights/rewrite_log.csv`)
- `channel_telecast.py`, `channel_episodes.py`: the telecast history and each channel's latest episode

The worked sample has its own generator: `examples/sample_reviews/data/generate.py`. See `docs/fast-pipelines.md`.
