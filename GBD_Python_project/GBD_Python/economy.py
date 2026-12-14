"""The economy: who owns what, what it earns, taxes, the army's money and trade beyond the map.

Data in QgizFiles/economy.json. Money is kept as whole points (one point is a Uruguayan gold peso
of 1904) and shown in each nation's own currency (`money()`).

- Ownership: every building has an owner (`building.owner_id`): a character (estancias,
  industries, warehouses, the commerce of a city) or the state (0: ports, shipyards, army bases,
  forts). Merchant ships are owned by characters too (`ship.owner_id`). At the start each
  province's private buildings go to its notables, politicians and engineers, weighted by
  influence; when an owner dies an heir of the same family takes them, or another notable.
- Monthly: each building makes its value (level x efficiency x health, less in a province at war
  or occupied). The owner keeps the margin as profit and pays the profit tax to whoever controls
  the province; a state building brings in its value and costs its upkeep. An estancia also
  sends export goods to the nearest own port it can reach by land; the exporters there pay the
  owner part of their price (home_price_share) as long as the port's stores have room.
- The government hands the army a share of the month's revenue (army_share). The army pays its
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
import math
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

# Voyage stages.
FETCH, OUTBOUND, ABROAD, INBOUND = "fetch", "out", "abroad", "in"
STAGE_LABELS = {FETCH: "Sailing to load", OUTBOUND: "Outbound", ABROAD: "Abroad", INBOUND: "Homeward"}

LEDGER_KEYS = ("taxes", "duties", "customs", "state_income", "upkeep", "government", "army_grant", "payroll",
               "unpaid_pay", "procurement", "requisitioned", "imports", "export_tons", "unsold_tons", "foreign_tons")


def load_data(path=ECONOMY_JSON):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def new_ledger():
    return {key: 0 for key in LEDGER_KEYS}


class EconomyManager(Saveable):
    SAVE_KIND = "economy"
    NOT_SAVED = {"data": "economy.json, loaded by every new game"}

    def save_key(self):
        return "economy"

    def after_load(self, ctx=None):
        self.data = load_data()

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
        self.market_sold = {}       # market tag -> tons sold there lately (halved each month)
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
        return merged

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

    # --- Monthly ---------------------------------------------------------------------------------

    def monthly_tick(self):
        if not self.ready:
            return
        self.inherit()
        for tag in self.nations():
            self.ledger(tag)
        for province in self._provinces():
            tag = province.controller
            if not tag:
                continue
            book = self.ledger(tag)
            for item in sorted(province.buildings, key=lambda b: b.building_id):
                result = self.building_month(province, item)
                owner = self._person(getattr(item, "owner_id", STATE))
                if owner is None:
                    self.treasury[tag] = self.treasury.get(tag, 0) + result["value"] - result["upkeep"]
                    book["state_income"] += result["value"]
                    book["upkeep"] += result["upkeep"]
                    continue
                profit = result["profit"]
                if result["export_tons"] > 0:
                    taken, _ = self.deliver_exports(province, result["export_tons"])
                    book["export_tons"] += taken
                    unsold = result["export_tons"] - taken
                    if unsold > 0:
                        book["unsold_tons"] += unsold
                        lost = result["export_paid"] * unsold / result["export_tons"]
                        profit -= lost * float(self.building_info(item.building_type).get("margin", 0))
                tax = max(0.0, profit) * float(self.taxes(tag).get("profit_tax", 0))
                owner.wealth = int(getattr(owner, "wealth", 0) + profit - tax)
                self.treasury[tag] = self.treasury.get(tag, 0) + tax
                book["taxes"] += tax
        self.customs()
        self.foreign_shipping()
        for tag in self.nations():
            book = self.ledger(tag)
            revenue = book["taxes"] + book["duties"] + book["customs"] + book["state_income"]
            grant = int(max(0, revenue) * float(self.taxes(tag).get("army_share", 0)))
            spent = int(max(0, revenue) * float(self.taxes(tag).get("government_share", 0)))
            self.treasury[tag] = int(self.treasury.get(tag, 0) - grant - spent)
            self.army_funds[tag] = int(self.army_funds.get(tag, 0) + grant)
            book["army_grant"] += grant
            book["government"] += spent
            self.pay_soldiers(tag)
        self.market_sold = {m: tons / 2 for m, tons in sorted(self.market_sold.items()) if tons >= 1}
        self.requisition_consequences()
        self.last_month = {tag: {k: int(v) for k, v in book.items()} for tag, book in self.month.items()}
        self.month = {}

    def customs(self):
        """Duties on everything else the people buy from abroad, by head; half in a province cut
        off from its ports, less where there is fighting."""
        for province in self._provinces():
            tag = province.controller
            if not tag:
                continue
            rate = float(self.taxes(tag).get("customs_per_head", 0))
            amount = int(getattr(province, "population", 0) or 0) * rate
            if self.export_port(province) is None:
                amount *= 0.5
            combat = getattr(self.sim, "combat", None)
            if combat is not None and province.province_id in getattr(combat, "battles", {}):
                amount *= WAR_FACTOR
            self.treasury[tag] = self.treasury.get(tag, 0) + amount
            self.ledger(tag)["customs"] += amount

    def foreign_shipping(self):
        """The foreign lines and tramps calling at the ports take what our own ships leave."""
        per_level = float(self.data.get("foreign_tons_per_level", 0))
        combat = getattr(self.sim, "combat", None)
        for port in sorted(self.port_stock):
            stock = self.port_stock[port]
            have = sum(stock.values())
            tag = self._port_controller(port)
            if have <= 0 or not tag or (combat is not None and port in getattr(combat, "battles", {})):
                continue
            take = min(have, per_level * max(0.5, self.port_level(port)))
            value = 0.0
            for good in sorted(stock):
                tons = stock[good] * take / have
                stock[good] -= tons
                value += tons * self.good_price(good)
            self.port_stock[port] = {g: t for g, t in stock.items() if t > 1e-6}
            duty = value * float(self.taxes(tag).get("export_duty", 0))
            self.treasury[tag] = self.treasury.get(tag, 0) + duty
            book = self.ledger(tag)
            book["duties"] += duty
            book["foreign_tons"] += take

    def inherit(self):
        """A dead owner's buildings and ships go to an heir of the family, else another notable."""
        rng = random.Random(f"gbd-economy-heirs-{self.sim.current_year}-{self.sim.current_month}")
        by_home, by_nation = self._owner_candidates()
        things = []
        for province in self._provinces():
            for item in sorted(province.buildings, key=lambda b: b.building_id):
                things.append((item, province.owner, province.province_id, province.name))
        navy = self._navy()
        if navy is not None:
            for ship in sorted(navy.ships.values(), key=lambda s: s.id):
                if ship.civilian:
                    things.append((ship, ship.nation, ship.home, ship.name))
        heirs = {}
        for thing, nation, home, label in things:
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
                    heir.wealth = int(getattr(heir, "wealth", 0) + max(0, getattr(owner, "wealth", 0)))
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
        units = [u for u in self.sim._all_units() if getattr(u, "nation", None) == tag]
        return sum(self.unit_pay(u) for u in units), units

    def pay_soldiers(self, tag):
        due, units = self.payroll(tag)
        if due <= 0:
            return
        book = self.ledger(tag)
        funds = self.army_funds.get(tag, 0)
        paid = min(due, max(0, funds))
        self.army_funds[tag] = int(funds - paid)
        book["payroll"] += paid
        unpaid = due - paid
        if unpaid <= 0:
            return
        book["unpaid_pay"] += unpaid
        share = unpaid / due
        for unit in sorted(units, key=lambda u: str(u.id)):
            if hasattr(unit, "morale"):
                unit.morale = max(0, unit.morale - UNPAID_MORALE * share)
        self._tell(tag, f"The army could pay only {int(100 * (1 - share))}% of the soldiers' pay this month "
                        f"({self.money(tag, unpaid)} owed): morale falls.")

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

    # --- Daily: what the army takes is paid for ----------------------------------------------------

    def daily_tick(self):
        if not self.ready:
            return
        self.settle_procurement()
        self.merchants_day()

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
                owner.wealth = int(getattr(owner, "wealth", 0) + profit - tax)
                self.treasury[province.controller] = self.treasury.get(province.controller, 0) + tax
                book["taxes"] += tax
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

    def _exits(self):
        return {int(k): v for k, v in self.data.get("exits", {}).items()}

    def _route(self, ship, destination, start=None):
        navy = self._navy()
        if navy is None:
            return None
        return navy.path(ship, destination, start=start)

    def _step_hours(self, ship):
        navy = self._navy()
        return navy.step_hours(ship) if navy is not None else 6

    def _fuel_for(self, ship, steps):
        return ship.fuel_per_hour(ship.speed) * self._step_hours(ship) * steps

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
        navy = self._navy()
        if navy is None:
            return
        for ship_id, voyage in sorted(self.voyages.items()):
            ship = navy.ships.get(ship_id)
            if ship is None or not ship.civilian:
                self._end_voyage(ship_id, lost=True)
                continue
            if voyage["stage"] == ABROAD:
                ship.supply = 100                 # victualled abroad
                voyage["abroad_days"] += 1
                market = self.markets().get(voyage["market"], {})
                days = int(market.get("days", 20))
                if voyage["abroad_days"] == days:
                    self._trade_abroad(ship, voyage)
                if voyage["abroad_days"] >= 2 * days + int(self.data.get("days_in_port", 4)):
                    self._come_home(ship, voyage)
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
        """A merchant in its home port goes when there is a cargo worth carrying or weapons to fetch."""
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
            route = self._route(ship, load_port)
            if not route or ship.fuel < self._fuel_for(ship, len(route)):
                return False
            self.voyages[ship.id] = self._new_voyage(ship, FETCH, route, None)
            self.voyages[ship.id]["load_port"] = load_port
            self._sail(ship)
            return True
        return self._set_out(ship, orders, load_here=load_port == ship.location)

    def _port_claimed(self, port, tons, least):
        """Another ship already sails to load there, and would leave too little."""
        claimed = sum(1 for v in self.voyages.values() if v["stage"] == FETCH and v.get("load_port") == port)
        return claimed and tons < least * (claimed + 1)

    def _new_voyage(self, ship, stage, route, market):
        return {"ship": ship.id, "stage": stage, "route": list(route), "hours": self._step_hours(ship),
                "market": market, "cargo": {}, "load_port": None, "abroad_days": 0, "equipment": {},
                "orders": [], "coal": 0.0, "duty_paid": 0.0, "started": self._date()}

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
        if tag:
            self.treasury[tag] = self.treasury.get(tag, 0) + duty
            self.ledger(tag)["duties"] += duty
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
        if market is None:
            self._unload_exports(ship.location, cargo)
            return False
        route = self._route(ship, int(self.markets()[market]["exit"]))
        if not route or ship.fuel < self._fuel_for(ship, len(route)):
            self._unload_exports(ship.location, cargo)
            return False
        voyage = self.voyages.get(ship.id) or self._new_voyage(ship, OUTBOUND, route, market)
        voyage.update({"stage": OUTBOUND, "route": list(route), "hours": self._step_hours(ship),
                       "market": market, "cargo": cargo, "duty_paid": duty})
        for order in self._waiting_orders(self._root(ship.nation), market):
            if not order["ship"]:
                order["ship"] = ship.id
                voyage["orders"].append(order["id"])
        self.voyages[ship.id] = voyage
        self._sail(ship)
        tons = sum(cargo.values())
        what = f"{tons:,.0f} t of exports" if tons else "an empty hold"
        self._tell(ship.nation, f"The {ship.name} sails from {self._name(ship.location)} for "
                                f"{self.market_name(market)} with {what}.", player=False)
        return True

    def _unload_exports(self, port, cargo):
        stock = self.port_stock.setdefault(port, {})
        for good, tons in cargo.items():
            stock[good] = stock.get(good, 0) + tons

    def _name(self, province_id):
        navy = self._navy()
        return navy.province_name(province_id) if navy is not None else str(province_id)

    def _sail(self, ship):
        ship.status = navy_module.SAILING
        ship.current_speed = ship.speed

    def hourly_tick(self):
        """Merchants under way move a province at a time, burning coal."""
        if not self.ready or not self.voyages:
            return
        navy = self._navy()
        if navy is None:
            return
        for ship_id, voyage in sorted(self.voyages.items()):
            if voyage["stage"] not in (FETCH, OUTBOUND, INBOUND) or not voyage["route"]:
                continue
            ship = navy.ships.get(ship_id)
            if ship is None:
                continue
            ship.fuel = max(0.0, ship.fuel - ship.fuel_per_hour(ship.speed))
            voyage["hours"] -= 1
            if voyage["hours"] > 0:
                continue
            ship.location = voyage["route"].pop(0)
            voyage["hours"] = self._step_hours(ship)
            if not voyage["route"]:
                self._arrive(ship, voyage)

    def _arrive(self, ship, voyage):
        navy = self._navy()
        if voyage["stage"] == FETCH:
            ship.status = navy_module.DOCKED
            ship.current_speed = 0.0
            if navy.port_standing(ship.nation, ship.location) != navy_module.HOME:
                self._head_home(ship, voyage)
                return
            orders = [o for o in self._waiting_orders(self._root(ship.nation)) if not o["ship"]]
            if not self._set_out(ship, orders):
                del self.voyages[ship.id]          # nothing left to load: it stays here
            return
        if voyage["stage"] == OUTBOUND:
            voyage["stage"] = ABROAD
            voyage["abroad_days"] = 0
            ship.status = navy_module.ABROAD
            ship.current_speed = 0.0
            return
        if voyage["stage"] == INBOUND:
            if navy.port_standing(ship.nation, ship.location) != navy_module.HOME:
                self._head_home(ship, voyage)       # the port fell to the enemy meanwhile
                return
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
            owner.wealth = int(getattr(owner, "wealth", 0) + sale - bought_home - voyage.get("duty_paid", 0))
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
            owner.wealth = int(owner.wealth - coal * float(info.get("coal", 10)))
        ship.fuel = float(ship.fuelCapacity)        # bunkered abroad

    def _come_home(self, ship, voyage):
        exit_province = ship.location
        self._head_home(ship, voyage, start=exit_province)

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

    def _head_home(self, ship, voyage, start=None):
        port = self._home_port(ship, start)
        route = self._route(ship, port, start) if port is not None else None
        if not route:
            if port == ship.location:
                self._unload_home(ship, voyage)
                return
            # Nowhere to go: it waits where it is (abroad, or off a lost port) and tries again.
            voyage["stage"] = ABROAD if voyage["stage"] == ABROAD else voyage["stage"]
            voyage["route"] = []
            return
        voyage["stage"] = INBOUND
        voyage["route"] = list(route)
        voyage["hours"] = self._step_hours(ship)
        self._sail(ship)

    def _unload_home(self, ship, voyage):
        port = ship.location
        province = self._province(port)
        tag = getattr(province, "controller", ship.nation)
        ship.status = navy_module.DOCKED
        ship.current_speed = 0.0
        owner = self._person(getattr(ship, "owner_id", STATE))
        coal = float(voyage.get("coal", 0))
        if coal > 0 and province is not None:
            province.fuel = int(getattr(province, "fuel", 0) + coal)
            value = coal * self.good_price("coal")
            duty = value * float(self.taxes(tag).get("import_duty", 0))
            self.treasury[tag] = self.treasury.get(tag, 0) + duty
            self.ledger(tag)["duties"] += duty
            if owner is not None:
                owner.wealth = int(owner.wealth + value - duty)
        if cargo := voyage.get("cargo"):
            self._unload_exports(port, cargo)       # never sold: back in store
        self._deliver_orders(ship, voyage, province)
        del self.voyages[ship.id]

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

    def _end_voyage(self, ship_id, lost=False):
        voyage = self.voyages.pop(ship_id, None)
        if voyage is None:
            return
        for order in self.orders:
            if order["id"] in voyage["orders"] and order["status"] != "delivered":
                order["ship"] = None
                if order["status"] == "shipping":
                    order["status"] = "waiting"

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
