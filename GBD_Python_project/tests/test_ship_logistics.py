"""Ports (level, berths, anchoring) and the cargo mission: cargo task forces in the logistics
system (shipLogistics.py) and worked by hand in port."""
import navy
from test_navy import command_navy, form, sail
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def run(sim, hours):
    """The navy and every logistics manager's ship orders, an hour at a time."""
    for _ in range(hours):
        sim.tick_count = getattr(sim, "tick_count", 0) + 1
        sim.navy.hourly_tick()
        for manager in sim.logistic_man:
            manager.execute_ship_assignments_tick()


def province(sim, pid):
    return sim.game_map.get_province_object_by_id(pid)


def cargo_tf(sim, ship_id="S5"):
    return form(sim, [ship_id], "cargo")


def arrive(sim, tf, port):
    """Sail a task force to a port and let it come in."""
    route = sim.navy.order_move(tf.id, port)
    assert route, sim.navy.refusal
    run(sim, sim.navy.route_info(tf)[1])
    assert tf.location == port and not tf.route


# --- Ports ----------------------------------------------------------------------------------

def test_ports_have_levels_berths_and_a_handling_pace(sim):
    nv = sim.navy
    assert [nv.port_level(p) for p in (1, 27, 94, 101)] == [2, 2, 3, 1]
    assert nv.port_level(15) == 0 and nv.port_berths(15) == navy.PORT_BERTHS_BASE
    assert nv.port_berths(1) == navy.PORT_BERTHS_BASE + 2 * navy.PORT_BERTHS_PER_LEVEL
    assert nv.port_level(116) == 0                     # water is no port
    for ship in nv.ships.values():                     # everyone starts at a berth
        assert nv.berths_used(ship.location) <= nv.port_berths(ship.location)
    tf = cargo_tf(sim)
    assert nv.handling_tons(tf) == navy.HANDLING_TONS_PER_LEVEL * 3


def test_a_task_force_with_no_berth_anchors_and_docks_when_one_is_free(sim):
    nv = sim.navy
    first, second = form(sim, ["S1", "S2"]), form(sim, ["S3"])
    arrive(sim, first, 15)                             # Punta del Este: 2 berths
    assert first.status == navy.DOCKED
    arrive(sim, second, 15)
    assert second.status == navy.ANCHORED and nv.tf_ships(second)[0].status == navy.ANCHORED
    assert nv.handling_tons(second) == navy.ANCHOR_TONS_PER_HOUR
    ok, _ = nv.disband(second.id)
    assert not ok                                      # not from anchor
    ship = nv.tf_ships(second)[0]
    ship.hull = 50
    run(sim, 24)
    assert ship.hull == 50                             # no repairs at anchor
    nv.order_move(first.id, 1)
    run(sim, 1)                                        # raising steam frees the berths
    assert second.status == navy.DOCKED


# --- Cargo by hand ----------------------------------------------------------------------------

def test_the_player_loads_and_unloads_a_cargo_task_force_by_hand(sim):
    nv = sim.navy
    tf = cargo_tf(sim)
    montevideo = province(sim, 1)
    montevideo.suply = before = 50000
    ok, text = nv.set_cargo_mode(tf.id, "load_supply")
    assert ok, text
    assert not tf.automatic
    run(sim, 1)
    rate = navy.HANDLING_TONS_PER_LEVEL * 3 * navy.CARGO_POINTS_PER_TON
    assert nv.cargo_points(tf, "supply") == rate and montevideo.suply == before - rate
    run(sim, 20)                                       # 1,100 t at 120 t an hour: full in 10
    assert nv.cargo_room_points(tf) == 0 and tf.cargo_mode is None
    aboard = nv.cargo_points(tf, "supply")
    assert montevideo.suply == before - aboard
    colonia = province(sim, 2)
    arrive(sim, tf, 2)                                 # Colonia: a quay, 40 t an hour
    there = colonia.suply
    assert nv.set_cargo_mode(tf.id, "unload")[0]
    run(sim, 1)
    assert colonia.suply == there + navy.HANDLING_TONS_PER_LEVEL * navy.CARGO_POINTS_PER_TON
    run(sim, 40)
    assert nv.cargo_points(tf, "supply") == 0 and colonia.suply == there + aboard


