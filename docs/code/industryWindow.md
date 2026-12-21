# industryWindow.py

The Industry window (I): the player's provinces and their buildings, and the military production mix of the selected province. A province splits its military industry's output between ammo and the weapons in `equipment.csv`. The - and + buttons move one weapon's share by 10%; ammo always takes whatever share is left.

## Values

| Name | Meaning |
| --- | --- |
| `SHARE_STEP` | 10: percentage points a click moves. |
| `SELECTED_ROW` | Outline colour of the selected province's row. |

Building types used here (`building.building_type`, see `provinces.py`): 3 civil industry (makes supply), 4 estancia (food), 7 military industry, 8 fuel industry.

## `IndustryWindow(LogisticsWindow)`

Reuses the logistics window's panel, list and button drawing.

| Attribute | Meaning |
| --- | --- |
| `selected_province_id` | The province whose buildings and mix are shown. |

- **`simulation()`**: the simulation, or None.
- **`player_provinces()`**: land provinces the player's nation controls that have a building, the biggest military output first, then by name.
- **`selected_province(provinces)`**: the selected province, or the first one if the selection isn't among them.
- **`select(province_id)`**: selects a province and resets the scroll of its two lists.
- **`change_share(province, equipment_id, delta)`**: moves a weapon's share of the output through `sim.set_equipment_production` (or straight on the province without a simulation).
- **`_equipment_text(stock)`**: `{equipment id: count}` as "1,200 Mauser 1891, 30 Krupp ...".
- **`_draw_provinces(area, provinces, selected)`**: the province list: name, buildings, military industries, supply and ammo. A click on a row selects it.
- **`_building_output(building, province)`**: one building's daily output in words: civil industry `CIVIL_INDUSTRY_SUPLY` x its production factor in supply, an estancia 50 x factor food, a military industry its points, a fuel industry 500 x factor fuel, else "-".
- **`_draw_buildings(area, province)`**: the province's buildings: name, level, efficiency (`production`, green from 80%), output a day, health and what it stores (ammo, supply, weapons).
- **`_draw_mix(area, province)`**: the province's military industry points a day, then an Ammunition row (its share and daily estimate) and one row per weapon the controller can make (`sim.producible_equipment`) or already makes: - and + buttons, name and kind, share, cost, estimated output (`province.daily_production_estimate`; "1 per N days" when under one a day) and the number stored there. The + is disabled when ammo has no share left; the - when the weapon has none.
- **`draw_open_button()`**: the "Industry (I)" button beside the Logistics button in the top strip.
- **`draw()`**: the window over the map: title, hint, Close, the province list (38% of the width), and on the right the buildings and the production mix.
