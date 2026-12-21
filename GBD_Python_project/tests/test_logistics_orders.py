"""Player and AI (planner) orders share one order system for trains.

A player order works on any train, takes it away from the AI until the order
ends, and records who created it.
"""
from GBD_Python.simulation import logisticsManager
from GBD_Python.units import trainUnits

SOURCE = 1
HUB_A = 2
HUB_B = 3


class FakeProvince:
    def __init__(self, suply, target_suply=0):
        self.suply = suply
        self.target_suply = target_suply

    def transfer_suply(self, amount):
        self.suply -= amount

    def add_suply(self, amount):
        self.suply += amount


class FakeMap:
    def __init__(self, provinces):
        self.provinces = provinces

    def get_province_object_by_id(self, province_id):
        return self.provinces.get(province_id)

    def find_rail_path(self, source, destination):
        return [source, destination]


class FakeSimulation:
    """Trains arrive instantly wherever they are sent."""

    def __init__(self, trains, provinces):
        self.trains = {str(t.id): t for t in trains}
        self.game_map = FakeMap(provinces)
        self.armies = {}
        self.routes = []

    def train_pathing(self, train_id, destination):
        self.routes.append((str(train_id), destination))
        self.trains[str(train_id)].location = destination
        return [destination]

    def _find_train_movement_index(self, train_id):
        return None


def build(train_location=SOURCE):
    train = trainUnits("T1", health=100, speed=1, lvl=1, location=train_location, nation="URU")
    provinces = {
        SOURCE: FakeProvince(suply=10000),
        HUB_A: FakeProvince(suply=0),
        HUB_B: FakeProvince(suply=0),
    }
    sim = FakeSimulation([train], provinces)
    manager = logisticsManager("URU", simulation=sim)
    manager.debug_enabled = False
    manager.logistics_hubs = [HUB_A, HUB_B]
    manager.trains = ["T1"]
    return manager, sim, train, provinces


def run_ticks(manager, count):
    for _ in range(count):
        manager.execute_manual_train_assignments_tick()


def test_player_order_is_recorded_and_takes_train_from_ai():
    manager, _, train, _ = build()

    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000)

    assert order is not None
    assert order["created_by"] == "player"
    assert train.manual_order is True
    assert manager._available_trains_for_planning() == []


def test_planner_order_is_recorded_and_refused_for_player_train():
    manager, _, train, _ = build()

    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000, created_by="planner")
    assert order["created_by"] == "planner"
    assert train.manual_order is False

    train.manual_order = True
    assert manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_B, 2000, created_by="planner") is None


def test_player_order_runs_on_non_automatic_train():
    # Before the fix, both creating and running this order were refused.
    manager, _, train, provinces = build()
    train.manual_order = True

    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000)
    assert order is not None

    run_ticks(manager, 10)

    assert order["status"] == "completed"
    assert order["delivered_amount"] == 2000
    assert provinces[HUB_A].suply == 2000


def test_train_returns_to_ai_when_player_order_ends():
    manager, _, train, _ = build()
    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000)

    run_ticks(manager, 10)

    assert order["status"] == "completed"
    assert train.manual_order is False
    assert [t.id for t in manager._available_trains_for_planning()] == ["T1"]


def test_player_order_replaces_ai_order_and_reroutes():
    manager, sim, train, _ = build(train_location=HUB_B)
    ai_order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000, created_by="planner")

    player_order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_B, 1000)

    assert ai_order["status"] == "cancelled"
    assert ai_order["reason"] == "replaced-by-player-order"
    assert sim.routes[-1] == ("T1", SOURCE)
    run_ticks(manager, 10)
    assert player_order["status"] == "completed"
    assert ai_order["delivered_amount"] == 0


def test_ai_order_is_dropped_when_player_takes_train_over():
    manager, _, train, _ = build()
    ai_order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000, created_by="planner")

    train.manual_order = True
    run_ticks(manager, 1)

    assert ai_order["status"] == "cancelled"
    assert ai_order["reason"] == "taken-over-by-player"


def test_release_cancels_player_order_and_returns_train():
    manager, _, train, _ = build(train_location=HUB_B)
    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000)

    manager.release_train("T1")

    assert order["status"] == "cancelled"
    assert order["reason"] == "released-by-player"
    assert train.manual_order is False
