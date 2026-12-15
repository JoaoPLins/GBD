"""Trains fill hubs to their targets with full loads; units keep their hands off a target
stockpile; supply columns work for the unit they're under; AI HQs raise columns."""
import contextlib
import io

from test_simulation_logistics import run_days, sim  # noqa: F401  (fixture)

MONTEVIDEO, RIVERA = 1, 9


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def set_hub(sim, province_id):
    sim.game_map.get_province_object_by_id(province_id).set_logistic_hub(True)
    quiet(sim.set_logistics_hub, "URU", province_id, True)


def test_trains_fill_a_hub_to_its_target_with_full_loads(sim):
    manager = sim._get_logistics_manager("URU")
    set_hub(sim, MONTEVIDEO)
    set_hub(sim, RIVERA)
    rivera = sim.game_map.get_province_object_by_id(RIVERA)
    rivera.target_suply = 20000
    run_days(sim, 12)
    assert rivera.suply >= rivera.target_suply
    orders = manager.manual_train_assignments
    to_rivera = [o for o in orders if o["destination_province_id"] == RIVERA]
    assert to_rivera
    full = [o for o in to_rivera if o["target_amount"] == 4000]
    assert len(full) >= len(to_rivera) // 2                          # mostly full trains
    assert not [o for o in orders if o["source_province_id"] == RIVERA]   # nothing hauled back


def test_hub_needs_count_stock_and_trains_on_the_way(sim):
    manager = sim._get_logistics_manager("URU")
    set_hub(sim, MONTEVIDEO)
    set_hub(sim, RIVERA)
    rivera = sim.game_map.get_province_object_by_id(RIVERA)
    rivera.target_suply, rivera.suply = 10000, 2000
    manager.pending_supply_requests, manager.pending_province_supply_requests = [], []
    assert manager.hub_needs()[RIVERA] == 8000
    manager.manual_train_assignments.append({"assignment_id": "t", "train_id": "1", "destination_province_id": RIVERA,
                                             "source_province_id": MONTEVIDEO, "target_amount": 3000,
                                             "delivered_amount": 0, "status": "active", "phase": "to_source"})
    assert manager.hub_needs()[RIVERA] == 5000


def test_units_only_dip_into_a_target_for_rations(sim):
    province = sim.game_map.get_province_object_by_id(RIVERA)
    unit = next(u for u in sim._all_units() if u.type != 4 and u.soldiers >= 100)
    unit.calculate_logistic_consumption()
    province.suply, province.target_suply = 1200, 1000
    unit.suply = 0
    assert sim.drawable_suply(province, unit) == max(200, unit.suply_consumption * 3)
    unit.suply = unit.suply_consumption * 3
    assert sim.drawable_suply(province, unit) == 200
    province.target_suply = 0
    assert sim.drawable_suply(province, unit) == 1200


def test_a_column_works_for_the_unit_it_is_under(sim, monkeypatch):
    manager = sim._get_logistics_manager("URU")
    target = next(u for u in sim._all_units() if u.nation == "URU" and u.type not in (4, 5, 6))
    other = next(u for u in sim._all_units() if u.nation == "URU" and u.type not in (4, 5, 6) and u is not target)
    column = quiet(sim.raise_supply_column, "URU", other)            # starts out working for other
    assert column is not None and column.type == 4
    ok, text = sim.assign_logistics_to_unit(column.id, target.id)
    assert ok, text
    assert column.id in target.subordinate_units_ids and target.id in sim.logistics_served_ids(column)
    assert not sim.assign_logistics_to_unit(target.id, other.id)[0]      # not a logistics unit

    manager.logistics_hubs = [MONTEVIDEO]
    manager.pending_province_supply_requests = []
    manager.pending_supply_requests = [
        {"unit_id": str(other.id), "location": other.location, "daily_consumption": 900, "projected_after_daily": 0,
         "requested_suply": 500},
        {"unit_id": str(target.id), "location": target.location, "daily_consumption": 10, "projected_after_daily": 50,
         "requested_suply": 500},
    ]
    calls = []
    monkeypatch.setattr(manager, "_available_trains_for_planning", lambda: [])
    monkeypatch.setattr(manager, "_available_logistics_units_for_planning", lambda: [column])
    monkeypatch.setattr(manager, "_has_open_delivery_for_unit", lambda unit_id: False)
    monkeypatch.setattr(manager, "_assign_logistics_delivery",
                        lambda **kw: calls.append((kw["destination_unit_id"], kw.get("allowed"))) or False)
    manager._run_daily_logistics_planner()
    unit_id, allowed = calls[0]
    assert unit_id == str(target.id) and allowed(column)                # its own unit first


def test_ai_raises_a_supply_column_for_a_hungry_unit(sim):
    unit = next(u for u in sim._all_units() if u.nation == "RGS" and u.type not in (4, 5, 6))
    unit.suply, unit.out_of_supply = 0, True
    before = {u.id for u in sim._all_units()}
    quiet(sim._weekly_hq_logistics)
    new = [u for u in sim._all_units() if u.id not in before and u.nation == "RGS"]   # (Argentina's HQs raise theirs)
    assert new and new[0].type == 4
    assert new[0].id in unit.subordinate_units_ids
    assert any("Supply Column" in entry[2] for entry in sim.politics.log)
    quiet(sim._weekly_hq_logistics)                                      # not again so soon
    assert len([u for u in sim._all_units() if u.id not in before and u.nation == "RGS"]) == 1


def test_player_units_get_no_ai_columns(sim):
    for unit in sim._all_units():
        if unit.nation == "URU" and unit.type not in (4, 5, 6):
            unit.suply, unit.out_of_supply = 0, True
    home_army = next(u for u in sim._all_units() if u.nation == "URU" and u.name == "Home Army HQ")
    under_npc = set(sim._oob_descendant_ids(home_army))
    for naval in sim._all_units():
        if sim.navy.is_naval_unit(naval):                                 # the navy's (an NPC's while not ours)
            under_npc |= set(sim._oob_descendant_ids(naval)) | {naval.id}
    before = {u.id for u in sim._all_units()}
    quiet(sim._weekly_hq_logistics)
    for unit in sim._all_units():
        if unit.id not in before and unit.nation == "URU":
            assert sim.oob_parent(unit.id).id in under_npc                 # only under the NPC's HQ
