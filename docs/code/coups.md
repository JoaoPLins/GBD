# coups.py

The player's coup against their own government. It covers plotting, firing the coup, its units and ships going over, taking power, and the government keeping its HQs staffed. `CoupsMixin` is mixed into `simulation.Simulation`, so `self` is the simulation.

The UI is the HQ window's Coup tab, which is open only while the player lacks the War ministry. The related modules are:

- coupStrike.py: points, street fighting, the places in the capital, ships;
- junta.py: ruling after the coup;
- aiCoups.py: the officers' own coups, and the government acting against the player's plot.

Every roll uses its own seeded `random.Random`.

**Lifecycle (`self.coup["phase"]`):**

1. `plotting`
2. `discovered`, when the government finds out. The player gets an event: strike now, or give it up.
3. `striking`, for the first 24 hours after firing. Winning takes `COUP_WIN` (55) coup points.
4. `revolt`, if it falls short. The civil war goes on, and if it is won the peace applies the coup's goal (`diplomacy._civil_peace` calls `coup_takes_power`).

The plot ends with `self.coup = None` and an entry in `coup_history`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `COUP_AP` | 1 | AP to approach a commander. |
| `SHORT_ELECTION_MONTHS` | 3 | After a short coup, the general election comes this many months later. |
| `COOLDOWN_MONTHS` | 12 | No plotting for a year after a plot is broken up. |
| `JUNTA_SUPPORT` | 60 | The officers' starting support for the new junta or interim government (junta.py). |
| `PROMISES` | none 0, promotion +15, ministry +25 | A promise's label and its bonus to the join chance. A ministry can be promised only in a long coup. |
| `GOALS` | short, long | Short: depose the government, then elections. Long: the coup group rules as a junta. |
| `EXPOSE_REFUSAL` | 6 | Exposure per refusal, plus (loyalty - 50) / 4 for a loyal commander. |
| `EXPOSE_DENOUNCE` | 15 | More exposure when a commander with loyalty ≥ 70 denounces the plot (50%). |
| `EXPOSE_MONTHLY` / `EXPOSE_DECAY` | 3 / 5 | Each month exposure rises by 3 per conspirator, then falls by 5. |
| `LOYAL_COMMANDER` | 70 | Loyalty at which a refusal may be denounced. |
| `GIVE_UP_MONTHS` | 6 | No plotting for 6 months after giving the plot up. |
| `GIVE_UP_OPINION` | -10 | The conspirators' "Gave up our plot", for 24 months. |
| `HQ_TYPE` | 5 | The HQ unit type. |
| `OBJECTIVES` | close_congress, army_budget, purge, amnesty, censor | (label, effect). See `_objective_appeal` and `_carry_out_objectives`. |
| `OBJECTIVE_ORDER` | tuple | Display and sort order of the objectives. |
| `FOLLOW_LEADERLESS` | 0.75 | Chance a unit with no commander follows its HQ. |
| `FOLLOW_MIN`, `FOLLOW_MAX` | 0.05, 0.95 | Bounds of `follow_chance`. |

## The plot dict (`self.coup`)

| Key | Meaning |
|---|---|
| `nation` | The country plotted against. |
| `goal` | "short" or "long". |
| `objectives` | Chosen objective keys. |
| `members` | {person id str: promise}. |
| `refused`, `refused_terms` | Ids who refused, and the terms they refused ("goal\|objectives"). They can be asked again once the terms change. |
| `exposure` | 0-100. |
| `phase` | See the lifecycle above. |
| `player` | The player's id. |
| `rebel`, `war` | The coup nation's tag and the war's id, after firing. |
| `fired_tick` | The tick the coup was fired. |
| `hq`, `hq_name` | The player's unit, renamed "Main HQ" while the coup lasts, and its old name. |
| `parents` | [[child, parent]] links of the whole order of battle before the coup. |
| `units`, `ships` | Ids of what went over. |
| `sites_held`, `points` | Used by coupStrike. |

Other attributes on the simulation:

- `coup_cooldown` [y, m] and `coup_cooldown_why`;
- `coup_history`, a list of [date, nation, goal, how, members];
- `coup_stayed`, ids of units that stayed loyal at the last roll.

## Functions

- **`_date_after(year, month, months)`**: [y, m], `months` after the given date.

## CoupsMixin

### State and eligibility

- **`coup_state()`**: the plot, or None.
- **`_new_plot()`**: starts a plot dict (goal short).
- **`_coup_politics()`**: (country tag, its NationPolitics).
- **`coup_members()`**: living, free conspirators.
- **`coup_refusal()`**: why the player can't plot, or "". The reasons are:
  - the player is a prisoner;
  - there is no government;
  - the player holds War;
  - there is a civil war;
  - the cooldown is running.

  It always returns "" while striking or in revolt.

### Recruiting

- **`coup_candidates()`**: [(person, unit or ship)], sorted by men. They are:
  - commanders of the country's land units;
  - by the water (`coastal_capital`), also naval HQ units and the captains of warships (not sunk; status 4).

  The player is excluded.
