# Product and business assistant backend

Updated 10 December 2026. Branch: `media-assistent`. This document distinguishes implemented behavior, live evidence, and remaining release gates. The existing Assistant panel is connected to the RAG backend following the user's explicit approval. Its design and styles are preserved.

**Current model update:** the user subsequently selected the existing Foundry **DeepSeek-V4.1-Flash-1017** deployment, superseding the earlier GPT-only requirement. The running Assistant uses `foundry-deepseek`; no new Azure model was created. Read the [DeepSeek switch, speed and accuracy report](MEDIA_ASSISTANT_DEEPSEEK_COMPARISON.md), including the corrected stale-knowledge/routing findings and the final validation-limited case. GPT measurements below are historical.

## Implemented architecture

The product API exports versioned, authorized knowledge. A standalone index worker archives it in Azure Blob, generates Foundry embeddings, and stores retrieval data in PostgreSQL. A separate assistant API combines scoped retrieval with fresh product exports and calls the explicitly selected Foundry model through the existing model interface. DeepSeek uses Chat Completions; the legacy GPT profile uses Responses. The worker owns a separate embedding client and budget so bootstrap work does not hold the interactive provider lock.

| Component | Current implementation |
| --- | --- |
| Product gateway | `demo/assistant/gateway.py`, installed by `demo/media_api/app.py`; existing Media cookie path and server authorization. |
| Knowledge adapters | `demo/assistant/catalog.py`, reviewed `knowledge/catalog.json`, `knowledge/sources.json`, product guide, UI reference, dataset schema, current workflow/block contracts and actor-owned records. |
| Change tracking | Transactional SQLite outbox coalesces resource changes; acknowledgements match the exact content hash, preserving newer edits. Sessions and heartbeat-only changes do not enqueue embeddings. |
| Index worker | `python -m demo.assistant.worker`; polls every five seconds and reconciles catalogs/owners periodically. Failed resources remain queued with bounded backoff. It reads versioned exports rather than importing business block implementations. |
| Blob archive | Content-addressed `sources/`, versioned `manifests/`, and `raw/` snapshots. Full sanitized oversized records remain in Blob; bounded projections clearly identify sampled lists and omitted nested content. |
| Embeddings | Injected `demo/assistant/embeddings.py` extension; profile, dimensions, response order, vector finiteness, token limits, usage and optional cost accounting validated. Existing completion/block interfaces are unchanged. |
| PostgreSQL | Dedicated `assistant` schema and non-superuser/non-BYPASSRLS `media_assistant` role. Forced RLS, partition-aware foreign keys, vector uniqueness and atomic per-source activation. A bounded pool reuses connections; scope is transaction-local and resets on commit/rollback. |
| Retrieval | Recursive heading/paragraph/sentence chunks, parent expansion, keyword and vector rank fusion, exact resource/version/subject/kind filters, observation-date bounds and extractive context compression. |
| Generation | Explicit Foundry DeepSeek/GPT profiles; current selection DeepSeek, with no automatic provider fallback. Scoped conversations, authorized current-source allowlist, English validation, citation validation, numeric-token consistency checks and bounded repair/abstention. |
| Live knowledge | Current selected saved workflow, registered dataset metadata, selected run state, integrity-checked completed-run report facts and current Manage validation through the existing proposal reader. Stored approval history is distinct from current readiness; unavailable validation never establishes readiness. Sampled report rows are marked as truncated. |
| Suggestions and streaming | Relevant English question templates, model follow-ups, SSE progress, citations and validated final answers. Generated text is delivered after validation. |
| Studio integration | The existing panel in Media Studio, generic Studio and setup uses same-origin async requests, progress, cancellation and source buttons. Account, business area, context and protocol version are checked before display. Unsaved draft previews are sanitized, bounded, ephemeral and labeled unverified. No CSS changes. |

The assistant covers general product/business questions as well as blocks. Nine business areas have reviewed definitions/capability labels. Only Media currently has connected private-resource adapters. Prototype areas are not presented as operating data services.

## Verified Azure resources

All cloud changes in this implementation target **agentic ai apps demo 1**, subscription `dcc2aac6-e6ba-4f21-92aa-16ce37e462d8`, resource group `rg-hack-prism`.

