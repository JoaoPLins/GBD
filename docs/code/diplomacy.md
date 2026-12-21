# diplomacy.py

Nations' foreign relations: major and small nations, foreign influence and intervention, the war score, peace talks and terms, the AI weighing peace, arms from a backer, wars decided outright, and making the peace. `DiplomacyManager` is `sim.diplomacy`. It mixes in:

- `TreatyMixin` (treaties.py): regard, pacts, claims, calls to arms;
- `RegimeMixin` (regimes.py): regime-change wars.

The UI is the Diplomacy window (D, `diplomacyWindow.py`). Data comes from `nations.json` ("class": major or minor) and `politics.json` ("foreign_influence").

## Values

| Name | Value | Meaning |
|---|---|---|
| `MAJOR`, `MINOR` | "major", "minor" | Nation classes. |
| `INFLUENCE_DRIFT` | 0.15 | Share of the gap to the target influence closed each month. |
| `BACKED_POWER_WEIGHT` | 40 | Target influence = base + 40 × the backed factions' share of power. |
| `WINNER_INFLUENCE` | 15 | At a decisive peace, a major on the winning side gains this, and one on the losing side loses it. |
| `CRISIS_WAR` | 15 | Pressure added while the small nation is at war with the major's factions in it. |
| `CRISIS_LOSING_MAX` | 20 | Pressure added while its side is losing: -score / 5, up to 20. |
| `CRISIS_COUNTER` | 15 | Pressure added when the other major has gone in against its side. |
| `SCORE_PROVINCES`, `SCORE_LOSSES`, `SCORE_BATTLES`, `SCORE_STRENGTH`, `SCORE_CAPITAL` | 40, 25, 15, 10, 10 | War-score weights (see `war_score`). |
| `WEARINESS_PER_MONTH`, `WEARINESS_MAX` | 4, 30 | Each month of war makes the enemy readier to give ground, up to 30. |
| `REBEL_RESOLVE` | 20 | Rebels (side_b of a civil war) want this much more before they stop. |
| `TALK_REFUSE_MARGIN` | 50 | The enemy won't talk while it is ahead by more than this (+ weariness). |
| `TALKS_COOLDOWN_DAYS` | 30 | Days after failed or refused talks before trying again. |
| `SCORE_MORALE` | 15 | War-score points for a 100-point morale lead. |
| `MORALE_EVEN`, `MORALE_GIVE` | 70, 0.4 | An enemy below 70 morale gives 0.4 deal points per point below it. |
| `AID_PRESSURE` | 40 | A backer sends arms once its pressure reaches this. |
| `AID_COOLDOWN_DAYS` | 30 | Days between arms requests. |
| `AID_RIFLES_BASE`, `AID_RIFLES_PER_INFLUENCE` | 100, 4 | Rifles sent = 100 + 4 × influence. |
| `AID_AMMO_PER_RIFLE` | 30 | Ammo sent per rifle. |
| `AID_INFLUENCE_GAIN` | 3 | The backer's influence gain per shipment. |
| `AID_STORAGE_SEARCH` | 4 | Provinces inland to look for a store for the rifles. |
| `RIFLE_TYPE` | 1 | The equipment type for rifles. |
| `FLIP` | we_surrender ↔ enemy_surrenders | Terms seen from the other side. |
| `AI_SUE_MORALE`, `AI_SUE_STRENGTH` | 35, 0.35 | The AI sues below this morale, or with fewer men than this per enemy man. |
| `AI_DESPERATE_MORALE`, `AI_DESPERATE_STRENGTH`, `AI_DESPERATE_SCORE` | 20, 0.2, -35 | Below these, or when beaten, the AI will offer to surrender. |
| `DECISIVE_GRACE_DAYS` | 3 | A side holding no land this many days after the war starts has lost. |
| `AI_GIVE_UP_REFUSALS` | 2 | After this many weeks in a row with no acceptable deal, the AI is desperate. |
| `TERMS` | dict | {key: {label, text}} for release_prisoners, enemy_surrenders, we_surrender, amnesty, power_sharing. |
| `CIVIL_TERMS`, `WAR_TERMS` | tuples | The terms available in civil and other wars. |

## Functions

- **`_clip(value, low, high)`**: clamps a value to a range.

