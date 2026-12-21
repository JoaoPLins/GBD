# simulation.py

The heart of the game. It holds two classes:

- **`Simulation`**: the background thread that plays the game hour by hour. It owns every manager (people, politics, events, combat, morale, prisons, incursions, diplomacy, navy, economy, the nation AIs, the logistics managers) and runs:
  - time, movement, spotting and each unit's and train's hourly life;
  - the order of battle, officers, ranks, commanders and HQ commanders;
  - military buildings, commissions, the Home Army, demobilization and command rights;
  - civil-war risings and pathfinding.

  It is the class every `*Mixin` module is mixed into: troopMoves, commandRights, commanderSchemes, commanderInitiative, commanderGraft, coups, coupStrike, junta, aiCoups, statePolitics, borderWar, fiefRivalry, stateCrisis, stateNavy, warGoals, aiDemobilize. Their methods are documented in their own files.
- **`logisticsManager`**: one per nation on the map. It turns supply and ammo requests into orders for trains, supply columns (logistics units, type 4) and, through `ShipLogisticsMixin`, cargo task forces. It runs those orders every hour. Weapons orders come from `EquipmentLogisticsMixin`.

Threading: `Simulation` is a `threading.Thread`. A whole tick runs under `_state_lock` (an `RLock`), so the UI never sees half an hour. Other threads take `sim.state_lock` to read or change state.

