"""What commanders do with their orders and their posts (mixed into simulation.Simulation).
docs/commander_behaviours.md keeps the list of behaviours, built and planned.

Orders. A move the player gives a unit goes through its commander (order_unit_move). How far
they go along is their trust: half their loyalty plus half (50 + their opinion of the player),
moved by what the order asks of their personality (an aggressive one likes an attack and
dislikes falling back, a defensive one the other way round), by being sent against their own
party, and by being of another party than the player's. With trust 50 or more they march at
once; below it they may:
  * stall: the order waits some hours, with a reason ("the horses need shoeing");
  * lose the order: an opportunist (or anyone with trust under 20) says it never reached
    them; the player hears a day later that nothing moved;
  * refuse it, under 20 trust: the order is dropped, with the reason.
A unit with no commander, or the player's own, obeys. A new order replaces a stalled one.

Border provocations. Monthly, a commander posted beside another government's land whose own
faction that government backs (the Saravistas by Argentina) and doesn't hold power, and who
is an opportunist (or aggressive with loyalty under 40), may stage an incident across the
border (20% a month): shots at a patrol, a raid on an estancia. The neighbour's regard for
their country falls, its influence there rises, and at war the incidents add to its pressure
to intervene. After three incidents in a year, if it regards them at -25 or worse and is the
stronger, it may (35% an incident) go to war to put the commander's faction in power
(regimes.py). Each incident may be traced to them (30%): the government relieves them, or,
when it is the player's army and the player holds the War ministry, the player is told who
it was and decides.
"""
import random

OBEY_TRUST = 50
REFUSE_TRUST = 20
STALL_HOURS = {1: (6, 12), 2: (12, 36), 3: (8, 24), 4: (12, 48)}
LOST_REPORT_HOURS = 24
PERSONALITY_ORDER = {           # (attack, fall back): trust added
	1: (15, -15),               # aggressive
	2: (-15, 10),               # defensive
	3: (0, 0),                  # balanced
	4: (-5, -5),                # opportunist: nothing for nothing
}
OWN_PARTY_ATTACK = -25          # sent against their own party's men
OTHER_PARTY = -10

PROVOKE_CHANCE = 0.20
PROVOKE_REGARD = -10            # each incident, a year, piling up
PROVOKE_INFLUENCE = 5
PROVOKE_PRESSURE = 10
PROVOKE_WINDOW_DAYS = 365
PROVOKE_INCIDENTS = 3
PROVOKE_HOSTILITY = -40
PROVOKE_WAR_CHANCE = 0.35
PROVOKE_TRACED = 0.30

STALL_REASONS = {
	1: ["wants written orders before moving the men", "says the scouts are not back yet"],
	2: ["is fortifying the position and will move once it is done", "waits for the wagons to come up",
		"asks for the order to be confirmed"],
	3: ["says the horses need shoeing", "is waiting for the supply wagons", "is gathering the outposts"],
	4: ["finds the roads too muddy", "is waiting for the pay to arrive", "says the men are sick"],
}
REFUSE_REASONS = {
	1: "calls the order cowardice and holds",
	2: "calls the order reckless and won't risk the men",
	3: "says the order makes no sense and stays put",
	4: "sees nothing to gain in it and stays put",
}
INCIDENTS = ["shots exchanged with a border patrol", "a raid on an estancia across the border",
			 "an officer of theirs taken and roughed up", "cattle driven off from across the border"]


