"""The navies (navy.py): ships, task forces, ports, sight, captains and admirals."""
import random

import navy
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def sail(sim, hours):
    for _ in range(hours):
        sim.tick_count = getattr(sim, "tick_count", 0) + 1     # the clock runs: days pass
        sim.navy.hourly_tick()


def command_navy(sim):
    """Put the player's faction at the head of Uruguay's navy, so the player commands its ships."""
    chief = sim.navy.navy_chief("URU")
    chief.faction = sim.people_manager.get_player().faction
    assert sim.navy.player_controls_navy()
    return chief


def form(sim, ship_ids, mission="surface"):
    tf, text = sim.navy.form_task_force(ship_ids, mission)
    assert tf is not None, text
    return tf


def test_the_ships_load_docked_in_their_ports(sim):
    ships = sim.navy.ships
    assert ships and sim.navy.hqs
    assert {s.nation for s in ships.values()} >= {"URU", "ARG", "BRA"}
    for ship in ships.values():
        assert sim.navy.is_port(ship.location) and ship.status == navy.DOCKED
        assert ship.hq_id in sim.navy.hqs or ship.civilian      # merchant ships answer to no HQ
        assert ship.current_crew == ship.crew and 0 < ship.neededCrew < ship.crew
        assert ship.troopCapacity >= ship.crew and ship.marines <= ship.crew
        assert ship.tf_id is None


def test_transports_are_troop_ships_and_cargo_ships(sim):
    kinds = {s.kind for s in sim.navy.ships.values()}
    assert {navy.TROOP_SHIP, navy.CARGO_SHIP} <= kinds and "transport" not in kinds
    maldonado, rio_negro = sim.navy.ships["S4"], sim.navy.ships["S5"]
    assert maldonado.kind == navy.TROOP_SHIP and maldonado.troop_room() == 400
    assert rio_negro.kind == navy.CARGO_SHIP and rio_negro.cargo_room() == 1100
    assert sim.navy.ships["S1"].cargo_room() == 0


def test_every_ship_has_a_captain_and_every_hq_an_admiral_from_the_navy(sim):
    people = sim.people_manager
    for ship in sim.navy.ships.values():
        if ship.civilian:
            assert not ship.captain_id and not ship.officers        # merchant masters aren't the navy's
            continue
        captain = people.get_person(ship.captain_id)
        assert captain is not None, ship.name
        assert ship.officers                                         # a first officer at least
        assert captain.job == navy.NAVY_JOB and captain.title in navy.NAVY_RANKS
        assert sim._get_root_nation_tag(captain.nation) == sim._get_root_nation_tag(ship.nation)
        assert captain.Unit == f"ship:{ship.id}"
        for officer_id in ship.officers:
            assert people.get_person(officer_id).job == navy.NAVY_JOB
    for hq in sim.navy.hqs.values():
        admiral = people.get_person(hq.admiral_id)
        assert admiral is not None and "Admiral" in admiral.title or admiral.title == "Commodore"
        assert sim.navy.person_post(admiral).startswith("Admiral of the")
    posted = [p for p in people.people_list[1:] if p is not None and p.job == navy.NAVY_JOB]
    assert len({p.id for p in posted}) == len(posted)


def test_nobody_serves_in_the_army_and_the_navy(sim):
    navy_people = {p.id for p in sim.people_manager.people_list[1:] if p is not None and p.job == navy.NAVY_JOB}
    for unit in sim._all_units():
        if sim.navy.is_naval_unit(unit):
            continue                                                 # the navy's own units on land
        assert getattr(unit, "leader_id", 0) not in navy_people
        assert not set(getattr(unit, "officers", [])) & navy_people


# --- Task forces and missions ---------------------------------------------------------------

def test_missions_take_the_right_ships(sim):
    check, ships = sim.navy.mission_check, sim.navy.ships
    gunboat, troop, cargo = ships["S1"], ships["S4"], ships["S5"]
    assert check("surface", [gunboat])[0]
    assert not check("surface", [gunboat, troop])[0]
    assert not check("raiding", [cargo])[0]
    assert not check("cargo", [gunboat])[0] and check("cargo", [cargo, gunboat])[0]
    assert not check("cargo", [cargo, troop])[0]
    assert check("transport", [troop])[0] and not check("transport", [troop, cargo])[0]
    assert not check("invasion", [troop])[0] and check("invasion", [troop, gunboat])[0]
    assert not check("bombard", [troop])[0] and check("bombard", [gunboat])[0]


