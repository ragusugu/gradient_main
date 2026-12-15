# data/out

The one data folder.

| Folder or file | What it is |
|---|---|
| `in/` | The FAST pipelines' input data: channels, titles, rights, telecast history. A run copies it. |
| `settings/` | The six settings and rules JSON files. A run copies them into its own `in/`. |
| `trend/` | `theme_mapping.csv` (by hand), `trend_themes.csv`, `trends.csv`: what the FAST theme stage reads. |
| `calendar/` | `festivals.csv`: the table of festivals you edit. `predict/events.csv` is built from it. |
| `output/` | The FAST pipeline's current results, one folder for each stage: themes, movies, slots, rights, schedule, ads. |
| `predict/` | `events.csv`: the coming events, built by the Predict pipeline (`predict_build_events`) from `calendar/festivals.csv`. Not typed by hand. |
| `live/` | The saved collection of the Trends finder (`make trends`): the six source tables and the model's saved tags. Generated, not in git. |
| `trends.csv` | What the Trends pipeline writes, one row for each record with a theme. Generated, not in git. |

A run of a pipeline in the Studio writes into its own folder under `runs/` and leaves these as they are.
