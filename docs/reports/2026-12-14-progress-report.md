# Gunboat Diplomacy progress report, 14 December

14 December 2026

## Summary

Monday gave the game an economy, and with it the army's money. The government now hands the army a share of each month's revenue, set by its finance ministry. The army pays its soldiers from it, buys from industry and orders foreign weapons, and when the money runs out it requisitions instead. That covers the demo's "budget" and most of "procurement". Weapons now travel by train and ship to the units that need them. The work is on `CLA-RS-VFD-DEV-FIXANDPOLITICS`, not yet merged into `CLA-RS-VFD-DEV`, and all 610 tests pass there.

Several fixes look like they came from play: units raised without weapons, Buenos Aires's cruisers stuck in port, allies who never tired of war. A large part of the day, though, went to systems beyond the demo: a two-house legislature, a cabinet, alliances, claims and wars for regime change. I estimate the demo systems are about 80% built, up from 75%, and the game is about 55% of the way to being playable by someone else.

Two things need attention before more work: PRs #14 and #16 target `main` instead of `CLA-RS-VFD-DEV`, and the test suite now takes 4 minutes.

## Work on 14 December

The day had 24 commits and two merges, about 9,000 added lines, from 14:11 to 00:26 Brasília time. A UI branch (PR #15) and an economy branch (PR #17) were merged into `CLA-RS-VFD-DEV-FIXANDPOLITICS`. That branch is 26 commits ahead of `CLA-RS-VFD-DEV`. Newest first:

| Time | Commit | What it adds |
| --- | --- | --- |
| 00:26 | `c8c9639` | Militia take up rifles from their province's stores. |
| 23:35–23:58 | 3 commits | Troops by sea between friendly ports. Splitting units and merging them back. Province targets cost action and influence points, then are free to change again. |
| 22:39–23:11 | 3 commits | Units show their weapons. Logistics and cargo ships carry rifles and guns to units short of them. Choose a unit's weapon, and order weapons by hand. |
| 22:00–22:12 | 2 commits | Fixes: Buenos Aires's deep-draught cruisers couldn't leave port; raised units were never armed; Argentina had no weapons; allies never tired of war. |
| 21:32–21:48 | 2 commits | Diplomacy: military access, naval basing rights, alliances, claims, and wars for regime change held by a garrison. |
| 19:04–19:20 | 2 commits | Government: a two-house legislature, cabinet and ministries for Uruguay and Argentina. Politics window with the houses, the cabinet and an executive-parliament bar. |
| 17:54 | `a79acba` | Fix: hidden units were skipped when clicking through a stack. Actions only on your own people. |
| 17:43 | PR #17 | Economy branch merged. |
| 16:38–17:08 | 2 commits | **Economy:** building owners, money, taxes, the army's funds and trade beyond the map. Daily accounts, a fifth game speed, merchants sailing as task forces. |
| 15:52 | PR #15 | UI branch merged. |
| 15:16–15:45 | 3 commits | Province panel sets a target for ammo, and trains stock hubs up to it. Map filters to hide militia or other units. Names open the People window everywhere. |
| 14:11–15:00 | 5 commits | Naval academy cadets improve monthly. Navy window gains a Task forces tab. Officers are appointed from a drop-down. Clicking a commander's name opens them in the People window. |

## Review of the day's code and branches

**What works well**

- **The economy ties money to the war.** Buildings earn, owners pay tax to whoever controls the province, and the army gets a share set by the finance ministry. Fighting in a province lowers what it earns, and requisitioning angers owners against whoever runs the army. That makes the budget something the war changes, not just a number.
- **It doesn't disturb the game's random numbers.** `economy.py` draws nothing from `random` while the game runs, so loaded games still replay exactly.
- **Weapons reach the front.** Rifles and guns now travel by train and ship to units short of them, and ammo targets let hubs stock up before a fight. That closes the ammo gap open since 11 December.
- **Fixes from play.** The armed-units, cruiser and war-weariness bugs are the kind only a played war finds.
- **Still green:** 610 tests pass, and the Windows build passes on GitHub.

**What to watch**

- **Two PRs point at `main`.** PR #14 (`CLA-RS-VFD-DEV-FIXANDPOLITICS`) and PR #16 (`CLA-RS-VFD-DEV-FIXANDPOLITICS-ECOSTART`) both target `main`, which skips `CLA-RS-VFD-DEV`. Retarget #14 to `CLA-RS-VFD-DEV`. Close #16: its work is already in #14 through PR #17.
- **More scope beyond the demo.** The legislature, cabinet, ministries, alliances, claims and regime-change wars belong to the government role, which the design lists as later. The cabinet could still help the demo, if the war minister holds the confidence score.
- **Tests take 4 minutes 8 seconds**, up from 35 seconds on Friday. Mark the slow scenario tests so a quick run stays under a minute.
- **Size.** The game has 57 modules and about 36,200 lines, up from 30,000 on Sunday.
- **A branch name typo:** `CLA-RS-VFS-DEV-FIXANDPOLITICS-UIREWORK` has VFS instead of VFD. It's merged, so it can just be deleted.
- **Still open:** the empty `combat()` and `activeCombat()` stubs in `simulation.py`.

## Progress against the demo scope

Nine of the thirteen demo systems are mostly built, two are partly built, and two haven't started. Procurement moved from partly to mostly built, and the government gained its budget. My estimate is about 80% of the demo systems built, and about 55% of the way to a game someone else can play without help.

| Demo system | Status | Change on 14 December |
| --- | --- | --- |
| Procurement and stockpile | Mostly built | The army buys supply, food, ammo and equipment from industry with its funds, and orders foreign weapons by sea. Ammo targets let hubs stock up. |
| Logistics (auto and manual orders) | Mostly built | Rifles and guns delivered to units short of them, by train and cargo ship. |
| Time and movement | Mostly built | Troops by sea between friendly ports. Splitting and merging units. |
| Map and UI | Mostly built | Unit filters, Economy window, names linked to the People window, Navy window tabs. |
| Combat | Mostly built (first version) | Newly raised units now get weapons, and militia arm from province stores. |
| Simple war AI | Mostly built | Allies now tire of war. |
| Foreign powers | Mostly built (beyond scope) | Military access, basing rights, alliances, claims, regime-change wars. |
| Rivers and boats | Mostly built (beyond scope) | Cruisers can leave Buenos Aires. Cargo ships carry weapons. |
| Save/load and .exe | Mostly built | No change. A main menu is still needed. |
| Government (budget, goals, confidence) | Partly built | The monthly army budget exists, through the finance ministry. A legislature and cabinet exist too. War goals and the confidence score don't. |
| Commanders | Partly built | Commanders can be opened from any window. Stalling and refusal of orders still aren't built. |
| Winning and losing | Not started | No change. |
| Main menu | Not started | No change. |

## Next steps

Four demo systems are left, and three of them now have something to build on: commander stalling and refusal, war goals with the confidence score, and winning and losing. The fourth is the main menu. About 2 to 3 weeks of building remain, then 4 to 5 weeks of playtesting and balance. The project is still about 3 weeks ahead of the plan.

**Next session, in order**

1. Tidy the branches: retarget PR #14 to `CLA-RS-VFD-DEV`, close PR #16, then merge #14 once a short play session goes well.
2. Mark the slow tests so a quick run takes under a minute.
3. Commander stalling and refusal on land. Loyal commanders act on time, doubtful ones stall, disloyal ones may refuse, and each sends a message with a reason. Reuse the internment refusal roll.
4. War goals and confidence. Let the war minister or president set a goal with a deadline, and keep a confidence score in the player built on morale, party opinion and the budget. Spending confidence asks for funds, mobilization or a commander's replacement.

**Plan to February**

| When | Work | Estimate |
| --- | --- | --- |
| 15–20 December | Branch tidy-up, quick tests, commander stalling and refusal, main menu. | 1 week |
| 21 December to early January | War goals and confidence on top of the cabinet and budget. Win and lose conditions, end-of-game screen, a few crisis events. | 1.5 weeks |
| Early to mid January | Slack, or more scripted events. | 1 week |
| Late January to February | Playtesting, balance of land, naval and economy numbers, bugs, a short how-to-play guide, outside testers, final .exe. | 5–6 weeks |
