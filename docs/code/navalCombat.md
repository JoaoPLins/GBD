# navalCombat.py

Surface combat between task forces of nations at war, and three things around it: hunting, rescuing survivors and refilling captains' posts. `SurfaceMixin` is mixed into `navy.NavyManager` (`self` is the navy manager: `self.ships`, `self.task_forces`, `self.battles`, `self.wrecks`, `self.next_battle`, `self.next_tf`, `self.next_wreck`). `NavalBattle` is the saved battle record. The UI is `navalBattleWindow.py` (B).

## Model

- **The line**: the ships stand on a line measured in yards (`x`). Side a faces up the line (forward = +x) and side b down it, so the range between two ships is the gap between their positions.
- **A battle hour**: each side's commander sets its intent. Then come 6 rounds of 10 minutes. Each round:
  1. manoeuvre (the positioning drifts);
  2. every ship fires;
  3. morale checks (striking, withdrawing);
  4. boarding;
  5. prizes are taken;
  6. movement;
  7. escapes.

  After each round the battle checks whether it has ended.

## Values

| Name | Value | Meaning |
|---|---|---|
| `DOCKED, AT_SEA, SAILING, ANCHORED` | 0, 1, 3, 5 | Task-force/ship statuses shared with navy.py. |
| `ENGAGE, HOLD, BREAK` | strings | A side's intent; `INTENT_LABELS` names them. |
| `LINE, WITHDRAWING, STRUCK, ESCAPED, SUNK, CAPTURED` | strings | A ship's state in the battle; `STATE_LABELS` names them. |
| `IN_FIGHT` | (LINE, WITHDRAWING) | States that still fire and move. |
| `PRESENT` | IN_FIGHT + STRUCK | States still on the scene. |
| `ROUND_MINUTES`, `ROUNDS_PER_HOUR` | 10, 6 | Round length. |
| `YARDS_PER_KNOT` | 2025 × 10 / 60 ≈ 337.5 | Yards a knot covers in a round. |
| `SIGHT_YARDS` | day 16,000, dusk 9,000, night 4,000 | Sight; beyond it nobody fires and ships escape. |
| `LIGHT_AIM` | day 1.0, dusk 0.75, night 0.45 | Aim multiplier by light. |
| `OPENING_RANGE` | (0.55, 0.95) | The opening gap as a share of sight. |
| `MIN_GAP` | 400 | Closing never overruns the enemy centre by more than this. |
| `SHOTS_PER_ROF` | 1.0 | Shells per gun a round = rate of fire × this. |
| `BASE_HIT`, `LONG_HIT_FALL` | 0.12, 0.85 | Hit chance at point blank; falls by 85% at full range (floor 5%). |
| `POSITION_LOW`, `POSITION_SPAN` | 0.6, 0.8 | Aim × (0.6 + 0.8 × our positioning / 100). |
| `RUNNING_POSITION` | 3 | Positioning a running side loses each round. |
| `CREW_PER_SHELL_LB` | 1/25 | Men killed per lb of shell that hits (× 0.5–1.5). |
| `ENGINE_HIT_CHANCE` | 0.15 | Chance a hit also damages the engine (1.5 × the shell's damage). |
| `TORPEDO_RANGE`, `TORPEDO_HIT`, `TORPEDOES_PER_ROUND` | 3000, 0.15, 2 | Torpedo use. |
| `BOARD_RANGE`, `BOARD_COOLDOWN` | 1000, 6 | Boarding distance; rounds before a beaten-off party tries again. |
| `PRIZE_RANGE`, `PRIZE_CHANCE` | 1500, 0.4 | A struck ship is taken by an enemy this close, at this chance a round. |
| `ENGAGE_ODDS` | {1: 0.5, 2: 1.2, 3: 0.8, 4: 1.4} | Power odds a commander needs to fight, by personality. |
| `WITHDRAW_HULL` | {1: 25, 2: 55, 3: 40, 4: 50} | A captain pulls out below this hull. |
| `WITHDRAW_MORALE` | 30 | ...or below this battle morale. |
| `STRIKE_MORALE` | {1: 12, 2: 28, 3: 22, 4: 32} | Below this battle morale the ship may strike its colours... |
| `STRIKE_HULL`, `STRIKE_CHANCE`, `STRIKE_SIGHT` | 40, 0.2, 8000 | ...if its hull is under 40, at 20% a round, with an enemy within 8,000 yards. |
| `OBEY_BASE` | dict | The base chance to obey break / engage / withdraw, by personality. 1.0 always obeys. |
| `OBEY_PER_LOYALTY` | 1/200 | Added to the base per point of loyalty (capped at 0.97). |
| `PATROL_SHARE` | 0.6 | Share of top speed a surface force patrols at. |
| `HUNT_COAL_SHARE` | 0.3 | A hunter with less coal than this goes home. |
| `COOLDOWN_HOURS` | 6 | After a battle, hours before the force can fight again. Prizes get 36. |
| `BATTLE_SPEED_SHARE` | 0.85 | Coal burnt in battle as if steaming at 85% of top speed. |
| `MAX_BATTLE_HOURS` | 8 | A battle ends after 8 hours. |
| `WRECK_HOURS`, `WRECK_DROWN_SHARE` | 36, 0.04 | Survivors last 36 hours; 4% drown each hour. |
| `SURVIVOR_SHARE` | (0.3, 0.7) | Share of the crew aboard who survive a sinking. |
| `OFFICER_SURVIVES` | 0.6 | Chance each officer survives. |
| `RESCUE_HOPS` | 4 | The AI sends a rescuer within 4 water steps. |

## Functions

- **`light_of(hour)`**: day from 6 to 18; dusk at 5, 19 and 20; night otherwise.
- **`other(side)`**: "a" ↔ "b".

## class NavalBattle(Saveable)

`SAVE_KIND = "naval_battle"`.

| Attribute | Meaning |
|---|---|
| `id` | String id. |
| `location` | Water province id. |
| `sides` | {"a": root tag, "b": root tag}. |
| `tfs` | {side: [task force ids]}. |
| `ships` | {ship id: record}. A record holds `side`, `x`, `state`, `target` (ship id) and `torps` (torpedoes left); the tallies `hits`, `taken` and `killed`; and `disobeys` (None, "stay", "flee" or "hang_back"), `ordered_out`, `board_cool` and `tf`. |
| `names` | {ship id: [name, class, nation]}, kept after a loss. |
| `position` | Side a's positioning, 0–100 (b's is 100 - it). It starts at 50; 60 when the enemy hadn't spotted us. |
| `intent` | {side: ENGAGE/HOLD/BREAK}. |
| `pref` | {side: the range in yards its commander wants}. |
| `orders` | {side: the player's intent, or None to leave it to the commander}. |
| `started` | Date string. |
| `hours`, `rounds` | Time fought. |
| `active` | False once it has ended. |
| `log` | The last 60 lines, each "Hh MMm text". |
| `disobeyed` | [[person id, ship id, what they did]]. |
| `reported` | Disobedience events sent. |

- **`side_of_root(root)`**: "a", "b" or None.
- **`note(text)`**: adds a log line.

## class SurfaceMixin

### Who fights

- **`battle_of(tf)`**, **`in_battle(tf)`**: the task force's active battle.
- **`battle_at(province_id)`**: the active battle there.
- **`active_battles()`**: active battles, sorted by id.
- **`_person(id)`**: looks up a person.
- **`personality_of(person)`**: 1–4; 3 when unknown.
- **`ship_power(ship)`**: √(fire × toughness) × hull share (min 0.05).
  - Fire: Σ guns × shell lb × min(6, rate of fire), counting only batteries with shells.
  - Toughness: max(100, displacement) × (1 + belt / 6).
- **`patrol_knots(tf)`**: 60% of the force's speed for a surface force at sea, at war, not in battle, not a prize and not out of coal. Otherwise 0.
- **`_wants_battle(tf, enemy)`**:
  - prizes and returning forces never;
  - surface forces always;
  - cargo, transport and trade never;
  - otherwise when our power / theirs ≥ the commander's `ENGAGE_ODDS`.

### The hour

- **`surface_hour()`**: counts down cooldowns, starts battles, fights each battle's hour, handles wrecks, hunts.
- **`_start_battles()`**: for each force at sea, for each enemy force it has spotted in the same water:
  - if either is already in a battle, the other joins on its side;
  - otherwise, with no cooldown and wanting a fight, `_open_battle`.
- **`_date()`**, **`_light()`**: the date string; the current light.
- **`_open_battle(tf, enemy)`**: the gap is sight × 0.55–0.95. The force that wasn't seen gets positioning 60. Both nations are told, and both sides set their intent.
- **`_join(battle, tf, side, x=None)`**: the force enters at its side's mean x. With no ships of its side yet, it enters 0.8 × sight behind the enemy's. Its route is cleared, bombarding stops, and a record is made for each ship.

### Intent and obedience

- **`side_ships(battle, side, states=IN_FIGHT)`**, **`side_power(battle, side)`**: the side's ships, and their summed power.
- **`side_commander(battle, side)`**: the commander of the side's biggest task force (by displacement) that still has ships fighting.
- **`player_side(battle)`**: the player's side, or None.
- **`_longest(ships)`**: the longest gun range among batteries with shells.
- **`_commander_intent(battle, side)`**: returns ENGAGE, HOLD or BREAK.
  - **Convoys and empty magazines**: an all-convoy side, or one out of shells, breaks off.
  - **Odds**: our power / theirs. A commander under skill 30 misjudges them by ×0.7–1.3. The need is `ENGAGE_ODDS`; an opportunist needs only 0.7 when the enemy's mean hull is under 50.
  - **The range wanted (`pref`)**:
    - skill ≥ 40 and outranging the enemy by 1,000+: midway between the two reaches;
    - otherwise an aggressive commander wants 2,500;
    - anyone else wants max(2000, 0.6 × our reach).
  - **The enemy is breaking off**: a defensive commander holds; others chase at max(2000, 0.5 × reach).
  - `pref` is capped at 0.8 × sight.
- **`_obeys(person, order)`**: `OBEY_BASE` + loyalty / 200 (max 0.97). A base of 1.0 always obeys.
- **`_set_intent(battle, side, intent, first=False)`**: sets the intent; each captain in the line (not the commander) may disobey.
  - **On BREAK**: the captain may "stay" and fight on.
  - **On ENGAGE**: an opportunist may "flee" (it withdraws); others may "hang_back".

  Each refusal is logged in `disobeyed`.
- **`order_intent(battle_id, intent)`**: the player's signal (None hands it back to the commander). Returns (ok, message).
- **`order_withdraw(ship_id)`**: the player orders a ship out. The captain may refuse.

### The fight

- **`has_shells_ship(ship)`**: whether any battery has shells.
- **`_fight_hour(battle)`**: sets intents (the player's orders first), runs 6 rounds (checking for the end after each), then burns an hour's coal at 85% speed.
- **`ship_knots(ship, rec)`**: speed × engine %. A struck ship makes 0; a steamer with no coal at most 2.
- **`_centre(battle, side)`**, **`_gap(battle, a, b)`**: a side's mean x; the distance between two ships.
- **`_move(battle)`**: the line moves at its slowest obedient ship's speed. Ships that disobey or withdraw move at their own speed.
  - **Withdrawing**: backs away.
  - **"hang_back"**: backs off while inside 1.5 × the range wanted.
  - **BREAK**: backs away.
  - **HOLD**: stays put.
  - **ENGAGE**: closes while beyond pref + 500, opens while inside pref - 1500, and moves no further than to the range wanted.
  - **A would-be boarder**: closes on its target at full speed.
  - A ship never closes past `MIN_GAP` from the enemy centre.
- **`_quality(battle, side)`**: 0.5 × commander skill + 0.25 × crews (crew share × morale) + 0.25 × the speed ratio (capped at 1.5, scaled).
- **`_manoeuvre(battle)`**: positioning += 6 × (quality a - quality b) ± 2. A running side loses 3. Kept within 5–95.
- **`_pick_target(battle, ship, rec, sight)`**: keeps the current target 90% of the time. Otherwise picks by personality:
  - aggressive: the biggest in reach;
  - defensive: the nearest;
  - opportunist: the lowest hull;
  - balanced: the highest power.
- **`_fire(battle, ship, rec, sight, light)`**: aim is the product of:
  - `ship_aim` (navy.py);
  - crew share;
  - (0.6 + 0.4 × morale);
  - the positioning factor;
  - target size / 30 (within 0.5–1.6);
  - light;
  - 0.6 when withdrawing.

  Each battery in range fires min(shells, guns × rate of fire) shots; each hits at `BASE_HIT` × (1 - 0.85 × gap / range) × aim. A ship in the line and not breaking off, within 3,000 yards, fires up to 2 torpedoes (×1.3 at night), stopping at the first hit.
- **`_battle_hit(battle, target, calibre, gap, by)`**: crew killed, a 15% engine hit, tallies, then `hit_ship` (navy.py) for the hull.
- **`_torpedo_hit(battle, target, by)`**: hull damage min(90, 20 + 25000 / displacement); half of it to the engine; crew × damage / 400 killed. The ship sinks at hull 0.

### Morale, striking, boarding, withdrawing

- **`battle_morale(battle, ship)`**: crew morale × (0.35 + 0.65 × hull share) × (0.5 + 0.5 × crew share) × odds^0.25 (0.7–1.3).
- **`_wants_to_board(battle, ship, rec)`**: an aggressive captain against a target with hull < 50, or an opportunist against hull < 30. It needs the minimum crew and no cooldown.
- **`_morale_checks(battle)`**:
  - **Striking**: possible under `STRIKE_HULL`, under `STRIKE_MORALE` and with an enemy close.
  - **Withdrawing from the line**: when any of these holds:
    - hull under `WITHDRAW_HULL`;
    - battle morale under 30;
    - out of shells;
    - engine under 30.

    A captain who is "staying" doesn't withdraw.
- **`_boarding(battle)`**: within 1,000 yards. Each side loses 10–30% of its strength.
  - Attack = marines + 15% of the rest of the crew.
  - Defence = 0.3 × crew × morale.
  - It succeeds at 0.8 × attack / (attack + defence + 1), which captures the ship. Otherwise the cooldown starts.
- **`_prizes(battle)`**: a struck ship is taken by the nearest enemy in the line within 1,500 yards (40% a round).
- **`_escapes(battle, sight)`**: running ships out of sight of every enemy on the scene escape; `_leave_battle` then runs per task force.
- **`_round(battle)`**: one round (see Model).

### Leaving the battle

- **`send_home(tf, why=None)`**: marks it returning, drops the hunt, and orders it to the nearest home port.
- **`_new_tf(nation, ships, location, mission)`**: creates a task force at sea.
- **`_mission_for(ships)`**:
  - all civilian: trade;
  - a cargo ship: cargo;
  - a troop ship: transport;
  - all armed: surface;
  - otherwise: raiding.
- **`_leave_battle(battle, tf, ships)`**: the whole force leaves if none of it remains; otherwise the escaped ships split off.
- **`_split_off(tf, ships, why)`**: a new manual task force with a cooldown, sent home.
- **`_end_for(battle, tf)`**: takes the force out of the battle and starts its cooldown.
- **`_capture(battle, ship, by)`**:
  - the crew become prisoners in `combat.prisoners`, and the officers are arrested;
  - the ship changes nation and gets a prize crew from the captor's spare hands (up to its minimum crew), with morale 60, and the captor's first officer as captain;
  - it forms a prize task force (cooldown 36 h) sailing to the captor's nearest home port.
- **`_check_end(battle)`**: the battle goes on while both sides have ships fighting, the 8 hours aren't up, and some pair is within sight.
- **`_end_battle(battle, fighting)`**:
  - struck ships go to the winners; with no winner left, they raise their colours again;
  - each force leaves the battle: sent home if its side broke off or all its ships are leaving, otherwise the leavers split off;
  - the report is sent;
  - only the last 10 finished battles are kept.
- **`battle_losses(battle, side)`**: (sunk names, captured names).
- **`_battle_report(battle)`**: a message to each side, then the disobedience events.
- **`_disobedience_events(battle)`**: on the player's side, an event per captain who disobeyed: "Court-martial them" (an `arrest` effect) or "Let it pass".

### Wrecks and rescue

- **`on_sunk(ship, by)`**: called by `navy.sink`.
  - The ship is marked SUNK.
  - Each officer survives at 60%; the dead are buried.
  - 30–70% of the rest of the crew survive.
  - A wreck is created: {id, location, nation, ship, men, officers, hours, rescuer, told}. Its officers' `Unit` becomes "wreck:id".
- **`_wrecks_hour()`**: 4% drown each hour.
  - A force in the water rescues them.
  - After 36 hours, or with nobody left, they are lost.
  - Otherwise `_send_rescue`.
- **`_rescuer(wreck)`**: a force there and not in battle: own ships first, then neutral, then enemy.
- **`_rescue(wreck, tf)`**: an enemy rescuer takes the men prisoner and arrests the officers. Otherwise the men fill the crew room of own ships, and the officers are freed.
- **`_drown(wreck)`**: buries the officers, tells the nation.
- **`_send_rescue(wreck)`**: a player who commands the navy is told once. The AI sends its nearest force within 4 steps.

### Hunting

- **`_enemies_seen(tf)`**: enemy forces at sea that its side has seen (`tfs_seen_by`).
- **`_hunt_hour()`**: a surface force at war, not in battle, not a prize, returning or manual, with ships that can sail:
  - under 30% coal, it goes home;
  - otherwise it sails for the nearest seen enemy (`hunt_target`).

### Captains

- **`fill_posts()`**: daily. Officers no longer aboard (or dead) are struck off. A ship without its captain gets its first officer; in a home port with no officer, a recruited captain. The new captain gets a naval rank by crew size (`captain_rank`). A captain leading the landed crew ashore keeps the post.
