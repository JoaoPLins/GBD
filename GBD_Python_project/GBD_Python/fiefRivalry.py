"""Rivalry between the families of a state of fiefs (mixed into simulation.Simulation).

- Feuds: a lord declares a feud on another (a fief within FEUD_HOPS of their own), maybe
  claiming one of the rival's fiefs beside their own. While it lasts either side raids the
  other's estancias: their militia (and called-up levies, or the vassals' men for an AI lord)
  within RAID_HOPS of the target march on the rival's fief, and the rival's men there fight them
  in a real battle (combat.py, a battle with `feud` sides: the two lords' men fight wherever
  they meet while the feud lasts). Raiders left holding the fief burn its estancias and carry off
  money and influence; raiders driven off, or gone, give the rival the point. Then they ride home. A claimant FEUD_WIN points ahead takes the claimed fief.
  AI lords who loathe a neighbour start feuds and raid on their own.
- Terms: the lord ahead in a feud may end it on terms (1 AP): tribute (a point ahead: the rival
  pays TRIBUTE_SHARE of their money a month for TRIBUTE_MONTHS), fealty (2 ahead: the rival swears
  to them) or a fief (3 ahead: one of the rival's fiefs beside their own). The rival accepts by
  how far behind they are, the men close by, their temper and how hard the terms are; a refusal
  angers them, and the feud goes on (no new terms for TERMS_WAIT days). AI lords ahead demand terms
  too, and a player behind decides in an event.
- An heirless fief: when a lord dies with no family to inherit, the fief lies vacant for
  VACANT_DAYS. A neighbouring lord with men close by may seize it (the player in the State
  window); else the province's most influential notable takes it, as before.
- Vassals: the player approaches a lord (1 AP), then offers protection or money; the lord swears
  to them by how they see their liege and the player, the player's influence, the offer, party and
  the border (borderWar.py). Each vassal adds influence a day and levies to call.
- The boss post: a lord more powerful (influence, vassals, men) than their region's boss of their
  party can challenge for it; won, the post and the boss's vassals in the region pass to them.
  AI lords do the same now and then.

State kept in `self.state_politics[tag]` ("feuds", "vacant", "approached", "raids"). Every roll on its own seed.
"""
import random

FEUD_HOPS = 2
RAID_HOPS = 2
FEUD_AP, FEUD_IP = 1, 10
RAID_AP = 1
PEACE_IP = 20
FEUD_WIN = 3
HOME_BONUS = 1.25
RAID_DAYS = 12                      # a raid that hasn't settled by then is called off
RAID_TYPES = (1, 2, 3, 6)            # infantry, cavalry, guns and militia ride on a raid
RAID_DAMAGE = 15                    # estancia health
RAID_LOOT = 0.12                    # of the rival's money, at most RAID_LOOT_CAP
RAID_LOOT_CAP = 600
AI_FEUD_OPINION, AI_FEUD_CHANCE, AI_RAID_CHANCE = -30, 0.04, 0.4
TERMS_AP = 1
TERMS_LEAD = {"tribute": 1, "fealty": 2, "fief": 3}     # points ahead each term needs
TERMS_HARSH = {"tribute": 0, "fealty": 10, "fief": 20}
TERMS_WAIT = 30
TRIBUTE_SHARE, TRIBUTE_MONTHS, TRIBUTE_MIN = 0.10, 24, 20
AI_TERMS_CHANCE = 0.25
VACANT_DAYS = 30
SEIZE_AP, SEIZE_IP = 1, 25
APPROACH_AP, APPROACH_DAYS = 1, 60
OFFER_AP, PROTECTION_IP = 1, 20
MONEY_OFFERS = (500, 1000, 2000)
CHALLENGE_AP, CHALLENGE_IP = 1, 40
AI_BOSS_MARGIN, AI_BOSS_CHANCE = 15, 0.08
FAMILY_START_WEALTH = 1500
FARM = 4


