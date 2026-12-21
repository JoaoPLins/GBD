# stateCrisis.py

The ways to a Brazilian state's presidency before its election. `StateCrisisMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. The data comes from `state_politics.json` ("rising", "tension", per state). The UI is the State window's Power tab.

There are three ways:

- **Tension and the rising.**
  - Tension (0-100) is the Maragatos' anger. It drifts monthly toward a target.
  - Past the threshold the opposition may rise, or a Federalist boss or party leader calls the rising.
  - The rising uses the civil-war code: a rebel nation, a `War(kind="civil")` kept by the country, lords and units going over, and volunteers.
- **A coup through the Brigada Militar.**
  - The player approaches lords and officers, then strikes from the capital.
  - Coup points are 40 × the plotters' share of the Brigada, plus the places taken in 24 hours. 55 wins.
- **Succession.** The president falls ill and steps down, or is gone. The governing party's lords then vote for a successor.

The state lives in `self.state_politics[tag]`, shared with statePolitics.py. This module adds the keys "tension", "rising", "ill" and "coup". Every roll uses its own seeded `random.Random`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `TENSION_START` | 25.0 | Starting tension, unless the spec's "tension" says otherwise. |
| `TENSION_DRIFT` | 0.15 | Monthly share of the gap to the target that tension closes. |
| `RISING_THRESHOLD` | 70 | Above it a rising may start by itself: (5 + (tension - threshold)/2)% a month. The spec's `rising.threshold` overrides it. |
| `CALL_RISING_AP` / `_IP` / `_TENSION` | 1 / 50 / 50 | The player's cost to call the rising, and the tension needed. |
| `RISING_RATE` | 0.03 | Volunteers raised as a share of the provinces that rise (spec `rising_rate`). Passed to `_raise_rebels`. |
| `PLOT_AP` | 1 | AP to approach a possible conspirator. |
| `STRIKE_AP` | 1 | AP to strike. |
| `REFUSAL_EXPOSURE` | 8 | Exposure from a refusal. |
| `DENOUNCE_EXPOSURE` | 12 | More exposure when the person who refused likes the president (opinion > 30) and warns them. |
| `MONTHLY_EXPOSURE` | 3 | Exposure per member a month. |
| `FOUND_EXPOSURE` | 60 | At this exposure the plot is found out: the members are arrested. |
| `COUP_WIN` | 55 | Coup points needed. |
| `BRIGADA_POINTS` | 40 | × the plotters' share of the state's fighting men (fief militia excluded). |
| `PLACES` | palace 25, assembly 10, barracks 20 | Places in the capital and their points. |
| `COUP_HOURS` | 24 | Hours the strike lasts. |
| `COUP_COOLDOWN_DAYS` | 365 | Lying low after a failed plot (half that after giving one up). |
| `FEDERAL_GUARD` | 0.5 | Rio's (federal) units in the capital count half as loyal men. |
| `ILL_CHANCE`, `ILL_CHANCE_OLD` | 0.004, 0.02 | The president's monthly chance to fall ill (the second from age 60). |
| `STEP_DOWN_CHANCE` | 0.2 | Monthly chance an ill president steps down. |
| `CANVASS_AP` / `CANVASS_IP` | 1 / 15 | Cost to canvass the party's lords. |
| `FIGHTING` | (1, 2, 3, 5) | Unit types that count as fighting men: infantry, cavalry, artillery, HQ. |

## State keys (in `state_politics[tag]`)

