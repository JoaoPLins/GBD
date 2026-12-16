"""Cargo task forces in the logistics system: the ship side of logisticsManager.

A cargo task force (navy.TaskForce, mission "cargo") that is automatic works for its nation's
logistics planner like a train: the planner gives it an order from a port with supply (or ammo)
to spare to a hub on the water that needs it, after the trains have taken what they can. The
order runs every hour (execute_ship_assignments_tick):

    to_source -> loading -> to_destination -> unloading -> done

It sails with the navy's own orders (NavyManager.order_move), so coal, draft and enemy ports
apply. In port it loads and unloads at the port's pace (NavyManager.handling_tons: fast at a
berth of a big port, slow at anchor). The player takes a task force off the planner by sailing
it or working its cargo by hand (NavyManager.take_over), which ends its order.

Orders are dicts in logisticsManager.manual_ship_assignments, with the same keys as train orders
(source_province_id, destination_province_id, target_amount, loaded_amount, delivered_amount,
ammo_target, ammo_loaded, ammo_delivered, phase, status, created_by) and tf_id.
"""
import navy as naval

SHIP_WAIT_HOURS = 48          # a ship waits this long at an empty source before it gives up
MIN_FUEL_SHARE = 0.5          # the planner sends only task forces with this much of their bunkers


