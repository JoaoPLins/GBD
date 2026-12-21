# statePolitics.py

Brazil's states run as fiefs, after Crusader Kings. So far only Rio Grande do Sul. `StatePoliticsMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. The data comes from `QgizFiles/state_politics.json`, and the UI is the State window (F; `stateWindow.py`).

- **Fiefs.** Every province of the state except its capital is a fief of a family. Its head, the lord (coronel), leads the province's militia or names someone of the family to lead it. The lord also names the province's deputy to the Assembleia.
- **The capital.** It belongs to the state government. The president names its seats.
- **Lieges.**
  - In each region, the most influential lord of each party is its boss, and answers to the president.
  - The region's other lords answer to their party's boss.
  - An AI lord who dislikes their liege may swear to another.
- **Elections.** When the term ends, the Assembleia elects the president: the leader of the party with the most seats.
- **The player as a family.** The player commands:
  - their fief's militia;
  - their vassals' levies while called up;
  - a commission (a unit in the Brigada Militar or the federal army).

  They hold no ministry unless they become the state's president.

Other modules add to the same state dict:

- borderWar.py: "border";
- fiefRivalry.py: feuds, raids, vacant fiefs, vassals, the boss post;
- stateCrisis.py: tension, the rising, the coup, succession;
- stateNavy.py: the squadron and the flotilla.

## Values

| Name | Value | Meaning |
|---|---|---|
| `STATE_POLITICS_JSON` | `QgizFiles/state_politics.json` | Per state tag: assembly, capital_seats, governing_party, opposition_party, term_ends [y, m], term_years, governor {...}, leaders [...], regions {name: {provinces, federalist share}}, seed, family_wealth, border, rising, squadron, tension. Keys starting with `_` are comments. |
| `MILITIA` | 6 | The militia unit type. |
| `ADULT` | 18 | Adult age. |
| `LORD_TYPES` | (3, 5, 2, 1, 0, 4) | The order in which person types are picked to head a fief: politician, notable, engineer, officer, spy, agitator. |
| `LORD_RANK` | Colonel's index | A lord leading their own militia is at least a Colonel (of the old National Guard). |
| `DEPUTY_IP` | 5 | IP to name a fief's deputy. |
| `COMMANDER_AP` | 1 | AP to name the militia's commander. |
| `LEVY_AP`, `LEVY_IP` | 1, 15 | The cost to raise a levy. |
| `LEVY_SHARE`, `LEVY_CAP` | 0.02, 0.05 | A levy raises 2% of the population, up to 5% under arms. It is also limited by the province's recruits. |
| `FEALTY_AP`, `FEALTY_IP`, `FEALTY_DAYS` | 1, 20, 180 | The cost to swear fealty, and the wait before swearing again. |
| `CALL_AP`, `CALL_DAYS` | 1, 90 | The cost to call a vassal's levy, and how long it answers to the player. |
| `COMMISSION_AP`, `COMMISSION_IP`, `COMMISSION_DAYS` | 1, 30, 90 | The cost to seek a commission, and the wait between attempts of each kind. |
| `COMMISSION_TYPES` | (1, 2, 3, 5) | The unit types a commission can give: infantry, cavalry, artillery, HQ. |
| `SWITCH_OPINION`, `SWITCH_CHANCE` | -25, 0.10 | An AI lord at -25 or worse toward their liege swears to someone they like better, with 10% a month. |
| `FIEF_IP_PER_DAY`, `VASSAL_IP_PER_DAY` | 0.4, 0.15 | The player's daily IP per fief and per vassal. |
| `FREE_IP_PER_DAY` | 1.0 | The daily IP of a player with no government above them (Brazil). |
| `_SPEC_CACHE` | dict | Parsed JSON, by path. |

## State dict (`self.state_politics[tag]`)

| Key | Meaning |
|---|---|
| `assembly` | The house's name (Assembleia dos Representantes). |
| `capital`, `capital_seats`, `capital_deputies` | The capital's province id, its number of seats, and the ids of its deputies. |
| `governing_party`, `opposition_party` | Party ids. |
| `term_ends`, `term_years` | The next election date [y, m] and the term length. |
| `governor` | The state president's person id. |
| `fiefs` | {pid str: {lord, deputy, militia (unit id), region, commander}}. |
| `lieges` | {vassal id str: liege id}. Bosses answer to the governor. |
| `bosses` | {region: {party id str: boss id}}. |
| `called` | {militia unit id: the last day it answers to the player}. |
| `last` | {action: day}: the player's cooldowns (fealty, commission_state, commission_federal). |
| `log` | The last 40 lines of "m/y: text". |

