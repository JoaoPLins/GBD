# unitSpeed.py

How fast each arm moves, against infantry's 1.0. Used on the march (hours a province takes), in battle (how fast attackers close in and guerrillas pull back, `combat.py`) and in pursuit (a faster enemy runs down a unit that falls back, `combat.CombatManager._pursue`).

## Values

| Name | Meaning |
| --- | --- |
| `STEP_HOURS` | 16: hours of marching an infantry unit takes to cross one province (rests come on top). |
| `SPEED_BY_TYPE` | Pace by unit type: 1 infantry 1.0, 2 cavalry 1.6, 3 artillery 0.7, 4 supply column 0.85, 5 HQ 1.0, 6 militia 1.0. |
| `TYPE_NAMES` | Display names of the unit types 1–6 (infantry, cavalry, artillery, supply column, HQ, militia). |

Unit types are the codes used everywhere in the game (`unit.type`): 1 infantry, 2 cavalry, 3 artillery, 4 supply column, 5 HQ, 6 militia.

## Functions

- **`speed(unit)`**: the unit's pace from its `type` (1.0 if the type is missing or unknown).
- **`step_hours(unit)`**: hours of marching for one province: `STEP_HOURS / speed`, rounded, at least 1. Infantry 16, cavalry 10, columns 19, artillery 23.
- **`group_speed(units)`**: the pace of several units moving together in a fight, their speeds weighted by men (1.0 for an empty list).
