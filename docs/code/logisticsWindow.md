# logisticsWindow.py

This file has two jobs:

1. **The Logistics window (L).** It shows the national supply figures and the trains. It also has three lists the player uses to steer the supply planner: units, provinces and open missions. Units and provinces are listed in priority order. The ^ and v arrows move a row up or down, and when trains, logistics companies or hub stock run short, the planner serves the rows nearer the top first.
2. **The base class of every big window.** `LogisticsWindow` supplies the drawing and input helpers that every other window uses: panels, text, buttons, section boxes, scrollable lists, pies and person links. The Industry, Politics, People, HQ, War, Diplomacy, Navy, naval battle, Economy, Junta, State and port windows all inherit it.

## Values

| Name | Meaning |
| --- | --- |
| `TARGET_STEP` | 500. The size of one step of a province's target supply (shown only; `simulation.change_province_target` applies the steps). |
| `PIE_GAP` | 2 px. The panel-coloured gap drawn between pie slices. |
| `ROW_ACCENT_UP` | Green accent, used for the up arrow and for positive row buttons (Arm). |
| `ROW_ACCENT_DOWN` | Brown accent, used for the down arrow. |
| `CANCEL_ACCENT` | Red accent for Close, Cancel and X buttons. Shared by every window. |
| `GOOD`, `WARN`, `BAD` | Text colours for good (green), warning (amber) and bad (red) values. Shared by every window. |
| `PERSON_LINK_COLOR` | The gold of person links, the same as the side panel's linked names. |
| `TRAIN_STATUS` | Labels for `Train.status`: 0 Idle, 1 Moving, 2 Stopped, 3 Loading, 4 Unloading, 5 Maintenance, 6 Damaged, 7 Disabled, 8 Troops. |
| `PHASE_NAMES` | Labels for an order's phase: `to_source` "to pick-up", `loading`, `to_destination` "en route", `unloading`, `returning`. |

## `PersonLink(str)`

A person's name that opens them in the People window when clicked.

- Use it wherever a window takes text (`_text`, or a `_list` cell). Everywhere else it reads as the plain name.
- `PersonLink(name, person_id, keep_color=False)` stores `person_id` and `keep_color`.
- By default it is drawn in link gold.
- With `keep_color` it is drawn in the colour the caller gives, such as a column coloured by faction.
- Either way it is underlined under the mouse.
- `_text` records each link it draws in `graphics._person_links`, and the game opens the person on a click.

## `LogisticsWindow`

| Attribute | Meaning |
| --- | --- |
| `graphics` | The `gameGraphics` object: the screen, fonts, the game and the other windows. |
| `open` | Whether the window is shown. |
| `rect` | The window's rectangle while it is drawn (clicks inside it don't reach the map), else None. |
| `_buttons` | `[(rect, action)]`: every enabled button drawn this frame. It is rebuilt by `draw`. |
| `_scroll` | `{list key: first row shown}`, kept between frames. |
| `_scroll_areas` | `[(rect, list key, max offset)]` for the mouse wheel. It is rebuilt every frame. |
| `_panel_cache` | `{size: steel panel surface}`. |
| `open_button_rect` | The window's button in the top strip. |
| `title_font` | The bigger font for window titles. |
| `message` | `(ok, text)` of the last order given here. In this window it replaces the hint line. |

### State

- **`game`** (property): `graphics.game`.
- **`manager()`**: the player nation's logistics manager (`sim._get_logistics_manager`).
- **`toggle()`**: opens or closes the window. Only one big window is open at a time: opening one closes the others. Those are the logistics, industry, politics, people, HQ, war, diplomacy, ship design, naval battle, economy, junta and state windows.
- **`close()`**: closes the window.
- **`_province_name(id)`**: a province's name, or "Prov N".
- **`_player_units(manager)`**: the nation's units, without supply columns, in the planner's priority order (`priority_order("unit")`).
- **`_player_provinces(manager)`**: the nation's provinces in priority order.

### Input

- **`handle_click(sx, sy)`**: handles a click. It returns True when the click belongs to the window, so it doesn't reach the map.
  - The open button toggles the window.
  - Otherwise the first `_buttons` rect hit runs its action.
  - Any click inside `rect` is swallowed.
- **`handle_wheel(sx, sy, rows)`**: scrolls the list under the mouse, clamped to its max offset.

### Drawing helpers (used by every window)

- **`_panel(rect)`**: blits a steel panel of that size (`theme.make_steel_panel`, cached).
- **`_text(text, pos, color, font, align, width)`**: draws one line of text.
  - The text is cut to `width` with an ellipsis (`graphics._fit_text_with_font`).
  - It aligns left, right or center inside `width`.
  - A `PersonLink` is drawn as a link.
