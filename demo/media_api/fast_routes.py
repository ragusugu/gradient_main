"""FAST channel pipeline: what the setup page and the report read.

A workspace is a folder with `in/` (the input of a run) and `out/` (its results). `fast` is the current data (data/out/in, out and predict);
`runs/fast/<name>` is a run made by the fast_* blocks. Everything here only reads; a run is started elsewhere.
"""
# ruff: noqa: B008 -- FastAPI dependency markers intentionally use default calls.

import csv
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from blocks.fast_launch_request import launch
from demo.media_api import mailer
from demo.media_api.datasets import ROOT
from blocks.fast_filter_themes import calendar_themes
from blocks.fast_launch_request.stages import stage_path
from usecase.run import load_block, load_usecase

FAST = ROOT / "data" / "out"
RUNS = ROOT / "runs" / "fast"
PREDICT_RUNS = ROOT / "runs" / "predict"
TRENDS_CSV = ROOT / "data" / "out" / "trend" / "trends.csv"
USECASES = {"fast": ROOT / "usecase/usecase.yaml", "predict": ROOT / "usecase/predict.yaml", "trends": ROOT / "usecase/trends.yaml"}
LANGUAGES = {"ta": "Tamil", "te": "Telugu", "ml": "Malayalam", "kn": "Kannada"}
NAME = re.compile(r"^[a-z0-9_-]{1,60}$")


class LaunchApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channels: list[str] = Field(min_length=1, max_length=50)


class SettingsCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    block: str
    values: dict[str, Any] = {}


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def workspace(name: str) -> Path:
    """`fast` or the name of a folder in runs/fast/. Anything else is refused, so a request cannot reach other folders."""
    if name == "fast":
        return FAST
    if not NAME.match(name) or not (RUNS / name / "output").is_dir():
        raise HTTPException(404, "Workspace not found")
    return RUNS / name


def channels_of(ws: Path, language: str) -> list[dict[str, str]]:
    rows = [r for r in read(ws / "in/channel/channels.csv") if r["language"] == language]
    return [{k: r[k] for k in ("channel_id", "name", "language", "language_name", "state", "genres", "description")} for r in rows]


def channel_of(ws: Path, cid: str) -> dict[str, str]:
    row = next((r for r in read(ws / "in/channel/channels.csv") if r["channel_id"] == cid), None)
    if row is None:
        raise HTTPException(404, "Channel not found")
    return row


