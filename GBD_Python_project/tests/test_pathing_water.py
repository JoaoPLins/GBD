from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from GBD_Python.simulation import Simulation


class DummyUnit:
    def __init__(self, unit_id, location, status=1):
        self.id = unit_id
        self.location = location
        self.status = status
        self.counter = 0
        self.speed = 1


class DummyArmy:
    """Minimal stand-in for units.UnitGroup."""

    def __init__(self, unit, nation="URU"):
        self.id = 1
        self.nation = nation
        self.units = {unit.id: unit}

    def add_unit(self, unit):
        self.units[unit.id] = unit

    def get_unit(self, unit_id):
        return self.units.get(unit_id)

    def get_all_units(self):
        return list(self.units.values())


class DummyNationManager:
    """Nation manager with no nations, so no logistics managers are created."""

    def get_all_nations(self):
        return []

    def get_nation(self, tag):
        return None


class DummyMap:
    def __init__(self, provinces):
        self._provinces = provinces

    def get_province_by_id(self, province_id):
        return self._provinces.get(province_id)


def _build_simulation(unit, provinces):
    armies = {1: DummyArmy(unit)}
    return Simulation(nation_manager=DummyNationManager(), game_map=DummyMap(provinces), armies=armies)


def test_pathing_returns_empty_when_only_route_crosses_water():
    unit = DummyUnit(unit_id=7, location=1, status=1)
    provinces = {
        1: {"id": 1, "is_water": False, "nearby_provinces": [2]},
        2: {"id": 2, "is_water": True, "nearby_provinces": [1, 3]},
        3: {"id": 3, "is_water": False, "nearby_provinces": [2]},
    }

    simulation = _build_simulation(unit, provinces)
    path = simulation.pathing(unit_id=7, destination_province_id=3)

    assert path == []
    assert simulation.moviment_list == []
    assert simulation.moviment_time == []


def test_pathing_avoids_water_when_land_route_exists():
    unit = DummyUnit(unit_id=7, location=1, status=1)
    provinces = {
        1: {"id": 1, "is_water": False, "nearby_provinces": [2, 4]},
        2: {"id": 2, "is_water": True, "nearby_provinces": [1, 3]},
        3: {"id": 3, "is_water": False, "nearby_provinces": [2, 4]},
        4: {"id": 4, "is_water": False, "nearby_provinces": [1, 3]},
    }

    simulation = _build_simulation(unit, provinces)
    path = simulation.pathing(unit_id=7, destination_province_id=3)

    assert path == [1, 4, 3]
    assert simulation.moviment_list == [[7, 4, 3]]
    assert simulation.moviment_time == [[7, 16]]
