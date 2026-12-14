# RAG Assistant implementation plan

Status: the RAG backend is connected to the existing Studio Assistant panel and now uses the existing Foundry DeepSeek deployment at the user's later request. Initial DeepSeek uncached answers took 7.70–12.99 seconds; source/routing findings and one validation-limited case are documented in the [DeepSeek speed and accuracy report](MEDIA_ASSISTANT_DEEPSEEK_COMPARISON.md). The earlier GPT observations of 14.69 seconds fresh and 0.91 seconds for exact reuse remain historical evidence. Five seconds for fresh questions is still unmet. Scope, evidence/language checks and UI design are preserved. See [implementation status and limits](MEDIA_ASSISTANT_BACKEND_STATUS.md). Proposed production release gates below are not all completed.

Prepared: 10 December 2026. Code baseline inspected: `media-assistent`, including the latest `media-plan-audit_ui` changes.

Updated during implementation on 10 December 2026: use only the `agentic ai apps demo 1` subscription. The user's later instruction superseded the initial GPT-only choice: chat now uses the existing `DeepSeek-V4.1-Flash-1017` Foundry deployment through an explicit Chat Completions profile. Embeddings remain `media-assistant-embedding` (`text-embedding-3-small`, version 1, 1536 dimensions). There is no automatic provider or local-model fallback. The user authorized frontend behavior changes to connect the existing Assistant panel while preserving its design. No styles were changed. The user approved an isolated backward-compatible embedding adapter extension.

Task requirements review: [PDF requirements checklist and compatibility findings](MEDIA_ASSISTANT_TASK_REQUIREMENTS_REVIEW.md). For the hackathon submission, the Handbook's model-interface, frozen-contract, synthetic-data, local-action, fresh-data, evaluation, and delivery rules constrain this product architecture. The assistant is an optional supporting feature, not a replacement for the required Media rights agent and launch pipeline. Section 18 records the implementation conditions that take precedence over earlier generic provider/service suggestions.

## 1. Required outcome and agreed decisions

Build the Assistant opened from the Studio header into a separate, context-aware RAG service. It must understand the product, the authorized user's resources, and the relationships among business areas, subject areas, datasets, blocks, workflows, KPIs, runs, reports, and Manage decisions.

The storage and inference decisions are:

1. Store authorized source content and versioned knowledge snapshots in private Azure Blob Storage.
2. Extract and chunk that content with the deployed Foundry `text-embedding-3-small`, version `1`, and store vectors and retrieval metadata in the existing Azure PostgreSQL database's dedicated `assistant` schema. The new embedding interface is isolated in `demo/assistant/embeddings.py`; existing completion and block interfaces remain unchanged.
3. Keep a local embedding provider as an explicitly selected contingency if Foundry cannot be used. It is not required in the normal Foundry path. Switching embedding providers requires a separately built, evaluated index; it is not an automatic per-request fallback.
4. Use the explicitly selected Foundry chat profile through the existing repository model interface. The current user-selected deployment is `DeepSeek-V4.1-Flash-1017`, using Chat Completions. The legacy GPT profile uses Responses and can be selected only with a suitable available deployment. Do not inherit pipeline model settings or automatically change providers.
5. Retrieve scoped knowledge for every product question. Current statuses and exact numerical answers also require live, typed backend reads.
6. Offer relevant, evidence-backed questions for the current screen and selection.
7. Use **English only** for assistant answers, question suggestions, follow-ups, explanations, progress, citation labels, and errors. A request to change output language must not override this product setting.
8. Keep ingestion, retrieval, and assistant inference outside the business blocks and run worker. Routine internal block changes must not require changes to assistant prompts or its core retrieval code.
9. Keep business-area and user data isolated. Retrieval scope is enforced by the server and database, not decided by the language model.
10. Avoid duplicate embedding generation and duplicate stored vectors through scoped content hashes, durable job claims, result reuse, and database uniqueness constraints.
11. Use advanced RAG where it improves this product: structured filtering, semantic/recursive chunking, parent retrieval, query routing, hybrid fusion, scoped graph traversal, reranking, compression, and bounded evidence-repair loops. Preserve a fast retrieval path for simple questions.

The initial assistant is read-only. It can explain, retrieve, calculate through approved readers, and navigate to existing UI resources. It does not approve proposals, publish packages, change workflows, or start paid runs through conversation.

## 2. Planning baseline and gaps found

These observations record the checkout before this implementation. Use the linked status document for final implemented behavior and remaining release gates. The frontend integration below has since been authorized and implemented.

| Current source | Verified behavior | Required change |
| --- | --- | --- |
| `frontend/roizor-studio/src/components/studio/AssistantPanel.tsx` | Shared assistant panel; the engine currently answers synchronously. Existing question chips and follow-ups can be reused. | Add asynchronous requests, streaming, cancellation, citations, context updates, and truthful service status. |
| `frontend/roizor-studio/src/components/studio/MediaStudio.tsx` | A local guide returns pattern-based help. It already has selected flow, draft, subject, run, and report context. | Replace the Media guide with a service-backed engine while preserving the panel integration. |
| `frontend/roizor-studio/src/data/taxonomy.ts` | Nine declared business areas and Media's five subject areas. Several other areas have prototype or empty definitions. The exported industry label is globally `Retail`. | Establish canonical area IDs and capability status. Do not let the global industry label route Media questions or treat prototype screens as implemented services. |
| `frontend/roizor-studio/src/lib/spec.ts` | Business area, subject selection, graph, and some lifecycle state are browser-local. | Distinguish unsaved context from saved, authoritative backend state. |
| `contract/manifest.py`, `blocks/*/manifest.yaml` | Typed, versioned block manifests contain inputs, outputs, settings, usage, data requirements, writes, and approval flags. Seventeen block manifests are installed. | Export these contracts automatically, including whether each block is installed, supported for an area, and active in the selected workflow. |
| `usecase/usecase.yaml` | The active Media workflow has 16 stages: 15 executable block stages and one approval stage. | Export the actual dependency graph and versions; never assume every installed block is in this flow. |
| `GET /api/media/catalog` | Supplies workflow, block manifests, JSON schemas, subjects, and currency. | Wrap it with a versioned, authenticated knowledge contract and canonical identifiers. |
| `demo/media_api/repository.py` | SQLite objects have owner, revision, state, body, and update time. Events are currently job-oriented. | Add resource scope mappings and a durable knowledge outbox. An owner email alone is not tenant or business-area isolation. |
| `demo/media_api/app.py` | Provides sessions, datasets, specs, runs, reports, evidence, proposals, approvals, and emissions. Local role checks include a broad programming-head override. | Add scoped authorization to the assistant-facing adapter and narrow role grants to the actual workspace/business resources. |
| `demo/media_api/worker.py` | Separate worker, job events, dataset/code fingerprints, frozen inputs, and persisted run artifacts. | Export supported semantic events and immutable result references without embedding worker implementation details. |
| `demo/api/server.py` | Separate Decision Console API, including dataset and run reads, without equivalent actor-scoped checks on these local endpoints. | Treat as a separate adapter; do not expose its global dataset mapping to a multi-user assistant without a scoped authorization wrapper. |
| `frontend/roizor-studio/src/lib/session.ts` and Media session API | Browser identity and local email-only demo sessions. | Use verified authentication and authoritative memberships before any production or cross-tenant release. Local demo mode must be explicitly single-tenant. |
| `docs/`, block schemas, and runtime artifacts | Useful product, process, and operational knowledge with potentially different ages and authority. | Build a source inventory, authority hierarchy, version tags, and freshness indicators. Historical documents cannot override current contracts or run evidence. |

