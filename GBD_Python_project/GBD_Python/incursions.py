"""Incursions: troops of a nation at war on the land of a nation that isn't in that war.

Units that fall back over a border (or march through) and are still on neutral land after
INCURSION_GRACE_DAYS make the host decide, once per incursion:

* Intern them: the troops lay down their arms. The men and officers are held by the host
  until the war ends (in the War window's Prisoners tab), the weapons stay in the province.
* Drive them out: a border clash. The host and the intruder fight wherever they meet on the
  host's land (Simulation.at_war), but no province changes hands. The host's AI sends its
  units close by; the clash ends once no intruder is left on its land.

Either way the incursion adds INCURSION_PRESSURE to the host's pressure to go into the war
(Diplomacy.pressure), fading by half every month.

The host's AI drives them out when it has ATTACK_RATIO men for every intruder close by and
doesn't back the intruder's side; otherwise it interns them. When the host is the player's
nation the player decides, through an event.
"""
from collections import defaultdict

from events import Event, EventOption
from savegame import Saveable

INCURSION_GRACE_DAYS = 1      # a unit passing through gets this long before the host acts
INCURSION_PRESSURE = 10       # added to the host's pressure to intervene, per incursion
PRESSURE_KEPT = 0.5           # share of that pressure left after a month
ATTACK_RATIO = 1.5            # host men for every intruder before its AI drives them out
ATTACK_HOPS = 2               # the host's AI sends its units this close to clear an incursion
CLASH_DAYS = 30               # a border clash ends after this long even if intruders are left
NON_COMBAT = (4, 5)           # supply columns and HQs don't fight a clash


