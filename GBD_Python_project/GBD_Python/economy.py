"""The economy: who owns what, what it earns, taxes, the army's money and trade beyond the map.

Data in QgizFiles/economy.json. Money is kept as whole points (one point is a Uruguayan gold peso
of 1904) and shown in each nation's own currency (`money()`).

- Ownership: every building has an owner (`building.owner_id`): a character (estancias,
  industries, warehouses, the commerce of a city) or the state (0: ports, shipyards, army bases,
  forts). Merchant ships are owned by characters too (`ship.owner_id`). At the start each
  province's private buildings go to its notables, politicians and engineers, weighted by
  influence; when an owner dies an heir of the same family takes them, or another notable.
- Daily, a thirtieth of a month at a time: each building makes its value (level x efficiency x health, less in a province at war
  or occupied). The owner keeps the margin as profit and pays the profit tax to whoever controls
  the province; a state building brings in its value and costs its upkeep. An estancia also
  sends export goods to the nearest own port it can reach by land; the exporters there pay the
  owner part of their price (home_price_share) as long as the port's stores have room.
- The government hands the army a share of each day's revenue (army_share). The army pays its
  soldiers from it and buys what it takes from private buildings: supply from civil industry,
  food from estancias, ammo and equipment from military industry (settled daily). When the
  money runs out the goods are requisitioned instead: the owners get nothing and think less of
  whoever runs the army (the player, in their nation).
- Trade beyond the map: merchant ships (`civilian`) load export goods in their nation's ports,
  sail to an exit at the edge of the map (economy.json "exits"), stay abroad for the voyage to a
  foreign market (Britain, France, Germany...: nations of type "offmap"), sell there, and come
  back with coal and the foreign weapons the army ordered. Export and import duties go to the
  treasury, the rest of the trade's profit to the ship's owner.

Nothing here draws from `random` while the game runs (the owners at the start come from a seeded
generator of their own), so the economy never changes the game's random numbers.
"""

import json
import random
from collections import deque

from gamePaths import DATA_DIR
from savegame import Saveable
import navy as navy_module

ECONOMY_JSON = DATA_DIR / "economy.json"

STATE = 0                      # owner id of state property
OWNER_TYPES = (5, 3, 2)        # notables, politicians and engineers own the country
OWNER_MIN_AGE = 20
WAR_FACTOR = 0.5               # a province with a battle in it makes this share
OCCUPIED_FACTOR = 0.75         # ...held by another nation, this
MIN_LOAD_SHARE = 0.3           # a merchant sails with at least this share of its hold (or an order)
MIN_LOAD_TONS = 40
RESERVE_PAY_SHARE = 0.25       # reservists draw a quarter of a soldier's pay...
MILITIA_PAY_SHARE = 0.5        # ...militia half
UNPAID_MORALE = 10             # morale a unit loses when its pay doesn't come (times the share unpaid)
REQUISITION_OPINION_PER = 2000  # an owner's opinion of the army falls 1 per this much taken...
REQUISITION_OPINION_MIN = 5     # ...at least this...
REQUISITION_OPINION_MAX = 40    # ...at most this
REQUISITION_MONTHS = 12
LOG_KEPT = 300
DAYS_PER_MONTH = 30            # the game's months are 30 days

# Voyage stages.
FETCH, OUTBOUND, ABROAD, INBOUND = "fetch", "out", "abroad", "in"
STAGE_LABELS = {FETCH: "Sailing to load", OUTBOUND: "Outbound", ABROAD: "Abroad", INBOUND: "Homeward"}

BUDGET_LIMITS = {"army_share": (0.1, 0.7), "profit_tax": (0.04, 0.3)}
BUDGET_STEP = {"army_share": 0.05, "profit_tax": 0.01}
TREASURY_KEEP = 0.1          # of the revenue the government saves when the army's share changes
WAR_ARMY_SHARE = 0.15        # the government's extra share for the army at war

LEDGER_KEYS = ("taxes", "duties", "customs", "state_income", "upkeep", "government", "army_grant", "payroll",
               "unpaid_pay", "procurement", "requisitioned", "imports", "export_tons", "unsold_tons", "foreign_tons")


def load_data(path=ECONOMY_JSON):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def new_ledger():
    return {key: 0 for key in LEDGER_KEYS}