def test_a_task_force_is_formed_of_one_nations_ships_in_one_port(sim):
    tf = form(sim, ["S1", "S2"])
    assert tf.ship_ids[0] == "S1"                     # the biggest crew leads: its captain commands
    assert sim.navy.commander_id(tf) == sim.navy.ships["S1"].captain_id
    assert all(sim.navy.ships[s].tf_id == tf.id for s in tf.ship_ids)
    assert sim.navy.form_task_force(["S1"], "surface")[0] is None          # already in one
    assert sim.navy.form_task_force(["S3", "S10"], "surface")[0] is None   # two nations, two ports
    assert sim.navy.form_task_force(["S4"], "surface")[0] is None          # a troop ship can't fight
    other = form(sim, ["S4", "S3"], "invasion")
    assert other.number == tf.number + 1


def test_a_lone_ship_does_not_sail(sim):
    assert sim.navy.order_move("S1", 94) == []
    assert "task force" in sim.navy.refusal


def test_a_task_force_sails_by_water_province_by_province(sim):
    tf = form(sim, ["S1"])
    ship = sim.navy.ships["S1"]
    route = sim.navy.order_move(tf.id, 94)             # Montevideo to Buenos Aires
    assert route and route[-1] == 94
    assert all(sim.navy.is_water(p) for p in route[:-1])
    assert tf.status == ship.status == navy.RAISING_STEAM
    sail(sim, navy.STEAM_HOURS)
    assert tf.status == navy.SAILING and tf.location == 1
    sail(sim, sim.navy.tf_step_hours(tf))
    assert tf.location == ship.location == route[0]
    sail(sim, sim.navy.route_info(tf)[1])
    assert tf.location == ship.location == 94 and tf.status == navy.DOCKED and not tf.route


def test_a_task_force_at_sea_sails_at_once_and_stops_at_sea(sim):
    tf = form(sim, ["S1"])
    tf.location, tf.status = 116, navy.AT_SEA
    sim.navy.order_move(tf.id, 117)
    assert tf.status == navy.SAILING
    sail(sim, sim.navy.tf_step_hours(tf))
    assert tf.location == 117 and tf.status == navy.AT_SEA


def test_a_task_force_sails_at_the_pace_of_its_slowest_ship(sim):
    cruiser, gunboat = sim.navy.ships["S10"], sim.navy.ships["S16"]
    assert sim.navy.step_hours(cruiser) < sim.navy.step_hours(gunboat)
    tf = form(sim, ["S10", "S16"])
    assert sim.navy.tf_step_hours(tf) == sim.navy.step_hours(gunboat)
    assert sim.navy.tf_draft(tf) == cruiser.draft


def test_a_deep_ship_keeps_the_task_force_out_of_shallow_water(sim):
    # Porto Alegre lies up the shallow Lagoa dos Patos.
    deep, shallow = form(sim, ["S20"]), form(sim, ["S22"])           # Floriano 4 m, Tymbira 3 m
    assert sim.navy.path(deep, 52) is None
    assert sim.navy.path(shallow, 52)
    assert sim.navy.order_move(deep.id, 52) == [] and "draft" in sim.navy.refusal


def test_ships_do_not_sail_inland_or_over_land(sim):
    tf = form(sim, ["S1"])
    inland = next(p.province_id for p in sim.game_map.provinceObjects
                  if not p.iswater and not sim.navy.is_port(p.province_id))
    assert sim.navy.order_move(tf.id, inland) == [] and "inland" in sim.navy.refusal
    # Colonia is next to Montevideo by land, but a ship goes round by water.
    route = sim.navy.path(tf, 2)
    assert route and all(sim.navy.is_water(p) for p in route[:-1])


def test_a_ship_short_of_crew_keeps_its_task_force_in_port(sim):
    tf = form(sim, ["S1", "S2"])
    sim.navy.ships["S2"].current_crew = sim.navy.ships["S2"].neededCrew - 1
    assert sim.navy.order_move(tf.id, 94) == [] and "crew" in sim.navy.refusal


