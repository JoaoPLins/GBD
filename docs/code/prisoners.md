# prisoners.py

Prisoners: officers taken in battle or arrested, and the court-martial (`PrisonManager`, saved as "prisons"). Shown in the War window's Prisoners tab.

- `combat.captured_people[captor root]` holds the ids of the people a nation holds. Each prisoner has `Unit = combat.PRISONER`, `prisoner_of` = the captor, `captured_from` = the side they served (set by combat when a unit surrenders) and, if arrested, `arrest_reason`.
- A guard can ask the player to arrest someone of doubtful loyalty (an event, at most monthly).
- The court-martial decides what happens to a prisoner the player's nation holds. Every verdict colours how the prisoner, and the rest of their faction, think of the player: leniency wins them over, harshness costs.

## Values

| Name | Meaning |
| --- | --- |
| `COURT_AP` | 1: AP each verdict costs. |
| `VERDICTS` | `verdict: (label, what it does, prisoner's opinion change, their faction's)`: `release` (+20, +5), `enlist` pardon and enlist at their rank (+25, +8), `demote` demote and enlist (-10, -3), `discharge` stripped of rank and sent home (-25, -6), `execute` (none, -20). |
| `OWN_FACTION_LENIENCY` | -2: the player's own faction's opinion when they release or enlist someone of another faction. |
| `EXECUTION_TENSION` | +3 tension at home for an execution. |
| `ENLIST_LOYALTY` | +10 loyalty for a prisoner who joins our army. |
| `OPINION_MONTHS` | 24: months the opinion changes last. |
| `ARREST_CHANCE` | 0.2: each month, the chance a guard asks for an arrest... |
| `ARREST_COOLDOWN_MONTHS` | ...at most once in 3 months. |
| `ARREST_LOYALTY` | A suspect has loyalty to the state under 55... |
| `ARREST_OPINION` | ...or an opinion of the player under -30... |
| `ARREST_OPPOSITION_LOYALTY` | ...or is of another party with loyalty under 70. |
| `ARRESTED_OPINION` | -30: what the arrested think of the player ("Had me arrested"). |
| `ARREST_FACTION_OPINION` | -4: their faction ("Arrested one of us"). |
| `MILITIA` | 6: the militia unit type (guards). |

## `PrisonManager`

| Attribute | Meaning |
| --- | --- |
| `sim` | The simulation. |
| `last_arrest_month` | Month index of the last arrest request. |
| `verdicts` | `(date text, person id, name, verdict)` of every court-martial. |

- **`_root(tag)`**, **`_combat()`**: the country of a tag; the combat manager.
- **`held_by(tag)`**: living people the nation holds prisoner.
- **`ours_held(tag)`**: our people held by others: those who served our nation (`captured_from`, else their nation).
- **`soldiers_held(tag)`**: `{origin: men}` of the common soldiers the nation holds (`combat.prisoners`).
- **`arrest(person, captor, reason="")`**: takes the person off their posts and holds them: `Unit = PRISONER`, no job, `prisoner_of` and `arrest_reason` set, added to `captured_people`. The person and their faction think less of the player; it is logged.
- **`suspects(tag)`**: adult army people (posted to one of the nation's units, not the player) who meet the suspect rules above, least loyal first.
- **`guard_for(person, tag)`**: the militia that would make the arrest: one in the suspect's province if any, else any of the nation's.
- **`arrest_event(person, tag)`**: the event asking the player: "Arrest them" (effect `arrest`) or "Leave them be".
- **`monthly_tick()`**: unless within the cooldown, with a 20% chance asks the player to arrest the top suspect.
- **`request_arrest(tag, person=None)`**: offers the arrest event for that person (or the least loyal suspect); None if there is nobody.
- **`_faction_opinion(prisoner, player, reason, value)`**: everyone else of the prisoner's faction changes their opinion of the player by `value`.
- **`same_country(person, tag)`**: True if the person served, or belongs to, the same home country (a rebel nation counts with its home).
- **`can_judge(person, verdict)`**: `(ok, reason)`: a known verdict, we hold them, they aren't interned (held only until their war ends), the player has 1 AP; enlisting needs someone of our country with a rank; demoting needs a rank above Lieutenant.
- **`judge(person, verdict)`**: carries out the verdict, pays the AP, sets the opinions and logs it. Release: back to the side they served (or their home), onto its Main HQ's staff. Enlist and demote: rank kept or lowered, +10 loyalty, onto our Main HQ's staff. Discharge: no rank, title, post or job. Execute: buried (`lifecycle._bury`), +3 tension at home. Returns `(done, text)`.
- **`_unhold(person)`**: removes them from every captor's list and clears their prisoner state.
- **`_release_to(person)`**: the nation a released prisoner goes back to: the side they served if it still exists and isn't the captor, else their home country.
- **`_to_staff(person, nation_tag)`**: posts an army officer with a rank to the nation's Main HQ staff (`sim._post_officer`); anyone else is just taken off posts.
