# ai.py

Decisions for every nation the player doesn't play. Each such nation gets a `NationAI`, which, like the player's country, has two sides that decide separately: a `GovernmentAI` and an `ArmyAI`. The AI only decides: it acts through the same simulation calls the player's UI uses (for example `Simulation.set_logistics_hub`), so the simulation stays the one place where game state changes. All three classes are `Saveable` (see `savegame.py`); `SAVE_KIND` and `save_key()` name them in a save.

## Classes

### `GovernmentAI`

Government decisions (budget, goals, events, confidence). Empty for now: the government's work is done by `politics.py`, `government.py` and `warGoals.py`.

| Attribute | Meaning |
| --- | --- |
| `nation_ai` | The `NationAI` it belongs to. |

- **`save_key()`**: the nation's tag.
- **`daily_decisions()`**: does nothing yet.

### `ArmyAI`

Army decisions: where to put logistics hubs and, at war, where to march (`warAI.WarPlanner`).

| Attribute | Meaning |
| --- | --- |
| `nation_ai` | The `NationAI` it belongs to. |
| `planner` | Its `warAI.WarPlanner`, made the first time it wages war (None before). |
| `simulation` (property) | `nation_ai.simulation`. |
| `tag` (property) | `nation_ai.tag`. |

- **`daily_decisions()`**: places logistics hubs and wages war. Skipped when the nation has no logistics manager or its logistics are run by its parent (a state: Brazil runs Rio Grande do Sul's).
- **`commands_army()`**: True when the AI moves this nation's army: it must be a root nation (a state's units march with the parent's) that the player doesn't play. A player in a state leaves the rest of the parent's army to the AI; the war AI never moves the player's own units anyway (`WarPlanner.field_units`).
- **`wage_war()`**: if it commands the army, makes its `WarPlanner` if needed and runs it for the day.
- **`place_logistics_hubs(manager)`**: wants a hub at each served nation's capital it controls, at every rail province it controls with supply production (where trains load) and at the controlled rail province nearest each unit except supply columns (where trains unload). Each new one is set on the province and registered through `simulation.set_logistics_hub` with the province's controller.

### `NationAI`

| Attribute | Meaning |
| --- | --- |
| `tag` | The nation's tag. |
| `simulation` | The simulation. |
| `government` | Its `GovernmentAI`. |
| `army` | Its `ArmyAI`. |

- **`daily_decisions()`**: the government's, then the army's.

## Functions

- **`create_nation_ais(simulation)`**: `{tag: NationAI}` for every nation except the player's and the off-map foreign powers.
