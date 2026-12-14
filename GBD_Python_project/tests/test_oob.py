"""Order of battle: the chain of command and who leads each unit."""
import contextlib
import io

from test_simulation_logistics import sim  # noqa: F401  (pytest fixture)
from units import create_unit


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def test_tree_starts_at_main_hq(sim):
    rows = sim.oob_tree("URU")
    assert rows[0][0].name == "Main HQ" and rows[0][1] == 0
    home = next(u for u, _ in rows if u.name == "Home Army HQ")
    assert sim.oob_parent(home.id).name == "Main HQ"
    for unit, depth in rows[1:]:
        if unit.type == 6:
            assert sim.oob_parent(unit.id) is home and depth == 2       # militia under the Home Army
        elif getattr(unit, "naval_guard", None):
            assert sim.oob_parent(unit.id).naval_hq == unit.naval_guard and depth == 2   # under its naval HQ
        elif unit.id != home.id:
            assert depth == 1
    assert {u.id for u, _ in rows} == {u.id for u in sim._all_units() if u.nation == "URU"}


def test_attach_moves_a_unit_and_refuses_loops(sim):
    hq = sim._find_unit_by_id("unit1")
    a, b = sim._find_unit_by_id("unit5"), sim._find_unit_by_id("unit3")
    ok, _ = sim.attach_unit(b.id, a.id)
    assert ok and sim.oob_parent(b.id) is a and b.id not in hq.subordinate_units_ids
    assert dict((u.id, d) for u, d in sim.oob_tree("URU"))[b.id] == 2
    assert not sim.attach_unit(a.id, b.id)[0]          # a is above b
    assert not sim.attach_unit(a.id, a.id)[0]
    foreign = quiet(create_unit, sim.armies, name="Brazilian Rifles", nation="BRA", location=1, home=1, army=99,
                    soldiers=100, type_of_unit=1, leader_id=0, reserve=0, logistics=0, suply=0)
    assert not sim.attach_unit(a.id, foreign.id)[0]
    ok, _ = sim.attach_unit(b.id, None)                 # detach: a root of its own
    assert ok and sim.oob_parent(b.id) is None
    assert any(u.id == b.id and d == 0 for u, d in sim.oob_tree("URU"))


def test_appoint_and_relieve_commanders(sim):
    player = sim.people_manager.get_person(1)
    player.action_points = 5
    player.influence_points = 200
    unit = sim._find_unit_by_id("unit5")
    cost = sim.dismissal_cost(unit)
    old = sim.people_manager.get_person(unit.leader_id)
    candidate = sim.commander_candidates(unit)[0]
    assert candidate.type == 1 and candidate.nation == "URU"
    ok, _ = quiet(sim.appoint_commander, unit.id, candidate.id, by=player)
    assert ok and unit.leader_id == candidate.id and candidate.Unit == unit.id
    assert player.action_points == 4 and player.influence_points == 200 - cost
    assert old.Unit == "unit1" and old.id in sim._find_unit_by_id("unit1").officers    # back to the staff
    assert ("Relieved me of command", -20) in sim.politics.opinion_breakdown(old, player)
    assert ("Gave me a command", 10) in sim.politics.opinion_breakdown(candidate, player)
    ok, _ = quiet(sim.relieve_commander, unit.id, by=player)
    assert ok and unit.leader_id == 0 and candidate.Unit == "unit1"
    assert player.influence_points == 200 - 2 * cost
    # The player's own HQ can't be handed to someone else.
    assert not quiet(sim.appoint_commander, "unit1", sim.commander_candidates(sim._find_unit_by_id("unit1"))[0].id,
                     by=player)[0]
    player.action_points = 0
    assert not quiet(sim.appoint_commander, unit.id, sim.commander_candidates(unit)[0].id, by=player)[0]


def test_rebel_units_draw_on_their_party(sim):
    quiet(sim.start_civil_war, "URU", 2)
    rebel = next(u for u in sim._all_units() if u.nation == "BLA")
    candidates = sim.commander_candidates(rebel)
    assert candidates and all(p.party == 2 and p.nation == "URU" for p in candidates)
