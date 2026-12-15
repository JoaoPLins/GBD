"""Weapons in the logistics system: rifles and guns carried like supply and ammo.

Infantry, cavalry and artillery arm themselves from the stores of the own province they stand
in (combat.arm_units). A unit standing where there are none asks the logistics planner, as it
does for supply and ammo:

- a supply column takes the weapons from a logistics hub holding them to the unit and hands
  them over (a column already heading there takes them along);
- what no hub holds, trains bring to the hub nearest the unit from the richest store the rails
  reach (an army base, warehouse, fort or arms works: where weapons are bought or made).

Weapons are asked for by kind (KINDS): "arms" (rifles and pistols, one a man) and "guns"
(artillery, one for every combat.MEN_PER_GUN gunners). Loading takes the best of the kind
the source holds. An order (a train or column assignment dict) carries:

    equipment_target     {kind: pieces still to load}
    equipment_loaded     {equipment id (str): pieces loaded}
    equipment_delivered  {equipment id (str): pieces handed over or stored}

and the carrier holds them in equipment_cargo {equipment id: pieces}. They share the room of
ammo (a train's ammoCapacity) or of everything (a column's logistics_value), by WEIGHT.
"""
from combat import ARMED_TYPES, SMALL_ARMS_TYPES, ARTILLERY_TYPE, MEN_PER_GUN
from equipment import add_stock, remove_stock

KINDS = {"arms": SMALL_ARMS_TYPES, "guns": (ARTILLERY_TYPE,)}
# Room a piece takes on a carrier, in supply/ammo points.
WEIGHT = {1: 1, 2: 20, 3: 100, 4: 1, 5: 1}


