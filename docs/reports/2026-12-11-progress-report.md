# Gunboat Diplomacy progress report, 11 December

11 December 2026

## Summary

11 December had three work sessions, 26 commits and about 12,000 added lines. PRs #10 (combat) and #11 (diplomacy) were merged into `CLA-RS-VFD-DEV`, and all 335 tests pass there. That's up from 161 at the start of the day.

The demo now has combat, a war AI and a way for wars to end through peace talks. A war can be fought in code, which was the early-January goal. It has had two short test runs during development, but no full war has been played through yet. I estimate the demo is about 65% built. The pieces still missing are commander stalling and refusal, the government's budget, goals and confidence, winning and losing, save/load and the first .exe.

## Work on 11 December

The afternoon and most of the evening went to systems in demo scope: combat, ammo logistics and the war AI. Diplomacy, national morale, prisoners and incursions go beyond the demo's "a few scripted events". Times below are Brasília time, newest first.

| Time | Commit | What it adds |
| --- | --- | --- |
| 22:49 | PR #11 | Diplomacy branch merged into `CLA-RS-VFD-DEV`. |
| 22:46 | `2efb154` | Demobilize button on HQs: units march home and stand down. |
| 22:38 | `5a9d758` | Brazil no longer commands Rio Grande do Sul's units. |
| 22:36 | `c1f5737` | Only the player's own units can be box-selected or given orders. |
| 22:09 | `a57ce97` | Incursions: neutral hosts intern foreign troops on their land or drive them out. |
| 21:30 | `50903fe` | Attackers hold off instead of giving up an attack. Hunger and bombardment. The AI no longer moves the player's units. |
| 20:46 | `5213553` | War AI: a main body, garrisons and raids. A goal of friendly borders. Rebel volunteers. |
| 20:03 | `f453538` | War AI. Speeches weaken with war weariness. Feedback on routes and battles. |
| 18:45 | `04e386c` | Diplomacy log, counter-offers, arms from foreign backers, prisoners and court-martial. |
| 18:26 | `8a7ca30` | National morale, speeches and peace made by the AI. The government holds diplomacy. |
| 18:00 | `dbc4ba6` | Diplomacy: major and small nations, an influence index, intervention and peace talks. |
| 17:00 | `505ac0f` | Debug console, opened with the ' key. Commands: DEBUG, TAG, FOG, REV, LOG, EYE, ACT. |
| 16:38 | `bdb9cfb` | Combat fixes: steadier units, ammo carried by trains and columns, trains can be captured. |
| 16:27 | PR #10 | Combat branch merged into `CLA-RS-VFD-DEV`. |
| 12:35–15:19 | 5 commits | First version of combat: hourly land battles, the commander decision turn, retreat, capture, surrender, guerrillas, shelled buildings, the battle panel and the War window. |
| 00:11–02:23 | 9 commits | Ranks and the rank pyramid, commissions, the HQ window, NPC commanders and guards, births and deaths, agitators and riots, and trains loading for hubs. (One of the 9 is your "ops forgot this".) |

**Review of the day's code**

- The first combat version covers everything the draft proposed: strength, supply, terrain, commander skill and personality, and randomness.
- Ammo now moves by train and column, but only to units already short of it. Units can't stock ammo ahead of a fight yet. The known-issues list in `CLAUDE.md` says the same.
- The old empty `combat()` and `activeCombat()` functions are still in `simulation.py`. They should be deleted.
- The game now has 35 modules and about 21,100 lines of Python. Six modules are new tonight: `diplomacy.py`, `warAI.py`, `incursions.py`, `prisoners.py`, `morale.py` and `debugConsole.py`.
- The debug console helps playtesting: it can turn off the fog of war, switch which nation you play and show the log.
- None of the battle, diplomacy or war AI numbers have been balanced in a full game yet.

## Work from 10 December to early 11 December

