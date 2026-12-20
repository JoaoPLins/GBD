# navyCommand.py

This module decides who commands a navy:

- the chief admiral and the navy faction (the Marina);
- whether the player controls the ships;
- appointments, promotions and commissions;
- the naval academy;
- ships and crews in a rising;
- the AI shelling the shore;
- naval HQ units on the map and naval brigades;
- requisitioning merchant ships.

Two mixins are mixed into `navy.NavyManager` (`self` is the navy manager):

- `NavyCommandMixin`: leadership, appointments, risings, the AI's bombardment.
- `NavyPeopleMixin`: the academy, commissions, HQ units, brigades, merchant requisition.

## Values

| Name | Value | Meaning |
|---|---|---|
| `NAVY_JOB` | 6 | Person job "Navy". |
| `DOCKED, AT_SEA, INTERNED, ANCHORED` | 0, 1, 4, 5 | Ship statuses. |
| `IN_PORT` | (DOCKED, ANCHORED) | Statuses that count as in port. |
| `HOME` | "home" | The `port_standing` value for an own port. |
| `FLIP_LOYALTY` | 35 | Ships go over in a rising only if the chief's loyalty is below this. |
| `NAVY_FACTION_SHARE` | 0.7 | Share of the party's naval officers who join the navy faction at the start (seeded per person). |
| `APPOINT_AP` | 1 | AP for an appointment. |
| `OUTSIDE_IP` | 60 | IP for an appointment while the navy isn't the player's. |
| `OUTSIDE_OPINION` | -15 | Opinion of each navy-faction member toward someone meddling ("Meddled in the navy", 12 months). |
| `PROMOTE_IP_PER_RANK` | 5 | A promotion costs 5 × (new rank + 1) IP... |
| `OUTSIDE_PROMOTE_FACTOR` | 4 | ...×4 without control. This also multiplies commissions and requisitions. |
| `CHIEF_RANK` | 4 | The chief HQ needs a Commodore. |
| `MINISTRY_CHIEF_RANK` | 2 | With the Navy ministry, a Commander (rank 2) or above may be named chief and is promoted Commodore. |
| `APPOINTED_OPINION`, `RELIEVED_OPINION` | +10, -20 | Opinion modifiers for a person given a post and for the one relieved. |
| `MEDDLE_REASON` | "Meddled in the navy" | The opinion reason. |
| `NAVAL_CADET_SHARE` | 0.3 | Share of type-1 youths (14–17, jobless, home in a port) of a navy nation who become cadets. |
| `CADET_AGE`, `ADULT_AGE` | 14, 18 | The academy's ages; at 18 a cadet is commissioned Lieutenant (rank 0). |
| `CADET_TITLE` | "Naval cadet" | Title. |
| `CADET_NAVY_GAIN` | (1, 2) | Naval skill a month (2 in half the months). |
| `CADET_POLITICS_CHANCE` | 0.4 | Chance a month of +1 politics. |
| `NAVY_COMMISSION_IP` | 20 | IP to commission a civilian. |
| `COMMISSION_OPINION` | -15 | Naval officers' opinion of a person who bought a commission ("Bought a commission"). |
| `BRIGADE_WEAPON_TYPES` | (1, 5) | Rifles and shotguns arm a brigade. |
| `BRIGADE_SUPPLY_DAYS` | 3 | Supply a new brigade or HQ unit starts with (men × 3). |
| `BRIGADE_TYPE` | 1 | Brigades are infantry. |
| `HQ_UNIT_MEN` | 50 | A naval HQ unit's men. |
| `GUARD_MEN`, `GUARD_TYPE` | 150, 1 | Its marine guard (infantry). |
| `LAND_HULL` | 30 | An AI lands the crew of a ship below this hull. |
| `REQUISITION_AP` | 1 | AP to requisition a merchant ship. |
| `REQUISITION_IP_BASE`, `REQUISITION_TONS_PER_IP` | 5, 100 | Its IP: 5 + displacement / 100. |
| `REQUISITION_EVERY_DAYS` | 7 | The AI requisitions on days divisible by 7. |
| `PEACE_CHARTERS` | 2 | At most 2 charters at peace per nation (`peace_charters`). |
| `PEACE_CHARTER_NEED` | 4000 | ...and only while the planner's `ship_shortfall` is at least this. |
| `MERCHANT_OFFICER_TYPES` | (2, 5) | Engineers and notables crew a requisitioned ship when no naval officer is free. |
| `AI_BOMBARD_HOPS` | 14 | The AI shells shores within 14 water steps... |
| `AI_BOMBARD_MEN` | 100 | ...holding at least 100 enemy men. |
| `AI_BOMBARD_SHELLS` | 0.6 | A bombard force at home goes out again with 60% of its shells. |

## Functions

- **`_navy()`**: imports navy lazily (navy imports this module).
- **`rank_name(rank)`**, **`captain_rank(crew)`**: thin wrappers over navy.py.

