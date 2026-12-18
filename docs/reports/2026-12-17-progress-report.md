# Gunboat Diplomacy progress report, 17 December

17 December 2026

## Summary

Thursday built the demo’s last missing system. The government now sets war goals with deadlines and keeps a 0–100 confidence score in the player. High confidence earns promotions, and when confidence runs out the government takes the War ministry away or relieves the player. Wars are also decided when a side’s leader is captured or it holds no land. Wednesday’s merges cleared the branch stack, so all of this sits on `CLA-RS-VFD-DEV`, where all 769 tests pass.

The day was well focused: 9 commits and about 1,900 lines, nearly all of it demo scope. I estimate the demo systems are about 90% built, and the game is about 60% of the way to being playable by someone else. What’s left of the core is small: an end-of-game screen, spending confidence on requests, and Load on the start screen. With those done, the demo is feature-complete and can move to playtesting.

## Work on 16 and 17 December

Wednesday was merges only. Thursday had 9 commits pushed straight to `CLA-RS-VFD-DEV`, from 18:42 to 22:54 Brasília time. Draft PR #22 carries them into `CLA-RS-VFD-`. Newest first:

| Date and time | Commit | What it adds |
| --- | --- | --- |
| 17 Dec 22:54 | `547c1d4` | High confidence earns promotion points. At 30 points the government promotes the player a rank and may give a bigger command. The head of state’s and war minister’s opinion of the player follows confidence. |
| 17 Dec 22:43 | `a31561c` | When confidence reaches zero, the government takes the War ministry from the player’s faction, or relieves the player and sends them to the smallest HQ. A warning comes below 15. |
| 17 Dec 22:33 | `d329566` | AI armies stand down after a war. Units move and fight at the pace of their arm. |
| 17 Dec 22:11 | `53294b8` | The game pauses and announces every war that starts or that a nation enters. |
| 17 Dec 21:04 | `7d16c69` | **War goals and confidence:** at war the president, or a rising’s leader, sets take, hold and destroy goals with deadlines. Goals met or failed, national morale and the war’s end move a 0–100 confidence score. Shown in the top strip and the War window, and in the `GOALS` debug command. |
| 17 Dec 20:45 | `79e0b54` | Message bar along the bottom of the map. |
| 17 Dec 20:23 | `88449f2` | Right-clicking a unit’s own province stops its march. |
| 17 Dec 18:57 | `7ab96cf` | A war is decided when a side’s leader is taken prisoner, or when it holds no land after the third day. |
| 17 Dec 18:42 | `c412fdd` | Officers can only give commands to officers below their own rank. |
| 16 Dec 02:40–02:58 | PRs #20, #21, #9 | The whole branch stack merged: Rio Grande do Sul war into `CLA-RS-VFD-DEV-FIXANDPOLITICS`, that into `CLA-RS-VFD-DEV`, and that into `CLA-RS-VFD-`. PRs #14 and #16 closed, most merged branches deleted. |

## Review of the day’s code

**What works well**

- **The day stayed on the demo.** Almost every commit serves the core loop: goals, confidence, consequences, and wars that end. It’s the most focused day since save/load.
- **Confidence has consequences in both directions.** Doing well brings promotions and goodwill, doing badly brings a warning, then losing the War ministry or being relieved. After the government acts, confidence resets to 25 with 60 quiet days, so the player gets a second chance instead of a spiral.
- **It reuses what exists.** Goals come from the president or a rising’s leader, and confidence ties into national morale and the opinions of the head of state and war minister. No parallel system was built.
- **Clean branches.** Wednesday’s merges brought everything into `CLA-RS-VFD-DEV`, and PRs #14 and #16 are closed.
- **Still green:** 769 tests pass, which I ran myself, and the Windows build passes on GitHub.

**What to watch**

- **There’s no end of the game.** The design says you lose when confidence runs out and you’re dismissed, and win when the war goal is met by the date. Right now being relieved sends you to the smallest HQ and the game goes on, and winning a war shows no result. The demo needs an end-of-game screen and a decision on what counts as losing.
- **Confidence can’t be spent yet.** The design lets the player spend confidence to ask for funds, mobilization or a commander’s replacement. That part isn’t built.
- **Commits went straight to `CLA-RS-VFD-DEV`.** That’s fine for small steps, but the checks then run only after the code has already landed. Keep feature branches for bigger work.
- **Tests still take 6 minutes.** No test is marked slow yet.
- **Still open:** Load on the start screen, the empty combat stubs, and the leftover branches `CLA-RS-VFS-DEV-FIXANDPOLITICS-UIREWORK`, `Logistics-system` and `dev`.

