# Gunboat Diplomacy: road to the demo

Demo target: **February 2027**, played as the **army** in the 1904 Uruguayan civil war.
Finished when someone else can play a full war, and win or lose it, without help.

Last updated 17 December 2026 · state of `CLA-RS-VFD-DEV` at `547c1d4` · 769 tests passing.
The daily progress reports are in this folder; game mechanics are described in `docs/game-mechanics/`.

Tick items off as they land. Add new ones under the right phase, not at the end.

---

## Done so far

### Map and provinces
- [x] Base map of South America with provinces, traced from archive maps; polygon files, map loading and rendering (March 2026)
- [x] Bordering-province script, collision detection, debug tool for province connections
- [x] Nation file, province buildings (up to 6 slots), production, the coastline fix for buildings
- [x] Province 136 drawn as sea, map modes, paper-map look, internal map mode with a legend
- [x] Water depths for the rivers, the Plate and the Lagoa dos Patos

### Time, movement and spotting
- [x] Simulation file and hourly tick, simulation running inside the main loop
- [x] Movement: mobilization (72 h quartered, 12 h other non-ready states), march 7 h / rest 6 h, province by province
- [x] Units move and fight at the pace of their arm; a right click on a unit's own province stops its march
- [x] Units at war route around neutral land
- [x] Spotting phase 1; ships spot and are seen by their size
- [x] Route and battle feedback on the map
- [x] Demobilize: the Main HQ stands down the whole army; units stand down once home
- [x] Troops by sea between friendly ports; splitting units and merging them back

### Logistics
- [x] One order system for trains, logistics companies and cargo ships, with player and AI as authors
- [x] Manual orders can use trains the AI doesn't control
- [x] Auto supply following player priorities (Logistics window)
- [x] Train statuses and automatic switch; trains on their own rails
- [x] Trains fill hub targets with full loads; supply columns can serve a single unit
- [x] Logistics companies haul to the neediest units; militia eat local food at home
- [x] Supply use fixed: one daily meal per unit, by status
- [x] Logistics works for AI nations; supply avoids enemy land
- [x] Ammo carried by trains and columns; ammo targets let hubs stock up ahead of a fight
- [x] River supply: cargo task forces, loading at ports, port levels, berths and anchoring; trains go first
- [x] Brazil's ships feed the railway's port
- [x] Rifles and guns delivered to units short of them, by train and cargo ship; militia arm from province stores

### Equipment, industry and economy
- [x] Equipment catalog from `equipment.csv`; starting stock from `equipment_start.csv`
- [x] Equipment stock kept in province buildings and in units; units show and choose their weapons
- [x] Industry window with a military production mix
- [x] Economy: building owners, money, taxes, daily accounts, trade beyond the map, Economy window
- [x] The army's funds: a share of revenue set by the finance ministry; soldiers' pay; buying from industry
- [x] Foreign weapons ordered by sea; requisitioning when the money runs out

### Units and army structure
- [x] Starting unit set; unit creation window with national unit numbers and flags
- [x] OOB window, HQ window with officers, Home Army HQ; Argentine order of battle
- [x] Ranks table, rank pyramid, commissions, officers promoted from the ranks
- [x] Each unit shows the rank it needs; the player's rank fits the Main HQ
- [x] NPC HQ commanders, guards around the map, building commanders
- [x] Officers command only officers below their own rank
- [x] Only the player's own units can be selected and given orders
- [x] Command by ministry or by HQ

### Commanders
- [x] Commanders stall, lose or refuse orders, from loyalty, opinion of the player, personality and party
- [x] Every delay or refusal arrives as a message with a reason
- [x] Commanders act on their own: glory, rivals, truces, graft, border incidents (see `docs/game-mechanics/commander_behaviours.md`)
- [x] Commanders may refuse internment; prisoners and court-martial

### Combat (first version)
- [x] Hourly land battles with a commander decision turn (attack, defend, guerrilla/recon, secure)
- [x] Range, sight, night, artillery, rifle fire, suppression, losses, morale, organization
- [x] Terrain cover, commander skill and personality, randomness
- [x] Retreat, province capture, surrender, cornered units, wiped-out units struck off
- [x] Guerrillas: hiding, night raids, raiding for supply, ceding control
- [x] Shells damage buildings, which are then repaired; trains can be captured
- [x] Attackers hold off instead of giving up; hunger and bombardment
- [x] Battle panel showing every roll; War window

### War AI and the end of wars
- [x] Objective: the capital of the side leading the war; push or seek the main army after the friendly border
- [x] Main body, garrisons and raids; friendly-border goal; rebel volunteers
- [x] Surrender and suing for peace; a beaten nation with no land and no army gives up
- [x] A war is decided when a side's leader is captured or it holds no land
- [x] AI armies stand down after a war; the AI leaves the player's units alone
- [x] Every war that starts or that a nation enters pauses the game and is announced

### Government, war goals and confidence
- [x] War goals from the president or a rising's leader: take, hold and destroy, with deadlines
- [x] Confidence score (0–100) in the player, moved by goals, national morale and the war's end
- [x] High confidence earns promotion points, promotions and the superiors' goodwill
- [x] At zero confidence the government takes the War ministry or relieves the player; a warning below 15
- [x] Morale, confidence and promotion points in the top strip; goals in the War window

