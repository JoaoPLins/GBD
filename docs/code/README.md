# Code reference

One file per source module in `GBD_Python_project/GBD_Python/` (and `QgizFiles/CreatePrvSheets.py`). Each one says what every function does and what every value means. `__init__.py` is empty. `depreciated_stuff/` (an old `simulation.py`) isn't loaded by the game and isn't covered.

## How each file is laid out

- `# module.py` and an overview: what the module is for and who calls it.
- The data files it reads, when it has any.
- `## Values`: every module constant (and the important class constants) with its value and meaning.
- `## Functions`: the module's own functions.
- One section per class, with a table of its attributes and a list of its methods in the form ``- **`name(args)`**: what it does``.
- A mixin says what it is mixed into and what `self` is there. Most are mixed into `simulation.Simulation`, so `self` is the simulation.

Where the code and its docstrings or comments disagree, the doc says what the code does and notes the difference.

## Index

**Start, paths and build**
- [__main__](__main__.md): the entry point and its flags.
- [game](game.md): the `Game` object, input and the main loop.
- [startMenu](startMenu.md): the start screen.
- [screenMode](screenMode.md): the display mode.
- [gamePaths](gamePaths.md): where files are.
- [buildCheck](buildCheck.md): `--check`.
- [savegame](savegame.md): saves and loads.
- [saveMenu](saveMenu.md): the Save and Load dialogs.
- [debugConsole](debugConsole.md): the debug console and its commands.

**Simulation core**
- [simulation](simulation.md): the hourly loop, movement, supply, the order of battle, officers, commanders, risings, and the logistics manager.
- [units](units.md): units, trains and armies.
- [unitSpeed](unitSpeed.md): speed by arm.
- [provinces](provinces.md): provinces and buildings.
- [gameMap](gameMap.md): the map and rails.
- [nations](nations.md): nations.
- [people](people.md): people.
- [lifecycle](lifecycle.md): births and deaths.
- [ranks](ranks.md): army ranks.
- [guards](guards.md): starting militia.
- [startingOOB](startingOOB.md): starting orders of battle.
- [equipment](equipment.md): weapon types and stocks.

**Logistics**
- [equipmentLogistics](equipmentLogistics.md): weapons by train, column and ship.
- [shipLogistics](shipLogistics.md): cargo task forces.
- [logisticsWindow](logisticsWindow.md): the Logistics window.
- [industryWindow](industryWindow.md): production.

**Land war**
- [combat](combat.md): battles, bombardment and arms.
- [morale](morale.md): morale.
- [warAI](warAI.md): the war AI.
- [ai](ai.md): nation AIs.
- [aiDemobilize](aiDemobilize.md): standing down after a war.
- [troopMoves](troopMoves.md): split, merge and moves by sea.
- [incursions](incursions.md): incursions onto neutral land.
- [prisoners](prisoners.md): prisoners.
- [warGoals](warGoals.md): war goals and confidence.

**Commanders and coups**
- [commandRights](commandRights.md): who commands what.
- [commanderSchemes](commanderSchemes.md): stalling, refusing and provocations.
- [commanderInitiative](commanderInitiative.md): commanders acting on their own.
- [commanderGraft](commanderGraft.md): graft.
- [coups](coups.md): the player's coup.
- [coupStrike](coupStrike.md): coup points.
- [junta](junta.md): coup governments.
- [aiCoups](aiCoups.md): the officers' own coups.

**Politics and diplomacy**
- [politics](politics.md): parties, factions and opinions.
- [government](government.md): houses, the bar and the cabinet.
- [elections](elections.md): presidents and campaigners.
- [events](events.md): events.
- [diplomacy](diplomacy.md): wars and peace.
- [treaties](treaties.md): regard, pacts and claims.
- [regimes](regimes.md): regime change.

**Brazil's states as fiefs**
- [statePolitics](statePolitics.md): families, fiefs and lieges.
- [borderWar](borderWar.md): the war across the border.
- [fiefRivalry](fiefRivalry.md): feuds and vassals.
- [stateCrisis](stateCrisis.md): tension, risings, the coup and the succession.
- [stateNavy](stateNavy.md): ships for a family.

**Navy**
- [navy](navy.md): ships, task forces and ports.
- [shipDesign](shipDesign.md): designs.
- [navalCombat](navalCombat.md): surface battles.
- [navalBombard](navalBombard.md): shore bombardment.
- [navyCommand](navyCommand.md): who commands the navy.

