"""Ways to the state's presidency before its election (mixed into simulation.Simulation; data in
state_politics.json "rising", "coup" and "tension").

- Tension (0-100): the Maragatos' anger. It drifts monthly toward a target made of the Federalist
  lords' grudge against the president, the closed border while the war across it lasts and how
  few seats the opposition holds, and jumps with caught smugglers and lost feuds. Past the
  threshold the opposition's leader may call a rising, as in 1893; a Federalist boss or party
  leader can call it themselves (State window). It uses the civil war code: a rebel nation, the
  lords who side with it take their fiefs and militia over, volunteers rise. The player is asked
  whether to join it or stand with the state. Won, its leader is president.
- A coup through the Brigada: the player approaches lords and Brigada officers (1 AP each; a
  refusal exposes the plot, a loyal one denounces it), and strikes from Porto Alegre at the head
  of their men (1 AP). Coup points: 40 x the plotters' share of the Brigada's men, and the places
  in the capital (the palace, the assembly and the Brigada's barracks) taken over 24 hours by the
  men in the capital against the loyal ones (Rio's garrison counts half). 55 and the president
  falls: the player is president. Short of it the plotters are jailed and the player disgraced.
  Exposure grows monthly with the plotters; found out, the president jails them.
- Succession: the president may fall ill and step down (or die). The party then picks its next
  leader: each of its lords votes for the one they think best of (with an eye to their
  influence), and an influential player who has canvassed the lords (1 AP, 15 IP) can win.

State kept in `self.state_politics[tag]` ("tension", "rising", "coup", "ill"). Every roll on its own seed.
"""
import random

from statePolitics import load_state_spec

TENSION_START, TENSION_DRIFT = 25.0, 0.15
RISING_THRESHOLD = 70
CALL_RISING_AP, CALL_RISING_IP, CALL_RISING_TENSION = 1, 50, 50
RISING_RATE = 0.03
PLOT_AP, STRIKE_AP = 1, 1
REFUSAL_EXPOSURE, DENOUNCE_EXPOSURE, MONTHLY_EXPOSURE = 8, 12, 3
FOUND_EXPOSURE = 60
COUP_WIN = 55
BRIGADA_POINTS = 40
PLACES = {"palace": ("the Palácio do Governo", 25), "assembly": ("the Assembleia", 10),
		  "barracks": ("the Brigada's barracks", 20)}
COUP_HOURS = 24
COUP_COOLDOWN_DAYS = 365
FEDERAL_GUARD = 0.5                 # Rio's garrison stands half aside in a state's quarrel
ILL_CHANCE, ILL_CHANCE_OLD, STEP_DOWN_CHANCE = 0.004, 0.02, 0.2
CANVASS_AP, CANVASS_IP = 1, 15
FIGHTING = (1, 2, 3, 5)