## class NavyCommandMixin

### Leadership

- **`_politics()`**: `sim.politics`.
- **`navy_faction(tag)`**: the navy faction (`faction.navy`) of the ruling party, else of any party of the nation.
- **`chief_hq(tag)`**: the nation's naval HQ with the most ships. Ties go to the lowest id.
- **`navy_chief(tag)`**: its living admiral.
- **`player_controls_navy(tag=None)`**: True when any of these holds:
  - there is no chief (or no player);
  - the chief is the player, or of the player's faction;
  - no government sits above the player (Brazil; but not a family);
  - the player holds the Navy ministry.

  Always False for another nation.
- **`player_holds_navy_ministry()`**: only where the nation has a cabinet (`politics.player_holds("navy")`).
- **`ai_runs(nation)`**: the AI runs every other nation's navy, and the player's while the player lacks control.
- **`player_commands(thing)`**: never merchant ships or trade forces. A state squadron or flotilla answers to `state_navy_commands`. Otherwise the player commands own ships while in control.
- **`ai_runs_thing(thing)`**: `ai_runs`, except for a family's squadron.
- **`player_command_side(battle)`**: the player's side, if they command the navy.
- **`navy_control_text(tag=None)`**: (in control, text explaining who leads).

### Officers

- **`rank_ladder()`**, **`rank_label(rank, short=False)`**: navy rank names.
- **`naval_officers(tag)`**: [(rank, [people])], highest first, with cadets (rank None) last; inside a rank, by naval skill.
- **`post_of(person)`**: from `person.Unit` ("ship:<id>" or "nhq:<id>"), one of ("captain" / "officer", ship), ("admiral" / "staff", hq) or (None, None).
- **`_join_navy_faction(people)`**: at the start the chief joins the faction and leads it, and 70% of the party's naval officers join (seeded).
- **`appoint_cost(by)`**: (AP, IP): (1, 0 or 60).
- **`naval_promotion(person, by)`**: (new rank, cost, ok, why). Cadets, non-navy people, Admirals and those short of IP can't be promoted.
- **`promote_naval(person_id, by=None)`**: pays, "Promoted me" +10 (24 months), and the backlash.
- **`captain_candidates(ship)`**: naval officers of the rank its crew needs, free to move. Merchant ships have none.
- **`admiral_candidates(hq)`**, **`admiral_rank_needed(hq)`**:
  - an ordinary HQ needs rank 3;
  - the chief HQ needs 4;
  - with the Navy ministry, the chief HQ needs only 2.
- **`_free_to_move(person, port)`**: not leading a brigade, and not aboard a ship at sea or in battle.
- **`appoint_captain(ship_id, person_id, by=None)`**: only in port.
- **`appoint_admiral(hq_id, person_id, by=None)`**: like `appoint_captain`, for an HQ.
- **`_appoint(person, target, by)`**: the shared core.
  1. Pays.
  2. Unposts both, the new holder and the current one.
  3. A new chief below Commodore is promoted to Commodore.
  4. The old holder takes the newcomer's former post, or goes ashore.
  5. Opinions: "Gave me a command" +10, "Relieved me of command" -20.
  6. The backlash (forced when the player ousts a Marina chief).
- **`_post_label(person)`**, **`_unpost(person)`**, **`_put(person, kind, place)`**: post bookkeeping. `_put` sets `Unit`, the Navy job and the rank title.
- **`_navy_backlash(by, force=False)`**: every navy-faction member gets -15 toward the player (replacing any older "Meddled in the navy"). Returns how many.
- **`_backlash_note(angry)`**: the text appended to messages.

### A rising

- **`_sides_with_rising(person, party_id, rebel_leader, head_of_state)`**: `politics.joins_rising`. The player, or a missing leader or head, goes by party.
- **`rising_ships(nation, rebel, party, leader, head)`**: the ships that go over, then mutinies on the rest. Returns the ships that went over.
- **`_mutinies(...)`**: an in-port warship whose captain sides with the rising:
  - leaves its task force, and its crew lands as "<ship> Mutineers" (`land_crew(armed_only=False)`, officers stay aboard) for the rebel nation;
  - the ship is left `recruiting`, and `_replace_mutineer` runs.
- **`_replace_mutineer(ship, ...)`**: the ship's loyal admiral puts aboard the most senior loyal officer, else a recruit.
- **`_ships_go_over(...)`**: only with a chief under 35 loyalty who sides with the rising.
  - Every ship (not interned, not in battle) whose captain sides with it changes flag. The chief leaves the HQ.
  - Whole task forces change nation; split ones form new forces. Loose ships group by location.
  - All of them `_put_to_sea`.
- **`_put_to_sea(tf)`**: automatic; from a port it sails to a neighbouring water deep enough.

### The AI shells the shore