- **`_button(rect, label, action, accent, enabled)`**: draws a themed button. An enabled button is registered for clicks.
- **`_box(rect, title)`**: a section with a header strip (`theme.draw_header_bar`) and a sunken body (`theme.draw_section`). Returns the body's content area, inset by 6 px and 5 px.
- **`_columns(x, widths)`**: `[(x, width)]` for each column.
- **`_list(area, key, headers, widths, rows, aligns)`**: a scrollable table.
  - Each row is `(cells, colors, row_hook)`. A cell of None is left blank.
  - `row_hook(row_rect, cols)` draws extra controls on the row, such as buttons or highlights.
  - Alternate rows are shaded, and a scroll bar appears when not everything fits.
  - The scroll position is kept under `key`.
  - It shows "Nothing to show." when there are no rows.
- **`_draw_pie(center, radius, slices)`**: a pie of `[(value, color)]`, clockwise from 12 o'clock.
  - Slices are separated by panel-coloured spokes `PIE_GAP` px wide, so touching colours never blend.
  - With no values it draws an empty circle.
- **`_arrow_hook(manager, kind, item_id, all_ids, rank, total)`**: a row hook with ^ and v buttons that call `manager.move_priority(kind, id, -1 or +1, all_ids)`. The top row's ^ and the bottom row's v are disabled.

### The Logistics window's sections

- **`_draw_stats(area, manager)`**: "National supply", in two columns, with warnings under them.

  | Left column | Right column |
  | --- | --- |
  | Supply in storage (red when over capacity) | Production a day (`_daily_factory_output`) |
  | Storage capacity (sum of `maxsuply`) | Consumption a day |
  | Supply carried by units | Balance (green or red) |
  | How long the reserves last (amber under 30 days) | Trains busy |
  | Logistics hubs | Logistics companies busy |

  - The number of units out of supply, in red.
  - The number of units running low (under 2 days), in amber.
  - "Storage over capacity: the excess spoils every day."
- **`_mission_text(assignment)`**: "source > destination", where the destination is a unit or a province.
- **`_unit_name(unit_id)`**: a unit's name.
- **`_draw_trains(area, manager)`**: one row per train.

  | Column | Shows |
  | --- | --- |
  | Train | The train. |
  | Location | Where it is. |
  | By | "You" for a manual order, else "AI". |
  | Doing | Its open mission, or its status. |
  | Cargo | Supply carried / capacity. |
  | (last) | **Release**, enabled for a train the player holds (`manager.release_train`). |

- **`_draw_units(area, manager)`**: "Units - supply priority".

  | Column | Shows |
  | --- | --- |
  | (first) | The ^ and v arrows. |
  | # | Rank in the priority order. |
  | Unit | The unit's name. |
  | Location | Where it is. |
  | Supply | Supply carried / what it can carry (`logistics_value`). |
  | Days | Days left, with "+" when a delivery is coming. Red when out of supply, amber under 2 days. |
  | Unarmed | Men without weapons, in amber when short. |
  | (last) | **Arm**, for a unit short of rifles or guns. |

- **`_armed(manager, unit)`**: `(men armed, men, short)` for a unit of the types that draw weapons (`combat.ARMED_TYPES`), else `(0, None, False)`. `short` means `manager._unit_shortfall` is not empty.
- **`_unit_row_hook(manager, unit, ids, rank, total, short)`**: the arrows, plus **Arm** if the unit is short.
- **`change_target(province, steps)`**: - and + on a province's target supply (`sim.change_province_target(id, "suply", steps)`).
- **`send_weapons(manager, unit)`**: orders the best weapons we have for each kind the unit lacks, rifles first and then guns (`manager.order_weapons`). It stops at the first order that succeeds.
- **`_draw_provinces(area, manager)`**: "Provinces - supply priority".

  | Column | Shows |
  | --- | --- |
  | (first) | The ^ and v arrows. |
  | # | Rank in the priority order. |
  | Province | The province's name. |
  | (hub) | "Hub" for a logistics hub. |
  | Stock | Stock / capacity. Amber when over capacity, red when under the target. |
  | Target | The target supply. |
  | (last) | - and + for the target. |

- **`_draw_missions(area, manager)`**: "Supply missions", the open orders of trains, cargo task forces and columns (`open_assignments`).

  | Column | Shows |
  | --- | --- |
  | Vehicle | The train, the task force or the column. |
  | Route | "source > destination". |
  | Delivered | Supply / target, with ammo and weapons added when the order carries them. |
  | Phase | The phase (`PHASE_NAMES`). |
  | By | "You" or "AI". |
  | (last) | X, which cancels the order (`cancel_assignment`). |

### Entry points

- **`draw_open_button()`**: draws the "Logistics (L)" button at the top-left corner of the map. Every other window's button is placed after it.
- **`draw()`**: draws the window over the dimmed map.
  - **Header:** the title and a hint line ("Higher in a list = served first..."), or the last order's result.
  - **Top 30% of the height:** the stats (40% of the width) beside the trains.
  - **Below:** units, provinces and missions in three columns.
