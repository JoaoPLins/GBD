# units.py

The army's units, trains, unit groups (armies), and the loaders for the starting units and trains. Most behaviour lives in the simulation:

- movement and pathing (`simulation.py`);
- combat (`combat.py`);
- officers and leadership (`Simulation.add_officer`, `update_leadership`);
- logistics.

This file holds the data containers and some small helpers.

## Values

| Name | Value | Meaning |
|---|---|---|
| `LOGISTICS_SOLDIER_CARRY` | 30 | Supply each man of a supply column (type 4) can haul. Other units carry 5 a man, or 10 for cavalry (type 2). |

### Unit type (`Unit.type`)

| Code | Type |
|---|---|
| 1 | Infantry |
| 2 | Cavalry |
| 3 | Artillery |
| 4 | Supply column (logistics) |
| 5 | HQ |
| 6 | Militia or police |
| 7 | Engineers |
| 8 | Mountaineers (planned) |

### Unit status (`Unit.status`, `return_status()`)

| Code | Label | Spotting [near, own] | Detectability |
|---|---|---|---|
| 0 | Reserve | [0, 1] | 1 |
| 1 | Deployed | [50, 50] | 100 |
| 2 | Quartered | [5, 25] | 100 |
| 3 | Moving | [7, 35] | 50 |
| 4 | Resting | [0, 35] | 50 |
| 5 | Defending | [25, 70] | 75 |
| 6 | Improving defenses | [20, 60] | 75 |
| 7 | Securing province | [30, 95] | 100 |
| 8 | Disorganized (broken) | [0, 0] | 30 |
| 9 | Guerrilla / recon | [15, 95] | 10 |
| 10 | Attacking | [50, 50] | 200 |
| 11 | Mobilizing | [0, 1] | 50 |
| 12 | Strategic redeployment | [0, 1] | 100 |
| 13 | Forming up (a new unit) | [0, 1] | 100 |
| 14 | Training (not implemented) | [50, 50] | 100 |
| 15 | Logistics work | [10, 10] | 100 |
| 17 | Bombarding (artillery, `combat.BOMBARD`) | [30, 30] | 150 |
| 18 | At sea (aboard a troop ship, `troopMoves.AT_SEA`) | [0, 0] | 0 |

The labels for 0 and 2 don't match the way the rest of the code uses them:

- **Status 0.** `units.py` labels it "Reserve". The rest of the code treats it as the stood-down state: troopMoves' messages say "quartered: mobilize it first", and mobilizing from it takes 72 hours (`Simulation`, about line 2786), which is what CLAUDE.md calls "quartered".
- **Status 2.** This is the "Quartered" label. Its supply use is halved (`calculate_logistic_consumption`).

Read "status 0" as stood down (reserve or quartered at home), and "status 2" as quartered in barracks.

### Train status (`trainUnits.status`)

| Code | Status |
|---|---|
| 0 | Idle |
| 1 | Moving |
| 2 | Stopped |
| 3 | Loading cargo |
| 4 | Unloading cargo |
| 5 | Maintenance |
| 6 | Damaged |
| 7 | Disabled |
| 8 | Loading or unloading troops |

## class Unit(Saveable)

An entity with `SAVE_KIND = "unit"`, keyed by its id.

**Constructor:** `Unit(unit_id, name, nation, location, home, army, soldiers, type_of_unit, leader_id, reserve, logistics, suply, status)`.

