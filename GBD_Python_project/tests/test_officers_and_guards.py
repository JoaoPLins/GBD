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
        assert unit.soldiers == guard_size(province) and unit.id in province.units_in_here
        assert unit.soldiers <= province.militia_upkeep()[3]           # home can feed them
    assert len({u.soldiers for u in sim.guards}) > 5                    # not a few round sizes


def test_guards_stay_fed_at_home(sim):
    from test_simulation_logistics import run_days
    run_days(sim, 20)
    hungry = [u.name for u in sim.guards if u.location == u.home and u.out_of_supply]
    assert not hungry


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
            assert cap == max(1, round(unit.soldiers / OFFICER_MEN))
        if cap is not None:
            assert len(unit.officers) <= cap
        if sim.navy.is_naval_unit(unit):
            continue                        # naval staff keep their naval posts (navyCommand)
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


def test_player_holds_the_rank_of_their_command(sim):
    player = sim.people_manager.get_person(1)
    assert player.rank >= sim.required_rank(sim.main_hq_for("URU"))


def test_military_buildings_take_a_commander(sim):
    import ranks
    player = sim.people_manager.get_person(1)
    player.action_points, player.influence_points = 10, 500
    found = sim.military_buildings("URU")
    assert found and all(b.building_type in (5, 6, 9) for _, b in found)
    province, item = found[0]
    needed = sim.building_rank(item)
    officer = sim.building_candidates(province, item)[0]
    ranks.set_rank(officer, max(officer.rank, needed))
    ok, _ = quiet(sim.appoint_building_commander, province.province_id, item.building_id, officer.id, by=player)
    assert ok and item.charcter_id == officer.id and officer.building == (province.province_id, item.building_id)
    assert officer.id not in sim.main_hq_for("URU").officers
    quiet(sim.fill_officer_pool)                                  # stays at the building
    assert officer.building is not None and not officer.Unit
    ok, _ = quiet(sim.relieve_building_commander, province.province_id, item.building_id, by=player)
    assert ok and item.charcter_id == 0 and officer.building is None
    assert officer.id in sim.main_hq_for("URU").officers          # back on the staff


def test_commissioning_someone_with_no_job(sim):
    from simulation import COMMISSION_IP, COMMISSION_OPINION
    player = sim.people_manager.get_person(1)
    player.influence_points = 100
    civilian = next(p for p in sim.people_manager.people_list[2:]
                    if p.nation == "URU" and p.type != 1 and p.age >= 18 and not p.job
                    and sim.can_commission(p, player)[0])
    officer = next(p for p in sim.officer_pool("URU"))
    ok, _ = quiet(sim.commission, civilian.id, by=player)
    assert ok and civilian.type == 1 and civilian.rank == 0 and civilian.title == "Lieutenant"
    assert player.influence_points == 100 - COMMISSION_IP
    assert civilian.id in sim.main_hq_for("URU").officers
    assert ("Bought his commission", COMMISSION_OPINION) in sim.politics.opinion_breakdown(officer, civilian)
    assert not sim.can_commission(civilian, player)[0]                 # already in the army
    player.influence_points = 0
    other = next(p for p in sim.people_manager.people_list[2:]
                 if p.nation == "URU" and p.type != 1 and p.age >= 18 and not p.job and not sim.politics.leaders_of(p))
    assert not quiet(sim.commission, other.id, by=player)[0]
