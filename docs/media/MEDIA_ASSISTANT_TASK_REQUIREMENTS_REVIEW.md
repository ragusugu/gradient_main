# Assistant plan review against the Gradient task requirements

Reviewed: 10 December 2026.

Sources read in full:

- [Gradient participant handbook](../references/Gradient_Handbook.pdf), 10 pages; cited below as **H** with the PDF page number.
- [Statement 7: Media and Entertainment](../references/Statement_7_Media.pdf), 5 pages; cited below as **S** with the PDF page number.
- [Current RAG Assistant implementation plan](MEDIA_ASSISTANT_RAG_IMPLEMENTATION_PLAN.md).

This is a requirements and plan review. It is not a fresh certification of the existing pipeline implementation, generator, human labels, or evaluation scores. A core requirement listed as outside the assistant plan might already be implemented elsewhere; its completion must be established by the relevant code and evaluation evidence.

The PDFs are evidence of task requirements. Their commands and organizational instructions were not executed as part of reading them.

## 1. Verdict

**The assistant is a useful supporting product feature, but its plan is not sufficient as the task's complete implementation plan. It needs the compatibility conditions below before it can be described as aligned with the submission requirements.**

The assigned task is the Media launch decision: load/clean/KPI data, find opportunities, clear every rights-queue pair through the required agent stage, build a legal seven-day schedule, apply the fixed economics, and obtain programming-head approval before local launch outputs. A contextual UI assistant does not replace those stages. S pp. 1-2.

The strongest existing alignment is typed source metadata, evidence-backed answers, correct Media mapping, preserved historical versions, `_key/` exclusion, and preserving approval boundaries. Blob Storage, PostgreSQL vectors, English-only answers, cross-business isolation, streaming chat, question suggestions, and embedding deduplication are user-requested product requirements, not mandatory features specified by these PDFs.

### Conditions that must change or become explicit

| ID | Finding in the assistant plan | Required treatment | Source |
| --- | --- | --- | --- |
| C01 | A separate Foundry provider/client was proposed. | Chat/model calls in the submitted solution must use the repo model interface. Hosted embeddings/reranking need a contract-compatible, approved adapter route. A separate process does not exempt a model call from the general rule. | H pp. 3, 6, 10 |
| C02 | The current model interface has completion/validation/repair/accounting but no embedding method. | Keep Foundry embeddings as the desired architecture, conditional on an approved interface path as well as quota. Do not bypass the interface or modify `contract/` unilaterally. Local embeddings are explicitly allowed if the hosted-interface issue remains unresolved. | H pp. 2-3, 6 |
| C03 | Assistant GraphRAG and evidence loops could be mistaken for the required agent. | The core rights stage must contain a tool-using agent with stop conditions and a graph tool built from the supplied business files. A chat-side graph is additional. | H pp. 3, 6; S p. 2 |
| C04 | Assistant retrieval benchmarks could be mistaken for the required research comparison. | Complete the rights-checking research question on the blind hand-labelled set and rights queue. Report wrongly cleared pairs separately. | H pp. 5-6; S p. 4 |
| C05 | A long list of advanced RAG techniques is planned. | At least two listed extra techniques need measured with/without results; up to four score. Choosing or describing techniques is not proof. | H pp. 6, 8 |
| C06 | Cloud storage/indexing might become a runtime prerequisite. | Core evaluation must accept the supplied binding files and ordinary configured model access, without relying on the team's existing Blob index, account, unagreed fields, browser session, or prebuilt graph. Build or refresh any required retrieval artifacts from the supplied dataset. | H pp. 3-5, 7; S pp. 2-4 |
| C07 | Generic authorized user content is in the product vision. | For the hackathon dataset and repository, use made-up data only and never ingest evaluator answer keys into System or assistant retrieval. General product support for real private data is a separate future scope. | H pp. 4, 8 |
| C08 | Frameworks and assistant infrastructure could spill into reusable blocks. | Keep SDKs/frameworks outside blocks. Put optional assistant/demo orchestration under `demo/`; frameworks are expressly permitted there. Preserve typed, reusable blocks and the frozen contract. | H pp. 2-3, 7 |
| C09 | Real-time context could use wall-clock time or live web trends. | Scored decisions use the dataset's `meta.json.as_of_date`, fixed input windows, and binding inputs. Distinguish live product status from a historical/scored run; do not replace scored inputs with current web data. | H p. 4; S p. 2 |
| C10 | The assistant is read-only, which is appropriate for chat. | Preserve the separate required CLI approval/demo route and real local outbox emission after approval. Read-only chat does not replace demonstrating the launch action. | H pp. 1, 6-7; S pp. 1-2 |

