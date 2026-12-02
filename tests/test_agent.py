from fsa.agent.case import Options, run_agent
from fsa.world.fleet import Case, Machine


def test_agent_trace_has_every_tool(index, cases) -> None:  # type: ignore[no-untyped-def]
    wo = run_agent(cases[3], index)
    tools = [s["tool"] for s in wo.trace]
    for t in (
        "extract_symptom",
        "parse_log",
        "read_photo",
        "search_manuals",
        "diagnose",
        "lookup_part",
        "safety_plan",
        "create_work_order",
    ):
        assert t in tools
    assert wo.model_eur > 0 and wo.latency_s > 0


def test_uncertain_case_goes_to_an_expert(index) -> None:  # type: ignore[no-untyped-def]
    c = Case(
        "x",
        Machine("VP-1", "VP-200", "A", "c", 3.0),
        "en",
        "Stopped with E214. No other symptoms.",
        ["E214"],
        None,
        None,
        "bearing_wear",
        "VP-4410-01",
        ("loto", "hot_surface"),
    )
    wo = run_agent(c, index)
    assert wo.expert_minutes > 0 and any(s["tool"] == "expert_handoff" for s in wo.trace)
    live = run_agent(c, index, Options(simulated_expert=False))
    assert live.status == "awaiting_expert"
    off = run_agent(c, index, Options(expert_handoff=False))
    assert off.expert_minutes == 0 and off.status == "ready"


def test_refrigerant_job_needs_certified_engineer(index) -> None:  # type: ignore[no-untyped-def]
    log = {
        "temp_c": [55.0] * 12,
        "pressure_bar": [4.0] * 6 + [3.6, 3.2, 2.8, 2.4, 2.0, 1.6],
        "current_a": [18.0] * 12,
        "vibration_mm_s": [2.0] * 12,
        "flow_l_min": [40.0] * 12,
        "restarts": [0.0] * 12,
    }
    c = Case(
        "y",
        Machine("CH-1", "CH-60", "2", "c", 3.0),
        "nl",
        "Gestopt met C21, C40.",
        ["C21", "C40"],
        log,
        ["ice_on_coil", "oil_leak"],
        "refrigerant_leak",
        "CH-1100-01",
        ("refrigerant_cert", "loto"),
    )
    wo = run_agent(c, index)
    assert wo.fault == "refrigerant_leak" and wo.part == "CH-1100-01"
    assert "refrigerant_cert" in wo.certs and "loto" in wo.safety
