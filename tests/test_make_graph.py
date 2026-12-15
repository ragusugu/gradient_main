from __future__ import annotations

from contract.graph import Graph
from scripts.make_graph import OUT, build, main


def test_the_graph_links_every_title_and_loads_in_the_starter_loader() -> None:
    g = build()
    ids = {n.id for n in g.nodes}
    assert all(e.source in ids and e.target in ids for e in g.edges)
    titles = [n for n in g.nodes if n.type == "title"]
    assert len(titles) > 1000 and {n.props["rights"] for n in titles} <= {
        "cleared",
        "not_cleared",
        "unclear",
        "unknown",
    }
    main()
    graph = Graph.load(OUT)
    assert len(graph) == len(g.nodes) and graph.find("channel")