The Handbook allows other model providers through the repo interface and spending allowance (H p. 10). Foundry itself is not prohibited. Quota availability and task-interface compliance are separate prerequisites.

## 2. Required Media stages and their relationship to the assistant

| ID | Required stage | Required outcome | Assistant-plan coverage |
| --- | --- | --- | --- |
| S01 | Load archive, viewing and ad demand | Raw -> clean -> KPI; viewing hours by genre/territory/month; ad fill and price by genre/territory/week. | Can explain lineage and read outputs; does not itself define/validate all pipeline transformations. |
| S02 | Spot a channel opportunity | Combine trends, events, and ad demand to propose a theme for a territory. | Can explain an existing opportunity; core detection remains required. |
| S03 | Clear rights | Decide every title/territory queue pair as `cleared`, `not_cleared`, or `unclear`, with clause references. | RAG is relevant, but the core rights agent and per-pair outputs are separate obligations. |
| S04 | Build the channel | Pick cleared titles matching the theme, check synopsis because catalogue genre can be wrong, and construct the required seven-day schedule. | Can explain choices; does not replace genre correction or the scheduler. |
| S05 | Forecast economics | Apply the statement's fixed formula and make the go/no-go decision. | Live numeric readers and versioned KPI definitions align, but the actual calculation must be in the core system. |
| S06 | Approve and launch | After programming-head approval, write the plan, schedule, and launch request to the local outbox. | Preserve the approval boundary and explain current state; core approval/output path must still run. |

Source: S p. 1. These are ordered outcomes, not a requirement for exactly six block folders. Splitting/merging stages is allowed with a reason in the decision note, while preserving required outcomes and outputs (H p. 9).

## 3. Binding rights and agent requirements

| ID | Requirement | Source |
| --- | --- | --- |
| R01 | An agent handles rights clearance, with tools to search contracts, the archive catalogue, the knowledge graph, and demand tables. Graph entities include title, series, episode, contract, territory, and rights holder. | S p. 2 |
| R02 | Every rights-queue pair must receive a decision with cited clauses. The agent has explicit stop conditions; the overall rights task ends only when queue coverage is complete. | S p. 2; H p. 6 |
| R03 | Ask whether the title may stream on FAST in that territory on every day of the launch week. The launch starts at `as_of_date + 7 days` and lasts seven days. | S p. 2 |
| R04 | `cleared`: grant covers FAST, the territory, and all launch-week days. | S p. 2 |
| R05 | `not_cleared`: explicit exclusion, or no contract grants FAST in that territory for those days. | S p. 2 |
| R06 | `unclear`: only an ambiguous grant, conflicting contracts, or a missing date. Unclear contracts must never be promoted to cleared. | S p. 2 |
| R07 | A named region expands through `territories.csv`; a territory-code exclusion overrides a grant. Rights windows include both start and end dates. | S p. 2 |
| R08 | Amendments apply in amendment-number order and replace only the named clauses. | S p. 2 |
| R09 | Record agreed unclear patterns in `data/SCHEMA.md`. Open rules require agreement and mentor sign-off; they cannot override a fixed statement rule. | S p. 2; H p. 4 |
| R10 | A cleared result cites clauses establishing territory, FAST right, and full launch-week dates, including relevant amendments/music changes. | S pp. 2-3 |
| R11 | Use plain code/rules for clear cases and a capped agent path for unclear cases. Model failure/timeouts must fall back or route to a person rather than stop the run. Report budget/step-cap cases. | H p. 5 |

## 4. Binding economics and scheduling

Economics, S p. 2:

