"""Commanders and their orders, and border provocations (commanderSchemes.py)."""
import contextlib
import io

from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def hours(sim, n):
    for _ in range(n):
        quiet(sim._advance_one_tick)


def commanded(sim, unit_id, province_id=None):
    unit = sim._find_unit_by_id(unit_id)
    person = sim.people_manager.get_person(unit.leader_id)
    if person is None:
        person = next(p for p in sim.people_manager.get_people_in_province(province_id or unit.location)
                      if p.get_age() > 25 and p.Personality != 0)
        quiet(unit.set_unit_leader, person.id)
        person.Unit = unit.id
    return unit, person


def test_a_trusting_commander_marches_at_once(sim):
    unit, person = commanded(sim, "unit7")
    person.loyalty = 90
    trust, parts = sim.order_trust(unit, 3)
    assert trust >= 50 and parts
    outcome, _ = quiet(sim.order_unit_move, unit.id, 3)
    assert outcome == "moving"
    assert sim._find_movement_index(unit.id) is not None


def test_a_doubtful_commander_stalls_and_moves_later(sim):
    unit, person = commanded(sim, "unit7")
    person.loyalty, person.Personality = 20, 3           # balanced: stalls, never loses orders
    trust, _ = sim.order_trust(unit, 3)
    assert 20 <= trust < 50
    outcomes = set()
    for _ in range(20):
        outcome, text = quiet(sim.order_unit_move, unit.id, 3)
        outcomes.add(outcome)
        if outcome == "stalled":
            break
        sim.tick_count += 1
    assert "stalled" in outcomes and "moving in" in text
    order = sim.stalled_orders[unit.id]
    assert sim.player_messages and sim.player_messages[-1] == text
    hours(sim, order["due"] - sim.tick_count + 1)
    assert unit.id not in sim.stalled_orders
    assert sim._find_movement_index(unit.id) is not None or unit.location == 3


def test_an_opportunist_loses_the_order_and_a_disloyal_one_refuses(sim):
    unit, person = commanded(sim, "unit7")
    saravistas = sim.politics.faction(4)
    person.loyalty, person.Personality = 0, 4
    person.faction, person.party = 4, saravistas.party       # a Blanco: no friend of the player
    assert sim.order_trust(unit, 3)[0] < 20
    seen = set()
    for _ in range(40):
        outcome, _ = quiet(sim.order_unit_move, unit.id, 3)
        seen.add(outcome)
        sim.tick_count += 1
    assert {"lost", "refused"} <= seen
    quiet(sim.order_unit_move, unit.id, 3)
    if unit.id in sim.lost_orders:
        report = sim.lost_orders[unit.id]["report"]
        hours(sim, report - sim.tick_count + 1)
        assert any("never arrived" in m for m in sim.player_messages)


def test_a_new_order_replaces_a_stalled_one(sim):
    unit, person = commanded(sim, "unit7")
    sim._schemes_state()
    sim.stalled_orders[unit.id] = {"destination": 3, "due": sim.tick_count + 10, "reason": "x",
                                   "commander": person.id}
    person.loyalty = 100
    quiet(sim.order_unit_move, unit.id, 3)
    assert unit.id not in sim.stalled_orders


def test_a_blanco_opportunist_on_the_border_provokes_argentina_into_a_regime_war(sim):
    unit, person = commanded(sim, "unit8")              # 2nd Cavalry Regiment, beside Chajari
    saravistas = sim.politics.faction(4)
    person.faction, person.party, person.Personality = 4, saravistas.party, 4
    assert sim._wants_foreign_hand(person) == "ARG"
    before = sim.diplomacy.relation("ARG", "URU")
    incidents = []
    for year in (1904, 1905, 1906):
        for month in range(1, 13):
            sim.current_year, sim.current_month = year, month
            sim.tick_count += 24 * 30
            if unit.leader_id != person.id:                # traced and relieved: put them back
                quiet(unit.set_unit_leader, person.id)
                person.Unit = unit.id
            incidents += quiet(sim.monthly_provocations)
            if any(w.active and w.kind == "regime" for w in sim.wars):
                break
        else:
            continue
        break
    assert incidents
    assert sim.diplomacy.relation("ARG", "URU") < before
    war = next(w for w in sim.wars if w.active and w.kind == "regime")
    assert "ARG" in war.side_a and "URU" in war.side_b
    assert sim.diplomacy.regime_aims[str(war.id)]["faction"] == 4
    count = len(incidents)
    quiet(sim.monthly_provocations)                       # no incidents once at war with them
    assert len(sim.provocations) == count


def test_a_loyal_or_governing_commander_does_not_provoke(sim):
    unit, person = commanded(sim, "unit8")
    person.Personality = 2
    assert sim._wants_foreign_hand(person) is None
    head = sim.people_manager.get_person(sim.politics.nation_politics("URU").head_of_state)
    person.faction, person.party, person.Personality = head.faction, head.party, 4
    assert sim._wants_foreign_hand(person) is None      # their faction holds the presidency