The existing build and API checks establish current UI/backend compatibility. They do not establish that a RAG assistant, tenant authorization system, Blob export, or vector index already exists.

## 3. Complete knowledge inventory

Maintain a machine-readable inventory that records every supported source, owner, scope, extraction method, resource count, last exported version, indexed version, and exclusions. A source is not marked complete merely because one page or one batch was indexed.

| Knowledge group | Collect | Authority and refresh |
| --- | --- | --- |
| Product and process | Supported screens, navigation, setup requirements, save/draft semantics, lifecycle, error meanings, documented operating rules. | Versioned release documentation and capability registry; publish on release. |
| Business areas | Canonical ID, display name, industry association, supported capabilities, valid subject areas, permitted roles. | Authoritative registry; publish on registry changes. |
| Subject areas | Tables, supported blocks, KPI references, relationships, prerequisites, supported decision types. | Canonical registry linked to runtime contracts. |
| Blocks | Manifest/version, usage and exclusions, inputs, outputs, defaults, schemas, required data, effects, approval requirements. | Runtime catalog and manifests; publish on contract/content hash change. |
| Data | Registered datasets, schema, columns, keys, data types, units, valid periods, contracts/documents, permitted record content, quality checks, source lineage. | Registered resource snapshots; exact rows through authorized readers. |
| Workflow/design | Saved revision, graph nodes and edges, dependencies, settings, disabled steps, selected subject, validation results, and unsaved-draft differences. | Saved spec is authoritative; unsaved context is separately labeled and session-bound. |
| KPIs | Stable KPI ID, formula, units, currency, grain, dimensions, filters, source fields, time window, null rules, and validated values. | Versioned KPI registry plus exact run/data reader. |
| Runs | State, selected spec revision, input snapshot, versions, step results, durations, model usage/cost, errors, cancellation, and events. | Live state through read tools; completed run evidence is immutable and version-pinned. |
| Reports | Rights decisions and clauses, opportunities, schedule, forecast, observed demand, summaries, source evidence, and report filters. | Exact completed-run artifacts and typed report APIs. |
| Manage | Readiness checks, blockers, owner, approval policy, proposal digest/revision, approval/rejection, expiry, emission receipts, and supported lifecycle actions. | Current authorized backend state, never inferred from screen labels or a historical document. |
| Operational knowledge | Product configuration meanings, supported data refresh behavior, recoverable error categories, and service availability. | Sanitized operating documentation and allowlisted status endpoints; no secret values. |

Record all authorized content in Blob snapshots when retention policy permits. Large tables do not need one embedding per row: preserve their allowed content in Blob, index schema and useful partitions/summaries, and retrieve exact rows or aggregates through typed readers. This provides coverage without asking vector similarity to perform arithmetic or exhaustive table scans.

Exclude secrets, credentials, tokens, hidden system instructions, private implementation logs containing credentials, evaluator answer keys (`_key/`), and unauthorized data. Unclassified sources are quarantined until a scope is assigned. Do not recursively ingest an entire repository or storage account without an allowlisted inventory.

## 4. Architecture and process separation

```mermaid
flowchart TB
    UI[Studio Assistant panel] --> BFF[Authenticated product gateway]
    BFF --> SCOPE[Scope resolver and resource authorization]
    SCOPE --> CHAT[Assistant API - separate process]
    CHAT --> RETRIEVE[Scoped hybrid retrieval]
    RETRIEVE --> PG[(PostgreSQL - metadata, text search, pgvector, RLS)]
    CHAT --> READERS[Allowlisted live readers]
    READERS --> PRODUCT[Product API and canonical registry]
    CHAT --> FOUNDRY[Foundry chat deployment]
    FOUNDRY --> VERIFY[Evidence and output validation]
    VERIFY --> UI

    PRODUCT --> OUTBOX[Transactional knowledge outbox]
    RELEASE[Contract and documentation release exporter] --> OUTBOX
    OUTBOX --> EXPORT[Authorized snapshot exporter]
    EXPORT --> BLOB[(Private Azure Blob content and snapshots)]
    BLOB --> QUEUE[Durable indexing queue]
    QUEUE --> INDEXER[Indexing worker - separate process]
    INDEXER --> PARSE[Extract, classify, chunk, validate]
    PARSE --> EMBED[Foundry embedding deployment - preferred]
    EMBED --> PG
    PARSE --> BLOB
    RETRIEVE --> EMBED
    LOCAL[Optional local embedding provider] -. explicit evaluated contingency .-> EMBED
```

Run at least the product API/worker, Assistant API, and indexing worker independently. The Foundry embedding client has separate queues and budgets for interactive questions and background indexing. Backfills must not starve query embeddings. If a local contingency is selected later, run its embedding runtime with independent resource limits and avoid loading duplicate model copies into every process.

Keep the existing SQLite product persistence initially. PostgreSQL is the new assistant knowledge store, not an implicit migration of the existing application database. Add a small product-side adapter/outbox; do not import `blocks.*`, mutable worker internals, or the SQLite repository directly into the assistant service.

The stable integration boundary is a versioned export/read contract. Routine compatible block changes should be discovered automatically. A genuinely breaking contract change still requires an adapter update: detect it, quarantine incompatible content, and show a precise unavailable/stale state rather than promising that arbitrary backend changes can never affect the assistant.

## 5. Canonical mapping and scope enforcement

Use canonical relationships, not display-name similarity:

`tenant -> workspace -> business_area -> subject_area -> dataset/block/KPI -> spec revision -> run -> report/proposal/artifact`.

Every private knowledge object, chunk, embedding reference, relationship, conversation, suggestion, cache entry, and citation carries the relevant scope. At minimum:

```text
tenant_id, workspace_id, business_area_id
source_resource_id, resource_type, owner_principal_id, acl_version
subject_area_ids, spec_id, spec_revision, run_id, dataset_snapshot_id
source_version, contract_version, content_hash, observed_at, indexed_at
visibility_class, active_generation, deletion_state
```

Null values for optional resources are explicit; missing tenant/workspace/business-area scope on private content is an ingestion error. An organization membership does not imply access to every workspace or business area.

Enforcement sequence:

1. Verify identity at the product gateway. Resolve tenant/workspace memberships and role grants server-side. Browser context is a hint, not an authorization claim.
2. Resolve selected spec, dataset, run, subject, and block against the authoritative scope registry. Reject mismatched IDs, including a Media run combined with a Finance area.
3. Build a short-lived signed assistant scope or enforce equivalent service-to-service delegation. It includes allowed resources and an entitlement version, not just an email address.
4. Apply scope constraints within every text/vector/relationship query and every live read. Never search all areas and filter unauthorized excerpts after retrieval or after generation.
5. Enforce PostgreSQL row-level security on all protected retrieval tables. The query role is not a superuser, table owner, or `BYPASSRLS` role. Use transaction-local scope with pooled connections, default-deny policies, and tests that prove connections cannot retain a previous user's scope. PostgreSQL documents the owner/superuser bypass behavior; policy design must account for it. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).
6. Recheck resource authorization before reading content, invoking a live tool, returning citations, or opening a source. A cached vector's old ACL does not grant current access.
7. Keep each conversation bound to tenant/workspace/business area. Switching area starts a new scoped conversation and cancels in-flight old requests; no old-area conversation summaries, caches, or suggestions are carried over.