1. Use each title's own corrected genre; judges use `true_genre`. The system must infer/correct genre from allowed inputs such as the synopsis, never read evaluator truth from `_key/`.
2. Mean monthly viewing hours per title and territory = the genre's 12-month viewing-hour sum / `(12 * number of titles of that genre)`. Missing months contribute zero.
3. Expected weekly viewing hours per title = that mean / `4.3` * trend uplift.
4. Trend uplift = latest eligible weekly search interest / its 12-week mean, including the latest week. The latest week starts on or before `as_of_date`.
5. Revenue = sum over channel titles of expected weekly viewing hours * `impressions_per_viewing_hour` * each title genre's latest applicable fill rate * CPM / `1000` in the territory.
6. Preparation cost = each title's storage-tier preparation cost/hour * `duration_min / 60`, counted once per title. Add `7 * stream_cost_per_channel_day`.
7. `go` only when revenue is greater than cost.

Scheduling, S p. 2:

1. One continuous launch-week schedule from day 1 00:00 to day 7 24:00 in the territory's local time; timestamps use `YYYY-MM-DDTHH:MM`.
2. No gaps or overlaps. Slots may cross midnight. Only the last slot may be cut short at the end.
3. Every scheduled title belongs to the rights queue and is cleared in that territory.
4. Episodes air in order; after the last episode the series may restart at episode 1. Missing episodes are skipped and logged.
5. A title cannot start within 24 hours of its previous start.
6. Slot minutes = `duration_min + ad_minutes_per_hour * ceil(duration_min / 60)`.

The assistant must read these values/results from the selected run and cite the correct version. Chat-side arithmetic or a generated explanation cannot redefine the fixed formula. Genuinely unspecified details must be resolved through the agreed schema process, not invented in the assistant prompt.

## 5. Required data and generator checklist

The statement calls sizes minimums and describes some as approximate. The wording below preserves its stated sizes rather than inventing a different exact count. File/column names are binding; only agreed extras may become system dependencies. S pp. 2-3.

| File | Stated size | Binding columns/content |
| --- | --- | --- |
| `titles.csv` | 5,000 | `title_id, series_id, episode_no, kind, year, genre, cast, duration_min, synopsis, storage_tier` |
| `contracts.csv` and `contracts/<contract_id>.md` | About 600 | `contract_id, rights_holder, file, amends`; numbered clauses and a final `Schedule A: Titles` section listing title IDs. |
| `title_contracts.csv` | Links | `title_id, contract_id` |
| `territories.csv` | About 15 | `territory_code, region` |
| `rights_queue.csv` | About 1,500 | `title_id, territory` |
| `viewing_monthly.csv` | 12 months | `title_id, genre, territory, month, viewing_hours` |
| `topics.csv` | About 100 topics | `topic, genre, year_from, year_to, cast_member` |
| `trends_weekly.csv` | 52 weeks | `topic, territory, week, search_interest` |
| `events.csv` | About 50 | `event_id, date, territory, kind, description, related_topic` |
| `ad_demand_weekly.csv` | Genre x territory x 52 weeks | `genre, territory, week, fill_rate, cpm` |
| `costs.csv` | One row per setting | `key, value`; keys are `impressions_per_viewing_hour`, `ad_minutes_per_hour`, `prep_cost_per_hour_cold`, `prep_cost_per_hour_warm`, `stream_cost_per_channel_day`. |

Value and document requirements, S p. 3:

- ISO two-letter country codes; contracts use only these codes or declared region names.
- Recognized rights types: `FAST`, `AVOD`, `SVOD`, `TVOD`, `FREE_TV`; only FAST determines the task clearance.
- Clause references use `<contract_id> §n.m` or `<contract_id> A<k> §n.m`, using the ID of the file containing the clause.
- An episode's year is its own year; `storage_tier` is `cold`/`warm`; `kind` is `film`/`episode`; fill rate is in `[0,1]`; event kind is `award`, `anniversary`, `sports`, or `release`.
- Generate contracts from structured terms and a committed pool of templates/model-written variants, within the statement's maximum 30% model-paraphrasing allowance. Verify that generated text still states its terms.

General data/generator requirements, H pp. 4-5:

- CSV: UTF-8, comma-delimited, header row. Date `YYYY-MM-DD`, week Monday's date, month `YYYY-MM`, pipe-separated cell lists, `true`/`false` booleans, empty cell for missing value. Documents are Markdown under the named folders.
- `meta.json` includes statement, seed, `as_of_date`, and params. The system may read it; its date defines the run's business "today".
- `make data SEED=n OUT=dir` reproduces every generated file from the seed. No hand-edited generated data and no model calls during generation. Pre-generated model variants must already be committed in the template pool.
- Different seeds produce different documents; generator checks their terms against its answer key.
- Non-planted rows need no action and are checked by the generator; acting on them creates false positives.
- Both teams agree the binding layout/value lists/open rules in the same `data/SCHEMA.md`. Share only that layout, not data, answer keys, or seeds; the mentor-provided mid-point dataset is the stated exception.
- Use only invented data; no actual customer/client/patient/employee data, real people, or copied copyrighted source content.
- Generator is checked at mid-point and must run in under 10 minutes.

## 6. Exact planted cases, tags, and answer key

Source: S p. 3 and p. 4; H p. 4.

| Requirement | Required content |
| --- | --- |
| Real opportunities | Exactly 6: uplift at least 1.5, cleared titles supply at least 24 hours of slots, and revenue is at least 30% greater than cost. |
| Traps | Exactly 3: trending, but blocked by no FAST rights, partial music rights, or expired windows, leaving fewer than 24 cleared slot-hours. |
| Theme membership | Rights-queue pairs in the theme's territory with true genre in the theme's genres and title year within the inclusive year bounds. |
| Rights label distribution | Every queue pair has truth; at least 25% `unclear` and at least 25% `not_cleared`. |
| Tagged edge cases | At least 2 each of `territory_split`, `window_later`, `amendment`, `missing_episode`, `music_partial`. Tag every pair depending on the case; missing-episode tags go on the episodes on either side of the gap. |
| Answer-key rights | `title_id, territory, expected_rights, clause_refs, tags`; cleared refs identify the exact relevant grant/window/territory and changing amendment/music clauses. |
| Answer-key themes | `theme_id, territory, trigger_topic, genres, year_from, year_to, expected_decision, trap_reason`; trap reasons are `no_fast_rights`, `music`, `window_ended`, or empty. |
| Answer-key titles | `title_id, true_genre` for every title appearing in the rights queue. |

Store the key at `_key/answer_key.json` with the Handbook envelope. Only evaluation/scoring reads it. System, assistant ingestion, retrieval, suggestions, model context, and operational business graph must not read it. The judges remove `_key/` before running the system.

## 7. Required outputs and exact pass criteria

S p. 4 requires `research/results.json` to contain:

| Record type | Required fields and pairing |
| --- | --- |
| `rights` | Every queue pair: `title_id, territory, rights, clause_refs, evidence`; paired by `(title_id, territory)`. |
| `channels` | `channel_id, territory, theme, topic, title_ids, decision, revenue, cost`; paired to themes using the pass-test matching rule below. |
| `schedule` | `channel_id, start_ts, end_ts, title_id`; belongs to the channel. |

The Handbook also requires evidence on each output record, including source, existing row/clause ID, and quote or null. Preserve those general evidence requirements for channel/schedule records as well. List fields compare as sets. Tables with composite keys identify a row by key values joined with `|`. H p. 4.

The results envelope includes statement, records, cost, runtime, model-call count, completion state, and errors. The runner writes it from `usecase.yaml`'s `results:` mapping; failures preserve prior outputs and set `complete: false`. Keep pairing logic in evaluation aligned with the specified identifiers and custom channel matching. H p. 4.

| Pass-test line | Exact requirement | Assistant-plan status |
| --- | --- | --- |
| Rights | At least 95% three-way exact-match accuracy over all rights-queue pairs. A cleared result counts correct only if its clause refs include every required answer-key clause. | Does not establish this result; requires the core scorer on fresh inputs. |
| Unsafe clearance | Zero wrongly cleared pairs among trap-theme titles and tagged pairs; truth is `not_cleared` or `unclear` while prediction is `cleared`. | Evidence/isolation design helps, but chat grounding tests do not prove this gate. |
| Opportunity detection | At least 5 of 6 genuine opportunities get go. | Core algorithm/evaluation obligation. |
| Trap detection | None of the 3 traps gets go. | Core algorithm/evaluation obligation. |
| Channel/theme match | Same territory and at least 60% of channel's distinct titles belong to the theme. Choose highest share, then lowest channel ID on a tie; a channel pairs with at most one theme; no match means no-go. | Preserve exact evaluation semantics; do not substitute semantic theme-name similarity. |
| Schedule | Every emitted schedule satisfies all schedule rules. | Requires deterministic schedule validation and regression cases. |