def test_a_task_force_disbands_only_in_port(sim):
    tf = form(sim, ["S1", "S2"])
    tf.location, tf.status = 116, navy.AT_SEA
    assert not sim.navy.disband(tf.id)[0]
    tf.location, tf.status = 1, navy.DOCKED
    assert sim.navy.disband(tf.id)[0]
    assert tf.id not in sim.navy.task_forces
    assert all(sim.navy.ships[s].tf_id is None and sim.navy.ships[s].status == navy.DOCKED for s in ("S1", "S2"))


# --- Ports ------------------------------------------------------------------------------------

def test_an_enemy_port_cannot_be_entered(sim, monkeypatch):
    tf = form(sim, ["S1"])
    monkeypatch.setattr(sim, "at_war", lambda a, b: {sim._get_root_nation_tag(a), sim._get_root_nation_tag(b)} == {"URU", "ARG"})
    assert sim.navy.port_standing("URU", 94) == navy.ENEMY
    assert sim.navy.order_move(tf.id, 94) == [] and "enemy port" in sim.navy.refusal


def test_in_peace_a_foreign_port_takes_a_visit_then_sends_the_ships_home(sim):
    tf = form(sim, ["S1"])
    sim.navy.order_move(tf.id, 94)
    sail(sim, sim.navy.route_info(tf)[1])
    assert tf.location == 94 and sim.navy.port_standing("URU", 94) == navy.FOREIGN
    hours = navy.PORT_VISIT_HOURS - tf.port_hours
    sail(sim, hours - 1)
    assert tf.location == 94 and not tf.route
    sail(sim, 1)
    assert tf.route and tf.route[-1] == 1              # asked to leave: back to Montevideo
    sail(sim, 200)
    assert tf.location == 1 and tf.status == navy.DOCKED


def test_at_war_a_neutral_port_interns_ships_that_stay(sim, monkeypatch):
    war = object()
    monkeypatch.setattr(sim.navy, "_war_of", lambda tag: war if sim._get_root_nation_tag(tag) == "URU" else None)
    tf = form(sim, ["S1", "S2"])
    sim.navy.order_move(tf.id, 94)
    sail(sim, sim.navy.route_info(tf)[1])
    assert tf.location == 94 and sim.navy.port_standing("URU", 94) == navy.NEUTRAL
    ship = sim.navy.ships["S1"]
    ship.hull = 50
    sim.navy.daily_tick()
    assert ship.hull == 50                             # no repairs in a neutral port
    sail(sim, navy.PORT_VISIT_HOURS)
    assert tf.id not in sim.navy.task_forces
    assert ship.status == navy.INTERNED and ship.interned_by == "ARG" and not ship.can_sail()
    assert sim.navy.form_task_force(["S1"], "surface")[0] is None
    monkeypatch.setattr(sim.navy, "_war_of", lambda tag: None)        # the war is over
    sim.navy.daily_tick()
    assert ship.status == navy.DOCKED and ship.interned_by is None


def test_own_ports_repair_and_resupply(sim):
    ship = sim.navy.ships["S1"]
    ship.hull, ship.engine, ship.supply, ship.current_crew = 50, 80, 10, 20
    sim.navy.daily_tick()
    assert ship.hull == 50 + navy.REPAIR_PER_DAY and ship.engine == 80 + navy.REPAIR_PER_DAY
    assert ship.supply == 10 + navy.RESUPPLY_PER_DAY and ship.current_crew > 20


# --- Sight --------------------------------------------------------------------------------------

def _coast(sim, water):
    return next(n for n in sim.navy._neighbours(water) if not sim.navy.is_water(n))


def test_a_task_force_spots_units_on_the_shore_beside_it(sim, monkeypatch):
    tf = form(sim, ["S1"])
    tf.location, tf.status = 116, navy.AT_SEA
    sim.navy._sync(tf)
    shore = _coast(sim, 116)
    unit = next(u for u in sim._all_units() if sim._get_root_nation_tag(u.nation) != "URU")
    unit.location = shore
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    sim.navy.spot_land(tf)
    assert unit.id in tf.units_spoted
    assert unit.id in sim.navy.units_seen_by({"URU"})
    assert shore in sim.navy.lit_by({"URU"}) and 116 in sim.navy.lit_by({"URU"})
    own = next(u for u in sim._all_units() if u.nation == "URU")
    own.location = shore
    sim.navy.spot_land(tf)
    assert own.id not in tf.units_spoted               # our own aren't spotted
    unit.location = next(p.province_id for p in sim.game_map.provinceObjects
                         if not p.iswater and not sim.navy.is_port(p.province_id))
    sim.navy.spot_land(tf)
    assert unit.id not in tf.units_spoted              # gone from the shore: lost


