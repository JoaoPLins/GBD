# warAI.py

The war AI (`WarPlanner`) moves the army of any nation the player doesn't command so that it can win a war. `ArmyAI.daily_decisions` (`ai.py`) runs it once a day.

The debug console has two commands for it:
- `PLAN [nation]` shows the last plan.
- `AIARMY on|off` makes a planner also command the player's own army.

## How a plan is made (`run`)

1. **Main body.** This is the province where most of the field army stands within `MERGE_HOPS` of each other, counted through land our side holds.
   - Units that close are members. They gather at staging and stay out of enemy land on the way.
   - Units further away are garrisons, and they hold where they are.
2. **Goal** (`goal`), checked in this order:
   - **capital**: the objective (`objective`), if the main body has `CAPITAL_RATIO` men for every enemy soldier in and next to it.
   - **army**: the enemy's main army, if it is at least `ARMY_SHARE` of their strength and we have `LOCAL_ATTACK_RATIO` times its men.
   - **border**: the nearest province, held by the enemy, on the border with the major power backing us (where its rifles land), while we hold none of that border.
   - **push**: otherwise, toward the objective, one province at a time.
3. **Target** (`pick_target`). Among the enemy provinces touching land we hold, the planner picks the one nearest the goal that the main body can take, meaning it has 1.3 times the defenders in and next to it.
   - The target it already had comes first.
   - Staging is the province of ours beside the target that is nearest the main body.
   - If no target can be taken, the main body defends at its place, or at the nearest place we hold, and quiet garrisons join it.
4. **Advance.** The main body goes in when two things are true:
   - The rested units at staging have 1.3 times the defence.
   - At least `GATHER_SHARE` of the body has gathered, or the body has waited `PATIENCE_DAYS`.
