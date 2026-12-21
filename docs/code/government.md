# government.py

This module covers the legislature (two houses, elected by district), the balance-of-power bar between the executive and parliament, the cabinet and its ministers, and which ministries the player controls. `GovernmentMixin` is mixed into `politics.PoliticsManager`, so `self` is the politics manager and `self.simulation` is the sim.

The data comes from `QgizFiles/politics.json`: each nation's `legislature`, `ministries` and `start_ministries`. Presidential elections live in `elections.py`. Every roll uses its own seeded `random.Random`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `ADULT_AGE` | 18 | The minimum age to be a minister. |
| `MINISTRY_TYPES` | (1, 3, 4, 5) | Person types that can be ministers: officer class, politician, agitator(4), notable(5). The comment calls 4 and 5 "notables, engineers". |
| `DEFAULT_MINISTRIES` | war, navy, interior, economy, foreign | Each has a key, a name and the skills that count: war `skill_army`, navy `skill_navy`, interior admin and politics, economy admin, foreign politics. The data may override the name and add `affinity` (a faction id with a claim). |
| `MINISTRY_TEXT` | dict | What each ministry gives the player, shown in the UI. |
| `FACTION_STRENGTH_WEIGHT` | 60 | Added to a minister's score: × the faction's share of influence. |
| `CLAIM_BONUS` | 40 | Added for the faction with a claim on the ministry. |
| `HELD_PENALTY` | 25 | Subtracted per ministry the faction already holds. |
| `PRESIDENT_OPINION_WEIGHT` | 0.5 | × the president's opinion of the candidate. |
| `CLAIM_BROKEN_OPINION` | -25 | Below this opinion of the claiming faction's leader, the president ignores the claim. |
| `RESHUFFLE_CHANCE` | 0.08 | Monthly chance of a reshuffle (never in a civil war). |
| `DISMISSED_OPINION` | -10 | A dismissed minister's opinion of the president, for 24 months. |
| `ASK_AP` / `ASK_IP` / `ASK_COOLDOWN` | 1 / 40 / 90 days | The cost and wait for "Ask for a ministry". |
| `ASK_BASE` | 25 | The base chance, in %. |
| `ASK_REFUSED_OPINION` | -5 | The president toward the player on a refusal, for 6 months. |
| `TOOK_MINISTRY_OPINION` | -15 | The ousted minister and their faction leader toward the player, for 2 years. |
| `LEGISLATURE_WEIGHT` | 0.7 | Bar target: 100 × (1 - 2 × the ruling party's seat share) × 0.7. |
| `WAR_PULL` | -25 | Bar target at war (toward the executive). |
| `HEAD_INFLUENCE_WEIGHT` | 0.2 | Bar target -= (the president's influence - 50) × 0.2. |
| `EXCLUDED_SHARE` / `EXCLUDED_TENSION` | 0.25 / 1.0 | An opposition under a quarter of the seats adds 1 tension a month. |
| `ABSTAIN_TENSION` | 1.0 | Any party abstaining adds 1 tension a month. |
| `ELECTION_NOISE` | 0.1 | Each party's vote in a district is × (1 ± 0.1). |
| `ELECTION_TENSION` / `ELECTION_LANDSLIDE` | 2 / 0.75 | The governing party winning more than 75% of a house adds 2 tension. |

## Functions

- **`_ym(value, default)`**: (year, month) from a list, else `default`.
- **`largest_remainder(weights, seats, minimum=0)`**: shares seats by weight. Each key gets `minimum` first; the rest go by largest remainder, with ties to the earlier key.
- **`dhondt(votes, seats)`**: {party: seats} by D'Hondt. Ties go to the bigger vote, then the lower party id.

## Data kept on a nation's politics (`NationPolitics`, politics.py)

| Attribute | Meaning |
|---|---|
| `houses` | {house key: {name, seats {party: n}, total, term (years), next [y, m], last [y, m]}}. |
| `ministries` | {key: person id}. |
| `coalition` | Extra parties in government (a power-sharing pact). |
| `campaign_boost` | {party: %} from campaigns. Cleared after an election. |
| `campaigners` | Cleared after an election. |
| `balance` | The bar, -100 (executive) to +100 (parliament). |
| `last_target` | The bar's last target. |

## GovernmentMixin

### Data

- **`gov_spec(tag)`**: the nation's block of `politics.json`, from `_gov_specs`.
- **`ministry_specs(tag)`**: the five ministries with data overrides and `affinity`. Empty when the nation has no legislature or ministries.
- **`ministry_name(tag, key)`**: the ministry's display name.
- **`has_government(tag)`**: whether the nation has a cabinet.

### Setup

- **`setup_government(only=None)`**: for each nation with a legislature:
  - builds each house, with `next` defaulting to now + term;
  - elects it (`hold_election(first=True)`);
  - forms the starting cabinet;
  - sets up the presidency (elections.py);
  - sets `last_target`.
- **`_year()`, `_month()`**: the sim's date (1904 and 1 without a sim).

### Districts and elections

- **`districts(tag)`**: a list of districts, each {key, name, population, support {party: %}, deputies (fixed or None), senators, offmap}.
  - Mode "provinces" (Uruguay): one district per province.
  - Mode "states" (Argentina): one per owning state. `district_senators` overrides the senators.
  - Plus `offmap_districts` with fixed seats and support.
- **`_district(key, name, provinces, politics, senators)`** (static): population and support weighted by the provinces' `party_support`.
- **`abstains(party_id)`**: the party's `abstains` flag.
- **`district_votes(tag, district, rng=None)`**: {party: votes} in a district.
  - Votes are support + `campaign_boost` + `district_campaign` (campaigners, elections.py), with noise.
  - Abstainers are left out.
- **`house_seats_by_district(tag, house_key)`**: returns `({district: seats}, districts)`.
  - A `per_district` house (the senate) gives each district its senators.
  - Otherwise `seats` are shared by population (largest remainder, at least 1 each), after the fixed off-map seats.
- **`hold_election(tag, house_key, first=False)`**: D'Hondt in each district, then sums and stores the seats.
  - Unless it is the first election, it sets the next date, logs the result, and adds landslide tension.
  - Returns {party: seats}.
- **`seat_share(tag, party_id)`**: the party's share, averaged over the houses.
- **`_elections_due(tag, politics)`**: holds every house election that is due, then clears the campaigns. A junta holds none.

### The bar

- **`legislature_target(tag)`**: the bar's target, clamped to ±100. It is the legislature term, + `WAR_PULL` at war (or in a civil war), - the president's influence term.
- **`_nation_at_war(tag)`**: in a civil war, or on a side of an active war.
- **`exclusion_tension(tag)`**: monthly tension from an opposition under 25% of the seats, and from abstention.
- **`power_of(tag, party_id)`**: a party's share of power, 0-100.
  - The executive weight is (100 - bar) / 200.
  - Executive = 0.5 × holds the presidency + 0.5 × its share of the cabinet.
  - The legislature is its seat share.

### The cabinet

- **`minister(tag, key)`**: the minister (a Person), or None.
- **`ministry_of(person)`**: the key of the ministry the person holds, or None.
- **`parties_in_power(politics)`**: the ruling party plus the coalition.
- **`_eligible(person, tag, politics, parties)`**: whether someone can be a minister. They must be:
  - alive and not the player;
  - an adult of `MINISTRY_TYPES`;
  - of the country and of a party in power;
  - not the head of state, and not a prisoner.
- **`_minister_score(person, spec, politics, held_by_faction)`**: the president's score for a candidate. It is the average of the ministry's skills, plus:
  - influence / 2;
  - 60 × the faction's share;
  - +40 for the claim;
  - -25 per ministry the faction already holds;
  - 0.5 × the president's opinion.
- **`_held_by_faction(politics, skip_key=None)`**: {faction: ministries held}.
- **`best_minister(tag, key, faction=None, exclude=())`**: the highest-scoring eligible person not already sitting elsewhere (optionally of one faction). Ties go to the lower id.
- **`appoint_minister(tag, key, person, why="")`**: sets the minister. The dismissed minister (if alive and not the player) resents the president. Logs it.
- **`form_cabinet(tag, start=False)`**: fills every ministry. At the start the data's `start_ministries` {key: faction} choose the faction. Otherwise the cabinet is cleared and refilled.
- **`_president_tolerates(tag, politics, faction_id)`**: whether the president's opinion of the faction leader is at least -25.
- **`_claim_holds(tag, politics, key)`**: whether the claiming faction holds the ministry and the president tolerates it.
- **`cabinet_month(tag)`**: vacancies (or ineligible ministers) are filled, the claiming faction first. With 8% (not in a civil war), one unclaimed ministry is reshuffled.
- **`government_month(tag)`**: the monthly round:
  - elections due;
  - presidential elections (`elections_month`);
  - the cabinet;
  - and, unless the player holds the economy, `economy.government_budget`.

### The player and the ministries

- **`_player()`**: the player Person.
- **`player_holds(key, tag=None)`**: whether the player controls the ministry. This is True when the minister is of the player's faction, or when the nation has no such ministry (nobody is above the player). It is False for a player of another country.
- **`ministry_text(key, tag=None)`**: who holds the ministry, in a line for the UI.
- **`ask_ministry_chance(player, key)`**: the chance, clamped to 5-90%. It is the sum of:
  - 25;
  - the president's opinion / 2;
  - 60 × the faction's share;
  - -15 per ministry the faction holds;
  - -20 if the ministry is claimed.
- **`ask_cooldown(player)`**: days left before the player can ask again, from `last_action_day["ask_ministry"]`.
- **`can_ask_ministry(player, key)`**: the player may ask if all of these hold:
  - there is a cabinet;
  - the faction doesn't already hold the ministry;
  - there is no civil war;
  - the player's party is in power;
  - the player has a faction, and it has a candidate;
  - the cooldown is over;
  - they have the AP and IP.
- **`ask_ministry(player, key, roll=None)`**: pays, then rolls 1-100 (seeded) against the chance.
  - **Failure**: the president holds -5 against the player.
  - **Success**: the faction's best candidate takes the ministry. The ousted minister and their faction's leader resent the player.
- **`give_player_ministry(key, tag=None)`**: debug and tests (`MINISTRY` console command). The player's faction takes the ministry outright.

### Risings and peace

- **`new_government(tag)`**: clears the coalition and forms a new cabinet (after a revolution).
- **`share_power(tag, party_id, ministries=("interior", "economy"))`**: a peace with power sharing. The party joins the coalition, and for each listed ministry its most influential candidate (across its factions) is appointed.
