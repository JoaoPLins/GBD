# warGoals.py

War goals, and the government's confidence in the player. `WarGoalsMixin` is mixed into `simulation.Simulation` (`self` is the simulation), and `daily_war_goals` runs once a day. Its state is kept in `self.war_goals`, which is saved. The War window's Government's goals box and the top strip (Confidence, its trend, Promotion points) show it. In the debug console, `GOALS` prints it.

While the player's country is at war, whoever governs it sets the goals. That is the head of state, or a rising's leader (`war.leaders`). There is at most one open goal of each kind:

- **take**: capture an enemy province by a date. If our forces are within 4 provinces of the enemy capital, it is the capital. Otherwise it is the most populous enemy province among those nearest our forces (the nearest distance plus 1). The time allowed is 20 days + 8 per province away, at most 60.
- **hold**: keep one of our provinces that the enemy is within 2 provinces of, until a date 30 days away. Our capital comes first, then the most populous.
- **destroy**: kill or capture 15% of the enemy's men (rounded to 50, at least 200) within 45 days.

A met or failed goal changes the confidence (`REWARDS`). Five days after a goal closes, a new one of that kind comes.

**Confidence** runs from 0 to 100 and starts at 60. It moves on its own:

- **At war:** by (national morale - 60) / 300 a day. Morale 100 gives about +4 a month; morale 30 gives -3.
- **When a war ends:** won +20, lost -25, white peace -5.
- **At peace:** it drifts back toward 60 by 0.05 a day.

The player gets no goals when there is no government above them: when they head the state, play Brazil (which has no federal politics yet) or play a family.

- **Under 15**, a warning comes, once until the confidence climbs back.
- **At 0**, the government acts against the player (`government_acts_against_player`):
  - While the player's faction holds the War ministry, the ministry goes to another faction. If the player led the Main HQ, they are sent to another HQ.
  - Otherwise the player is relieved and sent to the smallest command.
  - Either way a popup says so, the confidence resets to 25, and nothing more happens for 60 days.
- **Over 70**, each day of war adds (confidence - 70) / 30 promotion points, at most 1. A goal met while the confidence is over 60 adds 4 more. At 30 points the player is promoted one rank, up to General. A player without the War ministry may then ask for a bigger command.
- **Monthly**, the head of state and the war minister hold the opinion "Confidence in your command" of the player: (confidence - 50) / 2.5, which is +20 at 100 and -20 at 0.

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `CONFIDENCE_START`, `CONFIDENCE_PEACE` | 60 | Starting confidence, and where it drifts at peace. |
| `PEACE_DRIFT` | 0.05 | Points a day it drifts back at peace. |
| `MORALE_EVEN`, `MORALE_RATE` | 60, 1/300 | At war, confidence changes by (morale - 60) × 1/300 a day. |
| `NEW_GOAL_DAYS` | 5 | Days after a goal closes until the next goal of its kind. |
| `LOG_KEEP` | 12 | Recent confidence changes kept. |
| `REWARDS` | see below | `kind: (met, failed)`. |
| `WAR_WON`, `WAR_LOST`, `WAR_WHITE` | 20, -25, -5 | Confidence change when a war ends. |
| `TAKE_DAYS`, `TAKE_DAYS_HOP`, `TAKE_DAYS_MAX` | 20, 8, 60 | Days for a take goal: 20 + 8 per province away, at most 60. |
| `CAPITAL_HOPS` | 4 | Within this many provinces, the enemy capital is the take goal. |
| `HOLD_DAYS`, `THREAT_HOPS` | 30, 2 | A hold lasts 30 days. A province counts as threatened when the enemy is within 2 provinces. |
| `DESTROY_DAYS`, `DESTROY_SHARE`, `DESTROY_MIN` | 45, 0.15, 200 | A destroy goal: 15% of the enemy's men, at least 200, in 45 days. |
| `KINDS` | ("take", "hold", "destroy") | The goal kinds. |
| `CONFIDENCE_WARNING` | 15 | Below this the player is warned. |
| `CONFIDENCE_AFTER_SANCTION` | 25 | Where confidence resets after the government acts. |
| `SANCTION_COOLDOWN_DAYS` | 60 | Days before the government can act again. |
| `PROMOTION_FROM`, `PROMOTION_POINTS` | 70, 30 | Above 70, promotion points build up; 30 points earn a rank. |
| `GOAL_MET_POINTS`, `GOAL_POINTS_FROM` | 4, 60 | Promotion points for a goal met while confidence is over 60. |
| `RELATIONS_EVEN`, `RELATIONS_SCALE`, `RELATIONS_REASON` | 50, 2.5, "Confidence in your command" | The superiors' monthly opinion of the player: (confidence - 50) / 2.5, under that reason. |
| `KIND_WORDS` | | Labels for the kinds: Take, Hold, Destroy. |

