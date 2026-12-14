"""Surface combat: task forces of nations at war fight where they meet. Mixed into navy.NavyManager.

* A side whose enemy runs gives chase into the range that hits (a defensive commander lets them
  go); a battle that has not ended after MAX_BATTLE_HOURS ends there.
* Hunting: a surface combat task force of a nation at war goes after the enemy task forces its
  side has spotted (from ships or from the shore), the nearest first, from port or from the sea;
  it heads for the water it was last seen in. With coal low it goes home first. At sea with
  nothing to chase it patrols (only at war): it keeps steaming (PATROL_SHARE of its top speed), which burns coal
  but lets it see further (navy.tf_spotting adds its speed).
* A battle (NavalBattle) starts when a task force that wants a fight (surface combat always,
  bombard, raiding and invasion forces when their commander likes the odds; cargo and troop
  forces never) has spotted an enemy one in its water. Forces of either side that come into that
  water join it. Fought in rounds of ROUND_MINUTES, ROUNDS_PER_HOUR an hour.
* The ships stand on a line (x, yards): side a faces up the line, side b down it. The range
  between two ships is the gap between them. Each side's commander (the captain of the biggest
  task force's flagship) sets its intent each hour (ENGAGE, HOLD or BREAK) from the odds as they see
  them and their personality (ENGAGE_ODDS), and the range they want: a skilled commander whose
  guns outrange the enemy's stands off beyond the enemy's reach, an aggressive one closes in.
  The player sets the intent and orders ships out from the battle window.
* Positioning (position: side a's share of 0 to 100): it drifts each round with the sides'
  quality (commander's skill, crews, speed); a side running away loses it. It multiplies every
  shot's chance to hit (POSITION_*).
* Each ship picks a target by its captain's personality (aggressive: the biggest, defensive: the
  nearest, balanced: the strongest, opportunistic: the most damaged) and fires every battery that
  reaches: its rounds a minute (shipDesign.GUNS) for SHOTS_PER_ROF a round, each shell hitting by
  range, its aim (fire control, lookouts, systems, captain's skill), crew, positioning, the
  target's size and the light. A hit does the shell's damage (navy.hit_ship: a quarter when the
  belt stops it) and kills men; some hit the engines. Torpedoes go in under TORPEDO_RANGE.
* A ship's morale in battle is its crew's morale times its hull, its crew left and the odds. A
  ship badly hit with its morale gone may strike its colours (STRIKE_MORALE by personality)
  rather than sink; an enemy ship that gets alongside (BOARD_RANGE) takes it as a prize. Aggressive
  captains (and opportunists against a wreck) try to board damaged enemy ships themselves.
  A prize sails for its captor's nearest home port with a prize crew; its people are prisoners.
* A ship withdraws on its own when its hull or morale falls under its captain's limit (WITHDRAW_HULL
  by personality) or its shells run out, and it escapes once it is out of sight (SIGHT_YARDS):
  it leaves its task force and sails home. The commander can order a ship out, or the whole side
  to break off.
* Captains may not obey: an aggressive one fights on when told to break off or withdraw, a
  defensive or opportunistic one hangs back or runs when told to engage (OBEY_*), the more likely
  the lower their loyalty. Each refusal is recorded; for the player's ships it comes after the
  battle as an event offering a court-martial (an arrest, then the War window's Prisoners tab).
* A sunk ship leaves survivors in the water (a wreck): a ship that gets there within WRECK_HOURS
  picks them up (own and neutral ships bring them home, enemy ones take them prisoner); the rest
  drown, officers too. The AI sends a ship close by; the player is told.
* Captains lost (killed, taken, arrested) are replaced each day (fill_posts): the first officer
  takes command, or in a home port a new captain comes aboard.
"""
import math
import random

import shipDesign as design
from savegame import Saveable

DOCKED, AT_SEA, SAILING, ANCHORED = 0, 1, 3, 5      # navy's statuses (navy imports this module)
ENGAGE, HOLD, BREAK = "engage", "hold", "break"
INTENT_LABELS = {ENGAGE: "Engage", HOLD: "Hold the range", BREAK: "Break off"}
LINE, WITHDRAWING, STRUCK, ESCAPED, SUNK, CAPTURED = "line", "withdrawing", "struck", "escaped", "sunk", "captured"
STATE_LABELS = {LINE: "In line", WITHDRAWING: "Withdrawing", STRUCK: "Struck colours", ESCAPED: "Escaped",
                SUNK: "Sunk", CAPTURED: "Captured"}
IN_FIGHT = (LINE, WITHDRAWING)
PRESENT = (LINE, WITHDRAWING, STRUCK)

ROUND_MINUTES = 10
ROUNDS_PER_HOUR = 60 // ROUND_MINUTES
YARDS_PER_KNOT = 2025 * ROUND_MINUTES / 60          # yards a knot makes in a round
SIGHT_YARDS = {"day": 16000, "dusk": 9000, "night": 4000}
LIGHT_AIM = {"day": 1.0, "dusk": 0.75, "night": 0.45}
OPENING_RANGE = (0.55, 0.95)                        # of the sight, where the lines first see each other
MIN_GAP = 400

SHOTS_PER_ROF = 1.0          # shells a gun fires a round, per round a minute it can fire
BASE_HIT = 0.12              # a shell's chance to hit at point blank, before the modifiers...
LONG_HIT_FALL = 0.85         # ...falling by this share at the gun's full range
POSITION_LOW, POSITION_SPAN = 0.6, 0.8   # aim x (0.6 + 0.8 x position / 100)
RUNNING_POSITION = 3         # positioning a side loses each round it runs
CREW_PER_SHELL_LB = 1 / 25   # men killed by a hit, per pound of shell
ENGINE_HIT_CHANCE = 0.15
TORPEDO_RANGE = 3000
TORPEDO_HIT = 0.15
TORPEDOES_PER_ROUND = 2
BOARD_RANGE = 1000
BOARD_COOLDOWN = 6           # rounds before a beaten-off boarding party tries again
PRIZE_RANGE = 1500           # an enemy ship this close takes a ship that has struck
PRIZE_CHANCE = 0.4

# By the captain's (or commander's) personality: 1 aggressive, 2 defensive, 3 balanced, 4 opportunistic.
ENGAGE_ODDS = {1: 0.5, 2: 1.2, 3: 0.8, 4: 1.4}       # the odds a commander fights at
WITHDRAW_HULL = {1: 25, 2: 55, 3: 40, 4: 50}         # a captain takes the ship out below this hull...
WITHDRAW_MORALE = 30                                 # ...or this morale in battle
STRIKE_MORALE = {1: 12, 2: 28, 3: 22, 4: 32}         # below this, badly hit, the colours may come down
STRIKE_HULL = 40
STRIKE_CHANCE = 0.2          # a round
STRIKE_SIGHT = 8000          # only with an enemy this close
OBEY_BASE = {"break": {1: 0.45, 2: 1.0, 3: 0.9, 4: 1.0},      # the chance to obey, before loyalty
             "engage": {1: 1.0, 2: 0.5, 3: 0.9, 4: 0.55},
             "withdraw": {1: 0.45, 2: 1.0, 3: 0.9, 4: 1.0}}
