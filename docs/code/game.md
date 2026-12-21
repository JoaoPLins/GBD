# game.py

`Game` is the application object. It does five things:

- loads the map, nations, units, trains and equipment;
- creates the `Simulation` (which runs in its own thread) and the `Graphics`;
- handles input in the pygame event loop: selection, orders and window routing;
- holds save/load glue and the unit-number counter;
- runs the frame loop.

Created by `__main__.py` after the start menu.

## Values

| Name | Value | Meaning |
|---|---|---|
| `TARGET_AMMO_STEP` | 1000 | Rounds per click of the province panel's ammo-target -/+. A soldier carries 10 rounds, so 1,000 is a basic load for 100 men. The simulation's target is counted in these steps. |

## class Game

### Attributes

| Attribute | Meaning |
|---|---|
| `screen` | The pygame display surface (`screenMode.open_screen`). |
| `map` | `gameMap.Map` with provinces, population and rails loaded. |
| `running` | The main loop runs while True. |
| `nation` | The player's nation tag; it follows the player's side (`_on_player_nation_changed`). |
| `nation_manager` | `NationManager` from nations.json. |
| `armies`, `trains`, `equipment_types` | Starting units (`load_starting_units`), trains (`load_starting_trains`), and equipment types (`load_equipment`). |
| `simulation` | `Simulation`, created paused with `tick_seconds=1.0`. |
| `graphics` | `Graphics` (gameGraphics.py): all drawing and the windows. |
| `debug_console` | `DebugConsole` (the ' key). |
| `unit_selected` | The selected unit id (0 for none). |
| `unit_multi_selected` | The selected unit ids (drag selection). |
| `train_selected` | The selected train id or None. |
| `tf_selected` | The selected task force id or None. |
| `province_selected` | The selected province id (0 for none). |
| `_drag_select_active`, `_drag_select_moved`, `_drag_select_start`, `_drag_select_current` | Drag-box state. It counts as a drag after 8 px. |
| `_autosave_month` | (year, month) of the last autosave check. |
| `unit_numbers` | {nation: the last national unit number given}. Created lazily and saved through `_save_extra`. |

### Start-up

- **`__init__(width=800, height=600, nation="URU")`**:
  1. Initialises pygame and loads `provinces.geojson`, `nearby_provinces.csv`, `province_centers.csv`, `pop.csv`, `starting_rails.csv` and nations.json.
  2. Sets the capitals, the province start-up data, the units, trains and equipment, army bases (`initialize_startup_unit_province_data`) and starting equipment.
  3. Creates the Simulation, Graphics and DebugConsole.
  4. Fits the camera to the playable area.

### Save and load

- **`_save_extra()`**: {"unit_numbers"}, the UI-side state that is saved.
- **`_message(text, error=False)`**: shows a message through the save menu's notice and the message bar (otherwise prints it).
- **`save_to(path, what="Saved")`**, **`quicksave()`** (F5), **`save_named(name=None)`**: save the game.
- **`suggested_save_name()`**: "<nation name> D Mon YYYY".
- **`quickload()`** (F9), **`load_from(path)`**: on failure the game carries on unchanged.
- **`_after_load(extra)`**: re-points `armies`, `trains`, `map` and `nation_manager` at the loaded simulation, and restores the unit numbers. It then clears the selection, closes every window, and clears the map caches.
- **`_check_autosave()`**: on the first frame of a new game month, `savegame.autosave`.
- **`_on_player_nation_changed(tag)`**: the callback from the simulation when the player changes side; it updates `nation` and `graphics.player_nation_tag`.

### Orders

- **`_order_ship(pos)`**: right click with a task force selected.
  - Ctrl, or a bombard force on an enemy shore: `navy.order_bombard` (Shift for "close_in", else "stand_off").
  - Otherwise: `navy.player_order_move`. A refusal is shown.
- **`_show_navy_messages()`**: each frame, drains `navy.player_messages`, `economy.player_messages` and `simulation.player_messages` into the message bar.
- **`_order_columns_to_unit(wx, wy)`**: right click on one of our units with only supply columns selected: `assign_logistics_to_unit` for each. Returns True if handled.
- **`_order_bombard(province_id)`**: Ctrl + right click with land units selected: `combat.order_bombard` for each unit we command.

### Units

- **`_make_screen_rect(start, end)`**: the drag box.
- **`_find_train_by_id(id)`**: looks up a train.
- **`_get_next_army_id()`**, **`_get_player_army_id()`**: the player's army group: the one of `nation`, else one on the player's side, else a new id.
- **`ordinal(n)`**: "1st", "2nd", "11th", "23rd".
- **`peek_unit_number(nation)`**, **`_take_unit_number(nation)`**: national numbering. It starts after the nation's existing units and is never reused.
- **`create_unit_in_province(province_id, name, type_of_unit, target_size)`**: the unit-creation window's Create.
  - **Checks**: the province can raise units; the ministry allows it (Interior for militia, otherwise War; `ministry_refusal`); the influence cost (`unit_creation_cost`) is paid.
  - **The unit**: "<Nth> <name>" starts with min(100, target, recruits) men; a supply column gets max(50, men / 2) wagons. It fills to `targetsize` while quartered at home.
  - Returns (unit, message).
- **`create_unit(...)`**, **`create_logistics_unit(...)`**: wrappers over the functions in units.py.

### Province panel

- **`toggle_selected_province_logistics_hub()`**: on player-side provinces only, then `simulation.set_logistics_hub`.
- **`change_selected_province_target_suply(delta)`**: ±500 a click (`change_province_target(..., "suply", delta // 500)`).
- **`change_selected_province_target_ammo(delta)`**: ±1,000 rounds a click.

### Input

- **`key_handler()`**: held keys. The arrows pan (20 px / scale), and =/+ and - zoom. Ignored while the console or a save-name prompt is open.
- **`event_handler()`**: one pass over pygame's events.
  - **QUIT**: stops the loop.
  - **MOUSEMOTION**: updates the drag box.
  - **MOUSEWHEEL**: offered in turn to the console, the event window, the message bar, then each window (logistics … battle panel); otherwise it scrolls the people overlay.
  - **MOUSEBUTTONDOWN**:
    - **Who gets the click**, first taker wins:
      - the console;
      - the event window, then the save menu (a pending event swallows clicks);
      - the unit-creation window, then person links;
      - each window: a click inside its rect is consumed even when unhandled;
      - the battle panel, the map-mode buttons, then the message bar.
    - **Left click on the map** starts a drag box, then tries in turn:
      - **Panels**: the people UI; the province panel's hub checkbox, supply and ammo -/+ and create-unit button; the train panel's automatic toggle and status dropdown; the unit panel's target-size input and status dropdown.
      - **The map**: a sea-battle badge (opens the battle window), a port anchor (port window), a task force (cycles through a stack), a train, a unit (clicking the selected unit cycles to the next one in the province), a province, or empty space (clears the selection).
  - **MOUSEBUTTONUP**:
    - **Left button**: ends a drag. The units in the box are selected (the first is primary), or the selection is cleared.
    - **Right button**:
      - **A task force**: `_order_ship`.
      - **A train**: `train_pathing` to the province.
      - **Units**:
        - Columns onto a unit: `_order_columns_to_unit`.
        - Ctrl: `_order_bombard`.
        - Otherwise, for each selected unit we command:
          - the right click is on its own province: `stop_unit`;
          - status 0, 11, 13 or 18: blocked (at sea: a message);
          - otherwise: `cancel_sea_move`, then `order_unit_move`, which goes through the commander and falls back to a voyage by sea. `path_refusal` is shown when no route exists.
  - **KEYDOWN**:
    - **Handled before anything else**: F11 fullscreen; the console; the save-name input; F5 quicksave; F9 quickload.
    - **While an event waits**: other keys are ignored.
    - **Text input**: the unit-creation window, then the target-size input (digits, Enter, Backspace, Esc).
    - **Speed**: 0 pause-speed (0×), and 1–5 give 1, 2, 3, 5 and 24 hours a second.
    - **Windows**: L logistics, I industry, P politics, C people, H HQ, W war, D diplomacy, E economy, J junta, F state, N navy (ship designs), B naval battle. Esc closes the open one (and the port window).
    - **Other**: Tab cycles the map mode, F3 toggles the debug neighbour lines, Space pauses.
- **`run()`**: starts the simulation thread. Each frame, under `simulation.state_lock`: events, held keys, drawing, the autosave check, messages; then `clock.tick(60)` outside the lock. On exit it stops and joins the simulation and quits pygame.
