# usecase/

One file for each pipeline, run by `run.py` (the same runner the Studio uses):

| File | Pipeline | Steps |
|---|---|---|
| `usecase.yaml` | FAST channels | `prompts`, `filter`, `split`, `slots`, `rights`, `status`, `pool`, `week`, `ads` |
| `predict.yaml` | Predict | `prompts`, `events`, `themes`, `rules`, `agent`, `decide`, `write` |
| `trends.yaml` | Trends | `prompts`, `topics`, `news`, `searches`, `videos`, `trending`, `records`, `tag`, `check`, `write` |

A step names a block, its inputs (`$step.field` takes an earlier step's output) and the settings it changes. Settings and what each block
does are in `blocks/<name>/manifest.yaml` and `docs/fast-pipelines.md`.

```bash
make run-fast        # uv run python -m usecase.run usecase/usecase.yaml --dry-run --data-dir data/out/in
make run-predict
make run-trends
make eval            # all three, then the rule checks
```

A dry run is the default: blocks read and think, and write only into their own run folder (or `trends.csv`). The runner finds blocks by
their step's `block:` name in `blocks/`.
