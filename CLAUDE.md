# Gunboat Diplomacy: Design Draft

First draft, 9 December 2026. Items marked _(proposed)_ are suggestions to accept, change or cut.

## The game

A slow real-time strategy game set in South America, mixing Rule the Waves with Gary Grigsby's wargames and a touch of Crusader Kings. You build forces, appoint commanders and manage supply and movement. You don't fight battles by hand.

You play a character in either the government or the army. Each can influence the other but doesn't control it. Family members on the other side give you leverage there.

## Demo goal (February 2027)

Play as the **army** in the 1904 Uruguayan civil war between the Colorados (government) and the Blancos (Aparicio Saravia's rising), on the map of Uruguay, Rio Grande do Sul and northern Argentina. The demo should show that supply, distance and loyalty decide a war.

The game is meant to be sandbox-like: scenarios are options, but wars and crises should grow out of the political and loyalty systems rather than be railroaded by events. Events push the same numbers the systems use.

**Core loop:** receive goals and money from the government → appoint commanders → procure the weapons your army uses → build up a stockpile(buildings can hold them) → supply and move forces → resolve fights → report results and handle the next crisis.

## Scope

|                |                                                           |                                                                     |
| -------------- | --------------------------------------------------------- | ------------------------------------------------------------------- |
| System         | Demo                                                      | Later                                                               |
| Role           | Army                                                      | Government                                                          |
| Combat         | Land: attack, defense, retreat, supply; surface battles at sea | Full nine-roll sequence, weather, desertion, landings |
| Logistics      | Auto and manual orders                                    | Standing routes                                                     |
| Rivers         | Water types, ship draft (built), river supply with 1–2 ship types | Blockades, more ships                                               |
| Commanders     | Stalling and refusal                                      | Own initiative, revolt, defection                                   |
| Politics       | Parties, factions, legislature (two houses), cabinet and ministries, executive-parliament bar, character actions (Uruguay, Argentina; built); budget, goals, events, confidence | Family ties, Brazil's states and oligarchies, presidential elections |
| Economy        | Owners, taxes, army funds, buying vs requisitioning, trade beyond the map (built) | Construction points (COP), real foreign ships, blockades, AI buying abroad |
| Foreign powers | A few scripted events; markets beyond the map; access, basing, alliances, claims, regime change (built) | Europe, USA and neighbours as actors                                |
| AI             | Simple war behaviour                                      | Peacetime decisions                                                 |
| Map and UI     | Clean borders, zoomed-out start, one visual style         | New detailed map                                                    |
| Other          | Save/load (built), nation selection if needed, working .exe | Manual, broad refactor                                              |

## Systems

### Time

One tick is one hour. Pause and five speeds (keys 1-5: 1, 2, 3, 5 and 24 hours a second; 5 is a day a second, for waiting out a voyage or a month).

### Movement (mostly built)

- Quartered units take 72 hours to mobilize, other non-ready states 12, ready units leave at once.
- Units march about 7 hours, rest 6, and move province by province.
- The player sees the route, mobilization time left and arrival estimate _(proposed)_.
- Demobilize (HQ window, on an HQ, at peace only): every unit under the HQ marches home. Militia secure their province; the others are quartered in the home's army bases and forts (artillery first, then bigger units) as far as there is room, and the rest go into reserve. New orders cancel it for that unit.

### Logistics

One order system for trains and boats (cargo task forces, see Navy), with two authors: the player and the AI.

- **Auto:** the AI supplies hubs and units following your priorities.
- **Manual:** you order a trip, and the AI leaves that vehicle alone until it ends or you release it.
- Each order records who created it.
- Targets (province panel, - and +): target supply, and target ammo for stockpiling ahead of a fight. Trains bring ammo to a logistics hub up to its target (a target off a hub waits until it is one), and no province is drawn below its own ammo target to fill another.
- Weapons (`equipmentLogistics.py`, mixed into the logistics manager): infantry, cavalry and artillery short of rifles (or guns, one per 80 gunners) that can't draw them where they stand ask the planner, as for supply and ammo. A column takes the best rifles from a hub, or from any of our provinces whose buildings store them, to the unit and hands them over (a column already going there takes them along); only where it can march by land, around enemy and neutral land. What no column can fetch, trains bring to the hub nearest the unit from the richest store the rails reach (less what our units there still lack). Weapons share the room of ammo on a train and of everything on a column (a rifle 1 point, a machine gun 20, a gun 100). The player orders them too: Send on the HQ window's unit card (a chosen weapon, or the best rifles or guns we have), or Arm in the Logistics window's units list. Ships don't carry weapons yet.
- Unit card (HQ window), Equipment: rifles and guns against what the unit needs, ammo, and a table of the weapons it carries and the ones of its kinds our stores hold (type, damage, carried, here, in our stores), each with Use and Send. Use chooses the weapon (`unit.preferred_equipment`, by kind; again to go back to the best there is): where it is stored the unit takes it up and leaves the weapons it replaces in the store (`combat.arm_unit`, daily and on a delivery); elsewhere the unit asks the logistics for it while our stores hold some, and its unarmed men take any rifle meanwhile.

### Combat

Start with strength, supply, terrain and commander, plus some randomness _(proposed)_. Add the other rolls one at a time after playtesting.

- A unit ordered in whose commander won't charge yet holds off at the edge of the province: it stays in the battle (scouting, guns firing, counted by its friends) and goes in once the odds are good. After 24 hours with no better odds, or with a commander under 30 loyalty, the attack is called off.
- Hungry units (out of supply) fight at 0.75, lose 1.5× the morale, and a broken hungry unit may surrender (40%).
- Artillery can bombard a neighbouring province (Ctrl + right click): by day, while the shells last, hitting units and buildings.
- Arms: a soldier fires his weapon's direct damage (a Mauser 5, a Remington 2); a man with none fires 1. Daily, infantry, cavalry and artillery draw what they lack from the stores of the own province they stand in (`combat.arm_units`): the best rifles first, and artillery a gun for every 80 men; a private arms works bills the army. A raised unit is armed this way, at home or wherever weapons are stored (made, bought abroad, left in a depot). The side panel and the HQ window's unit card show how many men are unarmed; logistics bring weapons to them (see Logistics). Militia keep what they have. Starting stores (`equipment_start.csv`): Montevideo 6,495 rifles; Buenos Aires 12,000 Mauser 1891 (made by Argentina's arms works) and 30 Krupp guns, Bahia Blanca 2,000 Mausers, Corrientes and Parana 1,500 Remingtons each.

### Commanders

People already have loyalty, influence, party and personality. Assign them to units.

- Loyal commanders act on time and doubtful ones stall.
- Disloyal ones may refuse.
- Personality colours the response: aggressive, defensive, balanced or opportunistic.
- Every delay or refusal arrives as a message with a reason.

### Politics

Crusader Kings style characters with a Hearts of Iron IV balance of power between the executive and parliament. Built in `politics.py` and `government.py` (the legislature and cabinet, mixed into `PoliticsManager`), shown in the Politics window (P). Data in `QgizFiles/politics.json` and `QgizFiles/party_support.csv`. Uruguay and Argentina have politics; a state (Corrientes, Entre Ríos) counts with its nation.

- Two houses. The lower house shares its seats among the districts by population (largest remainder, at least one each) and inside a district by party support (D'Hondt); the senate gives each district the same seats. Uruguay: 75 representatives and a senator per department (23). Argentina: 120 deputies and 30 senators, its districts the states on the map (Buenos Aires with its capital sends 4 senators, Corrientes and Entre Ríos 2) plus the provinces off the map with fixed seats and support (`offmap_districts`). A house is elected again when its term ends (Uruguay's representatives January 1905, every 3 years); campaigns (the player for 50 IP, party leaders for free) add 4% to their party's vote at the next election, up to 20. A party that abstains (the UCR) takes no seats.
- The bar runs from the executive (-100) to parliament (+100) and drifts monthly toward a target: 70 x (1 - 2 x the ruling party's share of the seats), 25 toward the executive at war, less (the president's influence - 50) / 5. Its range moves tension (Balanced powers calms, the ends inflame); an opposition with under a quarter of the seats, or a party abstaining, adds 1 a month each. A party's power is the presidency and cabinet, and its seats, weighed by where the bar stands. A party pulls toward the executive while it governs (events' `toward_player_party`).
- Cabinet: War, Navy, Interior, Finance (Hacienda), Foreign Affairs. The president (the government AI) names each minister from the parties in government by skill (army, navy, admin, politics), influence, faction strength, their own opinion and less for factions already in the cabinet. A faction with a claim (`affinity`: the army faction the War ministry, the Marina the Navy, Argentina's Roquistas War) keeps it, and fills it first when it falls vacant, unless the president's opinion of its leader drops below -25. Now and then (8% a month) he reshuffles an unclaimed ministry. All rolls use their own seeds.
- The player is never a minister: they control a ministry while its minister is of their faction. Uruguay starts with War (the army faction), the rest with the Batllistas, the Marina and the Colectivistas. Ask for a ministry (Politics window, Cabinet): 1 AP and 40 IP, once in 90 days, a chance from the president's opinion and the faction's size (less for a claimed one); on success the faction's best candidate takes it and the ousted faction resents it, on failure the president does.
- What the ministries give: War, command of the army (without it the war AI runs it, GOVT ribbon); Interior, the Home Army HQ and the militia, raising militia, appointing their commanders (INTERIOR ribbon while it isn't ours); Navy, the ships (with the chief, see Navy); Finance, the army's share of the revenue and the profit tax (Economy window -/+; otherwise the government adds 15% to the army's share at war); Foreign Affairs, diplomacy.
- A rising that wins forms its own cabinet (the bar at -50); a pact with power sharing puts the rising's party in the government with the Interior and Finance.
- Argentina: PAN (Roca, the president; Roquistas and Pellegrini's Modernistas), the UCR (Yrigoyen; abstains and may rise as the Radical Revolution) and the Socialists (Juan B. Justo). Its people's parties are rolled on their own seeds (`own_rolls`).
- Parties hold factions (for example the Colorados' army faction, where the player starts, and the navy's small Marina).  Every person belongs to a party and a faction.
- Opinions between characters are a sum of visible reasons plus modifiers that fade. Loyalty to the state and to the party drift with the politics.
- Past the revolt threshold the opposition leader of a party with a rising (`rebel_tag`) may rise: a rebel nation is created, commanders choose sides by opinion and loyalty, provinces the party holds go over, volunteers rise. The player follows their party.
- People window: the player approaches, talks to, converts and recruits characters.
- Debug console: `GOV [nation]` (houses and cabinet), `MINISTRY <key>` (your faction takes it), `ELECTION [nation]` (elect its houses now).

### Diplomacy

Built in `diplomacy.py`, shown in the Diplomacy window (D). Data in `QgizFiles/nations.json` ("class") and `QgizFiles/politics.json` ("foreign_influence").

- Nations are major (Argentina, Brazil) or small (Uruguay, and the provinces and states).
- In a small nation, majors back factions (Brazil the Batllistas, Argentina the Saravistas). Their influence drifts monthly toward a base plus the power those factions hold.
- In a war, a major's pressure is its influence plus the crisis (the war, its side losing, the other major going in). At its threshold it joins on its factions' side.
- Sue for peace, then negotiate: release prisoners, surrender (either side), amnesty, power sharing. The enemy accepts a deal worth no more to you than your war score plus their weariness and low morale, minus the rebels' resolve.
- The government handles diplomacy. The player (army) takes it over while their faction holds the Foreign ministry (in a rising, which has no cabinet, while their faction is the biggest in their party).
- Weekly, the AI behind each side sues when its morale is below 35 or it has under 0.35 men per enemy, offering the best terms the enemy would take. Having no land and no army of its own left (an ally's army doesn't count) also makes it sue; the war score alone doesn't (a rising's first rush can put the government far behind). The winner always takes the unconditional surrender of a truly beaten side (war score -35 or worse, or nothing left). It offers to surrender only when desperate: morale under 20, under 0.2 men per enemy, a war score of -35 or worse, nothing left, or after twice finding nothing else the enemy would take. An offer to the player who holds diplomacy comes as an event: accept, fight on, or counter-offer (talks open with their terms; they take anything worth no more to you than their own offer).
- A small nation at war asks the major backing its side for rifles and ammo (monthly; the player only while holding diplomacy). They land in a province on the shared border, or will come by ship once shipping exists.
- Treaties (`treaties.py`, mixed into `DiplomacyManager`; data in `QgizFiles/diplomacy.json`). Only governments on the map treat (a state counts with its nation; foreign powers off the map don't).
  - Regard: how a government sees another (-100 to 100), a sum of visible reasons: old ties or rivalry (the data), a major backing the government's party (+20), the opposition (-15) or the other side of a civil war (-35), pacts (+25 an alliance, +5 access or basing), claims on its land (-15 each, down to -45), a common enemy (+15), being at war with its ally (-25), and remembered deeds that fade month by month. At war it is -100.
  - Requests (Diplomacy window, Relations, while holding diplomacy): military access (needs 25), naval basing rights (35; they need a port) and an alliance (50). They weigh their regard for us, our strength against theirs (men plus a tenth of the navy's tons; for basing the navies alone; 15 x log2 of the ratio, at most 20, half for an alliance), +10 for access at peace, -20 for each enemy of ours they like better, +20 to an alliance against a common enemy. A refusal waits 30 days and costs 3 regard; giving access or basing to a nation at war costs the grantor 20 regard with its enemies.
  - Access lets the troops cross the grantor's land at war (they aren't intruders and can be ordered in); basing makes its ports allied for the ships (repairs, coal, no internment). An alliance gives both, both ways. A grantor whose regard falls below 0 withdraws (monthly). The player can revoke what they granted or cancel what they hold.
  - Alliances: an ally attacked (the side declared on, or a government facing a rising) calls the other in. The AI joins while its regard is 0 or more; the player decides in an event. Refusing ends the alliance (-40 regard for 5 years).
  - Claims: a province of another government next to our land (25 IP). Uruguay starts claiming Rincon de Artigas (Quarai) from Brazil. Declare war over our claims: 1 AP and 50 IP, at peace and not with an ally; the defender's allies are called. A surrender then hands over only the claimed provinces the winner holds (the claims are met); the rest of the occupied land goes back.
  - Regime change (`regimes.py`, also mixed in): a war to put a faction of another country (one with politics) in power, for 1 AP and 75 IP, at peace and not with an ally; pick any faction with a living leader that doesn't hold the presidency (Diplomacy window, Relations). Won, its party governs and its leader is president, its people take the ministries they can, the bar goes to -50 and tension to 40; no land changes hands. The installer gets access and basing there (not withdrawn while the regime lasts) and backs the faction (an influence entry, so it may intervene in a rising against it). It must keep a garrison on the country's land: a third of the country's own men at the time, at least 500. Each month with enough men stability (from 50) rises 10 and tension falls 3; short of men stability falls up to 20 and tension rises up to 8. At 0 the regime falls (the deposed party rises, or takes the government back if it has no rising) and the country holds it against the installer; after 24 months at 75 or more it stands on its own and the troops can go. It also ends if another party takes the government or the two go to war.
  - The AI answers requests and calls; asking on its own and declaring wars are for later. Debug console `RELATIONS [nation]` (regard, pacts, claims, regimes).
- Every attempt is kept in `diplomacy.history`; the debug console's DIPLOLOG shows it.
- Incursions (`incursions.py`): troops of a nation at war still on a neutral nation's land after a day make the host choose, siding with the party it backs. It shelters its own side's troops (they stay and leave when they like). It drives out the other side's when it has 1.5× their men close by: a border clash, fought on the host's land with no land changing hands, until the intruders are gone. Anyone else is asked to lay down their arms (interned: men and officers held until their war ends, weapons left behind); each commander may refuse (by personality, morale and odds; hungry, broken or empty-pouched units always agree), and a refusal starts a border clash. Each incursion adds 10 to the host's pressure to intervene, halving monthly. On the player's land the player decides (an event).
- Units at war march around neutral land and can't be ordered into it (the order is refused with a message); only units falling back cross a border. The war AI marches units on neutral land back home.
- Neutral nations next to a battle guard the border: their AI sends units close by (militia included) to the provinces beside it, half the men fighting there, and brings them home a week after the last fight.
- Debug console `INCURSIONS [n] [nation]`: troops on neutral land, clashes, border guards, pressure, interned men, and the incursion log (also in DIPLOLOG).

### Economy

Built in `economy.py` (`EconomyManager`), shown in the Economy window (E, `economyWindow.py`). Data in `QgizFiles/economy.json`. Nothing in it draws from `random` while the game runs.

- Money is real money kept as whole points: one point is a Uruguayan gold peso of 1904, shown in each nation's currency (`money()`: pesos, pesos m/n, mil-réis, pounds...).
- Everything is owned. Each building has `owner_id`: a person (estancias, civil, fuel and military industry, mines, warehouses, city commerce) or the state (0: ports, shipyards, army bases, forts, airbases). `charcter_id` stays the commander of a military building. Merchant ships have an `owner_id` too. At the start a province's private buildings go to its notables, politicians and engineers (by influence; the player owns nothing); a dead owner's property goes to an heir of the family, else another notable. People have `wealth`.
- Daily, a thirtieth of a month at a time (the month's end only settles inheritance, the markets and requisition grudges, and closes the book `last_month`): a building makes its value (level x efficiency x health; half in a province with a battle, 75% occupied). The owner keeps the margin as profit and pays the profit tax to whoever controls the province; a state building brings in its value and costs its upkeep. Estancias send export goods (wool, hides, jerked beef, grain by nation) to the nearest own port they reach by land; the exporters pay the owner 60% of the price while the port's stores have room (2,000 t + 4,000 a Port level). Customs by head (half where cut off from the ports). The government spends 60% of each day's revenue, gives the army 30% and keeps the rest in the treasury; the Finance ministry sets the army's share (10 to 70%, the government spending all but 10% of the rest) and the profit tax (4 to 30%), saved in `budget`. `run_month()` plays a month's days at once (tests).
- The army's funds pay the soldiers daily (12 a man a month; reservists a quarter, militia half) and buy what it takes from private buildings, settled daily: supply (civil industry) and food (estancias) made in the province and not yet taken (`fresh_suply`, `fresh_food`, billed in `transfer_suply`/`take_food`), ammo from a works' stores (`take_ammo`) and equipment out of a military industry (`remove_equipment`). Supply brought in from elsewhere isn't billed again. With no money it is requisitioned: unpaid, and each owner gets "Requisitioned my goods" against the player (for AI nations they lose loyalty). Unpaid soldiers lose morale.
- Foreign powers (`nations.json` type `offmap`, class `foreign`: Britain, France, Germany, Belgium, Italy, the United States, Chile, Paraguay) have no land, no AI and no logistics. They are markets (`markets`): what they pay for each good, their monthly demand (prices fall past it), coal, and the weapons they sell (`equipment.csv` rows made by them).
- Trade beyond the map: a merchant ship (`civilian`) in an own port sails when its port (or another own port) holds a cargo worth it, or the army has weapons waiting abroad. It loads (export duty to the port's nation), sails, in a task force of its own (mission `trade`, named after the ship), a province at a time to the market's exit at the edge of the map (`exits`: 142 the Atlantic for Europe, 135 north for the USA, 140 south for Chile, 112 up the Paraná for Paraguay), and is then `ABROAD` (ship status 6, off the map) for the voyage there, a few days in port and the voyage back. Abroad it sells (the owner's profit), loads the ordered weapons and coal, and comes home (import duty on the coal, which goes to the port's `fuel`). Foreign lines carry what our ships leave: 1,500 t a Port level a month (a quay half that).
- Merchants at sea are task forces like the navy's: they show on the map with their route, others spot them, and enemy surface forces hunt them. They never seek a fight; brought to battle they run. Sunk, the weapons aboard are lost (the order reads "lost"; orders not yet loaded wait for the next ship); taken as a prize, the ship is the captor's state's. Neither the player nor the navy orders or disbands them (they answer to their owners), and the Navy window doesn't list them.
- Buy abroad (Economy window): weapons at their price (cost x 0.15 x the market's markup), paid at once from the army's funds; the next ship of the nation to that market brings them to its home port (else the capital).
- Debug: `economy.log` keeps what happened (sales, voyages, orders).
- Later: construction points (COP) and building, owners investing, foreign merchant ships on the map, blockades and raiders against trade, the AI buying abroad, wealth feeding influence and funding risings.

### Prisoners

Built in `prisoners.py`, shown in the War window's Prisoners tab.

- Officers taken in battle or arrested are held by the captor. A guard may ask the player to arrest a suspect (low loyalty, against the player, or an opposition officer): an event.
- Court-martial: release, pardon and enlist, demote and enlist, discharge, execute. Each costs 1 AP and moves the opinion of the prisoner and their faction.

### Morale

Built in `morale.py`.

- A nation's morale is the median morale of its fighting units (a little higher at peace, so it recovers). Every unit drifts toward it, down as well as up.
- Speeches lift every unit's morale: the player's from the War window (AP and influence, weekly), and leaders at war on their own once morale sinks. Commanders rally units far below the nation.
- Speeches are small and lift no unit past 60. After the first month of war every nation in it, allies that joined included, loses morale daily (0.2, up to 0.8 when losing), so long wars end in talks.

### War AI

Built in `warAI.py` (`WarPlanner`), run daily by each nation's AI. Debug console: `PLAN [nation]`, `AIARMY on|off` (the AI also commands the player's army).

- Main body: where most of the field army stands within 3 hops (through our own land). Units that close gather there; units further away are garrisons and hold.
- Goal: the capital of the side leading the war against us (a rising's is its Main HQ; not a power that joined later) if the main body has 1.5× the enemy in and next to it. Otherwise their main army when we can beat it; a border with the major backing our side (Argentina for the Blancos, Brazil for the Colorados) while we have none; and then a push toward their capital, a province at a time. With nothing to take, quiet garrisons join the main body.
- The main body attacks the frontier province nearest the goal that it can take (1.3× the defenders in and next to it), once gathered (or after a week). Units without ammo count for 0.3.
- It keeps 1.5× what the fight needs; the surplus and the garrisons take provinces they can take alone (friendly border and empty provinces first), so a big army splits instead of chasing.
- Hungry units count for 0.75, ours and theirs, so the AI goes for starving enemies. Guns at staging bombard the target.
- The war AI never moves the player's units (only with the console's AIARMY on). Each nation moves only its own units: Brazil doesn't move Rio Grande do Sul's (how states' units work is still to be designed).
- A rising raises volunteers every month in the provinces it holds (0.3% of the party's supporters), so holding land matters for the rebels.
- If the Blancos take the government, a Colorado rising works the same way with the sides inverted.

### Navy

Built in `navy.py` (`NavyManager`, `Ship`, `TaskForce`, `NavalHQ`), `shipDesign.py`, `navalBombard.py`, `navalCombat.py` (`NavalBattle`), `shipLogistics.py`, `navyCommand.py`, `portWindow.py`, `shipDesigner.py`, `navyOfficers.py` and `navalBattleWindow.py`, data in `QgizFiles/starting_ships.json`. Kept apart from the army's units: land combat, supply, the war AI and incursions never see ships.

- Ships start docked in their home ports (a land province on the water). Uruguay has three gunboats, a troop ship and a cargo ship; Argentina armored cruisers, coast defence ships, a cruiser, river gunboats, a troop ship and a cargo ship; Brazil coast defence ships and torpedo gunboats at Rio Grande.
- Merchant shipping (`"civilian": true` in the data): every nation with ports has coastal and river steamers and sailing barques and schooners (20 ships in all). They aren't the navy's: no captain or officers, no task forces, no orders; they will have a role with the economy. The navy can requisition one lying in an own port (port window: the + beside it, then Requisition): 1 AP and 5 IP + 1 per 100 t, only while the player commands the navy; it joins the chief HQ and gets a captain and officers (naval officers if any are free, else its own master and mates, engineers and notables of the port). An AI navy at war whose supply planner wanted more shipping than it had (`ship_shortfall`) takes one a week, a steamer before a sailing ship, the biggest first.
- A ship has a displacement and keel length (its size), a full crew, a minimum crew (below it the ship can't sail) and the crew aboard; marines are part of the crew. Troop capacity counts the crew, so the room for troops is capacity minus crew minus troops aboard. Cargo and ammo share the cargo capacity. Hull, systems, engine (speed), supply and morale.
- Ships sail only in task forces, as in War in the Pacific. Form one in a port's window from one nation's docked ships, with a mission: surface combat, shore bombardment, raiding (warships only), cargo (cargo ships plus escorts), troop transport (troop ships plus escorts), naval invasion (troop ships and at least one warship). The biggest ship is the flagship and its captain commands. Disband in port (at a berth). Cargo, shore bombardment and surface combat act so far; the other missions only set what ships the force may hold.
- Movement like the army's, by water: a task force sails a water province at a time at its slowest ship's pace (60 nautical miles over the speed in knots, so 20 knots takes 3 hours a step, 10 knots 6). Leaving port it raises steam for 6 hours first; at sea it sails at once. It can't enter water shallower than its deepest draft (the data's "depth": the rivers, the Plate and the Lagoa dos Patos; the rest is open sea).
- Designs (`shipDesign.py`), after Rule the Waves: every ship is built to a design, a weight budget that must fit its displacement: hull structure (37% for a warship, 18% merchant, more for a long fine hull), machinery for the speed (horsepower = displacement^2/3 x speed^3 / 200, adjusted for fineness; 0.08 t a horsepower plus 2.5 x its square root), belt, deck and turret armour, guns and their mounts (turret, barbette, casemate, deck), shells, torpedo tubes, coal, holds and troop decks (merchant hulls only), crew and stores, and fire control (0 none, 1 rangefinder, 2 with range clock, 3 central: the chance to hit x0.6 to x1.5; 2 and 3 weigh 0.3% and 0.7% of the displacement). Up to three batteries (main, secondary, tertiary), each of a smaller calibre than the one above; guns, mounts and turret armour may weigh at most a quarter of the displacement. The ship takes its speed, crew, coal burnt (0.0008 t a horsepower-hour), guns (with the shells aboard) and armour from it. The starting ships are designs of their real classes (Garibaldi, San Martin, Pueyrredon, Libertad, Nueve de Julio, Deodoro, Tupy...).
- Guns by calibre (`GUNS`, 1 to 12 in.): weight, shell, range in yards, armour pierced at point blank (falling to 40% at full range), rounds a minute, crew. A hit does shell lb / displacement x 30 hull points, a quarter when it doesn't pierce the belt.
- Navy window (N), Task forces tab (the first): our navy's task forces with mission, where, status, ships and commander. Picking one selects it as a click on its marker would (the side panel shows it) and shows its ships (hull, crew, coal, food, shells); Go to pans the map to it and closes the window, Disband breaks it up at a berth (while the navy is ours). The commander's name opens them in the People window.
- Navy window (N, or Ship designs in a port window), Ship designs tab: our navy's classes and the ships built to each (other navies' designs aren't shown), and a drawing board: - and + on every number (Shift for bigger steps), the batteries' calibre, guns, mounting and rounds, the weights, spare tons, what the design gives and what is wrong with it. A design ships are built to can only be saved as a copy. Design only: building ships is for later.
- Shore bombardment (`navalBombard.py`): a bombard task force shells an enemy shore province on a right click (with Shift: close in); Ctrl + right click orders it for any task force whose ships all carry guns, putting it on the bombard mission. It sails to the deep enough water beside it and shells it every daylight hour while it has shells and an enemy is there. Standing off it lies at 85% of its longest gun's range: only the guns that reach fire, less accurately; closing in (3,000 yards) every gun fires, but the shore answers. A gun's shells reach its range less the stand-off inland (a province is 10,000 yards deep), so they hit units and inland buildings for that share; ports, forts and shipyards are always in reach. Damage on land works like the army's shelling, a gun's power growing with its shell (a 3 in. gun as a field gun). Enemy field guns (6,500 yards) and forts (4 x 6 in. guns a level, 10,000 yards) fire back when the ships are within their range. On enemy land each hour's shells hit a building in reach (the daily report gives the damage). Aim is each ship's fire control, lookouts, systems and captain's skill. Its commander decides when to break off and sail for the nearest home port: out of shells always; an aggressive one fights on to 25 hull, a balanced one to 40, an opportunist to 50 (and leaves once the shore has hit it 3 times in a day), a defensive one to 60, keeping back 30% of the shells for a fight (balanced 10%, opportunist 20%). A ship with no hull left sinks. Own and allied ports refill a quarter of the shells a day.
- Surface combat (`navalCombat.py`), shown in the battle window (B, or click the red badge at sea):
  - Hunting: a surface task force of a nation at war sails, from port or sea, for the nearest enemy task force its side has spotted (ships or shore), going home first when a ship is under 30% coal. At sea with nothing to chase it patrols at 60% of its top speed: more coal, but its speed counts for sight. A player's order holds it until it arrives; the AI puts its free warships in surface task forces when at war with a navy.
  - A battle starts where a task force that wants one has spotted an enemy one: surface combat always, bombard, raiding and invasion when the commander likes the odds, cargo and troop forces never. Forces of either side coming into that water join. Rounds of 10 minutes, 6 an hour, for at most 8 hours; afterwards its forces can't be brought to battle for 6 hours.
  - Ships stand on a line in yards (sight: 16,000 by day, 9,000 at dusk, 4,000 at night; they meet at 55 to 95% of it). Each side's commander (the biggest task force's flagship captain) sets the intent hourly, engage, hold the range or break off, by the odds (fighting power: weight of fire against size and armour, by hull) and personality (aggressive fights at 0.5, balanced 0.8, defensive 1.2, opportunist 1.4, or 0.7 against cripples; a poor commander misjudges), and the range: a skilled one whose guns outrange the enemy's stands off outside their reach, an aggressive one closes to 2,500. A convoy or a side out of shells runs; a side whose enemy runs gives chase (a defensive commander lets them go). The player's signal overrides the commander.
  - Positioning (0 to 100 a side) drifts with the commanders' skill, crews and speed; running costs it. It multiplies every hit chance (x0.6 to x1.4).
  - Targets by the captain's personality: aggressive the biggest in reach, defensive the nearest, balanced the strongest, opportunist the most damaged. A gun fires its rounds a minute each round; a shell hits at 12% at point blank falling 85% to full range, times aim (fire control, lookouts, systems, captain), crew, positioning, the target's size and the light. Hits do the shell's damage (a quarter against belt it can't pierce), kill men and may hit the engines; torpedoes go in under 3,000 yards.
  - A ship's morale in battle is crew morale by hull, crew left and odds. Badly hit (under 40) with morale gone it may strike its colours rather than sink; an enemy within 1,500 yards takes it as a prize. Aggressive captains (opportunists against wrecks under 30) board ships under 50 hull: marines and a share of the crew against the defenders. A prize gets a prize crew and an officer from its captor and sails for the captor's port; its people are prisoners.
  - A captain takes their ship out when its hull falls under their limit (aggressive 25, balanced 40, opportunist 50, defensive 55), its morale under 30, its shells or engines fail, and it escapes out of sight to sail home alone. The player orders ships out in the battle window.
  - Captains may disobey (more likely with low loyalty): aggressive ones fight on when told to break off or withdraw; defensive ones hang back and opportunists run when told to engage. For the player's captains each refusal comes after the battle as an event offering a court-martial (an arrest; the verdict in the War window's Prisoners tab).
  - A sunk ship leaves survivors in the water for 36 hours (4% drown an hour): a ship there picks them up (own and neutral ones bring them home, enemy ones take them prisoner); the AI sends one within 4 provinces, the player is told. Officers left drown. A ship without a captain gets its first officer, or in a home port a new captain.
- Port size: a port's level is the level of its Port building (the naval ports' levels are set in the data's `port_levels`: Buenos Aires 3, Montevideo and Rio Grande 2, Bahia Blanca 1; a port with no Port building is a bare quay, level 0). It has 2 + 4 berths a level, and cargo is worked at 40 t an hour per level + 1 at a berth. A task force coming in docks and shuts its fires down if there are berths for all its ships; if not it lies at anchor (no repairs, coal and food at half the pace, cargo at 10 t an hour) and docks once berths are free.
- Cargo mission (`shipLogistics.py`, mixed into the logistics manager): cargo ships carry supply and ammo (10 points a ton, sharing the hold). An automatic cargo task force works for its nation's planner like a train, but only when no train can: a hub on the water that still needs supply gets it first from a free train that can reach an own port with spare and run on to the hub by rail; a cargo task force goes only when the trains are all busy, the rails don't reach, or more is needed than the free trains carry. It takes supply (and ammo the trains can't bring) from an own port with spare to a logistics hub on the water, loading and unloading at the port's pace; a source with nothing to load is given up after 48 hours. The player can leave theirs automatic or work it by hand in the port window (load supply, load ammo, unload; loading only in own ports, unloading in own or allied ones). Sailing it or working it by hand takes it off the planner. The AI puts its free cargo ships in cargo task forces. Ship orders show in the Logistics window's missions.
- Ports: own and allied ports repair (5 a day) and resupply docked ships, and a home port fills the crew back. A foreign port takes a 48-hour visit: in peace the task force is then asked to leave and sails home; a nation at war gets no repairs in a neutral port and, if still there after 48 hours, its ships are interned (laid up until its war ends). Enemy ports can't be entered.
- Sight, rolled every hour like the army's: (spotting + visibility) / 2 out of 100. A task force's spotting is 20, plus 10 per point of its best spotting gear (`spotEquipment`, 1 to 3), plus a quarter of its commander's naval skill, plus 3 per extra ship (up to 15), plus half its speed in knots while under way (a faster force sweeps more sea), less the size of the water it sails (nothing up to a small reach, 10 per doubling past it, up to 45 on the open ocean), plus 15 ashore from a port. A ship's visibility is its size (`size`, from `ship_size`): 5 per doubling of its displacement past 100 t plus a fifth of its keel length in metres (up to 50; a 400 t gunboat of 45 m is 19, a 6,840 t armored cruiser 50); a task force's is its biggest ship's plus 5 per extra ship. It rolls for other nations' units on the shores beside it (or in its port) and for other nations' task forces in its own province: ships meet only there. The other way round, land units on those shores roll to spot the task force: their own spotting (as against a neighbouring province, or their own when it lies in their port) less the size of the water, against its visibility. What it spotted stays spotted while both stay there. It lights its water and the shores beside it under the fog; enemy task forces at sea show only once our ships or our units ashore have spotted them, ships in a port to whoever sees the port.
- Coal and food: a steamer burns `FuelConsuption` tons an hour at top speed, less as the square of the speed it makes below that (`current_speed`, the task force's pace); idling at sea with banked fires it burns 15% of that an hour, raising steam 30%, laid up in port nothing; sailing ships (`issailboat`) burn none. Bunkers hold the normal load, not the most a ship can cram in. A task force won't leave without the coal for raising steam and the voyage, and stops where a ship runs dry, sailing or idling (out of coal: it can't sail on). Ordering a task force to the water it is on stops it there to idle. Food (`supply`) falls 3 a day at sea; at 0 the crew's morale falls 5 a day. Own and allied ports refuel half the bunkers a day and resupply; a foreign port in peace sells coal and food (no repairs), a neutral one at war nothing.
- On the map: an anchor marker per port with ships (the count; a red badge when foreign ships are in), click it for the port window (ships in port, form task forces, select or disband ours). Task forces at sea have their own marker; click to select (again for the next one there), right click water or a port to sail; a blue line shows the voyage and the arrival time. The side panel shows the task force, its commander and ships. Messages about our ships (foreign port, asked to leave, interned) pop up as notices.
- People with the job Navy (6) serve on ships and naval HQs, with naval ranks (Lieutenant to Admiral) in `navy_rank` and their title. Each ship has a captain (rank by crew size) and officers like a unit's, 1 + one per 40 crew (up to 8); each naval HQ an admiral (rank by its ships) and 2 staff. At the start they come from adults the army hasn't posted: home ports first, then other ports, then the rest of the country (Brazil's ships take men from Rio Grande do Sul too), the most senior (age and naval skill) for captains and admirals. Naval officers are listed in the Navy window's Officers tab, not the HQ window's.
- Naval skill: everyone has `skill_navy` (0-100), from birth (officers 15 to 95, rolled on their own seed, so a good general need not be a good admiral). Naval cadets learn it at the academy: every month 1 point, or 2 in half the months, and a political point in 40% of them. It is what the navy uses wherever a captain or commander's skill counts (aim, sight, positioning, judging the odds).
- Who commands the navy (`navyCommand.py`): its chief is the admiral of the nation's biggest naval HQ (Uruguay's Comandancia General de Marina). The Colorados have a small navy faction, the Marina (`"navy": true` in `politics.json`): at the start 70% of the party's naval officers join it, the chief always, and the chief leads it; nobody outside the navy is ever put in it.
  - The player commands their nation's ships only while the chief is of the player's faction or their faction holds the Navy ministry; the minister may put a new chief at the head of the chief HQ, but ousting a Marina chief angers the Marina ("Meddled in the navy"). Otherwise the navy runs itself like another nation's AI (cargo and surface task forces, hunting, shore bombardment) and still fights the player's war; the player can't form, sail or signal its ships, and sees why in the port, battle and Navy windows.
  - The AI shells the shore: at war with an enemy that has no ships to fight, its free gun ships in home ports form a bombard task force against the enemy troops (100 men or more) it can reach within 14 water steps, and a bombard force back home with 60% of its shells goes out again.
  - Officers tab (Navy window, N): the officers by naval rank with posting, faction, age, naval skill and opinion; a card with talk, approach, convert and recruit, naval promotion (5 IP x the new rank + 1), and appointment as captain of a ship in port or admiral of a naval HQ (1 AP; the officers swap posts, or the old holder goes ashore). While the navy isn't ours an appointment costs 60 IP more, a promotion four times as much, and every Marina officer thinks 15 less of the player ("Meddled in the navy", a year). Promoting one of your faction to Commodore and putting them at the head of the chief HQ (or recruiting the chief) gives you the navy.
  - Naval academy: at the start, and each month for those turning 14, 30% of the young officer class (type 1) living in a navy's ports become naval cadets (job Navy, no naval rank, listed last in the Officers tab; the army's academy leaves them alone). At 18 they are commissioned Lieutenants and wait ashore, first in line for a post. "Commission a civilian..." in the Officers tab makes a jobless adult a naval Lieutenant (20 IP, four times that while the navy isn't ours; the naval officers think 15 less of them).
  - Each naval HQ stands on the map as an HQ unit (50 men) under the Main HQ, led by its admiral with its staff as officers, and a guard of 150 armed marines (infantry, led by a naval officer) under it. The HQ moves with the unit; its leader and officers follow the admiral and staff, and a guard that lost its commander gets a new one. The army can't appoint or relieve their commanders, the war AI's field army leaves the guard at its post, and they carry the NAVY ribbon while the navy isn't ours. The Officers tab's Naval HQs box gives each HQ's admiral, ships and staff. Only our own navy's officers are listed, as the People window lists only our nation.
  - Naval brigades: a ship in one of its own ports, out of any task force, can land its crew (port window: tick it, Land crews) if the province holds rifles or shotguns for every man. The men form an infantry unit led by the captain (still the ship's captain), the rifles go with them, the crew aboard drops to 0 and the ship can't sail. Re-embark in the ship's port brings the men (up to its crew) and the rifles back; a lost brigade leaves the ship without a crew. A brigade stands under its ship's naval HQ unit, its officers the ship's. An AI-run navy lands a crew only when the ship is too badly damaged (hull under 30) or a steamer has no coal (at sea, on an own shore beside it with the rifles); the player decides for their own. The player commands a brigade only while commanding the navy (`player_commands`); otherwise the war AI does, and its counter carries a blue NAVY ribbon in the top-right corner.
  - In a rising ships go over only if the chief's loyalty is under 35 and the chief sides with the rising (a ship raising steam in harbour for no reason would be noticed, so nobody tries without the chief's cover). Then each ship whose captain also sides with it goes over and slips out to sea; the chief leaves the HQ. A captain who sides with the rising without the chief's backing mutinies instead: the crew goes ashore with what rifles there are as "{ship} Mutineers" for the rebels, and the ship stays. The ship's admiral (unless they side with the rising too) puts a new captain aboard, the most senior loyal officer or a man from ashore, and the ship is "recruiting new crew": in a home port it signs on 5% of its crew a day (half the pace of making a crew up) and can sail once it has its minimum crew.
- Debug console `SHIPS [nation]`: task forces, ships and the navy log.
- Later: what the other missions do (carrying troops, landings, raiding), building ships to designs at shipyards, blockades, task forces under naval HQs and their admirals, other navies' factions, a rebel navy's own HQ and ports.

### Save and load

Built in `savegame.py`, with Save and Load buttons beside the window tabs (`saveMenu.py`), F5 to quicksave and F9 to quickload. Save asks for a name (it suggests the nation and date; a name in use asks before overwriting); Load lists every save with its nation and game date.

- Saves are `.gbs` files ("Gunboat Save") in `Documents/Gunboat Diplomacy/Saves` (Windows' real Documents folder, OneDrive included; `GBD_SAVE_DIR` overrides it, and the tests set it to a temp folder). Autosaves go in its `AutoSave` folder: one each game month, the last 3 kept.
- A `.gbs` is `GBS\0`, a short JSON header (date, nation, when saved) for the Load list, then the save as gzipped JSON with a `save_version`.

- Every simulation class inherits `Saveable`: everything in `vars(obj)` is saved except what its `NOT_SAVED = {"field": "reason"}` lists. Shared objects (units, people, trains, provinces, nations, wars, battles, the managers) are saved once and named by kind and id elsewhere.
- Something that can't be saved (a lock, a lambda, a pygame surface) makes the save fail with the path to it, so nothing is lost quietly. A list or object reachable from two places fails the tests (strict), but a player's save writes it as two copies and prints `[save] warning: ...`, so the player can always save. Fix a warning by copying the value where it is stored twice, making it an entity, or listing one place in NOT_SAVED and rebuilding it in `after_load`.
- A save names its classes by module; the loader imports the game's modules it needs (`savegame.GAME_MODULES`), since some (warAI) are only imported once used. `tests/data/autosave_1904-09-01.gbs` is a real autosave the tests load and play on.
- Static data (map polygons, CSV and JSON catalogs) isn't saved: a load swaps the state into the running game, which keeps its own. A failed load leaves the game as it was.
- The `random` state is saved, so a loaded game plays on exactly as the original would (tested in `tests/test_save_load.py`). Code must not let the order of a set decide anything: iterate it sorted.

### Building the .exe

- `GBD_Python_project/GunboatDiplomacy.spec` (PyInstaller) makes `dist/GunboatDiplomacy/`: the program plus `_internal/` with Python, `QgizFiles` and `Art`. Run `pyinstaller --noconfirm GunboatDiplomacy.spec` from `GBD_Python_project/`; PyInstaller builds for the system it runs on, so a Windows .exe is built on Windows.
- The GitHub Actions workflow `.github/workflows/windows-build.yml` does that on a Windows machine at every push touching the game, runs the tests on Windows, and uploads `GunboatDiplomacy-windows.zip` (Actions tab -> the run -> Artifacts).
- Modules find their files through `gamePaths.py` (`PROJECT_DIR`, `DATA_DIR`, `ART_DIR`, `WRITE_DIR`), never from their own `__file__`, which points elsewhere in a build.
- `GunboatDiplomacy --check` (or `python __main__.py --check`) plays the built game headless and tests save and load inside it, saving to a temp folder. A crash in the built game is written to `crash_log.txt` next to the .exe. Test builds keep the console window.

### Map feedback

- People's names (side panel, HQ, War prisoners, Navy task forces and officers, naval battles) are links in gold: a click opens them in the People window. Anyone can be looked at that way, but character actions (talk, approach, convert, recruit) work only on our own country's people (a state counts with its nation). A list coloured by faction keeps its colours and underlines the name under the mouse.
- Unit filters (buttons left of the map modes): Hide militia, Hide others (units the player doesn't command: foreign ones, and the navy's while it isn't theirs) and Hide all units. Hidden units aren't drawn or clickable (clicking through a stack skips them too), and their routes aren't shown.
- Player units on the move show their route, the progress of the current step and the arrival estimate (selected unit).
- Battles show a badge with their phase (Searching, Marching in, Closing in, Shelling, Fighting) and arrows from approaching units.

### Government _(proposed for the demo)_

- Gives a monthly budget and sets goals.
- Raises crises through events.
- Keeps a confidence score in you.
- You can spend confidence to ask for funding, mobilization or a commander's replacement.

### Winning and losing _(proposed)_

Win by meeting the government's war goal by a set date. Lose if confidence runs out and you're dismissed.

## Look
the ui and map should look like a hearts of iron 3 game, not that different then it currently is... 

## Plan

|   |   |   |
|---|---|---|
|When|Work|Done when|
|December|Exit error, tests, simulation in the main loop, first .exe (built), logistics orders|You can move and supply an army without crashes|
|Early January|Simple combat, commanders|A war can be fought|
|Late January|Government and events, river supply, simple AI, save/load|A full game can be won or lost|
|February|Playtesting, balance, bugs|Someone else can play it without help|

If time runs short, cut river boats first, then the number of events _(proposed)_.

## Known issues from the code review

- `__main__.py` calls `game.draw()`, which doesn't exist.
- The simulation thread shares data with drawing without full locking.
- Combat (combat.py) is a first pass. Ammo moves by train and column to units short of it, and trains stock a logistics hub up to its ammo target.
- Manual assignments reject non-automatic trains.
- Two tests fail on an outdated fake army.
- Check that supply use during every hour of rest is intended.
- The Falklands are not on the map: the repo's `provinces.geojson` (and its history) ends near 40°S. The QGIS project reads the layer from `C:/Users/jpmli/Documents/GBD_MapData.shp`, so they may be in that local copy.
- Save/load: a save names its classes by module, so renaming a saved class or attribute breaks older saves; bump `SAVE_VERSION` when that happens (there is no migration yet). Camera, open windows and selection are not saved. There is no main menu yet, so a save can only be loaded into a running game (F9 or Load).






