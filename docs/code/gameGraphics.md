# gameGraphics.py

Draws everything the player sees: the map, its province colours (the map modes), nation borders and names, rails, trains, ships, unit counters, routes, battle badges, bombardment lines, the top strip (date, speed, AP and IP, morale, confidence), the side panel on the right (a selected task force, train, unit or province), and every window over the map. It also turns screen clicks into what was clicked (units, trains, ships, ports, panel buttons).

There is one `Graphics` object, `game.graphics`. It owns every window (logistics, industry, politics, people, event, HQ, battle panel, war, diplomacy, economy, junta, state, port, ship designs, naval battle, save menu, message bar, unit creation), and they reach the game through it.

Coordinates: the map's world coordinates come from `provinces.geojson`, with y pointing up. The camera has an origin (the world point at the screen's centre) and a scale (pixels per world unit). Screen y points down.

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `NAVY_RIBBON` | `(40, 84, 176)` | Blue of the NAVY ribbon on the counters of naval units (naval HQs, guards, brigades) the player doesn't command, because the navy isn't theirs. |
| `MINISTRY_RIBBONS` | `{"interior": ("INTERIOR", green), "war": ("GOVT", brown)}` | Ribbon word and colour on a player-nation unit that a ministry the player doesn't hold commands (`sim.ministry_of_unit`). An unknown ministry gets GOVT. |
| `Graphics.SHIP_ROUTE` / `SHIP_ROUTE_SELECTED` | light blue / lighter blue | Line colour of a task force's voyage, and of the selected one's. |
| `Graphics.PERSON_LINK_COLOR` | `(236, 200, 96)` | Gold of names that open the People window. |
| `Graphics.ROUTE_DONE` | gold | Stretch of the current step a marching unit has already covered. |
| `Graphics.ROUTE_LEFT` | green | Rest of a marching unit's route. |
| `Graphics.ROUTE_SELECTED` | light green | Route of the selected unit. |
| `Graphics.ROUTE_OUTLINE` | near black | Dark outline under routes, arrows and bombardment lines. |
| `Graphics.BATTLE_COLORS` | phase → colour | Badge frame per battle phase: Fighting red, Shelling orange, Closing in and Marching in yellow, Searching grey. |
| `Graphics.MONTH_NAMES` | Jan..Dec | Month names on the date strip. |
| `Graphics.SPEED_STEPS` | `(1, 2, 3, 5, 24)` | Game hours a second for speed keys 1-5. One pip lights per step the current speed reaches. |
| `Graphics.MAP_MODES` | `political POL`, `terrain TER`, `supply SUP`, `population POP`, `internal INT` | `(key, button label, legend title)` per map mode. To add a mode, add it here and in `_province_mode_color`. |
| `Graphics.UNIT_FILTERS` | `militia`, `others`, `all` | `(key, button label)` of the unit filters: Hide militia, Hide others, Hide all units. |
| Unit size | 24 px when `camera_scale <= 0.35`, else `24 + 44 x min(1, scale / 4)` | Height of a counter (`_get_unit_draw_size`). Counters are 1.4 times as wide as tall. Icons are drawn from 40 px; from 55 px the counter also shows the name. |
| Province labels | only at `camera_scale >= 0.9` | Names are drawn only where they fit inside the province on screen. |
| Zoom bounds | 0.1 to 100 | Clamp on `camera_scale`. |
| UI font | `max(14, min(22, screen_h // 50))` | Size of `ui_font`. |
| Label fonts | 10 to 40 | Clamp of `_label_font` sizes (cached per size). |
| Base map pyramid | halved until 1,500 px wide | Pre-shrunk copies of the 10,000 px base map. `_base_map_level_for_zoom` takes the smallest copy whose pixels per unit are at least 0.6 x the camera scale, so it is upscaled at most about 1.7x. |
| Nation border gap | 1.5 world units | Province shapes are grown and shrunk by this before merging, which closes slivers between them. Holes under 200 square units are skipped. |

## Class Graphics

### Attributes (from `__init__(game, screen, art_path="Art")`)

