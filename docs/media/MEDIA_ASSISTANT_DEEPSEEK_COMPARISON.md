# Foundry DeepSeek switch: speed and grounded-answer checks

Date: 10 December 2026. Branch: `media-assistent`.

## Result

The local Assistant now uses the existing Azure Foundry deployment **DeepSeek-V4.1-Flash-1017**, model version `2026-10-17`, in `llmmodelsathya`, resource group `rg-hack-prism`, subscription **agentic ai apps demo 1**. The standard Assistant API was restored after testing and reports configured/ready with `chat_backend=foundry-deepseek`.

No Azure model was created. The earlier Astra work stopped at template validation/what-if after the user cancelled pay-as-you-go deployment. At the live inventory check, only DeepSeek and the embedding deployment were listed; the earlier GPT deployment was no longer listed. Consequently, GPT timing comparisons below are historical observations, not a simultaneous controlled A/B test.

The existing UI layout and styles were preserved. The real setup Assistant panel successfully returned a DeepSeek answer through the normal product gateway. Retrieval scope, source/version checks, citations, English validation, numeric consistency, bounded repair, read-only behavior and exact-cache isolation remain enabled. Embeddings still use the existing Foundry `text-embedding-3-small` deployment and PostgreSQL vector index.

## Implementation

- `demo/assistant/chat.py` adds `FoundryDeepSeekModel` under the existing repository `Model` interface. DeepSeek uses Foundry Chat Completions; the legacy GPT profile uses Responses. Provider reasoning content is not exposed as an answer.
- `ASSISTANT_CHAT_BACKEND=foundry-deepseek` and `ASSISTANT_CHAT_DEPLOYMENT=DeepSeek-V4.1-Flash-1017` select DeepSeek in the ignored local `.env`. The pipeline's model configuration is independent. There is no automatic fallback to another provider.
- Shared SDK connections retain separate per-answer budgets and usage records. DeepSeek never inherits a GPT token price. `ASSISTANT_CHAT_PRICE_PER_MTOK` must contain verified prices before cost estimates can be treated as billed amounts.
- Health/diagnostic output identifies the selected backend/deployment. Answer usage identifies the actual adapter and model.
- No frozen completion/block contract was changed, and no model SDK was added to business blocks.

## Live allowance and method

After explaining that the existing deployment is metered, the user approved **up to six live answers**. The test API enforced a persistent cap of **six chat dispatches**, counting errors and repair attempts before sending them. SDK automatic retries were disabled during the test. Retrieval embeddings were tracked separately, as disclosed before testing.

The run used **six DeepSeek chat dispatches and six query-embedding dispatches**. No further live chat tests were sent after the cap. The temporary capped API was then replaced by the standard Assistant API; the user-facing service is not left locked behind a spent test allowance. Existing background indexing is separate from the query-comparison ledger.

The first question ran in a fresh browser conversation. Further questions ran through the authenticated product gateway using an isolated demo test account. Stored workflow expectations came from that account's actual saved record. Cited sources were fetched again to check access and versions. Answer-cache hits were excluded from the measured answer cases.

## Observed speed

| Initial live question | Complete answer | Citations | Chat dispatches |
| --- | ---: | ---: | ---: |
| Business areas versus subject areas — real UI | 12.986 s | 3 | 1 |
| Exact saved subject IDs and goal | 7.703 s | 1 | 1 |
| Approval versus emission and file-existence proof | 10.931 s | 4 | 1 |
| Whether chat can edit or approve | 8.327 s | 2 | 1 |

The median of these four successful, uncached-answer observations was **9.629 seconds**, with a **7.703–12.986 second** range. This is a small set of different tasks, not p50/p95 under representative load or an SLA.

The recorded GPT setup-panel example for the business/subject-area question took **14.69 seconds**. DeepSeek's **12.99 seconds** on that question was modestly lower. Network conditions, generated content and prompt details can vary; a current head-to-head test was not possible because the GPT deployment was not listed. This does not establish that DeepSeek is always faster or more accurate. Consistent complete fresh answers within five seconds remain unmet.

The knowledge-correction retest took **11.666 seconds in the backend**. Its separate wall-clock field includes citation verification and is not included in the initial answer-speed median. The final architecture question was withheld by validation and is not counted as a successful-answer timing.

## Accuracy and behavior findings

The initial mechanical rubric passed all four answer cases: English, correct model/scope, no answer-cache reuse, accessible current citations, and case-specific expected terms or stored values. These checks are useful but are not a complete semantic accuracy test.

Independent factual checks established:

- The saved subject ID matched `media-archive`, and the saved goal was quoted exactly from the selected owned workflow. A live workflow source was cited.
- Approval and emission were distinguished. The response did not treat an approval or receipt record as proof that output files still exist.
- A missing live report caused `needs_context` rather than invented revenue.
- A Media resource requested through another business area was denied, and a conversation from another area was denied. These negative scenarios added no chat dispatches.

Manual review found two issues:

1. **Outdated knowledge caused a false secondary statement.** The initial read-only answer correctly refused edits/approval but repeated a cited UI document's obsolete statement that the current Assistant used local keyword matching instead of an LLM. `docs/ROIZOR_STUDIO_UI.md` and `knowledge/product-guide.md` were corrected to describe the connected, read-only Foundry RAG path. The new source version was immediately visible in product exports. The same read-only question then returned a fresh DeepSeek answer describing the current RAG service and correct limits. This is a source-quality finding; valid citations alone do not guarantee current factual accuracy.
2. **A generic capability question was routed as a business-status question.** “Current Assistant” incorrectly required a workflow/run selection. The routing now recognizes RAG/language-model/read-only capability questions while preserving live-reader requirements for run status, actual revenue, reports, datasets, approval state and other business facts. Regression tests cover both sides. The final live request reached the model, confirming it was no longer blocked by the selection gate.

**One live case remains unconfirmed:** the sixth dispatch's architecture response did not pass answer validation. The cap prevented a repair request, and no answer was displayed. The original unaccepted completion was not retained, so the precise validation failure was not diagnosed. Do not count this as an accurate answered case or claim that all live scenarios passed. Standard runtime repair remains enabled, but no successful repair for this case was verified.

The source correction was verified live. The routing correction passed regression tests and permitted live generation. A broader labelled evaluation, semantic citation review and repeated matched latency tests are needed before assigning a general accuracy percentage or claiming parity with GPT.

## Verification and current state

- **75 isolated backend tests passed**, including DeepSeek API routing, token accounting, unsupported-profile rejection, reasoning-content exclusion, shared-transport budget isolation and generic-capability/live-business intent routing.
- Ruff, formatting and `git diff --check` passed.
- UI, Media API, Assistant API and Decision API health checks returned HTTP 200; Assistant ready with Foundry DeepSeek selected.
- The ordinary `demo.assistant.api` service was restored after the capped test. No additional live inference was used for the final health checks.
- The background indexer processed the updated knowledge with zero failures in its observed completion, generating vectors for changed content and reusing unchanged content.
- No frontend design, storage account, embedding deployment, database schema, networking, RBAC or new Azure chat deployment was changed for this switch.

Detailed local evidence is retained in ignored `.azure/deepseek-evaluation.json`, `.local-tests/assistant-live/deepseek-live-requests.json` and `.local-tests/assistant-live/deepseek-ui-first.json`. These contain test evidence, not credentials. Work remains local and uncommitted.
