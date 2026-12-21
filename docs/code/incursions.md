# incursions.py

Incursions are troops of a nation at war standing on the land of a nation that isn't in that war. `IncursionManager` (`sim.incursions`) handles them. It runs daily and monthly from the simulation. The debug console command `INCURSIONS [n] [nation]` shows its state, and so does DIPLOLOG.

## When an incursion starts

A unit counts as an intruder when:

- it falls back over a border and stands on neutral land, and
- it is still there after `INCURSION_GRACE_DAYS`.

The host then decides once per incursion. It takes the side of the party it backs (`stance`):

- **Shelter.** If the host backs the intruders' side, they stay and leave in their own time. Saravia's men across the Brazilian border are the historical case. A Federalist coronel also shelters them (`borderWar.border_shelter`).
- **Drive them out.** If the host backs the other side and has `ATTACK_RATIO` men for each intruder close by, it starts a border clash.
  - The two nations fight wherever they meet on the host's land (`sim.at_war` asks `clashing`), but no province changes hands.
  - The host's AI marches its units close by on them.
  - The clash ends when no intruder is left, after `CLASH_DAYS`, or when the two nations go to war for real.
- **Intern them.** Anyone else is asked to lay down their arms, and so is the intruder of a hostile host too weak to drive them out. Each unit's commander may refuse (`commander_refuses`), which starts a clash.
  - A unit that agrees is held until its war ends.
  - Its men count as the host's prisoners.
  - Its officers are prisoners too (they appear in the War window's Prisoners tab).
  - Its weapons are left in the province.

Every incursion also adds `INCURSION_PRESSURE` to the host's pressure to enter the war (`Diplomacy.pressure`). That pressure halves every month. On the player's land, the player decides through an event.

Units at war march around neutral land and can't be ordered into it (`Simulation.pathing`). Only units falling back cross a border.

## Border guards

A neutral nation's AI sends units close by to its provinces next to a battle. It sends `GUARD_SHARE` of the men fighting there, and brings them home `GUARD_DAYS` after the last fight.

The AI only moves a nation's own units:

- never a state's (states don't move yet);
- never the player's, unless AIARMY is on.

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `INCURSION_GRACE_DAYS` | 1 | A unit passing through gets this long before the host acts. |
| `INCURSION_PRESSURE` | 10 | Added to the host's pressure to intervene, per incursion. |
| `PRESSURE_KEPT` | 0.5 | Share of that pressure left after a month. |
| `ATTACK_RATIO` | 1.5 | Host men needed for each intruder before its AI drives them out. |
| `ATTACK_HOPS` | 2 | How close the host's units must be to march on an incursion, and to count toward the host's strength. |
| `CLASH_DAYS` | 30 | A clash ends after this long even if intruders are left. |
| `NON_COMBAT` | (4, 5) | Supply columns and HQs don't fight a clash. |
| `FIGHTING_TYPES` | (1, 2, 3) | Infantry, cavalry and guns: they march to clashes and can refuse internment. |
| `FIELD_TYPES_GUARD` | (1, 2, 6) | Infantry, cavalry and militia guard a border. |
| `REFUSE_CHANCE` | {1: 0.45, 2: 0.1, 3: 0.2, 4: 0.3} | Chance a commander refuses to lay down arms, by personality. |
| `REFUSE_STRONG`, `REFUSE_WEAK` | 0.25, 0.15 | Added when the unit outnumbers the host's men close by; taken off when the host has 1.5× its men. |
| `REFUSE_HIGH_MORALE` | 60 | Above this morale, +0.1 to refuse. A hungry, broken or empty-pouched unit always agrees. |
| `CHOICE_WORDS` | | How each choice reads in the diplomacy log (intern, attack, shelter, refused). |
| `GUARD_SHARE` | 0.5 | Share of the men fighting next door a neutral guards its border with. |
| `GUARD_HOPS` | 3 | Guards are taken from units this close to the post. |
| `GUARD_DAYS` | 7 | Guards go home this long after the last fight next door. |

## `IncursionManager(Saveable)`

Saved as `"incursions"`. `_neutral_cache` is not saved.

| Attribute | Meaning |
| --- | --- |
| `sim` | The simulation. |
| `seen` | `{unit id: day first seen on neutral land}`. |
| `decided` | `{unit id: (host, choice)}`. The choice is None while the player's event waits. |
| `clashes` | `{(host root, intruder root): day the clash began}`. |
| `pressure` | `{host root: pressure added by incursions}`. |
| `interned` | `[{"host", "origin", "men", "people", "war", "unit"}]`: men, officer ids, the war they wait for, and the unit's name. |
| `history` | `[(date, host, intruder, province, choice, note)]`. |
| `guards` | `{unit id: {"post", "from", "until", "status"}}`: border guards out. |
| `_neutral_cache` | Neutral land per nation. Keyed by the active wars, `control_version` and the pacts' `pact_version`, and cleared past 32 entries. |

### Who is where

- **`after_load(ctx)`**, **`save_key()`**: the save hooks.
- **`_root(tag)`**, **`_today()`**, **`_date()`**: helpers.
- **`_war_of(tag)`**: the active war the nation's root is in.
- **`clashing(a, b)`**: True if the two nations are fighting a border clash.
- **`_allied(a, b)`**: True if they are on the same side of an active war.
- **`host_of(unit)`**: the neutral nation whose land the unit stands on. It is None in any of these cases:
  - the unit is on water, or its own side holds the province;
  - the unit's nation is at peace;
  - the host is at war with it, allied to it, or gives it military access (`treaties.has_access`).