| Attribute | Meaning |
| --- | --- |
| `game`, `screen`, `art_path` | The `Game`, the pygame surface drawn on, and the art folder (a `Path`). |
| `camera_origin`, `camera_scale` | World point at the screen's centre, and pixels per world unit. |
| `images` | Cache: art path → loaded surface (`load_image`). |
| `base_map_image`, `base_map_world_origin`, `base_map_pixels_per_unit` | The greyed continent image (`Art/baseMap/provincemapbase.png`, multiplied by `theme.OUT_OF_PLAY`), the world point of its top-left corner, and its pixels per world unit. |
| `_base_map_screen_cache`, `_base_map_cache_key` | Base map already cropped and scaled for the current camera. The key is `(origin x, origin y, scale, w, h)`; camera moves reset it to None. |
| `rbar_image` | Right-hand panel art (`Art/UI/RBar1080.png` at 1080 lines or more, else `RBar.png`), or None. |
| `ui_font` | Main UI font. |
| `_unit_portrait_cache`, `_unit_icon_cache`, `_unit_flag_cache` | Scaled portraits (`Art/picture/<name>.jpg`), type icons (`Art/ui/<type>.png`) and flags (`Art/flags/<TAG>.png`), keyed by name and size. None marks a miss. |
| `fog_of_war` | 1 on, 0 off. |
| `player_nation_tag` | `game.nation` at start. |
| `_unit_status_dropdown_open`, `_unit_status_combobox_rect`, `_unit_status_dropdown_rects` | Status combo box on the side panel, shared by units and trains: whether it is open, its rect, and `(rect, status code)` per item. |
| `_unit_target_size_input_rect`, `_unit_target_size_input_active`, `_unit_target_size_input_text` | Target-size text box: its rect, whether it has focus, and the typed text. |
| `_unit_screen_rects`, `_unit_draw_order`, `_unit_stack_hitboxes` | Rebuilt each frame: unit id → counter rect, ids in drawing order (bottom first), and `(rect, [ids])` per province stack. Used for clicks. |
| `_train_screen_rects`, `_train_draw_order` | The same for trains, keyed by train id as a string. |
| `_ship_screen_rects`, `_port_screen_rects` | Task force id → marker rect; port province id → anchor rect. |
| `_province_create_unit_button_rect`, `_province_logistics_hub_checkbox_rect`, `_province_target_suply_minus_rect` / `_plus_rect`, `_province_target_ammo_minus_rect` / `_plus_rect`, `_people_button_rect`, `_train_automatic_button_rect` | Side-panel buttons drawn this frame (None when not shown). `_province_create_logistics_button_rect` is read by `is_province_create_logistics_panel_point` but only set elsewhere. |
| `show_debug_connections` | F3: draw lines between neighbouring provinces. |
| `_paper_texture`, `_steel_panel` | Paper grain over the map, and the steel side-panel background. |
| `_nation_border_key`, `_nation_border_rings` | Key `(id, owner, water)` per province, and the merged border and coast outlines in world coordinates. |
| `_label_fonts` | Cache: size → font. |
| `panel_width` | 304 px: width of the side panel on the right. |
| `map_mode` | Current mode key (see `MAP_MODES`). |
| `_map_mode_button_rects`, `unit_filters`, `_unit_filter_button_rects` | Mode buttons `(rect, key)`; the set of active unit filters; filter buttons `(rect, key)`. |
| `logistics_window` ... `unit_creation_window` | The windows (see the list above). |
| `_person_links` | `(rect, person id)` of every gold name drawn this frame, reset at the start of `draw`. |
| Set later | `_map_cache`, `_map_cache_key_value` (the whole map layer); `_fog_cache`, `_fog_cache_key` (province id → lit); `_naval_sight_cache`; `_top_bar_panels` (steel panels by size); `points_hud_rect`; `_unit_filter_bar_rect`; `_max_population`; `_base_map_levels`. |

### Methods

Fog of war and sides:
- **`_get_player_nation_tag()`**: `game.nation`, or None.
- **`_get_root_nation_tag(tag)`**: Follows `nation.parent` up to the top nation, so a state answers with its country. Guards against loops.
- **`_is_player_side_nation(tag)`**: True when the tag's root is the player's root.
- **`_province_is_player_controlled(province)`**: The controller or owner is on the player's side.
- **`_province_has_player_side_unit(province)`**: One of our units stands there.
- **`_province_is_visible_under_fog(province)`**: Lit when fog is off; when the province is ours or holds our unit; when our ships light it (`navy.lit_by`); or when a neighbour is ours or holds our unit.
- **`_is_unit_visible_to_player(unit)`**: Ours; spotted by one of our units (`unit.spoted_by`); or seen by our task forces (`navy.units_seen_by`).
- **`_shade_color(color, factor)`** (static): Multiplies each channel, clamped to 0-255.

