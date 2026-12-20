# combat.py

Land battles, fought one hour at a time. The module also covers:

- arming units from stores, and their ammo;
- bombardment of a neighbouring province;
- capturing provinces and trains;
- prisoners and destroyed units;
- damage to buildings and its repair.

`CombatManager` is `sim.combat`. The UI is the battle panel (`battlePanel.py`) and the map's battle badges.

## How a battle goes

1. **Start** (`find_battles`): two units of nations at war (or of feuding lords, fiefRivalry) stand in one province, or a unit marches into a province the enemy holds. A unit that is marching in joins from the next province and is `approaching`.
2. **Decision turn** (`_decision_turn` / `decide`): each commander picks a stance from the odds they see, their personality, their skill and their orders. They look again every 6 hours, or when an attacker runs dry.
3. **Distance**: set from the two commanders' skill. Attackers who see the enemy close in each hour at their arms' speed (`unitSpeed.group_speed`); guerrillas pull back by day and creep in at night.
4. **Each hour** (`_resolve_hour`):
   - sight rolls (`_sees`);
   - guerrilla raids;
   - artillery by day within `ARTILLERY_RANGE`;
   - rifles within `DIRECT_RANGE` (the side that out-fires the other pins it down);
   - losses, morale and organization (`_apply`): a unit that breaks falls back (`_withdraw`), and faster attackers run it down (`_pursue`).