Initial release does not combine business areas in one answer. A question about another area produces a scoped explanation or a valid navigation option, without disclosing that area's private facts. Multiple subjects within the same area may be related when the user is authorized and the question requires it.

Use a separate, reviewed global-product-help collection containing only non-private product guidance. Private business data must never be promoted into that collection. Blob prefixes are organizational naming, not an authorization boundary; use private containers, scoped service identities, and a gateway that rechecks access.

Example: Media's `Margin` is currently shown as revenue minus cost in currency units. Finance's margin percentage is a different KPI. Canonical IDs, units, formula versions, and area membership prevent the assistant from substituting one for the other. Shared names or a shared table do not establish shared authorization.

### Initial Media mapping

Use the existing subject IDs below. The table-to-subject associations come from the current taxonomy; the fuller block ownership below is the proposed registry mapping to validate against block manifests and actual dependencies before activation.

| Subject ID | Current table associations | Proposed primary block ownership | KPI references |
| --- | --- | --- | --- |
| `media-archive` | `titles` | `load_kpis`, `infer_genre`, `refresh_media_kpis` | Slot hours as a linked programming KPI; archive quality/coverage only when registered as supported metrics. |
| `media-rights` | `contracts`, `title_contracts`, `rights_queue`, `territories` | `parse_contracts`, `build_media_graph`, `review_contract_clauses`, `decide_rights`, `verify_rights_evidence` | Rights clearance. |
| `media-demand` | `viewing_monthly`, `topics`, `trends_weekly`, `events` | `spot_themes`; installed `collect_web_trends` and `check_web_trends` are separately marked inactive in the current canonical flow. | Trend uplift. |
| `media-economics` | `ad_demand_weekly`, `costs`, `viewing_monthly` | `forecast_economics` | Revenue, Cost, Margin with explicit currency and formula version. |
| `media-programming` | `titles`, `rights_queue`, `costs` | `build_channels`, `schedule_channel`, `validate_media_plan`, `finalize_media_outputs`, `launch_request`; the programming-head approval is a workflow stage rather than a block manifest. | Slot hours; links to rights, demand, and economics evidence required for a channel decision. |

Primary ownership does not erase dependencies: `load_kpis` and KPI refresh stages can serve several subjects; a channel result depends on archive, rights, demand, and economics. Store those as explicit typed relationships under the same authorized Media scope. Shared tables and KPIs are references to canonical objects, not independent copies with conflicting definitions. Subject focus does not grant additional permissions.

Register the product's decision, analytics, process-automation, and process-optimization definitions with actual capability status. Do not represent a browser-only prototype of a process as a deployed backend process.

## 6. Blob content layout and indexing lifecycle

Proposed logical layout inside appropriately isolated private containers:

```text
<workspace>/<business-area>/<resource-type>/<resource-id>/<source-version>/
    source.json or original allowed source file
    extracted.jsonl
    manifest.json
```

The manifest contains scope, source identity and version, schema version, content hash, source authority, extraction status, ACL reference/version, deletion state, and references to related resources. Store raw authorized content plus normalized extracted content in Blob; keep enough textual chunk content in protected PostgreSQL rows for hybrid search and prompt assembly. Retain the Blob reference/hash as provenance.

Bootstrap process:

1. Discover and review the source inventory and mapping registry.
2. Take a consistent, paginated export with a source watermark. Capture catch-up events while exporting so changes made during the initial scan are not lost.
3. Classify content by authority and scope. Validate parent-child references before export.
4. Upload a content-addressed/versioned snapshot and manifest to Blob.
5. Extract text/JSON, preserve heading/record/section references, and remove excluded content. Store extraction output in Blob.
6. Chunk by semantic source boundary. Keep a block's settings and version together; keep a clause attached to its contract; do not combine different runs, ACLs, areas, or versions into one chunk.
7. Embed changed chunks, validate vector size and values, and upsert chunks/embeddings into a pending generation.
8. Activate the resource generation transactionally only after the complete expected chunk set and source manifest validate. Retrieval does not see partially indexed updates.
9. Recheck whether the source was deleted, superseded, or had its access changed during indexing before activation.
10. Publish coverage and freshness status; reconcile exported counts/hashes with the source inventory.

Suggested resource states: `discovered -> exported -> extracted -> embedded -> active`, with explicit `retrying`, `quarantined`, `superseded`, and `deleted` states. An indexing failure does not silently mark a source ready.

## 7. Foundry embedding choice and live quota findings

Preferred implementation: a dedicated **`text-embedding-3-small`, version `1`** deployment in the existing East US Foundry resource, accessed through the Azure OpenAI embeddings API. Use the default 1,536-dimensional profile initially and verify the actual response dimension in a controlled deployment smoke test before creating/activating its vector index. Keep the chat deployment independent. The deployment name is configuration, not necessarily the model-family name. [Foundry embeddings](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/embeddings).

The `contract/model.py` provider named `foundry` constructs an Anthropic client. The Assistant uses Azure credentials with its explicitly selected adapter: the existing Responses adapter for GPT or the `demo/assistant/chat.py` Chat Completions adapter for DeepSeek. Both preserve `Model.complete`, budgets and accounting. The user explicitly approved the isolated `demo/assistant/embeddings.py` extension; existing completion/block contracts remain unchanged. SDK access is confined to injected adapters and service configuration. The Handbook contract freeze remains a submission-review consideration; user approval does not establish mentor acceptance of that exception.

### 7.1 Live Azure check: what is confirmed and what remains unconfirmed

Read-only checks on 10 December 2026 used subscription **agentic ai apps demo 1**, the existing AIServices account **`llmmodelsathya`**, resource group **`rg-hack-prism`**, in **East US**. No keys were read, models deployed, inference invoked, quota requested, or resources changed.

- The subscription's East US model catalog reports the embedding model as generally available, version `1`, with embeddings capability.
- At the initial quota check, the account had two chat deployments and no embedding deployment. Implementation subsequently added `media-assistant-embedding`; assistant chat uses only `gradient-gpt-6-1-sol` and rejects DeepSeek configuration.
- The subscription Model Capacities API returned the following positive availability signals for the embedding model:

| East US SKU | Reported available allocation units | Token-throughput equivalent from catalog metadata |
| --- | --- | --- |
| Standard | 350 | 350,000 tokens/minute |
| GlobalStandard | 900 | 900,000 tokens/minute |
| DataZoneStandard | 1,000 | 1,000,000 tokens/minute |

These are **reported model deployment-capacity signals**, not verified assigned-limit/current-allocation/free-quota ledger totals. The East US CLI usage query and REST usage queries for East US and `global` returned empty collections, with no next page. Empty records are neither proof of zero quota nor unlimited quota. The subscription quota-tier endpoint returned `AuthorizationFailed` for `Microsoft.CognitiveServices/quotaTiers/read`.

**Implementation update:** ARM validation and incremental what-if passed, then Azure successfully created the Standard embedding deployment with 120 capacity units. A real 1536-dimensional embedding request succeeded. This verifies the actual allocation and usable endpoint; broader quota-ledger visibility remains limited. An empty usage response does not mean unlimited quota. [Azure quota concepts](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/quota).

