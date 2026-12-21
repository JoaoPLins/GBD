"""Commanders working for themselves (mixed into simulation.Simulation); docs/game-mechanics/commander_behaviours.md
lists them all.

Hoarding. A defensive commander, or an opportunist under 50 loyalty, keeps more than they need:
their unit asks the logistics for supply sooner (four days' worth left instead of two) and for
twice as much (six days), and for ammo once a tenth of the load is spent. The planner sees a
shortage that isn't there.

Selling army goods. Monthly (15%), an opportunist under 40 loyalty in one of our provinces with
army stores sells off a share: up to 5% of the rifles (100 at most) and 10% of the supply
(500 at most) vanish, and half their worth turns up in the commander's wealth. A quarter of the
time it is traced: when it is the player's army and the player holds War, a guard asks for the
arrest (an event); otherwise the government arrests them.

Leaking positions. At war, a commander who leans to the enemy (their party, or thinking 20
better of the enemy's leader than of their own, with loyalty under 50) tells the enemy where
we are: every hour the enemy units in and beside their province see their unit and the friendly
units with it. Each month it may be traced (15%), as for selling goods.

Inflated reports. After a battle where an opportunist commanded one of the player's units, the
report gives our losses at 60% and the enemy's at 150%, and the Diplomacy window's war score
counts those numbers. Thirty days later the truth comes out: the player is told, and the war
minister and the player's friends think 15 less of the commander ("Lied in the reports").

Requisitioning for themselves. Monthly (30%), a commander under 60 loyalty, aggressive or an
opportunist, standing in their home province, takes food for their men from the estancias of
owners they dislike (up to 300 from each), unpaid, and spares their friends'. The owner loses
its worth and holds it against the commander ("Requisitioned my goods").
"""
import random

from equipment import remove_stock

HOARD_LOYALTY = 50
SELL_LOYALTY = 40
SELL_CHANCE = 0.15
SELL_RIFLES = (0.05, 100)
SELL_SUPPLY = (0.10, 500)
SELL_CUT = 0.5
SELL_TRACED = 0.25
STORE_BUILDINGS = (10, 5, 9)          # warehouse, army base, fort

LEAK_LEAN = 20
LEAK_LOYALTY = 50
LEAK_TRACED = 0.15

INFLATE_OURS, INFLATE_THEIRS = 0.6, 1.5
INFLATE_DAYS = 30
LIED_OPINION = -15

GRAB_LOYALTY = 60
GRAB_CHANCE = 0.30
GRAB_PER_ESTANCIA = 300
GRAB_OPINION = -20
ESTANCIA = 4


