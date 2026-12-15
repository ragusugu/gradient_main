# Each technique with and without it

Written by `make ablate` (research/ablate.py). Dry runs on the committed data; a row that asks the model is one run on one seed.

## Weekly schedule: one channel (FC05), a complete agent run

| Variant | seconds | model_calls | tokens | channels | weeks_valid | weekends_open_with_a_film | weekends | days_by_agent | days_by_rules |
|---|---|---|---|---|---|---|---|---|---|
| rules only (agent off) | 0.0 | 0 | 0 | 1 | 1 | 2 | 2 | 0 | 7 |
| agent asked for every day, no call cap | 580.1 | 117 | 917332 | 1 | 0 | 1 | 2 | 6 | 1 |
