"""The war across the border (mixed into simulation.Simulation; data in state_politics.json "border").

Saravia's Blancos drew men, horses and rifles from Rio Grande do Sul, and the Maragatos
sympathised with them. While the neighbour's rising named in the spec is on:

- Federalist lords help the rising. Each lord takes a stance when it starts (aid, enforce or
  stand aside: by party, their opinion of the state's president and temper, on their own seed).
  Monthly an aiding lord on or near the border smuggles rifles (old Remingtons, bought with their
  own money) and sends volunteers from the fief's recruits to the nearest rebel unit, and their
  fief shelters rebels who cross (incursions.py asks `border_shelter`).
- Rio de Janeiro orders the border closed (`CLOSE_AFTER_DAYS` into the war; a Brazil player
  decides in an event). Then the federal army, the Brigada and the militia of lords who keep the
  border patrol the border fiefs they stand in: each patrol near a smuggler's fief may catch them
  (rifles seized, the lord disgraced), and shelter ends where a patrol stands.
- A family chooses: turn a blind eye (Federalist neighbours like it, Federalist lords are easier
  to win as vassals, smugglers pay their way through the fief; the president may find out), or
  enforce the border (the president's favour, better commissions; the Federalists resent it; the
  fief's militia patrols). The player also orders patrols (1 AP, 30 days), runs rifles across
  themselves (1 AP, 15 IP) or hunts a smuggler's fief (1 AP).

State kept in `self.state_politics[tag]["border"]`, saved with it. Every roll on its own seed.
"""
import random

from statePolitics import load_state_spec

CLOSE_AFTER_DAYS = 30
NEAR_HOPS = 2                     # a lord this close to the border (in provinces) smuggles
SEND_HOPS = 3                     # how far smugglers carry rifles and volunteers to a rebel unit
RIFLE_ID = 3                      # Remington Rolling Block: what the old National Guard had
RIFLE_COST = 3                    # a lord's money a rifle
SMUGGLE_RIFLES = (60, 220)
VOLUNTEER_SHARE = 0.0015          # of the fief's people a month, from its recruits
PATROL_AP, PATROL_DAYS = 1, 30
PATROL_MEN = 800                  # a patrol of this many men catches a smuggler near it 1 time in 3
PATROL_CATCH, PATROL_CATCH_CAP = 0.33, 0.85
ENFORCER_CATCH = 0.08             # each neighbouring lord who keeps the border
RUN_AP, RUN_IP, RUN_RIFLES = 1, 15, 150
HUNT_AP = 1
BLIND_FOUND_OUT = 0.2             # a month while the border is closed
PATROL_TYPES = (1, 2, 3, 5, 6)
STANCES = ("aid", "enforce", "neutral")
STANCE_WORDS = {"aid": "helps the rising", "enforce": "keeps the border", "neutral": "stands aside",
				"blind": "turns a blind eye"}


