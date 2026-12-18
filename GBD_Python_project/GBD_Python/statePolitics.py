"""Brazil's states as fiefs (mixed into simulation.Simulation; data in QgizFiles/state_politics.json).

Rio Grande do Sul works almost like a feudal realm, in the manner of Crusader Kings: instead of a
faction the player manages a family, and every family head is someone's vassal.

- Fiefs: every province of the state except its capital is held by a family. Its head, the
  coronel (the lord), leads the province's militia (or names someone of the family to lead it)
  and names the province's deputy to the state's only house, the Assembleia dos Representantes.
  The capital is the state government's: its president names the capital's seats.
- Lieges: in each region the most influential lord of each party is its boss and answers to the
  state's president; the region's other lords answer to the boss of their party. A lord who
  thinks badly of their liege may swear to another.
- The assembly elects the president when the term ends: the leader of the party with the most
  seats. A family's party is its head's: the members follow it.
- The player (when they play the state) is the head of a family holding a fief. They command their
  fief's militia, and the levies of their vassals while called up; the Brigada Militar and the
  federal army only through a commission (they then command that unit and what is under it). The
  state president holds every power a ministry would give; the player only once they are president.
- Every roll is on its own seed, so the rest of the game's random numbers don't change.

State kept in `self.state_politics` ({tag: dict}), saved with the simulation.
"""
import contextlib
import json
import random

import ranks
from gamePaths import DATA_DIR

STATE_POLITICS_JSON = DATA_DIR / "state_politics.json"
MILITIA = 6
ADULT = 18
LORD_TYPES = (3, 5, 2, 1, 0, 4)            # who heads a family's fief first: politicians, notables, ...
LORD_RANK = ranks.RANKS.index("Colonel")   # a lord leading their militia is its coronel

DEPUTY_IP = 5
COMMANDER_AP = 1
LEVY_AP, LEVY_IP = 1, 15
LEVY_SHARE, LEVY_CAP = 0.02, 0.05          # a levy raises 2% of the province, up to 5% under arms
FEALTY_AP, FEALTY_IP, FEALTY_DAYS = 1, 20, 180
CALL_AP, CALL_DAYS = 1, 90
COMMISSION_AP, COMMISSION_IP, COMMISSION_DAYS = 1, 30, 90
COMMISSION_TYPES = (1, 2, 3, 5)             # infantry, cavalry, artillery and HQs: never supply columns
SWITCH_OPINION, SWITCH_CHANCE = -25, 0.10  # an AI lord this unhappy with their liege may swear to another
FIEF_IP_PER_DAY, VASSAL_IP_PER_DAY = 0.4, 0.15
FREE_IP_PER_DAY = 1.0                       # a player with no government above them (Brazil)

_SPEC_CACHE = {}


def load_state_spec(path=STATE_POLITICS_JSON):
	key = str(path)
	if key not in _SPEC_CACHE:
		try:
			with open(path, encoding="utf-8") as handle:
				data = json.load(handle)
		except (OSError, ValueError) as error:
			print(f"State politics: can't read {path}: {error}")
			data = {}
		_SPEC_CACHE[key] = {tag: spec for tag, spec in data.items() if not tag.startswith("_") and isinstance(spec, dict)}
	return _SPEC_CACHE[key]


