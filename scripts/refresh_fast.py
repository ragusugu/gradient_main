"""Refreshes the FAST pipeline's current results (data/out/output) with the agent off: the rules decide, so it is free and takes seconds.

    make refresh-fast

It runs usecase/usecase.yaml into runs/fast/run, then copies that run's output/ over data/out/output/. For the agent's results run the
pipeline with the agent on (make run-fast, slow and paid) and copy its output/ the same way.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from usecase.run import ROOT, run_usecase

RUN = "runs/fast/run"


def main() -> int:
    shutil.rmtree(
        ROOT / RUN, ignore_errors=True
    )  # a run folder keeps its own copy of the input: start from the current one
    result = run_usecase(
        Path("usecase/usecase.yaml"),
        overrides={
            "filter": {"run_dir": RUN, "use_agent": False},
            "week": {"use_agent": False},
            "ads": {"use_agent": False},
        },
        approve="auto",
        unattended=True,
        write_record=False,
    )
    if result.record.status != "ok":
        print(f"the run did not finish: {result.record.status}")
        return 1
    target = ROOT / "data/out/output"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(ROOT / RUN / "output", target)
    print(f"data/out/output refreshed from {RUN}/output")
    return 0


if __name__ == "__main__":
    sys.exit(main())