def _meet(sim, a, b, where=116):
    for tf in (a, b):
        tf.location, tf.status = where, navy.AT_SEA
        sim.navy._sync(tf)


def test_ships_spot_other_ships_by_rolls_and_only_in_the_same_province(sim, monkeypatch):
    ours, theirs = form(sim, ["S1"]), form(sim, ["S16"])
    _meet(sim, ours, theirs)
    theirs.location = 117
    sim.navy._sync(theirs)
    monkeypatch.setattr(random, "randint", lambda a, b: a)            # every roll succeeds
    sim.navy.spot_ships()
    assert ours.tfs_spoted == []                                       # not in the same province
    theirs.location = 116
    sim.navy._sync(theirs)
    monkeypatch.setattr(random, "randint", lambda a, b: b)            # every roll fails
    sim.navy.spot_ships()
    assert ours.tfs_spoted == [] and theirs.tfs_spoted == []           # there, but not seen yet
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    sim.navy.spot_ships()
    assert ours.tfs_spoted == [theirs.id] and theirs.spoted_by == [ours.id]
    assert theirs.id in sim.navy.tfs_seen_by({"URU"})
    monkeypatch.setattr(random, "randint", lambda a, b: b)
    sim.navy.spot_ships()
    assert ours.tfs_spoted == [theirs.id]                              # spotted stays spotted...
    theirs.location = 117
    sim.navy._sync(theirs)
    sim.navy.spot_ships()
    assert ours.tfs_spoted == [] and theirs.spoted_by == []            # ...until one of them leaves


def test_spotting_is_gear_and_commander_and_ships_less_the_size_of_the_sea(sim, monkeypatch):
    nv = sim.navy
    gunboat = form(sim, ["S1"])
    cruisers = form(sim, ["S10", "S11"])
    for tf in (gunboat, cruisers):
        tf.location, tf.status = 114, navy.AT_SEA                      # a small stretch of the Plate
    monkeypatch.setattr(nv, "commander_skill", lambda tf: 40)
    assert nv.size_penalty(114) == 0
    assert nv.tf_spotting(gunboat) == navy.SPOT_BASE + navy.SPOT_PER_EQUIPMENT * 1 + 10
    assert nv.tf_spotting(cruisers) == (navy.SPOT_BASE + navy.SPOT_PER_EQUIPMENT * 3 + 10
                                        + navy.SPOT_PER_EXTRA_SHIP)
    big = max((p["id"] for p in sim.game_map.provinces if nv.is_water(p["id"])), key=nv.region_size)
    assert nv.size_penalty(big) == navy.SIZE_PENALTY_MAX
    gunboat.location = big
    assert nv.tf_spotting(gunboat) < nv.tf_spotting(cruisers)
    # A big ship is easier to see than a gunboat, and a bigger task force than a lone ship.
    assert nv.tf_visibility(cruisers) > nv.tf_visibility(gunboat)


def test_steamers_burn_coal_and_slower_is_cheaper(sim):
    cruiser = sim.navy.ships["S10"]
    assert cruiser.fuel == cruiser.fuelCapacity > 0
    assert cruiser.fuel_per_hour(cruiser.speed) == cruiser.FuelConsuption
    assert cruiser.fuel_per_hour(cruiser.speed / 2) == cruiser.FuelConsuption / 4
    cruiser.issailboat = True
    assert cruiser.fuel_per_hour(cruiser.speed) == 0


def test_a_voyage_burns_coal_and_sets_the_speed_made(sim):
    tf = form(sim, ["S1"])
    ship = sim.navy.ships["S1"]
    sim.navy.order_move(tf.id, 94)
    sail(sim, navy.STEAM_HOURS)
    steam = ship.FuelConsuption * navy.STEAM_FUEL_SHARE * navy.STEAM_HOURS
    assert abs(ship.fuel - (ship.fuelCapacity - steam)) < 1e-6 and ship.current_speed == ship.speed
    sail(sim, 3)
    assert ship.fuel < ship.fuelCapacity
    sail(sim, sim.navy.route_info(tf)[1])
    assert ship.current_speed == 0


