# borderWar.py

The war across the border. `BorderWarMixin` is mixed into `simulation.Simulation` (`self` is the simulation). Its settings come from `state_politics.json` under `"border"`. Its state is kept in `state_politics[tag]["border"]` and saved with it. Every roll uses its own seed. The State window's Border tab shows it.

Saravia's Blancos drew men, horses and rifles from Rio Grande do Sul, and the Maragatos sympathised with them. While the neighbour's rising is on (the civil war in `war_nation` led by `rebel_party`), four things happen:

- **Stances.** When the rising starts, each lord takes a stance: aid, enforce or neutral.
  - A Federalist (the `friends` party) aids with chance 55%, +20 if they dislike the state's president, +10 if aggressive, -20 if defensive.
  - A lord of another party (the PRR) enforces the border with chance 45% + opinion of the president / 200, +10 if defensive.
- **Smuggling.** Once a month, every aiding lord within `NEAR_HOPS` of the land the neighbour or its rebels hold sends help to the nearest rebel unit within `SEND_HOPS`:
  - 60 to 220 Remingtons, paid with their own money at 3 a rifle. A lord who can't afford them sends what they can, and the Blancos pay for 20 to 60.
  - Volunteers: 0.15% of the fief's people, taken from its recruits.

  The fief also shelters rebels who cross (`border_shelter`, asked by `incursions.py`).
- **Closure.** After `CLOSE_AFTER_DAYS`, Rio closes the border. A Brazil player decides in an event. Once it is closed:
  - The patrols catch smugglers near them. A caught lord loses the rifles (seized into the fief), 5 influence and the president's regard, and tension rises.
  - Shelter ends wherever a patrol stands.
- **The player's stance.** A family player chooses a stance and has four actions:
  - **blind**, turn a blind eye:
    - Federalist neighbours in the region like the player (+15).
    - Federalist lords are 15 points easier to win as vassals.
    - Smugglers passing next to the player's fief pay a point of money per rifle.
    - While the border is closed, the president finds out with 20% a month (-15).
  - **enforce**, keep the border:
    - The president likes it (+15) while the border is closed.
    - Commissions are 15 points easier.
    - Federalists resent it (-10).
    - The player's fief militia patrols.
  - **neutral**, stand aside.
  - **Patrols** (1 AP, 30 days), **running rifles** (1 AP, 15 IP, 150 rifles) and **hunting a smuggler's fief** (1 AP).

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `CLOSE_AFTER_DAYS` | 30 | Days into the war after which Rio closes the border. |
| `NEAR_HOPS` | 2 | A lord this close to the border, in provinces, smuggles. |
| `SEND_HOPS` | 3 | How far smugglers carry rifles and volunteers to a rebel unit. |
| `RIFLE_ID` | 3 | Equipment id of the Remington Rolling Block, the old National Guard's rifle. |
| `RIFLE_COST` | 3 | What a smuggled rifle costs a lord, in money. |
| `SMUGGLE_RIFLES` | (60, 220) | Range of rifles smuggled in a month. |
| `VOLUNTEER_SHARE` | 0.0015 | Share of the fief's people who go as volunteers each month (taken from its recruits). |
| `PATROL_AP`, `PATROL_DAYS` | 1, 30 | Cost and length of a player's patrol order. |
| `PATROL_MEN` | 800 | A patrol of this many men catches a nearby smuggler 1 time in 3 (`PATROL_CATCH` × men / 800, capped at 2×). |
| `PATROL_CATCH`, `PATROL_CATCH_CAP` | 0.33, 0.85 | Catch chance per full-size patrol, and the highest catch chance. |
| `ENFORCER_CATCH` | 0.08 | Added catch chance for each neighbouring lord who keeps the closed border. |
| `RUN_AP`, `RUN_IP`, `RUN_RIFLES` | 1, 15, 150 | Cost of running rifles, and how many. |
| `HUNT_AP` | 1 | Cost of hunting smugglers. |
| `BLIND_FOUND_OUT` | 0.2 | Monthly chance the president learns of a blind eye while the border is closed. |
| `PATROL_TYPES` | (1, 2, 3, 5, 6) | Unit types that patrol: infantry, cavalry, artillery, HQ, militia. |
| `STANCES` | aid, enforce, neutral | Stances an AI lord can take. |
| `STANCE_WORDS` | | Labels: aid "helps the rising", enforce "keeps the border", neutral "stands aside", blind "turns a blind eye". |

