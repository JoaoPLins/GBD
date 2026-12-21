# economy.py

The economy. It covers:

- ownership of buildings and merchant ships;
- what buildings earn, and the taxes on it;
- the treasury and the army's funds;
- the soldiers' pay;
- the army paying for (or requisitioning) what it takes;
- exports to port;
- merchant voyages beyond the map, and weapons bought abroad.

`EconomyManager` is `sim.economy`; the UI is the Economy window (E, `economyWindow.py`). Nothing here draws from the game's `random`: start-up ownership and inheritance use seeded `random.Random` of their own.

Everything is worked **daily** as a thirtieth of the month (`DAYS_PER_MONTH` 30). The month's end only:

- settles inheritance;
- lets the markets recover;
- turns requisitions into grudges;
- closes the ledger into `last_month`.

Production, pay and the army's share are worked out daily, a thirtieth of a month at a time.

## Data: `QgizFiles/economy.json`

| Key | Meaning |
|---|---|
| `currencies` | {tag or "default": {symbol, per_point}}. A point is a Uruguayan gold peso of 1904; `per_point` converts it for display. |
| `taxes` | {"default" / tag: rates}. Rates for a tag are merged over the default, and the root nation's over that. The rates are: `profit_tax` (on owners' profit; default 0.12); `export_duty` (on goods' price when a ship or foreign line loads them; 0.08); `import_duty` (on coal brought home; 0.2, URU 0.25); `customs_per_head` (monthly per inhabitant; 0.8, URU 0.9, RGS 0.6); `army_share` (0.3); `government_share` (0.6). |
| `buildings` | {type: {name, owner "private"/"state", value (a month at level 1, 100%), margin (the owner's share as profit), upkeep (state buildings), export_tons (estancias: 450 a month)}}. For example Port 30,000 value with 3,000 upkeep; Civil industry 120,000 at 0.25; Estancia 30,000 at 0.3; Military industry 10,000 at 0.2; City center 160,000 at 0.2; Mine 60,000 at 0.25. |
| `prices` | supply 0.15, food 0.1, ammo 0.15 (a point each); equipment_point 0.15 (× the equipment's cost); soldier_pay 12 (a man a month). |
| `goods` | {good: {name, price a ton at the home port}}. |
| `home_price_share` | 0.6: what the exporter pays the estanciero when goods reach port. |
| `exports` | {tag / "default": {good: share}}: the estancias' mix. |
| `port_store_tons` | base 2,000 + 4,000 per Port level. |
| `exits` | {water province id: description}: 142 the Atlantic (Europe), 135 north, 140 south, 112 up the Paraná. |
| `markets` | {foreign tag: {exit, days (one way beyond the map), buys {good: price multiplier}, coal (price a ton), arms_markup, demand (tons a month before prices fall)}}. |
| `foreign_tons_per_level` | Tons a month foreign lines carry per Port level (a quay counts as 0.5). |
| `days_in_port` | Days a merchant spends in the foreign port. |
| `equipment_tons` | {equipment type: tons per piece} (default 0.01). |
| `start_profit_months` | 12: an owner starts with this many months of profit as wealth. |
| `start_wealth_by_type` | {person type: [low, high]}: random starting wealth (default [0, 1000]). |
| `start_treasury_months` | 2: the treasury starts with 2 months of net revenue. |

## Values

| Name | Value | Meaning |
|---|---|---|
| `ECONOMY_JSON` | DATA_DIR/economy.json | The data file. |
| `STATE` | 0 | Owner id meaning the state. |
| `OWNER_TYPES` | (5, 3, 2) | Notables, politicians and engineers own private property. |
| `OWNER_MIN_AGE` | 20 | Owners are at least 20. |
| `WAR_FACTOR` | 0.5 | Production (and customs) in a province with a battle. |
| `OCCUPIED_FACTOR` | 0.75 | Production in a province held by another nation. |
| `MIN_LOAD_SHARE`, `MIN_LOAD_TONS` | 0.3, 40 | A merchant sails with at least max(40 t, 30% of its hold), or for an order. |
| `RESERVE_PAY_SHARE`, `MILITIA_PAY_SHARE` | 0.25, 0.5 | Pay shares for units in status 0 and for militia (type 6). |
| `UNPAID_MORALE` | 10 | Morale lost a month at 0% paid (× the share unpaid × the day's share). |
| `REQUISITION_OPINION_PER`, `_MIN`, `_MAX` | 2000, 5, 40 | Opinion drop toward the player: 1 per 2,000 taken, from 5 up to 40. |
| `REQUISITION_MONTHS` | 12 | How long "Requisitioned my goods" lasts. |
| `LOG_KEPT` | 300 | Log lines kept. |
| `DAYS_PER_MONTH` | 30 | Days in a month. |
| `FETCH, OUTBOUND, ABROAD, INBOUND` | "fetch", "out", "abroad", "in" | Voyage stages; `STAGE_LABELS` names them. |
| `BUDGET_LIMITS` | army_share 0.1–0.7, profit_tax 0.04–0.3 | Limits the Finance ministry can set. |
| `BUDGET_STEP` | 0.05, 0.01 | The Economy window's -/+ steps. |
| `TREASURY_KEEP` | 0.1 | When the army's share changes, government_share = 1 - 0.1 - army_share. |
| `WAR_ARMY_SHARE` | 0.15 | The AI government gives the army this much more at war. |
| `LEDGER_KEYS` | tuple | A month's ledger: taxes, duties, customs, state_income, upkeep, government, army_grant, payroll, unpaid_pay, procurement, requisitioned, imports, export_tons, unsold_tons, foreign_tons. |

## Functions

- **`load_data(path)`**: reads the JSON.
- **`new_ledger()`**: a ledger dict of zeros.

## class EconomyManager(Saveable)

`SAVE_KIND = "economy"`, key "economy". `NOT_SAVED`: `data` and `_port_cache`.

| Attribute | Meaning |
|---|---|
| `sim`, `data` | The simulation; economy.json. |
| `treasury` | {tag: points}. |
| `army_funds` | {tag: the points the army can spend}. |
| `month`, `last_month` | {tag: ledger} for the running month and the month before (rounded). |
| `port_stock` | {port id: {good: tons}}: exports waiting for a ship. |
| `voyages` | {ship id: voyage dict}. The dict holds ship, name, nation (root), stage, market, cargo {good: tons} and load_port; then abroad_days, equipment {id: count}, orders [ids], coal, duty_paid, tf, dest, stuck and started. |
| `orders` | Weapons bought abroad. Each is {id, nation, equipment, count, market, cost, status, ship, ordered, delivered_to}. Status runs "waiting" → "shipping" → "delivered" / "partly delivered", or "lost". |
| `next_order` | The next order id. |
| `requisitions` | {tag: {owner id: points taken unpaid this month}}. |
| `budget` | {root tag: {army_share, government_share, profit_tax, army_pledge}}: overrides set by the Finance ministry, or a coup's pledge. |
| `market_sold` | {market: tons sold lately}, halved monthly. |
| `pending_revenue` | {tag: the day's revenue not yet shared out}. |
| `log` | [(date, nation, text)]. |
| `player_messages` | The last 20 messages for the player. |
| `ready` | Set once `setup` has run. |

### Data and lookups

- **`save_key()`**, **`after_load(ctx)`**: reloads the data, resets the cache, and fills in fields missing from old saves.
- **`_root(tag)`**: the root nation.
- **`currency(tag)`**: the nation's currency settings.
- **`money(tag, points)`**: a display string such as "$ 12,500".
- **`taxes(tag)`**: the merged rates (default < root < tag < budget).
- **`base_taxes(tag)`**: the rates without the ministry's budget.
- **`set_rate(tag, key, value)`**: clamps the value to `BUDGET_LIMITS`. Setting the army share also resets the government share.
- **`government_budget(tag, at_war=False)`**: the AI government's army share: base + coup pledge + 0.15 at war, capped at 0.7.
- **`building_info(type)`**: the building's settings.
- **`price(what)`**, **`good_price(good)`**, **`good_name(good)`**: prices and names.
- **`export_mix(tag)`**, **`markets()`**: the export mix; the markets.
- **`market_name(tag)`**: a market's display name.
- **`ledger(tag)`**: this month's ledger, created if missing.
- **`_provinces()`**, **`_province(id)`**: land provinces, sorted; one province.
- **`_people()`**, **`_person(id)`**: people lookups.
- **`_navy()`**, **`_date()`**: the navy manager; the date string.
- **`_tell(nation, text, player=True)`**: logs, and queues a player message.
- **`nations()`**: tags with money (every on-map nation, plus province controllers; not "NON").

### Setup

- **`setup()`**: seeded with "gbd-economy-start". It assigns owners and ship owners and sets starting wealth. Then for each nation: the treasury gets 2 months of net revenue, and the army funds get one month's army share.
- **`_owner_candidates()`**: ({(nation, home): [people]}, {nation: [people]}) of eligible owners (types 5/3/2, age 20+, not the player).
- **`_pick(rng, people)`**: a weighted choice by influence + 10.
- **`assign_owners(rng)`**: state buildings get owner 0. A private building goes to a candidate from the province, else the nation, else the root nation.
- **`assign_ship_owners(rng)`**: the same for merchant ships, by home port.
- **`holdings(person_id)`**, **`ships_owned(person_id)`**: what a person owns.
- **`starting_wealth(rng)`**: a random amount by type + 12 months of profit.

### Buildings

- **`production_factor(province, item)`**: the building's own `production_factor()` (level × efficiency × health, provinces.py), × 0.5 with a battle, or × 0.75 when occupied.
- **`building_month(province, item)`**: returns {value, profit, tax, export_tons, upkeep, export_paid}.
  - **State building**: value and upkeep (× level).
  - **Private building**: export_paid = tons × the mix's price × 0.6; profit = (value + export_paid) × margin; tax = profit × profit_tax.
- **`estimate_month(tag)`**: the month's taxes, customs, state income, upkeep, private profit and export tons for provinces the nation controls.

### Ports and exports

- **`port_level(port)`**, **`is_port(id)`**: from the navy.
- **`port_capacity(port)`**: 2,000 + 4,000 × level.
- **`port_tons(port)`**: tons stored at the port.
- **`export_port(province)`**: BFS by land through the same root nation's provinces. The nearest Port building wins, else the nearest quay.
- **`export_port_of(province)`**: the same, cached for the day.
- **`deliver_exports(province, tons)`**: adds goods to the port's stock up to its room. Returns (tons taken, port).

### The day and the month

- **`_collect(tag, key, amount)`**: revenue into the treasury, the ledger and `pending_revenue`.
- **`daily_tick()`**: the day's order of work:
  1. buildings;
  2. customs;
  3. foreign shipping;
  4. settling procurement;
  5. handing out revenue;
  6. paying soldiers;
  7. merchants.
- **`buildings_day(share)`**:
  - **State buildings**: income in, upkeep out.
  - **Private buildings**: the owner gets profit - tax.
  - **Estancias**: their tons go to port. Tons the port can't take are counted unsold, and the owner's profit drops by the margin on their export pay.
- **`hand_out_revenue()`**: the army share of the day's revenue goes to `army_funds`, and the government share is spent (both leave the treasury).
- **`monthly_tick()`**: inheritance; `market_sold` halved (entries under 1 t dropped); requisition consequences; the ledger closes.
- **`run_month()`**: 30 days plus the month's end (tests and the console).
- **`customs(share)`**: population × rate. Half with no export port; × 0.5 with a battle.
- **`foreign_shipping(share)`**: each port with stock (and no battle) ships off up to `foreign_tons_per_level` × max(0.5, level) a month. The export duty is collected on it.
- **`inherit()`**: seeded per month. A dead owner's buildings and ships go to a family member (same family name), else a local candidate, else a national one. The heir also takes the wealth.
- **`unit_pay(unit)`**: men × 12, × 0.25 for status 0, × 0.5 for militia.
- **`payroll(tag)`**: (the month's pay, the units).
- **`pay_soldiers(tag, share)`**: pays from the army's funds. Any unpaid share costs every unit morale, and the first shortfall of the month sends a message.
- **`requisition_consequences()`**: for the player's nation each owner gets "Requisitioned my goods" against the player. For other nations owners lose 1 + points/10,000 loyalty (max 5). The total is reported.

### What the army takes

- **`_pay_owner(payer, owner_id, cost, province, margin)`**: with funds, the army pays and the owner gets profit = cost × margin, less tax. Without funds the goods are requisitioned (`requisitions`).
- **`settle_procurement()`**: daily it reads the bills that other modules leave on provinces and buildings:
  - `province.bill_suply` and `bill_food` (split among civil industries and estancias by their production factor);
  - `building.bill_ammo` and `bill_equipment`.

  Each bill is paid to the owners at the `prices` rates and then cleared.

### Weapons bought abroad

- **`foreign_equipment()`**: [(equipment, market)] made by a market nation by the current year.
- **`import_price(item)`**: cost × 0.15 × the market's arms_markup.
- **`equipment_tons(item, count)`**: tons for that many pieces.
- **`place_order(tag, equipment_id, count)`**: paid at once from the army's funds (ledger "imports"); adds a "waiting" order.
- **`orders_of(tag)`**, **`_waiting_orders(root, market=None)`**: orders by nation and status.

### Merchant voyages

- **`_exits()`**: exits as an int-keyed dict.
- **`_route(ship, dest, start=None)`**, **`_step_hours(ship)`**, **`_fuel_for(ship, steps)`**: navy helpers.
- **`market_factor(market)`**: 1 / (1 + sold / demand).
- **`market_value(cargo, market)`**: factor × Σ tons × price × the market's multiplier.
- **`best_market(ship, cargo, start)`**: the highest value per day of the round trip (2 × days + days in port + the map legs).
- **`merchants_day()`**: ships abroad count days; on day `days` they trade; after 2 × days + days in port they head home. Idle merchants (`_can_trade`) plan voyages.
- **`_can_trade(ship)`**: civilian, docked in an own port, out of any task force, with a hold, able to sail.
- **`_stock_ports(root)`**, **`_port_controller(port)`**: ports holding stock, largest first; a port's controller.
- **`plan_voyage(ship)`**: loads here if the port holds enough. Otherwise it fetches from the fullest reachable port not already claimed, or sails empty for waiting orders.
- **`_port_claimed(port, tons, least)`**: other ships fetching there would leave too little.
- **`_new_voyage(ship, stage, market)`**: a new voyage dict.
- **`_load_exports(ship, port)`**: fills the hold from the stock and collects the export duty. Returns (cargo, duty).
- **`_set_out(ship, orders, load_here)`**: picks the market (the first order's, else the best for the cargo), launches to its exit, and claims the waiting orders for that market. If it can't go, the cargo goes back.
- **`_unload_exports(port, cargo)`**: puts goods back in the store.
- **`_name(id)`**: a province name.
- **`_launch(ship, voyage, destination)`**: a trade task force named after the ship (manual) is ordered to the destination.
- **`_dock(ship, status)`**: dissolves the force; DOCKED or ABROAD.
- **`hourly_tick()`**: watches voyages under way.
  - Lost or captured ships go to `_lose`.
  - Ships in battle wait.
  - A ship that escaped into a new force takes it back as a trade force.
  - Re-launches when a ship was sent elsewhere; arrives at the destination; marks itself stuck when it can't go.
- **`_stuck(ship, voyage)`**: one message with the navy's refusal reason.
- **`_arrive(ship, voyage)`**:
  - FETCH: loads and sets out;
  - OUTBOUND: goes ABROAD;
  - INBOUND: unloads at home, or heads elsewhere if the port was lost.
- **`_trade_abroad(ship, voyage)`**:
  - **The sale**: the cargo sells; the owner gains the sale less what they paid at home and the duty; `market_sold` grows.
  - **The orders**: they load while room lasts. An order that doesn't fit is released, unless the hold is still empty.
  - **Coal**: the rest of the hold fills with coal at the market's price, and the bunkers fill up.
- **`_home_port(ship, start=None)`**: the ship's home if it is still own and reachable, else the nearest own port.
- **`_head_home(ship, voyage)`**: INBOUND. If the ship is still abroad and has no route, it retries tomorrow.
- **`_unload_home(ship, voyage)`**:
  - **Coal**: goes to the province's `fuel`; the import duty is collected, and the owner gains the coal's value less duty.
  - **Unsold goods**: go back to the store.
  - **Orders**: are delivered.
- **`_deliver_orders(ship, voyage, province)`**: weapons go into the port's stores, and any overflow to the capital. The order becomes "delivered" or "partly delivered".
- **`_capital_of(tag)`**: the capital province.
- **`_lose(ship_id, ship=None)`**: orders aboard become "lost"; unloaded ones wait for another ship. A prize's owner becomes the state.

### Reports

- **`voyage_text(ship_id)`**: "In port", "Abroad: …, back in N days", "Sailing to load at …", "Outbound for …" or "Homeward".
- **`richest(tag, count=10)`**: the wealthiest people of the nation.
