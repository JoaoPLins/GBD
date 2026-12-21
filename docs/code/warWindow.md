# warWindow.py

The War window (W): the wars the player's nation is in, and its prisoners.

- **A war** (tabs along the top, active wars first; "(over)" for ended ones): both sides side by side (nations, units and soldiers under arms, provinces held, battles won, national morale, men killed and taken prisoner, prisoners held, units wiped out or surrendered, trains captured), a bar of the soldiers each side has, and every battle of the war with its date, length, losses and result (ongoing battles last). On the right, the Government's goals box (`warGoals.py`).
- **Give a speech** raises our nation's morale for action points and influence (`morale.speech`).
- **The Prisoners tab** lists the officers we hold (taken in battle or arrested) and ours that the enemy holds, and the court-martial for the one picked: release, pardon and enlist, demote and enlist, discharge or execute. Each verdict costs an action point and colours how the prisoner's faction sees the player (`prisoners.py`).

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Tab and button colours. |
| `SIDE_COLORS` | Blue for our side and orange for the enemy (the same validated pair as the HQ pie). |

## `WarWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `war_id` | The war shown. |
| `message` | The last speech's result. |
| `view` | `"war"` or `"prisoners"`. |
| `prisoner_id` | The prisoner picked for the court-martial. |
| `court_message` | The last verdict's text. |

- **`simulation()`**: the simulation.
- **`wars()`**: wars the player's country is in, active first, newest first.
- **`speech()`**: the player's speech (`morale.speech`), under the state lock.
- **`show_prisoners()`**, **`pick_prisoner(person_id)`**: the Prisoners tab, and picking someone in it.
- **`judge(verdict)`**: `sim.prisons.judge` on the picked prisoner.
- **`select(war_id)`**: shows a war.
- **`side_stats(war, side_tags, enemy_tags)`**: a side's numbers: `nations`, `units`, `soldiers`, `provinces` held, `killed`, `captured`, `held` (enemy prisoners held), `destroyed`, `surrendered`, `trains` (captured), `won` (battles), `morale`. Killed and captured come from `combat.war_stats[war.id]`.
- **`draw_open_button()`**: "War (W)" after the HQ button.
- **`draw()`**: the window: title, Give a speech (with its cost and value, or why not), Close, the Prisoners tab button and the war tabs. For the war: the summary box with the soldier bar and the table (green or red where one side does better), the goals box, and the battles (result: ongoing, broken off, victory, defeat). "Your nation is at peace." without a war.
- **`_draw_goals(rect, war)`**: confidence and national morale (coloured by `_score_color`), who set the goals (`goal_issuer_title`) and the monthly trend from morale, promotion progress, each goal (`war_goal_rows`: open, met in green, failed or "LOST" in red) and the recent changes to confidence. With nobody above the player, only the morale and "No government above you sets goals."
- **`_draw_prisoners(inner)`**: prisoners we hold (name, rank, side served, faction, why held), ours held by the enemy and the enemy soldiers we hold, and the court-martial card. The card gives the prisoner's party and faction, what they served and why they are held, and loyalty, opinion and army skill if the player knows them. Then each verdict with its text (or why it can't be given) and its opinion effects.
- **`_draw_bar(area, a, b)`**: the two sides' soldiers as one split bar.
