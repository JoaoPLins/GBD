"""War AI: how a nation the player doesn't command moves its army to win a war.

Once a day (ArmyAI.daily_decisions) a nation at war makes a plan:

1. Objective: the enemy's capital (a rebel nation's is its Main HQ, wherever it stands).
   With no capital left (the HQ destroyed), the nearest enemy-held province, or else the
   biggest enemy unit.
2. Target: of the enemy provinces that touch land we hold, the one nearest the objective
   that our army can take (LOCAL_ATTACK_RATIO men for every defender there). A capital held
   in strength is bypassed: the army takes the ground around it first. Staging is our
   province next to the target; that is where the army gathers. When no province can be
   taken, the army holds at the province on the road to the objective (defend).
3. Consolidate: field units far from staging march to it, keeping out of enemy-held land.
   Units already at staging wait for the rest, and rest if worn out (organization, morale).
4. Advance: once most of the field army stands at staging (or after a week of waiting), and
   the rested units there have LOCAL_ATTACK_RATIO men for each defender, they march into
   the target. The front moves province by province, so the army never loses touch with
   land it holds (and its supply).
5. Defend: when no province can be taken the army holds at staging instead of attacking.

Guards (militia), HQs and supply columns stay put. Units in battle, retreating, broken or
mobilizing are left alone, and a unit already marching where the plan wants is not ordered
again (that would restart its mobilization). The player's own army is never moved unless
the debug console's AIARMY is on.
"""
from collections import deque

FIELD_TYPES_EXCLUDED = (4, 5, 6)    # supply columns, HQs, militia guards
GATHER_SHARE = 0.7                  # share of the field army at staging before it advances
GATHER_HOPS = 1                     # a unit this close to staging counts as gathered
READY_ORGANIZATION = 50
READY_MORALE = 35
LOCAL_ATTACK_RATIO = 1.3            # attack a province only with this many men for each defender
PATIENCE_DAYS = 7                   # after this long gathering, go with what is ready if it is enough
BROKEN_STATUS = 8


