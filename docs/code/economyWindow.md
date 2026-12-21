# economyWindow.py

The Economy window (E): the nation's money, its ports and merchant ships, weapons bought abroad, and who is rich. The numbers come from `economy.EconomyManager`.

- **Finances** (top left): the army's share of the revenue and the profit tax (- and + while our faction holds the Finance ministry, otherwise who sets them), the treasury, the army's funds, the soldiers' monthly pay and last month's accounts. Before the first month closes, it shows an estimate instead.
- **The richest** (bottom left): the 30 wealthiest people of the nation and what they own. Names open the People window.
- **Ports and merchant ships** (top right): export goods waiting in each of our ports against its room, then every merchant ship of ours with its tonnage, owner and where its voyage stands.
- **Buy abroad** (bottom right): weapons the foreign powers sell, at their price. +10, +100, +1k and 0 set how many; Buy pays from the army's funds, and our next ship to that country brings them. The last 4 orders are listed under it with their status.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Button colours (the Buy buttons use `TAB_ON`). |
| `BUY_STEPS` | (10, 100, 1000): the amounts the + buttons add. |

## Functions

- **`economy_step(key)`**: the step a click moves a rate by (`economy.BUDGET_STEP[key]`; imported when used).

## `EconomyWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `amounts` | `{equipment id: pieces}` the player has set to buy. |
| `last_text` | The last order's result. |

- **`simulation()`**, **`economy()`**, **`tag()`**: the simulation, its `EconomyManager` and the player's nation tag.
- **`change_amount(equipment_id, delta)`**: changes the amount to buy (not below 0).
- **`buy(equipment_id)`**: places the order (`economy.place_order`) under the state lock; on success clears the amount. The result is shown as a notice.
- **`_draw_finances(area, economy, tag)`**: the budget rows, then treasury, army funds and monthly pay. With a closed month (`economy.last_month[tag]`) it shows the government's side: profit taxes, duties, customs, state property, upkeep, government spending and the grant to the army. Then the army's side: pay, pay owed, bought from owners, requisitioned (both amber when not 0) and bought abroad. Last come exports: tons sent to port, carried by foreign ships, and tons with no room in port. Before that it shows `economy.estimate_month`.
- **`_draw_budget(area, economy, tag, line_h)`**: the army's share and the profit tax with - and + when `player_holds_ministry("economy")`, else the reason (`ministry_refusal`). Returns the y below.
- **`set_rate(key, value)`**: sets a rate (`economy.set_rate`) if the player holds the ministry.
- **`_draw_ports(area, economy, tag)`**: one row per port our country controls (stock against `port_capacity`, amber when full, and its goods), then one row per merchant ship of ours (capacity, owner or "State", and `economy.voyage_text`, green while on a voyage).
- **`_draw_buy(area, economy, tag)`**: the funds line, the list of `economy.foreign_equipment()` (weapon, market, price from `import_price`, amount, the step buttons, Buy with the total, enabled when the funds cover it) and the orders. Order statuses: waiting (for a ship), shipping (aboard a ship), delivered, lost (at sea with the ship), partly delivered (no storage at the port).
- **`_draw_rich(area, economy, tag)`**: `economy.richest(tag, 30)` with wealth and holdings: their buildings by kind (`economy.holdings`, `building_info`) and their ships (`ships_owned`).
- **`draw_open_button()`**: "Economy (E)" after the Navy button (or Diplomacy).
- **`draw()`**: the window over the map: title, a hint naming the currency (`economy.currency`), Close, and the four boxes, drawn under the state lock.
