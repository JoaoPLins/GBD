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


def test_far_units_hold_and_only_the_main_body_gathers(sim):
    rising(sim)
    planner = WarPlanner(sim, "BLA")
    plan = quiet(planner.run)
    main = plan["main"]
    for unit_id in plan["garrisons"]:
        unit = sim._find_unit_by_id(unit_id)
        assert planner.hops(main, unit.location, safe=True) > warAI.MERGE_HOPS
    gathering = {u for u, want in plan["orders"]}
    assert not gathering & set(plan["garrisons"])


def test_a_detachment_takes_an_empty_enemy_province_nearby(sim):
    rising(sim)
    planner = WarPlanner(sim, "URU")
    held = lambda tag: [p.province_id for p in sim.game_map.provinceObjects
                        if not p.iswater and planner._controller(p.province_id) == tag]
    target, beside = next((t, n) for t in held("BLA") for n in planner._neighbours(t)
                          if planner._controller(n) == "URU")
    for unit in sim._all_units():
        if unit.nation == "BLA" and (unit.location == target or unit.location in planner._neighbours(target)):
            unit.soldiers = 0
    raider = next(u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2, 3) and u.soldiers > 0)
    raider.location = beside
    assert planner.raid_target(raider, {"BLA"}, set(), 1, set()) == target
    assert planner.raid_target(raider, {"BLA"}, {target}, 1, set()) != target


def test_too_weak_for_the_capital_the_rising_makes_for_its_backers_border(sim):
    war = rising(sim)
    planner = WarPlanner(sim, "BLA")
    planner._friends = {"BLA"}
    major = planner.friendly_major(war)
    assert major == "ARG"
    border = planner.friendly_border(major)
    for province_id in border:          # the government holds the whole border
        sim.game_map.set_province_controller(province_id, "URU")
    objective, _ = planner.objective(war)
    main = sim.main_hq_for("BLA").location
    strategy, goal = planner.goal(war, objective, main, 1, {"URU"})
    assert strategy == "border" and goal in border
    strategy, goal = planner.goal(war, objective, main, 10 ** 7, {"URU"})
    assert strategy == "capital" and goal == objective


def test_a_rising_raises_volunteers_where_it_holds_the_land(sim):
    rising(sim)
    planner = WarPlanner(sim, "BLA")
    empty = next(p for p in sim.game_map.provinceObjects
                 if not p.iswater and planner._controller(p.province_id) == "URU"
                 and not any(u.nation == "BLA" for u in sim.get_unit_by_location(p.province_id)))
    sim.game_map.set_province_controller(empty.province_id, "BLA")      # the rising takes it
    for _ in range(12):
        quiet(sim._monthly_volunteers)
    raised = [u for u in sim.get_unit_by_location(empty.province_id) if u.nation == "BLA" and u.type == 2]
    assert raised and raised[0].soldiers >= 100


def test_the_war_ai_never_moves_the_players_units(sim):
    rising(sim)
    sim.player_nation = "RGS"           # a state: Brazil's AI runs the rest of the army
    planner = WarPlanner(sim, "BRA")
    assert all(u.nation != "RGS" for u in planner.field_units())
    sim.ai_commands_player_army = True
    assert all(u.nation == "BRA" for u in planner.field_units())


def test_the_war_ai_counts_hungry_enemies_for_less(sim):
    rising(sim)
    planner = WarPlanner(sim, "URU")
    province = next(u.location for u in sim._all_units() if u.nation == "BLA" and u.type in (1, 2) and u.soldiers > 0)
    fed = planner.defense(province, {"BLA"})
    for unit in sim.get_unit_by_location(province):
        unit.out_of_supply = True
    assert planner.defense(province, {"BLA"}) < fed


def test_the_player_commands_their_own_units_and_their_states(sim):
    unit = lambda tag: type("U", (), {"nation": tag})()
    sim.player_nation = "URU"
    assert sim.player_commands(unit("URU")) and not sim.player_commands(unit("ARG"))
    sim.player_nation = "BRA"                       # playing Brazil gives no command of RGS
    assert sim.player_commands(unit("BRA")) and not sim.player_commands(unit("RGS"))
    sim.player_nation = "RGS"                       # a family of the state: only its fief and commissions
    assert not sim.player_commands(unit("RGS")) and not sim.player_commands(unit("BRA"))


def test_brazil_does_not_move_rgs_units(sim):
    rising(sim)
    sim.player_nation = "URU"
    assert all(u.nation == "BRA" for u in WarPlanner(sim, "BRA").field_units())


def test_a_box_selects_only_the_players_units(sim):
    import pygame
    graphics = type("G", (), {})()
    from gameGraphics import Graphics
    mine = next(u for u in sim._all_units() if u.nation == sim.player_nation)
    theirs = next(u for u in sim._all_units() if sim._get_root_nation_tag(u.nation) != sim.player_nation)
    graphics.game = type("Game", (), {"simulation": sim, "armies": sim.armies})()
    graphics._unit_draw_order = [mine.id, theirs.id]
    graphics._unit_screen_rects = {mine.id: pygame.Rect(0, 0, 10, 10), theirs.id: pygame.Rect(5, 5, 10, 10)}
    graphics._find_unit_by_id = lambda unit_id: sim._find_unit_by_id(unit_id)
    graphics.player_commands = lambda unit: Graphics.player_commands(graphics, unit)
    found = Graphics.get_units_in_screen_rect(graphics, pygame.Rect(0, 0, 20, 20))
    assert [u.id for u in found] == [mine.id]


def test_a_power_that_joins_the_war_is_not_marched_on(sim, monkeypatch):
    war = rising(sim)
    war.side_b.append("ARG")                         # Argentina joins the rising
    hq = sim.main_hq_for("BLA")
    hq.soldiers = 0                                   # and the rebels lose their Main HQ
    monkeypatch.setattr(sim, "main_hq_for", lambda tag: None if tag == "BLA" else hq)
    objective, _ = WarPlanner(sim, "URU").objective(war)
    capital = sim.diplomacy._capital("ARG")
    assert capital is None or objective != capital.province_id
    province = sim.game_map.get_province_object_by_id(objective)
    assert sim._get_root_nation_tag(province.owner) == "URU"     # the land the war is about


def test_with_a_border_in_hand_the_ai_pushes_toward_the_capital(sim):
    war = rising(sim)
    planner = WarPlanner(sim, "BLA")
    planner._friends = {"BLA"}
    border = planner.friendly_border(planner.friendly_major(war))
    sim.game_map.set_province_controller(sorted(border)[0], "BLA")
    objective, _ = planner.objective(war)
    main = sim.main_hq_for("BLA").location
    strategy, goal = planner.goal(war, objective, main, 1, {"URU"})
    assert strategy == "push" and goal == objective


def test_the_ai_goes_for_an_enemy_army_it_can_beat(sim, monkeypatch):
    war = rising(sim)
    planner = WarPlanner(sim, "URU")
    objective, _ = planner.objective(war)
    army, threat = planner.enemy_army({"BLA"})
    assert army is not None and threat > 0
    monkeypatch.setattr(planner, "threat", lambda p, e: threat if p == army else 10 ** 9)
    monkeypatch.setattr(planner, "enemy_army", lambda e: (army, threat))
    monkeypatch.setattr(planner, "enemy_strength", lambda w: threat)
    strategy, goal = planner.goal(war, objective, sim.main_hq_for("URU").location, 10 ** 6, {"BLA"})
    assert strategy == "army" and goal == army
