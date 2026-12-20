# navy.py

The navies. This file defines ships, task forces and naval HQs, and the manager that covers:

- loading;
- ports (level, berths, standing);
- cargo handling;
- forming and disbanding task forces;
- routes by water (depth against draft);
- hourly movement, coal and visits to foreign ports;
- daily repairs and supply;
- sight (spotting land units, other ships, and being spotted from shore);
- crewing ships and HQs with officers.

Ships are kept apart from the army's units: land combat, supply, the war AI and incursions never see them.

`NavyManager` is `sim.navy`. It mixes in:

- `NavyCommandMixin` and `NavyPeopleMixin` (navyCommand.py);
- `SurfaceMixin` (navalCombat.py);
- `BombardMixin` (navalBombard.py).

Designs are in `shipDesign.py`, the cargo planner in `shipLogistics.py`, and troop voyages in `troopMoves.py`.

## Data: `QgizFiles/starting_ships.json`

- **`naval_hqs`**: [{id, name, nation, location}].
- **`designs`**: shipDesign rows (`ShipDesign.from_data`).
- **`ships`**: [{id, name, nation, location, home, hq, design, marines, civilian}]. A ship without a design gives its numbers directly instead: class, kind, crew, min_crew, guns, speed, spot, fuel_capacity, draft, fuel_use, sail, displacement, keel, troop_capacity, cargo_capacity.
- **`depth`**: {water province id: metres}. Water not listed is open sea (99).
- **`port_levels`**: {port id: level}. For example Buenos Aires 3, Montevideo 2, Rio Grande 2, Bahia Blanca 1.

## Values

