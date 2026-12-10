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

    @property
    def type_name(self):
        return EQUIPMENT_TYPE_NAMES.get(self.type, f"Type {self.type}")

    def power(self, count, artillery_fire=False):
        """Damage of count pieces: artillery damage when firing from afar, direct damage otherwise."""
        return (self.ad if artillery_fire else self.dd) * int(count)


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
