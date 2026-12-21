# treaties.py

Relations (regard) between governments, the pacts they sign, calls to arms, and claims. The pacts are military access, naval basing rights and alliances. `TreatyMixin` is mixed into `diplomacy.DiplomacyManager`, so `self` is the diplomacy manager and `self.sim` is the simulation. It is shown in the Diplomacy window (D), Relations tab.

The module covers:

- **Regard.** How one government sees another, from -100 to 100. It is the sum of visible reasons. At war it is -100.
- **Requests.** Military access, basing and alliance. The other side agrees when its score reaches the need: regard, plus relative strength, plus the war situation. A refusal is remembered, and the asker waits 30 days before asking again.
- **Calls to arms.** An ally under attack calls the other ally in. The AI answers by regard; the player answers through an event. Refusing ends the alliance.
- **Claims.** A claim is on another government's province next to our land. Pressing claims is a war. A surrender hands over the claimed provinces the winner holds.
- **Monthly upkeep.** Remembered deeds fade, and a grantor who has turned hostile withdraws its pacts.

Helpers it uses from `DiplomacyManager`:

- `_root` (a nation's root tag; a state counts as its country)
- `_nation`
- `strength`
- `entries` (influence entries)
- `player_controls`
- `_log`
- `record` (history)
- `note_start`
- `_date` and `_today`

## Values

| Name | Value | Meaning |
|---|---|---|
| `DIPLOMACY_JSON` | `QgizFiles/diplomacy.json` | Starting `relations` [{a, b, value}], `claims` [{by, province, note}], and `pacts` [{kind, a, b}]. |
| `PACT_KINDS` | ("access", "basing", "alliance") | The pact kinds. |
| `PACT_NAMES` | dict | Display names for the pact kinds. |
| `NEEDS` | access 25, basing 35, alliance 50 | The score needed for the other side to agree. |
| `REQUEST_COOLDOWN_DAYS` | 30 | Days before a refused request can be asked again. |
| `REFUSED_MEMORY` | (-3, 6) | The asker's regard toward the nation that refused, for 6 months. |
| `GRANTED_MEMORY` | (5, 12) | The asker's regard toward the grantor. An alliance gives this to both. |
| `BACKS_GOVERNMENT` | 20 | A major backing factions of the government's party. |
| `BACKS_OPPOSITION` | -15 | A major backing an opposition party. |
| `BACKS_RISING` | -35 | A major backing the other side of a civil war. |
| `ALLIANCE_REGARD` | 25 | Regard between allies. |
| `PACT_REGARD` | 5 | For each access or basing pact between the two, in either direction. |
| `CLAIM_REGARD` | -15 | For each claim they hold on our land. Capped at `CLAIM_REGARD_MAX` (-45). Our own claims on them count a third. |
| `COMMON_ENEMY` | 15 | When the two share an enemy. |
| `ENEMY_OF_FRIEND` | -25 | When they are at war with one of our allies. |
| `OPENED_TO_ENEMY` | (-20, 12) | An enemy's regard for a nation that granted us access or basing. |
| `STRENGTH_WEIGHT` / `STRENGTH_CAP` | 15 / 20 | Request score: 15 × log2(our power / theirs), within ±20, halved for an alliance. |
| `AT_PEACE` | 10 | Access asked while the asker is at peace. |
| `SIDES_WITH_ENEMY` | -20 | For each of the asker's enemies whom the asked nation likes better than the asker. |
| `COMMON_WAR` | 20 | An alliance asked by a nation fighting the asked nation's enemy. |
| `CLAIM_IP` | 25 | IP cost for the player to make a claim. |
| `WAR_AP` / `WAR_IP` | 1 / 50 | The player's cost to press claims (declare war). |
| `BETRAYED` | (-40, 60) | Toward an ally that refused the call: -40 for 5 years. |
| `CALL_REGARD` | 0 | An AI ally answers the call if its regard is at least this. |

## Saved state (`_treaty_state`, on the diplomacy manager)

| Attribute | Shape |
|---|---|
| `pacts` | [{kind, a, b, since, regime?}]: `a` holds the rights, `b` grants them. An alliance works both ways. A pact with `regime` (regimes.py) is never withdrawn. |
| `claims` | [{by, province, since, note}] |
| `relation_mods` | [[viewer, other, reason, value, months left]] |
| `request_cooldown` | {"kind\|asker\|asked": day number when it can be asked again} |
| `calls` | {"war id\|ally": "asked" / "joined" / "refused" / "torn" / "over"} |
| `pact_version` | Bumped on every change, so the UI and caches know to refresh. |
| `base_relations` | {"A\|B": value} from the JSON. Rebuilt on load. |

## TreatyMixin

### State and setup

- **`_treaty_state()`**: creates the containers if they are missing.
- **`load_treaties(json_path, start=True)`**: reads `base_relations`. For a new game it also reads the starting claims and pacts.
- **`_pair(a, b)`** (static): the sorted "A|B" key.
- **`_bump()`**: increments `pact_version`.

### Who can deal

- **`can_deal_with(tag)`**: a nation on the map with its own foreign policy. Not a state (`parent`), and not off the map.
- **`_name(tag)`**: the nation's display name.
- **`power(tag)`**: the country's men under arms (`strength`) + warship tons / 10.
- **`naval_power(tag)`**: warship tons. Merchant ships (`civilian`) are excluded.

### Pacts

- **`pact(kind, a, b)`**: the pact giving `a` rights from `b`. For an alliance either order matches. Returns None if there is none.
- **`allied(a, b)`**, **`has_access(a, b)`**, **`has_basing(a, b)`**: an alliance implies both access and basing.
- **`allies_of(tag)`**: a sorted list of allies.
- **`pacts_of(tag)`**: every pact the nation is part of.
- **`_add_pact(kind, a, b)`**: adds the pact if it doesn't exist.
- **`end_pact(kind, a, b, by=None, why="")`**: removes the pact.
  - If `by` is set, the other side resents it: -30 for 36 months for breaking an alliance, -10 for 12 months for withdrawing access or basing.
  - Logs and records it, and returns the text.

### Regard

- **`add_relation_mod(viewer, other, reason, value, months)`**: adds a remembered deed. It replaces an existing one with the same viewer, other and reason.
- **`_government_party(tag)`**: returns `(nation politics, governing party)`. For a rebel nation, its party.
- **`_backing(viewer, other)`**: backing reasons from influence entries, where one side is a small nation's government and the other a major. They are `BACKS_GOVERNMENT`, `BACKS_RISING` or `BACKS_OPPOSITION`.
- **`relation_breakdown(viewer, other)`**: a list of `(reason, value)`. The reasons are:
  - "At war with us" (-100 alone);
  - old ties or old rivalry;
  - backing;
  - ally;
  - pacts;
  - claims, theirs and ours;
  - a common enemy;
  - at war with our ally;
  - remembered deeds.
- **`relation(viewer, other)`**: the sum, clamped to ±100.
- **`_enemies(tag)`**: the root tags of every enemy in active wars.

### Requests

- **`request_score(kind, asker, asked)`**: returns `(score, need, parts)`. The parts are:
  - the asked nation's regard for the asker;
  - strength (the navies alone for basing);
  - at peace (access only);
  - prefers your enemy;
  - common war (alliance only).
- **`can_request(kind, asker, asked, by_player=True)`**: returns `(ok, why)`. It refuses when:
  - the kind is unknown;
  - either side is not a government it can treat with;
  - the player doesn't control diplomacy;
  - the two are at war;
  - the asker already has the pact (or an alliance covers it);
  - basing is asked of a nation with no ports;
  - an alliance is asked of a nation allied to the asker's enemy;
  - the request is on cooldown.
- **`_ports_of(tag)`**: land provinces the nation controls that the navy counts as ports.
- **`request(kind, asker, asked, by_player=True)`**: asks for a pact.
  - **Below the need**: the cooldown starts, the refusal is remembered, and it returns False.
  - **Otherwise**:
    - the pact is added and remembered (both ways for an alliance);
    - for access or basing, the asker's enemies resent the grantor;
    - it logs and records the request;
    - an alliance runs `check_calls`.

  Returns `(agreed, text)`.

### Calls to arms

- **`defenders(war)`**: `side_a` in a civil war (the government); otherwise `side_b`, the side declared on.
- **`check_calls()`**: runs daily. For each defender's ally not yet in the war:
  - **Allied to both sides**: marked "torn", and it stays out.
  - **The player's nation, holding diplomacy**: offered `call_event`, marked "asked".
  - **Otherwise**: `answer_call` with join = regard ≥ `CALL_REGARD`.
- **`call_event(war, defender, ally)`**: an Event with the options "Honour the alliance" and "Stay out of it". The effect is `ally_call`.
- **`answer_call(war, defender, ally, join)`**:
  - **Join**:
    - the ally is appended to the defender's side, `note_start` is called, and the intervention is recorded;
    - `announce_war` pauses the game with a popup.
  - **Refuse**:
    - the alliance is removed;
    - the defender holds `BETRAYED` against the ally.

  Logs and returns the text.

### Claims

- **`claims_by(tag, on=None)`**: province ids `tag` claims, optionally only those on `on`'s land.
- **`claimable(tag, on)`**: `on`'s land provinces next to `tag`'s own land, not already claimed.
- **`can_claim(tag, province_id, by_player=True)`**: the province must be:
  - land;
  - of another government we can treat with;
  - not already claimed;
  - next to our land.

  For the player it also needs diplomacy and 25 IP.
- **`make_claim(tag, province_id, by_player=True, note="")`**: charges the IP, appends the claim, and logs and records it.
- **`drop_claim(tag, province_id)`**: removes a claim.
- **`can_press_claims(tag, on, by_player=True)`**: needs:
  - a claim on their land;
  - not at war with them;
  - not allied with them;
  - for the player, diplomacy and 1 AP and 50 IP.
- **`press_claims(tag, on, by_player=True)`**: declares a war of kind "war".
  - It is named "A-B War", with the claimant as `side_a`.
  - It charges the costs, appends the war, and calls `note_start` and `announce_war`.
  - Access and basing pacts between the two are removed.
  - It runs `check_calls`.
- **`settle_claims(winners, losers)`**: on a surrender, each claim by a winner on a loser's province that the winners control is handed over: the owner becomes the controller, in both the object and the map data. Those claims are dropped. Returns how many provinces changed hands.

### Monthly

- **`treaties_month()`**:
  - Remembered deeds lose a month; those at 0 are dropped.
  - Every access or basing pact whose grantor's regard for the holder is below 0 is ended by the grantor.
  - Exceptions: alliances, regime pacts, and grants made by the player's own nation while the player holds diplomacy.
- **`answer_for_player(kind, asker)`**: `request_score` with the player's nation as the asked side, for the UI.