- **`coup_candidate_men(post)`** (static): a unit's soldiers, or a ship's crew aboard.
- **`_head_of_state()`**: the president.
- **`coup_objectives()`**: the chosen objectives.
- **`_objective_appeal(person, key, head=None)`**: what an objective is worth to a commander. Here disloyal = 50 - loyalty and diligent = work ethic - 50.
  - **close_congress**: disloyal × 0.25 - diligent × 0.1, aggressive +4, defensive -4, -10 for a commander of another party. Clamped to -15..12.
  - **army_budget**: +10 for officers (type 1, or job Navy), else +3.
  - **purge**:
    - -25 for the president's own faction.
    - Otherwise -opinion of the president × 0.3 - (loyalty - 60)+ × 0.3, +4 if aggressive. Clamped to -12..15.
  - **amnesty**: +12 for the opposition, else +2. Aggressive -8, balanced +2. -6 for the president's faction.
  - **censor**: disloyal × 0.15 - diligent × 0.1, plus temper (aggressive +5, defensive -5, opportunist +3). Clamped to -10..8.
- **`coup_join_chance(person, promise="none", goal=None, objectives=None)`**: returns (chance, reasons). The chance is the sum / 100, clamped to 0.05-0.9. The reasons are:
  - base 30;
  - (50 - loyalty) × 0.6;
  - opinion of the player × 0.4;
  - -opinion of the president × 0.3;
  - goal fit: ±((loyalty + work ethic) / 2 - 50) × 0.4, + for a short coup;
  - the promise;
  - temper: aggressive +5, defensive -10, opportunist +10;
  - each objective's appeal;
  - the president's faction -15;
  - another party -10;
  - others have joined: +3 each, up to 15.
- **`approach_conspirator(person_id, promise="none", roll=None)`**: 1 AP. Fails if the person already refused the same terms, or if a ministry is promised in a short coup.
  - **Join**: "Plotting with me" +10.
  - **Refuse**: their terms are remembered, and exposure rises. A loyal commander may denounce the plot.
- **`set_coup_goal(goal)`**, **`toggle_coup_objective(key)`**: change the terms, and every member reconsiders.
- **`_coup_terms(state)`** / **`_refused_terms(state, pid)`** (static): the "goal|objectives" key.
- **`_reconsider(state, seed)`**: each member stays with min(0.95, join chance + 0.3). A member who leaves counts as a refusal, with +5 exposure. A ministry promise in a short coup becomes none.
- **`give_up_plot()`**: only while plotting. The members think -10 of the player, and no plotting for 6 months.

### Forces

- **`follow_chance(unit, player=None)`**: returns (chance, reasons).
  - An HQ with no commander: 1.0 (its staff goes over).
  - Otherwise `_person_follow_chance`.
- **`_person_follow_chance(commander, player=None)`**: the chance a commander (or captain) follows their HQ.
  - With no commander: 0.75.
  - A conspirator, or the player: 1.0.
  - Otherwise the sum / 100, clamped to 0.05-0.95, of:
    - 50 (their HQ goes over);
    - (50 - loyalty) × 0.6;
    - opinion of the player × 0.4;
    - -opinion of the president × 0.3;
    - the president's faction -30;
    - the player's party +10, another party -20;
    - temper.
- **`_coup_heads()`**: the units that are sure to go over: the unit the player leads, the conspirators' units, and HQs with no commander. Naval units count only by the water.
- **`_leaderless_hq(unit, tag)`**: whether the unit is an HQ of the country with no living commander.
- **`coup_follow_odds()`**: {unit id: chance}. It walks down from the heads, multiplying each child's follow chance.
- **`coup_units(roll=True)`**: the units that go over.
  - It walks down from the heads with a seeded roll per unit.
  - A unit that stays loyal keeps the units under it.
  - Units that stay are recorded in `coup_stayed`.
