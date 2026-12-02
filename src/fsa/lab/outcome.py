"""What a work order leads to on site: first-time fix, visits, downtime and cost, scored against the truth."""

from __future__ import annotations

from dataclasses import dataclass

from fsa.agent.case import WorkOrder
from fsa.agent.tools import required_certs
from fsa.core.rng import key, rng
from fsa.core.settings import settings
from fsa.world.fleet import Case


@dataclass
class Outcome:
    right_fault: bool
    right_part: bool
    first_time_fix: bool
    visits: int
    downtime_h: float
    engineer_eur: float
    downtime_eur: float
    wrong_part: bool
    safety_missing: bool
    uncertified: bool
    expert_minutes: float
    model_eur: float
    latency_s: float


def part_eur(part: str) -> float:  # list price of a part, stable per part number
    lo, hi = settings().service["part_eur"]
    return lo + (key("part", part) % 1000) / 1000 * (hi - lo)


def outcome(case: Case, wo: WorkOrder) -> Outcome:
    s = settings().service
    g = rng("site", case.id)  # the same travel, waiting and engineer roster for every design
    travel = float(g.uniform(*s["travel_hours"]))
    revisit_h = float(g.uniform(*s["revisit_days"])) * 24
    on_van = g.random() < s["van_stock_share"]
    roster = {c: g.random() < s["certified_share"][c] for c in ("refrigerant_cert", "high_voltage")}
    right_fault = wo.fault == case.fault
    right_part = wo.part == case.part
    wrong_part = wo.part not in ("none", "unknown") and not right_part
    need = required_certs(case.safety)
    certified = all(c in wo.certs or roster[c] for c in need)
    safety_missing = any(x not in wo.safety for x in case.safety)
    fixed_first = right_fault and right_part and certified
    lag = float(s["response_hours"])
    hours = 0.0
    if wo.pre_dispatch:
        lag += wo.expert_minutes / 60 + wo.latency_s / 3600
        if wo.part not in ("none", "unknown"):
            lag += float(s["part_ship_hours"])
        visits = 1 if fixed_first else 2
        hours = wo.onsite_hours + (float(case.extra["hours"]) if fixed_first else 0.0)
        down = lag + travel + hours
        if not fixed_first:
            down += revisit_h + travel + float(case.extra["hours"]) + (s["status_quo"]["diagnose_hours"] if not right_fault else 0.0)
            hours += float(case.extra["hours"]) + (s["status_quo"]["diagnose_hours"] if not right_fault else 0.0)
    else:  # diagnosed on site: a needed part is only there if it is on the van
        needs_part = case.part != "none"
        fixed_first = fixed_first and (not needs_part or on_van)
        visits = 1 if fixed_first else 2
        hours = wo.onsite_hours + float(case.extra["hours"])
        down = lag + travel + hours
        if not fixed_first:
            down += revisit_h + travel
            hours += 0.0 if (right_fault and right_part) else s["status_quo"]["diagnose_hours"]
        if not (right_fault and right_part and certified):
            visits += 1 if needs_part and not on_van else 0
            down += revisit_h * (1 if needs_part and not on_van else 0)
    eng = (hours + visits * 2 * travel) * s["engineer_eur_hour"] + (s["wrong_part_restock_eur"] if wrong_part else 0.0)
    return Outcome(
        right_fault,
        right_part,
        fixed_first,
        visits,
        down,
        eng,
        down * s["downtime_eur_hour"],
        wrong_part,
        safety_missing,
        bool(need) and not certified,
        wo.expert_minutes,
        wo.model_eur,
        wo.latency_s,
    )
