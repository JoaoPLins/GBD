"""Incursions: troops of a nation at war on neutral land (incursions.py)."""
import contextlib
import io

import incursions
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def rising(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    while sim.events.current() is not None and sim.events.current().event.id.startswith("war_declared"):
        quiet(sim.events.choose, 0)          # the player reads the notice that the war began
    return war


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


def test_a_backer_shelters_the_troops_of_its_side(sim):
    rising(sim)
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")       # Argentina backs the Saravistas
    days(sim, 2)
    assert sim.incursions.history[-1][4] == "shelter"
    assert sim._find_unit_by_id(unit.id) is unit and unit.soldiers > 0
    assert sim.incursions.pressure["ARG"] == incursions.INCURSION_PRESSURE
    entry = sim.diplomacy.entry("URU", "ARG")
    _, parts = sim.diplomacy.pressure(entry)
    assert any(reason.startswith("Foreign troops") for reason, _ in parts)
    assert any(h["kind"] == "incursion" for h in sim.diplomacy.history)     # DIPLOLOG shows it


def test_a_neutral_that_backs_no_one_interns_them(sim, monkeypatch):
    rising(sim)
    unit = rebel_unit(sim)
    men = int(unit.soldiers)
    province = foreign_province(sim, "ARG")
    unit.location = province
    monkeypatch.setattr(sim.incursions, "stance", lambda host, intruder: 0)
    monkeypatch.setattr(incursions.random, "random", lambda: 0.99)      # the commander agrees
    days(sim, 2)
    assert sim.incursions.history[-1][4] == "intern"
    assert sim._find_unit_by_id(unit.id) is None
    assert sim.combat.prisoners["ARG"]["BLA"] >= men


def test_a_commander_who_refuses_to_lay_down_arms_starts_a_clash(sim, monkeypatch):
    rising(sim)
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")
    monkeypatch.setattr(sim.incursions, "stance", lambda host, intruder: 0)
    monkeypatch.setattr(incursions.random, "random", lambda: 0.0)       # the commander refuses
    days(sim, 2)
    assert sim.incursions.history[-1][4] == "refused"
    assert sim._find_unit_by_id(unit.id) is unit
    assert sim.incursions.clashing("ARG", "BLA") and sim.at_war("ARG", "BLA")


def test_a_hungry_unit_always_lays_down_its_arms(sim, monkeypatch):
    rising(sim)
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")
    monkeypatch.setattr(incursions.random, "random", lambda: 0.0)
    monkeypatch.setattr(sim.combat, "hungry", lambda u: True)
    assert sim.incursions.commander_refuses(unit, "ARG", unit.location) == ""


def test_a_strong_host_backing_the_other_side_drives_them_out(sim):
    rising(sim)
    unit = rebel_unit(sim)
    province = foreign_province(sim, "BRA")             # Brazil backs the Batllistas, not the rising
    unit.location = province
    unit.soldiers = 10
    assert sim.incursions.stance("BRA", "BLA") < 0
    host_units = [u for u in sim._all_units() if sim._get_root_nation_tag(u.nation) == "BRA" and u.type in (1, 2, 3)]
    if host_units:
        host_units[0].location = province
        host_units[0].soldiers = 5000
    days(sim, 2)
    assert sim.incursions.history[-1][4] == "attack"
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


def test_the_player_decides_for_their_own_land(sim, monkeypatch):
    rising(sim)
    sim.player_nation = "ARG"
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")
    sim.pause = lambda: None
    monkeypatch.setattr(incursions.random, "random", lambda: 0.99)
    days(sim, 2)
    fired = sim.events.current()
    assert fired is not None and fired.event.id.startswith("incursion_")
    labels = [o.label for o in fired.event.options]
    assert labels[0] == "Give them shelter"              # we back their side: shelter comes first
    quiet(sim.events.choose, labels.index("Intern them"))
    assert sim._find_unit_by_id(unit.id) is None


def test_interned_men_and_officers_go_home_when_the_war_ends(sim, monkeypatch):
    war = rising(sim)
    unit = rebel_unit(sim)
    leader = sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
    unit.location = foreign_province(sim, "ARG")
    monkeypatch.setattr(sim.incursions, "stance", lambda host, intruder: 0)
    monkeypatch.setattr(incursions.random, "random", lambda: 0.99)
    days(sim, 2)
    if leader is not None and leader.Personality != 0:
        assert leader.prisoner_of == "ARG" and leader.interned
    war.active = False
    days(sim, 1)
    assert not sim.incursions.interned
    assert not sim.combat.prisoners["ARG"].get("BLA")
    if leader is not None and leader.Personality != 0:
        assert leader.prisoner_of is None


def border_pair(sim, host):
    """(a province the host controls, a neighbouring Uruguayan province)."""
    for province in sim.game_map.provinceObjects:
        if province.iswater or sim._get_root_nation_tag(province.controller) != host:
            continue
        for near in (sim.game_map.get_province_by_id(province.province_id) or {}).get("nearby_provinces", []):
            other = sim.game_map.get_province_object_by_id(near)
            if other is not None and not other.iswater and sim._get_root_nation_tag(other.controller) in ("URU", "BLA"):
                return province.province_id, near
    raise AssertionError("no border")


def test_units_at_war_cannot_be_sent_onto_neutral_land(sim):
    rising(sim)
    sim.player_nation = "URU"
    unit = next(u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2) and u.soldiers > 0)
    neutral = foreign_province(sim, "ARG")
    assert neutral in sim.incursions.neutral_land("URU")
    assert quiet(sim.pathing, unit.id, neutral) == []
    assert "neutral" in sim.path_refusal
    # a unit falling back may cross, and a route never goes through neutral land
    assert quiet(sim.pathing, unit.id, neutral, allow_neutral=True)
    route = quiet(sim.pathing, unit.id, sim.diplomacy.capital("URU").province_id)
    assert not set(route) & sim.incursions.neutral_land("URU")


