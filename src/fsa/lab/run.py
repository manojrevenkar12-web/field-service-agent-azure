"""Every case under every design, scored against the truth, plus a retrieval check on the manuals."""

from __future__ import annotations

from typing import Any

import numpy as np

from fsa.agent.tools import candidates, lookup_part
from fsa.core.rng import rng
from fsa.core.settings import settings
from fsa.lab.designs import DESIGNS
from fsa.lab.outcome import Outcome, outcome
from fsa.retrieval.hybrid import HybridIndex
from fsa.world.fleet import Case, build
from fsa.world.manuals import passages


def summarise(rows: list[Outcome]) -> dict[str, float]:
    n = len(rows)
    lat = [r.latency_s for r in rows]

    def mean(f: str) -> float:
        return float(np.mean([getattr(r, f) for r in rows]))

    return {
        "cases": n,
        "first_time_fix": mean("first_time_fix"),
        "right_fault": mean("right_fault"),
        "right_part": mean("right_part"),
        "wrong_parts": int(sum(r.wrong_part for r in rows)),
        "safety_missing": int(sum(r.safety_missing for r in rows)),
        "uncertified": int(sum(r.uncertified for r in rows)),
        "visits": mean("visits"),
        "downtime_h": mean("downtime_h"),
        "downtime_eur": mean("downtime_eur"),
        "engineer_eur": mean("engineer_eur"),
        "expert_minutes": mean("expert_minutes"),
        "model_eur": mean("model_eur"),
        "latency_p95_s": float(np.percentile(lat, 95)) if any(lat) else 0.0,
    }


def retrieval_eval(cases: list[Case], index: HybridIndex) -> list[dict[str, Any]]:
    """How often the right passages come back. Two kinds of query: the agent's structured one (model + error code,
    with filters) and the raw ticket text, as a chat assistant would search."""
    listed = [c for c in cases if c.fault != "unlisted"]
    k = settings().engine["retrieval"]["top_k"]
    rows = []
    for name, mode, filt in [
        ("Hybrid, filters", "hybrid", True),
        ("Keyword only, filters", "keyword", True),
        ("Vector only, no filters", "vector", False),
    ]:
        cause = part = 0
        for c in listed:
            cands, _ = candidates(index, c.machine.model, c.codes, mode=mode, filtered=filt)
            cause += c.fault in cands
            p, _ = lookup_part(index, c.machine.model, c.fault, c.machine.revision, mode=mode, filtered=filt)
            part += p == c.part
        rows.append({"search": name, "query": "model + error code", "cause_recall": cause / len(listed), "right_part": part / len(listed)})
    for name, mode in [
        ("Hybrid, model filter", "hybrid"),
        ("Keyword only, model filter", "keyword"),
        ("Vector only, model filter", "vector"),
    ]:
        hit = 0
        for c in listed:
            hs = index.search(c.ticket, k=k, model=c.machine.model, mode=mode)
            hit += any(c.fault in h.causes or h.fault == c.fault for h in hs)
        rows.append({"search": name, "query": "raw ticket text", "cause_recall": hit / len(listed), "right_part": None})
    return rows


def paired_ci(agent: list[Outcome], other: list[Outcome], seeds: list[int], n: int = 2000) -> dict[str, list[float]]:
    """95% bootstrap intervals for (agent - other) on the same cases: first-time-fix rate and downtime hours."""
    g = rng("bootstrap", *seeds)
    ftf = np.array([a.first_time_fix for a in agent], float) - np.array([o.first_time_fix for o in other], float)
    down = np.array([a.downtime_h for a in agent]) - np.array([o.downtime_h for o in other])
    idx = g.integers(0, len(ftf), size=(n, len(ftf)))
    f, d = ftf[idx].mean(1), down[idx].mean(1)
    return {
        "first_time_fix": [float(np.percentile(f, 2.5)), float(np.percentile(f, 97.5))],
        "downtime_h": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
    }


def run(seeds: list[int]) -> dict[str, Any]:
    index = HybridIndex(passages())
    cases: list[Case] = []
    for s in seeds:
        cases += build(s)[1]
    per: dict[str, list[Outcome]] = {d: [] for d in DESIGNS}
    example = None
    for c in cases:
        for d, fn in DESIGNS.items():
            wo = fn(c, index)
            per[d].append(outcome(c, wo))
            if d == "agent" and example is None and c.lang != "en" and c.photo and wo.expert_minutes == 0:
                example = {
                    "case": {"id": c.id, "ticket": c.ticket, "codes": c.codes, "revision": c.machine.revision},
                    "trace": wo.trace,
                    "work_order": {"fault": wo.fault, "part": wo.part, "safety": list(wo.safety)},
                    "truth": {"fault": c.fault, "part": c.part},
                }
    misses: dict[str, int] = {}
    for o, c in zip(per["agent"], cases, strict=True):
        if o.first_time_fix:
            continue
        if c.fault == "unlisted":
            why = "cause not in any manual"
        elif not o.right_fault:
            why = "wrong cause"
        elif c.machine.recorded_revision != c.machine.revision:
            why = "installed-base record shows the old revision"
        elif not o.right_part:
            why = "wrong part"
        else:
            why = "other"
        misses[why] = misses.get(why, 0) + 1
    paired = {d: paired_ci(per["agent"], per[d], seeds) for d in DESIGNS if d != "agent"}
    return {
        "seeds": seeds,
        "paired_vs_agent": paired,
        "agent_misses": dict(sorted(misses.items(), key=lambda x: -x[1])),
        "designs": {d: summarise(r) for d, r in per.items()},
        "retrieval": retrieval_eval(cases, index),
        "by_lang": {
            lang: summarise([o for o, c in zip(per["agent"], cases, strict=True) if c.lang == lang]) for lang in ("en", "nl", "de")
        },
        "example": example,
        "passages": len(passages()),
    }