| Resource | Verified configuration |
| --- | --- |
| Chat | Existing `llmmodelsathya` deployment `DeepSeek-V4.1-Flash-1017`, version `2026-10-17`, selected explicitly as `foundry-deepseek`. The earlier GPT deployment was no longer listed at this inventory check. Assistant configuration remains independent of the pipeline model selection. |
| Embedding | New `media-assistant-embedding`, `text-embedding-3-small`, version `1`, 1536 dimensions, Standard capacity 120. Azure reports 120 requests per 10 seconds and 120,000 tokens per 60 seconds. ARM validation and incremental what-if passed before successful creation. |
| Blob | New `stmediaassistantdcc2aac6`, private `assistant-knowledge` container, authenticated HTTPS endpoint, shared keys and anonymous reading disabled. Operator and existing VM identity data permissions are limited to this container. |
| Database | Existing private `gradient-sample-pg-7nh5lh`, database `gradient_media`; vector extension installed and isolated assistant schema created. Existing application tables and networking are preserved. |
| Local database access | Loopback-only SSH tunnel on port 15434 through the existing pinned VM. TLS uses `verify-full`. The unrelated local clone on port 15433 remains separate. |

Administrator-secret access was granted to the operator at the one PostgreSQL secret only. Administrator credentials are not stored in the assistant service environment or sent to models. The VM identity was not granted administrator-secret access.

