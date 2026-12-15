# Commander behaviours

A list of what commanders can do on their own: the behaviours that are built, and the ones planned. Each entry says who does it, when, what it does, and its status.

The code is in `GBD_Python_project/GBD_Python/`: `commanderSchemes.py` (orders, postings, provocations), `commanderInitiative.py` (glory, truces, political generals) `commanderGraft.py` (hoarding, selling, leaks, reports, requisitioning) `coups.py` (the player's coup), `aiCoups.py` (the officers' own coups) and `junta.py` (the coup government), plus `combat.py`, `incursions.py`, `navalCombat.py` and `navyCommand.py` where noted. Every roll uses its own seed, so a saved game plays on the same way.

Status:
- **Built**: in the game, and tested.
- **Partial**: some of it is built.
- **Planned**: designed, not built.
- **Idea**: still to be designed.

## How a commander weighs an order: trust

Trust decides how a commander answers the player's orders:

> trust = loyalty / 2 + (50 + opinion of the player) / 2, plus or minus what the order asks of them.

| Modifier | Aggressive | Defensive | Balanced | Opportunist |
|---|---|---|---|---|
| An attack (into enemy units or enemy land) | +15 | -15 | 0 | -5 |
| Falling back (out of a province with enemies) | -15 | +10 | 0 | -5 |

More modifiers apply to everyone:
- Sent to attack men of their own party: -25.
- Of another party than the player's: -10.
- Sent to a fight where a commander they dislike (opinion under -30) is fighting: -30 (behaviour 12).
- An order that would break a local truce with the rebels: -20 (behaviour 21).

What each trust level means:
- **50 or more:** obeys at once.
- **20 to 50:** may stall.
- **Under 20:** may lose the order or refuse it.

The player's own unit, and a unit with no commander, always obey. The war AI's orders go through the same trust, against the war minister (behaviour 24).

The debug console's `SCHEMES [nation]` lists what commanders are up to now.

## Built