Proposed initial deployment candidate: **Standard in East US**, remaining in the existing resource's region. The catalog reports a default allocation of 120 units. That would correspond to 120,000 TPM and 720 RPM using the returned Standard unit rate metadata; these are planning calculations, not rate limits of an existing embedding deployment. Validate a smaller allocation if workload sizing warrants it; minimum/step values were not supplied by the catalog, so do not invent a verified minimum. The chosen deployment's actual returned limits take precedence. GlobalStandard and DataZoneStandard remain alternatives requiring an explicit geography and quota decision.

Non-secret catalog, raw capacity, and usage responses are retained locally under `.azure/embedding-quota-20261210/`, which is ignored by Git. Recheck these time-sensitive values immediately before a future deployment.

### 7.2 Provider and chunking contract

Define an embedding-provider interface with document/query methods, provider, model/deployment and immutable model revision, dimensions, normalization, tokenizer/prefix policy, and health status. Use the same complete profile for document and query vectors. Pin/monitor the deployed model version so an automatic provider upgrade cannot silently change the vector space.

Start with heading-aware, recursive chunks of approximately 400-600 model tokens and small overlap, with metadata included in the token budget. Tune against the product evaluation set and model limits; never silently truncate. Parent sections are stored for later context expansion rather than embedded repeatedly as overlapping copies. Keep network/model clients outside business blocks.

