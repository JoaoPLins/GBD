# stateWindow.py

The State window (F) is for a player who heads a family in a state of fiefs. Rio Grande do Sul is the only such state so far. Its button appears under Logistics, after the Junta button, while the player plays such a state (`sim.feudal_state`).

The rules are in `statePolitics.py`, `borderWar.py`, `fiefRivalry.py`, `stateCrisis.py` and `stateNavy.py`, all mixed into the simulation. This window shows their state and calls their actions. Each action returns `(ok, text)`, which is shown as a notice and at the bottom of the left column.

- **Left, "Your family"**: the state's summary, the player's fief (militia, its commander, the deputy, and raising a levy), the liege, the vassals, the player's commission, and the two Seek a command buttons.
- **Right, the tabs**: Deputy, Militia, Fealty, Vassals, Fiefs, Assembly, Border, Rivals and Power. Each tab is described below.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Tab button colours, plain and chosen. |
| `ACTION_ACCENT` | The brown of the action buttons. |
| `BAD` | Red, for bad numbers. |
| `TABS` | `[(key, label)]`: the nine tabs. |

Costs imported from `statePolitics`:

| Name | Pays for |
| --- | --- |
| `COMMANDER_AP` | Naming the militia's commander. |
| `DEPUTY_IP` | Naming the deputy. |
| `LEVY_AP`, `LEVY_IP` | Raising a levy. |
| `FEALTY_AP`, `FEALTY_IP` | Swearing fealty. |
| `CALL_AP` | Calling a vassal's levy. |
| `COMMISSION_AP`, `COMMISSION_IP` | Seeking a commission. |

The Border, Rivals and Power tabs read their own costs from `borderWar`, `fiefRivalry`, `stateCrisis` and `stateNavy`.

## `StateWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `message` | `(ok, text)` of the last action. |
| `tab` | The tab shown. |
| `fief_index` | Which of the player's fiefs is shown, when they hold more than one. "Next" moves to the next. |

- **`simulation()`**: the simulation.
- **`tag()`**: the player's nation tag.
- **`available()`**: True while the player plays a state of fiefs.
- **`toggle()`**: opens or closes the window, but opens it only while `available()`.
- **`_act(result)`**: keeps the result and shows it as a notice. A failure is shown as an error.
- **`_do(fn, *args)`**: runs an action under the state lock and shows its result.
- **`draw_open_button()`**: the "State (F)" button on the second row of the top strip.

**Helpers**

- **`_name(sim, person, title)`**: a gold `PersonLink` for the person, with their title.
- **`_party(sim, person)`**: `(party short name, colour)`.
- **`_fief(sim)`**: the province id of the fief being shown (`sim.player_fiefs()[fief_index]`), or None.
- **`_row_button(label, action, enabled)`**: a list-row hook that draws one button at the row's right end.
- **`_row_buttons(items)`**: the same with several buttons. `items` is `[(label, action, enabled)]`, and the last one is drawn rightmost.
- **`_lines(area, lines)`**: `[(text, colour)]` lines at the top of a tab. Returns the area left below them.
- **`_action_row(area, items)`**: a row of buttons that wraps. Returns the area below it.

**Border tab** (`_draw_border`). The rules are in `borderWar.py`.

- With no war across the border, it explains what will happen when the Blancos rise.
- Otherwise it shows:
  - The war, and whether Rio has closed the border.
  - The rifles and volunteers smuggled so far, and the smugglers caught.
  - The player's stance (`STANCE_WORDS`).
- Buttons:
  - **Turn a blind eye**, **Keep the border** and **Stand aside**, which set the stance.
  - **Run rifles across** (`RUN_AP`, `RUN_IP`).
- **Your units on the border**: the units the player commands that stand in a border fief, each with **Patrol** (`PATROL_AP`, `PATROL_DAYS`). It marks those already patrolling.
- **Smugglers' fiefs** (`hunt_targets`): each with its lord, the patrols' chance of catching smugglers there (`catch_chance`), and **Hunt smugglers** (`hunt_chance`, `HUNT_AP`).

**Rivals tab** (`_draw_rivals`). The rules are in `fiefRivalry.py`.