def test_at_peace_there_is_no_neutral_land(sim):
    assert sim.incursions.neutral_land("ARG") == frozenset()


def test_the_war_ai_brings_units_home_from_neutral_land(sim):
    from warAI import WarPlanner
    rising(sim)
    unit = rebel_unit(sim)
    unit.location = foreign_province(sim, "ARG")
    unit.status = 1
    planner = WarPlanner(sim, "BLA")
    plan = quiet(planner.run)
    assert any(unit_id == unit.id for unit_id, _ in plan.get("homecoming", []))
    home = dict(plan["homecoming"])[unit.id]
    assert planner._controller(home) in planner._friends


def test_a_neutral_guards_its_border_next_to_a_battle(sim, monkeypatch):
    rising(sim)
    post, fight = border_pair(sim, "ARG")
    guard = next(u for u in sim._all_units() if u.nation == "ARG" and u.type in (1, 2, 6) and u.soldiers > 0)
    guard.location = next(n for n in sim.game_map.get_province_by_id(post)["nearby_provinces"]
                          if sim._get_root_nation_tag(sim.game_map.get_province_object_by_id(n).controller) == "ARG"
                          and n != post and not sim.game_map.get_province_object_by_id(n).iswater)
    for unit in sim.get_unit_by_location(post):
        unit.location = guard.location
    monkeypatch.setattr(sim.incursions, "posts", lambda: {("ARG", post): 1000})
    quiet(sim.incursions.guard_borders, 0)
    assert guard.id in sim.incursions.guards
    assert sim.incursions.guards[guard.id]["post"] == post
    assert sim._find_movement_index(guard.id) is not None or any(e[0] == guard.id for e in sim.mobilization_queue)
    monkeypatch.setattr(sim.incursions, "posts", lambda: {})
    quiet(sim.incursions.guard_borders, incursions.GUARD_DAYS + 1)
    assert guard.id not in sim.incursions.guards           # sent back home


def test_border_posts_are_beside_battles_on_neutral_land(sim):
    rising(sim)
    post, fight = border_pair(sim, "ARG")
    a = next(u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2) and u.soldiers > 0)
    b = rebel_unit(sim)
    a.location = b.location = fight
    quiet(sim.combat.find_battles)
    assert fight in sim.combat.battles
    assert ("ARG", post) in sim.incursions.posts()
