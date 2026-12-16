"""Incursions: troops of a nation at war on the land of a nation that isn't in that war.

Units that fall back over a border and are still on neutral land after INCURSION_GRACE_DAYS
make the host decide, once per incursion. A host takes the side of the party it backs:

* Shelter them: a host backing the intruders' side lets them stay and leave in their own
  time (Saravia's men across the Brazilian border). Nobody is interned.
* Drive them out: a host backing the other side, with ATTACK_RATIO men for every intruder
  close by, starts a border clash. The host and the intruder fight wherever they meet on
  the host's land (Simulation.at_war), but no province changes hands. The host's AI sends its
  units close by; the clash ends once no intruder is left on its land.
* Intern them: anyone else (and a hostile host too weak to drive them out) asks them to lay
  down their arms. Each unit's commander agrees or refuses (commander_refuses): a unit that
  agrees is held by the host until the war ends (men and officers in the War window's
  Prisoners tab, weapons left in the province); one that refuses starts a border clash.

Either way the incursion adds INCURSION_PRESSURE to the host's pressure to go into the war
(Diplomacy.pressure), fading by half every month. When the host is the player's nation the
player decides, through an event.

Units of a nation at war march around neutral land and can't be ordered into it
(Simulation.pathing); only a unit falling back crosses the border.

Border guards: a neutral nation's AI sends units close by to its provinces next to a battle
(GUARD_SHARE of the men fighting there), and brings them back GUARD_DAYS after the last
fight there. Each nation moves only its own units, never the player's.

Everything is kept in history; the debug console's INCURSIONS shows it.
"""
import random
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
FIGHTING_TYPES = (1, 2, 3)    # infantry, cavalry and guns march to a clash or a border post
FIELD_TYPES_GUARD = (1, 2, 6) # infantry, cavalry and militia (all Argentina and Brazil start with) guard a border

# A commander told to lay down arms: the chance they refuse, by personality.
REFUSE_CHANCE = {1: 0.45, 2: 0.1, 3: 0.2, 4: 0.3}    # aggressive, defensive, balanced, opportunistic
REFUSE_STRONG = 0.25          # more when the unit outnumbers the host's men close by...
REFUSE_WEAK = 0.15            # ...less when the host has ATTACK_RATIO men for each of theirs
REFUSE_HIGH_MORALE = 60       # a unit above this morale is prouder (+0.1); a hungry, broken,
                              # empty-pouched one always agrees

CHOICE_WORDS = {"intern": "interns them", "attack": "drives them out", "shelter": "gives them shelter",
                "refused": "asked them to lay down their arms; they refused"}

GUARD_SHARE = 0.5             # a neutral guards its border with this share of the men fighting next door
GUARD_HOPS = 3                # it sends units this close to the post
GUARD_DAYS = 7                # and brings them back this long after the last fight next door


