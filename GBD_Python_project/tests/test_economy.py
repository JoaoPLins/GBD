"""The economy (economy.py): owners, taxes, the army's money, requisitions and trade beyond the map."""
import contextlib
import io

import pytest

from test_simulation_logistics import build_sim, run_days  # noqa: F401
import navy as naval
from economy import ABROAD, INBOUND, OUTBOUND


@pytest.fixture(scope="module")
def world():
    """One new game for the tests that only read the starting state."""
    return build_sim()


@pytest.fixture
def sim():
    return build_sim()


def _private(simulation, tag, building_type):
    for province in simulation.economy._provinces():
        if province.controller != tag:
            continue
        for item in province.buildings:
            if item.building_type == building_type and item.owner_id:
                return province, item
    raise AssertionError(f"no private building {building_type} in {tag}")


def test_foreign_powers_are_nations_without_land(world):
    nations = world.nation_manager
    for tag in ("GBR", "FRA", "GER", "BEL", "ITA", "USA", "CHL", "PAR"):
        nation = nations.get_nation(tag)
        assert nation is not None and nation.offmap
        assert tag not in world.nation_ais
        assert world._get_logistics_manager(tag) is None
        assert not [p for p in world.game_map.provinceObjects if p.controller == tag]
    assert all(not n.offmap for n in nations.get_map_nations())
    assert "URU" in [n.tag for n in nations.get_map_nations()]


def test_private_buildings_have_owners_and_state_ones_none(world):
    economy = world.economy
    for province in economy._provinces():
        for item in province.buildings:
            kind = economy.building_info(item.building_type).get("owner")
            if kind == "state":
                assert item.owner_id == 0
            elif kind == "private" and province.owner in ("URU", "ARG", "RGS"):
                owner = world.people_manager.get_person(item.owner_id)
                assert owner is not None and owner.type in (2, 3, 5), (province.name, item.name)
    merchants = [s for s in world.navy.ships.values() if s.civilian]
    assert merchants and all(world.people_manager.get_person(s.owner_id) for s in merchants)


def test_every_nation_starts_with_money_and_owners_are_rich(world):
    economy = world.economy
    for tag in ("URU", "ARG", "RGS"):
        assert economy.treasury[tag] > 0 and economy.army_funds[tag] > 0
    _, item = _private(world, "URU", 4)
    assert world.people_manager.get_person(item.owner_id).wealth > 0


def test_money_shows_in_each_nations_currency(world):
    economy = world.economy
    assert economy.money("URU", 12500) == "$ 12,500"
    assert economy.money("GBR", 1000) == "£ 213"
    assert economy.money("RGS", 1000) == "Rs 4,000"
    assert economy.money("URU", -50) == "-$ 50"


def test_a_month_pays_owners_taxes_the_treasury_and_funds_the_army(sim):
    economy = sim.economy
    _, item = _private(sim, "URU", 4)
    owner = sim.people_manager.get_person(item.owner_id)
    wealth, treasury, funds = owner.wealth, economy.treasury["URU"], economy.army_funds["URU"]
    economy.monthly_tick()
    book = economy.last_month["URU"]
    assert owner.wealth > wealth
    assert book["taxes"] > 0 and book["customs"] > 0 and book["army_grant"] > 0
    assert book["export_tons"] > 0 and economy.port_tons(1) > 0     # estancias ship through Montevideo
    assert economy.army_funds["URU"] == funds + book["army_grant"] - book["payroll"]
    assert economy.treasury["URU"] != treasury


def test_the_army_pays_for_supply_it_takes(sim):
    economy = sim.economy
    province, item = _private(sim, "URU", 3)
    owner = sim.people_manager.get_person(item.owner_id)
    province.suply = 5000
    province.fresh_suply = 5000
    funds, wealth = economy.army_funds["URU"], owner.wealth
    province.transfer_suply(2000)
    assert province.bill_suply == 2000 and province.fresh_suply == 3000
    economy.settle_procurement()
    cost = 2000 * economy.price("supply")
    assert economy.army_funds["URU"] == pytest.approx(funds - cost)
    assert owner.wealth > wealth
    assert province.bill_suply == 0


