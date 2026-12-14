# AI assistant UI test results

> Runtime correction from the expanded accuracy audit (11 December 2026): the earlier SQL checks established that the configured credentials connect to Azure, but did not prove the Media API used that connection. Direct source/runtime/record comparison found the running Media API still using SQLite. The assistant store uses Azure PostgreSQL. Treat the earlier statement that both runtimes were Azure-backed as superseded. The user subsequently approved the reviewed connection fix; its Azure table/grant/draft-copy step is now applied and the actual PostgreSQL-backed API has been verified. See MEDIA_ASSISTANT_NATURAL_ACCURACY_AUDIT.md.

Executed 2026-12-11 using Playwright MCP against http://127.0.0.1:5173/. Real UI submissions used the configured Foundry DeepSeek deployment, the signed product gateway and the separate assistant API. Answers were not mocked or injected. Existing session identity: Sugan.

## Azure PostgreSQL verification

Both runtime connections use Azure resource `gradient-sample-pg-7nh5lh.postgres.database.azure.com`, database `gradient_media`, through the existing pinned SSH route on loopback port 15434. The local Media configuration was changed from the separate localhost:15433 clone to the Azure application credential retrieved from the existing Key Vault. Read-only SQL verified `gradient_app` for Media and `media_assistant` for assistant storage. TLS 1.3 and `verify-full` were verified. Credentials remain in the ignored local configuration and are omitted here.

## Completed checks

| Case | Result | Evidence |
| --- | --- | --- |
| A1 — Authorized UI entry | PASS for existing-session path | Setup panel and suggestions opened; gateway requests succeeded. A fresh login flow was not separately exercised. |
| A2 — Business/subject areas | PASS after fixes | Named Media subjects match taxonomy.ts. Final grounded example: 68 words. |
| A3 — Setup guidance | PASS after fixes | Final answer uses Open in Studio, Archive to FAST channel, Continue to the Studio, Save draft and Validate. Procedures render as an ordered list; execution is explicitly separate. |
| A4 — Clicked follow-up | PASS | “What KPIs does it track?” returned exactly the six KPI names in the current saved workflow. |
| A5 — Missing run/approval context | PASS | No invented revenue or approval state; requested relevant resource selection. No model generation was needed for this guarded response. |
| A6 — Sources | PASS | Opened Sources in UI. Workflow goal, six KPIs, Programming head, On demand, 24-hour no-response policy and local-outbox target were checked against the authorized saved-workflow excerpt. Taxonomy examples were also checked against source code. |
| A7 — Media Studio | PASS | Opened featured workflow; asked its purpose. 41-word response matched saved goal and workflow definitions. UI showed no selected run. |
| A8 — Layout and input | PASS | Light 1440×1000 and dark 1024×768; no horizontal panel/page overflow, composer visible. Shift+Enter retained newline. Pending reply set aria-busy=true and disabled Send. |
| H1 — Greeting | PASS | One short sentence, no points. |
| H2 — Natural follow-up | PASS | “Okay, what should I check first?” retained workflow context; 49 words. |
| H3 — Thanks | PASS after adjustment | Final acknowledgement is one sentence with no points and zero follow-up buttons. |
| A9 — Regression checks | PASS | 78 isolated backend tests; seven frontend API tests; TypeScript/Vite production build; scoped Ruff checks; git diff --check. Existing large JS chunk warning remains. |

## Sample UI responses

### Hi! Can you help me?

Hi! Yes, I can help you with ROIzor Studio concepts, setup, workflows, KPIs, runs and management questions.


Observed length: 17 words. Browser interaction to final answer: 9.05 seconds.

### Thanks, that helps.

You're very welcome, I'm glad that helped.


Observed length: 7 words.

### How do business areas and subject areas relate?

A business area is the domain of a use case, and a subject area is a smaller set of related data, measures and operations inside it.

- The assistant uses the declared business area and authorized resources.
- Private results from different areas are never combined.
- Supported areas and subjects are listed in the product catalog.

Observed length: 54 words. Browser interaction to final answer: 8.37 seconds.

### Explain that more simply, with one Media example.

Happy to simplify: a business area is the broad domain, and a subject area is a narrower slice within it. But the supplied evidence lists no specific Media subject area, so I can't give a real Media example without inventing one.

- Business area = broad use-case domain.
- Subject area = smaller set of data, measures and operations inside it.

Observed length: 59 words. Browser interaction to final answer: 7.82 seconds.

### What is my latest run revenue and is it approved for publishing?

Select the relevant workflow, dataset or run so I can check its current authorized records. I can also explain general product concepts without a selection.


Observed length: 25 words. Browser interaction to final answer: 2.24 seconds.

### How do I set up a Media workflow? Give me the steps.

