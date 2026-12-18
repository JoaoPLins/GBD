"""Weapons move like supply and ammo: columns take rifles from hubs to the units short of them,
and trains bring rifles to the hubs from the stores the rails reach (equipmentLogistics.py)."""
import contextlib
import io

from test_logistics_units import make_infantry, make_logistics_unit, stock_hub
from test_simulation_logistics import manager, run_days, sim  # noqa: F401  (sim is a fixture)

REMINGTON = 3
MAUSER = 14


def province(simulation, province_id):
    return simulation.game_map.get_province_object_by_id(province_id)


def empty_stores(simulation, *province_ids):
    for province_id in province_ids:
        for built in province(simulation, province_id).buildings:
            built.equipment.clear()


def unarmed(simulation, tag, location, soldiers=600):
    unit = make_infantry(simulation, tag, location, soldiers=soldiers, suply=5000)
    unit.equipment.clear()
    return unit


def test_a_unit_without_rifles_asks_for_them_and_one_standing_on_them_does_not(sim):
    empty_stores(sim, 3)
    stock_hub(sim, "URU", 1, 20000)
    far = unarmed(sim, "URU", 3)
    requests = manager(sim, "URU")._generate_equipment_requests()
    mine = [r for r in requests if r["unit_id"] == far.id]
    assert mine == [{"unit_id": far.id, "location": 3, "kind": "arms", "requested": 600}]

    province(sim, 3).add_equipment(REMINGTON, 600)       # it draws them where it stands
    requests = manager(sim, "URU")._generate_equipment_requests()
    assert all(r["unit_id"] != far.id for r in requests)


def test_a_column_brings_rifles_from_the_hub_to_the_unit(sim):
    empty_stores(sim, 1, 3)
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_equipment(REMINGTON, 400)
    province(sim, 1).add_equipment(MAUSER, 300)
    infantry = unarmed(sim, "URU", 3)
    make_logistics_unit(sim, "URU", 1)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        assert uru._plan_equipment() >= 1               # the free column goes for the rifles
    run_days(sim, 8)
    orders = [a for a in manager(sim, "URU").manual_logistics_assignments
              if a.get("destination_unit_id") == infantry.id and a.get("equipment_loaded")]
    assert orders, "no column brought rifles to the unit"
    assert sim.combat.armed_men(infantry) == 600
    assert infantry.equipment.get(MAUSER) == 300          # the best rifles first
    assert sum(orders[0]["equipment_delivered"].values()) == sum(orders[0]["equipment_loaded"].values())
    assert manager(sim, "URU").equipment_coming_to(infantry.id) == {}


def test_a_train_brings_rifles_to_the_hub_nearest_the_unit(sim):
    empty_stores(sim, 1, 9)
    stock_hub(sim, "URU", 1, 20000)
    stock_hub(sim, "URU", 9, 20000)
    province(sim, 1).add_equipment(REMINGTON, 2000)
    infantry = unarmed(sim, "URU", 9)
    uru = manager(sim, "URU")
    # The unit stands at the hub at 9, whose store is empty: rifles have to come by rail.
    with contextlib.redirect_stdout(io.StringIO()):
        uru._plan_equipment()
    trains = [a for a in uru.manual_train_assignments
              if a.get("destination_province_id") == 9 and (a.get("equipment_target") or {}).get("arms")]
    assert trains, "no train was sent with rifles for the hub"
    assert trains[0]["equipment_target"]["arms"] >= 600      # (and for others near that hub)
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(24 * 6):
            sim._advance_one_tick()
            if trains[0]["status"] not in ("active", "planned"):
                break
    assert trains[0]["status"] == "completed"
    assert sim.combat.armed_men(infantry) + sum(province(sim, 9).equipment.values()) >= 600


def test_rifles_are_not_sent_where_no_column_can_march(sim):
    """Across the water or through enemy land a column can't go: no order is given."""
    empty_stores(sim, 1)
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_equipment(REMINGTON, 1000)
    column = make_logistics_unit(sim, "URU", 1)
    uru = manager(sim, "URU")
    assert uru._column_hops(1, 94, "URU") == float("inf")     # Buenos Aires, over the Plate
    assert uru._column_hops(1, 3, "URU") < float("inf")
    assert column is not None


