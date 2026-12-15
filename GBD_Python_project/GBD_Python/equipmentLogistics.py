"""Weapons in the logistics system: rifles and guns carried like supply and ammo.

Infantry, cavalry and artillery arm themselves from the stores of the own province they stand
in (combat.arm_units). A unit standing where there are none asks the logistics planner, as it
does for supply and ammo:

- a supply column takes the weapons from a logistics hub holding them to the unit and hands
  them over (a column already heading there takes them along);
- what no hub holds, trains bring to the hub nearest the unit from the richest store the rails
  reach (an army base, warehouse, fort or arms works: where weapons are bought or made).

Weapons are asked for by key: a kind (combat.WEAPON_KINDS: "arms", rifles and pistols, one a
man; "guns", artillery, one for every combat.MEN_PER_GUN gunners), loading the best of the kind
the source holds, or one weapon by its equipment id as a string ("14"), for a unit whose
player chose it (unit.preferred_equipment; the unit then leaves what it replaces in the store
where it stands). The player can also order weapons for a unit (order_weapons). An order (a
train or column assignment dict) carries:

    equipment_target     {key: pieces still to load}
    equipment_loaded     {equipment id (str): pieces loaded}
    equipment_delivered  {equipment id (str): pieces handed over or stored}

and the carrier holds them in equipment_cargo {equipment id: pieces}. They share the room of
ammo (a train's ammoCapacity) or of everything (a column's logistics_value), by WEIGHT.
"""
from combat import ARMED_TYPES, MEN_PER_GUN, MILITIA_TYPE, WEAPON_KINDS, preferred_weapon, weapon_kind, weapons_needed
from equipment import add_stock, remove_stock

KINDS = WEAPON_KINDS
KIND_NAMES = {"arms": "rifles", "guns": "guns"}
# Room a piece takes on a carrier, in supply/ammo points.
WEIGHT = {1: 1, 2: 20, 3: 100, 4: 1, 5: 1}


