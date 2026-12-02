"""Machines, their faults, the service manuals and the cases that come in, each with its own truth.

A case is what a customer reports (a short ticket, sometimes in Dutch or German), the machine's error log
and sensor trend, and often a technician's photo. The truth is the fault, the part for that machine's
hardware revision, and the safety steps the repair needs. Designs only see the case and the manuals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from typing import Any

import numpy as np

from fsa.core.rng import rng
from fsa.core.settings import settings

SIGNATURES = ["temp_rise", "pressure_drop", "current_spike", "vibration", "intermittent", "flow_drop", "none"]
PHOTO_SIGNS = ["oil_leak", "burnt_connector", "ice_on_coil", "dirty_coil", "worn_belt", "worn_cup", "loose_cable"]


@dataclass(frozen=True)
class Fault:
    model: str
    name: str
    codes: tuple[str, ...]
    log: str
    photo: tuple[str, ...]
    parts: dict[str, str]
    safety: tuple[str, ...]
    hours: float
    freq: float


@cache
def faults() -> dict[str, list[Fault]]:
    out: dict[str, list[Fault]] = {}
    for model, m in settings().fleet["models"].items():
        out[model] = [
            Fault(
                model,
                n,
                tuple(f["codes"]),
                f["log"],
                tuple(p for p in f["photo"] if p != "none"),
                {str(k): str(v) for k, v in f["parts"].items()},
                tuple(f["safety"]),
                float(f["hours"]),
                float(f["freq"]),
            )
            for n, f in m["faults"].items()
        ]
    return out


def fault(model: str, name: str) -> Fault:
    return next(f for f in faults()[model] if f.name == name)


@dataclass
class Machine:
    serial: str
    model: str
    revision: str
    customer: str
    age_years: float
    recorded_revision: str = ""  # what the installed-base record says; usually the same as `revision`

    def __post_init__(self) -> None:
        self.recorded_revision = self.recorded_revision or self.revision


@dataclass
class Case:
    id: str
    machine: Machine
    lang: str
    ticket: str
    codes: list[str]
    log: dict[str, list[float]] | None  # sensor -> hourly values before the stop (None = machine not connected)
    photo: list[str] | None  # what is visible on the technician's photo (None = no photo)
    # truth
    fault: str = ""
    part: str = ""
    safety: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)


TICKET = {
    "en": "Our {name} ({serial}) stopped during the shift with {codes}. {symptom}",
    "nl": "Onze {name} ({serial}) is tijdens de dienst gestopt met {codes}. {symptom}",
    "de": "Unsere {name} ({serial}) ist während der Schicht mit {codes} stehen geblieben. {symptom}",
}
SYMPTOM = {
    "temp_rise": {
        "en": "It was running hot before it stopped.",
        "nl": "Hij werd warm voordat hij stopte.",
        "de": "Sie wurde vorher sehr warm.",
    },
    "pressure_drop": {"en": "Pressure dropped slowly.", "nl": "De druk zakte langzaam.", "de": "Der Druck fiel langsam ab."},
    "current_spike": {"en": "The breaker almost tripped.", "nl": "De zekering sloeg bijna uit.", "de": "Die Sicherung hat fast ausgelöst."},
    "vibration": {"en": "It became noisy and vibrated.", "nl": "Hij maakte lawaai en trilde.", "de": "Sie wurde laut und vibrierte."},
    "intermittent": {
        "en": "It stops now and then and restarts.",
        "nl": "Hij stopt af en toe en start weer.",
        "de": "Sie stoppt ab und zu und läuft wieder an.",
    },
    "flow_drop": {
        "en": "Less water seems to flow.",
        "nl": "Er lijkt minder water te stromen.",
        "de": "Es scheint weniger Wasser zu fließen.",
    },
    "none": {"en": "No other symptoms.", "nl": "Verder geen symptomen.", "de": "Sonst keine Auffälligkeiten."},
}


def sensor_log(sig: str, g: np.random.Generator, hours: int = 12) -> dict[str, list[float]]:
    """Hourly sensor values; the fault's signature shows in the last hours, with noise."""
    t = np.arange(hours)
    base = {
        "temp_c": 55 + g.normal(0, 1.5, hours),
        "pressure_bar": 4.0 + g.normal(0, 0.08, hours),
        "current_a": 18 + g.normal(0, 0.6, hours),
        "vibration_mm_s": 2.0 + g.normal(0, 0.25, hours),
        "flow_l_min": 40 + g.normal(0, 1.0, hours),
        "restarts": np.zeros(hours),
    }
    ramp = np.clip(t - hours * 0.5, 0, None)
    strength = float(g.uniform(0.15, 1.4))  # some faults barely show before the stop
    if sig == "temp_rise":
        base["temp_c"] += ramp * 3.0 * strength
    elif sig == "pressure_drop":
        base["pressure_bar"] -= ramp * 0.18 * strength
    elif sig == "current_spike":
        base["current_a"][-2:] += 9 * strength
    elif sig == "vibration":
        base["vibration_mm_s"] += ramp * 0.9 * strength
    elif sig == "flow_drop":
        base["flow_l_min"] -= ramp * 2.5 * strength
    elif sig == "intermittent":
        idx = g.choice(np.arange(hours // 2, hours), size=3, replace=False)
        base["restarts"][idx] = 1
    return {k: [round(float(x), 2) for x in v] for k, v in base.items()}


def build(seed: int) -> tuple[list[Machine], list[Case]]:
    s = settings().fleet
    g = rng(seed, "fleet")
    models = list(s["models"])
    machines = []
    for i in range(int(s["fleet_size"])):
        m = models[int(g.integers(len(models)))]
        revs = s["models"][m]["revisions"]
        rev = str(revs[1] if g.random() < s["new_revision_share"] else revs[0])
        recorded = str(revs[0]) if rev == str(revs[1]) and g.random() < s["stale_revision_share"] / s["new_revision_share"] else rev
        machines.append(
            Machine(f"{m}-{seed:02d}{i:04d}", m, rev, f"C{int(g.integers(s['customers'])):02d}", float(g.uniform(0.5, 12)), recorded)
        )
    langs = list(s["languages"])
    lp = np.array([s["languages"][x] for x in langs])
    cases = []
    for j in range(int(s["cases_per_seed"])):
        mach = machines[int(g.integers(len(machines)))]
        fs = faults()[mach.model]
        p = np.array([f.freq for f in fs])
        # older machines wear: bearings, belts, seals and brakes are likelier
        wear = np.array(
            [1.0 + 0.08 * mach.age_years if any(w in f.name for w in ("bearing", "belt", "seal", "brake", "gearbox")) else 1.0 for f in fs]
        )
        p = p * wear
        f = fs[int(g.choice(len(fs), p=p / p.sum()))]
        unlisted = g.random() < s["unlisted_share"]
        codes = list(f.codes[: 1 + int(g.random() < 0.5)])
        if g.random() < s["spurious_code_share"]:
            other = sorted({c for x in fs for c in x.codes} - set(f.codes))
            codes.append(str(g.choice(other)))
        lang = langs[int(g.choice(len(langs), p=lp / lp.sum()))]
        name = s["models"][mach.model]["name"]
        said = f.log if g.random() < 0.6 else "none"  # customers often describe nothing useful
        ticket = TICKET[lang].format(name=name, serial=mach.serial, codes=", ".join(codes), symptom=SYMPTOM[said][lang])
        photo = None
        if g.random() < 0.7:
            photo = [str(g.choice(PHOTO_SIGNS))] if unlisted and g.random() < 0.4 else ([] if unlisted else list(f.photo))
        sig = str(g.choice(SIGNATURES)) if unlisted else f.log
        log: dict[str, list[float]] | None = sensor_log(sig, g)
        if g.random() < s["unconnected_share"]:
            log = None
        if unlisted:
            cases.append(
                Case(
                    f"S{seed:02d}-{j:04d}",
                    mach,
                    lang,
                    ticket,
                    codes,
                    log,
                    photo,
                    "unlisted",
                    "unknown",
                    ("loto",),
                    {"said": said, "log": sig, "hours": 3.0},
                )
            )
        else:
            cases.append(
                Case(
                    f"S{seed:02d}-{j:04d}",
                    mach,
                    lang,
                    ticket,
                    codes,
                    log,
                    photo,
                    f.name,
                    f.parts[mach.revision],
                    f.safety,
                    {"said": said, "log": f.log, "hours": f.hours},
                )
            )
    return machines, cases