class FiefRivalryMixin:

	def _rivalry(self, tag):
		state = self.feudal_state(tag)
		if not state:
			return None
		state.setdefault("feuds", [])
		state.setdefault("vacant", {})
		state.setdefault("approached", {})
		state.setdefault("raids", [])
		state.setdefault("tributes", [])
		return state

	# --- Who fights whom --------------------------------------------------------------------

	def _feud_units(self):
		"""{unit id: lord id} for the men of every lord in a feud, worked out once an hour."""
		key = (getattr(self, "tick_count", 0), self.current_day, self.current_hour if hasattr(self, "current_hour") else 0,
			   sum(len(st.get("feuds", [])) for st in self._states().values()))
		cache = self.__dict__.get("_feud_unit_cache")
		if cache is not None and cache[0] == key:
			return cache[1]
		found = {}
		for tag, state in sorted(self._states().items()):
			for feud in state.get("feuds", []):
				for lord in (feud["a"], feud["b"]):
					for unit in self.lord_units(tag, lord):
						found.setdefault(unit.id, lord)
		self.__dict__["_feud_unit_cache"] = (key, found)
		return found

	def unit_lord(self, unit):
		"""The feuding lord whose men these are, or None."""
		return self._feud_units().get(getattr(unit, "id", None))

	def feud_enemies(self, unit_a, unit_b):
		"""combat.py: are these two units the men of two lords at feud?"""
		if not any(st.get("feuds") for st in self._states().values()):
			return False
		units = self._feud_units()
		a, b = units.get(unit_a.id), units.get(unit_b.id)
		if a is None or b is None or a == b:
			return False
		tag = getattr(self.people_manager.get_person(a), "nation", None)
		return self.feud_between(tag, a, b) is not None

	def feud_intruder(self, battle):
		"""combat.py's standoff: the side whose lord doesn't hold the fief has to move."""
		lord = None
		for tag in sorted(self._states()):
			fief = self.fief(tag, battle.province_id)
			if fief is not None:
				lord = fief["lord"]
		for side in ("a", "b"):
			if battle.feud.get(side) != lord:
				return side
		return "b"

	# --- Strength ---------------------------------------------------------------------------

	def lord_units(self, tag, lord_id):
		"""The militia a lord can send: their fiefs', their vassals' (an AI lord calls them at will;
		the player only while called up), and for the player every unit they command."""
		state = self.feudal_state(tag)
		player = self.people_manager.get_player()
		if player is not None and lord_id == player.id:
			return [u for u in sorted(self._all_units(), key=lambda u: str(u.id))
					if int(getattr(u, "soldiers", 0) or 0) > 0 and getattr(u, "type", None) in (1, 2, 3, 6)
					and self.player_commands(u)]
		ids = [lord_id] + [v.id for v in self.vassals_of(tag, lord_id)]
		units = []
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			if fief["lord"] in ids and fief.get("militia"):
				unit = self._find_unit_by_id(fief["militia"])
				if unit is not None and int(getattr(unit, "soldiers", 0) or 0) > 0:
					units.append(unit)
		return units

	def lord_strength(self, tag, lord_id, pid, hops=RAID_HOPS):
		near = self._land_within(pid, hops)
		combat = getattr(self, "combat", None)
		total = 0.0
		for unit in self.lord_units(tag, lord_id):
			if unit.location not in near or getattr(unit, "status", None) == 18:
				continue
			if combat is not None and combat.in_battle(unit.id):
				continue
			morale = max(10, int(getattr(unit, "morale", 50) or 50))
			total += int(unit.soldiers) * (0.5 + morale / 100)
		return total

	def lord_power(self, tag, person):
		"""Weight in the region: influence, vassals and men under arms."""
		if person is None:
			return 0
		men = sum(int(u.soldiers) for u in self.lord_units(tag, person.id)) if self.fiefs_of(tag, person.id) else 0
		return int(person.influence + 5 * len(self.vassals_of(tag, person.id)) + men / 200)

	# --- Feuds ------------------------------------------------------------------------------

	def feud_between(self, tag, a, b):
		state = self._rivalry(tag)
		if not state:
			return None
		return next((f for f in state["feuds"] if {f["a"], f["b"]} == {a, b}), None)

	def feuds_of(self, tag, person_id):
		state = self._rivalry(tag)
		return [f for f in state["feuds"] if person_id in (f["a"], f["b"])] if state else []

	def feud_targets(self, person=None):
		"""Lords the person (default the player) may feud with: holding a fief within FEUD_HOPS."""
		person = person or self.people_manager.get_player()
		tag = getattr(person, "nation", None)
		state = self._rivalry(tag)
		if not state or person is None:
			return []
		near = set()
		for pid in self.fiefs_of(tag, person.id):
			near |= self._land_within(pid, FEUD_HOPS)
		ids = sorted({f["lord"] for k, f in state["fiefs"].items() if int(k) in near and f["lord"] != person.id})
		found = [self.people_manager.get_person(i) for i in ids]
		return [p for p in found if p is not None and p.alive and p.id != state["governor"]]

	def claimable_fiefs(self, person, rival):
		"""The rival's fiefs beside one of the person's."""
		tag = person.nation
		mine = set(self.fiefs_of(tag, person.id))
		near = set()
		for pid in mine:
			near |= self._land_within(pid, 1)
		return [pid for pid in self.fiefs_of(tag, rival.id) if pid in near]

	def declare_feud(self, rival_id, claim=0, by=None):
		"""A feud on a rival lord (1 AP, 10 IP for the player), maybe claiming one of their fiefs."""
		player = self.people_manager.get_player()
		by = by or player
		tag = by.nation
		state = self._rivalry(tag)
		rival = self.people_manager.get_person(rival_id)
		if state is None or rival is None or rival not in self.feud_targets(by):
			return False, "You can't feud with them."
		if self.feud_between(tag, by.id, rival.id):
			return False, "You are feuding already."
		claim = int(claim or 0)
		if claim and claim not in self.claimable_fiefs(by, rival):
			return False, "You can't claim that fief."
		if by is player:
			ok, why = self._pay(player, FEUD_AP, FEUD_IP)
			if not ok:
				return False, why
		for tribute in list(state["tributes"]):
			if {tribute["payer"], tribute["payee"]} == {by.id, rival.id}:
				state["tributes"].remove(tribute)       # a new feud ends the old terms
		state["feuds"].append({"a": by.id, "b": rival.id, "claim": claim, "since": self._state_today(),
							   "score": {str(by.id): 0, str(rival.id): 0}})
		self.politics.add_opinion_modifier(rival, by.id, "Feuds with my family", -30, months=36)
		governor = self.state_governor(tag)
		if governor is not None and governor.id not in (by.id, rival.id):
			self.politics.add_opinion_modifier(governor, by.id, "Breaks the peace of the state", -5, months=12)
		what = f", claiming {self.province_label(claim)}" if claim else ""
		text = f"{self._person_name(by)} declares a feud on {self._person_name(rival)}{what}."
		self._state_log(tag, state, text, tell=player is not None and player.id in (by.id, rival.id))
		return True, text

	def _raid_target(self, tag, feud, raider_id):
		rival = feud["b"] if feud["a"] == raider_id else feud["a"]
		fiefs = self.fiefs_of(tag, rival)
		if not fiefs:
			return rival, None
		if feud.get("claim") and feud["claim"] in fiefs:
			return rival, feud["claim"]
		raider_fiefs = self.fiefs_of(tag, raider_id)
		near = set()
		for pid in raider_fiefs:
			near |= self._land_within(pid, RAID_HOPS)
		close = [pid for pid in fiefs if pid in near]
		return rival, (close or fiefs)[0]

	def raid_odds(self, rival_id, by=None):
		"""(attacking men, defending men, target fief) for a raid by the player (or by)."""
		by = by or self.people_manager.get_player()
		tag = by.nation
		feud = self.feud_between(tag, by.id, rival_id)
		if feud is None:
			return 0, 0, None
		rival, pid = self._raid_target(tag, feud, by.id)
		if pid is None:
			return 0, 0, None
		return self.lord_strength(tag, by.id, pid), self.lord_strength(tag, rival, pid, hops=1) * HOME_BONUS, pid

	def raid_estancias(self, rival_id, by=None):
		"""Raid a rival's estancias (1 AP for the player): the men close by march on the fief, and
		the rival's men there fight them (daily_rivalry settles the raid)."""
		player = self.people_manager.get_player()
		by = by or player
		tag = by.nation
		state = self._rivalry(tag)
		feud = self.feud_between(tag, by.id, rival_id) if state else None
		if feud is None:
			return False, "You aren't feuding with them."
		if any(r["raider"] == by.id and r["rival"] == rival_id for r in state["raids"]):
			return False, "Your men are already riding on them."
		attack, defence, pid = self.raid_odds(rival_id, by)
		if pid is None:
			return False, "They hold no fief left to raid."
		raiders = self._raiders(tag, by.id, pid)
		if attack <= 0 or not raiders:
			return False, "None of your men are close enough to raid."
		if by is player:
			ok, why = self._pay(player, RAID_AP)
			if not ok:
				return False, why
		rival = self.people_manager.get_person(rival_id)
		sent, homes = [], {}
		for unit in raiders:
			home = unit.location
			if unit.location == pid or self.pathing(unit.id, pid):
				sent.append(unit.id)
				homes[str(unit.id)] = home
		if not sent:
			return False, "Your men can't find a way there."
		state["raids"].append({"raider": by.id, "rival": rival_id, "pid": pid, "units": sent, "homes": homes,
							   "since": self._state_today(), "fought": False})
		men = sum(int(self._find_unit_by_id(u).soldiers) for u in sent)
		text = (f"{self._person_name(by)}'s men ({men:,}) ride on {self._person_name(rival)}'s estancias at "
				f"{self.province_label(pid)}.")
		self._state_log(tag, state, text, tell=player is not None and player.id in (by.id, rival_id))
		return True, text

	def _raiders(self, tag, lord_id, pid):
		near = self._land_within(pid, RAID_HOPS)
		combat = getattr(self, "combat", None)
		busy = {u for r in self._rivalry(tag)["raids"] for u in r["units"]}
		return [u for u in self.lord_units(tag, lord_id)
				if u.location in near and getattr(u, "status", None) not in (0, 18) and u.id not in busy
				and getattr(u, "type", None) in RAID_TYPES and not (combat is not None and combat.in_battle(u.id))]

	def daily_rivalry(self):
		"""Settle the raids: raiders who hold the fief with no defender left win; raiders all gone,
		driven back, or out for RAID_DAYS, lose."""
		combat = getattr(self, "combat", None)
		today = self._state_today()
		for tag, state in sorted(self._states().items()):
			self._rivalry(tag)
			for raid in list(state["raids"]):
				pid = raid["pid"]
				units = [u for u in (self._find_unit_by_id(i) for i in raid["units"])
						 if u is not None and int(getattr(u, "soldiers", 0) or 0) > 0]
				battle = combat.battles.get(pid) if combat is not None else None
				if battle is not None and getattr(battle, "feud", None) and any(u.id in battle.members() for u in units):
					raid["fought"] = True
					continue                     # the fight goes on
				if any(combat is not None and combat.in_battle(u.id) for u in units):
					continue
				feud = self.feud_between(tag, raid["raider"], raid["rival"])
				if feud is None:
					self._raid_home(state, raid, units)
					continue
				here = [u for u in units if u.location == pid and self._find_movement_index(u.id) is None]
				defenders = [u for u in self.lord_units(tag, raid["rival"])
							 if u.location == pid and int(getattr(u, "soldiers", 0) or 0) > 0]
				on_way = [u for u in units if self._find_movement_index(u.id) is not None
						  or any(e and e[0] == u.id for e in getattr(self, "mobilization_queue", []))]
				if here and not defenders:
					self._raid_done(tag, state, raid, feud, units, won=True)
				elif not units or (not here and not on_way) or today - raid["since"] > RAID_DAYS:
					self._raid_done(tag, state, raid, feud, units, won=False)

	def _raid_done(self, tag, state, raid, feud, units, won):
		player = self.people_manager.get_player()
		by = self.people_manager.get_person(raid["raider"])
		rival = self.people_manager.get_person(raid["rival"])
		winner = by if won else rival
		feud["score"][str(winner.id)] = feud["score"].get(str(winner.id), 0) + 1
		where = self.province_label(raid["pid"])
		if won:
			loot = self._burn_estancias(raid["pid"], by, rival)
			rival.influence = max(0, rival.influence - 3)
			by.influence = min(100, by.influence + 2)
			text = f"{self._person_name(by)}'s men raid {where}: estancias burnt, {loot:,} carried off."
		elif raid["fought"]:
			text = f"{self._person_name(rival)}'s men beat off {self._person_name(by)}'s raid on {where}."
		else:
			text = f"{self._person_name(by)}'s raid on {where} comes to nothing."
		self._state_log(tag, state, text, tell=player is not None and player.id in (by.id, rival.id))
		self._raid_home(state, raid, units)
		self._settle_feud(tag, state, feud)

	def _raid_home(self, state, raid, units):
		if raid in state["raids"]:
			state["raids"].remove(raid)
		for unit in units:
			home = raid["homes"].get(str(unit.id))
			if home and unit.location != home and not (getattr(self, "combat", None) and self.combat.in_battle(unit.id)):
				self.pathing(unit.id, home)

	def _burn_estancias(self, pid, raider, rival):
		province = self.game_map.get_province_object_by_id(pid)
		for building in getattr(province, "buildings", []) if province is not None else []:
			if building.building_type == FARM:
				building.health = max(10, building.health - RAID_DAMAGE)
		loot = min(RAID_LOOT_CAP, int(int(getattr(rival, "wealth", 0) or 0) * RAID_LOOT))
		rival.wealth = int(getattr(rival, "wealth", 0) or 0) - loot
		raider.wealth = int(getattr(raider, "wealth", 0) or 0) + loot
		return loot

	def _settle_feud(self, tag, state, feud):
		"""A claimant FEUD_WIN points ahead takes the claimed fief; the feud ends."""
		claim = feud.get("claim")
		a, b = feud["a"], feud["b"]
		lead = feud["score"].get(str(a), 0) - feud["score"].get(str(b), 0)
		if not claim or lead < FEUD_WIN or self.fief(tag, claim) is None or self.fief(tag, claim)["lord"] != b:
			return
		winner = self.people_manager.get_person(a)
		self.grant_fief(tag, claim, winner, why=f"won in the feud with {self._person_name(self.people_manager.get_person(b))}")
		state["feuds"].remove(feud)

	def end_feud(self, rival_id):
		"""End a feud (20 IP)."""
		player = self.people_manager.get_player()
		tag = player.nation
		state = self._rivalry(tag)
		feud = self.feud_between(tag, player.id, rival_id) if state else None
		if feud is None:
			return False, "You aren't feuding with them."
		ok, why = self._pay(player, ip=PEACE_IP)
		if not ok:
			return False, why
		rival = self.people_manager.get_person(rival_id)
		state["feuds"].remove(feud)
		self.politics.add_opinion_modifier(rival, player.id, "Made peace with us", 15, months=24)
		text = f"You make peace with {self._person_name(rival)}."
		self._state_log(tag, state, text)
		return True, text

	# --- Terms ------------------------------------------------------------------------------

	def feud_lead(self, feud, person_id):
		other = feud["b"] if feud["a"] == person_id else feud["a"]
		return feud["score"].get(str(person_id), 0) - feud["score"].get(str(other), 0)

	def terms_fiefs(self, by, rival):
		"""The rival's fiefs beside the winner's they may demand (the claimed one first)."""
		tag = by.nation
		feud = self.feud_between(tag, by.id, rival.id)
		fiefs = self.claimable_fiefs(by, rival)
		claim = feud.get("claim") if feud else 0
		return sorted(fiefs, key=lambda p: (p != claim, p))

	def terms_open(self, rival_id, by=None):
		"""The terms the lord (default the player) may demand of a rival: {term: fief or 0}."""
		by = by or self.people_manager.get_player()
		tag = getattr(by, "nation", None)
		feud = self.feud_between(tag, by.id, rival_id) if self._rivalry(tag) else None
		rival = self.people_manager.get_person(rival_id)
		if feud is None or rival is None or feud.get("wait", {}).get(str(by.id), -1) >= self._state_today():
			return {}
		lead = self.feud_lead(feud, by.id)
		found = {}
		if lead >= TERMS_LEAD["tribute"]:
			found["tribute"] = 0
		state = self._rivalry(tag)
		if (lead >= TERMS_LEAD["fealty"] and self.liege_of(tag, rival.id) is not by
				and rival.id != state["governor"]):
			found["fealty"] = 0
		fiefs = self.terms_fiefs(by, rival)
		if lead >= TERMS_LEAD["fief"] and fiefs:
			found["fief"] = fiefs[0]
		return found

	def tribute_amount(self, payer):
		return max(TRIBUTE_MIN, int(int(getattr(payer, "wealth", 0) or 0) * TRIBUTE_SHARE))

	def terms_chance(self, rival_id, term, by=None):
		"""How likely the rival is to accept the terms (%)."""
		by = by or self.people_manager.get_player()
		tag = by.nation
		feud = self.feud_between(tag, by.id, rival_id)
		rival = self.people_manager.get_person(rival_id)
		if feud is None or rival is None:
			return 0
		lead = self.feud_lead(feud, by.id)
		chance = 35 + 15 * (lead - TERMS_LEAD[term]) - TERMS_HARSH[term]
		pids = self.fiefs_of(tag, rival.id)
		mine = sum(self.lord_strength(tag, by.id, pid, hops=1) for pid in pids)
		theirs = sum(int(u.soldiers) for u in self.lord_units(tag, rival.id)) or 1
		chance += 20 if mine >= 1.5 * theirs else (5 if mine >= theirs else -15)
		chance += {1: -15, 2: 15}.get(getattr(rival, "Personality", None), 0)
		chance += self.politics.opinion(rival, by) / 5
		return int(max(5, min(95, chance)))

	def demand_terms(self, rival_id, term, by=None):
		"""End a feud on terms (1 AP for the player): tribute, fealty or a fief. The rival decides at
		once, or a player rival in an event."""
		player = self.people_manager.get_player()
		by = by or player
		tag = by.nation
		state = self._rivalry(tag)
		rival = self.people_manager.get_person(rival_id)
		feud = self.feud_between(tag, by.id, rival_id) if state else None
		open_terms = self.terms_open(rival_id, by)
		if feud is None or rival is None:
			return False, "You aren't feuding with them."
		if term not in open_terms:
			need = TERMS_LEAD.get(term, 0)
			return False, f"You need to be {need} ahead in the feud for that, and not to have been refused lately."
		if by is player:
			ok, why = self._pay(player, TERMS_AP)
			if not ok:
				return False, why
		pid = open_terms[term]
		if rival is player:
			self._offer_terms_event(tag, by, rival, term, pid)
			return True, f"{self._person_name(by)} sends you terms."
		chance = self.terms_chance(rival_id, term, by)
		rng = random.Random(f"terms-{tag}-{by.id}-{rival.id}-{term}-{self._state_today()}")
		if rng.random() * 100 < chance:
			return True, self._accept_terms(tag, state, feud, by, rival, term, pid)
		return False, self._refuse_terms(tag, state, feud, by, rival, term, chance)

	def _terms_label(self, by, rival, term, pid):
		if term == "tribute":
			return (f"tribute ({self.tribute_amount(rival):,} a month now, {int(TRIBUTE_SHARE * 100)}% of the money, "
					f"for {TRIBUTE_MONTHS} months)")
		if term == "fealty":
			return f"to swear fealty to {self._person_name(by)}"
		return f"{self.province_label(pid)}"

	def _accept_terms(self, tag, state, feud, by, rival, term, pid):
		player = self.people_manager.get_player()
		if feud in state["feuds"]:
			state["feuds"].remove(feud)
		state["raids"] = [r for r in state["raids"] if {r["raider"], r["rival"]} != {by.id, rival.id}]
		by.influence = min(100, by.influence + 3)
		rival.influence = max(0, rival.influence - 3)
		if term == "tribute":
			state["tributes"].append({"payer": rival.id, "payee": by.id, "until": self._state_today() + 30 * TRIBUTE_MONTHS})
			self.politics.add_opinion_modifier(rival, by.id, "Makes us pay tribute", -15, months=TRIBUTE_MONTHS)
			text = f"{self._person_name(rival)} yields to {self._person_name(by)} and will pay tribute for {TRIBUTE_MONTHS} months."
		elif term == "fealty":
			old = self.liege_of(tag, rival.id)
			if state["lieges"].get(str(by.id)) == rival.id:      # the vassal humbles their liege
				state["lieges"][str(by.id)] = old.id if old is not None and old.id != by.id else state["governor"]
			self._swear(state, rival, old, by)
			self.politics.add_opinion_modifier(rival, by.id, "Forced me to kneel", -20, months=36)
			text = f"{self._person_name(rival)} yields and swears fealty to {self._person_name(by)}."
		else:
			self.grant_fief(tag, pid, by, why=f"ceded by {self._person_name(rival)} to end the feud")
			text = f"{self._person_name(rival)} yields {self.province_label(pid)} to {self._person_name(by)} to end the feud."
		self._state_log(tag, state, text, tell=player is not None and player.id in (by.id, rival.id))
		return text

	def _refuse_terms(self, tag, state, feud, by, rival, term, chance):
		player = self.people_manager.get_player()
		feud.setdefault("wait", {})[str(by.id)] = self._state_today() + TERMS_WAIT
		self.politics.add_opinion_modifier(rival, by.id, "Demanded too much", -10, months=12)
		text = f"{self._person_name(rival)} refuses {self._person_name(by)}'s terms" + (f" ({chance}%)." if by is player else ".")
		self._state_log(tag, state, text, tell=player is not None and player.id in (by.id, rival.id))
		return text

	def _offer_terms_event(self, tag, by, rival, term, pid):
		events = getattr(self, "events", None)
		if events is None or not hasattr(events, "offer"):
			return
		from events import Event, EventOption
		what = self._terms_label(by, rival, term, pid)
		spec = {"kind": "feud_terms", "state": tag, "by": by.id, "rival": rival.id, "term": term, "pid": pid}
		accept = EventOption("Yield", {"state": dict(spec, accept=True, label=f"End the feud: {what}")})
		refuse = EventOption("Fight on", {"state": dict(spec, accept=False, label="The feud goes on; they think less of you")})
		events.offer(Event(id=f"feud_terms_{by.id}_{rival.id}_{self._state_today()}", title="Terms in the feud",
						   text=f"{self._person_name(by)} is ahead in the feud and offers to end it: they demand {what}.",
						   nation=self.player_nation, options=[accept, refuse]), self.player_nation)

	def answer_feud_terms(self, spec):
		"""The player's answer to an AI lord's terms (the event)."""
		tag = spec.get("state")
		state = self._rivalry(tag)
		by = self.people_manager.get_person(spec.get("by") or 0)
		rival = self.people_manager.get_person(spec.get("rival") or 0)
		feud = self.feud_between(tag, spec.get("by"), spec.get("rival")) if state else None
		if feud is None or by is None or rival is None:
			return "The feud is over already."
		term, pid = spec.get("term"), int(spec.get("pid") or 0)
		if term == "fief" and (self.fief(tag, pid) is None or self.fief(tag, pid)["lord"] != rival.id):
			return "That fief isn't yours to give any more."
		if spec.get("accept"):
			return self._accept_terms(tag, state, feud, by, rival, term, pid)
		return self._refuse_terms(tag, state, feud, by, rival, term, 0)

	def monthly_tributes(self, tag, state):
		player = self.people_manager.get_player()
		today = self._state_today()
		for tribute in list(state["tributes"]):
			payer = self.people_manager.get_person(tribute["payer"])
			payee = self.people_manager.get_person(tribute["payee"])
			if (payer is None or payee is None or not payer.alive or not payee.alive or today > tribute["until"]
					or not self.fiefs_of(tag, payer.id)):
				state["tributes"].remove(tribute)
				if payer is not None and payee is not None:
					self._state_log(tag, state, f"{self._person_name(payer)}'s tribute to {self._person_name(payee)} ends.",
									tell=player is not None and player.id in (payer.id, payee.id))
				continue
			amount = min(int(getattr(payer, "wealth", 0) or 0), self.tribute_amount(payer))
			payer.wealth = int(getattr(payer, "wealth", 0) or 0) - amount
			payee.wealth = int(getattr(payee, "wealth", 0) or 0) + amount
			tribute["paid"] = int(tribute.get("paid", 0)) + amount

	def tributes_of(self, tag, person_id):
		"""(paid to the person, paid by the person) tribute entries."""
		state = self._rivalry(tag)
		if not state:
			return [], []
		return ([t for t in state["tributes"] if t["payee"] == person_id],
				[t for t in state["tributes"] if t["payer"] == person_id])

	def _ai_terms(self, tag, state, rng):
		player = self.people_manager.get_player()
		for feud in list(state["feuds"]):
			for side in (feud["a"], feud["b"]):
				lord = self.people_manager.get_person(side)
				if lord is None or lord is player or not lord.alive or lord.Personality == 0:
					continue
				rival = feud["b"] if side == feud["a"] else feud["a"]
				found = self.terms_open(rival, lord)
				if not found or rng.random() >= AI_TERMS_CHANCE:
					continue
				order = ("fief", "fealty", "tribute") if lord.Personality == 1 else ("fealty", "tribute", "fief")
				term = next(t for t in order if t in found)
				self.demand_terms(rival, term, by=lord)
				break

	def grant_fief(self, tag, pid, person, why=""):
		"""The fief passes to person: they lead its militia (or name one of their family) and its
		deputy; the old lord loses it (and a landless one their place in the lieges)."""
		state = self._rivalry(tag)
		fief = state["fiefs"][str(pid)]
		old = self.people_manager.get_person(fief["lord"]) if fief.get("lord") else None
		player = self.people_manager.get_player()
		fief["lord"] = person.id
		if old is not None and old.id != person.id:
			self.politics.add_opinion_modifier(old, person.id, "Took my land", -50, months=120)
			if not self.fiefs_of(tag, old.id):
				for vassal, liege in list(state["lieges"].items()):
					if liege == old.id:
						state["lieges"][vassal] = state["lieges"].get(str(person.id), state["governor"]) \
							if int(vassal) != person.id else state["governor"]
				state["lieges"].pop(str(old.id), None)
		if str(person.id) not in state["lieges"] and person.id != state["governor"]:
			boss = state.get("bosses", {}).get(fief["region"], {}).get(str(int(person.party or 0)))
			state["lieges"][str(person.id)] = boss if boss and boss != person.id else state["governor"]
		with self._fief_lock():
			unit = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
			if unit is not None:
				leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
				if leader is not None and leader.id != person.id:
					unit.set_unit_leader(0)
					leader.Unit = 0
					leader.give_job(0)
				options = [p for p in self.militia_candidates(person, pid) if p.id != person.id] if person is player else \
					self.militia_candidates(person, pid)
				if person is player and self.player_led_unit() is None and not options:
					options = [person]
				if options:
					self._set_militia_commander(state, pid, options[0])
		deputy = self.people_manager.get_person(fief.get("deputy") or 0)
		if deputy is None or deputy.familyName != person.familyName:
			fief["deputy"] = self._pick_deputy(state, pid).id if person is not player else person.id
		text = f"{self._person_name(person)} takes {self.province_label(pid)}" + (f" ({why})." if why else ".")
		self._state_log(tag, state, text, tell=player is not None and (person is player or (old is not None and old is player)))
		return text

	# --- Heirless fiefs ---------------------------------------------------------------------

	def fief_left_vacant(self, tag, pid):
		"""statePolitics' heirs: a lord died with no family; the fief lies vacant a while."""
		state = self._rivalry(tag)
		state["vacant"][str(pid)] = self._state_today() + VACANT_DAYS
		player = self.people_manager.get_player()
		near_player = player is not None and int(pid) in self.seizable_fiefs()
		self._state_log(tag, state, f"{self.province_label(pid)} has no heir: its neighbours eye it.", tell=near_player)

	def seizable_fiefs(self, person=None):
		person = person or self.people_manager.get_player()
		tag = getattr(person, "nation", None)
		state = self._rivalry(tag)
		if not state or person is None:
			return []
		near = set()
		for pid in self.fiefs_of(tag, person.id):
			near |= self._land_within(pid, 1)
		return sorted(int(k) for k in state["vacant"] if int(k) in near)

	def _fief_garrison(self, tag, pid):
		fief = self.fief(tag, pid)
		unit = self._find_unit_by_id(fief.get("militia")) if fief and fief.get("militia") else None
		return int(getattr(unit, "soldiers", 0) or 0) if unit is not None else 0

	def seize_fief(self, pid, by=None):
		"""Seize a vacant neighbouring fief (1 AP, 25 IP for the player): men close by must
		outnumber half its leaderless militia."""
		player = self.people_manager.get_player()
		by = by or player
		tag = by.nation
		state = self._rivalry(tag)
		if int(pid) not in self.seizable_fiefs(by):
			return False, "There is no vacant fief of yours to seize there."
		if self.lord_strength(tag, by.id, int(pid), hops=1) < self._fief_garrison(tag, pid) / 2:
			return False, "Too few of your men are close enough to hold it."
		if by is player:
			ok, why = self._pay(player, SEIZE_AP, SEIZE_IP)
			if not ok:
				return False, why
		state["vacant"].pop(str(pid), None)
		governor = self.state_governor(tag)
		if governor is not None and governor.id != by.id:
			self.politics.add_opinion_modifier(governor, by.id, "Grabbed a fief", -5, months=12)
		return True, self.grant_fief(tag, int(pid), by, why="seized with no heir to hold it")

	def _vacant_month(self, tag, state, rng):
		today = self._state_today()
		player = self.people_manager.get_player()
		for key in sorted(state["vacant"], key=int):
			pid = int(key)
			takers = []
			for other in sorted(self._land_within(pid, 1) - {pid}):
				fief = state["fiefs"].get(str(other))
				lord = self.people_manager.get_person(fief["lord"]) if fief else None
				if lord is None or lord.Personality == 0 or not lord.alive:
					continue
				strength = self.lord_strength(tag, lord.id, pid, hops=1)
				if strength >= self._fief_garrison(tag, pid) / 2:
					takers.append((strength, -lord.id, lord))
			if takers and rng.random() < 0.5:
				lord = max(takers)[2]
				state["vacant"].pop(key, None)
				self.grant_fief(tag, pid, lord, why="seized with no heir to hold it")
				continue
			if state["vacant"][key] <= today:
				state["vacant"].pop(key, None)
				heir = self._pick_lord(tag, pid, {f["lord"] for f in state["fiefs"].values()})
				if heir is not None:
					self.grant_fief(tag, pid, heir, why="the most influential notable")

	# --- Vassals ----------------------------------------------------------------------------

	def vassal_targets(self):
		"""Lords the player may try to win: of their region (or within FEUD_HOPS), not their
		vassals already, not their liege chain, not the president."""
		player = self.people_manager.get_player()
		tag = getattr(player, "nation", None)
		state = self._rivalry(tag)
		if not state or not self.player_fiefs():
			return []
		regions = {state["fiefs"][str(pid)]["region"] for pid in self.player_fiefs()}
		near = set()
		for pid in self.player_fiefs():
			near |= self._land_within(pid, FEUD_HOPS)
		chain, liege = set(), self.liege_of(tag, player.id)
		while liege is not None and liege.id not in chain:
			chain.add(liege.id)
			liege = self.liege_of(tag, liege.id)
		found = []
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			lord = self.people_manager.get_person(fief["lord"])
			if lord is None or lord.id == player.id or lord.id in chain or lord.id == state["governor"]:
				continue
			if fief["region"] not in regions and int(pid) not in near:
				continue
			liege = self.liege_of(tag, lord.id)
			if liege is not None and liege.id == player.id:
				continue
			if lord not in found:
				found.append(lord)
		return found

	def approach_lord(self, lord_id):
		"""Court a lord (1 AP): they think a little better of the player, and listen to an offer
		for APPROACH_DAYS days."""
		player = self.people_manager.get_player()
		tag = player.nation
		state = self._rivalry(tag)
		lord = self.people_manager.get_person(lord_id)
		if lord is None or lord not in self.vassal_targets():
			return False, "You can't court them."
		ok, why = self._pay(player, APPROACH_AP)
		if not ok:
			return False, why
		state["approached"][str(lord.id)] = self._state_today() + APPROACH_DAYS
		self._set_modifier(lord, player.id, "Courted me", 5, 6) if hasattr(self, "_set_modifier") else None
		text = (f"You court {self._person_name(lord)}: protection {self.vassal_chance(lord, 'protection')}%, "
				f"money {self.vassal_chance(lord, 'money', MONEY_OFFERS[1])}%.")
		return True, text

	def approached(self, lord_id):
		state = self._rivalry(self.player_nation)
		until = state["approached"].get(str(lord_id)) if state else None
		return until is not None and until >= self._state_today()

	def vassal_chance(self, lord, offer, money=0):
		player = self.people_manager.get_player()
		tag = player.nation
		liege = self.liege_of(tag, lord.id)
		opinion = self.politics.opinion(lord, player)
		chance = 10 + opinion / 2
		if liege is not None:
			chance -= self.politics.opinion(lord, liege) / 2
			chance += (player.influence - liege.influence) / 3
		chance += 10 if lord.party == player.party else -15
		if offer == "protection":
			theirs = sum(int(u.soldiers) for u in self.lord_units(tag, lord.id)) or 1
			mine = sum(self.lord_strength(tag, player.id, pid, hops=1) for pid in self.fiefs_of(tag, lord.id))
			chance += 20 if mine >= 1.5 * theirs else (5 if mine >= theirs else -10)
			if self.feuds_of(tag, lord.id):
				chance += 15                 # a lord at feud wants a protector
		else:
			chance += money / 50
		if hasattr(self, "border_vassal_bonus"):
			chance += self.border_vassal_bonus(lord)
		return int(max(5, min(90, chance)))

	def offer_vassalage(self, lord_id, offer="protection", money=MONEY_OFFERS[1]):
		"""Offer a courted lord protection (1 AP, 20 IP) or money (1 AP and the money) to swear to
		the player."""
		player = self.people_manager.get_player()
		tag = player.nation
		state = self._rivalry(tag)
		lord = self.people_manager.get_person(lord_id)
		if lord is None or lord not in self.vassal_targets():
			return False, "You can't win them."
		if not self.approached(lord.id):
			return False, "Court them first."
		if offer == "money":
			money = int(money)
			if int(getattr(player, "wealth", 0) or 0) < money:
				return False, f"You haven't {money:,} to offer."
			ok, why = self._pay(player, OFFER_AP)
		else:
			ok, why = self._pay(player, OFFER_AP, PROTECTION_IP)
		if not ok:
			return False, why
		chance = self.vassal_chance(lord, offer, money)
		state["approached"].pop(str(lord.id), None)
		rng = random.Random(f"vassal-{tag}-{player.id}-{lord.id}-{self._state_today()}")
		liege = self.liege_of(tag, lord.id)
		if offer == "money":
			player.wealth = int(player.wealth) - money
			lord.wealth = int(getattr(lord, "wealth", 0) or 0) + money
		if rng.random() * 100 >= chance:
			if offer == "money":
				player.wealth = int(player.wealth) + money // 2     # half comes back
				lord.wealth = int(lord.wealth) - money // 2
				self.politics.add_opinion_modifier(lord, player.id, "Tried to buy me", -5, months=12)
			if liege is not None:
				self.politics.add_opinion_modifier(liege, player.id, "Courts my vassals", -10, months=18)
			return False, f"{self._person_name(lord)} stays with {self._person_name(liege)} ({chance}%)."
		self._swear(state, lord, liege, player)
		text = f"{self._person_name(lord)} swears fealty to you" + (f", leaving {self._person_name(liege)}." if liege else ".")
		self._state_log(tag, state, text)
		return True, text

	# --- The boss post ----------------------------------------------------------------------

	def boss_of(self, tag, region, party):
		state = self.feudal_state(tag)
		boss_id = state.get("bosses", {}).get(region, {}).get(str(int(party or 0))) if state else None
		return self.people_manager.get_person(boss_id or 0)

	def player_boss_challenge(self):
		"""(region, boss, player's power, boss's power) for the post the player may contest, or None."""
		player = self.people_manager.get_player()
		tag = getattr(player, "nation", None)
		state = self.feudal_state(tag)
		if not state or not self.player_fiefs():
			return None
		region = state["fiefs"][str(self.player_fiefs()[0])]["region"]
		boss = self.boss_of(tag, region, player.party)
		if boss is None or boss.id == player.id:
			return None
		return region, boss, self.lord_power(tag, player), self.lord_power(tag, boss)

	def boss_chance(self):
		found = self.player_boss_challenge()
		if found is None:
			return 0
		_, _, mine, theirs = found
		return int(max(5, min(90, 50 + (mine - theirs) * 2)))

	def challenge_boss(self):
		"""Contest the region's boss post (1 AP, 40 IP): needs at least 80% of the boss's power."""
		player = self.people_manager.get_player()
		found = self.player_boss_challenge()
		if found is None:
			return False, "There is no boss post for you to contest."
		region, boss, mine, theirs = found
		if mine < 0.8 * theirs:
			return False, f"You are too weak to challenge {self._person_name(boss)} ({mine} against {theirs})."
		ok, why = self._pay(player, CHALLENGE_AP, CHALLENGE_IP)
		if not ok:
			return False, why
		chance = self.boss_chance()
		rng = random.Random(f"boss-{player.nation}-{player.id}-{self._state_today()}")
		if rng.random() * 100 >= chance:
			player.influence = max(0, player.influence - 5)
			self.politics.add_opinion_modifier(boss, player.id, "Challenged me", -20, months=24)
			return False, f"The lords of {region} stand by {self._person_name(boss)} ({chance}%)."
		return True, self._take_boss_post(player.nation, region, player, boss)

	def _take_boss_post(self, tag, region, person, boss):
		state = self.feudal_state(tag)
		party = str(int(person.party or 0))
		state["bosses"].setdefault(region, {})[party] = person.id
		old_liege = self.liege_of(tag, person.id)
		state["lieges"][str(person.id)] = state["governor"]
		moved = 0
		for vassal in self.vassals_of(tag, boss.id):
			if vassal.id == person.id:
				continue
			vassal_region = next((f["region"] for f in state["fiefs"].values() if f["lord"] == vassal.id), "")
			if vassal_region == region:
				state["lieges"][str(vassal.id)] = person.id
				moved += 1
		state["lieges"][str(boss.id)] = person.id
		self.politics.add_opinion_modifier(boss, person.id, "Took my place as boss", -30, months=60)
		if old_liege is not None and old_liege.id not in (boss.id, state["governor"]):
			self.politics.add_opinion_modifier(old_liege, person.id, "Rose above me", -10, months=24)
		player = self.people_manager.get_player()
		text = (f"{self._person_name(person)} is the boss of {region} now: {self._person_name(boss)} and "
				f"{moved} other lord(s) answer to them.")
		self._state_log(tag, state, text, tell=player is not None and player.id in (person.id, boss.id))
		return text

	# --- Monthly ----------------------------------------------------------------------------

	def monthly_rivalry(self):
		for tag, state in sorted(self._states().items()):
			self._rivalry(tag)
			rng = random.Random(f"rivalry-{tag}-{self.current_year}-{self.current_month}")
			self._vacant_month(tag, state, rng)
			self.monthly_tributes(tag, state)
			self._ai_feuds(tag, state, rng)
			self._ai_terms(tag, state, rng)
			self._ai_bosses(tag, state, rng)

	def _ai_feuds(self, tag, state, rng):
		player = self.people_manager.get_player()
		for feud in list(state["feuds"]):
			for side in (feud["a"], feud["b"]):
				lord = self.people_manager.get_person(side)
				if lord is None or not lord.alive:
					state["feuds"].remove(feud)
					break
				if lord.Personality == 0 or rng.random() >= AI_RAID_CHANCE:
					continue
				rival = feud["b"] if side == feud["a"] else feud["a"]
				attack, defence, pid = self.raid_odds(rival, lord)
				if pid is not None and attack > 0.6 * defence:
					self.raid_estancias(rival, by=lord)
				if feud not in state["feuds"]:
					break
		lords = sorted({f["lord"] for f in state["fiefs"].values()})
		for lord_id in lords:
			lord = self.people_manager.get_person(lord_id)
			if lord is None or lord.Personality == 0 or not lord.alive or lord.id == state["governor"]:
				continue
			if self.feuds_of(tag, lord.id):
				continue
			chance = AI_FEUD_CHANCE * (2 if lord.Personality == 1 else 0.5 if lord.Personality == 2 else 1)
			if rng.random() >= chance:
				continue
			rivals = [p for p in self.feud_targets(lord) if self.politics.opinion(lord, p) <= AI_FEUD_OPINION]
			if not rivals:
				continue
			rival = min(rivals, key=lambda p: (self.politics.opinion(lord, p), p.id))
			claims = self.claimable_fiefs(lord, rival) if lord.Personality == 1 else []
			self.declare_feud(rival.id, claims[0] if claims else 0, by=lord)

	def _ai_bosses(self, tag, state, rng):
		for region, bosses in sorted(state.get("bosses", {}).items()):
			for party, boss_id in sorted(bosses.items()):
				boss = self.people_manager.get_person(boss_id)
				power = self.lord_power(tag, boss)
				rivals = []
				for fief in state["fiefs"].values():
					lord = self.people_manager.get_person(fief["lord"])
					if (lord is None or lord.Personality == 0 or not lord.alive or fief["region"] != region
							or str(int(lord.party or 0)) != party or lord.id == boss_id):
						continue
					if self.lord_power(tag, lord) > power + AI_BOSS_MARGIN:
						rivals.append(lord)
				if rivals and rng.random() < AI_BOSS_CHANCE and boss is not None:
					new = max(rivals, key=lambda p: (self.lord_power(tag, p), -p.id))
					self._take_boss_post(tag, region, new, boss)