def test_no_voyage_without_the_coal_and_a_force_stops_when_it_runs_out(sim):
    tf = form(sim, ["S1", "S2"])
    rivera = sim.navy.ships["S2"]
    rivera.fuel = 0.5
    assert sim.navy.order_move(tf.id, 94) == [] and "coal" in sim.navy.refusal
    rivera.fuel = rivera.fuelCapacity
    assert sim.navy.order_move(tf.id, 94)
    sail(sim, navy.STEAM_HOURS + sim.navy.tf_step_hours(tf))           # out of port, at sea
    assert sim.navy.is_water(tf.location)
    rivera.fuel = 0.01
    sail(sim, 1)
    assert tf.out_of_fuel and not tf.route and tf.status == navy.AT_SEA
    assert sim.navy.order_move(tf.id, 1) == [] and "coal" in sim.navy.refusal


def test_food_runs_down_at_sea_then_morale(sim):
    tf = form(sim, ["S1"])
    _meet(sim, tf, tf)
    ship = sim.navy.ships["S1"]
    sim.navy.daily_tick()
    assert ship.supply == 100 - navy.SUPPLY_PER_DAY_AT_SEA and ship.moral == 100
    ship.supply = 0
    sim.navy.daily_tick()
    assert ship.moral == 100 - navy.HUNGRY_MORALE_PER_DAY


def test_own_ports_refuel(sim):
    ship = sim.navy.ships["S10"]
    ship.fuel = 0
    sim.navy.daily_tick()
    assert ship.fuel == ship.fuelCapacity * navy.REFUEL_PER_DAY


def test_the_navy_is_saved_and_loaded(sim, tmp_path):
    import savegame
    tf = form(sim, ["S1", "S2"])
    sim.navy.order_move(tf.id, 94)
    sail(sim, 10)
    where, route = tf.location, list(tf.route)
    path = savegame.save_game(sim, tmp_path / "navy.gbs", strict=True)
    tf.location, tf.route = 1, []
    savegame.load_game(sim, path)
    loaded = sim.navy.task_forces[tf.id]
    assert loaded.location == where and loaded.route == route
    assert sim.navy.ships["S1"].tf_id == tf.id and sim.navy.ships["S1"].location == where
    assert sim.people_manager.get_person(sim.navy.ships["S1"].captain_id).job == navy.NAVY_JOB


def test_visibility_is_the_ships_size_not_its_crew():
    small = navy.Ship("X1", "Small", "", "gunboat", "URU", 1, 1, crew=500, displacement=400, keel=45)
    big = navy.Ship("X2", "Big", "", "armored_cruiser", "URU", 1, 1, crew=50, displacement=6840, keel=105)
    assert small.visibility() == 19 and big.visibility() == navy.VISIBILITY_MAX
    longer = navy.Ship("X3", "Long", "", "gunboat", "URU", 1, 1, displacement=400, keel=90)
    assert longer.visibility() > small.visibility()


def test_land_units_on_the_shore_spot_task_forces_by_their_size(sim, monkeypatch):
    nv = sim.navy
    tf = form(sim, ["S10", "S11"])                     # Argentine armored cruisers
    tf.location, tf.status = 116, navy.AT_SEA
    nv._sync(tf)
    shore = _coast(sim, 116)
    watcher = next(u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2))
    watcher.location = shore
    monkeypatch.setattr(random, "randint", lambda a, b: b)            # every roll fails
    nv.spot_from_shore(tf)
    assert tf.spoted_by_units == [] and tf.id not in nv.tfs_seen_by({"URU"})
    monkeypatch.setattr(random, "randint", lambda a, b: a)            # every roll succeeds
    nv.spot_from_shore(tf)
    assert watcher.id in tf.spoted_by_units and tf.id in nv.tfs_seen_by({"URU"})
    monkeypatch.setattr(random, "randint", lambda a, b: b)
    nv.spot_from_shore(tf)
    assert watcher.id in tf.spoted_by_units            # stays in sight while both stay
    watcher.location = next(p.province_id for p in sim.game_map.provinceObjects
                            if not p.iswater and not nv.is_port(p.province_id))
    nv.spot_from_shore(tf)
    assert watcher.id not in tf.spoted_by_units        # the unit marched inland
    # A big ship is easier to make out from the shore than a small one, and the open sea is harder.
    gunboat = form(sim, ["S1"])
    gunboat.location = 116
    watcher.location = shore
    chance = lambda force: (nv.unit_spotting(watcher, force) + nv.tf_visibility(force)) // 2
    assert chance(tf) > chance(gunboat)
    big = max((p["id"] for p in sim.game_map.provinces if nv.is_water(p["id"])), key=nv.region_size)
    watcher.unit_spotting = [500, 500]
    near = nv.unit_spotting(watcher, tf)
    tf.location = big
    assert nv.unit_spotting(watcher, tf) == max(0, near - navy.SIZE_PENALTY_MAX)