## Functions

- **`load_state_spec(path)`**: the parsed JSON {tag: spec}, cached.

## StatePoliticsMixin

### Setup

- **`setup_state_politics(path)`**: builds `state_politics` for each state in the data that exists as a nation. It seeds `random` with the spec's seed while doing so, and restores it afterwards.
- **`_setup_state(tag, spec)`**: builds one state, in this order:
  1. **Named people.** It creates the governor and the leaders from the data, with party, faction and bio. They are marked important. The governor leads their party; leaders lead their party and faction if those have no leader yet.
  2. **Parties.** Everyone else in the state takes a party by their region's `federalist` share. The player keeps their own starting party (`player_start_party`).
  3. **Lords.** For each province (not the capital) it picks the lord, in order:
     - the player, if the province is their home;
     - a named leader whose home it is;
     - `_pick_lord`;
     - a newly created notable.
  4. **The fief.** The lord's family follows the lord's party, the province's militia unit is linked, the lord leads it (unless the lord is the player and already leads another unit), and a deputy is picked.
  5. **The state as a whole.** Bosses and lieges, the capital's seats, and the player's starting money (`family_wealth`, 1500).
- **`_region(tag, pid)`**: the region's name, or "".
- **`_adults_of(tag, pid=None, family=None, region=None)`**: living adults of the state, optionally filtered.
- **`_pick_lord(tag, pid, taken)`**: the province's adult best placed to be lord. Types are ranked by `LORD_TYPES`, then by influence. The player and navy men are excluded.
- **`_new_lord(tag, province, region)`**: creates a notable as lord (a random name and stats).
- **`_family_follows(tag, lord)`**: the family's members take the lord's party (important people and the player excepted).
- **`_set_bosses_and_lieges(state)`**: in each region and party, the boss is the most influential lord, important people first.
- **`_fill_capital_seats(tag, state)`**: the governor's party's adults in the capital, best at politics first, fill the capital's seats. People who already hold a fief or a seat are skipped.

### Who is who

- **`_states()`**: the dict, made if missing.
- **`feudal_state(tag)`**: the state's dict, or None for a nation that isn't a state of fiefs.
- **`state_governor(tag)`**: the president, as a Person.
- **`feudal_player()`**: True while the player plays a family and is not the president. `player_holds_ministry` then answers False.
- **`fief(tag, pid)`**, **`lord_of(tag, pid)`**, **`liege_of(tag, person_id)`**, **`vassals_of(tag, person_id)`**, **`fiefs_of(tag, person_id)`**, **`player_fiefs()`**: lookups.
- **`family_of(person)`**: adults with the same family name in the same region, excluding the person.
- **`fief_of_unit(unit)`**: (tag, pid) if the unit is a fief's militia, else None.
- **`fief_commands(unit)`**: whether the player commands the militia, as its lord or while it is called up. `commandRights.player_commands` asks this.
- **`_fief_lock()`**: the simulation's state lock (a null context before it exists).
- **`_state_today()`**: tick_count // 24.

### The assembly

- **`state_assembly(tag)`**: [(seat province, deputy, named by)] for each seat: the fiefs, then the capital.
- **`assembly_seats(tag)`**: {party: seats}.
- **`_pick_deputy(state, pid)`**: who a lord names as deputy. The pool is the lord's family among the candidates, else all candidates, else the lord. From the pool it takes the best by politics + influence / 2.
- **`deputy_candidates(lord, pid, state=None)`**: the lord, their family, and the province's adults of the lord's party who don't already sit or hold a fief elsewhere. The governor is excluded.

### Militia

- **`militia_candidates(lord, pid)`**: the lord, their family, and the province's officers (type 1) of the lord's party. Navy men and those commanding an army unit are excluded.
- **`_set_militia_commander(state, pid, person)`**: makes `person` the militia's commander.
  - It clears the old commander and frees the person from their old post.
  - It raises their rank to what the unit needs (at least Colonel for the lord).
  - It updates the leadership.

### Monthly and daily

