# Gunboat Diplomacy progress report, 15 December

15 December 2026

## Summary

Tuesday finished one of the demo's last core systems. Commanders now stall, lose or refuse orders, each with a reason. That's the "loyalty decides a war" pillar. A start screen and a scaled 1920x1080 fullscreen mode were added too. Only war goals, the confidence score and the player's win and lose conditions are still missing from the demo's core.

Most of the day, though, went to systems well beyond the demo: coups, presidential elections, Argentina's electoral college, and Rio Grande do Sul as fiefs of rival families with feuds. The game now has four playable starts and about 46,000 lines. All 738 tests pass, but a full run takes 6 minutes.

I estimate the demo systems are about 85% built. Getting to a game someone else can play is still about 55%, because every new system and start adds balance work. Nothing has been merged into `CLA-RS-VFD-DEV` since 14 December, so the branch tidy-up is now urgent.

## Work on 15 December

The day had 20 commits and two merges, about 12,400 added lines, from 00:48 to 22:14 Brasília time. PRs #18 (coups) and #19 (Brazil and Rio Grande do Sul) were merged into `CLA-RS-VFD-DEV-FIXANDPOLITICS`. Draft PR #20 (`CLA-RS-VFD-RGS-WAR`) is open into that branch. Newest first:

| Time | Commit | What it adds |
| --- | --- | --- |
| 21:35–22:14 | 3 commits | Internal map mode with a legend of controlling parties. Feud raids fought as battles. Feuds end on terms: tribute, fealty or a fief. |
| 20:16 | `ab45a4a` | Rio Grande do Sul in the 1904 war: border spillover, rival families, a state crisis, ships. |
| 19:37 | PR #19 | Brazil and Rio Grande do Sul branch merged. |
| 17:23 | `b0f3559` | Fullscreen: the start screen and the game share one scaled 1920x1080 mode. |
| 14:46 | `b6c389c` | Rio Grande do Sul as fiefs, Brazil's and the state's armies, and a **start screen** to pick Uruguay, Argentina, Brazil or Rio Grande do Sul. |
| 14:14 | `33c3314` | Brazil's supply: ships feed the railway's port, and columns wait for supply on its way. |
| 13:56 | PR #18 | Coup branch merged. |
| 11:36–13:39 | 6 commits | Coups v2: coup points from men, ships and places in the capital, captains in the plot, taking the capital, the officers' own coups, a Junta window. The War ministry can appoint itself, and the Navy ministry names the navy chief. |
| 02:52–03:17 | 2 commits | Coups, presidential elections, campaigning politicians, Argentina's electoral college and the gran elector. |
| 02:18 | `e161c02` | Commanders act on their own: glory, rivals, truces, graft and more. |
| 01:29 | `ce9c56d` | **Commanders stall, lose or refuse orders** based on loyalty, opinion of the player, personality and party, each with a reason. Opportunists provoke border incidents. Tracked in `docs/commander_behaviours.md`. |
| 01:15 | `4bbee22` | Argentine order of battle. Command by ministry or by HQ. |
| 00:48 | `b27ee5a` | Trains and ships go back to the nation when a rising ends. |

## Review of the day's code and branches

**What works well**

- **Commander refusal follows the design closely.** Loyal commanders act on time, doubtful ones stall with a reason, opportunists say the order never arrived, and disloyal ones refuse. Trust comes from loyalty, opinion of the player, personality and party, so the people system built on 11 December now pays off in the war.
- **Behaviours are documented.** `docs/commander_behaviours.md` lists what is built and what is planned, which will help the manual later.
- **The start screen and fullscreen mode.** Players pick a start without the debug console, and the UI scales to 1920x1080, which closes the old Trello card for that size.
- **Brazil's supply works.** Ships feed the railway's port, so the boats now matter for Brazil the way they were meant to.
- **Still green:** all 738 tests pass on the newest branch (I ran them), and the Windows build passes on GitHub.

**What to watch**