## class DiplomacyManager(RegimeMixin, TreatyMixin, Saveable)

An entity with `SAVE_KIND = "diplomacy"` and key "diplomacy".

| Attribute | Meaning |
|---|---|
| `sim` | The simulation. |
| `influence` | List of entries {nation, major, backs [faction ids], influence, base, threshold, intervened (war id or None)}. |
| `talks` | {war id: tag that sued and is negotiating}. |
| `cooldown` | {war id: the day talks may open again}. |
| `treaties` | [(date, war name, terms, text)]: concluded peaces. |
| `player_override` | Debug `DIP`: True or False forces who holds diplomacy; None follows the rule. |
| `history` | [{date, kind, from, to, war, text}]: every attempt (DIPLOLOG). |
| `counters` | {war id: {from, terms, value}}: the AI offer a player counter-offer answers. |
| `aid_cooldown` | {root tag: the day it may ask for arms again}. |
| `shipments` | Arms waiting for ships: [(date, major, to, rifles, ammo)]. |
| `refusals` | {(war id, tag): weeks in a row with no acceptable deal}. |
| `war_seen` | {war id str: the day first seen} (for `DECISIVE_GRACE_DAYS`). |
| (treaties, regimes) | `pacts`, `claims`, `relation_mods`, ... and `regime_aims`, `regimes` (see those docs). |

`NOT_SAVED`: `base_relations`, which is re-read from diplomacy.json.

### Setup

- **`after_load(ctx)`**: reloads treaties (with the starting claims if the save predates them) and regime state.
- **`load(json_path)`**: treaties, plus the "foreign_influence" rows of politics.json. The threshold defaults to 75.

### Nations

- **`_root(tag)`**, **`_nation(tag)`**: the root country tag; the Nation object.
- **`nation_class(tag)`**, **`is_major(tag)`**: from `nation.extra["class"]`. The default is minor.
- **`home_of(tag)`**: the small nation whose politics a tag lives under. A rebel nation's home is the nation it rose in.
- **`entries(nation)`**, **`entry(nation, major)`**, **`backer_of(faction_id)`**: influence lookups.
- **`_today()`**, **`_date()`**: the day number; the date as a string.
- **`record(kind, frm, to, text, war=None)`**: adds to `history` and writes a debug note.
- **`_log(tag, text)`**: the politics log.

### Influence and intervention

- **`war_in(nation)`**: the small nation's active war, its civil war first.
- **`backed_side(entry, war)`**: the side the major's factions stand on, or None.
  - In a civil war: the rising, if the rising's party is among the backed factions' parties; otherwise the government.
  - Otherwise: the side the small nation is on.
- **`target_influence(entry)`**: base + 40 × the backed factions' share, clamped to 0-100.
- **`pressure(entry)`**: returns (value, parts). The parts are:
  - influence;
  - `CRISIS_WAR`;
  - losing;
  - the other power went in;
  - incursion pressure from foreign troops crossing (incursions.py), if ≥ 0.5.
- **`monthly_tick()`**: treaties month, regimes month, influence drift.
- **`daily_tick()`**: majors whose pressure reaches their threshold intervene. Then `check_calls`, `check_decisive`, and `weekly_tick` on days divisible by 7.

### Wars decided outright

- **`war_leader(war, tag)`**: a rising's leader (`war.leaders`), else the nation's head of state.
- **`decided(war, tag)`**: why the side has lost outright, or "". The reasons are:
  - its leader is a prisoner of the enemy;
  - a rising's leader is dead;
  - it has held no land since `DECISIVE_GRACE_DAYS` after the war began.
- **`check_decisive()`**: daily, such a side surrenders (`make_peace([..., "we_surrender"])`), and the player is told.
- **`intervene(entry, war)`**: the major joins the backed side. It records the intervention and calls `announce_war`.

### War score

