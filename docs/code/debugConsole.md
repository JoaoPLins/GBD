# debugConsole.py

The debug console. It is a bar along the bottom of the screen that opens with the `'` key (or `` ` ``, the key left of 1 on ABNT2 keyboards) and sends text commands to the game engine. `DEBUG on` must come first; until then only `HELP` and `DEBUG` work. `game.py` creates it as `game.console`, passes it key and wheel events, and calls `draw` each frame.

Each command runs under `sim.state_lock` inside a `try`. If a command raises an exception, the error is printed in the console and the game keeps running.

## Values

| Name | Value | Meaning |
|---|---|---|
| `LOG_FILE` | `WRITE_DIR/debug_log.txt` | Where `LOG on` appends every message. |
| `OUTPUT_LINES` | 400 | Lines of output kept. |
| `VISIBLE_LINES` | 14 | Lines shown at once. |
| `HISTORY` | 50 | Commands kept for the Up and Down keys. |
| `TOGGLE_KEYS` / `TOGGLE_CHARS` | K_QUOTE, K_BACKQUOTE / "'", "`" | The keys that open and close the console. |
| `INFO`, `GOOD`, `BAD`, `DIM`, `LOG_COLOR`, `ACT_COLOR` | RGB | Text colours: plain output, success, error, echo and hints, log messages, character actions. |

## Commands

The module docstring lists every command, and `HELP` prints that list.

| Command | Method | What it does |
|---|---|---|
| `DEBUG on\|off` | (in `execute`) | Turns debug mode on or off. |
| `HELP` | `cmd_help` | Prints the command list from the docstring. |
| `TAG [nation\|id]` | `cmd_tag` | With no argument, shows who you play. With a nation, plays it as `_leader_of`. With a person id, plays that person and their nation (`people.set_player`, `sim.set_player_nation`, `game._on_player_nation_changed`). |
| `FOG [on\|off]` | `cmd_fog` | `game.graphics.fog_of_war`. |
| `REV [nation] [party]` | `cmd_rev` | The first opposition party (or the one named, by id or short name) rises now: `sim.start_civil_war`. |
| `LOG [on\|off]` | `cmd_log` | Echoes every log message of every nation to the console, the terminal and `debug_log.txt`, and prints the backlog of the politics log and the combat reports. |
| `EYE [on\|off]` | `cmd_eye` | `politics.debug_eye`: shows hidden loyalty, personality, opinions and skills. |
| `ACT [on\|off]` | `cmd_act` | Shows the actions other characters take. |
| `INF <major> [nation] <value>` | `cmd_inf` | Sets a major's influence entry in a small nation. |
| `PEACE [terms]` | `cmd_peace` | Ends the player's first war now with `diplomacy.make_peace`. With no terms it is a white peace. The terms must be in `available_terms(war)`. |
| `DIP [on\|off\|auto]` | `cmd_dip` | `diplomacy.player_override`: on or off forces who holds diplomacy; auto goes back to the rule (`None`). |
| `GOV [nation]` | `cmd_gov` | Each house's seats and next election, the president and the cabinet, marking the ministries that are yours. |
| `MINISTRY <key>` | `cmd_ministry` | `politics.give_player_ministry`. |
| `ELECTION [nation]` | `cmd_election` | Elects every house now. |
| `RELATIONS [nation]` | `cmd_relations` | How each government regards that nation and why, its pacts, claims and regimes, and the request scores. |
| `MORALE [nation] [value]` | `cmd_morale` | Shows a nation's morale. With a value, sets every unit to it and clears the morale cache. |
| `AIPEACE` | `cmd_aipeace` | Every AI side at war clears its cooldown and runs `ai_consider` now. Prints its morale, men ratio and decision. |
| `DIPLOLOG [n] [nation]` | `cmd_diplolog` | The last n entries of `diplomacy.history` (default 20). |
| `AID [nation]` | `cmd_aid` | That side asks its backer for arms now. |
| `ARREST [id]` | `cmd_arrest` | `prisons.request_arrest`: a guard asks you to arrest that person, or the likeliest suspect. |
| `AIARMY [on\|off]` | `cmd_aiarmy` | `sim.ai_commands_player_army`: the war AI also commands your units each morning. |
| `PLAN [nation]` | `cmd_plan` | The war AI's plan (`sim.nation_ais[tag]`): strategy, goal, main body, target, raids. |
| `SHIPS [nation]` | `cmd_ships` | Task forces and ships (where, mission, crew, voyage) and the navy log. |
| `INCURSIONS [n] [nation]` | `cmd_incursions` | Troops on neutral land, border clashes, border guards, pressure, interned men and the incursion log. |
| `SCHEMES [nation]` | `cmd_schemes` | Commanders' schemes: stalled, lost and held orders, commanders off sick (commanderSchemes); glory attacks and truces (commanderInitiative); leakers, inflated reports and hoarders (commanderGraft); the last 8 border incidents. |
| `COUP` | `cmd_coup` | The player's plot (`coup_state`, refusal, forces, points, members), past coups, coup regimes, and the AI's plots (`ai_coups_summary`). |
| `GOALS` | `cmd_goals` | War goals (warGoals): confidence and its trend, who issues the goals, each goal's progress, and the change log. |
| `STATE [tag]` | `cmd_state` | A state of fiefs (default RGS): `state_debug_lines`, plus `border_lines`, `crisis_lines`, `state_navy_lines`, feuds and tributes. Clears the console first. |
| `CLEAR` | `cmd_clear` | Empties the output. |

## class DebugConsole

| Attribute | Meaning |
|---|---|
| `game` | The `Game`. |
| `open` | Whether the bar is shown. |
| `enabled` | Debug mode (`DEBUG on`). |
| `text` | The line being typed. |
| `lines` | Output, as [(text, colour)]. |
| `history`, `_history_at` | Past commands and the position while browsing them. |
| `scroll` | Lines scrolled up from the bottom. |
| `rect` | The bar's screen rect, or None when closed. |
| `show_log`, `show_act` | LOG and ACT. |
| `_font` | A monospace font, made lazily. |
| `commands` | {NAME: method}. |

- **`sim`** (property): `game.simulation`.
- **`write(text, color=INFO)`**: adds lines, keeps the last 400, and scrolls to the bottom.
- **`_listen()`**: sets `sim.debug_sink` to `on_message` while LOG or ACT is on, else None.
- **`on_message(kind, tag, text)`**: the sink. `kind` is "log" or "act". It writes the line with the game date and, with LOG on, prints it and appends it to `LOG_FILE`.
- **`_switch(args, current)`** (static): "on", "1" or "true" gives True; "off", "0" or "false" gives False; nothing flips `current`.
- **`is_toggle(event)`**: whether the key opens or closes the console.
- **`handle_key(event)`**: True when the console took the key. While it is open it takes every key:
  - Enter runs the line;
  - Esc closes the console;
  - Backspace deletes a character;
  - Up and Down browse the history;
  - PgUp and PgDn scroll;
  - printable characters are typed.
- **`handle_wheel(dy)`**: scrolls while open.
- **`blocks(pos)`**: whether a click falls on the open bar (so the map ignores it).
- **`execute(line)`**: echoes the line and handles `DEBUG`. Then it looks up the command, checks debug mode, and runs it under the lock.
- **`cmd_*`**: one method per command (table above).
- **`_leader_of(tag)`**: who to play a nation as: the Main HQ's commander, else its most influential adult officer (type 1), else its most influential adult.
- **`_politics_tag(args)`**: the country tag a politics command is about.
- **`draw(screen)`**: draws the bar.
  - It shows the last lines, wrapped to the width (the font is monospace).
  - The input line has a blinking cursor.
  - A status corner shows the mode and the flags LOG, ACT, EYE and NOFOG, plus a note when scrolled.
