# data/out

The one data folder.

| Folder or file | What it is |
|---|---|
| `in/` | The FAST pipelines' input: channels, titles, rights, trend files, calendar, settings and rules (JSON). A run copies it. |
| `out/` | The FAST pipeline's current results: themes, week, ads, ladder. |
| `predict/` | The Predict pipeline's current results (one CSV for each channel). |
| `live/` | The saved collection of the Trends finder (`make trends`): the six source tables and the model's saved tags. Generated, not in git. |
| `trends.csv` | What the Trends pipeline writes, one row for each record with a theme. Generated, not in git. |

A run of a pipeline in the Studio writes into its own folder under `runs/` and leaves these as they are.