class ShipLogisticsMixin:
	"""Mixed into simulation.logisticsManager."""

	# --- State ---------------------------------------------------------------------------

	def _ship_orders(self):
		if not hasattr(self, "manual_ship_assignments"):
			self.manual_ship_assignments = []
			self._ship_assignment_counter = 0
		return self.manual_ship_assignments

	def _next_ship_assignment_id(self):
		self._ship_orders()
		self._ship_assignment_counter = getattr(self, "_ship_assignment_counter", 0) + 1
		return f"{self.nation}-SHIP-{self._ship_assignment_counter}"

	def _navy(self):
		return getattr(self.simulation, "navy", None) if self.simulation is not None else None

	def _root_of(self, tag):
		getter = getattr(self.simulation, "_get_root_nation_tag", None)
		return getter(tag) if getter else tag

	def cargo_task_forces(self):
		"""The cargo task forces of this nation (and its states)."""
		navy = self._navy()
		if navy is None:
			return []
		return [tf for tf in sorted(navy.task_forces.values(), key=lambda t: t.number)
				if tf.mission == "cargo" and self._root_of(tf.nation) == self.nation]

	def ship_order_of(self, tf_id):
		for assignment in self._ship_orders():
			if self._assignment_is_open(assignment) and assignment.get("tf_id") == str(tf_id):
				return assignment
		return None

	def _available_cargo_tfs(self):
		"""Automatic cargo task forces lying in an own port with room, coal and crew, and no order."""
		navy = self._navy()
		tfs = []
		for tf in self.cargo_task_forces():
			if not getattr(tf, "automatic", True) or tf.cargo_mode or tf.route:
				continue
			if tf.status not in naval.IN_PORT or navy.port_standing(tf.nation, tf.location) != naval.HOME:
				continue
			if self.ship_order_of(tf.id) is not None or navy.cargo_room_points(tf) <= 0:
				continue
			ships = navy.tf_ships(tf)
			if any(not s.can_sail() for s in ships):
				continue
			if any(s.fuelCapacity and s.fuel < s.fuelCapacity * MIN_FUEL_SHARE for s in ships if not s.issailboat):
				continue
			tfs.append(tf)
		return tfs

	# --- Orders --------------------------------------------------------------------------

	def create_ship_supply_assignment(self, tf_id, source_province_id, destination_province_id, amount,
									  created_by="planner", ammo=0, equipment=None):
		"""A cargo task force carries supply (amount) and ammo from one port to another. The
		planner may use only automatic task forces; a player order takes it off the planner."""
		navy = self._navy()
		tf = navy.task_forces.get(str(tf_id)) if navy is not None else None
		if tf is None or tf.mission != "cargo":
			self._debug(f"Ship order rejected: {tf_id} is no cargo task force")
			return None
		if created_by != "player" and not getattr(tf, "automatic", True):
			self._debug(f"Ship order rejected: {tf.name} is under player control")
			return None
		source, destination = int(source_province_id), int(destination_province_id)
		if source == destination or not navy.is_port(source) or not navy.is_port(destination):
			self._debug(f"Ship order rejected: {source}->{destination} is not port to port")
			return None
		if navy.port_standing(tf.nation, source) != naval.HOME:
			self._debug(f"Ship order rejected: {tf.name} can't load at {source}")
			return None
		if navy.port_standing(tf.nation, destination) not in (naval.HOME, naval.ALLIED):
			self._debug(f"Ship order rejected: {tf.name} can't unload at {destination}")
			return None
		if navy.path(tf, source) is None or navy.path(tf, destination, start=source) is None:
			self._debug(f"Ship order rejected: no way by water for {tf.name} {source}->{destination}")
			return None
		room = navy.cargo_room_points(tf)
		amount = min(max(0, int(amount or 0)), room)
		ammo = min(max(0, int(ammo or 0)), room - amount)
		equipment = self._clean_equipment_request(equipment)
		if equipment and (room - amount - ammo <= 0 or not self._source_has_equipment(source, equipment)):
			equipment = {}
		if amount <= 0 and ammo <= 0 and not equipment:
			self._debug(f"Ship order rejected: nothing to carry or no room on {tf.name}")
			return None
		if created_by == "player":
			self.release_task_force(tf.id)
			tf.automatic = False
		assignment = {
			"assignment_id": self._next_ship_assignment_id(),
			"assignment_type": "ship_supply",
			"created_by": created_by,
			"tf_id": str(tf.id),
			"source_province_id": source,
			"destination_province_id": destination,
			"target_amount": amount,
			"loaded_amount": 0,
			"delivered_amount": 0,
			"ammo_target": ammo,
			"ammo_loaded": 0,
			"ammo_delivered": 0,
			"equipment_target": equipment,
			"equipment_loaded": {},
			"equipment_delivered": {},
			"wait_hours": 0,
			"phase": "to_source",
			"status": "planned",
		}
		tf.cargo_mode = None
		self._ship_orders().append(assignment)
		self._debug(f"Ship order {assignment['assignment_id']}: {tf.name} {source}->{destination} "
					f"supply={amount} ammo={ammo}")
		return assignment

	def release_task_force(self, tf_id):
		"""End the task force's open order where it is (the player took it over)."""
		self._cancel_open_assignments_for(self._ship_orders(), "tf_id", tf_id, "taken-over-by-player")

	# --- Planning ------------------------------------------------------------------------

	def _ports_with_spare(self, what="supply"):
		"""{own port: supply (or ammo) it can give ships}: above its target and the buffer for
		supply, above its ammo target for ammo; less what open ship orders will still load there."""
		navy = self._navy()
		spare = {}
		for province_id, _, _ in self.provinces:
			if not navy.is_port(province_id) or navy.port_standing(self.nation, province_id) != naval.HOME:
				continue
			if what == "supply" and province_id in (getattr(self, "chained_gateways", None) or []):
				continue                 # it passes its supply on by rail, not to another port
			province = self._get_province_object(province_id)
			if province is None:
				continue
			if what == "supply":
				target = max(0, int(getattr(province, "target_suply", 0) or 0))
				spare[province_id] = self._province_suply_value(province) - target - self.source_surplus_buffer
			else:
				spare[province_id] = self._province_spare_ammo(province)
		for assignment in self._ship_orders():
			if self._assignment_is_open(assignment) and assignment.get("phase") in ("to_source", "loading"):
				source = assignment.get("source_province_id")
				if source in spare:
					if what == "supply":
						spare[source] -= max(0, assignment["target_amount"] - assignment["loaded_amount"])
					else:
						spare[source] -= max(0, assignment["ammo_target"] - assignment["ammo_loaded"])
		return {p: v for p, v in spare.items() if v > 0}

	def _best_ship_trip(self, tfs, spare, destination):
		"""(hops, tf index, source) of the shortest trip: a task force to a source with spare, then
		on to the destination. None if no task force can make one."""
		navy = self._navy()
		best = None
		for source in sorted(spare):
			if source == destination:
				continue
			for idx, tf in enumerate(tfs):
				leg = navy.path(tf, source)
				if leg is None:
					continue
				on = navy.path(tf, destination, start=source)
				if on is None:
					continue
				hops = len(leg) + len(on)
				if best is None or hops < best[0]:
					best = (hops, idx, source)
		return best

	def _train_trip(self, trains, spare, destination):
		"""(hops, train index, source) of the shortest rail trip a free train can make: to a
		source with spare, then by rail on to the destination. None if no free train can."""
		best = None
		for source in sorted(spare):
			if source == destination or not self._rail_path_exists(source, destination):
				continue
			for idx, train in enumerate(trains):
				room = int(getattr(train, "suplyCapacity", 0) or 0) - int(getattr(train, "suply", 0) or 0)
				location = getattr(train, "location", None)
				if room <= 0 or (location != source and not self._rail_path_exists(location, source)):
					continue
				hops = (0 if location == source else self._distance_hops(location, source)) \
					+ self._distance_hops(source, destination)
				if hops == float("inf"):
					continue
				if best is None or hops < best[0]:
					best = (hops, idx, source)
		return best

	def _warn_no_shipping(self, hubs):
		"""Tell the player, once a month, that hubs on the water wait for cargo ships nobody has."""
		sim = self.simulation
		if sim is None or self.nation != getattr(sim, "player_nation", None):
			return
		month = [getattr(sim, "current_year", 0), getattr(sim, "current_month", 0)]
		if getattr(self, "shipping_warned", None) == month:
			return
		navy = self._navy()
		if any(ship.nation == self.nation and ship.kind == naval.CARGO_SHIP and not ship.civilian
		       and not ship.tf_id and not getattr(ship, "player_hold", False)
		       for ship in navy.ships.values()):
			return  # the navy forms it into a cargo task force today
		self.shipping_warned = month
		names = ", ".join(self._navy().province_name(h) for h in hubs[:3])
		sim.__dict__.setdefault("player_messages", []).append(
			f"No free cargo ship for {names}: form a cargo task force, or requisition a merchant ship in a port window.")

	def _rail_gateway(self, hub_id, hubs):
		"""The port hub on hub_id's railway a ship can bring its supply to, when no hub with spare
		lies on that railway (the nearest by rail); None if a train can already serve it."""
		navy = self._navy()
		stock = self._available_hub_stockpiles_for_planning()
		if any(h != hub_id and stock.get(h, 0) > 0 and self._rail_path_exists(h, hub_id) for h in hubs):
			return None
		ports = [h for h in hubs if h != hub_id and navy.is_port(h) and self._rail_path_exists(h, hub_id)]
		if not ports:
			return None
		return min(ports, key=lambda h: (self._distance_hops(h, hub_id), h))

	def chained_hub_needs(self):
		"""hub_needs, with the need of every hub no train can fill (its railway holds no spare)
		added to the port on its railway, plus the buffer the port keeps before it gives: a ship
		brings it there and a train carries it on (Porto Alegre -> Rio Grande -> Bage)."""
		needs = dict(self.hub_needs())
		hubs = list(self.logistics_hubs)
		passed = set()
		for hub_id in sorted(needs):
			if needs[hub_id] <= 0:
				continue
			gateway = self._rail_gateway(hub_id, hubs)
			if gateway is None or gateway not in needs:
				continue
			needs[gateway] += needs[hub_id]
			passed.add(gateway)
		for gateway in passed:
			province = self._get_province_object(gateway)
			held = self._province_suply_value(province) if province is not None else 0
			needs[gateway] += max(0, self.source_surplus_buffer - held)
		self.chained_gateways = sorted(passed)
		return needs

	def _plan_ship_refills(self, available_trains=None):
		"""After the trains: hubs on the water that still need supply get it from the own port
		with spare that is quickest to reach. A free train that can make the trip by rail takes it;
		a cargo task force only when the trains are busy or the rails don't reach.
		available_trains: the trains the hub refills left free (taken from the list)."""
		navy = self._navy()
		if navy is None:
			return 0
		trains = available_trains if available_trains is not None else []
		tfs = self._available_cargo_tfs()
		needs = self.chained_hub_needs()
		order = sorted((h for h, need in needs.items() if need > 0 and navy.is_port(h)),
					   key=lambda h: (self.priority_rank("province", h), -needs[h]))
		# What the hubs on the water still want once every free cargo ship has sailed: an AI navy
		# short of shipping requisitions merchant ships (navyCommand.ai_requisition).
		self.ship_shortfall = sum(needs[h] for h in order)
		if not tfs and self.ship_shortfall > 0:
			self._warn_no_shipping(order)
		if not tfs and not trains:
			return 0
		spare = self._ports_with_spare("supply")
		created = 0
		for hub_id in order:
			need = needs[hub_id]
			while need > 0 and trains and spare:
				trip = self._train_trip(trains, spare, hub_id)
				if trip is None:
					break
				_, idx, source = trip
				train = trains[idx]
				room = int(getattr(train, "suplyCapacity", 0) or 0) - int(getattr(train, "suply", 0) or 0)
				assignment = self._create_train_assignment_for_plan(train, source, hub_id, min(room, spare[source]))
				if assignment is None:
					break
				trains.pop(idx)
				spare[source] -= assignment["target_amount"]
				if spare[source] <= 0:
					spare.pop(source)
				need -= assignment["target_amount"]
				self.ship_shortfall = max(0, self.ship_shortfall - assignment["target_amount"])
			while need > 0 and tfs:
				trip = self._best_ship_trip(tfs, spare, hub_id)
				if trip is None:
					break
				_, idx, source = trip
				tf = tfs[idx]
				amount = min(navy.cargo_room_points(tf), spare[source])
				assignment = self.create_ship_supply_assignment(tf.id, source, hub_id, amount)
				if assignment is None:
					break
				tfs.pop(idx)
				spare[source] -= assignment["target_amount"]
				if spare[source] <= 0:
					spare.pop(source)
				need -= assignment["target_amount"]
				self.ship_shortfall = max(0, self.ship_shortfall - assignment["target_amount"])
				created += 1
		return created

	def _plan_ship_ammo(self, hub_id, need):
		"""Ammo a hub on the water still needs after the trains: on cargo ships already bound
		there, then on their own. Returns the need left."""
		navy = self._navy()
		if navy is None or need <= 0 or not navy.is_port(hub_id):
			return need
		need -= self._ammo_on_the_way(self._ship_orders(), "destination_province_id", hub_id)
		spare = self._ports_with_spare("ammo")
		for assignment in self._ship_orders():
			if need <= 0:
				return need
			if (self._assignment_is_open(assignment) and assignment.get("phase") == "to_source"
					and assignment.get("destination_province_id") == hub_id):
				tf = navy.task_forces.get(assignment["tf_id"])
				source = assignment["source_province_id"]
				if tf is None:
					continue
				room = navy.cargo_room_points(tf) - assignment["target_amount"] - assignment["ammo_target"]
				take = min(need, max(0, room), spare.get(source, 0))
				if take > 0:
					assignment["ammo_target"] += take
					spare[source] -= take
					need -= take
		tfs = self._available_cargo_tfs()
		trains = self._available_trains_for_planning()
		# Not from a source a free train could bring it from by rail: the trains go first.
		spare = {p: v for p, v in spare.items() if v > 0 and self._train_trip(trains, {p: v}, hub_id) is None}
		while need > 0 and tfs:
			trip = self._best_ship_trip(tfs, {p: v for p, v in spare.items() if v > 0}, hub_id)
			if trip is None:
				break
			_, idx, source = trip
			tf = tfs.pop(idx)
			assignment = self.create_ship_supply_assignment(tf.id, source, hub_id, 0, ammo=min(need, spare[source]))
			if assignment is not None:
				spare[source] -= assignment["ammo_target"]
				need -= assignment["ammo_target"]
		return need

	# --- Running the orders ----------------------------------------------------------------

	def execute_ship_assignments_tick(self):
		for assignment in self._ship_orders():
			if self._assignment_is_open(assignment):
				self._execute_single_ship_assignment_tick(assignment)
		self._land_leftover_cargo()

	def _land_leftover_cargo(self):
		"""An automatic cargo task force lying in a home port with no order lands what is
		left in its holds (a voyage that failed): supply, ammo and weapons go into the port,
		so the ship is free for the next order."""
		navy = self._navy()
		if navy is None:
			return
		for tf in self.cargo_task_forces():
			if not getattr(tf, "automatic", True) or tf.route or tf.cargo_mode:
				continue
			if tf.status not in naval.IN_PORT or navy.port_standing(tf.nation, tf.location) != naval.HOME:
				continue
			if self.ship_order_of(tf.id) is not None:
				continue
			province = self._get_province_object(tf.location)
			if province is None:
				continue
			budget = navy.handling_tons(tf)
			for what in ("ammo", "supply"):
				held = navy.cargo_points(tf, what)
				if held <= 0 or budget <= 0:
					continue
				points, used = navy.unload_cargo(tf, what, held, budget)
				if what == "ammo":
					province.add_ammo(points)
				else:
					province.add_suply(points)
				budget -= used
			self._tf_stow_leftover_equipment(tf, province)

	def _fail_ship_order(self, assignment, reason):
		assignment["status"] = "failed"
		assignment["reason"] = reason
		self._debug(f"Ship order {assignment.get('assignment_id')} failed: {reason}")

	def _sail_for(self, assignment, tf, port):
		"""Keep the task force sailing for the port. False if it can't (the order fails)."""
		navy = self._navy()
		if tf.route and tf.route[-1] == port:
			return True
		if navy.in_battle(tf):
			return True                          # it sails on once the battle is over
		if not navy.order_move(tf.id, port):
			self._fail_ship_order(assignment, navy.refusal or "no-way-by-water")
			return False
		return True

	def _execute_single_ship_assignment_tick(self, assignment):
		navy = self._navy()
		tf = navy.task_forces.get(assignment.get("tf_id")) if navy is not None else None
		if tf is None:
			self._fail_ship_order(assignment, "task-force-gone")
			return
		if assignment.get("created_by") != "player" and not getattr(tf, "automatic", True):
			assignment["status"] = "cancelled"
			assignment["reason"] = "taken-over-by-player"
			return
		assignment["status"] = "active"
		source, destination = assignment["source_province_id"], assignment["destination_province_id"]
		phase = assignment["phase"]

		if phase == "to_source":
			if tf.location != source or tf.status not in naval.IN_PORT:
				if tf.location != source:
					self._sail_for(assignment, tf, source)
				return
			assignment["phase"] = phase = "loading"

		if phase == "loading":
			province = self._get_province_object(source)
			budget = navy.handling_tons(tf)
			if province is None:
				self._fail_ship_order(assignment, "source-missing")
				return
			moved = 0
			self._tf_stow_leftover_equipment(tf, province)
			used, pieces = self._tf_load_equipment(tf, province, assignment, budget)
			budget -= used
			moved += pieces
			for what, target_key, done_key in (("ammo", "ammo_target", "ammo_loaded"),
											   ("supply", "target_amount", "loaded_amount")):
				want = assignment[target_key] - assignment[done_key]
				if want <= 0 or budget <= 0:
					continue
				there = self._province_ammo_value(province) if what == "ammo" else self._province_suply_value(province)
				points, used = navy.load_cargo(tf, what, min(want, there), budget)
				if what == "ammo":
					points = province.take_ammo(points)
				else:
					province.transfer_suply(points)
				assignment[done_key] += points
				budget -= used
				moved += points
			left = (assignment["target_amount"] - assignment["loaded_amount"]
					+ assignment["ammo_target"] - assignment["ammo_loaded"]
					+ sum((assignment.get("equipment_target") or {}).values()))
			if left > 0 and moved <= 0:
				assignment["wait_hours"] = assignment.get("wait_hours", 0) + 1
				if assignment["wait_hours"] < SHIP_WAIT_HOURS:
					return
				if (assignment["loaded_amount"] + assignment["ammo_loaded"] <= 0
						and not any((assignment.get("equipment_loaded") or {}).values())):
					self._fail_ship_order(assignment, "nothing-to-load")
					return
				left = 0                         # go with what it has
				assignment["target_amount"] = assignment["loaded_amount"]
				assignment["ammo_target"] = assignment["ammo_loaded"]
				assignment["equipment_target"] = {}
			if left > 0:
				return
			assignment["phase"] = phase = "to_destination"

		if phase == "to_destination":
			if tf.location != destination or tf.status not in naval.IN_PORT:
				if tf.location != destination:
					self._sail_for(assignment, tf, destination)
				return
			assignment["phase"] = phase = "unloading"

		if phase == "unloading":
			province = self._get_province_object(destination)
			if province is None:
				self._fail_ship_order(assignment, "destination-missing")
				return
			budget = navy.handling_tons(tf)
			self._tf_unload_equipment(tf, province, assignment)     # into the port's stores
			for what, done_key in (("ammo", "ammo_delivered"), ("supply", "delivered_amount")):
				if budget <= 0:
					break
				points, used = navy.unload_cargo(tf, what, navy.cargo_points(tf, what), budget)
				if what == "ammo":
					province.add_ammo(points)
				else:
					province.add_suply(points)
				assignment[done_key] += points
				budget -= used
			if navy.cargo_points(tf, "supply") <= 0 and navy.cargo_points(tf, "ammo") <= 0:
				for ship in navy.carriers(tf):
					ship.cargo = ship.ammo = 0           # no crumbs left in the holds
				assignment["status"] = "completed"
				self._debug(f"Ship order {assignment.get('assignment_id')} completed: {tf.name} delivered "
							f"{assignment['delivered_amount']} supply, {assignment['ammo_delivered']} ammo")