`REWARDS` (met, failed):

| Goal | Met | Failed |
| --- | --- | --- |
| take | +12 | -10 |
| take the enemy capital (`take_capital`) | +20 | -10 |
| hold | +8 | -14 |
| destroy | +10 | -6 |

**The state** (`self.war_goals`):

| Key | Meaning |
| --- | --- |
| `goals` | The goals, open ones and those closed less than 30 days ago. See below. |
| `confidence` | 0 to 100. |
| `log` | Recent changes as `(date text, reason, change)`. The last 12 are kept. |
| `scored` | Ids of ended wars whose result has already moved the confidence. |
| `next` | `{kind: day}`: the earliest day the next goal of that kind may come. |
| `seq` | The last goal id given. |
| `warned` | True once the low-confidence warning has been given. |
| `sanction_after` | The day before which the government won't act again. |
| `sanctions` | `[(date, "ministry" or "command")]`. |
| `promotion` | Promotion points. |
| `promotions` | `[(date, new rank)]`. |
| `relations_day` | The next day the superiors' opinion is updated. |

**A goal** is a dict:

| Key | Meaning |
| --- | --- |
| `id`, `war`, `kind` | Its id, the war it belongs to, and its kind. |
| `status` | `open`, `met` or `failed`. |
| `set`, `due`, `closed` | Day numbers: set on, due by, closed on. |
| `province`, `capital` | For take and hold: the province, and whether it is a capital. |
| `target`, `base` | For destroy: the number of enemy men to kill or capture, and the enemy losses when the goal was set. |

## Functions

- **`_clip(value, low, high)`**: clamps a value between `low` and `high`.

## `WarGoalsMixin`

**State**

- **`war_goal_state()`**: the state dict. It is created the first time it is needed, with wars that have already ended counted as scored.
- **`confidence()`**: the current confidence.
- **`_goal_day()`**: the day number (`tick_count // 24`).
- **`_goal_date_text(day)`**: a day number as "D Mon YYYY". The game calendar has 30-day months.

**Who sets the goals**

- **`goal_war()`**: the oldest active war of the player's country.
- **`goal_issuer(war)`**: the head of state of the player's country. If the country has no politics, the rising's leader. It is None for a family player, when the issuer is dead, or when the issuer is the player.
- **`goal_issuer_title(issuer, war)`**: "President X", or "X, leader of the rising".

**Confidence**

- **`change_confidence(amount, reason)`**: changes the confidence, clamped to 0..100, and logs the change. It returns the change actually made.
- **`confidence_trend()`**: the points a month the confidence moves on its own right now: the morale term at war, or the drift at peace.
- **`_goal_morale()`**: the national morale (`morale.national`).

**The daily tick**

- **`daily_war_goals()`**, once a day:
  1. It scores ended wars.
  2. It updates the superiors' opinion if a month has passed.
  3. At peace it clears the goals and drifts the confidence. If there is no issuer, it clears the goals.
  4. Otherwise it adds the morale term, checks every open goal, and drops goals closed 30 or more days ago.
  5. It runs the low-confidence warning or sanction, and the promotion points.
  6. Finally it sets a new goal of each kind that has none open and whose `next` day has come. Each new goal arrives as an order in the message bar.