Loading:
- **`_load_ui_assets()`**: Loads `rbar_image`.
- **`_load_base_map()`**: Loads and greys the base map, with diagnostic prints.
- **`_base_map_level_for_zoom()`**: Builds the pyramid once, then picks a level (see Values). Rescaling the full image on every pan used to be the main cost.
- **`_draw_base_map()`**: Crops the visible part of the chosen level, scales it to the screen and caches the result per camera.
- **`load_image(path)`**: Loads from the art folder and caches; returns None when missing.

Camera:
- **`reset_camera()`**: Fits the whole map (`map.get_bbox()`).
- **`_set_camera_from_bbox(bbox)`**: Scale to fit at 85% padding, centred on the box.
- **`pan_to_province(id)`**: Keeps the zoom and centres the province in the map area left of the panel.
- **`center_on_province_id(id)`**: Zooms to the province's box (or resets when it is unknown).
- **`fit_playable_area()`**: Fits every land province at 90% into the area left of the panel. This is the zoomed-out start.
- **`move(dx, dy)`**: Pans in world units.
- **`zoom(factor)`**: Multiplies the scale and clamps it.
- **`world_to_screen(x, y)`** / **`screen_to_world(sx, sy)`**: The camera transform and its inverse (y flipped).

Geometry and colours:
- **`_calculate_centroid(polygon)`**: Average of the vertices.
- **`_parse_rgb_color(value)`**: Parses `"(r, g, b)"` strings, as `nations.json` stores colours.
- **`_get_province_color(province)`**: The controller's colour, else the owner's, else grey.
- **`_get_province_center(province)`**: `map.get_province_center`, else `(0, 0)`.
- **`draw_nearby_connections(color, width)`**: Debug lines between neighbours. It warns when nothing is drawn.
- **`draw_rails(color, width)`**: Each rail's points (province ids) joined centre to centre, as a cream line on a dark underlay with stop dots.
- **`_get_unit_color(unit)`** / **`_get_train_color(train)`**: The nation's colour (grey fallback).

