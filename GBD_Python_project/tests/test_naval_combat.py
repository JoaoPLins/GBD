"""Surface combat (navalCombat.py): hunting, battles, hits, morale, prizes, survivors and orders."""
import contextlib
import io
import random

import navalCombat as nc
import navy
import shipDesign as design
from test_navy import command_navy, form
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def war(sim):
    with contextlib.redirect_stdout(io.StringIO()):
        sim.start_civil_war("URU", 2)


def rebel_ships(sim, ids):
    """The rebels seize some ships (the Blancos have no navy of their own)."""
    for ship_id in ids:
        sim.navy.ships[ship_id].nation = "BLA"


def at_sea(sim, tf, where=116):
    tf.location, tf.status = where, navy.AT_SEA
    sim.navy._sync(tf)


def hours(sim, n, start_hour=None):
    if start_hour is not None:
        sim.current_hour = start_hour
    for _ in range(n):
        sim.tick_count = getattr(sim, "tick_count", 0) + 1
        sim.current_hour = (sim.current_hour + 1) % 24
        with contextlib.redirect_stdout(io.StringIO()):
            sim.navy.hourly_tick()


def meeting(sim, ours=("S1", "S2", "S3"), theirs=("S11",), mission="surface"):
    """Uruguay's gunboats and a rebel cruiser in the same water, each having seen the other."""
    war(sim)
    rebel_ships(sim, theirs)
    a = form(sim, list(ours), mission)
    b = form(sim, list(theirs), "surface")
    for tf in (a, b):
        at_sea(sim, tf)
    a.tfs_spoted.append(b.id)
    b.tfs_spoted.append(a.id)
    return a, b


def personality(sim, ship_id, value):
    person = sim.people_manager.get_person(sim.navy.ships[ship_id].captain_id)
    person.Personality = value
    return person


def test_forces_at_war_that_see_each_other_fight(sim):
    nv = sim.navy
    a, b = meeting(sim)
    sim.current_hour = 9
    nv._start_battles()
    battle = nv.battle_of(a)
    assert battle is not None and battle is nv.battle_of(b) and battle.location == 116
    assert a.id in battle.tfs["a"] + battle.tfs["b"] and set(battle.ships) == {"S1", "S2", "S3", "S11"}
    assert nv.order_move(a.id, 1) == [] and "battle" in nv.refusal       # orders go to the battle window


def test_no_battle_in_peace_and_a_convoy_does_not_start_one(sim):
    nv = sim.navy
    a = form(sim, ["S1"])
    b = form(sim, ["S10"])
    for tf in (a, b):
        at_sea(sim, tf)
    a.tfs_spoted.append(b.id)
    b.tfs_spoted.append(a.id)
    nv._start_battles()
    assert not nv.battles                                                 # nobody at war
    war(sim)
    rebel_ships(sim, ["S5"])
    convoy = form(sim, ["S5"], "cargo")
    at_sea(sim, convoy)
    convoy.tfs_spoted.append(a.id)
    assert not nv._wants_battle(convoy, a) and nv._wants_battle(a, convoy)


def test_a_battle_is_fought_to_an_end_and_reported(sim):
    nv = sim.navy
    a, b = meeting(sim)
    personality(sim, "S11", 1)                                           # a cruiser captain who chases
    random.seed(4)
    hours(sim, 12, start_hour=8)
    battles = list(nv.battles.values())
    assert battles and not battles[0].active
    battle = battles[0]
    assert sum(r["hits"] for r in battle.ships.values()) > 0
    assert any("battle off" in text for _, _, text in nv.log)
    assert any(r["state"] != nc.LINE for r in battle.ships.values())  # someone was sunk, ran or struck
    for tf in nv.task_forces.values():
        assert not nv.in_battle(tf)


def test_guns_fire_only_within_their_range_and_shells_are_spent(sim):
    nv = sim.navy
    a, b = meeting(sim, ours=("S1",))
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    gunboat, cruiser = nv.ships["S1"], nv.ships["S11"]
    battle.ships["S1"]["x"], battle.ships["S11"]["x"] = 0.0, 7500.0       # past a 3 in. gun's 7,000 yd
    before = [bt["shells"] for bt in gunboat.batteries]
    nv._fire(battle, gunboat, battle.ships["S1"], 16000, "day")
    assert [bt["shells"] for bt in gunboat.batteries] == before
    cruiser_before = sum(bt["shells"] for bt in cruiser.batteries)
    nv._fire(battle, cruiser, battle.ships["S11"], 16000, "day")
    assert sum(bt["shells"] for bt in cruiser.batteries) < cruiser_before   # 8 in. and 6 in. reach