class IncursionManager(Saveable):
    SAVE_KIND = "incursions"

    def save_key(self):
        return "incursions"

    def __init__(self, simulation):
        self.sim = simulation
        self.seen = {}                  # unit id -> day it was first seen on neutral land
        self.decided = {}               # unit id -> (host, choice) already made for it
        self.clashes = {}               # (host root, intruder root) -> day the clash began
        self.pressure = defaultdict(float)   # host root -> pressure added by incursions
        self.interned = []              # {"host", "origin", "men", "people", "war", "unit"}
        self.history = []               # (date, host, intruder, province, choice)

    # --- Who is where ---------------------------------------------------------------------

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    def _today(self):
        return getattr(self.sim, "tick_count", 0) // 24

    def _date(self):
        sim = self.sim
        return f"{sim.current_day} {sim.current_month}/{sim.current_year}"

    def _war_of(self, tag):
        root = self._root(tag)
        return next((w for w in self.sim.wars if w.active and w.sides_of(root) is not None), None)

    def clashing(self, a, b):
        """Are the two nations fighting a border clash?"""
        a, b = self._root(a), self._root(b)
        return (a, b) in self.clashes or (b, a) in self.clashes

    def _allied(self, a, b):
        for war in self.sim.wars:
            if not war.active:
                continue
            sides = war.sides_of(a)
            if sides is not None and b in {self._root(t) for t in sides[0]}:
                return True
        return False

    def host_of(self, unit):
        """The neutral nation whose land the unit stands on, or None."""
        province = self.sim.game_map.get_province_object_by_id(getattr(unit, "location", None))
        if province is None or getattr(province, "iswater", 0):
            return None
        host, root = self._root(getattr(province, "controller", None)), self._root(unit.nation)
        if not host or host == root or self._war_of(root) is None:
            return None
        if self._at_real_war(host, root) or self._allied(host, root):
            return None
        return host

    def _at_real_war(self, a, b):
        for war in self.sim.wars:
            if war.active:
                sides = war.sides_of(a)
                if sides is not None and b in {self._root(t) for t in sides[1]}:
                    return True
        return False

    def intruders(self):
        """{(host, intruder, province): [units]} of troops on neutral land."""
        found = defaultdict(list)
        for unit in self.sim._all_units():
            if getattr(unit, "soldiers", 0) <= 0:
                continue
            host = self.host_of(unit)
            if host is not None:
                found[(host, self._root(unit.nation), unit.location)].append(unit)
        return found

    def strength_near(self, host, province_id, hops=1):
        """Men of the host's that could fight in the province (within hops of it)."""
        near = self._within(province_id, hops)
        return sum(int(u.soldiers) for u in self.sim._all_units()
                   if self._root(u.nation) == host and u.location in near and getattr(u, "type", None) not in NON_COMBAT
                   and getattr(u, "soldiers", 0) > 0)

    def _within(self, province_id, hops):
        game_map = self.sim.game_map
        seen, frontier = {province_id}, [province_id]
        for _ in range(hops):
            following = []
            for pid in frontier:
                for near in (game_map.get_province_by_id(pid) or {}).get("nearby_provinces", []):
                    if near not in seen and not self.sim._is_water_province(game_map.get_province_by_id(near)):
                        seen.add(near)
                        following.append(near)
            frontier = following
        return seen

    def _player_host(self, host):
        return self._root(self.sim.player_nation) == host

    def _name(self, tag):
        nation = self.sim.nation_manager.get_nation(tag)
        return getattr(nation, "name", tag) if nation is not None else tag

    def _province_name(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        return getattr(province, "name", province_id)

    def _log(self, tag, text):
        politics = getattr(self.sim, "politics", None)
        if politics is not None and tag:
            politics.add_log(tag, text)

    # --- The day ----------------------------------------------------------------------------

    def daily_tick(self):
        today = self._today()
        found = self.intruders()
        here = {u.id for units in found.values() for u in units}
        for unit_id in list(self.seen):
            if unit_id not in here:
                self.seen.pop(unit_id)
                self.decided.pop(unit_id, None)
        for (host, intruder, province_id), units in found.items():
            for unit in units:
                self.seen.setdefault(unit.id, today)
            waiting = [u for u in units if u.id not in self.decided]
            if not waiting or (host, intruder) in self.clashes:
                continue
            if all(today - self.seen[u.id] < INCURSION_GRACE_DAYS for u in waiting):
                continue
            self.incursion(host, intruder, province_id, waiting)
        self._end_clashes(found, today)
        self._release_interned()

    def monthly_tick(self):
        for host in list(self.pressure):
            self.pressure[host] *= PRESSURE_KEPT
            if self.pressure[host] < 0.5:
                del self.pressure[host]

    def ai_choice(self, host, intruder, province_id, units):
        """The host's AI: drive them out when strong enough and not on their side, else intern."""
        if self._backs(host, intruder):
            return "intern"
        men = sum(int(u.soldiers) for u in units if getattr(u, "type", None) not in NON_COMBAT)
        if men > 0 and self.strength_near(host, province_id, ATTACK_HOPS) >= ATTACK_RATIO * men:
            return "attack"
        return "intern"

    def _backs(self, host, intruder):
        """Does the host power back the intruder's side of its war?"""
        diplomacy = getattr(self.sim, "diplomacy", None)
        war = self._war_of(intruder)
        if diplomacy is None or war is None:
            return False
        for entry in diplomacy.influence:
            if self._root(entry["major"]) != host:
                continue
            side = diplomacy.backed_side(entry, war)
            if side is not None and intruder in {self._root(t) for t in side}:
                return True
        return False

    def incursion(self, host, intruder, province_id, units):
        """Troops of intruder are on host's land: pressure rises and the host decides."""
        self.pressure[host] += INCURSION_PRESSURE
        for unit in units:
            self.decided[unit.id] = (host, None)
        text = (f"{len(units)} unit(s) of {self._name(intruder)} ({sum(int(u.soldiers) for u in units)} men) "
                f"stand on our land at {self._province_name(province_id)}.")
        if self._player_host(host):
            events = getattr(self.sim, "events", None)
            if events is not None:
                events.offer(self.event(host, intruder, province_id, text), self.sim.player_nation)
                return None
        return self.resolve(host, intruder, province_id, self.ai_choice(host, intruder, province_id, units))

    def event(self, host, intruder, province_id, text):
        spec = {"host": host, "intruder": intruder, "province": province_id}
        return Event(id=f"incursion_{intruder}_{province_id}", title=f"{self._name(intruder)} troops cross the border",
                     text=text + "\nWe can intern them until their war ends, or drive them out by force.",
                     nation=self.sim.player_nation,
                     options=[EventOption("Intern them", {"incursion": dict(spec, choice="intern")}),
                              EventOption("Drive them out", {"incursion": dict(spec, choice="attack")})])

    def resolve(self, host, intruder, province_id, choice):
        """Carry out the host's choice on the intruders still in the province."""
        units = [u for u in self.sim.get_unit_by_location(province_id)
                 if self._root(u.nation) == intruder and getattr(u, "soldiers", 0) > 0 and self.host_of(u) == host]
        self.history.append((self._date(), host, intruder, province_id, choice))
        where = self._province_name(province_id)
        if choice == "attack":
            self.clashes.setdefault((host, intruder), self._today())
            for unit in units:
                self.decided[unit.id] = (host, "attack")
            moved = 0 if self._player_host(host) else self._send_troops(host, province_id)
            text = f"{self._name(host)} drives the {self._name(intruder)} troops out of {where}."
            self._log(host, text + (" Our units close by march on them." if moved else ""))
            self._log(intruder, text)
            self._note(host, intruder, text)
            return choice
        men = 0
        for unit in units:
            men += self.intern(unit, host)
        text = f"{self._name(host)} interns {men} {self._name(intruder)} soldiers who crossed into {where}."
        self._log(host, text)
        self._log(intruder, text)
        self._note(host, intruder, text)
        return choice

    def _note(self, host, intruder, text):
        combat = getattr(self.sim, "combat", None)
        if combat is not None:
            combat.report(intruder, text, public=True)
            if host != intruder:
                combat.report(host, text, public=True)
        self.sim.debug_note("act", host, f"[incursion] {text}")

    def _send_troops(self, host, province_id):
        """The host's AI marches its fighting units close by on the incursion."""
        near = self._within(province_id, ATTACK_HOPS)
        ai_army = getattr(self.sim, "ai_commands_player_army", False)
        moved = 0
        combat = getattr(self.sim, "combat", None)
        for unit in self.sim._all_units():
            if (unit.nation != host or (not ai_army and self.sim.player_commands(unit))
                    or unit.location not in near
                    or unit.location == province_id or getattr(unit, "type", None) not in (1, 2, 3)
                    or getattr(unit, "soldiers", 0) <= 0):
                continue
            if combat is not None and combat.in_battle(unit.id):
                continue
            if self.sim.pathing(unit.id, province_id):
                moved += 1
        return moved

    def intern(self, unit, host):
        """The unit lays down its arms on the host's land. Returns the men interned."""
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        origin = self._root(unit.nation)
        men = int(unit.soldiers)
        people = []
        for person_id in [getattr(unit, "leader_id", 0)] + list(getattr(unit, "officers", [])):
            person = sim.people_manager.get_person(person_id or 0)
            if person is None:
                continue
            if person.id in getattr(unit, "officers", []):
                unit.officers.remove(person.id)
            if getattr(unit, "leader_id", 0) == person.id:
                unit.set_unit_leader(0)
            if person.Personality == 0:          # the player gets away and back to the staff
                person.Unit = 0
                main = sim.main_hq_for(unit.nation)
                if main is not None and main.id != unit.id:
                    sim._post_officer(main, person)
                continue
            person.Unit = "POW"
            person.give_job(0)
            person.prisoner_of = host
            person.captured_from = unit.nation
            person.interned = True
            if combat is not None:
                combat.captured_people[host].append(person.id)
            people.append(person.id)
        if combat is not None:
            combat.prisoners[host][origin] += men
            combat.unit_battle.pop(unit.id, None)
            combat.retreating.pop(unit.id, None)
        province = sim.game_map.get_province_object_by_id(unit.location)
        if province is not None and hasattr(province, "add_equipment"):
            for eq_id, count in list(getattr(unit, "equipment", {}).items()):
                province.add_equipment(eq_id, count)
            unit.equipment = {}
        war = self._war_of(origin)
        self.interned.append({"host": host, "origin": origin, "men": men, "people": people,
                              "war": getattr(war, "id", None), "unit": getattr(unit, "name", unit.id)})
        self.seen.pop(unit.id, None)
        self.decided.pop(unit.id, None)
        unit.soldiers = 0
        sim.remove_unit(unit)
        return men

    def _end_clashes(self, found, today):
        for (host, intruder), began in list(self.clashes.items()):
            left = any(h == host and i == intruder for h, i, _ in found)
            if not left or today - began >= CLASH_DAYS or self._at_real_war(host, intruder):
                del self.clashes[(host, intruder)]
                if not self._at_real_war(host, intruder):
                    text = (f"The border clash between {self._name(host)} and {self._name(intruder)} is over"
                            + ("." if not left else ": the last of them are left alone."))
                    self._log(host, text)
                    self._log(intruder, text)

    def _release_interned(self):
        """Interned men and officers go home once their war is over."""
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        prisons = getattr(sim, "prisons", None)
        diplomacy = getattr(sim, "diplomacy", None)
        for record in list(self.interned):
            war = next((w for w in sim.wars if w.id == record["war"]), None)
            if war is not None and war.active:
                continue
            self.interned.remove(record)
            if combat is not None:
                held = combat.prisoners[record["host"]]
                held[record["origin"]] = max(0, held.get(record["origin"], 0) - record["men"])
                if not held[record["origin"]]:
                    held.pop(record["origin"], None)
            for person_id in record["people"]:
                person = sim.people_manager.get_person(person_id)
                if person is None or getattr(person, "prisoner_of", None) != record["host"]:
                    continue
                if combat is not None and person_id in combat.captured_people[record["host"]]:
                    combat.captured_people[record["host"]].remove(person_id)
                home = prisons._release_to(person) if prisons is not None else person.nation
                person.interned = False
                if diplomacy is not None:
                    diplomacy._free(person, home)
                else:
                    person.prisoner_of = None
                    person.Unit = 0
            self._log(record["origin"], f"{record['men']} men interned by {self._name(record['host'])} come home.")
