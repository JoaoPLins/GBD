"""The player's priority lists in the logistics window steer the planner.

Higher in a list means served first. Ids the player never moved keep the
planner's own order, after the listed ones.
"""
from GBD_Python.simulation import logisticsManager

from test_logistics_orders import HUB_A, SOURCE, build


def make_manager():
    manager = logisticsManager("URU")
    manager.debug_enabled = False
    return manager


def test_move_up_and_down():
    manager = make_manager()
    shown = ["u1", "u2", "u3"]

    assert manager.move_priority("unit", "u3", -1, shown)
    assert manager.priority_order("unit", shown) == ["u1", "u3", "u2"]

    assert manager.move_priority("unit", "u1", 1, shown)
    assert manager.priority_order("unit", shown) == ["u3", "u1", "u2"]


def test_moving_past_the_ends_changes_nothing():
    manager = make_manager()
    shown = [5, 6]

    assert not manager.move_priority("province", 5, -1, shown)
    assert not manager.move_priority("province", 6, 1, shown)
    assert manager.priority_order("province", shown) == [5, 6]


def test_new_ids_join_at_the_end_and_gone_ids_drop_out():
    manager = make_manager()
    manager.move_priority("unit", "u2", -1, ["u1", "u2"])  # list is now u2, u1

    shown_later = ["u1", "u4", "u2"]  # u4 is new
    assert manager.priority_order("unit", shown_later) == ["u2", "u1", "u4"]

    manager.move_priority("unit", "u4", -1, ["u4", "u1"])  # u2 no longer exists
    assert manager.unit_priority == ["u4", "u1"]


def test_planner_serves_units_in_player_order(monkeypatch):
    manager = make_manager()
    manager.logistics_hubs = [HUB_A]
    manager.pending_supply_requests = [
        {"unit_id": "big", "location": HUB_A, "daily_consumption": 900, "requested_suply": 100},
        {"unit_id": "small", "location": HUB_A, "daily_consumption": 10, "requested_suply": 100},
    ]
    served = []
    monkeypatch.setattr(manager, "_available_trains_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_logistics_units_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_hub_stockpiles_for_planning", lambda: {HUB_A: 1000})
    monkeypatch.setattr(manager, "_has_open_delivery_for_unit", lambda unit_id: False)
    monkeypatch.setattr(manager, "_nearest_hub", lambda location, hubs: (HUB_A, 0))
    monkeypatch.setattr(manager, "_allocate_train_refill_for_hub", lambda *a, **k: False)
    monkeypatch.setattr(
        manager, "_assign_logistics_delivery",
        lambda **kwargs: served.append(kwargs["destination_unit_id"]) or False,
    )

    manager._run_daily_logistics_planner()
    assert served == ["big", "small"]  # no player list: planner's own order (soonest out of supply first)

    served.clear()
    manager.move_priority("unit", "small", -1, ["big", "small"])
    manager._run_daily_logistics_planner()
    assert served == ["small", "big"]


def test_planner_serves_provinces_in_player_order(monkeypatch):
    manager = make_manager()
    manager.logistics_hubs = [HUB_A]
    manager.pending_province_supply_requests = [
        {"province_id": 10, "requested_suply": 5000},
        {"province_id": 11, "requested_suply": 100},
    ]
    served = []
    monkeypatch.setattr(manager, "_available_trains_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_logistics_units_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_hub_stockpiles_for_planning", lambda: {HUB_A: 1000})
    monkeypatch.setattr(manager, "_has_open_delivery_for_province", lambda province_id: False)
    monkeypatch.setattr(manager, "_nearest_hub", lambda location, hubs: (HUB_A, 0))
    monkeypatch.setattr(manager, "_allocate_train_refill_for_hub", lambda *a, **k: False)
    monkeypatch.setattr(
        manager, "_assign_logistics_delivery",
        lambda **kwargs: served.append(kwargs["destination_province_id"]) or False,
    )

    manager.move_priority("province", 11, -1, [10, 11])
    manager._run_daily_logistics_planner()
    assert served == [11, 10]


def test_cancelling_a_player_mission_hands_the_train_back():
    manager, _, train, _ = build()
    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000)
    assert train.manual_order

    assert manager.cancel_assignment(order["assignment_id"])

    assert order["status"] == "cancelled"
    assert not train.manual_order
    assert manager.open_assignments() == []
    assert not manager.cancel_assignment(order["assignment_id"])  # already closed


def test_cancelling_an_ai_mission_leaves_the_train_with_the_ai():
    manager, _, train, _ = build()
    order = manager.create_manual_train_supply_assignment("T1", SOURCE, HUB_A, 2000, created_by="planner")

    assert manager.cancel_assignment(order["assignment_id"])
    assert order["status"] == "cancelled"
    assert not train.manual_order


def test_without_a_player_list_the_unit_running_out_soonest_goes_first(monkeypatch):
    manager = make_manager()
    manager.logistics_hubs = [HUB_A]
    manager.pending_supply_requests = [
        {"unit_id": "fed", "location": HUB_A, "daily_consumption": 100, "projected_after_daily": 150, "requested_suply": 150},
        {"unit_id": "starving", "location": HUB_A, "daily_consumption": 100, "projected_after_daily": 0, "requested_suply": 300},
    ]
    served = []
    monkeypatch.setattr(manager, "_available_trains_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_logistics_units_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_hub_stockpiles_for_planning", lambda: {HUB_A: 1000})
    monkeypatch.setattr(manager, "_has_open_delivery_for_unit", lambda unit_id: False)
    monkeypatch.setattr(manager, "_nearest_hub", lambda location, hubs: (HUB_A, 0))
    monkeypatch.setattr(manager, "_allocate_train_refill_for_hub", lambda *a, **k: False)
    monkeypatch.setattr(
        manager, "_assign_logistics_delivery",
        lambda **kwargs: served.append(kwargs.get("destination_unit_id")) or False,
    )

    manager._run_daily_logistics_planner()
    assert served == ["starving", "fed"]

    # The player's list still wins.
    served.clear()
    manager.move_priority("unit", "fed", -1, ["starving", "fed"])
    manager._run_daily_logistics_planner()
    assert served == ["fed", "starving"]