OBEY_PER_LOYALTY = 1 / 200

PATROL_SHARE = 0.6           # of top speed a surface force patrols at
HUNT_COAL_SHARE = 0.3        # below this share of its bunkers a hunter goes home first
COOLDOWN_HOURS = 6           # after a battle, before its forces can be brought to battle again
BATTLE_SPEED_SHARE = 0.85    # of top speed, for the coal burnt in battle
MAX_BATTLE_HOURS = 8         # a chase longer than this has left the water it began in: it ends

WRECK_HOURS = 36
WRECK_DROWN_SHARE = 0.04     # of the survivors, an hour in the water
SURVIVOR_SHARE = (0.3, 0.7)  # of the crew aboard when a ship goes down
OFFICER_SURVIVES = 0.6
RESCUE_HOPS = 4              # the AI sends a ship this many water provinces or less away


def light_of(hour):
    if 6 <= hour < 19:
        return "day"
    if hour in (5, 19, 20):
        return "dusk"
    return "night"


class NavalBattle(Saveable):
    SAVE_KIND = "naval_battle"

    def __init__(self, battle_id, location, side_a, side_b, started):
        self.id = str(battle_id)
        self.location = location
        self.sides = {"a": side_a, "b": side_b}     # root nation tags
        self.tfs = {"a": [], "b": []}               # task force ids
        self.ships = {}                             # ship id -> record (side, x, state, target...)
        self.names = {}                             # ship id -> name, class, nation (kept after a loss)
        self.position = 50.0                        # side a's positioning, 0 to 100 (b's is 100 - it)
        self.intent = {"a": ENGAGE, "b": ENGAGE}
        self.pref = {"a": 6000, "b": 6000}          # the range each side's commander wants
        self.orders = {"a": None, "b": None}        # the player's intent for a side (None: the commander's)
        self.started = started
        self.hours = 0
        self.rounds = 0
        self.active = True
        self.log = []
        self.disobeyed = []                         # [person id, ship id, what they did]
        self.reported = False

    def side_of_root(self, root):
        for side, tag in self.sides.items():
            if tag == root:
                return side
        return None

    def note(self, text):
        self.log.append(f"{self.hours:>2}h {self.rounds % ROUNDS_PER_HOUR * ROUND_MINUTES:02d}m  {text}")
        del self.log[:-60]


def other(side):
    return "b" if side == "a" else "a"


