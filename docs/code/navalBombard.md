# navalBombard.py

Shore bombardment: a task force on the bombard mission shells a land province from the water beside it. `BombardMixin` is mixed into `navy.NavyManager` (`self` is the navy manager, `self.sim` the simulation).

- **The order** (`order_bombard`) names the province and a stance. It puts the task force on the bombard mission if it wasn't (all its ships must carry guns). A bombard task force also takes the order from a plain right click on an enemy shore (`wants_bombard`). It sails to the nearest water beside the province deep enough for it, then shells it every daylight hour while it has shells and there is an enemy there: enemy units, or enemy land with buildings standing.
- **Breaking off.** Out of shells, or with a ship badly hit, it stops and sails for its nearest home port. When is up to its commander's personality (`BREAK_OFF`): a cautious one keeps shells back for a fight and turns away with less damage; an opportunist also leaves when the shore hits back.
- **Aim**: each ship's fire control, lookouts, systems and captain's naval skill.
- **Range** decides the fight. Standing off, the force lies at 85% of its longest gun's range: only the guns that reach fire, and not well, but shore guns with less range can't answer. Closing in (3,000 yards) every gun fires, better, and reaches further inland, but the field guns and forts fire back.
- How far inland a gun's shells fall (its range less the stand-off) sets the share of the province it covers. Coastal buildings (ports, forts, shipyards) are always in reach of a gun that fires; units and inland buildings only for that share. On enemy land each hour's shells hit one building.
- Damage on land uses the army's shelling (`combat.CombatManager._shell_unit`); a gun's power is a field gun's (10 for a 3 in., 14 lb shell) grown with the weight of its shell.
- Shore guns fire back at a force within their range: enemy artillery units (field guns, 6,500 yards) and forts (4 6 in. guns a level, 10,000 yards). A hit does its shell's damage, a quarter when the belt stops it. A ship with no hull left sinks.
- Shells (`"shells"` in each `Ship.batteries` entry) are spent at the gun's rounds a minute per hour of firing, and refilled in own ports (a quarter of a full load a day).

## Values

| Name | Meaning |
| --- | --- |
| `STAND_OFF`, `CLOSE_IN` | The stances, `"stand_off"` and `"close_in"`. |
| `BOMBARD_STANCES` | Their labels. |
| `CLOSE_IN_YARDS` | 3,000: range when closing in (and the least when standing off). |
| `STAND_OFF_SHARE` | 0.85 of the longest gun's range when standing off. |
| `SHELL_DEPTH` | 10,000: yards inland that cover all of a province. |
| `SHELLS_PER_ROF_HOUR` | 1: shells a gun fires in an hour, per round a minute it can fire. |
| `FIELD_GUN_POWER`, `FIELD_GUN_SHELL` | A field gun's shelling power (10, a Canet 75 mm) for a 14 lb shell. |
| `FIELD_GUN_CALIBRE`, `FIELD_GUN_RANGE` | Enemy artillery firing back counts as 3 in. guns reaching 6,500 yards. |
| `FORT_GUN_CALIBRE`, `FORT_GUN_RANGE`, `FORT_GUNS_PER_LEVEL` | A fort fires back with 4 6 in. guns a level, reaching 10,000 yards. |
| `SHORE_HIT_CHANCE` | 0.04: a shore gun's chance to hit in an hour at point blank, falling to 40% at full range. |
| `WITHDRAW_HULL` | 40: the balanced commander's hull limit. |
| `BREAK_OFF` | By personality: (share of shells kept back, lowest hull it fights on to). Aggressive (0, 25), defensive (30%, 60), balanced (10%, 40), opportunist (20%, 50). |
| `OPPORTUNIST_HITS` | 3: an opportunist leaves once the shore has hit it this often in a day. |
| `SHELL_REFILL_PER_DAY` | 0.25 of a full load a day in an own port. |
| `COASTAL_BUILDINGS` | Building types always in reach: 1 port, 2 shipyard, 9 fort. |
| `FORT` | 9: the fort building type. |
| `AT_SEA` | 1: the task force status at sea (as `navy.AT_SEA`; repeated here because navy imports this module). |