def test_cargo_is_worked_only_in_the_right_ports(sim):
    nv = sim.navy
    tf = cargo_tf(sim)
    assert not nv.set_cargo_mode(form(sim, ["S1"]).id, "load_supply")[0]     # no cargo mission
    nv.order_move(tf.id, 116)
    run(sim, nv.route_info(tf)[1])
    assert not nv.set_cargo_mode(tf.id, "load_supply")[0]                    # at sea
    arrive(sim, tf, 94)                                                        # Buenos Aires: foreign
    assert not nv.set_cargo_mode(tf.id, "load_supply")[0]
    assert not nv.set_cargo_mode(tf.id, "unload")[0]


def test_sailing_ends_the_cargo_work(sim):
    nv = sim.navy
    tf = cargo_tf(sim)
    nv.set_cargo_mode(tf.id, "load_ammo")
    nv.order_move(tf.id, 2)
    assert tf.cargo_mode is None


# --- Cargo for the planner ------------------------------------------------------------------

def _argentine_cargo(sim):
    sim.navy.ai_form_cargo()
    tf = next(t for t in sim.navy.task_forces.values() if t.nation == "ARG" and t.mission == "cargo")
    assert tf.automatic and tf.location == 94
    return tf, sim._get_logistics_manager("ARG")


def test_the_ai_puts_its_cargo_ships_in_task_forces_and_the_players_unless_held(sim):
    command_navy(sim)
    sim.navy.ships["S5"].player_hold = True            # the player's Rio Negro, disbanded by hand
    sim.navy.ai_form_cargo()
    assert sim.navy.ships["S19"].tf_id                 # Argentina's Chaco
    assert sim.navy.ships["S5"].tf_id is None


def test_the_planner_ships_supply_to_a_hub_on_the_water(sim):
    tf, manager = _argentine_cargo(sim)
    parana = province(sim, 89)
    sim.set_logistics_hub("ETR", 89)
    assert 89 in manager.logistics_hubs
    parana.suply = 0
    parana.set_target_suply(30000)
    province(sim, 94).suply = stock = 60000
    assert manager._plan_ship_refills() == 1
    order = manager.ship_order_of(tf.id)
    assert order["source_province_id"] == 94
    assert order["destination_province_id"] == 89 and order["target_amount"] == sim.navy.cargo_room_points(tf)
    assert manager._in_transit_to_hub(89) == order["target_amount"]
    assert order in manager.open_assignments()
    for _ in range(24 * 10):
        run(sim, 1)
        if order["status"] == "completed":
            break
    assert order["status"] == "completed", order
    assert order["delivered_amount"] == order["target_amount"] > 0
    assert parana.suply == order["delivered_amount"]
    assert province(sim, 94).suply == stock - order["delivered_amount"]


HUB = 2   # Colonia: the cargo ship reaches it from Montevideo; the rails don't (patched in below)


def _uruguayan_cargo(sim, need, rails=True, monkeypatch=None):
    """A cargo task force for Uruguay's planner, Montevideo with supply to spare and a hub at
    Colonia wanting need. rails: lay a line from Montevideo to Colonia (monkeypatch)."""
    command_navy(sim)
    tf = cargo_tf(sim)
    tf.automatic = True
    manager = sim._get_logistics_manager("URU")
    if rails:
        monkeypatch.setattr(manager, "_rail_path_exists", lambda a, b: {a, b} <= {1, HUB})
    sim.set_logistics_hub("URU", HUB)
    colonia = province(sim, HUB)
    colonia.suply = 0
    colonia.set_target_suply(need)
    province(sim, 1).suply = 200000
    trains = manager._available_trains_for_planning()
    assert trains and all(t.location == 1 for t in trains)
    return tf, manager, trains


def _train_orders(manager):
    return [a for a in manager.manual_train_assignments if a["destination_province_id"] == HUB]


