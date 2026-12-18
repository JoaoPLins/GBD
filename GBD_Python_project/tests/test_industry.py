"""Military production mix: ammo takes what equipment doesn't, and factories turn points into pieces."""

import pytest

from equipment import EquipmentType
from provinces import Province, building, MILITARY_INDUSTRY_POINTS

RIFLE = EquipmentType(id=1, country_prod="URU", name="Rifle", type=1, dd=2, ad=0, image="", year=1850, cost=100)
GUN = EquipmentType(id=2, country_prod="URU", name="Gun", type=3, dd=4, ad=10, image="", year=1896, cost=10000)
FOREIGN = EquipmentType(id=3, country_prod="BRA", name="Foreign", type=1, dd=5, ad=0, image="", year=1895, cost=100)
TYPES = {e.id: e for e in (RIFLE, GUN, FOREIGN)}


def factory_province():
    province = Province(1, "Factory town", "URU", "URU", False, False, 1)
    factory = building(1, 7, 1)
    factory.production = 100
    province.buildings.append(factory)
    return province, factory


def test_ammo_takes_the_share_left_over():
    province, _ = factory_province()
    assert province.ammo_production_percent == 100
    assert province.set_equipment_production(1, 30) == 30
    assert province.set_equipment_production(2, 50) == 50
    assert province.ammo_production_percent == 20
    # Capped: only the ammo share is left to give.
    assert province.set_equipment_production(1, 90) == 50
    assert province.ammo_production_percent == 0
    assert province.set_equipment_production(1, 0) == 0
    assert 1 not in province.equipment_production
    assert province.ammo_production_percent == 50


def test_daily_production_splits_points():
    province, factory = factory_province()
    province.set_equipment_production(1, 50)
    province.set_equipment_production(2, 30)
    for _ in range(3):
        province.sim_update(TYPES)
    points = MILITARY_INDUSTRY_POINTS
    assert factory.ammo_storage == 3 * points * 20 // 100
    assert factory.equipment[1] == 3 * points * 50 // 100 // 100
    # Artillery: 4,500 points a day against a 10,000 cost; the remainder carries over.
    assert factory.equipment[2] == 1
    assert factory.production_progress[2] == 3 * points * 30 // 100 - 10000
    estimate = province.daily_production_estimate(TYPES)
    assert estimate["ammo"] == points * 20 // 100
    assert estimate["equipment"][2] == pytest.approx(0.45)


def test_without_equipment_types_only_ammo_is_made():
    province, factory = factory_province()
    province.set_equipment_production(1, 50)
    province.sim_update()
    assert factory.equipment == {}
    assert factory.ammo_storage == MILITARY_INDUSTRY_POINTS // 2


def test_can_be_produced_by():
    assert RIFLE.can_be_produced_by({"URU"}, 1904)
    assert not FOREIGN.can_be_produced_by({"URU"}, 1904)
    assert FOREIGN.can_be_produced_by({"RGS", "BRA"}, 1904)
    assert not GUN.can_be_produced_by({"URU"}, 1890)
