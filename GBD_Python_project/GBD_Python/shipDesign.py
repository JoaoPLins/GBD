"""Ship designs, after Rule the Waves: a design is a weight budget.

A design (ShipDesign) is a hull of some displacement and length, with engines for its speed,
armour (belt, deck, turrets), up to three batteries of guns (main, secondary, tertiary),
torpedo tubes, coal, and for merchant hulls cargo holds or troop decks. Everything weighs
something (weights()); a design is sound when it all fits in its displacement (problems()).
Ships are built to a design: a ship's speed, crew, coal, guns and armour come from it.

Guns (GUNS, by calibre in inches, 1904 technology):
* weight: tons a gun and its mounting weigh (a turret adds MOUNTS' factor and its armour);
* shell: pounds; with the hits the damage it does (shell_damage) and how it shells land;
* range: yards it reaches; inside a fight the bigger guns open fire first and the small ones
  only up close;
* pen: inches of armour it pierces at point blank, falling off with range (penetration);
* rof: rounds a minute; crew: men a gun.

Fire control (FIRE_CONTROL, 0 to 3): how well the guns are laid at range. It multiplies every
shot's chance to hit, in a fight and in a bombardment, and the better sets weigh a share of the
displacement (range clocks, plotting rooms, voice pipes and a control top).

Weights (weights()):
* hull: the structure, a share of the displacement (more for a fine, long hull);
* machinery: horsepower for the speed by the Admiralty coefficient (displacement^2/3 x
  speed^3 / ADMIRALTY), MACHINERY_TONS_PER_HP;
* armour: belt (both sides of most of the length), deck (most of the hull's area), turrets
  (by the calibre of the guns they hold);
* guns and their shells (rounds per gun), torpedo tubes, coal, holds and troop decks, and the
  crew and stores.
"""
import math

from savegame import Saveable

ROLES = ("main", "secondary", "tertiary")
ROLE_LABELS = {"main": "Main", "secondary": "Secondary", "tertiary": "Tertiary"}

# calibre (in.): label, gun and mount weight (t), shell (lb), range (yd), pen (in. at point
# blank), rounds a minute, crew a gun
GUNS = {
    1.0:  {"label": '1 in. (1 pdr)',   "weight": 0.15, "shell": 1,   "range": 2500,  "pen": 0.3,  "rof": 25, "crew": 2},
    1.5:  {"label": '1.5 in. (3 pdr)', "weight": 0.3,  "shell": 3.3, "range": 4000,  "pen": 0.6,  "rof": 20, "crew": 3},
    2.2:  {"label": '2.2 in. (6 pdr)', "weight": 0.5,  "shell": 6,   "range": 5000,  "pen": 1.0,  "rof": 15, "crew": 3},
    3.0:  {"label": '3 in.',           "weight": 1.2,  "shell": 12,  "range": 7000,  "pen": 1.6,  "rof": 12, "crew": 5},
    4.0:  {"label": '4 in.',           "weight": 2.5,  "shell": 31,  "range": 8000,  "pen": 2.5,  "rof": 8,  "crew": 7},
    4.7:  {"label": '4.7 in.',         "weight": 4.0,  "shell": 45,  "range": 9000,  "pen": 3.2,  "rof": 6,  "crew": 8},
    6.0:  {"label": '6 in.',           "weight": 7.0,  "shell": 100, "range": 10000, "pen": 5.0,  "rof": 5,  "crew": 12},
    7.5:  {"label": '7.5 in.',         "weight": 15.0, "shell": 200, "range": 11500, "pen": 7.0,  "rof": 2.5, "crew": 16},
    8.0:  {"label": '8 in.',           "weight": 17.0, "shell": 250, "range": 12000, "pen": 7.5,  "rof": 2,  "crew": 18},
    9.2:  {"label": '9.2 in.',         "weight": 25.0, "shell": 380, "range": 12500, "pen": 9.0,  "rof": 1.5, "crew": 22},
    10.0: {"label": '10 in.',          "weight": 30.0, "shell": 500, "range": 13000, "pen": 10.0, "rof": 1.2, "crew": 25},
    12.0: {"label": '12 in.',          "weight": 50.0, "shell": 850, "range": 14000, "pen": 12.0, "rof": 1.0, "crew": 30},
}
CALIBRES = sorted(GUNS)
# How a gun is mounted: weight factor on the gun, and which calibres may use it.
MOUNTS = {
    "turret":   {"label": "Turret",   "factor": 1.6, "min": 4.7, "max": 12.0,
                 "text": "Armoured turret (turret armour): heavy, protected, wide arcs."},
    "barbette": {"label": "Barbette", "factor": 1.3, "min": 4.7, "max": 12.0,
                 "text": "Open barbette with a shield: lighter than a turret, less protected."},
    "casemate": {"label": "Casemate", "factor": 1.25, "min": 3.0, "max": 7.5,
                 "text": "In the hull side behind the belt: protected, low and wet in a sea."},
    "deck":     {"label": "Deck",     "factor": 1.0, "min": 1.0, "max": 6.0,
                 "text": "On deck behind a shield: light and exposed."},
}
MOUNT_ORDER = ("turret", "barbette", "casemate", "deck")
DEFAULT_ROUNDS = {"main": 80, "secondary": 150, "tertiary": 250}