class EquipmentLogisticsMixin:
	"""Mixed into simulation.logisticsManager."""

	# --- Weapons and stores ----------------------------------------------------------------

	def _equipment_types(self):
		return getattr(self.simulation, "equipment_types", None) or {}

	def _kind_of(self, equipment_id):
		eq = self._equipment_types().get(int(equipment_id))
		for kind, types in KINDS.items():
			if eq is not None and eq.type in types:
				return kind
		return None

	def _piece_weight(self, equipment_id):
		eq = self._equipment_types().get(int(equipment_id))
		return WEIGHT.get(getattr(eq, "type", None), 1)

	def _cargo_weight(self, carrier):
		return sum(self._piece_weight(e) * n for e, n in (getattr(carrier, "equipment_cargo", None) or {}).items())

	def _province_kind_stock(self, province, kind):
		"""Pieces of a kind stored in the province's buildings."""
		if province is None:
			return 0
		return sum(n for e, n in province.equipment.items() if n > 0 and self._kind_of(e) == kind)

	def _unit_shortfall(self, unit):
		"""{kind: pieces the unit lacks} for infantry, cavalry and artillery."""
		combat = getattr(self.simulation, "combat", None)
		if combat is None or getattr(unit, "type", None) not in ARMED_TYPES or not combat.can_fight(unit):
			return {}
		short = {"arms": int(unit.soldiers) - combat.armed_men(unit)}
		if unit.type == 3:
			short["guns"] = int(unit.soldiers) // MEN_PER_GUN - combat.guns(unit, self._equipment_types())
		return {k: v for k, v in short.items() if v > 0}

	def _equipment_on_the_way(self, assignments, key, value, kind):
		"""Pieces of a kind open orders are still bringing to a unit or hub."""
		total = 0
		for a in assignments:
			if not self._assignment_is_open(a) or a.get(key) != value:
				continue
			total += int((a.get("equipment_target") or {}).get(kind, 0) or 0)
			delivered = a.get("equipment_delivered") or {}
			total += sum(n - int(delivered.get(e, 0) or 0) for e, n in (a.get("equipment_loaded") or {}).items()
						 if self._kind_of(e) == kind)
		return max(0, total)

	def equipment_coming_to(self, unit_id):
		"""{kind: pieces} open column orders are bringing to a unit (for the HQ window)."""
		return {kind: n for kind in KINDS
				if (n := self._equipment_on_the_way(self.manual_logistics_assignments, "destination_unit_id", str(unit_id), kind))}

	# --- Loading and unloading -------------------------------------------------------------

	def _load_equipment(self, carrier, room, province, assignment):
		"""Load the order's weapons at its source: the best of each kind there, as many as the
		carrier has room for. What isn't there isn't waited for."""
		wanted = assignment.get("equipment_target") or {}
		if not any(wanted.values()) or province is None:
			return 0
		types = self._equipment_types()
		cargo = carrier.__dict__.setdefault("equipment_cargo", {})
		loaded = assignment.setdefault("equipment_loaded", {})
		room = max(0, int(room))
		got = 0
		for kind in sorted(wanted):
			need = int(wanted.get(kind, 0) or 0)
			best = sorted((e for e, n in province.equipment.items() if n > 0 and self._kind_of(e) == kind),
						  key=lambda e: (-types[e].dd - types[e].ad, e))
			for eq_id in best:
				if need <= 0:
					break
				fits = room // self._piece_weight(eq_id)
				taken = province.remove_equipment(eq_id, min(need, fits))
				if taken <= 0:
					continue
				add_stock(cargo, eq_id, taken)
				loaded[str(eq_id)] = loaded.get(str(eq_id), 0) + taken
				room -= taken * self._piece_weight(eq_id)
				need -= taken
				got += taken
			wanted[kind] = 0                       # it goes with what it got
		if got:
			self._debug(f"Assignment {assignment.get('assignment_id')} loaded {got} weapons")
		return got

	def _unload_equipment(self, carrier, province, assignment, unit=None):
		"""Hand the order's weapons to the unit (when it is there), else store them in the
		province; with no store there they go to our units in it that lack them, and the rest
		stays aboard (stowed at the next store the carrier works at)."""
		loaded = assignment.get("equipment_loaded") or {}
		cargo = getattr(carrier, "equipment_cargo", None) or {}
		if not loaded or not cargo:
			return 0
		handed = 0
		location = getattr(carrier, "location", None)
		for key in sorted(loaded, key=int):
			eq_id = int(key)
			done = int((assignment.get("equipment_delivered") or {}).get(key, 0) or 0)
			left = min(int(cargo.get(eq_id, 0) or 0), int(loaded[key]) - done)
			if left <= 0:
				continue
			receivers = []
			if unit is not None and unit.location == location:
				receivers.append(unit)
			moved = 0
			for receiver in receivers:
				moved += self._hand_to_unit(carrier, receiver, eq_id, left - moved, cap=unit is None)
			if moved < left and province is not None:
				stored = province.add_equipment(eq_id, left - moved)
				remove_stock(cargo, eq_id, stored)
				moved += stored
			if moved < left:
				for other in self._units_short_at(location, self._kind_of(eq_id)):
					moved += self._hand_to_unit(carrier, other, eq_id, left - moved, cap=True)
					if moved >= left:
						break
			handed += moved
			if moved:
				delivered = assignment.setdefault("equipment_delivered", {})
				delivered[key] = delivered.get(key, 0) + moved
		if handed:
			self._debug(f"Assignment {assignment.get('assignment_id')} delivered {handed} weapons")
		return handed

	def _hand_to_unit(self, carrier, unit, eq_id, count, cap=False):
		"""Give up to count pieces to a unit (cap: no more than it lacks of the kind)."""
		if count <= 0:
			return 0
		if cap:
			count = min(count, self._unit_shortfall(unit).get(self._kind_of(eq_id), 0))
		moved = remove_stock(carrier.equipment_cargo, eq_id, count)
		add_stock(unit.equipment, eq_id, moved)
		return moved

	def _units_short_at(self, province_id, kind):
		units = []
		for unit in self._iter_nation_units() or []:
			if unit.location == province_id and self._unit_shortfall(unit).get(kind, 0) > 0:
				units.append(unit)
		return sorted(units, key=lambda u: str(u.id))

	def _stow_leftover_equipment(self, carrier, province):
		"""Weapons left aboard from an earlier order go into the store where the carrier works."""
		cargo = getattr(carrier, "equipment_cargo", None)
		if not cargo or province is None:
			return 0
		stowed = 0
		for eq_id in sorted(cargo):
			stored = province.add_equipment(eq_id, cargo.get(eq_id, 0))
			remove_stock(cargo, eq_id, stored)
			stowed += stored
		return stowed

	def _clean_equipment_request(self, equipment):
		return {k: max(0, int(v or 0)) for k, v in (equipment or {}).items() if k in KINDS and int(v or 0) > 0}

	def _source_has_equipment(self, source, equipment):
		province = self._get_province_object(source)
		return any(self._province_kind_stock(province, kind) > 0 for kind in equipment)

	# --- Planning ----------------------------------------------------------------------------

	def _column_hops(self, start_id, goal_id, nation=None):
		"""Provinces a column marches from start to goal by land, around enemy and neutral
		land (as pathing sends it); inf when it can't get there."""
		if start_id == goal_id:
			return 0
		sim = self.simulation
		if sim is None or start_id is None or goal_id is None:
			return float("inf")
		nation = nation or self.nation
		blocked = set(sim.blocked_for(nation))
		incursions = getattr(sim, "incursions", None)
		if incursions is not None and start_id not in incursions.neutral_land(nation):
			blocked |= set(incursions.neutral_land(nation))
		if goal_id in blocked:
			return float("inf")
		visited = {start_id}
		frontier = [start_id]
		hops = 0
		while frontier:
			hops += 1
			nxt = []
			for current in frontier:
				province = sim.game_map.get_province_by_id(current)
				for neighbor in (province or {}).get("nearby_provinces", []):
					if neighbor in visited or neighbor in blocked:
						continue
					visited.add(neighbor)
					if sim._is_water_province(sim.game_map.get_province_by_id(neighbor)):
						continue
					if neighbor == goal_id:
						return hops
					nxt.append(neighbor)
			frontier = nxt
		return float("inf")

	def _generate_equipment_requests(self):
		"""Armed units short of weapons that can't draw them where they stand."""
		root = self.simulation._get_root_nation_tag(self.nation)
		requests = []
		for unit in self._iter_nation_units() or []:
			short = self._unit_shortfall(unit)
			if not short:
				continue
			province = self._get_province_object(unit.location)
			own = province is not None and self.simulation._get_root_nation_tag(getattr(province, "controller", None)) == root
			for kind in sorted(short):
				need = short[kind]
				if own:
					need -= self._province_kind_stock(province, kind)      # it draws from there
				need -= self._equipment_on_the_way(self.manual_logistics_assignments, "destination_unit_id", str(unit.id), kind)
				if need > 0:
					requests.append({"unit_id": unit.id, "location": unit.location, "kind": kind, "requested": need})
		return sorted(requests, key=lambda r: (self.priority_rank("unit", r["unit_id"]), -r["requested"], str(r["unit_id"])))

	def _plan_equipment(self):
		"""Daily: columns take weapons from hubs to units short of them; trains bring weapons
		to the hubs that can't cover what their units ask for."""
		requests = self._generate_equipment_requests() if self.logistics_hubs else []
		if not requests:
			return 0
		hubs = sorted(self.logistics_hubs)
		stock = {(h, k): self._province_kind_stock(self._get_province_object(h), k) for h in hubs for k in KINDS}
		for a in self.manual_logistics_assignments:
			if self._assignment_is_open(a) and a.get("phase") == "to_source":
				for kind, n in (a.get("equipment_target") or {}).items():
					key = (a.get("source_province_id"), kind)
					if key in stock:
						stock[key] -= int(n or 0)
		columns = self._available_logistics_units_for_planning()
		hub_short = {}
		created = 0
		for request in requests:
			need, kind, unit_id = request["requested"], request["kind"], str(request["unit_id"])
			# A column already heading for the unit takes them along.
			for a in self.manual_logistics_assignments:
				key = (a.get("source_province_id"), kind)
				if (need > 0 and self._assignment_is_open(a) and a.get("phase") == "to_source"
						and a.get("destination_unit_id") == unit_id and stock.get(key, 0) > 0
						and self._column_can_reach(a, request["location"])):
					take = min(need, stock[key])
					target = a.setdefault("equipment_target", {})
					target[kind] = int(target.get(kind, 0) or 0) + take
					stock[key] -= take
					need -= take
			if need > 0 and columns:
				best = None
				for idx, column in enumerate(columns):
					for hub_id in hubs:
						if stock.get((hub_id, kind), 0) <= 0:
							continue
						trip = (self._column_hops(column.location, hub_id, column.nation)
								+ self._column_hops(hub_id, request["location"], column.nation))
						if trip != float("inf") and (best is None or trip < best[0]):
							best = (trip, idx, hub_id)
				if best is not None:
					_, idx, hub_id = best
					column = columns[idx]
					take = min(need, stock[(hub_id, kind)])
					if self.create_manual_logistics_supply_assignment(
							column.id, hub_id, 0, destination_unit_id=request["unit_id"], created_by="planner",
							equipment={kind: take}):
						columns.pop(idx)
						stock[(hub_id, kind)] -= take
						need -= take
						created += 1
			if need > 0:
				hub_id, _ = self._nearest_hub(request["location"], hubs)
				if hub_id is not None:
					hub_short[(hub_id, kind)] = hub_short.get((hub_id, kind), 0) + need
		created += self._plan_hub_equipment(hub_short)
		return created

	def _column_can_reach(self, assignment, location):
		column = self._get_unit(assignment.get("logistics_unit_id"))
		return column is not None and self._column_hops(
			assignment.get("source_province_id"), location, column.nation) != float("inf")

	def _province_spare_equipment(self, province_id, kind):
		"""Pieces a province can send away: its store less what our units there still lack."""
		province = self._get_province_object(province_id)
		if province is None or getattr(province, "controller", None) not in self.served_nation_tags():
			return 0
		held = self._province_kind_stock(province, kind)
		if held <= 0:
			return 0
		lacking = sum(self._unit_shortfall(u).get(kind, 0) for u in self._units_short_at(province_id, kind))
		return max(0, held - lacking)

	def _plan_hub_equipment(self, hub_short):
		"""Trains bring weapons to hubs from the richest store the rails reach."""
		created = 0
		trains = None
		for (hub_id, kind), need in sorted(hub_short.items(), key=lambda kv: (-kv[1], kv[0])):
			need -= self._equipment_on_the_way(self.manual_train_assignments, "destination_province_id", hub_id, kind)
			if need <= 0:
				continue
			if trains is None:
				trains = self._available_trains_for_planning()
			sources = sorted(((self._province_spare_equipment(p, kind), p) for p, _, _ in self.provinces if p != hub_id),
							 key=lambda sp: (-sp[0], sp[1]))
			for spare, source in sources:
				if need <= 0 or not trains or spare <= 0:
					break
				if not self._rail_path_exists(source, hub_id):
					continue
				choice = None
				for idx, train in enumerate(trains):
					location = getattr(train, "location", None)
					if location != source and not self._rail_path_exists(location, source):
						continue
					hops = self._distance_hops(location, source)
					if choice is None or hops < choice[1]:
						choice = (idx, hops)
				if choice is None:
					continue
				train = trains[choice[0]]
				take = min(need, spare)
				assignment = self.create_manual_train_supply_assignment(
					train.id, source, hub_id, 0, created_by="planner", equipment={kind: take})
				if assignment is not None:
					trains.pop(choice[0])
					need -= assignment["equipment_target"].get(kind, 0)
					created += 1
		return created