def test_a_free_train_goes_before_a_ship(sim, monkeypatch):
    tf, manager, trains = _uruguayan_cargo(sim, 1000, monkeypatch=monkeypatch)
    manager._plan_ship_refills(trains)
    assert manager.ship_order_of(tf.id) is None
    order, = _train_orders(manager)
    assert order["source_province_id"] == 1 and order["target_amount"] > 0
    assert manager.ship_shortfall == 0


def test_a_ship_sails_when_the_trains_are_busy(sim, monkeypatch):
    tf, manager, _ = _uruguayan_cargo(sim, 1000, monkeypatch=monkeypatch)
    manager._plan_ship_refills([])                          # every train has an order
    order = manager.ship_order_of(tf.id)
    assert order is not None and order["source_province_id"] == 1 and order["destination_province_id"] == HUB


def test_a_ship_sails_where_the_rails_dont_reach(sim):
    tf, manager, trains = _uruguayan_cargo(sim, 1000, rails=False)
    manager._plan_ship_refills(trains)
    assert manager.ship_order_of(tf.id) is not None and not _train_orders(manager)


def test_a_ship_carries_what_the_free_trains_cannot(sim, monkeypatch):
    tf, manager, trains = _uruguayan_cargo(sim, 10 ** 6, monkeypatch=monkeypatch)
    room = sum(t.suplyCapacity - t.suply for t in trains)
    manager._plan_ship_refills(trains)
    assert not trains                                       # every free train took a load first
    assert sum(a["target_amount"] for a in _train_orders(manager)) == room
    assert manager.ship_order_of(tf.id) is not None         # and the ship the rest


def test_the_daily_planner_uses_the_trains_and_leaves_the_ship_in_port(sim, monkeypatch):
    tf, manager, _ = _uruguayan_cargo(sim, 1000, monkeypatch=monkeypatch)
    manager._generate_province_target_requests()
    manager._run_daily_logistics_planner()
    assert manager.ship_order_of(tf.id) is None and _train_orders(manager)


def test_the_planner_ships_ammo_where_the_trains_dont(sim):
    tf, manager = _argentine_cargo(sim)
    province(sim, 94).ammo_depot = 5000
    province(sim, 94).ammo = sum(b.ammo_storage for b in province(sim, 94).buildings) + 5000
    left = manager._plan_ship_ammo(89, 3000)
    order = manager.ship_order_of(tf.id)
    assert left == 0 and order["ammo_target"] == 3000 and order["target_amount"] == 0


def test_the_planner_uses_only_automatic_cargo_forces_in_its_own_ports(sim):
    tf, manager = _argentine_cargo(sim)
    assert manager._available_cargo_tfs() == [tf]
    tf.automatic = False
    assert manager._available_cargo_tfs() == []
    assert manager.create_ship_supply_assignment(tf.id, 94, 89, 1000) is None
    tf.automatic = True
    assert manager.create_ship_supply_assignment(tf.id, 94, 73, 1000) is None   # too shallow for it


def test_the_player_sailing_an_automatic_force_takes_it_off_the_planner(sim):
    nv = sim.navy
    tf = cargo_tf(sim)
    manager = sim._get_logistics_manager("URU")
    order = manager.create_ship_supply_assignment(tf.id, 1, 2, 5000)
    assert order is not None and tf.automatic
    assert nv.player_order_move(tf.id, 15)
    assert not tf.automatic and order["status"] == "cancelled"
    assert nv.set_automatic(tf.id, True)[0] and tf.automatic


def test_a_cargo_force_waits_for_supply_then_gives_up(sim):
    tf = cargo_tf(sim)
    manager = sim._get_logistics_manager("URU")
    order = manager.create_ship_supply_assignment(tf.id, 1, 2, 5000)
    province(sim, 1).suply = 0
    run(sim, 2)
    assert order["phase"] == "loading" and order["status"] == "active"
    province(sim, 1).suply = 0
    for _ in range(60):
        province(sim, 1).suply = 0                     # nothing comes in
        run(sim, 1)
    assert order["status"] == "failed" and order["reason"] == "nothing-to-load"