| Key | Meaning |
|---|---|
| `tension` | 0-100. |
| `rising` | The war id of the state's active rising, or None. |
| `ill` | 0 if the president is well, else the months they have been ill. |
| `coup` | {members: {person id str: day joined}, refused: [ids], exposure, found, until (day before which the player can't plot)}. |
| `player_rose` | The war id, set when the player joined the rising. |

## StateCrisisMixin

### Tension

- **`_crisis(tag)`**: the state's dict, with the crisis keys filled in. None for a nation that isn't a state of fiefs.
- **`_rising_spec(tag)`**: the spec's "rising" block: party, tag, name, threshold, rising_rate.
- **`add_state_tension(tag, value)`**: adds to tension, clamped 0-100. Used by smuggling, feuds and the coup.
- **`state_tension(tag)`**: the current tension.
- **`_lords(tag, party=None)`**: the living lords of the state's fiefs, optionally of one party, sorted by id.
- **`_tension_target(tag, state)`**: the tension target, capped at 100. It is the sum of:
  - 20;
  - half the opposition lords' average grudge, max(0, -opinion of the president);
  - +10 while the border war lasts and the border is closed;
  - +10 if the opposition holds under a quarter of the assembly's seats.
- **`monthly_state_crisis()`**: for each state, monthly:
  - drifts the tension;
  - `_check_state_rising`;
  - `_coup_month`;
  - `_succession_month`.

### The rising

- **`state_rising_war(tag)`**: the active War of the state's rising, or None.
- **`_check_state_rising(tag, state, rng)`**: clears a finished rising. Above the threshold it may start one.
- **`_rising_leader(tag)`**: the opposition party's leader if they are alive and free, else its most influential lord.
- **`can_call_rising()`**: the player may call the rising if all of these hold:
  - they are of the rising's party;
  - they are a boss in some region, or the party leader;
  - tension is at least 50;
  - no rising is under way.
- **`call_rising()`**: pays the cost, makes the player the party's leader, starts the rising with the player as leader, and joins it.
- **`start_state_rising(tag, leader=None, ask_player=True)`**: starts the rising.
  - **The rebel nation.** It creates it if needed: tag from the spec, or `<tag>R`. It is of type "rebel", with `rebel_of` the state and `party_id` the party, and its capital is the leader's home.
  - **The war.** It creates `War(kind="civil", side_a=[the state's country], side_b=[rebel], nation=tag, party_id)`, records the leader in `war.leaders`, and calls `announce_war`.
  - **What goes over.** These change controller unless loyal units stand in them:
    - the fiefs of the party's lords (not the player's) who like the leader at least as much as the president;
    - their militia;
    - every other fighting unit whose commander is of the party and likes the leader better.
  - **Afterwards.** It raises volunteers (`_raise_rebels`) and registers the nation. If the player is a family of the state, it asks them to choose (`_offer_rising_choice`).
  - Returns the War.
- **`_offer_rising_choice(tag, war, party_id)`**: an event with "Join the Maragatos" and "Stand with the state". The effect is `{"state": {kind: join_rising / stay_loyal}}`. The player's party's natural choice is listed first.
- **`_join_state_rising(tag, war)`**: the player joins.
  - Their fiefs and militia go to the rebels, and so does the unit they lead (unless it is a fief's militia).
  - They lose the state's squadron (stateNavy).
  - The president holds "Rose against me" -50 for 10 years.
  - The player becomes the rebel nation (`set_player_nation`).
- **`state_event_choice(spec)`**: carries out the event effects of the state systems:
  - `border_close` (borderWar);
  - `feud_terms` (fiefRivalry);
  - `join_rising`;
  - `stay_loyal` (the president +20 for 3 years).
- **`state_rising_ended(war, rebels_won)`**: called by `diplomacy._civil_peace`.
  - **Won**: the leader becomes president, taken from the commander of a rebel HQ of the party if there is one, else `_rising_leader`. Tension goes to 30.
  - **Lost**: tension -30, and each of the party's lords -10 influence.
- **`_new_state_president(tag, state, person, why)`**: sets the governor.
  - It swaps the governing and opposition parties if needed, and makes the person their party's leader.
  - Vassals of the old president now answer to the new one. The new president has no liege; the old one, if they still hold fiefs, becomes the new president's vassal.
  - It clears `ill` and refills the capital's seats (unless the new president is the player), then logs it.

### The coup

- **`state_coup_candidates()`**: the lords and the commanders of the state's fighting units who could be approached. It excludes the player, the president, existing members, prisoners and the dead.
- **`state_coup_join_chance(person)`**: the chance to join, clamped to 5-90%. It is the sum of:
  - 15;
  - opinion of the player / 2;
  - minus opinion of the president / 2;
  - ±10 for the same or another party;
  - +5 per member, up to 25;
  - aggressive +10, defensive -10;
  - minus (loyalty - 50) / 3.
- **`state_approach_conspirator(person_id)`**: 1 AP.
  - It can't be done while lying low, or with someone who refused before.
  - **Success**: the person joins.
  - **Refusal**: +8 exposure. If they like the president (> 30), +12 more, and the president holds "Plots against me" -20.
- **`_coup_month(tag, state)`**: drops dead or jailed members, adds 3 exposure per member, and at 60 the plot fails.
- **`_state_arrest(person, tag, reason)`**: `prisons.arrest`. It removes the "Had me arrested" grudge against the player, since the state arrested them, not the player.
- **`_coup_fails(tag, state, why)`**:
  - the members are arrested;
  - the player loses 30 influence, and the president holds "Plotted against me" -60 for 10 years;
  - the player is relieved of a non-fief command (`_vacate_command`) and loses the squadron;
  - the player lies low for 365 days.
- **`give_up_state_plot()`**: the members hold -10 for 2 years, and the player lies low for 182 days.
- **`_ours_in_capital(tag, state)`**: `(our men, loyal men)` in the capital.
  - Ours: units the player commands, or led by members.
  - Loyal: the state's other units, plus federal units at half.
  - Supply columns are excluded.
- **`_brigada_share(tag, state)`**: the share of the state's fighting men (not fief militia) that is ours.
- **`state_coup_preview()`**: returns `(expected points, share, ours, loyal)`. The places count as their total × min(1, odds × 1.6).
- **`can_strike_state()`**: needs a president who isn't the player, not lying low, and men of ours in the capital.
- **`strike_state_coup()`**: 1 AP. It runs 24 hourly rounds; each hour, for each place:
  - not held: taken with chance 0.5 × odds;
  - held, while the loyal men outnumber ours: lost with chance 0.15 × (1 - odds).

  The odds are fixed for the strike. Points = 40 × share + the places held.
  - **Below 55**: `_coup_fails`.
  - **55 or more**:
    - the president is arrested and the members think +15 of the player;
    - tension +20;
    - the player becomes president.

### Succession

- **`_succession_month(tag, state, rng)`**:
  - **No president, or one dead or jailed**: `run_succession`. The exception is the player as president, whose own fate is handled elsewhere.
  - **The player is president**: nothing happens.
  - **Ill**: steps down with 20%.
  - **Well**: falls ill with 0.4% (2% from age 60).
- **`governor_falls_ill(tag)`**: sets `ill`, and logs it.
- **`succession_standings(tag)`**: returns `[(person, votes, score)]`, best first.
  - **Candidates.**
    - The governing party's politicians (type 3) of the state, its lords, and the player if they are of the party. The president is excluded.
    - The top 8 by influence, plus the player.
  - **Votes.** Each lord of the party votes for the candidate they rate best by opinion + influence / 4. A lord doesn't vote for themselves.
  - **Score.** votes × 8 + influence.
- **`run_succession(tag, why)`**: makes the top candidate president. Returns them.
- **`canvass_party()`**: 1 AP and 15 IP, only for a member of the governing party who isn't president. Every lord of the party gets "Canvassed me for the succession" +10 for 12 months. Returns the player's place.
- **`crisis_lines(tag)`**: debug lines for the `STATE` console command: tension, rising, ill, the plot, and the top 4 of the succession.
