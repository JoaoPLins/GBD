"""Supply rules.

- A unit eats once a day: 1 supply per soldier, x1.5 while marching
  (rests included), x0.5 while quartered. No other extra costs.
- A unit never carries more than its logistics value.
- A unit that can't pay its daily meal is marked out of supply.
- Province supply above storage capacity spoils by 5% a day.
"""
from pathlib import Path
import contextlib
import io

import pytest

from gameMap import Map
from nations import NationManager
from provinces import Province
from simulation import Simulation
from units import Unit, load_starting_units

DATA = Path(__file__).resolve().parents[1] / "QgizFiles"

DEPLOYED, QUARTERED, MOVING, RESTING = 1, 2, 3, 4


def make_unit(soldiers=600, status=DEPLOYED, suply=0):
    return Unit("u1", "Test", "URU", 1, 1, 1, soldiers, 1, 0, 0, 0, suply, status)


@pytest.mark.parametrize(
    "status, marching, expected",
    [
        (DEPLOYED, False, 600),
        (QUARTERED, False, 300),
        (MOVING, True, 900),
        (RESTING, True, 900),   # resting during a march
        (RESTING, False, 600),  # resting at home
    ],
)
def test_daily_consumption_depends_on_status(status, marching, expected):
    unit = make_unit(soldiers=600, status=status)
    unit.calculate_logistic_consumption(marching=marching)
    assert unit.suply_consumption == expected


def test_consumption_uses_whole_numbers():
    unit = make_unit(soldiers=251, status=QUARTERED)
    unit.calculate_logistic_consumption()
    assert unit.suply_consumption == 125
    unit.calculate_logistic_consumption(marching=True)
    assert unit.suply_consumption == 376


def test_unit_marked_out_of_supply_and_recovers():
    unit = make_unit(soldiers=100, suply=50)
    unit.calculate_logistic_consumption()

    with contextlib.redirect_stdout(io.StringIO()):
        unit.use_suply()
    assert unit.suply == 0
    assert unit.out_of_supply is True

    unit.suply = 500
    unit.use_suply()
    assert unit.suply == 400
    assert unit.out_of_supply is False


def make_province(suply, warehouses=1):
    province = Province(99, "Test", "URU", "URU", False, False, 1)
    province.buildings = []
    for slot in range(warehouses):
        province.add_building(slot, 10)  # warehouse: stores 3000
    province.suply = suply
    return province


def test_supply_within_capacity_does_not_spoil():
    province = make_province(suply=3000)
    assert province.spoil_excess_suply() == 0
    assert province.suply == 3000


def test_supply_above_capacity_spoils_five_percent_of_the_excess():
    province = make_province(suply=5000)  # 2000 over capacity
    assert province.spoil_excess_suply() == 100
    assert province.suply == 4900


# --- Whole simulation, on the real map ------------------------------------

def build_simulation():
    with contextlib.redirect_stdout(io.StringIO()):
        game_map = Map(0, 0)
        game_map.load_provinces(str(DATA / "provinces.geojson"), str(DATA / "nearby_provinces.csv"))
        nation_manager = NationManager()
        nation_manager.load_from_json(str(DATA / "nations.json"))
        return Simulation(
            nation_manager=nation_manager,
            game_map=game_map,
            armies=load_starting_units(),
            tick_seconds=1.0,
            speed_multiplier=1.0,
        )


def run_hours(simulation, hours):
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(hours):
            simulation._advance_one_tick()


def test_marching_unit_eats_one_marching_meal_per_day():
    # Before the fix, resting ate a full day's supply every hour, and every
    # province step cost another day: about 10x the intended amount.
    simulation = build_simulation()
    unit = simulation._find_unit_by_id("unit3")  # Presidential Guard, deployed in Montevideo
    unit.suply = 100_000
    with contextlib.redirect_stdout(io.StringIO()):
        path = simulation.pathing(unit.id, 9)
    assert len(path) > 3, "the march should last the whole test"

    start = unit.suply
    run_hours(simulation, 72)

    assert unit.location != 1
    assert start - unit.suply == 3 * (unit.soldiers * 3 // 2)


def test_units_never_carry_more_than_their_capacity():
    simulation = build_simulation()
    montevideo = simulation.game_map.get_province_object_by_id(1)

    for _ in range(5):
        montevideo.suply += 50_000  # far more than the units here can carry
        run_hours(simulation, 24)

    for army in simulation.armies.values():
        for unit in army.units.values():
            assert unit.suply <= unit.logistics_value, unit.id