| Attribute | Meaning |
|---|---|
| `id` | A string such as "unit12" (`get_next_unit_id`), or an id from the data. |
| `name`, `nation` | The display name, and the owning nation's tag (a rebel nation's tag after it goes over). |
| `location`, `home` | The province it stands in, and its home province (where it mobilizes and stands down). |
| `army` | The id of its `UnitGroup`. |
| `soldiers` | Men under arms. |
| `reserve` | Reservists who can be mobilized. |
| `targetsize` | The size it fills up to. |
| `type` | The unit type (table above). |
| `appointed_by` | The id of the person who gave the current commander the post. |
| `leader_id` | The commander's person id (0 means none). |
| `attack`, `defense`, `speed` | Unused placeholders. Combat and `unitSpeed.py` work these out. |
| `transport_V` | Trucks (unused, 0). |
| `transport_H` | Horses (the `logistics` argument). |
| `logistics_value` | Capacity: trucks × 100 + horses × 20 + men × the carry per man. |
| `suply` | Supply carried (food and basic needs). |
| `unit_full_suply`, `unit_full_ammo` | Flags used by logistics. |
| `ammo` | Ammo carried. |
| `officers` | Ids of the officers under the commander. |
| `leadership` | 0-100, from the commander and officers. |
| `guns` | Artillery pieces (legacy; guns are equipment now). |
| `fuel_horse`, `fuel` | Unused. |
| `status` | The unit status (table above). |
| `unit_spotting` | [against neighbouring provinces, in its own province], by status. |
| `unit_dectectability` | How visible it is, by status. |
| `counter` | Movement and action timer. |
| `fatigue`, `morale`, `organization`, `experience` | Combat state, 0-100. Morale and organization start at 100. |
| `losses` | Men lost in battle. |
| `units_spoted`, `spotting_quality`, `spoted_by` | Spotting bookkeeping: parallel lists of units this one spotted and how well, and the units that spot it. |
| `visibility` | detectability × soldiers // 1000. |
| `unitCurrentSpoting` | The last spotting value computed. |
| `suply_consumption` | Supply eaten a day (see `calculate_logistic_consumption`). |
| `out_of_supply` | True when the last daily meal couldn't be paid in full. Combat makes hungry units weaker. |
| `ammo_consumption`, `suply_fuel_consumption`, `suply_math` | Ammo use (placeholder), fuel (later), and the supply a column keeps back for its way home. |
| `equipment` | {equipment id: count} carried. |
| `subordinate_units_ids` | Ids of units under this one in the order of battle. |
| `logistics_role` | When True, going to status 1 sets 15 (logistics work) instead. |

Attributes the simulation sets on units include:

- `preferred_equipment` {kind: id}
- `parent_id`
- `naval_hq_id`
- `player_hold`

Those are documented where they are used.

### Methods

- **`return_status()`**: the label of the status (table above).
- **`update_status(new_status)`**: sets the status.
  - 0 runs `demobilize()`.
  - 11 sets organization to 10.
  - A logistics-role unit going to 1 becomes 15.
  - Spotting, detectability and visibility are recomputed.
