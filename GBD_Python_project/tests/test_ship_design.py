"""Ship designs (shipDesign.py): the weight budget, guns by calibre, and ships built to designs."""
import pytest

import navy
import shipDesign as design
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def gunboat(**changes):
    plan = design.ShipDesign("T1", "Test", "URU", displacement=400, length=45, draft=2.5, speed=10, fuel=50,
                             batteries=[design.battery("main", 3.0, 2), design.battery("secondary", 1.5, 2)])
    plan.__dict__.update(changes)
    return plan


def test_every_starting_design_is_sound_and_every_ship_is_built_to_one(sim):
    nv = sim.navy
    assert len([p for p in nv.designs.values() if "-MER-" not in p.id]) == 17
    merchant = [p for p in nv.designs.values() if "-MER-" in p.id]
    assert merchant and any(p.sail for p in merchant) and all(p.hull == "merchant" for p in merchant)
    for plan in nv.designs.values():
        assert plan.sound(), (plan.name, plan.problems())
    for ship in nv.ships.values():
        plan = nv.designs[ship.design_id]
        assert ship.crew == plan.crew() and ship.neededCrew == plan.min_crew()
        assert ship.speed == plan.speed and ship.draft == plan.draft and ship.fuelCapacity == plan.fuel
        assert ship.FuelConsuption == plan.fuel_use() and ship.displacement == plan.displacement
        assert ship.guns == plan.gun_count() and ship.belt == plan.belt
        for b in ship.batteries:
            assert b["shells"] == b["count"] * b["rounds"]


def test_the_garibaldis_carry_their_real_armament(sim):
    garibaldi = sim.navy.ships["S10"]
    assert garibaldi.armament_text() == "2x10, 10x6, 6x4.7, 4 TT"
    assert sim.navy.ships["S11"].armament_text().startswith("4x8")       # San Martin
    assert garibaldi.belt == 6 and garibaldi.turret == 6


def test_everything_weighs_and_too_much_is_overweight():
    plan = gunboat()
    spare = plan.spare()
    assert spare > 0 and plan.sound()
    for change in ({"speed": 14}, {"belt": 2}, {"fuel": 80}):
        assert gunboat(**change).spare() < spare
    heavy = gunboat(belt=8)
    assert not heavy.sound() and any("Overweight" in p for p in heavy.problems())


def test_faster_takes_more_horsepower_and_coal():
    slow, fast = gunboat(), gunboat(speed=14)
    assert fast.horsepower() > slow.horsepower() * 2.5          # the cube of the speed
    assert fast.fuel_use() > slow.fuel_use()


def test_the_rules_of_a_battery():
    plan = gunboat(batteries=[design.battery("main", 3.0, 2), design.battery("secondary", 4.0, 2)])
    assert any("smaller calibre" in p for p in plan.problems())
    plan = gunboat(batteries=[design.battery("main", 1.5, 2, "turret")])
    assert any("turret takes" in p for p in plan.problems())
    big = design.ShipDesign("T2", "Top heavy", "URU", displacement=1000, length=60,
                            batteries=[design.battery("main", 12.0, 4, "turret")])
    assert any("high up" in p for p in big.problems())


def test_a_merchant_hull_carries_no_armour_and_only_light_guns():
    plan = design.ShipDesign("T3", "Trader", "URU", kind="cargo_ship", hull="merchant", displacement=1800,
                             length=75, speed=9, fuel=200, cargo=1000, belt=2)
    assert any("no armour" in p for p in plan.problems())
    plan.belt = 0
    plan.batteries = [design.battery("main", 6.0, 2)]
    assert any("deck guns of 4.7" in p for p in plan.problems())
    warship = gunboat(cargo=100)
    assert any("merchant hull" in p for p in warship.problems())


def test_calibre_sets_range_damage_and_penetration():
    small, big = design.gun(3.0), design.gun(12.0)
    assert big["range"] > small["range"] and big["shell"] > small["shell"]
    assert design.penetration(12.0, 3000) > design.penetration(12.0, 12000) > design.penetration(6.0, 3000)
    assert design.shell_damage(12.0, 6840) > design.shell_damage(6.0, 6840)
    assert design.shell_damage(6.0, 400) > design.shell_damage(6.0, 6840)     # a small ship suffers more


def test_designs_are_saved_kept_and_deleted(sim):
    nv = sim.navy
    plan = gunboat()
    plan.id, plan.name = nv.new_design_id("URU"), "Test class"
    saved, text = nv.save_design(plan)
    assert saved is plan and plan.id in nv.designs, text
    bad = gunboat(belt=8)
    bad.id, bad.name = nv.new_design_id("URU"), "Too heavy"
    assert nv.save_design(bad)[0] is None
    changed = nv.designs["URU-ARTIGAS"].copy("URU-ARTIGAS")
    changed.speed = 11
    assert nv.save_design(changed)[0] is None                  # ships are built to it
    assert not nv.delete_design("URU-ARTIGAS")[0]
    assert nv.delete_design(plan.id)[0] and plan.id not in nv.designs


@pytest.mark.parametrize("ship_id", ["S1", "S10", "S20"])
def test_a_ship_seen_by_its_size(sim, ship_id):
    ship = sim.navy.ships[ship_id]
    assert ship.size == navy.ship_size(ship.displacement, ship.keel)