| Name | Value | Meaning |
|---|---|---|
| `NAVY_JOB` | 6 | Person job "Navy". |
| `NAVY_RANKS`, `NAVY_RANKS_SHORT` | Lieutenant … Admiral (8) | Naval rank ladder (index 0–7). |
| `CAPTAIN_RANK_FOR_CREW` | (80, 0), (200, 1), (400, 2) | Captain's rank by crew: up to 80 Lt., 200 Lt. Cdr., 400 Cdr., else Captain (3). |
| `ADMIRAL_RANK_FOR_SHIPS` | (3, 4), (6, 5) | Admiral's rank by ships: up to 3 Commodore, 6 Rear Admiral, else Vice Admiral (6). |
| `CREW_PER_OFFICER`, `MAX_SHIP_OFFICERS` | 40, 8 | Officers aboard: 1 + crew / 40, up to 8. |
| `HQ_STAFF` | 2 | Staff per naval HQ. |
| `ADULT_AGE` | 18 | |
| `DOCKED, AT_SEA, RAISING_STEAM, SAILING, INTERNED, ANCHORED, ABROAD` | 0–6 | Statuses. ABROAD is a merchant off the map (economy.py). `STATUS_LABELS` names them. |
| `IN_PORT` | (DOCKED, ANCHORED) | |
| `STEAM_HOURS` | 6 | Raising steam before leaving port. |
| `STEP_MILES` | 60 | Nautical miles across a water province: hours a step = 60 / knots. |
| `OPEN_SEA_DEPTH` | 99 | Depth of water missing from the table. |
| `TROOP_SHIP`, `CARGO_SHIP`, `CARRIERS` | kinds | The carrier kinds; every other kind is a warship. |
| `KIND_LABELS`, `KIND_SHORT` | dicts | armored_cruiser (CA), cruiser (CL), coast_defence (BM), torpedo_gunboat (TG), gunboat (PG), river_gunboat (PR), troop_ship (AP), cargo_ship (AK). |
| `MISSIONS` | dict | Each has label, text and rules: `no` (kinds barred), `needs` (a kind required), `warship`, `guns` (every ship armed). **surface** and **raiding**: no carriers. **bombard**: no carriers, all armed. **cargo**: needs a cargo ship, no troop ships. **transport**: needs a troop ship, no cargo ships. **invasion**: a troop ship and a warship. **trade**: merchant voyages (economy.py). |
| `TRADE` | "trade" | |
| `MISSION_ORDER` | tuple | The port window's mission order. |
| `IDLE_FUEL_SHARE`, `STEAM_FUEL_SHARE` | 0.15, 0.3 | Coal an hour, as a share of top-speed use, idling at sea and raising steam. |
| `PORT_VISIT_HOURS` | 48 | Stay allowed in a foreign or neutral port. |
| `REPAIR_PER_DAY` | 5 | Hull, systems and engine a day in an own or allied port, at a berth. |
| `RESUPPLY_PER_DAY` | 25 | Food a day in port. |
| `REFUEL_PER_DAY` | 0.5 | Share of the bunkers a day in port. |
| `CREW_BACK_PER_DAY` | 0.1 | Share of the crew made up a day in a home port. |
| `RECRUIT_CREW_PER_DAY` | 0.05 | ...after a mutiny. |
| `SUPPLY_PER_DAY_AT_SEA`, `HUNGRY_MORALE_PER_DAY` | 3, 5 | Food used at sea, and morale lost a day once it is gone. |
| `SPOT_BASE`, `SPOT_PER_EQUIPMENT`, `SPOT_SKILL_DIVISOR` | 20, 10, 4 | Spotting = 20 + 10 × best gear + naval skill / 4... |
| `SPOT_PER_EXTRA_SHIP`, `SPOT_EXTRA_SHIPS_MAX` | 3, 15 | ...+ 3 per extra ship (up to 15)... |
| `SPOT_PER_KNOT` | 0.5 | ...+ 0.5 per knot under way or patrolling... |
| `SPOT_IN_PORT` | 15 | ...+15 watching the shore from a port... |
| `SIZE_REFERENCE`, `SIZE_PENALTY_PER_DOUBLING`, `SIZE_PENALTY_MAX` | 2000, 10, 45 | ...less 10 per doubling of the water's map area past 2,000, up to 45. |
| `VISIBILITY_PER_DOUBLING`, `VISIBILITY_BASE_TONS`, `VISIBILITY_PER_METRE`, `VISIBILITY_MAX` | 5, 100, 0.2, 50 | A ship's size: 5 × log2(tons / 100) + 0.2 × keel metres, up to 50. |
| `VISIBILITY_PER_EXTRA_SHIP` | 5 | A task force's visibility = biggest + 5 per extra ship. |
| `PORT_BERTHS_BASE`, `PORT_BERTHS_PER_LEVEL` | 2, 4 | Berths = 2 + 4 × level. |
| `HANDLING_TONS_PER_LEVEL` | 40 | Cargo worked at a berth: 40 × (level + 1) t an hour. |
| `ANCHOR_TONS_PER_HOUR`, `ANCHOR_SUPPLY_SHARE` | 10, 0.5 | At anchor: 10 t an hour, and coal and food at half the pace. |
| `CARGO_POINTS_PER_TON` | 10 | Supply or ammo points per ton. |
| `CARGO_MODES` | load_supply, load_ammo, unload | Working cargo by hand. |
| `HOME, ALLIED, FOREIGN, NEUTRAL, ENEMY` | strings | Port standing; `STANDING_LABELS` names them. |

## Functions

- **`rank_name(rank)`**: the naval rank's name.
- **`captain_rank(crew)`**: the rank a ship of that crew needs.
- **`admiral_rank(ships)`**: the rank an HQ with that many ships needs.
- **`ship_size(displacement, keel)`**: visibility (see the values above). A 400 t, 45 m gunboat is 19; a 7,000 t, 105 m cruiser is 50.
- **`is_warship(ship)`**: not a carrier.

## class Ship(Saveable)

`SAVE_KIND = "ship"`.

