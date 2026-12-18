# shipDesign.py

Ship designs, after Rule the Waves: a design is a weight budget. A `ShipDesign` is a hull of some displacement and length, with engines for its speed, armour (belt, deck, turrets), up to three batteries of guns (main, secondary, tertiary), torpedo tubes, coal and, for merchant hulls, cargo holds or troop decks. Everything weighs something (`weights()`); a design is sound when it all fits in its displacement (`problems()` is empty). Ships are built to a design: a ship's speed, crew, coal, guns and armour come from it (`navy.Ship.from_design`). The Navy window's drawing board is in `shipDesigner.py`.

## Values

### Guns

`GUNS`, by calibre in inches (1904 technology). Each has:

| Key | Meaning |
| --- | --- |
| `label` | Display name ("4.7 in.", "1 in. (1 pdr)"). |
| `weight` | Tons a gun and its mounting weigh; the mount's factor multiplies it. |
| `shell` | Shell weight in pounds; sets the damage a hit does. |
| `range` | Yards it reaches. In a fight the bigger guns open fire first and the small ones only up close. |
| `pen` | Inches of armour it pierces at point blank, falling with range (`penetration`). |
| `rof` | Rounds a minute. |
| `crew` | Men per gun. |

Calibres: 1, 1.5, 2.2, 3, 4, 4.7, 6, 7.5, 8, 9.2, 10 and 12 in. (12 in.: 50 t, 850 lb, 14,000 yd, 12 in. pen, 1 rpm, 30 men.) `CALIBRES` is the sorted list.

### Mountings and batteries

| Name | Meaning |
| --- | --- |
| `ROLES` | `main`, `secondary`, `tertiary`; each must be of a smaller calibre than the one above. |
| `ROLE_LABELS` | Their display names. |
| `MOUNTS` | How a gun is mounted, with the factor on its weight and the calibres allowed: turret x1.6 (4.7–12 in., armoured), barbette x1.3 (4.7–12), casemate x1.25 (3–7.5, in the hull side), deck x1.0 (1–6, behind a shield). |
| `MOUNT_ORDER` | The order the designer cycles them in. |
| `DEFAULT_ROUNDS` | Shells a gun carries by default: main 80, secondary 150, tertiary 250. |

A battery is a dict: `role`, `calibre`, `count`, `mount`, `rounds` (shells per gun).

### Hulls and weights

| Name | Meaning |
| --- | --- |
| `HULLS` | `warship`: structure 37% of the displacement, stores 6%; `merchant`: 18% and 3%. |
| `KINDS` | Ship kinds: armored_cruiser, cruiser, coast_defence, torpedo_gunboat, gunboat, river_gunboat, troop_ship, cargo_ship. |
| `ADMIRALTY` | 200: the Admiralty coefficient. Horsepower = displacement^2/3 x knots^3 / coefficient, for a hull of `BASE_FINENESS`. |
| `BASE_FINENESS` | 5.5: length in metres over displacement^1/3 of a normal hull. Finer hulls need less power and more structure. |
| `MACHINERY_TONS_PER_HP` | 0.08 t a horsepower (1904 triple expansion engines and boilers)... |
| `MACHINERY_SMALL` | ...plus 2.5 x the square root of the horsepower (small engines weigh more for their power). |
| `COAL_PER_HP_HOUR` | 0.0008 t of coal an hour per horsepower at top speed. |
| `BELT_HEIGHT`, `BELT_COVER` | The belt is 2.6 m high, on both sides, along 65% of the length. |
| `DECK_COVER` | The armoured deck covers 60% of the hull's area. |
| `STEEL` | 7.85 t a cubic metre. |
| `INCH` | 0.0254 m. |
| `TURRET_ARMOUR_PER_INCH` | 0.8 t per inch of turret armour per inch of calibre of each turret gun. |
| `TORPEDO_TUBE_TONS` | 3 t: a tube and its two torpedoes. |
| `TROOP_TONS` | 0.4 t of deck and stores per soldier carried. |
| `CREW_TONS` | 0.15 t per crewman and kit. |
| `TOP_WEIGHT_SHARE` | 0.25: guns, mounts and turret armour may weigh at most a quarter of the displacement. |
| `SHELL_DAMAGE` | 30: a hit does shell lb / displacement x 30 hull points (of 100). |
| `LIMITS` | Ranges the designer allows: displacement 100–15,000 t, fineness 3.5–9, draft 1–9 m, speed 4–26 kn, belt 0–14 in., deck 0–4, turret 0–14, coal 0–3,000 t, guns a battery 0–24, rounds 20–400, torpedo tubes 0–8. |

