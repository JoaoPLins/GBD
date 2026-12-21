# Gunboat Diplomacy progress report, 12 December

12 December 2026

## Summary

12 December took the game from "a war can be fought" to "a war can be played, saved and finished". Save/load and the first Windows .exe were merged as PR #12. A peace bug that blocked saving was found in play and fixed. Draft PR #13 adds incursion and war AI fixes from your test war, wars that end in surrender, and the first part of the navy. It passes the Windows build and 409 tests.

The day's work was driven by play sessions, which is what the project needed most. I estimate the demo systems are about 70% built, up from 65%, and about 3 weeks ahead of the plan. The next step is river supply, which is the reason boats are in the demo.

## Work on 12 December

The day had three blocks of work, 13 commits and one merge. Save/load and the .exe were built overnight and merged in the evening. The incursion, war AI, surrender and navy work came out of your play sessions and is in draft PR #13 (`CLA-RS-VFD-DEV-WARANDBOATS` into `CLA-RS-VFD-DEV`). Times are Brasília time, newest first. The last five commits landed just after midnight, on 13 December.

| Time | Commit | What it adds |
| --- | --- | --- |
| 00:34 | `8315370` | Navy: ships, naval HQs and navy officers. Ships sail water provinces at their speed in knots and can't enter water shallower than their draft. Ship markers, voyage line and a ship panel on the map. Saved with the game. |
| 23:28–23:35 | 4 commits | Surrender: a nation with no land and no army gives up, and a truly beaten side's unconditional surrender is always taken. The war score alone no longer makes a side sue. |
| 23:26 | `4c31c7d` | Incursions: units at war route around neutral land, hosts shelter the side they back and intern or drive out the other, commanders may refuse internment, and neutrals send border guards. The war AI marches on the leading enemy's capital and pushes on after the friendly border. The Main HQ demobilizes the whole army. |
| 22:31 | PR #12 | Save/load and the .exe merged into `CLA-RS-VFD-DEV`. |
| 20:33 | `c031c78` | Fix: every save after a peace failed, because one terms list sat in both the war and the treaty log. A player's save now copies a shared list and warns instead of failing. Your 1 September 1904 autosave is now a test. |
| 02:30 | `8a9fd76` | Windows .exe: PyInstaller spec and a GitHub build that plays the built game headless through a save/load check, then uploads a zip. |
| 02:15 | `e05d066` | Saves are `.gbs` files in `Documents/Gunboat Diplomacy/Saves`, named by the player. Load list with each save's date. |
| 00:12–00:31 | 4 commits | Save/load core: every simulation class saves all its fields unless it lists a reason not to. Round-trip, continue-after-load and field-coverage tests. Save and Load buttons, F5, F9 and a monthly autosave. |

## Review of the day's code

**What works well**

- **Save/load is strict where it counts.** Every field is saved unless the class says why not, and the tests run a loaded game side by side with the original for 40 days. That handles the worry about saves missing something.
- **The first real bug showed up within a day and was fixed properly.** Shared lists had been flagged as the main risk of the strict design. Now a player's save copies the list and warns, while the tests still fail on it, so new cases get caught in development.
- **Wars can end.** Before the surrender fixes, a beaten side kept offering terms that were refused, and wars dragged on for months.
- **The .exe is built and checked on every push**, so packaging problems show up the day they're introduced.

**What to watch**

- **Ships are kept apart from logistics.** That's fine for warships. River supply, though, should add transports to the existing logistics order system as a vehicle type, as the design says. A second supply system inside `navy.py` would double every logistics bug.
- **Rio Grande do Sul sends no border guards yet**, because each nation moves only its own units and a state has none of its own.
- **There's no main menu**, so saves can only be loaded into a running game.
- **The test suite takes longer**: about 83 seconds for the save/load branch. That's fine for now, but worth keeping an eye on.

## Progress against the demo scope

Seven of the thirteen demo systems are mostly built, four are partly built, and two haven't started. The two that haven't started are the player's win and lose conditions and the main menu. My estimate is about 70% of the demo systems built, and about 50% of the way to a game someone else can play without help.

| Demo system | Status | Change on 12 December |
| --- | --- | --- |
| Time and movement | Mostly built | Units at war route around neutral land. Demobilize stands down the whole army. |
| Logistics (auto and manual orders) | Mostly built | No change. Ammo still goes only to units already short of it. |
| Map and UI | Mostly built | Ship markers, voyage line and ship panel. |
| Combat | Mostly built (first version) | Commanders may refuse internment, which starts a border clash. |
| Simple war AI | Mostly built | Marches on the leading enemy's capital, then seeks the main army or pushes on. Brings units home from neutral land. |
| Foreign powers | Mostly built (beyond scope) | Hosts take sides, border guards. |
| Save/load and .exe | Mostly built | Done and merged in PR #12. Needs a main menu. |
| Rivers and boats | Partly built | Ships, depths, draft and sailing exist. River supply doesn't yet. |
| Commanders | Partly built | A refusal roll exists for internment. Stalling and refusal of orders aren't built. |
| Procurement and stockpile | Partly built | No change. |
| Government (budget, goals, confidence) | Partly built | Wars now end in surrender. Budget, goals and confidence aren't built. |
| Winning and losing | Not started | Wars end, but there's no player win condition or dismissal. |
| Main menu | Not started | Needed so testers can start a new game or load a save. |

## Next steps

Tomorrow should go to river supply, after a short play session with ships. About 4 to 6 weeks of work remain before February's playtesting, which leaves about 3 weeks of slack.

**Tomorrow, in order**

1. Play a session with ships, then merge PR #13 into `CLA-RS-VFD-DEV`.
2. River supply:
   1. cargo capacity on transports;
   2. loading and unloading at ports;
   3. transports as a vehicle type in the logistics order system, with auto and manual orders.

   This lets Brazil and Argentina supply along the Uruguay river and the Lagoa dos Patos.
3. If there's time, commander stalling and refusal. Reuse the internment refusal roll (personality, morale, odds) for orders: loyal commanders act on time, doubtful ones stall, disloyal ones may refuse, and each sends a message with a reason.

**Plan to February**

| When | Work | Estimate |
| --- | --- | --- |
| 13–20 December | River supply. Merge PRs #13, #9 and #5. Delete the empty combat stubs. Ammo stockpiling ahead of a fight. | 1 week |
| Late December | Commander stalling and refusal. Main menu with New game and Load. | 1 week |
| Early January | Connect procurement to the budget. Government budget, war goals and confidence, built on the existing morale and party opinion. | 1.5 weeks |
| Mid January | Win and lose conditions, end-of-game screen. A few crisis events. | 1 week |
| Late January to February | Playtesting, balance, bugs, a short how-to-play guide, outside testers, final .exe. | 4–5 weeks |
