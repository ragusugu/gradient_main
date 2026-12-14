"""Project extensions retain behavior through the unchanged public interfaces."""

from typing import Any

import pytest
from pydantic import BaseModel

from contract.agent import Tool
from contract.graph import EdgeSpec, GraphFile, NodeSpec
from contract.model import Message, ModelError
from usecase.model_adapters import BedrockConverseModel, make_model
from usecase.tools import RuntimeGraph, runtime_tools


class NoArgs(BaseModel):
    pass


class ConverseClient:
    def __init__(self, *, refused: bool = False) -> None:
        self.requests: list[dict[str, Any]] = []
        self.refused = refused

    def converse(self, **request: Any) -> dict[str, Any]:
        self.requests.append(request)
        return {
            "stopReason": "refusal" if self.refused else "end_turn",
            "output": {"message": {"content": [{"text": "answer"}]}},
            "usage": {"inputTokens": 10, "outputTokens": 3},
        }


def test_runtime_tools_preserve_graph_queries_and_public_tools() -> None:
    graph = RuntimeGraph(
        GraphFile(
            nodes=[NodeSpec(id="T1", type="title"), NodeSpec(id="C1", type="contract")],
            edges=[EdgeSpec(source="T1", target="C1", type="licensed_by")],
        ),
        tools={"web_get": Tool("web_get", "fake offline tool", NoArgs, lambda _: "ok")},
    )
    assert graph.path("T1", "C1") == ["T1", "C1"]
    tools = {tool.name: tool for tool in graph.as_tools()}
    assert {"graph_find", "graph_neighbors", "graph_path"} <= tools.keys()
    # Agents handed the graph's tools never gain the runner's web tools
    assert "web_get" not in tools
    assert runtime_tools(graph)["web_get"].fn(NoArgs()) == "ok"
    assert runtime_tools(None) == {}
    found = tools["graph_find"].fn(tools["graph_find"].args_model(type="title"))
    assert isinstance(found, list)
    assert found[0]["id"] == "T1"
    with pytest.raises(ValueError, match="cannot replace"):
        graph.set_tools({"graph_find": tools["graph_find"]})


def test_runtime_graph_loads_without_losing_tool_support(tmp_path: Any) -> None:
    path = tmp_path / "graph.json"
    path.write_text('{"nodes": [{"id": "T1", "type": "title"}]}')
    graph = RuntimeGraph.load(path)
    assert isinstance(graph, RuntimeGraph)
    graph.set_tools({"ping": Tool("ping", "offline", NoArgs, lambda _: "pong")})
    assert len(graph) == 1
    assert "ping" in graph.runtime_tools()
    assert all(tool.name != "ping" for tool in graph.as_tools())


def test_converse_adapter_preserves_usage_and_exact_requested_model() -> None:
    client = ConverseClient()
    model = BedrockConverseModel("verified-profile", client=client)
    reply = model.complete(
        [
            Message(role="system", content="system"),
            Message(role="user", content="question"),
        ]
    )
    assert reply.text == "answer"
    assert client.requests[0]["modelId"] == "verified-profile"
    assert client.requests[0]["system"] == [{"text": "system"}]
    assert model.calls[0].input_tokens == 10 and model.calls[0].output_tokens == 3


def test_converse_adapter_does_not_accept_a_refusal_as_an_answer() -> None:
    model = BedrockConverseModel(
        "verified-profile", client=ConverseClient(refused=True)
    )
    with pytest.raises(ModelError, match="declined"):
        model.complete([Message(role="user", content="question")])


def test_project_factory_delegates_offline_and_requires_exact_converse_id() -> None:
    assert make_model({}) is None
    with pytest.raises(ModelError, match="MODEL_ID"):
        make_model({"MODEL_PROVIDER": "bedrock-converse"})


def test_project_factory_keeps_explicit_account_price_and_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def build(model_id: str, **kwargs: Any) -> BedrockConverseModel:
        captured.update(kwargs)
        return BedrockConverseModel(model_id, client=ConverseClient(), **kwargs)

    monkeypatch.setattr("usecase.model_adapters.BedrockConverseModel", build)
    model = make_model(
        {
            "MODEL_PROVIDER": "bedrock-converse",
            "MODEL_ID": "verified-profile",
            "AWS_PROFILE": "explicit-account",
            "AWS_REGION": "ap-south-1",
            "MODEL_PRICE_PER_MTOK": "1,4",
            "MODEL_BUDGET_USD": "0.50",
            "MODEL_TIMEOUT_S": "12",
        }
    )
    assert model is not None and model.model_id == "verified-profile"
    assert model.budget.cap_usd == 0.50 and model.price_note == ""
    assert model.price_in_per_mtok == 1 and model.price_out_per_mtok == 4
    assert captured["aws_profile"] == "explicit-account"
    assert captured["aws_region"] == "ap-south-1" and captured["timeout_s"] == 12


def _graph_seen_by_blocks(
    monkeypatch: pytest.MonkeyPatch,
    data_dir: Any,
    tools: dict[str, Tool],
    *,
    first_uses_tools: bool = False,
) -> list[Any]:
    """Run the sample use case with runner tools and record each block's ctx.graph."""
    import usecase.run as runner

    seen: list[Any] = []
    load = runner.load_block

    def recording(blocks_dir: Any, name: str) -> Any:
        loaded = load(blocks_dir, name)
        run = loaded.block.run
        if first_uses_tools and not seen:
            monkeypatch.setattr(loaded.block, "uses_runtime_tools", True, raising=False)

        def spy(inputs: Any, ctx: Any) -> Any:
            seen.append(ctx.graph)
            return run(inputs, ctx)

        loaded.block.run = spy  # type: ignore[method-assign]
        return loaded

    monkeypatch.setattr(runner, "load_block", recording)
    runner.run_usecase(
        runner.ROOT / "examples" / "sample_reviews" / "usecase.yaml",
        data_dir=data_dir,
        model=None,
        unattended=True,
        write_record=False,
        log=lambda _: None,
        tools=tools,
    )
    return seen


def test_runner_tools_reach_only_blocks_that_ask_for_them(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    from examples.sample_reviews.data.generate import generate

    generate(seed=7, out=tmp_path)
    web = {"web_get": Tool("web_get", "offline", NoArgs, lambda _: "ok")}
    seen = _graph_seen_by_blocks(monkeypatch, tmp_path, web)
    assert seen and all(graph is not None for graph in seen)
    for graph in seen:
        assert "web_get" not in {tool.name for tool in graph.as_tools()}
        assert runtime_tools(graph) == {}

    opted_in = _graph_seen_by_blocks(monkeypatch, tmp_path, web, first_uses_tools=True)
    assert runtime_tools(opted_in[0]) == web
    assert len(opted_in[0]) == len(seen[0])
    assert all(runtime_tools(graph) == {} for graph in opted_in[1:])

    # Without a graph file, blocks that do not ask for tools still see no graph
    (tmp_path / "graph.json").unlink()
    seen = _graph_seen_by_blocks(monkeypatch, tmp_path, web)
    assert seen and all(graph is None for graph in seen)
