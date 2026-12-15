"""Supply in Rio Grande do Sul: a cargo ship brings Porto Alegre's supply over the Lagoa dos
Patos to Rio Grande, where the railway to Bage starts (a chain the planner builds), columns wait
for supply on its way, and the player's cargo ships serve the planner unless held back."""
import navy
from test_navy import command_navy
from test_simulation_logistics import sim  # noqa: F401  (fixture)

PORTO_ALEGRE, CANOAS, RIO_GRANDE, BAGE = 52, 51, 27, 29


def province(sim, pid):
    return sim.game_map.get_province_object_by_id(pid)


def _brazil(sim, need=5000):
    """Brazil's planner with hubs at Canoas, Rio Grande and Bage; supply only in Porto Alegre."""
    manager = sim._get_logistics_manager("BRA")
    for pid in (CANOAS, RIO_GRANDE, BAGE):
        sim.set_logistics_hub(province(sim, pid).controller, pid)
    for pid in (CANOAS, RIO_GRANDE, BAGE):
        province(sim, pid).suply = 0
    province(sim, BAGE).set_target_suply(need)
    province(sim, PORTO_ALEGRE).suply = 60000
    return manager


def test_brazil_has_a_cargo_ship_and_a_troop_ship_that_fit_the_lagoon(sim):
    ships = {s.name: s for s in sim.navy.ships.values() if s.nation == "BRA" and not s.civilian}
    assert ships["Purus"].kind == navy.CARGO_SHIP and ships["Andrada"].kind == navy.TROOP_SHIP
    assert all(ships[n].location == RIO_GRANDE for n in ("Purus", "Andrada"))


def test_a_hub_no_train_can_fill_hands_its_need_to_the_port_on_its_railway(sim):
    manager = _brazil(sim)
    plain = manager.hub_needs()
    assert plain.get(BAGE, 0) > 0
    chained = manager.chained_hub_needs()
    assert RIO_GRANDE in manager.chained_gateways
    assert chained[RIO_GRANDE] >= plain.get(RIO_GRANDE, 0) + plain[BAGE]


def test_the_planner_ships_porto_alegres_supply_to_rio_grande(sim):
    manager = _brazil(sim)
    sim.navy.ai_form_cargo()
    tf = next(t for t in sim.navy.task_forces.values() if t.nation == "BRA" and t.mission == "cargo")
    assert manager._plan_ship_refills([]) >= 1
    order = manager.ship_order_of(tf.id)
    assert order["source_province_id"] == PORTO_ALEGRE
    assert order["destination_province_id"] == RIO_GRANDE


def test_a_column_waits_when_supply_is_coming_to_a_hub_near_the_unit(sim):
    manager = _brazil(sim)
    hubs = list(manager.logistics_hubs)
    assert not manager._supply_coming_near(BAGE, hubs)
    manager.manual_train_assignments.append({"destination_province_id": BAGE, "status": "active",
                                             "target_amount": 1000, "delivered_amount": 0})
    assert manager._supply_coming_near(BAGE, hubs)


def test_the_players_cargo_ships_serve_the_planner_unless_held_back(sim):
    command_navy(sim)
    rio_negro = sim.navy.ships["S5"]                  # Uruguay's cargo ship
    sim.navy.ai_form_cargo()
    tf = sim.navy.task_forces[rio_negro.tf_id]
    assert tf.automatic and tf.mission == "cargo"
    assert sim.navy.disband(tf.id) is not False
    assert rio_negro.tf_id is None and rio_negro.player_hold
    sim.navy.ai_form_cargo()
    assert rio_negro.tf_id is None


def test_the_player_hears_when_no_cargo_ship_is_free(sim):
    manager = sim._get_logistics_manager("URU")
    sim.navy.ships["S5"].player_hold = True
    manager._warn_no_shipping([2])
    manager._warn_no_shipping([2])                    # once a month
    notes = [n for n in sim.__dict__.get("player_messages", []) if "No free cargo ship" in n]
    assert len(notes) == 1