| Attribute | Meaning |
|---|---|
| `id`, `name`, `ship_class`, `kind` | Identity. |
| `nation` | Owner tag. |
| `location`, `home` | Where it is (water or a port province); home port. |
| `hq_id` | Naval HQ id. |
| `neededCrew`, `crew`, `current_crew` | Minimum crew to sail, full crew, crew aboard. |
| `guns` | Gun count. |
| `speed`, `current_speed` | Top speed and current speed (knots). |
| `issailboat` | A sailing ship: burns no coal. |
| `FuelConsuption` | Tons of coal an hour at top speed. |
| `spotEquipment` | Spotting gear, 1–3. |
| `fuelCapacity`, `fuel` | Bunkers (t) and coal aboard. |
| `draft` | Metres. |
| `displacement`, `keel`, `size` | Tons, length in metres, and visibility. |
| `troops`, `troopCapacity` | Troops aboard; capacity, which includes the crew. |
| `cargo`, `ammo`, `cargocapacity` | Supply points, ammo points, hold tons. `weapons_tons` and `equipment_cargo` are added by equipmentLogistics. |
| `hull`, `systems`, `engine` | 0–100. Engine % is the share of top speed. |
| `marines` | Members of the crew who are marines. |
| `moral` | Crew morale. |
| `supply` | Food, 0–100. |
| `status` | See the statuses. |
| `captain_id`, `officers` | Person ids. |
| `civilian`, `owner_id` | Merchant ship, and its owner (economy.py). |
| `recruiting` | Signing a new crew on after a mutiny. |
| `landed_unit` | Id of the naval brigade its crew forms ashore. |
| `tf_id` | Its task force. |
| `interned_by` | The neutral nation holding it. |
| `design_id` | Its `ShipDesign`. |
| `batteries` | [{calibre, count, mount, rounds, shells}]. |
| `belt`, `deck`, `turret` | Armour in inches. |
| `torpedoes` | Torpedo tubes. |
| `fire_control` | Level 0–3. |
| `player_hold` | Set when the player disbanded its cargo task force; the AI then leaves the ship alone. |

Methods:

- **`from_design(row, plan)`** (classmethod): builds the ship from a design. Shells are full; crew = design crew; troop capacity = crew + the design's troops.
- **`armament_text()`**: "4x6, 2x4.7, 2 TT".
- **`shells_share()`**: shells aboard against full.
- **`label()`**, **`kind_label()`**: display names.
- **`troop_room()`**: capacity - crew - troops.
- **`cargo_room()`**: hold - cargo - ammo - weapon tons.
- **`can_sail()`**: crew at least the minimum, and not interned.
- **`fuel_per_hour(knots)`**: FuelConsuption × (knots / speed)².
- **`idle_fuel_per_hour(status)`**: 15% idling at sea, 30% raising steam, 0 in port.
- **`visibility()`**: `size`.
- **`after_load(ctx)`**: defaults for fields added later.

## class TaskForce(Saveable)

`SAVE_KIND = "task_force"`.

| Attribute | Meaning |
|---|---|
| `id` ("TF<n>"), `number`, `name` ("TF n") | Identity. |
| `nation`, `mission` | Owner tag; mission key. |
| `ship_ids` | Ships, the flagship first. |
| `location`, `formed_at` | Where it is; the port it was formed in (its first choice of home). |
| `status`, `route`, `hours_left` | Movement: the provinces still to go, next first. |
| `port_hours` | Hours in a foreign port. |
| `units_spoted`, `tfs_spoted` | Land units it watches; enemy task forces it has spotted. |
| `spoted_by`, `spoted_by_units` | Who has spotted it. |
| `out_of_fuel` | Stopped where its coal ran out. |
| `automatic` | Cargo: the logistics planner may use it. |
| `cargo_mode` | The player's cargo work in port. |
| `bombard_target`, `bombard_from`, `bombard_stance` | Shore bombardment (navalBombard). |
| `bombard_today` | [hits on troops, casualties, hits taken, shells fired, building damage]. |
| `battle_id`, `battle_cooldown` | navalCombat. |
| `hunt_target` | The enemy force it is sailing to intercept. |
| `returning` | Going home: not hunting. |
| `manual` | Sailing where the player sent it. |
| `prize` | A captured ship on its way home. |

