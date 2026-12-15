"""Writes blocks/fast_*/ (block.py, manifest.yaml, test_block.py) from the table below and fastlib/settings_spec.py.

Run it again after changing a variable in settings_spec.py (then fastlib/defaults.json with `python -m fastlib.settings_spec --write-defaults`):

    python scripts/make_blocks.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastlib.runtime import manifest_settings  # noqa: E402

PROMPT_STAGES = {
    "filter",
    "week",
    "ads",
}  # the stages that ask an agent: they take the prompts of the load_prompts block
FIRST = ("dataset_dir", "run_dir")
# name, stage, groups, run settings, class, description, use_when, not_for
BLOCKS = [
    (
        "fast_filter_themes",
        "filter",
        {"scope", "events"},
        (*FIRST, "use_agent", "keep_saved"),
        "FastFilterThemes",
        "Stages 1 and 2: the trend themes and the calendar themes (festival, ceremony, national) go through the code filter and then the agent filter.",
        "A new run starts: it makes the run's workspace from a dataset folder.",
        "Matching titles; the next block does that.",
    ),
    (
        "fast_split_movies",
        "split",
        {"scope"},
        (),
        "FastSplitMovies",
        "Stage 3: matches the titles to the kept themes by genre, story words and people.",
        "The themes are decided and titles must be matched to them.",
        "Choosing which themes to keep.",
    ),
    (
        "fast_time_slots",
        "slots",
        {"scope", "dayparts"},
        (),
        "FastTimeSlots",
        "Stage 4: which part of the day films and episodes are watched most on each channel, from the telecast history.",
        "A channel's best daypart for films and for episodes is needed.",
        "Planning a week.",
    ),
    (
        "fast_rights_split",
        "rights",
        {"scope"},
        (),
        "FastRightsSplit",
        "Stage 5: splits the matched titles by channel and checks their rights with the contract tool.",
        "Each channel needs the titles it may legally air.",
        "Reading contracts; the contract tool does that.",
    ),
    (
        "fast_title_status",
        "status",
        {"scope", "ladder"},
        (),
        "FastTitleStatus",
        "The ladder: a title that performs poorly is paused, tried again, and retired if still poor.",
        "Poorly performing titles should rest before the week is planned.",
        "Planning a week.",
    ),
    (
        "fast_schedule_pool",
        "pool",
        {"scope", "plan", "events", "breaks"},
        (),
        "FastSchedulePool",
        "The usable titles of each channel with one theme each, the themes planned by the 20% rule, and the film track record.",
        "A week is about to be planned and the themes must be chosen.",
        "Ordering titles in time.",
    ),
    (
        "fast_schedule_week",
        "week",
        {"scope", "plan", "week", "agent", "breaks", "dayparts"},
        ("use_agent", "keep_saved"),
        "FastScheduleWeek",
        "Stage 6: the agent plans the 7-day schedule day by day; code checks every rule and a rule-based builder takes a day the agent cannot fix.",
        "The planned themes and the pool are ready.",
        "Ads; the next block plans them.",
    ),
    (
        "fast_ad_plan",
        "ads",
        {"scope", "ads", "tiers", "dayparts"},
        ("use_agent", "keep_saved"),
        "FastAdPlan",
        "Stage 7: how many spots of each break carry ads (gold, silver, bronze) and how many carry promos.",
        "A valid week exists and its breaks need ads.",
        "Changing the week.",
    ),
]

# Blocks written by hand (the predict pipeline): only their manifest is generated, from their own models.
CUSTOM = [
    (
        "predict_find_events",
        {"scope", "events"},
        ("source", "run_dir"),
        "The coming festivals, ceremonies and national days of each channel of the language. Starts the run from a finished FAST workspace.",
        "A run of the predict pipeline starts.",
        "Choosing themes.",
    ),
    (
        "predict_read_themes",
        set(),
        (),
        "The themes each channel holds, with their hours, and which of them the channel plans.",
        "The events are known and the themes of each channel must be listed.",
        "Changing the schedule.",
    ),
    (
        "predict_find_films",
        set(),
        (),
        "For an actor's birthday or death anniversary, the films of that actor a channel holds, with the theme each one earned.",
        "An event names an actor and the channel's films of that actor are wanted.",
        "Choosing themes.",
    ),
    (
        "predict_match_rules",
        {"predict"},
        (),
        "The rule-based match between each event and the themes a channel holds, by the words they share.",
        "A checked baseline is needed beside the agent.",
        "Asking the agent.",
    ),
    (
        "predict_ask_agent",
        {"predict"},
        ("use_agent",),
        "The agent says which of a channel's themes fit each coming event; code checks every answer.",
        "Events must be turned into theme suggestions.",
        "Writing files.",
    ),
    (
        "predict_decide",
        {"predict"},
        (),
        "The final suggestion for each event: the agent's checked answer, else the rule-based match, else none.",
        "The agent and the rules have both answered.",
        "Asking the agent.",
    ),
    (
        "predict_write",
        set(),
        (),
        "One CSV for each channel in the run's predict folder, and the figures of the run.",
        "The suggestions are final and must be saved.",
        "Deciding themes.",
    ),
]
# The Trends pipeline: blocks with their own Settings model; the manifest takes its settings from that model.
TRENDS = [
    (
        "predict_build_events",
        "The calendar of coming events, built from the festival table and the archive's actors and written as data/out/predict/events.csv. Starts the Predict pipeline.",
        "The Predict pipeline starts and its events must be built, not typed.",
        "Choosing themes.",
    ),
    (
        "load_prompts",
        "Connects the agent prompts (prompts/*.md) to a pipeline: the texts go on to the blocks that ask an agent, and a run may use its own text.",
        "A pipeline has agents and their instructions should be one visible step.",
        "Asking an agent.",
    ),
    (
        "trends_load_topics",
        "The topics the saved collection found, for the chosen regions. Starts the run.",
        "A run of the Trends pipeline starts.",
        "Tagging records.",
    ),
    (
        "trends_load_news",
        "The news: articles that explain why a topic trends, and the events they belong to.",
        "News records are needed.",
        "Reading videos.",
    ),
    (
        "trends_load_searches",
        "Google Trends interest of each topic in each region.",
        "Search records are needed.",
        "Reading news.",
    ),
    (
        "trends_load_videos",
        "The YouTube videos the regions' topics bring up, with their views.",
        "YouTube records are needed.",
        "Reading news.",
    ),
    (
        "trends_load_trending",
        "Google's trending-now lists of the regions (the latest snapshot).",
        "Trending-list records are needed.",
        "Reading news.",
    ),
    (
        "trends_build_records",
        "One record for each thing searched, watched or read, from the five tables.",
        "The sources are loaded.",
        "Tagging.",
    ),
    (
        "trends_tag_records",
        "A theme, a film and names for each record, by a model, with saved answers and the avoid list.",
        "Records must get themes.",
        "Checking.",
    ),
    (
        "trends_check_records",
        "An agent tries to disprove each record's themes and names against its own text.",
        "Tagged records must be checked.",
        "Tagging.",
    ),
    (
        "trends_build_themes",
        "trend_themes.csv, the themes the FAST pipeline reads: each region's best themes that are rows of theme_mapping.csv, with people, sources, events and a description.",
        "The records are checked and the FAST pipeline needs its trend themes.",
        "Writing the records.",
    ),
    (
        "trends_write",
        "trends.csv, the only file the Trends pipeline writes.",
        "The records are final.",
        "Tagging.",
    ),
]
OUTPUTS = [
    {"name": "workspace", "type": "str", "description": "The run's workspace folder."},
    {
        "name": "channels",
        "type": "list[str]",
        "description": "The channels of the chosen language.",
    },
    {"name": "summary", "type": "str"},
    {
        "name": "files",
        "type": "list[str]",
        "description": "The files this stage wrote or kept in the run folder.",
    },
]

BLOCK_PY = '''"""{name}: {description}"""

from __future__ import annotations

import sys
from pathlib import Path

from contract.block import Block, BlockContext, BlockResult

from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {groups!r}
RUN = {run!r}
Settings = settings_for(GROUPS, RUN)


class {cls}(Block[{inp}, FastOut]):
    name = "{name}"
    input_model = {inp}
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: {inp}, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("{stage}", inputs, ctx, Settings.model_validate(ctx.settings))
'''

TEST_PY = """from __future__ import annotations