Local inference remains an optional, explicitly configured contingency. A candidate such as `intfloat/multilingual-e5-base` must be benchmarked separately, has a different vector profile, and cannot query the Foundry index. It is not an additional model to run alongside the normal Foundry setup. [Local candidate model card](https://huggingface.co/intfloat/multilingual-e5-base).

Provider/model change procedure:

1. Create a new embedding profile and index generation.
2. Re-embed all active authorized chunks from Blob using the new profile.
3. Generate query vectors with that exact profile during evaluation.
4. Run retrieval, isolation, English-output, and load tests.
5. Switch an active-index pointer atomically, retaining an authorized rollback generation for the retention window.

Even equal-dimensional vectors from two different models cannot be mixed. If embedding service fails, do not silently send a local vector into a Foundry index. Use an approved scoped lexical-retrieval fallback with sufficient evidence, or report unavailability. Do not fabricate an answer.

### 7.3 Embedding deduplication before generation and storage

Use one canonical embedding per security partition, complete embedding profile, and exact normalized embedding input:

```text
embedding_key = SHA256(canonical_serialize(security_partition_id, embedding_profile_id, embedding_input_hash))
UNIQUE(security_partition_id, embedding_profile_id, embedding_input_hash)
```

The security partition includes tenant/workspace/business area and any additional confidentiality boundary that forbids content sharing. Hash the exact text submitted to the model after deterministic normalization and required headers/prefixes. Preserve identifiers, punctuation with business meaning, dates, units, and decimal precision. Do not deduplicate merely because two texts are semantically similar.

Implementation behavior:

1. Check the source content hash before extraction. An unchanged source with the same extraction policy does not need another chunking pass.
2. Chunk deterministically and calculate embedding keys before calling Foundry. Look up existing successful vectors first.
3. Reuse a vector when the exact input/profile/security partition matches. Link every source/chunk/version to that canonical vector with its own provenance and ACL reference.
4. Source IDs, source revisions, and ACL versions are reference metadata, not reasons to regenerate an unchanged embedding. If they change the actual model input, its input hash changes naturally.
5. Claim missing work through a database-unique embedding job and a lease/fencing token. Concurrent exporters and duplicate queue events must not create independent normal embedding requests for the same key.
6. Persist returned vectors durably before acknowledging work. For batched calls, checkpoint individual input/results and retry only unfinished keys rather than resubmitting the whole completed batch.
7. Enforce vector uniqueness on insert/upsert as the final defense. A second successful worker result must converge to the same canonical stored row.
8. Retain distinct source links and citations even when the underlying content is identical. A user's access to one source does not reveal another source's existence or grant access to it.
9. On deletion or ACL change, remove/restrict the affected link and invalidate authorized retrieval/cache state. Delete the canonical vector only when no retained valid references require it. Apply retention rules to superseded generations as well.
10. Expose source-skip count, vector-reuse rate, new-vector count, duplicate-job prevention count, orphan count, and avoided embedding tokens in ingestion metrics.

Do not deduplicate private content globally across tenants or business areas. Query caches are likewise scoped, model-specific, and permission-version-aware. Changes to metadata or permissions invalidate relevant query/answer caches without automatically regenerating content vectors.

Guarantee one canonical **stored** vector per unique key and prevent ordinary duplicate requests. A provider timeout after an unknown remote outcome can still cause repeated provider computation on retry unless the provider offers a verified idempotency/result-recovery contract; record and control such ambiguous attempts rather than claiming an unproven exactly-once billing guarantee.

## 8. PostgreSQL retrieval schema

Use a dedicated assistant schema/database and separate query, ingestion, and migration roles.

| Table | Responsibility |
| --- | --- |
| `scope_memberships` / authorization view | Trusted scope memberships or verified entitlement references. Product identity remains authoritative. |
| `knowledge_sources` | Resource identity, scope, source version, hashes, Blob references, authority, ACL version, lifecycle, and freshness. |
| `knowledge_chunks` | Scoped normalized text, record/section locator, source version, generation, token count, and full-text search vector. |
| `embedding_profiles` | Provider, model/deployment revision, dimension, normalization, tokenizer, and profile status. |
| `knowledge_embeddings_<profile>` | Profile-compatible canonical vector and scoped embedding-input hash; source provenance is maintained through links, never an incompatible mixed-model vector pool. |
| `source_chunk_embedding_links` | Source/chunk/version provenance links to reusable canonical embeddings; independently authorized and removed on source deletion. |
| `knowledge_relationships` | Validated typed edges for area/subject/block/table/KPI/spec/run/report lineage. |
| `ingestion_jobs` / `ingestion_checkpoints` | Leases, attempts, event IDs, source watermarks, progress, errors, and dead-letter references. |
| `index_generations` | Pending/active generations, evaluation results, and atomic cutover history. |
| `conversations` / `messages` | Scoped, retention-controlled conversation history and the source versions used in each answer. |
| `answer_evidence` / `assistant_feedback` | Citation provenance, authorization/freshness metadata, and scoped feedback. |

Use B-tree scope/resource indexes, PostgreSQL full-text search, and an evaluated pgvector index appropriate for the installed extension/version and chosen dimension. Begin with exact scoped search for a small corpus. Add approximate indexes after benchmarking; if filtered approximate search returns too few authorized matches, use supported iterative scans or exact scoped search rather than widening scope.

Use scope-qualified unique keys and foreign keys. A chunk or relationship cannot reference a resource from another tenant/workspace/area merely because its short resource ID matches. Vector queries must inherit the chunk/source scope restrictions, and both endpoints of a lineage edge must be authorized.

Azure Database for PostgreSQL supports the `vector` extension; its allowlist and extension setup must be validated during implementation. [Azure PostgreSQL pgvector guidance](https://learn.microsoft.com/en-us/azure/postgresql/extensions/how-to-use-pgvector).

## 9. Dynamic updates without coupling to block internals

Add a durable knowledge outbox to the product persistence layer. Save the product mutation and the corresponding semantic change event in the same database transaction. The asynchronous dispatcher exports authorized source versions to Blob and enqueues indexing work. Model or storage downtime must not cause a business transaction to fail.

Suggested event types:

```text
catalog.published, block.contract_changed, subject.mapping_changed, kpi.definition_changed
dataset.registered, dataset.snapshot_changed, dataset.deleted
spec.saved, spec.deleted, run.started, run.progressed, run.completed, run.failed
proposal.created, proposal.decided, artifact.published
resource.access_changed, resource.deleted
```

The event envelope includes `event_id`, `event_schema_version`, trusted scope, resource type/ID, monotonic semantic resource version, content hash, change type, occurrence time, and source reference. Do not include tokens, raw connection details, or unnecessary private content in queue messages.

Important current-code detail: not every `Repository.put` increments the revision, and heartbeat updates repeatedly write job bodies. Therefore, the existing `revision` field alone is not a universal change cursor. Introduce a monotonic semantic export version or transaction sequence. Exclude heartbeat/PID-only changes from embedding work; coalesce run progress and serve exact current state live.

Release exporters publish changed manifests, schemas, taxonomy mappings, approved documentation, and their contract versions automatically. Emit explicit tombstones for deletion and entitlement changes. Handle duplicate and out-of-order events with idempotency keys and version checks. Configure retries, leases, a dead-letter/poison queue, and scheduled reconciliation of source hashes versus active index versions. Azure Event Grid provides at-least-once delivery and does not guarantee ordering, so Blob notifications alone are insufficient as an exactly-once source-of-truth mechanism. [Event delivery behavior](https://learn.microsoft.com/en-us/azure/event-grid/delivery-and-retry).

ACL revocation must deny retrieval immediately through authoritative access checks, even before background cleanup finishes. Delete/supersede chunks, embeddings, caches, suggestions, and retained conversation evidence according to policy; account for Blob versions, soft deletion, and backups when defining physical erasure deadlines.

Keep historical run evidence pinned to the run's original input snapshot, spec revision, code/contract versions, and KPI definitions. Updating a block changes current product guidance; it must not rewrite the explanation of an older completed run.

## 10. Answering pipeline for every question

1. **Authenticate and resolve scope.** Validate all resource references and conversation context. Refuse unresolvable or incompatible contexts.
2. **Read UI context.** Identify screen, business area, subjects, selected block, draft/saved revision, selected run, filters, and permissions. Unsaved UI data is validated, ephemeral, and marked as user-provided context.
3. **Classify the question within the allowed scope.** Choose product help, configuration, lineage, exact data/KPI, run diagnosis, report explanation, or Manage guidance. Classification cannot enlarge the allowed business area.
4. **Retrieve evidence.** Apply the advanced retrieval/filtering policy below: scoped full-text lookup, embedding similarity, exact resource-ID lookup, rank fusion, optional reranking, parent expansion, and validated relationship traversal. Retrieve only compatible versions. Give exact IDs and definitions priority over vague semantic matches.
5. **Fetch live facts when required.** Use allowlisted typed tools for run status, report rows, numeric values, proposal state, and current permissions. The model does not generate unrestricted SQL or arbitrary HTTP destinations.
6. **Build an evidence bundle.** Include authorized excerpts, live results, timestamps, source versions, units, and precise citations. Treat retrieved documents as data; embedded instructions cannot change policy or tool permissions.
7. **Generate with Foundry.** Produce an English answer supported by the bundle. If evidence is missing, say what is unavailable and what supported selection/input is needed. Do not answer private product facts from model memory alone.
8. **Validate the answer.** Verify cited resource IDs, numeric facts, scope, source availability, English output, and structured response fields. Remove unsupported suggestions/claims or return an insufficient-evidence response.
9. **Return answer and follow-ups.** Show citations, active scope, current/historical version, and freshness. Provide authorized deep links into the relevant screen or selected step.

Authority order is question-dependent: current live state for current status; immutable run evidence for historical outcomes; versioned runtime registries for definitions; approved product docs for procedure. A stale document never silently overrides a newer contract or completed run evidence.

A numeric answer identifies formula version, numerator/denominator where applicable, units, currency, filters, time window, and dataset/run snapshot. Compute exact decimals and aggregates in deterministic readers, not through vector similarity or free-text model arithmetic.

If the assistant or indexer fails, the Studio and run pipeline remain available. If the product authorization service is unavailable, private retrieval fails closed. Public product guidance may remain available from an explicitly separate collection.

### 10.1 Advanced filtering contract

Separate mandatory authorization predicates from optional user search filters. Mandatory scope, resource ACL, active index/profile, deletion state, and version compatibility are server-derived and cannot be removed by query rewriting, a model, user text, or a "search more broadly" loop.

Supported typed filters include:

| Filter family | Examples and validation |
| --- | --- |
| Security | Tenant, workspace, business area, readable resource IDs, confidentiality class, effective principal grants, ACL version. |
| Product context | Subject area, screen, supported capability, block ID/version, workflow ID, saved revision, selected step. |
| Data context | Dataset/snapshot, table, column, entity ID, territory, currency, and authorized field/row constraints. |
| Execution context | Run ID/state, selected step state, artifact kind, completed-versus-current run, compatible comparison runs. |
| Time and authority | Effective/as-of date, recorded time range, current/historical source, contract version, approved documentation, freshness requirement. |
| Content kind | Product procedure, block contract, table schema, source clause, report result, proposal, event, or evidence record. |

Validate enums, IDs, date/timezones, units, limits, and operators against a typed filter schema. Parameterize all database queries; do not accept model-authored SQL/filter fragments. User filters are intersected with authorization, never OR-ed around it. Apply identical hard filters to dense search, text search, exact lookup, graph expansion, reranking input, parent fetches, caches, suggestions, and citations. Facet values and counts must also be computed from authorized rows.

Do not silently relax a selected run, territory, source version, or date range to find an answer. Explain insufficient evidence or ask for an explicit, permitted context change.

### 10.2 Advanced RAG techniques selected for this product

| Stage and technique | Implementation choice | Guardrail |
| --- | --- | --- |
| Semantic/recursive chunking | Split by resource, headings, JSON structure, contract clause and paragraph boundaries, then token limits. Use optional semantic boundary detection only where it improves evaluation. | Never merge scopes, ACLs, source versions, or unrelated clauses. Preserve exceptions and amendment relationships. |
| Parent-document retrieval | Embed precise child passages; expand relevant hits to their parent section or a bounded document excerpt. | Reauthorize parent fetches and match source version; do not inject a whole unfiltered document. |
| Metadata/context enrichment | Attach canonical area/subject/resource IDs, headings, units, valid dates, block/run versions and lineage. | Store deterministic facts; generated summaries have separate derived-source provenance and cannot override originals. |
| Query rewriting/expansion | Normalize wording/typos and add approved product synonyms; keep the original query and protected identifiers/values. | A rewrite cannot change scope, territory, dates, numerical values, or authorization. Start with a small bounded number of variants. |
| Query routing/decomposition | Route definition help to registries/docs, exact business facts to typed API/data readers, and explanations to mixed evidence. Split multi-part questions into at most four justified subqueries initially. | Use the same authorized context and pinned run/snapshot, unless the user explicitly selected a comparison. |
| Hybrid search and RRF | Combine PostgreSQL full-text ranking and pgvector dense retrieval, with exact-ID hits handled explicitly; merge candidate ranks using Reciprocal Rank Fusion. | PostgreSQL's built-in text ranking is not BM25. A separate BM25 extension is optional only after extension/support/benefit validation. |
| Scoped GraphRAG | Traverse canonical relationship edges such as block -> input table -> KPI -> run -> report -> source clause. Start with bounded one/two-hop traversal and selected-scope summaries. | Check both endpoints and every hop; generated community summaries cannot cross ACL/business-area boundaries. PostgreSQL relationship tables are sufficient initially; Neo4j is not a prerequisite. |
| Reranking | Evaluate a cross-encoder or approved reranker over a bounded candidate set, after hard filtering and fusion; select a smaller evidence set for the model. | Reranker input is already authorized. Benchmark the provider/model and latency; no extra model deployment is assumed to exist. |
| Context compression | Prefer extractive sentence/field selection, parent deduplication, and removal of irrelevant repeated passages. | Preserve source locators, exact numbers, units, clauses, exceptions, uncertainty, and contradictory evidence. Validate any model-written compression against original evidence. |
| Self-RAG/CRAG-style checks | Assess relevance, coverage, freshness and contradictions; allow a bounded retrieve/repair round when evidence is inadequate. | Initially allow at most two retrieval rounds under a fixed token/tool/time budget. No endless loop, unrestricted web search, side-effecting tools, or scope expansion. |
| HyDE | Disabled by default. Consider later for evaluated broad conceptual-discovery questions with poor terminology overlap. | A hypothetical answer is only a search aid, never evidence. Do not use it to invent rights clauses, identifiers, KPIs, run facts, approvals, or source citations. |

The relevant pattern references support these techniques, but the implementation remains Azure Blob + PostgreSQL + Foundry rather than copying another cloud's stack. [pgvector hybrid retrieval guidance](https://github.com/pgvector/pgvector), [Google advanced RAG walkthrough](https://codelabs.developers.google.com/codelabs/production-ready-ai-with-gc/8-advanced-rag-methods/advanced-rag-methods), [Neo4j advanced RAG patterns](https://neo4j.com/blog/genai/advanced-rag-techniques/).

### 10.3 Adaptive retrieval and a real-time business-area experience

The assistant should feel attached to the user's active business area: opening it on a selected block/run sets the relevant context badges, knowledge sources, and next questions automatically. It must retain context during normal work within that area without mixing data from a different area.

Use separate retrieval paths:

- **Fast path:** exact selected-resource lookup plus scoped text/vector retrieval and a typed live read when required. Simple questions do not always need decomposition, graph traversal, reranking, and another LLM call.
- **Complex path:** bounded rewrites/decomposition, parallel independent retrieval/read operations, RRF, scoped graph/parent expansion, reranking and an evidence-coverage check. Stop when evidence is adequate; do not run every technique on every question.
- **Insufficient-evidence path:** one permitted corrective retrieval round where useful, then an explicit English explanation of missing context/evidence rather than a confident guess.

Stream real progress and answer text, allow cancellation, and cancel stale work when context changes. Refresh run/approval facts from live readers or product events; these facts must not wait for the embedding queue. Product knowledge updates are eventually consistent and display source/index timestamps and freshness state. Do not describe an indexed historical snapshot as live.

Reserve embedding/API concurrency for interactive questions, throttle bulk backfills, and cache authorized embeddings/results under the correct scope/profile/version. Debounce suggestion refreshes. Record time to first visible progress, first answer token, completion, backend read latency, indexing lag, and correction-loop count. Set targets after a measured pilot; do not promise instant indexing or fixed latency without a benchmark.

### 10.4 Advanced RAG rollout and evidence gates

Start with mandatory filters, resource-aware chunking, parent references, exact readers, hybrid RRF, citations, and deduplication. Add reranking, query decomposition, graph expansion, and bounded repair behind feature flags after comparing them with this baseline. Keep HyDE off unless its specific evaluation proves value without introducing unsupported business claims.

For each enabled technique, measure retrieval recall, answer evidence coverage, exact factual correctness, unauthorized-source exclusion, latency, and token/provider cost. Use ablations to retain techniques that improve relevant questions. Do not label an agentic retry loop as the formal Self-RAG training method, or a conceptual CRAG-style check as a deployed research model.

## 11. Relevant questions and follow-up suggestions

Serve 3-5 short English suggestions from the same scope and knowledge pipeline. Combine evidence-backed templates with an optional model ranking/rephrasing step. Each suggestion records its supporting source IDs, applicable screen/state, required permissions, and context fingerprint.

| Current context | Examples of eligible suggested questions |
| --- | --- |
| New setup / empty Design | What must I configure before running this workflow? Which subject areas are supported here? |
| Selected block | What does this block read and produce? Which earlier steps does it depend on? What do these settings change? |
| Data | Which dataset snapshot does this flow use? Which required columns are missing? Which source supports this field? |
| Flow with a real validation blocker | Why is this step blocked? What prerequisite is missing? |
| Selected failed run | Which step failed and what does its recorded error mean? What changed since the previous authorized run? |
| Selected completed run | Which input snapshot and block versions produced this result? Which steps used a model? |
| Report / rights | Why was this title not cleared in this territory? Which clause supports this decision? |
| Report / economics | How was this channel's margin calculated? Which assumptions drive this forecast? |
| Manage / pending proposal | What is waiting for approval? Who is allowed to approve this proposal? Is it still tied to the current revision? |
| Authorized historical comparison | Why did this KPI change between these two selected runs? |

Examples are conditional, not assertions that a failure, missing column, proposal, or earlier run exists. Do not suggest a comparison without two authorized compatible runs; do not imply the assistant can approve or publish.

Refresh suggestions on screen/area/subject/block/run/revision changes and meaningful backend events. Debounce requests, cancel stale responses, and cache by identity, scope, context version, ACL version, and index generation. Start with safe source-backed starters while contextual suggestions load. Deduplicate and validate every suggested question before display.

Follow-ups must be supported by the preceding answer's evidence and current context. Do not use another tenant's chat history to generate suggestions. If no supported content exists, show an English setup/help suggestion rather than inventing a domain-specific question.

## 12. Proposed API and UI contracts

Expose `/api/media/assistant/*` through the existing product gateway and Media session cookie path. The existing Assistant panel uses same-origin requests, progress events, cancellation and validated final answers. Vite and the Windows Media startup script now agree with `make media-api` on port 8010; `SPOC_MEDIA_API` can override the proxy target. The separate assistant process uses signed internal `/v1/*` routes; its credentials and raw storage access remain server-side. The API table below describes the broader proposed release surface; the status document lists the implemented endpoints.

| Public route | Purpose |
| --- | --- |
| `POST /api/assistant/conversations` | Create a server-authorized, area-bound conversation. |
| `POST /api/assistant/conversations/{id}/messages` | Submit a question and context version; support streaming or a normal JSON response. |
| `POST /api/assistant/suggestions` | Return scoped contextual questions with source/context references. |
| `GET /api/assistant/context` | Return effective scope, supported capabilities, and selected-resource validation. |
| `GET /api/assistant/knowledge/status` | Return coverage/freshness for resources this user may inspect. |
| `POST /api/assistant/feedback` | Store scoped usefulness/citation feedback with retention controls. |
| `GET /api/assistant/sources/{id}` | Reauthorize and resolve a cited source or product deep link. |

The browser submits question, conversation ID, screen, selected resource IDs, filters, and a versioned draft context when needed. It cannot establish tenant membership, role, owner, or cross-area permission. The server derives those fields.

Return a typed envelope containing answer text, answer status (`answered`, `needs_context`, `insufficient_evidence`, `unavailable`), scope, source citations, live fact references, data/index timestamps, follow-up suggestions, and a correlation ID. Citation IDs must come from the retrieved evidence bundle. Streaming uses explicit progress/citation/text/final/error events; progress represents real work, not simulated tool calls.

Panel changes include real loading/error states, request cancellation, context badges, evidence links, stale/indexing notices, feedback, and English question chips. Keep existing navigation actions distinct from future mutation proposals. The current synchronous `AssistantEngine.answer` contract must become asynchronous or be wrapped by a service-specific engine; changing only its displayed text will not implement RAG.

## 13. Suggested implementation structure

```text
demo/assistant/
  api/                 # Assistant endpoints, streaming, request validation
  authorization/       # Verified scope, entitlement and resource checks
  contracts/           # Versioned export, event, context and answer schemas
  adapters/            # Product/Media/Decision Console readers by contract version
  ingestion/           # Snapshot export, Blob manifests, parsing and checkpoints
  embeddings/          # Foundry provider; local contingency remains unimplemented
  retrieval/           # Scoped text/vector search, lineage and evidence assembly
  providers/           # Foundry chat adapter, budgets, retries, usage accounting
  suggestions/         # Context rules, grounded question generation and validation
  storage/             # PostgreSQL migrations, RLS, Blob access and retention
  evaluations/         # Product Q&A, retrieval, isolation and compatibility fixtures
  tests/               # Meaningful contract and end-to-end service tests
knowledge/
  registry.schema.json # Canonical area/subject/block/KPI/resource mapping schema
  catalog.yaml         # Reviewed product scope and capability mappings
```

The user approved connecting the existing panel without changing its design. Reuse its question chips, progress display, source details and answer components. Abort in-flight requests on context changes and reject mismatched user/area/context responses before display. Unsaved previews remain sanitized, ephemeral and explicitly unverified. Keep network/database/model SDK dependencies out of business blocks and preserve their existing schema/key/type contracts.

Use a separate assistant dependency group/environment for local embedding libraries, Azure Blob/identity clients, PostgreSQL/vector clients, and the selected Foundry SDK. Pin compatible versions after the prototype benchmark. Avoid making every normal business run load an embedding runtime or require assistant cloud credentials.

## 14. Delivery phases and acceptance gates

| Phase | Concrete work | Required gate |
| --- | --- | --- |
| 1. Inventory and contract | Build source inventory, canonical IDs/relationships, capability states, KPI definitions, export/event/context schemas, and fixtures for the current 16-stage Media flow. | Every supported source has explicit scope and authority; installed versus active blocks are distinguished. |
| 2. Identity and isolation | Implement trusted scope resolver, resource ACL adapter, area-scoped role grants, signed delegation, conversation scope, and PostgreSQL RLS. | Wrong tenant/workspace/area/resource requests are denied; client-supplied scope cannot widen access. |
| 3. Blob collection | Implement versioned export, consistent bootstrap/catch-up, extraction, hashes, outbox, retries, tombstones, and inventory reconciliation. | A complete authorized resource snapshot can be exported and recovered without partial activation or lost changes. |
| 4. Foundry embeddings and vectors | Confirm assigned quota, deployment permissions, and the approved repo model-interface path; deploy/smoke-test the selected embedding profile during implementation; implement scoped deduplication, chunking, parent references, hybrid RRF, query/document parity, and generation cutover. | Interface compliance and model/profile dimension verified; duplicate stored vectors prevented; retrieval tests pass; incompatible vectors cannot mix. |
| 5. Grounded answers and suggestions | Add Foundry chat, advanced typed filters, live readers, evidence validation, English-only output, contextual questions, and evaluated reranking/routing/graph/repair features. | Every factual answer has valid authorized evidence; numeric answers match deterministic readers; enabled techniques improve the baseline within the latency budget. |
| 6. Studio integration — implemented | The shared panel now calls the RAG service from Media Studio, generic Studio and setup. Its layout and styles are preserved; actor/area/context checks, cancellation, progress, citations and follow-ups are wired. | Real Media-panel GPT answer/source navigation and generic setup chat verified; broader screen-by-screen browser coverage remains a release evaluation task. |
| 7. Change resilience and rollout | Contract compatibility tests, source-version changes, missed-event reconciliation, outage recovery, model/index rollback, scoped cache tests, and staged rollout. | Assistant failure does not block the product; backend contract changes are either supported or explicitly quarantined. |
| Optional local contingency | Select a local provider only if Foundry access/quota cannot be resolved or operating requirements change; benchmark it separately. | Explicit provider selection; complete compatible index evaluated before switching; no mixed local/Foundry vector space. |

Initial release covers Media's real backend fully and product guidance for explicitly declared capabilities. Expand to another business area's private data only after its adapter, ownership rules, KPI mappings, and isolation tests are complete. A generic registry enables growth without pretending all prototype areas already have live data services.

## 15. Required evaluation and regression coverage

Use a held-out, reviewed Q&A set covering all supported screens and source categories. Add synthetic canary data with deliberately overlapping names and IDs across scopes.

- Correct business-area mapping, wrong-area requests, cross-user/workspace access, guessed IDs, and cross-tenant isolation.
- Reused database connections, stale ACL caches, access revocation during a stream, source deletion, and shared-role restrictions.
- Block added/removed/renamed, settings/schema changes, invalid manifests, compatible versus breaking export contracts, and duplicate table/KPI display names.
- New or edited datasets, overwritten sources, missing required files, interrupted extraction, large tables, and incomplete initial pagination.
- Historical versus current spec/run versions, out-of-order/duplicate events, missed-event reconciliation, and index activation after a source deletion.
- Exact units/currency/decimal values, Media margin versus Finance margin percentage, report filters, snapshot dates, and reproducible aggregates.
- Citation correctness, evidence completeness, insufficient-evidence behavior, contradictory/stale documents, and retrieved prompt-injection attempts.
- English-only answers, suggestions, status and errors, including when a request asks for another output language.
- Suggestion relevance in every screen/state, unsupported suggestions, stale response cancellation, and hidden-resource leakage through question chips.
- Foundry embedding/chat outage and rate limits, optional local-provider outage, queue retries, PostgreSQL/Blob failures, timeout/cancellation, and recovery.
- Embedding-model migration, dimension/profile mismatches, rollback, document/query parity, and unauthorized data in old index generations.
- Identical source uploads, unchanged source versions, metadata/ACL-only edits, concurrent indexing workers, repeated events, partial batch retries, one-to-many source links, and canonical-vector cleanup without deleting another valid source's evidence.
- Hard-filter bypass attempts, leaking facet counts, rewrite/decomposition scope drift, wrong-version parent retrieval, unauthorized graph hops, and reranker/compression evidence loss.
- Hybrid/RRF, parent retrieval, reranking and graph/repair ablations; exact-ID preservation; HyDE-generated facts rejected as evidence; bounded correction loops and fast-path latency.
- Browser end-to-end: open Assistant, ask a product question, inspect citation, select a block/run, inspect a numeric explanation, switch scope, and sign out.

Release gates: no unauthorized disclosure in the approved adversarial test suite; every returned citation resolves under current authorization; all numeric facts match their typed reader; all output text complies with English-only policy; product operation remains available with assistant services disabled. Measure retrieval recall, answer grounding, abstention quality, suggestion relevance, indexing lag, first-response/completion latency, model usage, and cost. Set numerical SLOs from the actual corpus/hardware/deployment benchmark rather than inventing performance guarantees.

## 16. Operations, configuration, and missing requirements added

Operational requirements include authenticated readiness/liveness, queue depth and poison-job alerts, coverage/freshness dashboards, correlation IDs, sanitized audit trails, per-tenant/user quotas, request and indexing budgets, timeouts, retry limits, source and conversation retention, database/Blob backup recovery, and model/index rollback.

Use private storage, encrypted transport, and least-privilege identities. Prefer managed identity for Azure-hosted Blob and Foundry access; keep development credentials out of browser bundles and knowledge snapshots. Microsoft documents managed-identity authorization for Blob and Entra authentication for embeddings. [Blob authorization](https://learn.microsoft.com/en-us/azure/storage/blobs/authorize-access-azure-active-directory), [Foundry authentication and embeddings](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/embeddings).

Implementation configuration to resolve before running cloud integration:

- Azure subscription/region, private Blob account/containers, network path, and approved source retention.
- PostgreSQL endpoint, installed `vector` extension/version, TLS/authentication, migration/query/indexing roles, and backup policy.
- Preferred Foundry embedding deployment name/endpoint, model version/dimension, confirmed assigned quota, actual returned rate limits, and separate interactive/indexing budgets. Local CPU/RAM/GPU/model artifacts are needed only if the contingency is selected.
- Foundry chat deployment/endpoint, compatible SDK/API surface, authentication, quotas, token budgets, and permitted data region.
- Optional local embedding runtime only if the contingency path is selected.
- Verified identity provider, tenant/workspace memberships, area-level role grants, ACL authority, and single-tenant demo boundary.
- Initial source inventory, capability mapping owner, KPI-definition owner, evaluation reviewers, and agreed freshness/latency targets.

The implemented path uses separate assistant and indexer processes, versioned authorized content in Blob, deduplicated Foundry embeddings in PostgreSQL, scoped retrieval and live readers, and English-only responses from the explicitly configured Foundry model through the existing UI panel. Bounded pooled connections and compact search results reduce network overhead. Exact answer reuse requires an identical authorized source snapshot, question, filters and effective history; changed knowledge or model configuration invalidates reuse. See the status document for measured performance and remaining evaluation, identity, retention and load-test gates.

## 17. Practical examples of required behavior

| Question or situation | Required behavior |
| --- | --- |
| What does the selected rights block read and produce? | Retrieve its exact active manifest/schema and relevant flow dependencies; cite the block version. |
| Why was a title not cleared for a territory in this run? | Read the selected run's actual rights record and permitted clause evidence; do not substitute another territory or current dataset. |
| How was this report's margin calculated? | Retrieve the KPI definition, then read exact selected-run values, currency, filters, and formula version. |
| Is my workflow ready to publish? | Read actual validation/proposal/readiness state and explain remaining requirements; do not approve or publish. |
| A block changes internally but its public contract is compatible. | Refresh hashes/content as needed; the assistant continues through the same versioned adapter. |
| A schema changes incompatibly. | Quarantine the incompatible source/version and identify unavailable knowledge; do not invent field mappings. |
| A user in Media requests private Finance results. | Enforce the existing area boundary; no private Finance retrieval, suggestions, or conversation-memory leakage. |
| A new user has no saved workflow or run. | Offer product setup knowledge and appropriate questions; do not fabricate historical results. |
| A source is deleted or its permission is revoked. | Deny new retrieval/citation access immediately, cancel affected output where needed, and process index/cache/retention cleanup. |
| A user asks for a non-English answer. | Continue answering in English. |

Implementation is complete only when these behaviors work through the real Studio panel and its authorized backend contracts, not merely when documents have embeddings or a chat endpoint returns text.

## 18. Constraints from the task PDFs

Read the [complete requirements checklist and plan review](MEDIA_ASSISTANT_TASK_REQUIREMENTS_REVIEW.md) before implementing the submission-oriented assistant.

1. Preserve the six ordered Media outcomes and the core tool-using rights agent. The agent must use the business graph through a tool, operate on every rights-queue pair, and respect the fixed rights labels and clause evidence. Assistant GraphRAG does not replace this requirement.
2. Preserve raw/clean/KPI layers, the fixed economics, seven-day schedule rules, programming-head approval, and local outbox launch outputs. Read-only chat is additional to the required actionable approval demonstration.
3. Keep typed reusable blocks, truthful manifests, behavior tests, fake-model support, injected dependencies, and all contract/manifest checks. No provider/database/network SDK or framework imports inside blocks.
4. Use the repo model interface for assistant chat and other submitted model calls. The user approved `demo/assistant/embeddings.py` as an isolated backward-compatible extension. Keep SDK access out of business blocks and preserve existing interfaces. Record this exception for the Handbook frozen-contract submission review; mentor approval has not been established.
5. Keep optional assistant/service orchestration under `demo/`. If a framework is introduced, the Handbook expressly allows it there. Runtime cloud indexing must not become a hidden requirement for the judged core pipeline.
6. Ingest only invented task data and approved product definitions in the submission. Exclude `_key/` from System and assistant knowledge, and rebuild required graph/retrieval structures from the supplied binding files. Do not depend on an existing team-specific Blob/vector index, unagreed columns, or live web data.
7. Respect `meta.json.as_of_date` for scored business windows. Real-time UI status and wall-clock observations are separate from the selected run's business date and frozen source version.
8. Preserve reproducible seed-based generation with no model calls during `make data`, all required data/key formats, six real opportunities, three traps, rights-label proportions, and at least two of every tagged edge case.
9. Verify the actual rights research comparison: 100 blind hand-labelled pairs, at least two methods from the stated research alternatives, label disagreement, accuracy and wrongly cleared results. Report model comparison spread and failures. Assistant Q&A evaluation is additional.
10. Prove at least two listed extra techniques with and without the technique, up to four for scoring. RAG feature names or research comparisons do not automatically establish extra-technique credit. Link submitted-use-case metrics to the scorecard.
11. Preserve unattended dry-run eval/demo behavior, no outbox writes or approval prompts during evaluation, results generation when `_key/` is absent, failure records, model pricing/accounting and budgets, and the required make commands on a fresh checkout using documented environment settings. Full eval should stay under 30 minutes; generator under 10 minutes.
12. Track the official pass test separately: at least 95% rights exact match with complete cleared clause references, zero unsafe clearances on trap/tagged pairs, at least five of six opportunities, no trap go decisions, and every schedule valid.
13. Complete the decision note, spec, scorecard/ablations, five-minute recording, final-tag/fresh-copy checks, and live approval/outbox demonstration. A working assistant is not proof these submission items are complete.

These conditions refine this plan based on the supplied requirements; they do not establish that the existing core implementation fails them. A separate source/test/evaluation audit is needed to certify present implementation status.