Methods: `after_load`, `label()`, `mission_label()`.

## class NavalHQ(Saveable)

`SAVE_KIND = "naval_hq"`. Fields: id, name, nation, location, `admiral_id`, `staff` [ids], `unit_id`, `guard_id` (its HQ unit and guard on the map, navyCommand.build_hq_units).

## class NavyManager(NavyCommandMixin, NavyPeopleMixin, SurfaceMixin, BombardMixin, Saveable)

`SAVE_KIND = "navy"`. `NOT_SAVED`: `_areas` (province map areas) and `depth` (reloaded from the data).

| Attribute | Meaning |
|---|---|
| `sim` | The simulation. |
| `ships`, `designs`, `task_forces`, `hqs` | {id: object}. |
| `next_design`, `next_tf`, `next_battle`, `next_wreck` | Id counters. |
| `depth` | {water id: metres}. |
| `refusal` | Why the last order was refused (text). |
| `last_day` | The day `daily_tick` last ran. |
| `log` | [(date, nation, text)]. |
| `player_messages` | Texts the game shows and clears. |
| `battles`, `wrecks` | navalCombat. |

### Loading

- **`save_key()`**, **`after_load(ctx)`**: save plumbing.
- **`load_depth(data=None, json_path)`** (static): reads the depth table.
- **`load(json_path)`**: HQs, designs, ships (from a design, or from the raw numbers; min crew defaults to 60% of crew), and port levels.

### The map and ports

- **`_province(id)`**, **`is_water(id)`**, **`_neighbours(id)`**, **`province_name(id)`**, **`_province_object(id)`**: map lookups.
- **`is_port(id)`**: a land province beside water.
- **`port_owner(id)`**: who controls the port.
- **`depth_of(id)`**: the depth (99 when unknown).
- **`_port_buildings(port)`**, **`port_level(port)`**: the summed levels of its Port buildings (0 for a quay).
- **`set_port_level(port, level)`**: gives the port a Port building of that level.
- **`port_berths(port)`**: 2 + 4 × level.
- **`berths_used(port, but=None)`**, **`berths_free(port, but=None)`**: ships docked or interned there (optionally leaving one task force out).
- **`handling_tons(tf)`**: 40 × (level + 1) at a berth, 10 at anchor, 0 at sea.
- **`_rest_status(tf)`**: what a stopped force becomes: AT_SEA on water; DOCKED if there are berths for all its ships; else ANCHORED.
- **`_take_berth(tf)`**: an anchored force docks once there is room.
- **`port_standing(nation, port)`**:
  - HOME if the port is own (or unowned);
  - ENEMY if at war with its owner;
  - ALLIED if a war ally, or with basing rights;
  - NEUTRAL while the nation is at war, else FOREIGN.
- **`_root`**, **`_war_of(tag)`**, **`_allied(a, b)`** (same side of an active war), **`_basing(nation, owner)`** (`diplomacy.has_basing`): helpers for the standing.

### Cargo

- **`carriers(tf)`**: the cargo ships of a force.
- **`cargo_tons(tf)`**: (supply t, ammo t, capacity t).
- **`cargo_room_points(tf)`**, **`cargo_points(tf, what)`**: room and contents in points.
- **`load_cargo(tf, what, points, budget_tons)`**, **`unload_cargo(...)`**: stow or remove points within the hour's tonnage. Returns (points, tons).
- **`can_load_at(tf)`**: own ports only.
- **`can_unload_at(tf)`**: own or allied ports.
- **`set_cargo_mode(tf_id, mode)`**: working cargo by hand takes the force off the planner.
- **`set_automatic(tf_id, automatic)`**: gives the force to the planner or takes it back.
- **`take_over(tf)`**: the force's planner order ends where it is.
- **`_logistics_of(tf)`**: the logistics manager.
- **`_work_cargo(tf)`**: an hour of the player's cargo mode in port, moving goods between the port's stores and the hold.

