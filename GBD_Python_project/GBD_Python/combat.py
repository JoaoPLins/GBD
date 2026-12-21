"""Land battles, fought one hour at a time.

When a battle starts
    Two units of nations at war stand in the same province, or a unit is marching into a
    province held by the enemy (it engages from the next province, at long range). A unit
    in the next province that isn't moving toward the enemy starts nothing.

Decision turn
    The first hour each commander picks a stance: attacking (10), defending (5) or
    guerrilla/recon (9), from the odds as they see them, their personality and their
    military skill. Better commanders guess the enemy's size better. A loyal commander
    keeps a stance their superiors already gave the unit; the player's own units keep theirs.

Distance
    Set from both commanders' skill: a better defender keeps the enemy further away. A unit
    still marching in from the next province is far away whoever commands it. Attackers close
    the distance each hour; guerrillas open it.

Each hour
    1. Sight: a unit only fires at what it sees. A guerrilla rolls to stay hidden; the bigger
       it is, the worse the roll, and the bigger the unit looking for it, the better it looks.
    2. Time of day: night cuts sight and fire; guns don't fire in the dark.
    3. Artillery fires first, if the unit has guns, shells and a target in range.
    4. Under DIRECT_RANGE both sides fire their rifles: soldiers x direct damage, at a rate
       set by both sides' stances, aimed by how well they see the enemy. The two volleys are
       compared: the side that fires more suppresses the other.
    5. Deaths are taken from the soldiers, added to the losses, and cost morale and
       organization. A unit that breaks falls back to a safe neighbouring province.

Organization comes back by itself, an hour at a time, except for units that are quartered,
mobilizing, fighting or out of supply.
"""
import random

import unitSpeed
from collections import defaultdict

import lifecycle
from equipment import remove_stock
from savegame import Saveable, save_factory

ATTACK, DEFEND, GUERRILLA, SECURE = 10, 5, 9, 7
BOMBARD = 17              # artillery shelling a neighbouring province (not a battle stance)
RETREAT = -1              # a decision, not a unit status: the unit leaves the battle
STANCES = (ATTACK, DEFEND, GUERRILLA, SECURE)
ATTACKING_STANCES = (ATTACK,)
STANCE_NAMES = {ATTACK: "attack", DEFEND: "defend", GUERRILLA: "guerrilla/recon", SECURE: "secure the province",
                RETREAT: "retreat"}
PRISONER = "POW"          # person.Unit of a captured commander or officer

# Units that never pick a fight: logistics columns and HQs only ever defend.
NON_COMBAT_TYPES = (4, 5)
# Units that draw weapons from the stores where they stand (arm_units): infantry, cavalry,
# artillery and militia (militia after the rest; the logistics only bring them weapons the player
# sends). Columns and HQs don't need them.
ARMED_TYPES = (1, 2, 3, 6)
MILITIA_TYPE = 6
SMALL_ARMS_TYPES = (1, 4)  # rifles and pistols: one a man (machine guns are crewed)
MEN_PER_GUN = 80           # an artillery unit wants a gun for this many men
ARTILLERY_TYPE = 3        # equipment type of guns (equipment.csv)
# The kinds of weapon a unit is armed with, by equipment type: rifles and pistols for every
# man, guns for artillery. A unit may prefer one weapon of a kind (unit.preferred_equipment).
WEAPON_KINDS = {"arms": SMALL_ARMS_TYPES, "guns": (ARTILLERY_TYPE,)}


def weapon_kind(equipment_type):
    """'arms', 'guns' or None for an EquipmentType (or None)."""
    for kind, types in WEAPON_KINDS.items():
        if getattr(equipment_type, "type", None) in types:
            return kind
    return None


def weapons_needed(unit):
    """{kind: pieces the unit is armed with when complete}: a rifle a man, a gun for every
    MEN_PER_GUN men of artillery. Empty for units that don't draw weapons."""
    if getattr(unit, "type", None) not in ARMED_TYPES:
        return {}
    men = max(0, int(getattr(unit, "soldiers", 0) or 0))
    needed = {"arms": men}
    if unit.type == 3:
        needed["guns"] = men // MEN_PER_GUN
    return needed


def preferred_weapon(unit, kind):
    """The equipment id the unit wants for a kind, or None (the best there is)."""
    return (getattr(unit, "preferred_equipment", None) or {}).get(kind)

# Distances, in rough tens of metres.
DIRECT_RANGE = 100        # rifles reach under this
ARTILLERY_RANGE = 700     # guns reach under this
APPROACH_DISTANCE = 450   # a unit marching in from the next province starts this far, at least
APPROACH_PER_TICK = 20    # ... plus this for each hour it still has to march
MIN_DISTANCE = 20
PURSUIT_RATE = 0.12       # share of a retreating unit's men lost per point of speed the pursuers have over it
PURSUIT_MAX = 0.25        # at most (cavalry on guns: 0.12 x 1.3 = 16%; on infantry: 7%)
PURSUIT_NIGHT = 0.5       # in the dark the pursuit loses them
ADVANCE_PER_HOUR = 35     # how far a fully organized attacker closes in an hour of daylight
GUERRILLA_WITHDRAW = 10   # how far a guerrilla side opens the gap each hour
NO_COMMANDER_SKILL = 40

# Fire.
LETHALITY = 0.003         # deaths per point of effective direct fire
ARTILLERY_LETHALITY = 0.35
UNARMED_DD = 1            # direct damage per soldier with no weapon on record
AMMO_PER_SOLDIER = 10     # a unit's basic load: hours of hard firing it carries
SHELLS_PER_GUN = 40
SHELLS_PER_GUN_HOUR = 4
OUT_OF_AMMO_FIRE = 0.1    # bayonets and the last rounds

# Ammo fired per soldier per hour, by the unit's stance and whether the enemy attacks.
FIRE_RATE_ATTACKING = 1.0
FIRE_RATE_DEFENDING = 0.8     # the enemy is coming on
FIRE_RATE_BOTH_DEFENDING = 0.2
FIRE_RATE_GUERRILLA = 0.3
FIRE_RATE_SECURING = 0.5
FIRE_RATE_OTHER = 0.5         # caught marching, resting...

# A unit ordered in whose commander won't charge yet holds off at the edge of the province: it
# stays in the battle (scouting, its guns firing, counted by its friends) but doesn't close in,
# and goes in once the odds are good, when the rest of the army has come up. Only a disloyal
# commander halts short and gives up the attack.
HOLD_OFF_REFUSE_LOYALTY = 30
HOLD_OFF_HOURS = 24           # after this long holding off with no better odds, the attack is called off

# Hunger: units out of supply fight worse, lose heart faster and give up sooner.
HUNGRY_FIRE = 0.75            # their fire
HUNGRY_STRENGTH = 0.75        # what commanders (and the war AI) count them for
HUNGRY_MORALE = 1.5           # morale lost to casualties
HUNGRY_SURRENDER = 0.4        # chance a starving unit that breaks lays down its arms instead

# Bombardment: guns shelling a neighbouring province, outside a battle.
BOMBARD_LETHALITY = 0.6       # share of battle fire at that range
BOMBARD_BLIND_NEED = 15       # hit chance (of 100) on a target nobody on our side has spotted

# Guerrillas: by day they keep away; at night they close in and attack.
GUERRILLA_NIGHT_ADVANCE = 60  # how far guerrillas close in an hour of darkness
GUERRILLA_NIGHT_LIGHT = 0.8   # guerrillas see and shoot this well at night (others 0.3)
RAID_CHANCE = 35              # base chance (of 100) that a guerrilla raid on a unit it sees succeeds
RAID_SUPLY_PER_SOLDIER = 2    # supply a raid carries off, per guerrilla
RAID_AMMO_PER_SOLDIER = 1

# Securing the province: patrols and pickets, the counter to guerrillas.
SECURE_HIDE_PENALTY = 30      # guerrillas' hide roll is this much harder against securing units
SECURE_SEARCH = 2.0           # securing units search for guerrillas this much better
SECURE_RAID_GUARD = 0.5       # raids on a side that secures succeed this much less
SECURE_NIGHT_GUARD = 0.5      # ... and guerrillas close in this much slower at night

# Home ground: a unit raised in the province it fights in.
HOME_FIRE = 1.15
HOME_MORALE = 0.7             # share of morale lost to casualties
HOME_SIGHT = 15               # to searching and hiding rolls

# How much of the enemy's fire a unit takes, by stance.
EXPOSURE = {ATTACK: 1.2, DEFEND: 0.7, GUERRILLA: 0.5, SECURE: 0.9, 6: 0.6, 2: 1.3, 11: 1.3}
TERRAIN_COVER = {1: 1.0, 2: 0.85, 3: 0.7}   # plains, hills, mountains

# Morale and organization.
MORALE_PER_LOSS = 300     # losing 3% of the unit in an hour costs 9 morale
ORG_PER_LOSS = 200
ORG_PER_HOUR_FIGHTING = 1
BREAK_MORALE = 20
BREAK_ORGANIZATION = 10
ORG_REGAIN_PER_HOUR = 1
MORALE_REGAIN_EVERY = 4   # hours between each point of morale coming back
NO_REGAIN_STATUSES = (2, 11)   # quartered, mobilizing

# Battle rhythm.
REDECIDE_HOURS = 6        # commanders look at the fight again this often
STANDOFF_HOURS = 12       # with nobody attacking this long, someone has to move
STANDOFF_CLEAR_EDGE = 1.5 # the side that doesn't hold the province pulls out if the holders are
                          # this much stronger, and otherwise attacks
NO_AMMO_ODDS = 0.3        # how a commander weighs their odds with empty pouches
LOG_LINES = 300           # steps a battle keeps for the battle panel

# Retreat: a commander pulls out when the outlook they see falls under this, by personality.
RETREAT_OUTLOOK = {1: 0.15, 2: 0.25, 3: 0.3, 4: 0.4}
LOYAL_RETREAT_SHARE = 0.5 # a loyal commander holding orders only gives up when it's twice as bad
# Commanders don't run before they're hurt: a grim outlook alone only sends them off when it
# is hopeless (this share of their limit); otherwise the unit must have bled first.
HOPELESS_SHARE = 0.5
RETREAT_MIN_LOSSES = 0.08 # share of the unit lost in this battle
RETREAT_LOW_MORALE = 50
RETREAT_LOW_ORGANIZATION = 30
HOLDING_BONUS = 1.2       # defenders of a province they hold rate their position higher

# Shells that fall in the province damage its buildings.
BUILDING_DAMAGE = 0.04    # health lost per point of artillery power fired
REPAIR_START_HEALTH = 70  # buildings at or above this start repairs as soon as the battle ends
REPAIR_COOLDOWN_DAYS = 14 # worse ones wait this long first
REPAIR_PER_DAY = 2


def light(hour):
    """How much the hour lets soldiers see: 1 by day, less at dawn and dusk, little at night."""
    if 6 <= hour < 19:
        return 1.0
    if hour in (5, 19, 20):
        return 0.7
    return 0.3


# Named (not lambdas) so the defaultdicts that use them can be saved.
@save_factory
def _soldier_counts():
    return defaultdict(int)