Calendar: every month has 30 days. On the day after the 30th the monthly ticks run and the month turns.

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `COMMAND_CHANGE_AP` | 1 | Action points to appoint or relieve a commander (a unit's or a building's). |
| `APPOINTED_OPINION` | 10 | "Gave me a command" (or a commission) opinion of the appointee toward the appointer, 12 months (24 for a commission). |
| `RELIEVED_OPINION` | -20 | "Relieved me of command", 12 months. |
| `OFFICER_MEN` | 100 | Men per officer post in a unit. The cap is `round(soldiers / 100)`, at least 1, so 599 men get 6. |
| `HQ_OFFICER_MEN` | 200 | Men commanded per officer post in an HQ. |
| `OFFICER_INFLUENCE` | 1 | A commander gains (and loses) 1 influence per officer posted under them. |
| `OFFICER_OPINION` | 5 | "My commander": an officer's opinion of their commander, 12 months. |
| `OFFICER_REQUEST_CHANCE` | 0.5 | Monthly chance that a commander short of officers asks the Main HQ staff for one. |
| `HOME_ARMY_HQ_NAME` | "Home Army HQ" | The HQ every militia is put under (it answers to the Interior). |
| `MILITARY_BUILDING_TYPES` | (5, 6, 9) | Buildings with a commander: army base (quarters), airbase, fort. |
| `BUILDING_COMMAND_SHARE` | 2 | A building's capacity counts half: quarters for 1,000 need the rank of a 500-man command (at least 100). |
| `COMMISSION_IP` | 20 | Influence to commission a jobless civilian as a lieutenant. |
| `TARGET_STEPS` | supply 500, ammo 1,000 | One - or + on a province's target. (The comment above it speaks of AP and IP costs; the code charges nothing.) |
| `COMMISSION_OPINION` | -15 | "Bought his commission": every officer of the nation toward the new one, 24 months. |
| `RANKS_RISE_IP` | 10 | Influence for the player to raise a sergeant to lieutenant. |
| `RANKS_RISE_OPINION` | -5 | "Rose from the ranks": academy officers toward him, 24 months. |
| `RANKS_RISE_GRATITUDE` | 15 | "Raised me from the ranks": him toward whoever raised him, 36 months. |
| `RANKS_RISE_MIN_SOLDIERS` | 50 | A unit needs this many men to spare a veteran. |
| `HQ_ACTION_CHANCE` | 0.5 | Monthly chance that an NPC HQ commander looks over their command. |
| `HQ_DISLIKE` | -15 | An HQ commander wants a subordinate commander out below this opinion (and won't pick anyone they like this little). |
| `HQ_DEFY_LOYALTY` | 30 | Under this loyalty, an HQ commander replaces even the player's appointees. |
| `MEDDLE_OPINION` / `MEDDLE_OFFICER_OPINION` | -10 / -5 | "Meddled with my command": HQ commanders above a unit where the player changed the commander, or an officer, 12 months. |
| `MEDDLE_TRUST` | 40 | An HQ commander who likes the player this much doesn't mind. |
| `UNIT_IP_BASE`, `UNIT_IP_PER_MEN`, `UNIT_IP_TYPE_FACTOR` | 5, 50, {3: 1.5} | Influence to raise a unit: `(5 + target size / 50) x 1.5 for artillery`. |
| `PLAYER_CHARACTERS_JSON` | `QgizFiles/player_characters.json` | The player's character per nation. |
| `RISING_MIN_SOLDIERS` | 100 | Smallest volunteer unit a rebel province raises (volunteers gather until there are this many). |
| `RISING_SUPPLY_DAYS` | 3 | Days of supply a new volunteer unit starts with. |
| `FORAGE_PER_PERSON` | 0.05 | Supply a rebel-held province gives a day per inhabitant, shared by the rebel units in it. |
| `SUPPLY_COLUMN_SIZE` | 200 | Target size of a supply column an AI HQ raises (it starts with up to 100). |
| `SUPPLY_COLUMN_MIN_RECRUITS` | 50 | Recruits a province needs to raise a column. |
| `SUPPLY_COLUMN_UNITS` | 4 | An AI HQ keeps about one column per 4 fighting units (`1 + units // 4`). |
| `SUPPLY_COLUMN_COOLDOWN_DAYS` | 14 | Days between columns raised by one HQ (or one nation, for units under no HQ). |
| `HUNGRY_DAYS` | 2 | Under 2 days of supply a unit is hungry (undersupplied). |
| `RESERVE_RATION_DAYS` | 3 | A unit dips into a province's target stockpile only to keep 3 days of rations. |
| `REBEL_SUPPORT_TO_FLIP` | 60 | At a rising, a province goes over if the party controls it or has 60% support there (and no loyal unit stands in it). |
| `VOLUNTEER_RATE` | 0.003 | Share of the party's supporters in a rebel-held province who volunteer each month. |
| `Simulation.MARCH_HOURS`, `REST_HOURS` | 8, 6 | Used by `route_info` for the arrival estimate. `moveunit` has the same numbers written in. On the 8th hour of a march's count the unit rests instead of moving, so it covers about 7 hours. |
| `COLUMN_WAIT_HOPS` | 2 | A unit within 2 provinces of a hub that a train or ship is bringing supply to waits for it... |
| `COLUMN_WAIT_DAYS` | 2 | ...unless it has under 2 days of supply left. |
| `logisticsManager.AMMO_REQUEST_SHARE` | 0.25 | A unit asks for ammo once it lacks a quarter of a full load (a hoarder at 10%). |
| Mobilization | 72 h from status 0, 12 h from others but 1 and 3 | Set in `pathing`. A unit in status 1 (Deployed) leaves at once. Status 0 is Reserve; the messages call it "quartered". |
| Train step | `round(16 / speed)` hours, 16 when speed ≤ 0 | Hours a train takes per province. |
| Load and unload pace | 1,000 a tick | Supply a train or column moves in an hour. Manual train status 3 or 4 also moves 1,000 an hour. |
| Hand repairs | health under 80 | An idle train under 80 health goes into maintenance (status 5). |
| Rebel HQ | 100 men, 150 logistics, 300 supply | The rising's Main HQ. Volunteer units are cavalry (type 2). |
| Supply request | asks below 2 days, for 3 days | A unit asks when it would hold under 2 days' consumption after today, for enough to hold 3 days. A hoarder asks below 4 days, for 6. |
| Source buffer | `source_surplus_buffer` 3,000 | A train loads only from a province holding more than its target + 3,000. A port that ships pass supply through (a chained gateway) keeps no buffer. |
| Column buffer | `logistics_source_buffer` 0 | Columns may take everything above a hub's target. |
| Column rations | `soldiers x 3 / 2` a day | What a column eats, a day per province plus two spare, loaded on top of the cargo. |
| Factory output (debug) | `8000 x level x production / 100` | `_daily_factory_output` estimate, for the debug print only. |

## Class Simulation

`threading.Thread` and `Saveable`, with every mixin listed above. `SAVE_KIND = "sim"`.

`NOT_SAVED`: the Thread internals, `_state_lock`, `_stop_event`, `_pause_event` (the pause state is saved as `$extra.paused`), the callbacks `on_player_nation_changed` and `debug_sink`, `equipment_types` (static catalog) and `_feud_unit_cache`.

### Attributes (from `__init__(nation_manager, game_map, armies, trains=None, tick_seconds=1.0, speed_multiplier=1.0, equipment_types=None, player_nation="URU")`)

| Attribute | Meaning |
| --- | --- |
| `equipment_types` | `{id: EquipmentType}` from `equipment.csv`. |
| `nation_manager`, `game_map`, `armies`, `trains` | The nations, the map, `{group id: UnitGroup}` and `{train id (str): Train}`. |
| `logistic_man`, `logistic_get` | The logistics managers, and tag → index into that list. |
| `tick_seconds`, `speed_multiplier` | Real seconds an hour takes at speed 1 (at least 0.01), and the speed (0 pauses). |
| `tick_count` | Hours played. |
| `current_hour`, `current_day`, `current_month`, `current_year`, `start_date` | The clock (start 1 January 1904; day 1 to 30). |
| `moviment_list` | `[unit id, next province, ..., destination]` per marching unit. |
| `moviment_time` | `[unit id, hours left on this step]`. |
| `train_moviment_list`, `train_moviment_time` | The same for trains (ids as strings). |
| `combat_list`, `suply_list` | Unused leftovers. |
| `mobilization_queue` | `[unit id, hours left]` for units mobilizing before they march. |
| `player_nation` | The tag the player plays. |
| `player_home` | The player's home province (from their character). |
| `people_manager` | `PeopleManager`, with `nation_languages` (tag → "es", "pt"...) for names. |
| `_people_generated` | Startup seeding done. |
| `wars` | Every `War`, active or over. |
| `on_player_nation_changed` | Set by `Game`: called with the new tag. |
| `debug_sink` | Set by the debug console: called with `(kind, tag, text)`. |
| `politics`, `events`, `guards`, `navy`, `combat`, `morale`, `prisons`, `incursions`, `diplomacy`, `economy`, `nation_ais` | The managers. `guards` are the capital guard units (`guards.py`). |
| `player_start_party` | `(party, faction)` from the player's character, for statePolitics. |
| `demobilizing` | Unit id → status it takes when it reaches home. |
| `path_refusal` | Why the last `pathing` found no route (neutral ground), for the player. |
| `Suply_tick` | True during the 06:00 hour: daily meals, the daily logistics plan. |
| `_last_logistics_planning_day` | Day the planner last ran. |
| `_stop_event`, `_pause_event`, `_state_lock` | Thread controls. |
| Set later | `war_announcements` (the last 40: `(date, war id, title, text)`), `player_messages`, `volunteer_pool` (`(rebel tag, province)` → men gathering), `_nation_column_days`, `_blocked_cache`, `player_war_planner`, `ai_commands_player_army` (debug AIARMY). Each mixin adds its own. |

### Methods

Save and load:
- **`save_key()`**: "sim".
- **`save_extra()`** / **`load_extra(extra, ctx)`**: Save and restore the paused state.
- **`after_load(ctx)`**: A save from before the economy gets a new `EconomyManager`, set up as in a new game.

Startup, in `__init__` order:
1. The player's character, then people.
2. Politics: party support and people; ranks; events; the player's job.
3. The capital guards, the starting order of battle, the Home Army and starter jobs.
4. The navy (crews, then HQ units); the extra armies of `startingOOB.py`; the officer pool; the player's rank.
5. The governments (after the navy, because the Marina names the navy minister); the states of fiefs; every unit's leadership.
6. Logistics, then combat (with a basic load of ammo for everyone), morale, prisons and incursions; diplomacy; the economy; the nation AIs.

Thread and clock:
- **`state_lock`** (property): The `RLock`.
- **`run()`**: The loop. While not paused it plays a tick every `tick_seconds / speed_multiplier` real seconds, holding the lock. When it falls more than one tick behind, it skips ahead rather than playing a burst.
- **`_advance_one_tick()`**: One hour:
  - At midnight, the daily mixin ticks: player posting, HQ staffing, commanders, state politics, the border war, the rivalry, war goals, AI demobilization; on days divisible by 7, `_weekly_hq_logistics`.
  - Past day 30, the monthly ticks: people, lifecycle, politics, diplomacy, ranks, officers, HQ commanders, player posting, provocations, commanders, coups, junta, AI coups, state politics, the border, rivalry, the state crisis, the state navy, events, prisons, incursions, volunteers, the economy. Then the month (and the year) turns.
  - Then the province simulation, politics, morale, diplomacy, incursions and the economy for the day.
  - Every hour: mobilization, stalled orders (`hourly_orders`), movements, trains, the navy and sea moves, the economy's hour, spotting, the coup's hour, leaks, combat, every unit's and train's hour, and logistics (`Autonumous_logi`).
- **`_process_mobilization()`**: Counts mobilizations down; a unit that finishes goes to Moving (3).
- **`set_speed(m)`** / **`get_speed()`**, **`pause()`**, **`resume()`**, **`toggle_pause()`** (True if now paused), **`is_paused()`**, **`stop()`**.
- **`get_state_snapshot()`**: Clock, speed and paused, for the UI.
- **`nation_label(tag)`**: The nation's name.
- **`announce_war(war, text, title="War declared")`**: Keeps the last 40 announcements and adds a player message. It then offers an event with one option ("Understood"), which pauses the game; with no event manager it just pauses.

People:
- **`_get_capital_province_ids()`**: Every nation's capital.
- **`_get_province_owner_tag(id)`**: The province's owner.
- **`create_player_character(json_path=None)`**: Person 1 from `player_characters.json` for the player's nation: name, family, birth, home, party, faction, loyalty, influence, title (and so rank), bio, party loyalty, AP (default 3), IP (default 25), whether they lead their faction, work ethic and skills. Missing fields are rolled or defaulted.
- **`generate_people()`**: 100 people in each capital, then `population // 1000` in each province (0.1%; the docstring says 1%).

Lookups:
- **`_find_unit_by_id(id)`**, **`_find_main_hq_unit_for_nation(tag)`** (a unit named "Main HQ"), **`_find_train_by_id(id)`**, **`get_unit_by_location(province)`**, **`_all_units()`**.
- **`_army_group_for(tag)`**: The nation's `UnitGroup`, made if it has none.
- **`_get_root_nation_tag(tag)`**: Follows `parent` to the top nation.
- **`_same_side(a, b)`**: Same root nation.
- **`_is_water_province(province)`**: Reads `is_water` (bool, number or text) or the "water" terrain.

Movement:
- **`_movement_ticks_for_unit(unit)`**: `unitSpeed.step_hours(unit)`: 16 h for infantry, 10 for cavalry, and so on.
- **`_find_movement_index`**, **`_find_timer_index`**, **`_find_train_movement_index`**, **`_find_train_timer_index`**: Where an id sits in the queues.
- **`_train_movement_ticks_for_train(train)`**: See Values.
- **`route_info(unit_id)`**: `{"path", "progress", "eta", "mobilizing"}` for the map. The estimate adds the mobilization, the rest left, the hours of marching and a 6-hour rest per 8 hours on the road.
- **`_process_movements()`** / **`_process_train_movements()`**: Call `moveunit` or `movetrain` for every queued id.
- **`moveunit(unit_id)`**: One hour of a march:
  - Resting units (4) count to 6 and march on.
  - Marching units (3) count to 8 and then rest.
  - Otherwise the step timer counts down. At zero the unit steps into the next province. A supply column stops instead of entering enemy land.
  - Spotting links to units it leaves behind are dropped.
  - At the end the unit is Deployed (1), and a demobilizing unit takes its peace status.
- **`movetrain(train_id)`**: The same for a train moving (status 1). It stops (0) if the line ahead is enemy-held.
- **`stop_unit(unit_id)`**: Cancels the route, a mobilization, a stalled or lost order, a demobilization and a sea move not yet boarded. A marching or resting unit becomes Deployed. Returns `(stopped, text)`.
- **`pathing(unit_id, destination, avoid_enemy=False, allow_neutral=False)`**:
  - Finds the fewest provinces over land (Dijkstra) and queues the route.
  - Supply columns, and the war AI with `avoid_enemy`, keep out of enemy land.
  - A nation at war marches around neutral land and can't be sent into it (`path_refusal`), unless it is falling back (`allow_neutral`) or already stands on neutral land.
  - Sets Moving at once from Deployed, or a mobilization (see Values). New orders cancel a demobilization.
  - Returns the path, or `[]`.
- **`train_pathing(train_id, destination)`**: A rail-only path around enemy land (`map.find_rail_path`). Sets the train Moving.

Spotting and supply in a unit's hour:
- **`_spot_units_in_province(spotter, province, index)`**: Rolls to spot each other-side unit there at `(spotting + visibility) / 2`%. Index 1 is the same province, 0 a neighbour. Units already spotted improve their spot quality.
- **`spotting(spotter, province)`**: Its own province, then each neighbour.
- **`Unit_spotting()`**: Every unit updates its spotting and rolls.
- **`_get_nearby_province_objects(id)`**, **`_get_richest_supply_province(provinces)`**.
- **`drawable_suply(province, unit)`**: What the unit may take: the stock above the province's target, or, from the reserve, only enough to keep 3 days of rations.
- **`Unit_tick()`** / **`train_tick()`**: Every unit's and train's hour.
- **`unit_simulation(unit_id)`**: One unit's hour:
  - A unit at home short of its target size, in status 2 or 13, takes 100 recruits when the province has more than 100.
  - It works out its consumption (marching or not) and draws supply from its province.
  - With no supply there, it sends wagons to the richest neighbouring province (at 06:00).
  - At 06:00 it eats: militia from local food, rebels by foraging, others from their own supply.
  - A mobilizing unit (11) with supply mobilizes by `10 x infrastructure`.
- **`_feed_from_local_food(unit, province)`**: Militia at home eat the province's food, then what the town spares that day, then the province's supply, then their own.
- **`forages(unit, province)`** / **`_forage(unit, province)`**: A rebel unit in a province its side controls eats from the land (`population x 0.05` a day, shared), and the rest from its supply.

Equipment:
- **`producible_equipment(tag)`**: Equipment the nation or its parent makes and has invented by this year.
- **`set_equipment_production(province, equipment, percent)`**: The share of a military industry spent on it (ammo gets the rest). Refused for what the controller can't make.
- **`equipment_stock(tag)`**: `{id: {"units", "provinces", "total"}}`.
- **`equip_unit_from_province(unit, equipment, count)`**: Hands weapons from the province's stores to a unit there.

Trains:
- **`train_simulation(train_id)`**:
  - A train on an order only wears (`train_usage`, at 06:00).
  - Otherwise, by hand: Loading (3) takes up to 1,000 supply an hour, Unloading (4) gives 1,000.
  - An idle train under 80 health goes to Maintenance (5), which repairs it.

Order of battle:
- **`oob_parent(id)`**, **`oob_children(unit)`**, **`_oob_descendant_ids(unit)`**.
- **`oob_tree(tag)`**: `[(unit, depth)]`, Main HQ first.
- **`attach_unit(unit_id, parent_id, by=None)`**: Moves a unit under another of its nation. The player's command rights are checked (`command_refusal`), and loops are refused. Returns `(ok, text)`.
- **`command_units(hq)`**: The HQ and everything under it.
- **`command_men(unit)`**: Its men and all its subordinates'.
- **`required_rank(unit)`**: `ranks.required_rank(command_men)`.

Commanders and ranks:
- **`_nation_people_tags(tag)`**: `({tag, or the nation a rebel nation broke from}, the rebels' party)`. People keep their nation in a civil war.
- **`player_can_lead(unit)`**: With the War ministry, any army unit of their nation they don't lead (not the navy's).
- **`commander_candidates(unit, include_player=False)`**: Adult army people (type 1) of the side, free, on the Main HQ staff or already officers of this unit. Those with the needed rank come first, then by army skill and loyalty. The player is first when they may lead it.
- **`appoint_rank_limit(by, unit)`** / **`outranked_by(by, person, unit)`**: An appointer may give commands only to lower ranks. There is no limit for nobody, someone with no army rank, or the player holding War.
- **`assign_ranks()`**: A starting rank pyramid per nation (`ranks.pyramid_ranks`); minors have none.
- **`can_command(person, unit)`**: Adult, with the rank the command needs.
- **`dismissal_cost(unit)`**: Influence to remove its commander (`ranks.dismiss_cost`).
- **`promotion(person, by)`** / **`promote(person_id, by=None)`**: One rank up for `ranks.promote_cost`. The promoter can promote only below their own rank. "Promoted me" opinion.
- **`_fit_player_rank()`**: The player holds at least the rank their command needs.
- **`_monthly_ranks()`**: Army cadets of age become lieutenants (not naval cadets); minors lose posts and commands.
- **`_pay_for_command_change(by, ip=0)`**: Charges `COMMAND_CHANGE_AP` and the influence, or says why not.
- **`_naval_unit(unit)`**: The navy's HQs, guards and brigades.
- **`appoint_commander(unit_id, person_id, by=None)`**:
  - Refused for the navy's units, outside the player's command rights, over the player's own command, for someone who isn't a candidate or lacks the rank, or above the rank limit.
  - The appointee may ask to be excused, or report sick (`posting_reluctance`, commanderSchemes).
  - It pays, sends the old commander to the staff (with backlash), posts the new one, and gives the opinions and the meddling resentment. A plotter removed may strike (`commander_removed`).