Inspect files in the [storage account](https://portal.azure.com/#resource/subscriptions/dcc2aac6-e6ba-4f21-92aa-16ce37e462d8/resourceGroups/rg-hack-prism/providers/Microsoft.Storage/storageAccounts/stmediaassistantdcc2aac6/overview): **Containers → assistant-knowledge**. The JSON source files contain readable content; manifests carry title, version, scope and provenance. Private Blob URLs require authentication.

## API surface

The product-facing prefix is `/api/media/assistant`:

| Method/path | Purpose |
| --- | --- |
| `POST /context` | Resolve effective context, capabilities and source inventory. |
| `POST /messages` | Grounded answer as JSON or SSE progress/citations/final. Creates a scoped conversation when no ID is supplied. |
| `POST /suggestions` | Relevant English questions without a model call. |
| `POST /knowledge/refresh` | Explicit authorized index refresh. Normal ongoing ingestion uses the separate worker. |
| `POST /conversations/forget` | Delete the current authorized conversation. |
| `GET /sources/{id}` | Reauthorize a citation against current product state. |

Internal exports, raw-resource reads, change feeds and acknowledgements require short-lived HMAC delegation bound to the exact body and endpoint. The standalone assistant API listens on loopback port 8020 and accepts signed `/v1/*` calls. Its `/health` reports configuration/readiness without secrets.

## Local operation

Install dependencies using the locked environment:

```powershell
uv sync --group assistant --group demo --extra openai
node scripts/export-assistant-catalog.mjs
```

Merge the non-secret settings from `config/assistant.env.example` into the ignored root `.env`. Supply a signing key, approved Foundry credentials and the dedicated assistant database connection securely. Keep administrator credentials out of the service environment.

For a new database, an administrator runs the explicit migration command with `ASSISTANT_ADMIN_DATABASE_URL` supplied only to that process and `ASSISTANT_DATABASE_URL` identifying a dedicated `media_assistant` login:

```powershell
.venv/Scripts/python.exe -m demo.assistant.manage init-db
.venv/Scripts/python.exe -m demo.assistant.manage check
```

The current Azure database has already been initialized. Normal API startup validates it and does not run administrator DDL.

Run the product API using the existing Media startup procedure. In separate terminals:

```powershell
./scripts/start-assistant.ps1
./scripts/start-assistant.ps1 -Indexer
```

`./scripts/start-media-api.ps1` and `make media-api` both default to port 8010. The Vite `/api/media` proxy defaults to the same port; set `SPOC_MEDIA_API` for an alternate target. This prevents the panel from reaching an older API on port 8000.

The UI remains at `http://127.0.0.1:5173/`. Local API/indexer logs from this verification are under ignored `.local-tests/assistant-live/`. The Windows local database connection depends on the existing SSH tunnel; no public PostgreSQL port was opened.

## Validation evidence

- 75 isolated assistant tests pass, including explicit DeepSeek/GPT selection and API compatibility, scoped retrieval/conversations, embedding reuse/profile changes, adaptive remaining-budget batches, signed body/path/expiry checks, English repair, invalid citations/numbers, large-record projections, outbox durability, raw snapshot authorization, compatible new block fields, database-target validation, Manage readers, sanitized UI previews, compact database search results, diagnostic pool cleanup, exact-cache invalidation and capability-versus-business-fact routing. A live workflow record cannot establish a current approval fact.
- The existing 10 Media single-sign-in/template integration checks passed after the repository outbox and gateway changes.
- Seven frontend API tests pass: split UTF-8/CRLF streams, terminal final events without connection EOF, interrupted/error streams, cancellation, actor/area/context/version validation and session changes. TypeScript and the Vite production build pass. The pre-existing large-chunk warning remains; the CSS asset is unchanged (`index-BkQnEkp1.css`). Ruff and formatting pass on assistant/embedding code; strict mypy passes for `demo/assistant/embeddings.py`; `git diff --check` passes.
- Real Blob upload/download verified 10 initial product sources. The initial bootstrap then completed all 16 owner scopes with zero failures. An independent coverage audit found **128/128 current Media/product source IDs indexed, zero missing IDs and zero queued changes**, covering the 106 saved business records plus shared knowledge. Full sanitized oversized snapshots are archived separately in Blob. Public-area definitions are also included in periodic reconciliation.
- A real end-to-end direct check produced a cited English GPT answer using 1536-dimensional Foundry embeddings and pgvector. Re-indexing the same source produced zero new vectors; an unscoped PostgreSQL query returned zero sources under forced RLS.
- A real authenticated gateway/SSE check returned three suggestions, streamed progress, a final GPT answer and four citations. Each citation was reauthorized successfully. Reusing its conversation in another business area returned 404. The UI still returned HTTP 200.
- That first gateway measurement took 9.03 seconds to first progress and 48.51 seconds to completion, including cold assistant initialization. The earlier cold ingestion/answer check took 227.49 seconds before batching. These are individual observations, not latency guarantees or a completed performance evaluation.
- A subsequent warm gateway check returned its first progress event in **0.11 seconds** and its validated answer in **39.66 seconds**, using one GPT call. Citations and cross-area conversation rejection passed again. Final-answer latency still needs tuning; immediate progress is not an instant final answer.
- Infrastructure initialization now runs at assistant startup without a model request, so it does not have to occur inside the first chat request. An unhealthy dependency keeps diagnostics available and does not start a fallback model.
- A real browser question in the existing Media Assistant panel returned a validated English Foundry GPT answer, four citations and relevant follow-up questions. Clicking the current-workflow citation opened an authorized `live_spec` source for the selected Media workflow. No browser application errors were reported during this check.
- A generic product question in the setup Assistant also returned a grounded English GPT answer and relevant follow-ups, with six evidence citations grouped into the existing source controls. It completed in 20.91 seconds; response headers opened in 0.06 seconds. No workflow block was selected.
- The final Media/product coverage check after browser-created test records found **131/131 current source IDs indexed across 17 owner scopes, zero missing IDs and zero queued changes**. The earlier 128-source/16-owner count describes the initial bootstrap, not the final snapshot.
- A real single-connection reuse check exercised two scopes and both commit and rollback. `assistant.partitions` cleared after each transaction and an unscoped read returned zero source rows. This directly checks the security property introduced by connection reuse.

## Response-time improvement

Measured in the same browser session for **“How do business areas and subject areas relate?”**, using the same Media workflow and Foundry GPT deployment:

| Stage | Before | After |
| --- | ---: | ---: |
| Browser request to validated final answer | 61.67 s | 18.60 s |
| Response headers / progress stream opening | 8.10 s | 0.57 s |
| Conversation transaction | 6.56 s | 3.05 s |
| Query embedding | 2.36 s | 2.26 s |
| Database retrieval | 27.93 s | 2.68 s |
| GPT generation and validation | 9.68 s | 7.57 s |
| History write | 6.52 s | 2.04 s |
| GPT calls / citations | 1 / 4 | 1 / 4 |

The observed final-answer wait fell about 70%. These are individual before/after observations, not p50/p95 or a latency guarantee. The baseline included cold initialization; the optimized service was ready before its request. Conversation history and generated wording also vary between turns. Database retrieval alone fell about 90%, providing direct evidence for the retrieval change.

The implementation now returns only chunk identifiers, source versions/hashes and scalar similarity scores from PostgreSQL. A single query selects lexical/vector candidates and removes duplicates. The backend reconstructs matching chunks from the current authorized export, rejecting stale versions, changed hashes and unknown chunk IDs. Full source payloads, repeated parent text and embedding vectors no longer travel back for each hit. Parent context, hybrid ranking and all scope/evidence guards remain active. The one-to-four-connection pool avoids repeated TCP/TLS setup; each operation uses its own transaction-local scope. Failed startup, API shutdown, index-worker exit and diagnostic/migration commands release their pools explicitly. The UI returns immediately on the validated final SSE event rather than waiting for socket EOF.

The first optimization above did not add an answer cache or reduce model reasoning. The subsequent five-second target prompted the additional work below. Query-vector reuse remains scoped by principal/business area, embedding profile and query. Local measurements include the Azure PostgreSQL tunnel and its network latency.

Browser timings and pool-isolation evidence are retained under ignored `.local-tests/assistant-live/ui-baseline.json`, `ui-optimized.json` and `pool-isolation.json`.

### Five-second target: exact reuse achieved, fresh generation still above target

The user then requested complete answers within five seconds where possible, with answer quality and UI design preserved. No frontend files were changed in this second performance pass. The GPT deployment, reasoning defaults, output-token limit, evidence budget, retrieval breadth, English/citation/numeric validation and repair rules are unchanged.

| Real setup-panel observation | Complete answer | GPT generation/validation | GPT calls | Citations |
| --- | ---: | ---: | ---: | ---: |
| Fresh: “How do business areas and subject areas relate?” | **14.69 s** | 8.25 s | 1 | 5 |
| Same question, identical authorized snapshot and empty history in a new conversation | **0.91 s** | No new generation | 0 | 5 |

These are measured complete final answers, not first-token/progress timings. They are individual observations, not an SLA. The cache hit meets the target; fresh and context-dependent answers do not yet meet five seconds on this deployment. An earlier broad product question in this pass took 21.06 seconds, including 10.99 seconds of generation/validation. Do not generalize the sub-second result to unseen questions or follow-ups whose history changes.

Additional implementation details:

- **Exact answer reuse:** at most 64 successfully validated answers, each eligible for up to five minutes. Every request first receives a fresh, authorized product export. The key includes the exact question, complete exported source content/versions/scope/metadata, live facts, capabilities, filters, semantic UI context, effective authorized history, system policy, embedding profile and model-factory identity. Changed inputs miss the cache. No semantic similarity matching or approximation is used.
- **Freshness:** citation observation times and URIs are rebound from the new authorized export. Observation timestamps also enter the cache key when observation-date filters apply. A new UI context token and conversation ID are assigned to the returned answer. Unavailable/abstaining responses are not cached. Deep copies prevent caller mutation from altering stored answers.
- **History and privacy:** matching history is required; the cache cannot turn an unrelated follow-up into the old answer. User, tenant and business-area boundaries remain part of the key and export authorization. Cache hits in new conversations insert the conversation and its first turn atomically under forced RLS before delivery, rather than doing a create/read/write sequence.
- **Database round trips:** BEGIN, transaction-local scope and queries use pipeline mode. COMMIT is flushed before connection reuse. The pool's connection context rolls back on exceptions, including errors raised while flushing the pipeline. Live checks verified Python exceptions, SQL division-by-zero, scope clearing, idle state and subsequent reuse. An atomic conversation insert took 0.62 seconds in its direct diagnostic check.
- **Independent work:** a new conversation's query embedding overlaps its database creation on cache misses. History authorization is preserved for existing conversations, and cache hits send no query embedding request.
- **GPT connections and prefix reuse:** per-answer model objects share the SDK transport, while budgets and call records remain independent. The evidence precedes varying question/context fields in the prompt, retaining all information while allowing stable prefixes to be reused by the provider where available. No provider prompt-cache hit or speedup is assumed without provider evidence.

A single bounded 64-output-token capability probe requested `service_tier=priority` on the exact existing `gradient-gpt-6-1-sol` deployment. The response reported `service_tier=default`, so faster-tier service was not verified. No Azure deployment or app processing-tier setting was changed. This does not prove that priority processing is permanently unavailable; it establishes only what served this request.

Evidence is retained under ignored `.local-tests/assistant-live/ui-five-second-fresh-final.json`, `ui-five-second-reused-final.json`, `priority-probe.json` and `answer-quality-equivalence.json`. The full five-second target for fresh questions remains a performance gate; lowering quality checks or claiming progress as a completed answer is not a solution.

Local integration evidence is retained under ignored `.azure/assistant-live-check.json` and `.azure/assistant-api-check.json`; neither is a claim that all proposed release gates have passed.
Coverage evidence is retained under ignored `.azure/assistant-coverage.json`. Compatible optional descriptive source fields are ignored by older consumers; scope fields remain strict and unsupported major versions are rejected.
The public coverage audit also passed the general product collection and all nine business areas (`.azure/assistant-public-coverage.json`). A subsequent reconciliation cycle generated zero new vectors and made no additional embedding calls. UI, Media API, assistant API and Decision API health checks all returned HTTP 200; the assistant reported configured and ready.

## Scope and remaining release gates

1. **Frontend wiring is implemented; full release evaluation remains.** Real Media-panel chat/citation navigation and generic setup chat passed. Generic Studio uses the same adapter, but every screen/context combination has not been browser-tested. Existing design/CSS is preserved.
2. **Identity is local-demo mode.** Existing email-only sessions are not verified production identity. Production tenant/workspace membership, delegated sharing and multi-tenant penetration testing remain prerequisites for a production release. The dedicated assistant role currently owns its schema; split migration ownership and runtime query/ingestion grants before a production release.
3. **Fresh facts depend on supported readers.** Registered dataset metadata is not an independent rescan of every file. Manage readiness/expiry uses the existing proposal validator; unavailable validations remain unknown. Receipt records do not prove output files still exist. Arbitrary exact aggregates, cross-run comparisons and new private business areas require additional authorized typed readers. Another kind of live record cannot substitute for missing evidence.
4. **Indexing is eventual.** Five seconds is the polling interval, not a freshness guarantee. Failed/large bootstrap work may take longer. Live selected-resource exports do not wait for embeddings. Incompatible major contracts fail closed; compatible optional fields are retained.
5. **No claim of perfect grounding.** Citation checks and numeric-token consistency are useful guards, not semantic proof. Broader adversarial grounding, units/territory/time-window evaluations, deletion/revocation scenarios, load tests and measured latency/cost targets remain release gates.
6. **Advanced techniques are selective.** Cross-encoder reranking, GraphRAG traversal, HyDE, multi-query decomposition and general agentic retrieval loops are not enabled. Add them only with evidence of improvement over this baseline and an acceptable latency/cost budget.
7. **Retention and index generations need further work.** Current authorized source/version checks prevent stale sources from being used, but full tombstone processing, physical retention cleanup and whole-index rollback are not completed. Blob versions and superseded embeddings remain retained.
8. **Deduplication has an honest limit.** Hashes, uniqueness, sorted cross-worker advisory locks and result reuse avoid normal repeated embedding work and duplicate stored vectors. A provider request followed by an ambiguous timeout/crash cannot be guaranteed exactly once.
9. **Usage controls are scoped.** Chat budget is currently per answer; embedding token cap is per provider process/session. Embedding cost remains unknown until an approved price is configured. Durable daily/account-wide cost enforcement and distributed interactive rate limits remain future work.
10. **Hackathon gates are separate.** The user approved the isolated embedding adapter extension; Handbook/mentor acceptance of that exception is not established. This assistant does not certify the core rights agent, pass criteria, hand labels, ablations, submission or fresh-data tests.
