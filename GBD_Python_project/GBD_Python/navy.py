"""The navies: ships, naval HQs where admirals sit, and their captains and officers.

Loaded from QgizFiles/starting_ships.json. Ships are kept apart from the army's units, so
land combat, supply, the war AI and incursions never see them.

* A ship sails the water provinces like a unit marches the land, a province at a time
  (step_hours: faster ships take fewer hours). It starts and ends in a coastal province (a
  port) or at sea. A docked ship raises steam first (STEAM_HOURS); one already at sea sails
  at once. It can't enter water shallower than its draft (the "depth" table in the data).
* A ship has a captain and officers; a naval HQ has an admiral and staff. They are people
  with the job Navy (job 6) and a naval rank (NAVY_RANKS). At the start each navy takes
  them from the adults of its home ports first, then of its other ports, then of the rest
  of its land (a country's states included: Brazil's ships take men from Rio Grande do Sul).

Ship status: DOCKED (in a coastal province), AT_SEA (stopped on water), RAISING_STEAM,
SAILING.
"""
import json
import math
from collections import deque

from gamePaths import DATA_DIR
from savegame import Saveable

DEFAULT_SHIPS_JSON = DATA_DIR / "starting_ships.json"

NAVY_JOB = 6
NAVY_RANKS = ["Lieutenant", "Lieutenant Commander", "Commander", "Captain", "Commodore",
              "Rear Admiral", "Vice Admiral", "Admiral"]
NAVY_RANKS_SHORT = ["Lt.", "Lt. Cdr.", "Cdr.", "Capt.", "Cdre.", "R. Adm.", "V. Adm.", "Adm."]
CAPTAIN_RANK_FOR_CREW = [(80, 0), (200, 1), (400, 2)]   # bigger crews: Captain (3)
ADMIRAL_RANK_FOR_SHIPS = [(3, 4), (6, 5)]                # more ships: Vice Admiral (6)
CREW_PER_OFFICER = 60       # a ship carries one officer for this many men...
MAX_SHIP_OFFICERS = 6       # ...up to this many
HQ_STAFF = 2                # officers on a naval HQ's staff
ADULT_AGE = 18

DOCKED, AT_SEA, RAISING_STEAM, SAILING = 0, 1, 2, 3
STATUS_LABELS = {DOCKED: "Docked", AT_SEA: "At sea", RAISING_STEAM: "Raising steam", SAILING: "Sailing"}
STEAM_HOURS = 6             # a docked ship needs this long before it sails
STEP_MILES = 60             # nautical miles across a water province, about
OPEN_SEA_DEPTH = 99


def rank_name(rank):
    return NAVY_RANKS[rank] if rank is not None and 0 <= rank < len(NAVY_RANKS) else ""


def captain_rank(crew):
    for limit, rank in CAPTAIN_RANK_FOR_CREW:
        if crew <= limit:
            return rank
    return 3


def admiral_rank(ships):
    for limit, rank in ADMIRAL_RANK_FOR_SHIPS:
        if ships <= limit:
            return rank
    return 6


class Ship(Saveable):
    SAVE_KIND = "ship"

    def __init__(self, ship_id, name, ship_class, kind, nation, location, home, hq_id=None, Mcrew=0,
                 crew=0, guns=0, speed=10, draft=3.0, troops=0):
        self.id = str(ship_id)
        self.name = name
        self.ship_class = ship_class
        self.kind = kind
        self.nation = nation
        self.location = location
        self.home = home
        self.hq_id = hq_id
        self.neededCrew = int(Mcrew)       #show minimal crew required.
        self.crew = int(crew)              #optmal crew. 
        self.current_crew = 0              #shows the ammount of crew currently in the ship,
        self.guns = int(guns)       
        self.speed = float(speed)          # knots
        self.draft = float(draft)          # metres
        self.troops = int(troops)          # men it can carry -> turn this into current carrying?
        self.cargo = 0                     #this will carry cargo (supply or equipment)  
        self.ammo = 0                      #this will carry ammo, the ammo and cargo, are part of cargo capacity. therefore the ship can't carry more then its capacity.  
        self.hull = 100                    #ship hull(health)
        self.systems = 100                 #stuff on board that works on the efficency and how usable is the ship 
        self.cargocapacity = 0             #how much the ship can carry 
        self.troopCapacity = 0             #how many troops the ship can carry (crew is included on this so the real value is capacity - crew. and crew can't be bigger than this value.) 
        self.marines = 0                   #how many of the crew are to be marines.
        self.moral = 100   
        self.engine = 100                  #ship's engine(if 100% = 100% speed, also may suffer from reability.)
        self.supply = 100
        self.status = DOCKED
        self.captain_id = 0
        self.officers = []                 # person ids
        self.route = []                    # provinces still to go, next first
        self.hours_left = 0                # until the next province (or until steam is up)

    def label(self):
        return STATUS_LABELS.get(self.status, str(self.status))


