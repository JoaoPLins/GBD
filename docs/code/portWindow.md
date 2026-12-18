# portWindow.py

The port window. Click a port's anchor marker on the map to open it. From top to bottom:

- **Ships in port**: ours, and other nations' where we can see them (`gameGraphics._ship_visible`). For each ship it shows its crew, state and what it can carry.
- **Form a task force**: tick our free ships, pick a mission, then Form task force. The same box has Land crews and Re-embark for naval brigades, and Requisition for a merchant ship.
- **Our task forces in port**, each with three buttons:
  - Select picks it on the map. A right click then sails it.
  - Disband turns its ships back into port ships.
  - Cargo shows it in the cargo strip.
- **Cargo strip**: a cargo task force can be left to the logistics planner (automatic) or worked by hand (load supply, load ammo, unload).

All the rules live in `navy.NavyManager`. This window calls the manager and shows its `(ok, text)` result.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Button colours: plain and picked. |

## `PortWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `port` | The province id of the port shown. |
| `picked` | Ids of the ships ticked for a new task force (or for landing or re-embarking crews). |
| `mission` | The mission key picked (`navy.MISSIONS`), or None. |
| `message`, `message_ok` | The last action's result and whether it worked (green or red). |
| `cargo_tf` | The cargo task force shown in the cargo strip. |
| `merchant` | The merchant ship picked to requisition. |

- **`simulation()`**, **`navy()`**: the simulation and its `NavyManager`.
- **`open_port(port)`**: opens the window on a port. A different port clears the ticks, the mission and the message.
- **`close()`**: closes the window.
- **`toggle()`**: opens or closes it. It only opens if a port was set.
- **`_ours(ship)`**: True if the player commands the ship (`navy.player_commands`).
- **`_free(ship)`**: ours, in no task force, and docked. Only these can be ticked.
- **`toggle_ship(ship_id)`**: ticks or unticks a ship.
- **`pick_all(ships)`**: ticks every free ship. If they are all ticked already, it unticks them.
- **`pick_mission(key)`**: picks the mission.
- **`form()`**: `navy.form_task_force(picked, mission)`. On success it clears the ticks.
- **`_our_merchant(ship)`**: True if a merchant ship flies our nation's flag (root nation).
- **`pick_merchant(ship_id)`**: picks or unpicks a merchant ship to requisition.
- **`requisition()`**: `navy.requisition(merchant, by=player)`. It costs AP and IP and joins the navy.
- **`land_crews()`**: each ticked ship's crew goes ashore as a naval brigade (`navy.land_crew`), with rifles from the province.
- **`reembark()`**: the brigades come back aboard (`navy.reembark`).
- **`select(tf_id)`**: selects the task force on the map, clears any unit or train selection, and closes the window.
- **`open_designs()`**: closes this window and opens the Navy window on Ship designs (`shipDesigner.open_for`).
- **`pick_cargo(tf_id)`**: shows a cargo task force in the cargo strip.
- **`cargo_mode(tf_id, mode)`**: `navy.set_cargo_mode`. The mode is `"load_supply"`, `"load_ammo"`, `"unload"` or None (stop).
- **`toggle_automatic(tf_id)`**: switches the force between automatic (worked by the logistics planner) and manual (`navy.set_automatic`).
- **`disband(tf_id)`**: `navy.disband`. It also deselects the force if it was selected on the map.
- **`draw_open_button()`**: draws nothing. The window has no button and opens from the map.
- **`_visible(ship)`**: True if the player can see the ship (`graphics._ship_visible`).
- **`draw()`**: draws the window, at most 820 by 600.
  - The title is "Port of X", with Close and Ship designs.
  - Under the title: who holds the port and our standing there (`navy.port_standing`: home and allied in green, enemy in red, the rest in amber), and "ships repair here" where they do.
  - The rest of the window, in order: the ship list (46% of the height), the form box, our task forces and, while one of ours is a cargo force, the cargo strip.
- **`_draw_ships(rect, ships)`**: the box title gives the port level, the berths in use out of `port_berths`, and the cargo rate (`HANDLING_TONS_PER_LEVEL` x (level + 1) at a berth, `ANCHOR_TONS_PER_HOUR` at anchor).
  - Columns:

    | Column | What it shows |
    | --- | --- |
    | (first) | The tick box, or + to pick a merchant ship of ours. |
    | Ship | The ship's name. |
    | Type | The ship's type. |
    | Crew (min) | Aboard / full (minimum). Red under the minimum, amber under full. |
    | Hull | Green from 90, amber from 50, red under that. |
    | Eng | Engine. |
    | Food | Supply aboard. |
    | Coal | Coal aboard / bunkers, or "sails" for a sailing ship. Amber under half, red under a fifth. |
    | Carries | Troop room for a troop ship, cargo / capacity for a cargo ship, else its guns. |
    | Where | See below. |

  - Where can be:
    - interned by X
    - its task force, adding "at anchor" when anchored
    - merchant ship
    - crew ashore
    - recruiting new crew
    - in port
    - for a foreign ship, its nation first
- **`_draw_form(rect, navy, ships)`**: the form box.
  - Buttons: All or None, the mission buttons (`MISSION_ORDER`), and the mission's text with `navy.mission_check` on the ticked ships.
  - Land crews works only if every ticked ship `can_land`, and Re-embark only if every one `can_reembark`. Form task force works only if the check passes.
  - With a merchant ship of ours picked in this port, it shows Requisition with its AP and IP (`requisition_cost`, `can_requisition`). A note says the Marina resents it while the navy isn't the player's.
  - With one ship ticked that can do nothing, it says why it can't land or re-embark.
- **`_draw_task_forces(rect, navy)`**: our task forces here: name, mission, ship count and ship names ("(at anchor)" first if anchored). Each row has Select and Disband, plus Cargo for cargo forces.
- **`_draw_cargo(rect, navy, tf)`**: the cargo strip.
  - First line: tons of supply and ammo aboard out of the capacity (`navy.cargo_tons`), and what the force is doing. That is a hand mode at `handling_tons` an hour, the planner's order (source > destination, phase; `logistics.ship_order_of`), "waiting for the planner", or "Under your orders".
  - Buttons: Automatic or Manual, Load supply and Load ammo (only where `can_load_at`), Unload (where `can_unload_at`), and Stop.
