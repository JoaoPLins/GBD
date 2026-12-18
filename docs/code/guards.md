# guards.py

Places the starting militia ("guards") at the start of a new game: one per populated province of a real nation that has none yet, as big as the province can feed every day. At home they eat the province's food (`Unit.eats_local_food`). The simulation then puts every militia of a nation under its Home Army HQ.

## Values

| Name | Meaning |
| --- | --- |
| `GUARD_MIN_POPULATION` | 10,000: a province with fewer people gets no guard. |
| `GUARD_SHARE` | 0.003: at most this share of the population is under arms as guards. |
| `GUARD_MIN` | 10: a province that can't feed this many gets none. |
| `GUARD_NATION_TYPES` | Nation types that get guards: `nation`, `state`, `province` (not `offmap` foreign powers). |
| `GUARD_SUPLY_DAYS` | 5: days of supply a guard starts with (`suply = soldiers x 5`). |
| `MILITIA` | 6: the militia unit type. |

## Functions

- **`guard_size(province)`**: men for the province's guard: the smaller of `GUARD_SHARE` of its people and what it can feed daily (`province.militia_upkeep()[3]`: farms, the town, local industry). 0 when that is under `GUARD_MIN`.
- **`_army_for(armies, nation_tag)`**: the id of the nation's army group in `armies`, or a new id (the next number, or `"<tag>_army"`) if it has none.
- **`place_guard_units(armies, game_map, nation_manager)`**: goes through the provinces in id order and creates a militia "<province> Guard" in each that belongs to a nation of a guarded type, has `GUARD_MIN_POPULATION` people and no militia from there yet. The unit is ready (status 1), has no commander, and is added to the province's `units_in_here` and `units_from_here`; its men are added to `province_soldiers` (they are raised already, so recruits aren't spent). Returns the new units.
