"""Logistics must work for every nation, not only the player's.

These tests load the real map, nations, units and trains the same way game.py
does (without pygame) and drive the simulation tick by tick.
"""
import contextlib
import io
import random
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GAME_DIR = PROJECT_ROOT / "GBD_Python"
# Game modules use flat imports (e.g. "from people import ...").
if str(GAME_DIR) not in sys.path:
    sys.path.insert(0, str(GAME_DIR))

from gameMap import Map  # noqa: E402
from nations import NationManager  # noqa: E402
from simulation import Simulation  # noqa: E402
from units import create_logistics_unit, create_unit, load_starting_trains, load_starting_units  # noqa: E402

DATA = PROJECT_ROOT / "QgizFiles"


@pytest.fixture
def sim():
    return build_sim()


def build_sim():
    """A new game on the real map (what the `sim` fixture returns)."""
    random.seed(1)
    with contextlib.redirect_stdout(io.StringIO()):
        game_map = Map(0, 0)
        game_map.load_provinces(
            str(DATA / "provinces.geojson"),
            str(DATA / "nearby_provinces.csv"),
            str(DATA / "province_centers.csv"),
        )
        game_map.load_population(str(DATA / "pop.csv"))
        game_map.load_rails(str(DATA / "starting_rails.csv"))
        nation_manager = NationManager()
        nation_manager.load_from_json(str(DATA / "nations.json"))
        game_map.set_capitals_from_nations(nation_manager)
        game_map.initialize_startup_provinces()
        armies = load_starting_units()
        trains = load_starting_trains()
        game_map.initialize_startup_unit_province_data(armies)
        simulation = Simulation(nation_manager, game_map, armies, trains=trains)
    for manager in simulation.logistic_man:
        manager.debug_enabled = False
    return simulation


def run_days(simulation, days):
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(24 * days):
            simulation._advance_one_tick()


def manager(simulation, tag):
    return simulation._get_logistics_manager(tag)


def planner(simulation, tag):
    """The manager that plans for a nation: the parent nation's for an AI-run state."""
    own = manager(simulation, tag)
    if own.defers_to_root():
        return manager(simulation, simulation._get_root_nation_tag(tag))
    return own


def add_test_front(simulation, tag, rear, front):
    """Give a nation a stocked rear hub, an empty front hub and a hungry unit at the front."""
    game_map = simulation.game_map
    game_map.get_province_object_by_id(rear).suply = 20000
    for hub in (rear, front):
        game_map.get_province_object_by_id(hub).set_logistic_hub(True)
        simulation.set_logistics_hub(tag, hub, True)
    return create_unit(
        simulation.armies, name=f"Test {tag}", nation=tag, location=front, home=front,
        army=f"test-{tag}", soldiers=1000, type_of_unit=1, leader_id=0, reserve=0,
        logistics=50, suply=0, status=2,
    )


def test_substates_can_use_parent_trains(sim):
    # Rio Grande do Sul owns no trains; Brazil's must be available to it.
    assert set(manager(sim, "RGS").trains) == {"3", "4"}
    # Entre Rios owns no trains; Argentina's and Corrientes' are shared with it.
    assert set(manager(sim, "ETR").trains) == {"5", "6", "7", "8"}


def test_ai_nations_place_hubs_but_player_does_not(sim):
    run_days(sim, 1)
    assert 52 in manager(sim, "RGS").logistics_hubs  # Porto Alegre, RGS capital
    assert 73 in manager(sim, "COR").logistics_hubs  # Corrientes capital
    assert 89 in manager(sim, "ETR").logistics_hubs  # Parana, ETR capital
    assert manager(sim, "URU").logistics_hubs == []  # the player places their own


@pytest.mark.parametrize("tag,rear,front", [
    ("URU", 1, 9),
    ("RGS", 52, 61),
    ("COR", 71, 79),
    ("ETR", 92, 85),
])
def test_every_nation_delivers_supply_by_train(sim, tag, rear, front):
    unit = add_test_front(sim, tag, rear, front)
    run_days(sim, 3)
    delivered = [
        a for a in planner(sim, tag).manual_train_assignments
        if a["status"] == "completed" and a["destination_province_id"] == front
    ]
    assert delivered, f"{tag} never completed a train delivery to its front hub"
    assert unit.suply > 0


def test_shared_train_is_never_booked_twice(sim):
    # Corrientes and Entre Rios share Argentina's trains and both need one on day one.
    add_test_front(sim, "COR", 71, 79)
    add_test_front(sim, "ETR", 92, 85)
    for _ in range(3):
        run_days(sim, 1)
        open_trains = [
            a["train_id"]
            for tag in ("ARG", "COR", "ETR")
            for a in manager(sim, tag).manual_train_assignments
            if a["status"] not in ("completed", "failed", "cancelled")
        ]
        assert len(open_trains) == len(set(open_trains))


def test_train_off_the_network_is_not_picked(sim):
    # Strand Argentine trains 5 and 6 on the Porto Alegre line: they cannot reach
    # the Corrientes rail line, so only Corrientes' own trains 7 and 8 may be used.
    for train_id in ("5", "6"):
        sim.trains[train_id].location = 52
    add_test_front(sim, "COR", 71, 79)
    run_days(sim, 2)
    used = {a["train_id"] for a in planner(sim, "COR").manual_train_assignments}
    assert used and used <= {"7", "8"}


def test_train_assignment_fails_when_no_rail_route(sim):
    uru = manager(sim, "URU")
    sim.game_map.get_province_object_by_id(1).suply = 20000
    for hub in (1, 9):
        sim.set_logistics_hub("URU", hub, True)
    assignment = uru.create_manual_train_supply_assignment("1", 1, 9, 1000)
    assert assignment is not None
    # Strand the train somewhere with no rail link to the source.
    sim.trains["1"].location = 52
    with contextlib.redirect_stdout(io.StringIO()):
        uru.execute_manual_train_assignments_tick()
    assert assignment["status"] == "failed"
    assert assignment["reason"] == "no-rail-route"
    assert not sim.is_train_reserved("1")