- **`state_ip_per_day(person)`**: the player's extra IP a day: 0.4 per fief + 0.15 per vassal, or 1.0 with no government above them. `politics.ip_per_day` adds it.
- **`daily_state_politics()`**: drops expired levy calls.
- **`monthly_state_politics()`**: for each state: heirs, posts, fealty, the election, and dropping expired levy calls.
- **`_state_log(tag, state, text, tell=False)`**: appends to the log, and tells the player if `tell`.
- **`_state_heirs(tag, state, rng)`**: a dead lord's fief goes to the family's eldest free adult, together with the lord's liege and vassals. With no heir, the vassals are orphaned and the fief is left vacant (`fief_left_vacant`, fiefRivalry). Without fiefRivalry, it goes to `_pick_lord`.
- **`_orphan_vassals(state, lord)`**: the dead lord's vassals answer to the dead lord's liege.
- **`_state_posts(tag, state)`**: fills vacant posts.
  - **Deputies**: a vacant seat is filled; the player names themselves.
  - **Militia commands**:
    - an AI lord takes the first candidate;
    - the player's own militia is left for the player to fill, unless the player is away on a commission, in which case the family steps in (`_hand_militia_on`).
  - **Capital seats**: refilled if short.
- **`_state_fealty(tag, state, rng)`**: AI vassals at -25 or worse toward their liege may (10%) swear to a better-liked option.
- **`_swear(state, vassal, old, new)`**: sets the liege.
  - The old liege holds "Broke fealty to me" -25.
  - The new liege holds "Swore fealty to me" +15.
  - The vassal holds "My liege" +10.
  - Each lasts 24 months.
- **`_state_election(tag, state)`**: at the term's end, the leader of the largest party (else its most influential lord) becomes president. The president's vassals move to the new one.

### The player's actions

- **`_player_and_state()`**: (player, the player's state dict).
- **`_pay(player, ap=0, ip=0)`**: checks and spends the AP and IP. Returns (ok, why). Used throughout the state modules.
- **`_player_fief(pid)`**: (player, state, fief, why), when the player holds the fief.
- **`fief_appoint_deputy(pid, person_id)`**: 5 IP. The deputy holds "Named me deputy" +10.
- **`fief_appoint_commander(pid, person_id)`**: 1 AP. The player can't lead their militia while holding a commission. The new commander holds "Gave me our men" +10.
- **`fief_levy_size(pid)`**: (men the next levy raises, the most under arms).
- **`fief_raise_levy(pid)`**: 1 AP and 15 IP. Adds the men to the militia. A president of another party holds "Arms the opposition" -10.
- **`liege_options(person)`**: whom a lord may swear to:
  - the president;
  - every boss;
  - more influential lords of their own region.

  Never one of their own vassals.
- **`swear_fealty(liege_id)`**: 1 AP and 20 IP, once in 180 days.
- **`call_levy(vassal_id)`**: 1 AP. The vassal's militias answer to the player for 90 days, and the vassal holds -5. A vassal at -20 opinion refuses.
- **`commission_chance(kind)`**: the chance, clamped to 5-95%.
  - **"state"** (the Brigada): 25 + the president's opinion × 0.6 + influence / 4, then +15 for the president's party or -25 for another, plus `border_commission_bonus`.
  - **"federal"**: 20 + influence / 3 + army skill / 5, plus the border bonus.
- **`commission_units(kind)`**: the units a commission can give.
  - **"state"**: the state's units.
  - **"federal"**: the country's units standing in the state.
  - Excluded: militia, the Main HQ, naval units, the Home Army HQ, types outside `COMMISSION_TYPES`, and units the player already leads.
- **`seek_commission(kind)`**: 1 AP and 30 IP, once in 90 days for each kind.
  - **A failure**: the president holds -5 (state kind only).
  - **Success**: `_give_commission` with `_commission_pick`.
- **`_commission_pick(units)`**: the biggest unit with no commander, else the biggest.
- **`_give_commission(player, unit, chooser=None)`**: the player takes the unit.
  - Their militia goes to the family (`_hand_militia_on`).
  - A command they held before goes to the chooser's pick (`_vacate_command`).
  - The unit's commander joins the staff.
  - The player gets the rank the command needs.
- **`_hand_militia_on(state, pid, player)`**: someone of the family takes the militia, else a local adult (the player's party first). The player stops leading it.
- **`_vacate_command(unit, player, chooser=None)`**: when the player gives up a command, the chooser (or the commander of the HQ above) picks a successor.
  - The successor must be a candidate the chooser outranks (`outranked_by`).
  - Their rank is capped below the chooser's (`appoint_rank_limit`).
  - Returns the pick.

### For the window and the console

- **`province_label(pid)`**: the province's name.
- **`state_summary(tag)`**: [(label, value)]: the president, the seats, the term's end, the number of fiefs.
- **`state_debug_lines(tag)`**: the `STATE` console listing: the summary, each fief with its lord, party, liege, deputy and militia size, and the last 8 log lines.
