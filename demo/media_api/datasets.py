"""Register immutable input snapshots of the FAST pipeline: a copy of a folder like data/out/in, named by the hash of its files."""

import csv
import errno
import hashlib
import json
import secrets
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Files a FAST input folder must have (paths inside the folder). Anything else in it is copied too.
REQUIRED = (
    "meta.json",
    "schedule_settings.json",
    "break_rules.json",
    "ad_demand.json",
    "ad_tiers.json",
    "time_demand.json",
    "drop_categories.json",
    "titles.csv",
    "titles_regional.csv",
    "viewing_monthly.csv",
    "channel/channels.csv",
    "channel/telecast_history.csv",
    "trend/trend_themes.csv",
    "trend/theme_mapping.csv",
    "trend/trends.csv",
    "calendar/events.csv",
    "rights/rights_decisions.csv",
    "rights/title_rights_scope.csv",
    "rights/contract_scope.csv",
    "rights/title_contracts.csv",
)


def public_files(folder: Path) -> list[Path]:
    """Every file of the folder, none outside it, none from a `_key` folder."""
    folder = folder.resolve()
    files = []
    for file in sorted(folder.rglob("*")):
        if not file.is_file() or file.name.startswith(".") or "__pycache__" in file.parts:
            continue
        if not file.resolve().is_relative_to(folder) or "_key" in file.resolve().parts:
            raise ValueError("A file escapes the dataset folder")
        files.append(file)
    return files


def fingerprint(folder: Path) -> str:
    folder = folder.resolve()
    digest = hashlib.sha256()
    for file in public_files(folder):
        digest.update(file.relative_to(folder).as_posix().encode())
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def code_fingerprint() -> str:
    digest = hashlib.sha256()
    files = [ROOT / "usecase/tools.py", ROOT / "usecase/usecase.yaml", ROOT / "usecase/run.py"]
    files += sorted((ROOT / "blocks").glob("*/block.py")) + sorted((ROOT / "blocks").glob("*/manifest.yaml"))
    files += [ROOT / "usecase/predict.yaml", ROOT / "usecase/trends.yaml"]
    files += sorted((ROOT / "fastlib").glob("*.py")) + sorted((ROOT / "prompts").glob("*.md")) + [ROOT / "fastlib/defaults.json"]
    files += sorted((ROOT / "contract").glob("*.py")) + sorted((ROOT / "demo/media_api").glob("*.py")) + [ROOT / "uv.lock"]
    for file in files:
        digest.update(file.relative_to(ROOT).as_posix().encode())
        digest.update(file.read_bytes())
    return digest.hexdigest()


def register(relative: str, state_dir: Path) -> dict:
    state_dir = state_dir.resolve()
    folder = (ROOT / relative).resolve()
    if not folder.is_relative_to((ROOT / "data").resolve()) or "_key" in folder.parts:
        raise ValueError("Choose an existing input folder under data/")
    missing = [name for name in REQUIRED if not (folder / name).is_file()]
    if missing:
        raise ValueError(f"Missing in the input folder: {', '.join(missing)}")
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if meta.get("statement") != 7:
        raise ValueError("Statement 7 metadata is required")
    date.fromisoformat(meta["as_of_date"])
    files = public_files(folder)
    digest = fingerprint(folder)
    inventory = {}
    for name in REQUIRED:
        if name.endswith(".csv"):
            with (folder / name).open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
                    raise ValueError(f"{name}: expected a header row with unique columns")
                inventory[Path(name).stem] = sum(1 for _ in reader)
    if fingerprint(folder) != digest:
        raise ValueError("Source dataset changed during validation")
    snapshot = state_dir / "datasets" / digest
    if not snapshot.exists():
        staging = state_dir / "datasets" / (digest + ".staging-" + secrets.token_hex(4))
        for source in files:
            dest = staging / source.relative_to(folder)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        if fingerprint(staging) != digest:
            raise ValueError("Dataset changed during snapshot registration")
        try:
            staging.rename(snapshot)
        except OSError as exc:
            # Another request registered the same data first; use theirs if it is the same.
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY) or not snapshot.exists():
                raise
            if fingerprint(snapshot) != digest:
                raise ValueError("Concurrent registration produced a conflicting snapshot") from None
            shutil.rmtree(staging, ignore_errors=True)
    if fingerprint(snapshot) != digest:
        raise ValueError("Registered dataset snapshot changed")
    return {"fingerprint": digest, "path": str(snapshot), "source": relative, "meta": meta, "inventory": inventory, "schema_version": 1}