class CommanderGraftMixin:

	def _graft_state(self):
		if "inflated_reports" not in self.__dict__:
			self.inflated_reports = []     # {war, tag, hidden, extra, until, person, battle, reported, real}
			self.leakers = {}              # unit id -> enemy tag
		return self

	def _commander_of(self, unit):
		person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if person is None or getattr(person, "Personality", 0) == 0 or not person.alive:
			return None
		return person

	def _is_players(self, unit):
		return self._get_root_nation_tag(unit.nation) == self._get_root_nation_tag(self.player_nation)

	def daily_graft(self):
		self._graft_state()
		self.find_leakers()
		self.reports_come_out()

	def monthly_graft(self):
		self._graft_state()
		self.sell_army_goods()
		self.requisition_for_themselves()
		self.trace_leakers()

	# --- Hoarding -------------------------------------------------------------------------

	def hoards(self, unit):
		person = self._commander_of(unit) if unit is not None else None
		if person is None:
			return False
		return person.Personality == 2 or (person.Personality == 4 and (person.loyalty or 0) < HOARD_LOYALTY)

	# --- Tracing --------------------------------------------------------------------------

	def _traced(self, unit, person, crime, text):
		"""Someone found out: the player decides on an arrest (their army, with War), else the
		government arrests the commander."""
		home = self._get_root_nation_tag(unit.nation)
		name = self._commander_name(person)
		prisons = getattr(self, "prisons", None)
		events = getattr(self, "events", None)
		if self._is_players(unit) and self.holds_war_ministry() and events is not None:
			from events import Event, EventOption
			event = Event(id=f"graft_{person.id}_{self.tick_count}", title="A scandal in the army",
						  text=f"{text}\nThe reports name {name} of {unit.name}. Arrest them?",
						  nation=self.player_nation,
						  options=[EventOption("Arrest them", {"arrest": {"person": person.id, "reason": crime}}),
								   EventOption("Let it pass", {})])
			events.offer(event, self.player_nation)
			return "asked"
		if prisons is not None:
			prisons.arrest(person, home, crime)
			if self._is_players(unit):
				self._tell_player(f"{text} The government arrests {name}.")
			return "arrested"
		return None

	# --- Selling army goods ---------------------------------------------------------------

	def _rifle_ids(self):
		types = getattr(self, "equipment_types", {}) or {}
		return sorted(i for i, item in types.items() if getattr(item, "type", None) == 1)

	def sell_army_goods(self):
		sold = []
		economy = getattr(self, "economy", None)
		supply_price = economy.price("supply") if economy is not None else 1.0
		types = getattr(self, "equipment_types", {}) or {}
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			person = self._commander_of(unit)
			if person is None or person.Personality != 4 or (person.loyalty or 0) >= SELL_LOYALTY:
				continue
			province = self.game_map.get_province_object_by_id(unit.location)
			if province is None or self._get_root_nation_tag(province.controller) != self._get_root_nation_tag(unit.nation):
				continue
			stores = [b for b in province.buildings if b.building_type in STORE_BUILDINGS]
			if not stores:
				continue
			rng = random.Random(f"sell-{person.id}-{self.current_year}-{self.current_month}")
			if rng.random() >= SELL_CHANCE:
				continue
			rifles = worth = 0
			for rifle in self._rifle_ids():
				have = sum(b.equipment.get(rifle, 0) for b in stores)
				want = min(int(have * SELL_RIFLES[0]), SELL_RIFLES[1] - rifles)
				for building in stores:
					if want <= 0:
						break
					got = remove_stock(building.equipment, rifle, want)
					want -= got
					rifles += got
					worth += got * float(getattr(types.get(rifle), "cost", 100) or 100) * 0.15
			supply = min(int(max(0, province.return_suply()) * SELL_SUPPLY[0]), SELL_SUPPLY[1])
			province.suply -= supply
			worth += supply * supply_price
			if not rifles and not supply:
				continue
			person.wealth = int(getattr(person, "wealth", 0) or 0) + int(worth * SELL_CUT)
			where = self._province_label(unit.location)
			text = f"Army stores at {where} come up short: {rifles} rifles and {supply} supply are missing."
			record = {"person": person.id, "unit": unit.id, "rifles": rifles, "supply": supply, "traced": None}
			if rng.random() < SELL_TRACED:
				record["traced"] = self._traced(unit, person, "selling army goods", text)
			elif self._is_players(unit):
				self._tell_player(text)
			sold.append(record)
		return sold

	# --- Requisitioning for themselves ----------------------------------------------------

	def requisition_for_themselves(self):
		taken = []
		politics = getattr(self, "politics", None)
		economy = getattr(self, "economy", None)
		food_price = economy.price("food") if economy is not None else 1.0
		if politics is None:
			return taken
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			person = self._commander_of(unit)
			if person is None or person.Personality not in (1, 4) or (person.loyalty or 0) >= GRAB_LOYALTY:
				continue
			if unit.location != getattr(person, "home", None) or getattr(unit, "type", None) == 4:
				continue
			province = self.game_map.get_province_object_by_id(unit.location)
			if province is None or self._get_root_nation_tag(province.controller) != self._get_root_nation_tag(unit.nation):
				continue
			rng = random.Random(f"grab-{person.id}-{self.current_year}-{self.current_month}")
			if rng.random() >= GRAB_CHANCE:
				continue
			victims, spared, total = [], 0, 0
			for building in province.buildings:
				if building.building_type != ESTANCIA:
					continue
				owner = self.people_manager.get_person(getattr(building, "owner_id", 0) or 0)
				if owner is None or owner.id == person.id or owner.Personality == 0:
					continue
				if politics.opinion(person, owner) >= 0:
					spared += 1
					continue
				amount = min(GRAB_PER_ESTANCIA, max(0, int(getattr(province, "food", 0) or 0)))
				if amount <= 0:
					break
				province.food -= amount
				province.fresh_food = max(0, int(getattr(province, "fresh_food", 0) or 0) - amount)
				unit.suply = int(getattr(unit, "suply", 0) or 0) + amount
				owner.wealth = max(0, int(getattr(owner, "wealth", 0) or 0) - int(amount * food_price))
				politics.add_opinion_modifier(owner, person.id, "Requisitioned my goods", GRAB_OPINION, months=12)
				victims.append(owner)
				total += amount
			if not victims:
				continue
			names = ", ".join(f"{v.name} {v.familyName}" for v in victims[:3])
			text = (f"{self._commander_name(person)}'s men ({unit.name}) take {total} food from the estancias of "
					f"{names} at {self._province_label(unit.location)}, unpaid"
					+ (f", and spare {spared} of their friends'" if spared else "") + ".")
			if self._is_players(unit):
				self._tell_player(text)
			taken.append({"person": person.id, "unit": unit.id, "food": total, "victims": [v.id for v in victims]})
		return taken

	# --- Leaking positions ----------------------------------------------------------------

	def _enemy_leader(self, enemy):
		"""The person the enemy follows: a rising's party leader, else the head of state."""
		politics = getattr(self, "politics", None)
		manager = getattr(self, "nation_manager", None)
		if politics is None:
			return None
		nation = manager.get_nation(enemy) if manager is not None else None
		extra = (getattr(nation, "extra", {}) or {}) if nation is not None else {}
		if extra.get("party_id"):
			party = politics.party(int(extra["party_id"]))
			return self.people_manager.get_person(getattr(party, "leader_id", 0) or 0) if party else None
		state = politics.nation_politics(self._get_root_nation_tag(enemy))
		return self.people_manager.get_person(state.head_of_state) if state is not None else None

	def _own_head(self, tag):
		politics = getattr(self, "politics", None)
		state = politics.nation_politics(self._get_root_nation_tag(tag)) if politics is not None else None
		return self.people_manager.get_person(state.head_of_state) if state is not None else None

	def leans_to_enemy(self, person, unit, enemy):
		politics = getattr(self, "politics", None)
		if politics is None:
			return False
		manager = getattr(self, "nation_manager", None)
		nation = manager.get_nation(enemy) if manager is not None else None
		extra = (getattr(nation, "extra", {}) or {}) if nation is not None else {}
		if extra.get("party_id") and int(extra["party_id"]) == person.party:
			return True
		if (person.loyalty or 0) >= LEAK_LOYALTY:
			return False
		leader, head = self._enemy_leader(enemy), self._own_head(unit.nation)
		if leader is None or head is None:
			return False
		return politics.opinion(person, leader) - politics.opinion(person, head) > LEAK_LEAN

	def _enemies_of(self, tag):
		root = self._get_root_nation_tag(tag)
		found = set()
		for war in getattr(self, "wars", []):
			sides = war.sides_of(root) if war.active else None
			if sides is not None:
				found.update(sides[1])
		return sorted(found)

	def find_leakers(self):
		self._graft_state()
		leakers = {}
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if self._naval_unit(unit):
				continue
			person = self._commander_of(unit)
			if person is None:
				continue
			for enemy in self._enemies_of(unit.nation):
				if self.leans_to_enemy(person, unit, enemy):
					leakers[unit.id] = enemy
					break
		self.leakers = leakers
		return leakers

	def _reveal(self, spotter, unit):
		if unit.id in spotter.units_spoted:
			return False
		spotter.units_spoted.append(unit.id)
		spotter.spotting_quality.append(1)
		if spotter.id not in unit.spoted_by:
			unit.spoted_by.append(spotter.id)
		return True

	def hourly_leaks(self):
		"""The enemy near a leaking commander knows where their men and their friends are."""
		self._graft_state()
		for unit_id in sorted(self.leakers):
			unit = self._find_unit_by_id(unit_id)
			if unit is None:
				continue
			enemy = self.leakers[unit_id]
			ours = [u for u in self.get_unit_by_location(unit.location) if self._same_side(u, unit)]
			for province_id in [unit.location] + self._neighbour_ids(unit.location):
				for spotter in self.get_unit_by_location(province_id):
					if self._get_root_nation_tag(spotter.nation) != self._get_root_nation_tag(enemy) \
							and spotter.nation != enemy:
						continue
					for friend in ours:
						self._reveal(spotter, friend)

	def trace_leakers(self):
		traced = []
		for unit_id in sorted(self.leakers):
			unit = self._find_unit_by_id(unit_id)
			person = self._commander_of(unit) if unit is not None else None
			if person is None:
				continue
			rng = random.Random(f"leak-{person.id}-{self.current_year}-{self.current_month}")
			if rng.random() >= LEAK_TRACED:
				continue
			text = f"The enemy always seems to know where {unit.name} and its neighbours are."
			traced.append((unit_id, self._traced(unit, person, "passing word to the enemy", text)))
		return traced

	# --- Inflated reports -----------------------------------------------------------------

	def battle_report_inflation(self, battle):
		"""{side: (our losses factor, theirs)} for the battle's report (combat._end): the player's
		side, when an opportunist commanded one of its units there."""
		self._graft_state()
		player_root = self._get_root_nation_tag(self.player_nation)
		found = {}
		for side in ("a", "b"):
			if self._get_root_nation_tag(battle.tags[side]) != player_root:
				continue
			liar = None
			for unit in self._battle_units(battle):
				if self._get_root_nation_tag(unit.nation) != player_root:
					continue
				person = self._commander_of(unit)
				if person is not None and person.Personality == 4:
					liar = person
					break
			if liar is None:
				continue
			ours = battle.side_losses[side]
			theirs = battle.side_losses[battle.other(side)]
			hidden = ours - int(ours * INFLATE_OURS)
			extra = int(theirs * INFLATE_THEIRS) - theirs
			if hidden <= 0 and extra <= 0:
				continue                         # nothing worth lying about
			self.inflated_reports.append({
				"war": battle.war_id, "tag": player_root, "hidden": hidden, "extra": extra,
				"until": self.tick_count + INFLATE_DAYS * 24, "person": liar.id, "battle": battle.name,
				"reported": theirs + extra, "real": theirs})
			found[side] = (INFLATE_OURS, INFLATE_THEIRS)
		return found

	def reported_war_score(self, war, ours):
		"""The war score as the player's reports have it (the Diplomacy window)."""
		self._graft_state()
		diplomacy = self.diplomacy
		score, parts = diplomacy.war_score(war, ours)
		reports = [r for r in self.inflated_reports if r["war"] == war.id]
		combat = getattr(self, "combat", None)
		if not reports or combat is None:
			return score, parts
		from diplomacy import SCORE_LOSSES
		sides = war.sides_of(self._get_root_nation_tag(next(iter(ours))))
		if sides is None:
			return score, parts
		mine = {self._get_root_nation_tag(t) for t in sides[0]}
		theirs = {self._get_root_nation_tag(t) for t in sides[1]}
		stats = combat.war_stats[war.id]
		lost = lambda tags: sum(stats["killed"].get(t, 0) + stats["captured"].get(t, 0) for t in tags)
		true_ours, true_theirs = lost(mine), lost(theirs)
		fake_ours = max(0, true_ours - sum(r["hidden"] for r in reports if r["tag"] in mine))
		fake_theirs = true_theirs + sum(r["extra"] for r in reports if r["tag"] in mine)
		real = SCORE_LOSSES * (true_theirs - true_ours) / (true_theirs + true_ours + 200)
		fake = SCORE_LOSSES * (fake_theirs - fake_ours) / (fake_theirs + fake_ours + 200)
		delta = int(round(fake - real))
		if not delta:
			return score, parts
		parts = [(name, value + delta if name == "Losses" else value) for name, value in parts]
		return max(-100, min(100, score + delta)), parts

	def reports_come_out(self):
		self._graft_state()
		politics = getattr(self, "politics", None)
		player = self.people_manager.get_player()
		kept = []
		for report in self.inflated_reports:
			if self.tick_count < report["until"]:
				kept.append(report)
				continue
			person = self.people_manager.get_person(report["person"])
			if person is None:
				continue
			self._tell_player(f"The truth about {report['battle']} comes out: {self._commander_name(person)} "
							  f"reported {report['reported']} enemy losses; they lost {report['real']}.")
			if politics is not None:
				chief = self._ai_chief(self.player_nation)
				for someone in [chief] + [p for p in self.people_manager.people_list[1:]
										  if p is not None and p.alive and player is not None
										  and p.faction == player.faction and p.Personality != 0
										  and getattr(p, "Unit", 0)]:
					if someone is not None and someone.id != person.id:
						politics.add_opinion_modifier(someone, person.id, "Lied in the reports", LIED_OPINION, months=12)
		self.inflated_reports = kept
