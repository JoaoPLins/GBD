"""The navies: ships, task forces, naval HQs where admirals sit, and their captains and officers.

Loaded from QgizFiles/starting_ships.json. Ships are kept apart from the army's units, so
land combat, supply, the war AI and incursions never see them.

* Ships lie in port until they are put in a task force (form_task_force), as in War in the
  Pacific: only task forces sail. A task force has a mission (MISSIONS), which says which
  kinds of ship it may hold (a cargo task force needs a cargo ship, a surface combat one
  takes no troop or cargo ships...). It is disbanded in port.
* A task force sails the water provinces like a unit marches the land, a province at a time,
  at the pace of its slowest ship (step_hours), and only through water deep enough for its
  deepest draft (the "depth" table in the data). Leaving port it raises steam first
  (STEAM_HOURS). A ship short of its minimum crew can't sail.
* Ports: own and allied ports repair and resupply docked ships. A foreign port takes a
  visit of PORT_VISIT_HOURS: in peace the task force is then asked to leave and sails home;
  a warship of a nation at war in a neutral port gets no repairs or supplies there, and
  if it is still there when the time is up it is interned (laid up, crew held) until its
  war ends. An enemy port can't be entered.
* Sight, rolled every hour like the army's (spotting): a task force's eyes are its best
  spotting gear (spotEquipment), its commander's skill and its number of ships, less the
  size of the water it sails (a small river reach is easy to watch, the open sea is not).
  Against that, a ship's visibility grows with its size (displacement and keel length) and a
  task force's with its ships.
  It watches the shores beside it (and the port it lies in) for units (spot_land) and its
  own province for other task forces (spot_ships): ships meet only in the same province.
  The other way round, land units on those shores roll to spot it with their own spotting,
  less the size of the water, against its visibility (spot_from_shore). What is spotted stays
  spotted while both stay where they are.
* Fuel and food: a steamer burns coal every hour it sails, more the faster it goes (the
  square of the speed it makes against its top speed); a task force won't leave without the
  coal for the voyage and stops where its coal runs out. Sailing ships burn none. Supply
  (food) runs down at sea and the crew's morale with it once it is gone. Own and allied
  ports refuel and resupply.
* A ship has a captain and officers; a naval HQ has an admiral and staff. They are people
  with the job Navy (job 6) and a naval rank (NAVY_RANKS). At the start each navy takes
  them from the adults of its home ports first, then of its other ports, then of the rest
  of its land (a country's states included: Brazil's ships take men from Rio Grande do Sul).
  A task force is led by the captain of its flagship (its biggest ship).

* Ports have a level (port_level: the levels of the province's Port buildings, set for the
  naval ports in the data's "port_levels"). The level gives berths (port_berths) and how fast
  cargo is worked (handling_tons). A task force coming in docks and shuts down if there are
  berths for all its ships; if not it lies at anchor in the roads (ANCHORED): no repairs, coal
  and food come out by lighter at half the pace, cargo is worked slowly (ANCHOR_TONS_PER_HOUR),
  and it takes a berth as soon as one is free.
* Cargo (the cargo mission): cargo ships carry supply and ammunition, CARGO_POINTS_PER_TON
  points a ton. An automatic cargo task force (TaskForce.automatic) works for its nation's
  logistics planner like a train (shipLogistics.py): port to port, loading and unloading at the
  port's pace. A manual one is worked by the player in port (cargo_mode: load supply, load
  ammo or unload) and sailed by hand.

* Designs (shipDesign.py): every ship is built to a design, a Rule the Waves weight budget of
  hull, engines, armour and up to three batteries of guns. The ship takes its speed, crew, coal,
  guns (Ship.batteries, with the shells aboard) and armour from it. A gun's calibre sets its
  range, the armour it pierces and its damage.
* Shore bombardment (navalBombard.py): a bombard task force shells a shore province from the
  water beside it, standing off at its guns' range or closing in.
* Surface combat (navalCombat.py): surface task forces hunt the enemy forces their side has
  spotted and patrol at speed; forces at war that meet fight a battle (NavalBattle) in rounds:
  range, positioning, targets, hits, morale, striking colours, boarding, withdrawing, survivors.

Ship and task force status: DOCKED (in a port, at a berth), AT_SEA (stopped on water),
RAISING_STEAM, SAILING, INTERNED (ships only), ANCHORED (in a port, no berth free).
"""
import json
import math
import random
from collections import deque

import shipDesign as design
from gamePaths import DATA_DIR
from navalBombard import BombardMixin, BOMBARD_STANCES, STAND_OFF
from navalCombat import SurfaceMixin, NavalBattle  # noqa: F401  (NavalBattle: saved with the navy)
from navyCommand import NavyCommandMixin, NavyPeopleMixin
from savegame import Saveable

DEFAULT_SHIPS_JSON = DATA_DIR / "starting_ships.json"

NAVY_JOB = 6
NAVY_RANKS = ["Lieutenant", "Lieutenant Commander", "Commander", "Captain", "Commodore",
              "Rear Admiral", "Vice Admiral", "Admiral"]
NAVY_RANKS_SHORT = ["Lt.", "Lt. Cdr.", "Cdr.", "Capt.", "Cdre.", "R. Adm.", "V. Adm.", "Adm."]
CAPTAIN_RANK_FOR_CREW = [(80, 0), (200, 1), (400, 2)]   # bigger crews: Captain (3)
ADMIRAL_RANK_FOR_SHIPS = [(3, 4), (6, 5)]                # more ships: Vice Admiral (6)
CREW_PER_OFFICER = 40       # a ship carries a first officer and one more for this many men...
MAX_SHIP_OFFICERS = 8       # ...up to this many
HQ_STAFF = 2                # officers on a naval HQ's staff
ADULT_AGE = 18

DOCKED, AT_SEA, RAISING_STEAM, SAILING, INTERNED, ANCHORED = 0, 1, 2, 3, 4, 5
ABROAD = 6                  # a merchant gone beyond the edge of the map to trade (economy.py)
STATUS_LABELS = {DOCKED: "Docked", AT_SEA: "Idle at sea", RAISING_STEAM: "Raising steam", SAILING: "Sailing",
                 INTERNED: "Interned", ANCHORED: "At anchor (no berth)", ABROAD: "Abroad (off the map)"}
IN_PORT = (DOCKED, ANCHORED)
STEAM_HOURS = 6             # a docked task force needs this long before it sails
STEP_MILES = 60             # nautical miles across a water province, about
OPEN_SEA_DEPTH = 99

# Kinds of ship. Troop and cargo ships carry; the rest are warships.
TROOP_SHIP, CARGO_SHIP = "troop_ship", "cargo_ship"
CARRIERS = (TROOP_SHIP, CARGO_SHIP)
KIND_LABELS = {
    "armored_cruiser": "Armored cruiser", "cruiser": "Protected cruiser", "coast_defence": "Coast defence ship",
    "torpedo_gunboat": "Torpedo gunboat", "gunboat": "Gunboat", "river_gunboat": "River gunboat",
    TROOP_SHIP: "Troop ship", CARGO_SHIP: "Cargo ship",
}
KIND_SHORT = {
    "armored_cruiser": "CA", "cruiser": "CL", "coast_defence": "BM", "torpedo_gunboat": "TG", "gunboat": "PG",
    "river_gunboat": "PR", TROOP_SHIP: "AP", CARGO_SHIP: "AK",
}

# Missions of a task force. needs: a kind it must hold one of; no: kinds it can't hold;
# warship: it needs a warship; guns: every ship must carry guns.
MISSIONS = {
    "surface":   {"label": "Surface combat", "no": CARRIERS,
                  "text": "Warships that seek out and fight enemy ships."},
    "bombard":   {"label": "Shore bombardment", "no": CARRIERS, "guns": True,
                  "text": "Warships that shell the enemy on the coast and riverbanks."},
    "raiding":   {"label": "Raiding", "no": CARRIERS,
                  "text": "Warships that hunt the enemy's shipping and ports."},
    "cargo":     {"label": "Cargo", "needs": (CARGO_SHIP,), "no": (TROOP_SHIP,),
                  "text": "Cargo ships carrying supply and ammunition, warships as escort."},
    "transport": {"label": "Troop transport", "needs": (TROOP_SHIP,), "no": (CARGO_SHIP,),
                  "text": "Troop ships carrying men to a friendly port, warships as escort."},
    "invasion":  {"label": "Naval invasion", "needs": (TROOP_SHIP,), "warship": True,
                  "text": "Troop ships and warships to land men on a hostile shore."},
    # A merchant ship on a voyage for its owner (economy.py): never formed by hand, takes no orders,
    # runs from a fight.
    "trade":     {"label": "Merchant voyage",
                  "text": "A merchant ship trading for its owner: to a port, or to the edge of the map and beyond."},
}
TRADE = "trade"
MISSION_ORDER = ("surface", "bombard", "raiding", "cargo", "transport", "invasion")

