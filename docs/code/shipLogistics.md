# shipLogistics.py

The ship side of the logistics manager. `ShipLogisticsMixin` is mixed into `simulation.logisticsManager`, one manager per nation, so `self` is the nation's logistics manager.

An automatic cargo task force (`navy.TaskForce` with mission `"cargo"`) works for its nation's planner the way a train does. Once the trains have taken what they can, the planner sends the task force from a port with supply or ammo to spare to a hub on the water that needs it.

The order runs every hour (`execute_ship_assignments_tick`) through these phases:

`to_source` -> `loading` -> `to_destination` -> `unloading` -> completed

- The task force sails on the navy's own orders (`NavyManager.order_move`), so coal, draft and enemy ports all apply.
- In port it loads and unloads at the port's pace (`NavyManager.handling_tons`). That is fast at a berth of a big port and slow at anchor.
- The player takes a task force off the planner by sailing it or working its cargo by hand (`NavyManager.take_over`). That ends its order.

## Values

| Name | Meaning |
| --- | --- |
| `SHIP_WAIT_HOURS` | 48. How long a ship waits at a source with nothing to load. After that it sails with what it has, or the order fails if it has nothing. |
| `MIN_FUEL_SHARE` | 0.5. The planner only sends task forces whose steamers have at least half their bunkers. |

**A ship order** is a dict in `manual_ship_assignments`. Its keys are those of a train order, plus a few for ships:

| Key | Meaning |
| --- | --- |
| `assignment_id` | `"<nation>-SHIP-<n>"`. |
| `assignment_type` | `"ship_supply"`. |
| `created_by` | `"planner"` or `"player"`. |
| `tf_id` | The task force (as a string). |
| `source_province_id`, `destination_province_id` | The source and destination ports. |
| `target_amount`, `loaded_amount`, `delivered_amount` | Supply points: wanted, loaded, delivered. |
| `ammo_target`, `ammo_loaded`, `ammo_delivered` | The same for ammo. |
| `equipment_target`, `equipment_loaded`, `equipment_delivered` | `{equipment id: count}`. Weapons; see `equipmentLogistics.py`. |
| `wait_hours` | Hours spent at the source loading nothing. |
| `phase` | `to_source`, `loading`, `to_destination` or `unloading`. |
| `status` | `planned`, `active`, `completed`, `failed` or `cancelled`. |
| `reason` | Why it failed or was cancelled. Possible values: `task-force-gone`, `taken-over-by-player`, `no-way-by-water` or the navy's refusal, `source-missing`, `nothing-to-load`, `destination-missing`. |

## `ShipLogisticsMixin`

| Attribute (on the logistics manager) | Meaning |
| --- | --- |
| `manual_ship_assignments` | The ship orders, created on first use. |
| `_ship_assignment_counter` | The number for the next order id. |
| `shipping_warned` | `[year, month]` of the last "no free cargo ship" message, so the player is told only once a month. |
| `chained_gateways` | Ports that get supply by ship for hubs further along their railway. They pass it on by rail and are not a source for other ships. |
| `ship_shortfall` | Supply the hubs on the water still want after every free ship has sailed. An AI navy that is short of shipping requisitions merchant ships because of it (`navyCommand.ai_requisition`). |

**State**

- **`_ship_orders()`**: the order list. It is created if missing.
- **`_next_ship_assignment_id()`**: the next `"<nation>-SHIP-<n>"`.
- **`_navy()`**: the simulation's `NavyManager`.
- **`_root_of(tag)`**: the root nation, so a state counts with its country.
- **`cargo_task_forces()`**: this nation's cargo task forces, and its states' as well, by number.
- **`ship_order_of(tf_id)`**: the task force's open order, or None.
- **`_available_cargo_tfs()`**: the cargo task forces the planner can use. Each must be:
  - automatic, not worked by hand and not sailing;
  - in a home port;
  - without an order;
  - with room in the holds;
  - with every ship able to sail;
  - with every steamer at `MIN_FUEL_SHARE` of its bunkers or more.

**Orders**