class WarPlanner:
    def __init__(self, simulation, tag):
        self.sim = simulation
        self.tag = tag
        self.plan = {}                  # last plan, for the debug console and tests
        self.gathering_since = None     # day the army started waiting at this staging
        self._staging = None
        self._target = None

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
        """The enemy capital we march on: the leader of the other side's."""
        diplomacy = getattr(self.sim, "diplomacy", None)
        _, theirs = war.sides_of(self._root(self.tag))
        for tag in theirs:
            capital = diplomacy.capital(tag) if diplomacy is not None else None
            if capital is not None:
                return capital.province_id, tag
        # No capital left: the nearest province they hold, or their biggest unit.
        enemies = {self._root(t) for t in theirs}
        main = self.sim.main_hq_for(self.tag)
        start = main.location if main is not None else None
        held = [p.province_id for p in self.sim.game_map.provinceObjects
                if not p.iswater and self._controller(p.province_id) in enemies]
        if held and start is not None:
            distance = {pid: len(self.hop_path(start, pid)) or 999 for pid in held}
            nearest = min(held, key=lambda pid: (distance[pid], pid))
            return nearest, self._controller(nearest)
        units = [u for u in self.sim._all_units() if self._root(u.nation) in enemies and getattr(u, "soldiers", 0) > 0]
        if units:
            biggest = max(units, key=lambda u: (u.soldiers, str(u.id)))
            return biggest.location, self._root(biggest.nation)
        return None, None

    def field_units(self):
        root = self._root(self.tag)
        return [u for u in self.sim._all_units()
                if self._root(u.nation) == root and getattr(u, "soldiers", 0) > 0
                and getattr(u, "type", None) not in FIELD_TYPES_EXCLUDED]

    def busy(self, unit):
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        if combat is not None and (combat.in_battle(unit.id) or unit.id in combat.retreating):
            return True
        if getattr(unit, "status", None) == BROKEN_STATUS:
            return True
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

    def staging(self, war, objective):
        """The province we hold nearest the objective along the road to it, and the road on."""
        root = self._root(self.tag)
        held = [p for p in self.sim.game_map.provinceObjects
                if not p.iswater and self._controller(p.province_id) == root]
        if not held:
            return None, []
        main = self.sim.main_hq_for(self.tag)
        start = main.location if main is not None else held[0].province_id
        if self._controller(start) != root:
            start = held[0].province_id
        road = self.hop_path(start, objective)
        if not road:
            return None, []
        staging, onward = road[0], road[1:]
        for i, province_id in enumerate(road):
            if self._controller(province_id) == root:
                staging, onward = province_id, road[i + 1:]
            else:
                break
        return staging, onward

    def defense(self, province_id, enemies):
        """Enemy soldiers standing in a province (supply columns don't fight)."""
        return sum(int(u.soldiers) for u in self.sim.get_unit_by_location(province_id)
                   if self._root(u.nation) in enemies and getattr(u, "soldiers", 0) > 0
                   and getattr(u, "type", None) != 4)

    def pick_target(self, war, objective, strength):
        """(staging, target, defense): the enemy province to take next, and ours beside it."""
        root = self._root(self.tag)
        _, theirs = war.sides_of(root)
        enemies = {self._root(t) for t in theirs}
        held = {p.province_id for p in self.sim.game_map.provinceObjects
                if not p.iswater and self._controller(p.province_id) == root}
        frontier = set()
        for province_id in held:
            for near in self._neighbours(province_id):
                if self._controller(near) in enemies:
                    frontier.add(near)
        if not frontier:
            return None, None, 0
        distance = {t: (len(self.hop_path(t, objective)) or 999) for t in frontier}
        here = {}
        for unit in self.field_units():
            here[unit.location] = here.get(unit.location, 0) + int(unit.soldiers)
        for target in sorted(frontier, key=lambda t: (t != self._target, distance[t], t)):
            defense = self.defense(target, enemies)
            if defense * LOCAL_ATTACK_RATIO > strength:
                continue
            beside = [p for p in self._neighbours(target) if p in held]
            staging = max(beside, key=lambda p: (here.get(p, 0), -p))
            return staging, target, defense
        return None, None, 0

    def run(self):
        war = self.war()
        if war is None:
            self.plan = {}
            return self.plan
        objective, target_tag = self.objective(war)
        if objective is None:
            self.plan = {"war": war.id, "mode": "no objective"}
            return self.plan
        units = self.field_units()
        strength = sum(int(u.soldiers) for u in units)
        staging, target, defense = self.pick_target(war, objective, strength)
        holding = staging is None
        if holding:
            staging, onward = self.staging(war, objective)
            target = None
        self._target = target
        if staging is None or not units:
            self.plan = {"war": war.id, "mode": "no road", "objective": objective}
            return self.plan

        gathered = [u for u in units if len(self.hop_path(u.location, staging)) - 1 <= GATHER_HOPS]
        gathered_strength = sum(int(u.soldiers) for u in gathered)
        enemy = self.enemy_strength(war)
        ready = [u for u in gathered if u.location == staging and self.ready(u) and not self.busy(u)]
        next_step = target
        today = getattr(self.sim, "tick_count", 0) // 24
        if staging != self._staging:
            self._staging, self.gathering_since = staging, today
        ready_strength = sum(int(u.soldiers) for u in ready)
        waited = today - (self.gathering_since or today) >= PATIENCE_DAYS
        strong_enough = ready_strength >= LOCAL_ATTACK_RATIO * defense
        enough = strong_enough and (gathered_strength >= GATHER_SHARE * strength or waited)
        advancing = next_step is not None and enough and bool(ready)
        mode = "advance" if advancing else ("defend" if holding else "consolidate")
        orders = []
        for unit in units:
            if self.busy(unit):
                continue
            if advancing and unit in ready:
                want = next_step            # everyone rested at staging goes forward
            elif unit.location == staging:
                continue                    # waits (and rests) for the rest of the army
            else:
                want = staging              # the rest gather
            if unit.location == want or self.destination(unit) == want:
                continue
            path = self.sim.pathing(unit.id, want, avoid_enemy=(want == staging))
            if path:
                orders.append((unit.id, want))
        self.plan = {"war": war.id, "mode": mode, "objective": objective, "target": target_tag,
                     "staging": staging, "next": next_step, "defense": defense, "strength": strength,
                     "gathered": gathered_strength, "enemy": enemy, "orders": orders}
        if orders:
            self.sim.debug_note("act", self.tag, f"[war AI] {self.tag} {mode}: staging {staging}, next {next_step}, "
                                                 f"objective {objective} ({target_tag}); {len(orders)} orders.")
        return self.plan
