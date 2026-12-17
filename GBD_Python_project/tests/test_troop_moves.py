"""Splitting units, troops by sea between friendly ports (troopMoves.py), and province targets."""
import contextlib
import io

from test_simulation_logistics import sim  # noqa: F401  (fixture)

MONTEVIDEO, BUENOS_AIRES = 1, 94


def unit(sim, unit_id):
    return sim._find_unit_by_id(unit_id)


def hours(sim, n, until=None):
    for _ in range(n):
        with contextlib.redirect_stdout(io.StringIO()):
            sim._advance_one_tick()
        if until is not None and until():
            return


# --- Splitting ----------------------------------------------------------------------------------

def test_splitting_shares_men_supplies_weapons_and_officers(sim):
    guard = unit(sim, "unit5")                     # 1st Cazadores Battalion, 600 men
    guard.status = 1
    guard.ammo = 1000
    guard.equipment = {3: 600}
    men, supply, officers = guard.soldiers, guard.suply, len(guard.officers)
    ok, text, new = sim.split_unit(guard.id, 0.5)
    assert ok, text
    assert new.soldiers + guard.soldiers == men and new.soldiers == men // 2
    assert new.suply + guard.suply == supply
    assert new.ammo + guard.ammo == 1000
    assert new.equipment[3] + guard.equipment[3] == 600
    assert len(new.officers) + len(guard.officers) == officers
    assert new.location == guard.location and new.type == guard.type
    assert new.id in sim.game_map.get_province_object_by_id(guard.location).units_in_here
    parent = sim.oob_parent(guard.id)
    assert parent is not None and sim.oob_parent(new.id) is parent
    assert new.name.endswith("Detachment 1")
    ok, _, again = sim.split_unit(new.id, 1 / 3)
    assert ok and again.name.endswith("Detachment 2")


def test_a_unit_on_the_march_or_too_small_cant_split(sim):
    guard = unit(sim, "unit3")
    guard.status = 1
    assert sim.can_split(guard, 0.5)[0]
    assert sim.pathing(guard.id, 2)
    assert not sim.can_split(guard, 0.5)[0]
    small = unit(sim, "unit122")
    small.soldiers = 15
    assert not sim.can_split(small, 0.5)[0]
    assert not sim.split_unit("unit122", 0.5)[0]


def test_merging_puts_a_split_unit_back_together(sim):
    battalion = unit(sim, "unit5")
    battalion.status = 1
    battalion.ammo = 1000
    battalion.equipment = {3: 600}
    men, supply, officers = battalion.soldiers, battalion.suply, len(battalion.officers)
    ok, _, part = sim.split_unit(battalion.id, 0.5)
    assert ok
    part.morale = 50
    assert any(o.id == part.id and can for o, can, _ in sim.merge_candidates(battalion))
    ok, text = sim.merge_units(battalion.id, part.id)
    assert ok, text
    assert sim._find_unit_by_id(part.id) is None
    assert battalion.soldiers == men and battalion.suply == supply and battalion.ammo == 1000
    assert battalion.equipment[3] == 600
    assert len(battalion.officers) == officers
    assert battalion.morale == round((100 * 300 + 50 * 300) / 600)
    here = sim.game_map.get_province_object_by_id(battalion.location).units_in_here
    assert part.id not in here and battalion.id in here
    assert sim.oob_parent(part.id) is None


def test_only_units_of_one_type_in_one_province_merge(sim):
    battalion, guard = unit(sim, "unit5"), unit(sim, "unit3")
    battalion.status = guard.status = 1
    assert sim.can_merge(battalion, guard)[0]              # both infantry at Montevideo
    guard.location = 2
    assert not sim.merge_units(battalion.id, guard.id)[0]
    guard.location = battalion.location
    artillery = next(u for u in sim._all_units() if u.nation == "URU" and u.type == 3)
    artillery.location = battalion.location
    assert not sim.can_merge(battalion, artillery)[0]
    main = sim.main_hq_for("URU")
    assert not sim.can_merge(main, battalion)[0]


# --- By sea -------------------------------------------------------------------------------------

