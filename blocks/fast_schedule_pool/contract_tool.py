"""Contract tool: looks up what the contracts say about a title and decides whether a channel may carry it.

It reads the copy of the rights data in in/rights/:
  rights_decisions.csv    the pipeline's decision for each title in India: cleared, not_cleared or unclear, with clause references
  title_rights_scope.csv  the contracts of each title, with the language and the states each covers
  contract_scope.csv      each contract: rights holder, languages, states, media, exclusive, FAST allowed, window, case, note
  contracts/C####.md      the contract text, for the clause that backs a decision

`check(title_id, channel)` gives the status for one channel:
  cleared               the pipeline cleared the title and a contract behind the decision covers the channel's language and state
  language not covered  the pipeline cleared it, but no such contract covers the channel's language
  state not covered     the pipeline cleared it, but no such contract covers the channel's state (IN-ALL covers every state)
  not_cleared, unclear  the pipeline's own decision, with its reason
The same functions can be handed to an agent as a tool later.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DATA = HERE.parent / "data" / "out"


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class ContractTool:
    def __init__(self, src: Path = DATA / "in/rights") -> None:
        self.src = src
        self.decisions = {r["title_id"]: r for r in read(src / "rights_decisions.csv")}
        self.contracts = {r["contract_id"]: r for r in read(src / "contract_scope.csv")}
        self._of_title: dict[str, list[dict[str, str]]] = defaultdict(list)
        for r in read(src / "title_rights_scope.csv"):
            self._of_title[r["title_id"]].append(r)

    def contracts_of(self, title_id: str) -> list[dict[str, str]]:
        """The contracts that list the title, each with its terms (holder, languages, states, window, case, note)."""
        return [
            self.contracts[r["contract_id"]]
            | {"title_states": r["states"], "title_language": r["language"]}
            for r in self._of_title[title_id]
            if r["contract_id"] in self.contracts
        ]

    def clause(self, ref: str) -> str:
        """The text of a clause such as "C0362 §1.1" or "C0042 A1 §1.1", or "" when it is not there."""
        contract_id, _, label = ref.partition(" ")
        path = self.src / "contracts" / f"{contract_id}.md"
        if not path.is_file():
            return ""
        return next(
            (
                line
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.startswith(label + " ")
            ),
            "",
        )

    def check(self, title_id: str, channel: dict[str, str]) -> dict[str, str]:
        """Whether the channel (a row of channels.csv) may carry the title, with the contract facts behind the answer."""
        d = self.decisions.get(title_id)
        refs = d["clause_refs"].split("|") if d and d["clause_refs"] else []
        behind = sorted({r.split(" ")[0] for r in refs}) or [
            c["contract_id"] for c in self.contracts_of(title_id)
        ]
        terms = [self.contracts[c] for c in behind if c in self.contracts]
        facts = {
            "contract_ids": "|".join(behind), "rights_holder": "|".join(sorted({t["rights_holder"] for t in terms})),
            "contract_states": "|".join(sorted({t["states"] for t in terms})), "window": "|".join(f"{t['window_start']} to {t['window_end']}" for t in terms),
            "clause_refs": "|".join(refs), "clause_text": " ".join(self.clause(r) for r in refs[:1]),
        }  # fmt: skip
        if d is None:
            return {
                "status": "unclear",
                "reason": "no rights decision for this title",
            } | facts
        if d["rights"] != "cleared":
            return {"status": d["rights"], "reason": d["reason"]} | facts
        if terms and not any(
            channel["language"] in t["languages"].split("|") for t in terms
        ):
            return {
                "status": "language not covered",
                "reason": f"the contracts cover {', '.join(sorted({t['languages'] for t in terms}))}, not {channel['language']}",
            } | facts
        if terms and not any(
            t["states"] == "IN-ALL" or channel["state"] in t["states"].split("|")
            for t in terms
        ):
            return {
                "status": "state not covered",
                "reason": f"the contracts cover {facts['contract_states']}, not {channel['state']}",
            } | facts
        return {"status": "cleared", "reason": d["reason"]} | facts
