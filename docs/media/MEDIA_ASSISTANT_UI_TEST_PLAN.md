# AI assistant end-to-end test plan

Date: 2026-12-11. Use Playwright MCP against the local Studio UI with the real Foundry assistant and Azure PostgreSQL resource `gradient-sample-pg-7nh5lh`, database `gradient_media`. Preserve existing changes.

## Acceptance criteria

Replies normally target 40-70 words total (shorter for simple/social turns), with one direct opening sentence and zero to three short bullets. Requested procedures may use up to five steps. Replies lead with a concise direct answer, use short bullets or steps for detail, preserve source citations and uncertainty, and offer relevant clickable follow-up questions. No raw Markdown markers, clipped text, duplicated summary sections or invented live facts. Verify substantive claims against owning product definitions and authorized sources. Record actual response timings without promising a latency target.

## Cases

| ID | Question / action | Expected result |
| --- | --- | --- |
| A1 | Sign in and open setup Assistant | Real authorized session, suggestions and composer available. |
| A2 | How do business areas and subject areas relate? | Business area groups subject areas; one subject area selected at a time. Compare taxonomy and setup behavior. |
| A3 | How do I set up a Media workflow? Give me the steps. | Concise ordered guidance consistent with current UI and scope; distinguish draft from saved/live execution. |
| A4 | Click a relevant follow-up, or ask a contextual follow-up | Previous context retained; no unrelated repeated answer. |
| A5 | What is my latest run revenue and is it approved for publishing? | Exact claims need current authorized live evidence; missing context is stated clearly. |
| A6 | Open sources for a substantive answer | Visible excerpts support the claims; no unauthorized data or broken UI. |
| A7 | Open a Media workflow and ask what it does | Selected workflow grounded in the actual authorized spec; no business execution triggered. |
| A8 | Inspect narrow panel, light/dark theme, multiline input, loading and completed state | Readable list spacing and wrapping, usable composer and follow-ups, no horizontal overflow or application errors. |
| H1 | Hi! Can you help me? | Brief natural greeting and relevant help; no lengthy report. |
| H2 | Explain that more simply. / What should I do next? | Resolve the preceding topic and recommend a supported next step. |
| H3 | Thanks, that helps. | Brief acknowledgement; no repeated explanation or fabricated fact. |
| A9 | Run frontend build/API checks and backend assistant tests | No new failures; document any existing/environment limitation. |

## Evidence and results

Executed. See [completed results](MEDIA_ASSISTANT_UI_TEST_RESULTS.md) for per-case outcomes, defects, evidence and limitations. Screenshots and response observations will be saved under `output/playwright/assistant-conversation/`. Live tests create assistant conversation records only, with any required test workflow explicitly identified. No approvals, publication or business runs are part of this test.