## Progress against the demo scope

Eleven of the thirteen demo systems are mostly built, and two are partly built. None is untouched any more: winning and losing moved from not started to partly built, and the government from partly to mostly built. My estimate is about 90% of the demo systems built, and about 60% of the way to a game someone else can play without help.

| Demo system | Status | Change on 17 December |
| --- | --- | --- |
| Government (budget, goals, confidence) | Mostly built | War goals with deadlines, a 0–100 confidence score, promotions, warnings, and losing the War ministry or being relieved. Spending confidence on requests isn’t built. |
| Commanders | Mostly built | Officers can only command officers below their rank. |
| Simple war AI | Mostly built | AI armies stand down after a war. |
| Time and movement | Mostly built | Units move at the pace of their arm. A right click on their own province stops a march. |
| Map and UI | Mostly built | Message bar along the bottom of the map. Morale, confidence and promotion points in the top strip. Wars pause the game and are announced. |
| Combat | Mostly built (first version) | Units fight at the pace of their arm. |
| Logistics (auto and manual orders) | Mostly built | No change. |
| Procurement and stockpile | Mostly built | No change. |
| Foreign powers | Mostly built (beyond scope) | No change. |
| Rivers and boats | Mostly built (beyond scope) | No change. |
| Save/load and .exe | Mostly built | No change. |
| Winning and losing | Partly built | A war is decided when a side’s leader is captured or it holds no land. There’s no end-of-game screen, and being relieved doesn’t end the game. |
| Main menu | Partly built | No change. The start screen has no Load. |

## Sunday’s plan

Friday and Saturday go to art. Sunday should bring that art into the game and close the core loop, so the demo is feature-complete by Sunday night. From then on the work is playing, balancing and fixing.

**One decision before Sunday: what counts as losing.** The design says you lose when you’re dismissed. The game now relieves you and sends you to the smallest HQ instead, and play goes on. My suggestion: the first time keeps today’s behaviour as a second chance, and the second time confidence hits zero you’re dismissed and the game ends.

**Sunday, in order**

1. **Bring in the art (morning).** Drop the new files into `Art/`, swap out the placeholders, and check them in fullscreen at 1920x1080. Add a `CREDITS.md` that lists the art as yours, the map as traced from archive maps, and the libraries with their licenses.
2. **End of the game.** A screen for winning, when the war is won or the goals are met by the deadline, and for losing, when you’re dismissed. It shows the date, the result and a few numbers: losses, provinces held, final confidence. It offers New game, Load and Quit.
3. **Spending confidence.** Requests to the government for funds, mobilization or a commander’s replacement, each costing confidence and answered with a message.
4. **Start screen.** Add Load, and mark Argentina, Brazil and Rio Grande do Sul as experimental.
5. **Quick tests**, if there’s time. Mark the slow scenario tests so a normal run takes under a minute.
6. **Sunday night:** play one full war as Uruguay, from the start screen to the end screen.

**Art checklist for Friday and Saturday**

Matching the current sizes means the art drops in without code changes. Anything else just needs a note of the new size.

| Art | Current file | Current size (px) |
| --- | --- | --- |
| Unit counters | `ui/infantry.png`, `cav.png`, `Arty.png`, `HQ.png`, `MP.png` | 60 × 30 |
| Logistics counter | `ui/logi.png` | 69 × 40 |
| Side bar at 1920x1080 | `ui/RBar1080.png` | 304 × 1080 |
| Panel background | `ui/BackgroundUI.png` | 1118 × 805 |
| Buttons | `ui/QuitBtn.PNG`, `gobackbtn.png`, `peopleBtn.PNG` | about 200 × 200, 286 × 89 |
| Flags | `flags/URU.png`, `ARG.png`, `BRA.png`, `RGS.png`, `COR.png`, `ETR.png` | 1000 wide |
| Picture | `picture/infantry.jpg` | 2128 × 1286 |

There’s no art yet for ships, naval HQs or the start screen; those could be new pieces. Use PNG with transparency, and note in a line where any reference images came from.

**Plan to February**

| When | Work | Estimate |
| --- | --- | --- |
| 18–19 December | Art. | 2 days |
| 20 December | Art in, end of the game, spending confidence, start screen Load. Feature-complete. | 1 day |
| 21 December to January | Play full wars as Uruguay. Balance land, naval and economy numbers. Crisis events. Quick tests. | 4–5 weeks |
| February | Short how-to-play guide, outside testers, fixes, final .exe. | 3–4 weeks |
