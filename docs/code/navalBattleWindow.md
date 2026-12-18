# navalBattleWindow.py

The naval battle window. It opens on a click on a battle's red badge at sea, or with B for the selected task force's battle (`navalCombat.py`).

- Top: where the battle is, when it began, how long it has lasted, the light and sight, the positioning bar and the range between the lines, and each side's intent and commander.
- Our signals (only while we command our side): Commander decides, Engage, Hold the range, Break off.
- Our ships, then theirs: hull, engines, crew, morale in battle, the range to the nearest enemy, the target, shells left and state. Each of our ships in the line has a Withdraw order, which its captain may refuse.
- Bottom: the battle's log, newest first.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Button colours, normal and the signal in force. |

## `NavalBattleWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `battle_id` | Id of the battle shown (a string). |
| `message`, `message_ok` | The last order's result and whether it worked. |

- **`simulation()`**, **`navy()`**: the simulation and its `NavyManager`.
- **`open_battle(battle_id)`**: shows that battle (clears the message if it is another battle).
- **`close()`**: closes the window.
- **`toggle()`**: B. Closes if open; otherwise opens the selected task force's battle, else the first active battle we are in.
- **`draw_open_button()`**: there is no button in the top strip (`open_button_rect` None).
- **`signal(intent)`**: sends our side's signal (`navy.order_intent`; None gives the decision back to the commander).
- **`withdraw(ship_id)`**: orders a ship out (`navy.order_withdraw`); a reply with "refuses" counts as failed.
- **`draw()`**: draws the window (at most 900x640). The positioning bar shows our share of `battle.position`, which is side a's. The gap between the lines comes from each side's centre (`navy._centre`) among ships still fighting (`nc.IN_FIGHT`). Each side's line gives its intent (`nc.INTENT_LABELS`), whether it comes from the player's signal or the commander, the range it wants (`battle.pref`) and the commander (a People link). If we are in the battle but don't command the navy, it says why (`navy.navy_control_text`). It closes itself when the battle is gone.
- **`_draw_side(rect, navy, battle, side, ours)`**: one side's ships from `battle.ships` (records with `side`, `state`, `target` and `disobeys`). Sunk, captured and escaped ships show only name, class and state. The others show hull (green 70+, amber 40+, red), engines, crew, morale in battle (`navy.battle_morale`, green 60+, amber 35+), the nearest enemy (`navy._gap`), target, shells (`ship.shells_share`) and state (`nc.STATE_LABELS`, "(own call)" when the captain disobeys). Ours still in the line get a Withdraw button in the last column.