class EconomyManager(Saveable):
    SAVE_KIND = "economy"
    NOT_SAVED = {"data": "economy.json, loaded by every new game",
                 "_port_cache": "each province's export port, worked out again every day"}

    def save_key(self):
        return "economy"

    def after_load(self, ctx=None):
        self.data = load_data()
        self._port_cache = {}
        if not hasattr(self, "pending_revenue"):
            self.pending_revenue = {}
        if not hasattr(self, "budget"):
            self.budget = {}

    def __init__(self, sim, data=None):
        self.sim = sim
        self.data = data if data is not None else load_data()
        self.treasury = {}          # nation tag -> points
        self.army_funds = {}        # nation tag -> points the army has to spend
        self.month = {}             # nation tag -> ledger of the month running
        self.last_month = {}        # nation tag -> ledger of the month before
        self.port_stock = {}        # port province id -> {good: tons} waiting for a ship
        self.voyages = {}           # ship id -> voyage (a dict, see start_voyage)
        self.orders = []            # weapons bought abroad (dicts, see place_order)
        self.next_order = 1
        self.requisitions = {}      # nation tag -> {owner id: points taken unpaid this month}
        self.budget = {}            # root tag -> {army_share, government_share, profit_tax}: set by its finance ministry
        self.market_sold = {}       # market tag -> tons sold there lately (halved each month)
        self.pending_revenue = {}   # nation tag -> revenue of the day not yet shared out (hand_out_revenue)
        self._port_cache = {}
        self.log = []               # (date, nation, text)
        self.player_messages = []
        self.ready = False

    # --- Data ------------------------------------------------------------------------------------

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag) if tag else tag

    def currency(self, tag):
        currencies = self.data.get("currencies", {})
        return currencies.get(tag) or currencies.get(self._root(tag)) or currencies.get("default", {})

    def money(self, tag, points):
        """Points shown in the nation's own money: '$ 12,500', '£ 2,663'."""
        cur = self.currency(tag)
        value = float(points) * float(cur.get("per_point", 1.0))
        sign = "-" if value < 0 else ""
        return f"{sign}{cur.get('symbol', '$')} {abs(round(value)):,}"

    def taxes(self, tag):
        table = self.data.get("taxes", {})
        merged = dict(table.get("default", {}))
        merged.update(table.get(self._root(tag), {}))
        merged.update(table.get(tag, {}) if tag != self._root(tag) else {})
        merged.update(getattr(self, "budget", {}).get(self._root(tag), {}))
        return merged

    # --- The budget (the finance ministry: government.py) ---------------------------------

    def base_taxes(self, tag):
        """The data's rates, before any ministry changed them."""
        budget = getattr(self, "budget", {}).pop(self._root(tag), None)
        try:
            return self.taxes(tag)
        finally:
            if budget is not None:
                self.budget[self._root(tag)] = budget

    def set_rate(self, tag, key, value):
        """Set a budget rate (army_share or profit_tax) within BUDGET_LIMITS; the government spends
        what the army doesn't take, keeping TREASURY_KEEP for the treasury."""
        low, high = BUDGET_LIMITS[key]
        value = round(max(low, min(high, float(value))), 2)
        root = self._root(tag)
        budget = self.budget.setdefault(root, {})
        budget[key] = value
        if key == "army_share":
            budget["government_share"] = round(max(0.0, 1 - TREASURY_KEEP - value), 2)
        return value

    def government_budget(self, tag, at_war=False):
        """The government's own budget (the AI, while the player doesn't hold the finance
        ministry): the army gets WAR_ARMY_SHARE more of the revenue at war."""
        pledge = float(getattr(self, "budget", {}).get(self._root(tag), {}).get("army_pledge", 0))   # a coup's promise
        base = float(self.base_taxes(tag).get("army_share", 0)) + pledge
        want = min(BUDGET_LIMITS["army_share"][1], base + (WAR_ARMY_SHARE if at_war else 0.0))
        if abs(float(self.taxes(tag).get("army_share", 0)) - want) > 1e-6:
            self.set_rate(tag, "army_share", want)

    def building_info(self, building_type):
        return self.data.get("buildings", {}).get(str(building_type), {})

    def price(self, what):
        return float(self.data.get("prices", {}).get(what, 0))

    def good_price(self, good):
        return float(self.data.get("goods", {}).get(good, {}).get("price", 0))

    def good_name(self, good):
        return self.data.get("goods", {}).get(good, {}).get("name", good)

    def export_mix(self, tag):
        exports = self.data.get("exports", {})
        return exports.get(tag) or exports.get(self._root(tag)) or exports.get("default", {})

    def markets(self):
        return self.data.get("markets", {})

    def market_name(self, tag):
        nations = getattr(self.sim, "nation_manager", None)
        nation = nations.get_nation(tag) if nations is not None else None
        return nation.name if nation is not None else tag

    def ledger(self, tag):
        return self.month.setdefault(tag, new_ledger())

    def _provinces(self):
        provinces = getattr(self.sim.game_map, "provinceObjects", None) or []   # stand-in maps in tests
        provinces = provinces.values() if isinstance(provinces, dict) else provinces
        return sorted((p for p in provinces if not getattr(p, "iswater", False)), key=lambda p: p.province_id)

    def _province(self, province_id):
        return self.sim.game_map.get_province_object_by_id(province_id)

    def _people(self):
        return [p for p in self.sim.people_manager.people_list[1:] if p is not None]

    def _person(self, person_id):
        return self.sim.people_manager.get_person(person_id) if person_id else None

    def _navy(self):
        return getattr(self.sim, "navy", None)

    def _date(self):
        sim = self.sim
        return f"{getattr(sim, 'current_day', '')} {getattr(sim, 'current_month', '')}/{getattr(sim, 'current_year', '')}"

    def _tell(self, nation, text, player=True):
        self.log.append((self._date(), nation, text))
        del self.log[:-LOG_KEPT]
        if player and self._root(nation) == self._root(getattr(self.sim, "player_nation", None)):
            self.player_messages.append(text)
            del self.player_messages[:-20]

    def nations(self):
        """Tags with money of their own: every nation on the map (substates included)."""
        manager = self.sim.nation_manager
        tags = ({n.tag for n in manager.get_all_nations() if not getattr(n, "offmap", False)}
                if manager is not None else set())
        tags |= {p.controller for p in self._provinces() if p.controller}
        return sorted(t for t in tags if t and t not in ("NON",))

    # --- Setup -----------------------------------------------------------------------------------

    def setup(self):
        """Owners, starting wealth and treasuries for a new game (or an old save without them)."""
        rng = random.Random("gbd-economy-start")
        self.assign_owners(rng)
        self.assign_ship_owners(rng)
        self.starting_wealth(rng)
        for tag in self.nations():
            income = self.estimate_month(tag)
            revenue = income["taxes"] + income["customs"] + income["state_income"]
            share = float(self.taxes(tag).get("army_share", 0))
            months = float(self.data.get("start_treasury_months", 2))
            self.treasury.setdefault(tag, int(max(0, revenue - income["upkeep"]) * months))
            self.army_funds.setdefault(tag, int(max(0, revenue) * share))
        self.ready = True

    def _owner_candidates(self):
        """{(nation, home province): [people]} and {nation: [people]} who can own things."""
        by_home, by_nation = {}, {}
        for person in self._people():
            if not person.alive or person.type not in OWNER_TYPES or person.get_age() < OWNER_MIN_AGE:
                continue
            if getattr(person, "Personality", 1) == 0:      # the player: they buy their own
                continue
            by_home.setdefault((person.nation, person.home), []).append(person)
            by_nation.setdefault(person.nation, []).append(person)
        return by_home, by_nation

    @staticmethod
    def _pick(rng, people):
        if not people:
            return None
        people = sorted(people, key=lambda p: p.id)
        weights = [max(1, int(getattr(p, "influence", 0) or 0)) + 10 for p in people]
        return rng.choices(people, weights=weights)[0]

    def assign_owners(self, rng):
        by_home, by_nation = self._owner_candidates()
        for province in self._provinces():
            nation = province.owner
            for item in sorted(province.buildings, key=lambda b: b.building_id):
                if getattr(item, "owner_id", None):
                    continue
                info = self.building_info(item.building_type)
                if info.get("owner") != "private":
                    item.owner_id = STATE
                    continue
                person = self._pick(rng, by_home.get((nation, province.province_id))) \
                    or self._pick(rng, by_nation.get(nation)) \
                    or self._pick(rng, by_nation.get(self._root(nation)))
                item.owner_id = person.id if person is not None else STATE

    def assign_ship_owners(self, rng):
        navy = self._navy()
        if navy is None:
            return
        by_home, by_nation = self._owner_candidates()
        for ship in sorted(navy.ships.values(), key=lambda s: s.id):
            if not ship.civilian or getattr(ship, "owner_id", None):
                continue
            person = self._pick(rng, by_home.get((ship.nation, ship.home))) \
                or self._pick(rng, by_nation.get(ship.nation)) \
                or self._pick(rng, by_nation.get(self._root(ship.nation)))
            ship.owner_id = person.id if person is not None else STATE

    def holdings(self, person_id):
        """[(province, building)] a person owns."""
        found = []
        for province in self._provinces():
            for item in province.buildings:
                if getattr(item, "owner_id", 0) == person_id:
                    found.append((province, item))
        return found

    def ships_owned(self, person_id):
        navy = self._navy()
        if navy is None:
            return []
        return [s for s in sorted(navy.ships.values(), key=lambda s: s.id)
                if s.civilian and getattr(s, "owner_id", 0) == person_id]

    def starting_wealth(self, rng):
        months = float(self.data.get("start_profit_months", 12))
        profit = {}
        for province in self._provinces():
            for item in province.buildings:
                owner = getattr(item, "owner_id", 0)
                if owner:
                    result = self.building_month(province, item)
                    profit[owner] = profit.get(owner, 0) + result["profit"]
        ranges = self.data.get("start_wealth_by_type", {})
        for person in sorted(self._people(), key=lambda p: p.id):
            if getattr(person, "wealth", None):
                continue
            low, high = ranges.get(str(person.type), [0, 1000])
            person.wealth = int(rng.randint(int(low), int(high)) + profit.get(person.id, 0) * months)

    # --- Buildings -------------------------------------------------------------------------------

    def production_factor(self, province, item):
        factor = item.production_factor() if hasattr(item, "production_factor") else 1.0
        combat = getattr(self.sim, "combat", None)
        if combat is not None and province.province_id in getattr(combat, "battles", {}):
            factor *= WAR_FACTOR
        elif province.owner and province.controller and self._root(province.owner) != self._root(province.controller):
            factor *= OCCUPIED_FACTOR
        return factor

    def building_month(self, province, item):
        """What a building makes this month, without paying anything: {value, profit, tax,
        export_tons, upkeep}."""
        info = self.building_info(item.building_type)
        factor = self.production_factor(province, item)
        level = max(1, int(getattr(item, "building_level", 1) or 1))
        value = float(info.get("value", 0)) * factor
        tons = float(info.get("export_tons", 0)) * factor
        owner = getattr(item, "owner_id", STATE)
        if not owner:
            return {"value": value, "profit": 0, "tax": 0, "export_tons": tons,
                    "upkeep": float(info.get("upkeep", 0)) * level}
        mix = self.export_mix(province.owner)
        export_paid = tons * sum(self.good_price(g) * share for g, share in mix.items()) \
            * float(self.data.get("home_price_share", 0.6))
        profit = (value + export_paid) * float(info.get("margin", 0))
        tax = profit * float(self.taxes(province.controller).get("profit_tax", 0))
        return {"value": value, "profit": profit, "tax": tax, "export_tons": tons, "upkeep": 0,
                "export_paid": export_paid}

    def estimate_month(self, tag):
        """The nation's month in buildings, as if paid now: taxes, state income and upkeep."""
        total = {"taxes": 0, "customs": 0, "state_income": 0, "upkeep": 0, "private_profit": 0, "export_tons": 0}
        rate = float(self.taxes(tag).get("customs_per_head", 0))
        for province in self._provinces():
            if province.controller != tag:
                continue
            total["customs"] += int(getattr(province, "population", 0) or 0) * rate
            for item in province.buildings:
                result = self.building_month(province, item)
                if getattr(item, "owner_id", STATE):
                    total["taxes"] += result["tax"]
                    total["private_profit"] += result["profit"] - result["tax"]
                else:
                    total["state_income"] += result["value"]
                    total["upkeep"] += result["upkeep"]
                total["export_tons"] += result["export_tons"]
        return total

    # --- Ports and exports -----------------------------------------------------------------------

    def port_level(self, port):
        navy = self._navy()
        return navy.port_level(port) if navy is not None else 0

    def is_port(self, province_id):
        navy = self._navy()
        return navy.is_port(province_id) if navy is not None else False

    def port_capacity(self, port):
        store = self.data.get("port_store_tons", {})
        return int(store.get("base", 2000)) + int(store.get("per_level", 4000)) * self.port_level(port)

    def port_tons(self, port):
        return sum(self.port_stock.get(port, {}).values())

    def export_port(self, province):
        """The port the province's goods go to: by land through provinces of the same nation,
        the nearest one with a Port building, else the nearest quay. None if it has none."""
        root = self._root(province.controller)
        game_map = self.sim.game_map
        seen = {province.province_id: 0}
        queue = deque([province.province_id])
        quays, ports = [], []
        while queue:
            current = queue.popleft()
            if self.is_port(current):
                (ports if self.port_level(current) > 0 else quays).append((seen[current], current))
            data = game_map.get_province_by_id(current) or {}
            for near in sorted(data.get("nearby_provinces", [])):
                if near in seen:
                    continue
                other = self._province(near)
                if other is None or other.iswater or self._root(other.controller) != root:
                    continue
                seen[near] = seen[current] + 1
                queue.append(near)
        for found in (ports, quays):
            if found:
                return min(found)[1]
        return None

    def deliver_exports(self, province, tons):
        """Send tons of the province's export goods to its port; returns the tons the port took."""
        port = self.export_port(province)
        if port is None or tons <= 0:
            return 0, port
        room = max(0, self.port_capacity(port) - self.port_tons(port))
        taken = min(tons, room)
        if taken <= 0:
            return 0, port
        stock = self.port_stock.setdefault(port, {})
        for good, share in sorted(self.export_mix(province.owner).items()):
            stock[good] = stock.get(good, 0) + taken * share
        return taken, port

    # --- The day and the month -----------------------------------------------------------------------
    # Everything that earns or costs by the month is worked a day at a time (a thirtieth of it), so
    # money comes in and goes out smoothly; the month only closes the accounts.

    def _collect(self, tag, key, amount):
        """Revenue for a nation's treasury. At the end of the day the army gets its share of it and
        the government spends its own (hand_out_revenue)."""
        if not tag or not amount:
            return
        self.treasury[tag] = self.treasury.get(tag, 0) + amount
        self.ledger(tag)[key] += amount
        self.pending_revenue[tag] = self.pending_revenue.get(tag, 0) + amount

    def daily_tick(self):
        if not self.ready:
            return
        self._port_cache = {}
        share = 1.0 / DAYS_PER_MONTH
        for tag in self.nations():
            self.ledger(tag)
        self.buildings_day(share)
        self.customs(share)
        self.foreign_shipping(share)
        self.settle_procurement()
        self.hand_out_revenue()
        for tag in self.nations():
            self.pay_soldiers(tag, share)
        self.merchants_day()

    def buildings_day(self, share):
        """A day of every building: the owner's profit and its tax, a state building's income and
        upkeep, an estancia's goods on their way to port."""
        for province in self._provinces():
            tag = province.controller
            if not tag:
                continue
            book = self.ledger(tag)
            for item in sorted(province.buildings, key=lambda b: b.building_id):
                result = self.building_month(province, item)
                owner = self._person(getattr(item, "owner_id", STATE))
                if owner is None:
                    self._collect(tag, "state_income", result["value"] * share)
                    self.treasury[tag] = self.treasury.get(tag, 0) - result["upkeep"] * share
                    book["upkeep"] += result["upkeep"] * share
                    continue
                profit = result["profit"] * share
                tons = result["export_tons"] * share
                if tons > 0:
                    taken, _ = self.deliver_exports(province, tons)
                    book["export_tons"] += taken
                    unsold = tons - taken
                    if unsold > 0:
                        book["unsold_tons"] += unsold
                        lost = result["export_paid"] * share * unsold / tons
                        profit -= lost * float(self.building_info(item.building_type).get("margin", 0))
                tax = max(0.0, profit) * float(self.taxes(tag).get("profit_tax", 0))
                owner.wealth = getattr(owner, "wealth", 0) + profit - tax
                self._collect(tag, "taxes", tax)

    def hand_out_revenue(self):
        """The day's revenue: the army's share to its funds, the government's spent."""
        for tag, revenue in sorted(self.pending_revenue.items()):
            if revenue <= 0:
                continue
            taxes = self.taxes(tag)
            grant = revenue * float(taxes.get("army_share", 0))
            spent = revenue * float(taxes.get("government_share", 0))
            self.treasury[tag] = self.treasury.get(tag, 0) - grant - spent
            self.army_funds[tag] = self.army_funds.get(tag, 0) + grant
            book = self.ledger(tag)
            book["army_grant"] += grant
            book["government"] += spent
        self.pending_revenue = {}

    def monthly_tick(self):
        """The month closes: heirs inherit, requisitions are remembered, the markets recover and
        the month's accounts are kept for the Economy window."""
        if not self.ready:
            return
        self.inherit()
        self.market_sold = {m: tons / 2 for m, tons in sorted(self.market_sold.items()) if tons >= 1}
        self.requisition_consequences()
        self.last_month = {tag: {k: int(round(v)) for k, v in book.items()} for tag, book in self.month.items()}
        self.month = {}

    def run_month(self):
        """A whole month at once (tests and the debug console): thirty days, then the month's end."""
        for _ in range(DAYS_PER_MONTH):
            self.daily_tick()
        self.monthly_tick()

    def export_port_of(self, province):
        """export_port, remembered for the day."""
        cache = getattr(self, "_port_cache", None)
        if cache is None:
            cache = self._port_cache = {}
        key = (province.province_id, province.controller)
        if key not in cache:
            cache[key] = self.export_port(province)
        return cache[key]

    def customs(self, share=1.0):
        """Duties on everything else the people buy from abroad, by head; half in a province cut
        off from its ports, less where there is fighting."""
        combat = getattr(self.sim, "combat", None)
        for province in self._provinces():
            tag = province.controller
            if not tag:
                continue
            rate = float(self.taxes(tag).get("customs_per_head", 0))
            amount = int(getattr(province, "population", 0) or 0) * rate * share
            if self.export_port_of(province) is None:
                amount *= 0.5
            if combat is not None and province.province_id in getattr(combat, "battles", {}):
                amount *= WAR_FACTOR
            self._collect(tag, "customs", amount)

    def foreign_shipping(self, share=1.0):
        """The foreign lines and tramps calling at the ports take what our own ships leave."""
        per_level = float(self.data.get("foreign_tons_per_level", 0))
        combat = getattr(self.sim, "combat", None)
        for port in sorted(self.port_stock):
            stock = self.port_stock[port]
            have = sum(stock.values())
            tag = self._port_controller(port)
            if have <= 0 or not tag or (combat is not None and port in getattr(combat, "battles", {})):
                continue
            take = min(have, per_level * max(0.5, self.port_level(port)) * share)
            value = 0.0
            for good in sorted(stock):
                tons = stock[good] * take / have
                stock[good] -= tons
                value += tons * self.good_price(good)
            self.port_stock[port] = {g: t for g, t in stock.items() if t > 1e-6}
            self._collect(tag, "duties", value * float(self.taxes(tag).get("export_duty", 0)))
            self.ledger(tag)["foreign_tons"] += take

    def inherit(self):
        """A dead owner's buildings and ships go to an heir of the family, else another notable."""
        rng = random.Random(f"gbd-economy-heirs-{self.sim.current_year}-{self.sim.current_month}")
        by_home, by_nation = self._owner_candidates()
        things = []
        for province in self._provinces():
            for item in sorted(province.buildings, key=lambda b: b.building_id):
                things.append((item, province.owner, province.province_id))
        navy = self._navy()
        if navy is not None:
            for ship in sorted(navy.ships.values(), key=lambda s: s.id):
                if ship.civilian:
                    things.append((ship, ship.nation, ship.home))
        heirs = {}
        for thing, nation, home in things:
            owner_id = getattr(thing, "owner_id", STATE)
            if not owner_id:
                continue
            owner = self._person(owner_id)
            if owner is not None and owner.alive:
                continue
            if owner_id not in heirs:
                family = [p for p in by_nation.get(nation, []) if owner is not None and p.familyName == owner.familyName]
                heir = (self._pick(rng, family) or self._pick(rng, by_home.get((nation, home)))
                        or self._pick(rng, by_nation.get(nation)))
                heirs[owner_id] = heir
                if heir is not None and owner is not None:
                    heir.wealth = getattr(heir, "wealth", 0) + max(0, getattr(owner, "wealth", 0))
                    owner.wealth = 0
            heir = heirs[owner_id]
            thing.owner_id = heir.id if heir is not None else STATE

    def unit_pay(self, unit):
        soldiers = max(0, int(getattr(unit, "soldiers", 0) or 0))
        pay = soldiers * self.price("soldier_pay")
        if getattr(unit, "status", None) == 0:
            pay *= RESERVE_PAY_SHARE
        if getattr(unit, "type", None) == 6:
            pay *= MILITIA_PAY_SHARE
        return pay

    def payroll(self, tag):
        """(a month's pay, the units) of the nation's army."""
        units = [u for u in self.sim._all_units() if getattr(u, "nation", None) == tag]
        return sum(self.unit_pay(u) for u in units), units

    def pay_soldiers(self, tag, share=1.0):
        """Pay the share of a month's pay (a day: a thirtieth). Units not paid lose morale."""
        monthly, units = self.payroll(tag)
        due = monthly * share
        if due <= 0:
            return
        book = self.ledger(tag)
        funds = self.army_funds.get(tag, 0)
        paid = min(due, max(0, funds))
        self.army_funds[tag] = funds - paid
        book["payroll"] += paid
        unpaid = due - paid
        if unpaid <= 0:
            return
        first = book["unpaid_pay"] <= 0
        book["unpaid_pay"] += unpaid
        missing = unpaid / due
        for unit in sorted(units, key=lambda u: str(u.id)):
            if hasattr(unit, "morale"):
                unit.morale = max(0, unit.morale - UNPAID_MORALE * missing * share)
        if first:
            self._tell(tag, f"The army's money has run out: the soldiers' pay is only {int(100 * (1 - missing))}% "
                            f"paid and their morale falls until it comes.")

    def requisition_consequences(self):
        player = self.sim.people_manager.get_player() if hasattr(self.sim.people_manager, "get_player") else None
        player_root = self._root(getattr(self.sim, "player_nation", None))
        for tag, taken in sorted(self.requisitions.items()):
            total = 0
            for owner_id, points in sorted(taken.items()):
                owner = self._person(owner_id)
                if owner is None or points <= 0:
                    continue
                total += points
                if self._root(tag) == player_root and player is not None and owner.id != player.id:
                    drop = min(REQUISITION_OPINION_MAX, max(REQUISITION_OPINION_MIN, int(points // REQUISITION_OPINION_PER)))
                    owner.opinion_modifiers.setdefault(player.id, []).append(
                        ["Requisitioned my goods", -drop, REQUISITION_MONTHS])
                else:
                    owner.loyalty = max(0, owner.loyalty - min(5, 1 + int(points // 10000)))
            if total:
                self._tell(tag, f"With no money left the army requisitioned {self.money(tag, total)} of goods "
                                f"this month from {len(taken)} owners: they won't forget it.")
        self.requisitions = {}

    # --- What the army takes is paid for (daily) ------------------------------------------------------

    def _pay_owner(self, payer, owner_id, cost, province, margin):
        """The army pays an owner for goods; with no money it requisitions them."""
        if cost <= 0 or not owner_id:
            return
        book = self.ledger(payer)
        funds = self.army_funds.get(payer, 0)
        if funds >= cost:
            self.army_funds[payer] = funds - cost
            book["procurement"] += cost
            owner = self._person(owner_id)
            if owner is not None:
                profit = cost * margin
                tax = profit * float(self.taxes(province.controller).get("profit_tax", 0))
                owner.wealth = getattr(owner, "wealth", 0) + profit - tax
                self._collect(province.controller, "taxes", tax)
        else:
            book["requisitioned"] += cost
            taken = self.requisitions.setdefault(payer, {})
            taken[owner_id] = taken.get(owner_id, 0) + cost

    def settle_procurement(self):
        types = getattr(self.sim, "equipment_types", {}) or {}
        for province in self._provinces():
            payer = province.controller
            if not payer:
                continue
            for what, kind, price in (("bill_suply", 3, "supply"), ("bill_food", 4, "food")):
                amount = int(getattr(province, what, 0) or 0)
                if amount <= 0:
                    continue
                setattr(province, what, 0)
                makers = [b for b in province.buildings if b.building_type == kind and getattr(b, "owner_id", STATE)]
                weights = [max(0.01, b.production_factor()) for b in makers]
                total_weight = sum(weights)
                for item, weight in zip(makers, weights):
                    cost = amount * self.price(price) * weight / total_weight
                    self._pay_owner(payer, item.owner_id, cost, province,
                                    float(self.building_info(kind).get("margin", 0)))
            for item in sorted(province.buildings, key=lambda b: b.building_id):
                ammo = int(getattr(item, "bill_ammo", 0) or 0)
                pieces = dict(getattr(item, "bill_equipment", {}) or {})
                if not ammo and not pieces:
                    continue
                item.bill_ammo = 0
                item.bill_equipment = {}
                cost = ammo * self.price("ammo")
                for equipment_id, count in sorted(pieces.items()):
                    kind = types.get(equipment_id)
                    cost += count * (kind.cost if kind is not None else 100) * self.price("equipment_point")
                self._pay_owner(payer, getattr(item, "owner_id", STATE), cost, province,
                                float(self.building_info(item.building_type).get("margin", 0)))

    # --- Weapons bought abroad --------------------------------------------------------------------

    def foreign_equipment(self):
        """Equipment made by the foreign powers that sell to us: [(EquipmentType, market tag)]."""
        types = getattr(self.sim, "equipment_types", {}) or {}
        year = getattr(self.sim, "current_year", 1904)
        markets = self.markets()
        return [(item, item.country_prod) for item in sorted(types.values(), key=lambda e: e.id)
                if item.country_prod in markets and item.year <= year]

    def import_price(self, item):
        market = self.markets().get(item.country_prod, {})
        return item.cost * self.price("equipment_point") * float(market.get("arms_markup", 1.5))

    def equipment_tons(self, item, count):
        weights = self.data.get("equipment_tons", {})
        return float(weights.get(str(item.type), 0.01)) * count

    def place_order(self, tag, equipment_id, count):
        """The army buys weapons abroad, paid now; a merchant ship of the nation brings them.
        Returns (ok, text)."""
        types = getattr(self.sim, "equipment_types", {}) or {}
        item = types.get(equipment_id)
        count = int(count)
        if item is None or count <= 0:
            return False, "Nothing to buy."
        if item.country_prod not in self.markets():
            return False, f"{item.name} isn't sold abroad."
        cost = self.import_price(item) * count
        funds = self.army_funds.get(tag, 0)
        if funds < cost:
            return False, f"The army has {self.money(tag, funds)}; {count:,} {item.name} cost {self.money(tag, cost)}."
        self.army_funds[tag] = funds - cost
        self.ledger(tag)["imports"] += cost
        order = {"id": self.next_order, "nation": tag, "equipment": item.id, "count": count,
                 "market": item.country_prod, "cost": int(cost), "status": "waiting", "ship": None,
                 "ordered": self._date(), "delivered_to": None}
        self.next_order += 1
        self.orders.append(order)
        self._tell(tag, f"Ordered {count:,} {item.name} in {self.market_name(item.country_prod)} for "
                        f"{self.money(tag, cost)}: a ship will bring them.", player=False)
        return True, (f"Ordered {count:,} {item.name} from {self.market_name(item.country_prod)} "
                      f"for {self.money(tag, cost)}. Our next ship there brings them.")

    def orders_of(self, tag):
        root = self._root(tag)
        return [o for o in self.orders if self._root(o["nation"]) == root]

    def _waiting_orders(self, root, market=None):
        return [o for o in self.orders if o["status"] == "waiting" and self._root(o["nation"]) == root
                and (market is None or o["market"] == market)]

    # --- Merchant voyages -------------------------------------------------------------------------
    # Under way a merchant sails in a task force of its own (mission "trade", named after the ship):
    # it shows on the map, others can see it, and enemy warships can hunt it, sink it or take it as a
    # prize like any ship. It answers to its owner: neither the player nor the navy's AI orders it.
    # Beyond the edge of the map it is out of its task force, ABROAD.

    def _exits(self):
        return {int(k): v for k, v in self.data.get("exits", {}).items()}

    def _route(self, ship, destination, start=None):
        navy = self._navy()
        if navy is None or destination is None:
            return None
        return navy.path(ship, destination, start=start)

    def _step_hours(self, ship):
        navy = self._navy()
        return navy.step_hours(ship) if navy is not None else 6

    def _fuel_for(self, ship, steps):
        return ship.fuel_per_hour(ship.speed) * (self._step_hours(ship) * steps + navy_module.STEAM_HOURS)

    def market_factor(self, market):
        """How the market's prices stand: 1 while it takes less than its demand, falling past it."""
        demand = float(self.markets().get(market, {}).get("demand", 0) or 0)
        if demand <= 0:
            return 1.0
        return 1.0 / (1.0 + float(self.market_sold.get(market, 0)) / demand)

    def market_value(self, cargo, market):
        """What the cargo sells for in a market (points)."""
        buys = self.markets().get(market, {}).get("buys", {})
        return self.market_factor(market) * sum(tons * self.good_price(good) * float(buys.get(good, 0))
                                                for good, tons in cargo.items())

    def best_market(self, ship, cargo, start):
        """The market that pays most a day for the cargo, among those the ship can reach."""
        best, best_rate = None, 0
        for market, info in sorted(self.markets().items()):
            route = self._route(ship, int(info["exit"]), start=start)
            if route is None:
                continue
            days = 2 * int(info.get("days", 20)) + int(self.data.get("days_in_port", 4)) \
                + 2 * len(route) * self._step_hours(ship) / 24
            rate = self.market_value(cargo, market) / max(1.0, days)
            if rate > best_rate:
                best, best_rate = market, rate
        return best

    def merchants_day(self):
        """Ships abroad count the days of their voyage; idle merchants look for a cargo."""
        navy = self._navy()
        if navy is None:
            return
        for ship_id, voyage in sorted(self.voyages.items()):
            if voyage["stage"] != ABROAD:
                continue
            ship = navy.ships.get(ship_id)
            if ship is None or self._root(ship.nation) != voyage["nation"]:
                self._lose(ship_id, ship)
                continue
            ship.supply = 100                 # victualled abroad
            voyage["abroad_days"] += 1
            days = int(self.markets().get(voyage["market"], {}).get("days", 20))
            if voyage["abroad_days"] == days:
                self._trade_abroad(ship, voyage)
            if voyage["abroad_days"] >= 2 * days + int(self.data.get("days_in_port", 4)):
                self._head_home(ship, voyage)    # back at the edge of the map (it retries daily if it can't)
        for ship in sorted(navy.ships.values(), key=lambda s: s.id):
            if ship.id not in self.voyages and self._can_trade(ship):
                self.plan_voyage(ship)

    def _can_trade(self, ship):
        navy = self._navy()
        return (ship.civilian and not ship.tf_id and ship.status == navy_module.DOCKED and ship.cargocapacity > 0
                and not getattr(ship, "landed_unit", None) and ship.can_sail()
                and navy.port_standing(ship.nation, ship.location) == navy_module.HOME)

    def _stock_ports(self, root):
        return sorted(((self.port_tons(p), p) for p in self.port_stock
                       if self._root(self._port_controller(p)) == root and self.port_tons(p) > 0), reverse=True)

    def _port_controller(self, port):
        province = self._province(port)
        return getattr(province, "controller", None)

    def plan_voyage(self, ship):
        """A merchant in an own port goes when there is a cargo worth carrying or weapons to fetch."""
        root = self._root(ship.nation)
        capacity = float(ship.cargocapacity)
        least = max(MIN_LOAD_TONS, capacity * MIN_LOAD_SHARE)
        orders = [o for o in self._waiting_orders(root) if not o["ship"]]
        load_port = None
        if self.port_tons(ship.location) >= least:
            load_port = ship.location
        else:
            for tons, port in self._stock_ports(root):
                if tons >= least and self._route(ship, port) is not None and not self._port_claimed(port, tons, least):
                    load_port = port
                    break
        if load_port is None and not orders:
            return False
        if load_port is not None and load_port != ship.location:
            voyage = self._new_voyage(ship, FETCH, None)
            voyage["load_port"] = load_port
            if not self._launch(ship, voyage, load_port):
                return False
            self.voyages[ship.id] = voyage
            return True
        return self._set_out(ship, orders, load_here=load_port == ship.location)

    def _port_claimed(self, port, tons, least):
        """Other ships already sail to load there, and would leave too little."""
        claimed = sum(1 for v in self.voyages.values() if v["stage"] == FETCH and v.get("load_port") == port)
        return claimed and tons < least * (claimed + 1)

    def _new_voyage(self, ship, stage, market):
        return {"ship": ship.id, "name": ship.name, "nation": self._root(ship.nation), "stage": stage,
                "market": market, "cargo": {}, "load_port": None, "abroad_days": 0, "equipment": {},
                "orders": [], "coal": 0.0, "duty_paid": 0.0, "tf": None, "dest": None, "stuck": False,
                "started": self._date()}

    def _load_exports(self, ship, port):
        """Load what the port has, up to the hold; the export duty goes to the port's nation."""
        stock = self.port_stock.get(port, {})
        have = sum(stock.values())
        if have <= 0:
            return {}, 0.0
        take = min(have, float(ship.cargocapacity))
        cargo = {}
        for good in sorted(stock):
            tons = stock[good] * take / have
            if tons > 0:
                cargo[good] = tons
                stock[good] -= tons
        self.port_stock[port] = {g: t for g, t in stock.items() if t > 1e-6}
        tag = self._port_controller(port)
        value = sum(tons * self.good_price(g) for g, tons in cargo.items())
        duty = value * float(self.taxes(tag).get("export_duty", 0))
        self._collect(tag, "duties", duty)
        return cargo, duty

    def _set_out(self, ship, orders, load_here=True):
        """Load here (if there are goods) and sail for the exit of the best market."""
        cargo, duty = self._load_exports(ship, ship.location) if load_here else ({}, 0.0)
        market = None
        if orders:
            market = orders[0]["market"]
            if self._route(ship, int(self.markets()[market]["exit"])) is None:
                market = None
        if market is None and cargo:
            market = self.best_market(ship, cargo, ship.location)
        voyage = self.voyages.get(ship.id) or self._new_voyage(ship, OUTBOUND, market)
        voyage.update({"stage": OUTBOUND, "market": market, "cargo": cargo, "duty_paid": duty})
        if market is None or not self._launch(ship, voyage, int(self.markets()[market]["exit"])):
            self._unload_exports(ship.location, cargo)
            self.voyages.pop(ship.id, None)
            return False
        for order in self._waiting_orders(self._root(ship.nation), market):
            if not order["ship"]:
                order["ship"] = ship.id
                voyage["orders"].append(order["id"])
        self.voyages[ship.id] = voyage
        tons = sum(cargo.values())
        what = f"{tons:,.0f} t of exports" if tons else "an empty hold"
        self._tell(ship.nation, f"The {ship.name} sails from {self._name(ship.location)} for "
                                f"{self.market_name(market)} with {what}.", player=False)
        return True

    def _unload_exports(self, port, cargo):
        if not cargo:
            return
        stock = self.port_stock.setdefault(port, {})
        for good, tons in cargo.items():
            stock[good] = stock.get(good, 0) + tons

    def _name(self, province_id):
        navy = self._navy()
        return navy.province_name(province_id) if navy is not None else str(province_id)

    def _launch(self, ship, voyage, destination):
        """Put the ship in a task force of its own and sail it for destination. False (and the ship
        stays where it is, out of any task force) if it can't go."""
        navy = self._navy()
        tf = navy.tf_of(ship)
        if tf is None:
            in_port = not navy.is_water(ship.location)
            tf = navy._new_tf(ship.nation, [ship], ship.location, navy_module.TRADE)
            tf.status = navy_module.DOCKED if in_port else navy_module.AT_SEA
            tf.name, tf.automatic = ship.name, False
            navy._sync(tf)
        voyage["tf"], voyage["dest"] = tf.id, destination
        tf.returning, tf.hunt_target = False, None
        route = navy.order_move(tf.id, destination)
        if route or tf.location == destination:
            tf.manual = True
            return True
        self._dock(ship, navy_module.DOCKED if not navy.is_water(ship.location) else navy_module.AT_SEA)
        return False

    def _dock(self, ship, status):
        """Out of its task force: in port, or beyond the map (ABROAD)."""
        navy = self._navy()
        tf = navy.tf_of(ship)
        if tf is not None:
            navy._dissolve(tf, status)
        ship.status = status
        ship.current_speed = 0.0

    def hourly_tick(self):
        """Watch the merchants under way: arrived, back from a fight, sunk or taken."""
        if not self.ready or not self.voyages:
            return
        navy = self._navy()
        if navy is None:
            return
        for ship_id, voyage in sorted(self.voyages.items()):
            if voyage["stage"] == ABROAD:
                continue
            ship = navy.ships.get(ship_id)
            if ship is None or not ship.civilian or self._root(ship.nation) != voyage["nation"]:
                self._lose(ship_id, ship)          # sunk, or taken as a prize
                continue
            tf = navy.tf_of(ship)
            if tf is None:
                if ship.location == voyage["dest"]:
                    self._arrive(ship, voyage)
                elif not self._launch(ship, voyage, voyage["dest"]):
                    self._stuck(ship, voyage)
                continue
            if navy.in_battle(tf):
                continue
            if tf.id != voyage["tf"]:              # got away from a battle in a force of its own
                tf.mission, tf.name = navy_module.TRADE, ship.name
                voyage["tf"] = tf.id
            if tf.route:
                if tf.route[-1] != voyage["dest"]:   # sent home after a fight: on with the voyage
                    self._launch(ship, voyage, voyage["dest"])
                continue
            if tf.status == navy_module.RAISING_STEAM:
                continue
            if tf.location == voyage["dest"]:
                self._arrive(ship, voyage)
            elif not self._launch(ship, voyage, voyage["dest"]):
                self._stuck(ship, voyage)

    def _stuck(self, ship, voyage):
        if not voyage.get("stuck"):
            voyage["stuck"] = True
            navy = self._navy()
            why = navy.refusal if navy is not None and navy.refusal else "it has no way on"
            self._tell(ship.nation, f"The {ship.name} is held off {self._name(ship.location)}: {why}")

    def _arrive(self, ship, voyage):
        navy = self._navy()
        voyage["stuck"] = False
        if voyage["stage"] == FETCH:
            self._dock(ship, navy_module.DOCKED)
            if navy.port_standing(ship.nation, ship.location) != navy_module.HOME:
                self._head_home(ship, voyage)
                return
            orders = [o for o in self._waiting_orders(voyage["nation"]) if not o["ship"]]
            if not self._set_out(ship, orders):
                self.voyages.pop(ship.id, None)    # nothing left to load: it stays here
            return
        if voyage["stage"] == OUTBOUND:
            self._dock(ship, navy_module.ABROAD)   # over the edge of the map
            voyage["stage"] = ABROAD
            voyage["abroad_days"] = 0
            return
        if voyage["stage"] == INBOUND:
            if navy.is_water(ship.location) or navy.port_standing(ship.nation, ship.location) != navy_module.HOME:
                self._head_home(ship, voyage)      # the port fell to the enemy meanwhile
                return
            self._dock(ship, navy_module.DOCKED)
            self._unload_home(ship, voyage)

    def _trade_abroad(self, ship, voyage):
        """In the foreign port: sell the cargo, buy coal and the weapons ordered there."""
        market = voyage["market"]
        info = self.markets().get(market, {})
        owner = self._person(getattr(ship, "owner_id", STATE))
        cargo = voyage["cargo"]
        sale = self.market_value(cargo, market)
        self.market_sold[market] = self.market_sold.get(market, 0) + sum(cargo.values())
        bought_home = sum(t * self.good_price(g) for g, t in cargo.items()) * float(self.data.get("home_price_share", 0.6))
        if owner is not None:
            owner.wealth = getattr(owner, "wealth", 0) + sale - bought_home - voyage.get("duty_paid", 0)
        if cargo:
            goods = ", ".join(f"{t:,.0f} t {self.good_name(g).lower()}" for g, t in sorted(cargo.items()))
            self._tell(ship.nation, f"The {ship.name} sold {goods} in {self.market_name(market)} for "
                                    f"{self.money(ship.nation, sale)}.", player=False)
        voyage["cargo"] = {}
        room = float(ship.cargocapacity)
        types = getattr(self.sim, "equipment_types", {}) or {}
        for order in [o for o in self.orders if o["id"] in voyage["orders"]]:
            item = types.get(order["equipment"])
            if item is None:
                continue
            tons = self.equipment_tons(item, order["count"])
            if tons > room and room < float(ship.cargocapacity):
                order["ship"] = None                # no room left: the next ship takes it
                voyage["orders"].remove(order["id"])
                continue
            room -= tons
            order["status"] = "shipping"
            voyage["equipment"][order["equipment"]] = voyage["equipment"].get(order["equipment"], 0) + order["count"]
        coal = max(0.0, room)
        voyage["coal"] = coal
        if owner is not None:
            owner.wealth = owner.wealth - coal * float(info.get("coal", 10))
        ship.fuel = float(ship.fuelCapacity)        # bunkered abroad

    def _home_port(self, ship, start=None):
        """The ship's home port, or the nearest own port it can reach if that one is lost."""
        navy = self._navy()
        if navy.port_standing(ship.nation, ship.home) == navy_module.HOME and self._route(ship, ship.home, start) is not None:
            return ship.home
        best = None
        for province in self._provinces():
            port = province.province_id
            if not self.is_port(port) or navy.port_standing(ship.nation, port) != navy_module.HOME:
                continue
            route = self._route(ship, port, start)
            if route is not None and (best is None or len(route) < best[0]):
                best = (len(route), port)
        return best[1] if best else None

    def _head_home(self, ship, voyage):
        port = self._home_port(ship)
        if port is not None and port == ship.location:
            self._dock(ship, navy_module.DOCKED)
            self._unload_home(ship, voyage)
            return
        was = voyage["stage"]
        voyage["stage"] = INBOUND
        if port is None or not self._launch(ship, voyage, port):
            if was == ABROAD:
                voyage["stage"] = ABROAD          # still beyond the map: it tries again tomorrow
                ship.status = navy_module.ABROAD
            else:
                self._stuck(ship, voyage)

    def _unload_home(self, ship, voyage):
        port = ship.location
        province = self._province(port)
        tag = getattr(province, "controller", ship.nation)
        owner = self._person(getattr(ship, "owner_id", STATE))
        coal = float(voyage.get("coal", 0))
        if coal > 0 and province is not None:
            province.fuel = int(getattr(province, "fuel", 0) + coal)
            value = coal * self.good_price("coal")
            duty = value * float(self.taxes(tag).get("import_duty", 0))
            self._collect(tag, "duties", duty)
            if owner is not None:
                owner.wealth = owner.wealth + value - duty
        self._unload_exports(port, voyage.get("cargo"))     # never sold: back in store
        self._deliver_orders(ship, voyage, province)
        self.voyages.pop(ship.id, None)

    def _deliver_orders(self, ship, voyage, province):
        types = getattr(self.sim, "equipment_types", {}) or {}
        for order in [o for o in self.orders if o["id"] in voyage["orders"]]:
            if order["status"] != "shipping":
                order["ship"] = None
                continue
            item = types.get(order["equipment"])
            stored = province.add_equipment(order["equipment"], order["count"]) if province is not None else 0
            where = province
            if stored < order["count"]:
                capital = self._capital_of(order["nation"])
                if capital is not None:
                    stored += capital.add_equipment(order["equipment"], order["count"] - stored)
                    where = capital
            order["status"] = "delivered" if stored >= order["count"] else "partly delivered"
            order["delivered_to"] = getattr(where, "province_id", None)
            name = item.name if item is not None else f"#{order['equipment']}"
            self._tell(order["nation"], f"The {ship.name} brought {order['count']:,} {name} from "
                                        f"{self.market_name(order['market'])} to {getattr(where, 'name', '?')}.")

    def _capital_of(self, tag):
        nation = self.sim.nation_manager.get_nation(tag) if self.sim.nation_manager is not None else None
        capital_id = nation.return_capital_id_int() if nation is not None else None
        return self._province(capital_id) if capital_id is not None else None

    def _lose(self, ship_id, ship=None):
        """The ship was sunk or taken: its cargo and the weapons aboard are lost; orders it had not
        loaded yet wait for another ship."""
        voyage = self.voyages.pop(ship_id, None)
        if voyage is None:
            return
        taken = ship is not None and ship.id in getattr(self._navy(), "ships", {})
        lost = []
        types = getattr(self.sim, "equipment_types", {}) or {}
        for order in self.orders:
            if order["id"] not in voyage["orders"] or order["status"] in ("delivered", "partly delivered"):
                continue
            order["ship"] = None
            if order["status"] == "shipping":
                order["status"] = "lost"
                item = types.get(order["equipment"])
                lost.append(f"{order['count']:,} {item.name if item else '?'}")
        if taken:
            ship.owner_id = STATE                  # a prize: the captor's state's now
        what = "taken by the enemy" if taken else "sunk"
        text = f"The merchant ship {voyage['name']} was {what}"
        if lost:
            text += f", and with it {', '.join(lost)} bought abroad"
        self._tell(voyage["nation"], text + ".")

    # --- Reports ---------------------------------------------------------------------------------

    def voyage_text(self, ship_id):
        voyage = self.voyages.get(ship_id)
        if voyage is None:
            return "In port"
        stage = STAGE_LABELS.get(voyage["stage"], voyage["stage"])
        market = self.market_name(voyage["market"]) if voyage.get("market") else ""
        if voyage["stage"] == ABROAD:
            days = int(self.markets().get(voyage["market"], {}).get("days", 20))
            left = 2 * days + int(self.data.get("days_in_port", 4)) - voyage["abroad_days"]
            return f"Abroad: {market}, back at the edge of the map in {max(0, left)} days"
        if voyage["stage"] == FETCH:
            return f"{stage} at {self._name(voyage.get('load_port'))}"
        return f"{stage}{' for ' + market if voyage['stage'] == OUTBOUND else ''}"

    def richest(self, tag, count=10):
        people = [p for p in self._people() if p.alive and self._root(p.nation) == self._root(tag)]
        return sorted(people, key=lambda p: (-int(getattr(p, "wealth", 0) or 0), p.id))[:count]