- **`_holdings(tags)`**: land provinces controlled.
- **`note_start(war)`**: records each side's holdings at the start, or when it joins (`war.start_holdings`).
- **`war_score(war, side_tags)`**: returns (-100..100, parts). The parts are:
  - **Ground taken**: 40 × (our net gain - theirs) / max(10, the start total).
  - **Losses**: 25 × (their killed and captured - ours) / (sum + 200), from `combat.war_stats`.
  - **Battles**: 15 × (2 × won - fought) / (fought + 2).
  - **Strength**: 10 × (ours - theirs) / (sum + 1).
  - **Morale**: 15 × (our side's morale - theirs) / 100.
  - **Capitals**: ±10 per capital held by the other side.
- **`strength(tags)`**: men in the side's units.
- **`side_morale(tags)`**: the mean national morale.
- **`capital(tag)`** / **`_capital(tag)`**: the capital province. A rebel nation's is its Main HQ's location.

### Peace talks

- **`_sides(war, tag)`**: (ours, theirs). Raises if the tag isn't in the war.
- **`months_at_war(war)`**, **`weariness(war)`**: months, and 4 × months up to 30.
- **`enemy_resolve(war, tag)`**: 20 if the enemy is the rising, else 0.
- **`can_sue(war, tag)`**: whether talks can open now (who holds diplomacy, the cooldown).
- **`sue_for_peace(war, tag)`**: the enemy refuses to talk if -score > 50 + weariness, which starts the cooldown. Otherwise talks open.
- **`available_terms(war)`**, **`term_allowed(war, key, terms)`**: which terms can be combined.
  - Not both surrenders.
  - Amnesty only together with a surrender.
  - Power sharing never with a surrender.
- **`_prisoners_between(holders, origins)`**: soldiers held.
- **`term_value(war, tag, key, terms)`**: what a term is worth to our side.
  - **release_prisoners**: (ours held - theirs held) / 100, within ±15.
  - **enemy_surrenders**: +60 in a civil war, else 20 + 5 × the provinces of theirs we occupy.
  - **we_surrender**: the negative of the same.
  - **amnesty**: +10 if we surrender, else -10.
  - **power_sharing**: +25 for the rebels, -25 for the government.
- **`deal(war, tag, terms)`**: returns (accepted, value, limit).
  - limit = score + weariness - resolve + (70 - their morale) × 0.4.
  - It is at least the value of the enemy's own counter-offer.
  - A truly beaten side's unconditional surrender is always accepted.
- **`propose(war, tag, terms)`**: in talks. If rejected, the talks end and the cooldown starts. If accepted, `make_peace`.
- **`leave_talks(war)`**: closes the talks.
- **`terms_label(terms)`** (static): "white peace" or a list of the labels.

### Answering an AI's offer

- **`accept_offer(war, tag, terms)`**: `make_peace` on the AI's terms.
- **`refuse_offer(war, tag, terms)`**: logs the refusal.
- **`open_counter(war, tag, terms)`**: the player answers with a counter-offer. Talks open from the AI's terms seen from the player's side (flipped), and their value is stored in `counters`.

### Who holds diplomacy

- **`player_controls()`**: returns (holds, why). In order:
  1. The debug override.
  2. With no politics above the player: yes.
  3. A government with a cabinet: yes if the player's faction holds the foreign ministry.
  4. A rising (no cabinet): yes if the player's faction is the biggest in their party.
- **`is_player_side(war, tag)`**, **`ai_runs(war, tag)`**: whether the tag is on the player's side; whether the AI runs that side's diplomacy.

### The AI weighing peace

- **`position(war, tag)`**: (this nation's own morale, our men / theirs).
- **`beaten(tag)`**: no land and no fighting units of its own. Allies don't count; supply columns and HQs don't count.
- **`ai_term_sets(war, tag, desperate)`**: candidate term sets, best for the AI first.
  - Release prisoners, then a white peace.
  - In a civil war, power sharing: the rebels try it first, the government last.
  - When desperate, surrenders: with amnesty in a civil war, then with or without releasing prisoners.
- **`weekly_tick()`**: `ai_consider` for each side, and AI arms requests.
- **`ai_consider(war, tag)`**: returns "peace", "offered", "refused" or None.
  - **When it sues**: only when morale < 35, ratio < 0.35, or beaten.
  - **Desperate** when any of these holds:
    - beaten;
    - morale < 20;
    - ratio < 0.2;
    - score ≤ -35;
    - 2 failed weeks in a row.
  - **Terms**: it picks the first term set the enemy would take.
    - None found: the cooldown starts, and the refusal count goes up.
    - The enemy is the player and holds diplomacy: an event (`peace_offer_event`).
    - Otherwise: peace is made.
- **`peace_offer_event(war, tag, terms, why)`**: the event, with the options:
  - "Accept the peace" (`{"peace": ...}`);
  - "Counter-offer" (`{"counter": ...}`);
  - "Fight on" (`{"peace_refused": ...}`).

### Arms from a backer

- **`aid_backer(war, tag)`**: the influence entry of the major backing the tag's side (and not its enemy).
- **`can_request_aid(war, tag, by_player=True)`**: returns (ok, why, entry). It needs:
  - a war;
  - not a major (majors arm themselves);
  - a backer;
  - for the player's side, diplomacy;
  - the cooldown over.
- **`aid_landing(tag, major)`**: (a border province facing the major, preferring one with a store and then the most populous; the nearest store inland). None if they share no border.
- **`_store_near(start, root)`**: BFS up to 4 provinces through own land for a province with an equipment store.
- **`aid_rifle(major)`**: the major's own newest rifle, else the newest rifle anywhere.
- **`request_aid(war, tag, by_player=True)`**: sets the cooldown, then:
  - **Pressure < 40**: refused.
  - **Otherwise**: rifles = 100 + 4 × influence, and ammo = 30 × rifles, with +3 influence.
    - With a border: the ammo goes to the landing province's depot, and the rifles to the store. If there is no store, they wait in `shipments`.
    - With no border: everything waits in `shipments`.

### Making peace

- **`make_peace(war, tag, terms)`**: under the state lock:
  1. ends the war's battles, and releases prisoners if that is a term;
  2. a civil war goes through `_civil_peace`;
  3. a regime war goes through `regime_peace`, else `_war_peace`, and the regime aim is dropped;
  4. reverts occupations;
  5. ends the war (`ended`, `terms`, `winner`) and schedules demobilization (aiDemobilize);
  6. adjusts the majors' influence (±15), closes the talks, and records the treaty.

  Returns the text.
- **`_end_battles(war)`**: ends and removes the war's battles.
- **`release_prisoners(war)`**: soldiers held between the sides return to their capital's recruitable pool, and officers go back to their army's staff. Returns the soldiers freed.
- **`_free(person, nation)`**, **`_to_staff(person, nation)`**: a freed officer goes to the Main HQ's staff (officer type with a rank), else is detached.
- **`_imprison(person, captor)`**: makes the person a prisoner (`Unit = combat.PRISONER`) and adds them to `captured_people`.
- **`_people_on(unit_ids)`**: people serving in those units.
- **`_civil_peace(war, winners, amnesty, power_sharing)`**: the end of a rising.
  - **The rebels win**:
    - their units join the nation (their "Main HQ" is renamed "<party> HQ");
    - a coup turned revolt applies its goal (`coup_takes_power`);
    - otherwise the party rules, its leader becomes head of state, the bar goes to -50, tension to 30, and a new cabinet is formed;
    - the prisons open;
    - the old head, without an amnesty, loses 40 influence and resents the new leader.
  - **The government wins, or a pact is made**:
    - **The people**:
      - the rebels' people go to the staff;
      - if the government won and there is no amnesty, they are jailed instead.
    - **The units**: removed, with their men back in their home's recruitable pool. The rebels' prisoners go home.
    - **The politics**:
      - government won: bar -20 × side, tension -30;
      - power sharing: the party keeps political control of its provinces, the bar +25 × side, `share_power`, tension -20;
      - a pact without power sharing: the bar -10 × side, tension -20.
  - **Then always**:
    - the provinces go back to the nation, along with captured trains and ships (`_return_rebel_vehicles`);
    - `civil_war` is cleared;
    - it notifies `coup_ended` and `state_rising_ended`;
    - a player on the rebel side goes back to the nation.
- **`_return_rebel_vehicles(rebels, nation)`**: the rebels' trains (`combat.hand_over_train`), task forces and ships go back to the nation.
- **`_free_held_by(captor, nation, war)`**: frees everyone the captor holds from the war's sides.
- **`_war_peace(war, winners, losers)`**:
  - **A white peace**: occupied land goes back.
  - **A claims war**: `settle_claims`; only the claimed provinces held change hands.
  - **Otherwise**: every loser province the winners control changes owner.
- **`_revert_occupations(war)`**: provinces still controlled by someone other than their owner (both of the war) go back.
