"""Ammunition moves like supply: trains bring it to hubs, columns take it to the units."""
import contextlib
import io

from test_logistics_units import make_infantry, make_logistics_unit, stock_hub
from test_simulation_logistics import manager, run_days, sim  # noqa: F401  (sim is a fixture)


def province(simulation, province_id):
    return simulation.game_map.get_province_object_by_id(province_id)


def test_delivered_ammo_is_kept_in_the_province_depot(sim):
    prov = province(sim, 9)
    before = prov.ammo
    prov.add_ammo(500)
    assert prov.ammo == before + 500 and prov.ammo_depot == 500
    assert prov.take_ammo(200) == 200
    assert prov.ammo_depot == 300 and prov.ammo == before + 300


def test_a_train_can_carry_only_ammo_to_a_hub(sim):
    stock_hub(sim, "URU", 1, 20000)
    stock_hub(sim, "URU", 9, 0)
    province(sim, 1).add_ammo(3000)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        order = uru.create_manual_train_supply_assignment("1", 1, 9, 0, ammo=2500)
        assert order is not None and order["ammo_target"] == 2500
        for _ in range(24 * 4):
            sim._advance_one_tick()
            if order["status"] not in ("active", "planned"):
                break
    assert order["status"] == "completed"
    assert order["ammo_delivered"] == 2500
    assert province(sim, 9).ammo_depot == 2500
    assert sim.trains["1"].ammo == 0


def test_a_column_takes_ammo_to_a_unit_and_the_unit_refills(sim):
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_ammo(20000)
    infantry = make_infantry(sim, "URU", 3)
    infantry.ammo = 0
    make_logistics_unit(sim, "URU", 1)
    run_days(sim, 7)
    orders = [a for a in manager(sim, "URU").manual_logistics_assignments
              if a.get("destination_unit_id") == infantry.id and a.get("ammo_delivered")]
    assert orders, "no column brought ammo to the unit"
    assert infantry.ammo > 0


def test_units_with_ammo_ask_for_none(sim):
    stock_hub(sim, "URU", 1, 20000)
    infantry = make_infantry(sim, "URU", 3)
    sim.combat.issue_basic_load([infantry])
    requests = manager(sim, "URU")._generate_ammo_requests()
    assert all(r["unit_id"] != infantry.id for r in requests)


def test_hubs_short_of_ammo_get_it_by_train(sim):
    stock_hub(sim, "URU", 1, 20000)
    stock_hub(sim, "URU", 9, 0)
    province(sim, 1).add_ammo(20000)
    infantry = make_infantry(sim, "URU", 9)
    infantry.ammo = 0
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        uru._plan_ammo()
    trains = [a for a in uru.manual_train_assignments if a.get("destination_province_id") == 9 and a.get("ammo_target")]
    assert trains, "no train was sent with ammo for the front hub"


def test_trains_stock_a_province_up_to_its_ammo_target(sim):
    """No unit asks for ammo, but the player wants it stockpiled ahead of a fight."""
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_ammo(20000)
    front = province(sim, 9)
    stock_hub(sim, "URU", 9, 0)
    front.set_target_ammo(front.ammo + 3000)
    uru = manager(sim, "URU")
    assert not uru._generate_ammo_requests() or all(r["location"] != 9 for r in uru._generate_ammo_requests())
    with contextlib.redirect_stdout(io.StringIO()):
        uru._plan_ammo()
    sent = sum(a["ammo_target"] for a in uru.manual_train_assignments
               if a.get("destination_province_id") == 9 and uru._assignment_is_open(a))
    assert sent == 3000


def test_a_province_keeps_its_own_ammo_target(sim):
    """The planner doesn't strip one stockpile to fill another."""
    stock_hub(sim, "URU", 1, 20000)
    source = province(sim, 1)
    source.add_ammo(20000)
    source.set_target_ammo(source.ammo)          # all of it is to stay
    stock_hub(sim, "URU", 9, 0)
    province(sim, 9).set_target_ammo(province(sim, 9).ammo + 5000)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        uru._plan_ammo()
    assert not [a for a in uru.manual_train_assignments
                if a.get("source_province_id") == 1 and a.get("ammo_target")]


def test_an_ammo_target_off_a_hub_waits_for_one(sim):
    stock_hub(sim, "URU", 1, 20000)
    province(sim, 1).add_ammo(20000)
    province(sim, 9).set_target_ammo(5000)
    assert 9 not in manager(sim, "URU")._ammo_target_shortfalls()
