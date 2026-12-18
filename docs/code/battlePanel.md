# battlePanel.py

The battle panel, on the left of the map while the selected unit is in a land battle. It shows both sides (each unit's stance, men, morale, organization and ammo) and every step of the fight as `combat.py` records it: the commanders' decisions, distance, time of day, sight rolls, artillery rolls, rifle fire, losses, retreats and changes of control. The newest hour comes first, and the mouse wheel scrolls back.

## Values

| Name | Meaning |
| --- | --- |
| `WIDTH` | 460: panel width. |
| `TOP` | 40: y of its top edge, under the top strip. |
| `MARGIN` | 8: x of its left edge. |
| `PHASE_COLORS` | Colour of each kind of log entry, in the order entries of one hour are listed: Decision, Distance, Time, Sight, Raid, Artillery, Fire, Losses, Retreat, Control, Surrender. |
| `OWN_ROW` | Highlight colour of the selected unit's row. |

## `BattlePanel`

| Attribute | Meaning |
| --- | --- |
| `graphics` | The `GameGraphics`. |
| `rect` | Where it was drawn this frame, None if not. |
| `scroll` | Log lines scrolled back. |
| `_battle_id` | The battle shown last; the scroll resets when it changes. |
| `game` (property) | `graphics.game`. |

- **`battle()`**: `(battle, unit id)` for the selected unit's battle (`combat.battle_of`), or `(None, None)`.
- **`handle_wheel(sx, sy, rows)`**: scrolls the log when the mouse is over the panel; True if it was ours.
- **`blocks(pos)`**: True if the point is on the panel.
- **`draw()`**: draws the panel. The header gives the battle's name and hour. The next line gives the distance (close or marching in), the hour and light (day, dawn/dusk or night, from `combat.light`) and the ranges of rifles and guns (`combat.DIRECT_RANGE`, `ARTILLERY_RANGE`). Then each side, ours first: its tag, its losses and the prisoners it holds, and one row per unit with its stance (`combat.STANCE_NAMES`, plus "marching in", "cornered" or "home ground"). The selected unit's row is highlighted. Last comes the log by hour, newest first, with the entries of an hour in `PHASE_COLORS` order, those naming the selected unit highlighted, clipped to the panel.
- **`_text(text, x, y, width, font, color)`**: draws wrapped text and returns the y below it.