def test_troops_cross_the_plate_by_troop_ship_to_an_allied_port(sim):
    sim.diplomacy._add_pact("basing", "URU", "ARG")
    guard = unit(sim, "unit3")                     # Presidential Guard, 300 men, Montevideo
    assert sim.pathing(guard.id, BUENOS_AIRES) == []
    ok, text = sim.order_sea_move(guard.id, BUENOS_AIRES)
    assert ok, text
    move = sim.sea_move_of(guard.id)
    assert (move["embark"], move["land"]) == (MONTEVIDEO, BUENOS_AIRES)
    tf = sim.navy.task_forces[move["tf_id"]]
    assert tf.mission == "transport"
    hours(sim, 2)
    assert guard.status == 18 and sim.navy.ships["S4"].troops == 300
    assert guard.id not in sim.game_map.get_province_object_by_id(MONTEVIDEO).units_in_here
    assert not sim.combat.can_fight(guard)
    hours(sim, 80, until=lambda: sim.sea_move_of(guard.id) is None)
    assert sim.sea_move_of(guard.id) is None
    assert guard.location == BUENOS_AIRES and guard.status == 1 and guard.soldiers == 300
    assert sim.navy.ships["S4"].troops == 0
    assert guard.id in sim.game_map.get_province_object_by_id(BUENOS_AIRES).units_in_here


def test_no_sea_move_to_a_port_that_isnt_friendly(sim):
    ok, text = sim.order_sea_move("unit3", BUENOS_AIRES)   # no basing rights in Argentina
    assert not ok and "friendly port" in text


def test_a_unit_too_big_for_the_ships_is_told_to_split(sim):
    sim.diplomacy._add_pact("basing", "URU", "ARG")
    big = unit(sim, "unit5")
    big.soldiers = 2000
    ok, text = sim.order_sea_move(big.id, BUENOS_AIRES)
    assert not ok and "split" in text


def test_a_new_order_before_embarking_cancels_the_voyage(sim):
    sim.diplomacy._add_pact("basing", "URU", "ARG")
    guard = unit(sim, "unit3")
    guard.location = 2                              # a march from Montevideo
    ok, text = sim.order_sea_move(guard.id, BUENOS_AIRES)
    assert ok, text
    assert sim.sea_move_of(guard.id)["phase"] == "to_port"
    assert sim.cancel_sea_move(guard.id)
    assert sim.sea_move_of(guard.id) is None


def test_a_unit_at_sea_is_saved_and_loaded_aboard(sim):
    import copy
    import json
    import savegame
    from test_simulation_logistics import build_sim
    sim.diplomacy._add_pact("basing", "URU", "ARG")
    assert sim.order_sea_move("unit3", BUENOS_AIRES)[0]
    hours(sim, 3)
    data = json.loads(json.dumps(savegame.build_save(sim)))
    fresh = build_sim()
    with contextlib.redirect_stdout(io.StringIO()):
        savegame.load_into(fresh, copy.deepcopy(data))
    move = fresh.sea_move_of("unit3")
    assert move is not None and move["phase"] == "at_sea"
    hours(fresh, 80, until=lambda: fresh.sea_move_of("unit3") is None)
    assert unit(fresh, "unit3").location == BUENOS_AIRES


# --- Targets ------------------------------------------------------------------------------------

def test_changing_a_target_is_free(sim):
    player = sim.people_manager.get_player()
    ap, ip = player.action_points, player.influence_points
    province = sim.game_map.get_province_object_by_id(MONTEVIDEO)
    start = province.target_suply
    assert sim.change_province_target(MONTEVIDEO, "suply", 2)[0]
    assert province.target_suply == start + 1000
    assert sim.change_province_target(MONTEVIDEO, "suply", -1)[0]
    assert province.target_suply == start + 500
    assert sim.change_province_target(MONTEVIDEO, "ammo", 1)[0]
    assert (player.action_points, player.influence_points) == (ap, ip)


# --- Stopping a march ---------------------------------------------------------------------------

def test_a_unit_on_the_march_can_be_stopped_where_it_stands(sim):
    guard = unit(sim, "unit5")
    guard.status = 1
    start = guard.location
    far = next(p for p in sorted(sim.game_map.get_province_by_id(start)["nearby_provinces"])
               if sim.pathing(guard.id, p))
    route = sim.pathing(guard.id, far)
    assert route and sim._find_movement_index(guard.id) is not None
    stopped, text = sim.stop_unit(guard.id)
    assert stopped and "halts" in text
    assert sim._find_movement_index(guard.id) is None and sim._find_timer_index(guard.id) is None
    assert guard.status == 1 and guard.location == start
    hours(sim, 24)
    assert guard.location == start
    assert sim.stop_unit(guard.id) == (False, "")          # nothing to stop


def test_stopping_a_quartered_unit_ends_its_mobilization(sim):
    guard = unit(sim, "unit5")
    guard.status = 0
    target = next(p for p in sorted(sim.game_map.get_province_by_id(guard.location)["nearby_provinces"])
                  if not sim._is_water_province(sim.game_map.get_province_by_id(p)))
    assert sim.pathing(guard.id, target)
    assert any(e and e[0] == guard.id for e in sim.mobilization_queue)
    stopped, _ = sim.stop_unit(guard.id)
    assert stopped and not any(e and e[0] == guard.id for e in sim.mobilization_queue)
    assert guard.status == 0
