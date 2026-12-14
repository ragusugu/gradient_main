# Folder requirement fixes

This checklist records the earlier requirement-fix snapshot before the FAST, Predict and Trends pipeline merge. The validation counts and legacy evaluation below belong to that snapshot. Current pipeline behavior is documented in [FAST pipelines](fast-pipelines.md), and current UI behavior is documented in [Studio UI reference](ROIZOR_STUDIO_UI.md).

Scope: the folder requirements supplied in the screenshot, checked against this checkout.

- [x] Restore tracked contract files to starter snapshot a3a89ee; relocate extensions while preserving behavior.
- [x] Keep live trend tools accessible through the existing public graph tool interface.
- [x] Add Media KPI definitions and source/dependency relationships to the runtime graph; document the business model.
- [x] Preserve AI labels with explicit provenance and prepare a separate blind human-review sheet for the current dataset.
- [x] Reject AI labels and incomplete reviews as completed human labeling; provide reconciliation instructions.
- [x] Produce research/results.json and research/scorecard.md through offline unattended evaluation of the existing dataset.
- [x] Verify contract integrity, manifests, graph semantics, adapters, assistant imports, runner behavior and data Git exclusions.
- [ ] HUMAN ACTION: independently label the prepared cases with supporting clauses and reviewer identity, then reconcile. An AI agent cannot complete this item.

No data regeneration, commits, pushes or external model requests are required. Evaluation outputs remain ignored as the starter intends.

## Implemented behavior and current evidence

- The 10 starter contract files match snapshot a3a89ee (line endings normalized for Windows). The integrity test also rejects extra files in contract/.
- Embeddings live in demo/assistant/embeddings.py. Converse and provider selection live in usecase/model_adapters.py; standard providers delegate to the unchanged contract factory.
- RuntimeGraph carries optional scout tools in runtime_tools(), separate from Graph.as_tools(), and rejects replacement of the standard graph tools. Only blocks that set `uses_runtime_tools` (the trend block) receive it.
- graph/definitions.py supplies 11 KPI definitions with units, grains, implementation paths, public-source links and KPI dependencies. Runtime business entities are still built from the input tables and extracted clauses.
- The legacy 100-row AI sheet is preserved as research/testset/ai_labels_legacy.csv. It is historical AI evidence, not human review.
- research/testset/labelling_sheet.csv contains 100 blank cases from the current public queue, sample seed 1, for launch week 15-21 December 2026. No answer key was used to prepare it.
- Human reconciliation requires a complete sheet, human attestation, reviewer identity, date, reasoning and supporting references for cleared labels. It rejects invalid provenance before opening the answer key.
- Offline unattended evaluation completed all 16 steps: rights 1500/1500 correct, six opportunities GO, zero traps GO, six valid schedules and 528 slots. All 616 input files and existing outbox files were unchanged. Zero model calls and zero provider cost.
- Outputs are research/results.json and research/scorecard.md. They remain intentionally ignored. Machine-readable local evidence is runs/requirements-fix/evaluation_summary.json.

## Remaining human task

An actual person must independently complete and reconcile the review sheet. Do not copy the archived AI labels or the answer key. Instructions and the reconciliation command are in research/testset/README.md. This checklist does not claim the hand-labelled requirement is satisfied.

The current files have been restored; earlier Git commits still retain their historical changes. No history rewrite, commit or push was performed.

## Historical validation

- Repository-wide Ruff lint: PASS.
- Repository-wide Ruff format check: PASS, 127 Python files.
- Strict mypy: PASS, 94 source files.
- Full project pytest suite: 294 passed in 635.72 seconds.
- Assistant regression suite: 81 passed in 7.87 seconds after relocating embeddings.
- Outbound Python sockets blocked during evaluation and tests; test subprocesses inherited the verified guard and dummy AWS test credentials.
- Existing dataset evaluation: PASS, 16/16 steps, no model calls, no actual outbox writes.
- All 1500 rights, 9 channel, 528 schedule and 1480 title records carry evidence.
- Contract baseline inventory: 10 matching files, no extra source files.
- Generated data tracked by Git: zero files under data/out/.
- Git diff whitespace check: PASS.
- Legacy AI sheet retained unchanged (line-ending-normalized comparison with HEAD).

Local detailed logs: runs/requirements-fix/format.log, mypy.log, pytest.log and assistant.log.
Local machine-readable summaries: runs/requirements-fix/evaluation_summary.json and structure_summary.json.

The checklist has seven completed technical items and one open human-review item.