IDLE_FUEL_SHARE = 0.15      # idle at sea, fires banked: this share of the top-speed coal an hour
STEAM_FUEL_SHARE = 0.3      # raising steam: this share an hour (a ship laid up in port burns none)
PORT_VISIT_HOURS = 48       # how long a task force may lie in a foreign port
REPAIR_PER_DAY = 5          # hull, systems and engine points back per day in an own port
RESUPPLY_PER_DAY = 25
REFUEL_PER_DAY = 0.5        # of the bunkers, per day in an own or allied port
CREW_BACK_PER_DAY = 0.1     # of the full crew, per day in a home port
RECRUIT_CREW_PER_DAY = 0.05  # a new crew after a mutiny: 20 days to sign on in full
SUPPLY_PER_DAY_AT_SEA = 3   # food runs out after about a month at sea...
HUNGRY_MORALE_PER_DAY = 5   # ...then the crew's morale goes

# Sight (tf_spotting, tf_visibility): a roll each hour, (spotting + visibility) / 2 out of 100.
SPOT_BASE = 20
SPOT_PER_EQUIPMENT = 10     # per point of the best spotEquipment in the task force
SPOT_SKILL_DIVISOR = 4      # the commander's skill (0-100) adds up to 25
SPOT_PER_EXTRA_SHIP = 3     # more ships, more lookouts...
SPOT_EXTRA_SHIPS_MAX = 15   # ...up to this
SPOT_IN_PORT = 15           # better ashore from a port, among the people there
SPOT_PER_KNOT = 0.5         # under way, a faster force sweeps more sea: per knot of its pace
SIZE_REFERENCE = 2000       # map area of a water province that costs nothing to watch...
SIZE_PENALTY_PER_DOUBLING = 10   # ...each doubling past it costs this...
SIZE_PENALTY_MAX = 45            # ...up to this (the open ocean)
# A ship's visibility is its size (Ship.visibility): a big hull is seen far off.
VISIBILITY_PER_DOUBLING = 5      # per doubling of displacement past VISIBILITY_BASE_TONS...
VISIBILITY_BASE_TONS = 100
VISIBILITY_PER_METRE = 0.2       # ...plus a fifth of its length in metres...
VISIBILITY_MAX = 50              # ...up to this
VISIBILITY_PER_EXTRA_SHIP = 5    # ...and a task force's grows with its ships

# Ports (port_level, port_berths, handling_tons) and cargo.
PORT_BERTHS_BASE = 2        # berths at a port with no Port building (a quay)...
PORT_BERTHS_PER_LEVEL = 4   # ...and this many more per level
HANDLING_TONS_PER_LEVEL = 40     # tons of cargo an hour a task force at a berth works, per level + 1
ANCHOR_TONS_PER_HOUR = 10        # at anchor, by lighter: slow
ANCHOR_SUPPLY_SHARE = 0.5        # coal and food by lighter at anchor: this share of the docked pace
CARGO_POINTS_PER_TON = 10        # supply (or ammo) points in a ton of cargo
CARGO_MODES = {"load_supply": "Loading supply", "load_ammo": "Loading ammunition", "unload": "Unloading"}

# Standing of a port to a task force (port_standing).
HOME, ALLIED, FOREIGN, NEUTRAL, ENEMY = "home", "allied", "foreign", "neutral", "enemy"
STANDING_LABELS = {HOME: "Home port", ALLIED: "Allied port", FOREIGN: "Foreign port (visit of 48 h)",
                   NEUTRAL: "Neutral port (48 h, then internment)", ENEMY: "Enemy port"}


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


def ship_size(displacement, keel):
    """How big a ship looks, and so how easily it is seen: 5 per doubling of its displacement
    past 100 t, plus a fifth of its keel length in metres, up to 50. A 400 t gunboat 45 m long
    is 19, a 7,000 t armored cruiser of 105 m 50."""
    tons = max(int(displacement or 0), VISIBILITY_BASE_TONS)
    size = VISIBILITY_PER_DOUBLING * math.log2(tons / VISIBILITY_BASE_TONS) + VISIBILITY_PER_METRE * float(keel or 0)
    return min(VISIBILITY_MAX, int(size))


def is_warship(ship):
    return ship.kind not in CARRIERS


class Ship(Saveable):
    SAVE_KIND = "ship"

    def __init__(self, ship_id, name, ship_class, kind, nation, location, home, hq_id=None, Mcrew=0,
                 crew=0, guns=0, speed=10, spot=1, Mfuel=10, draft=3.0, troops=0, fuel_use=0.0, sail=False,
                 displacement=0, keel=0.0):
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
        self.speed = float(speed)          # knots(maximum speed speed)
        self.current_speed = 0.0           # knots it makes now: its task force's pace while sailing, else 0
        self.issailboat = bool(sail)       #ships that don't have engine doesn't use fuel, but engine value then is considered like the sails I guess.
        self.FuelConsuption = float(fuel_use)  # tons of coal an hour at top speed (fuel_per_hour)
        self.spotEquipment = int(spot)     #use this value to help calculate the spotting, it both needs the commanders hability + spot + speed(since if its speed is faster it can look more space) - size region and size of the enemy boat(if is smaller its harder to spot).
        self.fuelCapacity = int(Mfuel)     #max ammount the ship can cary of fuel around. (tons of coal)
        self.fuel = float(self.fuelCapacity)   # tons of coal in the bunkers now
        self.draft = float(draft)          # metres
        self.displacement = int(displacement)  # tons: with the keel, how big it is and how easily seen
        self.keel = float(keel)            # length of the keel, metres
        self.size = ship_size(self.displacement, self.keel)   #how easy would be to spot this ship
        self.troops = int(troops)          # men aboard now (not the crew): see troopCapacity
        self.cargo = 0                     #this will carry cargo (supply or equipment)
        self.ammo = 0                      #this will carry ammo, the ammo and cargo, are part of cargo capacity. therefore the ship can't carry more then its capacity.
        self.hull = 100                    #ship hull(health)
        self.systems = 100                 #stuff on board that works on the efficency and how usable is the ship
        self.cargocapacity = 0             #how much the ship can carry
        self.troopCapacity = 0             #how many troops the ship can carry (crew is included on this so the real value is capacity - crew. and crew can't be bigger than this value.)
        self.marines = 0                   #how many of the crew are to be marines.
        self.moral = 100                   # the crew's morale (falls when the food runs out)
        self.engine = 100                  #ship's engine(if 100% = 100% speed, also may suffer from reability.)
        self.supply = 100                  #ammount of cargo the ship is taking to feed everyone in the ship. 
        self.status = DOCKED
        self.captain_id = 0
        self.officers = []                 # person ids
        self.civilian = False              # merchant shipping: not the navy's until requisitioned
        self.owner_id = 0                  # the person who owns a merchant ship (economy.py; 0: the state)
        self.recruiting = False            # signing on a new crew in port (after a mutiny)
        self.landed_unit = None            # the naval brigade its crew forms ashore (navyCommand.land_crew)
        self.tf_id = None                  # the task force it sails in
        self.interned_by = None            # the neutral nation holding it
        self.design_id = None              # the ShipDesign it was built to
        self.batteries = []                # main, secondary, tertiary: calibre, count, mount, rounds, shells aboard
        self.belt = 0.0                    # armour, inches
        self.deck = 0.0
        self.turret = 0.0
        self.torpedoes = 0                 # tubes
        self.fire_control = 1              # shipDesign.FIRE_CONTROL level: how well its guns are laid

    @classmethod
    def from_design(cls, row, plan):
        """A ship of the data built to a design: its numbers come from the design."""
        ship = cls(row["id"], row["name"], plan.name, plan.kind, row["nation"], int(row["location"]),
                   int(row.get("home", row["location"])), hq_id=row.get("hq"), Mcrew=plan.min_crew(),
                   crew=plan.crew(), guns=plan.gun_count(), speed=plan.speed, spot=plan.spot, Mfuel=plan.fuel,
                   draft=plan.draft, fuel_use=plan.fuel_use(), sail=plan.sail, displacement=plan.displacement,
                   keel=plan.length)
        ship.design_id = plan.id
        ship.batteries = [dict(b, shells=b["count"] * b["rounds"]) for b in plan.batteries if b["count"]]
        ship.belt, ship.deck, ship.turret, ship.torpedoes = plan.belt, plan.deck, plan.turret, plan.torpedoes
        ship.fire_control = plan.fire_control
        ship.current_crew = ship.crew
        ship.troopCapacity = ship.crew + plan.troops
        ship.cargocapacity = plan.cargo
        ship.marines = min(ship.crew, int(row.get("marines", 0)))
        return ship

    def armament_text(self):
        parts = [f"{b['count']}x{b['calibre']:g}" for b in self.batteries]
        if self.torpedoes:
            parts.append(f"{self.torpedoes} TT")
        return ", ".join(parts) or "unarmed"

    def shells_share(self):
        full = sum(b["count"] * b["rounds"] for b in self.batteries)
        return sum(b.get("shells", 0) for b in self.batteries) / full if full else 0.0

    def label(self):
        return STATUS_LABELS.get(self.status, str(self.status))

    def kind_label(self):
        return KIND_LABELS.get(self.kind, self.kind.replace("_", " ").capitalize())

    def troop_room(self):
        """Men it can still take aboard: its capacity less the crew and the troops already there."""
        return max(0, self.troopCapacity - self.current_crew - self.troops)

    def cargo_room(self):
        """Tons free in the hold: capacity less supply, ammo and weapons (equipmentLogistics)."""
        return max(0, self.cargocapacity - self.cargo - self.ammo - getattr(self, "weapons_tons", 0))

    def can_sail(self):
        return self.current_crew >= self.neededCrew and self.status != INTERNED

    def fuel_per_hour(self, knots):
        """Coal burnt in an hour at this speed: the full FuelConsuption at top speed, less as the
        square of the speed below it. A sailing ship burns none."""
        if self.issailboat or self.speed <= 0:
            return 0.0
        return self.FuelConsuption * min(1.0, knots / self.speed) ** 2

    def idle_fuel_per_hour(self, status):
        """Coal burnt in an hour without sailing: banked fires idling at sea, more while raising
        steam, none laid up in port. A sailing ship burns none."""
        if self.issailboat:
            return 0.0
        share = IDLE_FUEL_SHARE if status == AT_SEA else STEAM_FUEL_SHARE if status == RAISING_STEAM else 0.0
        return self.FuelConsuption * share

    def visibility(self):
        """How easily it is seen: its size (ship_size)."""
        return self.size

    def after_load(self, ctx=None):
        for name, value in (("current_speed", 0.0), ("issailboat", False), ("FuelConsuption", 0.0),
                            ("spotEquipment", 1), ("fuelCapacity", 0), ("fuel", 0.0), ("displacement", 0),
                            ("keel", 0.0), ("design_id", None), ("belt", 0.0), ("deck", 0.0), ("turret", 0.0),
                            ("torpedoes", 0), ("fire_control", 1), ("landed_unit", None), ("civilian", False),
                            ("recruiting", False), ("owner_id", 0)):
            if not hasattr(self, name):
                setattr(self, name, value)
        if not hasattr(self, "size"):
            self.size = ship_size(self.displacement, self.keel)
        if not hasattr(self, "batteries"):
            self.batteries = []