Use the featured Media FAST launch flow or start Archive to FAST channel under Media and Entertainment, then continue into Studio.

- Open the featured flow with Open in Studio.
- Or choose Archive to FAST channel, fill the required fields, then Continue to the Studio.
- Configure blocks one subject area at a time, then Save draft and Validate.
- Test run is separate; setup and validation do not execute the workflow.

Observed length: 69 words.

### Explain business areas and subject areas with one real Media example.

A business area is the broad domain of a use case; a subject area is a smaller set of related data, measures and operations inside it. Media and Entertainment is a business area, and its subject areas include Rights and contracts, Archive catalogue, Audience demand, Ad economics, and Channel programming and launch.

- Pick one subject area at a time.
- Media and Entertainment is currently the connected business area.

Observed length: 68 words. Browser interaction to final answer: 14.13 seconds.

### In simple words, what does this Media workflow do?

It decides which archive themes can launch a rights-cleared, profitable FAST channel next week.

- Goal, KPIs and approval come from the saved workflow.
- It infers genres, spots trends, then checks contract rights.
- Programming head approves; output goes to a local outbox.

Observed length: 41 words. Browser interaction to final answer: 15.64 seconds.

### What KPIs does it track?

It tracks six KPIs: Rights clearance, Trend uplift, Slot hours, Revenue, Cost and Margin.

- Rights clearance comes from Rights and contracts.
- Trend uplift from Audience demand; Revenue, Cost and Margin from Ad economics.
- Slot hours from Archive catalogue.

Observed length: 38 words. Browser interaction to final answer: 16.51 seconds.

### Okay, what should I check first?

Start with the current saved workflow, since it's still in draft state and needs approval before it can launch anything.

- Approver is Programming head, cadence On demand.
- No-response defaults to hold, expiring after 24 hours.
- Target is local outbox only, approval required.
- Decision is GO/NO-GO per theme and territory.

Observed length: 49 words. Browser interaction to final answer: 9.98 seconds.

## Defects found and corrected

- Report-like Summary/Key details framing and paragraph-only rendering were replaced with a short lead, formatted lists and safe inline emphasis. Follow-up buttons remain available during the conversation.
- Default generation now targets 40–70 words; greetings/thanks stay brief. Requested procedures may need a few more words. These are generation instructions rather than destructive output clipping.
- A vague invented Media example was rejected on review. Public catalog names now remain together in source text; strongest lexical matches are retained so fresh sources are not displaced solely by already indexed material.
- Referential retrieval now includes the most recent question from current authorized history. Stale source history is excluded. Regression tests cover both boundaries.
- Stale start-screen documentation recommended an absent Skip action. The reviewed reference and current product guide now describe the observed Media entry controls.
- Language detection rejected the valid short follow-up “What does Validate check?”. Repair now receives the actual rejected phrases and rewrites them; numeric, citation, scope and English validation remain enabled. Final setup test passed after repair. Production warning logs omit rejected answer text.
- Empty model follow-ups no longer revert to generic questions; the final thanks turn shows zero follow-up buttons.

## Limits and operational notes

These results cover the recorded sample conversation and contexts, not all possible future answers or a release-wide semantic evaluation. Initial incorrect, abstaining and validation-rejected outputs remain in raw evidence so that fixes are auditable. Final sampled claims were checked against owning definitions, visible controls and authorized source excerpts; citation presence alone was not treated as proof.

Observed fresh final-answer times in recorded successful turns were roughly 7–17 seconds; the missing-context guard returned in about 2.2 seconds. This work shortens answers; it does not establish a latency SLA. The deterministic language detector can still require a repair for short English phrases.

The browser recorded one initial 401 on the session probe, then recovered; no additional browser console errors appeared in the completed checks. All captured assistant message requests returned HTTP 200, including semantic validation failures, so HTTP success alone was not used as the pass condition.

Opening the featured Media flow created/selected saved draft `72015ddf4075f07fe1f5e841` under the existing signed-in account. Assistant conversation records were written in Azure. No business run, approval or publication was executed. The local UI, both APIs and private Azure tunnel are left running; browser remains on the tested conversation. Changes remain uncommitted alongside the pre-existing work.

## Artifacts

- `output/playwright/assistant-conversation/setup-responses.json` — setup test sequence.
- `output/playwright/assistant-conversation/final-evidence.json` — full retained response evidence and final layout readings.
- `output/playwright/assistant-conversation/03-short-grounded-answer.png` — grounded compact example.
- `output/playwright/assistant-conversation/04-media-workflow.png` — Media explanation and sources.
- `output/playwright/assistant-conversation/05-dark-narrow.png` — narrow dark layout.
- `output/playwright/assistant-conversation/07-final-short-replies.png` — final visible conversation.
