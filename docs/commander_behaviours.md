# Commander behaviours

A list of what commanders can do on their own: the behaviours that are built, and the ones planned. Each entry says who does it, when, what it does, and its status.

The code is in `GBD_Python_project/GBD_Python/commanderSchemes.py`, plus `combat.py`, `incursions.py`, `navalCombat.py` and `navyCommand.py` where noted. Every roll uses its own seed, so a saved game plays on the same way.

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

Two more modifiers apply to everyone:
- Sent to attack men of their own party: -25.
- Of another party than the player's: -10.

What each trust level means:
- **50 or more:** obeys at once.
- **20 to 50:** may stall.
- **Under 20:** may lose the order or refuse it.

The player's own unit, and a unit with no commander, always obey.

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

## Planned

| # | Behaviour | Who | What would happen |
|---|---|---|---|
| 11 | **Glory hunting** | Aggressive commanders with high ambition at war | Attacks a weak enemy next to them without orders, to win a promotion. A win gains influence, a loss costs opinion with the minister. |
| 12 | **Leaving a rival to their fate** | A commander whose opinion of the commander of a unit fighting nearby is under -30 | Stalls any order to march to that rival's help, and helps late if at all ("arrived after the battle"). |
| 13 | **Hoarding** | Defensive commanders, and opportunists with a private interest | Keeps more supply and ammo than they need and doesn't hand it on to columns. They ask for extra, and logistics see a false shortage. |
| 14 | **Selling army goods** | Opportunists with low loyalty and wealth to gain | Supply or rifles "lost" from the stores turn up in the wealth of the commander or a merchant friend. A scandal if traced (lost opinion, an arrest). |
| 15 | **Leaking positions** | A commander who sympathizes with the enemy's party | The enemy sees our units next to theirs for free (shared spotting). Traced by noticing that the enemy always knows. |
| 16 | **Feigned illness** | A commander given a posting they don't want (a smaller command, or far from their home province) | Doesn't take it up for some days, or asks to be relieved. |
| 17 | **Inflated reports** | Opportunists | Reports more enemy losses and fewer of their own. The player's war score display is off until the truth comes out, and then they lose opinion. |
| 18 | **Political general** | A commander with high influence | Uses victories to campaign for their party (election support) or to ask for a ministry. The army becomes a path to the presidency. |
| 19 | **Coup talk** | Generals with low loyalty to the state, when the bar is near parliament (+60 or more) and tension is high | Sound out other commanders. Enough of them, and a coup: the executive takes over, with the bar to -100. |
| 20 | **Provoking a war that helps their own party** | Aggressive commanders whose party governs, with a claim on the neighbour | Provokes incidents so their government presses the claims. A war moves the bar toward the executive (25 at war) and so strengthens the government. |
| 21 | **Fraternizing** | Commanders of a party that has a rising, posted near the rebels | Local truces: neither side attacks. They may lead their units over when the odds turn. |
| 22 | **Requisitioning for themselves** | Commanders in their home province | Take supply from rival owners' estancias ("Requisitioned my goods" against the commander, not the player) and spare their friends'. |
| 23 | **Ignoring a demobilization** | Aggressive commanders, or those whose faction gains from a standing army | Stall a demobilize order. "The men aren't paid yet" keeps them in the field. |
| 24 | **Stalling and refusing for the AI** | Every nation's commanders | The war AI's orders go through the same trust (loyalty and opinion of the minister), so AI armies stall too. |

## Ideas

- Commanders who report the player to the minister (the minister's opinion of the player falls) when the player gives them orders they resent.
- Family ties: a commander obeys a cousin better, and won't attack where their family's estancias are.
- Ambitious juniors who work against their own HQ commander to take their post.
- Commanders who exaggerate enemy strength to get reinforcements.
- Foreign agents: a major's influence buys a commander (their opinion of the major rises), who then works in the major's interest.

## Change log

- 15 December 2026: trust; stalling, lost orders and refusal of the player's move orders; border provocations leading to a regime-change war; tracing provocateurs.
