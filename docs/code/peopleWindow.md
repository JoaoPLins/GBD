# peopleWindow.py

The People window (C), styled after Crusader Kings. It has three parts:

- **The list (left):** the nation's characters, filtered.
- **The character sheet (right):** the selected person, and the actions the player can take on them: talk, approach, convert, recruit, and commission as an officer.
- **My faction (right, instead of the sheet):** the player's faction and their points.

How to open it:

- the top bar's People (C) button;
- a province's People button, which filters the list to that province (`open_for_province`);
- any gold name link elsewhere (`show_person`).

What the player sees of a person is limited by how well they know them. `politics.view`, `reveals` and `knowledge` show "?" until the player knows them well enough. Talking raises that knowledge.

## Values

| Name | Meaning |
| --- | --- |
| `PERSON_TYPES` | Class labels: 0 Spy, 1 Army, 2 Engineer, 3 Politician, 4 Agitator, 5 Notable. |
| `NAVY_JOB` | 6. The job of naval officers and cadets. They are still of the officer class (type 1). |
| `FILTER_ACCENT`, `FILTER_ON` | Filter button colours, plain and selected. |
| `ACTION_ACCENT` | Green for the action buttons. |
| `SELECTED_ROW` | Outline of the selected row. |
| `ACTION_ORDER` | `("talk", "approach", "convert", "recruit")`: the actions on the sheet, in order. Their costs and texts are in `politics.CHARACTER_ACTIONS`. |

Imported:

| Name | From | Meaning |
| --- | --- | --- |
| `COMMISSION_IP`, `COMMISSION_OPINION` | `simulation` | The cost of making a civilian an army Lieutenant, and the officers' resentment of it. |
| `ActionResult` | `politics` | The `(success, message)` result of an action. |
| `AP_MAX` | `politics` | The most action points a player can hold. |
| `CHARACTER_ACTIONS` | `politics` | The character actions (see `ACTION_ORDER`). |
| `FACTION_DOMINANCE` | `politics` | The faction share past which other factions resent yours. |
| `LOBBY_LEADER_AP_PER_DAY` | `politics` | AP a day spent lobbying the party leader. |
| `PERSONALITY_NAMES` | `politics` | Temper labels. |

## Functions

- **`in_navy(person)`**: True if the person's job is Navy.
- **`role_name(person)`**: "Navy" for naval officers and cadets, else their class.
- **`person_rank_name(person)`**: the person's rank, as a name.
  - In the navy: the naval rank (`navy.rank_name`), or "Naval cadet" if they have none.
  - Otherwise: the army rank (`ranks.rank_name`), "Cadet" for an unranked officer-class person, or "-".

## `PeopleWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `filter` | Which people the list shows. One of `notable`, `province`, `faction`, `party:<id>` or `all`. |
| `province_id` | The province for the `province` filter. |
| `selected_id` | The person on the sheet. |
| `last_result` | The `ActionResult` of the last action, shown on the sheet. |
| `sheet_mode` | `person` (the character sheet) or `faction` (the My faction overview). |

**State**

- **`politics()`**, **`people_manager()`**, **`player()`**: the managers, and the player's person.
- **`nation_tag()`**: the player's nation. For a rebel player, the nation they broke away from, because people keep their nation.
- **`open_for_province(province_id)`**: opens the window filtered to people whose home or location is that province.
- **`show_person(person_id)`**: opens on someone's card. It sets the list to Everyone and scrolls to them.
- **`set_filter(name)`**: sets the filter and scrolls back to the top. The `faction` filter also shows the faction overview.
- **`select(person_id)`**: shows that person on the sheet.
- **`show_faction()`**: shows the faction overview.

**Actions**

- **`do_action(action, target)`**: `politics.do_action(action, player, target)`.
- **`commission(target)`**: `simulation.commission`, which makes a civilian an army Lieutenant.
- **`toggle_keep_at_it(action, target)`**: switches "keep at it" on or off for an action on someone. While it is on, the action repeats whenever it is off cooldown and the player has the points, until it works (`politics.set_ongoing`).
- **`stop_ongoing(action, target_id)`**: stops a repeating action.
- **`toggle_lobby_leader()`**: starts or stops lobbying the party leader (`set_lobbying_leader`).

