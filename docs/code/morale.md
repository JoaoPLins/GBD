# morale.py

National morale, speeches and rallies (`MoraleManager`, saved as "morale").

- A nation's morale is the median morale of its fighting units, plus a little at peace so it recovers after a war. At war only speeches, rallies and victories raise it.
- Every unit drifts toward it: `combat.regain` moves a unit's morale a point toward its nation's every few hours, down as well as up.
- Speeches lift the morale of every unit of the nation at once, and so its median. The player gives them from the War window; at war the head of state and the party leaders of each side give them on their own once morale has sunk. A speech can't lift a unit past `SPEECH_CEILING`.
- Commanders rally their own unit when it has fallen well below the nation's morale.
- War wears a nation down: after the first month every day of war drains its units' morale, faster the worse its war score. That is what eventually brings a losing side to talks.

A person with `Personality == 0` is the player, everywhere in the game.

## Values

| Name | Meaning |
| --- | --- |
| `MORALE_FULL` | 100: the top of the morale scale. |
| `NON_COMBAT_TYPES` | (4, 5): supply columns and HQs don't count toward the median. |
| `PEACE_RECOVERY` | 5: at peace the national morale sits this far above the median, so units creep back up. |
| `SPEECH_AP`, `SPEECH_IP` | The player's speech costs 1 AP and 15 IP. |
| `SPEECH_COOLDOWN_DAYS` | 7: once a week per person. |
| `SPEECH_BASE`, `SPEECH_PER_POLITICS`, `SPEECH_PER_INFLUENCE` | A speech lifts morale by 1 + political skill / 40 + influence / 50 (politics 80 and influence 75 give 4.5). |
| `SPEECH_CEILING` | 60: a speech lifts no unit above this, and can't be given while the median is at or above it. |
| `NPC_SPEECH_CHANCE` | 0.15: each week, the chance a leader at war gives a speech... |
| `NPC_SPEECH_BELOW` | ...while their side's national morale is under 60. |
| `WEARY_AFTER_DAYS` | 30: the first month of war costs no morale. |
| `WEARY_PER_DAY` | 0.2 morale lost a day after that... |
| `WEARY_LOSING_PER_DAY` | ...plus up to 0.6 more, scaled by how far the war score is below 0 (all of it at -100). |
| `RALLY_COOLDOWN_DAYS` | 7: a unit is rallied at most once a week. |
| `RALLY_GAP` | 10: a commander rallies a unit this far below the national morale. |
| `RALLY_BASE`, `RALLY_PER_SKILL` | A rally gives 4 + army skill / 12 (skill 60 gives 9). |

## `MoraleManager`

| Attribute | Meaning |
| --- | --- |
| `sim` | The simulation. |
| `last_speech` | `{person id: day}` of each person's last speech. |
| `last_rally` | `{unit id: day}` of each unit's last rally. |
| `_cache` | `{root tag: (tick, median)}`, recomputed each tick; not saved (`NOT_SAVED`), emptied by `after_load`. |
| `_weariness` | `{root tag: fraction}`: weariness owed but not yet taken, since morale is a whole number. |

- **`_root(tag)`**: the tag's country.
- **`_today()`**: the day number (`tick_count // 24`).
- **`units_of(tag)`**: the country's units with men and morale, except columns and HQs.
- **`median(tag)`**: the median morale of those units (100 if none), cached for the tick.
- **`national(tag)`**: the morale units drift toward: the median, + 5 at peace, from 0 to 100.
- **`at_war(root)`**: True if the country is on a side of an active war.
- **`target(unit)`**: the national morale of the unit's nation.
- **`lift(tag, amount, ceiling=100)`**: changes every unit's morale by `amount`. A rise stops at `ceiling` and skips units already there; a fall has no floor but 0.
- **`serving_nation(person)`**: the nation someone speaks for: the player's nation for the player, else the nation of the unit they lead (rebels serve the rebel nation), else their own.
- **`speech_value(person)`**: how much their speech lifts.
- **`can_speak(person)`**: `(ok, reason)`: not within 7 days of their last speech, the median under 60, and for the player 1 AP and 15 IP on hand.
- **`speech(person)`**: gives the speech: pays (the player), lifts the nation up to the ceiling, records the day and writes it to the politics log. Returns `(done, message)`.
- **`rally(unit, commander)`**: unless rallied within 7 days, raises the unit's morale by the rally value (up to 100). Returns the gain.
- **`daily_tick()`**: clears the cache, applies war weariness, and on days divisible by 7 runs `weekly`.
- **`weariness_rate(war, tag)`**: the morale a side loses a day in this war: 0 in the first 30 days (`diplomacy.months_at_war`), then 0.2 + 0.6 x (minus the war score) / 100.
- **`wear_down()`**: for every country in an active war, allies who joined included, takes the highest rate of its wars, adds it to what it owes and lowers every unit's morale by the whole points owed.
- **`weekly()`**: commanders (not the player) rally units out of battle that are more than 10 below the national morale. Then, in each active war, a side whose morale is under 60 has each of its speakers speak with a 15% chance, if they can.
- **`_war_speakers(war, tag)`**: who speaks for a side: the head of state (except for the rebels in a civil war) and the leaders of the side's parties (in a civil war the rebels' party for the rebels, the others for the government). The player is left out.
- **`home_politics(tag)`**: the politics of the country a tag fights for (`diplomacy.home_of`: a rebel nation's home country).