def test_supply_brought_in_is_not_billed_again(sim):
    province, _ = _private(sim, "URU", 3)
    province.suply, province.fresh_suply, province.bill_suply = 1000, 0, 0
    province.transfer_suply(500)
    assert province.bill_suply == 0


def test_with_no_money_the_army_requisitions_and_owners_resent_the_player(sim):
    economy = sim.economy
    province, item = _private(sim, "URU", 3)
    owner = sim.people_manager.get_person(item.owner_id)
    player = sim.people_manager.get_player()
    economy.army_funds["URU"] = 0
    province.suply = province.fresh_suply = 100000
    province.transfer_suply(100000)
    wealth = owner.wealth
    economy.settle_procurement()
    assert owner.wealth == wealth
    assert economy.month["URU"]["requisitioned"] > 0
    economy.requisition_consequences()
    reasons = [m[0] for m in owner.opinion_modifiers.get(player.id, [])]
    assert "Requisitioned my goods" in reasons


def test_ammo_and_equipment_from_a_private_works_are_billed(sim):
    economy = sim.economy
    province, item = _private(sim, "URU", 7)
    item.ammo_storage = 1000
    item.equipment[1] = 10
    funds = economy.army_funds["URU"]
    assert province.take_ammo(400) == 400
    assert province.remove_equipment(1, 4) == 4
    assert item.bill_ammo == 400 and item.bill_equipment == {1: 4}
    economy.settle_procurement()
    cost = 400 * economy.price("ammo") + 4 * sim.equipment_types[1].cost * economy.price("equipment_point")
    assert economy.army_funds["URU"] == pytest.approx(funds - cost)


def test_unpaid_soldiers_lose_morale(sim):
    economy = sim.economy
    economy.army_funds["URU"] = 0
    units = [u for u in sim._all_units() if u.nation == "URU" and u.soldiers > 0]
    before = {u.id: u.morale for u in units}
    economy.pay_soldiers("URU")
    assert economy.month["URU"]["unpaid_pay"] > 0
    assert all(u.morale < before[u.id] for u in units)


def test_a_merchant_sails_off_the_map_sells_and_brings_the_weapons_home(sim):
    economy, navy = sim.economy, sim.navy
    ship = navy.ships["M1"]                         # the Saturno, a steamer at Montevideo
    owner = sim.people_manager.get_person(ship.owner_id)
    economy.army_funds["URU"] = 1_000_000
    ok, _ = economy.place_order("URU", 5, 500)       # Mausers from Germany
    assert ok
    economy.port_stock[1] = {"wool": 600.0}
    with contextlib.redirect_stdout(io.StringIO()):
        economy.merchants_day()
    voyage = economy.voyages["M1"]
    assert voyage["stage"] == OUTBOUND and voyage["market"] == "GER" and voyage["cargo"]
    assert economy.orders[0]["ship"] == "M1"
    wealth = owner.wealth
    seen = set()
    for _ in range(24 * 90):
        with contextlib.redirect_stdout(io.StringIO()):
            sim._advance_one_tick()
        voyage = economy.voyages.get("M1")
        seen.add(voyage["stage"] if voyage else "home")
        if voyage and voyage["stage"] == ABROAD:
            assert ship.status == naval.ABROAD
            assert ship.location in economy._exits()
        if "home" in seen and ABROAD in seen:
            break
    assert {OUTBOUND, ABROAD, INBOUND, "home"} <= seen
    order = economy.orders[0]
    assert order["status"] == "delivered"
    stored = sim.game_map.get_province_object_by_id(order["delivered_to"]).equipment.get(5, 0)
    assert stored >= 500
    assert owner.wealth > wealth


def test_a_buy_the_army_cant_afford_is_refused(sim):
    economy = sim.economy
    economy.army_funds["URU"] = 10
    ok, text = economy.place_order("URU", 6, 10)
    assert not ok and "cost" in text
    assert not economy.orders


def test_a_dead_owners_property_goes_to_an_heir(sim):
    economy = sim.economy
    _, item = _private(sim, "URU", 4)
    owner = sim.people_manager.get_person(item.owner_id)
    owner.alive = False
    economy.inherit()
    assert item.owner_id != owner.id
    heir = sim.people_manager.get_person(item.owner_id)
    assert heir is not None and heir.alive
