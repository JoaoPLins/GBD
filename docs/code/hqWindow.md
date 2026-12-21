# hqWindow.py

The HQ window (H; also the "HQ (H)" button beside People). It has four tabs:

- **Order of Battle** (`oob`): the chain of command as a tree, and a card for the selected unit. The card covers its commander and officers, moving it, new HQs, demobilizing, split and merge, and its equipment.
- **Officers**: every army officer by rank (cadets last), a pie of officers against soldiers, and a card to act on the officer clicked. Commissioning civilians is also here.
- **Buildings**: army bases, forts and airbases, and who commands each.
- **Coup**: open only while the player lacks the War ministry, or once a coup is on. It covers approaching commanders, the goal and objectives, the strike and the street fight.

`HQWindow` extends `logisticsWindow.LogisticsWindow` for the panel, list, button, scroll and person-link drawing. The window holds no game state: every action calls the simulation (mostly the mixins in `commandRights.py`, `simulation.py`, `troopMoves.py`, `coups.py` and `coupStrike.py`) and shows the returned (ok, text).

## Values

| Name | Value | Meaning |
|---|---|---|
| `UNIT_TYPE_NAMES` | dict(UNIT_TYPES) | Unit type → name (from unitCreationWindow). |
| `SELECTED_ROW`, `TARGET_ROW` | colours | The selected tree row; the row a "Move under" would attach to. |
| `ACTION_ACCENT`, `MOVE_ACCENT`, `TAB_ACCENT`, `TAB_ON` | colours | Button accents. |
| `TABS` | oob, officers, buildings, coup | Tab keys and labels. |
| `SOLDIER_COLOR`, `OFFICER_COLOR` | colours | The officers-vs-soldiers pie. |
| `EQUIPMENT_ROWS` | 5 | Weapon rows shown in the equipment table. |

It imports the following from other modules:

- **simulation**: `COMMAND_CHANGE_AP`, `COMMISSION_IP`, `COMMISSION_OPINION`, `OFFICER_MEN`, `RANKS_RISE_IP`.
- **ranks**: `RANK_FOR_MEN`, `RANKS`, `rank_name`, `rank_short`.
- **combat**: `preferred_weapon`, `weapon_kind`, `weapons_needed`.

## class HQWindow(LogisticsWindow)

| Attribute | Meaning |
|---|---|
| `selected_id` | The unit picked in the tree. |
| `picking_parent` | "Move under...": the next tree click picks the new parent. |
| `choosing_commander` | The card shows the commander candidates. |
| `message` | (ok, text) of the last OOB change. |
| `tab` | The current tab key. |
| `adding_officer` | The unit's officer list shows the staff that can be posted. |
| `officer_id`, `officer_message` | Officers tab selection and result. |
| `commissioning` | The officer list shows civilians who can be commissioned. |
| `building_key`, `building_message` | Buildings tab: (province id, building id) and result. |
| `coup_pick`, `coup_message`, `coup_filter` | Coup tab: the candidate picked, the result, and the list filter ("all", "army" or "navy"). |
| `coup_unit_pick` | During the strike: our unit in the capital that was picked. |
| `open_button_rect`, `rect` | Screen rects. |
| `_buttons`, `_scroll_areas` | Per-frame hit lists (from LogisticsWindow). |

### Lookups

- **`simulation()`**, **`player()`**, **`_person(id)`**: the simulation, the player, and person lookup.
- **`_name(person)`**: the title and name.
- **`_province_name(id)`**: the province name.
- **`close()`**: also cancels picking.

What the player knows about someone (`politics.view_*`):

- **`_fac(person)`**: (label, colour): the faction if known, else the party ("<party>, unaligned"), else "?".
- **`_army(person)`**, **`_army_key(person)`**: army skill as the player sees it. An own officer always shows rough skill (service records).
- **`_view(person, value, what)`**: any value as the player sees it.
- **`_op(person)`**: (their opinion of the player as text, value for colouring).
- **`_personality(person)`**: the personality, or "temper unknown".

### OOB actions

- **`click_unit(unit_id)`**: while picking a parent, `sim.attach_unit(selected, unit_id, by=player)`. Otherwise it selects the unit.
- **`start_move()`**, **`detach()`**: "Move under..." toggles picking a parent. Detach calls `attach_unit(selected, None)`.
- **`appoint(person_id)`**: `sim.appoint_commander`.
- **`promote(person_id)`**: `sim.promote`.
- **`relieve()`**: `sim.relieve_commander`.
- **`demobilize(hq_id)`**: `sim.demobilize`.
- **`toggle_commander_list()`**: shows the candidates.
- **`new_hq(parent_id)`**: `sim.create_hq(parent, by)` (1 AP, 50 recruits). Selects the new HQ.
- **`split(unit_id, share)`**: `sim.split_unit` with ½ or ⅓ (troopMoves.py).
- **`merge(unit_id, other_id)`**: `sim.merge_units`.
- **`choose_weapon(unit_id, equipment_id)`**: `combat.choose_weapon` (Use).
- **`send_weapons(unit_id, key)`**: the planner's `order_weapons` (Send: a weapon id, or the best rifles or guns).
- **`toggle_add_officer()`**, **`add_officer(person_id)`**, **`raise_from_ranks()`**, **`remove_officer(person_id)`**: the unit's officers: post one from the staff, raise one from the ranks (`RANKS_RISE_IP`), remove one.

