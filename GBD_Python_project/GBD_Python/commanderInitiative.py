"""Commanders acting on their own (mixed into simulation.Simulation); docs/game-mechanics/commander_behaviours.md
lists them all.

Glory hunting. At war, an aggressive commander with ambition (60 or more, a seeded roll of
their own) whose unit stands ready beside an enemy force of half its men or fewer may attack
it without orders (5% a day). Winning there lifts their influence (5) and the war minister's
opinion of them ("Won glory at X"); losing costs that opinion ("A reckless attack at X").

Fraternizing. In a civil war, government commanders who lean to the rebels (their party, or
thinking 10 better of the rebel leader than of the president) and stand in or beside rebel
units keep a local truce: orders to attack those rebels cost 20 trust, and the rebels' own
orders against them cost the same. Each month a truce holds while the rebels are winning
(their war score 10 or more), the unit may go over to them (25%).

Political generals. A commander with 60 influence or more who wins a battle campaigns for
their party (as a party leader would) and gains 2 influence; every third victory their faction
asks the president for the War ministry (half the player's chance) and may take it, the player
included.
"""
import random

GLORY_AMBITION = 60
GLORY_CHANCE = 0.05
GLORY_ODDS = 0.5                # the enemy beside them at most this share of their men
GLORY_MIN_MEN = 100
GLORY_INFLUENCE = 5
GLORY_OPINION = 10
RECKLESS_OPINION = -15
GLORY_DAYS = 10

TRUCE_LEAN = 10
TRUCE_PENALTY = -20
TRUCE_SCORE = 10
TRUCE_DEFECT = 0.25

POLITICAL_INFLUENCE = 60
POLITICAL_GAIN = 2
POLITICAL_ASK_EVERY = 3