class StatePoliticsMixin:

	# --- Setup ------------------------------------------------------------------------------

	def setup_state_politics(self, path=STATE_POLITICS_JSON):
		"""Make the fiefs, their lords, lieges, militia commanders and deputies (game start)."""
		self.state_politics = {}
		for tag, spec in sorted(load_state_spec(path).items()):
			if self.nation_manager is not None and self.nation_manager.get_nation(tag) is None:
				continue
			saved = random.getstate()
			random.seed(str(spec.get("seed", f"state-{tag}")))
			try:
				self.state_politics[tag] = self._setup_state(tag, spec)
			finally:
				random.setstate(saved)
		return self.state_politics

	def _setup_state(self, tag, spec):
		people = self.people_manager
		politics = self.politics
		nation = self.nation_manager.get_nation(tag) if self.nation_manager is not None else None
		capital = int(nation.return_capital_id_int()) if nation is not None and nation.return_capital_id_int() else 0
		state = {
			"assembly": str(spec.get("assembly", "Assembly")),
			"capital": capital,
			"capital_seats": int(spec.get("capital_seats", 3)),
			"governing_party": int(spec.get("governing_party", 0)),
			"opposition_party": int(spec.get("opposition_party", 0)),
			"term_ends": list(spec.get("term_ends", [self.current_year + 4, 1])),
			"term_years": int(spec.get("term_years", 4)),
			"governor": 0,
			"fiefs": {},
			"lieges": {},
			"bosses": {},
			"capital_deputies": [],
			"called": {},
			"last": {},
			"log": [],
		}
		# The government and the opposition's leaders.
		named = {}
		for role, row in [("governor", spec.get("governor"))] + [("leader", r) for r in spec.get("leaders", [])]:
			if not row:
				continue
			person = people.create_person(str(row.get("name", "")), str(row.get("family", "")), int(row.get("born", 1860)),
										  int(row.get("month", 1)), tag, int(row.get("home", capital)), int(row.get("party", 0)),
										  int(row.get("loyalty", 60)), int(row.get("influence", 60)), int(row.get("type", 3)),
										  int(row.get("personality", 3)), gender=str(row.get("gender", "m")))
			person.bio = str(row.get("bio", ""))
			person.party_loyalty = 100
			person.faction = int(row.get("faction", 0) or 0)
			people.important_people.append(person.id)
			named[person.id] = person
			party = politics.parties.get(person.party) if politics is not None else None
			faction = politics.factions.get(person.faction) if politics is not None else None
			if role == "governor":
				state["governor"] = person.id
				if party is not None:
					party.leader_id = person.id
			elif party is not None and not party.leader_id:
				party.leader_id = person.id
			if faction is not None and not faction.leader_id:
				faction.leader_id = person.id
		# Everyone of the state takes a party by the region they live in.
		regions = spec.get("regions", {})
		region_of = {int(pid): name for name, row in regions.items() for pid in row.get("provinces", [])}
		lean = {name: float(row.get("federalist", 0.3)) for name, row in regions.items()}
		gov_party, opp_party = state["governing_party"], state["opposition_party"]
		for person in people.people_list[1:]:
			if person is None or person.nation != tag or person.id in named or not gov_party:
				continue
			start = getattr(self, "player_start_party", (0, 0)) if person.Personality == 0 else (0, 0)
			if start[0] in (gov_party, opp_party) and start[0]:
				person.party, person.faction = start           # the player's own (player_characters.json)
				continue
			share = lean.get(region_of.get(person.home), 0.25)
			person.party = opp_party if (opp_party and random.random() < share) else gov_party
			person.faction = politics.pick_faction(person, rng=random) if politics is not None else 0
		# The fiefs and their lords.
		provinces = sorted((p for p in getattr(self.game_map, "provinceObjects", []) if not p.iswater
							and getattr(p, "owner", None) == tag and p.province_id != capital), key=lambda p: p.province_id)
		lords_taken = set()
		player = people.get_player()
		for province in provinces:
			pid = province.province_id
			lord = None
			if player is not None and player.nation == tag and player.home == pid and player.id not in lords_taken:
				lord = player
			lord = lord or next((p for p in named.values() if p.home == pid and p.id != state["governor"]
								 and p.id not in lords_taken), None)
			lord = lord or self._pick_lord(tag, pid, lords_taken)
			if lord is None:
				lord = self._new_lord(tag, province, region_of.get(pid))
			lords_taken.add(lord.id)
			fief = {"lord": lord.id, "deputy": 0, "militia": "", "region": region_of.get(pid, ""), "commander": 0}
			state["fiefs"][str(pid)] = fief
			self._family_follows(tag, lord)
			militia = next((u for u in sorted(self._all_units(), key=lambda u: str(u.id))
							if u.nation == tag and getattr(u, "type", None) == MILITIA and u.home == pid), None)
			if militia is not None:
				fief["militia"] = militia.id
				if lord.Personality != 0 or not getattr(lord, "Unit", 0):
					self._set_militia_commander(state, pid, lord)
			fief["deputy"] = self._pick_deputy(state, pid).id
		self._set_bosses_and_lieges(state)
		self._fill_capital_seats(tag, state)
		if player is not None and player.nation == tag:
			player.wealth = max(int(getattr(player, "wealth", 0) or 0), int(spec.get("family_wealth", 1500)))
		return state

	def _region(self, tag, pid):
		"""The region of the state a province is in (the capital and unlisted provinces: '')."""
		for name, row in load_state_spec().get(tag, {}).get("regions", {}).items():
			if int(pid or 0) in row.get("provinces", []):
				return name
		return ""

	def _adults_of(self, tag, pid=None, family=None, region=None):
		"""Living adults of the state; of a province, of a family name, of a region."""
		found = []
		for person in self.people_manager.people_list[1:]:
			if person is None or not person.alive or person.nation != tag or person.get_age() < ADULT:
				continue
			if pid is not None and person.home != pid:
				continue
			if family is not None and person.familyName != family:
				continue
			if region is not None and self._region(tag, person.home) != region:
				continue
			found.append(person)
		return found

	def _pick_lord(self, tag, pid, taken):
		"""The most influential adult of the province, politicians and notables first, not one
		the army has posted as a commander."""
		options = [p for p in self._adults_of(tag, pid) if p.id not in taken and p.Personality != 0 and p.job != 6]
		if not options:
			return None
		rank_of_type = {t: i for i, t in enumerate(LORD_TYPES)}
		return min(options, key=lambda p: (rank_of_type.get(p.type, 9), -p.influence, p.id))

	def _new_lord(self, tag, province, region):
		name, family = self.people_manager.random_name(tag, "m")
		person = self.people_manager.create_person(name, family, random.randint(1840, 1870), random.randint(1, 12), tag,
												   province.province_id, 0, random.randint(30, 80), random.randint(30, 70),
												   5, random.randint(1, 4))
		return person

	def _family_follows(self, tag, lord):
		"""A family's members follow its head's party."""
		if not lord.party:
			return
		for person in self.family_of(lord):
			if person.Personality == 0 or person.party == lord.party:
				continue
			if person.id in self.people_manager.important_people:
				continue
			person.party = lord.party
			person.faction = self.politics.pick_faction(person, rng=random) if self.politics is not None else 0

	def _set_bosses_and_lieges(self, state):
		lords = {}
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			lord = self.people_manager.get_person(fief["lord"])
			if lord is not None:
				lords.setdefault(fief["region"], []).append(lord)
		for region, members in sorted(lords.items()):
			by_party = {}
			for lord in members:
				by_party.setdefault(int(lord.party or 0), []).append(lord)
			bosses = {}
			for party, group in sorted(by_party.items()):
				important = set(self.people_manager.important_people)
				boss = max(group, key=lambda p: (p.id in important, p.influence, -p.id))
				bosses[str(party)] = boss.id
				state["lieges"][str(boss.id)] = state["governor"]
				for lord in group:
					if lord.id != boss.id:
						state["lieges"][str(lord.id)] = boss.id
			state["bosses"][region] = bosses

	def _fill_capital_seats(self, tag, state):
		governor = self.people_manager.get_person(state["governor"])
		party = governor.party if governor is not None else state["governing_party"]
		taken = {f["deputy"] for f in state["fiefs"].values()} | {f["lord"] for f in state["fiefs"].values()}
		options = [p for p in self._adults_of(tag, state["capital"]) if p.party == party and p.id != state["governor"]
				   and p.id not in taken and p.Personality != 0]
		options.sort(key=lambda p: (-p.skill_politics, -p.influence, p.id))
		state["capital_deputies"] = [p.id for p in options[:state["capital_seats"]]]

	# --- Who is who -------------------------------------------------------------------------

	def _states(self):
		return self.__dict__.setdefault("state_politics", {})

	def feudal_state(self, tag):
		"""The state's politics, if tag is a state run as fiefs (Rio Grande do Sul)."""
		return self._states().get(tag)

	def state_governor(self, tag):
		state = self.feudal_state(tag)
		return self.people_manager.get_person(state["governor"]) if state else None

	def feudal_player(self):
		"""True while the player plays a family in a state of fiefs and isn't its president."""
		state = self.feudal_state(self.player_nation)
		player = self.people_manager.get_player()
		return bool(state) and (player is None or state["governor"] != player.id)

	def fief(self, tag, pid):
		state = self.feudal_state(tag)
		return state["fiefs"].get(str(pid)) if state else None

	def lord_of(self, tag, pid):
		fief = self.fief(tag, pid)
		return self.people_manager.get_person(fief["lord"]) if fief else None

	def liege_of(self, tag, person_id):
		state = self.feudal_state(tag)
		if not state:
			return None
		return self.people_manager.get_person(state["lieges"].get(str(person_id), 0) or 0)

	def vassals_of(self, tag, person_id):
		state = self.feudal_state(tag)
		if not state:
			return []
		ids = sorted(int(v) for v, liege in state["lieges"].items() if liege == person_id)
		return [p for p in (self.people_manager.get_person(i) for i in ids) if p is not None]

	def fiefs_of(self, tag, person_id):
		state = self.feudal_state(tag)
		if not state:
			return []
		return sorted(int(pid) for pid, fief in state["fiefs"].items() if fief["lord"] == person_id)

	def player_fiefs(self):
		player = self.people_manager.get_player()
		return self.fiefs_of(self.player_nation, player.id) if player is not None else []

	def family_of(self, person):
		if person is None:
			return []
		region = self._region(person.nation, person.home)
		return [p for p in self._adults_of(person.nation, family=person.familyName, region=region) if p.id != person.id]

	def fief_of_unit(self, unit):
		"""(tag, province id) of the fief whose militia the unit is, or None."""
		state = self.feudal_state(getattr(unit, "nation", None))
		if not state or getattr(unit, "type", None) != MILITIA:
			return None
		pid = getattr(unit, "home", None)
		fief = state["fiefs"].get(str(pid))
		if fief is None or fief.get("militia") != unit.id:
			return None
		return unit.nation, int(pid)

	def fief_commands(self, unit):
		"""Does the player command this militia as its lord, or as liege of its lord while the
		levy is called up?"""
		found = self.fief_of_unit(unit)
		player = self.people_manager.get_player()
		if found is None or player is None:
			return False
		tag, pid = found
		fief = self.fief(tag, pid)
		if fief["lord"] == player.id:
			return True
		called = self.feudal_state(tag)["called"].get(str(unit.id))
		return called is not None and called >= self._state_today()

	def _fief_lock(self):
		lock = self.__dict__.get("_state_lock")      # made at the end of Simulation.__init__
		return lock if lock is not None else contextlib.nullcontext()

	def _state_today(self):
		return self.tick_count // 24

	# --- The assembly -----------------------------------------------------------------------

	def state_assembly(self, tag):
		"""[(seat, deputy, named by)] for every seat: the fiefs', then the capital's."""
		state = self.feudal_state(tag)
		if not state:
			return []
		seats = []
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			seats.append((int(pid), self.people_manager.get_person(fief["deputy"] or 0),
						  self.people_manager.get_person(fief["lord"])))
		governor = self.people_manager.get_person(state["governor"])
		for person_id in state["capital_deputies"]:
			seats.append((state["capital"], self.people_manager.get_person(person_id), governor))
		return seats

	def assembly_seats(self, tag):
		"""{party id: seats}."""
		count = {}
		for _, deputy, _ in self.state_assembly(tag):
			if deputy is not None:
				count[int(deputy.party or 0)] = count.get(int(deputy.party or 0), 0) + 1
		return count

	def _pick_deputy(self, state, pid):
		"""Whom a lord names: someone of the family, the best at politics, else someone of their
		party in the province, else themselves."""
		fief = state["fiefs"][str(pid)]
		lord = self.people_manager.get_person(fief["lord"])
		options = self.deputy_candidates(lord, pid, state)
		options = [p for p in options if p.id != lord.id and p.Personality != 0] or [lord]
		family = [p for p in options if p.familyName == lord.familyName]
		pool = family or options
		return max(pool, key=lambda p: (p.skill_politics + p.influence / 2, -p.id))

	def deputy_candidates(self, lord, pid, state=None):
		if lord is None:
			return []
		tag = lord.nation
		state = state or self.feudal_state(tag)
		elsewhere = set(state["capital_deputies"]) | {f["deputy"] for k, f in state["fiefs"].items() if k != str(pid)}
		elsewhere |= {f["lord"] for k, f in state["fiefs"].items() if k != str(pid)}
		seen, found = set(), []
		for person in [lord] + self.family_of(lord) + self._adults_of(tag, pid):
			if person.id in seen or person.id in elsewhere or person.id == state["governor"]:
				continue
			if person is not lord and person.familyName != lord.familyName and person.party != lord.party:
				continue
			seen.add(person.id)
			found.append(person)
		return found

	# --- Militia ----------------------------------------------------------------------------

	def militia_candidates(self, lord, pid):
		"""Who may lead the fief's militia: the lord and the adults of the family, and the
		province's officers of the lord's party."""
		if lord is None:
			return []
		seen, found = set(), []
		for person in [lord] + self.family_of(lord) + [p for p in self._adults_of(lord.nation, pid)
														if p.type == 1 and p.party == lord.party]:
			if person.id in seen or person.job == 6:
				continue
			unit = self._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
			if unit is not None and getattr(unit, "leader_id", 0) == person.id and self.fief_of_unit(unit) is None:
				continue                         # commands an army unit
			seen.add(person.id)
			found.append(person)
		return found

	def _set_militia_commander(self, state, pid, person):
		fief = state["fiefs"][str(pid)]
		unit = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
		if unit is None:
			return False
		current = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if current is person:
			fief["commander"] = person.id
			return True
		with self._fief_lock():
			if current is not None:
				unit.set_unit_leader(0)
				current.Unit = 0
				current.give_job(0)
			if getattr(person, "Unit", 0):
				old = self._find_unit_by_id(person.Unit)
				if old is not None and self.fief_of_unit(old) is not None and old.leader_id == person.id:
					old.set_unit_leader(0)
					for other in state["fiefs"].values():
						if other.get("militia") == old.id:
							other["commander"] = 0
				else:
					self._detach_person(person)
			needed = self.required_rank(unit)
			if person.id == fief["lord"]:
				needed = max(needed, LORD_RANK)  # the coronel: a colonel of the old National Guard
			if person.rank is None or person.rank < needed:
				ranks.set_rank(person, needed)
			unit.set_unit_leader(person.id)
			person.Unit = unit.id
			if person.Personality != 0:
				person.give_job(1)
			self.update_leadership(unit)
		fief["commander"] = person.id
		return True

	# --- Monthly ----------------------------------------------------------------------------

	def state_ip_per_day(self, person):
		"""Influence a day the player has beside their faction's (politics.ip_per_day adds it):
		from their fiefs and vassals in a state of fiefs, or a flat amount with no government
		above them at all (Brazil)."""
		player = self.people_manager.get_player()
		if person is None or person is not player:
			return 0.0
		if self.feudal_state(self.player_nation):
			fiefs = len(self.player_fiefs())
			vassals = len(self.vassals_of(self.player_nation, player.id))
			return fiefs * FIEF_IP_PER_DAY + vassals * VASSAL_IP_PER_DAY
		politics = getattr(self, "politics", None)
		country = politics.country_of(self.player_nation) if politics is not None else self.player_nation
		if politics is not None and politics.politics_of(country) is None:
			return FREE_IP_PER_DAY
		return 0.0

	def daily_state_politics(self):
		"""Called lists that ran out go back to their lords (checked daily)."""
		today = self._state_today()
		for state in self._states().values():
			if any(v < today for v in state["called"].values()):
				state["called"] = {k: v for k, v in sorted(state["called"].items()) if v >= today}

	def monthly_state_politics(self):
		for tag, state in sorted(self._states().items()):
			rng = random.Random(f"state-month-{tag}-{self.current_year}-{self.current_month}")
			self._state_heirs(tag, state, rng)
			self._state_posts(tag, state)
			self._state_fealty(tag, state, rng)
			self._state_election(tag, state)
			today = self._state_today()
			state["called"] = {k: v for k, v in sorted(state["called"].items()) if v >= today}

	def _state_log(self, tag, state, text, tell=False):
		state["log"].append(f"{self.current_month}/{self.current_year}: {text}")
		del state["log"][:-40]
		if tell:
			self._tell_player(text)

	def _state_heirs(self, tag, state, rng):
		"""A dead lord's fief goes to the family's eldest adult, else to the province's most
		influential notable (a new family)."""
		player = self.people_manager.get_player()
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			lord = self.people_manager.get_person(fief["lord"])
			if lord is not None and lord.alive:
				continue
			family = [p for p in self.family_of(lord) if not getattr(p, "prisoner_of", None)] if lord is not None else []
			heir = max(family, key=lambda p: (p.get_age(), -p.id)) if family else None
			if heir is None and hasattr(self, "fief_left_vacant"):
				if str(pid) not in state.setdefault("vacant", {}):
					self._orphan_vassals(state, lord)
					self.fief_left_vacant(tag, int(pid))     # its neighbours may seize it (fiefRivalry)
				continue
			heir = heir or self._pick_lord(tag, int(pid), {f["lord"] for f in state["fiefs"].values()})
			if heir is None:
				continue
			fief["lord"] = heir.id
			liege = state["lieges"].pop(str(lord.id), state["governor"]) if lord is not None else state["governor"]
			state["lieges"][str(heir.id)] = liege
			for vassal, their_liege in list(state["lieges"].items()):
				if lord is not None and their_liege == lord.id:
					state["lieges"][vassal] = heir.id
			name = self.province_label(int(pid))
			self._state_log(tag, state, f"{self._person_name(heir)} inherits {name}.",
							tell=player is not None and (heir.id == player.id or liege == player.id))

	def _orphan_vassals(self, state, lord):
		"""A dead lord with no heir: their vassals answer to their liege."""
		if lord is None:
			return
		liege = state["lieges"].pop(str(lord.id), state["governor"])
		for vassal, their_liege in list(state["lieges"].items()):
			if their_liege == lord.id:
				state["lieges"][vassal] = liege

	def _state_posts(self, tag, state):
		"""Lords fill a deputy's seat or a militia command that fell vacant (the player's own are
		the player's to fill)."""
		player = self.people_manager.get_player()
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			lord = self.people_manager.get_person(fief["lord"])
			if lord is None or not lord.alive or str(pid) in state.get("vacant", {}):
				continue
			deputy = self.people_manager.get_person(fief["deputy"] or 0)
			if deputy is None or not deputy.alive:
				if player is not None and lord.id == player.id:
					fief["deputy"] = lord.id
				else:
					fief["deputy"] = self._pick_deputy(state, int(pid)).id
			unit = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
			if unit is None:
				continue
			commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if commander is not None and commander.alive:
				continue
			if player is not None and lord.id == player.id:
				if self.player_led_unit() is None:
					continue               # the player's to fill, or to lead themselves
				self._hand_militia_on(state, int(pid), player)    # away on a commission: the family steps in
				new = self.people_manager.get_person(fief.get("commander") or 0)
				if new is not None:
					self._state_log(tag, state, f"{self._person_name(new)} leads {unit.name} while you serve.", tell=True)
				continue
			options = self.militia_candidates(lord, int(pid))
			if options:
				self._set_militia_commander(state, int(pid), options[0])
		governor = self.people_manager.get_person(state["governor"])
		state["capital_deputies"] = [i for i in state["capital_deputies"]
									 if (self.people_manager.get_person(i) or governor).alive]
		if len(state["capital_deputies"]) < state["capital_seats"] and governor is not None and governor.Personality != 0:
			self._fill_capital_seats(tag, state)

	def _state_fealty(self, tag, state, rng):
		"""A lord who thinks badly of their liege may swear to the boss of their party in the
		region, or to the state's president."""
		player = self.people_manager.get_player()
		for vassal_id, liege_id in sorted(state["lieges"].items(), key=lambda kv: int(kv[0])):
			vassal = self.people_manager.get_person(int(vassal_id))
			liege = self.people_manager.get_person(liege_id or 0)
			if vassal is None or liege is None or vassal.Personality == 0 or not vassal.alive:
				continue
			if self.politics.opinion(vassal, liege) > SWITCH_OPINION or rng.random() >= SWITCH_CHANCE:
				continue
			options = [p for p in self.liege_options(vassal) if p.id != liege.id]
			options = [p for p in options if self.politics.opinion(vassal, p) > self.politics.opinion(vassal, liege)]
			if not options:
				continue
			new = max(options, key=lambda p: (self.politics.opinion(vassal, p), -p.id))
			self._swear(state, vassal, liege, new)
			self._state_log(tag, state, f"{self._person_name(vassal)} leaves {self._person_name(liege)} and swears to "
										f"{self._person_name(new)}.",
							tell=player is not None and player.id in (liege.id, new.id))

	def _swear(self, state, vassal, old, new):
		state["lieges"][str(vassal.id)] = new.id
		if old is not None:
			self.politics.add_opinion_modifier(old, vassal.id, "Broke fealty to me", -25, months=24)
		self.politics.add_opinion_modifier(new, vassal.id, "Swore fealty to me", 15, months=24)
		self.politics.add_opinion_modifier(vassal, new.id, "My liege", 10, months=24)

	def _state_election(self, tag, state):
		"""When the term ends the assembly elects the president: the leader of the party with the
		most seats (the outgoing president may be elected again)."""
		year, month = state["term_ends"]
		if (self.current_year, self.current_month) < (int(year), int(month)):
			return
		seats = self.assembly_seats(tag)
		state["term_ends"] = [int(year) + state["term_years"], int(month)]
		if not seats:
			return
		party_id = max(sorted(seats), key=lambda p: seats[p])
		party = self.politics.parties.get(party_id)
		leader = self.people_manager.get_person(party.leader_id) if party is not None and party.leader_id else None
		if leader is None or not leader.alive:
			lords = [self.people_manager.get_person(f["lord"]) for f in state["fiefs"].values()]
			lords = [p for p in lords if p is not None and p.alive and p.party == party_id]
			leader = max(lords, key=lambda p: (p.influence, -p.id)) if lords else None
		if leader is None:
			return
		old = state["governor"]
		state["governor"] = leader.id
		state["governing_party"] = party_id
		name = party.short if party is not None else "?"
		again = " again" if old == leader.id else ""
		self._state_log(tag, state, f"The {state['assembly']} elects {self._person_name(leader)} ({name}) "
									f"president of the state{again}.", tell=tag == self.player_nation)
		if old != leader.id:
			for vassal, liege in list(state["lieges"].items()):
				if liege == old:
					state["lieges"][vassal] = leader.id
			state["lieges"].pop(str(leader.id), None)

	# --- The player's actions ---------------------------------------------------------------

	def _player_and_state(self):
		player = self.people_manager.get_player()
		state = self.feudal_state(self.player_nation)
		return player, state

	def _pay(self, player, ap=0, ip=0):
		if player.action_points < ap:
			return False, f"Needs {ap} AP."
		if player.influence_points < ip:
			return False, f"Needs {ip} IP."
		player.action_points -= ap
		player.influence_points -= ip
		return True, ""

	def _player_fief(self, pid):
		player, state = self._player_and_state()
		if player is None or not state:
			return None, None, None, "You hold no fief in a state."
		fief = state["fiefs"].get(str(pid))
		if fief is None or fief["lord"] != player.id:
			return None, None, None, "That fief isn't yours."
		return player, state, fief, ""

	def fief_appoint_deputy(self, pid, person_id):
		player, state, fief, why = self._player_fief(pid)
		if why:
			return False, why
		person = self.people_manager.get_person(person_id)
		if person is None or person not in self.deputy_candidates(player, pid):
			return False, "They can't sit for this fief."
		if fief["deputy"] == person.id:
			return False, "They sit for it already."
		ok, why = self._pay(player, ip=DEPUTY_IP)
		if not ok:
			return False, why
		fief["deputy"] = person.id
		if person is not player:
			self.politics.add_opinion_modifier(person, player.id, "Named me deputy", 10, months=24)
		text = f"{self._person_name(person)} will sit for {self.province_label(pid)} in the {state['assembly']}."
		self._state_log(self.player_nation, state, text)
		return True, text

	def fief_appoint_commander(self, pid, person_id):
		player, state, fief, why = self._player_fief(pid)
		if why:
			return False, why
		person = self.people_manager.get_person(person_id)
		if person is None or person not in self.militia_candidates(player, pid):
			return False, "They can't lead this militia."
		if fief.get("commander") == person.id:
			return False, "They lead it already."
		if person is player and self.player_led_unit() is not None and self.fief_of_unit(self.player_led_unit()) is None:
			return False, "You hold a commission: you can't lead the militia yourself as well."
		ok, why = self._pay(player, ap=COMMANDER_AP)
		if not ok:
			return False, why
		self._set_militia_commander(state, pid, person)
		if person is not player:
			self.politics.add_opinion_modifier(person, player.id, "Gave me our men", 10, months=12)
		unit = self._find_unit_by_id(fief["militia"])
		text = f"{self._person_name(person)} leads {unit.name if unit else 'the militia'}."
		self._state_log(self.player_nation, state, text)
		return True, text

	def fief_levy_size(self, pid):
		"""(men the next levy raises, men the fief can hold under arms)."""
		province = self.game_map.get_province_object_by_id(pid)
		fief = self.fief(self.player_nation, pid)
		unit = self._find_unit_by_id(fief.get("militia")) if fief and fief.get("militia") else None
		if province is None or unit is None:
			return 0, 0
		population = int(getattr(province, "population", 0) or 0)
		cap = int(population * LEVY_CAP)
		men = min(int(population * LEVY_SHARE), cap - int(unit.soldiers), int(getattr(province, "province_recruits", 0) or 0))
		return max(0, men), cap

	def fief_raise_levy(self, pid):
		player, state, fief, why = self._player_fief(pid)
		if why:
			return False, why
		unit = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
		if unit is None:
			return False, "The fief has no militia."
		men, cap = self.fief_levy_size(pid)
		if men <= 0:
			return False, f"No more men to raise (at most {cap:,} under arms)."
		ok, why = self._pay(player, LEVY_AP, LEVY_IP)
		if not ok:
			return False, why
		province = self.game_map.get_province_object_by_id(pid)
		with self._fief_lock():
			unit.soldiers = int(unit.soldiers) + men
			province.add_soldiers(men)
			if hasattr(unit, "calculate_logistic_consumption"):
				unit.calculate_logistic_consumption()
		governor = self.state_governor(self.player_nation)
		if governor is not None and governor.party != player.party:
			self.politics.add_opinion_modifier(governor, player.id, "Arms the opposition", -10, months=12)
		text = f"{men:,} men answer the call in {self.province_label(pid)}: {unit.name} has {int(unit.soldiers):,}."
		self._state_log(self.player_nation, state, text)
		return True, text

	def liege_options(self, person):
		"""Whom a lord may swear to: the state's president, the regions' bosses and the lords of
		their own region with more influence; never one of their own vassals."""
		tag = person.nation
		state = self.feudal_state(tag)
		if not state:
			return []
		own_vassals = {v.id for v in self.vassals_of(tag, person.id)}
		region = next((f["region"] for f in state["fiefs"].values() if f["lord"] == person.id), "")
		ids = {state["governor"]}
		for bosses in state["bosses"].values():
			ids.update(bosses.values())
		for fief in state["fiefs"].values():
			lord = self.people_manager.get_person(fief["lord"])
			if fief["region"] == region and lord is not None and lord.influence > person.influence:
				ids.add(lord.id)
		ids -= own_vassals | {person.id}
		found = [self.people_manager.get_person(i) for i in sorted(ids)]
		return [p for p in found if p is not None and p.alive]

	def swear_fealty(self, liege_id):
		player, state = self._player_and_state()
		if player is None or not state or not self.player_fiefs():
			return False, "You hold no fief to swear for."
		new = self.people_manager.get_person(liege_id)
		if new is None or new not in self.liege_options(player):
			return False, "You can't swear to them."
		old = self.liege_of(self.player_nation, player.id)
		if old is new:
			return False, "They are your liege already."
		last = state["last"].get("fealty")
		if last is not None and self._state_today() - last < FEALTY_DAYS:
			return False, f"You changed your allegiance less than {FEALTY_DAYS} days ago."
		ok, why = self._pay(player, FEALTY_AP, FEALTY_IP)
		if not ok:
			return False, why
		state["last"]["fealty"] = self._state_today()
		self._swear(state, player, old, new)
		text = f"You swear fealty to {self._person_name(new)}" + (f", leaving {self._person_name(old)}." if old else ".")
		self._state_log(self.player_nation, state, text)
		return True, text

	def call_levy(self, vassal_id):
		"""Bring a vassal's militia under the player's command for CALL_DAYS days."""
		player, state = self._player_and_state()
		vassal = self.people_manager.get_person(vassal_id)
		if player is None or not state or vassal is None or self.liege_of(self.player_nation, vassal.id) is not player:
			return False, "They aren't your vassal."
		units = [self._find_unit_by_id(self.fief(self.player_nation, pid).get("militia"))
				 for pid in self.fiefs_of(self.player_nation, vassal.id)]
		units = [u for u in units if u is not None]
		if not units:
			return False, "They have no men to send."
		if self.politics.opinion(vassal, player) < -20:
			self.politics.add_opinion_modifier(player, vassal.id, "Refused my call", -10, months=12)
			return False, f"{self._person_name(vassal)} refuses to send their men."
		ok, why = self._pay(player, CALL_AP)
		if not ok:
			return False, why
		until = self._state_today() + CALL_DAYS
		for unit in units:
			state["called"][str(unit.id)] = until
		self.politics.add_opinion_modifier(vassal, player.id, "Called up my men", -5, months=6)
		men = sum(int(u.soldiers) for u in units)
		text = f"{self._person_name(vassal)} sends {men:,} men: they answer to you for {CALL_DAYS} days."
		self._state_log(self.player_nation, state, text)
		return True, text

	def commission_chance(self, kind):
		"""Chance (0-95) that the state's president ("state", the Brigada Militar) or the federal
		government ("federal", the army) gives the player a command."""
		player, state = self._player_and_state()
		if player is None or not state:
			return 0
		if kind == "state":
			governor = self.state_governor(self.player_nation)
			opinion = self.politics.opinion(governor, player) if governor is not None else 0
			chance = 25 + opinion * 0.6 + player.influence / 4 + (15 if governor and governor.party == player.party else -25)
			chance += self.border_commission_bonus() if hasattr(self, "border_commission_bonus") else 0
		else:
			chance = 20 + player.influence / 3 + player.skill_army / 5
			chance += self.border_commission_bonus() if hasattr(self, "border_commission_bonus") else 0
		return int(max(5, min(95, chance)))

	def commission_units(self, kind):
		"""Units the commission may give: the state's (Brigada Militar) or the federal army's in
		the state, not HQs at the top, not militia, not the navy's."""
		tag = self.player_nation if kind == "state" else self._get_root_nation_tag(self.player_nation)
		state = self.feudal_state(self.player_nation)
		main = self.main_hq_for(tag)
		land = {p.province_id for p in getattr(self.game_map, "provinceObjects", [])
				if getattr(p, "owner", None) == self.player_nation} | ({state["capital"]} if state else set())
		player = self.people_manager.get_player()
		found = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if unit.nation != tag or getattr(unit, "type", None) == MILITIA or (main is not None and unit.id == main.id):
				continue
			if self._naval_unit(unit) or str(unit.name) == "Home Army HQ":
				continue
			if getattr(unit, "type", None) not in COMMISSION_TYPES:
				continue                       # supply columns and the like aren't a command
			if kind == "federal" and unit.location not in land:
				continue
			if player is not None and unit.leader_id == player.id:
				continue
			found.append(unit)
		return found

	def seek_commission(self, kind):
		player, state = self._player_and_state()
		if player is None or not state:
			return False, "Only a family of a state seeks a commission."
		if kind not in ("state", "federal"):
			return False, "No such commission."
		last = state["last"].get(f"commission_{kind}")
		if last is not None and self._state_today() - last < COMMISSION_DAYS:
			return False, f"You asked less than {COMMISSION_DAYS} days ago."
		units = self.commission_units(kind)
		if not units:
			return False, "There is no command to give."
		ok, why = self._pay(player, COMMISSION_AP, COMMISSION_IP)
		if not ok:
			return False, why
		state["last"][f"commission_{kind}"] = self._state_today()
		rng = random.Random(f"commission-{kind}-{player.id}-{self._state_today()}")
		chance = self.commission_chance(kind)
		who = "The state's president" if kind == "state" else "The federal government"
		if rng.random() * 100 >= chance:
			governor = self.state_governor(self.player_nation)
			if kind == "state" and governor is not None:
				self.politics.add_opinion_modifier(governor, player.id, "Pestered me for a command", -5, months=6)
			return False, f"{who} has no command for you ({chance}%)."
		unit = self._commission_pick(units)
		self._give_commission(player, unit, chooser=self.state_governor(self.player_nation) if kind == "state" else None)
		text = f"{who} gives you {unit.name}: it answers to you now."
		self._state_log(self.player_nation, state, text)
		return True, text

	def _commission_pick(self, units):
		"""The command a commission gives: the biggest unit with no commander, else the biggest."""
		return min(units, key=lambda u: (bool(getattr(u, "leader_id", 0)), -self.command_men(u), str(u.id)))

	def _give_commission(self, player, unit, chooser=None):
		"""The player takes the unit: their militia goes to the family (or a local), the command
		they held before goes to the chooser's pick, the unit's commander joins the staff, and the
		player gets the rank the command needs."""
		state = self.feudal_state(self.player_nation)
		with self._fief_lock():
			for pid in self.player_fiefs():
				fief = state["fiefs"][str(pid)]
				militia = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
				if fief.get("commander") != player.id and (militia is None or militia.leader_id != player.id):
					continue
				self._hand_militia_on(state, pid, player)
			old = self.player_led_unit()
			if old is not None and old.id != unit.id and self.fief_of_unit(old) is None:
				self._vacate_command(old, player, chooser)
			current = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if current is not None:
				self._relieved_to_staff(unit, current)
			needed = self.required_rank(unit)
			if player.rank is None or player.rank < needed:
				ranks.set_rank(player, needed)
			player.Unit = 0
			unit.set_unit_leader(player.id)
			player.Unit = unit.id
			player.give_job(1)
			self.update_leadership(unit)

	def _hand_militia_on(self, state, pid, player):
		"""The player leaves their fief's militia: someone of the family takes it, else a local of
		their party, else any adult of the province (made a coronel's captain)."""
		fief = state["fiefs"][str(pid)]
		militia = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
		options = [p for p in self.militia_candidates(player, pid) if p.id != player.id]
		if not options:
			busy = {f["lord"] for f in state["fiefs"].values()}
			options = sorted((p for p in self._adults_of(player.nation, pid) if p.Personality != 0 and p.job != 6
							  and p.id not in busy and not getattr(p, "Unit", 0)),
							 key=lambda p: (p.party != player.party, -p.influence, p.id))
		if options:
			self._set_militia_commander(state, pid, options[0])
		elif militia is not None:
			militia.set_unit_leader(0)
			fief["commander"] = 0
		if militia is not None and militia.leader_id == player.id:
			militia.set_unit_leader(0)
			fief["commander"] = 0

	def _vacate_command(self, unit, player, chooser=None):
		"""The player gives up a command: whoever chose (the state's president, else the unit
		above's commander) puts someone at its head."""
		unit.set_unit_leader(0)
		if getattr(player, "Unit", 0) == unit.id:
			player.Unit = 0
		if chooser is None:
			parent = self.oob_parent(unit.id) if hasattr(self, "oob_parent") else None
			chooser = self.people_manager.get_person(getattr(parent, "leader_id", 0) or 0) if parent is not None else None
		candidates = [p for p in self.commander_candidates(unit) if p.id != player.id
					  and self.outranked_by(chooser, p, unit)]          # below the chooser's own rank
		fit = [p for p in candidates if self.can_command(p, unit)[0]]
		pick = self.pick_person(chooser, fit or candidates)
		if pick is not None:
			self._detach_person(pick)
			needed = self.required_rank(unit)
			limit = self.appoint_rank_limit(chooser, unit)
			if limit is not None:
				needed = min(needed, limit - 1)
			if (pick.rank or 0) < needed:
				ranks.set_rank(pick, needed)
			unit.set_unit_leader(pick.id)
			pick.Unit = unit.id
			pick.give_job(1)
		self.update_leadership(unit)
		return pick

	# --- For the window and the console -----------------------------------------------------

	def province_label(self, pid):
		province = self.game_map.get_province_object_by_id(pid)
		return getattr(province, "name", str(pid)) if province is not None else str(pid)

	def state_summary(self, tag):
		state = self.feudal_state(tag)
		if not state:
			return []
		politics = self.politics
		governor = self.state_governor(tag)
		seats = self.assembly_seats(tag)
		total = sum(seats.values())
		parts = ", ".join(f"{politics.parties[p].short} {n}" for p, n in sorted(seats.items(), key=lambda kv: -kv[1])
						  if p in politics.parties)
		year, month = state["term_ends"]
		return [
			("President of the state", self._person_name(governor)),
			(state["assembly"], f"{total} seats: {parts}"),
			("Term ends", f"{month}/{year}"),
			("Fiefs", str(len(state["fiefs"]))),
		]

	def state_debug_lines(self, tag):
		state = self.feudal_state(tag)
		if not state:
			return [f"{tag}: not a state of fiefs."]
		lines = [f"{label}: {value}" for label, value in self.state_summary(tag)]
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			lord = self.people_manager.get_person(fief["lord"])
			liege = self.liege_of(tag, fief["lord"])
			deputy = self.people_manager.get_person(fief["deputy"] or 0)
			unit = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
			party = self.politics.parties.get(lord.party) if lord is not None else None
			lines.append(f"  {self.province_label(int(pid))} [{fief['region']}]: {self._person_name(lord)} "
						 f"({party.short if party else '-'}), liege {self._person_name(liege)}, deputy "
						 f"{self._person_name(deputy)}, militia {int(unit.soldiers) if unit else 0}")
		lines += [f"  log: {line}" for line in state["log"][-8:]]
		return lines
