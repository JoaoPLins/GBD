"""Splitting units, and moving troops by sea (mixed into simulation.Simulation).

Moving by sea (order_sea_move): a unit ordered somewhere it can't march to goes by troop ship
between friendly ports (our own, or allied ones: an alliance or basing rights). The plan picks
the free troop ships (docked troop ships of our navy, or a transport task force lying idle in
port) with room for every man, the port to embark at (one the unit can march to) and the port
to land at (one it can march on from to its objective), for the soonest arrival. Then, hour by
hour (sea_moves_tick):

    to_port  the unit marches to the embarkation port, the ships sail there
    at_sea   the men are aboard (status AT_SEA: they can't fight, aren't seen, and move with
             the ships); a ship that sinks takes its men down with it
    landing  at the landing port the unit goes ashore and marches on to its objective

The navy carries the army's men whoever commands it (a navy run by its own chief lends its
troop ships too). The record is in self.sea_moves {unit id: dict}.

Splitting (split_unit): a unit out of battle and standing still hands a share of its men to
a new unit of the same type in the same province: the same share of its reserve, horses,
wagons, supply, ammo and weapons, and of its officers; morale, organization and experience go
along. The new unit answers to the same parent and has no commander until one is appointed.

Merging (merge_units) puts it back together: another unit of the same type standing in the same
province joins this one with all its men, supplies and weapons; morale, organization, experience
and fatigue average by men. Its officers come along while there are posts (the rest join the
Main HQ staff, as does its commander, unless this unit has none and takes them); the units under
it now answer to this one.
"""
import math
import re
from types import SimpleNamespace

import navy as naval
from units import create_unit

AT_SEA = 18                    # unit status while aboard a troop ship
MARCH_HOURS = 13               # a province's march, rests included (for the plan's estimate)
FRIENDLY = (naval.HOME, naval.ALLIED)
RAISE_STEAM = 6                # hours to raise steam before leaving the embarkation port

SPLIT_MIN_MEN = 10             # neither part may be smaller than this
SPLIT_SHARES = (0.5, 1 / 3)    # the splits the HQ window offers
NO_SPLIT_TYPES = (5,)          # an HQ isn't split


