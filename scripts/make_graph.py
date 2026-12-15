"""make graph: the knowledge graph of the archive, built from the tables in data/out/in and written to graph/graph.json.

    uv run python -m scripts.make_graph

Things: titles, series, contracts, rights holders, states, languages, genres, actors (credited on 3 or more titles) and the FAST channels.
Links: a title is in a series, has a genre and a language, was made in a state, is credited to an actor, is covered by a contract;
a contract is held by a rights holder and covers states; a channel is in a state and a language and carries genres.
A title also carries the rights decision of the data (cleared, not_cleared or unclear) as a property.
The pipelines do not read this file (every use case sets `graph: null`); it is built from the same tables, so it never disagrees with them.
Same tables, same file: nothing random, nothing written outside graph/.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from contract.graph import EdgeSpec, Graph, GraphFile, NodeSpec

ROOT = Path(__file__).resolve().parents[1]
IN = ROOT / "data/out/in"
OUT = ROOT / "graph/graph.json"
MIN_TITLES_FOR_AN_ACTOR = 3


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def build() -> GraphFile:
    nodes: dict[str, NodeSpec] = {}
    edges: list[EdgeSpec] = []

    def node(id_: str, type_: str, **props: object) -> str:
        nodes.setdefault(id_, NodeSpec(id=id_, type=type_, props=dict(props)))
        return id_

    def edge(a: str, b: str, type_: str) -> None:
        edges.append(EdgeSpec(source=a, target=b, type=type_))

    titles = read(IN / "titles_regional.csv")
    decisions = {
        r["title_id"]: r["rights"] for r in read(IN / "rights/rights_decisions.csv")
    }
    actors = Counter(a for t in titles for a in t["cast"].split("|") if a)
    for t in titles:
        tid = node(
            t["title_id"], "title", name=t["title"], kind=t["kind"], year=t["release_year"],
            duration_min=t["duration_min"], rights=decisions.get(t["title_id"], "unknown"),
        )  # fmt: skip
        edge(tid, node(t["series_id"], "series", name=t["series_id"]), "in_series")
        edge(tid, node(f"genre:{t['genre']}", "genre", name=t["genre"]), "has_genre")
        edge(
            tid,
            node(f"lang:{t['language']}", "language", name=t["language"]),
            "in_language",
        )
        edge(
            tid,
            node(t["production_state"], "state", name=t["production_state"]),
            "made_in",
        )
        for a in t["cast"].split("|"):
            if a and actors[a] >= MIN_TITLES_FOR_AN_ACTOR:
                edge(tid, node(f"actor:{a}", "actor", name=a), "credits")
    for c in read(IN / "rights/contract_scope.csv"):
        cid = node(c["contract_id"], "contract", fast_allowed=c["fast_allowed"], window=f"{c['window_start']} to {c['window_end']}", case=c["case"])  # fmt: skip
        edge(
            cid,
            node(
                f"holder:{c['rights_holder']}", "rights_holder", name=c["rights_holder"]
            ),
            "held_by",
        )
        for s in c["states"].split("|"):
            edge(cid, node(s, "state", name=s), "covers_state")
    for r in read(IN / "rights/title_contracts.csv"):
        if r["title_id"] in nodes and r["contract_id"] in nodes:
            edge(r["title_id"], r["contract_id"], "covered_by")
    for ch in read(IN / "channel/channels.csv"):
        cid = node(ch["channel_id"], "channel", name=ch["name"])
        edge(cid, node(ch["state"], "state", name=ch["state"]), "in_state")
        edge(
            cid,
            node(f"lang:{ch['language']}", "language", name=ch["language"]),
            "in_language",
        )
        for g in ch["genres"].split("|"):
            edge(cid, node(f"genre:{g}", "genre", name=g), "carries_genre")
    return GraphFile(nodes=list(nodes.values()), edges=edges)


def main() -> None:
    g = build()
    OUT.write_text(g.model_dump_json(indent=1) + "\n", encoding="utf-8")
    kinds = Counter(n.type for n in g.nodes)
    print(
        f"{len(g.nodes)} nodes, {len(g.edges)} edges -> {OUT.relative_to(ROOT)}; "
        + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items()))
    )
    loaded = Graph.load(OUT)  # the starter's loader must accept it
    print(
        "loads:",
        len(loaded),
        "nodes; path FC05 -> T0001:",
        " > ".join(loaded.path("FC05", "T0001")) or "none",
    )


if __name__ == "__main__":
    main()