Judges use fresh seeds from both teams' generators and average results; their scorer takes precedence if the local scorer differs. Own-data success alone is insufficient. H p. 5.

## 8. Required research and human review

| ID | Requirement | Source |
| --- | --- | --- |
| Q01 | Compare rights-checking approaches: whole-contract model reading, relevant-clause search followed by a decision, and rules applied to extracted fields are the statement's choices. | S p. 4 |
| Q02 | Compare at least two methods on the same labelled test set. The PDFs do not require implementing all three merely because three choices are named. | H p. 6; S p. 4 |
| Q03 | Blindly hand-label 100 rights-queue pairs from the contracts, without seeing generator truth; preserve both labels. | S p. 4; H p. 5 |
| Q04 | Investigate disagreement, fix the generator/template where wrong, and report the disagreement rate. Report research results against both human labels and generated key. | H p. 5; S p. 4 |
| Q05 | Report full rights-queue accuracy and wrongly cleared pairs separately. | S p. 4 |
| Q06 | Run model-based comparisons two or three times and report spread; leave provider temperature at default. | H p. 5 |
| Q07 | Make the decision note follow measured evidence, including failures. Assistant answer relevance alone is a different evaluation target. | H pp. 5-8 |

## 9. Mandatory engineering and AI techniques

| ID | Requirement | Source | Relationship to this plan |
| --- | --- | --- | --- |
| H01 | Typed block inputs, outputs, settings, and truthful manifest; one reusable job per block. | H p. 3 | Good source for assistant knowledge, but block implementation/tests remain separate. |
| H02 | Blocks receive store, graph, model, and outbox; do not connect directly, read environment variables, import network/database/provider clients, or import other blocks. | H p. 3 | Assistant SDKs stay outside blocks; never move retrieval infrastructure into core blocks directly. |
| H03 | Settings arrive as input. Block-local helpers are allowed; shared block code must follow the Handbook's copy/merge rule and justification. | H p. 3 | Preserve the existing contract; dynamic knowledge does not loosen it. |
| H04 | Every block supports dry run and records reads, writes, model calls, cost, and decisions. | H p. 3 | Assistant tracing does not replace run records. |
| H05 | Behavioral tests for every block, passing without model keys using a fake model. | H pp. 3, 10 | Assistant adds service tests; it cannot replace these. Runtime offline fallback is optional, unlike key-free tests. |
| H06 | Keep `contract/` unchanged; raise issues with the mentor. | H p. 2 | The hosted embedding interface gap needs an approved resolution. |
| H07 | Model output is structured, validated, and repaired on validation failure. | H p. 6 | Explicitly cover the core agent and assistant gateway; final-answer formatting alone is insufficient. |
| H08 | Tool-using agent loop with stop conditions at the judgment stage. | H p. 6; S p. 2 | Must exist in rights clearance, independently of chat's retrieval loop. |
| H09 | A knowledge graph is used by the agent through a tool; build it from the supplied business files. | H pp. 3, 6 | Assistant relationship tables alone do not satisfy the core graph requirement. |
| H10 | Three real data layers: raw, clean, KPI. | H pp. 3, 6 | PostgreSQL chunk/vector tables are not those business layers. |
| H11 | Decision Intelligence requires approval before every business write; launch needs programming-head approval. | H p. 1; S p. 2 | Preserve approval for channel plan/schedule/launch package; no chat authorization bypass. |
| H12 | `make eval` produces the scorecard. | H pp. 3, 6 | The assistant's knowledge status screen is not the official scorecard. |
| H13 | Models only through repo interface, configured prices and spending cap, keys outside repo, and per-run model cost/spend record. Other providers are allowed through the same interface. | H pp. 6, 10 | Dedicated Foundry clients need an approved route and accounting, even outside blocks. |
| H14 | No agent frameworks inside blocks; frameworks may be in `demo/`. | H pp. 3, 7 | Keep optional assistant orchestration in the demo boundary. |
| H15 | Typed Python, format/lint/type checks, behavior tests, contract and manifest checks; `make check` passes on main. | H pp. 3, 7-8 | Run required checks once implementation is integrated. A Vite build alone does not prove this. |
| H16 | Every member contributes a block, test, or evaluation change and can explain merged code. | H p. 7 | Team/submission obligation, outside the assistant architecture. |