5. **Detachments.** The main body keeps `MAIN_MARGIN` times what the fight needs (at least the capital's needs when going for it). The surplus and the garrisons take enemy provinces they can take alone:
   - detachments within `RAID_HOPS`, garrisons within `GARRISON_RAID_HOPS`;
   - provinces on the friendly major's border first, then empty ones, then the nearest.
6. **Guns.** Artillery at staging with ammo bombards the target (`combat.order_bombard`) and stays at staging while the rest go in.

Some units are left out of planning or treated differently:

- **Hungry units** count for `HUNGRY_SHARE`, on our side and theirs. Units without ammo count for `NO_AMMO_SHARE`.
- **Units on neutral land** march back first to the nearest province our side holds (`_come_home`).
- **Never moved:**
  - HQs, supply columns and militia (`FIELD_TYPES_EXCLUDED`)
  - a naval HQ's guard
  - other nations' units, so Brazil doesn't move Rio Grande do Sul's
  - the player's units, unless `sim.ai_commands_player_army` is set
- **Units that are busy:** in battle, retreating, broken, going by sea or mobilizing.
- **Units already marching to where the plan wants them** are not ordered again, because a new order would restart their mobilization.
- **Orders pass through the commanders** (`sim.ai_order_heeded`, `commanderSchemes.py`), who may stall them.

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `FIELD_TYPES_EXCLUDED` | (4, 5, 6) | Unit types that are not field army: supply columns, HQs and militia. |
| `GATHER_SHARE` | 0.7 | Share of the body's strength that must be gathered before it advances. |
| `GATHER_HOPS` | 1 | A unit this close to staging counts as gathered. |
| `READY_ORGANIZATION`, `READY_MORALE` | 50, 35 | Minimum organization and morale for a unit to attack or raid. |
| `LOCAL_ATTACK_RATIO` | 1.3 | Men needed for each defender in and next to a province before attacking it. |
| `PATIENCE_DAYS` | 7 | Days of gathering, after which the body goes with what is ready if that is enough. |
| `BROKEN_STATUS` | 8 | Unit status of a broken unit, which is left alone. |
| `MERGE_HOPS` | 3 | Units this close to the main body join it. |
| `CAPITAL_RATIO` | 1.5 | Men needed for each enemy soldier in and next to their capital. |
| `MAIN_MARGIN` | 1.5 | The main body keeps this many times what its fight needs. |
| `RAID_HOPS` | 2 | How far a detachment looks for a province to take. |
| `GARRISON_RAID_HOPS` | 1 | How far a garrison looks: only provinces next to it. |
| `NO_AMMO_SHARE` | 0.3 | What a unit with empty pouches counts for (as `combat.NO_AMMO_ODDS`). |
| `HUNGRY_SHARE` | 0.75 | What a hungry unit counts for (as `combat.HUNGRY_STRENGTH`). |
| `ARTILLERY` | 3 | Unit type of guns. |
| `ARMY_SHARE` | 0.3 | An enemy force with this share of their strength is their main army. |

## `WarPlanner(Saveable)`

The planner is saved inside its owner, not as an entity of its own. The owner is an `ArmyAI`, or the simulation when `AIARMY` is on. This is because the player's planner and an AI's planner may plan for the same tag. `_dist_cache` is not saved.

| Attribute | Meaning |
| --- | --- |
| `sim` | The simulation. |
| `tag` | The nation it plans for. |
| `plan` | The last plan as a dict, for the console and the tests. See below. |
| `gathering_since` | The day the army started waiting at the current staging. |
| `_staging`, `_target`, `_main` | The last staging, target and main body. Kept so that the next plan sticks with them when choices are equal. |
| `_dist_cache` | `{(start, safe): {province: hops}}`, cleared before every plan. |
| `_friends` | The root tags of our side, set by each plan. |

**The `plan` dict** holds the following keys:

| Key | Meaning |
| --- | --- |
| `war` | The war's id. |
| `mode` | `advance`, `consolidate` or `defend`. When no plan can be made, it is `no objective`, `no army` or `no road` instead. |
| `strategy` | `capital`, `army`, `border` or `push`. |
| `goal`, `objective`, `target`, `main`, `staging`, `next` | The provinces involved (`target` is the tag of the objective's holder). |
| `defense`, `strength`, `gathered`, `enemy` | The numbers the plan was decided on. |
| `orders`, `raids`, `bombard`, `homecoming` | Lists of `(unit id, province)` for the orders it gave. |
| `garrisons`, `detachments` | Unit ids in each role. |

- **`after_load(ctx)`**: resets the distance cache.
- **`_root(tag)`**: the root nation of a tag, so that a state counts with its country.
- **`_neighbours(province_id)`**: the land provinces next to it.
- **`hop_path(start, goal)`**: the shortest land path (BFS), from start to goal. Returns `[]` when there is none.
- **`_controller(id)`**, **`_owner(id)`**: the root tag of a province's controller or owner.
- **`war()`**: the first active war that our root nation is in.
- **`objective(war)`**: `(province, tag)` to march on, chosen in this order:
  1. The capital of the side leading the war against us (`diplomacy.capital`; a rising's capital is its Main HQ), while they hold it. A power that joined the war later is not marched on, so Brazil's army goes for the rebels and not for Buenos Aires.
  2. Failing that, the province they hold that is nearest our Main HQ, preferring the land of the two leading nations.
  3. Failing that, the location of their biggest unit.
- **`enemy_army(enemies)`**: `(province, men)` of the enemy's main field army. This is the province with the most enemy soldiers in it and next to it (`threat`), leaving out neutral land.
- **`field_units()`**: our own fighting units (see the exclusions above).
- **`hungry(unit)`**: `combat.hungry`.
- **`busy(unit)`**: in battle, retreating, broken, on a sea move or in the mobilization queue.
- **`ready(unit)`**: organization at least 50 and morale at least 35.
- **`destination(unit)`**: where the unit is currently marching, or None.
- **`enemy_strength(war)`**: the enemy's field soldiers. Units we have spotted count in full; the rest are guessed at 80%.
- **`defense(province_id, enemies)`**: enemy soldiers in a province, leaving out supply columns. Hungry soldiers count at 0.75.
- **`distances(start, safe)`**: hops to every land province, cached. With `safe`, the count only passes through land our side holds.
- **`hops(a, b, safe)`**: the distance from a to b, or 999 if there is no way.
- **`power(unit)`**: the unit's soldiers, times 0.3 without ammo and times 0.75 if hungry.
- **`threat(province_id, enemies)`**: `defense` in the province plus its neighbours.
- **`main_body(units)`**: the place with the most soldiers within `MERGE_HOPS` of it, through safe land. When places are equal, the last main body wins.
- **`friendly_major(war)`**: the major power backing our side (`diplomacy.aid_backer`).
- **`friendly_border(major)`**: the land provinces that are not the major's but touch its land.
- **`goal(war, objective, main, strength, enemies)`**: `(strategy, province)`; see "How a plan is made" above.
- **`pick_target(war, objective, strength, main)`**: `(staging, target, defense)` for the next enemy frontier province we can take, or `(None, None, 0)`. A target whose staging can't be reached through our own land is skipped.
- **`_places()`**: `[(province, our field soldiers there)]`.
- **`_order(unit, want, avoid_enemy)`**: moves a unit (`sim.pathing`). It does nothing if the unit is already there or going there, or if the commander doesn't heed the order. Returns True if an order was given.
- **`raid_target(unit, enemies, claimed, reach, border)`**: the enemy province within reach that the unit can take alone and that no other unit has claimed. Provinces on the friendly border come first, then empty ones, then the nearest.
- **`run()`**: makes the day's plan and gives its orders; see "How a plan is made" above. Notes its moves in the debug log (`debug_note("act")`). Returns the plan.
- **`_come_home(abroad)`**: sends each unit on neutral land to one of the 3 nearest provinces our side holds (our own first). It tries a route that avoids the enemy first, then any route.
- **`_nearest_held(start)`**: the nearest province held by our own root nation.
