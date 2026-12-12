"""Incursions: troops of a nation at war on neutral land (incursions.py)."""
import contextlib
import io

import incursions
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def rising(sim):
    return quiet(sim.start_civil_war, "URU", 2)


def foreign_province(sim, host):
    """A land province the host controls, with none of the host's own units in it."""
    return next(p.province_id for p in sim.game_map.provinceObjects
                if not p.iswater and sim._get_root_nation_tag(p.controller) == host)


def rebel_unit(sim):
    return next(u for u in sim._all_units() if u.nation == "BLA" and u.type in (1, 2) and u.soldiers > 0)


def days(sim, count):
    for _ in range(count):
        quiet(sim.incursions.daily_tick)
        sim.tick_count += 24


def test_a_unit_passing_through_is_left_alone_for_a_day(sim):
    rising(sim)
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")
    assert sim.incursions.host_of(unit) == "ARG"
    days(sim, 1)
    assert unit.soldiers > 0 and not sim.incursions.history


def test_a_backer_interns_the_troops_of_its_side(sim):
    rising(sim)
    unit = rebel_unit(sim)
    men = int(unit.soldiers)
    unit.location = foreign_province(sim, "ARG")       # Argentina backs the Saravistas
    days(sim, 2)
    assert sim.incursions.history[-1][-1] == "intern"
    assert sim._find_unit_by_id(unit.id) is None
    assert sim.combat.prisoners["ARG"]["BLA"] >= men
    assert sim.incursions.pressure["ARG"] == incursions.INCURSION_PRESSURE
    entry = sim.diplomacy.entry("URU", "ARG")
    _, parts = sim.diplomacy.pressure(entry)
    assert any(reason.startswith("Foreign troops") for reason, _ in parts)


def test_a_strong_host_that_backs_no_one_there_drives_them_out(sim):
    rising(sim)
    unit = rebel_unit(sim)
    province = foreign_province(sim, "BRA")             # Brazil backs the Batllistas, not the rising
    unit.location = province
    unit.soldiers = 10
    host_units = [u for u in sim._all_units() if sim._get_root_nation_tag(u.nation) == "BRA" and u.type in (1, 2, 3)]
    if host_units:
        host_units[0].location = province
        host_units[0].soldiers = 5000
    days(sim, 2)
    assert sim.incursions.history[-1][-1] == "attack"
    assert sim.at_war("BRA", "BLA")
    assert not sim.combat.capture(province, unit)        # a clash takes no land


def test_the_clash_ends_once_the_intruders_are_gone(sim):
    rising(sim)
    unit = rebel_unit(sim)
    home = unit.location
    sim.incursions.clashes[("BRA", "BLA")] = 0
    assert sim.at_war("BRA", "BLA")
    unit.location = home
    days(sim, 1)
    assert not sim.incursions.clashing("BRA", "BLA")


def test_the_player_decides_for_their_own_land(sim):
    rising(sim)
    sim.player_nation = "ARG"
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")
    sim.pause = lambda: None
    days(sim, 2)
    fired = sim.events.current()
    assert fired is not None and fired.event.id.startswith("incursion_")
    quiet(sim.events.choose, 0)                          # intern them
    assert sim._find_unit_by_id(unit.id) is None


def test_interned_men_and_officers_go_home_when_the_war_ends(sim):
    war = rising(sim)
    unit = rebel_unit(sim)
    leader = sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
    unit.location = foreign_province(sim, "ARG")
    days(sim, 2)
    if leader is not None and leader.Personality != 0:
        assert leader.prisoner_of == "ARG" and leader.interned
    war.active = False
    days(sim, 1)
    assert not sim.incursions.interned
    assert not sim.combat.prisoners["ARG"].get("BLA")
    if leader is not None and leader.Personality != 0:
        assert leader.prisoner_of is None
