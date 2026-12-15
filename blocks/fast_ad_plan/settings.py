"""The settings of this block: each one with its bounds and shipped default, and where it lives in the settings files.

VARIABLES names the file and the path inside it for each setting that reaches the stage code through the run's own copy of the settings
files (see workspace.apply_settings). The run settings (dataset_dir, run_dir, use_agent, keep_saved) are not in a file.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

VARIABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "channel_language": ("schedule_settings.json", ("channel_language",)),
    "fill_rate": ("ad_demand.json", ("fill_rate",)),
    "extra_over_expected": ("ad_demand.json", ("extra_over_expected",)),
    "min_share_of_expected": ("ad_demand.json", ("min_share_of_expected",)),
    "tier_prices": ("ad_tiers.json", ("tiers",)),
    "peak_dayparts": ("ad_tiers.json", ("peak_dayparts",)),
    "peak_mix": ("ad_tiers.json", ("peak_mix",)),
    "offpeak_mix": ("ad_tiers.json", ("offpeak_mix",)),
    "tier_tolerance": ("ad_tiers.json", ("tolerance",)),
    "dayparts": ("time_demand.json", ("dayparts",)),
}
DEFAULTS: dict[str, object] = {
    "channel_language": "ta",
    "fill_rate": {
        "late night": 0.3,
        "early morning": 0.5,
        "morning": 0.6,
        "afternoon": 0.65,
        "evening": 0.8,
        "prime time": 0.95,
        "night": 0.6,
    },
    "extra_over_expected": 2,
    "min_share_of_expected": 0.8,
    "tier_prices": {"gold": 300, "silver": 180, "bronze": 100},
    "peak_dayparts": ["evening", "prime time"],
    "peak_mix": {"gold": 0.6, "silver": 0.3, "bronze": 0.1},
    "offpeak_mix": {"gold": 0.1, "silver": 0.3, "bronze": 0.6},
    "tier_tolerance": 0.15,
    "dayparts": [
        {"name": "late night", "from": 0, "to": 5, "film": 0.25, "episode": 0.2},
        {"name": "early morning", "from": 5, "to": 9, "film": 0.5, "episode": 0.9},
        {"name": "morning", "from": 9, "to": 12, "film": 0.7, "episode": 1.0},
        {"name": "afternoon", "from": 12, "to": 16, "film": 0.9, "episode": 1.5},
        {"name": "evening", "from": 16, "to": 19, "film": 1.2, "episode": 1.6},
        {"name": "prime time", "from": 19, "to": 23, "film": 2.2, "episode": 1.8},
        {"name": "night", "from": 23, "to": 24, "film": 0.8, "episode": 0.6},
    ],
}


class Settings(BaseModel):
    channel_language: str = Field(
        default="ta",
        pattern="^(ta|te|ml|kn)$",
        description="The channels of this language are planned (ta Tamil, te Telugu, ml Malayalam, kn Kannada).",
        json_schema_extra={
            "group": "scope",
            "kind": "choice",
            "choices": ["ta", "te", "ml", "kn"],
        },
    )
    fill_rate: dict = Field(
        default={
            "late night": 0.3,
            "early morning": 0.5,
            "morning": 0.6,
            "afternoon": 0.65,
            "evening": 0.8,
            "prime time": 0.95,
            "night": 0.6,
        },
        description="Share of spots expected to be sold in each daypart (dummy until real sales data).",
        json_schema_extra={"group": "ads", "kind": "map"},
    )
    extra_over_expected: int = Field(
        default=2,
        ge=0,
        le=10,
        description="Ads allowed above the expected sold spots in a break.",
        json_schema_extra={"group": "ads", "kind": "int"},
    )
    min_share_of_expected: float = Field(
        default=0.8,
        ge=0,
        le=1,
        description="In a peak daypart the first and middle breaks carry at least this share of the expected sold spots.",
        json_schema_extra={"group": "ads", "kind": "float"},
    )
    tier_prices: dict = Field(
        default={"gold": 300, "silver": 180, "bronze": 100},
        description="Price of one spot for gold, silver and bronze (dummy).",
        json_schema_extra={"group": "tiers", "kind": "map"},
    )
    peak_dayparts: list = Field(
        default=["evening", "prime time"],
        description="The dayparts that use the peak tier mix.",
        json_schema_extra={"group": "tiers", "kind": "list"},
    )
    peak_mix: dict = Field(
        default={"gold": 0.6, "silver": 0.3, "bronze": 0.1},
        description="Gold, silver and bronze shares in a peak daypart (add up to 1).",
        json_schema_extra={"group": "tiers", "kind": "map"},
    )
    offpeak_mix: dict = Field(
        default={"gold": 0.1, "silver": 0.3, "bronze": 0.6},
        description="Gold, silver and bronze shares outside peak (add up to 1).",
        json_schema_extra={"group": "tiers", "kind": "map"},
    )
    tier_tolerance: float = Field(
        default=0.15,
        ge=0,
        le=0.5,
        description="How far the agent may move a tier share from the plan.",
        json_schema_extra={"group": "tiers", "kind": "float"},
    )
    dayparts: list = Field(
        default=[
            {"name": "late night", "from": 0, "to": 5, "film": 0.25, "episode": 0.2},
            {"name": "early morning", "from": 5, "to": 9, "film": 0.5, "episode": 0.9},
            {"name": "morning", "from": 9, "to": 12, "film": 0.7, "episode": 1.0},
            {"name": "afternoon", "from": 12, "to": 16, "film": 0.9, "episode": 1.5},
            {"name": "evening", "from": 16, "to": 19, "film": 1.2, "episode": 1.6},
            {"name": "prime time", "from": 19, "to": 23, "film": 2.2, "episode": 1.8},
            {"name": "night", "from": 23, "to": 24, "film": 0.8, "episode": 0.6},
        ],
        description="The dayparts of the day with how much a film and an episode is watched in each (dummy).",
        json_schema_extra={"group": "dayparts", "kind": "list"},
    )
    use_agent: bool = Field(
        default=True,
        description="Let the agent decide. Off: the rules decide alone and no model is called.",
        json_schema_extra={"group": "run", "kind": "bool"},
    )
    keep_saved: bool = Field(
        default=True,
        description="Keep a result already in the run's out folder instead of asking the agent again (it keeps a plan the same from run to run).",
        json_schema_extra={"group": "run", "kind": "bool"},
    )

    @model_validator(mode="after")
    def _shapes(self) -> Settings:
        """Shape checks a plain type cannot do: maps keep their keys, mixes add up to 1."""
        for name in ["fill_rate", "offpeak_mix", "peak_mix", "tier_prices"]:
            value = getattr(self, name)
            if name in ("peak_mix", "offpeak_mix", "tier_prices") and set(value) != {
                "gold",
                "silver",
                "bronze",
            }:
                raise ValueError(f"{name} needs exactly gold, silver and bronze")
            if (
                name in ("peak_mix", "offpeak_mix")
                and abs(sum(value.values()) - 1) > 0.01
            ):
                raise ValueError(f"{name} must add up to 1")
            if name == "fill_rate" and not all(0 <= x <= 1 for x in value.values()):
                raise ValueError("fill_rate values are shares between 0 and 1")
        return self