**When confidence runs out**

- **`_confidence_consequences(state, war, issuer)`**: the warning under 15. At 0, after the cooldown, it calls `government_acts_against_player`.
- **`government_acts_against_player(war, issuer)`**: the sanction. It returns `"ministry"`, `"command"` or `""` (nothing was done).
  - **With the War ministry:** the ministry is taken (`_take_war_ministry`). If the player led the Main HQ, they are reposted and demoted (`_repost_player`).
  - **Without it:** the player is reposted to the smallest command. If that changes nothing, it returns `""`.
  - Either way: confidence goes to 25, the 60-day cooldown starts, and the sanction is recorded, with a message and a popup event.
- **`_take_war_ministry(issuer)`**: gives War to the best minister outside the player's faction (`politics.best_minister(exclude=...)`, `appoint_minister`). The player resents it ("Took the War ministry from us", -15 for 24 months).

**When confidence is high**

- **`promotion_progress()`**: `(points, 30)`, or None when the player has no army rank or is already General.
- **`_promotion_points(state, war, issuer)`**: adds the day's points, and promotes at 30.
- **`promote_player(issuer, war)`**: the player goes up one rank (`ranks.set_rank`) and the points reset. A popup event follows. If a bigger command exists, it offers "Ask for the bigger command" (effect `{"confidence": "bigger_command"}`) or "Stay with your men".
- **`_bigger_command_for_player()`**: the biggest HQ other than the Main HQ with more men than the player's command. It is None with the War ministry (the player then posts themselves) or for a family player.
- **`confidence_event_choice(what)`**: on `"bigger_command"` it reposts the player to that HQ (`_repost_player(bigger=True)`).
- **`_superiors_month(state, war)`**: every 30 days it replaces the "Confidence in your command" opinion modifier (lasting 2 months) on the issuer and the war minister.
- **`_goal_note(text)`**: adds a message for the player (`player_messages`).
- **`_score_ended_wars(state)`**: applies `WAR_WON`, `WAR_LOST` or `WAR_WHITE` once for each war of ours that ended (`war.winner`). It skips wars in which nobody set the player goals.

**Goals**

- **`goal_text(goal)`**: one of "take X (the enemy capital) by date", "hold X until date", or "kill or capture N enemy soldiers by date".
- **`goal_progress(goal)`**: a short status. Closed goals show "met" or "failed".
  - **Destroy:** "n of N".
  - **Take:** "taken: hold it" or "in enemy hands".
  - **Hold:** "ours" or "LOST: retake it".
- **`_goal_sides(war)`**: `(our root tags, their root tags)`.
- **`_goal_ours(war, pid)`**: True if our side controls the province.
- **`_enemy_losses(war)`**: enemy dead plus prisoners in this war (`combat.war_stats`).
- **`_check_goal(goal, war, issuer)`**: decides whether a goal is met:
  - **Destroy:** met at the target. Failed when it falls due.
  - **Take:** met as soon as the province is ours. Failed when it falls due.
  - **Hold:** decided on the due date, by whether the province is ours.

  Once decided, it applies `REWARDS`, adds promotion points for a goal met while over 60, sets the next day for that kind, and posts a message.

**Choosing a goal**

- **`_goal_neighbours(pid)`**: the neighbouring land provinces.
- **`_goal_distances(starts, limit)`**: the hops from a set of provinces, up to `limit` (12 by default).
- **`_goal_forces(war)`**: where the player's own units stand, or if there are none, our side's. It leaves out men at sea and naval units.
- **`_goal_land(roots)`**: the land provinces controlled by those nations.
- **`_new_goal(kind, war)`**: a new goal of that kind (see the rules above), or None if there is nothing to set. A province already in an open goal isn't chosen again.

**For the window and the console**

- **`war_goal_rows()`**: `(goal, text, progress)` for every goal kept.
