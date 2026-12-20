# aiDemobilize.py

After a war the AI stands its army down. `AiDemobilizeMixin` is mixed into `simulation.Simulation`, so `self` in its methods is the simulation.

When a war ends (`diplomacy.make_peace` calls `schedule_demobilization`), every country that fought it is marked to demobilize `DEMOBILIZE_AFTER_DAYS` later, which gives the armies time to disengage and the peace time to hold. On that day, if the country is at peace, each of its nations (the country, its states and provinces) stands down the units it hasn't already sent home, the way the HQ window's Demobilize does (`Simulation.stand_down`): they march home, militia secure their province, HQs stay ready, and the rest are quartered in the home's army bases and forts as far as there is room, or go into reserve. The player's own units are left alone; the player gets a message. The navy's HQs, guards and brigades and the supply columns keep their posts.

## Values

| Name | Meaning |
| --- | --- |
| `DEMOBILIZE_AFTER_DAYS` | 7: days after the peace before the AI stands down. |

Saved state on the simulation: `self.ai_demobilize`, `{country tag: day number}` on which that country demobilizes.

## `AiDemobilizeMixin` methods

- **`_demob_day()`**: today's day number, `tick_count // 24`.
- **`_demob_state()`**: the `ai_demobilize` dict, created empty if missing.
- **`country_at_war(root)`**: True if the country (by root tag) is on a side of any active war.
- **`schedule_demobilization(war)`**: for each country on either side of the war (by root tag; rebels and off-map powers skipped), sets its demobilization day to today + 7.
- **`ai_demobilization_units(root)`**: the country's units that the AI stands down. It skips units with no home or no men, supply columns (type 4), units already demobilizing, the navy's units, units the player commands, units already at home and standing down (status 0 stood down — labelled "Reserve" in units.py, called "quartered" in messages —, 2 Quartered, or 7 Securing), and HQs at home.
- **`daily_ai_demobilization()`**: run daily. For each country whose day has come, the entry is removed; if the country is at war again nothing happens. Otherwise its units are grouped by nation and stood down under each nation's Main HQ (or the country's). If it is the player's country, the player is told how many units march home and how many of their own are still in the field (`player_messages`).
