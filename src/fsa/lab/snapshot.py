"""Dashboard data: the held-out results plus the load on the outage day, written to ui/public/snapshot.json."""

from __future__ import annotations

import json
from typing import Any

from fsa.core.settings import ROOT, settings
from fsa.gateway.sim import demand, lanes


def outage_day(seed: int) -> dict[str, Any]:
    c = settings().gateway
    start_h = int(c["outage"]["start_hour"])
    day0 = start_h // 24 * 24 * 60
    d = demand(seed)[day0 : day0 + 1440]
    step = 10
    rpm = [round(float(d[i : i + step].mean()), 1) for i in range(0, 1440, step)]
    cap = {ln.name: round(ln.rpm, 1) for ln in lanes("gateway")}
    return {
        "minute_step": step,
        "rpm": rpm,
        "capacity_rpm": cap,
        "outage_from_min": (start_h % 24) * 60,
        "outage_to_min": (start_h % 24 + int(c["outage"]["hours"])) * 60,
    }


def write_snapshot(split: str = "heldout") -> None:
    r = json.loads((ROOT / "results" / f"{split}.json").read_text())
    r["outage_day"] = outage_day(int(r["seeds"][0]))
    r["assumptions"] = {
        "downtime_eur_hour": settings().service["downtime_eur_hour"],
        "min_confidence": settings().engine["diagnosis"]["min_confidence"],
    }
    out = ROOT / "ui" / "public" / "snapshot.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, separators=(",", ":"), default=float))
