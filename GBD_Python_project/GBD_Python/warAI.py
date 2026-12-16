"""War AI: how a nation the player doesn't command moves its army to win a war.

Once a day (ArmyAI.daily_decisions) a nation at war makes a plan:

1. Main body: the province where most of our field army stands within MERGE_HOPS of each
   other. Units that close march to it (consolidate, keeping out of enemy land); units
   further away are garrisons and hold where they are.
2. Goal: the capital of the side leading the war against us (a rising's is its Main HQ; a
   power that joined later is fought where it stands, not marched on) when the main body
   has CAPITAL_RATIO men for every enemy soldier in and next to it. Otherwise their main
   army (the biggest force, ARMY_SHARE of theirs or more) when we can beat it; a border with
   the major power backing our side (where its rifles land) while we have none; and once we
   do, a push toward their capital, a province at a time (for a rising, every province held
   raises volunteers). When there is nothing the main body can take, quiet garrisons join it.
3. Target: of the enemy provinces touching land we hold, the one nearest the goal that the
   main body can take (LOCAL_ATTACK_RATIO men for every defender in and next to it). Staging
   is our province beside it. The main body advances once most of it has gathered there
   (or after a week of waiting) and the rested units have the men.
4. Detachments: the main body keeps MAIN_MARGIN times what the fight needs; the rest, and
   the garrisons, take enemy provinces close by that they can take alone, the friendly
   border and empty provinces first. A big army doesn't chase a small one around: it splits.

5. Guns: artillery at staging bombards the target while the army gathers, and keeps firing
   while the rest go in.

Hungry units (out of supply) count for HUNGRY_SHARE, ours and theirs alike, so the
AI goes for starving enemies and is careful with a starving army.

Units on neutral land (fallen back over a border) march back to the nearest province our
side holds. Guards (militia), HQs and supply columns stay put. Units in battle, retreating, broken or
mobilizing are left alone, and a unit already marching where the plan wants is not ordered
again (that would restart its mobilization). The player's own army is never moved unless
the debug console's AIARMY is on.
"""
from collections import deque
from savegame import Saveable

FIELD_TYPES_EXCLUDED = (4, 5, 6)    # supply columns, HQs, militia guards
GATHER_SHARE = 0.7                  # share of the field army at staging before it advances
GATHER_HOPS = 1                     # a unit this close to staging counts as gathered
READY_ORGANIZATION = 50
READY_MORALE = 35
LOCAL_ATTACK_RATIO = 1.3            # attack a province only with this many men for each defender
PATIENCE_DAYS = 7                   # after this long gathering, go with what is ready if it is enough
BROKEN_STATUS = 8
MERGE_HOPS = 3                      # units this close to the main body join it; the rest hold
CAPITAL_RATIO = 1.5                 # men for each enemy soldier in and next to their capital
MAIN_MARGIN = 1.5                   # the main body keeps this many times what its fight needs
RAID_HOPS = 2                       # a detachment looks this far for a province to take
GARRISON_RAID_HOPS = 1              # a garrison only takes a province next to it
NO_AMMO_SHARE = 0.3                 # what a unit with empty pouches counts for (combat.NO_AMMO_ODDS)
HUNGRY_SHARE = 0.75                 # what a hungry unit counts for, ours or theirs (combat.HUNGRY_STRENGTH)
ARTILLERY = 3                       # unit type of guns: they shell the target from staging
ARMY_SHARE = 0.3                    # an enemy force this share of their army is their main army


