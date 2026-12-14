"""Shore bombardment: a task force on the bombard mission shells a land province from the water
beside it. Mixed into navy.NavyManager.

* The order (order_bombard) names the province and a stance. It puts the task force on the
  bombard mission if it wasn't (its ships must all carry guns). A bombard task force takes the
  order from a plain right click on an enemy shore too (wants_bombard). It sails to the water
  beside it that is deep enough (the nearest), then shells it every daylight hour while it has
  shells and there is an enemy there: enemy units, or enemy land with buildings standing.
* Out of shells, or with a ship badly hit, it stops and sails for its nearest home port. How
  soon is its commander's: by personality (BREAK_OFF) a cautious one keeps shells back for a
  fight and turns away with less damage; an opportunist also leaves when the shore hits back.
* Aim: each ship's fire control (shipDesign.FIRE_CONTROL), its lookouts, its systems and its
  captain's skill.
* On enemy land the shells hit its buildings too (each hour one of them in reach).
* Range (shipDesign.GUNS) decides the fight. Standing off (STAND_OFF), the task force lies at
  STAND_OFF_SHARE of its longest gun's range: only the guns that reach fire, and not well, but
  shore guns with less range can't answer. Closing in (CLOSE_IN_YARDS) every gun fires, better,
  and reaches further inland, but the field guns and forts there fire back.
* How deep inland a gun's shells fall (its range less the stand-off) sets the share of the
  province it covers (SHELL_DEPTH): coastal buildings (ports, forts, shipyards) are always in
  reach of a gun that fires; units and the buildings inland only for that share.
* Damage on land uses the army's shelling (combat.CombatManager._shell_unit): a gun's power is
  that of a field gun (FIELD_GUN_POWER for a 3 in. shell) grown with the weight of its shell.
* Shore guns fire back at a task force within their range: enemy artillery units (field guns,
  FIELD_GUN_RANGE) and forts (FORT_GUNS_PER_LEVEL 6 in. guns a level). A hit does the damage
  of its shell, a quarter when the belt stops it. A ship with no hull left sinks; a force with
  a ship under WITHDRAW_HULL stops shelling.
* Shells (Ship.batteries' "shells") are spent at SHELLS_PER_ROF_HOUR x rounds a minute an hour
  of firing, and refilled in own ports.
"""
import random

import shipDesign as design

STAND_OFF, CLOSE_IN = "stand_off", "close_in"
BOMBARD_STANCES = {STAND_OFF: "Standing off", CLOSE_IN: "Closing in"}
CLOSE_IN_YARDS = 3000
STAND_OFF_SHARE = 0.85          # of the longest gun's range
SHELL_DEPTH = 10000             # yards inland that cover all of a province
SHELLS_PER_ROF_HOUR = 1         # shells a gun fires in an hour of bombardment, per round a minute
FIELD_GUN_POWER = 10            # a field gun's shelling power (Canet 75 mm)...
FIELD_GUN_SHELL = 14            # ...for a shell of this many pounds
FIELD_GUN_CALIBRE = 3.0
FIELD_GUN_RANGE = 6500
FORT_GUN_CALIBRE = 6.0
FORT_GUN_RANGE = 10000
FORT_GUNS_PER_LEVEL = 4
SHORE_HIT_CHANCE = 0.04         # a shore gun's hits an hour at point blank (less with range)
WITHDRAW_HULL = 40
# The commander's personality: (share of the shells it keeps back, lowest hull it fights on with).
BREAK_OFF = {1: (0.0, 25), 2: (0.3, 60), 3: (0.1, WITHDRAW_HULL), 4: (0.2, 50)}
OPPORTUNIST_HITS = 3            # an opportunist leaves once the shore has hit it this often in a day
SHELL_REFILL_PER_DAY = 0.25     # of a full load, a day in an own port
COASTAL_BUILDINGS = (1, 2, 9)   # port, shipyard, fort: on the water's edge
FORT = 9
AT_SEA = 1                      # navy.AT_SEA (navy imports this module)


