# Assistant browser fixes — completed 11 December 2026

The requested fix plan is implemented in the current working tree. Existing uncommitted work was preserved. No commit, push, remote deployment, business workflow execution, saved business-record edit, approval, publication or paid infrastructure creation was performed.

## Changes and acceptance

| Audit finding | Implemented behavior | Validation |
| --- | --- | --- |
| Selected-step retrieval misses a published block contract; invented block identifier accepted | A fresh selected block contract is placed first in the bounded evidence budget. Its structured manifest preserves declared inputs, outputs, data needs, approval and writes. Answers using an absent compound block identifier are rejected and given the existing bounded repair attempt. Citation excerpts now match the evidence actually shown to generation. | Two new key-free backend regressions; real UI selected contracts question now correctly gives no upstream arguments, all five outputs, and document/raw-table reads. |
| Grouped citations retain only the last excerpt | Group by source/version using independent sets of labels and supporting passages; preserve all distinct excerpts without duplicates or merging versions. | Frontend unit test plus controlled browser response containing two real passages from the authorized contract: both passages and both labels remain visible. |
| No accessible full source | An authenticated same-origin source link expands the complete source inside the panel, with loading/error states and abort on unmount. It can be hidden again. External/unsafe URLs are not made navigable. | Actual authorized reader returns 200. Browser opens full contract inline, verifies declared outputs, remains on the workflow page and hides it again. Initial popup-based approach was replaced; final behavior does not depend on popups. |
| Template graph and Assistant business context disagree | Loading a template selects its area, kind, title, subject and draft values together. Reset readiness to draft. Undo/redo restores the template context alongside the graph. General Studio Data now sends screen=data. Conversation identity additionally distinguishes saved workflow or draft title. | Actual browser Marketing -> Weekly gross margin report changes to Finance/Analytics/margin-sales. Undo restores Marketing/Decision; redo restores Finance. Assistant remains available. Data panel reopen passed. |
| Console has no Assistant | Added the shared read-only guide on Console, including its unavailable-results state. Explicitly explains that Console results are not linked to registered Media runs; legacy IDs are not passed as Media resource IDs. Added desktop dock and narrow overlay. Results failure provides a return-to-Studio action. | Browser panel open/close/reopen and desktop/narrow geometry passed. Console results backend remains unavailable and is not described as a fixed service. |
| Late workspace load clears selected step (found during recheck) | Ignore superseded load results/errors and invalidate obsolete effects, including duplicate development-mode loads. | Browser selected Parse contracts remains aria-current=step after the workspace settles, with properties available. |

## Tests and checks

- Full isolated Assistant backend suite: **84 passed**, final run 8.37 seconds.
- Frontend Assistant tests: **9 passed**, including grouping and safe source URL tests.
- TypeScript and Vite production build: **passed** after the final inline source reader change.
- Scoped Ruff check: **passed**.
- Whitespace/diff check for affected sources: **passed**.
- The existing production bundle warning above 500 kB remains. This task did not certify load performance or remove the warning.

The first sandboxed backend test run stalled on local test-client networking. It was interrupted; the same isolated suite completed successfully outside the sandbox. Its fixtures prohibit external provider connections. Intermediate build/lint issues were corrected; final results above are the completed checks.

## Live verification and runtime

The local Assistant was restarted with the retrieval/validation fixes; the existing UI and Media API processes were preserved. During verification, the pre-existing SSH tunnel to the private Azure database was found down. Restored the same pinned, loopback-only forwarding route. No Azure resource, identity, secret, database schema or firewall setting was changed.

An initial live question lost its selection while overlapping workspace loads completed; it correctly requested a step rather than inventing fields. This led to the superseded-load guard. A subsequent question with verified step_id=contracts returned the correct published contract, including clauses, contracts, unknown_clauses, model_read and summary, plus file/table data needs. Observed completion was about 21 seconds; this is one sample, not an SLA.

The grouped-source UI test used a clearly identified controlled response to avoid another model call; passages and source-reader access came from the real authorized contract. It is not counted as a live generated answer.

Saved specs, datasets, runs and proposals were compared as parsed JSON during the live verification period and remained unchanged. Normal sign-in and Assistant conversation records are expected test effects. General templates were exercised only in the isolated test browser's local draft.

## Remaining environment and coverage limits

- The separate Decision Console results backend still returns 502. The guide now remains available, but this does not connect its results to Assistant retrieval.
- No registered runs or proposals existed in the tested account. Populated report/run/channel/territory/approval/publishing contexts remain unverified; no business run was created to fill that gap.
- Future model outputs still require evaluation. Selected-contract prioritization and identifier validation reduce the reproduced error; they do not prove universal semantic correctness.
- Cold workspace loading exceeded a short automation timeout once, then completed. No startup-latency or load guarantee is claimed.
- No provider timeout/load/concurrency benchmark or remote deployment was performed.

## Artifacts

- Original audit: assistant-browser-audit.md in the dated visualization directory.
- Fix evidence: assistant-fix-evidence.json in the same directory. Intermediate failed checks are retained and distinguished from final passes.
- assistant-fixed-contracts.png — real selected-step answer.
- assistant-fixed-sources.png — full authorized contract expanded inside the panel.
- assistant-fixed-console.png — guide available with unavailable Console results.
- Plan: docs/media/MEDIA_ASSISTANT_BROWSER_FIX_PLAN.md.

Changes remain uncommitted for review.
