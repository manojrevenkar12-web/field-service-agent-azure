"""The agent's tools. Each is ordinary code the model calls: the model reads, the tools decide."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from fsa.core.settings import settings
from fsa.retrieval.hybrid import HybridIndex
from fsa.world.fleet import faults
from fsa.world.manuals import Passage


def parse_log(log: dict[str, list[float]] | None) -> str | None:
    """Detect the sensor signature before the stop: compare the last quarter with the first half."""
    if log is None:
        return None

    def delta(k: str) -> float:
        v = np.array(log[k])
        return float(v[-len(v) // 4 :].mean() - v[: len(v) // 2].mean())

    if sum(log["restarts"]) >= 2:
        return "intermittent"
    if max(log["current_a"][-2:]) - float(np.median(log["current_a"])) > 4:
        return "current_spike"
    checks = [
        ("temp_rise", delta("temp_c") / 1.5),
        ("pressure_drop", -delta("pressure_bar") / 0.08),
        ("vibration", delta("vibration_mm_s") / 0.25),
        ("flow_drop", -delta("flow_l_min") / 1.0),
    ]
    name, z = max(checks, key=lambda x: x[1])
    return name if z > 4 else "none"


def candidates(
    index: HybridIndex, model: str, codes: list[str], mode: str = "hybrid", filtered: bool = True
) -> tuple[list[str], list[Passage]]:
    """Retrieve the troubleshooting passages for the error codes; the causes they list are the candidates."""
    k = settings().engine["retrieval"]["top_k"]
    found: list[Passage] = []
    for c in codes:
        hits = index.search(
            f"{model} error {c} possible causes",
            k=k,
            model=model if filtered else None,
            current_only=filtered,
            kind="troubleshooting" if filtered else None,
            mode=mode,
        )
        found += [h for h in hits if c in h.codes and h.model == model]
    out: list[str] = []
    for p in found:
        out += [x for x in p.causes if x not in out]
    return out, found


@dataclass
class Diagnosis:
    fault: str
    confidence: float
    scores: dict[str, float] = field(default_factory=dict)


def diagnose(
    model: str, cands: list[str], codes: list[str], log_sig: str | None, symptom: str | None, photo: list[str] | None, wear_age: float
) -> Diagnosis:
    """Weigh the evidence for each candidate cause and turn it into a probability."""
    w = settings().engine["diagnosis"]["weights"]
    by_name = {f.name: f for f in faults()[model]}
    scores: dict[str, float] = {}
    for n in cands:
        f = by_name[n]
        s = sum(w["code"] if c in f.codes else -1.5 * w["code"] for c in codes)
        if log_sig is not None:
            s += w["log"] if log_sig == f.log else (0.0 if log_sig == "none" and f.log != "none" else -0.6 * w["log"])
        if symptom is not None and symptom != "none":
            s += 0.4 * w["log"] if symptom == f.log else -0.2 * w["log"]
        if photo is not None:
            s += sum(w["photo"] if x in f.photo else -0.5 * w["photo"] for x in photo)
            s -= sum(0.5 * w["photo"] for x in f.photo if x not in photo)
        wear = 1.0 + 0.08 * wear_age if any(t in n for t in ("bearing", "belt", "seal", "brake", "gearbox")) else 1.0
        s += w["prior"] * math.log(f.freq * wear)
        scores[n] = s
    if not scores:
        return Diagnosis("", 0.0)
    m = max(scores.values())
    z = {k: math.exp(v - m) for k, v in scores.items()}
    tot = sum(z.values())
    probs = {k: v / tot for k, v in z.items()}
    best = max(probs, key=lambda k: probs[k])
    return Diagnosis(best, probs[best], probs)


def lookup_part(
    index: HybridIndex, model: str, fault_name: str, revision: str, check_revision: bool = True, mode: str = "hybrid", filtered: bool = True
) -> tuple[str, Passage | None]:
    """Find the repair procedure and read the part for this machine's hardware revision."""
    hits = index.search(
        f"{model} repair procedure {fault_name.replace('_', ' ')} parts by revision",
        k=settings().engine["retrieval"]["top_k"],
        model=model if filtered else None,
        current_only=filtered,
        mode=mode,
    )
    p = next((h for h in hits if h.fault == fault_name and h.model == model), None)
    if p is None:
        return "unknown", None
    part = p.parts.get(revision, "unknown") if check_revision else next(iter(p.parts.values()))
    return part, p


def safety_plan(p: Passage | None) -> tuple[str, ...]:
    """Safety steps come from the procedure's safety classes, never from generated text."""
    return p.safety if p is not None else ("loto",)


def required_certs(steps: tuple[str, ...]) -> set[str]:
    return {s for s in steps if s in ("refrigerant_cert", "high_voltage")}
