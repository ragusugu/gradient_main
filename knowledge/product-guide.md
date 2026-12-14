# ROIzor product and business assistant

ROIzor Studio helps users define, inspect and operate business use cases. The assistant can explain the product, business concepts, data, KPIs, workflows, runs, reports and management decisions. Selecting a block narrows context when helpful; a block selection is not required to ask a question.

## Business areas and subject areas

A business area identifies the domain of a use case. A subject area describes a smaller set of related data, measures and operations inside that business area. The assistant uses the declared business area and authorized resources; it does not combine private results from different areas. Supported business areas and subjects are listed in the product catalog. The Studio supports only one subject area selected at a time: selecting another replaces the previous selection. Two subject areas cannot stay selected together in this UI. A prototype capability describes a planned interface, not a connected data service.

## Data and source lineage

A dataset is a registered collection of inputs. A snapshot identifies the exact version used by a run. Schemas describe columns, types and keys. Lineage links a result to its input dataset, transformations and evidence. Missing values are different from zero. A data question may require a dataset or run selection before an exact answer is possible.

## KPIs and business measures

A KPI is a business measure with a definition, formula, unit, grain, filters and time window. Currency, percentages and ratios must not be substituted for one another. A KPI's definition can be explained without a run; its actual value requires an authorized dataset or completed run. A forecast is an estimate based on stated assumptions, not an observed outcome.

## Workflows and Design

A workflow connects reusable steps through their declared inputs and outputs. A saved revision identifies its recorded configuration. Unsaved changes are draft context and must not be presented as a saved or executed workflow. Dependencies determine which results an earlier step must supply before another step can run. Validation checks configuration and prerequisites; validation alone is not a completed business run.

## Runs and operational questions

A run records execution against a particular workflow revision and dataset snapshot. Queued, running, completed, failed, cancelled and interrupted states are distinct. Current status must come from a fresh backend read. A historical run keeps its original input and definition versions. Errors and step outputs explain what happened; the assistant does not invent an explanation if the relevant record is unavailable.

## Reports and evidence

Reports present decisions, measurements, forecasts and supporting evidence from a run. Filters such as territory, channel and date affect the meaning of a result. A citation must identify an accessible source that actually supports the explanation. Different reports or runs may have different snapshots and should be compared only with those differences stated.

## Manage, readiness and approval

Manage concerns readiness, ownership, outstanding blockers, approvals and output state. A saved draft, a passing validation, a completed run and an approved proposal are different milestones. Approval must refer to the exact current proposal and revision. The assistant explains requirements and can point to a resource; it does not grant approval, publish an output or change the workflow through chat.

## English responses and grounded help

The assistant answers in English, including suggested questions and errors. It uses retrieved product/business knowledge and authorized live facts. If a question lacks sufficient context or evidence, it explains what is missing. General product guidance is available without selecting a block; private business facts require the correct business area and resource permissions.

## Current Assistant operation

The setup and Studio Assistant panels use the product gateway and a separate Foundry-backed RAG service. A language model generates answers from the authorized retrieved evidence; current application chat is not a local keyword-only guide. Legacy local helper functions do not describe the current chat engine. The Assistant is read-only: it does not apply workflow or configuration edits, run validation or execution, approve proposals, publish or emit files through conversation. Users carry out those actions through the existing product controls. An Assistant explanation or recommendation does not establish that an action was executed.

The Assistant stays in the existing side panel. Its business area label follows the selected area. History displays saved answered conversations for the signed-in account and business area. Reading History keeps those earlier turns separate from the active chat. The plus icon starts a New chat, and reopening the panel starts a fresh conversation. A renewed backend session also starts a new conversation for subsequent requests. Open full source checks the cited version and explains when the source has changed, while retaining the original excerpt. When the service is unavailable, the local guide labels its answer as guidance from the current page.


## Set up a Media workflow

On New use case, open FAST channels, Trends or Predict in Studio. FAST channels plans a week of programming and ads for the channels of one language. Trends builds a collection of regional topics from search, news and video data. Predict matches upcoming events to channel themes. The Archive pipeline has been removed.

## Media execution

Validate checks configuration. Test run submits a job. FAST channels and Predict write to their run folders. Trends writes data/out/trends.csv. These pipelines do not require programming-head approval or launch an external streaming channel. Check the selected run for actual results.

## Connected Media run states

Media backend jobs use queued, running, complete, failed, cancel_requested, cancelled and interrupted states. The backend success state is complete. Passed and Passed with skips are presentation labels described for the original browser-only starter prototype, not the connected Media API job states. Validate does not run blocks; Test run executes the real backend job.