Trains:
- **`_draw_single_train(train, cx, cy, size)`**: A dark badge 1.3 times as wide as tall, with a nation-coloured stripe and a locomotive glyph; a gold outline when selected. Registers the click rect.
- **`draw_trains()`**: Every train we can see (under fog, others' trains only in lit provinces). A train sits left of a unit stack in the same province, and several trains stack downward.
- **`get_train_at_point(wx, wy)`**: The topmost train under the point.

Ships:
- **`_navy()`**: `sim.navy`, or None.
- **`_ship_anchor(province_id)`**: Where a province's ships are drawn. At sea, the centre. In a port, 45% of the way toward the lowest-numbered neighbouring water province, which keeps the army's counters clear.
- **`_player_roots()`**: `{player's root tag}`.
- **`_naval_sight()`**: `(provinces our ships light, land unit ids they see, provinces holding our ships, enemy task force ids we have spotted)`. Cached per simulation tick.
- **`_ship_visible(ship)`**: Ours always. Theirs at sea only when their task force is spotted; in port, when the port is lit.
- **`_tf_visible(tf)`**: The same for a task force; empty ones are never visible.
- **`draw_ships()`**: An anchor marker per port with ships, and a hull marker per visible task force at sea (several in one province stack downward). Then the sea-battle badges.
- **`_draw_sea_battles(navy, size)`**: A red badge with crossed guns beside each sea battle we can see.
- **`get_sea_battle_at_point(wx, wy)`**: Id of the battle whose badge is under the point.
- **`_draw_port_marker(port, ships, anchor, size, font)`**: An anchor on a dark tile, striped in the colour of who holds the port, with the ship count (a red badge when foreign ships are in).
- **`_draw_tf_marker(navy, tf, cx, cy, size, selected, font)`**: A hull and funnel in the nation's colour with the ship count. The selected one also shows its name and mission.
- **`draw_ship_routes()`**: A blue line through our task forces' water provinces with the arrival time.
- **`get_ship_at_point(wx, wy, after=None)`**: The task force at sea under the point. With `after` (the selected one) it cycles to the next one there.
- **`get_port_at_point(wx, wy)`**: The port whose anchor is under the point.
- **`_draw_tf_panel(tf, x, y, w, blit_fitted_text)`**: The side panel for a task force:
  - Always: name, mission, nation, where it is, status, commander (a link), speed and draft, and the hours left on a foreign or neutral port visit.
  - For ours: what it watches, its spotting against the size of the water, and its coal range.
  - In a battle: the side's intent. Otherwise, for a surface force, what it hunts or patrols.
  - For a cargo force: its cargo, then its order, cargo mode or automatic state.
  - For a bombard force: its target, stance, range, the shore guns against it, and its shells.
  - Then the route, or the hint to right-click, and each ship's hull, armament, crew, coal and food.

People links:
- **`_draw_person_link(label, person_id, name, x, y, max_w)`**: Draws `label` and then the name in gold, underlined under the mouse, and records it in `_person_links`.
- **`handle_person_link_click(sx, sy)`**: Opens the People window on the clicked person.

Unit counters:
- **`_get_unit_screen_position(unit)`**: Screen centre of the unit's province.
- **`_get_unit_draw_size()`**: See Values.
- **`_get_unit_type_key(unit)`**: The type number to an art key: 1 infantry, 2 cav, 3 arty, 4 logi, 5 hq, 6 militia, 7 engineer, 8 mountaineer. A non-numeric type, or a missing one, falls back to the type or name text.
- **`_get_unit_icon(unit, size)`**: `Art/ui/<key>.png` (or `.jpg`, the base key, `unit.png`, `default_unit.png`), scaled and cached.
- **`_get_unit_flag(unit, w, h)`**: `Art/flags/<TAG>.png`, or the root nation's flag.
- **`_get_scaled_surface_to_fit(surface, w, h)`**: Keeps the aspect ratio. It falls back from smoothscale to scale for palette images.
- **`_get_unit_stat_line(unit)`**: `"attack|defense"`.
- **`_get_unit_status_text(unit)`**: `unit.return_status()`, else the raw status.
- **`_get_status_label(code)`** (static): The side panel's status names. 8 reads "Disorganized" here (the units doc calls it Broken), 14 and 15 have no label and show "Status N", and 16 is unused.
- **`_get_train_status_label(code)`** (static): 0 Idle, 1 Moving, 2 Stopped, 3 Loading, 4 Unloading, 5 Maintenance, 6 Damaged, 7 Disabled, 8 Loading/Unloading Troops.
- **`_get_unit_status_options(unit)`** / **`_get_train_status_options(train)`**: `(code, label, is current)` for each status `possible_status()` (or `return_possible_status()`) allows.
- **`can_edit_train_status(train)`**: The train is ours.
- **`_draw_train_status_panel(train, x, y, w)`**: The "Train Status" combo box. Returns the y below it.
- Target-size input:
  - **`begin_unit_target_size_input(unit)`**: Gives the box focus, filled with the current target.
  - **`end_unit_target_size_input()`**: Takes focus away.
  - **`append_unit_target_size_digit(d)`**: Adds a digit (9 at most).
  - **`backspace_unit_target_size_input()`**: Removes the last character.
  - **`commit_unit_target_size_input(unit)`**: Applies the value through `unit.set_target_size` and returns `(ok, message)`. It must be a positive number, can shrink the target only while the unit is in Reserve (status 0), and works only at home.
- **`get_unit_by_id(id)`** / **`_find_unit_by_id(id)`**: Searches every army.
- **`can_edit_unit_status(unit)`**: The player commands it.
- **`get_unit_status_option_at_point`**, **`is_unit_status_panel_point`**, **`is_unit_target_size_panel_point`**, **`toggle_unit_status_dropdown`**, **`is_unit_target_size_input_active`**: Hit tests and state for those controls.
- **`can_create_unit_in_selected_province(province, obj)`**: Ours, with recruits left.
- **`can_toggle_logistic_hub_in_selected_province(province, obj)`**: Ours.
- **`is_province_create_unit_panel_point`**, **`is_train_automatic_button_point`**, **`is_province_create_logistics_panel_point`**, **`is_province_logistics_hub_checkbox_point`**, **`is_province_target_suply_minus_point`** / **`_plus_point`**, **`is_province_target_ammo_minus_point`** / **`_plus_point`**: Hit tests for the side-panel buttons.
- **`_draw_unit_status_panel(unit, x, y, w, screen_h)`**: The unit status combo box.
- **`_draw_unit_target_size_panel(unit, x, y, w)`**: The target-size box at home, or the line "unit can't change it's size because its not at home," elsewhere.
- **`_counter_size(unit_size)`** (static): `(1.4 x size, size)`.
- **`_draw_single_unit(unit, cx, cy, size, draw_icon, show_stats, font)`**: One counter, built up as:
  - a drop shadow and a body in the nation's colour;
  - the military symbol (`theme.draw_unit_symbol`);
  - the flag (from 30 px);
  - a red corner when out of supply;
  - gold crossed swords in battle;
  - a NAVY, INTERIOR or GOVT ribbon (see Values);
  - the organization bar along the bottom (`theme.strength_color`);
  - the soldiers (from 34 px) and the name (with `show_stats`);
  - a gold outline when selected, or a pale blue one in a multi-selection.
- **`_draw_navy_ribbon(rect, h, text="NAVY", color=NAVY_RIBBON)`**: A diagonal ribbon with its word across the top-right corner.
- **`_fit_text_with_font(font, text, w)`** (static) / **`_fit_text(text, w)`**: Trim with an ellipsis.
- **`draw_units()`**: Groups visible, unfiltered units by province and stacks them diagonally (offset size / 8), in id order with the selected one on top. Records the stack hitboxes.
- **`_province_screen_center(id)`**: Screen centre of a province.
- **`draw_unit_routes()`**: For each of our moving units (`sim.moviment_list`, `sim.route_info`), an outlined green line with the done part in gold, a dot and an arrowhead. The selected unit's arrow is labelled "arrives in N h" (with mobilizing hours first).
- **`_draw_arrowhead(start, end, color, width)`**: A filled arrowhead with an outline.
- **`draw_battle_markers()`**: For each battle with a visible unit, a red arrow from each unit still approaching from another province, and a badge with the phase and its detail (`combat.battle_phase`) above the province.
- **`draw_bombardments()`**: A dashed orange line with a burst from visible guns (`combat.bombardments`) and from bombarding task forces that have stopped, to their target.
- **`get_unit_at_point(wx, wy)`**: The top unit of the stack under the point, else the topmost counter.
- **`get_next_visible_unit_in_province(unit_id)`**: The next visible unit in the same province by id. A click on a stack cycles through it this way.
- **`player_commands(unit)`**: `sim.player_commands(unit)`, or our side when there is no simulation.
- **`get_units_in_screen_rect(rect)`**: Units the player commands whose counters meet the drag box.
- **`_unit_leader_name(unit)`**: "Title Name Family", or "none".
- **`close_people_overlay()`** / **`scroll_people_overlay(delta)`**: Kept for old handlers; they do nothing.
- **`handle_people_ui_click(sx, sy)`**: The province panel's People button opens the People window on that province.
- **`_get_unit_portrait(unit, size=85)`**: `Art/picture/<unit name>.jpg`, square.

Top strip:
- **`_draw_top_bar(year, month, day, hour, speed, paused, map_right)`**: A steel strip at the top right of the map with the date, five speed pips (green up to the current speed) and PAUSED. Then the points.
- **`_draw_points_hud(date_rect)`**: Just left of the date: "AP x/AP_MAX   IP n (+d/day)" (the daily IP includes lobbying a party leader), then morale, confidence and promotion. Moves under the date if it would meet the Save/Load buttons.
- **`_score_color(v)`** (static): Green from 60, yellow from 35, else red.
- **`_morale_confidence_segments(sim)`**: "Morale N" (the nation's). While a government sets goals, also "Confidence N +/-" (the trend past ±0.5) and "Promotion a/b".
- **`_confidence_tooltip_lines(sim)`** / **`_draw_confidence_tooltip(sim)`**: The tooltip when the mouse is over the strip, explaining the confidence, the promotion points, the opinion effect and the thresholds (see `warGoals.md`).

The side panel:
- **`_draw_ui_overlay()`**: The steel panel on the right, titled with the player's nation. It then shows the first of these that is selected:
  1. A task force (`_draw_tf_panel`).
  2. A train: id, nation, province, status, health, speed, supply, ammo, level, loaded units, next stop. For ours, the Automatic ON/OFF button (on: the logistics AI may use it; off: only the player's orders move it) and the status box.
  3. A unit:
     - Portrait and name.
     - Id and the rank it needs (`sim.required_rank`), and the leader (a link).
     - Nation, province and home.
     - Soldiers, with the unarmed men for armed types (`combat.ARMED_TYPES`), and the target size.
     - Status and pace (`unitSpeed.step_hours`).
     - Morale, organization, supply (with an out-of-supply note), ammo, fuel and their rates.
     - Losses, with the battle or bombardment it is in, or that it has guns.
     - Vehicles, horse wagons and logistic value.
     - For a supply column, who it works for (right-click a unit to assign it); else how many columns work for it.
     - The status box and target-size box for units the player commands.
  4. A province:
     - Picture placeholder and name.
     - Owner, controller, terrain and neighbours.
     - Population and recruits.
     - Soldiers, buildings, units here and from here.
     - Supply, food and fuel, and ammo.
     - Target supply and target ammo rows with - and + (when ours).
     - The Logistics Hub checkbox, and the Create Unit and People buttons.

Map layers:
- **`_province_owner_tag(province)`**: The tag used for borders (the controller).
- **`_ensure_paper_texture()`**: The paper grain at screen size.
- **`_rebuild_nation_borders_if_needed()`**: Merges land provinces by controller with shapely (`unary_union`), keeping the outlines between nations and the coast. Rebuilt only when control or water changes.
- **`_label_font(size)`**: A cached font.
- **`_map_cache_key()`**: Camera, screen size, selected province, tick, fog, map mode and every unit's location. The map layer is redrawn only when this changes.
- **`_draw_map()`**: Draws the background, base map and layers into an off-screen surface (by swapping `self.screen`) and caches it.
- **`_draw_map_layers()`**:
  - Each province is filled in its mode colour and given an outline; water is `theme.SEA`, and fogged land goes through `theme.fogged`. Fog is cached per tick and unit positions, not per camera.
  - Then the paper grain (multiplied), the nation borders (3 px past scale 1.2, else 2), the gold outline of the selected province, the hub diamonds in supply mode, and the labels.
- **`_draw_province_labels(jobs)`**: Names with a halo, only where they fit, a little below the centre when units are there.
- **`_provinces_with_units()`**: Province ids where a visible unit stands.

Map modes:
- **`set_map_mode(mode)`** / **`cycle_map_mode()`** (Tab).
- **`_province_mode_color(province, visible)`**:
  - Terrain: `theme.TERRAIN_COLORS`.
  - Supply: only our provinces, by `suply` against `maxsuply` (`theme.supply_color`).
  - Population: square root of the share of the most populous province, so Buenos Aires doesn't flatten the rest.
  - Internal: `_internal_color`.
  - Political: the nation's colour, muted (`theme.map_land_color`).
- **`_party_color(party_id)`**: The party's colour, or None.
- **`_family_color(family, party_id)`**: Each family gets a hue in golden-ratio steps over the sorted family names, with saturation and value varied in threes, then mixed 25% toward its party's colour.
- **`_family_index()`**: Family name → index over the lords of every state of fiefs.
- **`_internal_fief(province_obj)`**: `(state tag, fief, lord)`, or `(tag, None, governor)` for the state's capital, or None outside the states of fiefs.
- **`_internal_color(province_obj)`**: A vacant fief is grey, the capital the governor's party lightened, a fief its family's colour; elsewhere the colour of the party in `political_control`.
- **`_internal_party_rows()`**: Up to 6 legend rows, "Party (provinces)", for land outside the states of fiefs.
- **`_internal_legend()`**: For a family player: the families (theirs first, up to 8, "- yours"), "and N more families", the state government, vacant, then the parties elsewhere. For anyone else: the parties first, then the state's 4 biggest families.
- **`_draw_logistics_hub_markers()`**: Supply mode: an ochre diamond to the lower left of every logistics hub.
- **`_map_mode_legend()`**: Legend rows for the current mode. Supply: empty, below storage, at storage, over storage (spoiling), not yours, and the diamond for a hub.
- **`_draw_map_mode_bar()`**: Mode buttons at the bottom right of the map (46 x 26 px, the active one gold), with the legend box above.

Unit filters:
- **`toggle_unit_filter(key)`**: Switches a filter on or off.
- **`_unit_hidden_by_filter(unit)`**: "all" hides everything, "militia" hides type key militia, "others" hides what the player doesn't command.
- **`_draw_unit_filter_bar()`**: The filter buttons left of the mode bar (a lit button means hidden). Records `_unit_filter_bar_rect` for the message bar.
- **`handle_map_mode_click(sx, sy)`**: A click on a mode or filter button. Returns True when it used the click.

Frame:
- **`draw(debug_draw_connections=None)`**: One frame, in this order:
  1. The map (cached), debug connections, rails, trains, ships, ship routes, units, unit routes, bombardments, battle badges.
  2. The mode and filter bars with the message bar left of them, or none of them while a big window covers the map.
  3. The battle panel, every window's open button and the windows, the port and naval battle windows.
  4. The UI overlay (top strip and side panel), the unit creation window, events, then the save menu (over a waiting event, so the player may load instead) and the debug console.
  5. The blue drag-selection box, and `pygame.display.flip()`.
