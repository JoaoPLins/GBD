# ranks.py

Army ranks. A unit needs a commander of a rank fitting the men under it (its own and its subordinate units'). Ranks are set at the start from age, army skill and influence, and the player can promote officers below their own rank for influence. Naval ranks are separate (`navy_rank`, see `navyOfficers.py`).

A rank is an index into `RANKS`: 0 Lieutenant to 6 General. `None` is a cadet (no rank, no command).

## Values

| Name | Meaning |
| --- | --- |
| `RANKS` | Rank titles, 0–6: Lieutenant, Captain, Major, Lieutenant Colonel, Colonel, Brigadier General, General. |
| `RANKS_SHORT` | Short titles for tight UI. |
| `CADET` | "Cadet": the title of army people under `ADULT_AGE`. |
| `ADULT_AGE` | 18: age from which an officer has a rank and can command. |
| `RANK_FOR_MEN` | `(most men, lowest rank)` pairs: up to 150 men a Lieutenant, 400 a Captain, 800 a Major, 1,500 a Lt. Colonel, 4,000 a Colonel, 10,000 a Brigadier General; more, a General. |
| `START_RANK_MAX` | 5: nobody starts a General. |
| `START_RANK_STEP` | 2.5: seniority points per rank in `starting_rank`. |
| `PYRAMID` | Share of a nation's adult officers at each rank at the start, Lieutenant first: 40%, 27%, 16%, 9%, 5%, 3%, 0% Generals. |
| `DISMISS_IP_BASE`, `DISMISS_IP_PER_RANK` | 5 and 5: relieving a commander costs 5 + 5 x the rank the command needs, in influence (IP). |
| `PROMOTE_IP_BASE`, `PROMOTE_IP_PER_RANK` | 10 and 5: promoting costs 10 + 5 x the new rank. |
| `PROMOTED_OPINION` | 15: opinion an officer gains of whoever promotes them. |

## Functions

- **`rank_name(rank)`**: the title of a rank index, "" if it is None or out of range.
- **`rank_short(rank)`**: the short title, likewise.
- **`rank_from_title(title)`**: the rank index of a title, None if it isn't one.
- **`starting_rank(person)`**: a rank from `(age - 18) / 6 + army skill / 25 + influence / 50`, divided by `START_RANK_STEP`, capped at Brigadier General. None under 18.
- **`seniority_score(person)`**: the same score, used to order officers (age first, then skill, then influence).
- **`pyramid_ranks(people)`**: `{person id: rank}` for one nation's adult officers, the most senior getting the top ranks in the shares of `PYRAMID`. Rounding leftovers get the top rank in use.
- **`required_rank(men)`**: the lowest rank that may command that many men (`RANK_FOR_MEN`).
- **`set_rank(person, rank)`**: sets `person.rank` and `person.title` (the title is "Cadet" for None).
- **`dismiss_cost(rank_needed)`**: IP to relieve the commander of a command needing that rank.
- **`promote_cost(new_rank)`**: IP to promote an officer to that rank.
