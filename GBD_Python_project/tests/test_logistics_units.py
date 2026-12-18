"""Logistics units (type 4) and militia (type 6) on the real starting map."""
import contextlib
import io

from units import create_logistics_unit, create_unit
from test_simulation_logistics import manager, planner, run_days, sim  # noqa: F401  (sim is a fixture)


def make_infantry(simulation, tag, location, suply=0, soldiers=1000):
    return create_unit(
        simulation.armies, name=f"Inf {tag} {location}", nation=tag, location=location, home=location,
        army=f"inf-{tag}-{location}", soldiers=soldiers, type_of_unit=1, leader_id=0, reserve=0,
        logistics=50, suply=suply, status=2,
    )


def make_logistics_unit(simulation, tag, location):
    return create_logistics_unit(
        simulation.armies, nation=tag, location=location, home=location, army=f"logi-{tag}-{location}",
        soldiers=100, logistics=50, suply=200, status=2,
    )


def stock_hub(simulation, tag, province_id, amount):
    simulation.game_map.get_province_object_by_id(province_id).suply = amount
    simulation.game_map.get_province_object_by_id(province_id).set_logistic_hub(True)
    simulation.set_logistics_hub(tag, province_id, True)


def unit_deliveries(simulation, tag):
    return [a for a in planner(simulation, tag).manual_logistics_assignments if a.get("destination_unit_id")]


def test_logistics_unit_carries_supply_to_a_unit_off_the_railway(sim):
    # Corrientes infantry at 80 has no rail; its logistics unit starts at 71 next to a stocked hub.
    sim.hoards = lambda unit: False      # hoarding Argentine regiments would take the column first
    stock_hub(sim, "COR", 71, 20000)
    infantry = make_infantry(sim, "COR", 80)
    make_logistics_unit(sim, "COR", 71)

    # Three days to mobilize a quartered company, then about a day per province marched.
    run_days(sim, 8)

    deliveries = unit_deliveries(sim, "COR")
    assert any(a["status"] == "completed" and a["unloaded_in_province_id"] == 80 for a in deliveries)
    assert infantry.suply > 0


def test_supply_is_unloaded_in_the_province_not_the_unit(sim):
    stock_hub(sim, "URU", 1, 20000)
    infantry = make_infantry(sim, "URU", 2)
    logistics_unit = make_logistics_unit(sim, "URU", 1)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        assignment = uru.create_manual_logistics_supply_assignment(
            logistics_unit.id, 1, 1000, destination_unit_id=infantry.id, created_by="planner",
        )
        # Walk the order: mobilize, load at 1, march to 2, unload.
        for _ in range(24 * 6):
            sim._advance_one_tick()
            if assignment["status"] not in ("active", "planned"):
                break
        infantry_suply_after_delivery = infantry.suply
    assert assignment["status"] == "completed"
    assert assignment["unloaded_in_province_id"] == 2
    # The supply went into province 2, and the unit then drew its meal from there.
    assert assignment["delivered_amount"] > 0
    province_2 = sim.game_map.get_province_object_by_id(2)
    assert province_2.suply + infantry_suply_after_delivery >= assignment["delivered_amount"]


def test_neediest_unit_is_served_first(sim):
    stock_hub(sim, "URU", 1, 20000)
    nearly_fed = make_infantry(sim, "URU", 2, suply=600)
    starving = make_infantry(sim, "URU", 3, suply=0)
    make_logistics_unit(sim, "URU", 1)  # only one logistics unit for both requests

    run_days(sim, 1)

    deliveries = unit_deliveries(sim, "URU")
    assert deliveries and deliveries[0]["destination_unit_id"] == starving.id
    assert nearly_fed.id not in {a["destination_unit_id"] for a in deliveries}


def test_logistics_unit_keeps_rations_after_unloading(sim):
    stock_hub(sim, "URU", 1, 20000)
    make_infantry(sim, "URU", 3)
    logistics_unit = make_logistics_unit(sim, "URU", 1)
    run_days(sim, 4)
    assert unit_deliveries(sim, "URU")
    assert logistics_unit.suply > 0
    assert not logistics_unit.out_of_supply


def test_logistics_units_do_not_ask_for_supply(sim):
    make_logistics_unit(sim, "COR", 80)
    run_days(sim, 1)
    assert not [r for r in planner(sim, "COR").pending_supply_requests if r["unit_id"].startswith("unit")
                and sim._find_unit_by_id(r["unit_id"]).type == 4]


def test_militia_at_home_eat_province_food(sim):
    militia = sim._find_unit_by_id("unit2")  # Colonia Guards, type 6, home province 2
    assert militia.type == 6 and militia.location == militia.home
    province = sim.game_map.get_province_object_by_id(2)
    province.food = 10000
    suply_before = militia.suply

    run_days(sim, 2)

    assert province.food < 10000          # they ate local food
    assert militia.suply == suply_before  # and took no army supply, nor ate their own
    assert not militia.out_of_supply


def test_militia_away_from_home_use_army_supply(sim):
    militia = sim._find_unit_by_id("unit2")
    militia.location = 1
    sim.game_map.get_province_object_by_id(1).suply = 5000
    home = sim.game_map.get_province_object_by_id(2)
    home.food = 10000

    run_days(sim, 2)

    assert home.food >= 10000
    assert militia.suply > 0 and not militia.out_of_supply
