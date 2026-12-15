# The question and what answers it

**Question.** For each FAST channel of one language: which trending and festival themes should it lean on, what should it air in the launch
week, and how many spots of every break carry ads and promos?

**Data.** Dummy and in git: `data/out/in/` (channels, titles with language and state, rights and contracts, six weeks of telecast history,
trend files, the festival calendar). The trend records come from `data/out/live` (saved MCP collection).

**Answers.** `runs/fast/<run>/out/`: the themes kept, a valid 7-day schedule for each channel that has enough titles, the ad plan, and the
titles that are resting or retired. `data/out/predict/`: the themes to lean on around coming events. `data/out/trend/`: trends.csv and trend_themes.csv, the records.

**Rules the answers must keep** (`make eval` checks them): a planned theme fills at least 20% of the week; no title restarts within 24 hours;
the weekend opens prime time with a film not aired in the last 14 days; no retired or resting title is scheduled; in every break ads + promos
fill the spots and gold + silver + bronze add up; Predict suggests only themes the channel holds.

**Where an agent decides** and a rule checks it: the theme filter, the day planner, the ad planner, the event matcher, the trend tagger and
checker. With no model, or when an answer fails its check, rules take over. Prompts are in `prompts/`.

See `docs/fast-pipelines.md`.