5. **End** (`_end`): one side is left and it drove the other off. The winner captures the province; reports go out (possibly inflated by commanderGraft); `sim.after_battle` runs (commanders' glory).

## Values

### Stances and types

| Name | Value | Meaning |
|---|---|---|
| `ATTACK, DEFEND, GUERRILLA, SECURE` | 10, 5, 9, 7 | Battle stances; these are also unit statuses. |
| `BOMBARD` | 17 | The status of guns shelling a neighbouring province. |
| `RETREAT` | -1 | A decision (leave the battle), not a status. |
| `STANCES`, `ATTACKING_STANCES` | tuples | The four stances; only ATTACK closes in. |
| `STANCE_NAMES` | dict | Labels. |
| `PRISONER` | "POW" | `person.Unit` of a captured officer. |
| `NON_COMBAT_TYPES` | (4, 5) | Supply columns and HQs only defend. |
| `ARMED_TYPES` | (1, 2, 3, 6) | Types that draw weapons. |
| `MILITIA_TYPE` | 6 | Militia draw weapons after the army. |
| `SMALL_ARMS_TYPES` | (1, 4) | Rifles and pistols: one a man. |
| `MEN_PER_GUN` | 80 | Artillery wants a gun per 80 men. |
| `ARTILLERY_TYPE` | 3 | The equipment type of guns. |
| `WEAPON_KINDS` | {"arms": (1, 4), "guns": (3,)} | Weapon kinds. |

### Distances (rough tens of metres)

| Name | Value | Meaning |
|---|---|---|
| `DIRECT_RANGE` | 100 | Rifles fire under this. |
| `ARTILLERY_RANGE` | 700 | Guns fire under this. |
| `APPROACH_DISTANCE`, `APPROACH_PER_TICK` | 450, 20 | A unit marching in starts at least 450 away, + 20 per hour of march left. |
| `MIN_DISTANCE` | 20 | The closest the sides get. |
| `ADVANCE_PER_HOUR` | 35 | Attackers close this much in an hour × their arms' pace × organization; × 0.4 by night. |
| `GUERRILLA_WITHDRAW` | 10 | Guerrillas open the gap this much an hour by day. |
| `GUERRILLA_NIGHT_ADVANCE` | 60 | Guerrillas close this much at night (half against pickets). |
| `NO_COMMANDER_SKILL` | 40 | The skill counted for a unit with no commander. |

### Pursuit

| Name | Value | Meaning |
|---|---|---|
| `PURSUIT_RATE` | 0.12 | Share of a retreating unit's men lost per point of speed the fastest chaser has over it. |
| `PURSUIT_MAX` | 0.25 | At most this share (less when the chasers are fewer). |
| `PURSUIT_NIGHT` | 0.5 | Half at night. The losses are half killed, half taken prisoner. |

### Fire and ammo

| Name | Value | Meaning |
|---|---|---|
| `LETHALITY` | 0.003 | Deaths per point of effective rifle fire. |
| `ARTILLERY_LETHALITY` | 0.35 | Casualties per point of gun power that hits (× 0.5–1.5 × exposure). |
| `UNARMED_DD` | 1 | Direct damage of a man with no weapon. |
| `AMMO_PER_SOLDIER` | 10 | A basic load: rounds a man. |
| `SHELLS_PER_GUN` | 40 | Shells a gun carries. |
| `SHELLS_PER_GUN_HOUR` | 4 | Shells a gun fires an hour. |
| `OUT_OF_AMMO_FIRE` | 0.1 | Fire left with empty pouches. |
| `FIRE_RATE_*` | attacking 1.0; defending against an attack 0.8; both defending 0.2; guerrilla 0.3; securing 0.5; other 0.5 | Rounds a man fires an hour. |

### Holding off and hunger

| Name | Value | Meaning |
|---|---|---|
| `HOLD_OFF_REFUSE_LOYALTY` | 30 | A commander under this loyalty doesn't hold off: they halt and give up the attack. |
| `HOLD_OFF_HOURS` | 24 | Holding off longer than this with no better odds calls off the attack. |
| `HUNGRY_FIRE`, `HUNGRY_STRENGTH` | 0.75 | Hungry units fire at 0.75 and are counted at 0.75. |
| `HUNGRY_MORALE` | 1.5 | They lose 1.5× the morale. |
| `HUNGRY_SURRENDER` | 0.4 | A hungry unit that breaks surrenders at 40%. |

### Bombardment, guerrillas and home ground

| Name | Value | Meaning |
|---|---|---|
| `BOMBARD_LETHALITY` | 0.6 | Bombardment's share of battle fire. |
| `BOMBARD_BLIND_NEED` | 15 | Hit chance against an unspotted target. |
| `GUERRILLA_NIGHT_LIGHT` | 0.8 | Guerrillas see 0.8 at night; others 0.3. |
| `RAID_CHANCE` | 35 | Base % for a raid. |
| `RAID_SUPLY_PER_SOLDIER`, `RAID_AMMO_PER_SOLDIER` | 2, 1 | What a raid carries off, per guerrilla. |
| `SECURE_HIDE_PENALTY` | 30 | Guerrillas hide 30 worse against securing units. |
| `SECURE_SEARCH` | 2.0 | Securing units search 2× better. |
| `SECURE_RAID_GUARD`, `SECURE_NIGHT_GUARD` | 0.5 | Securing halves raids and night approaches. |
| `HOME_FIRE` | 1.15 | Fire of a unit raised in the province. |
| `HOME_MORALE` | 0.7 | Its morale loss. |
| `HOME_SIGHT` | 15 | Its bonus to search and hide rolls. |

### Exposure, morale and rhythm

| Name | Value | Meaning |
|---|---|---|
| `EXPOSURE` | ATTACK 1.2, DEFEND 0.7, GUERRILLA 0.5, SECURE 0.9; status 6 0.6, 2 1.3, 11 1.3 | Share of enemy fire taken, by stance or status. |
| `TERRAIN_COVER` | plains 1.0, hills 0.85, mountains 0.7 | Also multiplies the fire taken. |
| `MORALE_PER_LOSS`, `ORG_PER_LOSS` | 300, 200 | Morale and organization lost per share of the unit lost (3% costs 9 morale). |
| `ORG_PER_HOUR_FIGHTING` | 1 | Organization lost each hour under rifle fire. |
| `BREAK_MORALE`, `BREAK_ORGANIZATION` | 20, 10 | A unit below either breaks. |
| `ORG_REGAIN_PER_HOUR` | 1 | Organization regained an hour (half while marching). |
| `MORALE_REGAIN_EVERY` | 4 | Hours per point of morale. |
| `NO_REGAIN_STATUSES` | (2, 11) | Quartered and mobilizing units don't regain. |
| `REDECIDE_HOURS` | 6 | Commanders look at the fight again this often. |
| `STANDOFF_HOURS` | 12 | With nobody attacking this long, the side not holding the province must move. |
| `STANDOFF_CLEAR_EDGE` | 1.5 | It pulls out if the holders are 1.5× stronger, else attacks. |
| `NO_AMMO_ODDS` | 0.3 | A commander with no ammo rates their odds at 0.3. |
| `LOG_LINES` | 300 | Battle log lines kept. |

### Retreat

| Name | Value | Meaning |
|---|---|---|
| `RETREAT_OUTLOOK` | {1: 0.15, 2: 0.25, 3: 0.3, 4: 0.4} | A commander retreats when their outlook falls under this (by personality)... |
| `LOYAL_RETREAT_SHARE` | 0.5 | ...half that for a loyal one (60+) keeping orders... |
| `HOPELESS_SHARE` | 0.5 | ...and only once hurt, unless the outlook is under half the limit. |
| `RETREAT_MIN_LOSSES`, `RETREAT_LOW_MORALE`, `RETREAT_LOW_ORGANIZATION` | 0.08, 50, 30 | "Hurt" means 8% lost, morale under 50 or organization under 30. |
| `HOLDING_BONUS` | 1.2 | Defenders of their own province rate the odds 1.2× higher. |

### Buildings

| Name | Value | Meaning |
|---|---|---|
| `BUILDING_DAMAGE` | 0.04 | Health lost per point of gun power falling in the province. |
| `REPAIR_START_HEALTH` | 70 | Buildings at or above this start repairs as soon as the battle ends... |
| `REPAIR_COOLDOWN_DAYS` | 14 | ...worse ones wait 14 days... |
| `REPAIR_PER_DAY` | 2 | ...and then mend 2 a day. |

## Functions

- **`weapon_kind(equipment_type)`**: "arms", "guns" or None.
- **`weapons_needed(unit)`**: {"arms": men, "guns": men // 80 for artillery}. Empty for types that don't draw weapons.
- **`preferred_weapon(unit, kind)`**: `unit.preferred_equipment[kind]`, or None for the best available.
- **`light(hour)`**: 1.0 by day (6–18), 0.7 at 5, 19 and 20, else 0.3.
- **`_soldier_counts()`**, **`_new_war_stats()`**: named `@save_factory` defaultdict factories, so the dicts can be saved.

## class Battle(Saveable)

`SAVE_KIND = "battle"`.

| Attribute | Meaning |
|---|---|
| `id`, `province_id`, `name`, `war_id` | Identity ("Battle of <province>"). |
| `tags` | {"a": tag, "b": tag}: the side leaders. |
| `sides` | {side: [unit ids]}. |
| `stance` | {unit id: stance}. |
| `approaching` | Unit ids still marching in from the next province. |
| `distance` | Current distance. |
| `close` | Both sides stand in the province. |
| `losses` | {unit id: men lost here}. |
| `side_losses`, `killed` | Per side: losses including prisoners; deaths only. |
| `forced` | Units per side driven off (retreated, broke, withdrew, wiped out, surrendered). |
| `hours`, `quiet_hours` | Battle hours; hours in a row with nobody attacking. |
| `orders` | {unit id: its status before the battle}, as a standing order. |
| `cornered` | Units with nowhere to fall back: they fight to the last round. |
| `decided_at` | {unit id: hour of the last decision}. |
| `active`, `winner` | `winner` is "a", "b" or None. |
| `log` | [(battle hour, clock hour, phase, text, unit ids)]. |
| `feud` | {"a": lord id, "b": lord id} for a feud fight (no land changes hands, no prisoners). |
| `started`, `ended` | Dates. |
| `last_rifle`, `last_shell` | Battle hour of the last fire (for the phase badge). |

Methods: `side_of(unit_id)`, `members()`, `other(side)`, `note(clock, phase, text, *unit_ids)` (keeps 300 lines).

## class CombatManager(Saveable)

`SAVE_KIND = "combat"`.

| Attribute | Meaning |
|---|---|
| `battles` | {province id: active Battle}. |
| `unit_battle` | {unit id: province of its battle}. |
| `finished` | The last 50 ended battles. |
| `reports` | [(date, tag, text)]. |
| `war_losses` | {root: men lost in battle}. |
| `retreating` | {unit id: the province it falls back to}; such a unit can't be caught meanwhile. |
| `prisoners` | {captor root: {origin root: soldiers}}. |
| `captured_people` | {captor root: [person ids]}. |
| `war_stats` | {war id: {killed, captured, destroyed, surrendered, trains: {root: n}}}. |
| `damaged` | Provinces with buildings to repair. |
| `holding_off` | {unit id: battle hour since it holds off}. |
| `bombardments` | {gun unit id: target province}. |
| `bombard_today` | {gun unit id: [hits, casualties]}. |
| `_next_id` | The next battle id. |

### Helpers

- **`_root`**, **`_commander(unit)`**, **`_skill(unit)`** (40 with no commander), **`_name(unit)`**: lookups.
- **`report(tag, text, public=False)`**: the report list; the player's messages (public ones popped up).
- **`_date()`**, **`_province_name(id)`**: formatting.
- **`_war_for(a, b)`**: the active war setting the two against each other.
- **`battles_of_war(war_id)`**: its battles, finished and ongoing.
- **`_note(battle, phase, text, *units)`**: a battle log line.
- **`can_fight(unit)`** (static), **`in_battle(id)`**, **`battle_of(id)`**: battle membership.

### Arms and ammo

- **`guns(unit, types)`** (static): guns carried.
- **`ammo_load(unit)`**: men × 10 + guns × 40.
- **`issue_basic_load(units)`**: fills ammo to the load.
- **`refill_ammo()`**: daily, units top up from the province they stand in (its arsenals, and what trains and columns brought), in battle too.
- **`armed_men(unit)`**: men carrying a rifle or pistol.
- **`arm_units()`**: daily. Types 1–3, then militia, draw what they lack from the stores of the own province they stand in. The best rifles come first; artillery takes a gun per 80 men. A private works bills the army (economy).
- **`choose_weapon(unit, equipment_id)`**: the player's Use. Where the weapon is stored, the unit swaps at once; elsewhere the logistics bring it (None goes back to the best).
- **`arm_unit(unit)`**: arming a single unit (daily and on delivery), following `preferred_equipment`.

### Recovery

- **`regain(hour)`**: organization +1 an hour, except while quartered, mobilizing, fighting or hungry (half while marching). Every 4 hours morale drifts a point toward the nation's morale (morale.py), down as well as up.

### Finding battles

- **`_enemy_pair(a, b)`**: at war, or feud enemies (`sim.feud_enemies`).
- **`_feud_lords(a, b)`**: (lord of a, lord of b) when the fight is a feud, else None.
- **`_next_province(unit)`**: the next step of its march.
- **`find_battles()`**: hourly, units meeting in a province, and units marching into enemy-held provinces, are joined into battles.
- **`_join(province_id, defender, newcomer, approaching=False)`**: opens the battle if needed and records the war or feud.
- **`_side_for(battle, unit)`**: the side the unit belongs to, by nation or by lord.

### Decisions

- **`hungry(unit)`** (static): couldn't eat its fill today. Militia at home live off the land.
- **`_strength(units)`**: men, × 0.75 if hungry.
- **`_estimate_enemy(unit, enemies)`**: spotted units counted right; the rest guessed, more accurately the better the commander.
- **`decide(battle, unit)`**: returns (stance, reason).
  - **Columns and HQs**: defend, or retreat if no fighting unit is left.
  - **The player's units, or units with no commander**: keep their orders; otherwise attack when approaching, else defend.
  - **Everyone else**:
    1. **Odds**: ratio = our strength / the estimated enemy; × 0.3 with no ammo; × 1.3 when approaching; × 1.2 holding the province.
    2. **Retreat**: when `outlook` falls under the limit (see above) and the unit is hurt or the outlook is hopeless. If there is nowhere to go, the unit is cornered and defends.
    3. **Orders**: a loyal commander (60+) keeps the given stance.
    4. **Guerrillas about**: with ratio ≥ 0.8 and organization > 25, secure the province.
    5. **By personality**:
       - Aggressive: attack at 0.6+, else defend (guerrilla with skill 80+).
       - Defensive: attack at 2.5+, guerrilla under 0.4, else defend.
       - Opportunist: attack at 1.8+ or against enemy organization under 30; defend at 0.8+; else guerrilla.
       - Balanced: attack at 1.3+, defend at 0.6+, else guerrilla.
    6. **Limits**: attacking needs organization > 25, and guerrilla > 75; a cornered unit can't go guerrilla.
- **`outlook(battle, unit, ratio)`**: ratio × exchange (√((their losses + 10) / (ours + 10)), within 0.3–3) × noise of ±(100 - skill) / 250.
- **`_holds_province(battle, unit)`**, **`_hurt(battle, unit)`**: predicates used by `decide`.
- **`_decision_turn(battle)`**: new units decide; others redecide every 6 h, or when attacking dry.
  - **An approaching unit that won't charge yet** and follows orders (loyalty ≥ 30) holds off as GUERRILLA at the edge (still in the battle, guns firing). After 24 h the attack is called off.
  - **Others** halt short (`_halt`).
  - Every change is reported.
- **`_follows_orders(unit)`**: loyalty ≥ 30, or the player.
- **`_halt(unit, stance)`**: cancels the march and takes the stance.

### Distance and the hour

- **`_close_distance(battle)`**, **`_approach_distance(battle)`**: the opening distance from both commanders' skill. Units still marching in are far away whoever leads them.
- **`_refresh(battle)`**: drops units that left, died or broke. Arrivals fight close.
- **`tick()`**: hourly: find battles, then fight each.
- **`_fight_hour(battle)`**: decisions, distance, the hour, raids, cornered units, the standoff and the end check.
- **`_holds_ground(battle, unit)`**, **`_guerrilla_control(battle)`**: guerrillas don't hold ground. If the holders have only guerrillas there, the enemy standing in the province takes control.
- **`battle_phase(battle)`**: (phase, detail) for the badge: Searching, Marching in, Closing in, Shelling or Fighting.
- **`_units(battle, side)`**: the side's live units.
- **`_sees(battle, spotter, target, daylight)`**: spotted units stay seen unless a guerrilla slips away. New spots are found more easily close up and by day. Guerrillas hide worse the bigger they are, and against securing units; home ground helps.
- **`_quality(spotter, target_id)`**: how well the target is seen (it sets aim).
- **`_direct_damage(unit)`**: Σ weapons' direct damage + unarmed men × 1.
- **`at_home(battle, unit)`** (static): the unit's home is the battle's province.
- **`_attacking(battle, id, daylight)`**: attackers, and guerrillas at night.
- **`_own_light(battle, unit, daylight)`**: guerrillas see 0.8 at night.
- **`_fire_rate(...)`**: the rate by stance and whether the enemy attacks.
- **`_exposure(battle, unit)`**: stance exposure × terrain cover.
- **`_use_ammo(unit, wanted)`**: spends ammo. Returns the share of the wanted fire actually fired; at least 0.1 with none.
- **`_resolve_hour(battle, close)`**:
  - **Movement**: attackers close in; guerrillas move.
  - **Artillery**: by day within 700. It uses 4 shells a gun. It hits when a roll of 0–100 comes in under 30 + quality, for power × (0.5–1.5) × 0.35 × exposure; the shells also hit buildings.
  - **Rifles**: within 100. shot = DD × rate × share fired × aim (0.5 + 0.5 × quality / 50) × light × home × hunger. Each side then takes enemy fire × 0.003 × pressure, where pressure = 2 × enemy fire / (enemy + our fire). The casualties are spread by men × exposure.
- **`_raids(battle, units, sight, daylight)`**: guerrillas take supply and ammo from units they see (35% base, halved against securing units).
- **`_cornered_hour(battle)`**: a cornered unit with no rounds left surrenders.
- **`_apply(battle, deaths, shelled, fought=False)`**: rounds the deaths randomly, takes them from soldiers, and tallies them (war losses and war_stats). Then morale and organization are hit; at 0 men the unit is destroyed, and below 20 morale or 10 organization it breaks.

### Losing units

- **`surrender(battle, unit, why)`**: the men go to the enemy's prisoner pool; the commander and officers are taken (the player slips away); the weapons are left in the province; the unit is struck off.
- **`destroy(battle, unit)`**: the unit is struck off and its commander dies (the player, wounded, goes back to the Main HQ staff). Its officers return to the staff.
- **`prisoners_held(tag)`**: soldiers the tag holds.

### Shelling

- **`shell_buildings(province_id, power)`**: a random building loses power × 0.04 health. Returns its name.
- **`_land_neighbours(id)`**: land neighbours.
- **`bombard_targets(unit, id)`**: enemy units in that province.
- **`can_bombard(unit, id)`**: (ok, why). Needs guns, shells, a neighbouring province, at war or with enemies there.
- **`order_bombard(unit_id, id)`**: the guns stop (status 17) and shell by daylight while shells last.
- **`stop_bombard(unit_id, why=None)`**: ends a bombardment.
- **`bombard_hour()`**: for each bombarding unit by day, shells a target at 0.6 of battle lethality (blind targets need a roll under 15) and hits buildings.
- **`_exposure_out_of_battle(unit)`**, **`_shell_unit(gunner, target, loss)`**: casualties through the target's battle or on their own.
- **`_bombard_report(unit, id)`**: the daily summary.
- **`_start_repairs(id)`**, **`repair_buildings()`**: daily, damaged buildings away from a battle mend (see above).

### Ground and trains

- **`capture(province_id, unit)`**: the unit's nation takes control of the province (not in feuds).
- **`occupy()`**: a fighting unit in an undefended enemy province takes it.
- **`capture_trains()`**: an unguarded train in an enemy-controlled province is taken with its cargo.
- **`take_train(train, captor)`**: records the capture.
- **`hand_over_train(train, tag)`**: the train's orders are cancelled and the new owner's logistics take it, automatic. Used when a train is captured, and when a rising ends.

### Breaking, retreat and the end

- **`_break(battle, unit)`**: withdraws the unit ("breaks"), unless it is cornered.
- **`_withdraw(battle, unit, verb)`**: a hungry unit that breaks may surrender (40%). Otherwise it leaves for `_refuge`, is pursued, and its march is set; a unit with no refuge is cornered. `forced` is counted.
- **`_pursue(battle, unit, enemy_side, verb)`**: faster attackers cut down or take 12% per point of speed gap (max 25%; scaled by numbers; half at night).
- **`_standoff(battle)`**: after 12 quiet hours the side not holding the province pulls out (when the holders are 1.5× stronger, or it can't fight) or attacks. Guerrillas stay.
- **`_refuge(unit)`**: a neighbouring province with no enemy, ours if possible.
- **`_end(battle)`**:
  - **The winner**: the only side left, if it forced the other off. Its biggest fighting unit in the province captures it.
  - **Units**: statuses are reset.
  - **Reports**: go out to each side (with any inflation), and the battle joins `finished`.
  - **Then**: `sim.after_battle` (not for feuds).
