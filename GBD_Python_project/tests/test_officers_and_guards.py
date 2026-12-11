"""Officers in units, the Main HQ staff, guards around the map and the Home Army HQ."""
import contextlib
import io

from guards import guard_size, GUARD_MIN_POPULATION
from simulation import OFFICER_MEN
from test_simulation_logistics import sim  # noqa: F401  (pytest fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def test_guards_placed_around_the_map(sim):
    militia = [u for u in sim._all_units() if u.type == 6]
    homes = [u.home for u in militia]
    assert len(homes) == len(set(homes))                       # one per province
    assert {u.nation for u in militia} >= {"URU", "RGS", "ARG"}
    for unit in sim.guards:
        province = sim.game_map.get_province_object_by_id(unit.home)
        assert int(province.population) >= GUARD_MIN_POPULATION
        assert unit.soldiers == guard_size(province.population) and unit.id in province.units_in_here
    assert guard_size(250000) == 600 and guard_size(10000) == 50


def test_home_army_hq_holds_the_militia(sim):
    main = sim.main_hq_for("URU")
    home = next(u for u in sim._all_units() if u.nation == "URU" and u.name == "Home Army HQ")
    assert home.id in main.subordinate_units_ids
    uru_militia = {u.id for u in sim._all_units() if u.nation == "URU" and u.type == 6}
    assert set(home.subordinate_units_ids) == uru_militia
    assert not uru_militia & set(main.subordinate_units_ids)


def test_officers_are_capped_by_size_and_rest_join_the_staff(sim):
    main = sim.main_hq_for("URU")
    for unit in sim._all_units():
        cap = sim.officer_cap(unit)
        if unit is main:
            assert cap is None
        elif unit.type != 5:
            assert cap == max(1, unit.soldiers // OFFICER_MEN)
        if cap is not None:
            assert len(unit.officers) <= cap
        for person in sim.officers_of(unit):
            assert person.age >= 18 and person.rank is not None and person.Unit == unit.id
    # Every adult officer of Uruguay has a posting; cadets have none.
    for person in sim.people_manager.people_list[2:]:
        if person.nation == "URU" and person.type == 1 and person.alive:
            if person.age >= 18:
                assert person.Unit, person.name
            else:
                assert not person.Unit


def test_add_and_remove_officers(sim):
    main = sim.main_hq_for("URU")
    unit = sim._find_unit_by_id("unit5")
    while len(unit.officers) >= sim.officer_cap(unit):
        quiet(sim.remove_officer, unit.id, unit.officers[-1])
    officer = next(p for p in sim.officer_pool("URU") if sim.can_be_officer(p, unit)[0])
    commander = sim.people_manager.get_person(unit.leader_id)
    influence = commander.influence
    ok, _ = quiet(sim.add_officer, unit.id, officer.id)
    assert ok and officer.id in unit.officers and officer.id not in main.officers
    assert commander.influence == min(100, influence + 1)
    assert ("My commander", 5) in sim.politics.opinion_breakdown(officer, commander)
    ok, _ = quiet(sim.remove_officer, unit.id, officer.id)
    assert ok and officer.id in main.officers and officer.Unit == main.id
    # Full units take no more.
    while len(unit.officers) < sim.officer_cap(unit):
        extra = next(p for p in sim.officer_pool("URU") if sim.can_be_officer(p, unit)[0])
        quiet(sim.add_officer, unit.id, extra.id)
    another = next(p for p in sim.officer_pool("URU"))
    assert not quiet(sim.add_officer, unit.id, another.id)[0]


def test_officers_raise_leadership(sim):
    unit = sim._find_unit_by_id("unit5")
    for person_id in list(unit.officers):
        quiet(sim.remove_officer, unit.id, person_id)
    bare = sim.update_leadership(unit)
    pick = max(sim.officer_pool("URU"), key=lambda p: p.skill_army)
    quiet(sim.add_officer, unit.id, pick.id)
    assert unit.leadership > bare


def test_work_ethic_decides_whom_a_commander_picks(sim):
    politics = sim.politics
    people = [p for p in sim.officer_pool("URU")][:6]
    chooser = sim.people_manager.get_person(sim._find_unit_by_id("unit5").leader_id)
    best = max(people, key=lambda p: p.skill_army)
    friend = min(people, key=lambda p: p.skill_army)
    politics.add_opinion_modifier(friend, chooser.id, "Old friends", 100)
    chooser.Personality = 1
    chooser.workethic = 100
    assert sim.pick_person(chooser, people) is best
    chooser.workethic = 1
    assert sim.pick_person(chooser, people) is friend
    # Low ethic and opportunistic: whoever strengthens their position.
    chooser.Personality = 4
    strong = next(p for p in people if p is not friend)
    strong.faction, strong.influence = chooser.faction, 100
    assert sim.pick_person(chooser, people) is strong
