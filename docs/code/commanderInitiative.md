# commanderInitiative.py

Commanders acting on their own. `CommanderInitiativeMixin` is mixed into `simulation.Simulation` (`self` is the simulation). `docs/game-mechanics/commander_behaviours.md` lists every behaviour.

Personality codes (`person.Personality`): 0 the player, 1 aggressive, 2 defensive, 3 balanced, 4 opportunist.

- **Glory hunting.** At war, an aggressive commander with ambition 60 or more (a roll seeded on the person) may attack without orders (5% a day). Their unit must stand ready beside an enemy force of half its men or fewer. Winning lifts their influence by 5 and the war minister's opinion of them ("Won glory at X"); losing costs that opinion ("A reckless attack at X").
- **Fraternizing.** In a civil war, government commanders who lean to the rebels (their party, or thinking 10 better of the rebel leader than of the president) and stand in or beside rebel units keep a local truce. Orders to attack those rebels cost 20 trust, and the rebels' own orders against them cost the same. Each month a truce holds while the rebels are winning (war score 10 or more), the unit may go over to them (25%).
- **Political generals.** A commander with 60 influence or more who wins a battle campaigns for their party (as a party leader would) and gains 2 influence. Every third victory their faction asks the president for the War ministry, at half the player's chance, and may take it, even from the player.

Every roll is seeded on its own (`random.Random(f"...")`), so the game's random numbers aren't touched.

## Values

| Name | Meaning |
| --- | --- |
| `GLORY_AMBITION` | 60: ambition needed to hunt glory. |
| `GLORY_CHANCE` | 0.05 a day. |
| `GLORY_ODDS` | 0.5: the enemy beside them must have at most half their men. |
| `GLORY_MIN_MEN` | 100: smaller units don't. |
| `GLORY_INFLUENCE` | +5 influence for a won glory attack. |
| `GLORY_OPINION`, `RECKLESS_OPINION` | +10 or -15: the war minister's opinion, for 12 months. |
| `GLORY_DAYS` | 10: a glory attack is forgotten after this many days if no battle came of it. |
| `TRUCE_LEAN` | 10: how much better they must think of the rebel leader than of the president. |
| `TRUCE_PENALTY` | -20 trust for an order that breaks a truce. |
| `TRUCE_SCORE` | 10: the rebels' war score from which truce units may defect. |
| `TRUCE_DEFECT` | 0.25 a month. |
| `POLITICAL_INFLUENCE` | 60: influence needed to be a political general. |
| `POLITICAL_GAIN` | +2 influence a victory. |
| `POLITICAL_ASK_EVERY` | 3: every third victory they ask for the War ministry. |

Saved state on the simulation:
- `glory_attacks`: `{unit id: {person, target province, tick}}`.
- `truces`: `{unit id: {rebels (tag), war (id), since (tick)}}`.
- A political general's `person.victories`: their count of victories.

## `CommanderInitiativeMixin` methods

- **`_initiative_state()`**: makes `glory_attacks` and `truces` if missing.
- **`ambition(person)`**: 0–100, fixed for the person (seeded on their id).
- **`daily_commanders()`**: glory hunting, fraternizing, then the daily graft (`commanderGraft.daily_graft`).
- **`monthly_commanders()`**: truce defections, then the monthly graft.
- **`_neighbour_ids(province_id)`**: the province's neighbours, sorted.
- **`_enemy_men_at(nation, province_id)`**: enemy men there.
- **`glory_hunting()`**: forgets stale glory attacks, then for each ready infantry or cavalry unit of 100+ men that isn't moving, stalled, in battle or naval, led by an aggressive, ambitious commander (not the player) whose country is at war: finds neighbouring non-neutral provinces with an enemy of half its men or fewer, rolls 5%, and sends it against the smallest (`pathing`). Our country's attacks are told to the player. Returns the units sent.
- **`_battle_units(battle)`**: every unit that took part in the battle.
- **`after_battle(battle)`**: called by `combat.CombatManager._end`. Settles glory attacks that ended in this battle, and makes winning commanders with 60 influence political generals.
- **`_glory_result(unit, person, battle, won)`**: the influence and the war minister's opinion for a glory attack, told to the player if it is ours.
- **`_political_victory(person, battle)`**: counts the victory, +2 influence, campaigns for their party (`politics.campaign`), and every third victory asks for the War ministry.
- **`_general_asks_ministry(person, rng)`**: if their party governs, there is no civil war and their faction doesn't hold War: rolls half the player's chance (`politics.ask_ministry_chance`). On success their faction's best candidate becomes war minister; either way it is logged. Returns True, False or None (couldn't ask).
- **`_civil_wars()`**: `(nation, war)` for every active civil war with a rebel side.
- **`_leans_to_rising(person, war, tag)`**: True if they belong to the rising's party, or think more than 10 better of its leader than of the head of state. Never the player.
- **`fraternizing()`**: rebuilds `truces`: each government infantry, cavalry, artillery or militia unit led by someone who leans to the rising, with rebel units in or beside its province. A new truce in our country is told to the player.
- **`_rebel_units_at(rebels, province_id)`**: the rebel nation's units in a province.
- **`truce_penalty(person, unit, destination)`**: `[(reason, trust)]` for an order that would break a truce: our truce unit sent against those rebels, or a rebel unit sent against a government unit in truce with them. Used by `commanderSchemes` when it weighs an order.
- **`truce_defections()`**: monthly. While the rebels' war score is 10+, each truce unit (not the player's own) goes over with 25%: transferred to the rebel nation (`transfer_unit`) under its Main HQ, logged and told. Returns the units gone.