class TaskForce(Saveable):
    SAVE_KIND = "task_force"

    def __init__(self, tf_id, number, nation, mission, ship_ids, location):
        self.id = str(tf_id)
        self.number = number
        self.name = f"TF {number}"
        self.nation = nation
        self.mission = mission
        self.ship_ids = list(ship_ids)     # the flagship first
        self.location = location
        self.formed_at = location          # the port it was formed in: "home" when sent back
        self.status = DOCKED
        self.route = []                    # provinces still to go, next first
        self.hours_left = 0                # until the next province (or until steam is up)
        self.port_hours = 0                # hours in the foreign port it lies in
        self.units_spoted = []             # land unit ids it watches
        self.tfs_spoted = []               # other nations' task force ids it has spotted
        self.spoted_by = []                # other nations' task force ids that have spotted it
        self.spoted_by_units = []          # other nations' land unit ids that have spotted it from the shore
        self.out_of_fuel = False           # stopped where its coal ran out
        self.automatic = True              # cargo: the logistics planner may give it orders
        self.cargo_mode = None             # cargo worked by hand in port: a CARGO_MODES key
        self.bombard_target = None         # bombard: the land province it shells...
        self.bombard_from = None           # ...from this water province...
        self.bombard_stance = STAND_OFF    # ...standing off or closing in (navalBombard)
        self.bombard_today = [0, 0, 0, 0, 0]  # hits on troops, casualties, hits taken, shells fired,
                                              # building damage done
        self.battle_id = None              # the NavalBattle it fights in (navalCombat)
        self.battle_cooldown = 0           # hours before it can be brought to battle again
        self.hunt_target = None            # surface: the enemy task force it sails to intercept
        self.returning = False             # sailing home (after a battle, short of coal): not hunting
        self.manual = False                # sailing where the player sent it: not hunting until there
        self.prize = False                 # a captured ship on its way to the captor's port

    def after_load(self, ctx=None):
        self.__dict__.pop("ships_seen", None)
        for name, value in (("tfs_spoted", []), ("spoted_by", []), ("spoted_by_units", []), ("out_of_fuel", False),
                            ("automatic", True), ("cargo_mode", None), ("bombard_target", None),
                            ("bombard_from", None), ("bombard_stance", STAND_OFF), ("bombard_today", [0, 0, 0, 0, 0]),
                            ("battle_id", None), ("battle_cooldown", 0), ("hunt_target", None), ("returning", False),
                            ("manual", False), ("prize", False)):
            if not hasattr(self, name):
                setattr(self, name, list(value) if isinstance(value, list) else value)
        self.bombard_today = (list(self.bombard_today) + [0] * 5)[:5]

    def label(self):
        return STATUS_LABELS.get(self.status, str(self.status))

    def mission_label(self):
        return MISSIONS.get(self.mission, {}).get("label", self.mission)


class NavalHQ(Saveable):
    SAVE_KIND = "naval_hq"

    def __init__(self, hq_id, name, nation, location):
        self.id = str(hq_id)
        self.name = name
        self.nation = nation
        self.location = location
        self.admiral_id = 0
        self.staff = []                    # person ids
        self.unit_id = None                # its HQ unit on the map (navyCommand.build_hq_units)
        self.guard_id = None               # and the guard under it

    def after_load(self, ctx=None):
        for name in ("unit_id", "guard_id"):
            if not hasattr(self, name):
                setattr(self, name, None)


