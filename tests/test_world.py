from fsa.world.fleet import build, fault, faults
from fsa.world.manuals import passages


def test_build_is_deterministic() -> None:
    a, b = build(3)[1], build(3)[1]
    assert [c.ticket for c in a] == [c.ticket for c in b]
    assert [c.log for c in a] == [c.log for c in b]


def test_truth_part_follows_the_real_revision(cases) -> None:  # type: ignore[no-untyped-def]
    for c in cases:
        if c.fault != "unlisted":
            assert c.part == fault(c.machine.model, c.fault).parts[c.machine.revision]


def test_world_has_the_messy_cases() -> None:
    ms, cs = build(2)
    assert any(c.fault == "unlisted" for c in cs)
    assert any(m.recorded_revision != m.revision for m in ms)
    assert any(c.log is None for c in cs)
    assert {c.lang for c in cs} == {"en", "nl", "de"}
    assert any(len(c.codes) > len(fault(c.machine.model, c.fault).codes) for c in cs if c.fault != "unlisted")


def test_error_codes_are_shared_between_faults() -> None:
    for fs in faults().values():
        codes = [c for f in fs for c in f.codes]
        assert len(set(codes)) < len(codes)


def test_manuals_have_superseded_bulletins_with_wrong_parts_for_new_revisions() -> None:
    old = [p for p in passages() if p.status == "superseded"]
    assert old
    for p in old:
        f = fault(p.model, p.fault)
        assert set(p.parts.values()) != set(f.parts.values())