- **Scope is growing faster than the demo needs.** About 9,000 of the day's lines are beyond the demo: coups, elections, the electoral college, fiefs, feuds and vassals. The demo asked for one start, the Uruguayan army. There are now four starts, and each needs its own balancing and playtest.
- **Branches are piling up.** `CLA-RS-VFD-DEV` hasn't moved since 14 December. `CLA-RS-VFD-DEV-FIXANDPOLITICS` is 43 commits ahead of it, and `CLA-RS-VFD-RGS-WAR` is 4 more on top. PR #14 still targets `main`, and PR #16 is still open although its work is merged. The longer this waits, the harder the merge.
- **The test suite takes 6 minutes 8 seconds**, up from 4 minutes on Monday and 35 seconds last Friday. Marking slow tests can't wait much longer.
- **The start screen has no Load.** Saves can still only be loaded from inside a running game.
- **Size.** The game has 76 modules and about 46,000 lines, up from 36,200 on Monday.
- **Still open:** the empty `combat()` and `activeCombat()` stubs in `simulation.py`.

## Progress against the demo scope

Ten of the thirteen demo systems are mostly built, two are partly built, and one hasn't started. Commanders moved from partly to mostly built, and the main menu from not started to partly built. My estimate is about 85% of the demo systems built, and about 55% of the way to a game someone else can play without help.

| Demo system | Status | Change on 15 December |
| --- | --- | --- |
| Commanders | Mostly built | Stalling, lost orders and refusal, each with a reason. Commanders also act on their own: glory, rivals, truces, graft, border incidents, coups. |
| Logistics (auto and manual orders) | Mostly built | Brazil's ships feed the railway's port. Trains and ships go back to the nation when a rising ends. |
| Procurement and stockpile | Mostly built | No change. |
| Time and movement | Mostly built | No change. |
| Map and UI | Mostly built | Fullscreen at 1920x1080, internal map mode, Junta window. |
| Combat | Mostly built (first version) | Feud raids fought as battles. |
| Simple war AI | Mostly built | Coups send units against the capital. |
| Foreign powers | Mostly built (beyond scope) | Rio Grande do Sul's border spillover into the war. |
| Rivers and boats | Mostly built (beyond scope) | Ships in the Rio Grande do Sul war. |
| Save/load and .exe | Mostly built | No change. |
| Government (budget, goals, confidence) | Partly built | Elections, coups and ministries grew. War goals and the confidence score still don't exist. |
| Main menu | Partly built | A start screen picks one of four nations. It has no Load. |
| Winning and losing | Not started | No change. |

## Next steps

The next session should merge and freeze, not build. After that, one feature closes the demo's core loop: war goals, confidence, and winning and losing. That is about 1.5 weeks of building, so the demo could be feature-complete before Christmas and spend January and February on playtesting.

**Next session, in order**

1. **Merge the branch stack.**
   1. Merge PR #20 into `CLA-RS-VFD-DEV-FIXANDPOLITICS`.
   2. Retarget PR #14 to `CLA-RS-VFD-DEV` and merge it.
   3. Close PR #16, and delete the merged branches.
2. **Freeze scope.** Pick one start for the demo, the Uruguayan army as the design says, and mark the other three as experimental on the start screen.
3. **Quick tests.** Mark the slow scenario tests so a normal run takes under a minute, and run the full suite before merges.
4. **War goals and confidence.** The government sets a war goal with a deadline. A confidence score in the player is built on morale, party opinion and the budget, and spending it asks for funds, mobilization or a commander's replacement.

**Plan to February**

| When | Work | Estimate |
| --- | --- | --- |
| 16–18 December | Merge the branch stack, freeze scope, quick tests, delete the combat stubs. | 2–3 days |
| 19–24 December | War goals and confidence. Win and lose conditions with an end-of-game screen. Load on the start screen. | 1 week |
| Late December to January | Play full wars as Uruguay. Balance the land, naval and economy numbers. A few crisis events. | 4 weeks |
| February | Short how-to-play guide, outside testers, fixes, final .exe. | 3–4 weeks |
