# startingOOB.py

Starting orders of battle for nations whose army isn't in `starting_units.json`, read from `QgizFiles/starting_oob.json`: Argentina's Main HQ and three divisions, Brazil's federal army in Rio Grande do Sul, and the Brigada Militar.

It runs once at game start, after the naval HQs exist, so every unit made before keeps its id. For each nation it makes the units, wires the tree (the units named in `attach`, such as the Home Army HQ and the naval HQs, go under the new Main HQ) and gives them an officer corps of their own. Everything is rolled on the nation's own seed, and the game's random state is put back afterwards, so adding it changes nothing else.

## Values

| Name | Meaning |
| --- | --- |
| `DEFAULT_OOB_JSON` | `QgizFiles/starting_oob.json`. |
| `OFFICER_MEN` | 100: a unit gets one officer (besides its commander) per 100 men. Same as `simulation.OFFICER_MEN`. |
| `HQ_OFFICER_MEN` | 200: an HQ gets one staff officer per 200 men under it. |
| `ARMY_TYPE` | 1: the people type of an army officer. |

### `starting_oob.json`

Keys starting with `_` are comments. Each nation tag maps to:
- `seed`: the random seed for the nation (default `oob-<tag>`).
- `units`: list of rows, each with `key` (an id other rows refer to), `name`, `location` (province id; also the unit's home), `soldiers`, `type` (1 infantry, 2 cavalry, 3 artillery, 4 column, 5 HQ, 6 militia), `reserve`, `logistics`, `suply` (supply on hand), `status`, `equipment` (`{equipment id: count}`) and `parent` (the key of the unit it is under).
- `attach`: names of units already on the map that go under this nation's Main HQ.
- `officers_spare`: extra officers made beyond the posts, for the Main HQ staff.

## Functions

- **`load_oob(path)`**: reads the file and returns `{tag: spec}`, leaving out `_` keys and anything that isn't a dict. If the file can't be read it prints why and returns `{}`.
- **`build_starting_oob(sim, path)`**: builds each nation's OOB in tag order, skipping nations not in the game and nations that already have a Main HQ. Seeds `random` with the nation's seed and restores the state after. Returns `{tag: [units made]}`.
- **`_build_nation(sim, tag, spec)`**: creates each unit in the nation's army group with no commander, gives it its equipment, and puts it into its province (`units_in_here`, `units_from_here`, the province's soldier count). Then it links each unit under its `parent`, attaches the `attach` units to the Main HQ if they have no parent yet, builds the officer corps and sets each unit's logistics value, consumption and leadership.
- **`_posts(sim, unit)`**: officers a unit takes besides its commander: none for the Main HQ (it takes its staff from the spares), one per 200 men under it for an HQ, one per 100 men otherwise; at least one.
- **`_officer_corps(sim, tag, units, spare)`**: makes enough officers for every command and post plus the spares. Each officer is a man born 1845–1884, from a random unit's home province, with random influence (50–100) and army skill (10–70), a personality of 1–4, party loyalty 30–90 and a party (`_give_party`). It ranks them with `ranks.pyramid_ranks` and then posts commanders, biggest commands first. Each command gets the lowest-ranked officer who fits (best army skill first), promoted if nobody fits. The player's Main HQ is skipped when the player plays this nation (not a state of fiefs), because the player leads it. Then it posts the officers, juniors first (`sim._post_officer`). The rest are left free; `fill_officer_pool` later puts them on the Main HQ's staff.
- **`_give_party(sim, politics, person)`**: in a nation with politics, draws the person's party by their home province's support (each at least 0.1) and their faction with `politics.pick_faction`.