Task force fields: `bombard_target` (the province), `bombard_from` (the water it shells from), `bombard_stance`, `bombard_today` (the day's tally: hits on troops, casualties, shore hits on us, shells fired, building damage).

## Functions

- **`land_power(calibre)`**: how hard an hour of one gun's shells hits land: 10 x (shell lb / 14)^0.7.

## `BombardMixin` methods

- **`_bombard_enemies(tf, province_id)`**: enemy units with men in the province.
- **`_enemy_land(tf, province_id)`**: True if an enemy controls it.
- **`_enemy_buildings(tf, province_id)`**: buildings still standing there on enemy land.
- **`_bombard_worth(tf, province_id)`**: enemies or enemy buildings there.
- **`wants_bombard(tf, province_id)`**: a plain right click means "shell it": a bombard force, a land province, something worth shelling.
- **`has_shells(tf)`**: any gun with shells left.
- **`longest_range(tf)`**: yards of its longest gun that still has shells.
- **`bombard_yards(tf, stance=None)`**: the range it lies at: 3,000 closing in, else 85% of its longest range (rounded down to 100s, at least 3,000).
- **`bombard_spot(tf, province_id)`**: the water beside the province deep enough for its draft, where it is now if possible, else the one with the shortest route. None if there is none.
- **`order_bombard(tf_id, province_id, stance=STAND_OFF)`**: checks the target, the shells and a spot to shell from, puts the force on the bombard mission (`mission_check`; a cargo force leaves the planner, `take_over`), sails it there and sets the target. Returns `(ordered, text)`.
- **`stop_bombard(tf, why=None)`**: reports the day and clears the target; says why if given.
- **`bombard_retreat(tf, why)`**: stops and sails for the nearest home port, or says it has no way home.
- **`bombard_hour()`**: every hour, for each force with a target: stops if its mission changed, it moved off its spot or is in port; waits while sailing there or in a naval battle; stops when nothing is left there. At night it doesn't fire (and reports the day at 19:00). By day it checks whether to break off, fires on the shore, takes the shore's fire and checks again.
- **`tf_shells_share(tf)`**: shells left over a full load.
- **`_break_off_reason(tf)`**: why the commander takes the force home now, or None: out of shells, a ship under the personality's hull limit, down to the shells kept back, or (an opportunist) hit 3 times today.
- **`_fire_on_shore(tf, target, enemies, enemy_land)`**: each gun that reaches fires its hour of shells, which hit with `land_power` x accuracy (1 - 0.6 x range share) x the ship's aim. The power that reaches inland sets the reach. One building takes the hour's shells. Then one enemy unit may be hit, if the shells reach it and the roll succeeds: 30 + half the commander's skill (up to 50) if the unit is spotted, else 15. Its losses go through `combat._shell_unit`, using combat's lethality and the unit's exposure.
- **`captain_skill(ship)`**: the captain's naval skill.
- **`ship_aim(ship)`**: fire control accuracy x (0.8 + 0.1 x spotting gear) x systems (at least 20%) x (0.8 + captain skill / 250).
- **`_shell_shore_building(province_id, power, reach)`**: one standing building takes the shells (an inland one only within reach): health falls by power x `combat.BUILDING_DAMAGE` x 0.5–1.5, its repair wait resets, and the province is marked damaged. Returns the damage.
- **`shore_guns(tf, province_id)`**: `[(calibre, guns, range)]` the shore fires back with: the enemy units' guns as field guns, and the forts on enemy land.
- **`_shore_fire(tf, province_id)`**: each shore gun within range rolls to hit; each hit strikes a random ship (`hit_ship`).
- **`hit_ship(ship, calibre, yards, by)`**: a shell hits: `shell_damage` (a quarter if it can't pierce the belt at that range) off the hull and half that off the systems; at 0 hull the ship sinks.
- **`sink(ship, by)`**: the ship is lost: the naval battle records it (`on_sunk`), it leaves its task force (an empty force is ended and removed), its captain and officers lose their posts, and the loss is told.
- **`_bombard_report(tf)`**: the day's report to the nation (shells, hits, casualties, building damage, shore hits), then resets the tally.
- **`refill_shells(ship)`**: a day in an own port: each battery gets back a quarter of a full load (at least 1).
