# navyTaskForces.py

The Navy window's Task forces tab, the window's first tab: every task force of our navy in one list. Picking a row selects that task force (the side panel shows it, as a click on its map marker would) and shows its card with its ships. "Go to" pans the map to it and closes the window; "Disband" breaks it up when it lies at a berth. Merchant ships on trade voyages (mission `trade`) belong to their owners and aren't listed.

## Values

| Name | Meaning |
| --- | --- |
| `ROW_PICKED` | Outline colour of the picked row. |
| `GO_ACCENT` | Colour of the Go to button. |

## `NavyTaskForcesMixin`

Mixed into `shipDesigner.ShipDesignWindow` (the Navy window), which provides `navy()`, `_ours()` (our root nation tag) and the drawing helpers of `LogisticsWindow`.

| Attribute | Meaning |
| --- | --- |
| `tf_message` | `(ok, text)` result of the last Disband. |

- **`our_task_forces()`**: our navy's task forces except trade voyages, sorted by number.
- **`picked_task_force()`**: the selected task force (`game.tf_selected`) if it is one of ours, else None.
- **`pick_task_force(tf_id)`**: selects it like a click on its marker: sets `game.tf_selected`, clears the train and unit selection and sets the selected province to where it lies.
- **`go_to_task_force(tf_id)`**: picks it, pans the map to it and closes the window.
- **`disband_task_force(tf_id)`**: `navy.disband` under the state lock; on success clears the selection if it was this one.
- **`_tf_where(navy, tf)`**: "At sea off X" or "In port, X".
- **`_draw_task_forces_tab(inner)`**: a line saying whether the navy is ours and why (`navy.navy_control_text`), then the list (56% of the width) and the card.
- **`_draw_tf_list(area, navy, forces, picked)`**: one row per task force: name, mission, where, status ("IN BATTLE" in red, amber if out of coal), number of ships and the commander (a People-window link). A click on a row picks it. With none it says how to form one.
- **`_draw_tf_card(area, navy, tf)`**: the picked task force: mission and place, commander, status, destination and hours to it (`navy.route_info`), speed and draft, coal (hours of steaming and of idling, or "sails"), the Go to and Disband buttons (Disband only while we command it and it is in port), a hint, the last message, and its ships: kind and name (the first is the flagship), hull (green 70+, amber 40+, red), crew aboard against full crew, coal against bunkers, food and the share of shells left.

## Functions

- **`navy_kind_short(ship)`**: the short name of the ship's kind (`navy.KIND_SHORT`). `navy` is imported only when this is called, because it imports much of the game.