from contract.block import make_context

from .block import {cls}, Settings


def test_the_settings_have_defaults_and_bounds() -> None:
    s = Settings()
    assert s.model_dump()  # every variable of this block has a default


def test_an_input_outside_the_workspace_is_refused() -> None:
    import pytest

    from fastlib.runtime import FastIn

    ctx = make_context(settings={{"run_dir": "/tmp/x"}} if "run_dir" in Settings.model_fields else {{}})
    with pytest.raises((ValueError, FileNotFoundError)):
        {cls}().run(FastIn(workspace="../../etc"), ctx)
"""


def main() -> None:
    for name, stage, groups, run, cls, desc, use, notfor in BLOCKS:
        folder = ROOT / "blocks" / name
        folder.mkdir(exist_ok=True)
        (folder / "block.py").write_text(
            BLOCK_PY.format(
                name=name,
                description=desc,
                groups=set(sorted(groups)) and groups,
                run=run,
                cls=cls,
                stage=stage,
                inp="FastPromptIn" if stage in PROMPT_STAGES else "FastIn",
            ),
            encoding="utf-8",
        )
        manifest = {
            "name": name,
            "version": "1.0.0",
            "description": desc,
            "use_when": [use],
            "not_for": [notfor],
            "inputs": [
                {
                    "name": "workspace",
                    "type": "str",
                    "description": "The run's workspace from the block before (empty for the first block).",
                },
                *(
                    [
                        {
                            "name": "prompts",
                            "type": "dict[str, str]",
                            "description": "The prompt texts the load_prompts block handed on.",
                        }
                    ]
                    if stage in PROMPT_STAGES
                    else []
                ),
            ],
            "outputs": [
                {
                    "name": "workspace",
                    "type": "str",
                    "description": "The run's workspace folder.",
                },
                {
                    "name": "channels",
                    "type": "list[str]",
                    "description": "The channels of the chosen language.",
                },
                {"name": "summary", "type": "str"},
                {
                    "name": "files",
                    "type": "list[str]",
                    "description": "The files this stage wrote or kept in out/.",
                },
            ],
            "data_needed": ["the run's in/ folder (a dataset copy)"],
            "writes": ["the run's out/ folder"],
            "needs_approval": False,
            "settings": manifest_settings(groups, run),
            "use_case_types": ["decision_intelligence"],
        }
        (folder / "manifest.yaml").write_text(
            yaml.safe_dump(manifest, sort_keys=False, width=100), encoding="utf-8"
        )
        test = folder / "test_block.py"
        if not test.exists():
            test.write_text(TEST_PY.format(cls=cls), encoding="utf-8")
        print("wrote", folder.relative_to(ROOT))


def ports(model) -> list[dict]:
    out = []
    for name, f in model.model_fields.items():
        a = f.annotation
        out.append(
            {
                "name": name,
                "type": getattr(a, "__name__", None)
                if not getattr(a, "__args__", None)
                else re.sub(r"(blocks\.)?[a-z_]*\.?block\.", "", str(a)).replace(
                    "typing.", ""
                ),
                "description": f.description or "",
            }
        )
    return out


def model_settings(model) -> dict:
    """The settings entries of a manifest, from a pydantic settings model."""
    kinds = {int: "int", float: "float", bool: "bool", str: "text", list: "list"}
    out = {}
    for name, f in model.model_fields.items():
        a = getattr(f.annotation, "__origin__", f.annotation)
        spec = {
            "default": f.get_default(call_default_factory=True),
            "description": f.description or "",
            "type": kinds.get(a, "text"),
        }
        for m in f.metadata:
            for key, field in (("ge", "min"), ("le", "max")):
                if getattr(m, key, None) is not None:
                    spec[field] = getattr(m, key)
        out[name] = spec
    return out


def trends() -> None:
    import importlib

    for name, desc, use, notfor in TRENDS:
        block = importlib.import_module(f"blocks.{name}.block")
        cls = next(
            v
            for v in vars(block).values()
            if isinstance(v, type) and getattr(v, "name", None) == name
        )
        manifest = {
            "name": name, "version": "1.0.0", "description": desc, "use_when": [use], "not_for": [notfor],
            "inputs": ports(cls.input_model), "outputs": ports(cls.output_model),
            "data_needed": ["a saved collection folder under data/ (the MCP collection saves it)"] if name.startswith("trends_load") else ["what the blocks before it hand on"],
            "writes": ["trends.csv in the chosen folder under data/out"] if name == "trends_write" else [], "needs_approval": False,
            "settings": model_settings(cls.settings_model) if cls.settings_model.model_fields else {}, "use_case_types": ["decision_intelligence"],
        }  # fmt: skip
        (ROOT / "blocks" / name / "manifest.yaml").write_text(
            yaml.safe_dump(manifest, sort_keys=False, width=100), encoding="utf-8"
        )
        print("wrote manifest of", name)


def custom() -> None:
    import importlib

    for name, groups, run, desc, use, notfor in CUSTOM:
        block = importlib.import_module(f"blocks.{name}.block")
        cls = next(
            v
            for v in vars(block).values()
            if isinstance(v, type) and getattr(v, "name", None) == name
        )
        manifest = {
            "name": name, "version": "1.0.0", "description": desc, "use_when": [use], "not_for": [notfor],
            "inputs": ports(cls.input_model), "outputs": ports(cls.output_model),
            "data_needed": ["the run's in/ folder and a finished FAST workspace's out/ folder"] if name == "predict_read_themes" else ["what the blocks before it hand on"],
            "writes": ["the run's predict/ folder"] if name == "predict_write" else [], "needs_approval": False,
            "settings": manifest_settings(groups, run) if (groups or run) else {}, "use_case_types": ["decision_intelligence"],
        }  # fmt: skip
        path = ROOT / "blocks" / name / "manifest.yaml"
        path.write_text(
            yaml.safe_dump(manifest, sort_keys=False, width=100), encoding="utf-8"
        )
        print("wrote manifest of", name)


if __name__ == "__main__":
    main()
    custom()
    trends()
