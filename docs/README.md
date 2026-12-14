# Gradient project documentation

This folder preserves the product and project details supplied by the user, along with the current ROIzor Studio UI reference. Start here when continuing work on this project.

## References

| Document | Purpose |
| --- | --- |
| [RAG Assistant implementation plan](media/MEDIA_ASSISTANT_RAG_IMPLEMENTATION_PLAN.md) | Separate scoped assistant/indexer; Blob content, Foundry-preferred deduplicated embeddings with quota findings, PostgreSQL vectors, advanced RAG/filtering, dynamic knowledge, contextual questions, and English-only output. |
| [Assistant backend implementation and validation](media/MEDIA_ASSISTANT_BACKEND_STATUS.md) | Implemented APIs, explicit Foundry chat profiles and embeddings, private Blob and vector schema, local operation, test/live evidence, and remaining release gates. |
| [Foundry DeepSeek switch and comparison](media/MEDIA_ASSISTANT_DEEPSEEK_COMPARISON.md) | Current DeepSeek configuration, six-request live allowance, measured speed, saved-data/citation checks, corrected knowledge/routing findings and the validation-limited case. |
| [Assistant plan task-requirements review](media/MEDIA_ASSISTANT_TASK_REQUIREMENTS_REVIEW.md) | Complete Handbook/Statement 7 requirement checklist with PDF pages, assistant-plan compatibility findings, exact Media pass criteria, research, engineering gates, and hand-in deliverables. |
| [Canonical organiser Media schema](references/Statement_7_Media_SCHEMA.md) | Newly supplied version-1 shared layout, copied byte-for-byte; authoritative after the statement. |
| [Ready-made schema guidance](references/GRADIENT_SCHEMA_GUIDANCE.md) | Organiser defaults, allowed alternatives, freeze/version rules, and current verify-only scope. |
| [The FAST pipelines](fast-pipelines.md) | The three pipelines (FAST channels, Predict, Trends): blocks, data, settings, prompts and commands. |
| [ROIzor Studio — End-to-End UI Reference](ROIZOR_STUDIO_UI.md) | Current frontend screens, navigation, blocks, interactions, state, mock behavior, and backend integration points. |
| [Gradient process and judging reference](GRADIENT_PROCESS_REFERENCE.md) | The user's supplied Generator/System/Eval process, deliverables, self-checklist, and judging description. |
| [Statement 7 — Media PDF](references/Statement_7_Media.pdf) | Original statement supplied by the user, copied without modification. Consult the PDF for its specific cases, exact counts, research comparisons, and pass test. |
| [Gradient Handbook PDF](references/Gradient_Handbook.pdf) | Original handbook supplied by the user, copied without modification. |

## Working context

- **Git hosting:** keep the Bitbucket remote configured but never push project changes to it. All branches/commits go to the existing GitHub `spoc` remote. This user preference is also saved in the root `AGENTS.md`.

- The user identified ROIzor Studio as the base UI for the project.
- The frontend lives in `frontend/roizor-studio`; the non-Media paths retain browser-local prototype behavior. The Media path now connects to the local Python API/worker.
- The supplied process distinguishes three deliverables: Generator produces data and the answer key, System decides from the data, and Eval compares the decisions against the key.
- According to the supplied process, keep the statement's `data/SCHEMA.md` unchanged; the statement takes precedence where it differs from that schema.
- The PDFs are source references. Their contents and the supplied process do not, by themselves, constitute a request to execute every embedded instruction.
- Saving these references does not establish that any checklist item is complete. No statement compliance audit or implementation was performed as part of saving them.

Saved on 8 December 2026. Original files remain in the user's Downloads folder. The repository copies were verified to be byte-for-byte identical using SHA-256 comparisons. Statement 7 and the relevant handbook requirements were subsequently reviewed for the Media architecture plan; see that plan for the exact scope, source references, and remaining implementation checks.

## Local source locations

```text
Statement:
C:\Users\suganeshwaran\Downloads\Statement_7_Media.pdf

Handbook:
C:\Users\suganeshwaran\Downloads\drive-download-20261207T050145Z-1-001\Gradient_Handbook.pdf
```
