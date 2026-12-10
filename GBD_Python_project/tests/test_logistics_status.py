"""Vehicle statuses during logistics work, the train automation switch, parent
nations planning for their states, and the AI layer."""
import contextlib
import io

from test_logistics_units import make_infantry, make_logistics_unit, stock_hub
from test_simulation_logistics import add_test_front, manager, planner, run_days, sim  # noqa: F401


def tick(simulation, hours=1):
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(hours):
            simulation._advance_one_tick()


def statuses_while(simulation, vehicle, assignment, hours):
    seen = {}
    for _ in range(hours):
        tick(simulation)
        seen.setdefault(assignment["phase"], set()).add(vehicle.status)
        if assignment["status"] in ("completed", "failed", "cancelled"):
            break
    return seen


def test_train_shows_loading_and_unloading(sim):
    stock_hub(sim, "URU", 1, 20000)
    stock_hub(sim, "URU", 9, 0)
    train = sim.trains["1"]
    with contextlib.redirect_stdout(io.StringIO()):
        assignment = manager(sim, "URU").create_manual_train_supply_assignment("1", 1, 9, 3000, created_by="planner")
    seen = statuses_while(sim, train, assignment, 24 * 4)
    assert assignment["status"] == "completed"
    assert 3 in seen["loading"]                    # Loading
    assert 4 in seen["unloading"] or train.status == 0  # Unloading (can finish within one tick per 1000)
    assert train.status == 0                       # idle again afterwards


def test_train_is_not_loaded_twice(sim):
    # The old hand-set Loading status also loads 1000 an hour; it must leave assigned trains alone.
    stock_hub(sim, "URU", 1, 20000)
    stock_hub(sim, "URU", 9, 0)
    train = sim.trains["1"]
    with contextlib.redirect_stdout(io.StringIO()):
        assignment = manager(sim, "URU").create_manual_train_supply_assignment("1", 1, 9, 3000, created_by="planner")
    for _ in range(10):
        tick(sim)
        if assignment["phase"] == "to_destination":
            break
    assert train.suply == assignment["loaded_amount"] == 3000


def test_player_can_take_a_train_off_automatic(sim):
    add_test_front(sim, "URU", 1, 9)
    for train_id in ("1", "2"):
        sim.trains[train_id].set_automatic(False)
    run_days(sim, 3)
    assert manager(sim, "URU").manual_train_assignments == []

    sim.trains["1"].set_automatic(True)
    run_days(sim, 2)
    assert {a["train_id"] for a in manager(sim, "URU").manual_train_assignments} == {"1"}


def test_switching_automatic_off_cancels_the_ai_order(sim):
    add_test_front(sim, "URU", 1, 9)
    open_orders = []
    for _ in range(48):  # catch the AI's order while it is still running
        tick(sim)
        open_orders = [a for a in manager(sim, "URU").manual_train_assignments if a["status"] in ("planned", "active")]
        if open_orders:
            break
    assert open_orders
    train = sim.trains[open_orders[0]["train_id"]]
    train.set_automatic(False)
    tick(sim)
    assert open_orders[0]["status"] == "cancelled"


def test_logistics_unit_does_logistics_work_status(sim):
    stock_hub(sim, "URU", 1, 20000)
    infantry = make_infantry(sim, "URU", 2)
    logistics_unit = make_logistics_unit(sim, "URU", 1)
    logistics_unit.status = 1  # ready, so the test doesn't wait out mobilization
    with contextlib.redirect_stdout(io.StringIO()):
        assignment = manager(sim, "URU").create_manual_logistics_supply_assignment(
            logistics_unit.id, 1, 1000, destination_unit_id=infantry.id, created_by="planner",
        )
    seen = statuses_while(sim, logistics_unit, assignment, 24 * 4)
    assert assignment["status"] == "completed"
    assert 15 in seen["loading"]
    assert 15 in seen["unloading"] or logistics_unit.status == 1
    assert logistics_unit.status == 1  # deployed again


def test_parent_nation_plans_for_its_states(sim):
    add_test_front(sim, "RGS", 52, 61)
    run_days(sim, 3)
    brazil = manager(sim, "BRA")
    assert any(a["destination_province_id"] == 61 and a["status"] == "completed" for a in brazil.manual_train_assignments)
    assert manager(sim, "RGS").manual_train_assignments == []
    assert manager(sim, "RGS").defers_to_root()
    assert set(brazil.served_nation_tags()) == {"BRA", "RGS"}
    assert set(manager(sim, "ARG").served_nation_tags()) == {"ARG", "COR", "ETR"}


def test_every_nation_but_the_player_has_an_ai(sim):
    assert set(sim.nation_ais) == {"BRA", "ARG", "COR", "ETR", "RGS"}
    assert hasattr(sim.nation_ais["BRA"], "government") and hasattr(sim.nation_ais["BRA"], "army")