**Economy**
- [economy](economy.md): money, owners, trade and buying abroad.

**Drawing and windows**
- [gameGraphics](gameGraphics.md): the map, counters, side panel and top strip.
- [uiTheme](uiTheme.md): colours and widgets.
- [messageBar](messageBar.md): the message bar.
- [eventWindow](eventWindow.md): event popups.
- [battlePanel](battlePanel.md): the land battle panel.
- [hqWindow](hqWindow.md): the HQ window and the Coup tab.
- [unitCreationWindow](unitCreationWindow.md): raising units.
- [peopleWindow](peopleWindow.md): the People window.
- [politicsWindow](politicsWindow.md): the Politics window.
- [warWindow](warWindow.md): the War window.
- [diplomacyWindow](diplomacyWindow.md): the Diplomacy window.
- [economyWindow](economyWindow.md): the Economy window.
- [juntaWindow](juntaWindow.md): the Junta window.
- [stateWindow](stateWindow.md): the State window.
- [portWindow](portWindow.md): the port window.
- [shipDesigner](shipDesigner.md): the Navy window.
- [navyTaskForces](navyTaskForces.md): its Task forces tab.
- [navyOfficers](navyOfficers.md): its Officers tab.
- [navalBattleWindow](navalBattleWindow.md): the naval battle window.

**Map data tool**
- [CreatePrvSheets](CreatePrvSheets.md): the province neighbour sheets.

## Glossary of codes

**Unit type** (`unit.type`):

| Code | Type |
| --- | --- |
| 1 | infantry |
| 2 | cavalry |
| 3 | artillery |
| 4 | supply column (logistics unit) |
| 5 | HQ |
| 6 | militia |
| 7 | engineers |
| 8 | mountaineers (art key only) |

**Unit status** (`unit.status`):

| Code | Status |
| --- | --- |
| 0 | Reserve. Messages call it "quartered"; it takes 72 h to mobilize. |
| 1 | Deployed: ready, leaves at once. |
| 2 | Quartered (in an army base or fort). |
| 3 | Moving |
| 4 | Resting on the march |
| 5 | Defending |
| 6 | Improving defenses |
| 7 | Securing the province |
| 8 | Broken (the side panel says "Disorganized") |
| 9 | Guerrilla |
| 10 | Attacking |
| 11 | Mobilizing |
| 12 | Strategic redeployment |
| 13 | Forming up |
| 14 | Training |
| 15 | Logistics work |
| 17 | Bombarding |
| 18 | At sea |

Any status other than 0, 1 and 3 takes 12 h to set off.

**Train status:** 0 Idle, 1 Moving, 2 Stopped, 3 Loading, 4 Unloading, 5 Maintenance, 6 Damaged, 7 Disabled, 8 Loading or unloading troops.

**Ship status:** 0 Docked, 1 At sea, 2 Raising steam, 3 Sailing, 4 Interned, 5 Anchored, 6 Abroad (off the map).

**Building type** (`building.building_type`):

| Code | Building |
| --- | --- |
| 1 | port |
| 2 | shipyard |
| 3 | civil industry |
| 4 | estancia |
| 5 | army base |
| 6 | airbase |
| 7 | military industry |
| 8 | fuel |
| 9 | fort |
| 10 | warehouse |
| 11 | city centre |
| 12 | mine |

**Person:**

- Type (`person.type`): 0 spy, 1 army officer class, 2 engineer, 3 politician, 4 agitator, 5 notable.
- Job (`person.job`): 0 none, 1 Army, 2 Engineer, 3 Politician, 4 Revolutionary, 5 Nepo, 6 Navy.
- Personality (`person.Personality`): 0 the player, 1 aggressive, 2 defensive, 3 balanced, 4 opportunist.
- The player is always person 1.

**Nations:** a state (Rio Grande do Sul, Corrientes, Entre Ríos) has its country as `parent`, and the "root" tag is the top nation. A rebel nation has `rebel_of` and `party_id`. `offmap` nations are foreign powers beyond the map.

**Spellings kept from the code:** `suply` (supply), `moviment` (movement), `controler` (in map dicts; `controller` on `Province`), `charcter_id` (a building's commander), `spoted` (spotted), `Autonumous_logi`.