HULLS = {
    "warship":  {"label": "Warship", "structure": 0.37, "stores": 0.06},
    "merchant": {"label": "Merchant", "structure": 0.18, "stores": 0.03},
}
KINDS = ("armored_cruiser", "cruiser", "coast_defence", "torpedo_gunboat", "gunboat", "river_gunboat",
         "troop_ship", "cargo_ship")

ADMIRALTY = 200                # displacement^2/3 x knots^3 / horsepower, for a hull of BASE_FINENESS
BASE_FINENESS = 5.5            # length (m) over displacement^1/3
MACHINERY_TONS_PER_HP = 0.08   # triple expansion engines and boilers of 1904...
MACHINERY_SMALL = 2.5          # ...plus this x the square root of the horsepower (small engines weigh more for their power)
COAL_PER_HP_HOUR = 0.0008      # tons of coal an hour per horsepower at top speed
BELT_HEIGHT = 2.6              # metres of belt above and below the waterline
BELT_COVER = 0.65              # share of the length the belt covers
DECK_COVER = 0.6               # share of the hull's area the armoured deck covers
STEEL = 7.85                   # tons a cubic metre
INCH = 0.0254
TURRET_ARMOUR_PER_INCH = 0.8   # tons per inch of turret armour per inch of calibre a turret gun
TORPEDO_TUBE_TONS = 3.0        # a tube and its two torpedoes
TROOP_TONS = 0.4               # tons of deck and stores a soldier carried
CREW_TONS = 0.15               # a man of the crew and his kit
TOP_WEIGHT_SHARE = 0.25        # guns, mounts and turret armour may weigh at most this of the displacement
SHELL_DAMAGE = 30              # hull points (of 100) a shell does: shell lb / displacement x this

LIMITS = {
    "displacement": (100, 15000),
    "fineness": (3.5, 9.0),
    "draft": (1.0, 9.0),
    "speed": (4, 26),
    "belt": (0, 14),
    "deck": (0, 4),
    "turret": (0, 14),
    "fuel": (0, 3000),
    "count": (0, 24),
    "rounds": (20, 400),
    "torpedoes": (0, 8),
}


def gun(calibre):
    return GUNS.get(float(calibre))


def calibre_label(calibre):
    spec = gun(calibre)
    return spec["label"] if spec else f"{calibre} in."


def penetration(calibre, yards):
    """Inches of armour the gun pierces at this range (falls to 40% at its longest range)."""
    spec = gun(calibre)
    if spec is None:
        return 0.0
    return spec["pen"] * max(0.0, 1 - 0.6 * min(1.0, yards / spec["range"]))


def shell_damage(calibre, displacement):
    """Hull points (of 100) a hit of this calibre does to a ship of this displacement."""
    spec = gun(calibre)
    if spec is None:
        return 0.0
    return spec["shell"] / max(100, displacement) * SHELL_DAMAGE


def battery(role, calibre, count, mount="deck", rounds=None):
    return {"role": role, "calibre": float(calibre), "count": int(count), "mount": mount,
            "rounds": int(rounds if rounds is not None else DEFAULT_ROUNDS[role])}


# level: label, multiplier on the chance to hit, share of the displacement it weighs
FIRE_CONTROL = {
    0: {"label": "None (the gun layer's eye)", "accuracy": 0.6, "share": 0.0},
    1: {"label": "Optical rangefinder", "accuracy": 1.0, "share": 0.0},
    2: {"label": "Rangefinders and range clock", "accuracy": 1.25, "share": 0.003},
    3: {"label": "Central fire control", "accuracy": 1.5, "share": 0.007},
}


def fire_control_accuracy(level):
    return FIRE_CONTROL.get(int(level), FIRE_CONTROL[1])["accuracy"]