- **`create_ship_supply_assignment(tf_id, source, destination, amount, created_by, ammo, equipment)`**: creates an order and returns it. It returns None, and logs why, if any of these fail:
  - The task force is a cargo task force.
  - The planner only uses automatic task forces.
  - It runs port to port, between two different ports.
  - The source is a home port.
  - The destination is home or allied.
  - There is a way by water to the source, then on to the destination.
  - There is something to carry and room to carry it.

  The cargo is fitted to the room: supply first, then ammo, then weapons (only if the source holds them). A player order releases any earlier order, makes the task force manual and clears its hand mode.
- **`release_task_force(tf_id)`**: cancels the task force's open orders (`taken-over-by-player`).

**Planning**

- **`_ports_with_spare(what)`**: `{home port: points it can give}`, for `"supply"` or `"ammo"`.
  - Supply is what lies above the port's target and `source_surplus_buffer`. Gateways are skipped.
  - Ammo is what lies above the ammo target (`_province_spare_ammo`).
  - What open orders will still load there is taken off.
  - Only positive values are kept.
- **`_best_ship_trip(tfs, spare, destination)`**: `(hops, index, source)` of the shortest trip by water: a task force to a source with spare, then on to the destination.
- **`_train_trip(trains, spare, destination)`**: `(hops, index, source)` of the shortest trip by rail for a free train with room: to a source with spare (rail-connected to the destination), then on to the destination.
- **`_warn_no_shipping(hubs)`**: tells the player, once a month, that hubs on the water are waiting for cargo ships. The message names up to three hubs. It is skipped if a free navy cargo ship of ours (not held back by the player) will be formed into a task force today.
- **`_rail_gateway(hub_id, hubs)`**: finds the port a ship can supply for a hub that no train can fill.
  - It returns None if another hub on the same railway has stock, because a train can serve it.
  - Otherwise it returns the port hub on that railway nearest by rail.
- **`chained_hub_needs()`**: `hub_needs()`, with two changes:
  - The need of each hub no train can fill is added to its gateway port.
  - Each gateway also gets enough to fill its `source_surplus_buffer`.

  A ship brings the supply to the port and a train carries it on, as with Porto Alegre -> Rio Grande -> Bagé. It records `chained_gateways`.
- **`_plan_ship_refills(available_trains)`**: runs after the trains have taken their share. It serves the hubs on the water that still need supply, by the player's priority and then by the biggest need.
  - For each hub, a free train goes first if it can make the trip by rail (`_create_train_assignment_for_plan`).
  - After that a cargo task force goes, carrying as much as its holds take and the source can spare.
  - It keeps `ship_shortfall` and warns when no ships are free.
  - It returns the number of ship orders created.
- **`_plan_ship_ammo(hub_id, need)`**: ammo a hub on the water still needs after the trains.
  - First, ammo already on the way is counted, and ships already bound for the hub (still `to_source`) take more into their spare room.
  - Then free cargo task forces sail with ammo alone, but only from sources no free train could reach by rail.
  - It returns the need left.

**Running the orders**

- **`execute_ship_assignments_tick()`**: runs every open order for an hour, then `_land_leftover_cargo`.
- **`_land_leftover_cargo()`**: an automatic cargo task force in a home port with no order lands whatever is left in its holds (supply, ammo and weapons) into the port, at the port's pace. This is what happens after a voyage that failed, and it frees the ship for the next order.
- **`_fail_ship_order(assignment, reason)`**: marks the order failed.
- **`_sail_for(assignment, tf, port)`**: keeps the task force heading for the port. A force in battle waits it out. If the navy refuses the move, the order fails.
- **`_execute_single_ship_assignment_tick(assignment)`**: one hour of an order.
  - **Checks first**:
    - The task force is gone: the order fails.
    - A planner order whose force was taken over: cancelled.
  - **to_source**: sails to the source until in port there.
  - **loading**: at the port's pace (`handling_tons`) it first stows weapons left aboard, then loads ordered weapons (`_tf_load_equipment`), ammo and supply, taken out of the province.
    - An hour with nothing moved adds to `wait_hours`.
    - After 48 such hours the order fails if nothing is aboard. Otherwise the targets are cut to what was loaded and the force sails.
  - **to_destination**: sails to the destination.
  - **unloading**: unloads weapons into the port's stores, then ammo and supply at the port's pace. Once the holds are empty (any crumbs are zeroed) the order is completed.
