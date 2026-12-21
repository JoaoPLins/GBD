# commanderGraft.py

Commanders working for themselves. `CommanderGraftMixin` is mixed into `simulation.Simulation` (`self` is the simulation). `docs/game-mechanics/commander_behaviours.md` lists every behaviour. Each roll has its own seed.

- **Hoarding.** A defensive commander, or an opportunist under 50 loyalty, keeps more than they need. Their unit asks the logistics for supply sooner (with four days' worth left instead of two) and for twice as much (six days), and for ammo once a tenth of the load is spent. The planner sees a shortage that isn't there. The logistics manager asks `hoards(unit)`.
- **Selling army goods.** Monthly (15%), an opportunist under 40 loyalty in one of our provinces with army stores sells off a share: up to 5% of the rifles (100 at most) and 10% of the supply (500 at most) vanish, and half their worth turns up in the commander's wealth. A quarter of the time it is traced.
- **Leaking positions.** At war, a commander who leans to the enemy tells the enemy where we are: every hour the enemy units in and beside their province see their unit and the friendly units with it. Leaning means being of the enemy's party, or, with loyalty under 50, thinking 20 better of the enemy's leader than of their own. Each month it may be traced (15%).
- **Inflated reports.** After a battle where an opportunist commanded one of the player's units, the report gives our losses at 60% and the enemy's at 150%, and the Diplomacy window's war score counts those numbers. Thirty days later the truth comes out: the player is told, and the war minister and the player's faction's officers think 15 less of the commander ("Lied in the reports").
- **Requisitioning for themselves.** Monthly (30%), an aggressive or opportunist commander under 60 loyalty, standing in their home province, takes food for their men from the estancias of owners they dislike (up to 300 from each), unpaid, and spares their friends'. The owner loses its worth and holds it against the commander ("Requisitioned my goods").
- **Tracing.** When the player's army is involved and the player holds War, an event asks whether to arrest; otherwise the government arrests the commander.

## Values

| Name | Meaning |
| --- | --- |
| `HOARD_LOYALTY` | 50: an opportunist under this hoards. |
| `SELL_LOYALTY`, `SELL_CHANCE` | An opportunist under 40 loyalty sells with 15% a month. |
| `SELL_RIFLES` | (5%, 100): share of the rifles stored, and most rifles. |
| `SELL_SUPPLY` | (10%, 500): share of the province's supply, and most supply. |
| `SELL_CUT` | 0.5: share of the worth the seller pockets. |
| `SELL_TRACED` | 0.25: chance a sale is traced. |
| `STORE_BUILDINGS` | Building types that are army stores: 10 warehouse, 5 army base, 9 fort. |
| `LEAK_LEAN`, `LEAK_LOYALTY` | 20 better opinion of the enemy's leader, with loyalty under 50. |
| `LEAK_TRACED` | 0.15 a month. |
| `INFLATE_OURS`, `INFLATE_THEIRS` | 0.6 and 1.5: the factors on reported losses. |
| `INFLATE_DAYS` | 30: days until the truth comes out. |
| `LIED_OPINION` | -15 for 12 months. |
| `GRAB_LOYALTY`, `GRAB_CHANCE` | Under 60 loyalty, 30% a month. |
| `GRAB_PER_ESTANCIA` | 300 food at most from each estancia. |
| `GRAB_OPINION` | -20: the owner's opinion of the commander, 12 months. |
| `ESTANCIA` | 4: the estancia building type. |

Saved state on the simulation:
- `inflated_reports`: list of `{war, tag, hidden (our losses hidden), extra (enemy losses added), until (tick), person, battle (name), reported, real}`.
- `leakers`: `{unit id: enemy tag}`, rebuilt daily.

## `CommanderGraftMixin` methods

- **`_graft_state()`**: makes `inflated_reports` and `leakers` if missing.
- **`_commander_of(unit)`**: the unit's living commander, if not the player.
- **`_is_players(unit)`**: True if the unit is of the player's country.
- **`daily_graft()`**: finds leakers and lets old lies come out.
- **`monthly_graft()`**: sales, requisitions, tracing of leakers.
- **`hoards(unit)`**: True if the commander hoards.
- **`_traced(unit, person, crime, text)`**: a scandal. If it is the player's army and they hold War, an event offers "Arrest them" or "Let it pass" (returns "asked"). Otherwise the government arrests them (`prisons.arrest`; the player is told if it is their country; returns "arrested").
- **`_rifle_ids()`**: equipment ids of rifles (type 1).
- **`sell_army_goods()`**: the monthly sales (above). Rifles are valued at their cost x 0.15, supply at `economy.price("supply")`. Returns the records `{person, unit, rifles, supply, traced}`.
- **`requisition_for_themselves()`**: the monthly requisitions (above). The food goes into the unit's supply and out of the province's food and fresh food. Supply columns don't do it. Returns `{person, unit, food, victims}` records.
- **`_enemy_leader(enemy)`**: whom the enemy follows: a rising's party leader (`extra["party_id"]`), else its head of state.
- **`_own_head(tag)`**: our head of state.
- **`leans_to_enemy(person, unit, enemy)`**: the leaning rule above.
- **`_enemies_of(tag)`**: tags on the other side of the country's active wars.
- **`find_leakers()`**: rebuilds `leakers` from every non-naval unit's commander.
- **`_reveal(spotter, unit)`**: marks the unit as spotted by the spotter (`units_spoted`, `spotting_quality`, `spoted_by`). True if it wasn't before.
- **`hourly_leaks()`**: every hour, the enemy units in and beside a leaker's province see the leaker's unit and the friendly units with it.
- **`trace_leakers()`**: 15% a month for each leaker to be traced.
- **`battle_report_inflation(battle)`**: called by `combat._end`. For the player's side of a battle where an opportunist commanded one of its units, records an inflated report and returns `{side: (0.6, 1.5)}` for the report's numbers. Nothing if there was nothing worth lying about.
- **`reported_war_score(war, ours)`**: the war score as the player's reports have it: the losses part worked out again with the hidden and added losses (`diplomacy.SCORE_LOSSES` x (theirs - ours) / (theirs + ours + 200)), the difference added to the score (kept -100 to 100). Returns `(score, parts)`.
- **`reports_come_out()`**: reports past their day come out: the player is told the real numbers, and the war minister and the player's faction's posted officers think less of the liar.
