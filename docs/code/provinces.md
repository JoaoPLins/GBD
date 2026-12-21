# provinces.py

The province and its buildings. A `Province` is the simulation-side state of one map province: who owns and controls it, its population, its buildings, the supply, food, fuel and ammo it holds, its recruits, its equipment stores, and its logistics targets. A `building` is one building in a province's slots. It produces, stores ammo and equipment, and is owned by a person or by the state.

Both classes inherit `savegame.Saveable`. Provinces are shared entities saved by `SAVE_KIND = "province"` and keyed by their id.

## Values

| Name | Value | Meaning |
|---|---|---|
| `BUILDING_NAMES` | {1: Port, 2: Shipyard, 3: Civil industry, 4: Farm, 5: Army base, 6: Airbase, 7: Military industry, 8: Fuel industry, 9: Fort, 10: Warehouse, 11: City center, 12: Mine} | Building type codes. Type 4, the "Farm", is the estancia elsewhere in the game. |
| `CIVIL_INDUSTRY_SUPLY` | 8000 | Supply a level-1 civil industry makes in a day at 100% efficiency. |
| `MILITARY_INDUSTRY_POINTS` | 15000 | Output points a level-1 military industry makes in a day, shared between ammo (1 point = 1 ammo) and equipment (a piece costs its `cost` in points). |
| `Province.TOWN_FEEDS_PER_PERSON` | 0.001 | Militia rations the town spares per inhabitant a day (20,000 people feed 20 men). |
| `Province.MILITIA_SUPLY_SHARE` | 0.05 | Share of the civil industry's daily supply that can go to militia. |
| `Province.SUPLY_SPOIL_DIVISOR` | 20 | 1/20 (5%) of the supply above `maxsuply` spoils daily, at least 1. |
| `Province.EQUIPMENT_STORAGE_PREFERENCE` | (10, 5, 9, 1) | Where new equipment is stored, in order: warehouse, army base, fort, port. |

Production per day, from `production_factor = level × production/100 × health/100`:

