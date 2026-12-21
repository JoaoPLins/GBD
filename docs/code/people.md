# people.py

The people: every character in the game is a `People`, and `PeopleManager` holds them all. The game is Crusader Kings-like, so everyone (officers, politicians, notables, children) is a real person with a home, a party, loyalty, influence, skills and a personality. Other systems (politics, commanders, the navy, the economy, fiefs) read and change these fields.

## Values

| Name | Meaning |
| --- | --- |
| `DEFAULT_NAMES_CSV` | `QgizFiles/names.csv`: the name lists. Its columns are `language`, `kind` and `name`. `kind` is one of `first` (men's first names), `first_f` (women's) or `family`. |
| `OLDEST_BIRTH_YEAR` | 1844. The oldest generated people are 60 in 1904. |
| `WOMEN_SHARE` | 0.25. The share of generated people who are women, for variety. |
| `TYPE_WEIGHTS` | How common each person type is when one is rolled. See the table below. |

**Person types** (`People.type`; the weights come from `TYPE_WEIGHTS`):

| Code | Type | Weight |
| --- | --- | --- |
| 0 | spy | 15 |
| 1 | army officer class | 17 |
| 2 | engineer | 17 |
| 3 | politician | 17 |
| 4 | agitator, or revolutionary | 6 |
| 5 | notable ("NEPO") | 28 |

**Jobs** (`People.job`, labelled by `get_job_label`): 0 none, 1 Army, 2 Engineer, 3 Politician, 4 Revolutionary, 5 Nepo, 6 Navy.

**Personality** (`People.Personality`): 0 the player, 1 aggressive, 2 defensive, 3 balanced, 4 opportunist.

## Functions

- **`random_type()`**: a person type rolled by `TYPE_WEIGHTS`.
- **`load_names(csv_path)`**: reads `names.csv` into `{language: {"first": [...], "first_f": [...], "family": [...]}}`. If the file is missing, people are named by number.
- **`naval_skill(person)`**: a person's naval skill, 0 to 100.
  - It is rolled on the person's own seed (`navy-<id>-<name>-<family>-<birth year>`), so it takes nothing from the game's random numbers.
  - The range depends on the person's type:

    | Type | Range |
    | --- | --- |
    | Spy | 0 to 30 |
    | Officer | 15 to 95 |
    | Engineer | 10 to 60 |
    | Agitator | 10 to 70 |
    | Others | 0 to 40 |

  - Because the range for officers is so wide, a good general need not be a good admiral.

## `PeopleManager(Saveable)`

Saved as `"people"`. `names` is not saved: it is reloaded from the CSV.

| Attribute | Meaning |
| --- | --- |
| `people_list` | Every person, indexed by id. Index 0 is a placeholder `0`, so ids start at 1. The dead stay in the list. |
| `counter` | The next free id. |
| `player_id` | The id of the person the player plays. The debug `TAG` command can change it. |
| `Active_rolling` | Which birth-month list `simulate_people` rolls next (1 to 13; at 13 it wraps back to 1). |
| `people_alive` | Count of people created minus deaths (deaths are kept by `lifecycle.py`). |
| `important_people` | Unused list of important people's ids. |
| `people_1` ... `people_12` | Everyone born in that month. `update_month` ages each list's people in their birth month. |
| `current_year`, `current_month` | The calendar the manager keeps for ages (start 1904, month 1). |
| `names` | The lists from `load_names()`. |
| `nation_languages` | `{nation tag: language in names.csv}`, set by the simulation. The default is `"es"`. |

- **`save_key()`**: `"people"`.
- **`after_load(ctx)`**: reloads `names` when the manager was created by the load.
- **`random_name(nation, gender)`**: a (first name, family name) pair in the nation's language. It falls back to the first language listed, or to the id number if there are no lists.
- **`generate_people(location, ammount, nation)`**: creates `ammount` random people at home in province `location`.
  - Each person gets a nation (`nation` if given, else `location`), a gender (`WOMEN_SHARE`), a name, a birth year from 1844 to last year and a birth month.
  - Party is rolled 1 to 3 (politics reassigns it later), along with the type, personality (1 to 4) and party loyalty (30 to 90).
  - Loyalty and influence are rolled by type:

    | Type | Loyalty | Influence |
    | --- | --- | --- |
    | Spy | 0 to 50 | 0 to 10 |
    | Officer | 50 to 100 | 10 to 70 |
    | Engineer | 30 to 80 | 20 to 60 |
    | Politician | 20 to 80 | 30 to 100 |
    | Agitator | 0 to 20 | 5 to 35 |
    | Notable | 40 to 90 | 20 to 80 |

- **`load_important_people(file)`**: a placeholder that does nothing.
- **`create_person(name, familyName, birthday, month, nation, home, party, loyalty, influence, type, Personality, gender)`**: adds one named person, such as a party leader from `politics.json`, and returns them.
- **`create_player(...)`**: the same, for the player's character, who is given job 1 (Army).
- **`give_player_job(unit_id, job)`**: sets the player's job and unit.
- **`starter_jobs()`**: a placeholder.
- **`update_month()`**: everyone in this month's birth list gets a year older. Then the month moves on, and the year after December.
- **`simulate_people()`**: rolls the next birth-month list for teenagers (12 to 17) without a job.
  - It is mostly a placeholder: a roll over 50 adds a skill point by type (army, engineer or politics).
  - Rolls over 90 or 95 add more:

    | Type | What it adds |
    | --- | --- |
    | Politician | admin + politics |
    | Agitator | army + politics |
    | Notable | admin + politics + influence |
    | Spy | engineer + politics |

  - Adults do nothing here yet.
  - It prints how many people it simulated.
