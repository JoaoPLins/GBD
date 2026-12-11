"""The war AI (warAI.py), routes on the map and what a battle is doing."""
import contextlib
import io

import warAI
from warAI import WarPlanner
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def rising(sim):
    return quiet(sim.start_civil_war, "URU", 2)


def test_the_rebels_march_on_the_government_capital(sim):
    war = rising(sim)
    planner = WarPlanner(sim, "BLA")
    objective, target = planner.objective(war)
    assert target == "URU"
    assert objective == sim.diplomacy.capital("URU").province_id


def test_the_government_marches_on_the_rebel_hq(sim):
    war = rising(sim)
    planner = WarPlanner(sim, "URU")
    objective, target = planner.objective(war)
    assert target == "BLA" and objective == sim.main_hq_for("BLA").location


def test_without_a_capital_the_nearest_enemy_province_is_the_objective(sim, monkeypatch):
    war = rising(sim)
    monkeypatch.setattr(sim.diplomacy, "capital", lambda tag: None)
    objective, target = WarPlanner(sim, "URU").objective(war)
    assert target == "BLA"
    assert sim._get_root_nation_tag(sim.game_map.get_province_object_by_id(objective).controller) == "BLA"


def test_the_target_touches_land_we_hold_and_staging_is_ours(sim):
    war = rising(sim)
    planner = WarPlanner(sim, "URU")
    objective, _ = planner.objective(war)
    staging, target, defense = planner.pick_target(war, objective, 10 ** 6)
    assert planner._controller(target) == "BLA"
    assert planner._controller(staging) == "URU"
    assert target in planner._neighbours(staging)


def test_a_province_held_in_strength_is_bypassed(sim):
    war = rising(sim)
    planner = WarPlanner(sim, "URU")
    objective, _ = planner.objective(war)
    _, first, defense = planner.pick_target(war, objective, 10 ** 6)
    # with too few men for that target, the planner looks elsewhere (or holds)
    _, other, _ = planner.pick_target(war, objective, int(defense * warAI.LOCAL_ATTACK_RATIO) - 1)
    assert other != first


def test_the_ai_gathers_its_army_at_staging(sim):
    rising(sim)
    planner = WarPlanner(sim, "BLA")
    plan = quiet(planner.run)
    assert plan["mode"] in ("consolidate", "advance", "defend")
    for unit_id, want in plan["orders"]:
        assert want in (plan["staging"], plan["next"])
        assert sim._find_movement_index(unit_id) is not None or any(
            e[0] == unit_id for e in sim.mobilization_queue)


def test_gathering_routes_keep_out_of_enemy_land(sim):
    rising(sim)
    unit = next(u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2, 3) and u.soldiers > 0)
    blocked = sim.blocked_for("URU")
    far = next(p.province_id for p in sim.game_map.provinceObjects
               if not p.iswater and p.controller == "URU" and p.province_id != unit.location)
    path = quiet(sim.pathing, unit.id, far, avoid_enemy=True)
    assert path and not (set(path) & blocked)


def test_the_player_army_is_left_to_the_player(sim):
    rising(sim)
    assert "URU" not in sim.nation_ais
    assert sim.nation_ais["BLA"].army.commands_army()


def test_route_info_reports_the_path_progress_and_arrival(sim):
    unit = next(u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2, 3) and u.soldiers > 0)
    unit.status = 1
    planner = WarPlanner(sim, "URU")
    far = next(p.province_id for p in sim.game_map.provinceObjects
               if not p.iswater and len(planner.hop_path(unit.location, p.province_id)) == 3)
    quiet(sim.pathing, unit.id, far)
    info = sim.route_info(unit.id)
    assert info["path"][0] == unit.location and info["path"][-1] == far and len(info["path"]) == 3
    assert info["progress"] == 0 and info["eta"] > 0
    for _ in range(5):
        quiet(sim.moveunit, unit.id)
    assert sim.route_info(unit.id)["progress"] > 0


def test_a_battle_says_what_it_is_doing(sim):
    battle = type("B", (), {})()
    battle.hours, battle.last_rifle, battle.last_shell = 10, -99, -99
    battle.approaching, battle.close, battle.distance = set(), True, 300
    battle.side_losses = {"a": 5, "b": 7}
    assert sim.combat.battle_phase(battle)[0] == "Closing in"
    battle.distance = 50
    assert sim.combat.battle_phase(battle)[0] == "Searching"
    battle.last_rifle = 10
    assert sim.combat.battle_phase(battle) == ("Fighting", "12 lost")