class CommanderSchemesMixin:

	def _schemes_state(self):
		if "stalled_orders" not in self.__dict__:
			self.stalled_orders = {}        # unit id -> {destination, due (tick), reason, commander}
			self.lost_orders = {}           # unit id -> {destination, report (tick), commander}
			self.provocations = []          # {by, at, against, nation, faction, unit, tick, traced, text}
		return self

	# --- Orders ---------------------------------------------------------------------------

	def _commander_name(self, person):
		title = getattr(person, "title", "") or ""
		return f"{title} {person.name} {person.familyName}".strip()

	def _scheme_rng(self, what, *keys):
		return random.Random(f"scheme-{what}-{'-'.join(str(k) for k in keys)}-{self.tick_count}")

	def order_trust(self, unit, destination):
		"""(trust, [(reason, value)]): how far the unit's commander goes along with a move."""
		person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		player = self.people_manager.get_player()
		if person is None or player is None or person.id == player.id:
			return 100, []
		politics = getattr(self, "politics", None)
		opinion = politics.opinion(person, player) if politics is not None else 0
		loyalty = getattr(person, "loyalty", 50) or 0
		parts = [("Loyalty", loyalty / 2), ("Opinion of you", (50 + opinion) / 2)]
		attack, fall_back = PERSONALITY_ORDER.get(getattr(person, "Personality", 3), (0, 0))
		kind = self._order_kind(unit, destination)
		if kind == "attack" and attack:
			parts.append(("Likes an attack" if attack > 0 else "Dislikes an attack", attack))
		if kind == "fall back" and fall_back:
			parts.append(("Likes falling back" if fall_back > 0 else "Dislikes falling back", fall_back))
		if kind == "attack" and self._against_own_party(person, unit, destination):
			parts.append(("Sent against their own party", OWN_PARTY_ATTACK))
		if getattr(person, "party", 0) != getattr(player, "party", 0):
			parts.append(("Another party", OTHER_PARTY))
		return sum(v for _, v in parts), parts

	def _enemy_units_at(self, nation, province_id):
		province = self.game_map.get_province_object_by_id(province_id)
		found = []
		for unit_id in list(getattr(province, "units_in_here", []) or []):
			other = self._find_unit_by_id(unit_id)
			if other is not None and self.at_war(nation, other.nation):
				found.append(other)
		return found

	def _order_kind(self, unit, destination):
		"""attack (into enemies or enemy land), fall back (out of a fight or away from enemies
		beside it), or move."""
		province = self.game_map.get_province_object_by_id(destination)
		if self._enemy_units_at(unit.nation, destination) or \
				(province is not None and self.at_war(unit.nation, province.controller)):
			return "attack"
		if self._enemy_units_at(unit.nation, unit.location):
			return "fall back"
		return "move"

	def _against_own_party(self, person, unit, destination):
		party = getattr(person, "party", 0)
		return bool(party) and any(self._unit_party(u) == party for u in self._enemy_units_at(unit.nation, destination))

	def _unit_party(self, unit):
		manager = getattr(self, "nation_manager", None)
		nation = manager.get_nation(unit.nation) if manager is not None else None
		extra = (getattr(nation, "extra", {}) or {}) if nation is not None else {}
		if extra.get("party_id"):
			return int(extra["party_id"])
		leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		return getattr(leader, "party", 0) if leader is not None else 0

	def order_unit_move(self, unit_id, destination):
		"""The player orders a unit to a province, through its commander. Returns
		(outcome, text): moving, stalled, lost, refused, or none (no way there; self.path_refusal
		may say why)."""
		self._schemes_state()
		unit = self._find_unit_by_id(unit_id)
		if unit is None:
			return "none", ""
		self.stalled_orders.pop(unit_id, None)
		self.lost_orders.pop(unit_id, None)
		trust, _ = self.order_trust(unit, destination)
		if trust >= OBEY_TRUST:
			return self._carry_out_move(unit, destination)
		person = self.people_manager.get_person(unit.leader_id)
		personality = getattr(person, "Personality", 3) or 3
		rng = self._scheme_rng("order", unit.id, destination)
		name = self._commander_name(person)
		if trust < REFUSE_TRUST and rng.random() < 0.5:
			text = f"{name} ({unit.name}) {REFUSE_REASONS.get(personality, REFUSE_REASONS[3])}."
			self._tell_player(text)
			return "refused", text
		if (personality == 4 or trust < REFUSE_TRUST) and rng.random() < (OBEY_TRUST - trust) / 60:
			self.lost_orders[unit.id] = {"destination": destination, "commander": person.id,
										 "report": self.tick_count + LOST_REPORT_HOURS}
			return "lost", ""                       # the player hears in a day
		if rng.random() < (OBEY_TRUST - trust) / 30:
			low, high = STALL_HOURS.get(personality, (8, 24))
			hours = rng.randint(low, high)
			reason = rng.choice(STALL_REASONS.get(personality, STALL_REASONS[3]))
			self.stalled_orders[unit.id] = {"destination": destination, "due": self.tick_count + hours,
											"reason": reason, "commander": person.id}
			text = f"{name} ({unit.name}) {reason}: moving in {hours} hours."
			self._tell_player(text)
			return "stalled", text
		return self._carry_out_move(unit, destination)

	def _carry_out_move(self, unit, destination):
		"""Land route, else by troop ship (troopMoves)."""
		route = self.pathing(unit.id, destination)
		if route:
			return "moving", ""
		if not getattr(self, "path_refusal", None) and unit.location != destination and hasattr(self, "order_sea_move"):
			ok, text = self.order_sea_move(unit.id, destination)
			return ("moving" if ok else "none"), text
		return "none", getattr(self, "path_refusal", None) or ""

	def hourly_orders(self):
		"""Stalled orders come due; lost ones are reported."""
		self._schemes_state()
		for unit_id in sorted(self.stalled_orders):
			order = self.stalled_orders[unit_id]
			if self.tick_count < order["due"]:
				continue
			del self.stalled_orders[unit_id]
			unit = self._find_unit_by_id(unit_id)
			if unit is None or unit.leader_id != order["commander"] or unit.status in (0, 11, 13, 18):
				continue
			outcome, text = self._carry_out_move(unit, order["destination"])
			if outcome == "none":
				self._tell_player(f"{unit.name} set out at last, but found no way: {text or 'no route'}.")
		for unit_id in sorted(self.lost_orders):
			order = self.lost_orders[unit_id]
			if self.tick_count < order["report"]:
				continue
			del self.lost_orders[unit_id]
			unit = self._find_unit_by_id(unit_id)
			person = self.people_manager.get_person(order["commander"])
			if unit is None or person is None:
				continue
			name = self._commander_name(person)
			self._tell_player(f"{unit.name} hasn't moved: {name} says your order never arrived. Order it again.")

	# --- Border provocations ----------------------------------------------------------------

	def _wants_foreign_hand(self, person):
		"""The major backing the person's faction, if that faction is out of power and the person
		is the kind to call it in."""
		diplomacy = getattr(self, "diplomacy", None)
		faction = getattr(person, "faction", 0)
		if diplomacy is None or not faction or getattr(person, "Personality", 0) == 0:
			return None
		personality = getattr(person, "Personality", 3)
		if not (personality == 4 or (personality == 1 and (person.loyalty or 0) < 40)):
			return None
		major = diplomacy.backer_of(faction)
		if major is None:
			return None
		home = self._get_root_nation_tag(person.nation)
		if faction not in {f.id for f in diplomacy.regime_factions(major, home)}:
			return None                                 # their faction holds the presidency
		return major

	def _border_with(self, unit, major):
		"""A province of major's beside the unit's, or None."""
		province = self.game_map.get_province_by_id(unit.location)
		for neighbour in sorted(province.get("nearby_provinces", []) if province else []):
			other = self.game_map.get_province_object_by_id(neighbour)
			if other is not None and not other.iswater and self._get_root_nation_tag(other.controller) == major:
				return other
		return None

	def monthly_provocations(self):
		self._schemes_state()
		diplomacy = getattr(self, "diplomacy", None)
		if diplomacy is None:
			return []
		staged = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if getattr(unit, "type", None) not in (1, 2, 6) or self._naval_unit(unit) or unit.status == 18:
				continue
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if person is None or not person.alive:
				continue
			major = self._wants_foreign_hand(person)
			if major is None:
				continue
			home = self._get_root_nation_tag(unit.nation)
			if major == home or self._get_root_nation_tag(person.nation) != home or self.at_war(home, major):
				continue
			across = self._border_with(unit, major)
			if across is None:
				continue
			rng = random.Random(f"provoke-{person.id}-{self.current_year}-{self.current_month}")
			if rng.random() >= PROVOKE_CHANCE:
				continue
			staged.append(self.stage_provocation(unit, person, major, across, rng))
		return staged

	def stage_provocation(self, unit, person, major, across, rng):
		"""An incident on the border, meant to bring major in on the person's faction's side."""
		self._schemes_state()
		diplomacy = self.diplomacy
		home = self._get_root_nation_tag(unit.nation)
		incident = rng.choice(INCIDENTS)
		recent = [p for p in self.provocations if p["nation"] == home and p["against"] == major
				  and self.tick_count - p["tick"] < PROVOKE_WINDOW_DAYS * 24]
		count = len(recent) + 1
		diplomacy.add_relation_mod(major, home, "Border incidents", PROVOKE_REGARD * count, 12)
		entry = diplomacy.entry(home, major)
		if entry is not None:
			entry["influence"] = min(100, entry["influence"] + PROVOKE_INFLUENCE)
		incursions = getattr(self, "incursions", None)
		if incursions is not None and self.at_war_any(home):
			incursions.pressure[major] = incursions.pressure.get(major, 0) + PROVOKE_PRESSURE
		traced = rng.random() < PROVOKE_TRACED
		where = getattr(across, "name", "the border")
		major_name = diplomacy._name(major)
		text = f"Border incident at {where}: {incident}. {major_name} protests."
		record = {"by": person.id, "at": unit.location, "against": major, "nation": home,
				  "faction": person.faction, "unit": unit.id, "tick": self.tick_count,
				  "traced": traced, "text": text, "war": None}
		self.provocations.append(record)
		del self.provocations[:-50]
		diplomacy._log(home, text)
		diplomacy._log(major, text)
		diplomacy.record("incident", home, major, text)
		name = self._commander_name(person)
		if home == self._get_root_nation_tag(self.player_nation):
			if traced and self.holds_war_ministry():
				self._tell_player(f"{text} The reports name {name} ({unit.name}): relieve them or let it pass.")
			else:
				self._tell_player(text)
		if traced and not (home == self._get_root_nation_tag(self.player_nation) and self.holds_war_ministry()):
			self._relieve_schemer(unit, person, home, text)
		war_text = self._provoked_war(home, major, person.faction, count, rng)
		if war_text:
			record["war"] = war_text
		return record

	def at_war_any(self, tag):
		return any(w.active and w.sides_of(tag) is not None for w in getattr(self, "wars", []))

	def _relieve_schemer(self, unit, person, home, text):
		if unit.leader_id != person.id:
			return
		with self._state_lock:
			self._relieved_to_staff(unit, person)
			unit.set_unit_leader(0)
			self.update_leadership(unit)
		self.politics.add_log(home, f"{person.familyName} is relieved of {unit.name} over the incident.")

	def _provoked_war(self, home, major, faction_id, count, rng):
		diplomacy = self.diplomacy
		if count < PROVOKE_INCIDENTS or self.at_war(home, major):
			return None
		if diplomacy.relation(major, home) > PROVOKE_HOSTILITY:
			return None
		if diplomacy.power(major) < 1.5 * diplomacy.power(home):
			return None
		player_root = self._get_root_nation_tag(self.player_nation)
		if major == player_root:
			return None                           # the player's government decides its own wars
		if rng.random() >= PROVOKE_WAR_CHANCE:
			return None
		ok, text = diplomacy.declare_regime_change(major, home, faction_id, by_player=False)
		if ok and home == player_root:
			self._tell_player(text)
		return text if ok else None
