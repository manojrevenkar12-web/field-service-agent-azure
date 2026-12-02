import pytest

from fsa.lab.designs import DESIGNS
from fsa.lab.outcome import outcome
from fsa.lab.run import run


@pytest.fixture(scope="module")
def res():  # type: ignore[no-untyped-def]
    return run([1])


def test_agent_beats_status_quo_and_chatbot(res) -> None:  # type: ignore[no-untyped-def]
    d = res["designs"]
    assert d["agent"]["first_time_fix"] > d["status_quo"]["first_time_fix"] + 0.3
    assert d["agent"]["first_time_fix"] > d["rag_chatbot"]["first_time_fix"] + 0.3
    assert d["agent"]["downtime_h"] < d["status_quo"]["downtime_h"]
    assert d["agent"]["safety_missing"] <= 2


def test_ablations_move_the_metric_they_should(res) -> None:  # type: ignore[no-untyped-def]
    d = res["designs"]
    assert d["no_revision_check"]["wrong_parts"] > 2 * d["agent"]["wrong_parts"]
    assert d["no_safety_rules"]["safety_missing"] > 10 * max(d["agent"]["safety_missing"], 1)
    assert d["no_safety_rules"]["uncertified"] > d["agent"]["uncertified"]
    assert d["no_expert_handoff"]["first_time_fix"] < d["agent"]["first_time_fix"]
    assert d["plain_vector_search"]["expert_minutes"] > d["agent"]["expert_minutes"]


def test_retrieval_filters_matter(res) -> None:  # type: ignore[no-untyped-def]
    r = {(x["search"], x["query"]): x for x in res["retrieval"]}
    assert r[("Hybrid, filters", "model + error code")]["cause_recall"] == 1.0
    assert r[("Vector only, no filters", "model + error code")]["cause_recall"] < 0.8
    assert (
        r[("Keyword only, model filter", "raw ticket text")]["cause_recall"]
        > r[("Vector only, model filter", "raw ticket text")]["cause_recall"]
    )


def test_same_luck_for_every_design(index, cases) -> None:  # type: ignore[no-untyped-def]
    c = cases[10]
    a = outcome(c, DESIGNS["agent"](c, index))
    b = outcome(c, DESIGNS["agent"](c, index))
    assert a == b
