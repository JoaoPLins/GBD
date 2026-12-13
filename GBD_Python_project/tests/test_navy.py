"""The navies (navy.py): ships, naval HQs, captains and admirals, sailing the water provinces."""
import navy
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def sail(sim, hours):
    for _ in range(hours):
        sim.navy.hourly_tick()


def test_the_ships_load_docked_in_their_ports(sim):
    ships = sim.navy.ships
    assert ships and sim.navy.hqs
    assert {s.nation for s in ships.values()} >= {"URU", "ARG", "BRA"}
    for ship in ships.values():
        assert sim.navy.is_port(ship.location) and ship.status == navy.DOCKED
        assert ship.hq_id in sim.navy.hqs


def test_every_ship_has_a_captain_and_every_hq_an_admiral_from_the_navy(sim):
    people = sim.people_manager
    for ship in sim.navy.ships.values():
        captain = people.get_person(ship.captain_id)
        assert captain is not None, ship.name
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
        assert getattr(unit, "leader_id", 0) not in navy_people
        assert not set(getattr(unit, "officers", [])) & navy_people


def test_a_ship_sails_by_water_province_by_province(sim):
    ship = sim.navy.ships["S1"]                        # a gunboat at Montevideo
    route = sim.navy.order_move("S1", 94)              # to Buenos Aires
    assert route and route[-1] == 94
    assert all(sim.navy.is_water(p) for p in route[:-1])
    assert ship.status == navy.RAISING_STEAM
    sail(sim, navy.STEAM_HOURS)
    assert ship.status == navy.SAILING and ship.location == 1
    sail(sim, sim.navy.step_hours(ship))
    assert ship.location == route[0]
    sail(sim, 200)
    assert ship.location == 94 and ship.status == navy.DOCKED and not ship.route


def test_a_ship_at_sea_sails_at_once_and_stops_at_sea(sim):
    ship = sim.navy.ships["S1"]
    ship.location, ship.status = 116, navy.AT_SEA
    sim.navy.order_move("S1", 117)
    assert ship.status == navy.SAILING
    sail(sim, sim.navy.step_hours(ship))
    assert ship.location == 117 and ship.status == navy.AT_SEA


def test_faster_ships_take_fewer_hours(sim):
    gunboat, cruiser = sim.navy.ships["S1"], sim.navy.ships["S15"]
    assert sim.navy.step_hours(cruiser) < sim.navy.step_hours(gunboat)


def test_a_deep_ship_cannot_enter_shallow_water(sim):
    # Porto Alegre lies up the shallow Lagoa dos Patos.
    assert sim.navy.path(sim.navy.ships["S20"], 52) is None           # Floriano, 4 m
    assert sim.navy.path(sim.navy.ships["S22"], 52)                   # Tymbira, 3 m
    assert sim.navy.order_move("S20", 52) == []
    assert "draft" in sim.navy.refusal


def test_ships_do_not_sail_inland_or_over_land(sim):
    ship = sim.navy.ships["S1"]
    inland = next(p.province_id for p in sim.game_map.provinceObjects
                  if not p.iswater and not sim.navy.is_port(p.province_id))
    assert sim.navy.order_move("S1", inland) == [] and "inland" in sim.navy.refusal
    # Colonia is next to Montevideo by land, but a ship goes round by water.
    route = sim.navy.path(ship, 2)
    assert route and all(sim.navy.is_water(p) for p in route[:-1])


def test_the_navy_is_saved_and_loaded(sim, tmp_path):
    import savegame
    ship = sim.navy.ships["S1"]
    sim.navy.order_move("S1", 94)
    sail(sim, 10)
    where, route = ship.location, list(ship.route)
    path = savegame.save_game(sim, tmp_path / "navy.gbs", strict=True)
    ship.location, ship.route = 1, []
    savegame.load_game(sim, path)
    loaded = sim.navy.ships["S1"]
    assert loaded.location == where and loaded.route == route
    assert sim.people_manager.get_person(loaded.captain_id).job == navy.NAVY_JOB
