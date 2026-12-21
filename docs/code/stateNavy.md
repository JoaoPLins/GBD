# stateNavy.py

Ships for a family playing a state of fiefs (Rio Grande do Sul). `StateNavyMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. It uses helpers of `statePolitics.py` (`feudal_state`, `state_governor`, `_pay`, `_state_today`, `_state_log`, `_person_name`, `_fief_lock`).

The ships in Rio Grande do Sul are Brazil's. A family commands some of them in one of three ways:
- **The admiral won over.** The player courts the admiral of the federal squadron in the state (the N4 Divisão Naval do Sul at Rio Grande). If it works, the squadron answers to the family while the admiral stays at its head and thinks well of them (checked monthly).
- **The delegado.** A commission as the federal government's man in the state gives command of the squadron while it lasts. It is lost by joining a rising or a coup against the state.
- **The state's flotilla.** The state's president, or whoever leads the Brigada Militar HQ, requisitions a merchant steamer of the state lying in one of its ports. It joins the flotilla, which answers to the Brigada's commander (the player while they hold that post or the presidency), else to the AI.

`navy.player_commands` asks `state_navy_commands`, and the navy AI leaves those ships alone. Every roll is on its own seed.

## Values

| Name | Meaning |
| --- | --- |
| `COURT_AP`, `COURT_IP`, `COURT_DAYS` | Courting the admiral: 1 AP, 30 IP, once in 90 days. |
| `DELEGADO_AP`, `DELEGADO_IP`, `DELEGADO_DAYS` | Seeking the delegado's post: 1 AP, 40 IP, once in 90 days. |
| `FLOTILLA_AP` | 1 AP to requisition a steamer. |
| `FLOTILLA_IP_BASE`, `FLOTILLA_IP_PER_100T` | Its IP cost: 5 + 1 per 100 tons of displacement. |
| `LOSE_OPINION` | 0: a won admiral whose opinion of the player falls below this takes the squadron back. |

Saved state, `state_politics[tag]["navy"]`:

| Key | Meaning |
| --- | --- |
| `patron_hq` | Id of the naval HQ that answers to the family, "" if none. |
| `how` | How: `"admiral"` (won over), `"delegado"` or "". |
| `admiral` | Id of the admiral won over (0 for the delegado). |
| `flotilla` | Ids of the ships in the state's flotilla. |

## `StateNavyMixin` methods

- **`_state_navy(tag)`**: the `navy` dict of a state of fiefs (created empty), or None if the tag isn't one.
- **`state_squadron(tag)`**: the federal naval HQ in the state: of the country's naval HQs lying (or with ships) in the state's land, its capital or a federal port bordering it (Rio Grande), the one with the most ships. None if there is none.
- **`_flotilla_commander(tag)`**: who commands the flotilla: the leader of the state's first HQ that isn't "Main HQ" or "Home Army HQ" (the Brigada Militar HQ), else the state's president.
- **`state_navy_commands(thing)`**: does the player command this ship or task force through their family? Every ship must be either in the flotilla, when the player commands the flotilla, or under the squadron HQ the family holds.
- **`squadron_admiral(tag)`**: the squadron's admiral, or None.
- **`court_admiral_chance()`**: the chance to win the admiral: 15 + their opinion of the player / 2 + (the player's influence - 50) / 3, +10 for the same party, +20 for the same family name, from 5 to 80%.
- **`court_admiral()`**: tries it (checks the cooldown, pays AP and IP). Failure: the admiral thinks 5 less of the player for a year ("Meddled with my squadron"). Success: the squadron answers to the family and the admiral thinks 15 more of them for 2 years ("Our understanding"). Returns `(ok, text)`.
- **`delegado_chance()`**: 5 + influence / 3 + the president's opinion / 4 (unless the player is the president) + 2 x the border bonus (`border_commission_bonus`, for keeping the border), from 5 to 85%.
- **`seek_delegado()`**: tries it (cooldown, cost). Success puts the squadron under the family as delegado. Returns `(ok, text)`.
- **`lose_squadron(tag, why)`**: the squadron no longer answers to the family. It is logged, and the player is told when it is theirs.
- **`monthly_state_navy()`**: for a squadron won through its admiral: lost if the HQ has a new admiral or the admiral's opinion of the player is under 0.
- **`can_raise_flotilla()`**: True when the player is the flotilla's commander.
- **`flotilla_candidates()`**: the state's merchant steamers (not sailing ships) lying in its own ports, docked or idle (status 0 or 5).
- **`flotilla_cost(ship)`**: `(AP, IP)` to requisition it.
- **`raise_flotilla_ship(ship_id)`**: requisitions it. The ship stops being civilian, leaves any HQ, gets a captain and officers (`navy._crew_ship`) and joins the flotilla. Returns `(ok, text)`.
- **`state_navy_lines(tag)`**: lines for the `STATE` debug command: whose the squadron is, and the flotilla's ships.
