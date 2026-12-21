# equipmentLogistics.py

Weapons (rifles and guns) in the logistics system. `EquipmentLogisticsMixin` is mixed into `simulation.logisticsManager`. That is the per-nation logistics planner, so `self` is the planner: `self.nation`, `self.simulation`, `self.logistics_hubs`, the train and column assignment lists, and so on.

- **How units arm.** Armed units (infantry, cavalry and artillery) arm themselves from the stores of the own province they stand in (`combat.arm_units`). A unit short of weapons that can't draw them there asks this planner.
- **Who carries them, in order:**
  1. A supply column fetches them from a hub, or from any province of ours that stores them, and hands them to the unit. A column already heading for the unit takes them along.
  2. Trains bring them to the hub nearest the unit, from the richest store the rails reach, but only when a column can march on from that hub.
  3. Cargo ships carry them from a home port that holds them to our port nearest the unit. A column takes them on from there.
- **Militia** are never served automatically; they get only what the player sends (`order_weapons`).

## Keys

Weapons are asked for by a **key**:

- A kind (`combat.WEAPON_KINDS`):
  - `"arms"`: rifles and pistols, one per man.
  - `"guns"`: artillery, one per `combat.MEN_PER_GUN` (80) gunners.

  A kind loads the best weapons of that kind the source holds.
- An equipment id as a string, such as `"14"`: one specific weapon. It is used for a unit whose player chose it (`unit.preferred_equipment`).

An order (a train, column or ship assignment dict) carries:

| Field | Meaning |
|---|---|
| `equipment_target` | {key: pieces still to load} |
| `equipment_loaded` | {equipment id (str): pieces loaded} |
| `equipment_delivered` | {equipment id (str): pieces handed over or stored} |

The carrier holds the weapons in `equipment_cargo` {equipment id: pieces}.

Weapons share space:

- on a train, with the ammo capacity;
- on a column, with everything (`logistics_value`).

How much space a piece takes is set by `WEIGHT`. On ships the tonnage is weight / 10, kept in `ship.weapons_tons`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `KINDS` | `combat.WEAPON_KINDS` | ("arms", "guns"). |
| `KIND_NAMES` | {"arms": "rifles", "guns": "guns"} | Display names. |
| `WEIGHT` | {1: 1, 2: 20, 3: 100, 4: 1, 5: 1} | The space a piece takes, in supply or ammo points, by equipment `type`: 1 rifle, 2 machine gun, 3 artillery piece; 4 and 5 are other small arms. |

## EquipmentLogisticsMixin

### Weapons and stores

- **`_equipment_types()`**: the sim's {id: Equipment} catalogue.
- **`_kind_of(equipment_id)`**: "arms", "guns" or None (`combat.weapon_kind`).
- **`_key_kind(key)`**: the kind a key stands for.
- **`_matches(equipment_id, key)`**: whether a weapon fits a key: it is of the kind, or it is that exact id.
- **`key_name(key)`**: "rifles", "guns" or the weapon's name.
- **`_piece_weight(equipment_id)`** / **`_cargo_weight(carrier)`**: the space taken by one piece, or by everything a carrier holds.
- **`_province_kind_stock(province, key)`**: pieces of a key stored in the province.
- **`_our_province_ids()`**: provinces controlled by the nations this planner serves (`served_nation_tags`), occupied land included.
- **`_our_stock(key)`**: pieces of a key across all of them.
- **`_unit_wants(unit)`**: returns [(key, pieces)] for one unit:
  - its preferred weapon until every man (or gun) carries it, if our stores or open orders hold some;
  - otherwise the shortfall of each kind.
- **`_unit_shortfall(unit)`**: {kind: pieces lacking} for armed types (`combat.ARMED_TYPES`, militia included) that can fight.
- **`_equipment_on_the_way(assignments, field, value, key)`**: pieces of a key that open orders are still bringing to a unit or hub. It counts targets not yet loaded, plus loaded pieces not yet delivered. Asking for a kind also counts weapons of that kind ordered by id.
- **`equipment_coming_to(unit_id, key=None)`**: what columns are bringing to a unit (by key, or by kind).
- **`equipment_coming_by_kind(unit_id)`**: {kind: pieces}, for the HQ window.

### Loading and unloading (trains and columns)

- **`_load_equipment(carrier, room, province, assignment)`**: loads at the source.
  - It takes the best pieces first (highest `dd + ad`), as many as fit in `room`.
  - Each key's target is set to 0 afterwards: the carrier leaves with what it got and doesn't wait.
  - Returns the pieces loaded.
- **`_unload_equipment(carrier, province, assignment, unit=None)`**: delivers in this order:
  1. to the destination unit, if it is there;
  2. into the province's store;
  3. to our units there that lack the kind.

  Anything left stays aboard, to be stowed at the next store. After a delivery it calls `combat.arm_unit(unit)`, so a chosen weapon replaces the old ones at once.