def test_fire_control_lays_the_guns_better(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    plain = nv.ship_aim(ship)
    ship.fire_control = 3
    assert nv.ship_aim(ship) == plain * design.fire_control_accuracy(3) / design.fire_control_accuracy(1)
    ship.fire_control = 0
    assert nv.ship_aim(ship) < plain
    plan = nv.designs["ARG-GARIBALDI"]
    assert plan.fire_control == 2 and plan.weights()["Fire control"] > 0 and plan.sound()


def test_an_outmatched_commander_breaks_off_and_a_cautious_one_lets_them_go(sim):
    nv = sim.navy
    a, b = meeting(sim)
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    ours = battle.side_of_root("URU")
    personality(sim, nv.flagship(a).id, 3)
    assert nv._commander_intent(battle, ours) == nc.BREAK                 # three gunboats against a cruiser
    battle.intent[ours] = nc.BREAK
    personality(sim, "S11", 2)
    assert nv._commander_intent(battle, nc.other(ours)) == nc.HOLD
    personality(sim, "S11", 1)
    assert nv._commander_intent(battle, nc.other(ours)) == nc.ENGAGE      # an aggressive one gives chase


def test_positioning_is_lost_by_running(sim):
    nv = sim.navy
    a, b = meeting(sim)
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    battle.position = 50.0
    side = battle.side_of_root("URU")
    battle.intent[side], battle.intent[nc.other(side)] = nc.BREAK, nc.HOLD
    for _ in range(10):
        nv._manoeuvre(battle)
    ours = battle.position if side == "a" else 100 - battle.position
    assert ours < 50


def test_a_ship_that_strikes_is_taken_as_a_prize(sim):
    nv = sim.navy
    a, b = meeting(sim, ours=("S1",))
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    gunboat = nv.ships["S1"]
    captain = sim.people_manager.get_person(gunboat.captain_id)
    battle.ships["S1"]["state"] = nc.STRUCK
    battle.ships["S1"]["x"], battle.ships["S11"]["x"] = 0.0, 500.0
    random.seed(1)
    for _ in range(30):
        nv._prizes(battle)
        if gunboat.nation == "BLA":
            break
    assert gunboat.nation == "BLA" and battle.ships["S1"]["state"] == nc.CAPTURED
    prize = nv.tf_of(gunboat)
    assert prize.prize and prize.nation == "BLA" and prize.id != a.id
    assert captain.prisoner_of == "BLA" and sim.combat.prisoners["BLA"]["URU"] > 0
    assert a.id not in nv.task_forces                                     # its only ship is gone


def test_an_aggressive_captain_boards_a_crippled_ship(sim, monkeypatch):
    nv = sim.navy
    a, b = meeting(sim, ours=("S1",))
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    personality(sim, "S11", 1)
    nv.ships["S1"].hull = 30
    battle.ships["S11"]["target"] = "S1"
    battle.ships["S1"]["x"], battle.ships["S11"]["x"] = 0.0, 800.0
    assert nv._wants_to_board(battle, nv.ships["S11"], battle.ships["S11"])
    monkeypatch.setattr(random, "random", lambda: 0.0)
    nv._boarding(battle)
    assert nv.ships["S1"].nation == "BLA"


def test_a_badly_hit_ship_pulls_out_and_escapes_out_of_sight(sim):
    nv = sim.navy
    a, b = meeting(sim)
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    personality(sim, "S2", 3)
    nv.ships["S2"].hull = 30
    nv._morale_checks(battle)
    assert battle.ships["S2"]["state"] == nc.WITHDRAWING
    battle.ships["S2"]["x"] = battle.ships["S11"]["x"] + (30000 if battle.ships["S2"]["side"] == "b" else -30000)
    nv._escapes(battle, nc.SIGHT_YARDS["day"])
    assert battle.ships["S2"]["state"] == nc.ESCAPED
    alone = nv.tf_of(nv.ships["S2"])
    assert alone.id != a.id and alone.returning and "S2" not in a.ship_ids


def test_a_captain_may_refuse_to_withdraw_and_face_a_court_martial(sim, monkeypatch):
    nv = sim.navy
    command_navy(sim)
    a, b = meeting(sim)
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    monkeypatch.setattr(nv, "_obeys", lambda person, order: False)
    ship = next(s for s in nv.tf_ships(a) if s is not nv.flagship(a))
    captain = sim.people_manager.get_person(ship.captain_id)
    ok, text = nv.order_withdraw(ship.id)
    assert ok and "refuses" in text and battle.ships[ship.id]["state"] == nc.LINE
    assert [captain.id, ship.id, "refused to withdraw when ordered"] in battle.disobeyed
    monkeypatch.undo()
    for rec in battle.ships.values():
        if rec["side"] != battle.side_of_root("URU"):
            rec["state"] = nc.SUNK
    nv._check_end(battle)
    assert not battle.active
    event = next(e for e in sim.events.pending if e.event.id == f"naval_disobey_{battle.id}_{captain.id}")
    sim.events.pending.remove(event)
    sim.events.pending.insert(0, event)
    with contextlib.redirect_stdout(io.StringIO()):
        sim.events.choose(0)
    assert captain.prisoner_of == "URU"
    nv.fill_posts()
    assert not ship.captain_id                                           # no officer aboard to step up
    officer_id = nv.ships["S10"].officers.pop()                         # give it one
    sim.people_manager.get_person(officer_id).Unit = f"ship:{ship.id}"
    ship.officers.append(officer_id)
    nv.fill_posts()
    assert ship.captain_id == officer_id and not ship.officers          # the first officer takes command


def test_survivors_are_picked_up_by_friends_or_taken_by_the_enemy(sim):
    nv = sim.navy
    a, b = meeting(sim)
    sim.current_hour = 10
    nv._open_battle(a, b)
    random.seed(2)
    rivera = nv.ships["S2"]
    officers = [rivera.captain_id] + list(rivera.officers)
    nv.sink(rivera, "test")
    assert "S2" not in nv.ships and nv.wrecks
    wreck = nv.wrecks[0]
    assert wreck["location"] == 116 and wreck["nation"] == "URU"
    # The battle goes on: nobody stops for them. Then the enemy cruiser has the water.
    a.location = 117
    nv.battle_of(b).active = False
    b.battle_id = None
    nv._wrecks_hour()
    assert not nv.wrecks
    held = [p for p in officers if getattr(sim.people_manager.get_person(p), "prisoner_of", None) == "BLA"]
    assert held == wreck["officers"]


def test_nobody_comes_and_the_survivors_drown(sim):
    nv = sim.navy
    war(sim)
    tf = form(sim, ["S1"])
    at_sea(sim, tf)
    random.seed(3)
    ship = nv.ships["S1"]
    nv.sink(ship, "test")
    wreck = nv.wrecks[0]
    for _ in range(nc.WRECK_HOURS):
        nv._wrecks_hour()
    assert not nv.wrecks
    assert all(not sim.people_manager.get_person(p).alive for p in wreck["officers"])
    assert any("lost" in text for _, _, text in nv.log)


def test_a_surface_force_sails_out_to_intercept_what_we_sight(sim):
    nv = sim.navy
    war(sim)
    rebel_ships(sim, ["S11"])
    hunter = form(sim, ["S1", "S2"])                                     # docked at Montevideo
    scout = form(sim, ["S3"], "bombard")
    enemy = form(sim, ["S11"])
    for tf in (scout, enemy):
        at_sea(sim, tf, 117)
    scout.tfs_spoted.append(enemy.id)
    nv._hunt_hour()
    assert hunter.hunt_target == enemy.id and hunter.route and hunter.route[-1] == 117
    assert hunter.status == navy.RAISING_STEAM


def test_a_surface_force_at_war_patrols_at_speed(sim):
    nv = sim.navy
    tf = form(sim, ["S1"])
    at_sea(sim, tf, 114)
    still = nv.tf_spotting(tf)
    assert nv.patrol_knots(tf) == 0                                       # in peace it idles
    war(sim)
    assert nv.patrol_knots(tf) == nv.tf_speed(tf) * nc.PATROL_SHARE
    assert nv.tf_spotting(tf) > still
    ship = nv.ships["S1"]
    fuel = ship.fuel
    nv._burn_idle(tf, navy.AT_SEA)
    assert abs(fuel - ship.fuel - ship.fuel_per_hour(nv.patrol_knots(tf))) < 1e-9
    assert ship.fuel_per_hour(nv.patrol_knots(tf)) > ship.idle_fuel_per_hour(navy.AT_SEA)


def test_the_ai_puts_its_warships_to_sea_at_war(sim, monkeypatch):
    nv = sim.navy
    roots = {"ARG", "URU"}
    monkeypatch.setattr(sim, "at_war", lambda a, b: {nv._root(a), nv._root(b)} == roots)
    command_navy(sim)
    nv.ai_form_surface()
    argentine = [t for t in nv.task_forces.values() if t.nation == "ARG"]
    assert argentine and all(t.mission == "surface" for t in argentine)
    assert not [t for t in nv.task_forces.values() if t.nation == "URU"]   # the player's are left alone


def test_the_player_signals_and_the_battle_window_orders(sim):
    nv = sim.navy
    command_navy(sim)
    a, b = meeting(sim)
    sim.current_hour = 10
    battle = nv._open_battle(a, b)
    ok, _ = nv.order_intent(battle.id, nc.HOLD)
    side = battle.side_of_root("URU")
    assert ok and battle.orders[side] == nc.HOLD and battle.intent[side] == nc.HOLD
    nv._fight_hour(battle)
    if battle.active:
        assert battle.intent[side] == nc.HOLD                             # the signal stands
    assert nv.order_intent(battle.id, None)[0] and battle.orders[side] is None
