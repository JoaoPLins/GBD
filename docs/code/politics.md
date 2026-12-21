# politics.py

Covers:

- parties, factions and each nation's politics (bar, tension, ranges);
- character opinions (after Crusader Kings) and the opinion modifiers that fade;
- the player's action and influence points;
- character actions (talk, approach, convert, recruit), with ongoing ones and lobbying the party leader;
- what NPCs do each month;
- the knowledge system (what the player can see about someone);
- revolts, which the simulation turns into a rising.

It also defines the `War` record used everywhere.

`PoliticsManager` is `sim.politics`. It mixes in `GovernmentMixin` (government.py: houses, cabinet, the bar's legislature target) and `ElectionsMixin` (elections.py: presidents, campaigners). The UI is the Politics window (P) and the People window (C).

## Data

**`QgizFiles/politics.json`**:

- **`parties`**: [{id, nation, name, short, color, side ("left"/"right"), base_support, rebel_tag, rebel_name, abstains}].
- **`factions`**: [{id, party, name, color, militancy, weights {person type: weight}, text, navy}].
- **`nations`**: [{tag, ruling_party, balance, tension, revolt_tension, rising_rate, ranges, own_rolls, leaders, legislature, ministries, start_ministries, presidency, player_faction}].
  - `ranges`: [{name, min, max, tension, text}].
  - `leaders`: [{name, family, born, month, nation, home, party, loyalty, influence, type, personality, gender, faction, role}].
- Also "foreign_influence" (read by diplomacy.py).

**`QgizFiles/party_support.csv`**: rows of `province_id, party_id, support[, control]`. The rest of 100% is split evenly among the nation's other parties. Provinces not listed use each party's `base_support`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `DATA_DIR`, `DEFAULT_POLITICS_JSON`, `DEFAULT_PARTY_SUPPORT_CSV` | paths | Data files. |
| `POPULAR_WEIGHT`, `ELITE_WEIGHT`, `GOVERNMENT_WEIGHT` | 0.5, 0.3, 0.2 | The old party bar's target (nations without a legislature): weights for popular support, elite influence and holding the government. |
| `BALANCE_DRIFT`, `BALANCE_NOISE` | 0.15, 2.0 | Monthly share of the gap to the target closed, ± noise. |
| `LOYALTY_DRIFT` | 0.1 | Monthly share of the gap to the loyalty target closed. |
| `OPINION_MODIFIER_LIMIT` | 100 | Opinions are clamped to ±100. |
| `ELITE_TYPES` | (1, 3, 4, 5) | Person types counted as elites (army, politician, agitator, notable). |
| `ADULT_AGE` | 18 | Adults take part in politics. |
| `REVOLT_CHANCE_BY_PERSONALITY` | {1: 40, 2: 5, 3: 15, 4: 25} | % a month an opposition leader rises past revolt_tension, + (tension - threshold) / 2. |
| `PERSONALITY_NAMES` | 0 Player … 4 Opportunistic | Labels. |
| `PERSONALITY_RECEPTIVENESS` | {1: -10, 2: -5, 3: 5, 4: 15} | Added to action chances by the target's personality. |
| `CHARACTER_ACTIONS` | dict | `talk` (7-day cooldown, 1 AP), `approach` (30 d, 1 AP), `convert` (90 d, 1 AP, 25 IP), `recruit` (60 d, 1 AP, 10 IP); each with label and text. |
| `LOBBY_LEADER_AP_PER_DAY` | 0.8 | Lobbying the party leader costs 0.8 AP a day... |
| `LOBBY_LEADER_IP_BASE`, `LOBBY_LEADER_IP_PER_POLITICS` | 1.0, 1/40 | ...and earns 1 + politics / 40 IP a day... |
| `LOBBY_LEADER_OPINION` | 15 | ...and +15 "Lobbies on my behalf" (renewed to 2 months). |
| `NPC_ACTOR_TYPES` | (3, 4, 5) | Politicians, agitators and notables act; faction leaders too. |
| `NPC_ACT_CHANCE`, `FACTION_LEADER_ACT_CHANCE` | 0.12, 0.6 | Monthly chance to act. |
| `NPC_SAMPLE`, `NPC_MIN_CHANCE` | 8, 25 | Candidates weighed; they skip targets under 25%. |
| `AGITATOR_ACT_CHANCE` | 0.5 | Agitators act more often. |
| `AGITATE_TENSION` | 0.25 | + influence / 200 tension per success. |
| `NOTORIETY` | 1 | Influence an agitator gains per success. |
| `RIOT_MIN_TENSION`, `RIOT_MIN_INFLUENCE`, `RIOT_CHANCE` | 50, 30, 0.15 | When an agitator raises a riot instead. |
| `RIOT_TENSION`, `RIOT_LOYALTY`, `RIOT_SUPPORT` | 3, -5, 2 | A riot: tension +3, the home province's people -5 loyalty, their party +2 support there. |
| `ARREST_CHANCE`, `ARREST_INFLUENCE` | 0.25, -10 | A failed agitation may end in arrest (and "Had me arrested" -20 toward the head of state). |
| `POLITICIAN_ACT_CHANCE` | 0.2 | Politicians' monthly chance. |
| `SECURE_INFLUENCE`, `SECURE_OPINION` | 60, 30 | A politician is secure above these. |
| `PATRONAGE_INFLUENCE` | (1, 3) | Influence from favour-trading. |
| `CALM_TENSION` | 0.1 | + influence / 400 tension removed by calming. |
| `DISMISSAL_OPINION`, `DISMISSAL_TENSION` | -10, 2 | Relieving another faction's commander. |
| `AP_BASE_PER_DAY`, `AP_PER_POLITICS`, `AP_MAX` | 0.5, 1/50, 10 | AP regeneration and its cap. |
| `IP_POLITICS_DIVISOR` | 4000 | IP a day from the faction members' summed political skill / 4000... |
| `IP_SIZE_SCALE` | 6 | ...plus the faction's share × 6 × the party leader's regard ((opinion + 100) / 100, 0–2). |
| `FACTION_DOMINANCE` | 0.35 | Above this share, other factions' members get -1 opinion per point of share above it. |
| `CAMPAIGN_COST`, `CAMPAIGN_SHIFT`, `CAMPAIGN_BOOST_MAX` | 50, 4, 20 | Campaigning: the player pays 50 IP for +4% at the next election (up to 20), or for a 4-point bar move without a legislature. |
| `LEADER_CAMPAIGN_CHANCE` | 0.3 | Party leaders campaign monthly (free). |
| `CAMPAIGN_TENSION_CHANCE`, `CAMPAIGN_TENSION` | 0.4, 3 | Any campaign may add tension. |
| `KNOWN_INFO` | 25 | `playerInfo` from which loyalties are known. |
| `KNOWLEDGE_SAME_FACTION`, `_PUBLIC_FIGURE`, `_YOUR_COMMAND`, `_SAME_HOME` | 60, 40, 35, 15 | Knowledge floors. |
| `PUBLIC_INFLUENCE` | 60 | Influence from which someone is a public figure. |
| `REVEAL` | dict | Knowledge each detail needs: party 10, influence 10, rough skills 20, opinion 25, personality 35, faction 40, skills 50, loyalty 50, opinion reasons 50, work ethic 60, thinks_of 60. |
| `UNALIGNED_SHARE` | {0: 0.5, 1: 0.35, 2: 0.45, 3: 0.1, 4: 0.2, 5: 0.25} | Share of each type in no faction. |

## Data classes

- **`Party(Saveable)`**: id, nation, name, short, color, side (-1 left, +1 right), base_support, rebel_tag (its rising's nation tag), rebel_name, leader_id, abstains (takes no seats: Argentina's UCR).
- **`Faction(Saveable)`**: id, party, name, color, militancy (added to members' wish to rise with the party), weights {person type: join weight}, text, leader_id, navy (the navy faction: only naval officers).
- **`ActionResult`**: success, message.
- **`BalanceRange(Saveable)`**: name, min, max, tension (monthly change while the bar is in range), text. `holds(balance)` tests the range.
- **`NationPolitics(Saveable)`**: one nation's politics.

  | Field | Meaning |
  |---|---|
  | `tag`, `parties` | Tag; party ids, left first. |
  | `ruling_party` | Party in government. |
  | `balance`, `tension` | The bar (-100 executive / left … +100 parliament / right); tension 0–100. |
  | `revolt_tension` | 75 by default. |
  | `rising_rate` | Share of a rebel province's supporters who take up arms (0.04). |
  | `ranges` | [BalanceRange]. |
  | `head_of_state` | Person id. |
  | `civil_war` | The War while a rising is on. |
  | `last_target` | The bar's last target. |
  | `own_rolls` | Set-up rolls on each person's own seed. |
  | `houses`, `ministries` | government.py: {house key: seats and terms}, {ministry: person id}. |
  | `campaign_boost` | {party: % added at the next election}. |
  | `coalition` | Other parties in government (power sharing). |
  | `campaigners`, `presidency` | elections.py. |
  | `junta`, `general_election`, `interim` | coups.py and junta.py. |

  Methods: `after_load`, which fills in missing fields; `left_party` / `right_party`; `side_of(party)`, which gives -1 for a party in government, +1 for the opposition and 0 for none; `current_range()`; `opposition()`.
- **`War(Saveable)`**: `SAVE_KIND = "war"`. One war.

  | Field | Meaning |
  |---|---|
  | `id`, `name` | Identity. |
  | `side_a`, `side_b` | Nation tags. |
  | `kind` | "war", "civil", or other kinds set by modules ("claims", "regime", ...). |
  | `started` | (year, month, day). |
  | `nation`, `party_id` | A civil war: the nation that split and the party that rose. |
  | `active` | Still on. |
  | `start_holdings` | {root tag: provinces held at entry} (diplomacy.py). |
  | `interventions` | [(major, side leader, date)]. |
  | `ended`, `terms` | The end date text; the peace terms. |
  | `leaders` | {tag: person id leading that side}. |
  | `winner` | The winning side's leader tag; "" for a white peace. |

  `sides_of(tag)` gives (ours, theirs) or None.

## Functions

- **`_to_int(value, default=0)`**: a forgiving int parse.

## class PoliticsManager(GovernmentMixin, ElectionsMixin, Saveable)

`SAVE_KIND = "politics"`. `NOT_SAVED`: `_leader_specs`, `_player_factions`, `_gov_specs` (static data from the JSON).

| Attribute | Meaning |
|---|---|
| `simulation` | The simulation. |
| `debug_eye` | Debug EYE: the player knows everything. |
| `parties`, `factions` | {id: Party}, {id: Faction}. |
| `nations` | {tag: NationPolitics}. |
| `log` | The last 60 (date, tag, message). |
| `_leader_specs`, `_gov_specs`, `_player_factions` | Static rows per nation. |
| `_faction_shares` | Cached {faction: share of its nation's influence}. |

### Loading and set-up

- **`after_load(ctx)`**: nations from saves made before government.py get their houses and cabinet.
- **`load(json_path)`**: parties, factions and nations. Bad rows are skipped with a message.
- **`load_province_support(game_map, csv_path)`**: sets every province's `party_support` {party: %} and `political_control` (the CSV's control, else the party with the highest support).
- **`setup_people(people_manager, game_map)`**: creates the leaders (on a seeded generator for `own_rolls` nations, restoring the random state), then `_setup_parties`.
- **`_create_leaders(people_manager, politics, specs)`**: creates each leader as an important person with party loyalty 100. They lead their faction and party if none is set; `role "head_of_state"` sets the head.
- **`_setup_parties(people_manager, game_map)`**:
  - **The player**: keeps their party (else the ruling one); their faction comes from player_characters.json, else the nation's `player_faction`, else one picked.
  - **Everyone else**: a party weighted by their home province's support, and a faction (seeded per person for `own_rolls`).
  - **Leaders**: the player leads their faction if `leads_faction`. A faction without a leader takes its most influential adult.
- **`pick_faction(person, party_id=None, aligned=False, rng=None)`**: a faction of the party (never the navy one) weighted by the type's weight. Returns 0 for the unaligned share of the type (unless `aligned`), or when the party has no factions.
- **`faction(id)`**, **`faction_name(id)`**, **`party_factions(party)`**: faction lookups.

### Queries

- **`party(id)`**, **`party_name(id)`**: party lookups; the name is the short one.
- **`country_of(tag)`**: the root nation (a state counts with its nation).
- **`politics_of(tag)`**: the tag's own politics, else its country's.
- **`nation_politics(tag)`**: the tag's own politics only.
- **`_people()`**, **`_person(id)`**: living people; one person.
- **`popular_support(tag)`**: population-weighted support over the nation's own provinces.
- **`elite_support(tag)`**: each party's % of adult elite influence.
- **`balance_target(tag)`**: with houses, `legislature_target` (government.py). Otherwise 2 × (0.5 popular + 0.3 elite + 0.2 government for the right party) - 100.
- **`tension_change(tag)`**: the current range's tension + `exclusion_tension` (government.py).

### Opinions

- **`opinion_breakdown(person, target)`**: [(reason, value)]:
  - Same party +20; same faction +15; our faction's leader +10.
  - Rival party -(10 + tension / 5).
  - Our president +10, or rival president -10.
  - Their faction grows too strong: -(share - 0.35) × 100.
  - Kindred spirit (same personality) +5; clashing temperament (aggressive vs defensive) -10.
  - Stored modifiers `person.opinion_modifiers[target]` = [[reason, value, months left]].
- **`opinion(person, target)`**: the sum, clamped to ±100.
- **`joins_rising(person, rebel_leader, head)`**: opinion(rebel) - opinion(head) - (loyalty - 50) × 1.5, + the faction's militancy if the faction is of the rebel's party. It returns whether that is > 0.
- **`add_opinion_modifier(person, target_id, reason, value, months=12)`**: adds a modifier.
- **`_decay_opinion_modifiers(people)`**: monthly, each modifier loses a month and is removed at the end.

### The month

- **`add_log(tag, message)`**: the log (60 entries), print, and a debug note.
- **`loyalty_target(person, politics)`**: 75 for the ruling party, else max(0, 50 - 0.4 × tension).
- **`monthly_tick()`**: for each nation:
  1. `government_month` (government.py);
  2. the bar drifts toward the target and the tension moves (not during a civil war);
  3. loyalties drift;
  4. the revolt check;
  5. NPC actions;
  6. leader campaigns.

  Then the modifiers decay.
- **`_check_revolt(tag, politics)`**: at or past revolt_tension, an opposition party with a `rebel_tag` and a living AI leader may rise, by personality + half the excess → `simulation.start_civil_war`.

### Faction strength and points

- **`faction_strengths(tag)`**: {faction: summed adult influence}.
- **`faction_share(faction_id)`**: 0–1, cached.
- **`_factions_changed()`**: clears the cache.
- **`ap_per_day(person)`**: 0.5 + politics / 50.
- **`faction_politics_points(faction)`**: summed political skill.
- **`ip_breakdown(person)`**: (skill part, size part, the party leader's opinion).
- **`ip_per_day(person)`**: the skill part + the size part + `state_ip_per_day` (statePolitics: fiefs and vassals).

### Lobbying and daily points

- **`lobby_leader_ip(person)`**, **`party_leader_of(person)`**, **`set_lobbying_leader(person, on)`**: lobbying helpers.
- **`_lobby_leader_day(person)`**: pays AP and earns IP, and renews the leader's modifier. Skipped on a day without AP.
- **`daily_tick()`**: the player's AP (capped at 10) and IP accrue; lobbying and ongoing actions run.

### Campaigning

- **`campaign(person, roll=None)`**: see the values above. Not during a civil war. Logged.
- **`leader_campaigns(tag)`**: each AI party leader campaigns at 30%.

### Ongoing actions

- **`is_ongoing(person, action, target)`**, **`set_ongoing(person, action, target, on)`**: "keep trying" entries `{action, target}` in `person.ongoing`.
- **`_ongoing_done(action, actor, target, result)`**: talk is done once known with `playerInfo` ≥ 60; the others when they succeed.
- **`_run_ongoing(person)`**: daily it tries each entry. An entry is dropped when it is no longer possible, and waits on a cooldown or missing points.

### NPC politics

- **`npc_actions(tag, people=None)`**: the AI adults of the nation's parties who may act:
  - faction leaders at 60%;
  - agitators at 50%;
  - politicians at 20%;
  - other types 3 and 5 at 12%.

  Each chooses and acts, and debug notes record it.
- **`_npc_choose(actor, people, is_leader, politics)`**: (action, target) or None.
  - **Faction leaders**: recruit party mates of other factions.
  - **Agitators**: riot (when they can), else agitate; nothing during a civil war.
  - **Politicians**: `_politician_choice`.
  - **Aggressive or opportunist actors**: convert people of other parties (not during a civil war).
  - **Others**: approach their party or faction leader.

  Targets under 25% chance are skipped (except approaches).
- **`_politician_choice(actor, politics)`**:
  - with the leader's opinion < 30: approach the leader;
  - with influence < 60: patronage;
  - otherwise calm (if there is tension), else patronage.
- **`_solo_chance(actor)`**: 25 + politics × 0.4 + influence × 0.2, within 5–90.
- **`_solo_agitate`**, **`_solo_riot`**, **`_solo_calm`**, **`_solo_patronage`**: see the values above.
- **`_npc_act(action, actor, target)`**: the player's chances and effects, without costs or cooldowns. Notable conversions and recruitments are logged.

### Knowledge (what the player sees)

- **`_today()`**: `tick_count // 24`.
- **`knows(actor, target)`**: private loyalties are known with debug_eye, for oneself, with `playerInfo` ≥ 25, for faction mates, or for important people.
- **`is_public_figure(person)`**: influence ≥ 60, a leader, or an important person.
- **`knowledge(actor, target)`**: max(`playerInfo`, floors). The floors are: same faction 60, public figure 40, same command 35, same home 15.
- **`reveals(actor, target, what)`**: knowledge ≥ `REVEAL[what]`.
- **`_seen_knowledge(actor, target, army=False)`**: an own officer with a rank shows at least rough skills (service records).
- **`seen_value(...)`**, **`view(...)`**, **`sort_value(...)`**: the exact number, rounded to 20 ("~60") when only rough skills are revealed, or unknown ("?"; -1 for sorting).
- **`view_opinion(actor, target)`**: target's opinion of the actor as text ("+12" or "?").
- **`view_faction(actor, target)`**, **`view_party(actor, target)`**: (object or None, label).
- **`faction_known(actor, target)`**: own faction, the faction's leader, a public figure, or knowledge ≥ 40.
- **`leaders_of(person)`**: whether they lead a party or faction (such people refuse to convert or be recruited).

### Character actions

- **`action_cooldown(action, target)`**: days left, from `target.last_action_day`.
- **`same_country(a, b)`**: by root nation.
- **`action_available(action, actor, target)`**: (ok, why). Checks the target is alive and adult and of the same country; convert and recruit rules; cooldown; AP and IP.
- **`action_chance(action, actor, target)`**: %, within 2–95. Charm is politics / 4.
  - talk: 100.
  - approach: 50 + opinion / 2 + receptiveness + charm.
  - convert: 15 + opinion / 2 + 1.5 × receptiveness + charm - (party loyalty - 50) × 0.6.
  - recruit: 35 + opinion / 2 + receptiveness + charm - their opinion of their faction leader / 4.
- **`do_action(action, actor, target, roll=None)`**: pays, sets the cooldown, rolls, applies the effect, logs.
- **`_action_talk`**: the player gains 20–35 `playerInfo`. "Good conversation" +5 (6 months) if the opinion is ≥ 0. Returns `read_person`.
- **`_action_approach`**: +10 info. On success "Befriended" +20 (24 months); on failure "Rebuffed advances" -5 (6 months).
- **`_action_convert`**:
  - **Success**: the target joins the actor's party and faction, with party loyalty 40 and "Brought me over" +10. Their old faction marks them "Turncoat" -30.
  - **Failure**: "Pressured to switch sides" -15.
- **`_action_recruit`**: on success the target joins the faction, with "Brought into the faction" +10. On failure, "Poached" -5.
- **`dismissal_backlash(dismissed, by)`**: relieving another faction's officer gives "Dismissed one of ours" -10 from their faction and +2 tension.
- **`read_person(person)`**: the conversation's summary of where they stand (would they rise, is their loyalty thin, their party loyalty).
