import pytest

from fsa.gateway.sim import demand, run


@pytest.fixture(scope="module")
def g():  # type: ignore[no-untyped-def]
    return run(1)


def test_load_has_a_weekday_peak() -> None:
    d = demand(1)
    assert d.max() > 4 * d.min() + 1 and len(d) == 720 * 60


def test_gateway_serves_everything_within_slo(g) -> None:  # type: ignore[no-untyped-def]
    assert g["gateway"]["failed"] == 0
    assert g["gateway"]["within_slo_share"] > 0.999


def test_single_deployments_fail_at_peak(g) -> None:  # type: ignore[no-untyped-def]
    assert g["payg_single"]["failed_share"] > 0.05
    assert g["ptu_only"]["failed_share"] > 0.01


def test_one_region_fails_in_the_outage(g) -> None:  # type: ignore[no-untyped-def]
    assert g["ptu_payg_one_region"]["outage_failed"] > 0
    assert g["gateway"]["outage_failed"] == 0


def test_breaker_avoids_waiting_on_a_dead_region(g) -> None:  # type: ignore[no-untyped-def]
    assert g["gateway_no_breaker"]["outage_p95_ms"] > 10 * g["gateway"]["outage_p95_ms"]


def test_ptu_with_spillover_is_cheaper_than_payg_alone(g) -> None:  # type: ignore[no-untyped-def]
    assert g["gateway"]["eur_month"] < g["payg_single"]["eur_month"]
