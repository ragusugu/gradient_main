"""The launch package of a FAST channel: what the programming head approves, and the JSON file an approval writes.

A package is built from the finished stage files of a workspace (the week, the ads, the rights of the titles on air). It carries the
checks a channel must pass before it can be approved (the limits): a valid week, a film opening each weekend's prime time, and revenue above
cost. Approving a channel writes outbox/launch_<workspace>_<channel>_<first day>.json with who approved, when, and a digest of the results
that were approved: if the results change afterwards the approval shows as outdated and can be given again.

The cost of the week is the channel's monthly cost (channels.csv) divided by the days of that month, times 7: the monthly cost is the daily
stream cost times the days of the month. The revenue is the simulated ad revenue of the ad plan.
"""

from __future__ import annotations

import calendar
import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .stages import stage_path

ROOT = Path(__file__).resolve().parents[2]
OUTBOX = ROOT / "outbox"
STAGE_FILES = (
    "{cid}_plan_themes_stage6.json",
    "{cid}_schedule_stage6.csv",
    "{cid}_schedule_summary_stage6.json",
    "{cid}_ad_summary_stage7.json",
)


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def jload(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def weekly_cost(channel: dict[str, str]) -> float:
    """The cost of 7 days: the monthly cost over the days of that month, times 7."""
    year, month = (int(x) for x in channel["month"].split("-"))
    return round(
        float(channel["cost_usd"]) / calendar.monthrange(year, month)[1] * 7, 2
    )


def digest(ws: Path, cid: str) -> str:
    """A fingerprint of the stage files the package is made from."""
    h = hashlib.sha256()
    for pattern in STAGE_FILES:
        path = stage_path(ws / "output", pattern.format(cid=cid))
        h.update(path.read_bytes() if path.is_file() else b"-")
    return h.hexdigest()


def file_name(ws_id: str, cid: str, first_day: str) -> str:
    return f"launch_{ws_id}_{cid}_{first_day}.json"


def package(ws: Path, cid: str) -> dict[str, Any]:
    """Everything the approver sees for one channel, with the checks and, when one fails, the reasons."""
    channel = next(
        (c for c in read(ws / "in/channel/channels.csv") if c["channel_id"] == cid),
        None,
    )
    if channel is None:
        raise KeyError(cid)
    out = ws / "output"
    plan = jload(stage_path(out, f"{cid}_plan_themes_stage6.json"))
    week = jload(stage_path(out, f"{cid}_schedule_summary_stage6.json"))
    ads = jload(stage_path(out, f"{cid}_ad_summary_stage7.json"))
    base = {k: channel[k] for k in ("channel_id", "name", "language", "state")}
    if not (plan and week and ads and plan["accepted"]):
        return {
            **base,
            "ready": False,
            "reasons": ["no week is planned for this channel"],
            "checks": {},
        }
    first = week["week"]["first_day"]
    revenue, cost = float(ads["revenue_usd_dummy"]), weekly_cost(channel)
    checks = {
        "week_valid": bool(week["all_days_ok"] and week["week_check"]["ok"]),
        "weekend_film": all(p["title_id"] for p in week["weekend_peak_films"]),
        "revenue_above_cost": revenue > cost,
    }
    reasons = [
        {"week_valid": "the week is not valid: " + "; ".join(week["week_check"].get("errors", []) or ["a day failed"]),
         "weekend_film": "a weekend does not open prime time with a film",
         "revenue_above_cost": f"revenue {revenue:,.0f} is not above cost {cost:,.0f}"}[k]
        for k, ok in checks.items() if not ok
    ]  # fmt: skip
    airings = read(stage_path(out, f"{cid}_schedule_stage6.csv"))
    on_air = {a["title_id"] for a in airings}
    rights = {}
    for r in read(stage_path(out, f"{cid}_theme_movies_stage5.csv")):
        if r["title_id"] in on_air and r["title_id"] not in rights:
            rights[r["title_id"]] = {"title_id": r["title_id"], "title": r["title"], "contract_ids": r["contract_ids"], "clause_refs": r["clause_refs"], "rights_holder": r["rights_holder"], "window": r["window"]}  # fmt: skip
    return {
        **base,
        "launch_week": {"first_day": first, "days": week["week"]["days"]},
        # the share of the week each planned theme really gets on air (the plan's own figure is what its titles could fill)
        "themes": [
            {
                "theme": a["theme"],
                "share_percent": week["week_check"]["share_percent"].get(
                    a["theme"], a["share_percent"]
                ),
            }
            for a in plan["accepted"]
        ],
        "ads": {k: ads[k] for k in ("breaks", "spots", "ads", "promos", "tiers")},
        "revenue_usd": revenue,
        "cost_usd": cost,
        "profit_usd": round(revenue - cost, 2),
        "checks": checks,
        "ready": all(checks.values()),
        "reasons": reasons,
        "schedule": [
            {
                k: a[k]
                for k in (
                    "date",
                    "start_clock",
                    "end_clock",
                    "title_id",
                    "title",
                    "theme",
                    "kind",
                )
            }
            for a in airings
        ],
        "rights": sorted(rights.values(), key=lambda r: r["title_id"]),
    }


def approval_of(
    ws_id: str, pkg: dict[str, Any], current: str, outbox: Path | None = None
) -> dict[str, Any] | None:
    """The saved approval of this channel and week, with `outdated` when the results changed since."""
    if "launch_week" not in pkg:
        return None
    path = (outbox or OUTBOX) / file_name(
        ws_id, pkg["channel_id"], pkg["launch_week"]["first_day"]
    )
    saved = jload(path)
    if not saved:
        return None
    a = saved["approval"]
    return {
        "approved_by": a["approved_by"],
        "approved_at": a["approved_at"],
        "file": path.name,
        "outdated": a["results_digest"] != current,
    }


def approve(
    ws: Path, ws_id: str, cid: str, approver: str, outbox: Path | None = None
) -> Path:
    """Writes the launch JSON of a channel that passed every check. A channel that did not is refused."""
    pkg = package(ws, cid)
    if not pkg["ready"]:
        raise ValueError(f"{cid} cannot be approved: " + "; ".join(pkg["reasons"]))
    approval = {
        "approved_by": approver,
        "approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "workspace": ws_id,
        "results_digest": digest(ws, cid),
    }
    outbox = outbox or OUTBOX
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / file_name(ws_id, cid, pkg["launch_week"]["first_day"])
    path.write_text(
        json.dumps({**pkg, "approval": approval}, indent=2) + "\n", encoding="utf-8"
    )
    return path