class CommanderInitiativeMixin:

	def _initiative_state(self):
		if "glory_attacks" not in self.__dict__:
			self.glory_attacks = {}     # unit id -> {person, target, tick}
			self.truces = {}            # unit id -> {rebels, war, since}
		return self

	def ambition(self, person):
		"""0-100, fixed for the person (its own seed: the game's random numbers aren't touched)."""
		return random.Random(f"ambition-{person.id}").randint(0, 100)

	def daily_commanders(self):
		"""Commanders' own doings, once a day."""
		self._initiative_state()
		self.glory_hunting()
		self.fraternizing()
		graft = getattr(self, "daily_graft", None)
		if graft is not None:
			graft()

	def monthly_commanders(self):
		self._initiative_state()
		self.truce_defections()
		graft = getattr(self, "monthly_graft", None)
		if graft is not None:
			graft()

	# --- Glory hunting --------------------------------------------------------------------

	def _neighbour_ids(self, province_id):
		province = self.game_map.get_province_by_id(province_id)
		return sorted(province.get("nearby_provinces", []) if province else [])

	def _enemy_men_at(self, nation, province_id):
		return sum(int(getattr(u, "soldiers", 0) or 0) for u in self._enemy_units_at(nation, province_id))

	def glory_hunting(self):
		self._initiative_state()
		combat = getattr(self, "combat", None)
		incursions = getattr(self, "incursions", None)
		player = self.people_manager.get_player()
		attacks = []
		for unit_id in sorted(self.glory_attacks):
			if self.tick_count - self.glory_attacks[unit_id]["tick"] > GLORY_DAYS * 24:
				del self.glory_attacks[unit_id]
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if getattr(unit, "type", None) not in (1, 2) or int(getattr(unit, "soldiers", 0) or 0) < GLORY_MIN_MEN:
				continue
			if unit.status != 1 or self._find_movement_index(unit.id) is not None or self._naval_unit(unit):
				continue
			if unit.id in self.glory_attacks or unit.id in getattr(self, "stalled_orders", {}):
				continue
			if combat is not None and combat.in_battle(unit.id):
				continue
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if person is None or getattr(person, "Personality", 0) != 1 or (player is not None and person.id == player.id):
				continue
			if self.ambition(person) < GLORY_AMBITION or not self.at_war_any(self._get_root_nation_tag(unit.nation)):
				continue
			neutral = incursions.neutral_land(unit.nation) if incursions is not None else frozenset()
			targets = []
			for province_id in self._neighbour_ids(unit.location):
				if province_id in neutral:
					continue
				men = self._enemy_men_at(unit.nation, province_id)
				if 0 < men <= GLORY_ODDS * int(unit.soldiers):
					targets.append((men, province_id))
			if not targets:
				continue
			rng = random.Random(f"glory-{person.id}-{self.tick_count // 24}")
			if rng.random() >= GLORY_CHANCE:
				continue
			_, target = min(targets)
			if not self.pathing(unit.id, target):
				continue
			self.glory_attacks[unit.id] = {"person": person.id, "target": target, "tick": self.tick_count}
			text = (f"{self._commander_name(person)} leads {unit.name} against the enemy at "
					f"{self._province_label(target)} without orders, chasing glory.")
			if self._get_root_nation_tag(unit.nation) == self._get_root_nation_tag(self.player_nation):
				self._tell_player(text)
			else:
				self.debug_note("act", unit.nation, f"[glory] {text}")
			attacks.append(unit.id)
		return attacks

	def _battle_units(self, battle):
		ids = set(battle.members()) | set(battle.losses) | set(getattr(battle, "orders", {}) or {})
		return [u for u in (self._find_unit_by_id(i) for i in sorted(ids, key=str)) if u is not None]

	def after_battle(self, battle):
		"""combat.CombatManager._end calls this once a battle is over."""
		self._initiative_state()
		won_tag = self._get_root_nation_tag(battle.tags[battle.winner]) if battle.winner is not None else None
		politics = getattr(self, "politics", None)
		for unit in self._battle_units(battle):
			root = self._get_root_nation_tag(unit.nation)
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			glory = self.glory_attacks.get(unit.id)
			if glory is not None and glory["target"] == battle.province_id:
				del self.glory_attacks[unit.id]
				hunter = self.people_manager.get_person(glory["person"])
				if hunter is not None:
					self._glory_result(unit, hunter, battle, won_tag == root)
			if person is None or getattr(person, "Personality", 0) == 0 or won_tag != root:
				continue
			if (getattr(person, "influence", 0) or 0) >= POLITICAL_INFLUENCE and politics is not None:
				self._political_victory(person, battle)

	def _glory_result(self, unit, person, battle, won):
		politics = getattr(self, "politics", None)
		chief = self._ai_chief(unit.nation)
		where = self._province_label(battle.province_id)
		if won:
			person.influence = min(100, (person.influence or 0) + GLORY_INFLUENCE)
			if politics is not None and chief is not None and chief.id != person.id:
				politics.add_opinion_modifier(chief, person.id, f"Won glory at {where}", GLORY_OPINION, months=12)
			text = f"{self._commander_name(person)} won the fight at {where} they started without orders."
		else:
			if politics is not None and chief is not None and chief.id != person.id:
				politics.add_opinion_modifier(chief, person.id, f"A reckless attack at {where}", RECKLESS_OPINION, months=12)
			text = f"{self._commander_name(person)}'s attack at {where}, made without orders, came to nothing."
		if self._get_root_nation_tag(unit.nation) == self._get_root_nation_tag(self.player_nation):
			self._tell_player(text)

	# --- Political generals ---------------------------------------------------------------

	def _political_victory(self, person, battle):
		politics = self.politics
		person.__dict__["victories"] = person.__dict__.get("victories", 0) + 1
		person.influence = min(100, (person.influence or 0) + POLITICAL_GAIN)
		rng = random.Random(f"political-{person.id}-{battle.id}-{self.tick_count}")
		if hasattr(politics, "campaign"):
			politics.campaign(person, roll=rng.random())
		if person.victories % POLITICAL_ASK_EVERY == 0:
			self._general_asks_ministry(person, rng)

	def _general_asks_ministry(self, person, rng):
		politics = self.politics
		if not hasattr(politics, "ask_ministry_chance"):
			return None
		tag = politics.country_of(person.nation)
		state = politics.politics_of(tag)
		if state is None or "war" not in state.ministries or state.civil_war is not None or not person.faction:
			return None
		if person.party not in politics.parties_in_power(state):
			return None
		minister = politics.minister(tag, "war")
		if minister is not None and minister.faction == person.faction:
			return None
		candidate = politics.best_minister(tag, "war", faction=person.faction)
		if candidate is None:
			return None
		chance = politics.ask_ministry_chance(person, "war") / 2
		name = self._commander_name(person)
		player_root = self._get_root_nation_tag(self.player_nation)
		if rng.randint(1, 100) > chance:
			politics.add_log(tag, f"{name}, fresh from victory, asks the president for the War ministry for the "
								  f"{politics.faction_name(person.faction)}: refused.")
			return False
		politics.appoint_minister(tag, "war", candidate, "a victorious general's faction")
		text = (f"{name}'s victories win the {politics.faction_name(person.faction)} the War ministry: "
				f"{candidate.name} {candidate.familyName} takes it.")
		politics.add_log(tag, text)
		if tag == player_root:
			self._tell_player(text)
		return True

	# --- Fraternizing ---------------------------------------------------------------------

	def _civil_wars(self):
		politics = getattr(self, "politics", None)
		found = []
		for tag in sorted(getattr(politics, "nations", {}) or {}):
			war = politics.nations[tag].civil_war
			if war is not None and war.active and war.side_b:
				found.append((tag, war))
		return found

	def _leans_to_rising(self, person, war, tag):
		if getattr(person, "Personality", 0) == 0:
			return False
		if person.party == war.party_id:
			return True
		politics = self.politics
		party = politics.party(war.party_id)
		leader = self.people_manager.get_person(getattr(party, "leader_id", 0) or 0) if party else None
		head = self.people_manager.get_person(politics.nations[tag].head_of_state)
		if leader is None or head is None:
			return False
		return politics.opinion(person, leader) - politics.opinion(person, head) > TRUCE_LEAN

	def fraternizing(self):
		"""Local truces between rebels and government commanders who lean to them."""
		self._initiative_state()
		kept = {}
		for tag, war in self._civil_wars():
			rebels = war.side_b[0]
			for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
				if self._get_root_nation_tag(unit.nation) != tag or self._naval_unit(unit):
					continue
				if getattr(unit, "type", None) not in (1, 2, 3, 6):
					continue
				person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
				if person is None or not self._leans_to_rising(person, war, tag):
					continue
				near = [unit.location] + self._neighbour_ids(unit.location)
				if not any(self._rebel_units_at(rebels, p) for p in near):
					continue
				old = self.truces.get(unit.id)
				kept[unit.id] = old if old is not None else {"rebels": rebels, "war": war.id, "since": self.tick_count}
				if old is None and tag == self._get_root_nation_tag(self.player_nation):
					self._tell_player(f"{self._commander_name(person)}'s men ({unit.name}) and the rebels near "
									  f"{self._province_label(unit.location)} have stopped shooting at each other: "
									  f"a local truce.")
		self.truces = kept

	def _rebel_units_at(self, rebels, province_id):
		province = self.game_map.get_province_object_by_id(province_id)
		return [u for u in (self._find_unit_by_id(i) for i in list(getattr(province, "units_in_here", []) or []))
				if u is not None and u.nation == rebels]

	def truce_penalty(self, person, unit, destination):
		"""[(reason, trust)] for an order that would break a local truce."""
		self._initiative_state()
		truce = self.truces.get(unit.id)
		if truce is not None and self._rebel_units_at(truce["rebels"], destination):
			return [("Local truce with the rebels", TRUCE_PENALTY)]
		province = self.game_map.get_province_object_by_id(destination)
		for other_id in list(getattr(province, "units_in_here", []) or []):
			other = self.truces.get(other_id)
			if other is not None and other["rebels"] == unit.nation:
				return [("Truce with the government men there", TRUCE_PENALTY)]
		return []

	def truce_defections(self):
		"""Units in a truce go over when the rebels are winning."""
		self._initiative_state()
		diplomacy = getattr(self, "diplomacy", None)
		if diplomacy is None:
			return []
		wars = {war.id: (tag, war) for tag, war in self._civil_wars()}
		player = self.people_manager.get_player()
		gone = []
		for unit_id in sorted(self.truces):
			truce = self.truces[unit_id]
			unit = self._find_unit_by_id(unit_id)
			if unit is None or truce["war"] not in wars:
				continue
			tag, war = wars[truce["war"]]
			if player is not None and unit.leader_id == player.id:
				continue
			score, _ = diplomacy.war_score(war, war.side_b)
			if score < TRUCE_SCORE:
				continue
			rng = random.Random(f"defect-{unit.id}-{self.current_year}-{self.current_month}")
			if rng.random() >= TRUCE_DEFECT:
				continue
			with self._state_lock:
				self.transfer_unit(unit, truce["rebels"])
				main = self.main_hq_for(truce["rebels"])
				if main is not None and unit.id not in main.subordinate_units_ids and main.id != unit.id:
					main.subordinate_units_ids.append(unit.id)
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			text = (f"{unit.name} goes over to the rebels"
					+ (f" with {self._commander_name(person)}" if person is not None else "") + ".")
			self.politics.add_log(tag, text)
			if tag == self._get_root_nation_tag(self.player_nation):
				self._tell_player(text)
			del self.truces[unit_id]
			gone.append(unit_id)
		return gone