class WarPlanner(Saveable):
    # Saved inside its owner (an ArmyAI, or the simulation for the player's army with AIARMY on),
    # not as an entity: the player's planner and an AI's may plan for the same tag.
    NOT_SAVED = {"_dist_cache": "hop distances for one plan; run() clears it before every plan"}

    def after_load(self, ctx):
        self._dist_cache = {}

    def __init__(self, simulation, tag):
        self.sim = simulation
        self.tag = tag
        self.plan = {}                  # last plan, for the debug console and tests
        self.gathering_since = None     # day the army started waiting at this staging
        self._staging = None
        self._target = None
        self._main = None
        self._dist_cache = {}
        self._friends = set()

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    # --- The map ------------------------------------------------------------------------

    def _neighbours(self, province_id):
        game_map = self.sim.game_map
        province = game_map.get_province_by_id(province_id)
        if province is None:
            return []
        result = []
        for near in province.get("nearby_provinces", []):
            other = game_map.get_province_by_id(near)
            if other is not None and not self.sim._is_water_province(other):
                result.append(near)
        return result

    def hop_path(self, start, goal):
        """Shortest land path (province ids, start first), or [] when there is none."""
        if start == goal:
            return [start]
        came = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for near in self._neighbours(current):
                if near in came:
                    continue
                came[near] = current
                if near == goal:
                    path = [goal]
                    while came[path[-1]] is not None:
                        path.append(came[path[-1]])
                    return list(reversed(path))
                queue.append(near)
        return []

    def _controller(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        return self._root(getattr(province, "controller", None)) if province is not None else None

    # --- Who and where -----------------------------------------------------------------------

    def war(self):
        root = self._root(self.tag)
        return next((w for w in self.sim.wars if w.active and w.sides_of(root) is not None), None)

    def objective(self, war):
        """The enemy capital we march on: the capital of the side leading the war against us
        (not of a power that joined it later: Brazil's army marches on the rebels, not Buenos Aires)."""
        diplomacy = getattr(self.sim, "diplomacy", None)
        _, theirs = war.sides_of(self._root(self.tag))
        enemies = {self._root(t) for t in theirs}
        leader = theirs[0] if theirs else None
        capital = diplomacy.capital(leader) if diplomacy is not None and leader is not None else None
        # A capital counts while they hold it (not once taken, nor an HQ fled abroad).
        if capital is not None and self._controller(capital.province_id) in enemies:
            return capital.province_id, leader
        # No capital left: the nearest province they hold in the land the war is about, or
        # their biggest unit.
        main = self.sim.main_hq_for(self.tag)
        start = main.location if main is not None else None
        core = {self._root(t) for t in (war.side_a[:1] + war.side_b[:1])}
        held = [p.province_id for p in self.sim.game_map.provinceObjects
                if not p.iswater and self._controller(p.province_id) in enemies]
        home_ground = [pid for pid in held if self._owner(pid) in core]
        held = home_ground or held
        if held and start is not None:
            distance = {pid: len(self.hop_path(start, pid)) or 999 for pid in held}
            nearest = min(held, key=lambda pid: (distance[pid], pid))
            return nearest, self._controller(nearest)
        units = [u for u in self.sim._all_units() if self._root(u.nation) in enemies and getattr(u, "soldiers", 0) > 0]
        if units:
            biggest = max(units, key=lambda u: (u.soldiers, str(u.id)))
            return biggest.location, self._root(biggest.nation)
        return None, None

    def _owner(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        return self._root(getattr(province, "owner", None)) if province is not None else None

    def enemy_army(self, enemies):
        """(province, men) of the enemy's main field army: the province with the most enemy
        soldiers in and next to it, on land that isn't neutral."""
        places = {}
        incursions = getattr(self.sim, "incursions", None)
        neutral = incursions.neutral_land(self.tag) if incursions is not None else frozenset()
        for unit in self.sim._all_units():
            if (self._root(unit.nation) in enemies and getattr(unit, "soldiers", 0) > 0
                    and getattr(unit, "type", None) not in FIELD_TYPES_EXCLUDED and unit.location not in neutral):
                places[unit.location] = places.get(unit.location, 0) + int(unit.soldiers)
        if not places:
            return None, 0
        best = max(sorted(places), key=lambda p: (self.threat(p, enemies), -p))
        return best, self.threat(best, enemies)

    def field_units(self):
        """Our fighting units, never the player's own (unless the debug console's AIARMY is on)."""
        root = self._root(self.tag)
        sim = self.sim
        ai_army = getattr(sim, "ai_commands_player_army", False)
        # Only the nation's own units: Brazil doesn't move Rio Grande do Sul's.
        return [u for u in sim._all_units()
                if u.nation == self.tag and getattr(u, "soldiers", 0) > 0
                and getattr(u, "type", None) not in FIELD_TYPES_EXCLUDED
                and not getattr(u, "naval_guard", None)          # a naval HQ's guard holds its post
                and (ai_army or not sim.player_commands(u))]

    def hungry(self, unit):
        combat = getattr(self.sim, "combat", None)
        return combat.hungry(unit) if combat is not None else False

    def busy(self, unit):
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        if combat is not None and (combat.in_battle(unit.id) or unit.id in combat.retreating):
            return True
        if getattr(unit, "status", None) == BROKEN_STATUS:
            return True
        if getattr(sim, "sea_move_of", None) and sim.sea_move_of(unit.id) is not None:
            return True                                   # going by sea (troopMoves)
        return any(e and e[0] == unit.id for e in sim.mobilization_queue)

    def ready(self, unit):
        return (getattr(unit, "organization", 100) >= READY_ORGANIZATION
                and getattr(unit, "morale", 100) >= READY_MORALE)

    def destination(self, unit):
        idx = self.sim._find_movement_index(unit.id)
        return self.sim.moviment_list[idx][-1] if idx is not None else None

    def enemy_strength(self, war):
        """What we know of the enemy: units we have spotted, plus a guess for the rest."""
        root = self._root(self.tag)
        _, theirs = war.sides_of(root)
        enemies = {self._root(t) for t in theirs}
        ours = self.field_units()
        seen = set()
        for unit in ours:
            seen.update(getattr(unit, "units_spoted", []))
        total = 0
        for unit in self.sim._all_units():
            if self._root(unit.nation) not in enemies or getattr(unit, "soldiers", 0) <= 0:
                continue
            if getattr(unit, "type", None) in FIELD_TYPES_EXCLUDED:
                continue
            total += int(unit.soldiers) if unit.id in seen else int(unit.soldiers * 0.8)
        return total

    # --- The plan -----------------------------------------------------------------------------

    def defense(self, province_id, enemies):
        """Enemy soldiers standing in a province (supply columns don't fight); hungry ones count
        for less, the way our commanders see them."""
        return sum(int(int(u.soldiers) * (HUNGRY_SHARE if self.hungry(u) else 1))
                   for u in self.sim.get_unit_by_location(province_id)
                   if self._root(u.nation) in enemies and getattr(u, "soldiers", 0) > 0
                   and getattr(u, "type", None) != 4)

    def distances(self, start, safe=False):
        """Hops from start to every land province (cached for one plan). safe: only through
        land our side holds, the way units gather without marching into the enemy."""
        cache = self._dist_cache
        key = (start, safe)
        if key not in cache:
            seen = {start: 0}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for near in self._neighbours(current):
                    if near in seen or (safe and self._controller(near) not in self._friends):
                        continue
                    seen[near] = seen[current] + 1
                    queue.append(near)
            cache[key] = seen
        return cache[key]

    def hops(self, a, b, safe=False):
        if a is None or b is None:
            return 999
        return self.distances(a, safe).get(b, 999)

    def power(self, unit):
        """The men a unit can fight with: without ammunition it counts for little."""
        factor = 1 if int(getattr(unit, "ammo", 1) or 0) > 0 else NO_AMMO_SHARE
        if self.hungry(unit):
            factor *= HUNGRY_SHARE
        return int(int(unit.soldiers) * factor)

    def threat(self, province_id, enemies):
        """Enemy soldiers who would fight for a province: those in it and next to it."""
        return self.defense(province_id, enemies) + sum(self.defense(n, enemies) for n in self._neighbours(province_id))

    def main_body(self, units):
        """The province where most of our field army stands within MERGE_HOPS of each other."""
        places = sorted({u.location for u in units if u.location is not None})
        if not places:
            return None
        def weight(place):
            near = self.distances(place, safe=True)
            return sum(int(u.soldiers) for u in units if near.get(u.location, 999) <= MERGE_HOPS)
        return max(places, key=lambda p: (weight(p), p == self._main, -p))

    def friendly_major(self, war):
        diplomacy = getattr(self.sim, "diplomacy", None)
        if diplomacy is None:
            return None
        entry = diplomacy.aid_backer(war, self.tag)
        return self._root(entry["major"]) if entry is not None else None

    def friendly_border(self, major):
        """Land provinces (not the major's) that touch the major's land."""
        if major is None:
            return set()
        border = set()
        for province in self.sim.game_map.provinceObjects:
            if province.iswater or self._controller(province.province_id) == major:
                continue
            if any(self._controller(n) == major for n in self._neighbours(province.province_id)):
                border.add(province.province_id)
        return border

    def goal(self, war, objective, main, strength, enemies):
        """(strategy, goal province), in this order: the enemy capital when we are strong enough
        for it; their main army when we can beat it; a border with the major backing us while
        we have none; and otherwise a push toward their capital, a province at a time."""
        root = self._root(self.tag)
        if objective is not None and strength >= CAPITAL_RATIO * self.threat(objective, enemies):
            return "capital", objective
        army, threat = self.enemy_army(enemies)
        if (army is not None and threat >= ARMY_SHARE * max(1, self.enemy_strength(war))
                and strength >= LOCAL_ATTACK_RATIO * threat):
            return "army", army
        border = self.friendly_border(self.friendly_major(war))
        if border and not any(self._controller(p) == root for p in border):
            theirs = [p for p in border if self._controller(p) in enemies]
            if theirs:
                return "border", min(theirs, key=lambda p: (self.hops(main, p), p))
        return "push", objective

    def pick_target(self, war, objective, strength, main=None):
        """(staging, target, defense): the enemy province to take next, and ours beside it.
        objective None: the takeable province nearest the main body."""
        root = self._root(self.tag)
        ours, theirs = war.sides_of(root)
        enemies = {self._root(t) for t in theirs}
        self._friends = {self._root(t) for t in ours} | {root}
        held = {p.province_id for p in self.sim.game_map.provinceObjects
                if not p.iswater and self._controller(p.province_id) == root}
        frontier = set()
        for province_id in held:
            for near in self._neighbours(province_id):
                if self._controller(near) in enemies:
                    frontier.add(near)
        if not frontier:
            return None, None, 0
        if main is None:
            main = max(self._places(), key=lambda kv: (kv[1], -kv[0]))[0] if self._places() else None
        def order(t):
            toward = self.hops(t, objective) if objective is not None else 0
            return (t != self._target, toward, self.hops(main, t), t)
        for target in sorted(frontier, key=order):
            defense = self.threat(target, enemies)
            if defense * LOCAL_ATTACK_RATIO > strength:
                continue
            beside = [p for p in self._neighbours(target) if p in held]
            staging = min(beside, key=lambda p: (self.hops(main, p, safe=True), p))
            if self.hops(main, staging, safe=True) >= 999 and main in held:
                continue                    # the army can't get there without going through them
            return staging, target, defense
        return None, None, 0

    def _places(self):
        here = {}
        for unit in self.field_units():
            here[unit.location] = here.get(unit.location, 0) + int(unit.soldiers)
        return list(here.items())

    def _order(self, unit, want, avoid_enemy=False):
        if unit.location == want or self.destination(unit) == want:
            return False
        heeded = getattr(self.sim, "ai_order_heeded", None)      # commanderSchemes: commanders may stall
        if heeded is not None and not heeded(unit, want):
            return False
        return bool(self.sim.pathing(unit.id, want, avoid_enemy=avoid_enemy))

    def raid_target(self, unit, enemies, claimed, reach, border):
        """The enemy province near the unit it can take alone: friendly border and empty first."""
        near = self.distances(unit.location)
        options = []
        for province_id, hops in near.items():
            if hops == 0 or hops > reach or province_id in claimed:
                continue
            if self._controller(province_id) not in enemies:
                continue
            threat = self.threat(province_id, enemies)
            if threat * LOCAL_ATTACK_RATIO > self.power(unit):
                continue
            options.append((province_id not in border, threat > 0, hops, province_id))
        return min(options)[-1] if options else None

    def run(self):
        self._dist_cache = {}
        war = self.war()
        if war is None:
            self.plan = {}
            return self.plan
        objective, target_tag = self.objective(war)
        if objective is None:
            self.plan = {"war": war.id, "mode": "no objective"}
            return self.plan
        root = self._root(self.tag)
        ours, theirs = war.sides_of(root)
        enemies = {self._root(t) for t in theirs}
        self._friends = {self._root(t) for t in ours} | {root}
        units = self.field_units()
        # Units on neutral land (fallen back over a border) come home first.
        incursions = getattr(self.sim, "incursions", None)
        abroad = [u for u in units if incursions is not None and incursions.host_of(u) is not None]
        units = [u for u in units if u not in abroad]
        homecoming = self._come_home(abroad)
        if not units:
            self.plan = {"war": war.id, "mode": "no army", "objective": objective, "homecoming": homecoming}
            return self.plan
        main = self.main_body(units)
        self._main = main
        members = [u for u in units if self.hops(main, u.location, safe=True) <= MERGE_HOPS]
        garrisons = [u for u in units if u not in members]
        strength = sum(self.power(u) for u in members)
        strategy, goal = self.goal(war, objective, main, strength, enemies)
        staging, target, defense = self.pick_target(war, goal, strength, main)
        holding = staging is None
        if holding:
            staging = main if self._controller(main) == root else self._nearest_held(main)
        self._target = target
        if staging is None:
            self.plan = {"war": war.id, "mode": "no road", "objective": objective}
            return self.plan

        # The main body keeps what the fight needs; the rest go out as detachments.
        need = MAIN_MARGIN * LOCAL_ATTACK_RATIO * defense
        if strategy == "capital":
            need = max(need, CAPITAL_RATIO * self.threat(objective, enemies))
        body, kept = [], 0
        for unit in sorted(members, key=lambda u: (self.hops(staging, u.location, safe=True), -self.power(u), str(u.id))):
            if kept < need or not body or holding:
                body.append(unit)
                kept += self.power(unit)
        detachments = [u for u in members if u not in body]

        gathered = [u for u in body if self.hops(staging, u.location, safe=True) <= GATHER_HOPS]
        gathered_strength = sum(self.power(u) for u in gathered)
        ready = [u for u in gathered if u.location == staging and self.ready(u) and not self.busy(u)
                 and not (target is not None and getattr(u, "type", None) == ARTILLERY)]   # guns shell from staging
        today = getattr(self.sim, "tick_count", 0) // 24
        if staging != self._staging:
            self._staging, self.gathering_since = staging, today
        ready_strength = sum(self.power(u) for u in ready)
        waited = today - (self.gathering_since or today) >= PATIENCE_DAYS
        strong_enough = ready_strength >= LOCAL_ATTACK_RATIO * defense
        enough = strong_enough and (gathered_strength >= GATHER_SHARE * kept or waited)
        advancing = target is not None and enough and bool(ready)
        mode = "advance" if advancing else ("defend" if holding else "consolidate")

        orders = []
        bombarding = []
        combat = getattr(self.sim, "combat", None)
        for unit in body:
            if self.busy(unit):
                continue
            if (target is not None and combat is not None and unit.location == staging
                    and getattr(unit, "type", None) == ARTILLERY and int(getattr(unit, "ammo", 0) or 0) > 0):
                # Guns at staging soften the target up, and keep firing while the rest go in.
                if combat.bombardments.get(unit.id) != target and combat.order_bombard(unit.id, target)[0]:
                    bombarding.append((unit.id, target))
                if combat.bombardments.get(unit.id) == target:
                    continue
            if advancing and unit in ready:
                want, avoid = target, False     # everyone rested at staging goes forward
            elif unit.location == staging:
                continue                        # waits (and rests) for the rest of the army
            else:
                want, avoid = staging, True     # the rest gather
            if self._order(unit, want, avoid):
                orders.append((unit.id, want))

        # Stuck with nothing the main body can take: quiet garrisons join it, to grow strong enough.
        if holding:
            for unit in garrisons:
                if (not self.busy(unit) and self.threat(unit.location, enemies) == 0
                        and self.hops(staging, unit.location, safe=True) < 999 and self._order(unit, staging, True)):
                    orders.append((unit.id, staging))

        # Detachments and garrisons take what they can alone.
        border = self.friendly_border(self.friendly_major(war))
        claimed = {target} if target is not None else set()
        raids = []
        for unit in sorted(detachments + garrisons, key=lambda u: (-int(u.soldiers), str(u.id))):
            if self.busy(unit):
                continue
            going = self.destination(unit)
            if going is not None and self._controller(going) in enemies and going not in claimed:
                claimed.add(going)              # already on its way to take one
                continue
            if not self.ready(unit):
                continue
            reach = RAID_HOPS if unit in detachments else GARRISON_RAID_HOPS
            want = self.raid_target(unit, enemies, claimed, reach, border)
            if want is None:
                continue                        # holds where it is
            claimed.add(want)
            if self._order(unit, want):
                raids.append((unit.id, want))

        self.plan = {"war": war.id, "mode": mode, "strategy": strategy, "goal": goal,
                     "objective": objective, "target": target_tag, "main": main,
                     "staging": staging, "next": target, "defense": defense, "strength": strength,
                     "gathered": gathered_strength, "enemy": self.enemy_strength(war),
                     "orders": orders, "raids": raids, "bombard": bombarding,
                     "garrisons": [u.id for u in garrisons], "detachments": [u.id for u in detachments],
                     "homecoming": homecoming}
        if orders or raids:
            self.sim.debug_note("act", self.tag, f"[war AI] {self.tag} {strategy}/{mode}: staging {staging}, "
                                                 f"next {target}, goal {goal}; {len(orders)} orders, {len(raids)} raids.")
        return self.plan

    def _come_home(self, abroad):
        """Order units on neutral land back to the nearest province our side holds."""
        orders = []
        for unit in abroad:
            if self.busy(unit):
                continue
            near = self.distances(unit.location)
            homes = [p for p, _ in sorted(near.items(), key=lambda kv: (kv[1], self._controller(kv[0]) != self._root(self.tag), kv[0]))
                     if self._controller(p) in self._friends]
            if not homes:
                continue
            if self.destination(unit) in homes:
                continue
            for want in homes[:3]:
                if self._order(unit, want, avoid_enemy=True) or self._order(unit, want):
                    orders.append((unit.id, want))
                    break
        return orders

    def _nearest_held(self, start):
        root = self._root(self.tag)
        near = self.distances(start) if start is not None else {}
        held = [p for p, _ in sorted(near.items(), key=lambda kv: (kv[1], kv[0])) if self._controller(p) == root]
        return held[0] if held else None