- **`_access(guest, host)`**: True if the guest has military access to the host's land.
- **`_at_real_war(a, b)`**: True if a and b are on opposite sides of an active war.
- **`neutral_land(tag)`**: the land provinces held by nations that are neutral to `tag`'s war (not enemies, not allies, no access), cached. It is empty when `tag` is at peace. The war AI, pathing and troop moves use it.
- **`intruders()`**: `{(host, intruder, province): [units]}`.
- **`strength_near(host, pid, hops)`**: the host's fighting men within `hops` of the province.
- **`_within(pid, hops)`**: the land provinces within `hops`.
- **`_player_host(host)`**, **`_name(tag)`**, **`_province_name(pid)`**, **`_log(tag, text)`**: helpers. `_log` writes to the politics log.

### Each day

- **`daily_tick()`**:
  1. Forgets units that have left neutral land.
  2. Notes new arrivals.
  3. Calls `incursion` for each group that has waited past the grace period. Groups already in a clash are skipped.
  4. Ends clashes, frees interned men whose war has ended, and runs the border guards.
- **`monthly_tick()`**: halves the incursion pressure. Values under 0.5 are dropped.

### Deciding

- **`ai_choice(host, intruder, pid, units)`**: one of three choices.
  - `shelter`, if the host backs the intruder.
  - `attack`, if the host backs their enemies and has 1.5× their fighting men within 2 provinces.
  - `intern` in every other case.
- **`stance(host, intruder)`**: +1 if the host backs the intruder's side, -1 if it backs the other side, 0 if neither.
- **`_backs(host, intruder)`**: True if one of the host's influence entries backs the intruder's side of its war (`diplomacy.backed_side`).
- **`incursion(host, intruder, pid, units)`**: the intruders get noticed.
  1. Pressure goes up by 10.
  2. A Federalist coronel may shelter them.
  3. If the host is the player, the player gets an event.
  4. Otherwise `resolve(ai_choice)` decides.
- **`event(host, intruder, pid, text)`**: the event "<nation> troops cross the border". It offers Intern them, Drive them out and Give them shelter (shelter first when we back their side). Each option's effect is `{"incursion": {host, intruder, province, choice}}`.
- **`resolve(host, intruder, pid, choice)`**: carries out the choice on the intruders still in the province.
  - `shelter`: the units are marked sheltered.
  - `attack`: `_drive_out`.
  - `intern`: each unit is interned unless its commander refuses. The refusers start a clash. Returns `"refused"` if nobody was interned.

  Each outcome is logged, recorded in the diplomacy history, and reported to both sides.
- **`_drive_out(host, intruder, pid, units, record)`**: starts or joins a clash, and the host's AI sends troops (not the player's).
- **`_record(host, intruder, pid, choice, note)`**: adds to `history`. Every choice except "guard" also goes to the diplomacy history (`diplomacy.record("incursion", ...)`).
- **`commander_refuses(unit, host, pid)`**: the reason a unit's commander refuses internment, or `""` if they agree.
  - They always agree if the unit is hungry, broken (status 8), out of ammo, or not a fighting type.
  - Otherwise the chance is `REFUSE_CHANCE` for their personality (balanced if there is no commander), then:
    - +0.25 if the unit outnumbers the host's men close by;
    - -0.15 if the host has 1.5× its men;
    - +0.1 if its morale is over 60.
  - The reason given is one of:
    - "the commander won't hand over their rifles" (aggressive);
    - "they outnumber the border guards";
    - "the commander refuses".
- **`_note(host, intruder, text)`**: a public combat report to both sides, plus a debug note.
- **`_send_troops(host, pid)`**: the host's fighting units and militia within 2 provinces march on the province. It skips units in battle and the player's. Returns how many moved.
- **`intern(unit, host)`**: the unit lays down its arms. Returns the men interned.
  - **The commander and officers.** Each becomes a prisoner (`Unit = "POW"`, `prisoner_of = host`, `captured_from`, `interned = True`) and is added to `combat.captured_people`. The player, if among them, escapes back to the Main HQ staff instead.
  - **The men** are added to `combat.prisoners[host][origin]`.
  - **The weapons** go into the province.
  - **Record.** The internment is recorded, and the unit is removed.

### Border guards

- **`_guard_nation(tag)`**: True if the border-guard AI may move this nation's units. It must be a root nation with an AI, and not the player's (unless AIARMY is on).
- **`posts()`**: `{(host, province): men fighting next door}`. Each entry is a neutral nation's province next to an active battle that the nation is in no way part of.
- **`_controller(pid)`**: a province's controller root.
- **`guard_borders(today)`**: runs the guards.
  - **For each post:**
    - Extends the stay of the guards already there.
    - If the post holds less than half the men fighting next door, sends more. These are infantry, cavalry or militia within 3 provinces, on the host's own land, not broken, not mobilizing and not in battle, nearest and biggest first.
  - **Guards whose time is up** march back to where they came from. A unit returning home that had been quartered, in reserve or securing its province (status 0, 2 or 7) is stood down again (`sim.demobilizing`).
- **`_hops(start, goal)`**: the distance between two provinces in hops.

### Ending

- **`_end_clashes(found, today)`**: ends clashes that are over. A clash is over when:
  - no intruder is left;
  - `CLASH_DAYS` have passed; or
  - the two nations are now at war for real (in that case the end is not announced).
- **`_release_interned()`**: once a war is over, its interned men leave the host's prisoner count. Its officers are freed and sent home (`prisons._release_to`, `diplomacy._free`), and the origin nation is told.