The work covered seven areas, from 10 December 11:00 to 11 December 02:23 (Brasília time). Three PRs merged into `CLA-RS-VFD-` (#6, #7, #8). Two PRs are still open: #9 (DEV into `CLA-RS-VFD-`, 21 commits ahead) and #5 (`CLA-RS-VFD-` into `main`). `main` hasn't changed since March.

| Area | In demo scope? | What was built |
| --- | --- | --- |
| Fixes from the code review | Yes | Exit crash (`game.draw()`) removed. Ticks and UI frames lock against each other. Test imports and the outdated fakes fixed. Python cache files untracked. |
| Logistics | Yes | Player orders can use trains the AI doesn't control. One daily meal per unit, set by its status. Logistics works for AI nations. Logistics companies haul to the neediest units. Train statuses and an automatic switch. Trains fill hub targets with full loads. Supply columns serve a single unit. Logistics window with supply priorities. |
| UI and map | Yes | Grand-strategy look: paper map, wargame counters, steel panels. Map modes, province 136 drawn as sea, trains on their own rails. Smaller hub marker. A unit creation window replaces the Create Unit buttons. |
| Equipment and industry | Partly (procurement and stockpile) | Equipment catalog and starting stock from CSV, stored in province buildings and units. Industry window with a military production mix. |
| Politics | No (later) | Parties, balance of power, opinions, civil war. Ongoing actions, lobbying, NPC politics, events. Action and influence points in the HUD. Agitators and riots, politicians who calm things. |
| People | No (later) | People window, factions, names, women, births and deaths, stats based on knowledge, unaligned people. |
| Army structure and commanders | Partly | OOB window, ranks table and rank pyramid, commissions, officers promoted from the ranks, HQ window, NPC HQ commanders, guards, Home Army HQ. Units show the rank they need. No minors in command. Influence costs to dismiss commanders. |

## Progress against the demo scope

Six of the twelve demo systems are mostly built and three are partly built. Winning and losing, rivers, and save/load with the .exe haven't started. The plan's goals for December ("move and supply an army") and early January ("a war can be fought") are both supported by the code, but neither has been confirmed in a full play session.

| Demo system | Status | Notes |
| --- | --- | --- |
| Time and movement | Mostly built | Mobilization, the march and rest cycle, and province-by-province routes work. Route feedback was added tonight, and HQs can demobilize their units. |
| Logistics (auto and manual orders) | Mostly built | One order system, with player and AI as authors, and a priorities window. Ammo moves by train and column, and supply avoids enemy land. Standing routes are later work. |
| Map and UI | Mostly built | Grand-strategy look, battle panel, War and Diplomacy windows, and a debug console. Only the player's own units can be selected. The 1920x1080 Trello card is still in progress. |
| Combat | Mostly built (first version) | Hourly land battles, retreat, capture, surrender, hunger and bombardment. Merged in PR #10. Tried in two short test runs, not balanced yet. |
| Simple war AI | Mostly built | Main body, garrisons and raids, a goal of friendly borders, and peace made by the AI. Not played yet. |
| Foreign powers | Mostly built (beyond scope) | The demo asked for a few scripted events. Instead there's diplomacy, intervention, arms from backers and incursions. |
| Procurement and stockpile | Partly built | An equipment catalog, stock in buildings and an industry window exist. Buying with the government's budget isn't connected. |
| Commanders | Partly built | Ranks, HQs, battle stances, retreats, prisoners and court-martial. Stalling and refusal of orders, with a message giving the reason, aren't built. |
| Government (budget, goals, confidence) | Partly built | The government holds diplomacy and peace talks, and national morale exists. The monthly budget, war goals and the confidence score aren't built. |
| Winning and losing | Not started | Wars can end in peace talks, but there's no player win condition or dismissal. |
| Rivers and boats | Not started | Next after save/load. Brazil and Argentina both depend on river supply. |
| Save/load and .exe | Not started | There's no save code and no build script. This gets harder with each new module. |

The Trello board predates the 9 December draft, so most of today's work has no card. "POI" (characters) and "player oriented actions" are now largely covered by people and politics. Those cards can move to Testing.

## Project health

The code is well tested, but it is growing much faster than it is being played. It has about 21,100 lines of Python in 35 modules, and 335 tests pass in 35 seconds on `CLA-RS-VFD-DEV`.

**Strengths**

- Five of the six known issues from the code review are fixed: the exit crash, locking, manual trains, the failing tests and supply use during rest (now one daily meal). Only the empty combat functions remain.
- Tests cover logistics, supply, equipment, politics, people, HQs and events.
- Data is in CSV files (equipment, starting stock), so balancing won't need code changes.

**Risks**

- **Scope drift.** Out-of-scope systems got as much time today as the demo did: politics, factions, births and deaths, agitators, full diplomacy, prisoners and incursions. Each adds balance and bug work for February.
- **Little has been played.** About 13,000 lines went in over two days, and they were checked mostly by unit tests and two short test runs. Combat, the war AI and diplomacy now interact, so a full war is the test that matters.
- **Save/load gets harder each day.** Every new module adds state that will need saving. The sooner save/load is built, the less there is to cover.
- **Big files.** `simulation.py` is the largest file, and it grew again tonight by about 430 lines.
- **Branch backlog.** `CLA-RS-VFD-DEV` is 40 commits ahead of `CLA-RS-VFD-`, PR #9 is still open, and `main` is nine months old.
- **Setup.** `shapely` must be installed before the tests run, and `pyproject.toml` still has TODOs for dependencies. Packaging the .exe will need this sorted out.

## Remaining work to the February demo

About 5 to 7 weeks of focused work remain, and roughly ten weeks are left. The project is about two weeks ahead of the plan. Spend that lead on playing and save/load, not on new systems.

| When | Work | Estimate |
| --- | --- | --- |
| Next | A full test war while building save/load: a `to_save()` / `from_save()` pair on each class, and a round-trip test for each system. | 3–4 days |
| Rest of December | River boats: water types, ship draft, river supply with one or two ship types, with save/load from the start. Needed for Brazil and Argentina. Merge PRs #9 and #5, delete the old combat stubs, first .exe. | 2 weeks |
| Early January | Commander stalling and refusal, with messages that give the reason. Connect procurement to the budget. | 1.5 weeks |
| Late January | Government budget, war goals and confidence, built on the existing morale and diplomacy. Win and lose conditions. | 1.5 weeks |
| February | Playtesting, balance, bugs, and a short how-to-play guide for outside testers. | 3 weeks |

If time runs short, cut the number of events and the depth of the government first. Boats stay in.

Recommendations:

1. Play one full war before adding any new system.
2. Build save/load next, while the amount of state is still manageable.
3. Base government confidence on the national morale and party opinion that already exist, rather than building a new system.
4. Update Trello: add cards for combat, diplomacy, war AI, government, save/load and the .exe, and move finished cards to Testing.