**The spec** (`state_politics.json`, `<tag>.border`):

| Key | Meaning |
| --- | --- |
| `war_nation` | The neighbour whose civil war spills over (Uruguay). |
| `rebel_party` | The rising's party (the Blancos). |
| `friends` | The state's party that sides with the rising (the Federalists). |

**The state** (`border`):

| Key | Meaning |
| --- | --- |
| `war`, `rebel` | The war's id and the rebel nation's tag. `war` is None while there is no war. |
| `since` | The day the spillover began. |
| `closed`, `closed_day` | Whether Rio has closed the border, and when. |
| `asked` | Whether the Brazil player has had the closing event (or Rio has decided). |
| `stance` | `{lord id: aid, enforce or neutral}`. |
| `patrols` | `{unit id: last day}` for the player's patrol orders. |
| `rifles`, `volunteers`, `caught` | Running totals: rifles sent, volunteers sent, smugglers caught. |
| `player` | The player's stance: blind, enforce or neutral. |

## `BorderWarMixin`

### State

- **`border_spec(tag)`**: the spec.
- **`border_state(tag)`**: the state's border dict, created empty the first time it is needed. None if the state is not a state of fiefs.
- **`border_war(tag)`**: `(war, rebel tag)` of the active civil war in `war_nation` for `rebel_party`, or `(None, "")`.
- **`border_active(tag)`**: True while the spillover is on.
- **`border_fiefs(tag, hops)`**: fiefs within `hops` provinces of land held by the neighbour or its rebels.
- **`_rebel_root(tag)`**: the nation a rebel nation broke from.
- **`_land_within(pid, hops)`**: the land provinces within `hops` of `pid`, `pid` included.
- **`_border_rng(tag, what)`**: a seeded random generator for that day.
- **`_set_modifier(person, target_id, reason, value, months)`**: an opinion modifier that replaces any earlier one with the same reason, so it doesn't pile up.
- **`_border_log(tag, text, tell)`**: adds a line to the state's log. With `tell`, it is also a message to the player.

### Stances

- **`lord_stance(tag, lord_id)`**: the lord's stance. For the player, the player's stance.
- **`_pick_stances(tag, border)`**: rolls every AI lord's stance when the war begins (see above).

### Daily and monthly

- **`daily_border()`**: runs for each state every day.
  - If there is no war, it ends the spillover if one was on.
  - When a new war starts, it resets the state and picks stances. A log line says how many lords side with the rising.
  - It drops expired patrol orders.
  - After 30 days it calls `_federal_closure`.
- **`_federal_closure(tag, border)`**: Rio closes the border. A Brazil player instead gets the event "Close the southern border?". Its effects are `{"state": {"kind": "border_close", ...}}`: close it, or leave it open.
- **`close_border(tag, close)`**: closes the border, or with `close=False` records that Rio leaves it open.
- **`_end_spillover(tag, border)`**: the war is over and the border opens again.
- **`monthly_border()`**: the month's smuggling and the effects of the player's stance.

### Patrols

- **`patrolling_units(tag)`**: the units of the state's root nation in border fiefs, of `PATROL_TYPES`, that patrol:
  - Any unit the player ordered on patrol.
  - While the border is closed, also:
    - The player's units in their fief's militia, if the player enforces.
    - AI units, except the militia of a lord who doesn't enforce.