class StateCrisisMixin:

	def _crisis(self, tag):
		state = self.feudal_state(tag) if hasattr(self, "feudal_state") else None
		if not state:
			return None
		spec = load_state_spec().get(tag, {})
		state.setdefault("tension", float(spec.get("tension", TENSION_START)))
		state.setdefault("rising", None)
		state.setdefault("ill", 0)
		state.setdefault("coup", {"members": {}, "refused": [], "exposure": 0, "found": False, "until": 0})
		return state

	def _rising_spec(self, tag):
		return load_state_spec().get(tag, {}).get("rising") or {}

	def add_state_tension(self, tag, value):
		state = self._crisis(tag)
		if state is not None:
			state["tension"] = max(0.0, min(100.0, state["tension"] + value))

	def state_tension(self, tag):
		state = self._crisis(tag)
		return state["tension"] if state else 0.0

	def _lords(self, tag, party=None):
		state = self.feudal_state(tag)
		found = []
		for fief in state["fiefs"].values():
			lord = self.people_manager.get_person(fief["lord"])
			if lord is not None and lord.alive and lord not in found and (party is None or lord.party == party):
				found.append(lord)
		return sorted(found, key=lambda p: p.id)

	def _tension_target(self, tag, state):
		governor = self.state_governor(tag)
		party = int(self._rising_spec(tag).get("party", state.get("opposition_party", 0)) or 0)
		lords = self._lords(tag, party)
		grudge = 0.0
		if lords and governor is not None:
			grudge = sum(max(0, -self.politics.opinion(l, governor)) for l in lords) / len(lords)
		target = 20 + grudge / 2
		border = state.get("border") or {}
		if border.get("war") is not None and border.get("closed"):
			target += 10
		seats = self.assembly_seats(tag)
		total = sum(seats.values())
		if total and seats.get(party, 0) / total < 0.25 and governor is not None and governor.party != party:
			target += 10
		return min(100.0, target)

	# --- Monthly ----------------------------------------------------------------------------

	def monthly_state_crisis(self):
		for tag in sorted(self._states()):
			state = self._crisis(tag)
			rng = random.Random(f"crisis-{tag}-{self.current_year}-{self.current_month}")
			state["tension"] += (self._tension_target(tag, state) - state["tension"]) * TENSION_DRIFT
			state["tension"] = max(0.0, min(100.0, state["tension"]))
			self._check_state_rising(tag, state, rng)
			self._coup_month(tag, state)
			self._succession_month(tag, state, rng)

	# --- The rising -------------------------------------------------------------------------

	def state_rising_war(self, tag):
		state = self._crisis(tag)
		if not state or state.get("rising") is None:
			return None
		return next((w for w in self.wars if w.id == state["rising"] and w.active), None)

	def _check_state_rising(self, tag, state, rng):
		if state.get("rising") is not None and self.state_rising_war(tag) is None:
			state["rising"] = None
		if state.get("rising") is not None:
			return
		threshold = float(self._rising_spec(tag).get("threshold", RISING_THRESHOLD))
		if state["tension"] < threshold:
			return
		if rng.random() * 100 < 5 + (state["tension"] - threshold) / 2:
			self.start_state_rising(tag)

	def _rising_leader(self, tag):
		spec = self._rising_spec(tag)
		party = self.politics.parties.get(int(spec.get("party", 0) or 0))
		leader = self.people_manager.get_person(party.leader_id) if party is not None and party.leader_id else None
		if leader is None or not leader.alive or getattr(leader, "prisoner_of", None):
			lords = self._lords(tag, int(spec.get("party", 0) or 0))
			leader = max(lords, key=lambda p: (p.influence, -p.id)) if lords else None
		return leader

	def can_call_rising(self):
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		spec = self._rising_spec(tag)
		if player is None or not state or state.get("rising") is not None or not spec:
			return False, "There is no rising to call."
		party = int(spec.get("party", 0) or 0)
		if player.party != party:
			return False, "Only a Federalist calls the Federalists to arms."
		boss = any(b == player.id for bosses in state.get("bosses", {}).values() for b in bosses.values())
		leader = self.politics.parties.get(party)
		if not boss and not (leader is not None and leader.leader_id == player.id):
			return False, "Only a boss of the party, or its leader, calls a rising."
		if state["tension"] < CALL_RISING_TENSION:
			return False, f"The Maragatos aren't angry enough yet (tension {state['tension']:.0f} of {CALL_RISING_TENSION})."
		return True, ""

	def call_rising(self):
		ok, why = self.can_call_rising()
		if not ok:
			return False, why
		player = self.people_manager.get_player()
		ok, why = self._pay(player, CALL_RISING_AP, CALL_RISING_IP)
		if not ok:
			return False, why
		tag = self.player_nation
		party = self.politics.parties.get(int(self._rising_spec(tag).get("party", 0)))
		if party is not None:
			party.leader_id = player.id
		war = self.start_state_rising(tag, leader=player, ask_player=False)
		if war is None:
			return False, "The rising fails to start."
		self._join_state_rising(tag, war)
		return True, "You call the Maragatos to arms: the Federalist rising begins."

	def start_state_rising(self, tag, leader=None, ask_player=True):
		"""The opposition rises against the state's president. Returns the War, or None."""
		from nations import Nation
		from politics import War
		state = self._crisis(tag)
		spec = self._rising_spec(tag)
		if not state or not spec or state.get("rising") is not None:
			return None
		party_id = int(spec.get("party", 0) or 0)
		party = self.politics.parties.get(party_id)
		governor = self.state_governor(tag)
		leader = leader or self._rising_leader(tag)
		if party is None or leader is None or governor is None or governor.party == party_id:
			return None
		rebel = str(spec.get("tag", f"{tag}R"))
		player = self.people_manager.get_player()
		with self._fief_lock():
			if self.nation_manager.get_nation(rebel) is None:
				self.nation_manager.nations[rebel] = Nation(
					tag=rebel, name=str(spec.get("name", f"{party.short} rebels")), nation_type="rebel",
					capital_id=str(leader.home), government="revolutionary junta", parties=[party.name],
					color="(%d, %d, %d)" % tuple(party.color[:3]), rebel_of=tag, party_id=party_id)
			# Wars are kept by countries: the state's side is Brazil's (Rio fought the Federalists in 1893).
			war = War(id=len(self.wars) + 1, name=f"{party.short} rising", side_a=[self._get_root_nation_tag(tag)],
					  side_b=[rebel], kind="civil",
					  started=(self.current_year, self.current_month, self.current_day), nation=tag, party_id=party_id)
			war.leaders[rebel] = leader.id
			self.wars.append(war)
			state["rising"] = war.id
			self.announce_war(war, f"{self._person_name(leader)} calls the {party.name} out against President "
								   f"{self._person_name(governor)} of {self.nation_label(tag)}: the {self.nation_label(rebel)} fights to take power, "
								   f"and {self.nation_label(self._get_root_nation_tag(tag))} fights for the state.",
							  title=f"{party.short} rising")
			loyal = {u.location for u in self._all_units() if u.nation == tag and getattr(u, "type", None) in FIGHTING}
			provinces, units = [], []
			for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
				lord = self.people_manager.get_person(fief["lord"])
				if lord is None or not lord.alive or lord.party != party_id or (player is not None and lord.id == player.id):
					continue
				if lord.id != leader.id and self.politics.opinion(lord, leader) < self.politics.opinion(lord, governor):
					continue
				militia = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
				if militia is not None and militia.nation == tag:
					units.append(militia)
				if int(pid) not in loyal:
					provinces.append(self.game_map.get_province_object_by_id(int(pid)))
			for unit in self._all_units():
				commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
				if (unit.nation == tag and unit not in units and getattr(unit, "type", None) in FIGHTING
						and commander is not None and commander.Personality != 0 and commander.party == party_id
						and self.politics.opinion(commander, leader) > self.politics.opinion(commander, governor)):
					units.append(unit)
			for province in provinces:
				if province is not None:
					self.game_map.set_province_controller(province.province_id, rebel)
					province.logistic_hub = False
			for unit in units:
				self.transfer_unit(unit, rebel)
			provinces = [p for p in provinces if p is not None]
			raised = self._raise_rebels(rebel, party_id, leader, provinces, float(spec.get("rising_rate", RISING_RATE)))
			self._register_new_nation(rebel)
		if getattr(self, "diplomacy", None) is not None:
			self.diplomacy.note_start(war)
		text = (f"{self._person_name(leader)} calls the Maragatos to arms: {len(provinces)} fiefs and {len(units)} "
				f"units rise, {raised:,} volunteers with them.")
		self._state_log(tag, state, text, tell=True)
		if ask_player and player is not None and player.nation == tag and self.player_nation == tag:
			self._offer_rising_choice(tag, war, party_id)
		return war

	def _offer_rising_choice(self, tag, war, party_id):
		events = getattr(self, "events", None)
		if events is None or not hasattr(events, "offer"):
			return
		from events import Event, EventOption
		player = self.people_manager.get_player()
		join = EventOption("Join the Maragatos", {"state": {"kind": "join_rising", "state": tag, "war": war.id,
															"label": "Your fief and its militia rise with them"}})
		stay = EventOption("Stand with the state", {"state": {"kind": "stay_loyal", "state": tag, "war": war.id,
															  "label": "Fight the rising for the president"}})
		options = [join, stay] if player.party == party_id else [stay, join]
		events.offer(Event(id=f"state_rising_{war.id}", title="The Federalists rise",
						   text="The Maragatos are up in arms against the president, as in 1893. Will your family "
								"ride with them or hold the fief for the state?",
						   nation=self.player_nation, options=options), self.player_nation)

	def _join_state_rising(self, tag, war):
		player = self.people_manager.get_player()
		state = self._crisis(tag)
		rebel = war.side_b[0]
		with self._fief_lock():
			for pid in self.player_fiefs():
				self.game_map.set_province_controller(pid, rebel)
				fief = state["fiefs"][str(pid)]
				militia = self._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
				if militia is not None and militia.nation == tag:
					self.transfer_unit(militia, rebel)
			led = self.player_led_unit()
			if led is not None and led.nation == tag and self.fief_of_unit(led) is None:
				self.transfer_unit(led, rebel)
			if hasattr(self, "lose_squadron"):
				self.lose_squadron(tag, "you rose against the state")
		state.setdefault("player_rose", war.id)
		governor = self.state_governor(tag)
		if governor is not None:
			self.politics.add_opinion_modifier(governor, player.id, "Rose against me", -50, months=120)
		self.set_player_nation(rebel, message="You ride with the Maragatos.")

	def state_event_choice(self, spec):
		"""Event effects of the state's systems (events.py calls it)."""
		kind = spec.get("kind")
		tag = spec.get("state")
		if kind == "border_close":
			self.close_border(tag, bool(spec.get("close")))
			return "The border is closed." if spec.get("close") else "The border stays open."
		if kind == "feud_terms" and hasattr(self, "answer_feud_terms"):
			return self.answer_feud_terms(spec)
		war = next((w for w in self.wars if w.id == spec.get("war") and w.active), None)
		if kind == "join_rising" and war is not None:
			self._join_state_rising(tag, war)
			return "You ride with the Maragatos."
		if kind == "stay_loyal":
			player = self.people_manager.get_player()
			governor = self.state_governor(tag)
			if governor is not None and player is not None and governor.id != player.id:
				self.politics.add_opinion_modifier(governor, player.id, "Stood with the state", 20, months=36)
			return "You stand with the state."
		return ""

	def state_rising_ended(self, war, rebels_won):
		"""diplomacy._civil_peace: a state's rising is over."""
		tag = getattr(war, "nation", None)
		state = self._crisis(tag) if tag in self._states() else None
		if not state or state.get("rising") != war.id:
			return
		state["rising"] = None
		party_id = int(getattr(war, "party_id", 0) or 0)
		if rebels_won:
			leader = self._rising_leader(tag)
			main = next((u for u in self._all_units() if str(getattr(u, "name", "")).endswith("HQ")
						 and getattr(u, "leader_id", 0) and self.people_manager.get_person(u.leader_id) is not None
						 and self.people_manager.get_person(u.leader_id).party == party_id), None)
			if main is not None:
				leader = self.people_manager.get_person(main.leader_id) or leader
			if leader is not None:
				self._new_state_president(tag, state, leader, "the rising won")
			state["tension"] = 30.0
		else:
			state["tension"] = max(0.0, state["tension"] - 30)
			for lord in self._lords(tag, party_id):
				lord.influence = max(0, lord.influence - 10)
			self._state_log(tag, state, "The Federalist rising is over: the Maragatos go home.", tell=True)

	def _new_state_president(self, tag, state, person, why):
		old = state["governor"]
		state["governor"] = person.id
		if person.party and person.party != state.get("governing_party"):
			state["opposition_party"], state["governing_party"] = state.get("governing_party"), int(person.party)
		party = self.politics.parties.get(int(person.party or 0))
		if party is not None:
			party.leader_id = person.id
		for vassal, liege in list(state["lieges"].items()):
			if liege == old:
				state["lieges"][vassal] = person.id
		state["lieges"].pop(str(person.id), None)
		if old and old != person.id and str(old) not in state["lieges"] and self.fiefs_of(tag, old):
			state["lieges"][str(old)] = person.id
		state["ill"] = 0
		if person.Personality != 0:
			self._fill_capital_seats(tag, state)
		self._state_log(tag, state, f"{self._person_name(person)} is president of the state ({why}).", tell=True)

	# --- The coup ---------------------------------------------------------------------------

	def state_coup_candidates(self):
		"""Lords and the Brigada's officers the player may draw into a plot."""
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		if not state or player is None or state["governor"] == player.id:
			return []
		plot = state["coup"]
		seen, found = set(), []
		people = self._lords(tag)
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if unit.nation == tag and getattr(unit, "type", None) in FIGHTING:
				commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
				if commander is not None:
					people.append(commander)
		for person in people:
			if (person.id in seen or person.id in (player.id, state["governor"]) or not person.alive
					or person.Personality == 0 or getattr(person, "prisoner_of", None)
					or str(person.id) in plot["members"]):
				continue
			seen.add(person.id)
			found.append(person)
		return found

	def state_coup_join_chance(self, person):
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		governor = self.state_governor(tag)
		chance = 15 + self.politics.opinion(person, player) / 2
		if governor is not None:
			chance -= self.politics.opinion(person, governor) / 2
		chance += 10 if person.party == player.party else -10
		chance += min(25, 5 * len(state["coup"]["members"]))
		chance += 10 if person.Personality == 1 else (-10 if person.Personality == 2 else 0)
		chance -= (int(getattr(person, "loyalty", 50) or 50) - 50) / 3
		return int(max(5, min(90, chance)))

	def state_approach_conspirator(self, person_id):
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		person = self.people_manager.get_person(person_id)
		if not state or person is None or person not in self.state_coup_candidates():
			return False, "You can't draw them into a plot."
		plot = state["coup"]
		if plot["until"] > self._state_today():
			return False, "After the last plot, you must lie low a while."
		if person.id in plot["refused"]:
			return False, "They refused you already."
		ok, why = self._pay(player, PLOT_AP)
		if not ok:
			return False, why
		chance = self.state_coup_join_chance(person)
		rng = random.Random(f"state-plot-{tag}-{player.id}-{person.id}-{self._state_today()}")
		if rng.random() * 100 < chance:
			plot["members"][str(person.id)] = self._state_today()
			return True, f"{self._person_name(person)} joins the plot ({chance}%)."
		plot["refused"].append(person.id)
		plot["exposure"] += REFUSAL_EXPOSURE
		governor = self.state_governor(tag)
		if governor is not None and self.politics.opinion(person, governor) > 30:
			plot["exposure"] += DENOUNCE_EXPOSURE
			self.politics.add_opinion_modifier(governor, player.id, "Plots against me", -20, months=36)
			return False, f"{self._person_name(person)} refuses and warns the president ({chance}%)."
		return False, f"{self._person_name(person)} refuses ({chance}%)."

	def _coup_month(self, tag, state):
		plot = state["coup"]
		if not plot["members"] or tag != self.player_nation:
			return
		plot["members"] = {k: v for k, v in sorted(plot["members"].items())
						   if (p := self.people_manager.get_person(int(k))) is not None and p.alive
						   and not getattr(p, "prisoner_of", None)}
		plot["exposure"] += MONTHLY_EXPOSURE * len(plot["members"])
		if plot["exposure"] >= FOUND_EXPOSURE:
			self._coup_fails(tag, state, "The president's men uncover the plot")

	def _state_arrest(self, person, tag, reason):
		prisons = getattr(self, "prisons", None)
		if prisons is None or person is None or person.Personality == 0:
			return
		prisons.arrest(person, tag, reason)
		player = self.people_manager.get_player()
		if player is not None:
			mods = person.opinion_modifiers.get(player.id, [])
			person.opinion_modifiers[player.id] = [m for m in mods if m[0] != "Had me arrested"]

	def _coup_fails(self, tag, state, why):
		plot = state["coup"]
		player = self.people_manager.get_player()
		governor = self.state_governor(tag)
		for key in sorted(plot["members"], key=int):
			self._state_arrest(self.people_manager.get_person(int(key)), tag, "plotted against the president")
		if player is not None:
			player.influence = max(0, player.influence - 30)
			if governor is not None:
				self.politics.add_opinion_modifier(governor, player.id, "Plotted against me", -60, months=120)
			led = self.player_led_unit()
			if led is not None and self.fief_of_unit(led) is None and led.nation == tag:
				self._vacate_command(led, player, governor)
			if hasattr(self, "lose_squadron"):
				self.lose_squadron(tag, "the plot failed")
		state["coup"] = {"members": {}, "refused": [], "exposure": 0, "found": False,
						 "until": self._state_today() + COUP_COOLDOWN_DAYS}
		self._state_log(tag, state, f"{why}: the plotters are jailed and you are disgraced.", tell=True)

	def give_up_state_plot(self):
		tag = self.player_nation
		state = self._crisis(tag)
		if not state or not state["coup"]["members"]:
			return False, "You have no plot to give up."
		player = self.people_manager.get_player()
		for key in sorted(state["coup"]["members"], key=int):
			person = self.people_manager.get_person(int(key))
			if person is not None:
				self.politics.add_opinion_modifier(person, player.id, "Abandoned our plot", -10, months=24)
		state["coup"] = {"members": {}, "refused": [], "exposure": 0, "found": False,
						 "until": self._state_today() + COUP_COOLDOWN_DAYS // 2}
		return True, "You give up the plot."

	def _ours_in_capital(self, tag, state):
		"""(our men, loyal men) in the state's capital."""
		capital = state["capital"]
		members = {int(k) for k in state["coup"]["members"]}
		root = self._get_root_nation_tag(tag)
		ours = loyal = 0.0
		for unit in self._all_units():
			if unit.location != capital or int(getattr(unit, "soldiers", 0) or 0) <= 0 or getattr(unit, "type", None) == 4:
				continue
			if self._get_root_nation_tag(unit.nation) != root:
				continue
			if self.player_commands(unit) or getattr(unit, "leader_id", 0) in members:
				ours += int(unit.soldiers)
			elif unit.nation == tag:
				loyal += int(unit.soldiers)
			else:
				loyal += int(unit.soldiers) * FEDERAL_GUARD
		return ours, loyal

	def _brigada_share(self, tag, state):
		members = {int(k) for k in state["coup"]["members"]}
		total = ours = 0
		for unit in self._all_units():
			if unit.nation != tag or getattr(unit, "type", None) not in FIGHTING or self.fief_of_unit(unit) is not None:
				continue
			men = int(getattr(unit, "soldiers", 0) or 0)
			total += men
			if self.player_commands(unit) or getattr(unit, "leader_id", 0) in members:
				ours += men
		return ours / total if total else 0.0

	def state_coup_preview(self):
		"""(expected points, Brigada share, our men, loyal men in the capital)."""
		tag = self.player_nation
		state = self._crisis(tag)
		if not state:
			return 0, 0.0, 0, 0
		share = self._brigada_share(tag, state)
		ours, loyal = self._ours_in_capital(tag, state)
		odds = ours / (ours + loyal) if ours + loyal else 0.0
		places = sum(points for _, points in PLACES.values()) * min(1.0, odds * 1.6)
		return int(BRIGADA_POINTS * share + places), share, int(ours), int(loyal)

	def can_strike_state(self):
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		if not state or player is None or state["governor"] == player.id:
			return False, "There is no president to overthrow."
		if state["coup"]["until"] > self._state_today():
			return False, "After the last plot, you must lie low a while."
		ours, _ = self._ours_in_capital(tag, state)
		if ours <= 0:
			return False, f"You need men of yours in {self.province_label(state['capital'])} to strike."
		return True, ""

	def strike_state_coup(self):
		ok, why = self.can_strike_state()
		if not ok:
			return False, why
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		ok, why = self._pay(player, STRIKE_AP)
		if not ok:
			return False, why
		share = self._brigada_share(tag, state)
		ours, loyal = self._ours_in_capital(tag, state)
		rng = random.Random(f"state-strike-{tag}-{player.id}-{self._state_today()}")
		held = {key: False for key in PLACES}
		for _ in range(COUP_HOURS):
			odds = ours / (ours + loyal) if ours + loyal else 0.0
			for key in sorted(PLACES):
				if not held[key] and rng.random() < 0.5 * odds:
					held[key] = True
				elif held[key] and loyal > ours and rng.random() < 0.15 * (1 - odds):
					held[key] = False
		points = int(BRIGADA_POINTS * share + sum(PLACES[k][1] for k, h in held.items() if h))
		taken = ", ".join(PLACES[k][0] for k in sorted(PLACES) if held[k]) or "nothing"
		if points < COUP_WIN:
			self._coup_fails(tag, state, f"The coup fails ({points} points; held {taken})")
			return False, f"The coup fails with {points} points (held {taken})."
		governor = self.state_governor(tag)
		members = [self.people_manager.get_person(int(k)) for k in sorted(state["coup"]["members"], key=int)]
		if governor is not None:
			self._state_arrest(governor, tag, "deposed by a coup")
		for person in members:
			if person is not None:
				self.politics.add_opinion_modifier(person, player.id, "Made us masters of the state", 15, months=36)
		state["coup"] = {"members": {}, "refused": [], "exposure": 0, "found": False, "until": 0}
		self.add_state_tension(tag, 20)
		self._new_state_president(tag, state, player, f"a coup: {points} points, held {taken}")
		return True, f"The coup succeeds ({points} points): you are president of the state."

	# --- Succession -------------------------------------------------------------------------

	def _succession_month(self, tag, state, rng):
		governor = self.state_governor(tag)
		if governor is None or not governor.alive or getattr(governor, "prisoner_of", None):
			if governor is None or governor.Personality != 0:
				self.run_succession(tag, "the president is gone")
			return
		if governor.Personality == 0:
			return
		if state["ill"]:
			state["ill"] += 1
			if rng.random() < STEP_DOWN_CHANCE:
				self.run_succession(tag, f"{self._person_name(governor)} steps down, too ill to govern")
			return
		chance = ILL_CHANCE_OLD if governor.get_age() >= 60 else ILL_CHANCE
		if rng.random() < chance:
			self.governor_falls_ill(tag)

	def governor_falls_ill(self, tag):
		state = self._crisis(tag)
		governor = self.state_governor(tag)
		if not state or governor is None:
			return
		state["ill"] = 1
		self._state_log(tag, state, f"{self._person_name(governor)} falls gravely ill: the party looks to the succession.",
						tell=True)

	def succession_standings(self, tag):
		"""[(person, votes, score)] of the governing party's candidates, best first."""
		state = self._crisis(tag)
		if not state:
			return []
		party = int(state.get("governing_party", 0) or 0)
		governor = self.state_governor(tag)
		lords = self._lords(tag, party)
		candidates = [p for p in self._adults_of(tag) if p.party == party and p.type == 3 and p.alive
					  and not getattr(p, "prisoner_of", None)]
		candidates += [p for p in lords if p not in candidates]
		player = self.people_manager.get_player()
		if player is not None and player.party == party and player.nation == tag and player not in candidates:
			candidates.append(player)
		candidates = sorted((p for p in candidates if governor is None or p.id != governor.id),
							key=lambda p: (-p.influence, p.id))
		top = candidates[:8]
		if player is not None and player in candidates and player not in top:
			top.append(player)
		candidates = top
		votes = {p.id: 0 for p in candidates}
		for lord in lords:
			options = [c for c in candidates if c.id != lord.id]
			if not options:
				continue
			pick = max(options, key=lambda c: (self.politics.opinion(lord, c) + c.influence / 4, -c.id))
			votes[pick.id] += 1
		standings = [(c, votes[c.id], votes[c.id] * 8 + c.influence) for c in candidates]
		return sorted(standings, key=lambda row: (-row[2], row[0].id))

	def run_succession(self, tag, why):
		state = self._crisis(tag)
		standings = self.succession_standings(tag)
		if not state or not standings:
			return None
		winner = standings[0][0]
		self._new_state_president(tag, state, winner, f"the party's choice: {why}")
		return winner

	def canvass_party(self):
		"""Canvass the governing party's lords for the succession (1 AP, 15 IP)."""
		player = self.people_manager.get_player()
		tag = self.player_nation
		state = self._crisis(tag)
		if not state or player is None or player.party != state.get("governing_party") or state["governor"] == player.id:
			return False, "Only one of the governing party canvasses for its succession."
		ok, why = self._pay(player, CANVASS_AP, CANVASS_IP)
		if not ok:
			return False, why
		for lord in self._lords(tag, player.party):
			if lord.id != player.id:
				self._set_modifier(lord, player.id, "Canvassed me for the succession", 10, 12)
		place = next((i for i, row in enumerate(self.succession_standings(tag)) if row[0].id == player.id), None)
		text = "You canvass the party's lords" + (f": you stand {place + 1} for the succession." if place is not None else ".")
		self._state_log(tag, state, text)
		return True, text

	def crisis_lines(self, tag):
		state = self._crisis(tag)
		if not state:
			return []
		plot = state["coup"]
		lines = [f"tension {state['tension']:.0f}, rising {state.get('rising')}, ill {state['ill']}",
				 f"plot: {len(plot['members'])} members, exposure {plot['exposure']}"]
		for person, votes, score in self.succession_standings(tag)[:4]:
			lines.append(f"  succession: {self._person_name(person)} {votes} votes, {score}")
		return lines