@save_factory
def _new_war_stats():
    return {"killed": defaultdict(int), "captured": defaultdict(int), "destroyed": defaultdict(int),
            "surrendered": defaultdict(int), "trains": defaultdict(int)}


class Battle(Saveable):
    SAVE_KIND = "battle"

    def __init__(self, battle_id, province_id, tag_a, tag_b):
        self.id = battle_id
        self.province_id = province_id
        self.tags = {"a": tag_a, "b": tag_b}
        self.sides = {"a": [], "b": []}       # unit ids
        self.stance = {}                      # unit id -> stance chosen in the decision turn
        self.approaching = set()              # unit ids still marching in from the next province
        self.distance = None
        self.close = False                    # True once both sides stand in the province
        self.losses = defaultdict(int)        # unit id -> soldiers lost here
        self.side_losses = {"a": 0, "b": 0}
        self.hours = 0
        self.quiet_hours = 0                  # hours in a row with nobody attacking
        self.orders = {}                      # unit id -> stance it had before the battle
        self.cornered = set()                 # unit ids with nowhere to fall back: they fight to the last round
        self.decided_at = {}                  # unit id -> battle hour of its last decision
        self.active = True
        self.winner = None
        self.log = []                         # (battle hour, clock hour, phase, text, unit ids), newest last
        self.name = f"Battle of {province_id}"
        self.war_id = None
        self.feud = None                      # a fight between two lords of a state: {"a": lord id, "b": lord id}
        self.started = ""                     # "day month/year"
        self.ended = ""
        self.killed = {"a": 0, "b": 0}        # deaths only (side_losses also counts prisoners)
        self.forced = {"a": 0, "b": 0}        # units driven off: retreated, broke, withdrew, wiped out, surrendered
        self.last_rifle = -99                 # battle hour rifles last fired
        self.last_shell = -99                 # battle hour guns last fired

    def side_of(self, unit_id):
        for key, ids in self.sides.items():
            if unit_id in ids:
                return key
        return None

    def members(self):
        return self.sides["a"] + self.sides["b"]

    @staticmethod
    def other(side):
        return "b" if side == "a" else "a"

    def note(self, clock, phase, text, *unit_ids):
        """Record a step of the fight for the battle panel."""
        self.log.append((self.hours, clock, phase, text, tuple(unit_ids)))
        del self.log[:-LOG_LINES]