### Navy (well beyond demo scope)
- [x] Starting navies for Uruguay, Argentina and Brazil; naval HQs, captains and admirals; naval academy
- [x] Task forces, ports, troop and cargo ships; coal, speed and food at sea
- [x] Ship designs with main, secondary and tertiary guns; ship designer
- [x] Surface combat at sea, shore bombardment, landings, naval brigades, mutinies, merchant shipping

### People, politics and diplomacy (mostly beyond demo scope)
- [x] People with loyalty, influence, party, personality; names, women, births and deaths, knowledge-based stats
- [x] Player character, action and influence points, ongoing actions
- [x] Parties, balance of power, opinions, factions, civil war, lobbying, NPC politics, agitators and riots
- [x] Two-house legislature, cabinet and ministries (Uruguay, Argentina); presidential elections, Argentina's electoral college
- [x] Coups: coup points, plots, the officers' own coups, Junta window
- [x] Diplomacy: influence index, intervention, peace talks, military access, basing rights, alliances, claims, regime-change wars
- [x] National morale, speeches, war weariness; incursions and border guards
- [x] Rio Grande do Sul as fiefs of rival families, feuds that end in tribute, fealty or a fief
- [x] Events system

### Save/load, build and UI
- [x] Save/load: `.gbs` files in `Documents/Gunboat Diplomacy/Saves`, F5/F9, Save and Load buttons, monthly autosave
- [x] Round-trip, continue-after-load and field-coverage tests; fix for saving after a peace
- [x] Windows .exe built and checked headless on every push
- [x] Start screen with four starts (Uruguay, Argentina, Brazil, Rio Grande do Sul); fullscreen 1920x1080
- [x] Message bar; names open the People window everywhere; unit filters on the map
- [x] Debug console (`'` key)
- [x] Branch stack merged into `CLA-RS-VFD-DEV` and `CLA-RS-VFD-` (16 December); PRs #14 and #16 closed
- [x] 769 automated tests

---

## To do

### Friday and Saturday, 18–19 December: art
- [ ] Unit counters (60 × 30), logistics counter (69 × 40), side bar (304 × 1080), panel background, buttons, flags
- [ ] New pieces: ships, naval HQs, start screen
- [ ] PNG with transparency; note where any reference images came from

### Sunday, 20 December: feature-complete
- [ ] Decide what counts as losing (suggested: the first relief is a second chance, the second ends the game)
- [ ] Bring the art into `Art/` and check it in fullscreen at 1920x1080
- [ ] `CREDITS.md`: art by you, map traced from archive maps (list them), libraries and their licenses
- [ ] End-of-game screen: win (war won or goals met by the deadline) and lose (dismissed), with New game, Load and Quit
- [ ] Spend confidence to ask for funds, mobilization or a commander's replacement
- [ ] Load on the start screen; mark Argentina, Brazil and Rio Grande do Sul as experimental
- [ ] Mark slow tests so a quick run takes under a minute (the full suite takes 6 minutes)
- [ ] Play one full war as Uruguay, from the start screen to the end screen

### Cleanup
- [ ] Delete the empty `combat()` and `activeCombat()` stubs in `simulation.py`
- [ ] Merge PR #22 (`CLA-RS-VFD-DEV` → `CLA-RS-VFD-`); decide on PR #5 (→ `main`)
- [ ] Delete leftover branches: `CLA-RS-VFS-DEV-FIXANDPOLITICS-UIREWORK`, `Logistics-system`, `dev`
- [ ] Fill in dependencies in `pyproject.toml` (`pygame`, `shapely`, ...)
- [ ] Update the known-issues list in `CLAUDE.md`, and the "cut river boats first" line
- [ ] Update Trello: cards for combat, navy, economy, government, save/load, .exe; move finished cards
- [ ] Make the GitHub repository private before selling
- [ ] Ship building at shipyards

### Late December to January: play and balance (4–5 weeks)
- [ ] Play full wars as Uruguay; keep a list of bugs and confusing moments
- [ ] Play a war that uses river supply (Uruguay river, Lagoa dos Patos)
- [ ] Balance combat constants (lethality, ranges, fire rates)
- [ ] Balance supply, money, the army's budget and confidence
- [ ] Balance the naval systems built beyond scope
- [ ] A few crisis events
- [ ] Performance check with all systems running on the full map
- [ ] UI pass: zoomed-out start, clean borders, readable at 1920x1080

### February: release (3–4 weeks)
- [ ] Short how-to-play guide (one page or an in-game tutorial screen)
- [ ] At least two outside testers play a full war without help
- [ ] Fix what they hit
- [ ] Final .exe, tagged release

---

## If time runs short, cut in this order
1. Number of events
2. The experimental starts (keep Uruguay)
3. Depth of the naval systems (keep river supply)

## After the demo
Full nine-roll combat, weather, desertion, blockades, more ships, standing logistics routes, revolt and defection,
playing as the government, family ties, foreign powers as full actors, peacetime AI, spotting phase 2, province
nationalities and prosperity, new detailed map, manual, broad refactor of `simulation.py` and `gameGraphics.py`.