**The list**

- **`listed_people()`**: the people the list shows. It starts from the living people of the nation aged 16 or more, leaving out the player, and keeps those the filter allows:

  | Filter | Who is kept |
  | --- | --- |
  | `province` | Those whose home or location is the province. |
  | `faction` | The player's faction. |
  | `party:<id>` | That party, as far as the player knows (`view_party`). |
  | `notable` | The important people, the faction leaders, and anyone with 60 or more influence. |
  | `all` | Everyone. |

  The list is sorted with the important people first, then by influence as far as the player knows it, then by name.
- **`_name(person)`**: "<title> First Family".
- **`_province_name(id)`**: a province's name.
- **`_unit_name(unit_id)`**: the name of the unit a person serves in. A naval post may be given as `ship:<id>` or `nhq:<id>`.
- **`_draw_filters(rect, politics, tag)`**: the filter buttons: Notable, "In <province>" (if a province is set), My faction, one per party, and Everyone.
- **`_draw_list(area, people, politics, player)`**: one row per person. A click selects them.

  | Column | Shows |
  | --- | --- |
  | Name | The name. |
  | Faction | The faction, or "<party>, unaligned", or the party if the faction is unknown. Coloured by faction or party. |
  | Role | `role_name`. |
  | Age | The age. |
  | Infl. | Influence, as far as known. |
  | You | Their opinion of the player. |

**The character sheet**

- **`_stat(label, value, pos, width, color)`**: one label and value in a column.
- **`_draw_sheet(area, person, politics, player)`**: the sheet, from top to bottom:
  1. **Header.** The name. Then the role, personality (if known), gender, age and home. Then the party and faction (if known), with "(leader)" and "party leader" where they apply. Then "Serves in: <unit>".
  2. **Stats** (as far as known), in two columns:
     - Left: influence, loyalty to the state (green from 60, amber from 35), party loyalty, how well the player knows them, and work ethic.
     - Right: army, politics, administration, engineering, navy and rank.
  3. **Opinion.** Their opinion of the player, with its reasons and values (`opinion_breakdown`) once those are known. Before that it says "Talk with them to learn more" or "Their reasons are their own".
  4. **Thinks of.** Their opinion of each party leader, if known.
  5. **Actions.** For each action in `ACTION_ORDER`:
     - the action's button;
     - **Keep at it** (or **Stop trying**), enabled while waiting for a cooldown or for points;
     - the action's chance and cost, or why it isn't available.
  6. **Commission.** For anyone aged 18 or more who isn't of the officer class: **Commission as officer** (`COMMISSION_IP`), with why not if it isn't possible.
  7. **Result.** The last result, up to three lines (green on success, amber otherwise).

**My faction**

- **`_draw_faction(area, politics, player)`**: the My faction overview.
  - **The faction.** Its name, party and text. Then its leader, members, and strength as a share of the nation. A warning appears past `FACTION_DOMINANCE`, when other factions resent its size.
  - **Points.**
    - Action points out of `AP_MAX`, with the daily gain from the player's politics skill.
    - Influence, with its daily gain split (`ip_breakdown`) into what comes from the members' politics and what comes from strength times the party leader's opinion.
  - **Lobby the party leader**, which costs `LOBBY_LEADER_AP_PER_DAY` AP a day for `lobby_leader_ip` IP a day. It says when it is waiting for points.
  - **Repeating actions.** The player's repeating actions, each with a Stop button and when it will next try.
  - **Pie.** "Strength of the factions": a pie of every faction in the nation, with a legend grouped by party. The player's faction is marked "(yours)".

**Drawing**

- **`draw_open_button()`**: the "People (C)" button after the Politics button.
- **`draw()`**: the window over the dimmed map.
  - **Header.** The title, then a line with the player's name, party, faction, AP and IP. Then the filters.
  - **Body.** The list takes the left half. The right half is the sheet, or the faction overview. With the faction filter, the sheet has a "Faction overview" button.
  - **Selection.** If nothing is selected, the first person listed is.