class CombatManager(Saveable):
    SAVE_KIND = "combat"

    def save_key(self):
        return "combat"

    def __init__(self, simulation):
        self.sim = simulation
        self.battles = {}         # province id -> active Battle
        self.unit_battle = {}     # unit id -> province id of its battle
        self.finished = []        # ended battles, newest last
        self.reports = []         # (date, nation tag, text), newest last
        self._distance_why = ""
        self.war_losses = defaultdict(int)   # root nation tag -> soldiers lost in battle
        self.retreating = {}      # unit id -> province it falls back to; can't be caught meanwhile
        self.prisoners = defaultdict(_soldier_counts)            # captor root tag -> {origin root tag: soldiers}
        self.captured_people = defaultdict(list)                 # captor root tag -> person ids held
        # Per war (war id): {"killed": {root tag: n}, "captured": {root tag: n}, "destroyed": {root tag: units}}
        self.war_stats = defaultdict(_new_war_stats)   # "trains": trains captured, by captor
        self.damaged = set()      # province ids with buildings to repair
        self.holding_off = {}     # unit id -> battle hour since its commander waits at the edge for better odds
        self.bombardments = {}    # artillery unit id -> neighbouring province it shells
        self.bombard_today = {}   # artillery unit id -> [hits, casualties] since the last report
        self._next_id = 1

    # --- Helpers ------------------------------------------------------------

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    def _commander(self, unit):
        return self.sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)

    def _skill(self, unit):
        person = self._commander(unit)
        return getattr(person, "skill_army", NO_COMMANDER_SKILL) if person is not None else NO_COMMANDER_SKILL

    def _name(self, unit):
        return getattr(unit, "name", str(unit.id))

    def report(self, tag, text, public=False):
        sim = self.sim
        tag = self._root(tag)
        self.reports.append((f"{sim.current_day} {sim.current_month}/{sim.current_year}", tag, text))
        del self.reports[:-200]
        if public and getattr(sim, "politics", None) is not None:
            sim.politics.add_log(tag, text)       # the politics log passes it on to the debug console
        elif hasattr(sim, "debug_note"):
            sim.debug_note("log", tag, text)

    def _date(self):
        sim = self.sim
        return f"{sim.current_day} {sim.current_month}/{sim.current_year}"

    def _war_for(self, tag_a, tag_b):
        """Id of the active war that sets these two nations against each other."""
        a, b = self._root(tag_a), self._root(tag_b)
        for war in getattr(self.sim, "wars", []):
            if not war.active:
                continue
            sides = war.sides_of(a)
            if sides is not None and b in sides[1]:
                return war.id
        return None

    def battles_of_war(self, war_id):
        """Finished and ongoing battles of a war, oldest first."""
        return [b for b in self.finished if b.war_id == war_id] + \
               [b for b in self.battles.values() if b.war_id == war_id]

    def _note(self, battle, phase, text, *units):
        battle.note(self.sim.current_hour, phase, text, *(getattr(u, "id", u) for u in units))

    def _province_name(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        return getattr(province, "name", None) or str(province_id)

    @staticmethod
    def can_fight(unit):
        return getattr(unit, "soldiers", 0) > 0 and getattr(unit, "status", 0) not in (0, 18)   # 18 at sea

    def in_battle(self, unit_id):
        return unit_id in self.unit_battle

    def battle_of(self, unit_id):
        return self.battles.get(self.unit_battle.get(unit_id))

    # --- Ammo ---------------------------------------------------------------

    @staticmethod
    def guns(unit, equipment_types):
        total = 0
        for eq_id, count in getattr(unit, "equipment", {}).items():
            eq = equipment_types.get(eq_id)
            if eq is not None and eq.type == ARTILLERY_TYPE:
                total += count
        return total

    def ammo_load(self, unit):
        """Ammo a unit carries when full: rounds for every soldier and shells for every gun."""
        return (int(getattr(unit, "soldiers", 0) or 0) * AMMO_PER_SOLDIER
                + self.guns(unit, self.sim.equipment_types) * SHELLS_PER_GUN)

    def issue_basic_load(self, units):
        for unit in units:
            unit.ammo = max(int(getattr(unit, "ammo", 0) or 0), self.ammo_load(unit))

    def refill_ammo(self):
        """Once a day units top up their ammo from what the province they stand in holds:
        its arsenals and the ammo trains and columns brought. Units in battle too."""
        for unit in self.sim._all_units():
            if not self.can_fight(unit) or getattr(unit, "type", None) in NON_COMBAT_TYPES:
                continue
            short = self.ammo_load(unit) - int(getattr(unit, "ammo", 0) or 0)
            if short <= 0:
                continue
            province = self.sim.game_map.get_province_object_by_id(unit.location)
            if province is None or not hasattr(province, "take_ammo"):
                continue
            if province.controller and self._root(province.controller) != self._root(unit.nation):
                continue
            unit.ammo = int(getattr(unit, "ammo", 0) or 0) + province.take_ammo(short)

    def armed_men(self, unit):
        """Soldiers who carry a rifle or pistol."""
        types = self.sim.equipment_types
        carried = sum(count for eq_id, count in (getattr(unit, "equipment", {}) or {}).items()
                      if getattr(types.get(eq_id), "type", None) in SMALL_ARMS_TYPES)
        return min(int(getattr(unit, "soldiers", 0) or 0), carried)

    def arm_units(self):
        """Once a day infantry, cavalry, artillery and then militia draw what they lack from the stores of the
        own province they stand in: the best rifles first (a private works bills the army), and
        for artillery a gun for every MEN_PER_GUN men. A raised unit is armed this way, at home
        or wherever the weapons are (bought abroad, made, or left in a depot). A unit with a
        chosen weapon (unit.preferred_equipment) takes it up where it is stored and leaves the
        weapons it replaces in the store."""
        units = self.sim._all_units()
        for unit in [u for u in units if getattr(u, "type", None) != MILITIA_TYPE] + \
                [u for u in units if getattr(u, "type", None) == MILITIA_TYPE]:     # the army first
            self.arm_unit(unit)

    def choose_weapon(self, unit, equipment_id):
        """The player picks the weapon a unit should carry (None: the best there is). Where
        it is stored the unit takes it up at once and leaves the old ones there; elsewhere the
        logistics bring it. Returns (ok, text)."""
        types = self.sim.equipment_types
        if equipment_id is None:
            return False, "Pick a weapon."
        eq = types.get(int(equipment_id))
        kind = weapon_kind(eq)
        if kind is None or kind not in weapons_needed(unit):
            return False, f"{unit.name} doesn't use {getattr(eq, 'name', 'that')}."
        chosen = unit.__dict__.setdefault("preferred_equipment", {})
        if chosen.get(kind) == eq.id:
            chosen.pop(kind)
            return True, f"{unit.name} takes the best {('rifles' if kind == 'arms' else 'guns')} there are again."
        chosen[kind] = eq.id
        self.arm_unit(unit)
        return True, f"{unit.name} will carry the {eq.name}."

    def arm_unit(self, unit):
        if not self.can_fight(unit) or getattr(unit, "type", None) not in ARMED_TYPES:
            return
        province = self.sim.game_map.get_province_object_by_id(unit.location)
        if province is None or getattr(province, "iswater", 0) or not hasattr(province, "remove_equipment"):
            return
        if self._root(getattr(province, "controller", None)) != self._root(unit.nation):
            return
        types = self.sim.equipment_types
        for kind, need in sorted(weapons_needed(unit).items()):
            carried = lambda: {e: n for e, n in unit.equipment.items() if n > 0 and weapon_kind(types.get(e)) == kind}
            preferred = preferred_weapon(unit, kind)
            stock = province.equipment
            if preferred is not None and preferred in types:
                missing = need - carried().get(preferred, 0)
                if missing > 0 and stock.get(preferred, 0) > 0:
                    unit.take_equipment_from(province, preferred, missing)
            short = need - sum(carried().values())
            if short > 0:
                stock = province.equipment
                best = sorted((e for e, n in stock.items() if n > 0 and weapon_kind(types.get(e)) == kind),
                              key=lambda e: (-types[e].dd - types[e].ad, e))
                for eq_id in best:
                    short -= unit.take_equipment_from(province, eq_id, short)
                    if short <= 0:
                        break
            extra = sum(carried().values()) - need
            if preferred is not None and extra > 0:
                # The weapons the chosen one replaced go into the store (the worst first).
                old = sorted((e for e in carried() if e != preferred),
                             key=lambda e: (types[e].dd + types[e].ad, e))
                for eq_id in old:
                    if extra <= 0:
                        break
                    stored = province.add_equipment(eq_id, min(extra, unit.equipment.get(eq_id, 0)))
                    remove_stock(unit.equipment, eq_id, stored)
                    extra -= stored

    # --- Organization -------------------------------------------------------

    def regain(self, hour):
        """Every unit slowly gets its organization back, except while quartered, mobilizing,
        fighting or hungry; marching units regain at half speed. Morale drifts toward the
        nation's morale (morale.py): it sinks toward it for any unit out of battle and
        climbs toward it under the same conditions as organization."""
        morale = getattr(self.sim, "morale", None)
        for unit in self.sim._all_units():
            if not hasattr(unit, "organization") or self.in_battle(unit.id):
                continue
            # Morale drifts toward the nation's: down for everyone out of battle, up only
            # for units that are rested and fed.
            target = morale.target(unit) if morale is not None else 100
            if unit.morale > target and hour % MORALE_REGAIN_EVERY == 0:
                unit.morale = max(int(target), unit.morale - 1)
            if getattr(unit, "out_of_supply", False):
                continue
            status = getattr(unit, "status", 1)
            if status in NO_REGAIN_STATUSES:
                continue
            if unit.organization < 100 and (status != 3 or hour % 2 == 0):
                unit.organization = min(100, unit.organization + ORG_REGAIN_PER_HOUR)
            if unit.morale < target and hour % MORALE_REGAIN_EVERY == 0:
                unit.morale = min(100, unit.morale + 1)
            if status == 8 and unit.organization > 25 and self.sim._find_movement_index(unit.id) is None:
                unit.update_status(1)    # pulled itself back together

    # --- Finding battles ----------------------------------------------------

    def _enemy_pair(self, unit_a, unit_b):
        if self.sim.at_war(unit_a.nation, unit_b.nation):
            return True
        feud = getattr(self.sim, "feud_enemies", None)       # fiefRivalry: two feuding lords' men
        return feud is not None and feud(unit_a, unit_b)

    def _feud_lords(self, unit_a, unit_b):
        """(lord of a, lord of b) when the two units fight a feud rather than a war, else None."""
        if self.sim.at_war(unit_a.nation, unit_b.nation):
            return None
        lord_of = getattr(self.sim, "unit_lord", None)
        if lord_of is None or not self.sim.feud_enemies(unit_a, unit_b):
            return None
        return lord_of(unit_a), lord_of(unit_b)

    def _next_province(self, unit):
        sim = self.sim
        if getattr(unit, "status", 0) not in (3, 4) and unit.id not in self.holding_off:
            return None
        idx = sim._find_movement_index(unit.id)
        if idx is None:
            return None
        movement = sim.moviment_list[idx]
        return movement[1] if len(movement) > 1 else None

    def find_battles(self):
        for unit_id, refuge in list(self.retreating.items()):
            unit = self.sim._find_unit_by_id(unit_id)
            if unit is None or unit.location == refuge or self.sim._find_movement_index(unit_id) is None:
                del self.retreating[unit_id]
        by_location = defaultdict(list)
        for unit in self.sim._all_units():
            if self.can_fight(unit) and unit.id not in self.retreating:
                by_location[unit.location].append(unit)

        for province_id, units in by_location.items():
            for i, unit in enumerate(units):
                for other in units[i + 1:]:
                    if self._enemy_pair(unit, other):
                        self._join(province_id, unit, other)

        for units in list(by_location.values()):
            for unit in units:
                target = self._next_province(unit)
                if target is None:
                    continue
                for other in by_location.get(target, []):
                    if self._enemy_pair(unit, other):
                        self._join(target, other, unit, approaching=True)

    def _join(self, province_id, defender, newcomer, approaching=False):
        """Put both units in the battle at province_id, opening it if there is none."""
        battle = self.battles.get(province_id)
        if battle is None:
            battle = Battle(self._next_id, province_id, self._root(defender.nation), self._root(newcomer.nation))
            battle.name = f"Battle of {self._province_name(province_id)}"
            lords = self._feud_lords(defender, newcomer)
            if lords is not None:
                battle.feud = {"a": lords[0], "b": lords[1]}
                battle.tags = {"a": defender.nation, "b": newcomer.nation}
                battle.name = f"Fight at {self._province_name(province_id)}"
            battle.war_id = self._war_for(battle.tags["a"], battle.tags["b"]) if lords is None else None
            battle.started = self._date()
            self._next_id += 1
            self.battles[province_id] = battle
            for tag in battle.tags.values():
                self.report(tag, f"{battle.name}: {self._name(newcomer)} meets {self._name(defender)}.", public=True)
        for unit, is_approaching in ((defender, False), (newcomer, approaching)):
            side = self._side_for(battle, unit)
            if side is None:
                continue
            if self.unit_battle.get(unit.id) not in (None, province_id):
                continue           # already fighting elsewhere
            if unit.id not in battle.sides[side]:
                battle.sides[side].append(unit.id)
                self.unit_battle[unit.id] = province_id
            if is_approaching:
                battle.approaching.add(unit.id)

    def _side_for(self, battle, unit):
        sim = self.sim
        feud = getattr(battle, "feud", None)
        if feud is not None:
            lord = sim.unit_lord(unit) if hasattr(sim, "unit_lord") else None
            return next((side for side in ("a", "b") if lord is not None and feud[side] == lord), None)
        root = self._root(unit.nation)
        for side in ("a", "b"):
            if root == battle.tags[side]:
                return side
        for side in ("a", "b"):
            if sim.at_war(root, battle.tags[battle.other(side)]) and not sim.at_war(root, battle.tags[side]):
                return side
        return None

    # --- Decision turn --------------------------------------------------------

    @staticmethod
    def hungry(unit):
        """Out of supply: the unit couldn't eat its fill today (militia at home live off the land)."""
        if getattr(unit, "type", None) in NON_COMBAT_TYPES:
            return False
        return bool(getattr(unit, "out_of_supply", False))

    def _strength(self, units):
        return sum(int(u.soldiers) * max(10, u.organization) / 100 * (HUNGRY_STRENGTH if self.hungry(u) else 1)
                   for u in units)

    def _estimate_enemy(self, unit, enemies):
        """What the commander thinks they face: the units their side has seen counted right,
        the rest guessed, the better the commander the closer the guess."""
        skill = self._skill(unit)
        seen = set(getattr(unit, "units_spoted", []))
        total = 0
        for enemy in enemies:
            strength = self._strength([enemy])
            if enemy.id in seen:
                total += strength
            else:
                error = max(0.05, (100 - skill) / 100)
                total += strength * random.uniform(1 - error, 1 + error)
        return max(1.0, total)

    def decide(self, battle, unit):
        """The commander picks a stance. Returns (stance, reason)."""
        sim = self.sim
        side = battle.side_of(unit.id)
        friends = [u for u in (sim._find_unit_by_id(i) for i in battle.sides[side]) if u is not None]
        enemies = [u for u in (sim._find_unit_by_id(i) for i in battle.sides[battle.other(side)]) if u is not None]
        person = self._commander(unit)
        current = battle.orders.get(unit.id, getattr(unit, "status", 1))
        approaching = unit.id in battle.approaching

        if unit.type in NON_COMBAT_TYPES:
            if not approaching and not any(f.type not in NON_COMBAT_TYPES for f in friends) \
                    and self._refuge(unit) is not None:
                return RETREAT, "no fighting unit is left to cover it"
            return DEFEND, "it is no fighting unit"
        if person is None or getattr(person, "Personality", 3) == 0:
            if current in STANCES:
                return current, "keeping its orders"
            return (ATTACK, "marching on the enemy") if approaching else (DEFEND, "holding its ground")
        ratio = self._strength(friends) / self._estimate_enemy(unit, enemies)
        if int(getattr(unit, "ammo", 0) or 0) <= 0:
            ratio *= NO_AMMO_ODDS
        if approaching:
            ratio *= 1.3      # the initiative is theirs
        skill = self._skill(unit)
        enemy_org = sum(e.organization for e in enemies) / max(1, len(enemies))
        personality = getattr(person, "Personality", 3)
        odds = f"odds {ratio:.1f} to 1"
        keeps_orders = current in STANCES and getattr(person, "loyalty", 50) >= 60

        if not approaching:
            if self._holds_province(battle, unit):
                ratio *= HOLDING_BONUS
            outlook = self.outlook(battle, unit, ratio)
            limit = RETREAT_OUTLOOK.get(personality, 0.3) * (LOYAL_RETREAT_SHARE if keeps_orders else 1)
            if outlook < limit and (self._hurt(battle, unit) or outlook < limit * HOPELESS_SHARE):
                if self._refuge(unit) is not None:
                    return RETREAT, f"expects to lose (outlook {outlook:.2f})"
                battle.cornered.add(unit.id)
                return DEFEND, f"expects to lose (outlook {outlook:.2f}) but has nowhere to fall back: fights to the last round"
        if keeps_orders:
            return current, "keeping the orders given"

        guerrillas = [e for e in enemies if battle.stance.get(e.id) == GUERRILLA]
        if guerrillas and ratio >= 0.8 and unit.organization > 25 and not (personality == 1 and ratio >= 3):
            return SECURE, f"guerrillas about ({len(guerrillas)} unit(s)): secures the province ({odds})"

        if personality == 1:          # aggressive
            if ratio >= 0.6:
                stance, why = ATTACK, f"wants the fight ({odds})"
            else:
                stance, why = (GUERRILLA, f"too few to charge ({odds})") if skill >= 80 else (DEFEND, f"too few to charge ({odds})")
        elif personality == 2:        # defensive
            if ratio >= 2.5:
                stance, why = ATTACK, f"overwhelming numbers ({odds})"
            elif ratio < 0.4:
                stance, why = GUERRILLA, f"outnumbered ({odds})"
            else:
                stance, why = DEFEND, f"holds the position ({odds})"
        elif personality == 4:        # opportunistic
            if ratio >= 1.8 or enemy_org < 30:
                stance, why = ATTACK, "sees the enemy weak" if enemy_org < 30 else f"the odds are good ({odds})"
            elif ratio >= 0.8:
                stance, why = DEFEND, f"waits for a chance ({odds})"
            else:
                stance, why = GUERRILLA, f"won't risk it ({odds})"
        else:                         # balanced
            if ratio >= 1.3:
                stance, why = ATTACK, f"the odds favour us ({odds})"
            elif ratio >= 0.6:
                stance, why = DEFEND, f"even odds ({odds})"
            else:
                stance, why = GUERRILLA, f"outnumbered ({odds})"

        if unit.id in battle.cornered and stance == GUERRILLA:
            stance, why = DEFEND, why + ", but cornered"
        if stance == ATTACK and unit.organization <= 25:
            stance, why = DEFEND, "too disorganized to attack"
        if stance == GUERRILLA and unit.organization <= 75:
            stance, why = DEFEND, why + ", but too disorganized to scatter"
        return stance, why

    def outlook(self, battle, unit, ratio):
        """How the commander sees the battle going: the odds, weighed by how the losses have gone
        so far, read through their skill. A good commander reads it right; a poor one may run
        from a battle they were winning, or stay in one they've lost."""
        side = battle.side_of(unit.id)
        ours, theirs = battle.side_losses[side], battle.side_losses[battle.other(side)]
        exchange = max(0.3, min(3.0, ((theirs + 10) / (ours + 10)) ** 0.5))
        error = max(0.02, (100 - self._skill(unit)) / 250)
        return ratio * exchange * random.uniform(1 - error, 1 + error)

    def _holds_province(self, battle, unit):
        province = self.sim.game_map.get_province_object_by_id(battle.province_id)
        return self._root(getattr(province, "controller", None)) == self._root(unit.nation)

    def _hurt(self, battle, unit):
        """Has the fight cost the unit enough that its commander would think of leaving?"""
        lost = battle.losses.get(unit.id, 0)
        share = lost / max(1, lost + int(getattr(unit, "soldiers", 0) or 0))
        return (share >= RETREAT_MIN_LOSSES or getattr(unit, "morale", 100) < RETREAT_LOW_MORALE
                or getattr(unit, "organization", 100) < RETREAT_LOW_ORGANIZATION)

    def _decision_turn(self, battle):
        sim = self.sim
        for unit_id in battle.members():
            unit = sim._find_unit_by_id(unit_id)
            if unit is None:
                continue
            first = unit_id not in battle.stance
            if not first:
                due = battle.hours - battle.decided_at.get(unit_id, 0) >= REDECIDE_HOURS
                dry = battle.stance[unit_id] in ATTACKING_STANCES and int(getattr(unit, "ammo", 0) or 0) <= 0
                holding_off = unit_id in battle.approaching and battle.stance[unit_id] == GUERRILLA
                if (unit_id in battle.approaching and not (holding_off and due)) or not (due or dry):
                    continue
            else:
                battle.orders[unit_id] = unit.status
            stance, why = self.decide(battle, unit)
            if unit_id in battle.approaching and stance in (DEFEND, GUERRILLA) and self._follows_orders(unit):
                since = self.holding_off.get(unit_id, battle.hours)
                if battle.hours - since >= HOLD_OFF_HOURS:
                    stance, why = DEFEND, why + f": no help came in {HOLD_OFF_HOURS} hours, the attack is called off"
                else:
                    stance, why = GUERRILLA, why + ": holds off and scouts until the odds are better"
            battle.decided_at[unit_id] = battle.hours
            if not first and stance == battle.stance[unit_id]:
                continue
            person = self._commander(unit)
            who = sim._person_name(person) if person is not None else "Its officers"
            verb = "will" if first else "now chooses to"
            self.report(unit.nation, f"{battle.name}: {who} ({self._name(unit)}) {verb} {STANCE_NAMES[stance]}: {why}.",
                        public=stance == RETREAT)
            self._note(battle, "Decision", f"{who} ({self._name(unit)}) {verb} {STANCE_NAMES[stance]}: {why}.", unit)
            if stance == RETREAT:
                self._withdraw(battle, unit, "retreats")
                continue
            battle.stance[unit_id] = stance
            if unit_id in battle.approaching:
                if stance in (ATTACK, SECURE):
                    if unit_id in self.holding_off:
                        self.holding_off.pop(unit_id, None)
                        unit.update_status(3)  # was holding off: marches on in
                    # (securing marches in to sweep the guerrillas out)
                elif stance == GUERRILLA and self._follows_orders(unit):
                    self.holding_off.setdefault(unit_id, battle.hours)
                    unit.update_status(GUERRILLA)   # holds off: its march waits, its orders stand
                else:
                    # a doubtful commander (or one whose help never came) stops short, gives up the attack
                    self.holding_off.pop(unit_id, None)
                    self._halt(unit, stance)
            else:
                unit.update_status(stance)

    def _follows_orders(self, unit):
        """Does the commander keep the attack order (holding off) when they won't charge yet?"""
        person = self._commander(unit)
        if person is None or getattr(person, "Personality", 3) == 0:
            return True
        return getattr(person, "loyalty", 50) >= HOLD_OFF_REFUSE_LOYALTY

    def _halt(self, unit, stance):
        sim = self.sim
        idx = sim._find_movement_index(unit.id)
        if idx is not None:
            del sim.moviment_list[idx]
        t_idx = sim._find_timer_index(unit.id)
        if t_idx is not None:
            del sim.moviment_time[t_idx]
        unit.counter = 0
        unit.update_status(stance)

    # --- Distance -------------------------------------------------------------

    def _close_distance(self, battle):
        sim = self.sim
        attackers = {"a": [], "b": []}
        others = {"a": [], "b": []}
        for side in ("a", "b"):
            for unit_id in battle.sides[side]:
                unit = sim._find_unit_by_id(unit_id)
                if unit is None or unit_id in battle.approaching:
                    continue
                (attackers if battle.stance.get(unit_id) in ATTACKING_STANCES else others)[side].append(unit)

        def best(units):
            return max((self._skill(u) for u in units), default=NO_COMMANDER_SKILL)

        if attackers["a"] and attackers["b"]:
            distance = 100                       # both come on: a meeting engagement
            self._distance_why = "both sides attack"
        elif attackers["a"] or attackers["b"]:
            att = "a" if attackers["a"] else "b"
            dfd = battle.other(att)
            d_skill, a_skill = best(others[dfd] + attackers[dfd]), best(attackers[att])
            distance = 200 + 4 * (d_skill - a_skill)
            self._distance_why = f"defender skill {d_skill} vs attacker skill {a_skill}"
        else:
            distance = 300                       # nobody wants to close in
            self._distance_why = "nobody attacks"
        roll = random.randint(-20, 20)
        distance += roll
        self._distance_why += f", roll {roll:+d}"
        return max(60, min(450, distance))

    def _approach_distance(self, battle):
        sim = self.sim
        ticks = 0
        for unit_id in sorted(battle.approaching, key=str):   # sorted: a set's order isn't kept by a save
            t_idx = sim._find_timer_index(unit_id)
            if t_idx is not None:
                ticks = max(ticks, sim.moviment_time[t_idx][1])
        return APPROACH_DISTANCE + APPROACH_PER_TICK * ticks

    # --- Membership -------------------------------------------------------------

    def _refresh(self, battle):
        """Drop units that left, died or broke; units marching in that arrived now fight close."""
        sim = self.sim
        arrived = False
        for side in ("a", "b"):
            for unit_id in list(battle.sides[side]):
                unit = sim._find_unit_by_id(unit_id)
                keep = unit is not None and self.can_fight(unit) and unit_id not in self.retreating
                if keep and unit_id in battle.approaching:
                    if unit.location == battle.province_id:
                        battle.approaching.discard(unit_id)
                        arrived = True
                        unit.update_status(battle.stance.get(unit_id, ATTACK))
                    elif self._next_province(unit) != battle.province_id:
                        keep = False
                elif keep and unit.location != battle.province_id:
                    keep = False
                if not keep:
                    battle.sides[side].remove(unit_id)
                    battle.approaching.discard(unit_id)
                    self.holding_off.pop(unit_id, None)
                    self.unit_battle.pop(unit_id, None)
                    if unit is not None and unit.status in ATTACKING_STANCES:
                        unit.update_status(1)
        return arrived

    # --- The hour ----------------------------------------------------------------

    def tick(self):
        sim = self.sim
        self.regain(sim.current_hour)
        if getattr(sim, "Suply_tick", False):
            self.arm_units()
            self.refill_ammo()
            self.repair_buildings()
        self.find_battles()
        for province_id, battle in list(self.battles.items()):
            self._fight_hour(battle)
            if not battle.active:
                del self.battles[province_id]
                self._start_repairs(province_id)
        self.bombard_hour()
        self.occupy()
        self.capture_trains()

    def _fight_hour(self, battle):
        sim = self.sim
        arrived = self._refresh(battle)
        if not battle.sides["a"] or not battle.sides["b"]:
            self._end(battle)
            return
        battle.hours += 1
        self._decision_turn(battle)
        if not battle.sides["a"] or not battle.sides["b"]:
            self._end(battle)
            return
        close = [u for u in battle.members() if u not in battle.approaching]
        close_sides = {battle.side_of(u) for u in close}
        if close_sides == {"a", "b"}:
            if not battle.close or arrived:
                battle.distance = self._close_distance(battle)
                battle.close = True
                self._note(battle, "Distance", f"Both sides in the province: distance set to {battle.distance} "
                                               f"({self._distance_why})")
        else:
            battle.distance = self._approach_distance(battle)
            self._note(battle, "Distance", f"Enemy marching in from the next province: distance {battle.distance}",
                       *sorted(battle.approaching, key=str))

        self._resolve_hour(battle, close_sides == {"a", "b"})
        self._cornered_hour(battle)
        self._refresh(battle)
        self._guerrilla_control(battle)
        if close_sides == {"a", "b"} and battle.sides["a"] and battle.sides["b"]:
            attacking = any(self._attacking(battle, u, light(sim.current_hour)) for u in battle.members())
            battle.quiet_hours = 0 if attacking else battle.quiet_hours + 1
            if battle.quiet_hours >= STANDOFF_HOURS:
                self._standoff(battle)
        if not battle.sides["a"] or not battle.sides["b"]:
            self._end(battle)

    def _holds_ground(self, battle, unit):
        """A fighting unit in the province that isn't scattered as guerrillas holds it."""
        return (unit.location == battle.province_id and unit.id not in battle.approaching
                and unit.type not in NON_COMBAT_TYPES and unit.soldiers > 0
                and battle.stance.get(unit.id, unit.status) != GUERRILLA)

    def _guerrilla_control(self, battle):
        """Guerrillas don't hold ground: if the side holding the province has only guerrillas
        (or no fighting unit) there, the enemy standing in it takes control."""
        province = self.sim.game_map.get_province_object_by_id(battle.province_id)
        controller = getattr(province, "controller", None)
        for side in ("a", "b"):
            enemy = battle.other(side)
            if not self.sim.at_war(controller, battle.tags[enemy]):
                continue                     # the enemy side already holds it
            holders = [u for u in self._units(battle, side) if self._holds_ground(battle, u)]
            takers = [u for u in self._units(battle, enemy) if self._holds_ground(battle, u)]
            if takers and not holders and any(u.location == battle.province_id for u in self._units(battle, side)):
                taker = max(takers, key=lambda u: u.soldiers)
                if self.capture(battle.province_id, taker):
                    self._note(battle, "Control", f"Only guerrillas hold out here: {self._name(taker)} takes "
                                                  f"control of {self._province_name(battle.province_id)}.", taker)

    def battle_phase(self, battle):
        """(phase, detail) for the map: what a battle is doing this hour."""
        recent = lambda hour: battle.hours - hour <= 1
        if recent(battle.last_rifle):
            return "Fighting", f"{battle.side_losses['a'] + battle.side_losses['b']:,} lost"
        if recent(battle.last_shell):
            return "Shelling", f"{(battle.distance or 0) * 10:,} m"
        if battle.approaching and not battle.close:
            return "Marching in", f"{(battle.distance or 0) * 10:,} m"
        if battle.distance is not None and battle.distance >= DIRECT_RANGE:
            return "Closing in", f"{battle.distance * 10:,} m"
        return "Searching", "no one in sight"

    def _units(self, battle, side):
        return [u for u in (self.sim._find_unit_by_id(i) for i in battle.sides[side]) if u is not None]

    def _sees(self, battle, spotter, target, daylight):
        """Can spotter see target this hour? Units already spotted stay seen unless a guerrilla
        slips away; others may be found, more easily close up and by day."""
        who = f"{self._name(spotter)} -> {self._name(target)}"
        securing = battle.stance.get(spotter.id) == SECURE
        if target.id in getattr(spotter, "units_spoted", []):
            if battle.stance.get(target.id) == GUERRILLA or target.status == GUERRILLA:
                hide = (70 + self._skill(target) // 5 - 2 * (target.soldiers // 100)
                        - spotter.soldiers // 100 + (20 if daylight < 1 else 0)
                        + (HOME_SIGHT if self.at_home(battle, target) else 0)
                        - (HOME_SIGHT if self.at_home(battle, spotter) else 0)
                        - (SECURE_HIDE_PENALTY if securing else 0))
                hide = max(5, min(90, hide))
                roll = random.randint(0, 100)
                hidden = roll < hide
                self._note(battle, "Sight", f"{who}: guerrillas try to hide, roll {roll} vs {hide} "
                                            f"({'hidden' if hidden else 'still seen'})", spotter, target)
                if hidden:
                    return False
            return True
        same = 1 if spotter.location == target.location else 0
        if (same and daylight == 1 and battle.distance < DIRECT_RANGE and battle.stance.get(target.id) != GUERRILLA
                and target.status != GUERRILLA):
            # Within rifle range by day, in the same province: no search needed.
            self._note(battle, "Sight", f"{who}: in plain sight at {battle.distance * 10} m", spotter, target)
            spotter.units_spoted.append(target.id)
            spotter.spotting_quality.append(1)
            if spotter.id not in target.spoted_by:
                target.spoted_by.append(spotter.id)
            return True
        chance = spotter.return_spotting(same) + target.visibility + max(0, (400 - battle.distance) // 10)
        chance += HOME_SIGHT if self.at_home(battle, spotter) else 0
        chance = int(chance * self._own_light(battle, spotter, daylight))
        if battle.stance.get(target.id) == GUERRILLA:
            chance = int(chance * (SECURE_SEARCH if securing else 1)) // 2
        roll = random.randint(0, 100)
        found = roll < chance
        self._note(battle, "Sight", f"{who}: search roll {roll} vs {chance} ({'spotted' if found else 'not found'})",
                   spotter, target)
        if found:
            spotter.units_spoted.append(target.id)
            spotter.spotting_quality.append(1)
            if spotter.id not in target.spoted_by:
                target.spoted_by.append(spotter.id)
            return True
        return False

    def _quality(self, spotter, target_id):
        try:
            return spotter.return_spotQuality_from_unit_id(target_id)
        except (ValueError, IndexError):
            return 1

    def _direct_damage(self, unit):
        """Soldiers x direct damage of the weapons they carry; soldiers without one count UNARMED_DD."""
        types = self.sim.equipment_types
        hands = int(unit.soldiers)
        damage = 0
        for eq_id, count in getattr(unit, "equipment", {}).items():
            eq = types.get(eq_id)
            if eq is None or eq.type == ARTILLERY_TYPE:
                continue
            if eq.type == 2:                     # machine guns are crewed, not carried
                damage += eq.dd * count
                continue
            used = min(hands, count)
            damage += eq.dd * used
            hands -= used
        return damage + max(0, hands) * UNARMED_DD

    @staticmethod
    def at_home(battle, unit):
        return getattr(unit, "home", None) == battle.province_id

    def _attacking(self, battle, unit_id, daylight):
        """Attackers, and guerrillas under cover of darkness."""
        stance = battle.stance.get(unit_id)
        return stance in ATTACKING_STANCES or (stance == GUERRILLA and daylight < 1)

    def _own_light(self, battle, unit, daylight):
        """How well the unit sees and shoots at this hour: guerrillas own the night."""
        if daylight < 1 and battle.stance.get(unit.id) == GUERRILLA:
            return max(daylight, GUERRILLA_NIGHT_LIGHT)
        return daylight

    def _fire_rate(self, battle, unit, enemy_side, daylight=1.0):
        stance = battle.stance.get(unit.id, unit.status)
        if self._attacking(battle, unit.id, daylight):
            return FIRE_RATE_ATTACKING
        if stance == GUERRILLA:
            return FIRE_RATE_GUERRILLA
        if stance == SECURE:
            return FIRE_RATE_SECURING
        if stance == DEFEND:
            enemy_attacks = any(self._attacking(battle, i, daylight) for i in battle.sides[enemy_side])
            return FIRE_RATE_DEFENDING if enemy_attacks else FIRE_RATE_BOTH_DEFENDING
        return FIRE_RATE_OTHER

    def _exposure(self, battle, unit):
        stance = battle.stance.get(unit.id, unit.status)
        exposure = EXPOSURE.get(stance, EXPOSURE.get(unit.status, 1.0))
        if stance in (DEFEND, GUERRILLA) or unit.status == 6:
            province = self.sim.game_map.get_province_object_by_id(unit.location)
            exposure *= TERRAIN_COVER.get(getattr(province, "terrain", 1), 1.0)
        return exposure

    def _use_ammo(self, unit, wanted):
        """Spend up to wanted ammo; returns the share of the wanted fire actually fired."""
        wanted = int(round(wanted))
        if wanted <= 0:
            return 1.0
        have = int(getattr(unit, "ammo", 0) or 0)
        spent = min(have, wanted)
        unit.ammo = have - spent
        unit.ammo_consumption = spent
        return max(OUT_OF_AMMO_FIRE, spent / wanted)

    def _resolve_hour(self, battle, close):
        sim = self.sim
        daylight = light(sim.current_hour)
        units = {side: self._units(battle, side) for side in ("a", "b")}
        period = "day" if daylight == 1 else ("dawn/dusk" if daylight > 0.5 else "night")
        self._note(battle, "Time", f"{sim.current_hour:02d}:00, {period}: sight and fire x{daylight}"
                                   + ("" if daylight == 1 else ", guns silent"))
        sight = {}
        for side in ("a", "b"):
            for unit in units[side]:
                sight[unit.id] = [e for e in units[battle.other(side)] if self._sees(battle, unit, e, daylight)]

        deaths = defaultdict(float)
        shelled = set()

        # Advance: attackers who see the enemy close in, guerrillas slip back.
        if close:
            step = 0
            for side in ("a", "b"):
                movers = [u for u in units[side] if battle.stance.get(u.id) in ATTACKING_STANCES and sight[u.id]]
                if movers:
                    org = sum(u.organization for u in movers) / len(movers)
                    pace = unitSpeed.group_speed(movers)       # horsemen close faster, guns slower
                    step = max(step, ADVANCE_PER_HOUR * pace * org / 100 * (1 if daylight == 1 else 0.4))
            why = "attackers close in"
            for side in ("a", "b"):
                if not any(battle.stance.get(u.id) == GUERRILLA for u in units[side]):
                    continue
                if daylight < 1:
                    guarded = any(battle.stance.get(u.id) == SECURE for u in units[battle.other(side)])
                    night = GUERRILLA_NIGHT_ADVANCE * (SECURE_NIGHT_GUARD if guarded else 1)
                    if night > step:
                        step, why = night, "guerrillas creep in under darkness" + (" past the pickets" if guarded else "")
                elif step <= 0:
                    pace = unitSpeed.group_speed([u for u in units[side] if battle.stance.get(u.id) == GUERRILLA])
                    step, why = -GUERRILLA_WITHDRAW * pace, "guerrillas pull back by daylight"
            before = battle.distance
            battle.distance = max(MIN_DISTANCE, int(battle.distance - step))
            if battle.distance != before:
                self._note(battle, "Distance", f"{before} -> {battle.distance} ({why})")

        self._raids(battle, units, sight, daylight)

        # Artillery.
        if daylight == 1 and battle.distance <= ARTILLERY_RANGE:
            for side in ("a", "b"):
                for unit in units[side]:
                    guns = self.guns(unit, sim.equipment_types)
                    if not guns or not sight[unit.id]:
                        continue
                    if int(getattr(unit, "ammo", 0) or 0) < guns:
                        continue
                    self._use_ammo(unit, guns * SHELLS_PER_GUN_HOUR)
                    battle.last_shell = battle.hours
                    target = random.choice(sight[unit.id])
                    power = sum(sim.equipment_types[i].power(c, artillery_fire=True)
                                for i, c in unit.equipment.items()
                                if i in sim.equipment_types and sim.equipment_types[i].type == ARTILLERY_TYPE)
                    hit_building = self.shell_buildings(target.location, power)
                    need = 30 + min(50, self._quality(unit, target.id))
                    roll = random.randint(0, 100)
                    text = (f"{self._name(unit)}: {guns} guns (power {power}) at {self._name(target)}, "
                            f"roll {roll} vs {need}")
                    if hit_building:
                        text += f"; shells hit the {hit_building}"
                    if roll >= need:
                        self._note(battle, "Artillery", text + ": miss", unit, target)
                        continue        # missed
                    loss = power * random.uniform(0.5, 1.5) * ARTILLERY_LETHALITY * self._exposure(battle, target)
                    self._note(battle, "Artillery", text + f": hit, about {loss:.0f} casualties", unit, target)
                    deaths[target.id] += loss
                    shelled.add(target.id)
            self._apply(battle, deaths, shelled)
            deaths = defaultdict(float)

        # Rifles.
        if close and battle.distance < DIRECT_RANGE:
            fire = {}
            for side in ("a", "b"):
                total = 0.0
                for unit in units[side]:
                    if unit.soldiers <= 0 or not sight[unit.id] or unit.id in battle.approaching:
                        continue
                    own_light = self._own_light(battle, unit, daylight)
                    rate = self._fire_rate(battle, unit, battle.other(side), daylight)
                    fired = self._use_ammo(unit, unit.soldiers * rate * own_light)
                    best = max(self._quality(unit, e.id) for e in sight[unit.id])
                    aim = 0.5 + 0.5 * min(1.0, best / 50)
                    dd = self._direct_damage(unit)
                    home = HOME_FIRE if self.at_home(battle, unit) else 1.0
                    hunger = HUNGRY_FIRE if self.hungry(unit) else 1.0
                    shot = dd * rate * fired * aim * own_light * home * hunger
                    total += shot
                    if shot > 0:
                        battle.last_rifle = battle.hours
                    self._note(battle, "Fire", f"{self._name(unit)}: DD {dd} x rate {rate} x ammo {fired:.0%} "
                                               f"x aim {aim:.2f} x light {own_light}"
                                               + (f" x home ground {HOME_FIRE}" if home != 1 else "")
                                               + (f" x hungry {HUNGRY_FIRE}" if hunger != 1 else "")
                                               + f" = {shot:.0f} ({unit.ammo_consumption} rounds)", unit)
                fire[side] = total
            for side in ("a", "b"):
                enemy = battle.other(side)
                if fire[enemy] <= 0:
                    continue
                pressure = 2 * fire[enemy] / (fire[enemy] + fire[side])   # out-firing the enemy pins them down
                killed = fire[enemy] * LETHALITY * pressure
                self._note(battle, "Fire", f"{battle.tags[enemy]} fire {fire[enemy]:.0f} vs {fire[side]:.0f}: "
                                           f"pressure x{pressure:.2f}, about {killed:.0f} {battle.tags[side]} casualties",
                           *[u.id for u in units[side]])
                exposed = [u for u in units[side] if u.soldiers > 0 and u.id not in battle.approaching]
                weights = {u.id: u.soldiers * self._exposure(battle, u) for u in exposed}
                total_weight = sum(weights.values())
                for unit in exposed:
                    if total_weight > 0:
                        deaths[unit.id] += killed * weights[unit.id] / total_weight
            self._apply(battle, deaths, set(), fought=True)

    def _raids(self, battle, units, sight, daylight):
        """Guerrillas raid the enemy units they see for supply and ammo."""
        for side in ("a", "b"):
            guarded = any(battle.stance.get(u.id) == SECURE for u in units[battle.other(side)])
            for raider in units[side]:
                if battle.stance.get(raider.id) != GUERRILLA or not sight.get(raider.id) or raider.soldiers <= 0:
                    continue
                target = max(sight[raider.id], key=lambda e: int(getattr(e, "suply", 0) or 0) + int(getattr(e, "ammo", 0) or 0))
                chance = (RAID_CHANCE + self._skill(raider) // 5 + (20 if daylight < 1 else 0)
                          + (HOME_SIGHT if self.at_home(battle, raider) else 0) - target.soldiers // 200)
                chance = int(max(5, min(90, chance)) * (SECURE_RAID_GUARD if guarded else 1))
                roll = random.randint(0, 100)
                text = f"{self._name(raider)} raids {self._name(target)}: roll {roll} vs {chance}"
                if roll >= chance:
                    self._note(battle, "Raid", text + " (driven off)", raider, target)
                    continue
                room = raider.free_suply_capacity() if hasattr(raider, "free_suply_capacity") else raider.soldiers * RAID_SUPLY_PER_SOLDIER
                suply = max(0, min(int(getattr(target, "suply", 0) or 0), raider.soldiers * RAID_SUPLY_PER_SOLDIER, room))
                ammo = max(0, min(int(getattr(target, "ammo", 0) or 0), raider.soldiers * RAID_AMMO_PER_SOLDIER,
                                  max(0, self.ammo_load(raider) - int(getattr(raider, "ammo", 0) or 0))))
                target.suply -= suply
                raider.suply = int(getattr(raider, "suply", 0) or 0) + suply
                target.ammo = int(getattr(target, "ammo", 0) or 0) - ammo
                raider.ammo = int(getattr(raider, "ammo", 0) or 0) + ammo
                self._note(battle, "Raid", text + f": carries off {suply} supply and {ammo} ammo", raider, target)

    def _cornered_hour(self, battle):
        """Cornered units fight on while they have rounds; with none left they lay down their arms."""
        for unit_id in sorted(battle.cornered, key=str):
            unit = self.sim._find_unit_by_id(unit_id)
            if unit is None or battle.side_of(unit_id) is None:
                battle.cornered.discard(unit_id)
                continue
            if int(getattr(unit, "ammo", 0) or 0) <= 0:
                if self._refuge(unit) is not None:
                    battle.cornered.discard(unit_id)     # a way out opened: it can still fall back
                    self._withdraw(battle, unit, "runs out of ammo")
                else:
                    self.surrender(battle, unit, "out of ammo and surrounded")

    def surrender(self, battle, unit, why):
        """The unit lays down its arms: its men go to the enemy's prisoner pool, its commander and
        officers are taken (the player slips away), its weapons are left in the province, and the
        unit is struck off."""
        sim = self.sim
        side = battle.side_of(unit.id)
        captor = battle.tags[battle.other(side)] if side is not None and getattr(battle, "feud", None) is None else None
        origin = self._root(unit.nation)
        men = int(unit.soldiers)
        if side is not None:
            battle.sides[side].remove(unit.id)
            battle.side_losses[side] += men
            battle.forced[side] += 1
        battle.approaching.discard(unit.id)
        self.holding_off.pop(unit.id, None)
        battle.cornered.discard(unit.id)
        battle.losses[unit.id] += men
        unit.losses = getattr(unit, "losses", 0) + men
        self.war_losses[origin] += men
        if captor is not None:
            self.prisoners[captor][origin] += men
        self.war_stats[battle.war_id]["captured"][origin] += men
        self.war_stats[battle.war_id]["surrendered"][origin] += 1
        unit.soldiers = 0

        taken = []
        people = sim.people_manager
        for person_id in [getattr(unit, "leader_id", 0)] + list(getattr(unit, "officers", [])):
            person = people.get_person(person_id or 0)
            if person is None:
                continue
            if person.id in getattr(unit, "officers", []):
                unit.officers.remove(person.id)
            if getattr(unit, "leader_id", 0) == person.id:
                unit.set_unit_leader(0)
            if person.Personality == 0:
                person.Unit = 0
                main = sim.main_hq_for(unit.nation) if hasattr(sim, "main_hq_for") else None
                if main is not None and main.id != unit.id:
                    sim._post_officer(main, person)
                self.report(unit.nation, f"{battle.name}: you slip away before {self._name(unit)} surrenders.", public=True)
                continue
            person.Unit = PRISONER
            person.give_job(0)
            person.prisoner_of = captor
            person.captured_from = unit.nation
            if captor is not None:
                self.captured_people[captor].append(person.id)
            taken.append(sim._person_name(person))

        province = sim.game_map.get_province_object_by_id(unit.location)
        if province is not None and hasattr(province, "add_equipment"):
            for eq_id, count in list(getattr(unit, "equipment", {}).items()):
                province.add_equipment(eq_id, count)
            unit.equipment = {}

        text = f"{self._name(unit)} surrenders ({why}): {men} men taken prisoner"
        if taken:
            text += f", with {', '.join(taken)}"
        self._note(battle, "Surrender", text, unit)
        self.report(unit.nation, f"{battle.name}: {text}.", public=True)
        if captor is not None:
            self.report(captor, f"{battle.name}: {text}.", public=True)
        self.unit_battle.pop(unit.id, None)
        self.retreating.pop(unit.id, None)
        sim.remove_unit(unit)

    def destroy(self, battle, unit):
        """A unit with no soldiers left is struck off and its commander dies with it (the player,
        wounded, is carried back to the Main HQ staff). Its officers return to the staff."""
        sim = self.sim
        side = battle.side_of(unit.id)
        if side is not None:
            battle.sides[side].remove(unit.id)
            battle.forced[side] += 1
        battle.approaching.discard(unit.id)
        self.holding_off.pop(unit.id, None)
        battle.cornered.discard(unit.id)
        self.unit_battle.pop(unit.id, None)
        self.retreating.pop(unit.id, None)
        self.war_stats[battle.war_id]["destroyed"][self._root(unit.nation)] += 1

        people = sim.people_manager
        main = sim.main_hq_for(unit.nation) if hasattr(sim, "main_hq_for") else None
        fate = ""
        commander = people.get_person(getattr(unit, "leader_id", 0) or 0)
        if commander is not None:
            if commander.Personality == 0:
                unit.set_unit_leader(0)
                commander.Unit = 0
                if main is not None and main.id != unit.id:
                    sim._post_officer(main, commander)
                fate = "; you are wounded and carried back to headquarters"
            else:
                fate = f"; {sim._person_name(commander)} falls with it"
                lifecycle._bury(sim, commander)
                unit.set_unit_leader(0)
        for person_id in list(getattr(unit, "officers", [])):
            person = people.get_person(person_id)
            unit.officers.remove(person_id)
            if person is None:
                continue
            person.Unit = 0
            if main is not None and main.id != unit.id:
                sim._post_officer(main, person)

        text = f"{self._name(unit)} is wiped out{fate}."
        self._note(battle, "Losses", text, unit)
        self.report(unit.nation, f"{battle.name}: {text}", public=True)
        sim.remove_unit(unit)

    def prisoners_held(self, tag):
        return sum(self.prisoners.get(self._root(tag), {}).values())

    # --- Buildings ----------------------------------------------------------------

    def shell_buildings(self, province_id, power):
        """Shells that fall in a province hit one of its buildings."""
        province = self.sim.game_map.get_province_object_by_id(province_id)
        buildings = [b for b in getattr(province, "buildings", []) if hasattr(b, "health")]
        if not buildings or power <= 0:
            return None
        building = random.choice(buildings)
        building.health = max(0, round(building.health - power * BUILDING_DAMAGE * random.uniform(0.5, 1.5), 1))
        building.repair_wait = None          # set when the battle ends
        self.damaged.add(province_id)
        return f"{getattr(building, 'name', 'building')} ({building.health:.0f}%)"

    # --- Bombardment ----------------------------------------------------------------

    def _land_neighbours(self, province_id):
        game_map = self.sim.game_map
        data = game_map.get_province_by_id(province_id) or {}
        return [n for n in data.get("nearby_provinces", [])
                if not self.sim._is_water_province(game_map.get_province_by_id(n))]

    def bombard_targets(self, unit, province_id):
        """Enemy units in the province the guns could hit."""
        return [u for u in self.sim.get_unit_by_location(province_id)
                if getattr(u, "soldiers", 0) > 0 and self.sim.at_war(unit.nation, u.nation)]

    def can_bombard(self, unit, province_id):
        """(may bombard, why not)."""
        sim = self.sim
        if unit is None:
            return False, "No unit selected."
        if not self.guns(unit, sim.equipment_types):
            return False, f"{self._name(unit)} has no guns."
        if province_id not in self._land_neighbours(unit.location):
            return False, "Guns can only shell a neighbouring province."
        province = sim.game_map.get_province_object_by_id(province_id)
        if not self.bombard_targets(unit, province_id) and not sim.at_war(unit.nation, getattr(province, "controller", None)):
            return False, "There is no enemy there."
        if self.in_battle(unit.id):
            return False, f"{self._name(unit)} is in a battle."
        if getattr(unit, "status", 1) in (0, 2, 8, 11, 13):
            return False, f"{self._name(unit)} isn't ready to fire."
        return True, ""

    def order_bombard(self, unit_id, province_id):
        """The guns stop where they are and shell the neighbouring province, by daylight, while
        the shells last. Returns (ordered, message)."""
        unit = self.sim._find_unit_by_id(unit_id)
        ok, why = self.can_bombard(unit, province_id)
        if not ok:
            return False, why
        self._halt(unit, BOMBARD)
        self.bombardments[unit.id] = province_id
        self.bombard_today[unit.id] = [0, 0]
        text = f"{self._name(unit)} bombards {self._province_name(province_id)}."
        self.report(unit.nation, text)
        return True, text

    def stop_bombard(self, unit_id, why=None):
        province_id = self.bombardments.pop(unit_id, None)
        self.bombard_today.pop(unit_id, None)
        unit = self.sim._find_unit_by_id(unit_id)
        if unit is not None and getattr(unit, "status", None) == BOMBARD:
            unit.update_status(1)
        if why and unit is not None and province_id is not None:
            self.report(unit.nation, f"{self._name(unit)} stops shelling {self._province_name(province_id)}: {why}.")

    def bombard_hour(self):
        sim = self.sim
        daylight = light(sim.current_hour)
        for unit_id, province_id in list(self.bombardments.items()):
            unit = sim._find_unit_by_id(unit_id)
            if unit is None or unit.soldiers <= 0:
                self.bombardments.pop(unit_id, None)
                self.bombard_today.pop(unit_id, None)
                continue
            if unit.status != BOMBARD or sim._find_movement_index(unit_id) is not None:
                self.stop_bombard(unit_id)          # given other orders
                continue
            if self.in_battle(unit_id):
                self.stop_bombard(unit_id, "it is fighting a battle")
                continue
            if province_id not in self._land_neighbours(unit.location):
                self.stop_bombard(unit_id)
                continue
            targets = self.bombard_targets(unit, province_id)
            province = sim.game_map.get_province_object_by_id(province_id)
            enemy_land = sim.at_war(unit.nation, getattr(province, "controller", None))
            if not targets and not enemy_land:
                self.stop_bombard(unit_id, "no enemy is left there")
                continue
            if daylight < 1:
                if sim.current_hour == 19:
                    self._bombard_report(unit, province_id)
                continue
            guns = self.guns(unit, sim.equipment_types)
            if not guns:
                self.stop_bombard(unit_id, "it has no guns left")
                continue
            if int(getattr(unit, "ammo", 0) or 0) < guns:
                continue                            # waiting for shells
            self._use_ammo(unit, guns * SHELLS_PER_GUN_HOUR)
            power = sum(sim.equipment_types[i].power(c, artillery_fire=True)
                        for i, c in unit.equipment.items()
                        if i in sim.equipment_types and sim.equipment_types[i].type == ARTILLERY_TYPE)
            if enemy_land:
                self.shell_buildings(province_id, power)
            if not targets:
                continue
            target = random.choice(targets)
            spotted = any(target.id in getattr(u, "units_spoted", [])
                          for u in sim._all_units() if self._root(u.nation) == self._root(unit.nation))
            need = 30 + min(50, self._quality(unit, target.id)) if spotted else BOMBARD_BLIND_NEED
            if random.randint(0, 100) >= need:
                continue
            loss = power * random.uniform(0.5, 1.5) * ARTILLERY_LETHALITY * BOMBARD_LETHALITY \
                * self._exposure_out_of_battle(target)
            self._shell_unit(unit, target, loss)

    def _exposure_out_of_battle(self, unit):
        status = getattr(unit, "status", 1)
        exposure = EXPOSURE.get(status, 1.0)
        if status in (DEFEND, GUERRILLA, 6):
            province = self.sim.game_map.get_province_object_by_id(unit.location)
            exposure *= TERRAIN_COVER.get(getattr(province, "terrain", 1), 1.0)
        return exposure

    def _shell_unit(self, gunner, target, loss):
        """Casualties from shells: through the battle the target fights, or on their own."""
        battle = self.battle_of(target.id)
        if battle is not None:
            self._apply(battle, {target.id: loss}, {target.id})
            self.bombard_today[gunner.id][0] += 1
            self.bombard_today[gunner.id][1] += int(loss)
            return
        lost = int(loss) + (1 if random.random() < loss - int(loss) else 0)
        lost = min(lost, int(target.soldiers) - 1)      # shelling alone scatters the last men, it doesn't wipe them out
        stats = self.bombard_today[gunner.id]
        stats[0] += 1
        before = max(1, int(target.soldiers))
        if lost > 0:
            target.soldiers -= lost
            target.losses = getattr(target, "losses", 0) + lost
            self.war_losses[self._root(target.nation)] += lost
            war_id = self._war_for(gunner.nation, target.nation)
            if war_id is not None:
                self.war_stats[war_id]["killed"][self._root(target.nation)] += lost
            target.calculate_visibility()
            stats[1] += lost
        share = max(0, lost) / before
        hunger = HUNGRY_MORALE if self.hungry(target) else 1
        target.morale = max(0, target.morale - int(round(share * MORALE_PER_LOSS * hunger)) - 1)
        target.organization = max(0, target.organization - int(round(share * ORG_PER_LOSS)))
        if target.morale < BREAK_MORALE or target.organization < BREAK_ORGANIZATION:
            refuge = self._refuge(target)
            if refuge is not None and refuge != target.location and target.id not in self.retreating:
                self.sim.pathing(target.id, refuge, allow_neutral=True)
                self.retreating[target.id] = refuge
                self.report(target.nation, f"{self._name(target)} breaks under the shelling and falls back to "
                                           f"{self._province_name(refuge)}.", public=True)

    def _bombard_report(self, unit, province_id):
        hits, killed = self.bombard_today.get(unit.id, [0, 0])
        if hits:
            self.report(unit.nation, f"{self._name(unit)} shelled {self._province_name(province_id)} today: "
                                     f"{hits} hits, about {killed} casualties.")
        self.bombard_today[unit.id] = [0, 0]

    def _start_repairs(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        for building in getattr(province, "buildings", []):
            if getattr(building, "health", 100) < 100:
                building.repair_wait = 0 if building.health >= REPAIR_START_HEALTH else REPAIR_COOLDOWN_DAYS

    def repair_buildings(self):
        """Once a day, damaged buildings away from a battle mend; badly hit ones wait out a cooldown."""
        for province_id in sorted(self.damaged, key=str):
            if province_id in self.battles:
                continue
            province = self.sim.game_map.get_province_object_by_id(province_id)
            pending = False
            for building in getattr(province, "buildings", []):
                if getattr(building, "health", 100) >= 100:
                    continue
                wait = getattr(building, "repair_wait", None)
                if wait is None:
                    wait = 0 if building.health >= REPAIR_START_HEALTH else REPAIR_COOLDOWN_DAYS
                if wait > 0:
                    building.repair_wait = wait - 1
                else:
                    building.repair_wait = 0
                    building.health = min(100, building.health + REPAIR_PER_DAY)
                pending |= building.health < 100
            if not pending:
                self.damaged.discard(province_id)

    # --- Control ---------------------------------------------------------------------

    def capture(self, province_id, unit):
        """unit's nation takes control of the province."""
        sim = self.sim
        province = sim.game_map.get_province_object_by_id(province_id)
        if province is None or getattr(province, "iswater", 0):
            return False
        old = getattr(province, "controller", None)
        if old == unit.nation or not sim.at_war(old, unit.nation):
            return False
        incursions = getattr(sim, "incursions", None)
        if incursions is not None and incursions.clashing(old, unit.nation) and not incursions._at_real_war(
                self._root(old), self._root(unit.nation)):
            return False             # a border clash takes no land
        sim.game_map.set_province_controller(province_id, unit.nation)
        if getattr(province, "logistic_hub", False):
            province.logistic_hub = False
            try:
                sim.set_logistics_hub(old, province_id, False)
            except Exception:
                pass
        name = self._province_name(province_id)
        self.report(unit.nation, f"{self._name(unit)} takes {name} from {old}.", public=True)
        self.report(old, f"{name} falls to {unit.nation} ({self._name(unit)}).", public=True)
        return True

    def occupy(self):
        """A fighting unit standing in an enemy province nobody defends takes it."""
        for unit in self.sim._all_units():
            if (not self.can_fight(unit) or unit.type in NON_COMBAT_TYPES or unit.id in self.retreating
                    or self.in_battle(unit.id)):
                continue
            province = self.sim.game_map.get_province_object_by_id(unit.location)
            if province is None or not self.sim.at_war(getattr(province, "controller", None), unit.nation):
                continue
            defenders = [o for o in self.sim.get_unit_by_location(unit.location)
                         if self.can_fight(o) and o.id not in self.retreating and self._enemy_pair(unit, o)
                         and o.status != GUERRILLA]
            if not defenders:
                self.capture(unit.location, unit)

    def capture_trains(self):
        """A train standing in a province the enemy controls, with none of its own side's
        fighting units there to guard it, falls to the enemy with whatever it carries."""
        sim = self.sim
        for train in list(getattr(sim, "trains", {}).values()):
            province = sim.game_map.get_province_object_by_id(getattr(train, "location", None))
            captor = getattr(province, "controller", None)
            if province is None or not captor or not sim.at_war(captor, train.nation):
                continue
            if getattr(train, "loaded_units", None):
                continue         # the troops aboard defend it
            owner = self._root(train.nation)
            if any(self.can_fight(u) and u.type not in NON_COMBAT_TYPES and self._root(u.nation) == owner
                   for u in sim.get_unit_by_location(train.location)):
                continue
            self.take_train(train, captor)

    def take_train(self, train, captor):
        old = train.nation
        train_id = str(train.id)
        self.hand_over_train(train, captor)
        war_id = self._war_for(captor, old)
        self.war_stats[war_id]["trains"][self._root(captor)] += 1
        name = self._province_name(train.location)
        cargo = f" with {int(train.suply)} supply and {int(train.ammo)} ammo" if (train.suply or train.ammo) else ""
        self.report(captor, f"Train {train_id} captured at {name}{cargo}.", public=True)
        self.report(old, f"Train {train_id} lost to {captor} at {name}{cargo}.", public=True)

    def hand_over_train(self, train, nation_tag):
        """The train changes hands (captured, or back to the government when a rising ends): its
        orders and journey are cancelled and the new owner's logistics take it on, automatic."""
        sim = self.sim
        train_id = str(train.id)
        for manager in getattr(sim, "logistic_man", []):
            manager._cancel_open_assignments_for(manager.manual_train_assignments, "train_id", train_id, "captured")
            if train_id in manager.trains:
                manager.trains.remove(train_id)
            manager.train_locations.pop(train_id, None)
        with sim._state_lock:
            idx = sim._find_train_movement_index(train_id)
            if idx is not None:
                del sim.train_moviment_list[idx]
            idx = sim._find_train_timer_index(train_id)
            if idx is not None:
                del sim.train_moviment_time[idx]
        train.nation = nation_tag
        train.route = []
        train.status = 0
        train.manual_order = False
        train.automatic = True
        for tag in sim._get_nation_family_tags(nation_tag):
            manager = sim._get_logistics_manager(tag)
            if manager is not None:
                manager.add_train(train_id, train.location)

    def _apply(self, battle, deaths, shelled, fought=False):
        sim = self.sim
        for side in ("a", "b"):
            for unit in self._units(battle, side):
                raw = deaths.get(unit.id, 0.0)
                lost = int(raw) + (1 if random.random() < raw - int(raw) else 0)
                lost = min(lost, int(unit.soldiers))
                before = max(1, int(unit.soldiers))
                if lost:
                    unit.soldiers -= lost
                    unit.losses = getattr(unit, "losses", 0) + lost
                    battle.losses[unit.id] += lost
                    battle.side_losses[side] += lost
                    battle.killed[side] += lost
                    self.war_losses[self._root(unit.nation)] += lost
                    self.war_stats[battle.war_id]["killed"][self._root(unit.nation)] += lost
                    unit.calculate_visibility()
                share = lost / before
                morale_hit = int(round(share * MORALE_PER_LOSS * (HOME_MORALE if self.at_home(battle, unit) else 1)
                                       * (HUNGRY_MORALE if self.hungry(unit) else 1)))
                morale_hit += 1 if unit.id in shelled else 0
                unit.morale = max(0, unit.morale - morale_hit)
                hit = int(round(share * ORG_PER_LOSS)) + (ORG_PER_HOUR_FIGHTING if fought else 0)
                unit.organization = max(0, unit.organization - hit)
                if lost or morale_hit or hit:
                    self._note(battle, "Losses", f"{self._name(unit)}: {lost} killed ({share:.1%}), morale -{morale_hit} "
                                                 f"to {unit.morale}, org -{hit} to {unit.organization}", unit)
                if unit.soldiers <= 0:
                    self.destroy(battle, unit)
                elif unit.morale < BREAK_MORALE or unit.organization < BREAK_ORGANIZATION:
                    self._break(battle, unit)

    # --- Breaking and retreat ---------------------------------------------------

    def _break(self, battle, unit):
        if unit.id in battle.cornered:
            return               # already fighting with its back to the wall
        self._withdraw(battle, unit, "breaks")

    def _withdraw(self, battle, unit, verb):
        sim = self.sim
        if verb == "breaks" and battle.side_of(unit.id) is not None and self.hungry(unit) \
                and random.random() < HUNGRY_SURRENDER:
            self.surrender(battle, unit, "starving and broken")
            return
        battle_side = battle.side_of(unit.id)
        if battle_side is not None:
            battle.forced[battle_side] += 1
        if battle_side is not None:
            battle.sides[battle_side].remove(unit.id)
        battle.approaching.discard(unit.id)
        self.holding_off.pop(unit.id, None)
        self.unit_battle.pop(unit.id, None)
        idx = sim._find_movement_index(unit.id)
        if idx is not None:
            self._halt(unit, 1)
        if unit.status in STANCES or unit.status == 8:
            unit.update_status(1)
        refuge = self._refuge(unit)
        if refuge is None or refuge == unit.location:
            # Nowhere to go: fight on while the ammo lasts, then lay down arms.
            if battle_side is not None:
                battle.sides[battle_side].append(unit.id)
                self.unit_battle[unit.id] = battle.province_id
            if int(getattr(unit, "ammo", 0) or 0) <= 0:
                self.surrender(battle, unit, f"{verb} with no ammo and nowhere to go")
                return
            battle.stance[unit.id] = DEFEND
            unit.update_status(DEFEND)
            if unit.id not in battle.cornered:
                battle.cornered.add(unit.id)
                self._note(battle, "Retreat", f"{self._name(unit)} {verb} but is surrounded: fights on until "
                                              f"the ammo runs out ({unit.ammo} left)", unit)
                self.report(unit.nation, f"{battle.name}: {self._name(unit)} is surrounded and fights to the last round.",
                            public=True)
            return
        battle.cornered.discard(unit.id)
        if battle_side is not None:
            self._pursue(battle, unit, battle.other(battle_side), verb)
            if int(unit.soldiers) <= 0:
                return
        sim.pathing(unit.id, refuge, allow_neutral=True)
        self.retreating[unit.id] = refuge
        self._note(battle, "Retreat", f"{self._name(unit)} {verb}, falling back to {self._province_name(refuge)}", unit)
        self.report(unit.nation, f"{battle.name}: {self._name(unit)} {verb} and falls back to "
                                 f"{self._province_name(refuge)}.", public=True)

    def _pursue(self, battle, unit, enemy_side, verb):
        """Faster enemies who attacked run down a unit that falls back: the speed gap and their
        numbers against it decide how many of its men are cut down or taken (unitSpeed)."""
        pursuers = [u for u in self._units(battle, enemy_side)
                    if self.can_fight(u) and u.type not in NON_COMBAT_TYPES and u.id not in self.retreating
                    and battle.stance.get(u.id) in ATTACKING_STANCES and int(u.soldiers) > 0]
        if not pursuers or int(unit.soldiers) <= 0:
            return
        fastest = max(unitSpeed.speed(u) for u in pursuers)
        gap = fastest / unitSpeed.speed(unit)
        if gap < 1 + 1e-6:
            if fastest < unitSpeed.speed(unit):
                self._note(battle, "Pursuit", f"{self._name(unit)} outpaces the enemy and gets away", unit)
            return
        chasers = sum(int(u.soldiers) for u in pursuers if unitSpeed.speed(u) >= fastest - 1e-6)
        share = min(PURSUIT_MAX, PURSUIT_RATE * (gap - 1)) * min(1.0, chasers / max(1, int(unit.soldiers)))
        if light(self.sim.current_hour) < 1:
            share *= PURSUIT_NIGHT
        men = int(round(int(unit.soldiers) * share))
        if men <= 0:
            return
        taken = men // 2
        killed = men - taken
        side = "a" if battle.other("a") == enemy_side else "b"
        origin = self._root(unit.nation)
        unit.soldiers -= men
        unit.losses = getattr(unit, "losses", 0) + men
        battle.losses[unit.id] += men
        battle.side_losses[side] += men
        battle.killed[side] += killed
        self.war_losses[origin] += men
        stats = self.war_stats[battle.war_id]
        stats["killed"][origin] += killed
        captor = battle.tags[enemy_side] if getattr(battle, "feud", None) is None else None
        if captor is not None and taken:
            self.prisoners[captor][origin] += taken
            stats["captured"][origin] += taken
        else:
            stats["killed"][origin] += taken
        unit.morale = max(0, unit.morale - int(round(share * MORALE_PER_LOSS)))
        unit.calculate_visibility()
        chaser = max((u for u in pursuers if unitSpeed.speed(u) >= fastest - 1e-6), key=lambda u: int(u.soldiers))
        self._note(battle, "Pursuit", f"{self._name(chaser)} runs down {self._name(unit)} as it {verb}: "
                                      f"{killed} cut down, {taken if captor else 0} taken", chaser, unit)
        self.report(unit.nation, f"{battle.name}: {self._name(unit)} is pursued by {self._name(chaser)} and loses "
                                 f"{men:,} men as it falls back.", public=True)
        if int(unit.soldiers) <= 0:
            self.destroy(battle, unit)

    def _standoff(self, battle):
        """Nobody attacks. The side that doesn't hold the province has to move: it pulls out if
        the holders are clearly stronger or it is in no shape to fight, and attacks otherwise.
        Guerrillas stay put."""
        battle.quiet_hours = 0
        province = self.sim.game_map.get_province_object_by_id(battle.province_id)
        holder = self._root(getattr(province, "controller", None))
        strength = {side: self._strength(self._units(battle, side)) for side in ("a", "b")}
        intruder = next((s for s in ("a", "b") if self._root(battle.tags[s]) != holder), None)
        feud = getattr(battle, "feud", None)
        if feud is not None and hasattr(self.sim, "feud_intruder"):
            intruder = self.sim.feud_intruder(battle)       # the lord who doesn't hold the fief
        if intruder is None:     # neither holds it: the weaker side gives way
            intruder = "a" if strength["a"] < strength["b"] else "b"
        outmatched = strength[battle.other(intruder)] >= STANDOFF_CLEAR_EDGE * strength[intruder]
        for unit in self._units(battle, intruder):
            if unit.type in NON_COMBAT_TYPES or unit.id in battle.cornered \
                    or battle.stance.get(unit.id) == GUERRILLA:
                continue         # guerrillas are there to linger
            if not outmatched and unit.organization > 25 and int(getattr(unit, "ammo", 0) or 0) > 0:
                battle.stance[unit.id] = ATTACK
                battle.decided_at[unit.id] = battle.hours
                unit.update_status(ATTACK)
                self._note(battle, "Decision", f"{self._name(unit)} forces the issue and attacks", unit)
            else:
                self._withdraw(battle, unit, "withdraws")

    def _refuge(self, unit):
        """The neighbouring province to fall back to: no enemy there, held by our side if possible."""
        sim = self.sim
        province = sim.game_map.get_province_by_id(unit.location)
        if not province:
            return None
        root = self._root(unit.nation)
        best, best_score = None, None
        for neighbour in province.get("nearby_provinces", []):
            data = sim.game_map.get_province_by_id(neighbour)
            if data is None or sim._is_water_province(data):
                continue
            if any(self._enemy_pair(unit, other) for other in sim.get_unit_by_location(neighbour)):
                continue
            obj = sim.game_map.get_province_object_by_id(neighbour)
            controller = getattr(obj, "controller", None) if obj is not None else None
            score = 2 if self._root(controller) == root else (-1 if sim.at_war(controller, unit.nation) else 0)
            score += random.random()
            if best_score is None or score > best_score:
                best, best_score = neighbour, score
        return best

    # --- End ----------------------------------------------------------------------

    def _end(self, battle):
        sim = self.sim
        battle.active = False
        battle.ended = self._date()
        alive = [s for s in ("a", "b") if battle.sides[s]]
        # A win needs the other side driven off; units that just marched away or halted short
        # leave the battle broken off.
        battle.winner = alive[0] if len(alive) == 1 and battle.forced[battle.other(alive[0])] else None
        for side in ("a", "b"):
            for unit in self._units(battle, side):
                self.unit_battle.pop(unit.id, None)
                self.holding_off.pop(unit.id, None)
                if unit.status in ATTACKING_STANCES or (unit.status in STANCES and sim._find_movement_index(unit.id) is not None):
                    unit.update_status(3 if sim._find_movement_index(unit.id) is not None else 1)
        if battle.winner is not None:
            holders = [u for u in self._units(battle, battle.winner)
                       if u.location == battle.province_id and u.type not in NON_COMBAT_TYPES]
            if holders:
                self.capture(battle.province_id, max(holders, key=lambda u: u.soldiers))
        lost_a, lost_b = battle.side_losses["a"], battle.side_losses["b"]
        feud = getattr(battle, "feud", None)
        inflation = getattr(sim, "battle_report_inflation", None)       # commanderGraft: inflated reports
        inflated = inflation(battle) if inflation is not None and feud is None else {}
        for side in ("a", "b"):
            tag = battle.tags[side]
            enemy = battle.tags[battle.other(side)]
            if feud is not None:
                rival = sim.people_manager.get_person(feud[battle.other(side)])
                enemy = sim._person_name(rival) if rival is not None and hasattr(sim, "_person_name") else "their rivals"
            ours, theirs = battle.side_losses[side], battle.side_losses[battle.other(side)]
            if side in inflated:
                ours, theirs = int(ours * inflated[side][0]), int(theirs * inflated[side][1])
            if battle.winner == side:
                result = "won"
            elif battle.winner is None:
                result = "ended"
            else:
                result = "lost"
            self.report(tag, f"{battle.name} {result} after {battle.hours} h against {enemy}: "
                             f"we lost {ours}, they lost {theirs}.", public=True)
        self.finished.append(battle)
        del self.finished[:-50]
        after = getattr(sim, "after_battle", None)           # commanders: glory, political generals
        if after is not None and feud is None:
            after(battle)
        return lost_a, lost_b
