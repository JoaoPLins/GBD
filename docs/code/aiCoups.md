# aiCoups.py

The officers' own coups, and how the player can defuse them. The same module also has the government moving against the player's own plot. `AiCoupsMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. `monthly_ai_coups` runs once a month, and every roll uses its own seed, so it takes nothing from the game's random numbers.

**Pressure** (`coup_pressure`) is the nation's tension, plus whatever a coup government's support falls short of `junta.LOW_SUPPORT` (35).

**A plot's life:**

1. **Start.** Past `START_PRESSURE` (45), a plot starts with a chance of (pressure - 45) / 150 a month, at most 40%. Its leader is a commander under 40 loyalty who is not the player, not a conspirator of the player's, not the head of state and not of the president's faction. Among those, the pick favours the least loyal and most influential, with a bonus for aggressive and opportunist commanders.
2. **Recruiting.** Each month the plot recruits up to two commanders under 55 loyalty. Each one's chance is 0.10 + (50 - loyalty)/200 + opinion of the leader/300 + (pressure - 50)/300, at most 0.6.
3. **Exposure.** Exposure grows by 4 × (1 + members). From 25 the plot is known, and a rumour goes into the politics log.
4. **Striking.** The plot strikes when its expected points reach 50 (and it has members), or when exposure reaches 70. The rolls work as follows:
   - The plotters' units go over.
   - Each unit under one that went over follows by its commander's chance (`_plot_follow_chance`).
   - At 55 points (`coupStrike.COUP_WIN`) the government falls (`_ai_coup_takes_power`). Short of that, the plotters are arrested and tension rises by 10.
5. **Defusing.** Once the plot is known:
   - If the player is in power, an event lets them defuse it.
   - Otherwise the government arrests the plotters, at a 50% chance a month, and the plotters may strike first.
6. **Removal.** Relieving a plotter of a command, whoever does it, makes the plot strike at once 40% of the time (`commander_removed`).

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `START_PRESSURE` | 45 | Pressure from which a plot may start. |
| `START_MAX` | 0.4 | The highest monthly chance that a plot starts. |
| `PLOT_LOYALTY` | 40 | A plot's leader must be under this loyalty. |
| `JOIN_LOYALTY` | 55 | Recruits must be under this loyalty. |
| `RECRUITS_A_MONTH` | 2 | The most commanders a plot recruits in a month. |
| `EXPOSE_PER_PLOTTER` | 4 | Exposure added each month per plotter (the leader counts). |
| `KNOWN_AT` | 25 | Exposure at which the plot becomes known. |
| `DESPERATE_AT` | 70 | Exposure at which the plot strikes, ready or not. |
| `STRIKE_AT` | 50 | Expected coup points at which the plot strikes. |
| `GOV_ARREST` | 0.5 | Monthly chance that the government moves on a known plot when the player isn't in power. |
| `ARREST_FIRST`, `ARREST_FIRST_EACH` | 0.2, 0.08 | Chance that the plotters strike before the arrest: 20% plus 8% per plotter. |
| `RELIEVE_FIRES` | 0.35 | Chance that relieving the ringleader makes them strike early. |
| `REMOVED_FIRES` | 0.4 | Chance that a plotter losing a command makes the plot strike at once. |
| `EARLY_FACTOR` | 0.85 | Coup points are multiplied by this when the plot strikes unready. |
| `ARREST_AP`, `ARREST_IP` | 1, 20 | Cost of "Arrest them". |
| `RELIEVE_AP` | 1 | Cost of "Relieve the ringleader". |
| `COMPROMISE_IP` | 30 | Cost of "Seek a compromise". |
| `SUSPECT_FROM` | 20 | For the player's own plot: the exposure from which the government suspects someone. |
| `AI_JUNTA_ELECTIONS` | 24 | Months before an AI junta calls an election, which it does once tension is under 30. |

**A plot** (`sim.ai_plots[tag]`) is a dict with these keys:

| Key | Meaning |
| --- | --- |
| `leader` | The ringleader's person id. |
| `members` | Ids of the other plotters. |
| `since` | `[year, month]` the plot started. |
| `exposure` | 0 to 100. |
| `known` | True once exposure has reached 25. |
| `warned` | True once the player has had the defuse event. |

## Functions

- **`_cap(value, low, high)`**: clamps a value between two bounds.

## `AiCoupsMixin`

**State**

- **`_plots()`**: the `ai_plots` dict, created if missing.
- **`ai_plot(tag)`**: the nation's plot, or None.
- **`_plot_people(plot)`**: the plot's leader and members who are alive and not prisoners.
- **`player_in_power(tag)`**: True if the player is of this country and holds the War ministry, or heads their own coup government.
- **`_army_commanders(tag)`**: `(person, unit)` for every army unit of the country (not the navy) that someone alive and free leads.
- **`coup_pressure(tag)`**: see above.

**Monthly**

- **`monthly_ai_coups()`**: for each nation with politics that has a government (or a junta) and is not a rebel nation:
  - It runs the AI junta's month.
  - Unless there is a civil war or the player's own coup is striking there, it starts a plot or moves the existing one on.
  - Then it runs `_suspect_players_plot`.
- **`_ai_junta_month(tag, state)`**: an AI junta that has ruled 24 months, with tension under 30, calls a general election 6 months away and becomes an interim government.
- **`_plot_candidates(tag, plot)`**: commanders who could lead or join a plot. It leaves out the player, the player's conspirators, those already in this plot and the head of state. To lead a new plot, members of the president's faction are also left out.
- **`_maybe_start_plot(tag)`**: may start a plot (see "A plot's life" above). Returns the plot or None.
- **`_plot_month(tag, plot)`**: one month of a plot.
  - **Leadership.** If the leader is gone, a new one is chosen, or the plot breaks up.
  - **Growth.** The plot recruits, its exposure grows, and it becomes known at 25.
  - **Striking.** It strikes if it is strong enough, or if exposure reaches 70.
  - **Once known**, one of two things happens:
    - If the player is in power, they get the defuse event (once).
    - Otherwise the government may move on it (`_arrest_plot`).

**Strength**

- **`_plot_follow_chance(commander, leader, head)`**: the chance, from 0.05 to 0.95, that a unit follows its parent into the plot.
  - A unit with no commander follows at 0.75. The player's unit never follows, because the player decides for themselves.
  - Otherwise the chance is (50 + the terms below) / 100:

    | Term | Value |
    | --- | --- |
    | Commander's loyalty | + 0.6 × (50 - loyalty) |
    | Opinion of the plot's leader | + 0.4 × opinion |
    | Opinion of the head of state | - 0.3 × opinion |
    | Of the head of state's faction | - 30 |
    | Same party as the leader | + 10 (otherwise - 20) |
    | Personality | aggressive + 5, defensive - 10, opportunist + 10 |

- **`_plot_forces(tag, plot, rng)`**: returns `(coup men, all men, coup men in the capital, loyal men there, ids of the units that go)`. It covers the land units of the country (not the navy, not supply columns).
  - The plotters' units go over for certain.
  - The chain then runs down the order of battle from them, using `_plot_follow_chance`.
  - Without `rng`, chances multiply down the chain, which gives the expected numbers.
  - With `rng`, each unit is rolled. A unit that stays loyal keeps the units under it.
- **`_plot_points(tag, forces)`**: the plot's coup points, using the weights from `coupStrike`.
  - Army share: `ARMY_WEIGHT` (or `INLAND_ARMY_WEIGHT` for an inland capital) × the coup's share of the men.
  - Capital: if the coup outnumbers the loyal men in the capital, add `CAPITAL_POINTS` + `SITES_WEIGHT` × its share of the men there.
- **`_expected_plot_points(tag, plot)`**: the plot's points from the expected forces.

**Striking**

- **`ai_coup_strike(tag, early)`**: the plot strikes. The forces are rolled (×0.85 if `early`). At 55 points or more the coup takes power; below that it fails. The result is logged, and the player is told if it is their country. Returns `(won, text)`.
- **`_ai_coup_takes_power(tag, plot)`**: the leader heads a junta.
  - **The old regime.** The old head of state loses 40 influence and gets "Overthrew my government" (-50 for 10 years) against the leader.
  - **The new regime.** The ruling party becomes the leader's party with no coalition. The leader is head of state, and `junta` = {leader, members, since, support 60, by_player False, used {}}. Interim, elections and campaigners are cleared.
  - **Politics.** The bar goes to -90 and tension rises by 25. There is a new government, and the best War minister of the leader's faction is appointed.
  - **The player.** The player's own plot in that country is shelved. If the player is of that country they lose 10 influence, or 25 if it was their junta that fell.
- **`_ai_coup_fails(tag, plot)`**: every plotter is arrested (`prisons.arrest`, "a failed coup"), tension rises by 10, and the plot is deleted.
- **`_tell_player(text)`**: adds the text to `player_messages`.

**Breaking a plot**

- **`_ai_plot_broken(tag, why)`**: deletes the plot and logs why.
- **`_next_ringleader(tag, plot)`**: the highest-ranked (then most influential) remaining plotter leads, and exposure halves. With fewer than 2 plotters left, the plot breaks up. Returns True if the plot goes on.
- **`_arrest_plot(tag, plot, rng)`**: the government moves to arrest the plotters. With a 20% + 8% per plotter chance they strike first (early), returning `"strike"`. Otherwise all are arrested ("plotting a coup"), returning `"arrested"`.
- **`commander_removed(person, by)`**: called whenever someone loses a command.
  - **If they were in an AI plot:** with a 40% chance the plot strikes early. Otherwise, if they were the leader, the next ringleader takes over.
  - **If they were one of the player's conspirators,** removed by someone other than the player: the player gets the "strike now" event.

**Events**

- **`_offer_defuse(tag, plot)`**: the event "A plot among the officers". It names the leader, the number of commanders and the expected points, and offers four answers:
  - Arrest them.
  - Relieve the ringleader.
  - A compromise ("Make concessions to the officers" under the player's own junta).
  - Ignore it.

  Each option's effect is `{"ai_coup": [tag, choice]}`.
- **`ai_coup_event_choice(tag, choice)`**: carries out the player's answer and returns `(ok, text)`.
  - **arrest** (1 AP, 20 IP): `_arrest_plot`.
  - **relieve** (1 AP): 35% the leader strikes early. Otherwise the leader is demoted (`_demote`) and the next plotter leads, or the plot falls apart.
  - **compromise** (30 IP): `_compromise`.
  - **ignore**: nothing happens.
- **`_demote(person, by)`**: the person is relieved to the staff if they lead a unit, loses one rank (`ranks.set_rank`), and gets "Demoted me" (-30 for 36 months) against `by`.
- **`_compromise(tag, plot, player, rng)`**: meets the plotters' grievances.
  - **The concession.** Under the player's junta, its support rises by 15. Otherwise the army's share of the revenue rises by 5 points (`economy.set_rate`).
  - **Loyalty.** Every plotter gains 10 loyalty.
  - **Dissolving.** The plot dissolves with a chance of 0.5 + the leader's opinion of the judge / 200 (0.1 to 0.9). The judge is the player under their own junta, or the head of state.
- **`_offer_early_strike(person)`**: the event "A conspirator is relieved", which offers to strike now (`{"coup": "strike_early"}`) or wait.
- **`_suspect_players_plot()`**: acts on the player's own plot (`coups.py`) while it is plotting with exposure of 20 or more.
  - Each month there is an exposure/200 chance that the government relieves and demotes the least loyal conspirator who leads an army unit.
  - The demotion is done "by" the War minister and logged, then `commander_removed` follows.
  - Returns the person demoted, or None.
- **`ai_coups_summary()`**: one line per plot for the debug console's `COUP`: leader + members, exposure, whether it is known, and the expected points.