class TroopMovesMixin:

	# --- Splitting --------------------------------------------------------------------------

	def can_split(self, unit, share=0.5):
		"""(ok, why not)."""
		if unit is None:
			return False, "No such unit."
		if getattr(unit, "type", None) in NO_SPLIT_TYPES:
			return False, "A headquarters can't be split."
		men = int(getattr(unit, "soldiers", 0) or 0)
		part = int(math.floor(men * share))
		if part < SPLIT_MIN_MEN or men - part < SPLIT_MIN_MEN:
			return False, f"Too few men: each part needs at least {SPLIT_MIN_MEN}."
		combat = getattr(self, "combat", None)
		if combat is not None and combat.in_battle(unit.id):
			return False, "Not in the middle of a battle."
		if self._find_movement_index(unit.id) is not None:
			return False, "Not on the march: stop it first."
		if self.sea_move_of(unit.id) is not None:
			return False, "Not while it is moving by sea."
		if getattr(unit, "status", None) == 0:
			return False, "Not while it is in reserve: mobilize it first."
		return True, ""

	def split_unit(self, unit_id, share=0.5):
		"""Split off `share` of the unit into a new unit. Returns (ok, text, new unit)."""
		unit = self._find_unit_by_id(unit_id)
		ok, why = self.can_split(unit, share)
		if not ok:
			return False, why, None
		with self._state_lock:
			men = int(unit.soldiers)
			part = int(math.floor(men * share))

			def cut(value):
				value = int(value or 0)
				taken = int(math.floor(value * part / men))
				return taken

			name = self._detachment_name(unit)
			new = create_unit(self.armies, name=name, nation=unit.nation, location=unit.location, home=unit.home,
							  army=unit.army, soldiers=part, type_of_unit=unit.type, leader_id=0,
							  reserve=cut(unit.reserve), logistics=cut(unit.transport_H), suply=cut(unit.suply),
							  status=unit.status)
			unit.soldiers = men - part
			unit.reserve = int(unit.reserve or 0) - new.reserve
			unit.transport_H = int(unit.transport_H or 0) - new.transport_H
			new.transport_V = cut(unit.transport_V)
			unit.transport_V = int(unit.transport_V or 0) - new.transport_V
			unit.suply = int(unit.suply or 0) - new.suply
			new.ammo = cut(unit.ammo)
			unit.ammo = int(unit.ammo or 0) - new.ammo
			target = int(getattr(unit, "targetsize", men) or men)
			new.targetsize = max(part, cut(target))
			unit.targetsize = max(unit.soldiers, target - new.targetsize)
			for eq_id in sorted(unit.equipment):
				count = cut(unit.equipment[eq_id])
				if count > 0:
					unit.equipment[eq_id] -= count
					new.equipment[eq_id] = count
			for attr in ("morale", "organization", "experience", "fatigue", "out_of_supply"):
				setattr(new, attr, getattr(unit, attr))
			if getattr(unit, "preferred_equipment", None):
				new.preferred_equipment = dict(unit.preferred_equipment)
			# The same share of the officers goes along: the most junior first.
			officers = [self.people_manager.get_person(i) for i in list(unit.officers)]
			officers = [p for p in officers if p is not None]
			officers.sort(key=lambda p: (p.rank or 0, -(p.age or 0), p.id))
			for person in officers[:int(math.floor(len(officers) * share))]:
				self._post_officer(new, person)
			province = self.game_map.get_province_object_by_id(unit.location)
			if province is not None:
				province.units_in_here.append(new.id)
			home = self.game_map.get_province_object_by_id(unit.home)
			if home is not None:
				home.units_from_here.append(new.id)
			parent = self.oob_parent(unit.id)
			if parent is not None:                     # listed right after the unit it came from
				subs = parent.subordinate_units_ids
				subs.insert(subs.index(unit.id) + 1 if unit.id in subs else len(subs), new.id)
			for each in (unit, new):
				each.calculate_logistics_value()
				each.calculate_logistic_consumption()
				self.update_leadership(each)
		return True, f"{new.name} ({part:,} men) splits off from {unit.name} ({unit.soldiers:,} left).", new

	def _detachment_name(self, unit):
		base = re.sub(r", Detachment \d+$", "", str(unit.name))
		names = {u.name for u in self._all_units()}
		number = 1
		while f"{base}, Detachment {number}" in names:
			number += 1
		return f"{base}, Detachment {number}"

	def can_merge(self, unit, other):
		"""(ok, why not) for merging other into unit."""
		if unit is None or other is None or unit.id == other.id:
			return False, "Pick two units."
		if getattr(unit, "type", None) in NO_SPLIT_TYPES or getattr(other, "type", None) in NO_SPLIT_TYPES:
			return False, "Headquarters don't merge."
		if self._get_root_nation_tag(unit.nation) != self._get_root_nation_tag(other.nation):
			return False, "Only units of the same army merge."
		if unit.type != other.type:
			return False, "Only units of the same type merge."
		if unit.location != other.location:
			return False, "Both must stand in the same province."
		if bool(self._naval_unit(unit)) != bool(self._naval_unit(other)):
			return False, "A naval unit merges only with another naval unit."
		leader = self.people_manager.get_person(getattr(other, "leader_id", 0) or 0)
		if leader is not None and leader.Personality == 0:
			return False, f"You command {other.name} yourself: merge the other unit into it."
		combat = getattr(self, "combat", None)
		for each in (unit, other):
			if combat is not None and combat.in_battle(each.id):
				return False, f"{each.name} is in a battle."
			if self._find_movement_index(each.id) is not None:
				return False, f"{each.name} is on the march: stop it first."
			if self.sea_move_of(each.id) is not None:
				return False, f"{each.name} is moving by sea."
			if any(e and e[0] == each.id for e in self.mobilization_queue):
				return False, f"{each.name} is mobilizing."
			if getattr(each, "status", None) == 0:
				return False, f"{each.name} is in reserve: mobilize it first."
		return True, ""

	def merge_candidates(self, unit):
		"""Units that could merge into this one now: [(unit, ok, why)]."""
		if unit is None:
			return []
		found = []
		for other in sorted(self._all_units(), key=lambda u: str(u.id)):
			if other.id == unit.id or other.location != unit.location or other.type != unit.type:
				continue
			if self._get_root_nation_tag(other.nation) != self._get_root_nation_tag(unit.nation):
				continue
			if getattr(other, "type", None) in NO_SPLIT_TYPES or getattr(other, "soldiers", 0) <= 0:
				continue
			ok, why = self.can_merge(unit, other)
			found.append((other, ok, why))
		return found

	def merge_units(self, unit_id, other_id):
		"""Merge other into unit. Returns (ok, text)."""
		unit, other = self._find_unit_by_id(unit_id), self._find_unit_by_id(other_id)
		ok, why = self.can_merge(unit, other)
		if not ok:
			return False, why
		with self._state_lock:
			a, b = int(unit.soldiers or 0), int(other.soldiers or 0)
			total = max(1, a + b)
			for attr in ("morale", "organization", "experience", "fatigue"):
				if hasattr(unit, attr) and hasattr(other, attr):
					mixed = (float(getattr(unit, attr) or 0) * a + float(getattr(other, attr) or 0) * b) / total
					setattr(unit, attr, int(round(mixed)) if isinstance(getattr(unit, attr), int) else mixed)
			for attr in ("soldiers", "reserve", "transport_H", "transport_V", "suply", "ammo"):
				setattr(unit, attr, int(getattr(unit, attr, 0) or 0) + int(getattr(other, attr, 0) or 0))
			unit.targetsize = int(getattr(unit, "targetsize", a) or a) + int(getattr(other, "targetsize", b) or b)
			for eq_id, count in sorted(other.equipment.items(), key=lambda kv: str(kv[0])):
				if count > 0:
					unit.equipment[eq_id] = unit.equipment.get(eq_id, 0) + count
			other.equipment = {}
			# Its commander: takes over a unit with none, else joins the staff.
			leader = self.people_manager.get_person(getattr(other, "leader_id", 0) or 0)
			if leader is not None:
				if not getattr(unit, "leader_id", 0):
					other.set_unit_leader(0)
					unit.set_unit_leader(leader.id)
					leader.Unit = unit.id
					leader.give_job(1)
				else:
					self._relieved_to_staff(other, leader)
			# Its officers, while there are posts.
			officers = [self.people_manager.get_person(i) for i in list(other.officers)]
			officers = sorted((p for p in officers if p is not None), key=lambda p: (-(p.rank or 0), p.id))
			main = self.main_hq_for(unit.nation)
			for person in officers:
				cap = self.officer_cap(unit)
				if cap is None or len(unit.officers) < cap:
					self._post_officer(unit, person)
				elif main is not None and main.id != unit.id:
					self._post_officer(main, person)
				else:
					self._detach_person(person)
					person.Unit = 0
					person.give_job(0)
			# The units under it now answer to this one.
			children = [c for c in (getattr(other, "subordinate_units_ids", None) or []) if c != unit.id]
			unit.subordinate_units_ids.extend(c for c in children if c not in unit.subordinate_units_ids)
			other.subordinate_units_ids = []
			for pid, attr in ((other.location, "units_in_here"), (other.home, "units_from_here")):
				province = self.game_map.get_province_object_by_id(pid)
				if province is not None and other.id in getattr(province, attr, []):
					getattr(province, attr).remove(other.id)
			self.remove_unit(other)
			unit.calculate_logistics_value()
			unit.calculate_logistic_consumption()
			self.update_leadership(unit)
		return True, f"{other.name} merges into {unit.name} ({unit.soldiers:,} men)."

	# --- Moving by sea ------------------------------------------------------------------------

	def _sea_moves(self):
		if not hasattr(self, "sea_moves"):
			self.sea_moves = {}
		return self.sea_moves

	def sea_move_of(self, unit_id):
		return self._sea_moves().get(str(unit_id))

	def cancel_sea_move(self, unit_id):
		"""A new order for a unit still on its way to the ships ends the voyage. False if it is aboard."""
		move = self.sea_move_of(unit_id)
		if move is None:
			return True
		if move["phase"] != "to_port":
			return False
		self._sea_moves().pop(str(unit_id), None)
		return True

	def _land_hops(self, unit, start):
		"""{land province: provinces to march} from start, as pathing would send the unit."""
		blocked = set(self.blocked_for(unit.nation)) if getattr(unit, "type", None) == 4 else set()
		incursions = getattr(self, "incursions", None)
		if incursions is not None:
			neutral = set(incursions.neutral_land(unit.nation))
			if unit.location not in neutral:
				blocked |= neutral
		hops = {start: 0}
		frontier = [start]
		while frontier:
			nxt = []
			for current in frontier:
				for near in (self.game_map.get_province_by_id(current) or {}).get("nearby_provinces", []):
					if near in hops or near in blocked:
						continue
					if self._is_water_province(self.game_map.get_province_by_id(near)):
						continue
					hops[near] = hops[current] + 1
					nxt.append(near)
			frontier = nxt
		return hops

	def _friendly_ports(self, nation):
		navy = self.navy
		return sorted(p["id"] for p in self.game_map.provinces
					  if navy.is_port(p["id"]) and navy.port_standing(nation, p["id"]) in FRIENDLY)

	def _troop_lifts(self, nation):
		"""[(port, ships, task force or None)]: troop ships free to carry men, by port: our
		docked troop ships outside any task force, and each idle transport task force in port."""
		navy = self.navy
		root = self._get_root_nation_tag(nation)
		busy = {m["tf_id"] for m in self._sea_moves().values()}
		loose = {}
		lifts = []
		for ship in sorted(navy.ships.values(), key=lambda s: str(s.id)):
			if ship.kind != naval.TROOP_SHIP or ship.civilian or self._get_root_nation_tag(ship.nation) != root:
				continue
			if not ship.can_sail() or getattr(ship, "landed_unit", None):
				continue
			if ship.tf_id is None and ship.status == naval.DOCKED:
				loose.setdefault(ship.location, []).append(ship)
		for port in sorted(loose):
			lifts.append((port, loose[port], None))
		for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
			if tf.mission != "transport" or self._get_root_nation_tag(tf.nation) != root or tf.id in busy:
				continue
			if tf.route or tf.status not in naval.IN_PORT or navy.in_battle(tf):
				continue
			ships = navy.tf_ships(tf)
			if any(not s.can_sail() for s in ships):
				continue
			lifts.append((tf.location, ships, tf))
		return lifts

	def plan_sea_move(self, unit, destination):
		"""The best voyage for the unit to the destination: (plan dict or None, why not)."""
		navy = getattr(self, "navy", None)
		if navy is None:
			return None, "We have no navy to carry it."
		if self._is_water_province(self.game_map.get_province_by_id(destination)):
			return None, "Troops land in a port, not at sea."
		if getattr(unit, "type", None) == 5:
			return None, "A headquarters doesn't go by sea yet."
		men = int(getattr(unit, "soldiers", 0) or 0)
		ports = self._friendly_ports(unit.nation)
		from_unit = self._land_hops(unit, unit.location)
		to_goal = self._land_hops(unit, destination)
		embark = [p for p in ports if p in from_unit]
		land = [p for p in ports if p in to_goal]
		if not embark:
			return None, "No land route, and no friendly port it can march to."
		if not land:
			return None, "No land route, and no friendly port to land at near the objective."
		lifts = self._troop_lifts(unit.nation)
		if not lifts:
			return None, "No land route, and no free troop ship to carry it."
		fits = [lift for lift in lifts if sum(s.troop_room() for s in lift[1]) >= men]
		if not fits:
			most = max(sum(s.troop_room() for s in lift[1]) for lift in lifts)
			return None, f"Our troop ships take at most {most:,} men at once: split the unit."
		best = None
		for port, ships, tf in fits:
			draft = max(s.draft for s in ships)
			step = max(navy.step_hours(s) for s in ships)
			for a in embark:
				to_a = navy.path(SimpleNamespace(location=port, draft=draft), a)
				if to_a is None:
					continue
				ready = max(from_unit[a] * MARCH_HOURS, len(to_a) * step)
				for b in land:
					if b == a:
						continue
					voyage = navy.path(SimpleNamespace(location=a, draft=draft), b)
					if voyage is None:
						continue
					hours = ready + RAISE_STEAM + len(voyage) * step + to_goal[b] * MARCH_HOURS
					key = (hours, from_unit[a], a, b, port)
					if best is None or key < best[0]:
						best = (key, {"port": port, "ships": [s.id for s in ships], "tf_id": tf.id if tf else None,
									  "embark": a, "land": b, "hours": hours})
		if best is None:
			return None, "No land route, and no way by water between friendly ports for our troop ships."
		return best[1], ""

	def order_sea_move(self, unit_id, destination):
		"""Send the unit by sea (see plan_sea_move). Returns (ok, text)."""
		unit = self._find_unit_by_id(unit_id)
		if unit is None:
			return False, "No such unit."
		plan, why = self.plan_sea_move(unit, destination)
		if plan is None:
			return False, why
		navy = self.navy
		with self._state_lock:
			tf = navy.task_forces.get(plan["tf_id"]) if plan["tf_id"] else None
			if tf is None:
				tf, text = navy.form_task_force(plan["ships"], "transport")
				if tf is None:
					return False, text
			if unit.location != plan["embark"] and not self.pathing(unit.id, plan["embark"]):
				return False, self.path_refusal or "It can't march to the port."
			if tf.location != plan["embark"] and not navy.order_move(tf.id, plan["embark"]):
				return False, navy.refusal or f"{tf.name} can't sail to the port."
			self._sea_moves()[str(unit.id)] = {
				"unit_id": str(unit.id), "tf_id": tf.id, "embark": plan["embark"], "land": plan["land"],
				"destination": int(destination), "phase": "to_port", "aboard": {},
			}
		days = max(1, round(plan["hours"] / 24))
		return True, (f"{unit.name} goes by sea: it embarks at {self._place_name(plan['embark'])} on {tf.name} "
					  f"and lands at {self._place_name(plan['land'])} (about {days} day{'s' if days > 1 else ''}).")

	def _place_name(self, province_id):
		province = self.game_map.get_province_object_by_id(province_id)
		return getattr(province, "name", None) or str(province_id)

	def _sea_note(self, unit, text):
		navy = getattr(self, "navy", None)
		if navy is not None:
			navy._tell(unit.nation, text)

	def sea_moves_tick(self):
		"""Hourly: the voyages in hand (see the module's notes)."""
		navy = getattr(self, "navy", None)
		if navy is None:
			return
		for unit_id in sorted(self._sea_moves()):
			move = self._sea_moves().get(unit_id)
			unit = self._find_unit_by_id(unit_id)
			tf = navy.task_forces.get(move["tf_id"])
			if unit is None:
				self._unload_ships(move, tf)
				self._sea_moves().pop(unit_id, None)
				continue
			if move["phase"] == "to_port":
				self._sea_to_port(unit, move, tf)
			elif move["phase"] == "at_sea":
				self._sea_voyage(unit, move, tf)

	def _sea_to_port(self, unit, move, tf):
		navy = self.navy
		port = move["embark"]
		if tf is None:
			self._sea_moves().pop(str(unit.id), None)
			self._sea_note(unit, f"{unit.name} waits at {self._place_name(unit.location)}: its troop ships are gone.")
			return
		if unit.location != port:
			if (self._find_movement_index(unit.id) is None and getattr(unit, "status", None) not in (0, 11, 13)
					and not any(e and e[0] == unit.id for e in self.mobilization_queue)):
				if not self.pathing(unit.id, port):
					self._sea_moves().pop(str(unit.id), None)
					self._sea_note(unit, f"{unit.name} can no longer march to {self._place_name(port)}: the voyage is off.")
			return
		if tf.location != port:
			if not tf.route and not navy.in_battle(tf) and not navy.order_move(tf.id, port):
				self._sea_moves().pop(str(unit.id), None)
				self._sea_note(unit, f"{tf.name} can't reach {self._place_name(port)}: {unit.name}'s voyage is off.")
			return
		if tf.status not in naval.IN_PORT or self._find_movement_index(unit.id) is not None:
			return
		combat = getattr(self, "combat", None)
		if combat is not None and combat.in_battle(unit.id):
			return
		# Embark: the men go aboard, ship by ship.
		men = int(unit.soldiers)
		for ship in navy.tf_ships(tf):
			take = min(men, ship.troop_room())
			if take > 0:
				ship.troops += take
				move["aboard"][ship.id] = take
				men -= take
		if men > 0:                                   # a ship lost room (crew back aboard...)
			self._unload_ships(move, tf)
			self._sea_moves().pop(str(unit.id), None)
			self._sea_note(unit, f"{unit.name} doesn't fit in {tf.name} any more: split it.")
			return
		if not navy.order_move(tf.id, move["land"]):
			self._unload_ships(move, tf)
			self._sea_moves().pop(str(unit.id), None)
			self._sea_note(unit, f"{tf.name} can't sail for {self._place_name(move['land'])}: {navy.refusal or 'no way'}.")
			return
		self._leave_province(unit)
		unit.update_status(AT_SEA)
		unit.update_spotting()
		unit.update_dectectability()
		move["phase"] = "at_sea"
		self._sea_note(unit, f"{unit.name} embarks at {self._place_name(port)} on {tf.name}.")

	def _sea_voyage(self, unit, move, tf):
		navy = self.navy
		ships = {s.id: s for s in navy.tf_ships(tf)} if tf is not None else {}
		# The men aboard ships that sank (or left the task force) are lost.
		for ship_id in list(move["aboard"]):
			if ship_id not in ships:
				lost = move["aboard"].pop(ship_id)
				ship = navy.ships.get(ship_id)
				if ship is not None:
					ship.troops = max(0, ship.troops - lost)
				unit.soldiers = max(0, int(unit.soldiers) - lost)
		if not move["aboard"] or unit.soldiers <= 0:
			self._sea_moves().pop(str(unit.id), None)
			self._sea_note(unit, f"{unit.name} went down with its ships.")
			self.remove_unit(unit)
			return
		unit.location = tf.location
		if tf.location == move["land"] and tf.status in naval.IN_PORT:
			self._go_ashore(unit, move, tf)
			return
		if not tf.route and not navy.in_battle(tf):
			land = move["land"]
			if navy.port_standing(tf.nation, land) not in FRIENDLY or not navy.order_move(tf.id, land):
				# The landing port was lost: the nearest friendly port instead.
				for port in sorted(self._friendly_ports(unit.nation),
								   key=lambda p: (len(navy.path(tf, p) or range(9999)), p)):
					if navy.path(tf, port) is not None and (port == tf.location or navy.order_move(tf.id, port)):
						move["land"] = port
						break

	def _go_ashore(self, unit, move, tf):
		self._unload_ships(move, tf)
		unit.location = move["land"]
		unit.update_status(1)
		unit.update_spotting()
		unit.update_dectectability()
		province = self.game_map.get_province_object_by_id(unit.location)
		if province is not None and unit.id not in province.units_in_here:
			province.units_in_here.append(unit.id)
		self._sea_moves().pop(str(unit.id), None)
		self._sea_note(unit, f"{unit.name} lands at {self._place_name(unit.location)}.")
		if move["destination"] != unit.location:
			self.pathing(unit.id, move["destination"])

	def _unload_ships(self, move, tf):
		navy = self.navy
		for ship_id, men in list(move.get("aboard", {}).items()):
			ship = navy.ships.get(ship_id)
			if ship is not None:
				ship.troops = max(0, ship.troops - men)
		move["aboard"] = {}

	def _leave_province(self, unit):
		province = self.game_map.get_province_object_by_id(unit.location)
		if province is not None and unit.id in getattr(province, "units_in_here", []):
			province.units_in_here.remove(unit.id)