- **`_hand_to_unit(carrier, unit, eq_id, count, cap=False)`**: moves pieces from the cargo to the unit. With `cap`, no more than the unit lacks.
- **`_units_short_at(province_id, kind)`**: our units there short of the kind, army before militia.
- **`_stow_leftover_equipment(carrier, province)`**: weapons left aboard go into the store where the carrier works.
- **`_clean_equipment_request(equipment)`**: normalises a request dict to {key str: count}. Unknown keys are dropped.
- **`_source_has_equipment(source, equipment)`**: whether the source is ours and holds any of the keys.
- **`_weapon_sources(key)`**: where a column can load a key: our hubs, plus every province of ours with spare pieces of it.

### Planning (daily)

- **`_column_hops(start_id, goal_id, nation=None)`**: how far a column marches by land, by BFS. It avoids enemy land (`sim.blocked_for`) and neutral land (unless it starts there) and never crosses water. Returns `inf` when the goal can't be reached.
- **`_generate_equipment_requests()`**: returns [{unit_id, location, kind, requested}] for non-militia units.
  - The request is what the unit wants, less what its own province stores and what is on the way.
  - Sorted by priority rank, then by size.
- **`_plan_equipment()`**: the daily weapons plan.
  1. **Stock.** Counts the stock at every source, less what open column orders will still load there.
  2. **Columns.** For each request:
     - top up a column already heading for the unit;
     - otherwise give the nearest free column the shortest trip column → source → unit, through `create_manual_logistics_supply_assignment` with `equipment`.
  3. **Trains.** What is left goes to the hub nearest the unit, if a column can march from that hub to the unit (`_plan_hub_equipment`).
  4. **Ships.** What the trains can't bring goes by ship, to the drop port (`_plan_ship_equipment`).

  Returns the number of orders made.
- **`_column_can_reach(assignment, location)`**: whether the assignment's column can march from its source to the location.
- **`_province_spare_equipment(province_id, kind)`**: what a province can send away: its stock, less what our non-militia units there still lack.
- **`_plan_hub_equipment(hub_short)`**: trains for the hubs that are short.
  - For each (hub, key), the need is reduced by what trains are bringing and what the hub already holds.
  - The need is filled from the province with the most spare that the rails link to the hub.
  - The train chosen is the nearest one that can reach that source by rail.
  - Returns {(hub, key): still wanted} and sets `_hub_orders_made`.

### The player's orders

- **`weapons_wanted(unit, key)`**: what the unit still lacks of a kind, or of one weapon (until every man or gun carries it).
- **`order_weapons(unit_id, key, count=None)`**: the HQ window's Send, or the Logistics window's Arm. It tries in this order:
  1. **A column** from a source holding them. Free columns are preferred, then the shortest trip.
  2. **A train** to the hub nearest the unit, from the richest store the rails reach.
  3. **A ship** (`_order_weapons_by_ship`), only while the player commands the navy.

  Returns `(ok, text)`, with the reason when nothing can carry them.
- **`_order_weapons_by_ship(unit, key, want, name)`**: ships the weapons to the drop port. It says so if they are already waiting there. Returns None if no ship can carry them.
- **`_place(province_id)`**: the province's name.

### By ship

Weapons aboard ships are kept in `ship.equipment_cargo` and `ship.weapons_tons`, which take room in the hold (`navy.Ship.cargo_room`).

- **`_tf_load_equipment(tf, province, assignment, budget_tons)`**: loads the best pieces into the task force's carriers, within this hour's handling budget.
  - A key stays wanted only if the hour ran out and the port still has more of it.
  - Returns (tons used, pieces).
- **`_tf_unload_equipment(tf, province, assignment)`**: lands the weapons into the port's stores. If there is no store, they go to our units there that lack them. What can't go stays aboard.
- **`_take_from_ship(ship, eq_id, count)`**: removes pieces from a ship and updates `weapons_tons`.
- **`_tf_stow_leftover_equipment(tf, province)`**: leftovers go into the store.
- **`_drop_port(unit, key=None)`**: our port nearest the unit by a column's march (occupied land included). It must have a store building.
- **`_weapon_ports(key, exclude)`**: {home port: spare pieces}, less what open ship orders will still load there.
- **`_plan_ship_equipment(port_short, player=False)`**: for each (port, key), less what is on the way or already there:
  - top up ship orders already bound for that port;
  - then send free cargo task forces on the best trip (`_best_ship_trip`, shipLogistics).

  For the player it may also use idle cargo task forces in port that have no order. Returns [(order, tf, source, port, pieces)].

## Module functions

- **`naval_home()`**, **`naval_in_port()`**: `navy.HOME` and `navy.IN_PORT`, imported lazily to avoid an import cycle.