| Building | Daily output |
|---|---|
| Civil industry | 8000 × factor supply |
| Farm (estancia) | 50 × factor food |
| Fuel industry | 500 × factor fuel |
| Military industry | 15000 × factor points |
| Army base | 100 × factor recruits (`production_update` and `recruitment` don't use health) |

Supply capacity added per building (`calculate_max_suply`):

| Building | Capacity |
|---|---|
| Port | 1000 |
| Shipyard | 500 |
| Civil industry | 300 |
| Farm | 200 |
| Army base | 400 |
| Airbase | 300 |
| Military industry | 500 |
| Fuel industry | 400 |
| Fort | 200 |
| Warehouse | 3000 |
| City center | 1000 |
| Mine | 500 |

Capacity does not scale with level.

## class building(Saveable)

| Attribute | Meaning |
|---|---|
| `building_id` | The slot index in the province (not globally unique). |
| `building_type` | Type code (see `BUILDING_NAMES`). |
| `province_id` | The province it stands in. |
| `health` | 0-100. Shelling lowers it, and output scales with it. Repaired by `combat.CombatManager.repair_buildings`. |
| `repair_wait` | Days before repairs start after a battle. |
| `production` | Efficiency 50-100, rolled with `random` at creation. |
| `charcter_id` | (sic) The commander of a military building (fort, army base). Unused for production. |
| `building_level` | Level (default 1). It multiplies output and capacities. For ports it is the port level (berths, cargo pace). |
| `soldier_capacity` | Men it can quarter: army base 1000 × level, fort 500 × level. |
| `storage_capacity` | Army base, fort and warehouse: 1000 × level. |
| `soldiers` | Unused placeholder. |
| `ammo_storage` | Ammo held in the building (the military industry's output lands here). |
| `equipment` | {equipment id: count} stored here. |
| `production_progress` | {equipment id: points} carried over toward the next whole piece. |
| `suply_storage` | Unused (the province's supply is a single number). |
| `owner_id` | Owner person id; 0 is the state (economy.py). |
| `bill_ammo` | Ammo the army took from a private building since the economy last paid. |
| `bill_equipment` | {equipment id: pieces} taken from a private arms works, not yet paid. |

- **`after_load(ctx)`**: adds the economy fields missing from older saves.
- **`name`** (property): the type's name.
- **`production_factor()`**: level × production / 100 × health / 100.
- **`military_output_points()`**: `MILITARY_INDUSTRY_POINTS × factor` for type 7, else 0.
- **`produce_equipment(mix, equipment_types)`**: adds the day's equipment share to the stock.
  - `mix` is {id: percent}. That share of the points goes into `production_progress`.
  - Each whole `item.cost` becomes a piece in `equipment`.
  - Returns {id: pieces made}.
- **`production_update(ammo_percent=100)`**: the day's production. Returns `(food, fuel, suply)`.
  - Civil industry gives supply.
  - A farm gives food.
  - A military industry puts its ammo share straight into `ammo_storage`.
  - A fuel industry gives fuel.
  - This path uses level × efficiency, not health, except the military industry's ammo, which goes through `military_output_points`.
- **`recruitment()`**: an army base's daily recruits (100 × level × efficiency).
- **`return_building_type()`**: an empty placeholder. Its docstring lists what each type is meant to do.

## class Province(Saveable)

| Attribute | Meaning |
|---|---|
| `province_id`, `name` | From the map data. |
| `owner`, `controller` | Nation tags of the legal owner and the current controller (occupation changes `controller`). |
| `iswater`, `iscoastal` | 1/0 flags from the map. |
| `terrain` | 1 plains, 2 hills, 3 mountains (other values are treated as 3 for size). |
| `population` | From population.csv. |
| `iscapital` | 1 for a nation's capital (nations.py). |
| `size` | Building slots: capital 6, water 0, plains 5, hills 4, mountains or other 3. |
| `buildings` | List of `building`. |
| `hasRailroad`, `railid` | Rail flag, and the ids of railways through it (filled by the map loader). |
| `hasPort` | Port flag. |
| `infrastructure` | Set to `size` at the start. |
| `maxsuply` | Supply storage capacity (see table). |
| `suply` | Supply held. |
| `target_suply` | Supply target for the logistics planner (province panel - and +). |
| `target_ammo` | Ammo stockpiled here by trains. A province isn't drawn below it to fill another. |
| `fuel`, `food` | Stocks. Coal for ships comes from `fuel`. |
| `ammo` | Total ammo: buildings' `ammo_storage` + `ammo_depot`. |
| `ammo_depot` | Ammo delivered by trains and columns, kept outside the buildings. |
| `units_in_here` | Ids of units standing in the province (kept up to date by the simulation). |
| `units_from_here`, `units_recrinting_here` | Old recruitment bookkeeping (noted as broken). |
| `province_recrutable` | Recruit pool ceiling: population // 100 at the start. |
| `province_recruits` | Recruits available now (starts 100). It grows by the army bases' recruitment while under `province_recrutable`. |
| `province_soldiers` | Men raised here (active and reserve). |
| `province_deaths` | List of war deaths (for statistics and loyalty; unused). |
| `logistic_hub` | Whether it is a logistics hub. |
| `equipment_production` | {equipment id: percent} of the military output. Ammo gets the rest of 100. |
| `fresh_suply`, `fresh_food` | What private buildings made and the army hasn't taken yet. |
| `bill_suply`, `bill_food` | What the army took of that since the economy last paid. |

### Methods

- **`save_key()`**: str(province_id).
- **`after_load(ctx)`**: adds the economy fields missing from older saves.
- **`ammo_production_percent`** (property): 100 minus the equipment shares.
- **`set_equipment_production(equipment_id, percent)`**: sets one equipment's share. It is capped at what ammo can give up, and 0 removes it. Returns the share set.
- **`military_output_points()`**: the sum over its buildings.
- **`daily_food_estimate()`**: food from the farms per day.
- **`daily_town_food()`**: population × `TOWN_FEEDS_PER_PERSON`.
- **`daily_militia_suply()`**: 5% of the civil industry's daily supply.
- **`militia_upkeep()`**: `(farms, town, industry, total)`, the men a day the province can feed as militia.
- **`daily_production_estimate(equipment_types)`**: {"suply", "ammo", "equipment": {id: pieces a day}} for the UI.
- **`sim_update(equipment_types=None)`**: the daily tick.
  - Runs every building's `production_update` and `produce_equipment`, and adds the food and fuel.
  - Recruits grow only if `province_recrutable ≥ province_recruits + recruits`.
  - Recounts `ammo`.
  - Adds supply and spoils the excess.
  - Adds private buildings' output to `fresh_suply` and `fresh_food`, capped by the stocks.
- **`spoil_excess_suply()`**: recomputes `maxsuply`. Supply above it loses excess // 20 (at least 1). Returns the loss.
- **`define_population(population)`**: sets the population.
- **`load_extra_data()`**: setup for a new map, in this order: size, starting buildings, infrastructure = size, max supply, recruitable.
- **`set_starting_recruitable()`**: population // 100.
- **`add_soldiers(n)`**: `province_soldiers` += n, `province_recruits` -= n.
- **`kill_soldiers(n)`**: `province_soldiers` -= n.
- **`take_ammo(amount)`**: takes from the depot first, then the buildings. Private buildings' ammo is billed (`bill_ammo`). Recounts `ammo`. Returns what was taken.
- **`add_ammo(amount)`**: adds to `ammo_depot` and `ammo`.
- **`transfer_suply(suply)`**: removes supply and bills the fresh private share (`_bill`).
- **`take_food(amount)`**: removes food up to the stock, billed. Returns what was taken.
- **`_bill(what, amount)`**: moves up to `amount` from `fresh_<what>` to `bill_<what>`.
- **`calculate_max_suply()`**: see the table.
- **`Generate_starting_buildings()`**: the starting buildings.
  - A capital gets a city center, an army base, a civil industry and a military industry, plus a port if coastal.
  - A town over 35,000 people gets a city center and a civil industry, a port if coastal, and random picks from {3,4,5,7,8,10} for the slots past 3. The port takes slot 2, which the random picks reuse.
  - Anything else gets random picks from {4,5,9,10} for every slot.
  - Uses `random` (only at map creation; scenario data overrides it later).
- **`add_building(slot, type)`**: appends a new `building`.
- **`set_capital()`**: sets `iscapital` to 1.
- **`calculate_size()`**: see `size`.
- **`return_target_suply()`, `set_target_suply(v)`, `set_target_ammo(v)`, `return_buildings()`, `return_suply()`, `add_suply(v)`**: accessors.
- **`equipment`** (property): {id: count} summed over the buildings.
- **`equipment_storage_building()`**: the first warehouse, else an army base, else a fort, else a port. None if there is none.
- **`add_equipment(id, count)`**: stores into that building (`equipment.add_stock`). Returns the number stored, or 0 if there is no store.
- **`remove_equipment(id, count)`**: takes from the buildings in order. Pieces from a private military industry are billed (`bill_equipment`). Returns the number taken.
- **`set_logistic_hub(enabled)`, `clear_logistic_hub()`, `is_logistic_hub()`**: the hub flag.