def land_power(calibre):
    """How hard one gun's hour of shells hits land, against a field gun's."""
    spec = design.gun(calibre)
    if spec is None:
        return 0.0
    return FIELD_GUN_POWER * (spec["shell"] / FIELD_GUN_SHELL) ** 0.7


class BombardMixin:

    # --- Orders --------------------------------------------------------------------------

    def _bombard_enemies(self, tf, province_id):
        return [u for u in self.sim.get_unit_by_location(province_id)
                if getattr(u, "soldiers", 0) > 0 and self.sim.at_war(tf.nation, u.nation)]

    def _enemy_land(self, tf, province_id):
        province = self._province_object(province_id)
        return province is not None and self.sim.at_war(tf.nation, getattr(province, "controller", None))

    def _enemy_buildings(self, tf, province_id):
        """The buildings standing on enemy land there: what the shells can wreck."""
        if not self._enemy_land(tf, province_id):
            return []
        province = self._province_object(province_id)
        return [b for b in getattr(province, "buildings", []) if getattr(b, "health", 0) > 0]

    def _bombard_worth(self, tf, province_id):
        return bool(self._bombard_enemies(tf, province_id) or self._enemy_buildings(tf, province_id))

    def wants_bombard(self, tf, province_id):
        """A plain right click on this province with the task force selected means 'shell it':
        a bombard task force, a land province, an enemy there."""
        return (tf is not None and tf.mission == "bombard" and not self.is_water(province_id)
                and self._province(province_id) is not None and self._bombard_worth(tf, province_id))

    def has_shells(self, tf):
        return any(b["count"] and b.get("shells", 0) > 0 for s in self.tf_ships(tf) for b in s.batteries)

    def longest_range(self, tf):
        return max((design.gun(b["calibre"])["range"] for s in self.tf_ships(tf) for b in s.batteries
                    if b["count"] and b.get("shells", 0) > 0 and design.gun(b["calibre"])), default=0)

    def bombard_yards(self, tf, stance=None):
        stance = stance or getattr(tf, "bombard_stance", STAND_OFF)
        if stance == CLOSE_IN:
            return CLOSE_IN_YARDS
        return max(CLOSE_IN_YARDS, int(self.longest_range(tf) * STAND_OFF_SHARE / 100) * 100)

    def bombard_spot(self, tf, province_id):
        """The water beside the province the task force can lie in to shell it (the nearest), or None."""
        draft = self.tf_draft(tf)
        spots = [w for w in sorted(self._neighbours(province_id)) if self.is_water(w) and self.depth_of(w) >= draft]
        if tf.location in spots:
            return tf.location
        best = None
        for spot in spots:
            route = self.path(tf, spot)
            if route is not None and (best is None or len(route) < best[0]):
                best = (len(route), spot)
        return best[1] if best else None

    def order_bombard(self, tf_id, province_id, stance=STAND_OFF):
        """Send a bombardment task force to shell a land province. Returns (ordered, message)."""
        tf = self.task_forces.get(str(tf_id))
        if tf is None:
            return False, "No such task force."
        if self.is_water(province_id) or self._province(province_id) is None:
            return False, "Ships shell land: pick a province on the shore."
        name = self.province_name(province_id)
        if not self._bombard_worth(tf, province_id):
            return False, f"There is no enemy at {name}."
        if not self.has_shells(tf):
            return False, f"{tf.name} has no shells left."
        spot = self.bombard_spot(tf, province_id)
        if spot is None:
            return False, f"{name} has no water beside it deep enough for {tf.name} (draft {self.tf_draft(tf):g} m)."
        changed = tf.mission != "bombard"
        if changed:
            ok, why = self.mission_check("bombard", self.tf_ships(tf))
            if not ok:
                return False, why
        if spot != tf.location and not self.order_move(tf.id, spot):
            return False, self.refusal or f"{tf.name} can't get to {self.province_name(spot)}."
        if changed:
            if getattr(self, "take_over", None):
                self.take_over(tf)                         # a cargo force leaves the planner
            tf.mission = "bombard"
        tf.bombard_target, tf.bombard_from, tf.bombard_stance = province_id, spot, stance
        tf.bombard_today = [0, 0, 0, 0, 0]
        verb = "shells" if spot == tf.location else f"sails for {self.province_name(spot)} to shell"
        text = (f"{tf.name} {verb} {name}, {BOMBARD_STANCES[stance].lower()} "
                f"({self.bombard_yards(tf, stance):,} yards).")
        if changed:
            text = f"{tf.name} is now on shore bombardment. " + text
        self._tell(tf.nation, text)
        return True, text

    def stop_bombard(self, tf, why=None):
        target = getattr(tf, "bombard_target", None)
        if target is None:
            return
        self._bombard_report(tf)
        tf.bombard_target = tf.bombard_from = None
        if why:
            self._tell(tf.nation, f"{tf.name} stops shelling {self.province_name(target)}: {why}.", public=True)

    def bombard_retreat(self, tf, why):
        """Stop shelling and sail for the nearest home port (out of shells, or badly hit)."""
        target = getattr(tf, "bombard_target", None)
        where = self.province_name(target) if target is not None else self.province_name(tf.location)
        self.stop_bombard(tf)
        home = self.nearest_home_port(tf)
        if home is not None and self.order_move(tf.id, home):
            self._tell(tf.nation, f"{tf.name} stops shelling {where}: {why}. It sails home for "
                                  f"{self.province_name(home)}.", public=True)
        else:
            self._tell(tf.nation, f"{tf.name} stops shelling {where}: {why}, and has no way home.", public=True)

    # --- The shelling ------------------------------------------------------------------------

    def bombard_hour(self):
        from combat import light
        daylight = light(getattr(self.sim, "current_hour", 12))
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            target = getattr(tf, "bombard_target", None)
            if target is None:
                continue
            if tf.mission != "bombard":
                self.stop_bombard(tf)
                continue
            if tf.route:
                continue                                   # still sailing there
            if getattr(self, "in_battle", None) and self.in_battle(tf):
                continue                                   # fighting ships, not the shore
            if tf.location != tf.bombard_from or tf.status != AT_SEA:   # moved, or in port: not shelling
                self.stop_bombard(tf)
                continue
            enemies = self._bombard_enemies(tf, target)
            enemy_land = bool(self._enemy_buildings(tf, target))
            if not enemies and not enemy_land:
                self.stop_bombard(tf, "no enemy is left there")
                continue
            if daylight < 1:
                if getattr(self.sim, "current_hour", 0) == 19:
                    self._bombard_report(tf)
                continue
            why = self._break_off_reason(tf)
            if why:
                self.bombard_retreat(tf, why)
                continue
            self._fire_on_shore(tf, target, enemies, enemy_land)
            if tf.id in self.task_forces:
                self._shore_fire(tf, target)
            if tf.id not in self.task_forces:
                continue
            why = self._break_off_reason(tf)
            if why:
                self.bombard_retreat(tf, why)

    def tf_shells_share(self, tf):
        full = sum(b["count"] * b["rounds"] for s in self.tf_ships(tf) for b in s.batteries)
        left = sum(b.get("shells", 0) for s in self.tf_ships(tf) for b in s.batteries)
        return left / full if full else 0.0

    def _break_off_reason(self, tf):
        """Why the commander takes the force home now, or None: by their personality."""
        if not self.has_shells(tf):
            return "it has fired its last shells"
        person = self.sim.people_manager.get_person(self.commander_id(tf) or 0)
        personality = getattr(person, "Personality", 3) if person is not None else 3
        keep, lowest = BREAK_OFF.get(personality, BREAK_OFF[3])
        worst = min((s.hull for s in self.tf_ships(tf)), default=100)
        if worst < lowest:
            return f"a ship is badly hit (hull {worst:.0f})"
        if keep and self.tf_shells_share(tf) < keep:
            return f"its commander keeps the last {keep * 100:.0f}% of the shells for a fight"
        if personality == 4 and tf.bombard_today[2] >= OPPORTUNIST_HITS:
            return "the shore guns have its range"
        return None

    def _fire_on_shore(self, tf, target, enemies, enemy_land):
        yards = self.bombard_yards(tf)
        power = reach_power = 0.0
        for ship in self.tf_ships(tf):
            aim = self.ship_aim(ship)
            for b in ship.batteries:
                spec = design.gun(b["calibre"])
                if spec is None or not b["count"] or b.get("shells", 0) <= 0 or spec["range"] < yards:
                    continue
                per_gun = spec["rof"] * SHELLS_PER_ROF_HOUR
                rounds = min(b["shells"], b["count"] * per_gun)
                b["shells"] -= rounds
                tf.bombard_today[3] += int(rounds)
                guns = rounds / per_gun
                accuracy = 1 - 0.6 * yards / spec["range"]
                hit = land_power(b["calibre"]) * guns * accuracy * aim
                power += hit
                reach_power += hit * min(1.0, (spec["range"] - yards) / SHELL_DEPTH)
        if power <= 0:
            return
        reach = reach_power / power
        combat = getattr(self.sim, "combat", None)
        if enemy_land:
            tf.bombard_today[4] += self._shell_shore_building(target, power, reach)
        if not enemies or combat is None:
            return
        unit = random.choice(enemies)
        if random.random() > reach:
            return                                         # the shells fell short of it
        ours = {self._root(tf.nation)}
        spotted = unit.id in tf.units_spoted or any(
            unit.id in getattr(u, "units_spoted", []) for u in self.sim._all_units() if self._root(u.nation) in ours)
        need = 30 + min(50, int(self.commander_skill(tf)) // 2) if spotted else 15
        if random.randint(0, 100) >= need:
            return
        from combat import ARTILLERY_LETHALITY, BOMBARD_LETHALITY
        loss = power * random.uniform(0.5, 1.5) * ARTILLERY_LETHALITY * BOMBARD_LETHALITY \
            * combat._exposure_out_of_battle(unit)
        before = int(unit.soldiers)
        combat.bombard_today.setdefault(tf.id, [0, 0])
        combat._shell_unit(tf, unit, loss)
        combat.bombard_today.pop(tf.id, None)
        tf.bombard_today[0] += 1
        tf.bombard_today[1] += max(0, before - int(unit.soldiers))

    def captain_skill(self, ship):
        person = self.sim.people_manager.get_person(getattr(ship, "captain_id", 0) or 0)
        return int(getattr(person, "skill_navy", getattr(person, "skill_army", 0)) or 0) if person else 0

    def ship_aim(self, ship):
        """How well a ship lays its guns: fire control, lookouts, systems and the captain's skill."""
        return (design.fire_control_accuracy(getattr(ship, "fire_control", 1)) * (0.8 + 0.1 * ship.spotEquipment)
                * max(0.2, ship.systems / 100) * (0.8 + self.captain_skill(ship) / 250))

    def _shell_shore_building(self, province_id, power, reach):
        from combat import BUILDING_DAMAGE
        province = self._province_object(province_id)
        """One building standing there takes the hour's shells, if they reach it. Returns the
        damage done."""
        buildings = [b for b in getattr(province, "buildings", []) if getattr(b, "health", 0) > 0]
        if not buildings:
            return 0
        building = random.choice(buildings)
        if building.building_type not in COASTAL_BUILDINGS and random.random() > reach:
            return 0                                       # inland, out of reach
        before = building.health
        building.health = max(0, round(building.health - power * BUILDING_DAMAGE * random.uniform(0.5, 1.5), 1))
        building.repair_wait = None
        combat = getattr(self.sim, "combat", None)
        if combat is not None:
            combat.damaged.add(province_id)
        return before - building.health

    def shore_guns(self, tf, province_id):
        """[(calibre, guns, range)] the shore can fire at the task force with."""
        guns = []
        combat = getattr(self.sim, "combat", None)
        field = 0
        if combat is not None:
            for unit in self._bombard_enemies(tf, province_id):
                field += combat.guns(unit, self.sim.equipment_types)
        if field:
            guns.append((FIELD_GUN_CALIBRE, field, FIELD_GUN_RANGE))
        province = self._province_object(province_id)
        if province is not None and self._enemy_land(tf, province_id):
            forts = sum(int(getattr(b, "building_level", 1)) for b in province.buildings
                        if b.building_type == FORT and getattr(b, "health", 100) > 0)
            if forts:
                guns.append((FORT_GUN_CALIBRE, forts * FORT_GUNS_PER_LEVEL, FORT_GUN_RANGE))
        return guns

    def _shore_fire(self, tf, province_id):
        yards = self.bombard_yards(tf)
        for calibre, count, reach in self.shore_guns(tf, province_id):
            if reach < yards:
                continue                                   # out of their range
            chance = SHORE_HIT_CHANCE * (1 - 0.6 * yards / reach)
            hits = sum(1 for _ in range(count) if random.random() < chance)
            for _ in range(hits):
                ships = self.tf_ships(tf)
                if not ships:
                    return
                self.hit_ship(random.choice(ships), calibre, yards, f"shore guns at {self.province_name(province_id)}")
                if tf.id in self.task_forces:
                    tf.bombard_today[2] += 1

    # --- Damage ----------------------------------------------------------------------------------

    def hit_ship(self, ship, calibre, yards, by):
        """A shell of this calibre hits the ship: full damage if it pierces the belt, a quarter if not."""
        damage = design.shell_damage(calibre, ship.displacement)
        if design.penetration(calibre, yards) < getattr(ship, "belt", 0):
            damage *= 0.25
        ship.hull = max(0, round(ship.hull - damage, 1))
        ship.systems = max(0, round(ship.systems - damage / 2, 1))
        if ship.hull <= 0:
            self.sink(ship, by)

    def sink(self, ship, by):
        tf = self.tf_of(ship)
        if hasattr(self, "on_sunk"):
            self.on_sunk(ship, by)                     # navalCombat: the battle's record, the survivors
        if tf is not None:
            tf.ship_ids = [i for i in tf.ship_ids if i != ship.id]
            if not tf.ship_ids:
                battle = self.battle_of(tf) if hasattr(self, "battle_of") else None
                if battle is not None:
                    self._end_for(battle, tf)
                self.task_forces.pop(tf.id, None)
        people = getattr(self.sim, "people_manager", None)
        for person_id in [ship.captain_id] + list(ship.officers):
            person = people.get_person(person_id) if people is not None and person_id else None
            if person is not None and getattr(person, "Unit", None) == f"ship:{ship.id}":
                person.Unit = None
        self.ships.pop(ship.id, None)
        self._tell(ship.nation, f"The {ship.name} is sunk by {by} off {self.province_name(ship.location)}.", public=True)

    def _bombard_report(self, tf):
        today = (list(getattr(tf, "bombard_today", None) or []) + [0] * 5)[:5]
        target = getattr(tf, "bombard_target", None)
        if target is not None and (today[3] or today[2]):
            text = (f"{tf.name} shelled {self.province_name(target)} today: {today[3]} shells, {today[0]} hits on troops, "
                    f"about {today[1]} casualties")
            if today[4]:
                text += f", {today[4]:.0f} points of damage to buildings"
            text += f"; shore guns hit us {today[2]} times." if today[2] else "."
            self._tell(tf.nation, text)
        tf.bombard_today = [0, 0, 0, 0, 0]

    def refill_shells(self, ship):
        for b in ship.batteries:
            full = b["count"] * b["rounds"]
            b["shells"] = min(full, b.get("shells", 0) + max(1, int(full * SHELL_REFILL_PER_DAY)))