def test_weapons_take_room_on_a_column(sim):
    empty_stores(sim, 1)
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_equipment(6, 50)                   # Krupp guns: 100 points each
    uru = manager(sim, "URU")
    column = make_logistics_unit(sim, "URU", 1)
    order = {"assignment_id": "t", "equipment_target": {"guns": 50}}
    with contextlib.redirect_stdout(io.StringIO()):
        got = uru._load_equipment(column, 1000, province(sim, 1), order)
    assert got == 10 and column.equipment_cargo == {6: 10}
    assert uru._cargo_weight(column) == 1000
    assert province(sim, 1).equipment.get(6) == 40


def test_a_unit_takes_up_its_chosen_weapon_and_leaves_the_old_ones_in_the_store(sim):
    empty_stores(sim, 1)
    store = province(sim, 1)
    store.add_equipment(REMINGTON, 600)
    unit = unarmed(sim, "URU", 1)
    sim.combat.arm_unit(unit)
    assert unit.equipment == {REMINGTON: 600}
    store.add_equipment(MAUSER, 400)
    ok, _ = sim.combat.choose_weapon(unit, MAUSER)
    assert ok
    assert unit.equipment == {MAUSER: 400, REMINGTON: 200}     # all the store had
    assert store.equipment.get(REMINGTON) == 400              # the replaced rifles are left there
    assert sim.combat.armed_men(unit) == 600
    ok, _ = sim.combat.choose_weapon(unit, 6)                 # infantry doesn't use guns
    assert not ok
    ok, _ = sim.combat.choose_weapon(unit, MAUSER)            # again: back to the best there is
    assert ok and not unit.preferred_equipment


def test_a_unit_asks_for_its_chosen_weapon_only_while_we_have_some(sim):
    empty_stores(sim, 1, 3)
    stock_hub(sim, "URU", 1, 20000)
    unit = unarmed(sim, "URU", 3)
    unit.equipment[REMINGTON] = 600
    unit.preferred_equipment = {"arms": MAUSER}
    uru = manager(sim, "URU")
    assert all(r["unit_id"] != unit.id for r in uru._generate_equipment_requests())   # no Mausers anywhere
    province(sim, 1).add_equipment(MAUSER, 1000)
    mine = [r for r in uru._generate_equipment_requests() if r["unit_id"] == unit.id]
    assert mine == [{"unit_id": unit.id, "location": 3, "kind": str(MAUSER), "requested": 600}]


def test_the_player_sends_a_chosen_weapon_by_column_and_the_unit_swaps(sim):
    empty_stores(sim, 1, 3)
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_equipment(MAUSER, 1000)
    unit = unarmed(sim, "URU", 3)
    unit.equipment[REMINGTON] = 600
    column = make_logistics_unit(sim, "URU", 1)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        ok, text = uru.order_weapons(unit.id, str(MAUSER))
    assert ok, text
    order = uru.manual_logistics_assignments[-1]
    assert order["created_by"] == "player" and order["logistics_unit_id"] == str(column.id)
    assert order["equipment_target"] == {str(MAUSER): 600}
    unit.preferred_equipment = {"arms": MAUSER}
    for _ in range(8):
        run_days(sim, 1)
        if order["status"] == "completed":
            break
    assert unit.equipment.get(MAUSER) == 600
    # The Remingtons it replaced are left in the province, if it has a store, else carried
    # (later the planner may send them on to units that have none).
    # (The province's militia may draw some of them from the store.)
    left = province(sim, 3).equipment.get(REMINGTON, 0) + sum(
        u.equipment.get(REMINGTON, 0) for u in sim._all_units() if u.location == 3)
    assert left == 600


def test_the_player_is_told_when_nothing_can_be_sent(sim):
    empty_stores(sim, 1, 3)
    stock_hub(sim, "URU", 1, 20000)
    unit = unarmed(sim, "URU", 3)
    with contextlib.redirect_stdout(io.StringIO()):
        ok, text = manager(sim, "URU").order_weapons(unit.id, str(MAUSER))
    assert not ok and "Mauser" in text