- **Lines at the top:**
  - The player's money, and each feud's score (ours-theirs).
  - The boss of the region for the player's party and both sides' power (`player_boss_challenge`).
  - Tributes paid to and by the player.
- **Actions:**
  - **Challenge for the post.** Enabled when the player has 80% of the boss's power and the IP.
  - **Demand terms** from each feud rival, for each term open to the player (`terms_open`: tribute, fealty or a fief), with its chance.
  - **Seize** for each heirless fief that can be seized (`seizable_fiefs`).
- **The lords list** combines `feud_targets` and `vassal_targets`, with their party, fiefs and opinion of the player. Each lord's buttons depend on where things stand:
  - **In a feud:** Raid (the odds as "our men v theirs", from `raid_odds`) and Peace.
  - **A possible feud target:** Feud (for a fief we could claim beside ours, if any).
  - **A possible vassal:** Court first (`approach_lord`). Once courted, Protect (with its chance) and Pay `MONEY_OFFERS[1]` (with its chance).
- **Footer:** the costs.

**Power tab** (`_draw_power`). The rules are in `stateCrisis.py` and `stateNavy.py`.

- **Tension and succession:**
  - The tension, the rising threshold, and whether the Maragatos are up.
  - The president ("gravely ill" if so), and the party's top 4 candidates to succeed them, with the lords backing each (`succession_standings`).
- **The player's plot** against the president (shown unless the player is the president): its members and exposure out of `FOUND_EXPOSURE`. Then the expected coup points out of `COUP_WIN`, the Brigada's share, and our men against the loyal men in the capital (`state_coup_preview`).
- **The federal squadron:** whether it answers to the player (through the admiral, or as Rio's delegado), and the size of the state flotilla.
- **Actions:**
  - **Call the Maragatos to arms.**
  - **Canvass the party**, for a member of the governing party who isn't the president.
  - **Strike**, and **Give up the plot**.
  - **Court the admiral** and **Seek to be Rio's delegado**, while nobody holds the squadron.
  - **Requisition** for up to two state merchant steamers, while the player can raise a flotilla.
- **Plot with**: the people who could join the plot (`state_coup_candidates`), with their party, post (their unit or their fiefs) and opinion of the player, and **Approach** (with its chance).

**Your family** (`_draw_family`), the left column:

- **The state:** the state's summary rows (`state_summary`). The president is shown as a link.
- **The fief:**
  - The fief, with Next if the player holds several.
  - The militia (name and men) and who leads it.
  - The deputy.
  - **Raise a levy**: the men it would raise and the cap (`fief_levy_size`), with its cost.
- **Ties:**
  - The player's liege and the number of their vassals.
  - The player's commission, if they lead a unit that isn't a fief's militia.
- **A commission:** "Seek a command in the Brigada Militar" and "...in the federal army", each with its chance (`commission_chance`). Each is enabled while such a unit exists and the player has the points.
- **Result:** the last action's result.

**Tabs**

- **`_draw_tabs(area)`**: the tab buttons. Returns the area below them.
- **`_draw_list(area, sim)`**: the chosen tab. Deputy and Militia need a fief.

  | Tab | Rows | Columns | Button |
  | --- | --- | --- | --- |
  | Deputy | `deputy_candidates` | party, politics skill, influence; "sits" for the current deputy | **Name** (`DEPUTY_IP`) |
  | Militia | `militia_candidates` | army skill, age; "leads" for the current commander | **Lead** (`COMMANDER_AP`) |
  | Fealty | `liege_options` | party, opinion; "your liege" for the current liege | **Swear** (`FEALTY_AP`, `FEALTY_IP`) |
  | Vassals | the player's vassals | party, fiefs, opinion | **Call levy** (`CALL_AP`) |
  | Fiefs | every fief of the state, by region | region, lord, party, liege, militia men | none |
  | Assembly | every seat (`state_assembly`) | deputy, party, who named them | none |

- **`draw()`**: the window over the dimmed map. The title is the state's name, with a hint line and Close (placed clear of the AP box). Under it, "Your family" takes 38% of the width, and the tabbed box takes the rest.
