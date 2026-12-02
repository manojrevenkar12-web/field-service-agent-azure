"""Service manuals as retrievable passages: troubleshooting per error code, a repair procedure per fault with
its part table by revision and its safety steps, and old service bulletins that newer ones superseded."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache

from fsa.core.settings import settings
from fsa.world.fleet import faults

SIG_TEXT = {
    "temp_rise": "temperature rising before the stop",
    "pressure_drop": "pressure falling slowly",
    "current_spike": "motor current spikes",
    "vibration": "vibration increasing",
    "intermittent": "intermittent stops and restarts",
    "flow_drop": "coolant flow falling",
    "none": "no trend in the sensor log",
}


@dataclass(frozen=True)
class Passage:
    id: str
    model: str
    kind: str  # troubleshooting | procedure | bulletin
    text: str
    status: str = "current"  # current | superseded
    fault: str = ""
    codes: tuple[str, ...] = ()
    causes: tuple[str, ...] = ()
    parts: dict[str, str] = field(default_factory=dict)
    safety: tuple[str, ...] = ()


@cache
def passages() -> tuple[Passage, ...]:
    out: list[Passage] = []
    safety_text = settings().service["safety_classes"]
    for model, fs in faults().items():
        name = settings().fleet["models"][model]["name"]
        codes = sorted({c for f in fs for c in f.codes})
        for c in codes:
            causes = [f for f in fs if c in f.codes]
            lines = "; ".join(
                f"{f.name.replace('_', ' ')} (look for {SIG_TEXT[f.log]}"
                + (f", photo shows {', '.join(p.replace('_', ' ') for p in f.photo)})" if f.photo else ")")
                for f in causes
            )
            out.append(
                Passage(
                    f"{model}-TS-{c}",
                    model,
                    "troubleshooting",
                    f"{name} {model} error {c}. Possible causes: {lines}.",
                    codes=(c,),
                    causes=tuple(f.name for f in causes),
                )
            )
        for f in fs:
            table = ", ".join(f"revision {r}: {p}" for r, p in f.parts.items())
            steps = " ".join(f"Safety: {safety_text[x]}." for x in f.safety)
            out.append(
                Passage(
                    f"{model}-PR-{f.name}",
                    model,
                    "procedure",
                    f"{name} {model} repair procedure for {f.name.replace('_', ' ')}. Parts by revision: {table}. Time {f.hours} h. {steps}",
                    fault=f.name,
                    parts=dict(f.parts),
                    safety=f.safety,
                )
            )
            if len(set(f.parts.values())) > 1:
                first = next(iter(f.parts.values()))
                out.append(
                    Passage(
                        f"{model}-SB-{f.name}",
                        model,
                        "bulletin",
                        f"Service bulletin (2019) {model}: for {f.name.replace('_', ' ')} use part {first} on all units.",
                        status="superseded",
                        fault=f.name,
                        parts={r: first for r in f.parts},
                    )
                )
    return tuple(out)