- **`update_counter(n)`**: sets `counter`.
- **`update_spotting()`**, **`update_dectectability()`**: set the values from the status table.
- **`return_home()`**: the home province (the comment says it returns a boolean; it returns the id).
- **`calculate_visibility()`**: detectability × soldiers // 1000.
- **`return_spotting(where)`**: spotting[where] × (soldiers // 100) // 200, where 0 is against neighbouring provinces and 1 is its own province.
- **`demobilize()`**: sends most men home. All men go into reserve, and 10% stay under arms. If the unit is very far below its target size, nobody stays.
- **`mobilize(soldiers_delta)`**: moves up to `soldiers_delta` men from reserve into the ranks. When the reserve runs out it goes to status 1.
- **`possible_status()`**: the statuses the player may set, by organization and whether the unit is at home. Old UI.
- **`return_soldiers_target_delta()`**: target size - (soldiers + reserve).
- **`add_soldiers(n)`**: defined twice; both add n.
- **`set_target_size(n)`**: sets the target size, only at home.
- **`is_spotted()`**, **`return_spoted_by()`**: spotting lookups.
- **`return_spotQuality_from_unit_id(uid)`**, **`edit_spotQuality_from_unit_id(uid, v)`**, **`pop_the_unit_from_unit_spoted(uid)`**: maintain `units_spoted` and `spotting_quality`.
- **`add_suply(amount)`**: adds supply with no cap.
- **`calculate_logistics_value()`**: see `logistics_value`. The comment says "infantry" for type 2, but type 2 is cavalry.
- **`calculate_logistic_consumption(marching=False)`**: 1 supply a man a day; × 1.5 when marching (rests included); × 0.5 when status 2 (quartered).
- **`free_suply_capacity()`**: `logistics_value` - `suply`.
- **`calculate_logistic_request()`**: an old helper. It sets `suply_request` = consumption + 50, or 0 when full, and prints it.
- **`calculate_logistic_request_nextProvince()`**: transport capacity while not full, else 0.
- **`use_suply(amount=None)`**: eats a day's supply, or the amount given (part of the meal may come from elsewhere, such as militia eating local food). If it can't pay in full, `suply` goes to 0 and `out_of_supply` is set.
- **`take_equipment_from(province, id, count)`** / **`return_equipment_to(province, id, count)`**: moves equipment between the unit and the province it stands in. Returns the amount moved.
- **`eats_local_food()`**: True for militia (type 6) at home.
- **`has_logistics_capacity()`**: whether it has trucks or horses.
- **`set_unit_leader(leader_id)`**: sets `leader_id` and prints it. The person's own `Unit` field is updated by the caller.
- **`create_suply_subordinate_unit(subunit_id)`**: appends to `subordinate_units_ids`.
- **`load_suply(amount)`**: adds supply, capped at `logistics_value`.
- **`ration_reserve(days=2)`**: the supply a column keeps back for itself (2 days of consumption).
- **`last_moviment_suply_estimate()`**: sets `suply_math` to the ration reserve, for type 4 only.
- **`unload_suply(amount)`**: gives up supply but keeps `suply_math`. Returns what was unloaded.
- **`add_equipment(id, n)`**: `equipment.add_stock`.

## class MergedUnit

An unused placeholder: an `id` and a list of `units`, with `add_unit` and `detatch_unit`. The working merge is `troopMoves.merge_units`.

## class NavyUnits

Unused. The old ship record from before the navy was built; the real ships are `navy.Ship`. Its fields are id, class, name, nation, location, home dock, crew, guns, speed, supply, status, systems health, hull health, haul capacity, engine health, fire value and dock flags.

## class trainUnits(Saveable)

An entity with `SAVE_KIND = "train"`.

**Constructor:** `trainUnits(id, health, speed, lvl, location, nation, status=0, loaded_units=None)`.

| Attribute | Meaning |
|---|---|
| `id` | Its id from the data, such as "1". |
| `health` | 0-100. Each move costs 1 (`train_usage`). |
| `speed` | Rail speed. Used by simulation pathing. |
| `lvl` | Level (capacities don't use it yet). |
| `fuel` | Unused (100). |
| `suplyCapacity`, `ammoCapacity`, `troopsCapacity` | 4000, 4000, 700. Weapons share `ammoCapacity` (equipmentLogistics). |
| `suply`, `ammo`, `troops` | Cargo aboard. |
| `location`, `nation` | Where it is, and whose it is. |
| `status` | The train status (table above). |
| `loaded_units` | Ids (strings) of units aboard. |
| `route`, `next_step_time` | The rail route, and the tick of the next step. |
| `counter` | Repair timer. |
| `manual_order` | True while the player has given it an order; the AI planner leaves it alone. |
| `automatic` | False when the player has taken it off the automatic logistics for good. |

Weapons aboard are kept in `equipment_cargo`, set by equipmentLogistics.

- **`set_automatic(enabled)`**: sets `automatic`.
- **`update_status(new_status)`**: changes the status unless it is moving, damaged or disabled (1, 6, 7).
- **`loading_suply(amount)`**: while loading (3), adds supply. Goes idle when full.
- **`unloading_suply(amount)`**: while unloading (4), removes up to `amount`. Goes idle when empty. Returns what was unloaded.
- **`train_usage()`**: health -1.
- **`move(new_location)`**: while moving, sets the location and wears the train.
- **`repair()`**: in maintenance (5), +10 health every 6 calls. Goes idle at 100.
- **`get_status()`**: the label.
- **`return_possible_status()`**: the allowed next statuses (old UI).
- **`get_location()`, `get_supply_capacity()`, `get_ammo_capacity()`, `get_troops_capacity()`**: accessors.

## class UnitGroup(Saveable)

An army: `id`, `nation`, and `units` {unit id: Unit}.

- **`add_unit(unit)`, `remove_unit(unit_id)`, `get_unit(unit_id)`, `get_all_units()`**: dict helpers.

## Functions

- **`_extract_unit_id_number(unit_id, prefix="unit")`**: the number in an id ("unit12" gives 12; otherwise any digits). None if there are none.
- **`get_next_unit_id(armies, prefix="unit")`**: "unit" + (the highest number in use + 1).
- **`create_unit(armies, *, name, nation, location, home, army, soldiers, type_of_unit, leader_id, reserve, logistics, suply, status=1, unit_id=None)`**: builds a Unit with a new id if none is given, adds it to its army (creating the group if needed), and returns it.
- **`create_logistics_unit(armies, *, nation, location, home, army, name="Logistics Unit", ...)`**: `create_unit` with type 4 and 10 horses by default.
- **`load_starting_units()`**: reads `QgizFiles/starting_units.json`. Its "starting_units" maps an id to {name, nation, location, home, army, soldiers, type, leader_id, reserve, logistics, suply, status?}. Returns {army id: UnitGroup}. Orders of battle in `starting_oob.json` (startingOOB.py) add more units later.
- **`load_starting_trains()`**: reads `QgizFiles/starting_trains.json`. Its "starting_trains" maps an id to {health, speed, lvl, location, nation, status?, loaded_units?}. Returns {id: trainUnits}.
