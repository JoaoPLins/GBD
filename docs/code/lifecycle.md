# lifecycle.py

Births and deaths of the game's people, once a month (`monthly_tick`, called by the simulation at the month's end).

The world starts with about one person for every `PEOPLE_PER_POP` inhabitants. Each month every province has a few births in proportion to its current population, so a growing province grows its pool of people too. Deaths rise with age. Scripted people (`people.important_people`: party leaders, the head of state) and the player (Personality 0) don't die yet, because their succession isn't written.

## Values

| Name | Meaning |
| --- | --- |
| `PEOPLE_PER_POP` | 1,000: one person in the game for this many inhabitants. |
| `LIFESPAN_MONTHS` | 65 years in months; sets the birth rate so the pool stays about steady. |
| `BIRTHS_PER_POP_MONTH` | `1 / (PEOPLE_PER_POP x LIFESPAN_MONTHS)`: game people born a month per inhabitant. |
| `MONTHLY_DEATH` | `(age below, chance a month)`: under 40 0.03%, under 55 0.1%, under 65 0.3%, under 75 0.8%, older 2%. |

## Functions

- **`death_chance(age)`**: the monthly chance of dying at that age, from `MONTHLY_DEATH`.
- **`births_this_month(population, rng=random)`**: whole births this month: the whole part of the expected number, plus one more with the chance of the fraction.
- **`monthly_tick(sim)`**: runs births then deaths; returns `(born, died)`, two lists of people.
- **`_births(sim)`**: for every land province with people and an owner, creates the month's newborns (`people.born_new_person_`). In a nation with politics the child's party is drawn by the province's party support (each at least 0.1; an even share where support is missing) and its faction by `politics.pick_faction`; elsewhere party 0.
- **`_deaths(sim)`**: rolls `death_chance` for every living person except the player and the protected ones, and buries those who die.
- **`_bury(sim, person)`**: takes the person off their posts (`sim._detach_person`), marks them dead, lowers `people_alive`, removes them from their birth-month cohort list (`people_<month>`). A faction they led follows its most influential adult member now (or none). Deaths of faction leaders and unit commanders are written to the politics log.