- **`born_new_person_(location, nation, party)`**: a child born this month in `location`. They start at age 0 with loyalty 30 to 80, influence 0 to 20, and a random type and personality. Returns the child.
- **`get_player()`**: the player's person.
- **`set_player(person)`**: makes another person the player.
  - The player is the one with Personality 0.
  - The old player gets back their `npc_personality` (3, balanced, if they had none).
  - The new player's own personality is kept in `npc_personality`.
- **`get_person(id)`**: the person with that id, or None if the id is out of range.
- **`get_people_in_province(province_id)`**: the living people whose home is that province.
- **`roll()`**: a random number from 1 to 100.

## `People(Saveable)`

Saved as `"person"`.

The arguments given at creation:

| Field | Meaning |
| --- | --- |
| `id` | Unique id, the same as the index in `people_list`. |
| `name`, `familyName` | First and family name. People of a family share the family name, which `statePolitics.py` uses for fiefs. |
| `birthdayyear`, `birthdayMonth` | Birth year and month. |
| `alive` | False once dead (`lifecycle.py`). |
| `nation` | Nation tag. |
| `home` | Home province id. |
| `party` | Party id (`politics.json`). |
| `loyalty` | Loyalty to the state, 0 to 100. |
| `influence` | Standing in the nation, 0 to 100. |
| `type` | Person type (see above). |
| `Personality` | 0 to 4 (see above). |

Fields set or rolled after creation:

| Field | Meaning |
| --- | --- |
| `age` | Years. Set by `calculate_age_start` and raised by `update_month`. |
| `skill_army`, `skill_engineer`, `skill_politics`, `skill_admin` | 0 to 100, rolled by type (`calculate_skills`). |
| `skill_navy` | Seamanship and naval command (`naval_skill`). The naval academy raises it. |
| `workethic` | 1 to 100. A low value means they fill posts with friends, and an opportunist fills them with people who strengthen their own position. A high value means they pick the best person. It is also used in coup goals and officers' behaviour. |
| `playerInfo` | 0 to 100: how much the player knows about them (the People window hides their numbers until it is high enough). |
| `AIinfo` | 0 to 100: what the AI knows (to be implemented). |
| `location` | Where they are now. It starts at `home`. |
| `job` | 0 none, 1 Army, 2 Engineer, 3 Politician, 4 Revolutionary, 5 Nepo, 6 Navy. |
| `Unit` | The id of the unit they command or serve in (0 for none). |
| `friends` | Ids of their friends. |
| `opinion_modifiers` | `{person_id: [[reason, value, months_left]]}`: why they like or dislike others. It fades monthly (`politics.py`). |
| `faction` | Faction id inside the party. |
| `party_loyalty` | Attachment to the party (0 to 100), which decides how hard they are to convert. |
| `last_action_day` | `{action name: game day}`: when the player last tried that action on them (for cooldowns). |
| `gender` | `"m"` or `"f"`. |
| `building` | `(province id, building id)` of a military building they command. |
| `commissioned` | True if they bought into the officer corps instead of going through the academy. |
| `rank` | Army rank index (`ranks.py`), or None for a civilian or cadet. Naval officers also have `navy_rank`, set by `navyOfficers`. |
| `title` | The rank or office shown before the name, such as "Colonel". |
| `bio` | Free text. |
| `action_points`, `influence_points` | The player's AP (refilled daily) and IP (from the faction's size and the president's opinion). See `politics.py`. |
| `leads_faction` | True for the leader of a faction. |
| `lobbying_leader` | True while the player lobbies their faction's leader. |
| `ongoing` | Repeating player actions, such as `[{"action": "approach", "target": id}]`, done until finished. |
| `wealth` | Their own money in points (`economy.py`). Owners get profits from it; families start with 1,500. |
| `npc_personality` | Set by `set_player`: the personality to return to when the player leaves them. |

- **`after_load(ctx)`**: fills `skill_navy` and `wealth` for saves made before those fields existed.
- **`calculate_age_start(current_year)`**: age = the current year minus the birth year.
- **`calculate_skills()`**: rolls the four skills by type:

  | Type | Army | Engineer | Politics | Admin |
  | --- | --- | --- | --- | --- |
  | Spy | 0 to 30 | 0 to 50 | 0 to 80 | 0 to 50 |
  | Officer | 50 to 100 | 0 to 50 | 0 to 50 | 0 to 50 |
  | Engineer | 0 to 50 | 50 to 100 | 0 to 50 | 0 to 50 |
  | Politician | 0 to 50 | 0 to 50 | 50 to 100 | 0 to 50 |
  | Agitator | 20 to 100 | 20 to 100 | 20 to 100 | 20 to 100 |
  | Notable | 0 to 80 | 0 to 80 | 0 to 80 | 0 to 80 |

- **`give_job(job)`**: sets the job.
- **`get_job_label()`**: the job's label.
- **`get_age()`**: the age as an integer, never negative.
