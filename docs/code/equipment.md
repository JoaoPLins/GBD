# equipment.py

Weapon types (rifles, machine guns, guns, pistols, shotguns), loaded from `QgizFiles/equipment.csv`, and the starting stock in `QgizFiles/equipment_start.csv`. Provinces, buildings and units hold weapons as a stock counted by id: `{equipment_id: count}`.

## `equipment.csv`

The modding entry point: add a row to add a weapon. Only the first word of each header counts, case ignored, so "DD (damage direct)" works as well as "dd". Rows without an id or a name are skipped with a warning.

| Column | Meaning |
| --- | --- |
| `id` | Unique whole number. |
| `country_prod` | Tag of the nation that makes it (blank: anyone). Foreign powers' weapons (GER, GBR, FRA, USA, BEL, ITA) are bought abroad (`economy.py`). |
| `name` | Display name. |
| `type` | 1 rifle, 2 machine gun, 3 artillery, 4 pistol, 5 shotgun. |
| `dd` | Direct damage: what one man fires with it (a Mauser 5, a Remington 2). |
| `ad` (or `DA`) | Artillery damage, when fired from afar (bombardment). |
| `image` | Picture path (placeholders for now). |
| `year` | Year it becomes available. |
| `cost` | Optional: military-industry points per piece. Blank: the default for its type. |

Current rows: 1 Mauser 1895 (BRA), 2 Canet 75mm (URU), 3 Remington Rolling Block (URU), 4 old Pistol (URU), 5 Mauser 1893 (GER), 6 Krupp 75mm 1903 (GER), 7 Maxim gun (GBR), 8 Lee-Metford (GBR), 9 Lebel 1886 (FRA), 10 Canet 75mm 1897 (FRA), 11 Winchester 1895 (USA), 12 FN Mauser 1889 (BEL), 13 Carcano 1891 (ITA), 14 Mauser 1891 Argentino (ARG).

## `equipment_start.csv`

One row per starting stock. Columns: `equipment id`, `tag`, `unit id`, `province id`, `ammount` (the misspelling is accepted). Each row gives `amount` of a weapon either to a unit (unit id, province id 0) or to a province's storage buildings (unit id 0, province id). `tag` must match the unit's nation or the province's controller. A unit id of `1` means unit `unit1`.

## Values

| Name | Meaning |
| --- | --- |
| `DEFAULT_EQUIPMENT_CSV` | Path of `equipment.csv`. |
| `REQUIRED_COLUMNS` | `id` and `name` must be in the header. |
| `EQUIPMENT_TYPE_NAMES` | Names of types 1–5. |
| `DEFAULT_COST_BY_TYPE` | Military-industry points a piece when `cost` is blank: rifle 100, machine gun 1,500, artillery 10,000, pistol 50, shotgun 80. A level-1 military industry makes 7,500–15,000 points a day. |
| `FALLBACK_COST` | 100: cost of an unknown type. |
| `COLUMN_ALIASES` | Other header spellings: `da` means `ad`. |
| `DEFAULT_EQUIPMENT_START_CSV` | Path of `equipment_start.csv`. |
| `_START_ALIASES` | Header spellings for the starting stock (`ammount`, `equipment`, `unit`, `province`). |

## `EquipmentType` (frozen dataclass)

Fields as the CSV columns: `id`, `country_prod`, `name`, `type`, `dd`, `ad`, `image`, `year`, `cost`.

- **`type_name`** (property): "Rifle", "Machine gun"..., or "Type N".
- **`power(count, artillery_fire=False)`**: damage of that many pieces: `ad` x count when firing from afar, else `dd` x count.
- **`can_be_produced_by(nation_tags, year)`**: True if one of the nations makes it (or anyone may) and it is available by that year.

## Functions

- **`_column_key(header)`**: a header as its key ("DD (damage direct)" becomes "dd"), with aliases.
- **`_to_int(value, default=0)`**: a CSV cell as an int (decimals allowed), the default when blank.
- **`load_equipment(csv_path)`**: `{id: EquipmentType}`. Raises ValueError if a required column is missing or an id is used twice; skips blank and broken rows with a printed warning.
- **`add_stock(stock, equipment_id, count)`**: adds to a `{id: count}` stock; returns the count added (0 for a count under 1).
- **`remove_stock(stock, equipment_id, count)`**: removes up to `count`; returns how many were removed, and deletes the key at 0.
- **`_start_column_key(header)`**: a starting-stock header as its key.
- **`_unit_key(value)`**: a unit id cell as a unit key: `1` becomes `unit1`, `unit1` stays, `0` or blank is None.
- **`load_starting_equipment(equipment_types, armies, game_map, csv_path)`**: applies `equipment_start.csv`. A row is skipped with a warning if the weapon is unknown, the amount isn't above 0, it gives both or neither of unit and province, the unit or province doesn't exist, the tag doesn't match, or the province has no warehouse, army base or fort to keep it in (`province.add_equipment` returns 0). Returns the number of rows applied.