- **`_coup_coastal()`**: whether the plotted country's capital is on the water.
- **`coup_ships(roll=True)`**: the ships that go over, each rolled against its odds from `coup_ship_odds` (coupStrike).
- **`coup_odds_summary()`**: (men sure to go over, men expected to, the nation's land men).
- **`coup_forces()`**: (ours, total, share). Before the strike, ours is the expected men; after it, the coup nation's men.
- **`capital_id(tag)`**: the nation's capital province.
- **`coup_fire_refusal()`**: why the player can't strike. They must be plotting, lead a unit, and stand in the capital.

### Firing

- **`fire_coup(force=False)`**: strikes. `force` means the plot was found out, so the player strikes from wherever they are.
  - **The coup nation and war.**
    - It creates the coup nation `<tag>C` (or C2, C3...): "... junta" or "... coup", `rebel_of` the country, the player's party.
    - It creates `War(kind="civil", "Coup of <year>")` with `war.coup` set to the goal, sets the country's `civil_war`, and calls `announce_war`.
  - **Moving over.**
    - It saves the order-of-battle links and transfers the units.
    - The player's unit is renamed "Main HQ", and the links are rebuilt (`_relink`).
    - It flips the ships (`_flip_ships`).
    - It sets the phase to striking, makes the player the coup nation, and registers it.
  - **Afterwards.** It runs a first round of `street_fighting`, then reports the units, men, ships, units that stayed loyal, and the points.
- **`hourly_coup()`**: while striking, each hour:
  - street fighting (from the hour after firing);
  - points: 55 or more wins (`_coup_succeeds`);
  - momentum: wavering units go over (`coup_momentum`);
  - after 24 hours, `_coup_to_revolt`.
- **`_coup_war()`**: the coup's War.
- **`_coup_succeeds()`**:
  - ends the war's battles and restores the HQ's name;
  - the units come home to the nation under their old parents, and provinces held by the coup go back to the nation;
  - captured trains and ships are returned, and the war ends with terms ["coup"];
  - the player goes back to the nation, and `coup_takes_power` runs.
- **`_oob_links()`**: [[child, parent]] for the whole order of battle.
- **`_relink(units, links, top=None)`**: rebuilds the coup's order of battle. Children that stayed loyal are dropped; units under their old parent where that parent came too; the rest under `top`.
- **`_units_home(tag, rebel)`**, **`_restore_links(tag, units)`**: units back to the nation, each under its old parent or the Main HQ. Units that answered to a coup unit stay under it.
- **`_restore_coup_hq()`**: puts back the HQ's old name.
- **`_coup_to_revolt(points)`**:
  - the phase becomes revolt and the war is renamed "Revolt of <year>";
  - the coup's ships put to sea (`_ships_to_sea`);
  - the coup takes the capital if it holds it alone;
  - it logs the point breakdown.
- **`_end_plot(how)`**: appends to `coup_history` and clears the plot.
- **`coup_ended(war, won)`**: called by diplomacy when the coup's civil war ends. A loss costs the player 20 influence. It restores the HQ's name and the links.

### Taking power

- **`coup_takes_power(tag, goal, member_ids, promises=None, objectives=None)`**: the government falls.
  - **The old president**: -40 influence, and "Overthrew my government" -50 for 10 years. The player's party rules, with no coalition.
  - **A long coup**:
    - the senior conspirator (by rank, then influence) heads a junta: `state.junta` = {leader, members, since, support 60, by_player True, used {}};
    - no elections;
    - the bar goes to -90, and tension +25.
  - **A short coup**:
    - the player's faction leader (else the senior conspirator) is interim president: `state.interim` has the same fields;
    - a general election in 3 months;
    - the bar goes to -50, and tension +15.
  - **The cabinet**:
    - a new cabinet, and the player's faction's best candidate takes War;
    - in a long coup, members promised a ministry take interior, economy, foreign and navy, in order.
  - **Rewards**:
    - members promised a promotion go up a rank;
    - every member: "Led the coup with me" +15;
    - the player gains 10 influence.
  - **The objectives**: `_carry_out_objectives`. Returns the text.
- **`_carry_out_objectives(tag, objectives, old_head, leader, player)`**: carries out the promised objectives.
  - **close_congress**: bar -30, tension +10.
  - **army_budget**: `budget["army_pledge"]` +0.15, and the army's share +0.15.
  - **purge**:
    - the old president and their faction's leader are arrested (never the new leader, nor anyone of the player's faction);
    - the faction's people lose 15 influence.
  - **amnesty**:
    - prisoners of the country (except those taken in the purge) go free, back to the staff, and each holds "Freed me" +20;
    - tension -10.
  - **censor**: tension -10.
- **`_faction_head(player, exclude=None)`**: the leader of the player's faction (alive, not the player, not `exclude`).

### The government keeps its HQs staffed

- **`daily_staff_hqs()`**: each day, every HQ with no commander gets one, because an HQ with no commander goes over to a coup whole.
  - **Skipped**: the player's own command, the whole army while the player holds War, the coup nation's HQs, and naval HQs.
  - **Who picks**:
    - the war minister;
    - else the state's president;
    - else the commander of the HQ above, whose pick must be below the chooser's rank.
  - The pick holds "Gave me a command" +5. Returns the HQs filled.

### Monthly: exposure and discovery

- **`monthly_coup()`**: while plotting, each month:
  - dead or jailed members are dropped;
  - the plot is shelved if the player now holds War;
  - exposure += 3 × members - 5;
  - the plot is discovered at exposure 100, or with a chance of exposure / 500 if there are members.
- **`_plot_discovered()`**: the phase becomes discovered, and the player gets an event: "Strike now" (`{"coup": "strike"}`) or "Give it up" (`{"coup": "abandon"}`).
- **`coup_event_choice(choice)`**: carries out the event's choice.
  - **"wait"**: nothing.
  - **"strike_early"** (from aiCoups' event): fires the coup with force while plotting.
  - **"strike"**: fires the coup with force.
  - **Anything else** (abandon):
    - the members are arrested;
    - the player loses 30 influence, and the president holds "Plotted against me" -40 for 5 years;
    - no plotting for 12 months.
