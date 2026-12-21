# events.py

Events. For now they are placeholders: they don't script the story but push the same numbers the politics uses (tension, the executive-parliament bar, opinions, the player's points). Each month every event whose conditions hold fires with its chance. Events for the player's nation queue for the player and pause the game; the AI takes the first option everywhere else. Code elsewhere also puts one-off events before the player (`offer`): peace offers, incursions, alliance calls, coups, state crises, confidence. Their options carry effects that call back into those systems.

## `events.json`

`events`: a list of events, each with:

| Field | Meaning |
| --- | --- |
| `id` | Unique key. |
| `title`, `text` | What the popup shows. |
| `nation` | The only nation it fires for ("" for any nation with politics). |
| `chance` | Chance a month, once its conditions hold (default 0.05). |
| `cooldown_months` | Months before it can fire again for the same nation (default 12). |
| `conditions` | `civil_war` (true/false), `min_tension`, `max_tension`, `min_balance`, `max_balance` (the bar: -100 the executive to +100 parliament), `player_party` (only while the player belongs to that party in that nation). |
| `options` | `label` and `effects` each. The first option is what the AI picks. |

The current events are all for Uruguay: `gaucho_unrest`, `batlle_speech`, `arms_smuggling`, `newspaper_attack`, `pact_talks`, `harvest_festival`, `war_volunteers`.

### Option effects

| Key | Effect |
| --- | --- |
| `tension` | Added to the nation's tension (kept 0–100). |
| `balance` | Moves the bar (signed; not during a civil war). |
| `toward_player_party` | Moves the bar toward the branch the player's party holds (the executive while it governs, parliament while it doesn't). |
| `ip`, `ap` | Added to the player's influence and action points (not below 0). Only for the player's events. |
| `faction_opinion` | `{faction ("player" or an id), value, months, reason}`: that faction's members' opinion of the player. |
| `leader_opinion` | `{value, months, reason}`: the player's party leader's opinion of the player. |
| `peace`, `counter`, `peace_refused` | `{war, from, terms}`: accept a peace offer, open talks with those terms, or refuse (`diplomacy`). |
| `incursion` | `{host, intruder, province, choice}`: the answer to foreign troops on our land (`incursions.resolve`: intern, shelter or expel). |
| `ally_call` | `{war, defender, ally, join}`: answer an ally's call (`diplomacy.answer_call`). |
| `state` | A choice in a state of fiefs (`sim.state_event_choice`); `label` is its text. |
| `confidence` | A choice about the player's command (`sim.confidence_event_choice`), e.g. `bigger_command`. |
| `coup` | The player's coup plot (`sim.coup_event_choice`). |
| `ai_coup` | `(plot, choice)`: the answer to the officers' plot (`sim.ai_coup_event_choice`). |
| `arrest` | `{person, reason}`: arrest someone (`prisons.arrest`). |

## Classes

All are `Saveable`. `EventOption` and `Event` are saved by value (`SAVE_BY_VALUE`), so a pending event keeps its own copy.

- **`EventOption`** (dataclass): `label`, `effects` (dict).
- **`Event`** (dataclass): `id`, `title`, `text`, `nation`, `chance`, `cooldown_months`, `conditions`, `options`.
- **`FiredEvent`** (dataclass): `event`, `nation` (whose event it is), `for_player` (it waits for the player).

### `EventManager`

| Attribute | Meaning |
| --- | --- |
| `simulation` | The simulation. |
| `events` | `{id: Event}` from `events.json`. Not saved; reloaded after a load. |
| `last_fired` | `{(event id, nation): month index}` when it last fired. |
| `pending` | `FiredEvent`s waiting for the player, the first one shown. |
| `month_index` | Months since the start (counts the monthly ticks). |

- **`after_load(ctx)`**: reloads the catalog.
- **`load(path)`**: reads `events.json` (silently nothing if missing or broken). An event without options gets a single "OK".
- **`_politics()`**: the simulation's `PoliticsManager`.
- **`player_nation()`**: the nation whose events reach the player: the player character's nation. A rebel player keeps their old nation's politics.
- **`conditions_hold(event, tag)`**: checks the event's conditions against the nation's politics (False if it has none).
- **`can_fire(event, tag)`**: not on cooldown, not already pending, and the conditions hold.
- **`monthly_tick()`**: advances the month and rolls every event for every nation with politics. Returns the events fired.
- **`fire(event_id, tag)`**: records it; for the player it queues and pauses, otherwise it applies option 0 at once.
- **`offer(event, tag)`**: puts a one-off event made by the code before the player and pauses.
- **`current()`**: the event shown now, or None.
- **`choose(index)`**: the player's choice: takes it off the queue, applies it under the state lock and resumes the game when the queue is empty.
- **`apply(fired, index)`**: applies the option's effects (table above) and logs it in the politics log.

## Functions

- **`describe_effects(effects, faction_name=None)`**: a short text of an option's effects for the popup, e.g. "Tension +3, -1 AP, party leader +5 opinion"; "No effect" when it has none. It describes `balance` as moving "toward the Colorados" (negative) or "the Blancos" (positive), a label from before the bar was the executive-parliament balance.