class EquipmentLogisticsMixin:
	"""Mixed into simulation.logisticsManager."""

	# --- Weapons and stores ----------------------------------------------------------------

	def _equipment_types(self):
		return getattr(self.simulation, "equipment_types", None) or {}

	def _kind_of(self, equipment_id):
		return weapon_kind(self._equipment_types().get(int(equipment_id)))

	def _key_kind(self, key):
		"""The kind a request key is for: the key itself, or the kind of the weapon it names."""
		return key if key in KINDS else self._kind_of(key)

	def _matches(self, equipment_id, key):
		if key in KINDS:
			return self._kind_of(equipment_id) == key
		return int(equipment_id) == int(key)

	def key_name(self, key):
		"""'rifles', 'guns' or the weapon's name."""
		if key in KINDS:
			return KIND_NAMES[key]
		eq = self._equipment_types().get(int(key))
		return eq.name if eq is not None else f"weapon {key}"

	def _piece_weight(self, equipment_id):
		eq = self._equipment_types().get(int(equipment_id))
		return WEIGHT.get(getattr(eq, "type", None), 1)

	def _cargo_weight(self, carrier):
		return sum(self._piece_weight(e) * n for e, n in (getattr(carrier, "equipment_cargo", None) or {}).items())

	def _province_kind_stock(self, province, key):
		"""Pieces of a kind (or of one weapon) stored in the province's buildings."""
		if province is None:
			return 0
		return sum(n for e, n in province.equipment.items() if n > 0 and self._matches(e, key))

	def _our_province_ids(self):
		"""Every province we hold now, occupied land included."""
		served = set(self.served_nation_tags())
		return sorted(p.province_id for p in getattr(self.simulation.game_map, "provinceObjects", [])
					  if getattr(p, "controller", None) in served)

	def _our_stock(self, key):
		"""Pieces of a key stored anywhere in the land we plan for."""
		served = self.served_nation_tags()
		total = 0
		for province_id in self._our_province_ids():
			province = self._get_province_object(province_id)
			if province is not None and getattr(province, "controller", None) in served:
				total += self._province_kind_stock(province, key)
		return total

	def _unit_wants(self, unit):
		"""[(key, pieces)] the unit wants brought: its chosen weapon until every man (or gun)
		has it, else whatever of the kind it lacks. With its chosen weapon nowhere in our
		stores, the unarmed men ask for any rifle."""
		short = self._unit_shortfall(unit)
		if not short and not getattr(unit, "preferred_equipment", None):
			return []
		wants = []
		for kind, need in sorted(weapons_needed(unit).items()):
			preferred = preferred_weapon(unit, kind)
			lacking = short.get(kind, 0)
			if preferred is not None and preferred in self._equipment_types():
				missing = need - int(unit.equipment.get(preferred, 0) or 0)
				if missing > 0 and self._our_stock(str(preferred)) + self._equipment_on_the_way(
						self.manual_logistics_assignments, "destination_unit_id", str(unit.id), str(preferred)) > 0:
					wants.append((str(preferred), missing))
					continue
			if lacking > 0:
				wants.append((kind, lacking))
		return wants

	def _unit_shortfall(self, unit):
		"""{kind: pieces the unit lacks} for infantry, cavalry, artillery and militia."""
		combat = getattr(self.simulation, "combat", None)
		if combat is None or getattr(unit, "type", None) not in ARMED_TYPES or not combat.can_fight(unit):
			return {}
		types = self._equipment_types()
		short = {}
		for kind, need in weapons_needed(unit).items():
			carried = sum(n for e, n in unit.equipment.items() if n > 0 and weapon_kind(types.get(e)) == kind)
			if need - carried > 0:
				short[kind] = need - carried
		return short

	def _equipment_on_the_way(self, assignments, field, value, key):
		"""Pieces of a key open orders are still bringing to a unit or hub (asking for a kind
		counts the weapons of that kind ordered by name too)."""
		total = 0
		for a in assignments:
			if not self._assignment_is_open(a) or a.get(field) != value:
				continue
			for target, n in (a.get("equipment_target") or {}).items():
				if target == key or (key in KINDS and target not in KINDS and self._kind_of(target) == key):
					total += int(n or 0)
			delivered = a.get("equipment_delivered") or {}
			total += sum(n - int(delivered.get(e, 0) or 0) for e, n in (a.get("equipment_loaded") or {}).items()
						 if self._matches(e, key))
		return max(0, total)

	def equipment_coming_to(self, unit_id, key=None):
		"""Pieces of one key open column orders are bringing to a unit."""
		if key is not None:
			return self._equipment_on_the_way(self.manual_logistics_assignments, "destination_unit_id", str(unit_id), key)
		return self.equipment_coming_by_kind(unit_id)

	def equipment_coming_by_kind(self, unit_id):
		"""{kind: pieces} open column orders are bringing to a unit (for the HQ window)."""
		unit_id = str(unit_id)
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
			best = sorted((e for e, n in province.equipment.items() if n > 0 and self._matches(e, kind)),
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
			combat = getattr(self.simulation, "combat", None)
			if unit is not None and combat is not None:
				combat.arm_unit(unit)          # a chosen weapon replaces the old ones at once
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
		return sorted(units, key=lambda u: (u.type == MILITIA_TYPE, str(u.id)))     # the army first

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
		clean = {}
		for key, count in (equipment or {}).items():
			key = str(key)
			if (key in KINDS or (key.isdigit() and self._kind_of(key) is not None)) and int(count or 0) > 0:
				clean[key] = clean.get(key, 0) + int(count)
		return clean

	def _source_has_equipment(self, source, equipment):
		province = self._get_province_object(source)
		if province is None or getattr(province, "controller", None) not in self.served_nation_tags():
			return False
		return any(self._province_kind_stock(province, kind) > 0 for kind in equipment)

	def _weapon_sources(self, key):
		"""Provinces a column can load a key at: our hubs and every province of ours whose
		buildings store it (less what our units there still lack)."""
		sources = set(self.logistics_hubs)
		for province_id in self._our_province_ids():
			if self._province_spare_equipment(province_id, key) > 0:
				sources.add(province_id)
		return sorted(sources)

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
		"""Armed units short of weapons (or of their chosen one) that can't draw them where they stand."""
		root = self.simulation._get_root_nation_tag(self.nation)
		requests = []
		for unit in self._iter_nation_units() or []:
			if getattr(unit, "type", None) == MILITIA_TYPE:
				continue                      # militia get weapons the player sends (order_weapons)
			wants = self._unit_wants(unit)
			if not wants:
				continue
			province = self._get_province_object(unit.location)
			own = province is not None and self.simulation._get_root_nation_tag(getattr(province, "controller", None)) == root
			for key, need in wants:
				if own:
					need -= self._province_kind_stock(province, key)      # it draws from there
				need -= self._equipment_on_the_way(self.manual_logistics_assignments, "destination_unit_id", str(unit.id), key)
				if need > 0:
					requests.append({"unit_id": unit.id, "location": unit.location, "kind": key, "requested": need})
		return sorted(requests, key=lambda r: (self.priority_rank("unit", r["unit_id"]), -r["requested"], str(r["unit_id"])))

	def _plan_equipment(self):
		"""Daily: columns take weapons from hubs to units short of them; trains bring weapons
		to the hubs that can't cover what their units ask for."""
		requests = self._generate_equipment_requests()
		if not requests:
			return 0
		hubs = sorted(self.logistics_hubs)
		keys = sorted({r["kind"] for r in requests})
		sources = {k: self._weapon_sources(k) for k in keys}
		stock = {(h, k): self._province_kind_stock(self._get_province_object(h), k) for k in keys for h in sources[k]}
		for a in self.manual_logistics_assignments:
			if self._assignment_is_open(a) and a.get("phase") == "to_source":
				for kind, n in (a.get("equipment_target") or {}).items():
					key = (a.get("source_province_id"), kind)
					if key in stock:
						stock[key] -= int(n or 0)
		columns = self._available_logistics_units_for_planning()
		hub_short = {}
		left_over = []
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
					for hub_id in sources[kind]:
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
				# Trains stock the nearest hub only if a column can march on from it to the unit.
				unit = self._get_unit(request["unit_id"])
				hub_id = self._nearest_hub(request["location"], hubs)[0] if hubs else None
				if (hub_id is not None and unit is not None
						and self._column_hops(hub_id, unit.location, unit.nation) == float("inf")):
					hub_id = None
				left_over.append((request, need, hub_id))
				if hub_id is not None:
					hub_short[(hub_id, kind)] = hub_short.get((hub_id, kind), 0) + need
		unmet = self._plan_hub_equipment(hub_short)
		created += self._hub_orders_made
		# What the trains can't bring, ships land at the port nearest each unit.
		port_short = {}
		for request, need, hub_id in left_over:
			kind = request["kind"]
			if hub_id is not None:
				need = min(need, unmet.get((hub_id, kind), 0))
				if need > 0:
					unmet[(hub_id, kind)] -= need
			unit = self._get_unit(request["unit_id"])
			port = self._drop_port(unit) if need > 0 and unit is not None else None
			if port is not None:
				port_short[(port, kind)] = port_short.get((port, kind), 0) + need
		created += len(self._plan_ship_equipment(port_short))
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
		lacking = sum(self._unit_shortfall(u).get(self._key_kind(kind), 0)      # militia hold nothing back
					  for u in self._units_short_at(province_id, self._key_kind(kind)) if u.type != MILITIA_TYPE)
		return max(0, held - lacking)

	def _plan_hub_equipment(self, hub_short):
		"""Trains bring weapons to hubs from the richest store the rails reach. Returns
		{(hub, key): pieces still wanted} (orders made in self._hub_orders_made)."""
		created = 0
		unmet = {}
		trains = None
		for (hub_id, kind), need in sorted(hub_short.items(), key=lambda kv: (-kv[1], kv[0])):
			need -= self._equipment_on_the_way(self.manual_train_assignments, "destination_province_id", hub_id, kind)
			need -= self._province_kind_stock(self._get_province_object(hub_id), kind)   # a column fetches those
			if need <= 0:
				continue
			if trains is None:
				trains = self._available_trains_for_planning()
			sources = sorted(((self._province_spare_equipment(p, kind), p) for p in self._our_province_ids() if p != hub_id),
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
			if need > 0:
				unmet[(hub_id, kind)] = need
		self._hub_orders_made = created
		return unmet

	# --- The player's orders -----------------------------------------------------------------

	def weapons_wanted(self, unit, key):
		"""Pieces of a key the unit still lacks: of its kind, or of one weapon until every man
		(or gun) has it."""
		kind = self._key_kind(key)
		need = weapons_needed(unit).get(kind, 0)
		if key in KINDS:
			return self._unit_shortfall(unit).get(kind, 0)
		return max(0, need - int(unit.equipment.get(int(key), 0) or 0))

	def order_weapons(self, unit_id, key, count=None):
		"""The player sends weapons to a unit: a column from the hub holding them (the nearest
		trip, a free one first), else a train from the richest store the rails reach to the
		hub nearest the unit. Returns (ok, text)."""
		unit = self._get_unit(unit_id)
		key = str(key)
		if unit is None or self._key_kind(key) is None:
			return False, "Nothing to send."
		name = self.key_name(key)
		want = self.weapons_wanted(unit, key) if count is None else int(count)
		want -= self._equipment_on_the_way(self.manual_logistics_assignments, "destination_unit_id", str(unit.id), key)
		if want <= 0:
			return False, f"{unit.name} has (or is getting) all the {name} it needs."
		hubs = sorted(self.logistics_hubs)
		sources = self._weapon_sources(key)
		columns = sorted((u for u in self._iter_nation_units() or [] if getattr(u, "type", None) == 4),
						 key=lambda c: (self._logistics_unit_busy(c.id), not self._is_logistics_unit_automatic(c), str(c.id)))
		best = None
		for column in columns:
			busy = self._logistics_unit_busy(column.id)
			for hub_id in sources:
				held = self._province_kind_stock(self._get_province_object(hub_id), key)
				if held <= 0:
					continue
				trip = (self._column_hops(column.location, hub_id, column.nation)
						+ self._column_hops(hub_id, unit.location, column.nation))
				if trip != float("inf") and (best is None or (busy, trip) < best[0]):
					best = ((busy, trip), column, hub_id, held)
		if best is not None:
			_, column, hub_id, held = best
			take = min(want, held)
			order = self.create_manual_logistics_supply_assignment(
				column.id, hub_id, 0, destination_unit_id=unit.id, created_by="player", equipment={key: take})
			if order is not None:
				return True, (f"{column.name} takes {take:,} {name} from {self._place(hub_id)} to {unit.name}.")
		# No hub has them within a march: a train brings them to the hub nearest the unit.
		hub_id, _ = self._nearest_hub(unit.location, hubs) if hubs else (None, None)
		if hub_id is None:
			shipped = self._order_weapons_by_ship(unit, key, want, name)
			if shipped is not None:
				return shipped
			if not columns:
				return False, f"We have no supply column to carry {name}, and no logistics hub for a train to bring them to."
			return False, (f"No column can march to {unit.name} from where we store {name}, and we have no "
						   "logistics hub for a train to bring them to.")
		trains = [self._get_train(t) for t in sorted(self.trains)]
		trains = sorted((t for t in trains if t is not None),
						key=lambda t: (self._train_busy(t.id), getattr(t, "status", 0) != 0, str(t.id)))
		sources = sorted(((self._province_spare_equipment(p, key), p) for p in self._our_province_ids() if p != hub_id),
						 key=lambda sp: (-sp[0], sp[1]))
		for spare, source in sources:
			if spare <= 0:
				break
			if not self._rail_path_exists(source, hub_id):
				continue
			for train in trains:
				location = getattr(train, "location", None)
				if location != source and not self._rail_path_exists(location, source):
					continue
				order = self.create_manual_train_supply_assignment(
					train.id, source, hub_id, 0, created_by="player", equipment={key: min(want, spare)})
				if order is not None:
					return True, (f"Train {train.id} brings {min(want, spare):,} {name} from {self._place(source)} "
								  f"to the hub at {self._place(hub_id)}; a column takes them on from there.")
		shipped = self._order_weapons_by_ship(unit, key, want, name)
		if shipped is not None:
			return shipped
		if not columns:
			return False, f"We have no supply column to take {name} to {unit.name}."
		return False, f"No store we hold has {name} that a column, a train or a ship can bring to {unit.name}."

	def _order_weapons_by_ship(self, unit, key, want, name):
		"""A cargo task force ships the weapons to our port nearest the unit (only while the
		player commands the navy). (ok, text) or None if no ship can."""
		navy = self._navy()
		if navy is None or not navy.player_controls_navy(self.simulation._get_root_nation_tag(unit.nation)):
			return None
		port = self._drop_port(unit)
		if port is None:
			return None
		if self._province_kind_stock(self._get_province_object(port), key) > 0:
			return False, f"{name.capitalize()} wait at {self._place(port)}: a column has to take them on to {unit.name}."
		made = self._plan_ship_equipment({(port, key): want}, player=True)
		if not made:
			return None
		order, tf, source, port, take = made[0]
		return True, (f"{tf.name} ships {take:,} {name} from {self._place(source)} to {self._place(port)}; "
					  "a column takes them on from there.")

	def _place(self, province_id):
		province = self._get_province_object(province_id)
		return getattr(province, "name", None) or str(province_id)

	# --- By ship -------------------------------------------------------------------------------
	# Weapons aboard a cargo ship: ship.equipment_cargo {equipment id: pieces} and
	# ship.weapons_tons (their weight, which takes room in the hold: navy.Ship.cargo_room).

	def _tf_load_equipment(self, tf, province, assignment, budget_tons):
		"""Stow the order's weapons in the task force's holds, within the hour's handling.
		Returns (tons used, pieces). A key stays wanted while the port has more of it and the
		hour ran out; otherwise the ship goes with what it got."""
		navy = self._navy()
		wanted = assignment.get("equipment_target") or {}
		if navy is None or province is None or not any(wanted.values()):
			return 0, 0
		types = self._equipment_types()
		loaded = assignment.setdefault("equipment_loaded", {})
		carriers = navy.carriers(tf)
		used = pieces = 0
		for key in sorted(wanted):
			need = int(wanted.get(key, 0) or 0)
			best = sorted((e for e, n in province.equipment.items() if n > 0 and self._matches(e, key)),
						  key=lambda e: (-types[e].dd - types[e].ad, e))
			out_of_time = False
			for eq_id in best:
				tons_each = self._piece_weight(eq_id) / 10.0
				for ship in carriers:
					if need <= 0:
						break
					fits = int(min(ship.cargo_room(), budget_tons - used) // tons_each)
					if fits <= 0:
						out_of_time = out_of_time or budget_tons - used < tons_each
						continue
					taken = province.remove_equipment(eq_id, min(need, fits))
					if taken <= 0:
						break
					cargo = ship.__dict__.setdefault("equipment_cargo", {})
					add_stock(cargo, eq_id, taken)
					ship.weapons_tons = getattr(ship, "weapons_tons", 0) + taken * tons_each
					loaded[str(eq_id)] = loaded.get(str(eq_id), 0) + taken
					used += taken * tons_each
					need -= taken
					pieces += taken
			more_there = any(n > 0 and self._matches(e, key) for e, n in province.equipment.items())
			wanted[key] = need if (need > 0 and out_of_time and more_there) else 0
		return used, pieces

	def _tf_unload_equipment(self, tf, province, assignment):
		"""Land the weapons the order loaded: into the port's stores, else to our units there
		short of them; what can't go stays aboard (stowed at the next store)."""
		navy = self._navy()
		loaded = assignment.get("equipment_loaded") or {}
		if navy is None or province is None or not loaded:
			return 0
		delivered = assignment.setdefault("equipment_delivered", {})
		landed = 0
		for key in sorted(loaded, key=int):
			eq_id = int(key)
			left = int(loaded[key]) - int(delivered.get(key, 0) or 0)
			for ship in navy.carriers(tf):
				cargo = getattr(ship, "equipment_cargo", None) or {}
				count = min(left, int(cargo.get(eq_id, 0) or 0))
				if count <= 0:
					continue
				moved = province.add_equipment(eq_id, count)
				if moved < count:
					for unit in self._units_short_at(tf.location, self._kind_of(eq_id)):
						give = min(count - moved, self._unit_shortfall(unit).get(self._kind_of(eq_id), 0))
						add_stock(unit.equipment, eq_id, give)
						moved += give
				self._take_from_ship(ship, eq_id, moved)
				delivered[key] = delivered.get(key, 0) + moved
				left -= moved
				landed += moved
		if landed:
			self._debug(f"Ship order {assignment.get('assignment_id')} landed {landed} weapons")
		return landed

	def _take_from_ship(self, ship, eq_id, count):
		moved = remove_stock(ship.equipment_cargo, eq_id, count)
		ship.weapons_tons = max(0.0, getattr(ship, "weapons_tons", 0) - moved * self._piece_weight(eq_id) / 10.0)
		if not ship.equipment_cargo:
			ship.weapons_tons = 0.0
		return moved

	def _tf_stow_leftover_equipment(self, tf, province):
		navy = self._navy()
		if navy is None or province is None:
			return 0
		stowed = 0
		for ship in navy.carriers(tf):
			for eq_id in sorted(getattr(ship, "equipment_cargo", None) or {}):
				stored = province.add_equipment(eq_id, ship.equipment_cargo.get(eq_id, 0))
				stowed += self._take_from_ship(ship, eq_id, stored)
		return stowed

	def _drop_port(self, unit, key=None):
		"""Our port nearest the unit by a column's march: where ships land its weapons."""
		navy = self._navy()
		if navy is None:
			return None
		served = self.served_nation_tags()
		best = None
		for province_id in self._our_province_ids():
			if not navy.is_port(province_id):
				continue
			province = self._get_province_object(province_id)
			if province is None or getattr(province, "controller", None) not in served:
				continue
			if province.equipment_storage_building() is None:
				continue
			hops = self._column_hops(province_id, unit.location, unit.nation)
			if hops != float("inf") and (best is None or (hops, province_id) < best):
				best = (hops, province_id)
		return best[1] if best else None

	def _weapon_ports(self, key, exclude):
		"""{our home port: pieces of key it can spare}, less what open ship orders will load there."""
		navy = self._navy()
		spare = {}
		for province_id in self._our_province_ids():
			if province_id == exclude or not navy.is_port(province_id):
				continue
			if navy.port_standing(self.nation, province_id) != naval_home():
				continue
			have = self._province_spare_equipment(province_id, key)
			if have > 0:
				spare[province_id] = have
		for a in self._ship_orders():
			if self._assignment_is_open(a) and a.get("phase") in ("to_source", "loading"):
				source = a.get("source_province_id")
				if source in spare:
					spare[source] -= int((a.get("equipment_target") or {}).get(key, 0) or 0)
		return {p: v for p, v in spare.items() if v > 0}

	def _plan_ship_equipment(self, port_short, player=False):
		"""Cargo ships bring weapons to the ports nearest the units that need them, from the
		ports that hold them: on ships already bound there, then on their own. Returns the
		orders made."""
		navy = self._navy()
		if navy is None or not port_short:
			return []
		made = []
		tfs = None
		for (port, key), need in sorted(port_short.items(), key=lambda kv: (-kv[1], kv[0])):
			need -= self._equipment_on_the_way(self._ship_orders(), "destination_province_id", port, key)
			need -= self._province_kind_stock(self._get_province_object(port), key)
			if need <= 0:
				continue
			spare = self._weapon_ports(key, port)
			for a in self._ship_orders():
				if need <= 0:
					break
				if (self._assignment_is_open(a) and a.get("phase") == "to_source"
						and a.get("destination_province_id") == port and spare.get(a.get("source_province_id"), 0) > 0):
					take = min(need, spare[a["source_province_id"]])
					target = a.setdefault("equipment_target", {})
					target[key] = int(target.get(key, 0) or 0) + take
					spare[a["source_province_id"]] -= take
					need -= take
			if tfs is None:
				tfs = self._available_cargo_tfs()
				if player:
					tfs += [tf for tf in self.cargo_task_forces()
							if tf not in tfs and not tf.route and tf.status in naval_in_port()
							and self.ship_order_of(tf.id) is None and navy.cargo_room_points(tf) > 0]
			while need > 0 and tfs:
				trip = self._best_ship_trip(tfs, {p: v for p, v in spare.items() if v > 0}, port)
				if trip is None:
					break
				_, idx, source = trip
				tf = tfs.pop(idx)
				take = min(need, spare[source])
				order = self.create_ship_supply_assignment(tf.id, source, port, 0, created_by="player" if player else "planner",
															equipment={key: take})
				if order is not None and order.get("equipment_target"):
					spare[source] -= take
					need -= take
					made.append((order, tf, source, port, take))
		return made


def naval_home():
	import navy as naval
	return naval.HOME


def naval_in_port():
	import navy as naval
	return naval.IN_PORT