### Equipment

- **`_planner(unit)`**: the logistics manager that plans for the unit's nation (a state uses its parent's, `defers_to_root`).
- **`equipment_rows(unit)`**: [(EquipmentType, kind, carried, here, in our stores, chosen)]. These are the weapons it carries, plus weapons of the kinds it needs that our stores hold. Sorted chosen first, then carried, then best.
- **`equipment_summary(unit)`**: lines like "Rifles: N of M men armed (K unarmed), X on the way / waiting for a column; chosen: …", "Guns: …", and "Ammo: a of b".
- **`_draw_equipment(area, y, unit)`**: the summary and a table (type, damage, carried, here, in our stores) with Use and Send buttons.

### OOB drawing

- **`_draw_tree(area, rows)`**: the indented tree from `sim.oob_tree(tag)`. The selected row and the move target are highlighted.
- **`_draw_unit(area, unit)`**: the unit card.
  - **Facts**: its type, men and location; men commanded and the rank needed (`command_men`, `required_rank`); leadership and officers; whom it answers to; the units under it.
  - **Commander**: party, faction, army skill, loyalty and opinion of the player; an under-ranked warning; who appointed them; a promote button.
  - **Buttons**: Change commander, Relieve (cost `dismissal_cost`), Move under..., Detach, New HQ under this one, Demobilize (`can_demobilize`), Split in half / Split off a third (`can_split`), Merge in, and Equipment.
  - Each button is enabled by command rights (`player_commands`, `command_refusal`, `under_player_command`).
- **`_draw_candidates(area, unit)`**: `commander_candidates(unit, include_player=True)` with Appoint, and Promote for those under the rank needed.
- **`_draw_unit_officers(area, unit)`**: the unit's officers (Remove), and posting from the staff or raising from the ranks (`officer_cap`, `can_raise_from_ranks`).

### Officers tab

- **`officer_rows()`**: [(rank or None for the academy, [people])] of the player's army: type 1, of the player's nation tags (and party, for a rising), not naval. Senior ranks first; the player first within a rank.
- **`posting(person)`**: "Academy", "Commands <unit>", "Commands <building>, <province>", "Main HQ staff", "Officer, <unit>" or "No posting".
- **`select_officer(id)`**, **`show_in_people(id)`**, **`go_to_unit(unit_id)`**: navigation.
- **`officer_action(action, person)`**: `politics.do_action` (talk, approach, convert, recruit).
- **`promote_officer(id)`**: `sim.promote`.
- **`_draw_officer_list`**, **`_draw_officer_summary`** (the pie and counts per rank), **`_draw_officer_card`**, **`_draw_officers_tab`**, **`_draw_ranks`** (each rank and what it may command): drawing.
- **`toggle_commissioning()`**, **`commission(person_id)`**: `sim.commission` makes a jobless person a Lieutenant for `COMMISSION_IP`; the officer corps resents it (`COMMISSION_OPINION`).
- **`_draw_commission_list(area)`**: people for whom `can_commission` holds.

### Buildings tab

- **`select_building(province_id, building_id)`**: picks a building.
- **`appoint_to_building(person_id)`**: `sim.appoint_building_commander`.
- **`relieve_building()`**: `sim.relieve_building_commander`.
- **`promote_for_building(person_id)`**: `sim.promote`.
- **`_draw_buildings_tab`**, **`_draw_building_list`**, **`_draw_building_card`**: drawing, from `military_buildings`, `building_rank` and `building_candidates`.

### Coup tab

- **`coup_open()`**: the tab is usable when a coup state exists or the player lacks War.
- **`coup_approach(person_id, promise)`**: `sim.approach_conspirator` (1 AP; promise None, "promotion" or "ministry").
- **`coup_goal(goal)`**: `sim.set_coup_goal`.
- **`coup_objective(key)`**: `sim.toggle_coup_objective`.
- **`coup_fire()`**: `sim.fire_coup`.
- **`coup_give_up()`**: `sim.give_up_plot`.
- **`coup_send(unit_id, site_name)`**: `sim.assign_coup_unit` sends a unit against a place in the capital, or to hold one.
- **`_draw_coup_street_list(list_rect)`**, **`_draw_coup_street_card(card_rect, plan, held)`**: during the strike, our units in the capital and the places (guard, held, our expected share), from `coup_street_units`, `coup_street_plan` and `coup_sites`.
- **`_draw_coup_tab(inner)`**: drawing.
  - **The candidates**: filtered all/army/navy, with `coup_join_chance`, `follow_chance` and `coup_ship_odds`.
  - **The plot**: goal, objectives, exposure, and give up.
  - **The expected result**: men sure and expected (`coup_forces`, `coup_candidate_men`), expected points (`coup_points`, `coup_capital_odds`, `coup_odds_summary`), and the Strike button (`coup_fire_refusal`, `COUP_AP`).

### Frame

- **`draw_open_button()`**: the "HQ (H)" strip button.
- **`draw()`**: dims the map, draws the panel, title, tabs (Coup disabled unless `coup_open`), AP/IP hint and Close, then the tab. The OOB tab is the tree (56% width) and the unit card.
- **`set_tab(key)`**: also cancels picking a parent.
