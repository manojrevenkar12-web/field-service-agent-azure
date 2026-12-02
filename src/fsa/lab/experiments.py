"""Dev and held-out runs: the case experiment and the gateway month, written to results/."""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from fsa.core.settings import ROOT, config_hash, settings
from fsa.gateway import sim
from fsa.lab.run import run


def run_split(split: str) -> dict[str, Any]:
    seeds = list(settings().engine["seeds"][split])
    out = run(seeds)
    per_seed = [sim.run(s) for s in seeds]
    out["gateway"] = {
        d: {k: (float(np.mean([p[d][k] for p in per_seed])) if per_seed[0][d][k] is not None else None) for k in per_seed[0][d]}
        for d in sim.DESIGNS
    }
    out["config_hash"] = config_hash()
    out["split"] = split
    path = ROOT / "results" / f"{split}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=1, default=str) + "\n")
    return out