class IncursionManager(Saveable):
    SAVE_KIND = "incursions"
    NOT_SAVED = {"_neutral_cache": "neutral land per nation, rebuilt on demand"}

    def after_load(self, ctx):
        self._neutral_cache = {}
        self.__dict__.setdefault("guards", {})

    def save_key(self):
        return "incursions"

    def __init__(self, simulation):
        self.sim = simulation
        self.seen = {}                  # unit id -> day it was first seen on neutral land
        self.decided = {}               # unit id -> (host, choice) already made for it
        self.clashes = {}               # (host root, intruder root) -> day the clash began
        self.pressure = defaultdict(float)   # host root -> pressure added by incursions
        self.interned = []              # {"host", "origin", "men", "people", "war", "unit"}
        self.history = []               # (date, host, intruder, province, choice, note)
        self.guards = {}                # unit id -> {"post", "from", "until"}: border guards out
        self._neutral_cache = {}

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
        if self._at_real_war(host, root) or self._allied(host, root) or self._access(root, host):
            return None
        return host

    def _access(self, guest, host):
        """Military access (or an alliance, treaties.py): the guest's troops may cross the host's land."""
        diplomacy = getattr(self.sim, "diplomacy", None)
        return diplomacy is not None and hasattr(diplomacy, "has_access") and diplomacy.has_access(guest, host)

    def _at_real_war(self, a, b):
        for war in self.sim.wars:
            if war.active:
                sides = war.sides_of(a)
                if sides is not None and b in {self._root(t) for t in sides[1]}:
                    return True
        return False

    def neutral_land(self, tag):
        """Land provinces held by nations neutral to tag's war (empty when tag is at peace)."""
        root = self._root(tag)
        if not root or self._war_of(root) is None:
            return frozenset()
        sim = self.sim
        key = (root, tuple(w.id for w in sim.wars if w.active), getattr(sim.game_map, "control_version", 0),
               getattr(getattr(sim, "diplomacy", None), "pact_version", 0))
        cache = self.__dict__.setdefault("_neutral_cache", {})
        if key not in cache:
            if len(cache) > 32:
                cache.clear()
            neutral, land = {}, set()
            for province in sim.game_map.provinceObjects:
                if province.iswater:
                    continue
                host = self._root(getattr(province, "controller", None))
                if not host or host == root:
                    continue
                if host not in neutral:
                    neutral[host] = (not self._at_real_war(host, root) and not self._allied(host, root)
                                     and not self._access(root, host))
                if neutral[host]:
                    land.add(province.province_id)
            cache[key] = frozenset(land)
        return cache[key]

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
        self.guard_borders(today)

    def monthly_tick(self):
        for host in list(self.pressure):
            self.pressure[host] *= PRESSURE_KEPT
            if self.pressure[host] < 0.5:
                del self.pressure[host]

    def ai_choice(self, host, intruder, province_id, units):
        """The host takes the side of the party it backs: shelter its friends; drive the others
        out when strong enough and it backs their enemies; else intern them."""
        stance = self.stance(host, intruder)
        if stance > 0:
            return "shelter"
        if stance < 0:
            men = sum(int(u.soldiers) for u in units if getattr(u, "type", None) not in NON_COMBAT)
            if men > 0 and self.strength_near(host, province_id, ATTACK_HOPS) >= ATTACK_RATIO * men:
                return "attack"
        return "intern"

    def stance(self, host, intruder):
        """+1: the host backs the intruder's side; -1: it backs the other side; 0: neither."""
        if self._backs(host, intruder):
            return 1
        war = self._war_of(intruder)
        if war is not None:
            sides = war.sides_of(self._root(intruder))
            if sides is not None and any(self._backs(host, t) for t in sides[1]):
                return -1
        return 0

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
        if hasattr(self.sim, "border_shelter") and self.sim.border_shelter(host, intruder, province_id):
            return self.resolve(host, intruder, province_id, "shelter")     # a coronel hides them (borderWar)
        if self._player_host(host):
            events = getattr(self.sim, "events", None)
            if events is not None:
                events.offer(self.event(host, intruder, province_id, text), self.sim.player_nation)
                return None
        return self.resolve(host, intruder, province_id, self.ai_choice(host, intruder, province_id, units))

    def event(self, host, intruder, province_id, text):
        spec = {"host": host, "intruder": intruder, "province": province_id}
        stance = self.stance(host, intruder)
        side = {1: "\nWe back their side of the war.", -1: "\nWe back their enemies.", 0: ""}[stance]
        options = [EventOption("Intern them", {"incursion": dict(spec, choice="intern")}),
                   EventOption("Drive them out", {"incursion": dict(spec, choice="attack")}),
                   EventOption("Give them shelter", {"incursion": dict(spec, choice="shelter")})]
        if stance > 0:
            options.insert(0, options.pop())
        return Event(id=f"incursion_{intruder}_{province_id}", title=f"{self._name(intruder)} troops cross the border",
                     text=text + side + "\nWe can intern them until their war ends (their commanders may refuse), "
                                        "drive them out by force, or let them stay.",
                     nation=self.sim.player_nation, options=options)

    def resolve(self, host, intruder, province_id, choice):
        """Carry out the host's choice on the intruders still in the province."""
        units = [u for u in self.sim.get_unit_by_location(province_id)
                 if self._root(u.nation) == intruder and getattr(u, "soldiers", 0) > 0 and self.host_of(u) == host]
        where = self._province_name(province_id)
        if choice == "shelter":
            for unit in units:
                self.decided[unit.id] = (host, "shelter")
            text = f"{self._name(host)} gives shelter to the {self._name(intruder)} troops who crossed into {where}."
            self._record(host, intruder, province_id, choice, f"{len(units)} unit(s) may stay")
            self._log(host, text)
            self._log(intruder, text)
            self._note(host, intruder, text)
            return choice
        if choice == "attack":
            self._drive_out(host, intruder, province_id, units)
            return choice
        men, refused = 0, []
        for unit in units:
            why = self.commander_refuses(unit, host, province_id)
            if why:
                refused.append((unit, why))
            else:
                men += self.intern(unit, host)
        if men or not refused:
            text = f"{self._name(host)} interns {men} {self._name(intruder)} soldiers who crossed into {where}."
            self._record(host, intruder, province_id, choice, f"{men} men")
            self._log(host, text)
            self._log(intruder, text)
            self._note(host, intruder, text)
        if refused:
            names = ", ".join(f"{getattr(u, 'name', u.id)} ({why})" for u, why in refused)
            self._record(host, intruder, province_id, "refused", names)
            text = f"At {where} the {self._name(intruder)} troops won't lay down their arms: {names}. Fighting breaks out."
            self._log(host, text)
            self._log(intruder, text)
            self._note(host, intruder, text)
            self._drive_out(host, intruder, province_id, [u for u, _ in refused], record=False)
            return "refused" if not men else choice
        return choice

    def _drive_out(self, host, intruder, province_id, units, record=True):
        """A border clash: the host fights the intruders on its land."""
        self.clashes.setdefault((host, intruder), self._today())
        for unit in units:
            self.decided[unit.id] = (host, "attack")
        moved = 0 if self._player_host(host) else self._send_troops(host, province_id)
        if not record:
            return
        self._record(host, intruder, province_id, "attack", f"{moved} host unit(s) march on them")
        text = f"{self._name(host)} drives the {self._name(intruder)} troops out of {self._province_name(province_id)}."
        self._log(host, text + (" Our units close by march on them." if moved else ""))
        self._log(intruder, text)
        self._note(host, intruder, text)

    def _record(self, host, intruder, province_id, choice, note=""):
        self.history.append((self._date(), host, intruder, province_id, choice, note))
        diplomacy = getattr(self.sim, "diplomacy", None)
        if diplomacy is not None and hasattr(diplomacy, "record") and choice != "guard":
            diplomacy.record("incursion", host, intruder,
                             f"{self._name(intruder)} troops at {self._province_name(province_id)}: "
                             f"{self._name(host)} {CHOICE_WORDS.get(choice, choice)}"
                             + (f" ({note})" if note else "") + ".", self._war_of(intruder))

    def commander_refuses(self, unit, host, province_id):
        """Asked to lay down their arms, does the unit's commander refuse? Returns the reason, or ''."""
        combat = getattr(self.sim, "combat", None)
        if combat is not None and combat.hungry(unit):
            return ""
        if getattr(unit, "status", None) == 8 or int(getattr(unit, "ammo", 1) or 0) <= 0:
            return ""                                  # broken or with empty pouches: they give up
        if getattr(unit, "type", None) not in FIGHTING_TYPES:
            return ""
        person = self.sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
        personality = getattr(person, "Personality", 3) if person is not None else 3
        chance = REFUSE_CHANCE.get(personality, REFUSE_CHANCE[3])
        host_men = self.strength_near(host, province_id, ATTACK_HOPS)
        men = int(unit.soldiers)
        if men > host_men:
            chance += REFUSE_STRONG
        elif host_men >= ATTACK_RATIO * men:
            chance -= REFUSE_WEAK
        if getattr(unit, "morale", 0) > REFUSE_HIGH_MORALE:
            chance += 0.1
        if random.random() >= max(0.0, chance):
            return ""
        if personality == 1:
            return "the commander won't hand over their rifles"
        if men > host_men:
            return "they outnumber the border guards"
        return "the commander refuses"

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
                    or unit.location == province_id or getattr(unit, "type", None) not in FIGHTING_TYPES + (6,)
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

    # --- Border guards ---------------------------------------------------------------------

    def _guard_nation(self, tag):
        """May the incursion AI move this nation's units? Only a nation's own AI (not a state's
        units, which nobody moves yet, and never the player's)."""
        sim = self.sim
        if not tag or self._root(tag) != tag:
            return False
        if tag == self._root(sim.player_nation) and not getattr(sim, "ai_commands_player_army", False):
            return False
        return tag in getattr(sim, "nation_ais", {})

    def posts(self):
        """{(host, post province): men fighting next door} for neutral land beside a battle."""
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        wanted = defaultdict(int)
        if combat is None:
            return wanted
        for _, battle in sorted(combat.battles.items()):
            if not getattr(battle, "active", True):
                continue
            fighters = {self._root(t) for t in battle.tags.values()}
            men = 0
            for unit_id in list(battle.sides["a"]) + list(battle.sides["b"]):
                unit = sim._find_unit_by_id(unit_id)
                men += int(getattr(unit, "soldiers", 0) or 0) if unit is not None else 0
            if men <= 0:
                continue
            for near in self._within(battle.province_id, 1) - {battle.province_id}:
                host = self._controller(near)
                if not host or host in fighters or not self._guard_nation(host):
                    continue
                if any(self._at_real_war(host, f) or self._allied(host, f) for f in fighters):
                    continue
                wanted[(host, near)] = max(wanted[(host, near)], men)
        return wanted

    def _controller(self, province_id):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        return self._root(getattr(province, "controller", None)) if province is not None else None

    def guard_borders(self, today):
        """Neutral nations next to a battle send units close by to guard the border."""
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        guards = self.__dict__.setdefault("guards", {})
        for (host, post), men in sorted(self.posts().items()):
            for unit_id, guard in guards.items():
                if guard["post"] == post:
                    guard["until"] = today + GUARD_DAYS
            have = sum(int(u.soldiers) for u in sim.get_unit_by_location(post)
                       if u.nation == host and getattr(u, "type", None) in FIELD_TYPES_GUARD)
            have += sum(int(getattr(sim._find_unit_by_id(i), "soldiers", 0) or 0)
                        for i, g in guards.items() if g["post"] == post and sim._find_unit_by_id(i) is not None
                        and sim._find_unit_by_id(i).location != post)
            need = GUARD_SHARE * men
            if have >= need:
                continue
            near = self._within(post, GUARD_HOPS)
            candidates = [u for u in sim._all_units()
                          if u.nation == host and u.id not in guards and u.location in near and u.location != post
                          and getattr(u, "type", None) in FIELD_TYPES_GUARD and getattr(u, "soldiers", 0) > 0
                          and getattr(u, "status", None) not in (8, 11, 13)
                          and not (combat is not None and combat.in_battle(u.id))
                          and self._controller(u.location) == host]
            hops = {pid: self._hops(post, pid) for pid in {u.location for u in candidates}}
            for unit in sorted(candidates, key=lambda u: (hops[u.location], -int(u.soldiers), str(u.id))):
                if have >= need:
                    break
                status = getattr(unit, "status", 1)
                if sim.pathing(unit.id, post):
                    guards[unit.id] = {"post": post, "from": unit.location, "until": today + GUARD_DAYS,
                                       "status": status}
                    have += int(unit.soldiers)
                    self._record(host, host, post, "guard", f"{getattr(unit, 'name', unit.id)} to the border")
        for unit_id, guard in list(guards.items()):
            unit = sim._find_unit_by_id(unit_id)
            if unit is None or getattr(unit, "soldiers", 0) <= 0:
                guards.pop(unit_id)
            elif today > guard["until"]:
                guards.pop(unit_id)
                if not (combat is not None and combat.in_battle(unit_id)) and unit.location != guard["from"]:
                    if sim.pathing(unit_id, guard["from"]) and guard["from"] == getattr(unit, "home", None):
                        # back home it secures the province again (or is quartered, or in reserve)
                        if guard.get("status") in (0, 2, 7):
                            sim.demobilizing[unit_id] = guard["status"]

    def _hops(self, start, goal):
        seen, frontier, hops = {start}, [start], 0
        while frontier:
            if goal in frontier:
                return hops
            hops += 1
            following = []
            for pid in frontier:
                for near in (self.sim.game_map.get_province_by_id(pid) or {}).get("nearby_provinces", []):
                    if near not in seen:
                        seen.add(near)
                        following.append(near)
            frontier = following
        return 999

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
