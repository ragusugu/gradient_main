"""Scoped hybrid rank fusion, bounded parent expansion and evidence compression."""

from __future__ import annotations

import re
from collections import Counter

from demo.assistant.models import Source
from demo.assistant.storage import Hit, cosine

STOP = set(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "to",
        "of",
        "in",
        "on",
        "for",
        "and",
        "or",
        "with",
        "from",
        "by",
        "at",
        "as",
        "do",
        "does",
        "did",
        "can",
        "could",
        "should",
        "will",
        "what",
        "which",
        "who",
        "how",
        "why",
        "when",
        "where",
        "me",
        "my",
        "this",
        "that",
        "it",
        "its",
        "explain",
        "tell",
        "show",
        "please",
    ]
)
SYNONYMS = {
    "workflow": "flow",
    "workflows": "flow",
    "reports": "report",
    "datasets": "dataset",
    "metrics": "kpi",
    "metric": "kpi",
    "measures": "kpi",
    "approval": "approve",
    "approved": "approve",
    "failed": "error",
    "failure": "error",
}


def terms(text: str) -> list[str]:
    return [
        SYNONYMS.get(t, t)
        for t in re.findall(r"[a-z0-9][a-z0-9_-]*", text.lower())
        if t not in STOP
    ]


def lexical_score(question: str, hit: Hit) -> float:
    query = set(terms(question))
    words = Counter(terms(hit.chunk.text))
    title = set(terms(hit.source.title))
    return sum(min(words[word], 3) + (3 if word in title else 0) for word in query)


def retrieve(
    question: str, candidates: list[Hit], vector: list[float] | None, limit: int = 8
) -> list[Hit]:
    lexical = sorted(candidates, key=lambda h: lexical_score(question, h), reverse=True)
    lexical = [h for h in lexical if lexical_score(question, h) > 0][:50]
    dense = (
        sorted(
            [
                h
                for h in candidates
                if vector is not None
                and (h.vector is not None or h.similarity is not None)
            ],
            key=lambda h: (
                h.similarity if h.similarity is not None else cosine(vector, h.vector)
            ),
            reverse=True,
        )[:50]
        if vector is not None
        else []
    )
    scores: dict[str, float] = {}
    all_hits: dict[str, Hit] = {}
    for ordered in [lexical, dense]:
        for rank, hit in enumerate(ordered, 1):
            scores[hit.chunk.chunk_id] = scores.get(hit.chunk.chunk_id, 0) + 1 / (
                60 + rank
            )
            all_hits[hit.chunk.chunk_id] = hit
    # Parent-level deduplication preserves distinct source citations and versions.
    chosen: list[Hit] = []
    parents: set[tuple[str, str]] = set()
    # Fresh authorized sources may not have vectors yet. Reserve the strongest
    # lexical matches so indexed hits cannot win solely by appearing in both lists.
    ordered_ids = [h.chunk.chunk_id for h in lexical[:2]] + sorted(
        scores, key=lambda k: scores[k], reverse=True
    )
    for ident in ordered_ids:
        hit = all_hits[ident]
        parent = (hit.source.storage_id, hit.chunk.parent_id)
        if parent in parents:
            continue
        parents.add(parent)
        hit.score = scores[ident]
        chosen.append(hit)
        if len(chosen) >= limit:
            break
    return chosen


def evidence_text(hit: Hit, question: str, limit: int = 3000) -> str:
    parent = hit.chunk.parent_text
    if len(parent) <= limit:
        return parent
    # Extractive compression keeps original lines; it never rewrites business facts.
    lines = parent.splitlines()
    relevant = set(terms(question))
    scored = sorted(
        range(len(lines)),
        key=lambda i: len(relevant & set(terms(lines[i]))),
        reverse=True,
    )
    selected: set[int] = {0}
    length = len(lines[0]) if lines else 0
    for index in scored:
        for nearby in range(max(0, index - 1), min(len(lines), index + 2)):
            if nearby not in selected and length + len(lines[nearby]) + 1 <= limit:
                selected.add(nearby)
                length += len(lines[nearby]) + 1
    return "\n".join(lines[i] for i in sorted(selected))


def needs_live_facts(question: str) -> bool:
    lower = question.lower()
    # "Current Assistant" describes product capabilities, not necessarily the
    # state of a user's business run. Keep operational fact requests strict.
    assistant_capability = re.search(
        r"\b(assistant|chat panel)\b", lower
    ) and re.search(
        r"\b(rag|language model|llm|keyword(?:-only)?|read-only|read only)\b", lower
    )
    business_fact = re.search(
        r"\b(run|job|report|dataset|rows|revenue|profit|kpi|sales|margin|cost|status|approved|pending|failed|failure|actual|how many)\b",
        lower,
    )
    if assistant_capability and not business_fact:
        return False
    if re.search(
        r"\b(what is|what are|define|definition|formula|how does|how is .*calculated|difference|concept|overview)\b",
        lower,
    ) and not re.search(r"\b(my|this run|selected run|current|latest|actual)\b", lower):
        return False
    return bool(
        re.search(
            r"\b(current|latest|status|failed|failure|error|pending|approved|how many|actual|this run|my run|my report|my data|this channel)\b",
            lower,
        )
    )


def required_live_kinds(question: str) -> set[str]:
    """A fresh record of one kind cannot establish a different business fact."""
    text = question.lower()
    if re.search(r"\b(approval|approved|proposal|publish|published|emission)\b", text):
        return {"live_manage"}
    if re.search(r"\b(kpi|profit|revenue|economics|schedule|report|results)\b", text):
        return {"live_report"}
    if re.search(r"\b(dataset|schema|columns|rows|my data)\b", text):
        return {"live_dataset", "live_report"}
    if re.search(r"\b(run|job)\b", text):
        return {"live_run", "live_report"}
    if re.search(r"\b(flow|workflow|revision|draft)\b", text):
        return {"live_spec"}
    return set()


def suggestion_text(
    sources: list[Source], screen: str, selected_step: str | None, has_run: bool
) -> list[str]:
    if not sources:
        return ["What product knowledge is available?"]
    generic = [
        "What can this product help me do?",
        "How do business areas and subject areas relate?",
        "How can I verify the source of an answer?",
    ]
    by_screen = {
        "setup": [
            "What should I define before creating a workflow?",
            "What is the difference between a decision and a process?",
        ],
        "data": [
            "How do I check the dataset schema and source lineage?",
            "What is the difference between missing data and zero?",
        ],
        "design": [
            "How do workflow dependencies work?",
            "What is the difference between a draft and a saved revision?",
        ],
        "report": [
            "How should I interpret the units and time window of a KPI?",
            "How do I trace a reported result to its evidence?",
        ],
        "manage": [
            "What must be checked before an output is approved?",
            "How are approval and publishing different?",
        ],
        "runs": [
            "What is the difference between a failed and an interrupted run?",
            "Why do dataset snapshots and workflow versions matter?",
        ],
    }
    choices = by_screen.get(screen, []) + generic
    if selected_step:
        choices.insert(0, "What does the selected step read and produce?")
    if has_run:
        choices.insert(0, "What is the current status of the selected run?")
    return list(dict.fromkeys(choices))[:5]