class ShipDesign(Saveable):
    """A class of ship. Ships built to it take their numbers from it (navy.Ship.from_design)."""
    SAVE_KIND = "ship_design"

    def __init__(self, design_id, name, nation, kind="gunboat", hull="warship", displacement=500, length=50.0,
                 draft=3.0, speed=10.0, belt=0.0, deck=0.0, turret=0.0, fuel=50, batteries=None, torpedoes=0,
                 cargo=0, troops=0, sail=False, spot=1, year=1900, fire_control=1):
        self.id = str(design_id)
        self.name = name
        self.nation = nation
        self.kind = kind
        self.hull = hull
        self.displacement = int(displacement)
        self.length = float(length)
        self.draft = float(draft)
        self.speed = float(speed)
        self.belt = float(belt)          # inches
        self.deck = float(deck)
        self.turret = float(turret)
        self.fuel = int(fuel)            # tons of coal, the normal load
        self.batteries = [dict(b) for b in (batteries or [])]
        self.torpedoes = int(torpedoes)  # tubes
        self.cargo = int(cargo)          # tons of hold
        self.troops = int(troops)        # soldiers carried, the crew aside
        self.sail = bool(sail)
        self.spot = int(spot)            # lookouts and optics, 1 to 3: sight
        self.fire_control = int(fire_control)   # FIRE_CONTROL level, 0 to 3: aim
        self.year = int(year)

    def after_load(self, ctx=None):
        if not hasattr(self, "fire_control"):
            self.fire_control = 1

    @classmethod
    def from_data(cls, row):
        batteries = [battery(b["role"], b["calibre"], b["count"], b.get("mount", "deck"), b.get("rounds"))
                     for b in row.get("batteries", [])]
        return cls(row["id"], row["name"], row["nation"], kind=row.get("kind", "gunboat"),
                   hull=row.get("hull", "warship"), displacement=row["displacement"], length=row["length"],
                   draft=row.get("draft", 3.0), speed=row.get("speed", 10), belt=row.get("belt", 0),
                   deck=row.get("deck", 0), turret=row.get("turret", 0), fuel=row.get("fuel", 0),
                   batteries=batteries, torpedoes=row.get("torpedoes", 0), cargo=row.get("cargo", 0),
                   troops=row.get("troops", 0), sail=row.get("sail", False), spot=row.get("spot", 1),
                   year=row.get("year", 1900), fire_control=row.get("fire_control", 1))

    def copy(self, design_id, name=None, nation=None):
        twin = ShipDesign(design_id, name or self.name, nation or self.nation)
        twin.__dict__.update({k: (list(map(dict, v)) if k == "batteries" else v)
                              for k, v in self.__dict__.items() if k not in ("id", "name", "nation")})
        return twin

    # --- The hull --------------------------------------------------------------------------

    def fineness(self):
        return self.length / max(1.0, self.displacement) ** (1 / 3)

    def beam(self):
        return self.length / max(3.0, 0.9 * self.fineness() + 0.9)

    def horsepower(self):
        """Indicated horsepower for the speed (none under sail)."""
        if self.sail:
            return 0
        coefficient = ADMIRALTY * (self.fineness() / BASE_FINENESS) ** 0.8
        return int(self.displacement ** (2 / 3) * self.speed ** 3 / coefficient)

    def machinery_tons(self):
        hp = self.horsepower()
        return hp * MACHINERY_TONS_PER_HP + MACHINERY_SMALL * math.sqrt(hp)

    def fuel_use(self):
        """Tons of coal an hour at top speed."""
        return round(self.horsepower() * COAL_PER_HP_HOUR, 2)

    def battery(self, role):
        return next((b for b in self.batteries if b.get("role") == role and b.get("count", 0) > 0), None)

    def gun_count(self):
        return sum(b["count"] for b in self.batteries)

    def crew(self):
        """Officers and men: seamen for the hull, stokers for the engines, gunners for the guns."""
        guns = sum(gun(b["calibre"])["crew"] * b["count"] for b in self.batteries if gun(b["calibre"]))
        if self.hull == "merchant":
            return int(10 + self.displacement * 0.012 + self.horsepower() / 150 + guns)
        return int(10 + self.displacement * 0.025 + self.horsepower() / 100 + guns + 4 * self.torpedoes)

    def min_crew(self):
        return max(1, math.ceil(self.crew() * 0.6))

    # --- Weights -----------------------------------------------------------------------------

    def weights(self):
        """{part: tons}."""
        hull = HULLS.get(self.hull, HULLS["warship"])
        structure = self.displacement * hull["structure"] * (1 + 0.04 * (self.fineness() - BASE_FINENESS))
        belt = self.belt * INCH * self.length * BELT_COVER * BELT_HEIGHT * 2 * STEEL
        deck = self.deck * INCH * self.length * self.beam() * DECK_COVER * STEEL
        turret_calibres = sum(b["calibre"] * b["count"] for b in self.batteries if b.get("mount") == "turret")
        turrets = self.turret * turret_calibres * TURRET_ARMOUR_PER_INCH
        guns = sum(gun(b["calibre"])["weight"] * MOUNTS[b.get("mount", "deck")]["factor"] * b["count"]
                   for b in self.batteries if gun(b["calibre"]))
        shells = sum(gun(b["calibre"])["shell"] * b["count"] * b["rounds"] for b in self.batteries
                     if gun(b["calibre"])) / 2240
        crew = self.crew()
        return {
            "Hull": structure,
            "Machinery": self.machinery_tons(),
            "Belt armour": belt,
            "Deck armour": deck,
            "Turret armour": turrets,
            "Guns and mounts": guns,
            "Shells": shells,
            "Torpedoes": self.torpedoes * TORPEDO_TUBE_TONS,
            "Fire control": self.displacement * FIRE_CONTROL.get(self.fire_control, FIRE_CONTROL[1])["share"],
            "Coal": float(self.fuel),
            "Holds": float(self.cargo),
            "Troop decks": self.troops * TROOP_TONS,
            "Crew and stores": crew * CREW_TONS + self.displacement * hull["stores"],
        }

    def total(self):
        return sum(self.weights().values())

    def spare(self):
        """Tons left over (negative: overweight)."""
        return self.displacement - self.total()

    def top_weight(self):
        w = self.weights()
        return w["Guns and mounts"] + w["Turret armour"]

    def problems(self):
        """What makes the design unsound (empty: it can be built)."""
        out = []
        low, high = LIMITS["displacement"]
        if not low <= self.displacement <= high:
            out.append(f"Displacement must be {low:,} to {high:,} t.")
        low, high = LIMITS["fineness"]
        if not low <= self.fineness() <= high:
            out.append(f"The hull is too {'short' if self.fineness() < low else 'long'} for its displacement "
                       f"(length {self.length:g} m).")
        if self.fire_control not in FIRE_CONTROL:
            out.append("Fire control must be 0 to 3.")
        if self.spare() < 0:
            out.append(f"Overweight by {-self.spare():,.0f} t.")
        if self.top_weight() > self.displacement * TOP_WEIGHT_SHARE:
            out.append(f"Too much weight high up: guns and turrets weigh {self.top_weight():,.0f} t, at most "
                       f"{self.displacement * TOP_WEIGHT_SHARE:,.0f} t.")
        previous = None
        for role in ROLES:
            b = self.battery(role)
            if b is None:
                continue
            mount = MOUNTS.get(b.get("mount"))
            if mount is None:
                out.append(f"{ROLE_LABELS[role]} battery: no such mounting.")
            elif not mount["min"] <= b["calibre"] <= mount["max"]:
                out.append(f"{ROLE_LABELS[role]} battery: a {mount['label'].lower()} takes "
                           f"{mount['min']:g} to {mount['max']:g} in. guns.")
            if previous is not None and b["calibre"] >= previous:
                out.append(f"The {role} battery must be of a smaller calibre than the one above it.")
            previous = b["calibre"]
        if self.hull == "merchant":
            if self.belt or self.deck or self.turret:
                out.append("A merchant hull carries no armour.")
            if any(b["mount"] != "deck" or b["calibre"] > 4.7 for b in self.batteries if b["count"]):
                out.append("A merchant hull mounts only deck guns of 4.7 in. or less.")
        elif self.cargo or self.troops:
            out.append("Holds and troop decks need a merchant hull.")
        if self.turret and not any(b["mount"] == "turret" and b["count"] for b in self.batteries):
            out.append("Turret armour but no turrets.")
        return out

    def sound(self):
        return not self.problems()

    # --- Words ---------------------------------------------------------------------------------

    def armament_text(self):
        parts = [f"{b['count']}x{b['calibre']:g}" for role in ROLES for b in [self.battery(role)] if b]
        if self.torpedoes:
            parts.append(f"{self.torpedoes} TT")
        return ", ".join(parts) or "unarmed"

    def armour_text(self):
        if not (self.belt or self.deck or self.turret):
            return "unarmoured"
        return f"belt {self.belt:g}, deck {self.deck:g}, turrets {self.turret:g} in."

    def longest_range(self):
        return max((gun(b["calibre"])["range"] for b in self.batteries if b["count"] and gun(b["calibre"])), default=0)
