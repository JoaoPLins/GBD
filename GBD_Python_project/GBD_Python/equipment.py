"""Equipment types (rifles, guns, pistols...) loaded from QgizFiles/equipment.csv.

The CSV is the modding entry point: add a row to add a weapon. Columns:

    id            unique whole number; provinces and units refer to equipment by it
    country_prod  tag of the nation that produces it (BRA, URU, ...)
    name          display name
    type          1 rifle, 2 machine gun, 3 artillery, 4 pistol, 5 shotgun
    dd            direct damage
    ad            artillery damage (fired from afar; the header "DA" also works)
    image         picture path
    year          year it becomes available
    cost          optional: military-industry points per piece (blank: a default by type)

Only the first word of each header counts, case ignored, so "DD (damage direct)"
works as well as "dd". Rows without an id or a name are skipped with a warning,
so a half-written row doesn't stop the game from loading.

Provinces and units hold equipment as stock counted by id: {equipment_id: count}.
"""
import csv
from dataclasses import dataclass
from pathlib import Path

DEFAULT_EQUIPMENT_CSV = Path(__file__).resolve().parent.parent / "QgizFiles" / "equipment.csv"

REQUIRED_COLUMNS = ("id", "name")

# Equipment type numbers used in the "type" column.
EQUIPMENT_TYPE_NAMES = {
    1: "Rifle",
    2: "Machine gun",
    3: "Artillery",
    4: "Pistol",
    5: "Shotgun",
}

# Production cost in military-industry points (the same points that make ammo) when the
# "cost" column is left blank. A level-1 military industry makes 7,500-15,000 points a day.
DEFAULT_COST_BY_TYPE = {
    1: 100,     # rifle
    2: 1500,    # machine gun
    3: 10000,   # artillery
    4: 50,      # pistol
    5: 80,      # shotgun
}
FALLBACK_COST = 100

# Other header spellings accepted for a column.
COLUMN_ALIASES = {"da": "ad"}


@dataclass(frozen=True)
class EquipmentType:
    id: int
    country_prod: str
    name: str
    type: int
    dd: int
    ad: int
    image: str
    year: int
    cost: int = FALLBACK_COST

    @property
    def type_name(self):
        return EQUIPMENT_TYPE_NAMES.get(self.type, f"Type {self.type}")

    def power(self, count, artillery_fire=False):
        """Damage of count pieces: artillery damage when firing from afar, direct damage otherwise."""
        return (self.ad if artillery_fire else self.dd) * int(count)

    def can_be_produced_by(self, nation_tags, year):
        """Made by one of nation_tags (blank country_prod: anyone) and available by year."""
        if self.country_prod and self.country_prod not in nation_tags:
            return False
        return self.year <= int(year)


def _column_key(header):
    """'DD (damage direct)' -> 'dd'."""
    header = (header or "").strip().lower()
    key = header.replace("(", " ").split()[0] if header else ""
    return COLUMN_ALIASES.get(key, key)


def _to_int(value, default=0):
    value = (value or "").strip()
    if not value:
        return default
    return int(float(value))