- **`relieve_commander(unit_id, by=None)`**: Pays the dismissal cost and sends the commander to the staff.
- **`_relieved_to_staff(unit, person)`**: To the Main HQ staff.

Officers:
- **`main_hq_for(tag)`**.
- **`officer_cap(unit)`**: None for a Main HQ (no cap); otherwise see Values.
- **`officers_of(unit)`**, **`_effective_skill(person)`** (army skill).
- **`pick_person(chooser, candidates)`**: Whom someone picks, by work ethic (0-100 as a weight): skill against personal ties. Personal ties are opinion of the chooser, or for an opportunist the candidate's influence x 0.7 + 30 for their own faction. With no chooser, the most skilled.
- **`update_leadership(unit)`**: `0.5 x commander's skill + 0.5 x officers' average skill x how full the posts are`. (The docstring mentions work ethic; the code doesn't use it.)
- **`_detach_person(person)`**: Off any unit or building; the commander loses the officer's influence.
- **`_post_officer(unit, person)`**: Posts them, with the commander's influence and the officer's "My commander" opinion.
- **`can_be_officer(person, unit)`**: An adult army officer of the side, not commanding a unit, not already there, under the cap.
- **`add_officer(unit, person, by=None)`** / **`remove_officer(unit, person, by=None)`**: Post an officer, or send one back to the staff.
- **`officer_pool(tag)`**: The Main HQ staff.
- **`fill_officer_pool()`**: Adult officers with no post join the staff.
- **`_monthly_officers()`**: Commanders short of officers ask the staff (50%) and pick by `pick_person`.
- **`can_raise_from_ranks(unit, by=None)`** / **`raise_from_ranks(unit_id, by=None)`**: A new lieutenant aged 24 to 40, army skill 30-75, from the unit's home, of the province's parties. The unit loses a man, with the opinions in Values. He joins the unit, or the staff if it is full.

HQ commanders (monthly, NPC HQs, 50% each): they fill an empty command, else replace a commander they dislike, else find an officer.
- **`hq_commanders_over(unit)`**: NPC commanders of the HQs above, nearest first, up to the player's own HQ.
- **`_meddled(unit, by, officer=False)`** / **`_meddle_note(angry)`**: The player's change angers those commanders (see Values).
- **`_hq_units()`**: HQs with a living NPC commander.
- **`_monthly_hq_commanders()`**: Leaves alone the player's command and fief militia.
- **`_hq_candidates(unit, by)`**, **`_hq_appoint(hq, leader, unit, person)`**, **`_hq_fill_command`**.
- **`_hq_replace_command`**: The player's appointees are replaced only by a commander under 30 loyalty, which tells the player "defies you" and costs -15 opinion.
- **`_hq_find_officer(hq, leader, under)`**: The unit with the emptiest posts, if the staff can't fill it:
  - free officers when there is no staff;
  - else, by a work-ethic roll, a sergeant raised from the ranks;
  - else a civilian commissioned (a friend for a low work ethic).
- **`_person_name(person)`**.

Supply columns:
- **`logistics_served_ids(column)`**: Its parent unit and everything under it.
- **`assign_logistics_to_unit(column_id, unit_id)`**: Puts the column under the unit.
- **`hungry(unit)`**: Out of supply or under 2 days of it. Columns, HQs and militia at home are never hungry.
- **`_weekly_hq_logistics()`**: Each NPC HQ (and each AI nation for units under no HQ), at most every 14 days, raises a column for its hungriest unit that has none, while it has fewer than `1 + fighting units // 4`. The player's own units are left out.
- **`current_day_number()`**: Days since year 0 on the 30-day calendar.
- **`raise_supply_column(tag, target)`**: From the province with 50 or more recruits nearest the target, hubs first. "<Province> Supply Column N", up to 100 men toward 200, with 3 days of supply. Put under the target.

Military buildings:
- **`military_buildings(tag)`**: `[(province, building)]`.
- **`find_building(province, id)`**.
- **`building_rank(item)`**: See `BUILDING_COMMAND_SHARE`.
- **`building_candidates(province, item)`**: Free or staff officers of the holder.
- **`appoint_building_commander(...)`** / **`relieve_building_commander(...)`**: As for units: AP, the dismissal cost, opinions.
- **`_leave_building(person, to_staff=True)`**.

Commissions:
- **`can_commission(person, by)`**: A jobless adult civilian, not a party leader, of the player's nation, with 20 IP.
- **`commission(person_id, by=None)`**: Makes them a lieutenant on the staff; the officers resent it.

Home Army:
- **`_build_home_army()`**: A Home Army HQ (50 men) per nation with militia, under its Main HQ, with every militia moved under it.
- **`unit_creation_cost(size, type)`**: See Values.

Demobilization:
- **`quarters_capacity(province)`**: Soldiers its buildings can quarter.
- **`can_demobilize(hq)`**: An HQ the player commands, at peace.
- **`demobilize_units(hq)`**: Everything under it. For the Main HQ, also units no HQ commands. Not supply columns, nor empty or homeless units.
- **`demobilize(hq_id)`**: Checks, then calls `stand_down`.
- **`stand_down(hq, units)`**: Per home province:
  - Militia secure it (7), HQs stay Deployed (1).
  - The rest are Quartered (2) while there is room (artillery first, then the biggest), else go to Reserve (0).
  - A commander may keep his men out (`demobilization_balk`).
  - Returns the summary text.
- **`_demobilize_one(unit, status)`**: March home, or take the status at once if already home.
- **`_demobilized_home(unit)`**: Takes the peace status on arrival.

Command rights:
- **`player_commands(unit)`**:
  - Another country's units: never.
  - A sibling nation (a state and its country): only what the player leads in person or what is under it, and fief militia.
  - The navy's units: while the navy is theirs.
  - Otherwise by the ministry the unit answers to, by leading it, or by fief.
- **`_same_country_as_player(unit)`**.
- **`ministry_of_unit(unit)`**: "interior" for militia and the Home Army HQ, else "war".
- **`player_holds_ministry(key)`**: False for a family player (feudal); True where there is no cabinet.
- **`ministry_refusal(key)`**: Why not, or "".

War:
- **`at_war(a, b)`**: Opposite sides of an active war, or a border clash.
- **`blocked_for(tag)`**: Province ids held by enemies, which supply never crosses. Cached by root, active wars and map control version (at most 32 entries).
- **`remove_unit(unit)`**: Out of its army and the order of battle (its units go to its parent), the queues, spotting and supply orders.
- **`transfer_unit(unit, tag)`**: To another nation's army (a defection or a rising).
- **`_unit_joins_rising(unit, party, leader, head)`**: By its commander: the player's own follow their party; others by `politics.joins_rising`. A unit with no commander doesn't go.
- **`start_civil_war(tag, party_id)`**: A rising against the government:
  1. Makes the rebel nation (`party.rebel_tag`, or `<tag><party>R`) and a civil `War`, and announces it.
  2. Commanders choose sides.
  3. Provinces the party controls or where it has 60% support go over unless a loyal unit stands there (their hub status is dropped). Militia with no commander from those provinces go too.
  4. Ships go over by `navy.rising_ships`.
  5. The rebels' HQ and volunteers are raised, and the staff chooses.
  6. The player follows their party, the new nation is registered, and diplomacy notes the start.
  Returns the War.
- **`_raise_rebels(...)`**: The rebel Main HQ at the leader's home (or the first rebel province). In each rebel province, "<Province> Volunteers" cavalry of `population x support x rising rate`, in fifties, at least 100, led by a local officer of the party (promoted to the rank needed).
- **`_monthly_volunteers()`**: In every province a rising holds, `population x support x 0.003` volunteers a month. They join the smallest rebel unit there, or gather until there are 100 for a new one.
- **`_staff_go_over(...)`**: Staff officers of the party who prefer the rebel leader join the rebel staff.
- **`_register_new_nation(tag)`**: A logistics manager and AI for a nation made in play.
- **`set_player_nation(tag, message)`**: Switches the player's nation, remakes the AIs and calls `on_player_nation_changed`.
- **`debug_note(kind, tag, text)`**: To the console, never raising.
- **`combat(province)`**, **`activeCombat(a, b, province)`**: Empty stubs. The `combat` method is shadowed at runtime by the `self.combat` CombatManager.

Logistics glue:
- **`update_suply_list()`**: A leftover. It calls `add_suply_request`, which only `logisticsManager` has, and nothing calls it.
- **`set_player_job()`**: The player leads their nation's Main HQ. Not for a family player, who leads their militia (statePolitics).
- **`starter_jobs()`**: Units with no leader get the officer from their home province whose rank best fits (promoted if short), and officers from there up to the cap.
- **`starting_oob()`**: Each Main HQ gets every unit of its nation (rebuilt from scratch).
- **`start_logistics()`**: A manager per nation not off the map, then `initialize_logistics`.
- **`_get_logistics_manager(tag)`**, **`_get_logistics_managers_for_nation(tag)`** (the nation's and its root's), **`_get_nation_family_tags(tag)`** (the root and its states).
- **`is_train_reserved(id)`**: An open order in any manager uses it. Trains are shared by a nation family.
- **`initialize_logistics()`**: Rebuilds every manager's provinces, hubs, rails, production, trains (for the whole family) and units from the map.
- **`debug_logistics()`**, **`set_logistics_hub(tag, province, enabled)`**.
- **`Autonumous_logi()`**: Every hour it runs the open train, column and ship orders. At 06:00, once a day, it runs the nation AIs' daily decisions, the war AI for the player's army (debug AIARMY), and each manager's `routine`.

## Class logisticsManager

`EquipmentLogisticsMixin`, `ShipLogisticsMixin`, `Saveable`. `SAVE_KIND = "logistics"`, keyed by nation.

Orders are dicts:

| Key | Meaning |
| --- | --- |
| `assignment_id` | `<TAG>-TRN-n` or `<TAG>-LOGI-n`. |
| `assignment_type` | "manual_train_supply" or "manual_logistics_supply". |
| `created_by` | "player" or "planner". A player order takes the vehicle from the AI (`manual_order = True`) until it ends or is released. |
| `train_id` / `logistics_unit_id` | The vehicle. |
| `source_province_id` | Where it loads. |
| `destination_province_id` / `destination_unit_id` | Where it delivers (a column delivers to one or the other). |
| `target_amount`, `loaded_amount`, `delivered_amount` | Supply. |
| `ration_amount` | Columns: food for the trip, loaded on top. |
| `ammo_target`, `ammo_loaded`, `ammo_delivered` | Ammo. |
| `equipment_target`, `equipment_loaded`, `equipment_delivered` | Weapons by kind. |
| `phase` | to_source, loading, to_destination, unloading. |
| `status` | planned, active, completed, failed, cancelled. |
| `reason` | Why it failed or was cancelled (for example no-rail-route, no-safe-route, nothing-loaded, source-not-eligible, taken-over-by-player, replaced-by-player-order, released-by-player, cancelled-by-player, unit-gone). |
| `vehicle_released` | Its vehicle was handed back. |
| `unloaded_in_province_id` | Where a column dropped a unit's supply. |

### Attributes (from `__init__(nation, simulation=None)`)

| Attribute | Meaning |
| --- | --- |
| `nation`, `simulation` | Its tag and the Simulation. |
| `debug_enabled` | Prints planner logs. |
| `source_surplus_buffer`, `logistics_source_buffer` | 3,000 and 0 (see Values). |
| `provinces` | `[id, supply, ammo]` of the provinces it controls (a snapshot). |
| `suply_list` | `[unit id, location, supply, daily use, after today]` per unit. |
| `ammo_list` | Unused. |
| `pending_supply_requests`, `pending_province_supply_requests` | Today's requests (dicts with the unit or province, location, the numbers and `requested_suply`). |
| `_request_counter`, `_train_assignment_counter`, `_logistics_assignment_counter`, `_ship_assignment_counter` | Id counters. |
| `logistics_units` | Ids of its supply columns. |
| `suply_production`, `ammo_production` | Provinces with civil industry (3) or military industry (7). |
| `logistics_hubs` | Hub province ids. |
| `rails`, `trains`, `train_locations` | Its rail ids, train ids and their last known places. |
| `manual_train_assignments`, `manual_logistics_assignments`, `manual_ship_assignments` | The orders. |
| `unit_priority`, `province_priority` | The player's priority lists: earlier ids are served sooner; unlisted ids come after. |

### Methods

Setup and bookkeeping:
- **`save_key()`**, **`_debug(msg)`**, **`bind_context(sim)`**.
- **`reset_runtime_lists()`**: Clears the map-derived lists (not the orders or priorities).
- **`debug_print()`**.
- **`add_province`**, **`update_province_suply`**, **`update_province_ammo`**, **`add_production_suply`**, **`add_production_ammo`**, **`add_logistics_hub`**, **`remove_logistics_hub`**, **`add_rail`**, **`add_train`**, **`update_train_location`**.
- **`_get_province_object(id)`**, **`_get_train(id)`**, **`_get_unit(id)`**, **`_next_train_assignment_id()`**, **`_next_logistics_assignment_id()`**, **`_next_request_id()`**.
- **`_blocked()`**: `sim.blocked_for(nation)`.
- **`_rail_path_exists(a, b)`**: A rail path around enemy land.
- **`_is_train_automatic(train)`** / **`_is_logistics_unit_automatic(unit)`**: Automatic on, and not on a player order or locked.
- **`_source_is_train_eligible(id)`**: Holds more than its target + 3,000.
- **`_source_is_logistics_eligible(id)`**: A hub holding more than its target.
- **`_logistics_stock_snapshot()`**: What each hub can still give columns, less what open column orders will still load there.
- **`_province_ammo_value(p)`**, **`_province_suply_value(p)`**, **`refresh_province_stockpiles()`**.

Priorities:
- **`_priority_list(kind)`** ("unit" or "province"), **`_priority_key(kind, id)`** (unit ids as text, province ids as numbers).
- **`priority_rank(kind, id)`**: 0 is most urgent; unlisted ids come last.
- **`priority_order(kind, ids)`**.
- **`move_priority(kind, id, delta, current_ids)`**: Rebuilds the list from what the player sees, then moves the item.

Orders:
- **`cancel_assignment(id)`**: Cancels it; a player order hands its vehicle back unless another player order holds it.
- **`open_assignments()`**: Trains, then columns, then ships.
- **`_assignment_is_open(a)`**.
- **`_cancel_open_assignments_for(list, key, id, reason)`**.
- **`_release_vehicles_of_finished_player_orders(list, key, get)`**.
- **`release_train(id)`** / **`release_logistics_unit(id)`**: Cancel the player's order and hand the vehicle back.
- **`_train_busy(id)`** (in any manager), **`_train_busy_local(id)`**, **`_logistics_unit_busy(id)`**, **`_has_open_delivery_for_unit(id)`**, **`_has_open_delivery_for_province(id)`**.
- **`create_manual_train_supply_assignment(train, source, destination, amount, created_by="player", ammo=0, equipment=None)`**:
  - Clamps supply and ammo to the room aboard.
  - Needs a destination that is a hub, a source with spare supply (or ammo, or the weapons), and a rail path.
  - A player order replaces the train's other orders and sends it to the source.
  - Returns the order, or None.
- **`create_manual_logistics_supply_assignment(column, source_hub, amount, destination_unit_id=None, destination_province_id=None, created_by="player", ammo=0, equipment=None)`**:
  - Exactly one destination; a destination unit of ours that isn't a column.
  - Supply only from an eligible hub, ammo only from a hub that holds some; weapons load wherever our buildings store them.
  - Adds the trip rations. A player order replaces the column's others and marches it to the source.
- **`_execute_single_train_assignment_tick(a)`**:
  - to_source: paths there.
  - loading (status 3): ammo, then weapons, then up to 1,000 supply an hour. It waits at the source until the full load is there.
  - to_destination: paths there.
  - unloading (status 4): 1,000 an hour until all is delivered.
  - An AI order on a train the player took over is cancelled.
- **`execute_manual_train_assignments_tick()`**: Runs every open order; a finished train goes idle.
- **`_execute_single_logistics_assignment_tick(a)`**: The same for a column (status 15 while working):
  - Its destination is the unit's current place.
  - With nothing to load it fails, or leaves with what it has.
  - Once loaded it is Deployed (1) and marches at once.
  - Ammo is dropped in the province (the unit draws it daily), and weapons go to the unit.
  - Supply is dropped in the destination province (for a unit, where it stands). The column keeps rations for the way back.
- **`execute_manual_logistics_assignments_tick()`**: Runs every open order; a finished column is Deployed.
- **`_load_ammo(carrier, attr, capacity, province, a)`**: Takes what is there and doesn't wait for the rest (the target drops to what was loaded).
- **`_unload_ammo(carrier, attr, province, a)`**.
- **`_ammo_on_the_way(list, key, value)`**.

The daily plan (`routine`, at 06:00, unless a state defers to its country):
1. **`refresh_province_stockpiles()`**, then **`_collect_unit_supply_cycle()`** (`suply_list` from `_build_supply_entry`, which sets militia eating at home to 0).
2. **`_generate_supply_requests()`**: Units low on supply (`_is_low_supply`: under 2 days after today) ask for 3 days; hoarders ask below 4 days, for 6. Columns don't ask.
3. **`_generate_province_target_requests()`**: Provinces below their supply target ask for the difference, counted only for provinces of the nations it serves.
4. **`_run_daily_logistics_planner()`**:
   - Trains fill the hubs (`_plan_hub_refills`), then ships (`_plan_ship_refills`).
   - Columns serve their own units first, then the units in priority order and by days left. A unit near a hub that supply is coming to, and not under 2 days, waits.
   - Then provinces below target, except hubs, which trains fill.
   - Returns the counts.
5. **`_plan_ammo()`**, then **`_plan_equipment()`** (equipmentLogistics).

Planner helpers:
- **`_available_trains_for_planning()`**: Automatic, idle (0) and free.
- **`_available_logistics_units_for_planning()`**: Automatic columns not marching and free.
- **`_available_hub_stockpiles_for_planning()`**: Hub stock above target + buffer (no buffer for chained gateways).
- **`_create_train_assignment_for_plan`** / **`_create_logistics_assignment_for_plan`**: Planner orders, logged.
- **`_allocate_train_refill_for_hub(hub, need, hubs, trains, reserved)`**: The richest source a rail reaches, the nearest train that reaches it, a full load (a trip costs the same full or empty).
- **`_supply_coming_near(location, hubs)`** / **`_in_transit_to_hub(hub)`**.
- **`hub_needs(unit_requests=None, province_requests=None)`**: `{hub: need}`. Each need is the hub's target plus the requests nearest it, less stock and what is on the way.
- **`_plan_hub_refills(hubs, trains, reserved)`**: Hubs by priority and need.
- **`_logistics_unit_capacity(column)`**, **`_trip_rations(column, a, b)`**.
- **`_assign_logistics_delivery(destination, amount, columns, stock, destination_unit_id=None, destination_province_id=None, allowed=None)`**: The column and hub with the shortest trip (column → hub → destination), loading what both can spare after rations.
- **`_distance_hops(a, b)`**: Breadth-first over every neighbour, water included.
- **`_nearest_hub(province, hubs)`**: `(hub, hops)`.
- **`_generate_ammo_requests()`**: Fighting units missing a quarter of their load (a hoarder 10%), less what their own province holds and what is on the way.
- **`_plan_ammo()`**:
  - A column already going to the unit takes ammo along; else the column with the shortest trip from a hub with ammo.
  - What no column covers, and every hub below its ammo target, goes to the trains (`_plan_hub_ammo`).
- **`_ammo_target_shortfalls()`**: Our hubs below their ammo target.
- **`_province_spare_ammo(province)`**: Ammo above its own target.
- **`_plan_hub_ammo(hub_short)`**: Biggest need first. Supply trains already going there take ammo along; then new trains from the richest store the rails reach; then ships (`_plan_ship_ammo`).
- **`_daily_factory_output()`** / **`_daily_arsenal_output()`**: Estimates for the debug print.
- **`suply_cost()`**: The nation's total daily consumption.
- **`add_suply_request(unit_or_id)`**: Adds or updates a unit's entry, and lists columns.

Who plans for whom:
- **`_player_nation()`**.
- **`defers_to_root()`**: A state's logistics are planned by its country (Brazil plans for Rio Grande do Sul), unless the player plays the state and isn't a family.
- **`served_nation_tags()`**: Its own tag, plus the states that defer to it; empty when it defers.
- **`_iter_nation_units()`**: Units of the served nations, not at sea (18).
- **`_controls_land_province(id)`**.
- **`_nearest_controlled_rail_province(id, max_hops=3)`**.