class BorderWarMixin:

	# --- State ------------------------------------------------------------------------------

	def border_spec(self, tag):
		return load_state_spec().get(tag, {}).get("border") or {}

	def border_state(self, tag):
		"""The state's border dict (made empty on first use), or None if it isn't a state of fiefs."""
		state = self.feudal_state(tag) if hasattr(self, "feudal_state") else None
		if not state:
			return None
		return state.setdefault("border", {"war": None, "rebel": "", "since": None, "closed": False,
										   "closed_day": None, "stance": {}, "patrols": {}, "rifles": 0,
										   "volunteers": 0, "caught": 0, "player": "neutral", "asked": False})

	def border_war(self, tag):
		"""The neighbour's rising the state's Federalists side with, if on: (war, rebel tag)."""
		spec = self.border_spec(tag)
		nation, party = spec.get("war_nation"), spec.get("rebel_party")
		if not nation or not party:
			return None, ""
		for war in getattr(self, "wars", []):
			if (war.active and getattr(war, "kind", "") == "civil" and getattr(war, "nation", None) == nation
					and int(getattr(war, "party_id", 0) or 0) == int(party) and war.side_b):
				return war, war.side_b[0]
		return None, ""

	def border_active(self, tag):
		border = self.border_state(tag)
		return bool(border) and border.get("war") is not None

	def border_fiefs(self, tag, hops=1):
		"""Fiefs within hops of land the neighbour (or its rebels) holds."""
		spec = self.border_spec(tag)
		nation = spec.get("war_nation")
		state = self.feudal_state(tag)
		if not state or not nation:
			return []
		foreign = set()
		for province in getattr(self.game_map, "provinceObjects", []):
			controller = getattr(province, "controller", None) or ""
			if province.iswater or not controller:
				continue
			if controller == nation or self._rebel_root(controller) == nation \
					or self._get_root_nation_tag(controller) == nation:
				foreign.add(province.province_id)
		found = []
		for pid in sorted(int(k) for k in state["fiefs"]):
			if self._land_within(pid, hops) & foreign:
				found.append(pid)
		return found

	def _rebel_root(self, tag):
		nation = self.nation_manager.get_nation(tag) if tag and self.nation_manager is not None else None
		return getattr(nation, "rebel_of", None) if nation is not None else None

	def _land_within(self, pid, hops):
		seen, frontier = {pid}, [pid]
		for _ in range(hops):
			following = []
			for here in frontier:
				for near in (self.game_map.get_province_by_id(here) or {}).get("nearby_provinces", []):
					if near not in seen and not self._is_water_province(self.game_map.get_province_by_id(near)):
						seen.add(near)
						following.append(near)
			frontier = following
		return seen

	def _border_rng(self, tag, what):
		return random.Random(f"border-{tag}-{what}-{self.current_year}-{self.current_month}-{self.current_day}")

	def _set_modifier(self, person, target_id, reason, value, months):
		"""An opinion modifier that replaces one of the same reason (it doesn't pile up)."""
		if person is None:
			return
		mods = person.opinion_modifiers.setdefault(target_id, [])
		mods[:] = [m for m in mods if m[0] != reason]
		mods.append([reason, int(value), int(months)])

	def _border_log(self, tag, text, tell=False):
		state = self.feudal_state(tag)
		if state is not None:
			self._state_log(tag, state, text, tell=tell)

	# --- Stances ----------------------------------------------------------------------------

	def lord_stance(self, tag, lord_id):
		border = self.border_state(tag)
		player = self.people_manager.get_player()
		if border is None:
			return "neutral"
		if player is not None and lord_id == player.id:
			return border.get("player", "neutral")
		return border["stance"].get(str(lord_id), "neutral")

	def _pick_stances(self, tag, border):
		spec = self.border_spec(tag)
		friends = int(spec.get("friends", 0) or 0)
		governor = self.state_governor(tag)
		state = self.feudal_state(tag)
		player = self.people_manager.get_player()
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			lord = self.people_manager.get_person(fief["lord"])
			if lord is None or (player is not None and lord.id == player.id):
				continue
			rng = random.Random(f"border-stance-{tag}-{lord.id}-{border.get('war')}")
			opinion = self.politics.opinion(lord, governor) if governor is not None else 0
			if lord.party == friends:
				chance = 0.55 + (0.2 if opinion < 0 else 0) + (0.1 if lord.Personality == 1 else 0) \
					- (0.2 if lord.Personality == 2 else 0)
				stance = "aid" if rng.random() < chance else "neutral"
			else:
				chance = 0.45 + opinion / 200 + (0.1 if lord.Personality == 2 else 0)
				stance = "enforce" if rng.random() < chance else "neutral"
			border["stance"][str(lord.id)] = stance

	# --- Daily and monthly ------------------------------------------------------------------

	def daily_border(self):
		today = self._state_today()
		for tag in sorted(self._states()):
			border = self.border_state(tag)
			war, rebel = self.border_war(tag)
			if war is None:
				if border.get("war") is not None:
					self._end_spillover(tag, border)
				continue
			if border.get("war") != war.id:
				border.update({"war": war.id, "rebel": rebel, "since": today, "closed": False, "closed_day": None,
							   "patrols": {}, "asked": False})
				self._pick_stances(tag, border)
				aid = sum(1 for s in border["stance"].values() if s == "aid")
				self._border_log(tag, f"War across the border: {aid} Federalist lords side with the rising.",
								 tell=tag == self.player_nation)
			border["patrols"] = {k: v for k, v in sorted(border["patrols"].items()) if v >= today}
			if not border["closed"] and today - (border["since"] or today) >= CLOSE_AFTER_DAYS:
				self._federal_closure(tag, border)

	def _federal_closure(self, tag, border):
		"""Rio orders the border closed; a Brazil player decides in an event."""
		root = self._get_root_nation_tag(tag)
		if self._get_root_nation_tag(self.player_nation) == root and self.player_nation == root:
			if border.get("asked"):
				return
			border["asked"] = True
			events = getattr(self, "events", None)
			if events is not None and hasattr(events, "offer"):
				from events import Event, EventOption
				events.offer(Event(id=f"border_close_{tag}", title="Close the southern border?",
								   text="The Blancos draw men and rifles from Rio Grande do Sul, and the Federalist "
										"coronéis shelter them. Rio can order the border closed: the army and the "
										"Brigada patrol it, and Blancos who cross are interned.",
								   nation=self.player_nation,
								   options=[EventOption("Close the border", {"state": {"kind": "border_close", "state": tag, "close": True,
																				 "label": "The army and the Brigada patrol the border"}}),
											EventOption("Leave it open", {"state": {"kind": "border_close", "state": tag, "close": False,
																			   "label": "The coronéis go on helping the Blancos"}})]),
							 self.player_nation)
				return
		self.close_border(tag)

	def close_border(self, tag, close=True):
		border = self.border_state(tag)
		if border is None or border.get("war") is None:
			return False
		if not close:
			border["asked"] = True
			self._border_log(tag, "Rio leaves the southern border open.", tell=True)
			return True
		border["closed"] = True
		border["closed_day"] = self._state_today()
		self._border_log(tag, "Rio de Janeiro orders the border closed: the army and the Brigada patrol it, "
							  "and the Blancos who cross will be interned.", tell=True)
		return True

	def _end_spillover(self, tag, border):
		border.update({"war": None, "rebel": "", "closed": False, "closed_day": None, "patrols": {}, "asked": False})
		self._border_log(tag, "The war across the border is over: the border opens again.", tell=tag == self.player_nation)

	def monthly_border(self):
		for tag in sorted(self._states()):
			border = self.border_state(tag)
			if not border or border.get("war") is None:
				continue
			war, rebel = self.border_war(tag)
			if war is None:
				continue
			self._smuggling_month(tag, border, rebel)
			self._player_stance_month(tag, border)

	# --- Patrols ----------------------------------------------------------------------------

	def patrolling_units(self, tag):
		"""Units patrolling the state's border fiefs while it is closed: the federal army's, the
		Brigada's and the militia of lords who keep the border (the AI's on their own; the
		player's by order), and the player's patrols (ordered)."""
		border = self.border_state(tag)
		if not border or border.get("war") is None:
			return []
		fiefs = set(self.border_fiefs(tag))
		root = self._get_root_nation_tag(tag)
		ordered = {k for k in border["patrols"]}
		found = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if self._get_root_nation_tag(unit.nation) != root or unit.location not in fiefs:
				continue
			if getattr(unit, "type", None) not in PATROL_TYPES or int(getattr(unit, "soldiers", 0) or 0) <= 0:
				continue
			if str(unit.id) in ordered:
				found.append(unit)
				continue
			if not border["closed"]:
				continue
			if self.player_commands(unit):
				fief = self.fief_of_unit(unit)
				if fief is not None and border.get("player") == "enforce":
					found.append(unit)           # the fief's militia keeps the border its lord keeps
				continue
			fief = self.fief_of_unit(unit)
			if fief is not None:
				lord = self.lord_of(*fief)
				if lord is None or self.lord_stance(tag, lord.id) != "enforce":
					continue
			found.append(unit)
		return found

	def catch_chance(self, tag, pid):
		"""Chance a smuggler from the fief is caught this month: patrols within a province of it,
		and neighbouring lords who keep the border."""
		border = self.border_state(tag)
		if not border:
			return 0.0
		near = self._land_within(pid, 1)
		chance = 0.0
		for unit in self.patrolling_units(tag):
			if unit.location in near:
				chance += PATROL_CATCH * min(2.0, int(unit.soldiers) / PATROL_MEN)
		if border["closed"]:
			state = self.feudal_state(tag)
			for other in sorted(near - {pid}):
				fief = state["fiefs"].get(str(other))
				if fief and self.lord_stance(tag, fief["lord"]) == "enforce":
					chance += ENFORCER_CATCH
		return min(PATROL_CATCH_CAP, chance)

	def _player_patrol_near(self, tag, pid):
		near = self._land_within(pid, 1)
		return any(unit.location in near and self.player_commands(unit) for unit in self.patrolling_units(tag))

	def order_patrol(self, unit_id):
		"""The player sends a unit they command on patrol in the border fief it stands in."""
		player = self.people_manager.get_player()
		tag = self.player_nation
		border = self.border_state(tag)
		unit = self._find_unit_by_id(unit_id)
		if player is None or border is None or border.get("war") is None:
			return False, "There is no war across the border to patrol against."
		if unit is None or not self.player_commands(unit):
			return False, "That unit isn't yours to command."
		if unit.location not in set(self.border_fiefs(tag)):
			return False, "It must stand in a fief on the border."
		if player.action_points < PATROL_AP:
			return False, f"Needs {PATROL_AP} AP."
		player.action_points -= PATROL_AP
		border["patrols"][str(unit.id)] = self._state_today() + PATROL_DAYS
		text = f"{unit.name} patrols the border at {self.province_label(unit.location)} for {PATROL_DAYS} days."
		self._border_log(tag, text)
		return True, text

	# --- Smuggling --------------------------------------------------------------------------

	def _rebel_unit_near(self, rebel, pid, hops=SEND_HOPS):
		near = self._land_within(pid, hops)
		units = [u for u in self._all_units() if u.nation == rebel and u.location in near
				 and getattr(u, "type", None) in (1, 2, 3, 5) and int(getattr(u, "soldiers", 0) or 0) > 0]
		if not units:
			return None
		return min(units, key=lambda u: (u.location != pid, getattr(u, "type", 0) == 5, -int(u.soldiers), str(u.id)))

	def _smuggling_month(self, tag, border, rebel):
		state = self.feudal_state(tag)
		near_border = set(self.border_fiefs(tag, NEAR_HOPS))
		governor = self.state_governor(tag)
		player = self.people_manager.get_player()
		blind_fiefs = set(self.player_fiefs()) if border.get("player") == "blind" else set()
		for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0])):
			pid = int(pid)
			lord = self.people_manager.get_person(fief["lord"])
			if lord is None or not lord.alive or pid not in near_border:
				continue
			if player is not None and lord.id == player.id:
				continue
			if self.lord_stance(tag, lord.id) != "aid":
				continue
			rng = random.Random(f"border-smuggle-{tag}-{lord.id}-{self.current_year}-{self.current_month}")
			target = self._rebel_unit_near(rebel, pid)
			if target is None:
				continue
			rifles = rng.randint(*SMUGGLE_RIFLES)
			wealth = int(getattr(lord, "wealth", 0) or 0)
			if wealth < rifles * RIFLE_COST:
				rifles = max(0, wealth // RIFLE_COST) if wealth > 0 else rng.randint(20, 60)   # the Blancos pay for some
			province = self.game_map.get_province_object_by_id(pid)
			recruits = int(getattr(province, "province_recruits", 0) or 0) if province is not None else 0
			volunteers = max(0, min(recruits, int(int(getattr(province, "population", 0) or 0) * VOLUNTEER_SHARE)))
			if rng.random() < self.catch_chance(tag, pid):
				self._caught_smuggling(tag, border, lord, pid, rifles, governor)
				continue
			lord.wealth = max(0, wealth - rifles * RIFLE_COST)
			self._deliver(target, rifles, volunteers, province)
			border["rifles"] += rifles
			border["volunteers"] += volunteers
			through = sorted(blind_fiefs & self._land_within(pid, 1))
			if through and player is not None:
				player.wealth = int(getattr(player, "wealth", 0) or 0) + rifles      # the smugglers pay their way
			self._rally_federalists(tag, lord, 3)

	def _deliver(self, unit, rifles, volunteers, source):
		with self._fief_lock():
			if rifles > 0:
				unit.equipment = dict(getattr(unit, "equipment", {}) or {})
				unit.equipment[RIFLE_ID] = int(unit.equipment.get(RIFLE_ID, 0)) + rifles
			if volunteers > 0:
				unit.soldiers = int(unit.soldiers) + volunteers
				if source is not None:
					source.province_recruits = int(getattr(source, "province_recruits", 0) or 0) - volunteers
				here = self.game_map.get_province_object_by_id(unit.location)
				if here is not None:
					here.province_soldiers = int(getattr(here, "province_soldiers", 0) or 0) + volunteers
				if hasattr(unit, "calculate_logistic_consumption"):
					unit.calculate_logistic_consumption()

	def _caught_smuggling(self, tag, border, lord, pid, rifles, governor, by_player=None):
		province = self.game_map.get_province_object_by_id(pid)
		seized = province.add_equipment(RIFLE_ID, rifles) if province is not None and rifles > 0 else 0
		border["caught"] += 1
		lord.influence = max(0, lord.influence - 5)
		if governor is not None and governor.id != lord.id:
			self.politics.add_opinion_modifier(governor, lord.id, "Smuggled rifles to the Blancos", -20, months=24)
		player = self.people_manager.get_player()
		mine = by_player if by_player is not None else (player is not None and self._player_patrol_near(tag, pid))
		if mine and player is not None and lord is not player:
			player.influence_points += 5
			if governor is not None and governor.id != player.id:
				self.politics.add_opinion_modifier(governor, player.id, "Caught smugglers", 8, months=12)
			self.politics.add_opinion_modifier(lord, player.id, "Caught my men at the border", -20, months=24)
		self._add_state_tension(tag, 3)
		where = self.province_label(pid)
		self._border_log(tag, f"A patrol catches {self._person_name(lord)}'s men running {rifles} rifles across at "
							  f"{where}" + (f" ({seized} seized)." if seized else "."), tell=bool(mine) or lord is player)

	def _rally_federalists(self, tag, lord, value):
		"""The other Federalist lords think better of a lord who helps the Blancos."""
		spec = self.border_spec(tag)
		state = self.feudal_state(tag)
		friends = int(spec.get("friends", 0) or 0)
		for fief in state["fiefs"].values():
			other = self.people_manager.get_person(fief["lord"])
			if other is None or other.id == lord.id or other.party != friends or other.Personality == 0:
				continue
			self._set_modifier(other, lord.id, "Helps our Blanco brothers", value * 2, 6)

	def _add_state_tension(self, tag, value):
		if hasattr(self, "add_state_tension"):
			self.add_state_tension(tag, value)

	# --- The player's stance ----------------------------------------------------------------

	def set_border_stance(self, stance):
		"""blind (turn a blind eye), enforce (keep the border) or neutral."""
		tag = self.player_nation
		border = self.border_state(tag)
		player = self.people_manager.get_player()
		if border is None or player is None or not self.player_fiefs():
			return False, "Only a family holding a fief takes a stance on the border."
		if stance not in ("blind", "enforce", "neutral"):
			return False, "No such stance."
		if border.get("player") == stance:
			return False, "That is your stance already."
		border["player"] = stance
		text = {"blind": "You turn a blind eye: smugglers and Blancos may cross your land.",
				"enforce": "You keep the border: your men will patrol it and stop the smugglers.",
				"neutral": "You stand aside from the war across the border."}[stance]
		self._border_log(tag, text)
		return True, text

	def _player_stance_month(self, tag, border):
		player = self.people_manager.get_player()
		if player is None or player.nation != tag or not self.player_fiefs():
			return
		stance = border.get("player", "neutral")
		governor = self.state_governor(tag)
		spec = self.border_spec(tag)
		friends = int(spec.get("friends", 0) or 0)
		region = self.feudal_state(tag)["fiefs"][str(self.player_fiefs()[0])]["region"]
		neighbours = [self.people_manager.get_person(f["lord"]) for f in self.feudal_state(tag)["fiefs"].values()
					  if f["region"] == region]
		feds = [p for p in neighbours if p is not None and p.party == friends and p.id != player.id and p.Personality != 0]
		if stance == "blind":
			for lord in feds:
				self._set_modifier(lord, player.id, "Turns a blind eye to the border", 15, 3)
			rng = self._border_rng(tag, f"blind-{player.id}")
			if border["closed"] and governor is not None and governor.id != player.id and rng.random() < BLIND_FOUND_OUT:
				self.politics.add_opinion_modifier(governor, player.id, "Ignores the closed border", -15, months=18)
				self._border_log(tag, f"{self._person_name(governor)} hears that you let the smugglers through.", tell=True)
		elif stance == "enforce":
			if governor is not None and governor.id != player.id and border["closed"]:
				self._set_modifier(governor, player.id, "Keeps the border", 15, 3)
			for lord in feds:
				self._set_modifier(lord, player.id, "Hunts our friends", -10, 3)

	def border_commission_bonus(self):
		"""Commission chance points for a family that keeps the closed border."""
		border = self.border_state(self.player_nation)
		if border and border.get("war") is not None and border.get("closed") and border.get("player") == "enforce":
			return 15
		return 0

	def border_vassal_bonus(self, lord):
		"""Chance points to win a Federalist lord as vassal while the player turns a blind eye."""
		border = self.border_state(self.player_nation)
		spec = self.border_spec(self.player_nation)
		if (border and border.get("war") is not None and border.get("player") == "blind"
				and lord is not None and lord.party == int(spec.get("friends", 0) or 0)):
			return 15
		return 0

	# --- The player's raids -----------------------------------------------------------------

	def run_rifles(self):
		"""The player runs rifles across to the nearest rebel unit (1 AP, 15 IP)."""
		tag = self.player_nation
		border = self.border_state(tag)
		player = self.people_manager.get_player()
		if border is None or border.get("war") is None or player is None:
			return False, "There is no war across the border."
		fiefs = [pid for pid in self.player_fiefs() if pid in set(self.border_fiefs(tag, NEAR_HOPS))]
		if not fiefs:
			return False, "Your fief is too far from the border."
		pid = fiefs[0]
		target = self._rebel_unit_near(border["rebel"], pid)
		if target is None:
			return False, "No rebel column is close enough to take them."
		ok, why = self._pay(player, RUN_AP, RUN_IP)
		if not ok:
			return False, why
		governor = self.state_governor(tag)
		rng = random.Random(f"border-run-{tag}-{player.id}-{self._state_today()}")
		if rng.random() < self.catch_chance(tag, pid):
			self._caught_smuggling(tag, border, player, pid, RUN_RIFLES, governor, by_player=False)
			if governor is not None and governor.id != player.id:
				self.politics.add_opinion_modifier(governor, player.id, "Smuggled rifles to the Blancos", -15, months=24)
			return False, "A patrol catches your men at the border: the rifles are seized."
		self._deliver(target, RUN_RIFLES, 0, None)
		border["rifles"] += RUN_RIFLES
		self._rally_federalists(tag, player, 5)
		leader = self._rebel_leader(border["rebel"])
		if leader is not None:
			self.politics.add_opinion_modifier(leader, player.id, "Sent us rifles", 10, months=24)
		text = f"{RUN_RIFLES} rifles reach {target.name} across the border."
		self._border_log(tag, text)
		return True, text

	def _rebel_leader(self, rebel):
		main = self.main_hq_for(rebel) if rebel else None
		return self.people_manager.get_person(getattr(main, "leader_id", 0) or 0) if main is not None else None

	def hunt_targets(self):
		"""Fiefs of lords who help the rising, near the player's fief."""
		tag = self.player_nation
		border = self.border_state(tag)
		player = self.people_manager.get_player()
		if border is None or border.get("war") is None or player is None:
			return []
		near = set()
		for pid in self.player_fiefs():
			near |= self._land_within(pid, 2)
		state = self.feudal_state(tag)
		return [int(pid) for pid, fief in sorted(state["fiefs"].items(), key=lambda kv: int(kv[0]))
				if int(pid) in near and fief["lord"] != player.id and self.lord_stance(tag, fief["lord"]) == "aid"]

	def hunt_chance(self, pid):
		men = sum(int(u.soldiers) for u in self._all_units() if self.player_commands(u)
				  and u.location in self._land_within(pid, 1) and int(getattr(u, "soldiers", 0) or 0) > 0)
		return int(max(10, min(85, 30 + men / 40)))

	def hunt_smugglers(self, pid):
		"""The player's men lie in wait for a smuggler's convoy (1 AP)."""
		tag = self.player_nation
		border = self.border_state(tag)
		player = self.people_manager.get_player()
		if pid not in self.hunt_targets():
			return False, "No smugglers to hunt there."
		ok, why = self._pay(player, HUNT_AP)
		if not ok:
			return False, why
		lord = self.lord_of(tag, pid)
		rng = random.Random(f"border-hunt-{tag}-{player.id}-{pid}-{self._state_today()}")
		chance = self.hunt_chance(pid)
		if rng.random() * 100 >= chance:
			self.politics.add_opinion_modifier(lord, player.id, "Set an ambush for my men", -10, months=12)
			return False, f"The smugglers slip past your men ({chance}%)."
		rifles = rng.randint(*SMUGGLE_RIFLES)
		self._caught_smuggling(tag, border, lord, pid, rifles, self.state_governor(tag), by_player=True)
		player.influence_points += 5
		return True, f"Your men catch {self._person_name(lord)}'s convoy: {rifles} rifles seized."

	# --- Incursions -------------------------------------------------------------------------

	def border_shelter(self, host, intruder, province_id):
		"""Does a fief's lord shelter the rebels who crossed into it? (incursions.py)"""
		tag = None
		province = self.game_map.get_province_object_by_id(province_id)
		owner = getattr(province, "owner", None) if province is not None else None
		if owner in self._states():
			tag = owner
		if tag is None:
			return False
		border = self.border_state(tag)
		if not border or border.get("war") is None or self._get_root_nation_tag(tag) != host:
			return False
		if intruder not in (border.get("rebel"), self._get_root_nation_tag(border.get("rebel") or "")):
			return False
		fief = self.fief(tag, province_id)
		if fief is None:
			return False
		stance = self.lord_stance(tag, fief["lord"])
		if stance not in ("aid", "blind"):
			return False
		if border["closed"] and any(u.location == province_id for u in self.patrolling_units(tag)):
			return False
		return True

	def border_lines(self, tag):
		border = self.border_state(tag)
		if not border or border.get("war") is None:
			return [f"{tag}: no war across the border."]
		lines = [f"war {border['war']} with {border['rebel']}: {'closed' if border['closed'] else 'open'}, "
				 f"{border['rifles']} rifles and {border['volunteers']} volunteers across, {border['caught']} caught, "
				 f"player {border.get('player')}"]
		for lord_id, stance in sorted(border["stance"].items(), key=lambda kv: int(kv[0])):
			lines.append(f"  {self._person_name(self.people_manager.get_person(int(lord_id)))}: {stance}")
		lines.append("  patrols: " + ", ".join(getattr(self._find_unit_by_id(u.id), "name", str(u.id))
											  for u in self.patrolling_units(tag)))
		return lines