class NavalHQ(Saveable):
    SAVE_KIND = "naval_hq"

    def __init__(self, hq_id, name, nation, location):
        self.id = str(hq_id)
        self.name = name
        self.nation = nation
        self.location = location
        self.admiral_id = 0
        self.staff = []                    # person ids


class NavyManager(Saveable):
    SAVE_KIND = "navy"

    def save_key(self):
        return "navy"

    def __init__(self, simulation):
        self.sim = simulation
        self.ships = {}                    # ship id -> Ship
        self.hqs = {}                      # naval HQ id -> NavalHQ
        self.depth = {}                    # water province id -> metres (others are open sea)
        self.refusal = None                # why the last order found no route

    # --- Loading ---------------------------------------------------------------------------

    def load(self, json_path=DEFAULT_SHIPS_JSON):
        try:
            with open(json_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return self
        self.depth = {int(k): float(v) for k, v in data.get("depth", {}).items()}
        for row in data.get("naval_hqs", []):
            hq = NavalHQ(row["id"], row["name"], row["nation"], int(row["location"]))
            self.hqs[hq.id] = hq
        for row in data.get("ships", []):
            ship = Ship(row["id"], row["name"], row.get("class", ""), row.get("kind", "gunboat"), row["nation"],
                        int(row["location"]), int(row.get("home", row["location"])), row.get("hq"),
                        row.get("crew", 0), row.get("guns", 0), row.get("speed", 10), row.get("draft", 3.0),
                        row.get("troops", 0))
            ship.status = DOCKED if not self.is_water(ship.location) else AT_SEA
            self.ships[ship.id] = ship
        return self

    # --- The map ------------------------------------------------------------------------------

    def _province(self, province_id):
        return self.sim.game_map.get_province_by_id(province_id)

    def is_water(self, province_id):
        return self.sim._is_water_province(self._province(province_id))

    def _neighbours(self, province_id):
        return list((self._province(province_id) or {}).get("nearby_provinces", []))

    def is_port(self, province_id):
        """A land province on the water: ships dock there."""
        if province_id is None or self.is_water(province_id) or self._province(province_id) is None:
            return False
        return any(self.is_water(n) for n in self._neighbours(province_id))

    def deep_enough(self, ship, province_id):
        return self.depth.get(province_id, OPEN_SEA_DEPTH) >= ship.draft

    def step_hours(self, ship):
        speed = max(1.0, ship.speed * max(0.2, ship.engine / 100))
        return max(1, math.ceil(STEP_MILES / speed))

    # --- Who -------------------------------------------------------------------------------------

    def ships_of(self, tag):
        return [s for s in self.ships.values() if s.nation == tag]

    def ships_at(self, province_id):
        return [s for s in self.ships.values() if s.location == province_id]

    def ships_of_hq(self, hq_id):
        return [s for s in self.ships.values() if s.hq_id == hq_id]

    def ship_of_person(self, person_id):
        for ship in self.ships.values():
            if ship.captain_id == person_id or person_id in ship.officers:
                return ship
        return None

    def player_commands(self, ship):
        return ship is not None and ship.nation == self.sim.player_nation

    # --- Orders and movement --------------------------------------------------------------------

    def path(self, ship, destination):
        """Water provinces from the ship to the destination (a water province or a port),
        the destination last, or None. Never through water too shallow for the ship."""
        if destination == ship.location:
            return []
        if self._province(destination) is None:
            return None
        to_port = not self.is_water(destination)
        if to_port and not self.is_port(destination):
            return None
        came = {ship.location: None}
        queue = deque([ship.location])
        while queue:
            current = queue.popleft()
            for near in sorted(self._neighbours(current)):
                if near in came:
                    continue
                if near == destination and to_port and (self.is_water(current) or current == ship.location
                                                         and self.is_water(near)):
                    came[near] = current
                    queue.clear()
                    break
                if not self.is_water(near) or not self.deep_enough(ship, near):
                    continue
                came[near] = current
                if near == destination:
                    queue.clear()
                    break
                queue.append(near)
        if destination not in came:
            return None
        route = [destination]
        while came[route[-1]] != ship.location:
            route.append(came[route[-1]])
        return list(reversed(route))

    def order_move(self, ship_id, destination):
        """Send a ship to a water province or a port. Returns the route ([] if none)."""
        self.refusal = None
        ship = self.ships.get(str(ship_id))
        if ship is None:
            return []
        route = self.path(ship, destination)
        if route is None:
            name = (self._province(destination) or {}).get("name", destination)
            if not self.is_water(destination) and not self.is_port(destination):
                self.refusal = f"{name} is inland: ships sail to water or to a port."
            else:
                self.refusal = f"No way by water to {name} for the {ship.name} (draft {ship.draft:g} m)."
            return []
        if not route:
            return []
        ship.route = route
        if ship.status in (DOCKED,):
            ship.status, ship.hours_left = RAISING_STEAM, STEAM_HOURS
        elif ship.status != RAISING_STEAM:
            ship.status, ship.hours_left = SAILING, self.step_hours(ship)
        return list(route)

    def stop(self, ship_id):
        ship = self.ships.get(str(ship_id))
        if ship is None:
            return
        ship.route = []
        ship.hours_left = 0
        ship.status = AT_SEA if self.is_water(ship.location) else DOCKED

    def hourly_tick(self):
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            if not ship.route:
                continue
            ship.hours_left -= 1
            if ship.hours_left > 0:
                continue
            if ship.status == RAISING_STEAM:
                ship.status, ship.hours_left = SAILING, self.step_hours(ship)
                continue
            ship.location = ship.route.pop(0)
            if ship.route:
                ship.hours_left = self.step_hours(ship)
            else:
                ship.status = AT_SEA if self.is_water(ship.location) else DOCKED
                ship.hours_left = 0

    def route_info(self, ship):
        """(provinces left, hours to arrive) for the ship's voyage, or None."""
        if not ship.route:
            return None
        hours = ship.hours_left + self.step_hours(ship) * (len(ship.route) - 1)
        if ship.status == RAISING_STEAM:
            hours += self.step_hours(ship)
        return list(ship.route), hours

    # --- Captains and admirals ---------------------------------------------------------------------

    def assign_crews(self):
        """Captains and officers for every ship, admirals and staff for every naval HQ, from
        each navy's adults (its home ports first). Called once when a game starts."""
        for hq in sorted(self.hqs.values(), key=lambda h: h.id):
            if not hq.admiral_id:
                person = self._recruit(hq.nation, [hq.location], best=True)
                if person is not None:
                    self._post(person, admiral_rank(len(self.ships_of_hq(hq.id))), f"nhq:{hq.id}")
                    hq.admiral_id = person.id
            while len(hq.staff) < HQ_STAFF:
                person = self._recruit(hq.nation, [hq.location])
                if person is None:
                    break
                self._post(person, 2, f"nhq:{hq.id}")
                hq.staff.append(person.id)
        for ship in sorted(self.ships.values(), key=lambda s: (-s.crew, s.id)):
            if not ship.captain_id:
                person = self._recruit(ship.nation, [ship.home], best=True)
                if person is not None:
                    self._post(person, captain_rank(ship.crew), f"ship:{ship.id}")
                    ship.captain_id = person.id
            wanted = min(MAX_SHIP_OFFICERS, ship.crew // CREW_PER_OFFICER)
            while len(ship.officers) < wanted:
                person = self._recruit(ship.nation, [ship.home])
                if person is None:
                    break
                self._post(person, 0, f"ship:{ship.id}")
                ship.officers.append(person.id)

    def _recruit(self, nation, homes, best=False):
        """An unassigned adult of the nation: from these provinces first, then its ports,
        then anywhere. best: the most senior; otherwise the youngest (junior officers)."""
        people = self.sim.people_manager
        root = self.sim._get_root_nation_tag(nation)
        # A navy serves its whole country: Brazil's ships take men from Rio Grande do Sul too.
        pool = [p for p in people.people_list[1:]
                if p is not None and getattr(p, "alive", False)
                and (p.nation == nation or self.sim._get_root_nation_tag(p.nation) == root)
                and getattr(p, "Personality", 3) != 0 and p.age >= ADULT_AGE
                and getattr(p, "Unit", 0) in (0, None, "") and getattr(p, "job", 0) in (0, NAVY_JOB)
                and getattr(p, "type", 0) == 1]
        if not pool:
            return None
        def order(p):
            here = (0 if p.home in homes else 1 if self.is_port(p.home) else 2) + (0 if p.nation == nation else 3)
            seniority = -(p.age + p.skill_army / 4) if best else p.age
            return (here, seniority, p.id)
        return min(pool, key=order)

    def _post(self, person, rank, post):
        person.give_job(NAVY_JOB)
        person.navy_rank = rank            # the navy's own ladder; person.rank (army) is left alone
        person.title = rank_name(rank)
        person.Unit = post

    def person_post(self, person):
        """'Captain of the General Artigas' and the like, or ''."""
        post = str(getattr(person, "Unit", "") or "")
        if post.startswith("ship:"):
            ship = self.ships.get(post[5:])
            if ship is not None:
                return ("Captain of the " if ship.captain_id == person.id else "Officer on the ") + ship.name
        if post.startswith("nhq:"):
            hq = self.hqs.get(post[4:])
            if hq is not None:
                return ("Admiral of the " if hq.admiral_id == person.id else "Staff of the ") + hq.name
        return ""

    def person_name(self, person_id):
        person = self.sim.people_manager.get_person(person_id or 0)
        if person is None:
            return "-"
        return f"{getattr(person, 'title', '')} {person.name} {person.familyName}".strip()