class SurfaceMixin:

    # --- Who fights -----------------------------------------------------------------------------

    def battle_of(self, tf):
        battle = self.battles.get(getattr(tf, "battle_id", None) or "")
        return battle if battle is not None and battle.active else None

    def in_battle(self, tf):
        return self.battle_of(tf) is not None

    def battle_at(self, province_id):
        return next((b for b in sorted(self.battles.values(), key=lambda b: int(b.id))
                     if b.active and b.location == province_id), None)

    def active_battles(self):
        return [b for b in sorted(self.battles.values(), key=lambda b: int(b.id)) if b.active]

    def _person(self, person_id):
        return self.sim.people_manager.get_person(person_id or 0)

    def personality_of(self, person):
        value = getattr(person, "Personality", 3) if person is not None else 3
        return value if value in (1, 2, 3, 4) else 3

    def ship_power(self, ship):
        """A rough fighting worth: weight of fire against size and armour, by the hull left."""
        fire = sum(b["count"] * design.gun(b["calibre"])["shell"] * min(6.0, design.gun(b["calibre"])["rof"])
                   for b in ship.batteries if b.get("shells", 0) > 0 and design.gun(b["calibre"]))
        tough = max(100, ship.displacement) * (1 + ship.belt / 6)
        return math.sqrt(max(1.0, fire) * tough) * max(0.05, ship.hull / 100)

    def patrol_knots(self, tf):
        """A surface force at sea at war with nowhere to go keeps steaming to watch the water."""
        if (tf.mission != "surface" or self._war_of(tf.nation) is None or tf.status != AT_SEA or not self.is_water(tf.location) or tf.out_of_fuel
                or self.in_battle(tf) or getattr(tf, "prize", False)):
            return 0.0
        return self.tf_speed(tf) * PATROL_SHARE

    def _wants_battle(self, tf, enemy):
        if getattr(tf, "prize", False) or getattr(tf, "returning", False):
            return False
        if tf.mission == "surface":
            return True
        if tf.mission in ("cargo", "transport", "trade"):
            return False
        ours = sum(self.ship_power(s) for s in self.tf_ships(tf))
        theirs = sum(self.ship_power(s) for s in self.tf_ships(enemy)) or 1
        person = self._person(self.commander_id(tf))
        return ours / theirs >= ENGAGE_ODDS[self.personality_of(person)]

    # --- The hour -------------------------------------------------------------------------------

    def surface_hour(self):
        for tf in self.task_forces.values():
            if getattr(tf, "battle_cooldown", 0) > 0:
                tf.battle_cooldown -= 1
        self._start_battles()
        for battle in self.active_battles():
            self._fight_hour(battle)
        self._wrecks_hour()
        self._hunt_hour()

    def _start_battles(self):
        forces = sorted(self.task_forces.values(), key=lambda t: t.number)
        for tf in forces:
            if tf.id not in self.task_forces or not self.is_water(tf.location) or tf.status not in (AT_SEA, SAILING):
                continue
            for enemy_id in list(tf.tfs_spoted):
                enemy = self.task_forces.get(enemy_id)
                if enemy is None or enemy.location != tf.location or not self.sim.at_war(tf.nation, enemy.nation):
                    continue
                if not self.is_water(enemy.location) or enemy.status not in (AT_SEA, SAILING):
                    continue
                battle = self.battle_of(enemy) or self.battle_of(tf)
                if battle is not None:
                    # Into the fight there: whoever is not in it yet joins their side.
                    for joiner in (tf, enemy):
                        if not self.in_battle(joiner) and getattr(joiner, "battle_cooldown", 0) <= 0:
                            side = battle.side_of_root(self._root(joiner.nation))
                            if side is None:
                                foe = battle.side_of_root(self._root((enemy if joiner is tf else tf).nation))
                                side = other(foe) if foe else None
                            if side is not None:
                                self._join(battle, joiner, side)
                                battle.note(f"{joiner.name} ({joiner.nation}) joins the battle.")
                    continue
                if getattr(tf, "battle_cooldown", 0) > 0 or getattr(enemy, "battle_cooldown", 0) > 0:
                    continue
                if not self._wants_battle(tf, enemy):
                    continue
                self._open_battle(tf, enemy)

    def _date(self):
        sim = self.sim
        return f"{getattr(sim, 'current_day', '')} {getattr(sim, 'current_month', '')}/{getattr(sim, 'current_year', '')}"

    def _light(self):
        return light_of(getattr(self.sim, "current_hour", 12))

    def _open_battle(self, tf, enemy):
        battle = NavalBattle(self.next_battle, tf.location, self._root(tf.nation), self._root(enemy.nation), self._date())
        self.next_battle += 1
        self.battles[battle.id] = battle
        gap = SIGHT_YARDS[self._light()] * random.uniform(*OPENING_RANGE)
        self._join(battle, tf, "a", x=0.0)
        self._join(battle, enemy, "b", x=gap)
        if tf.id not in enemy.tfs_spoted:
            battle.position = 60.0                   # they saw us first
        where = self.province_name(tf.location)
        battle.note(f"{tf.name} ({tf.nation}) sights {enemy.name} ({enemy.nation}) at {gap:,.0f} yards.")
        for a, b in ((tf, enemy), (enemy, tf)):
            ships = self.tf_ships(b)
            self._tell(a.nation, f"{a.name} meets the enemy off {where}: {b.name} ({b.nation}), "
                                 f"{len(ships)} ships ({', '.join(s.name for s in ships[:4])}).", public=True)
        for side in ("a", "b"):
            self._set_intent(battle, side, self._commander_intent(battle, side), first=True)
        return battle

    def _join(self, battle, tf, side, x=None):
        if x is None:
            xs = [r["x"] for r in battle.ships.values() if r["side"] == side and r["state"] in PRESENT]
            far = [r["x"] for r in battle.ships.values() if r["side"] != side and r["state"] in PRESENT]
            if xs:
                x = sum(xs) / len(xs)
            elif far:
                x = (sum(far) / len(far)) + (-1 if side == "a" else 1) * SIGHT_YARDS[self._light()] * 0.8
            else:
                x = 0.0
        battle.tfs[side].append(tf.id)
        tf.battle_id = battle.id
        tf.route, tf.hours_left = [], 0
        tf.status = AT_SEA
        self.stop_bombard(tf)
        self._sync(tf)
        for ship in self.tf_ships(tf):
            battle.ships[ship.id] = {"side": side, "x": float(x), "state": LINE, "target": None,
                                     "torps": int(ship.torpedoes), "hits": 0, "taken": 0, "killed": 0,
                                     "disobeys": None, "ordered_out": False, "board_cool": 0, "tf": tf.id}
            battle.names[ship.id] = [ship.name, ship.ship_class, ship.nation]

    # --- The commander's intent and the captains' obedience -------------------------------------

    def side_ships(self, battle, side, states=IN_FIGHT):
        out = []
        for ship_id, rec in sorted(battle.ships.items()):
            if rec["side"] == side and rec["state"] in states and ship_id in self.ships:
                out.append(self.ships[ship_id])
        return out

    def side_power(self, battle, side):
        return sum(self.ship_power(s) for s in self.side_ships(battle, side))

    def side_commander(self, battle, side):
        """The captain of the biggest task force's flagship."""
        forces = [self.task_forces[i] for i in battle.tfs[side] if i in self.task_forces
                  and any(battle.ships.get(s, {}).get("state") in IN_FIGHT for s in self.task_forces[i].ship_ids)]
        if not forces:
            return None
        biggest = max(forces, key=lambda t: (sum(s.displacement for s in self.tf_ships(t)), -t.number))
        return self._person(self.commander_id(biggest))

    def player_side(self, battle):
        return battle.side_of_root(self._root(getattr(self.sim, "player_nation", None)))

    def _longest(self, ships):
        return max((design.gun(b["calibre"])["range"] for s in ships for b in s.batteries
                    if b["count"] and b.get("shells", 0) > 0 and design.gun(b["calibre"])), default=0)

    def _commander_intent(self, battle, side):
        ours, theirs = self.side_ships(battle, side), self.side_ships(battle, other(side))
        if not ours or not theirs:
            return HOLD
        forces = [self.task_forces[i] for i in battle.tfs[side] if i in self.task_forces]
        if forces and all(t.mission in ("cargo", "transport", "trade") for t in forces):
            return BREAK                              # a convoy runs
        if not any(self.has_shells_ship(s) for s in ours):
            return BREAK
        person = self.side_commander(battle, side)
        personality = self.personality_of(person)
        skill = int(getattr(person, "skill_navy", 0) or 0) if person else 0
        odds = sum(self.ship_power(s) for s in ours) / max(1.0, sum(self.ship_power(s) for s in theirs))
        if skill < 30:
            odds *= random.uniform(0.7, 1.3)          # a poor commander misjudges
        need = ENGAGE_ODDS[personality]
        if personality == 4 and sum(s.hull for s in theirs) / len(theirs) < 50:
            need = 0.7                                # an opportunist goes for cripples
        our_reach, their_reach = self._longest(ours), self._longest(theirs)
        if skill >= 40 and our_reach > their_reach + 1000:
            battle.pref[side] = (our_reach + their_reach) / 2   # outside their reach
        elif personality == 1:
            battle.pref[side] = 2500
        else:
            battle.pref[side] = max(2000, 0.6 * our_reach)
        if battle.intent.get(other(side)) == BREAK:
            if personality == 2:
                return HOLD                           # a defensive commander lets them go
            battle.pref[side] = max(2000, 0.5 * our_reach)   # the chase: into the range that hits
        battle.pref[side] = min(battle.pref[side], SIGHT_YARDS[self._light()] * 0.8)   # no further than they see
        return ENGAGE if odds >= need else BREAK

    def _obeys(self, person, order):
        base = OBEY_BASE[order][self.personality_of(person)]
        if base >= 1.0:
            return True
        loyalty = float(getattr(person, "loyalty", 50) or 0) if person is not None else 50
        return random.random() < min(0.97, base + loyalty * OBEY_PER_LOYALTY)

    def _set_intent(self, battle, side, intent, first=False):
        if not first and battle.intent.get(side) == intent:
            return
        battle.intent[side] = intent
        commander = self.side_commander(battle, side)
        if not first:
            battle.note(f"{battle.sides[side]}: {INTENT_LABELS[intent].lower()}.")
        for ship in self.side_ships(battle, side, (LINE,)):
            rec = battle.ships[ship.id]
            rec["disobeys"] = None
            if intent == HOLD:
                continue
            captain = self._person(ship.captain_id)
            if captain is None or captain is commander or self._obeys(captain, intent):
                continue
            if intent == BREAK:
                rec["disobeys"] = "stay"
                what = "fought on when the force broke off"
            elif self.personality_of(captain) == 4:
                rec["disobeys"] = "flee"
                rec["state"] = WITHDRAWING
                what = "ran from the battle when ordered to engage"
            else:
                rec["disobeys"] = "hang_back"
                what = "hung back when ordered to engage"
            battle.disobeyed.append([captain.id, ship.id, what])
            battle.note(f"The {ship.name}'s captain {what}.")

    def order_intent(self, battle_id, intent):
        """The player's intent for their side (None: leave it to the commander). (ok, message)."""
        battle = self.battles.get(str(battle_id))
        side = self.player_command_side(battle) if battle is not None else None
        if battle is None or not battle.active or side is None:
            return False, "No battle of ours there."
        if intent is not None and intent not in INTENT_LABELS:
            return False, "No such order."
        battle.orders[side] = intent
        if intent is not None:
            self._set_intent(battle, side, intent)
            return True, f"Signal: {INTENT_LABELS[intent].lower()}."
        return True, "The commander decides."

    def order_withdraw(self, ship_id):
        """The commander (the player) orders one ship out of the battle. (ok, message)."""
        ship = self.ships.get(str(ship_id))
        tf = self.tf_of(ship)
        battle = self.battle_of(tf) if tf is not None else None
        if battle is None:
            return False, "It is in no battle."
        if not self.player_commands(ship):
            return False, f"The {ship.name} is not ours to command."
        rec = battle.ships.get(ship.id)
        if rec is None or rec["state"] != LINE:
            return False, f"The {ship.name} is not in the line."
        rec["ordered_out"] = True
        captain = self._person(ship.captain_id)
        if captain is not None and captain is not self.side_commander(battle, rec["side"]) \
                and not self._obeys(captain, "withdraw"):
            rec["disobeys"] = "stay"
            battle.disobeyed.append([captain.id, ship.id, "refused to withdraw when ordered"])
            battle.note(f"The {ship.name}'s captain refuses to withdraw.")
            return True, f"The {ship.name}'s captain refuses to withdraw."
        rec["state"] = WITHDRAWING
        battle.note(f"The {ship.name} is ordered out of the line.")
        return True, f"The {ship.name} withdraws."

    # --- The fight ---------------------------------------------------------------------------------

    def has_shells_ship(self, ship):
        return any(b["count"] and b.get("shells", 0) > 0 for b in ship.batteries)

    def _fight_hour(self, battle):
        for side in ("a", "b"):
            intent = battle.orders.get(side) or self._commander_intent(battle, side)
            self._set_intent(battle, side, intent)
        for _ in range(ROUNDS_PER_HOUR):
            if not battle.active:
                break
            self._round(battle)
            battle.rounds += 1
            self._check_end(battle)
        if not battle.active:
            return
        battle.hours += 1
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is not None and rec["state"] in IN_FIGHT:
                ship.fuel = max(0.0, ship.fuel - ship.fuel_per_hour(ship.speed * BATTLE_SPEED_SHARE))

    def ship_knots(self, ship, rec):
        if rec["state"] == STRUCK:
            return 0.0
        knots = ship.speed * max(0.0, ship.engine) / 100
        if ship.fuel <= 0 and not ship.issailboat:
            knots = min(knots, 2.0)
        return knots

    def _centre(self, battle, side, states=PRESENT):
        xs = [r["x"] for i, r in battle.ships.items() if r["side"] == side and r["state"] in states and i in self.ships]
        return sum(xs) / len(xs) if xs else None

    def _gap(self, battle, a_id, b_id):
        return abs(battle.ships[a_id]["x"] - battle.ships[b_id]["x"])

    def _move(self, battle):
        line_speed = {}
        for side in ("a", "b"):
            ships = [s for s in self.side_ships(battle, side, (LINE,)) if not battle.ships[s.id]["disobeys"]]
            line_speed[side] = min((self.ship_knots(s, battle.ships[s.id]) for s in ships), default=0.0)
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is None or rec["state"] not in IN_FIGHT:
                continue
            side = rec["side"]
            forward = 1 if side == "a" else -1
            enemy_x = self._centre(battle, other(side))
            if enemy_x is None:
                continue
            gap = abs(enemy_x - rec["x"])
            intent = battle.intent[side]
            knots = line_speed[side]
            limit = None
            if rec["state"] == WITHDRAWING:
                step, knots = -1, self.ship_knots(ship, rec)
            else:
                if rec["disobeys"] == "stay":
                    intent = ENGAGE
                if rec["disobeys"]:
                    knots = self.ship_knots(ship, rec)
                if rec["disobeys"] == "hang_back":
                    step = -1 if gap < battle.pref[side] * 1.5 else 0
                elif intent == BREAK:
                    step = -1
                elif intent == HOLD:
                    step = 0
                else:
                    pref = battle.pref[side]
                    step = 1 if gap > pref + 500 else (-1 if gap < pref - 1500 else 0)
                    limit = abs(gap - pref)               # to the range wanted, no further
                if self._wants_to_board(battle, ship, rec):
                    step, knots = 1, self.ship_knots(ship, rec)
                    enemy_x = battle.ships[rec["target"]]["x"]
                    limit = None
            move = step * knots * YARDS_PER_KNOT
            if step > 0:                               # don't overrun the enemy
                move = min(move, max(0.0, abs(enemy_x - rec["x"]) - MIN_GAP))
            if limit is not None:
                move = max(-limit, min(limit, move))
            rec["x"] += forward * move

    def _quality(self, battle, side):
        ships = self.side_ships(battle, side)
        if not ships:
            return 0.0
        person = self.side_commander(battle, side)
        skill = int(getattr(person, "skill_navy", 0) or 0) if person else 0
        crews = sum(min(1.0, s.current_crew / max(1, s.crew)) * s.moral / 100 for s in ships) / len(ships)
        speed = min(self.ship_knots(s, battle.ships[s.id]) for s in ships)
        foes = self.side_ships(battle, other(side))
        foe_speed = min((self.ship_knots(s, battle.ships[s.id]) for s in foes), default=speed) or 1.0
        return 0.5 * skill / 100 + 0.25 * crews + 0.25 * min(1.5, speed / foe_speed) / 1.5

    def _manoeuvre(self, battle):
        shift = 6 * (self._quality(battle, "a") - self._quality(battle, "b")) + random.uniform(-2, 2)
        if battle.intent["a"] == BREAK:
            shift -= RUNNING_POSITION
        if battle.intent["b"] == BREAK:
            shift += RUNNING_POSITION
        battle.position = max(5.0, min(95.0, battle.position + shift))

    def _pick_target(self, battle, ship, rec, sight):
        foes = [s for s in self.side_ships(battle, other(rec["side"])) if self._gap(battle, ship.id, s.id) <= sight]
        if not foes:
            rec["target"] = None
            return None
        if rec["target"] in [s.id for s in foes] and random.random() > 0.1:
            return self.ships[rec["target"]]
        captain = self._person(ship.captain_id)
        personality = self.personality_of(captain)
        reach = max((design.gun(b["calibre"])["range"] for b in ship.batteries
                     if b.get("shells", 0) > 0 and design.gun(b["calibre"])), default=0)
        near = lambda s: self._gap(battle, ship.id, s.id)
        if personality == 1:
            in_reach = [s for s in foes if near(s) <= reach] or foes
            target = max(in_reach, key=lambda s: (s.displacement, -near(s), s.id))
        elif personality == 2:
            target = min(foes, key=lambda s: (near(s), s.id))
        elif personality == 4:
            target = min(foes, key=lambda s: (s.hull, near(s), s.id))
        else:
            target = max(foes, key=lambda s: (self.ship_power(s), -near(s), s.id))
        rec["target"] = target.id
        return target

    def _fire(self, battle, ship, rec, sight, light):
        target = self._pick_target(battle, ship, rec, sight)
        if target is None:
            return
        gap = self._gap(battle, ship.id, target.id)
        side_position = battle.position if rec["side"] == "a" else 100 - battle.position
        aim = (self.ship_aim(ship) * min(1.0, ship.current_crew / max(1, ship.crew)) * (0.6 + 0.4 * ship.moral / 100)
               * (POSITION_LOW + POSITION_SPAN * side_position / 100)
               * max(0.5, min(1.6, target.size / 30)) * LIGHT_AIM[light]
               * (0.6 if rec["state"] == WITHDRAWING else 1.0))
        for b in ship.batteries:
            spec = design.gun(b["calibre"])
            if spec is None or not b["count"] or b.get("shells", 0) <= 0 or spec["range"] < gap:
                continue
            shots = int(min(b["shells"], b["count"] * spec["rof"] * SHOTS_PER_ROF))
            b["shells"] -= shots
            chance = BASE_HIT * max(0.05, 1 - LONG_HIT_FALL * gap / spec["range"]) * aim
            hits = sum(1 for _ in range(shots) if random.random() < chance)
            for _ in range(hits):
                if target.id not in self.ships:
                    break
                self._battle_hit(battle, target, b["calibre"], gap, ship)
            if target.id not in self.ships:
                break
        if (rec["torps"] > 0 and gap <= TORPEDO_RANGE and target.id in self.ships and rec["state"] == LINE
                and battle.intent[rec["side"]] != BREAK):
            for _ in range(min(TORPEDOES_PER_ROUND, rec["torps"])):
                rec["torps"] -= 1
                chance = (TORPEDO_HIT * (1 - 0.5 * gap / TORPEDO_RANGE) * (1.3 if light == "night" else 1.0)
                          * max(0.5, min(1.6, target.size / 30)) * (POSITION_LOW + POSITION_SPAN * side_position / 100))
                if random.random() < chance:
                    self._torpedo_hit(battle, target, ship)
                    break

    def _battle_hit(self, battle, target, calibre, gap, by):
        rec = battle.ships.get(target.id)
        shell = design.gun(calibre)["shell"]
        killed = min(target.current_crew, int(shell * CREW_PER_SHELL_LB * random.uniform(0.5, 1.5)))
        target.current_crew -= killed
        target.marines = min(target.marines, target.current_crew)
        if random.random() < ENGINE_HIT_CHANCE:
            target.engine = max(0, round(target.engine - design.shell_damage(calibre, target.displacement) * 1.5, 1))
        battle.ships[by.id]["hits"] += 1
        if rec is not None:
            rec["taken"] += 1
            rec["killed"] += killed
        self.hit_ship(target, calibre, gap, f"the {by.name}")

    def _torpedo_hit(self, battle, target, by):
        damage = min(90.0, 20 + 25000 / max(100, target.displacement))
        battle.ships[by.id]["hits"] += 1
        battle.ships[target.id]["taken"] += 1
        battle.note(f"A torpedo from the {by.name} hits the {target.name}.")
        killed = min(target.current_crew, int(target.crew * damage / 400))
        target.current_crew -= killed
        battle.ships[target.id]["killed"] += killed
        target.hull = max(0, round(target.hull - damage, 1))
        target.engine = max(0, round(target.engine - damage / 2, 1))
        if target.hull <= 0:
            self.sink(target, f"a torpedo from the {by.name}")

    # --- Morale, striking, boarding, withdrawing ---------------------------------------------------

    def battle_morale(self, battle, ship):
        rec = battle.ships[ship.id]
        ours = self.side_power(battle, rec["side"])
        theirs = self.side_power(battle, other(rec["side"])) or 1.0
        odds = max(0.7, min(1.3, (ours / theirs) ** 0.25))
        crew = min(1.0, ship.current_crew / max(1, ship.crew))
        return min(100.0, ship.moral * (0.35 + 0.65 * ship.hull / 100) * (0.5 + 0.5 * crew) * odds)

    def _wants_to_board(self, battle, ship, rec):
        target = self.ships.get(rec.get("target") or "")
        if target is None or rec["board_cool"] > 0 or rec["state"] != LINE:
            return False
        trec = battle.ships.get(target.id)
        if trec is None or trec["state"] not in IN_FIGHT or ship.current_crew < ship.neededCrew:
            return False
        personality = self.personality_of(self._person(ship.captain_id))
        return (personality == 1 and target.hull < 50) or (personality == 4 and target.hull < 30)

    def _morale_checks(self, battle):
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is None or rec["state"] not in IN_FIGHT:
                continue
            if rec["board_cool"] > 0:
                rec["board_cool"] -= 1
            captain = self._person(ship.captain_id)
            personality = self.personality_of(captain)
            morale = self.battle_morale(battle, ship)
            foes = self.side_ships(battle, other(rec["side"]))
            close = any(self._gap(battle, ship_id, f.id) <= STRIKE_SIGHT for f in foes)
            if (ship.hull < STRIKE_HULL and morale < STRIKE_MORALE[personality] and close
                    and random.random() < STRIKE_CHANCE):
                rec["state"] = STRUCK
                battle.note(f"The {ship.name} strikes her colours.")
                self._tell(ship.nation, f"The {ship.name} strikes her colours off {self.province_name(battle.location)}.",
                           public=True)
                continue
            if rec["state"] == LINE and rec["disobeys"] != "stay":
                reason = None
                if ship.hull < WITHDRAW_HULL[personality]:
                    reason = f"badly hit (hull {ship.hull:.0f})"
                elif morale < WITHDRAW_MORALE:
                    reason = "her crew has had enough"
                elif not self.has_shells_ship(ship) and ship.batteries:
                    reason = "out of shells"
                elif ship.engine < 30:
                    reason = "her engines are failing"
                if reason:
                    rec["state"] = WITHDRAWING
                    battle.note(f"The {ship.name} pulls out of the line: {reason}.")

    def _boarding(self, battle):
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is None or not self._wants_to_board(battle, ship, rec):
                continue
            target = self.ships[rec["target"]]
            if self._gap(battle, ship_id, target.id) > BOARD_RANGE:
                continue
            attack = ship.marines + 0.15 * max(0, ship.current_crew - ship.marines)
            defence = 0.3 * target.current_crew * self.battle_morale(battle, target) / 100
            ours = int(attack * random.uniform(0.1, 0.3))
            theirs = int(defence * random.uniform(0.1, 0.3))
            ship.current_crew = max(0, ship.current_crew - ours)
            ship.marines = max(0, min(ship.marines - ours, ship.current_crew))
            target.current_crew = max(0, target.current_crew - theirs)
            if attack > 0 and random.random() < 0.8 * attack / (attack + defence + 1):
                battle.note(f"The {ship.name} boards and takes the {target.name}.")
                self._capture(battle, target, ship)
            else:
                rec["board_cool"] = BOARD_COOLDOWN
                battle.note(f"The {ship.name}'s boarders are beaten off the {target.name}.")

    def _prizes(self, battle):
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is None or rec["state"] != STRUCK:
                continue
            takers = [s for s in self.side_ships(battle, other(rec["side"]), (LINE,))
                      if self._gap(battle, ship_id, s.id) <= PRIZE_RANGE]
            if takers and random.random() < PRIZE_CHANCE:
                self._capture(battle, ship, min(takers, key=lambda s: (self._gap(battle, ship_id, s.id), s.id)))

    def _escapes(self, battle, sight):
        away = []
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is None or rec["state"] not in IN_FIGHT:
                continue
            running = rec["state"] == WITHDRAWING or (battle.intent[rec["side"]] == BREAK and rec["disobeys"] != "stay")
            if not running:
                continue
            foes = [s.id for s in self.side_ships(battle, other(rec["side"]), PRESENT)]
            hunters = [s.id for s in self.side_ships(battle, other(rec["side"]))]
            if hunters and min(self._gap(battle, ship_id, f) for f in foes) <= sight:
                continue
            away.append(ship)
        for ship in away:
            battle.ships[ship.id]["state"] = ESCAPED
            battle.note(f"The {ship.name} gets away.")
        by_tf = {}
        for ship in away:
            tf = self.tf_of(ship)
            if tf is not None:
                by_tf.setdefault(tf.id, []).append(ship)
        for tf_id, ships in sorted(by_tf.items()):
            self._leave_battle(battle, self.task_forces[tf_id], ships)

    def _round(self, battle):
        light = self._light()
        sight = SIGHT_YARDS[light]
        self._manoeuvre(battle)
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is not None and rec["state"] in IN_FIGHT:
                self._fire(battle, ship, rec, sight, light)
        self._morale_checks(battle)
        self._boarding(battle)
        self._prizes(battle)
        self._move(battle)
        self._escapes(battle, sight)

    # --- Leaving the battle ------------------------------------------------------------------------

    def send_home(self, tf, why=None):
        tf.returning = True
        tf.hunt_target = None
        home = self.nearest_home_port(tf)
        if home is not None and home != tf.location and self.order_move(tf.id, home):
            if why:
                self._tell(tf.nation, f"{tf.name} sails home for {self.province_name(home)}: {why}.")
            return True
        return False

    def _new_tf(self, nation, ships, location, mission):
        number = self.next_tf
        self.next_tf += 1
        from navy import TaskForce
        tf = TaskForce(f"TF{number}", number, nation, mission, [s.id for s in ships], location)
        tf.status = AT_SEA
        self.task_forces[tf.id] = tf
        for ship in ships:
            ship.tf_id = tf.id
        self._sync(tf)
        return tf

    def _mission_for(self, ships):
        if all(getattr(s, "civilian", False) for s in ships):
            return "trade"                         # merchants that got away: still on their voyage
        kinds = {s.kind for s in ships}
        if "cargo_ship" in kinds:
            return "cargo"
        if "troop_ship" in kinds:
            return "transport"
        return "surface" if all(s.guns > 0 for s in ships) else "raiding"

    def _leave_battle(self, battle, tf, ships):
        """Escaped ships of one task force: the whole force leaves if none of it is still fighting,
        else they go on together as a new one. Either way home."""
        still = [s for s in self.tf_ships(tf) if battle.ships.get(s.id, {}).get("state") in PRESENT]
        if not still:
            self._end_for(battle, tf)
            self.send_home(tf, "after the battle")
            return
        self._split_off(tf, ships, "left the battle")

    def _split_off(self, tf, ships, why):
        for ship in ships:
            tf.ship_ids.remove(ship.id)
        group = self._new_tf(tf.nation, ships, tf.location, self._mission_for(ships))
        group.battle_cooldown, group.automatic = COOLDOWN_HOURS, False
        names = ", ".join(s.name for s in ships)
        self._tell(tf.nation, f"{group.name} ({names}) {why}.")
        self.send_home(group)

    def _end_for(self, battle, tf):
        tf.battle_id = None
        tf.battle_cooldown = COOLDOWN_HOURS
        for side in ("a", "b"):
            if tf.id in battle.tfs[side]:
                battle.tfs[side].remove(tf.id)

    def _capture(self, battle, ship, by):
        """The ship is taken: its people are prisoners, a prize crew sails it to the captor's port."""
        rec = battle.ships.get(ship.id)
        old_tf = self.tf_of(ship)
        old, captor = ship.nation, by.nation
        combat = getattr(self.sim, "combat", None)
        prisons = getattr(self.sim, "prisons", None)
        people = [self._person(i) for i in [ship.captain_id] + list(ship.officers)]
        men = max(0, ship.current_crew - len([p for p in people if p is not None]))
        if combat is not None and men:
            combat.prisoners[self._root(captor)][self._root(old)] += men
        for person in people:
            if person is not None and person.alive and getattr(person, "Unit", None) == f"ship:{ship.id}":
                if prisons is not None:
                    prisons.arrest(person, self._root(captor), f"taken with the {ship.name}")
                else:
                    person.Unit = 0
        if old_tf is not None:
            old_tf.ship_ids = [i for i in old_tf.ship_ids if i != ship.id]
            if not old_tf.ship_ids:
                self._end_for(battle, old_tf)
                self.task_forces.pop(old_tf.id, None)
        if rec is not None:
            rec["state"] = CAPTURED
        ship.nation, ship.hq_id, ship.captain_id, ship.officers = captor, None, 0, []
        spare = max(0, by.current_crew - by.neededCrew)
        prize = min(ship.neededCrew, max(1, spare))
        by.current_crew = max(0, by.current_crew - prize)
        ship.current_crew, ship.marines, ship.troops, ship.moral = prize, 0, 0, 60
        if by.officers:
            officer = self._person(by.officers.pop(0))
            if officer is not None:
                officer.Unit = f"ship:{ship.id}"
                ship.captain_id = officer.id
        tf = self._new_tf(captor, [ship], battle.location, self._mission_for([ship]))
        tf.prize, tf.automatic, tf.battle_cooldown = True, False, COOLDOWN_HOURS * 6
        home = self.nearest_home_port(tf)
        if home is not None:
            ship.home = home
        where = self.province_name(battle.location)
        self._tell(captor, f"The {ship.name} ({old}) is taken by the {by.name} off {where}.", public=True)
        self._tell(old, f"The {ship.name} is taken by the enemy off {where}.", public=True)
        if not self.send_home(tf) and not ship.can_sail():
            self._tell(captor, f"The prize {ship.name} has too few hands to sail ({prize}).")

    def _check_end(self, battle):
        fighting = {side: self.side_ships(battle, side) for side in ("a", "b")}
        if fighting["a"] and fighting["b"] and battle.rounds < MAX_BATTLE_HOURS * ROUNDS_PER_HOUR:
            sight = SIGHT_YARDS[self._light()]
            if min(self._gap(battle, x.id, y.id) for x in fighting["a"] for y in fighting["b"]) <= sight:
                return
        self._end_battle(battle, fighting)

    def _end_battle(self, battle, fighting):
        battle.active = False
        for ship_id, rec in sorted(battle.ships.items()):
            ship = self.ships.get(ship_id)
            if ship is None or rec["state"] != STRUCK:
                continue
            winners = fighting[other(rec["side"])]
            if winners:
                self._capture(battle, ship, min(winners, key=lambda s: (self._gap(battle, ship_id, s.id), s.id)))
            else:
                rec["state"] = WITHDRAWING             # no one to take her: the colours go back up
        for side in ("a", "b"):
            for tf_id in list(battle.tfs[side]):
                tf = self.task_forces.get(tf_id)
                if tf is None:
                    continue
                self._end_for(battle, tf)
                leaving = [s for s in self.tf_ships(tf) if battle.ships.get(s.id, {}).get("state") in (WITHDRAWING, ESCAPED)]
                if battle.intent[side] == BREAK or len(leaving) == len(tf.ship_ids):
                    self.send_home(tf, "after the battle")
                elif leaving:
                    self._split_off(tf, leaving, "left the battle")
        self._battle_report(battle)
        done = [b for b in sorted(self.battles.values(), key=lambda b: int(b.id)) if not b.active]
        for old in done[:-10]:
            self.battles.pop(old.id, None)

    def battle_losses(self, battle, side):
        lost = [battle.names[i][0] for i, r in sorted(battle.ships.items()) if r["side"] == side and r["state"] == SUNK]
        taken = [battle.names[i][0] for i, r in sorted(battle.ships.items()) if r["side"] == side and r["state"] == CAPTURED]
        return lost, taken

    def _battle_report(self, battle):
        where = self.province_name(battle.location)
        for side in ("a", "b"):
            lost, taken = self.battle_losses(battle, side)
            elost, etaken = self.battle_losses(battle, other(side))
            parts = []
            if elost:
                parts.append("we sank the " + ", ".join(elost))
            if etaken:
                parts.append("we took the " + ", ".join(etaken))
            if lost:
                parts.append("we lost the " + ", ".join(lost))
            if taken:
                parts.append("the enemy took the " + ", ".join(taken))
            text = f"The battle off {where} is over after {battle.hours} hours"
            text += (": " + "; ".join(parts) + ".") if parts else ", with no ship lost on either side."
            self._tell(battle.sides[side], text, public=True)
        battle.note("The battle is over.")
        self._disobedience_events(battle)

    def _disobedience_events(self, battle):
        """The player's captains who disobeyed: an event each, offering a court-martial."""
        side = self.player_command_side(battle)
        events = getattr(self.sim, "events", None)
        if side is None or events is None or battle.reported:
            return
        battle.reported = True
        from events import Event, EventOption
        seen = set()
        for person_id, ship_id, what in battle.disobeyed:
            person = self._person(person_id)
            rec = battle.ships.get(ship_id, {})
            if (person is None or not person.alive or person_id in seen or rec.get("side") != side
                    or getattr(person, "prisoner_of", None) is not None):
                continue
            seen.add(person_id)
            who = f"{getattr(person, 'title', '')} {person.name} {person.familyName}".strip()
            ship_name = battle.names.get(ship_id, ["?"])[0]
            text = (f"In the battle off {self.province_name(battle.location)}, {who} of the {ship_name} {what}. "
                    f"Their officers say it was the captain's call alone.\n"
                    f"A court-martial is your right; their faction may resent it.")
            events.offer(Event(id=f"naval_disobey_{battle.id}_{person_id}", title="A captain disobeyed orders",
                               text=text, nation=self.sim.player_nation,
                               options=[EventOption("Court-martial them", {"arrest": {
                                   "person": person_id, "reason": f"disobeyed orders off {self.province_name(battle.location)}"}}),
                                   EventOption("Let it pass", {})]), self.sim.player_nation)

    # --- Wrecks and rescue -------------------------------------------------------------------------

    def on_sunk(self, ship, by):
        """A ship goes down (called by navy.sink): its record in the battle, and its survivors."""
        tf = self.tf_of(ship)
        battle = self.battle_of(tf) if tf is not None else None
        if battle is not None and ship.id in battle.ships:
            battle.ships[ship.id]["state"] = SUNK
            battle.note(f"The {ship.name} goes down ({by}).")
        if not self.is_water(ship.location):
            return
        lost_officers = []
        officers = []
        for person_id in [ship.captain_id] + list(ship.officers):
            person = self._person(person_id)
            if person is None or not person.alive or getattr(person, "Unit", None) != f"ship:{ship.id}":
                continue
            if random.random() < OFFICER_SURVIVES:
                officers.append(person.id)
            else:
                lost_officers.append(person)
        import lifecycle
        for person in lost_officers:
            lifecycle._bury(self.sim, person)
        men = int(max(0, ship.current_crew - len(officers) - len(lost_officers)) * random.uniform(*SURVIVOR_SHARE))
        if not men and not officers:
            return
        wreck = {"id": str(self.next_wreck), "location": ship.location, "nation": ship.nation, "ship": ship.name,
                 "men": men, "officers": officers, "hours": 0, "rescuer": None, "told": False}
        self.next_wreck += 1
        for person_id in officers:
            self._person(person_id).Unit = f"wreck:{wreck['id']}"
        self.wrecks.append(wreck)

    def _wrecks_hour(self):
        for wreck in list(self.wrecks):
            wreck["hours"] += 1
            wreck["men"] -= math.ceil(wreck["men"] * WRECK_DROWN_SHARE) if wreck["men"] else 0
            rescuer = self._rescuer(wreck)
            if rescuer is not None:
                self._rescue(wreck, rescuer)
                continue
            if wreck["hours"] >= WRECK_HOURS or (wreck["men"] <= 0 and not wreck["officers"]):
                self._drown(wreck)
                continue
            self._send_rescue(wreck)

    def _rescuer(self, wreck):
        here = [t for t in sorted(self.task_forces.values(), key=lambda t: t.number)
                if t.location == wreck["location"] and not self.in_battle(t) and self.tf_ships(t)]
        if not here:
            return None
        root = self._root(wreck["nation"])
        return min(here, key=lambda t: (0 if self._root(t.nation) == root else
                                        2 if self.sim.at_war(t.nation, wreck["nation"]) else 1, t.number))

    def _rescue(self, wreck, tf):
        self.wrecks.remove(wreck)
        people = [self._person(i) for i in wreck["officers"]]
        people = [p for p in people if p is not None and p.alive]
        enemy = self.sim.at_war(tf.nation, wreck["nation"])
        where = self.province_name(wreck["location"])
        if enemy:
            combat = getattr(self.sim, "combat", None)
            if combat is not None and wreck["men"]:
                combat.prisoners[self._root(tf.nation)][self._root(wreck["nation"])] += wreck["men"]
            prisons = getattr(self.sim, "prisons", None)
            for person in people:
                person.Unit = 0
                if prisons is not None:
                    prisons.arrest(person, self._root(tf.nation), f"taken from the sea after the {wreck['ship']} sank")
            self._tell(tf.nation, f"{tf.name} takes the survivors of the {wreck['ship']} from the sea off {where}: "
                                  f"{wreck['men']} men and {len(people)} officers, prisoners.", public=True)
            self._tell(wreck["nation"], f"The survivors of the {wreck['ship']} are picked up by the enemy off {where}.")
            return
        men = wreck["men"]
        for ship in self.tf_ships(tf):
            if self._root(ship.nation) != self._root(wreck["nation"]):
                break
            room = max(0, ship.crew - ship.current_crew)
            took = min(room, men)
            ship.current_crew += took
            men -= took
        for person in people:
            person.Unit = 0
        self._tell(wreck["nation"], f"{tf.name} picks up the survivors of the {wreck['ship']} off {where}: "
                                    f"{wreck['men']} men and {len(people)} officers.", public=True)

    def _drown(self, wreck):
        self.wrecks.remove(wreck)
        import lifecycle
        for person_id in wreck["officers"]:
            person = self._person(person_id)
            if person is not None and person.alive:
                lifecycle._bury(self.sim, person)
        self._tell(wreck["nation"], f"No ship came for the survivors of the {wreck['ship']} off "
                                    f"{self.province_name(wreck['location'])}: they are lost.", public=True)

    def _send_rescue(self, wreck):
        if wreck["rescuer"] in self.task_forces:
            return
        root = self._root(wreck["nation"])
        if root == self._root(getattr(self.sim, "player_nation", None)) and self.player_controls_navy():
            if not wreck["told"]:
                wreck["told"] = True
                self._tell(wreck["nation"], f"Survivors of the {wreck['ship']} are in the water off "
                                            f"{self.province_name(wreck['location'])}: send a ship within "
                                            f"{WRECK_HOURS} hours.", public=True)
            return
        best = None
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            if self._root(tf.nation) != root or self.in_battle(tf) or getattr(tf, "prize", False):
                continue
            route = self.path(tf, wreck["location"])
            if route and len(route) <= RESCUE_HOPS and (best is None or len(route) < best[0]):
                best = (len(route), tf)
        if best is not None and self.order_move(best[1].id, wreck["location"]):
            wreck["rescuer"] = best[1].id
            best[1].hunt_target = None
            self._tell(best[1].nation, f"{best[1].name} goes to pick up the survivors of the {wreck['ship']}.")

    # --- Hunting ---------------------------------------------------------------------------------------

    def _enemies_seen(self, tf):
        root = self._root(tf.nation)
        seen = self.tfs_seen_by({root})
        out = []
        for enemy in sorted(self.task_forces.values(), key=lambda t: t.number):
            if enemy.id in seen and self.sim.at_war(tf.nation, enemy.nation) and self.is_water(enemy.location):
                out.append(enemy)
        return out

    def _hunt_hour(self):
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            if (tf.mission != "surface" or self.in_battle(tf) or getattr(tf, "prize", False)
                    or getattr(tf, "returning", False) or getattr(tf, "manual", False) or tf.out_of_fuel):
                continue
            if self._war_of(tf.nation) is None:
                continue
            ships = self.tf_ships(tf)
            if not ships or any(not s.can_sail() for s in ships):
                continue
            coal = min((s.fuel / s.fuelCapacity for s in ships if s.fuelCapacity and not s.issailboat), default=1.0)
            if coal < HUNT_COAL_SHARE:
                if self.is_water(tf.location):
                    self.send_home(tf, "short of coal")
                continue
            best = None
            for enemy in self._enemies_seen(tf):
                if enemy.location == tf.location:
                    best = (0, enemy)
                    break
                route = self.path(tf, enemy.location)
                if route and (best is None or len(route) < best[0]):
                    best = (len(route), enemy)
            if best is None:
                continue
            enemy = best[1]
            if enemy.location == tf.location or (tf.route and tf.route[-1] == enemy.location):
                tf.hunt_target = enemy.id
                continue
            if self.order_move(tf.id, enemy.location):
                if tf.hunt_target != enemy.id:
                    self._tell(tf.nation, f"{tf.name} sails to intercept {enemy.name} ({enemy.nation}) off "
                                          f"{self.province_name(enemy.location)}.")
                tf.hunt_target = enemy.id

    # --- Captains ------------------------------------------------------------------------------------

    def fill_posts(self):
        """A ship that lost its captain (killed, taken, arrested): the first officer takes command,
        or in a home port a new captain comes aboard. Officers no longer aboard are struck off."""
        from navy import captain_rank, rank_name
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            if getattr(ship, "civilian", False):
                continue
            post = f"ship:{ship.id}"
            ship.officers = [i for i in ship.officers if getattr(self._person(i), "Unit", None) == post
                             and getattr(self._person(i), "alive", False)]
            captain = self._person(ship.captain_id)
            if captain is not None and captain.alive and getattr(captain, "Unit", None) == post:
                continue
            if (captain is not None and captain.alive and getattr(ship, "landed_unit", None)
                    and getattr(captain, "Unit", None) == ship.landed_unit):
                continue                                   # leading the crew ashore
            ship.captain_id = 0
            person = self._person(ship.officers.pop(0)) if ship.officers else None
            if person is None and ship.status == DOCKED and self.port_standing(ship.nation, ship.location) == "home":
                person = self._recruit(ship.nation, [ship.home], best=True)
            if person is None:
                continue
            rank = captain_rank(ship.crew)
            person.navy_rank, person.title = rank, rank_name(rank)
            self._post(person, rank, post)
            ship.captain_id = person.id
            self._tell(ship.nation, f"{self.person_name(person.id)} takes command of the {ship.name}.")
