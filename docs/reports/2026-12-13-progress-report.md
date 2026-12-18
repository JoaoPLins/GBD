# Gunboat Diplomacy progress report, 13 December

13 December 2026

## Summary

Sunday built the whole navy, and river supply now works. Cargo ships run inside the existing logistics order system, after the trains have taken what they can. That was the demo's reason for boats. PR #13 was merged into `CLA-RS-VFD-DEV` just after midnight. All 520 tests pass, and the Windows build passes on GitHub.

Most of the day, though, went to naval systems the design lists as later work: surface combat at sea, shore bombardment, landings, mutinies, a ship designer and a naval academy. I estimate the demo systems are about 75% built, up from 70%. Getting to a game someone else can play is still about 50%, because each new system adds balance work.

Over the four days from 10 to 13 December, the code grew from about 14,900 to 30,000 lines and the tests from 161 to 520. Combat, the war AI, diplomacy, save/load, the .exe and the navy were all built. The project is about 3 weeks ahead of the plan. From here on, the work should go to the systems the demo still lacks and to playing, not to new systems.

## Work on 13 December

The day had 18 commits, three of them yours, plus two merges. About 8,500 lines were added, and the work ran from 13:21 to 00:21 Brasília time. Everything is now in `CLA-RS-VFD-DEV`. Newest first:

| Time | Commit | What it adds |
| --- | --- | --- |
| 00:21 | PR #13 | Incursions, war AI, surrenders and the navy merged into `CLA-RS-VFD-DEV`. |
| 23:26 | `4093382` | Trains go before ships for supply to hubs on the water. |
| 23:07–23:13 | 2 commits | Naval HQ units with guards, more ship officers, AI landings, mutinies and merchant shipping. After a mutiny, the admiral appoints a new captain and the ship recruits a crew. |
| 22:31 | `03f176a` | Naval academy, naval HQs on the map, ship crews landed as naval brigades. |
| 22:13 | `1b5f331` | Naval skill, the Marina faction, navy command, and an Officers tab in the Navy window. |
| 21:22 | `07b0b17` | Surface combat at sea. Fire control and commanders in shore bombardment. |
| 20:16–20:36 | 2 commits | Ship designs with main, secondary and tertiary guns. Shore bombardment on a right click; ships head home when out of shells. |
| 19:33 | `3b2c8a3` | **River supply:** cargo task forces work in the logistics order system like trains. Port levels, berths and anchoring set how fast ships load. |
| 17:18–17:38 | 2 commits | Restores the navy work that the 17:15 merge dropped. Ships idle at sea burn coal, and bunkers are smaller. |
| 17:15 | merge | Your merge of the branch into your navy edits kept the older side of every file and undid the afternoon's work. Fixed by 17:18. |
| 14:23–14:44 | 3 commits | Ships spot by rolls. Coal, speed and food at sea. Ships are seen by their size, and units on the shore can spot task forces. |
| 13:36 | `ab56c88` | Task forces, ports, troop and cargo ships, and what ships can see. |
| 13:21–14:14 | 3 commits | Your own edits to `navy.py`. |

## Review of the day's code

**What works well**

- **River supply is built the right way.** Cargo orders in `shipLogistics.py` use the same keys as train orders, including `created_by`. Automatic task forces work for the nation's planner, and the player takes a ship off the planner by giving it an order. That matches the design's one order system for trains and boats.
- **Draft, coal and port size all matter.** Ships can't enter shallow water, they burn coal even when idle, and a big port with berths loads far faster than an anchorage. Distance and supply decide naval logistics too.
- **The merge accident was caught and fixed within minutes.** The restore commit says exactly what was lost and what was kept.
- **Tests keep up.** 520 pass, and the Windows build is checked on every push.

**What to watch**

- **The biggest jump in scope so far.** About 6,000 of the day's lines are naval systems that `CLAUDE.md` lists as later: surface combat, bombardment, landings, mutinies, the ship designer, the naval academy, the Marina faction and merchant shipping. Each one needs balancing before February.
- **Merging with your own edits.** The 17:15 merge combined your navy edits with a branch that had moved on, and kept the older side. Pull the branch before editing, or edit on a separate branch, so a merge can't pick the old side of every file.
- **The test suite is slowing down.** It took 35 seconds on Friday and 2 minutes 51 seconds now. Consider marking the slow scenario tests so a quick run takes under a minute.
- **Navy files are large.** `navy.py`, `navalCombat.py` and `navyCommand.py` are each over 1,000 lines. The project now has 49 modules and about 30,000 lines.
- **Still open from earlier:** the empty `combat()` and `activeCombat()` stubs in `simulation.py`, and the "cut river boats first" line in `CLAUDE.md`.

## Progress against the demo scope

Eight of the thirteen demo systems are mostly built, three are partly built, and two haven't started. Rivers and boats moved from partly to mostly built. My estimate is about 75% of the demo systems built, and about 50% of the way to a game someone else can play without help.

| Demo system | Status | Change on 13 December |
| --- | --- | --- |
| Rivers and boats | Mostly built (well beyond scope) | River supply through cargo task forces, ports, berths, coal. Also naval combat, bombardment, landings and mutinies, which are later work. |
| Logistics (auto and manual orders) | Mostly built | Ships join the order system. Trains go first to hubs on the water. |
| Time and movement | Mostly built | Ships sail at their speed, with coal and food at sea. |
| Map and UI | Mostly built | Naval HQs on the map, Port, Navy and naval battle windows, ship designer. |
| Combat | Mostly built (first version) | Naval brigades fight on land. Ships bombard the shore. |
| Simple war AI | Mostly built | AI landings and hunting at sea. |
| Foreign powers | Mostly built (beyond scope) | Merchant shipping. |
| Save/load and .exe | Mostly built | Ships and task forces are saved. A main menu is still needed. |
| Commanders | Partly built | Navy officers, naval skill, mutinies. Stalling and refusal of orders on land still aren't built. |
| Procurement and stockpile | Partly built | No change. |
| Government (budget, goals, confidence) | Partly built | No change. |
| Winning and losing | Not started | No change. |
| Main menu | Not started | No change. |

## Next steps

The navy should stop growing here. The next work goes to the four systems the demo still lacks: commander stalling and refusal, the government, winning and losing, and a main menu. About 3 to 4 weeks of building remain, then 4 to 5 weeks of playtesting and balance before February.

**Next session, in order**

1. Play a war that uses river supply: Brazil or Argentina supplying along the Uruguay river or the Lagoa dos Patos. Note what breaks.
2. Commander stalling and refusal on land. Loyal commanders act on time, doubtful ones stall, disloyal ones may refuse, and each sends a message with a reason. Reuse the internment refusal roll.
3. Main menu with New game and Load, so testers can start without the debug console.
4. Small cleanups: delete the empty combat stubs, update the "cut river boats first" line in `CLAUDE.md`, and mark the slow tests.

**Plan to February**

| When | Work | Estimate |
| --- | --- | --- |
| 14–20 December | River supply play session, commander stalling and refusal, main menu, cleanups. Merge PRs #9 and #5. | 1 week |
| 21 December to early January | Connect procurement to the budget. Government budget, war goals and confidence, built on the existing morale and party opinion. | 1.5 weeks |
| Mid January | Win and lose conditions, end-of-game screen, a few crisis events. | 1 week |
| Late January to February | Playtesting, balance (land and naval), bugs, a short how-to-play guide, outside testers, final .exe. | 4–5 weeks |