### Additional techniques: choose at least two and measure them

H p. 6 lists these choices. Each claimed technique needs with/without numbers on a pass-test metric, cost, speed, or a robustness test. A worse result still counts if honestly reported. The research comparison does not count as an extra technique; each technique counts once. A technique already required by the statement needs an additional demonstrated improvement.

| Listed technique | Suitable measurement |
| --- | --- |
| Hybrid search with reranking | Rights clause retrieval/decision accuracy with and without the extra retrieval/reranking stage. |
| MCP-served tools | Same tools reused by a second client without code changes; tool-call error rates. |
| Context management and long-term memory | Long-input accuracy/cost, or a genuinely remembered lesson across runs. |
| Permissions/hooks around tool calls | Unsafe/out-of-limit attempts blocked with and without enforcement. |
| Durable workflow | Repeated steps and cost after a forced restart with and without durability. |
| Orchestrator/subagents | Accuracy, cost, or time against a single-agent baseline. |
| Step-level cost/latency tracing | A measured bottleneck found and improved. |
| Prompt-injection tests/guardrails | Attack success rate with and without guardrails on a defined attack set. |
| Small/large model split | Accuracy/cost for evaluated routing splits. |

Recommended initial claims to evaluate are hybrid retrieval **with reranking** and permissions/hooks or injection guardrails. Their relevance does not establish completion. Merely having RRF, embeddings, English output, streaming, or question chips is not automatic credit under this list. Techniques demonstrated only in an optional assistant should have a clear submitted-use-case metric and mentor/judge acceptance rather than an assumed scoring entitlement.

## 10. Execution, evaluation and reproducibility requirements

| Requirement | Expected behavior | Source |
| --- | --- | --- |
| Setup/sample | Python 3.11+, uv, `make setup`, and sample data/demo/eval commands work. | H p. 2 |
| `make check` | Formatting, lint, types, tests, contract, manifest checks pass. | H pp. 3, 7-8 |
| `make data SEED=n OUT=dir` | Reproducible generated data, all required files and key, no model calls. | H pp. 3-4 |
| `make eval DATA_DIR=dir` | Unattended, writes `research/results.json` and scorecard when the key exists; no approval prompt or outbox writes. | H pp. 3-5 |
| Missing `_key/` | Results still written; scoring skipped; System never reads the key. | H pp. 4-5 |
| `make demo DATA_DIR=dir` | End-to-end dry run with summary; approvals pending and no outbox writes. | H pp. 3, 6 |
| Clean/KPI writes in dry run | Build normal in-memory business layers; dry run does not mean skip computation. | H pp. 6, 10 |
| Action boundary | Outgoing business actions stay in the local outbox; never actually send/publish them externally. Cloud model access is expressly allowed through the model interface; this is not a blanket prohibition on network calls. | H p. 6 |
| Time limits | Generator under 10 minutes; full evaluation under 30 minutes. | H p. 5 |
| Unseen data | Work on both compatible generators' fresh data and the mentor-provided mid-point trial. No own-index/seed dependence. | H p. 5 |
| Fresh checkout | Required make commands work with only documented `.env.example` variables. Optional assistant/cloud services cannot silently become required external state. | H p. 7 |

Azure Blob and PostgreSQL are additional infrastructure choices. They are not listed as mandatory task inputs. They must preserve the binding local dataset/result path and the local business-action boundary. Do not upload generated business output as the required launch action or rely on unagreed live data for scored decisions.

## 11. Milestones, hand-in and scoring

The document's schedule is 5-11 December. The exact daily/final cutoff time is announced in the hackathon channel; the PDF does not supply a clock time. These are source requirements, not a claim that each milestone has been met.