class NavyManager(NavyCommandMixin, NavyPeopleMixin, SurfaceMixin, BombardMixin, Saveable):
    SAVE_KIND = "navy"
    NOT_SAVED = {"_areas": "map area of each province, worked out from the static polygons on demand",
                 "depth": "static water depths from starting_ships.json, read again on load"}

    def save_key(self):
        return "navy"

    def __init__(self, simulation):
        self.sim = simulation
        self.ships = {}                    # ship id -> Ship
        self.designs = {}                  # design id -> shipDesign.ShipDesign
        self.next_design = 1
        self.task_forces = {}              # task force id -> TaskForce
        self.hqs = {}                      # naval HQ id -> NavalHQ
        self.depth = {}                    # water province id -> metres (others are open sea)
        self.refusal = None                # why the last order was refused
        self.next_tf = 1
        self.last_day = None               # the day repairs last ran
        self.log = []                      # (date, nation, text)
        self.player_messages = []          # texts for the player, the game shows and clears them
        self._areas = {}                   # province id -> map area (region_size)
        self.battles = {}                  # battle id -> navalCombat.NavalBattle (the last few ended ones too)
        self.next_battle = 1
        self.wrecks = []                   # survivors in the water: dicts (navalCombat.on_sunk)
        self.next_wreck = 1

    def after_load(self, ctx=None):
        self._areas = {}
        self.depth = self.load_depth()      # the data's depths, not the ones an old save kept
        for name, value in (("task_forces", {}), ("next_tf", 1), ("designs", {}), ("next_design", 1), ("last_day", None), ("log", []), ("player_messages", []),
                            ("battles", {}), ("next_battle", 1), ("wrecks", []), ("next_wreck", 1)):
            if not hasattr(self, name):
                setattr(self, name, value)

    # --- Loading ---------------------------------------------------------------------------

    @staticmethod
    def load_depth(data=None, json_path=DEFAULT_SHIPS_JSON):
        """Water province id -> metres (open sea when missing)."""
        if data is None:
            try:
                with open(json_path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                return {}
        return {int(k): float(v) for k, v in data.get("depth", {}).items()}

    def load(self, json_path=DEFAULT_SHIPS_JSON):
        try:
            with open(json_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return self
        self.depth = self.load_depth(data)
        for row in data.get("naval_hqs", []):
            hq = NavalHQ(row["id"], row["name"], row["nation"], int(row["location"]))
            self.hqs[hq.id] = hq
        for row in data.get("designs", []):
            plan = design.ShipDesign.from_data(row)
            self.designs[plan.id] = plan
        for row in data.get("ships", []):
            plan = self.designs.get(row.get("design"))
            if plan is not None:
                ship = Ship.from_design(row, plan)
                ship.civilian = bool(row.get("civilian", False))
                ship.status = DOCKED if not self.is_water(ship.location) else AT_SEA
                self.ships[ship.id] = ship
                continue
            crew = int(row.get("crew", 0))
            ship = Ship(row["id"], row["name"], row.get("class", ""), row.get("kind", "gunboat"), row["nation"],
                        int(row["location"]), int(row.get("home", row["location"])), hq_id=row.get("hq"),
                        Mcrew=row.get("min_crew", math.ceil(crew * 0.6)), crew=crew, guns=row.get("guns", 0),
                        speed=row.get("speed", 10), spot=row.get("spot", 1), Mfuel=row.get("fuel_capacity", 0),
                        draft=row.get("draft", 3.0), fuel_use=row.get("fuel_use", 0.0), sail=row.get("sail", False),
                        displacement=row.get("displacement", 0), keel=row.get("keel", 0.0))
            ship.current_crew = crew
            ship.troopCapacity = max(crew, int(row.get("troop_capacity", crew)))
            ship.cargocapacity = int(row.get("cargo_capacity", 0))
            ship.marines = min(crew, int(row.get("marines", 0)))
            ship.status = DOCKED if not self.is_water(ship.location) else AT_SEA
            self.ships[ship.id] = ship
        for port, level in sorted(data.get("port_levels", {}).items()):
            self.set_port_level(int(port), int(level))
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

    def port_owner(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        if province is not None and getattr(province, "controller", None):
            return province.controller
        return (self._province(province_id) or {}).get("controler")

    def province_name(self, province_id):
        return (self._province(province_id) or {}).get("name") or str(province_id)

    def depth_of(self, province_id):
        return self.depth.get(province_id, OPEN_SEA_DEPTH)

    # --- Port size ---------------------------------------------------------------------------

    def _province_object(self, province_id):
        getter = getattr(self.sim.game_map, "get_province_object_by_id", None)
        return getter(province_id) if getter else None

    def _port_buildings(self, port):
        province = self._province_object(port)
        return [b for b in getattr(province, "buildings", []) if b.building_type == 1] if province else []

    def port_level(self, port):
        """The levels of the province's Port buildings (0: no Port, a bare quay)."""
        if not self.is_port(port):
            return 0
        return sum(int(getattr(b, "building_level", 1) or 0) for b in self._port_buildings(port))

    def set_port_level(self, port, level):
        """Give the port a Port building of this level (the data's port_levels)."""
        province = self._province_object(port)
        if province is None or not self.is_port(port):
            return
        built = self._port_buildings(port)
        if not built:
            state = random.getstate()       # a new building rolls its output: keep the game's dice as they were
            province.add_building(len(province.buildings), 1)
            random.setstate(state)
            built = self._port_buildings(port)
            built[0].production = 100
        built[0].building_level = max(1, level)
        for extra in built[1:]:
            province.buildings.remove(extra)

    def port_berths(self, port):
        return PORT_BERTHS_BASE + PORT_BERTHS_PER_LEVEL * self.port_level(port)

    def berths_used(self, port, but=None):
        """Ships lying at a berth (docked or interned) in the port, those of task force `but` aside."""
        return sum(1 for s in self.ships.values() if s.location == port and s.status in (DOCKED, INTERNED)
                   and (but is None or s.tf_id != but.id))

    def berths_free(self, port, but=None):
        return max(0, self.port_berths(port) - self.berths_used(port, but))

    def handling_tons(self, tf):
        """Tons of cargo an hour the task force can work where it lies: at a berth by the port's
        level, at anchor slowly, at sea none."""
        if tf.status == DOCKED:
            return HANDLING_TONS_PER_LEVEL * (self.port_level(tf.location) + 1)
        if tf.status == ANCHORED:
            return ANCHOR_TONS_PER_HOUR
        return 0

    def _rest_status(self, tf):
        """What a task force that stops is: idle on water, else docked if the port has berths for
        all its ships (or it already holds them), else at anchor."""
        if self.is_water(tf.location):
            return AT_SEA
        if tf.status == DOCKED or self.berths_free(tf.location, but=tf) >= len(tf.ship_ids):
            return DOCKED
        return ANCHORED

    def _take_berth(self, tf):
        """A task force at anchor moves in to a berth once there is room for it."""
        if tf.status != ANCHORED or tf.route or self.berths_free(tf.location, but=tf) < len(tf.ship_ids):
            return
        tf.status = DOCKED
        self._sync(tf)
        self._tell(tf.nation, f"{tf.name} gets a berth at {self.province_name(tf.location)} and docks.")

    # --- Cargo -------------------------------------------------------------------------------

    def carriers(self, tf):
        return [s for s in self.tf_ships(tf) if s.cargocapacity > 0]

    def cargo_tons(self, tf):
        """(supply tons, ammo tons, capacity tons) aboard the task force's ships."""
        ships = self.carriers(tf)
        return (sum(s.cargo for s in ships), sum(s.ammo for s in ships), sum(s.cargocapacity for s in ships))

    def cargo_room_points(self, tf):
        return int(sum(s.cargo_room() for s in self.carriers(tf)) * CARGO_POINTS_PER_TON)

    def cargo_points(self, tf, what):
        """Supply ("supply") or ammo ("ammo") points aboard."""
        attr = "cargo" if what == "supply" else "ammo"
        return int(round(sum(getattr(s, attr) for s in self.carriers(tf)) * CARGO_POINTS_PER_TON))

    def load_cargo(self, tf, what, points, budget_tons):
        """Stow up to `points` of supply or ammo, within budget_tons of the hour's handling.
        Returns (points stowed, tons used)."""
        attr = "cargo" if what == "supply" else "ammo"
        tons = min(points / CARGO_POINTS_PER_TON, budget_tons)
        stowed = 0.0
        for ship in self.carriers(tf):
            if tons - stowed <= 1e-9:
                break
            put = min(ship.cargo_room(), tons - stowed)
            setattr(ship, attr, getattr(ship, attr) + put)
            stowed += put
        return int(round(stowed * CARGO_POINTS_PER_TON)), stowed

    def unload_cargo(self, tf, what, points, budget_tons):
        """Take up to `points` of supply or ammo out, within budget_tons. Returns (points, tons)."""
        attr = "cargo" if what == "supply" else "ammo"
        tons = min(points / CARGO_POINTS_PER_TON, budget_tons)
        taken = 0.0
        for ship in self.carriers(tf):
            if tons - taken <= 1e-9:
                break
            out = min(getattr(ship, attr), tons - taken)
            setattr(ship, attr, max(0.0, getattr(ship, attr) - out))
            taken += out
        return int(round(taken * CARGO_POINTS_PER_TON)), taken

    def can_load_at(self, tf):
        return tf.status in IN_PORT and self.port_standing(tf.nation, tf.location) == HOME

    def can_unload_at(self, tf):
        return tf.status in IN_PORT and self.port_standing(tf.nation, tf.location) in (HOME, ALLIED)

    def set_cargo_mode(self, tf_id, mode):
        """The player works a cargo task force by hand: load supply, load ammo, unload, or stop
        (None). This takes it off the planner."""
        tf = self.task_forces.get(str(tf_id))
        if tf is None or tf.mission != "cargo":
            return False, "Only a cargo task force works cargo."
        if mode is not None and mode not in CARGO_MODES:
            return False, "No such cargo order."
        if mode is not None and tf.status not in IN_PORT:
            return False, f"{tf.name} must lie in a port to work cargo."
        if mode in ("load_supply", "load_ammo") and not self.can_load_at(tf):
            return False, f"{tf.name} can load only in a port of its own."
        if mode == "unload" and not self.can_unload_at(tf):
            return False, f"{tf.name} can unload only in an own or allied port."
        if mode is not None:
            self.take_over(tf)
        tf.cargo_mode = mode
        return True, (f"{tf.name}: {CARGO_MODES[mode].lower()} at {self.province_name(tf.location)}." if mode
                      else f"{tf.name} stops working cargo.")

    def set_automatic(self, tf_id, automatic):
        tf = self.task_forces.get(str(tf_id))
        if tf is None or tf.mission != "cargo":
            return False, "Only a cargo task force works for the planner."
        if automatic:
            tf.automatic, tf.cargo_mode = True, None
            return True, f"{tf.name} works for the logistics planner."
        self.take_over(tf)
        return True, f"{tf.name} is under your orders."

    def take_over(self, tf):
        """The player takes a task force off the planner: its order ends where it is."""
        if not getattr(tf, "automatic", False):
            return
        tf.automatic = False
        manager = self._logistics_of(tf)
        if manager is not None and hasattr(manager, "release_task_force"):
            manager.release_task_force(tf.id)

    def _logistics_of(self, tf):
        getter = getattr(self.sim, "_get_logistics_manager", None)
        return getter(self._root(tf.nation)) if getter else None

    def _work_cargo(self, tf):
        """An hour of the player's cargo order for a task force lying in port."""
        mode = tf.cargo_mode
        if not mode or tf.mission != "cargo":
            return
        if tf.status not in IN_PORT or tf.route:
            tf.cargo_mode = None
            return
        province = self._province_object(tf.location)
        budget = self.handling_tons(tf)
        port = self.province_name(tf.location)
        if province is None or budget <= 0:
            return
        if mode == "unload":
            if not self.can_unload_at(tf):
                tf.cargo_mode = None
                return
            budget_left = budget
            for what in ("ammo", "supply"):
                points, used = self.unload_cargo(tf, what, self.cargo_points(tf, what), budget_left)
                budget_left -= used
                if what == "supply":
                    province.add_suply(points)
                else:
                    province.add_ammo(points)
            if self.cargo_points(tf, "supply") <= 0 and self.cargo_points(tf, "ammo") <= 0:
                tf.cargo_mode = None
                self._tell(tf.nation, f"{tf.name} has unloaded at {port}.")
            return
        if not self.can_load_at(tf):
            tf.cargo_mode = None
            return
        what = "supply" if mode == "load_supply" else "ammo"
        if what == "supply":
            there = max(0, int(getattr(province, "suply", 0) or 0))
        else:
            there = max(0, int(getattr(province, "ammo", 0) or 0))
        want = min(there, self.cargo_room_points(tf))
        points, _ = self.load_cargo(tf, what, want, budget)
        if what == "supply":
            province.transfer_suply(points)
        else:
            province.take_ammo(points)
        if self.cargo_room_points(tf) <= 0 or (points <= 0 and there <= 0):
            tf.cargo_mode = None
            full = self.cargo_room_points(tf) <= 0
            self._tell(tf.nation, f"{tf.name} " + (f"is loaded at {port}." if full else
                                                   f"has loaded all the {what} {port} had."))

    def deep_enough(self, ship, province_id):
        return self.depth_of(province_id) >= ship.draft

    def region_size(self, province_id):
        """Map area of a province (from its polygons), worked out once."""
        areas = self._areas
        if province_id not in areas:
            from shapely.geometry import Polygon
            province = self._province(province_id) or {}
            areas[province_id] = sum(Polygon(p).area for p in province.get("polygons", []) if len(p) > 2)
        return areas[province_id]

    def size_penalty(self, province_id):
        """What a big stretch of water costs the lookouts: nothing up to SIZE_REFERENCE, then
        SIZE_PENALTY_PER_DOUBLING for each doubling, up to SIZE_PENALTY_MAX. None in port."""
        if not self.is_water(province_id):
            return 0
        area = self.region_size(province_id)
        if area <= SIZE_REFERENCE:
            return 0
        return min(SIZE_PENALTY_MAX, int(SIZE_PENALTY_PER_DOUBLING * math.log2(area / SIZE_REFERENCE)))

    def step_hours(self, ship):
        speed = max(1.0, ship.speed * max(0.2, ship.engine / 100))
        return max(1, math.ceil(STEP_MILES / speed))

    # --- Sides -----------------------------------------------------------------------------------

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    def _war_of(self, tag):
        root = self._root(tag)
        return next((w for w in getattr(self.sim, "wars", []) if w.active and w.sides_of(root) is not None), None)

    def _allied(self, a, b):
        a, b = self._root(a), self._root(b)
        for war in getattr(self.sim, "wars", []):
            if war.active:
                sides = war.sides_of(a)
                if sides is not None and b in {self._root(t) for t in sides[0]}:
                    return True
        return False

    def _basing(self, nation, owner):
        """Naval basing rights (or an alliance, treaties.py) in the owner's ports."""
        diplomacy = getattr(self.sim, "diplomacy", None)
        return diplomacy is not None and hasattr(diplomacy, "has_basing") and diplomacy.has_basing(nation, owner)

    def port_standing(self, nation, port):
        """What the port is to the nation's ships: HOME, ALLIED, FOREIGN (a visit in peace),
        NEUTRAL (a neutral port while the nation is at war) or ENEMY."""
        owner = self.port_owner(port)
        if not owner or self._root(owner) == self._root(nation):
            return HOME
        if self.sim.at_war(nation, owner):
            return ENEMY
        if self._allied(nation, owner) or self._basing(nation, owner):
            return ALLIED
        return NEUTRAL if self._war_of(nation) is not None else FOREIGN

    # --- Who -------------------------------------------------------------------------------------

    def ships_of(self, tag):
        return [s for s in self.ships.values() if s.nation == tag]

    def ships_at(self, province_id):
        return [s for s in self.ships.values() if s.location == province_id]

    def docked_at(self, port):
        """Ships lying in the port, task force or not, interned ones included."""
        return sorted((s for s in self.ships.values() if s.location == port and not self.is_water(port)),
                      key=lambda s: (s.nation, s.tf_id or "", -s.crew, s.id))

    def ports_with_ships(self):
        return sorted({s.location for s in self.ships.values() if not self.is_water(s.location)})

    def ships_of_hq(self, hq_id):
        return [s for s in self.ships.values() if s.hq_id == hq_id]

    def ship_of_person(self, person_id):
        for ship in self.ships.values():
            if ship.captain_id == person_id or person_id in ship.officers:
                return ship
        return None

    def tf_ships(self, tf):
        return [self.ships[s] for s in tf.ship_ids if s in self.ships]

    def tf_of(self, ship):
        return self.task_forces.get(ship.tf_id) if ship is not None and ship.tf_id else None

    def task_forces_of(self, tag):
        return sorted((t for t in self.task_forces.values() if t.nation == tag), key=lambda t: t.number)

    def task_forces_at(self, province_id):
        return sorted((t for t in self.task_forces.values() if t.location == province_id), key=lambda t: t.number)

    def flagship(self, tf):
        ships = self.tf_ships(tf)
        return ships[0] if ships else None

    def commander_id(self, tf):
        flagship = self.flagship(tf)
        return flagship.captain_id if flagship is not None else 0

    def tf_draft(self, tf):
        return max((s.draft for s in self.tf_ships(tf)), default=0.0)

    def tf_step_hours(self, tf):
        return max((self.step_hours(s) for s in self.tf_ships(tf)), default=1)

    def tf_speed(self, tf):
        return min((s.speed * max(0.2, s.engine / 100) for s in self.tf_ships(tf)), default=0.0)

    # --- Designs -----------------------------------------------------------------------------------

    def designs_of(self, tag):
        return sorted((d for d in self.designs.values() if d.nation == tag), key=lambda d: (d.year, d.name))

    def ships_of_design(self, design_id):
        return sorted((s for s in self.ships.values() if s.design_id == design_id), key=lambda s: s.id)

    def new_design_id(self, nation):
        while f"{nation}-D{self.next_design}" in self.designs:
            self.next_design += 1
        design_id = f"{nation}-D{self.next_design}"
        self.next_design += 1
        return design_id

    def save_design(self, draft):
        """Keep a design drawn in the designer (a new one, or a change to one no ship is built to).
        Returns (design or None, message)."""
        problems = draft.problems()
        if problems:
            return None, problems[0]
        old = self.designs.get(draft.id)
        if old is not None and self.ships_of_design(old.id):
            return None, f"Ships are built to the {old.name}: save it as a new design."
        if any(d.name == draft.name and d.id != draft.id and d.nation == draft.nation for d in self.designs.values()):
            return None, f"There is already a design called {draft.name}."
        self.designs[draft.id] = draft
        return draft, f"Design {draft.name} saved."

    def delete_design(self, design_id):
        plan = self.designs.get(design_id)
        if plan is None:
            return False, "No such design."
        if self.ships_of_design(design_id):
            return False, f"Ships are built to the {plan.name}."
        del self.designs[design_id]
        return True, f"Design {plan.name} deleted."

    # --- Task forces -------------------------------------------------------------------------------

    def mission_check(self, mission, ships):
        """(ok, why not) for these ships on this mission."""
        rule = MISSIONS.get(mission)
        if rule is None:
            return False, "Pick a mission."
        if not ships:
            return False, "Pick the ships first."
        ashore = next((s for s in ships if getattr(s, "landed_unit", None)), None)
        if ashore is not None:
            return False, f"The {ashore.name}'s crew is ashore."
        label = rule["label"]
        kinds = {s.kind for s in ships}
        banned = sorted(k for k in kinds if k in rule.get("no", ()))
        if banned:
            return False, f"{label}: no {', '.join(KIND_LABELS.get(k, k).lower() + 's' for k in banned)}."
        needs = rule.get("needs")
        if needs and not kinds & set(needs):
            return False, f"{label} needs a {' or '.join(KIND_LABELS.get(k, k).lower() for k in needs)}."
        if rule.get("warship") and not any(is_warship(s) for s in ships):
            return False, f"{label} needs a warship to cover the landing."
        if rule.get("guns") and any(s.guns <= 0 for s in ships):
            return False, f"{label}: every ship must carry guns."
        return True, ""

    def form_task_force(self, ship_ids, mission):
        """Put docked ships of one nation in one port into a new task force. Returns
        (task force or None, message)."""
        ships = [self.ships[str(i)] for i in ship_ids if str(i) in self.ships]
        if not ships:
            return None, "Pick the ships first."
        nation, port = ships[0].nation, ships[0].location
        for ship in ships:
            if ship.nation != nation or ship.location != port:
                return None, "A task force is formed of one nation's ships in one port."
            if ship.civilian:
                return None, f"The {ship.name} is a merchant ship: requisition it first."
            if ship.tf_id:
                return None, f"The {ship.name} already sails in {self.task_forces[ship.tf_id].name}."
            if ship.status == INTERNED:
                return None, f"The {ship.name} is interned."
            if ship.status != DOCKED:
                return None, f"The {ship.name} is not in port."
        ok, why = self.mission_check(mission, ships)
        if not ok:
            return None, why
        ships.sort(key=lambda s: (not is_warship(s) if mission not in ("cargo", "transport") else 0,
                                  -s.crew, s.id))
        number = self.next_tf
        self.next_tf += 1
        tf = TaskForce(f"TF{number}", number, nation, mission, [s.id for s in ships], port)
        self.task_forces[tf.id] = tf
        for ship in ships:
            ship.tf_id = tf.id
        return tf, f"{tf.name} formed: {MISSIONS[mission]['label'].lower()}, {len(ships)} ships."

    def set_mission(self, tf_id, mission):
        tf = self.task_forces.get(str(tf_id))
        if tf is None:
            return False, "No such task force."
        ok, why = self.mission_check(mission, self.tf_ships(tf))
        if ok:
            tf.mission = mission
            return True, f"{tf.name}: {MISSIONS[mission]['label'].lower()}."
        return False, why

    def disband(self, tf_id):
        """Back to the port's ships, one by one. Only in port."""
        tf = self.task_forces.get(str(tf_id))
        if tf is None:
            return False, "No such task force."
        if tf.mission == TRADE:
            return False, f"The {tf.name} is on a merchant voyage: it answers to its owner, not the navy."
        if self.is_water(tf.location):
            return False, f"{tf.name} is at sea: bring it into port to disband it."
        if tf.status != DOCKED:
            return False, f"{tf.name} must lie at a berth to disband ({tf.label().lower()})."
        if tf.mission == "cargo":
            for ship in self.tf_ships(tf):
                ship.player_hold = True          # the automatic cargo service leaves it alone
        self._dissolve(tf, DOCKED)
        return True, f"{tf.name} disbanded at {self.province_name(tf.location)}."

    def _dissolve(self, tf, status):
        for ship in self.tf_ships(tf):
            ship.tf_id = None
            ship.status = status
            ship.location = tf.location
        self.task_forces.pop(tf.id, None)

    def detach(self, ship_id):
        """Take a ship out of its task force in port (the task force stays, unless it empties)."""
        ship = self.ships.get(str(ship_id))
        tf = self.tf_of(ship)
        if tf is None:
            return False, "It sails in no task force."
        if self.is_water(tf.location):
            return False, f"{tf.name} is at sea."
        if tf.status != DOCKED:
            return False, f"{tf.name} must lie at a berth ({tf.label().lower()})."
        rest = [s for s in self.tf_ships(tf) if s.id != ship.id]
        ok, why = self.mission_check(tf.mission, rest) if rest else (True, "")
        if not ok:
            return False, f"Without the {ship.name}: {why}"
        tf.ship_ids.remove(ship.id)
        ship.tf_id, ship.status = None, DOCKED
        if not tf.ship_ids:
            self.task_forces.pop(tf.id, None)
        return True, f"The {ship.name} leaves {tf.name}."

    # --- Orders and movement --------------------------------------------------------------------

    def path(self, ship, destination, start=None):
        """Water provinces from the ship (or task force: anything with location and draft) to the
        destination (a water province or a port), the destination last, or None. Never through
        water too shallow for it."""
        start = ship.location if start is None else start
        draft = ship.draft if hasattr(ship, "draft") else self.tf_draft(ship)
        if destination == start:
            return []
        if self._province(destination) is None:
            return None
        to_port = not self.is_water(destination)
        if to_port and not self.is_port(destination):
            return None
        came = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for near in sorted(self._neighbours(current)):
                if near in came:
                    continue
                if near == destination and to_port and (self.is_water(current) or current == start
                                                         and self.is_water(near)):
                    came[near] = current
                    queue.clear()
                    break
                if not self.is_water(near) or self.depth_of(near) < draft:
                    continue
                came[near] = current
                if near == destination:
                    queue.clear()
                    break
                queue.append(near)
        if destination not in came:
            return None
        route = [destination]
        while came[route[-1]] != start:
            route.append(came[route[-1]])
        return list(reversed(route))

    def order_move(self, tf_id, destination):
        """Send a task force to a water province or a port. Returns the route ([] if none, with
        the reason in self.refusal)."""
        self.refusal = None
        tf = self.task_forces.get(str(tf_id))
        if tf is None:
            ship = self.ships.get(str(tf_id))
            tf = self.tf_of(ship)
            if tf is None:
                self.refusal = (f"The {ship.name} is in no task force: form one in port first." if ship is not None
                                else "No such task force.")
                return []
        name = self.province_name(destination)
        if self.in_battle(tf):
            self.refusal = f"{tf.name} is in battle: give its orders in the battle window."
            return []
        if destination == tf.location and self.is_water(destination):
            self.stop(tf.id)               # ordered where it is: heave to and idle there
            return []
        short = [s for s in self.tf_ships(tf) if not s.can_sail()]
        if short:
            ship = short[0]
            why = "is interned" if ship.status == INTERNED else f"is short of crew ({ship.current_crew} of {ship.neededCrew} needed)"
            self.refusal = f"{tf.name} can't sail: the {ship.name} {why}."
            return []
        if not self.is_water(destination) and self.is_port(destination) \
                and self.port_standing(tf.nation, destination) == ENEMY:
            self.refusal = f"{name} is an enemy port."
            return []
        route = self.path(tf, destination)
        if route is None:
            if not self.is_water(destination) and not self.is_port(destination):
                self.refusal = f"{name} is inland: ships sail to water or to a port."
            else:
                self.refusal = f"No way by water to {name} for {tf.name} (draft {self.tf_draft(tf):g} m)."
            return []
        if not route:
            return []
        hours = self.tf_step_hours(tf) * len(route)
        need = self.fuel_needed(tf, hours)
        if tf.status in IN_PORT:           # and the coal to raise steam first
            for ship in self.tf_ships(tf):
                need[ship.id] += ship.idle_fuel_per_hour(RAISING_STEAM) * STEAM_HOURS
        short = [s for s in self.tf_ships(tf) if s.fuel + 1e-9 < need[s.id]]
        if short:
            ship = short[0]
            self.refusal = (f"{tf.name} can't reach {name}: the {ship.name} needs {need[ship.id]:.0f} t of coal "
                            f"and has {ship.fuel:.0f} t.")
            return []
        tf.route = route
        tf.out_of_fuel = False
        tf.cargo_mode = None
        if tf.status in IN_PORT:
            tf.status, tf.hours_left = RAISING_STEAM, STEAM_HOURS
        elif tf.status != RAISING_STEAM:
            tf.status, tf.hours_left = SAILING, self.tf_step_hours(tf)
        self._sync(tf)
        return list(route)

    def player_order_move(self, tf_id, destination):
        """The player sails a task force: as order_move, and an automatic cargo force it sails
        leaves the planner (its order ends)."""
        tf = self.task_forces.get(str(tf_id))
        route = self.order_move(tf_id, destination)
        if tf is not None and (route or (destination == tf.location and self.refusal is None)):
            self.take_over(tf)
            self.stop_bombard(tf)
            tf.manual, tf.returning, tf.hunt_target = bool(route), False, None
        return route

    def stop(self, tf_id):
        tf = self.task_forces.get(str(tf_id))
        if tf is None:
            return
        tf.route = []
        tf.hours_left = 0
        tf.status = self._rest_status(tf)
        self._sync(tf)

    def _sync(self, tf):
        knots = self.tf_speed(tf) if tf.status == SAILING else 0.0
        for ship in self.tf_ships(tf):
            ship.location, ship.status = tf.location, tf.status
            ship.current_speed = knots

    def hourly_tick(self):
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            if self.in_battle(tf):
                continue                          # fighting: its coal goes in navalCombat
            was = tf.status                       # the hour's coal goes by what it was doing
            if tf.route:
                self._advance(tf)
            if was in (AT_SEA, RAISING_STEAM) and tf.id in self.task_forces:
                self._burn_idle(tf, was)
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            self._in_port(tf)
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            if tf.id in self.task_forces:
                self._take_berth(tf)
                self._work_cargo(tf)
        self.bombard_hour()
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            self.spot_land(tf)
        self.spot_ships()
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            self.spot_from_shore(tf)
        self.surface_hour()
        day = getattr(self.sim, "tick_count", 0) // 24
        if day != self.last_day:
            self.last_day = day
            self.daily_tick()

    def _advance(self, tf):
        if tf.status == SAILING and not self._burn(tf):
            return
        tf.hours_left -= 1
        if tf.hours_left > 0:
            return
        if tf.status == RAISING_STEAM:
            tf.status, tf.hours_left = SAILING, self.tf_step_hours(tf)
            self._sync(tf)
            return
        tf.location = tf.route.pop(0)
        tf.port_hours = 0
        if tf.route:
            tf.hours_left = self.tf_step_hours(tf)
        else:
            tf.status = self._rest_status(tf)
            tf.hours_left = 0
            tf.manual = False                     # there: a surface force hunts again
            if not self.is_water(tf.location):
                tf.returning = False
            if tf.status == ANCHORED:
                self._tell(tf.nation, f"{tf.name} anchors off {self.province_name(tf.location)}: no berth free "
                                      f"for its {len(tf.ship_ids)} ships ({self.port_berths(tf.location)} berths).")
            if tf.status in IN_PORT:
                standing = self.port_standing(tf.nation, tf.location)
                if standing in (FOREIGN, NEUTRAL):
                    self._tell(tf.nation, f"{tf.name} puts in at {self.province_name(tf.location)}, a "
                                          f"{'neutral' if standing == NEUTRAL else 'foreign'} port: "
                                          f"{PORT_VISIT_HOURS} hours before it must leave"
                               + (" or be interned." if standing == NEUTRAL else "."))
        self._sync(tf)

    def _burn(self, tf):
        """An hour's coal for every ship. False (and the task force stops) when one has none left."""
        knots = self.tf_speed(tf)
        empty = None
        for ship in self.tf_ships(tf):
            ship.fuel = max(0.0, ship.fuel - ship.fuel_per_hour(knots))
            if ship.fuel <= 0 and ship.fuel_per_hour(knots) > 0 and empty is None:
                empty = ship
        if empty is None:
            return True
        tf.route, tf.hours_left, tf.out_of_fuel = [], 0, True
        tf.status = self._rest_status(tf)
        self._sync(tf)
        self._tell(tf.nation, f"{tf.name} stops off {self.province_name(tf.location)}: the {empty.name} "
                              f"is out of coal.", public=True)
        return False

    def _burn_idle(self, tf, status):
        """An hour's coal for a force that isn't sailing: idling at sea or raising steam. One
        that runs dry at sea is stuck there (out of coal); raising steam it stays in port."""
        empty = None
        patrol = self.patrol_knots(tf) if status == AT_SEA else 0.0
        for ship in self.tf_ships(tf):
            use = ship.fuel_per_hour(patrol) if patrol else ship.idle_fuel_per_hour(status)
            if use <= 0:
                continue
            ship.fuel = max(0.0, ship.fuel - use)
            if ship.fuel <= 0 and empty is None:
                empty = ship
        if empty is None or tf.out_of_fuel:
            return
        tf.route, tf.hours_left, tf.out_of_fuel = [], 0, True
        tf.status = self._rest_status(tf)
        self._sync(tf)
        self._tell(tf.nation, f"{tf.name} is out of coal off {self.province_name(tf.location)}: the {empty.name} "
                              f"burnt the last of it idling.", public=True)

    def fuel_needed(self, tf, hours):
        """Coal each ship needs for this many hours of sailing at the task force's pace."""
        knots = self.tf_speed(tf)
        return {s.id: s.fuel_per_hour(knots) * hours for s in self.tf_ships(tf)}

    def idle_hours(self, tf):
        """Hours it can idle at sea on the coal it has (None: no limit)."""
        hours = [s.fuel / s.idle_fuel_per_hour(AT_SEA) for s in self.tf_ships(tf) if s.idle_fuel_per_hour(AT_SEA) > 0]
        return min(hours) if hours else None

    def range_hours(self, tf):
        """Hours it can sail on the coal it has (None: no limit, a sailing force)."""
        knots = self.tf_speed(tf)
        hours = [s.fuel / s.fuel_per_hour(knots) for s in self.tf_ships(tf) if s.fuel_per_hour(knots) > 0]
        return min(hours) if hours else None

    def route_info(self, tf):
        """(provinces left, hours to arrive) for the task force's voyage, or None."""
        if tf is None or not getattr(tf, "route", None):
            return None
        step = self.tf_step_hours(tf)
        hours = tf.hours_left + step * (len(tf.route) - 1)
        if tf.status == RAISING_STEAM:
            hours += step
        return list(tf.route), hours

    # --- Ports -----------------------------------------------------------------------------------

    def _in_port(self, tf):
        """A task force lying in a foreign port: the clock runs; in peace it is then asked to
        leave, at war it is interned."""
        if tf.status not in IN_PORT or tf.route or self.is_water(tf.location):
            tf.port_hours = 0
            return
        standing = self.port_standing(tf.nation, tf.location)
        if standing not in (FOREIGN, NEUTRAL):
            tf.port_hours = 0
            return
        tf.port_hours += 1
        if tf.port_hours < PORT_VISIT_HOURS:
            return
        host = self._root(self.port_owner(tf.location))
        port = self.province_name(tf.location)
        if standing == NEUTRAL:
            ships = self.tf_ships(tf)
            for ship in ships:
                ship.interned_by = host
            self._dissolve(tf, INTERNED)
            self._tell(tf.nation, f"{tf.name} stayed past {PORT_VISIT_HOURS} hours in neutral {port}: "
                                  f"{host} interns its {len(ships)} ships until the war is over.", public=True)
            return
        home = self.nearest_home_port(tf)
        tf.port_hours = 0
        if home is not None and self.order_move(tf.id, home):
            self._tell(tf.nation, f"{host} asks {tf.name} to leave {port}: it sails for "
                                  f"{self.province_name(home)}.")
        else:
            self._tell(tf.nation, f"{host} asks {tf.name} to leave {port}, but it has no way home.")

    def nearest_home_port(self, tf):
        """The closest port of its own nation it can reach: where it was formed first."""
        if self.port_standing(tf.nation, tf.formed_at) == HOME and self.path(tf, tf.formed_at) is not None:
            return tf.formed_at
        best = None
        for province in self.sim.game_map.provinces:
            pid = province.get("id")
            if pid == tf.location or not self.is_port(pid) or self.port_standing(tf.nation, pid) != HOME:
                continue
            route = self.path(tf, pid)
            if route and (best is None or len(route) < best[0]):
                best = (len(route), pid)
        return best[1] if best else None

    def can_buy_coal(self, ship):
        """Coal and food: in own and allied ports, and bought in a foreign port in peace; not in
        a neutral port at war."""
        return (ship.status in IN_PORT and not self.is_water(ship.location)
                and self.port_standing(ship.nation, ship.location) in (HOME, ALLIED, FOREIGN))

    def can_repair(self, ship):
        return (ship.status == DOCKED and not self.is_water(ship.location)
                and self.port_standing(ship.nation, ship.location) in (HOME, ALLIED))

    def ai_form_surface(self):
        """At war with a nation that has ships, the AI puts the free warships in each of its own
        ports into a surface combat task force (which then hunts)."""
        armed = {self._root(s.nation) for s in self.ships.values() if s.status != INTERNED}
        groups = {}
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            root = self._root(ship.nation)
            if (not self.ai_runs(ship.nation) or ship.civilian or ship.tf_id or ship.status != DOCKED
                    or not is_warship(ship) or ship.guns <= 0
                    or not ship.can_sail() or self.port_standing(ship.nation, ship.location) != HOME):
                continue
            if not any(self.sim.at_war(root, other) for other in sorted(armed) if other != root):
                continue
            groups.setdefault((ship.nation, ship.location), []).append(ship.id)
        for (nation, port), ids in sorted(groups.items()):
            tf, _ = self.form_task_force(ids, "surface")
            if tf is not None:
                self._tell(nation, f"{tf.name} puts to sea from {self.province_name(port)} to seek out the enemy.")

    def ai_form_cargo(self):
        """Free cargo ships lying in their own ports go into automatic cargo task forces, so
        the logistics planner can use them: the AI's always, the player's unless the player
        disbanded their task force (the ship then waits for the player's orders)."""
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            auto = self.ai_runs(ship.nation) or not getattr(ship, "player_hold", False)
            if (ship.kind == CARGO_SHIP and auto and not ship.civilian and not ship.tf_id and ship.status == DOCKED
                    and self.port_standing(ship.nation, ship.location) == HOME and ship.can_sail()):
                self.form_task_force([ship.id], "cargo")

    def daily_tick(self):
        self.ai_form_cargo()
        self.ai_form_surface()
        self.ai_bombard()
        self.check_brigades()
        self.sync_hq_units()
        self.ai_land_crews()
        self.ai_requisition()
        if getattr(self.sim, "current_day", 0) == 1:
            self.academy_tick()
        self._daily_ships()
        self.fill_posts()

    def _daily_ships(self):
        """Food runs down at sea; own and allied ports repair, refuel and resupply (a foreign port in
        peace sells coal and food, no repairs); interned ships go free once their war is over."""
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            if ship.status == INTERNED:
                if self._war_of(ship.nation) is None:
                    ship.status, ship.interned_by = DOCKED, None
                    self._tell(ship.nation, f"The war is over: the {ship.name} is released at "
                                            f"{self.province_name(ship.location)}.")
                continue
            if self.is_water(ship.location):
                ship.supply = max(0, ship.supply - SUPPLY_PER_DAY_AT_SEA)
                if ship.supply <= 0:
                    ship.moral = max(0, ship.moral - HUNGRY_MORALE_PER_DAY)
            if self.can_buy_coal(ship):
                pace = ANCHOR_SUPPLY_SHARE if ship.status == ANCHORED else 1.0
                ship.fuel = min(float(ship.fuelCapacity), ship.fuel + ship.fuelCapacity * REFUEL_PER_DAY * pace)
                ship.supply = min(100, ship.supply + int(RESUPPLY_PER_DAY * pace))
            if not self.can_repair(ship):
                continue
            self.refill_shells(ship)
            ship.hull = min(100, ship.hull + REPAIR_PER_DAY)
            ship.systems = min(100, ship.systems + REPAIR_PER_DAY)
            ship.engine = min(100, ship.engine + REPAIR_PER_DAY)
            if (self.port_standing(ship.nation, ship.location) == HOME and ship.current_crew < ship.crew
                    and not ship.landed_unit):
                # A whole new crew (after a mutiny) is signed on more slowly than a crew is made up.
                pace = RECRUIT_CREW_PER_DAY if ship.recruiting else CREW_BACK_PER_DAY
                ship.current_crew = min(ship.crew, ship.current_crew + max(1, int(ship.crew * pace)))
            if ship.recruiting and ship.current_crew >= ship.crew:
                ship.recruiting = False
                self._tell(ship.nation, f"The {ship.name} has its new crew.")

    # --- Sight -----------------------------------------------------------------------------------

    def watched(self, tf):
        """Land provinces a task force watches: the port it lies in, or the shores beside it."""
        if not self.is_water(tf.location):
            return [tf.location]
        return sorted(n for n in self._neighbours(tf.location) if not self.is_water(n))

    def commander_skill(self, tf):
        """The commander's skill (the army skill stands in until people have a naval one)."""
        person = self.sim.people_manager.get_person(self.commander_id(tf) or 0)
        return int(getattr(person, "skill_navy", 0) or 0) if person else 0

    def tf_spotting(self, tf, ashore=False):
        """A task force's eyes: its best spotting gear, its commander's skill, its number of ships
        and, under way, its speed, less the size of the water it is on (and better ashore from a
        port). The enemy's size counts on the other side of the roll (tf_visibility)."""
        ships = self.tf_ships(tf)
        if not ships:
            return 0
        power = SPOT_BASE + SPOT_PER_EQUIPMENT * max(s.spotEquipment for s in ships)
        power += self.commander_skill(tf) // SPOT_SKILL_DIVISOR
        power += min(SPOT_EXTRA_SHIPS_MAX, SPOT_PER_EXTRA_SHIP * (len(ships) - 1))
        if tf.status == SAILING:
            power += int(SPOT_PER_KNOT * self.tf_speed(tf))
        elif self.patrol_knots(tf):
            power += int(SPOT_PER_KNOT * self.patrol_knots(tf))   # patrolling at speed
        power -= self.size_penalty(tf.location)
        if ashore and not self.is_water(tf.location):
            power += SPOT_IN_PORT
        return max(0, power)

    def tf_visibility(self, tf):
        ships = self.tf_ships(tf)
        if not ships:
            return 0
        return max(s.visibility() for s in ships) + VISIBILITY_PER_EXTRA_SHIP * (len(ships) - 1)

    def spot_chance(self, tf, target_visibility, ashore=False):
        return (self.tf_spotting(tf, ashore) + target_visibility) // 2

    def spot_land(self, tf):
        """Roll to spot other nations' units on the watched shores; forget those gone from them."""
        sim = self.sim
        watched = set(self.watched(tf))
        root = self._root(tf.nation)
        keep = []
        for unit_id in tf.units_spoted:
            unit = sim._find_unit_by_id(unit_id)
            if unit is not None and unit.location in watched:
                keep.append(unit_id)
        tf.units_spoted = keep
        for province_id in sorted(watched):
            for unit in sim.get_unit_by_location(province_id):
                if unit.id in tf.units_spoted or self._root(unit.nation) == root:
                    continue
                if random.randint(0, 100) < self.spot_chance(tf, unit.visibility, ashore=True):
                    tf.units_spoted.append(unit.id)

    def spot_ships(self):
        """Each task force rolls to spot other nations' task forces in its own province (ships
        meet only there); what it spotted stays spotted while both stay there."""
        forces = sorted(self.task_forces.values(), key=lambda t: t.number)
        for tf in forces:
            tf.tfs_spoted = [i for i in tf.tfs_spoted
                             if i in self.task_forces and self.task_forces[i].location == tf.location]
        for tf in forces:
            tf.spoted_by = [i for i in tf.spoted_by if i in self.task_forces and tf.id in self.task_forces[i].tfs_spoted]
        for tf in forces:
            root = self._root(tf.nation)
            for other in forces:
                if other is tf or other.location != tf.location or self._root(other.nation) == root:
                    continue
                if other.id in tf.tfs_spoted:
                    continue
                if random.randint(0, 100) < self.spot_chance(tf, self.tf_visibility(other)):
                    tf.tfs_spoted.append(other.id)
                    other.spoted_by.append(tf.id)

    def unit_spotting(self, unit, tf):
        """A land unit's eyes on a task force: its own spotting (as against units in a province
        beside it, or in its own when the force lies in its port), less the size of the water."""
        where = 0 if self.is_water(tf.location) else 1
        try:
            power = unit.return_spotting(where)
        except (AttributeError, IndexError, TypeError):
            power = 0
        return max(0, power - self.size_penalty(tf.location))

    def spot_from_shore(self, tf):
        """Land units on the shores a task force passes (or in the port it lies in) roll to spot
        it: (their spotting less the size of the water + its visibility) / 2. Ships are seen by
        their size. A unit keeps it in sight while both stay where they are."""
        sim = self.sim
        watched = set(self.watched(tf))
        root = self._root(tf.nation)
        keep = []
        for unit_id in tf.spoted_by_units:
            unit = sim._find_unit_by_id(unit_id)
            if unit is not None and unit.location in watched:
                keep.append(unit_id)
        tf.spoted_by_units = keep
        visibility = self.tf_visibility(tf)
        for province_id in sorted(watched):
            for unit in sim.get_unit_by_location(province_id):
                if unit.id in tf.spoted_by_units or self._root(unit.nation) == root:
                    continue
                if random.randint(0, 100) < (self.unit_spotting(unit, tf) + visibility) // 2:
                    tf.spoted_by_units.append(unit.id)

    def tfs_seen_by(self, roots):
        """Task force ids these nations (root tags) have spotted: from their ships or from the shore."""
        seen = set()
        for tf in self.task_forces.values():
            if self._root(tf.nation) in roots:
                seen.update(tf.tfs_spoted)
            elif any(self._root(getattr(self.sim._find_unit_by_id(u), "nation", None)) in roots
                     for u in tf.spoted_by_units):
                seen.add(tf.id)
        return seen

    def units_seen_by(self, roots):
        """Land unit ids the task forces of these nations (root tags) watch."""
        seen = set()
        for tf in self.task_forces.values():
            if self._root(tf.nation) in roots:
                seen.update(tf.units_spoted)
        return seen

    def lit_by(self, roots):
        """Provinces the ships of these nations light under the fog: where they are and the
        shores beside them."""
        lit = set()
        for ship in self.ships.values():
            if self._root(ship.nation) in roots:
                lit.add(ship.location)
                if self.is_water(ship.location):
                    lit.update(self._neighbours(ship.location))
        return lit

    # --- Messages --------------------------------------------------------------------------------

    def _tell(self, nation, text, public=False):
        sim = self.sim
        date = f"{getattr(sim, 'current_day', '')} {getattr(sim, 'current_month', '')}/{getattr(sim, 'current_year', '')}"
        self.log.append((date, nation, text))
        del self.log[:-200]
        if self._root(nation) == self._root(getattr(sim, "player_nation", None)):
            self.player_messages.append(text)
            del self.player_messages[:-20]
        politics = getattr(sim, "politics", None)
        if public and politics is not None:
            politics.add_log(self._root(nation), text)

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
            if ship.civilian:
                continue                   # merchant masters are not the navy's officers
            if not ship.captain_id:
                person = self._recruit(ship.nation, [ship.home], best=True)
                if person is not None:
                    self._post(person, captain_rank(ship.crew), f"ship:{ship.id}")
                    ship.captain_id = person.id
            wanted = min(MAX_SHIP_OFFICERS, 1 + ship.crew // CREW_PER_OFFICER)
            while len(ship.officers) < wanted:
                person = self._recruit(ship.nation, [ship.home])
                if person is None:
                    break
                self._post(person, 0, f"ship:{ship.id}")
                ship.officers.append(person.id)
        posted = [p for p in self.sim.people_manager.people_list[1:]
                  if p is not None and getattr(p, "job", 0) == NAVY_JOB and getattr(p, "alive", False)]
        self._join_navy_faction(posted)
        self.academy_tick()

    def _recruit(self, nation, homes, best=False, types=(1,)):
        """An unassigned adult of the nation: from these provinces first, then its ports,
        then anywhere. best: the most senior; otherwise the youngest (junior officers).
        types: the person types taken (1, the officer class; a merchant's master may be another)."""
        people = self.sim.people_manager
        root = self.sim._get_root_nation_tag(nation)
        # A navy serves its whole country: Brazil's ships take men from Rio Grande do Sul too.
        pool = [p for p in people.people_list[1:]
                if p is not None and getattr(p, "alive", False)
                and (p.nation == nation or self.sim._get_root_nation_tag(p.nation) == root)
                and getattr(p, "Personality", 3) != 0 and p.age >= ADULT_AGE
                and getattr(p, "Unit", 0) in (0, None, "") and getattr(p, "job", 0) in (0, NAVY_JOB)
                and getattr(p, "type", 0) in types]
        if not pool:
            return None
        politics = getattr(self.sim, "politics", None)
        state = politics.nation_politics(root) if politics is not None and hasattr(politics, "nation_politics") else None
        ruling = getattr(state, "ruling_party", None)

        def order(p):
            if getattr(p, "job", 0) == NAVY_JOB:          # an officer ashore awaiting a post comes first
                return (-1, 0, -int(getattr(p, "navy_rank", 0) or 0), p.id)
            # The navy's officers come from the governing party first (a state's own navy).
            other_party = 1 if ruling is not None and p.party != ruling else 0
            here = (0 if p.home in homes else 1 if self.is_port(p.home) else 2) + (0 if p.nation == nation else 3)
            seniority = -(p.age + p.skill_navy / 2) if best else p.age
            return (other_party, here, seniority, p.id)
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
        ship = self.brigade_of(person)
        if ship is not None:
            unit = self.sim._find_unit_by_id(ship.landed_unit)
            return f"Leads the {unit.name if unit else 'naval brigade'} ashore"
        if self.is_naval_cadet(person):
            return "Naval academy"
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