- **`catch_chance(tag, pid)`**: the chance a smuggler from that fief is caught this month: the sum of 0.33 × men / 800 (at most 2×) for each patrol within a province, plus 0.08 for each neighbouring enforcing lord while the border is closed. At most 0.85.
- **`_player_patrol_near(tag, pid)`**: True if a patrol the player commands is within a province of that fief.
- **`order_patrol(unit_id)`**: the player sends a unit they command, standing in a border fief, on patrol (1 AP, 30 days). Returns `(ok, text)`.

### Smuggling

- **`_rebel_unit_near(rebel, pid, hops)`**: the rebel field unit or HQ within `hops` of the fief that receives the help. Units in the fief itself come first, then non-HQs, then the biggest.
- **`_smuggling_month(tag, border, rebel)`**: each aiding AI lord near the border rolls the month's rifles and volunteers.
  - If caught: `_caught_smuggling`.
  - If not:
    - The lord pays for the rifles, and they are delivered (`_deliver`) and counted.
    - A player turning a blind eye next to the fief gets money.
    - The other Federalists think better of the lord (`_rally_federalists`).
- **`_deliver(unit, rifles, volunteers, source)`**: delivers to the rebel unit, under the fief lock.
  - The rifles are added to its equipment.
  - The volunteers join it: they come out of the source fief's recruits and are added to the province's soldiers, and the unit's consumption is recalculated.
- **`_caught_smuggling(tag, border, lord, pid, rifles, governor, by_player)`**: a smuggler is caught.
  - The rifles are seized into the fief and the catch is counted.
  - The lord loses 5 influence, and the president thinks less of them ("Smuggled rifles to the Blancos", -20 for 24 months).
  - If the player's men made the catch:
    - The player gains 5 IP.
    - The president likes the player ("Caught smugglers", +8 for 12 months).
    - The lord resents the player ("Caught my men at the border", -20 for 24 months).
  - Tension rises by 3, and the catch is logged.
- **`_rally_federalists(tag, lord, value)`**: every other Federalist lord gets "Helps our Blanco brothers" (2 × `value`, 6 months) toward the lord.
- **`_add_state_tension(tag, value)`**: `stateCrisis.add_state_tension`, if that module is present.

### The player's stance

- **`set_border_stance(stance)`**: sets the stance to blind, enforce or neutral. Only a family that holds a fief can take a stance. Returns `(ok, text)`.
- **`_player_stance_month(tag, border)`**: the month's effects of the player's stance on the region's Federalist lords and the president (see above).
- **`border_commission_bonus()`**: 15 commission chance points while the player keeps the closed border.
- **`border_vassal_bonus(lord)`**: 15 chance points to win a Federalist lord as a vassal while the player turns a blind eye.

### The player's actions

- **`run_rifles()`**: from a fief of the player's near the border, 150 rifles go to the nearest rebel unit (1 AP, 15 IP).
  - The patrols may catch the convoy (`catch_chance`). The rifles are then seized, and the president thinks less of the player (-15).
  - If it gets through:
    - The Federalists like the player.
    - The rising's leader thinks better of them ("Sent us rifles", +10 for 24 months).
- **`_rebel_leader(rebel)`**: the leader of the rebel Main HQ.
- **`hunt_targets()`**: aiding lords' fiefs within 2 provinces of the player's fiefs.
- **`hunt_chance(pid)`**: 30 + the player's men within a province / 40, from 10 to 85, in percent.
- **`hunt_smugglers(pid)`**: an ambush (1 AP).
  - On success, a convoy of 60 to 220 rifles is caught (`_caught_smuggling(by_player=True)`), and the player gains 5 more IP.
  - On failure, the lord resents it ("Set an ambush for my men", -10).

### Incursions and the console

- **`border_shelter(host, intruder, province_id)`**: does this fief shelter rebels who crossed into it? Yes if all of these hold:
  - The spillover is on, the host is the state's country, and the intruder is the rising.
  - The fief's lord aids or turns a blind eye.
  - No patrol stands there while the border is closed.
- **`border_lines(tag)`**: the debug console's lines (`STATE`): the war, the totals, each lord's stance and the patrols.
