"""Command line: `fsa dev`, `fsa heldout`, `fsa report`, `fsa snapshot`, `fsa serve`."""

from __future__ import annotations

import argparse
import json
import sys

from fsa.core.settings import ROOT


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="fsa", description="Field-service agent on Azure")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dev", help="run the dev seeds (for tuning)")
    h = sub.add_parser("heldout", help="run the held-out seeds once")
    h.add_argument("--force", action="store_true", help="rebuild a lost results file even though the run is locked")
    sub.add_parser("report", help="write held-out results into README.md")
    sub.add_parser("snapshot", help="write ui/public/snapshot.json from held-out results")
    sub.add_parser("worker", help="take cases from the Service Bus queue (env: FSA_SB_NAMESPACE, FSA_SB_QUEUE)")
    s = sub.add_parser("serve", help="run the API")
    s.add_argument("--port", type=int, default=8080)
    a = p.parse_args(argv)

    if a.cmd == "dev":
        from fsa.lab.experiments import run_split

        out = run_split("dev")
        keys = ("first_time_fix", "right_fault", "wrong_parts", "safety_missing", "downtime_h", "expert_minutes", "model_eur")
        print(json.dumps({d: {k: round(v[k], 3) for k in keys} for d, v in out["designs"].items()}, indent=1))
    elif a.cmd == "heldout":
        if (ROOT / "results" / "heldout.lock.json").exists() and not a.force:
            sys.exit("held-out run is locked; it runs once (use --force only to rebuild a lost file)")
        from fsa.lab.experiments import run_split

        run_split("heldout")
        print("results/heldout.json written; run `python scripts/lock.py` once to seal it", file=sys.stderr)
    elif a.cmd == "report":
        from fsa.lab.report import write_readme

        write_readme(json.loads((ROOT / "results" / "heldout.json").read_text()))
    elif a.cmd == "snapshot":
        from fsa.lab.snapshot import write_snapshot

        write_snapshot()
    elif a.cmd == "worker":
        import os

        from fsa.api.app import CaseIn, process
        from fsa.api.worker import work_once
        from fsa.azure.identity import WorkloadIdentity
        from fsa.azure.servicebus import CaseQueue

        q = CaseQueue(
            os.environ["FSA_SB_NAMESPACE"], os.environ.get("FSA_SB_QUEUE", "cases"), token=WorkloadIdentity().provider("servicebus")
        )
        while True:
            work_once(
                q,
                lambda body: process(CaseIn(**body)),
                lambda wo: print(json.dumps({k: v for k, v in wo.items() if k != "trace"}), flush=True),
            )
    elif a.cmd == "serve":
        import uvicorn

        from fsa.api.app import app

        uvicorn.run(app, host="0.0.0.0", port=a.port)


if __name__ == "__main__":
    main()