def load_equipment(csv_path=DEFAULT_EQUIPMENT_CSV):
    """Return {equipment_id: EquipmentType} from the equipment CSV."""
    csv_path = Path(csv_path)
    equipment = {}
    with open(csv_path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        headers = next(reader, None)
        if headers is None:
            return equipment
        keys = [_column_key(h) for h in headers]
        missing = [c for c in REQUIRED_COLUMNS if c not in keys]
        if missing:
            raise ValueError(f"{csv_path.name}: missing column(s) {missing}; found {headers}")

        for line_number, row in enumerate(reader, start=2):
            values = {key: (row[i] if i < len(row) else "") for i, key in enumerate(keys) if key}
            if not any((v or "").strip() for v in values.values()):
                continue  # blank line
            if not (values.get("id") or "").strip() or not (values.get("name") or "").strip():
                print(f"Equipment: skipping {csv_path.name} line {line_number}: needs at least an id and a name")
                continue
            try:
                item = EquipmentType(
                    id=_to_int(values.get("id")),
                    country_prod=(values.get("country_prod") or "").strip(),
                    name=values["name"].strip(),
                    type=_to_int(values.get("type")),
                    dd=_to_int(values.get("dd")),
                    ad=_to_int(values.get("ad")),
                    image=(values.get("image") or "").strip(),
                    year=_to_int(values.get("year")),
                    cost=_to_int(values.get("cost")) or DEFAULT_COST_BY_TYPE.get(_to_int(values.get("type")), FALLBACK_COST),
                )
            except ValueError as error:
                print(f"Equipment: skipping {csv_path.name} line {line_number}: {error}")
                continue
            if item.id in equipment:
                raise ValueError(f"{csv_path.name} line {line_number}: equipment id {item.id} is used twice")
            equipment[item.id] = item
    return equipment


# --- Stock helpers shared by provinces and units -----------------------------

def add_stock(stock, equipment_id, count):
    """Add count of equipment_id to a {id: count} stock."""
    count = int(count)
    if count <= 0:
        return 0
    stock[int(equipment_id)] = stock.get(int(equipment_id), 0) + count
    return count


def remove_stock(stock, equipment_id, count):
    """Remove up to count of equipment_id; returns how many were actually removed."""
    equipment_id = int(equipment_id)
    taken = max(0, min(int(count), stock.get(equipment_id, 0)))
    if taken:
        stock[equipment_id] -= taken
        if stock[equipment_id] <= 0:
            del stock[equipment_id]
    return taken


# --- Starting stock: QgizFiles/equipment_start.csv ---------------------------

DEFAULT_EQUIPMENT_START_CSV = Path(__file__).resolve().parent.parent / "QgizFiles" / "equipment_start.csv"

_START_ALIASES = {"ammount": "amount", "equipment": "equipment_id", "unit": "unit_id", "province": "province_id"}


def _start_column_key(header):
    """'equipment id' / 'equipment_id' -> 'equipment_id', 'ammount' -> 'amount'."""
    header = (header or "").strip().lower().split("(")[0].strip()
    key = "_".join(header.replace("_", " ").split())
    return _START_ALIASES.get(key, key)


def _unit_key(value):
    """1 -> 'unit1'; 'unit1' stays 'unit1'; 0 or blank -> None."""
    value = (value or "").strip()
    if not value or value == "0":
        return None
    return value if not value.isdigit() else f"unit{value}"


def load_starting_equipment(equipment_types, armies, game_map, csv_path=DEFAULT_EQUIPMENT_START_CSV):
    """Give units and provinces their starting equipment from equipment_start.csv.

    Each row gives `amount` of `equipment id` either to a unit (unit id, province id 0)
    or to a province's storage building (unit id 0, province id). `tag` must match the
    unit's nation, or the province's controller. Rows that don't fit are skipped with
    a warning. Returns how many rows were applied.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        print(f"Equipment: no starting stock file at {csv_path}")
        return 0

    units = {}
    for army in armies.values():
        units.update(army.units)

    applied = 0
    with open(csv_path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        keys = [_start_column_key(h) for h in (next(reader, None) or [])]
        for line_number, row in enumerate(reader, start=2):
            values = {key: (row[i] if i < len(row) else "") for i, key in enumerate(keys) if key}
            if not any((v or "").strip() for v in values.values()):
                continue

            def skip(reason):
                print(f"Equipment: skipping {csv_path.name} line {line_number}: {reason}")

            try:
                equipment_id = _to_int(values.get("equipment_id"))
                amount = _to_int(values.get("amount"))
                province_id = _to_int(values.get("province_id"))
            except ValueError as error:
                skip(error)
                continue
            tag = (values.get("tag") or "").strip()
            unit_key = _unit_key(values.get("unit_id"))

            if equipment_id not in equipment_types:
                skip(f"equipment id {equipment_id} is not in equipment.csv")
                continue
            if amount <= 0:
                skip("amount must be above 0")
                continue
            if (unit_key is None) == (province_id == 0):
                skip("give either a unit id or a province id (the other one 0)")
                continue

            if unit_key is not None:
                unit = units.get(unit_key)
                if unit is None:
                    skip(f"unit {unit_key} does not exist")
                    continue
                if tag and tag != unit.nation:
                    skip(f"unit {unit_key} belongs to {unit.nation}, not {tag}")
                    continue
                unit.add_equipment(equipment_id, amount)
            else:
                province = game_map.get_province_object_by_id(province_id)
                if province is None:
                    skip(f"province {province_id} does not exist")
                    continue
                if tag and tag != province.controller:
                    skip(f"province {province_id} is held by {province.controller}, not {tag}")
                    continue
                if province.add_equipment(equipment_id, amount) <= 0:
                    skip(f"province {province_id} has no warehouse, army base or fort to keep it in")
                    continue
            applied += 1
    return applied