| # | Behaviour | Who | What happens | Status |
|---|---|---|---|---|
| 1 | **Stalling** | Trust under 50 (chance: (50 - trust) / 30) | The order waits some hours, with a reason by personality (an aggressive commander 6 to 12 hours, a defensive one 12 to 36, a balanced one 8 to 24, an opportunist 12 to 48). Reasons include "finds the roads too muddy" and "waits for the wagons to come up". The player is told at once. A new order replaces the stalled one. | Built |
| 2 | **"The order never arrived"** | Opportunists, or anyone with trust under 20 | Nothing moves. A day later the player hears the order "never arrived" and must give it again. | Built |
| 3 | **Refusal** | Trust under 20 (half the time) | The order is dropped, with a reason. Aggressive: "calls the order cowardice". Defensive: "won't risk the men". Opportunist: "sees nothing to gain in it". | Built |
| 4 | **Won't fight their own party** | Anyone sent against units of their own party | -25 trust, so they stall or refuse much more often. A Blanco major is slow to attack Saravia. | Built |
| 5 | **Border provocation** | An opportunist, or an aggressive commander with loyalty under 40, posted beside a foreign government's land. That government must back their faction (Argentina backs the Saravistas, Brazil the Batllistas), and their faction must not hold the presidency. | A 20% chance a month to stage an incident: shots at a patrol, a raid on an estancia, cattle driven off, an officer roughed up. Each one: the neighbour's regard falls by 10 times the incidents in the last year (for a year); its influence in the country rises by 5; at war, it adds 10 to its pressure to intervene. After three incidents in a year, if the neighbour regards the country at -40 or worse and is 1.5 times stronger, it may (35% an incident) declare a regime-change war to put the schemer's faction in power. | Built |
| 6 | **Tracing the provocateur** | Each incident (30%) | When the War ministry isn't the player's, the government relieves the commander (they go to the Main HQ staff). When it is, the player is told who it was and decides. | Built |
| 7 | **Holding off** | A commander who won't charge yet | The unit stays at the edge of the battle until the odds are good. After 24 hours, or under 30 loyalty, the attack is called off (`combat.py`). | Built (earlier) |
| 8 | **Refusing internment** | A commander on neutral land who is asked to lay down arms | Decides by personality, morale and the odds. A refusal starts a border clash (`incursions.py`). | Built (earlier) |
| 9 | **Disobeying at sea** | Naval captains | Aggressive captains fight on when told to break off. Defensive ones hang back, and opportunists run, when told to engage. The player is offered a court-martial afterwards (`navalCombat.py`). | Built (earlier) |
| 10 | **Choosing a side in a rising** | Commanders and captains | They choose by opinion and loyalty. Ships go over only with the chief's cover, otherwise their crews mutiny (`politics.py`, `navyCommand.py`). | Built (earlier) |
| 11 | **Glory hunting** | At war, an aggressive commander with ambition 60 or more (a seeded roll of their own, 0 to 100), whose unit stands ready beside an enemy force of half its men or fewer | Attacks it without orders (5% a day); the player is told. Winning there: +5 influence and the war minister's opinion +10 ("Won glory at X", a year). Losing: the minister's opinion -15 ("A reckless attack at X"). | Built |
| 12 | **Leaving a rival to their fate** | A commander sent to a fight where a commander they dislike (opinion under -30) is fighting | -30 trust. When they stall, the reason is "in no hurry to help" the rival; setting out once the battle is over, the player hears they "will arrive after the battle". The war AI's orders stall the same way. | Built |
| 13 | **Hoarding** | Defensive commanders, and opportunists under 50 loyalty | Their unit asks for supply with four days' worth left instead of two, and for six days' worth instead of three; and for ammo once a tenth of the load is spent instead of a quarter. The planner sends columns and trains to them first, so others can go short. | Built |
| 14 | **Selling army goods** | Opportunists under 40 loyalty, in one of our provinces with a warehouse, army base or fort | 15% a month: up to 5% of the stored rifles (100 at most) and 10% of the province's supply (500 at most) vanish; half their worth goes to the commander's wealth. The player hears the stores came up short. Traced a quarter of the time: with the War ministry the player gets an event (arrest them or let it pass); otherwise the government arrests them. | Built |
| 15 | **Leaking positions** | At war, a commander of the enemy's party (a rising's), or under 50 loyalty and thinking 20 better of the enemy's leader than of their own head of state | Every hour the enemy units in and beside their province see their unit and every friendly unit with it. Traced 15% a month ("the enemy always seems to know"), dealt with as for selling goods. | Built |
| 16 | **Feigned illness** | A commander (not aggressive) the player appoints to a command they don't want: smaller than the one they hold, or more than 4 provinces from home, while their opinion of the player is under 20 | Half the time they report sick for 3 to 10 days: orders to the unit wait until they take it up. Under -30 opinion, half the time they ask to be excused and the appointment doesn't happen. | Built |
| 17 | **Inflated reports** | An opportunist commanding one of the player's units in a battle | The report gives our losses at 60% and the enemy's at 150%, and the Diplomacy window's war score counts the reported numbers. Thirty days later the truth comes out: the player is told, and the war minister and the commanders of the player's faction think 15 less of the liar ("Lied in the reports", a year). | Built |
| 18 | **Political general** | A commander with 60 influence or more who wins a battle | Campaigns for their party (+4% at the next election, like a party leader) and gains 2 influence. Every third victory their faction asks the president for the War ministry, at half the player's chance; on success it takes it, from the player too. | Built |
| 19 | **Joining a coup** | Any commander the player approaches (HQ window, Coup tab; only without the War ministry), see `coups.py` | Joins by loyalty to the state (low helps), opinion of the player and of the president, the goal (loyal, hard-working officers want a short coup with elections after, disloyal or idle ones a long coup and a junta), a promise (a promotion; a ministry, in a long coup), temper, the president's faction and how many have joined. A refusal is remembered and exposes the plot; a loyal one may denounce it. On the strike their units go over, and each unit under a unit that went over follows it by a chance (75% with no commander, else from the commander's loyalty, opinions, party and temper); a unit that stays loyal keeps the units under it. Where the capital is a port admirals and captains can join, and ships follow by their captains' chances. The coup's objectives (close the congress, money for the army, a purge, an amnesty, muzzling the press) weigh in each commander's chance. An HQ with no commander goes over whole, so the government keeps its HQs staffed. The coup wins on coup points (men, warship tons, places held in the capital; `coupStrike.py`), and past 30 points wavering commanders go over by themselves. | Built |
| 19b | **Their own coup** | A commander under 40 loyalty (not of the president's faction) once tension, plus what a junta's support lacks of 35, passes 45; see `aiCoups.py` | Plots, recruits up to two commanders a month (under 55 loyalty) and grows exposed; strikes at 50 expected coup points or once desperate (70 exposure). Won (55 points), the leader heads a junta; failed, the plotters are arrested. A player in power is warned once it is known and may arrest them, relieve the ringleader or compromise; arrests and reliefs may make them strike at once. | Built |
| 19c | **Moving against the player's plot** | The government, by the plot's exposure | Relieves and demotes the most suspect conspirator; the player may strike at once. | Built |
| 20 | **War party** | An aggressive commander of the governing party, posted beside a neighbour their country claims land from | Stages incidents like behaviour 5 (20% a month). Regard falls both ways. After three in a year, against a neighbour that isn't a major and that their country outmatches 1.5 to 1, the government may (35%) press the claims (a war). Where the player holds diplomacy, the player is only told the war party calls for it. | Built |
| 21 | **Fraternizing** | In a civil war, government commanders of the rising's party, or thinking 10 better of the rebel leader than of the president, in or beside rebel units | A local truce: orders to attack those rebels cost 20 trust, and the rebels' orders against them cost the same. Each month the truce holds while the rebels' war score is 10 or more, the unit may go over to them (25%). | Built |
| 22 | **Requisitioning for themselves** | Aggressive commanders and opportunists under 60 loyalty, standing in their home province | 30% a month: they take up to 300 food from each estancia of an owner they dislike, unpaid, and spare their friends'. The owner loses its worth and holds it against the commander ("Requisitioned my goods", a year, not against the player). | Built |
| 23 | **Ignoring a demobilization** | Aggressive commanders, and those of the faction that claims the War ministry (the army faction), with trust under 70 | 60% of the time they keep the men in the field for 7 to 21 days ("the men aren't paid yet"), then stand down. | Built |
| 24 | **Stalling for the AI** | Every nation's commanders | The war AI's moves go through the same trust, against the war minister (or the Main HQ's commander; for rebels, party loyalty in place of loyalty). Under 40 the unit may sit the day out, and the AI asks again the next day. | Built |

## Planned

| # | Behaviour | Who | What would happen |
|---|---|---|---|
| 19d | **A coup that turns revolt** | The officers' failed coup with many men behind it | It becomes a civil war, as the player's does, instead of ending in arrests. |

## Ideas

- Commanders who report the player to the minister (the minister's opinion of the player falls) when the player gives them orders they resent.
- Family ties: a commander obeys a cousin better, and won't attack where their family's estancias are.
- Ambitious juniors who work against their own HQ commander to take their post.
- Commanders who exaggerate enemy strength to get reinforcements.
- Foreign agents: a major's influence buys a commander (their opinion of the major rises), who then works in the major's interest.

## Change log

- 15 December 2026: the officers' own coups (19b) and the government moving against the player's plot (19c); the junta and its decisions (`junta.py`).
- 15 December 2026: in a coup, units under an HQ that goes over follow it by a chance instead of all at once.
- 15 December 2026: coups: the capital first, then the player sends units against its places; flipped ships form a task force.
- 15 December 2026: coup objectives, captains in the plot, leaderless HQs, giving a plot up.
- 15 December 2026: coup v2: coup points, the navy and the capital's places (`coupStrike.py`).
- 15 December 2026: coups (behaviour 19, the player's plot) built in `coups.py`; commanders' own coups planned (19b).
- 15 December 2026: behaviours 11 to 18 and 20 to 24 built; 19 (coups) left for its own mechanic. Debug console `SCHEMES`.
- 15 December 2026: trust; stalling, lost orders and refusal of the player's move orders; border provocations leading to a regime-change war; tracing provocateurs.
