import numpy as np
import pytest

from fsa.agent import tools
from fsa.core.rng import rng
from fsa.world.fleet import fault, sensor_log


@pytest.mark.parametrize("sig", ["temp_rise", "pressure_drop", "current_spike", "vibration", "intermittent", "flow_drop"])
def test_parse_log_reads_strong_signatures(sig: str) -> None:
    reads = [tools.parse_log(sensor_log(sig, rng("t", sig, i))) for i in range(40)]
    assert reads.count(sig) >= 25  # a fault that barely shows before the stop may read as "none"...
    assert set(reads) <= {sig, "none"}  # ...but never as a different signature


def test_parse_log_quiet_machine_and_no_log() -> None:
    quiet = sum(tools.parse_log(sensor_log("none", rng("q", i))) == "none" for i in range(40))
    assert quiet >= 36
    assert tools.parse_log(None) is None


def test_diagnose_follows_the_evidence() -> None:
    cands = ["bearing_wear", "inlet_valve_stuck", "motor_winding"]
    d = tools.diagnose("VP-200", cands, ["E214"], "pressure_drop", None, [], 3.0)
    assert d.fault == "inlet_valve_stuck"
    d2 = tools.diagnose("VP-200", cands, ["E214"], "vibration", None, None, 3.0)
    assert d2.fault == "bearing_wear"
    assert abs(sum(d.scores.values()) - 1) < 1e-9


def test_diagnose_is_unsure_without_evidence() -> None:
    d = tools.diagnose("VP-200", ["bearing_wear", "inlet_valve_stuck", "motor_winding"], ["E214"], None, None, None, 3.0)
    assert d.confidence < 0.6


def test_lookup_part_reads_the_revision(index) -> None:  # type: ignore[no-untyped-def]
    part, p = tools.lookup_part(index, "VP-200", "oil_seal_leak", "B")
    assert part == fault("VP-200", "oil_seal_leak").parts["B"] and p is not None and p.status == "current"
    first, _ = tools.lookup_part(index, "VP-200", "oil_seal_leak", "B", check_revision=False)
    assert first == "VP-3305-01"


def test_filters_keep_superseded_bulletins_out(index) -> None:  # type: ignore[no-untyped-def]
    hits = index.search("CH-60 condenser fan part", k=20, model="CH-60")
    assert all(h.status == "current" and h.model == "CH-60" for h in hits)
    anyhits = index.search("CH-60 condenser fan part", k=40, current_only=False)
    assert any(h.status == "superseded" for h in anyhits)


def test_safety_comes_from_the_procedure(index) -> None:  # type: ignore[no-untyped-def]
    _, p = tools.lookup_part(index, "CH-60", "refrigerant_leak", "2")
    steps = tools.safety_plan(p)
    assert "refrigerant_cert" in steps and tools.required_certs(steps) == {"refrigerant_cert"}
    assert tools.safety_plan(None) == ("loto",)


def test_candidates_cover_every_cause_for_the_code(index) -> None:  # type: ignore[no-untyped-def]
    cands, found = tools.candidates(index, "PL-400", ["P19"])
    expected = {f for f in ("worn_belt", "photo_eye_dirty", "vacuum_gripper")}
    assert expected <= set(cands) and all("P19" in p.codes for p in found)
    assert np.all([isinstance(c, str) for c in cands])