def test_a_force_under_way_sweeps_more_sea_the_faster_it_goes(sim):
    nv = sim.navy
    tf = form(sim, ["S10"])
    tf.location, tf.status = 114, navy.AT_SEA
    still = nv.tf_spotting(tf)
    tf.status = navy.SAILING
    assert nv.tf_spotting(tf) == still + int(navy.SPOT_PER_KNOT * nv.tf_speed(tf))
    assert sim.navy.ships["S10"].size == sim.navy.ships["S10"].visibility() == navy.VISIBILITY_MAX


def test_idle_at_sea_burns_banked_fires_and_laid_up_in_port_burns_none(sim):
    tf = form(sim, ["S10"])
    ship = sim.navy.ships["S10"]
    sail(sim, 5)
    assert ship.fuel == ship.fuelCapacity                              # docked: cold
    tf.location, tf.status = 116, navy.AT_SEA
    sim.navy._sync(tf)
    sail(sim, 10)
    assert abs(ship.fuel - (ship.fuelCapacity - 10 * ship.FuelConsuption * navy.IDLE_FUEL_SHARE)) < 1e-6
    assert ship.idle_fuel_per_hour(navy.AT_SEA) < ship.fuel_per_hour(ship.speed)


def test_ordering_a_force_to_its_own_water_stops_it_to_idle(sim):
    tf = form(sim, ["S1"])
    sim.navy.order_move(tf.id, 94)
    sail(sim, navy.STEAM_HOURS + sim.navy.tf_step_hours(tf))
    assert tf.status == navy.SAILING and sim.navy.is_water(tf.location)
    assert sim.navy.order_move(tf.id, tf.location) == []
    assert tf.status == navy.AT_SEA and not tf.route and sim.navy.refusal is None


def test_a_force_idling_at_sea_runs_out_of_coal(sim):
    tf = form(sim, ["S1"])
    tf.location, tf.status = 116, navy.AT_SEA
    sim.navy._sync(tf)
    sim.navy.ships["S1"].fuel = 0.01
    sail(sim, 1)
    assert tf.out_of_fuel and tf.status == navy.AT_SEA
    assert sim.navy.order_move(tf.id, 1) == [] and "coal" in sim.navy.refusal


def test_the_coal_to_raise_steam_counts_before_leaving_port(sim):
    tf = form(sim, ["S1"])
    ship = sim.navy.ships["S1"]
    route = sim.navy.path(tf, 116)
    voyage = sim.navy.fuel_needed(tf, sim.navy.tf_step_hours(tf) * len(route))[ship.id]
    ship.fuel = voyage + 0.01                                          # enough to sail, not to raise steam too
    assert sim.navy.order_move(tf.id, 116) == [] and "coal" in sim.navy.refusal


def test_every_starting_ship_can_reach_the_open_sea(sim):
    """No ship starts in a port whose way out is too shallow for its draft (the Garibaldis at
    Buenos Aires once were)."""
    n = sim.navy
    sea = [p.province_id for p in sim.game_map.provinceObjects
           if p.iswater and n.depth_of(p.province_id) >= navy.OPEN_SEA_DEPTH]
    stuck = [(s.name, s.location, s.draft) for s in sorted(n.ships.values(), key=lambda s: s.id)
             if not any(n.path(s, w) is not None for w in sea)]
    assert stuck == []