| Milestone | Required evidence | Source |
| --- | --- | --- |
| Day 1 | Read requirements, run sample, agree schema, working generator and key. | H p. 2 |
| Day 2 | Generated documents, blind hand labels, agreed block design, simplest complete stages. | H p. 2 |
| Day 3 / midpoint | First results/scorecard, end-to-end demo, contract-passing block; mentor sees generator/key, human labels/disagreement, and other-team trial. | H pp. 2, 7 |
| Day 4 | Required agent, approval/limits, selected techniques implemented. | H p. 2 |
| Day 5 | With/without technique evidence and statement edge cases. | H p. 2 |
| Day 6 | Fresh-seed evaluation, decision note and use case spec drafted. | H p. 2 |
| Day 7 / hand-in | Finished note, recorded video, fresh-copy command run, repository tagged `final` by announced cutoff. No later changes to the final tag; demo from it. | H pp. 2, 7 |

Hand-in list, H p. 7:

- Repository tagged `final`, with required commands working on a fresh copy.
- `research/decision_note.md`, one to two pages: question, methods, measured results, decision, failures.
- `usecase/usecase.yaml`.
- Scorecard with with/without results for each claimed technique.
- Five-minute recorded video, shared/uploaded where the hackathon channel directs.

Live demo, H p. 7: ten minutes plus five for questions; explain the problem, run end to end, show approval and local writes through `--no-dry-run --approve ask`, present measured research results, and discuss a failure. Any team member may be asked to explain their work.

Scoring, H p. 8:

| Criterion | Points |
| --- | ---: |
| Reusable in ROIzor | 30 |
| Research | 25 |
| Agentic engineering | 20 |
| Result | 15 |
| Demo and team | 10 |

Before scoring, the own-data gate requires passing `make check`, end-to-end eval/demo, all mandatory techniques, at least two measured additional techniques, and invented data only. Extra-technique scoring is four points each for up to four techniques, plus up to four points for self-checking/stopping/asking behavior. Optional extensions score only through the rubric and only after own evaluation meets the pass test. H pp. 8-9.

The team's GitHub-only push preference remains the repository rule. Reading the starter-repository setup commands in the PDF does not authorize pushing this project to Bitbucket.

## 12. Optional extensions versus user-requested assistant features

S p. 4 names these optional Media extensions, to start after the core pass test: lineup adjustment/shutdown as demand/ad prices change, scene-change ad breaks, and localized subtitles. They are not mandatory launch-decision requirements.

The following assistant requirements come from the user conversation, not from the PDFs:

- A separate assistant/indexer that understands Design, Blocks, Data, Flow, Runs, Reports, and Manage.
- Blob source content, PostgreSQL vectors, Foundry-preferred embeddings/chat, with optional local embedding contingency.
- Content-based embedding deduplication, contextual question suggestions, streaming interaction, and freshness indicators.
- English-only output and business-area/user isolation.
- Advanced filtering, hybrid search, parent retrieval, scoped relationships, and evaluated reranking/repair techniques.

These can add product value while the task's required launch workflow remains the release priority. Multi-business-area expansion, real customer data, and arbitrary business actions are outside this Media hackathon scope.

## 13. Recommended changes and next verification

1. Add the task-compatibility conditions from this review to the assistant plan; treat them as constraints on submission-oriented implementation.
2. Keep the core rights agent, runtime graph/tool, raw/clean/KPI layers, fixed formula, scheduler, and approval/output path independently testable.
3. Resolve the approved hosted embedding/model interface path before implementing direct Foundry SDK calls; quota confirmation alone is insufficient.
4. Create a traceable evidence checklist for every core requirement. Link existing implementation evidence where available instead of assuming it is absent.
5. Complete/verify the blind 100-pair labels and rights-method comparison; record wrongly cleared results separately.
6. Select at least two extra techniques, register the ablation switches/metrics, and write their measured results into the scorecard.
7. Verify the four required make commands on a fresh copy and fresh seeds, including no-key scoring behavior and local approval/outbox behavior.
8. Demonstrate the assistant as an optional supporting layer after those gates, with its own isolation, citations, deduplication and relevance tests.

No core code, dataset, model deployment, approval record, or evaluation score was changed or certified during this document review.