- **`ai_bombard()`**:
  - An AI bombard force idle at home with ≥ 60% shells goes after a target; one at sea with none goes home.
  - Free AI warships docked at home with full batteries, at war only with enemies that have no ships, group by port into a new bombard force if there is a target.
- **`_war_roots(root)`**: the enemy roots in active wars.
- **`_ai_bombard_target(tf, avoid=())`**: the enemy-controlled coastal province with the most enemy men (≥ 100) that has a bombard spot within 14 steps. Ties go to the shorter route.

## class NavyPeopleMixin

### The academy

- **`_navy_roots()`**: nations with naval HQs.
- **`academy_tick()`**: monthly.
  - Cadets train, and at 18 become Lieutenants.
  - Type-1 jobless youths of 14–17 with a port home enrol at 30% (seeded per person, so a person is decided once).
- **`_train_cadet(person)`**: seeded by person and month: +1/+2 naval skill, 40% +1 politics.
- **`is_naval_cadet(person)`**: job Navy with `navy_rank` None.
- **`commission_candidates(tag)`**: jobless, unposted adults who are not type 1 and not party leaders, by naval skill.
- **`commission_cost(by)`**: 20 IP, or 80 without control.
- **`commission_naval(person_id, by=None)`**: Lieutenant. "Gave me a commission" +10; every naval officer's opinion of them -15; the backlash.

### Naval HQs on the map

- **`brigade_weapons(province_id)`**: {equipment id: count} of rifles and shotguns there, best (damage) first.
- **`is_naval_unit(unit)`**: has `naval_ship`, `naval_hq` or `naval_guard`.
- **`_rifle_for(nation)`**: the best rifle, preferring the nation's own make.
- **`_place_unit(unit, parent)`**: registers the unit in its province and under its parent.
- **`build_hq_units()`**: for each naval HQ without a unit:
  - an HQ unit (type 5, 50 men, led by the admiral, the staff as officers) under the Main HQ;
  - a 150-man armed guard under it with a commander.

  They are linked through `hq.unit_id`, `hq.guard_id`, `unit.naval_hq` and `guard.naval_guard`.
- **`_guard_commander(hq, guard)`**: recruits a leader if the guard has none.
- **`sync_hq_units()`**: daily, the unit follows the admiral and staff, the HQ's location follows the unit on land, and the guard keeps a leader.
- **`_fit_rank(person, unit)`**: raises the army `rank` to what the unit needs (`sim.required_rank`).
- **`hq_unit_of(hq_id)`**, **`_brigade_parent(ship)`**: the HQ unit (else the Main HQ).

### AI crews ashore

- **`_land_spot(ship)`**: its port; or, for a ship stranded at sea out of coal, an own shore beside it with rifles for the crew.
- **`land_reason(ship)`**: hull < 30 or no coal; else None.
- **`ai_land_crews()`**: AI ships with a reason and a spot land their crews (detaching from or dissolving the force first).

### Merchant shipping

- **`merchant_ships(tag)`**: the nation's civilian ships.
- **`requisition_cost(ship, by)`**: (1, 5 + tons/100), with IP ×4 without control.
- **`can_requisition(ship, by=None)`**: an own merchant ship in an own port. The player needs control and the price.
- **`requisition(ship_id, by=None)`**: it becomes navy (`civilian = False`) under the chief HQ, crewed by `_crew_ship`, with the backlash.
- **`_crew_ship(ship)`**: a captain and 1 + crew / `CREW_PER_OFFICER` officers (max `MAX_SHIP_OFFICERS`). Naval recruits first, else engineers and notables.
- **`ai_requisition()`**: weekly, for AI nations whose logistics manager has a `ship_shortfall`:
  - at war, any;
  - at peace, up to 2 and only with a shortfall of at least 4,000.

  It takes cargo ships only: a steamer first, the biggest first.

### Naval brigades

- **`can_land(ship, where=None)`**: needs all of these:
  - a warship whose crew isn't already ashore;
  - in an own port and out of any task force (or an own shore beside it);
  - its captain aboard, and a crew;
  - rifles for every man.
- **`land_crew(ship_id, where=None, why=None, armed_only=True)`**: creates "<ship> Naval Brigade" (infantry, led by the captain, the officers with it).
  - It takes the weapons from the province and stands under the ship's HQ unit.
  - The ship's crew goes to 0 and `ship.landed_unit` is set.
  - `armed_only=False` lets mutineers land short of rifles.

  Returns (ok, text, unit).
- **`brigade_of(person)`**: the ship whose brigade this captain leads.
- **`ship_of_brigade(unit)`**: the brigade's ship.
- **`can_reembark(ship)`**, **`reembark(ship_id)`**: in the ship's port, not fighting. The men (up to the crew) and the weapons go back; the unit is removed.
- **`check_brigades()`**: a lost brigade leaves the ship without a crew; a free captain returns aboard.

## class _Probe

Stands in for a task force not yet formed, for route finding. Its attributes are nation, location, draft, `_ships` and `ship_ids`.
