"""Shore bombardment (navalBombard.py): range, stance, shore guns, damage and shells."""
import contextlib
import io
import random

import navalBombard as nb
import navy
from test_navy import form
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def war(sim):
    with contextlib.redirect_stdout(io.StringIO()):
        sim.start_civil_war("URU", 2)


def hours(sim, n, start_hour=None):
    if start_hour is not None:
        sim.current_hour = start_hour
    for _ in range(n):
        sim.tick_count = getattr(sim, "tick_count", 0) + 1
        sim.current_hour = (sim.current_hour + 1) % 24
        with contextlib.redirect_stdout(io.StringIO()):
            sim.navy.hourly_tick()


def rebels_at(sim, pid):
    return [u for u in sim.get_unit_by_location(pid) if u.nation == "BLA"]


def test_only_an_enemy_shore_is_shelled(sim):
    nv = sim.navy
    tf = form(sim, ["S2"], "bombard")
    assert not nv.order_bombard(tf.id, 2)[0]                   # no war: no enemy at Colonia
    war(sim)
    assert not nv.order_bombard(tf.id, 116)[0]                 # water
    ok, text = nv.order_bombard(tf.id, 2)
    assert ok, text
    assert tf.bombard_target == 2 and tf.bombard_from in nv._neighbours(2) and tf.route[-1] == tf.bombard_from