### Water and pace

- **`deep_enough(ship, id)`**: depth ≥ draft.
- **`region_size(id)`**: a province's map area, cached.
- **`size_penalty(id)`**: the lookout penalty for large water (0 in port).
- **`step_hours(ship)`**: 60 / knots (engine % applied).
- **`tf_step_hours(tf)`**, **`tf_speed(tf)`**: the force moves at its slowest ship's pace.
- **`tf_draft(tf)`**: its deepest draft.

### Lookups

- **`ships_of(tag)`**, **`ships_at(id)`**, **`docked_at(port)`**, **`ports_with_ships()`**, **`ships_of_hq(hq_id)`**, **`ship_of_person(person_id)`**: ship lookups.
- **`tf_ships(tf)`**, **`tf_of(ship)`**, **`task_forces_of(tag)`**, **`task_forces_at(id)`**: task-force lookups.
- **`flagship(tf)`**: its biggest ship.
- **`commander_id(tf)`**: the flagship's captain.

### Designs

- **`designs_of(tag)`**, **`ships_of_design(id)`**: design lookups.
- **`new_design_id(nation)`**: the next design id.
- **`save_design(draft)`**: a design ships are built to can only be saved as a copy. Returns (design or None, message).
- **`delete_design(id)`**: removes an unused design.

### Task forces

- **`mission_check(mission, ships)`**: (ok, why) against the `MISSIONS` rules. A ship whose crew is ashore can't join.
- **`form_task_force(ship_ids, mission)`**: the ships must be of one nation, in one port, docked, not merchant, not in a force and not interned. The flagship goes first: warships first, then the biggest crew. Returns (tf, text).
- **`set_mission(tf_id, mission)`**: checks the rules first.
- **`disband(tf_id)`**: only at a berth, and never a trade force. Disbanding a cargo force sets `player_hold` on its ships.
- **`_dissolve(tf, status)`**: the ships leave the force with that status.
- **`detach(ship_id)`**: at a berth, if the rest still meets the mission.

### Orders and movement