### Fire control

`FIRE_CONTROL`, level 0–3: label, multiplier on every shot's chance to hit (in a fight and in a bombardment), share of the displacement it weighs.

| Level | Label | Accuracy | Weight |
| --- | --- | --- | --- |
| 0 | None (the gun layer's eye) | x0.6 | 0 |
| 1 | Optical rangefinder | x1.0 | 0 |
| 2 | Rangefinders and range clock | x1.25 | 0.3% |
| 3 | Central fire control | x1.5 | 0.7% |

## Functions

- **`gun(calibre)`**: the `GUNS` entry, or None.
- **`calibre_label(calibre)`**: its label.
- **`penetration(calibre, yards)`**: inches pierced at that range: `pen` x (1 - 0.6 x range share), so 40% at full range.
- **`shell_damage(calibre, displacement)`**: hull points a hit does to a ship of that size (displacement counted at least 100).
- **`battery(role, calibre, count, mount="deck", rounds=None)`**: a battery dict (default rounds for the role).
- **`fire_control_accuracy(level)`**: the hit multiplier (level 1's if unknown).

## `ShipDesign`

`Saveable` ("ship_design"). A class of ship.

| Attribute | Meaning |
| --- | --- |
| `id`, `name`, `nation` | The design's id (string), class name and navy. |
| `kind` | One of `KINDS`. |
| `hull` | `warship` or `merchant`. |
| `displacement` | Tons. |
| `length`, `draft` | Metres. |
| `speed` | Top speed in knots. |
| `belt`, `deck`, `turret` | Armour in inches. |
| `fuel` | Tons of coal, the normal load. |
| `batteries` | List of battery dicts. |
| `torpedoes` | Torpedo tubes. |
| `cargo` | Tons of hold (merchant hulls). |
| `troops` | Soldiers carried besides the crew (merchant hulls). |
| `sail` | A sailing ship: no engines, no coal. |
| `spot` | Lookouts and optics, 1–3: sight. |
| `fire_control` | 0–3: aim. |
| `year` | Year of the design. |

- **`after_load(ctx)`**: old saves without `fire_control` get 1.
- **`from_data(row)`** (classmethod): a design from a row of `starting_ships.json`'s designs.
- **`copy(design_id, name=None, nation=None)`**: a twin with a new id (batteries copied).
- **`fineness()`**: length / displacement^1/3.
- **`beam()`**: the beam worked out from length and fineness.
- **`horsepower()`**: power for the speed, adjusted by (fineness / 5.5)^0.8; 0 under sail.
- **`machinery_tons()`**: engine and boiler weight.
- **`fuel_use()`**: tons of coal an hour at top speed.
- **`battery(role)`**: that role's battery if it has guns, else None.
- **`gun_count()`**: guns in all.
- **`crew()`**: officers and men. Warship: 10 + 2.5% of the displacement + hp / 100 + gun crews + 4 a torpedo tube. Merchant: 10 + 1.2% + hp / 150 + gun crews.
- **`min_crew()`**: 60% of the crew (at least 1): below it the ship can't sail.
- **`weights()`**: `{part: tons}` for Hull, Machinery, Belt armour, Deck armour, Turret armour, Guns and mounts, Shells (lb / 2240), Torpedoes, Fire control, Coal, Holds, Troop decks, Crew and stores.
- **`total()`**, **`spare()`**: the sum of the weights, and the displacement less it (negative when overweight).
- **`top_weight()`**: guns and mounts plus turret armour.
- **`problems()`**: what makes it unsound: displacement or fineness out of range, a bad fire-control level, overweight, too much top weight, a gun not allowed in its mounting, a battery not smaller than the one above, armour or big guns on a merchant hull, holds or troop decks on a warship, turret armour without turrets.
- **`sound()`**: no problems.
- **`armament_text()`**: e.g. "4x8, 10x6, 4 TT", or "unarmed".
- **`armour_text()`**: "belt 6, deck 1.5, turrets 6 in.", or "unarmoured".
- **`longest_range()`**: yards of its longest-ranged gun (0 if none).