def jload(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def workflow(name: str) -> dict:
    flow = load_usecase(USECASES[name])
    steps = []
    for s in flow.steps:
        if not s.block:  # an approval step has no block and no settings
            continue
        loaded = load_block(ROOT / "blocks", s.block)
        given = s.settings or {}
        steps.append(
            {
                "id": s.id,
                "block": s.block,
                "description": loaded.manifest.description,
                "reads": loaded.manifest.data_needed,
                "writes": loaded.manifest.writes,
                "settings": [
                    {
                        "name": n,
                        "value": given.get(n, sp.default),
                        "default": sp.default,
                        "set": n in given,
                        "description": sp.description,
                        "type": sp.type,
                        "group": sp.group,
                        "min": sp.min,
                        "max": sp.max,
                        "unit": sp.unit,
                        "choices": sp.choices,
                    }
                    for n, sp in loaded.manifest.settings.items()
                ],
            }
        )
    return {"id": name, "name": flow.name, "description": flow.description, "steps": steps}


def register(app: FastAPI, session) -> None:
    @app.get("/api/media/fast/setup")
    def fast_setup(actor=Depends(session)):
        """Both pipelines with every setting of every block: value, default, type, bounds, unit and what it means."""
        return {
            "languages": [{"code": c, "name": n} for c, n in LANGUAGES.items()],
            "workflows": [workflow("fast"), workflow("predict"), workflow("trends")],
        }

    @app.post("/api/media/fast/settings/check")
    def fast_settings_check(body: SettingsCheck, actor=Depends(session)):
        """Checks values for one block against its settings (types and bounds). Returns what differs from the defaults."""
        try:
            loaded = load_block(ROOT / "blocks", body.block)
        except Exception as exc:  # unknown block name
            raise HTTPException(404, "Block not found") from exc
        model = type(loaded.block).settings_model
        try:
            checked = model.model_validate(body.values)
        except ValidationError as exc:
            return {"ok": False, "errors": [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]}
        defaults = {n: sp.default for n, sp in loaded.manifest.settings.items()}
        return {"ok": True, "changed": {k: v for k, v in checked.model_dump().items() if v != defaults.get(k)}}

    @app.get("/api/media/fast/workspaces")
    def fast_workspaces(actor=Depends(session)):
        runs = sorted(p.name for p in RUNS.glob("*") if (p / "output").is_dir() and NAME.match(p.name)) if RUNS.is_dir() else []
        return [{"id": "fast", "label": "Current data"}, *({"id": r, "label": f"Run {r}"} for r in runs)]

    @app.get("/api/media/fast/{ws}/overview")
    def fast_overview(ws: str, language: str = Query("ta", pattern="^(ta|te|ml|kn)$"), actor=Depends(session)):
        """One card per channel of the language: its themes, whether the week is valid, ads and the ladder."""
        w = workspace(ws)
        out = w / "output"
        cards = []
        for ch in channels_of(w, language):
            cid = ch["channel_id"]
            plan = jload(stage_path(out, f"{cid}_plan_themes_stage6.json"))
            week = jload(stage_path(out, f"{cid}_schedule_summary_stage6.json"))
            ads = jload(stage_path(out, f"{cid}_ad_summary_stage7.json"))
            status = read(stage_path(out, f"{cid}_title_status_stage6.csv"))
            cards.append(
                {
                    **ch,
                    "planned_themes": [a["theme"] for a in plan["accepted"]] if plan else [],
                    "open_slot_percent": plan["open_slot_percent"] if plan else None,
                    "week": None
                    if not week
                    else {"ok": bool(week["all_days_ok"] and week["week_check"]["ok"]), "shares": week["week_check"]["share_percent"], "days_by_agent": week["days_by_agent"]},
                    "ads": None if not ads else {k: ads[k] for k in ("breaks", "spots", "ads", "promos", "tiers", "revenue_usd_dummy")},
                    "ladder": {s: sum(r["status"] == s for r in status) for s in ("retired", "paused", "retry", "active")} if status else None,
                }
            )
        meta = jload(w / "in/meta.json") or {}
        as_of = date.fromisoformat(meta["as_of_date"]) if meta.get("as_of_date") else None
        start = as_of + timedelta(days=int((meta.get("params") or {}).get("launch_offset_days", 7))) if as_of else None
        return {
            "workspace": ws,
            "language": language,
            "as_of": as_of.isoformat() if as_of else None,
            "launch_week": [start.isoformat(), (start + timedelta(days=6)).isoformat()] if start else None,
            "channels": cards,
        }

    @app.get("/api/media/fast/{ws}/themes")
    def fast_themes(ws: str, language: str = Query("ta", pattern="^(ta|te|ml|kn)$"), actor=Depends(session)):
        """The themes of one language, with their source (trends, event, predict), what stages 1 and 2 decided, and the channels that plan them.

        A trend theme belongs to the language of its region (IN-TN is Tamil). A calendar theme belongs to every language that has an event of its kind."""
        w = workspace(ws)
        out = w / "output"
        states = {c["state"] for c in read(w / "in/channel/channels.csv") if c["language"] == language}
        trend = {r["theme"]: r for r in read(calendar_themes.TREND / "trend_themes.csv")}
        kinds = {e["kind"] for e in read(calendar_themes.EVENTS) if e["language"] in ("all", language)}
        s2 = {r["theme"]: r for r in read(stage_path(out, "theme_filter_stage2.csv"))}
        planned: dict[str, list[str]] = {}
        for c in channels_of(w, language):
            plan = jload(stage_path(out, f"{c['channel_id']}_plan_themes_stage6.json"))
            for a in plan["accepted"] if plan else []:
                planned.setdefault(a["theme"], []).append(c["channel_id"])
        rows = []
        for r in sorted(read(stage_path(out, "theme_filter_stage1.csv")), key=lambda r: int(r["rank"])):
            t = r["theme"]
            source = r.get("source", "trends")
            if source == "trends" and trend.get(t, {}).get("region") not in states:
                continue
            if source != "trends" and t not in kinds:
                continue
            tr = trend.get(t, {})
            rows.append(
                {
                    "rank": int(r["rank"]),
                    "theme": t,
                    "source": source,
                    "region": tr.get("region", "all"),
                    "score": float(tr["score"]) if tr.get("score") else None,
                    "people": tr.get("people", ""),
                    "origin": tr.get("origin", ""),
                    "latest_event_date": tr.get("latest_event_date", ""),
                    "windows": r.get("windows", ""),
                    "description": r["description"],
                    "stage1": r["stage1"],
                    "stage1_reason": r["stage1_reason"],
                    "stage2": s2[t]["stage2"] if t in s2 else "not asked",
                    "stage2_reason": s2[t]["stage2_reason"] if t in s2 else "",
                    "final": s2[t]["final"] if t in s2 else "drop",
                    "planned_on": planned.get(t, []),
                }
            )
        return rows

    @app.get("/api/media/fast/{ws}/channels/{cid}")
    def fast_channel(ws: str, cid: str, actor=Depends(session)):
        w = workspace(ws)
        ch = channel_of(w, cid)
        out = w / "output"
        return {
            "channel": ch,
            "plan": jload(stage_path(out, f"{cid}_plan_themes_stage6.json")),
            "week": jload(stage_path(out, f"{cid}_schedule_summary_stage6.json")),
            "slots": jload(stage_path(out, f"{cid}_time_slots_stage4.json")),
            "ads": jload(stage_path(out, f"{cid}_ad_summary_stage7.json")),
        }

    def table(ws: str, cid: str, suffix: str) -> list[dict[str, str]]:
        w = workspace(ws)
        channel_of(w, cid)
        return read(stage_path(w / "output", f"{cid}_{suffix}"))

    @app.get("/api/media/fast/{ws}/channels/{cid}/week")
    def fast_week(ws: str, cid: str, actor=Depends(session)):
        """Every airing of the week, and the breaks inside the films and episodes."""
        return {"airings": table(ws, cid, "schedule_stage6.csv"), "breaks": table(ws, cid, "schedule_breaks_stage6.csv")}

    @app.get("/api/media/fast/{ws}/channels/{cid}/ads")
    def fast_ads(ws: str, cid: str, actor=Depends(session)):
        return table(ws, cid, "ad_plan_stage7.csv")

    @app.get("/api/media/fast/{ws}/channels/{cid}/rights")
    def fast_rights(ws: str, cid: str, actor=Depends(session)):
        """Stage 5: every title the channel can carry, one row per theme, with its rights status and the contract behind it."""
        return table(ws, cid, "theme_movies_stage5.csv")

    @app.get("/api/media/fast/{ws}/channels/{cid}/ladder")
    def fast_ladder(ws: str, cid: str, actor=Depends(session)):
        return table(ws, cid, "title_status_stage6.csv")

    def launch_row(ws: Path, ws_id: str, channel: dict[str, str]) -> dict:
        pkg = launch.package(ws, channel["channel_id"])
        keep = ("channel_id", "name", "language", "state", "ready", "reasons", "checks", "themes", "revenue_usd", "cost_usd", "profit_usd")
        row = {k: pkg.get(k) for k in keep}
        row["ads"] = {k: pkg["ads"][k] for k in ("breaks", "ads", "promos")} if "ads" in pkg else None
        row["titles"] = len({a["title_id"] for a in pkg.get("schedule", [])})
        row["first_day"] = pkg.get("launch_week", {}).get("first_day")
        row["approval"] = launch.approval_of(ws_id, pkg, launch.digest(ws, channel["channel_id"]), outbox=launch.OUTBOX)
        return row

    @app.get("/api/media/fast/{ws}/launch")
    def fast_launch(ws: str, language: str = Query("ta", pattern="^(ta|te|ml|kn)$"), actor=Depends(session)):
        """Every channel of the language with its week, price, checks and approval, for the programming head to approve."""
        w = workspace(ws)
        return {
            "workspace": ws,
            "language": language,
            "can_approve": actor.get("role") == "programming_head",
            "notify": mailer.recipients(),
            "channels": [launch_row(w, ws, c) for c in channels_of(w, language)],
        }

    @app.post("/api/media/fast/{ws}/launch/approve")
    def fast_launch_approve(ws: str, body: LaunchApproval, actor=Depends(session)):
        """Approve channels: each one that passed every check gets its launch JSON in the outbox. All or none."""
        if actor.get("role") != "programming_head":
            raise HTTPException(403, "Only the programming head can approve a launch")
        w = workspace(ws)
        known = {c["channel_id"] for c in read(w / "in/channel/channels.csv")}
        unknown = [c for c in body.channels if c not in known]
        if unknown:
            raise HTTPException(404, f"Unknown channel: {', '.join(unknown)}")
        refused = {c: launch.package(w, c)["reasons"] for c in body.channels if not launch.package(w, c)["ready"]}
        if refused:
            raise HTTPException(409, "Not approved, a check failed: " + "; ".join(f"{c}: {' / '.join(r)}" for c, r in refused.items()))
        paths = [launch.approve(w, ws, c, actor["email"], outbox=launch.OUTBOX) for c in body.channels]
        # The launch files are written first; the email reports how it went and never undoes an approval
        mail = mailer.notify_launch([launch.package(w, c) for c in body.channels], paths, actor["email"], ws, launch.OUTBOX)
        return {"approved": body.channels, "files": [p.name for p in paths], "mail": mail}

    @app.get("/api/media/predict/workspaces")
    def predict_workspaces(actor=Depends(session)):
        """The predict results there are: each run of the predict pipeline, newest first."""
        runs = sorted((p.name for p in PREDICT_RUNS.glob("*") if (p / "predict").is_dir() and NAME.match(p.name)), reverse=True) if PREDICT_RUNS.is_dir() else []
        return [{"id": r, "label": r[:19]} for r in runs]

    @app.get("/api/media/predict/{ws}/events")
    def predict_events(ws: str, language: str = Query("ta", pattern="^(ta|te|ml|kn)$"), actor=Depends(session)):
        """For each channel of the language: the coming events and the themes suggested for them."""
        if NAME.match(ws) and (PREDICT_RUNS / ws / "predict").is_dir():
            base, inputs = PREDICT_RUNS / ws, PREDICT_RUNS / ws / "in"
        else:
            raise HTTPException(404, "Workspace not found")
        meta = jload(inputs / "meta.json") or {}
        as_of = date.fromisoformat(meta["as_of_date"]) if meta.get("as_of_date") else None
        start = as_of + timedelta(days=int((meta.get("params") or {}).get("launch_offset_days", 7))) if as_of else None
        channels = []
        for c in [c for c in read(inputs / "channel/channels.csv") if c["language"] == language]:
            rows = read(base / "predict" / f"{c['channel_id']}_event_themes_predict.csv")
            channels.append({"channel_id": c["channel_id"], "name": c["name"], "genres": c["genres"], "events": rows, "run": bool(rows)})
        return {
            "workspace": ws,
            "language": language,
            "as_of": as_of.isoformat() if as_of else None,
            "launch_week": [start.isoformat(), (start + timedelta(days=6)).isoformat()] if start else None,
            "channels": channels,
        }

    @app.get("/api/media/trends/output")
    def trends_output(actor=Depends(session)):
        """What the Trends pipeline wrote: data/out/trend/trends.csv, counted by source, region and theme."""
        rows = read(TRENDS_CSV)
        by_source: dict[str, int] = {}
        by_region: dict[str, int] = {}
        themes: dict[str, dict] = {}
        for r in rows:
            by_source[r["source"]] = by_source.get(r["source"], 0) + 1
            by_region[r["region"]] = by_region.get(r["region"], 0) + 1
            for t in [x.strip() for x in r["theme"].split(";") if x.strip()]:
                e = themes.setdefault(t, {"theme": t, "records": 0, "views": 0.0, "sources": set(), "latest": ""})
                e["records"] += 1
                e["views"] += float(r["views"] or 0)
                e["sources"].add(r["source"])
                e["latest"] = max(e["latest"], r["date"])
        top = sorted(themes.values(), key=lambda e: (-e["records"], -e["views"], e["theme"]))
        ranked = {r["theme"]: r for r in read(calendar_themes.TREND / "trend_themes.csv")} if (calendar_themes.TREND / "trend_themes.csv").is_file() else {}
        return {
            "exists": TRENDS_CSV.is_file(),
            "path": "data/out/trend/trends.csv",
            "modified": datetime.fromtimestamp(TRENDS_CSV.stat().st_mtime).isoformat(timespec="minutes") if TRENDS_CSV.is_file() else None,
            "rows": len(rows),
            "by_source": by_source,
            "by_region": by_region,
            "themes": [
                {**e, "sources": sorted(e["sources"]), "description": ranked.get(e["theme"], {}).get("description", ""), "score": float(ranked[e["theme"]]["score"]) if e["theme"] in ranked and ranked[e["theme"]].get("score") else None}
                for e in top
            ],
        }

    @app.get("/api/media/trends/records")
    def trends_records(
        source: str = "",
        theme: str = "",
        region: str = "",
        q: str = Query("", max_length=100),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        actor=Depends(session),
    ):
        """The records of trends.csv, filtered by source, theme, region and a word of the title."""
        rows = [
            r
            for r in read(TRENDS_CSV)
            if (not source or r["source"] == source)
            and (not region or r["region"] == region)
            and (not theme or theme in [x.strip() for x in r["theme"].split(";")])
            and (not q or q.lower() in r["title"].lower())
        ]
        return {"total": len(rows), "items": rows[offset : offset + limit]}