- **`path(ship_or_tf, destination, start=None)`**: BFS over water deep enough for the draft. A port may be entered from the water beside it. Returns the route ending at the destination, [] if already there, or None.
- **`order_move(tf_id, destination)`**: sends a force (or a ship's force). Refused, with the reason in `refusal`, when:
  - the force is in battle;
  - a ship can't sail;
  - the destination is an enemy port, inland, or out of reach for its draft;
  - a ship lacks the coal for the voyage (plus raising steam).

  Ordering a force to the water it is on stops it there. From port it starts RAISING_STEAM for 6 h, else SAILING. Returns the route.
- **`player_order_move(tf_id, destination)`**: `order_move`; the force also leaves the planner (`take_over`), bombarding stops, and it is marked `manual`.
- **`stop(tf_id)`**: clears the route; it rests.
- **`_sync(tf)`**: copies the force's location, status and speed to its ships.
- **`hourly_tick()`**, in order:
  1. Movement and idle coal for forces not in battle.
  2. Foreign-port clocks.
  3. Berths and the player's cargo work.
  4. `bombard_hour`.
  5. Spotting: land, ships, and from shore.
  6. `surface_hour`.
  7. `daily_tick` once per new day.
- **`_advance(tf)`**: burns coal and counts down. Steam up → SAILING. At each step it moves a province. On arrival it rests (an anchored force and a foreign or neutral port are reported) and the hunt resumes.
- **`_burn(tf)`**: an hour's coal at the force's pace. A ship running dry stops the force (`out_of_fuel`).
- **`_burn_idle(tf, status)`**: idle or steam coal, or patrol speed for a patrolling surface force.
- **`fuel_needed(tf, hours)`**: {ship: tons}.
- **`idle_hours(tf)`**, **`range_hours(tf)`**: endurance on the coal aboard.
- **`route_info(tf)`**: (route, hours to arrive).

### Ports and the day

- **`_in_port(tf)`**: in a FOREIGN or NEUTRAL port the clock runs. After 48 h a neutral port interns the ships until their war ends; a foreign port in peace asks the force to leave, and it sails for its nearest home port.
- **`nearest_home_port(tf)`**: where it was formed if that port is own and reachable, else the nearest own port.
- **`can_buy_coal(ship)`**: in port at a HOME, ALLIED or FOREIGN port.
- **`can_repair(ship)`**: docked at a HOME or ALLIED port.
- **`ai_form_surface()`**: at war with a nation that has ships, the AI's free armed warships in each home port form a surface force.
- **`ai_form_cargo()`**: free cargo ships in home ports form automatic cargo forces. The AI's always; the player's unless `player_hold`.
- **`daily_tick()`**:
  1. cargo forces;
  2. surface forces;
  3. AI bombardment;
  4. brigades;
  5. HQ units;
  6. AI crews landed;
  7. AI requisitions;
  8. the academy, on day 1;
  9. `_daily_ships`;
  10. `fill_posts`.
- **`_daily_ships()`**:
  - interned ships are released when their war ends;
  - at sea, food falls 3 a day and, once it is gone, morale 5;
  - in port, coal and food come in (half at anchor);
  - docked at an own or allied port, ships are repaired (+5), shells refilled (navalBombard.refill_shells), and the crew made up in a home port (slower while recruiting).

### Sight

- **`watched(tf)`**: its port, or the land provinces beside its water.
- **`commander_skill(tf)`**: the commander's naval skill.
- **`tf_spotting(tf, ashore=False)`**: see the values above.
- **`tf_visibility(tf)`**: the biggest ship's size + 5 per extra ship.
- **`spot_chance(tf, target_visibility, ashore=False)`**: (spotting + visibility) / 2.
- **`spot_land(tf)`**: rolls for foreign units on the watched shores (`unit.visibility`). Units that left are forgotten.
- **`spot_ships()`**: forces in the same province roll for each other. Spotting lasts while both stay; `spoted_by` is kept in step.
- **`unit_spotting(unit, tf)`**: the unit's `return_spotting` (against a neighbour, or its own province when the force lies in its port), less the water's size penalty.
- **`spot_from_shore(tf)`**: shore units roll (unit spotting + force visibility) / 2.
- **`tfs_seen_by(roots)`**: forces these nations have spotted, from ships or shore.
- **`units_seen_by(roots)`**: units these nations' forces watch.
- **`lit_by(roots)`**: provinces these nations' ships light under the fog.
- **`_tell(nation, text, public=False)`**: the log; queues player messages for the player's nation.

### People

- **`assign_crews()`**: at the start:
  - each HQ gets an admiral (the most senior; rank by its ships) and 2 staff (rank 2);
  - each warship, biggest crew first, gets a captain (the most senior) and officers (the youngest, rank 0);
  - then the navy faction is joined and the academy enrols.
- **`_recruit(nation, homes, best=False, types=(1,))`**: an unposted adult of the country (Brazil's ships take men from Rio Grande do Sul too), of those types, with no job or the Navy job. In order:
  1. naval officers waiting ashore, highest rank first;
  2. the ruling party;
  3. those from these homes, then from ports, then the same nation;
  4. the most senior (age + naval skill / 2) when `best`, else the youngest.
- **`_post(person, rank, post)`**: the Navy job, `navy_rank`, the title, and `Unit` set to "ship:<id>" or "nhq:<id>".
- **`person_post(person)`**: "Captain of the …", "Officer on the …", "Leads the … ashore", "Naval academy", "Admiral of the …" or "Staff of the …".
- **`person_name(person_id)`**: the title and name.