def test_a_task_force_shells_by_day_and_spends_its_shells(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1", "S2"], "bombard")
    nv.order_bombard(tf.id, 2)
    before = sum(u.soldiers for u in rebels_at(sim, 2))
    hours(sim, nv.route_info(tf)[1], start_hour=20)            # it arrives in the night
    shells = [b["shells"] for s in nv.tf_ships(tf) for b in s.batteries]
    assert tf.location == tf.bombard_from and tf.bombard_target == 2
    hours(sim, 4, start_hour=0)                                # still night: no fire
    assert [b["shells"] for s in nv.tf_ships(tf) for b in s.batteries] == shells
    random.seed(3)
    hours(sim, 12, start_hour=6)
    assert sum(b["shells"] for s in nv.tf_ships(tf) for b in s.batteries) < sum(shells)
    assert sum(u.soldiers for u in rebels_at(sim, 2)) <= before


def test_standing_off_only_the_guns_that_reach_fire(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")                          # 2x3 in. (7,000 yd), 2x1.5 in. (4,000 yd)
    ship = nv.ships["S1"]
    assert nv.bombard_yards(tf, nb.STAND_OFF) == 5900 and nv.bombard_yards(tf, nb.CLOSE_IN) == nb.CLOSE_IN_YARDS
    tf.location, tf.status = nv.bombard_spot(tf, 2), navy.AT_SEA
    nv._sync(tf)
    tf.bombard_target, tf.bombard_from, tf.bombard_stance = 2, tf.location, nb.STAND_OFF
    nv._fire_on_shore(tf, 2, rebels_at(sim, 2), False)
    small = next(b for b in ship.batteries if b["calibre"] == 1.5)
    big = next(b for b in ship.batteries if b["calibre"] == 3.0)
    assert small["shells"] == small["count"] * small["rounds"]          # out of range
    assert big["shells"] < big["count"] * big["rounds"]
    tf.bombard_stance = nb.CLOSE_IN
    nv._fire_on_shore(tf, 2, rebels_at(sim, 2), False)
    assert small["shells"] < small["count"] * small["rounds"]


def test_shore_guns_answer_only_within_their_range(sim, monkeypatch):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")
    tf.bombard_target, tf.bombard_from = 2, nv.bombard_spot(tf, 2)
    monkeypatch.setattr(nv, "shore_guns", lambda tf, pid: [(3.0, 50, nb.FIELD_GUN_RANGE)])
    monkeypatch.setattr(random, "random", lambda: 0.0)          # every shore gun hits
    ship = nv.ships["S1"]
    monkeypatch.setattr(nv, "bombard_yards", lambda tf, stance=None: nb.FIELD_GUN_RANGE + 500)
    nv._shore_fire(tf, 2)
    assert ship.hull == 100
    monkeypatch.setattr(nv, "bombard_yards", lambda tf, stance=None: nb.CLOSE_IN_YARDS)
    nv._shore_fire(tf, 2)
    assert "S1" not in nv.ships or ship.hull < 100


def test_armour_stops_small_shells_and_a_ship_with_no_hull_sinks(sim):
    nv = sim.navy
    cruiser, gunboat = nv.ships["S10"], nv.ships["S1"]
    nv.hit_ship(cruiser, 3.0, 3000, "test")                      # 1.6 in. against a 6 in. belt
    nv.hit_ship(gunboat, 3.0, 3000, "test")
    assert 100 - cruiser.hull < 100 - gunboat.hull
    tf = form(sim, ["S2"], "bombard")
    rivera = nv.ships["S2"]
    rivera.hull = 1
    nv.hit_ship(rivera, 6.0, 3000, "test")
    assert "S2" not in nv.ships and tf.id not in nv.task_forces
    assert any("sunk" in text for _, _, text in nv.log)


def test_ordering_a_bombardment_puts_the_force_on_the_mission(sim):
    nv = sim.navy
    war(sim)
    surface = form(sim, ["S1"], "surface")
    ok, text = nv.order_bombard(surface.id, 2)
    assert ok and surface.mission == "bombard" and "now on shore bombardment" in text
    cargo = form(sim, ["S5"], "cargo")                           # an unarmed cargo ship can't
    assert not nv.order_bombard(cargo.id, 2)[0] and cargo.mission == "cargo"


def test_a_right_click_on_an_enemy_shore_means_bombard(sim):
    nv = sim.navy
    tf = form(sim, ["S1"], "bombard")
    surface = form(sim, ["S2"], "surface")
    assert not nv.wants_bombard(tf, 2)                           # no war yet
    war(sim)
    assert nv.wants_bombard(tf, 2)
    assert not nv.wants_bombard(tf, 116)                         # water: sail there
    assert not nv.wants_bombard(surface, 2)                      # other missions sail (Ctrl to shell)


def test_out_of_shells_it_sails_home(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")
    tf.location, tf.status = nv.bombard_spot(tf, 2), navy.AT_SEA
    nv._sync(tf)
    tf.bombard_target, tf.bombard_from = 2, tf.location
    for b in nv.ships["S1"].batteries:
        b["shells"] = 1 if b["calibre"] == 3.0 else 0        # the last shell, fired this hour
    hours(sim, 1, start_hour=10)
    assert tf.bombard_target is None
    assert tf.route and tf.route[-1] == nv.nearest_home_port(tf)
    assert any("sails home" in text for _, _, text in nv.log)


def test_shells_wreck_buildings_on_enemy_land(sim, monkeypatch):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")
    province = sim.game_map.get_province_object_by_id(2)
    standing = [b for b in province.buildings if b.health > 0]
    assert standing, "Colonia should have buildings"
    monkeypatch.setattr(random, "random", lambda: 0.0)          # every shell reaches
    tf.bombard_today = [0, 0, 0, 0, 0]
    before = sum(b.health for b in standing)
    tf.bombard_stance = nb.CLOSE_IN
    nv._fire_on_shore(tf, 2, [], True)
    assert sum(b.health for b in standing) < before and tf.bombard_today[4] > 0


def test_a_force_badly_hit_stops_shelling(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")
    tf.location, tf.status = nv.bombard_spot(tf, 2), navy.AT_SEA
    nv._sync(tf)
    tf.bombard_target, tf.bombard_from = 2, tf.location
    nv.ships["S1"].hull = 10                                    # past any commander's limit
    hours(sim, 1, start_hour=10)
    assert tf.bombard_target is None


def test_shells_come_back_in_an_own_port(sim):
    ship = sim.navy.ships["S1"]
    for b in ship.batteries:
        b["shells"] = 0
    sim.navy.daily_tick()
    assert all(b["shells"] > 0 for b in ship.batteries)


def test_sailing_away_ends_the_bombardment(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")
    nv.order_bombard(tf.id, 2)
    nv.player_order_move(tf.id, 1)
    assert tf.bombard_target is None


def test_coastal_buildings_are_always_in_reach(sim, monkeypatch):
    nv = sim.navy
    province = sim.game_map.get_province_object_by_id(1)
    port = next(b for b in province.buildings if b.building_type == 1)
    monkeypatch.setattr(random, "choice", lambda seq: port if port in seq else seq[0])
    nv._shell_shore_building(1, 100, reach=0.0)
    assert port.health < 100


def test_the_commander_decides_how_soon_to_break_off(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"], "bombard")
    commander = sim.people_manager.get_person(nv.commander_id(tf))
    for b in nv.ships["S1"].batteries:
        b["shells"] = int(b["count"] * b["rounds"] * 0.2)           # a fifth of the shells left
    nv.ships["S1"].hull = 45
    commander.Personality = 1
    assert nv._break_off_reason(tf) is None                          # an aggressive one fights on
    commander.Personality = 2
    assert "hull" in nv._break_off_reason(tf)                        # a defensive one turns away hit...
    nv.ships["S1"].hull = 100
    assert "shells" in nv._break_off_reason(tf)                      # ...or to keep shells for a fight
    commander.Personality = 4
    tf.bombard_today = [0, 0, nb.OPPORTUNIST_HITS, 0, 0]
    nv.ships["S1"].hull = 100
    for b in nv.ships["S1"].batteries:
        b["shells"] = b["count"] * b["rounds"]
    assert "range" in nv._break_off_reason(tf)                       # an opportunist leaves when hit back


def test_fire_control_and_the_captain_aim_the_shore_guns(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    captain = sim.people_manager.get_person(ship.captain_id)
    aim = nv.ship_aim(ship)
    ship.fire_control = 2
    assert nv.ship_aim(ship) > aim
    captain.skill_navy = 0
    low = nv.ship_aim(ship)
    captain.skill_navy = 100
    assert nv.ship_aim(ship) > low
