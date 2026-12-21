# commanderSchemes.py

Covers what commanders do with their orders and their posts. `CommanderSchemesMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. The full list of behaviours, built and planned, is in `docs/game-mechanics/commander_behaviours.md`.

The module covers four areas:

- **Orders.** Every move the player gives a unit goes through its commander's trust (`order_unit_move`). At 50 or more the unit obeys. Below that the commander may stall, lose the order or refuse it.
- **Postings.** A commander may report sick, or ask to be excused, rather than take a command they don't want. A commander may also keep the men in the field when told to demobilize.
- **The AI's orders.** The war AI's moves go through the same trust, measured against the war minister.
- **Border provocations.**
  - The "foreign hand": an incident meant to bring in the major power that backs the commander's faction.
  - The "war party": an incident meant to push the commander's own government into pressing its claims.

Every roll uses its own seeded `random.Random` (`_scheme_rng`, or a seed string built from the ids and the tick, day or month), so a save and load replays the same results.

## Values

| Name | Value | Meaning |
|---|---|---|
| `OBEY_TRUST` | 50 | At this trust or more the order is carried out at once. |
| `REFUSE_TRUST` | 20 | Below this the commander may refuse outright (50% roll), or lose the order whatever their personality. |
| `STALL_HOURS` | {1: (6,12), 2: (12,36), 3: (8,24), 4: (12,48)} | How long a stalled order waits, in hours, by personality (randint range). |
| `LOST_REPORT_HOURS` | 24 | Hours before the player is told a "lost" order never arrived. |
| `PERSONALITY_ORDER` | {1: (15,-15), 2: (-15,10), 3: (0,0), 4: (-5,-5)} | Trust added for (an attack, falling back), by personality: aggressive, defensive, balanced, opportunist. |
| `OWN_PARTY_ATTACK` | -25 | Trust when the attack is against enemy units of the commander's own party. |
| `OTHER_PARTY` | -10 | Trust when the commander's party is not the player's. |
| `PROVOKE_CHANCE` | 0.20 | Monthly chance that an eligible commander stages an incident. |
| `PROVOKE_REGARD` | -10 | Regard lost per incident, multiplied by the number of incidents in the window (the modifier lasts 12 months). |
| `PROVOKE_INFLUENCE` | 5 | The major's influence in the country, per "foreign hand" incident (capped at 100). |
| `PROVOKE_PRESSURE` | 10 | Added to the major's intervention pressure (`incursions.pressure`) while the country is at war. |
| `PROVOKE_WINDOW_DAYS` | 365 | Window over which incidents are counted. |
| `PROVOKE_INCIDENTS` | 3 | Incidents in the window before a war can follow. |
| `PROVOKE_HOSTILITY` | -40 | The major's regard must be at this or worse for a regime-change war. |
| `PROVOKE_WAR_CHANCE` | 0.35 | Chance of war per incident once the conditions hold. |
| `PROVOKE_TRACED` | 0.30 | Chance an incident is traced to its commander. |
| `CLAIMS_POWER` | 1.5 | A war party's country must be this many times stronger than the neighbour. |
| `RIVAL_OPINION` | -30 | Opinion below which another commander in the fight counts as a rival. |
| `RIVAL_PENALTY` | -30 | Trust lost when a rival is fighting at the destination. |
| `ILL_DAYS` | (3, 10) | Days a commander reports sick. |
| `FAR_FROM_HOME` | 4 | A posting more than this many provinces from home is unwanted. |
| `UNWANTED_OPINION` | 20 | Below this opinion of the appointer, an unwanted posting may be dodged. |
| `EXCUSED_OPINION` | -30 | Below this the commander may ask to be excused instead of reporting sick. |
| `DEMOB_TRUST` | 70 | Below this trust (against the march home) a demobilization may be held up. |
| `DEMOB_DAYS` | (7, 21) | Days the men are kept in the field. |
| `DEMOB_REASONS` | list | Reasons given for not standing down. |
| `AI_STALL_TRUST` | 40 | Below this trust a war AI order may be sat out for the day, with a chance of (40 - trust) / 40. |
| `STALL_REASONS` | dict by personality | Reasons for a stall, picked at random. |
| `REFUSE_REASONS` | dict by personality | The reason for a refusal. |
| `INCIDENTS` | list | Descriptions of border incidents. |

## State (created by `_schemes_state`, saved with the simulation)

| Attribute | Shape | Meaning |
|---|---|---|
| `stalled_orders` | {unit id: {destination, due (tick), reason, commander, rival?, kind?, status?}} | Orders waiting to be carried out. Demobilizations held up have `kind: "demobilize"` and `status` (the status to give on standing down). `rival` is the id of a rival fighting at the destination. |
| `lost_orders` | {unit id: {destination, report (tick), commander}} | Orders the commander "never received". At `report` the player is told. |
| `provocations` | list of {by, at, against, nation, faction, unit, tick, traced, text, war, kind} | The last 50 border incidents. `war` holds the war's text if one followed. `kind` is "foreign hand" or "claims". |
| `absent_commanders` | {unit id: {person, until (tick), why}} | Commanders who reported sick and haven't taken up their command yet. |

## CommanderSchemesMixin

### Orders

- **`_schemes_state()`**: creates the four state containers if they are missing (older saves), and returns self.
- **`_commander_name(person)`**: "title name familyName".
- **`_scheme_rng(what, *keys)`**: `random.Random` seeded with "scheme-what-keys-tick".
- **`order_trust(unit, destination)`**: returns `(trust, parts)`, where `parts` is a list of `(reason, value)` pairs.
  - Trust is 100 with no commander, or when the player commands the unit.
  - Otherwise it is the sum of:
    - loyalty / 2;
    - (50 + opinion of the player) / 2;
    - the personality's attack or fall-back value, depending on the order kind;
    - `OWN_PARTY_ATTACK`;
    - `OTHER_PARTY`;
    - `RIVAL_PENALTY`;
    - whatever `truce_penalty` (commanderInitiative: local truces with rebels) adds.
- **`_rival_in_fight(person, unit, destination)`**: returns a commander of the same root nation, fighting in an active battle at the destination, whom the person rates below `RIVAL_OPINION`. Returns None if there is none.
- **`_enemy_units_at(nation, province_id)`**: units in the province at war with `nation`.
- **`_order_kind(unit, destination)`**: what kind of order this is.
  - `"attack"`: the destination holds enemies or enemy-controlled land.
  - `"fall back"`: there are enemies where the unit stands.
  - `"move"`: anything else.
- **`_against_own_party(person, unit, destination)`**: True when enemy units at the destination belong to the person's party.
- **`_unit_party(unit)`**: the party of a unit.
  - A rebel or coup nation's `extra["party_id"]`.
  - Otherwise its commander's party.
  - 0 if neither.
- **`order_unit_move(unit_id, destination)`**: the player's move order. It drops any older stalled or lost order first, then goes through these steps:
  1. A commander still absent (reported sick): the order waits until they arrive. Returns `"stalled"`.
  2. Trust ≥ 50: the unit moves.
  3. Trust < 20, with 50%: the order is refused. Returns `"refused"`.
  4. An opportunist, or trust < 20, with a chance of (50 - trust) / 60: the order is lost. The player is told after `LOST_REPORT_HOURS`. Returns `"lost"`.
  5. With a chance of (50 - trust) / 30: the order is stalled for `STALL_HOURS`, with a reason. If a rival is fighting at the destination, the reason becomes "is in no hurry to help". Returns `"stalled"`.
  6. Otherwise the unit moves.

  It returns `(outcome, text)`, where outcome is one of moving, stalled, lost, refused or none.
- **`_carry_out_move(unit, destination)`**: tries `self.pathing` (by land) first.
  - If there is no land route, no `path_refusal` and the unit isn't already there, it tries `order_sea_move` (troopMoves).
  - Returns `("moving"|"none", text)`.
- **`hourly_orders()`**: the hourly check of waiting orders.
  - Stalled orders that are due are carried out.
    - They are skipped if the commander changed, or the unit is quartered, mobilizing or at sea.
    - Demobilizations call `_demobilize_one`.
    - A rival order whose battle is over says it "will arrive after the battle".
    - If no route is found, the player is told.
  - Lost orders that are due are reported.
  - Absent commanders whose time is up take up their command; the player hears of it for their own nation.
- **`_province_label(province_id)`**: the province's name, or its id.

### Postings: feigned illness

- **`_hops_between(start, goal, limit=12)`**: a breadth-first count of provinces over `nearby_provinces` (land and water alike). None past `limit`.
- **`unwanted_posting(person, unit)`**: why the person doesn't want this command, or "" if they don't mind.
  - "a smaller command than the one they have": they already lead a bigger unit, measured by `command_men`.
  - "far from home": more than `FAR_FROM_HOME` provinces away, or out of reach.
- **`posting_reluctance(person, unit, by)`**: the answer to an appointment, as `(answer, days, why)`.
  - It applies only when the appointer `by` is the player (Personality 0) and the person is not aggressive or the player.
  - It applies only when the posting is unwanted and the person's opinion of the appointer is below `UNWANTED_OPINION`.
  - Then:
    - `"excused"`: below `EXCUSED_OPINION`, with 50%.
    - `"sick"`: with `ILL_DAYS`, with 50%.
    - `"ok"`: otherwise.
- **`report_sick(person, unit, days, why)`**: records the absence in `absent_commanders` and returns the text to add to the appointment message.

### Demobilization

- **`_war_claim_faction(nation)`**: the faction id named as `affinity` of the "war" ministry spec (the army faction), or 0.
- **`demobilization_balk(unit)`**: the reason the commander keeps the men in the field, or "".
  - It applies only to infantry, cavalry or artillery, whose commander is not the player.
  - The commander must be aggressive, or of the War-claim faction.
  - Their trust for the move home must be under `DEMOB_TRUST`.
  - Then there is a 60% chance.
- **`hold_demobilization(unit, status, reason)`**: puts a "demobilize" entry in `stalled_orders` for `DEMOB_DAYS` days and tells the player.

### The AI's orders

- **`_ai_chief(nation)`**: the war minister (for a root nation with politics), else the Main HQ's commander.
- **`ai_order_heeded(unit, destination)`**: whether the commander carries out the war AI's move today.
  - Trust is computed like `order_trust`, but against the chief.
    - A rebel nation's commanders use `party_loyalty` in place of loyalty.
    - There is no other-party penalty.
  - Under `AI_STALL_TRUST`, with a chance of (40 - trust) / 40 (rolled once a day), it returns False and writes a debug note. The AI asks again the next day.

### Border provocations

- **`_wants_foreign_hand(person)`**: the major backing the person's faction (`diplomacy.backer_of`). It returns a major only when all of these hold:
  - the person is an opportunist, or aggressive with loyalty under 40;
  - their faction is out of power (it is still among `regime_factions(major, home)`).
- **`_border_with(unit, major)`**: a land province of the major beside the unit's, or None.
- **`monthly_provocations()`**: the monthly roll of incidents.
  - Each infantry, cavalry or militia unit on land has its living commander of the same root nation try first the "foreign hand", then "claims" (`_claims_target`).
  - It skips a target that is home, or that the country is already at war with.
  - Each commander rolls `PROVOKE_CHANCE` (seeded by person, year and month).
  - It returns the staged records.
- **`_claims_target(person, unit)`**: for an aggressive commander of the governing party, `(neighbour, province)`: a province beside the unit's, owned by a neighbour that their country holds claims on (`diplomacy.claims_by`). Otherwise `(None, None)`.
- **`stage_provocation(unit, person, major, across, rng, kind)`**: one incident.
  - The major's regard for the home country drops by -10 × the incidents in the window. For "claims", the regard goes both ways.
  - A "foreign hand" raises the major's influence entry by 5.
  - At war it adds pressure.
  - It rolls `PROVOKE_TRACED`.
  - It logs the incident to diplomacy (`_log`, `record("incident")`).
  - It tells the player:
    - when the country is the player's;
    - with the name, if it was traced and the player holds War.
  - If it was traced and the player doesn't hold War, the schemer is relieved.
  - It then rolls for war (`_provoked_claims_war` or `_provoked_war`).
- **`_provoked_claims_war(home, neighbour, count, rng)`**: a war over claims. It needs all of these:
  - ≥ 3 incidents;
  - no war already;
  - the neighbour is not a major;
  - home's power ≥ 1.5 × the neighbour's.
  - If the player controls diplomacy, they are only told the war party calls for it (35%).
  - Otherwise, with 35%, `diplomacy.press_claims(..., by_player=False)`.
- **`at_war_any(tag)`**: whether the tag is on a side of any active war.
- **`_relieve_schemer(unit, person, home, text)`**: under the state lock, sends the commander to the staff (`_relieved_to_staff`), clears the leader, updates the leadership, calls `commander_removed` and writes a politics log.
- **`_provoked_war(home, major, faction_id, count, rng)`**: a regime-change war. It needs all of these:
  - ≥ 3 incidents;
  - no war already;
  - the major's regard ≤ -40;
  - the major's power ≥ 1.5 × home's;
  - the major is not the player's country (the player decides its own wars).

  Then, with 35%, `diplomacy.declare_regime_change(major, home, faction, by_player=False)`.
