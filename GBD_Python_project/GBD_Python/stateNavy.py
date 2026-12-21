"""Ships for a family of a state of fiefs (mixed into simulation.Simulation).

The ships in Rio Grande do Sul are Brazil's: a family commands some only in one of three ways.

- The admiral won over: the player courts the admiral of the federal squadron in the state (the
  Divisão Naval do Sul; 1 AP, 30 IP, once in 90 days), as a captain is won into a coup plot. Won,
  the squadron answers to the family while the admiral thinks well of them (checked monthly) and
  stays at its head.
- The delegado: a commission from the federal government as its man in the state (1 AP, 40 IP,
  once in 90 days; by influence, the border kept and the president's regard) gives command of the
  squadron while it lasts (lost by joining a rising or a coup against the state).
- The state's own flotilla: the state's president, or whoever leads the Brigada Militar HQ,
  requisitions a steamer of the state lying in one of its ports (1 AP, IP by tonnage); it joins
  the flotilla, which answers to the Brigada's commander (the player while they hold that post or
  the presidency), else the AI.

State kept in `self.state_politics[tag]["navy"]`. Every roll on its own seed.
"""
import random

COURT_AP, COURT_IP, COURT_DAYS = 1, 30, 90
DELEGADO_AP, DELEGADO_IP, DELEGADO_DAYS = 1, 40, 90
FLOTILLA_AP = 1
FLOTILLA_IP_PER_100T = 1
FLOTILLA_IP_BASE = 5
LOSE_OPINION = 0


class StateNavyMixin:

	def _state_navy(self, tag):
		state = self.feudal_state(tag) if hasattr(self, "feudal_state") else None
		if not state:
			return None
		return state.setdefault("navy", {"patron_hq": "", "how": "", "admiral": 0, "flotilla": []})

	def state_squadron(self, tag):
		"""The federal naval HQ that lies in the state (its biggest), or None."""
		navy = getattr(self, "navy", None)
		if navy is None:
			return None
		root = self._get_root_nation_tag(tag)
		land = {p.province_id for p in getattr(self.game_map, "provinceObjects", [])
				if not p.iswater and getattr(p, "owner", None) == tag}
		land.add(self.feudal_state(tag)["capital"])
		for p in getattr(self.game_map, "provinceObjects", []):
			if (not p.iswater and getattr(p, "owner", None) == root
					and set((self.game_map.get_province_by_id(p.province_id) or {}).get("nearby_provinces", [])) & land):
				land.add(p.province_id)        # a federal port inside the state (Rio Grande)
		hqs = [h for h in navy.hqs.values() if self._get_root_nation_tag(h.nation) == root
			   and (int(getattr(h, "location", 0) or 0) in land
					or any(s.location in land for s in navy.ships_of_hq(h.id)))]
		if not hqs:
			return None
		return min(hqs, key=lambda h: (-len(navy.ships_of_hq(h.id)), str(h.id)))

	def _flotilla_commander(self, tag):
		"""Who commands the state's flotilla: the leader of the Brigada's HQ, else the president."""
		units = [u for u in self._all_units() if u.nation == tag and getattr(u, "type", None) == 5
				 and str(u.name) not in ("Main HQ", "Home Army HQ")]
		brigada = min(units, key=lambda u: str(u.id)) if units else None
		leader = self.people_manager.get_person(getattr(brigada, "leader_id", 0) or 0) if brigada is not None else None
		return leader or self.state_governor(tag)

	def state_navy_commands(self, thing):
		"""Does the player command this ship or task force through their family (the squadron
		they won or hold as delegado, or the state's flotilla they lead)?"""
		player = self.people_manager.get_player()
		tag = getattr(self, "player_nation", None)
		navy_state = self._state_navy(tag)
		navy = getattr(self, "navy", None)
		if player is None or not navy_state or navy is None or thing is None:
			return False
		ships = navy.tf_ships(thing) if hasattr(thing, "ship_ids") else [thing]
		if not ships:
			return False
		flotilla = set(navy_state.get("flotilla", []))
		patron = navy_state.get("patron_hq")
		flotilla_mine = (self._flotilla_commander(tag) or player).id == player.id
		for ship in ships:
			if str(ship.id) in flotilla:
				if not flotilla_mine:
					return False
				continue
			if not patron or str(getattr(ship, "hq_id", "") or "") != str(patron):
				return False
		return True

	def squadron_admiral(self, tag):
		hq = self.state_squadron(tag)
		return self.people_manager.get_person(getattr(hq, "admiral_id", 0) or 0) if hq is not None else None

	def court_admiral_chance(self):
		player = self.people_manager.get_player()
		admiral = self.squadron_admiral(self.player_nation)
		if player is None or admiral is None:
			return 0
		chance = 15 + self.politics.opinion(admiral, player) / 2 + (player.influence - 50) / 3
		if admiral.party and admiral.party == player.party:
			chance += 10
		if admiral.familyName == player.familyName:
			chance += 20
		return int(max(5, min(80, chance)))

	def court_admiral(self):
		"""Win the squadron's admiral over: the squadron answers to the family."""
		player = self.people_manager.get_player()
		tag = self.player_nation
		navy_state = self._state_navy(tag)
		admiral = self.squadron_admiral(tag)
		state = self.feudal_state(tag)
		if navy_state is None or player is None or admiral is None:
			return False, "There is no squadron in the state to win."
		if navy_state.get("patron_hq"):
			return False, "The squadron answers to you already."
		last = state["last"].get("court_admiral")
		if last is not None and self._state_today() - last < COURT_DAYS:
			return False, f"You courted the admiral less than {COURT_DAYS} days ago."
		ok, why = self._pay(player, COURT_AP, COURT_IP)
		if not ok:
			return False, why
		state["last"]["court_admiral"] = self._state_today()
		chance = self.court_admiral_chance()
		rng = random.Random(f"court-admiral-{tag}-{player.id}-{self._state_today()}")
		if rng.random() * 100 >= chance:
			self.politics.add_opinion_modifier(admiral, player.id, "Meddled with my squadron", -5, months=12)
			return False, f"{self._person_name(admiral)} keeps the squadron for Rio ({chance}%)."
		hq = self.state_squadron(tag)
		navy_state.update({"patron_hq": str(hq.id), "how": "admiral", "admiral": admiral.id})
		self.politics.add_opinion_modifier(admiral, player.id, "Our understanding", 15, months=24)
		text = f"{self._person_name(admiral)} will sail the {hq.name} as you ask."
		self._state_log(tag, state, text)
		return True, text

	def delegado_chance(self):
		player = self.people_manager.get_player()
		if player is None:
			return 0
		governor = self.state_governor(self.player_nation)
		chance = 5 + player.influence / 3
		if governor is not None and governor.id != player.id:
			chance += self.politics.opinion(governor, player) / 4
		if hasattr(self, "border_commission_bonus"):
			chance += 2 * self.border_commission_bonus()
		return int(max(5, min(85, chance)))

	def seek_delegado(self):
		"""A commission as the federal government's man in the state: the squadron answers to you."""
		player = self.people_manager.get_player()
		tag = self.player_nation
		navy_state = self._state_navy(tag)
		state = self.feudal_state(tag)
		hq = self.state_squadron(tag)
		if navy_state is None or player is None or hq is None:
			return False, "There is no squadron in the state."
		if navy_state.get("how") == "delegado":
			return False, "You are the delegado already."
		last = state["last"].get("delegado")
		if last is not None and self._state_today() - last < DELEGADO_DAYS:
			return False, f"You asked less than {DELEGADO_DAYS} days ago."
		ok, why = self._pay(player, DELEGADO_AP, DELEGADO_IP)
		if not ok:
			return False, why
		state["last"]["delegado"] = self._state_today()
		chance = self.delegado_chance()
		rng = random.Random(f"delegado-{tag}-{player.id}-{self._state_today()}")
		if rng.random() * 100 >= chance:
			return False, f"Rio names someone else its delegado ({chance}%)."
		navy_state.update({"patron_hq": str(hq.id), "how": "delegado", "admiral": 0})
		text = f"Rio names you its delegado in the state: the {hq.name} answers to you."
		self._state_log(tag, state, text)
		return True, text

	def lose_squadron(self, tag, why):
		navy_state = self._state_navy(tag)
		if not navy_state or not navy_state.get("patron_hq"):
			return
		navy_state.update({"patron_hq": "", "how": "", "admiral": 0})
		self._state_log(tag, self.feudal_state(tag), f"The squadron no longer answers to you: {why}.",
						tell=tag == self.player_nation)

	def monthly_state_navy(self):
		tag = self.player_nation
		navy_state = self._state_navy(tag)
		if not navy_state or navy_state.get("how") != "admiral":
			return
		player = self.people_manager.get_player()
		admiral = self.squadron_admiral(tag)
		if admiral is None or admiral.id != navy_state.get("admiral"):
			self.lose_squadron(tag, "it has a new admiral")
		elif player is not None and self.politics.opinion(admiral, player) < LOSE_OPINION:
			self.lose_squadron(tag, f"{self._person_name(admiral)} no longer trusts you")

	# --- The state's flotilla ---------------------------------------------------------------

	def can_raise_flotilla(self):
		player = self.people_manager.get_player()
		tag = self.player_nation
		if player is None or self._state_navy(tag) is None:
			return False
		commander = self._flotilla_commander(tag)
		return commander is not None and commander.id == player.id

	def flotilla_candidates(self):
		"""The state's merchant steamers lying in its ports."""
		navy = getattr(self, "navy", None)
		tag = self.player_nation
		if navy is None or self._state_navy(tag) is None:
			return []
		return [s for s in navy.merchant_ships(tag) if s.nation == tag and not s.issailboat
				and navy.port_standing(s.nation, s.location) == "home" and s.status in (0, 5)]

	def flotilla_cost(self, ship):
		return FLOTILLA_AP, FLOTILLA_IP_BASE + int(ship.displacement) // 100 * FLOTILLA_IP_PER_100T

	def raise_flotilla_ship(self, ship_id):
		"""The state requisitions one of its steamers for the flotilla."""
		player = self.people_manager.get_player()
		tag = self.player_nation
		navy = getattr(self, "navy", None)
		navy_state = self._state_navy(tag)
		ship = navy.ships.get(str(ship_id)) if navy is not None else None
		if not self.can_raise_flotilla():
			return False, "Only the state's president or the Brigada's commander raises the flotilla."
		if ship is None or ship not in self.flotilla_candidates():
			return False, "That steamer can't join the flotilla."
		ap, ip = self.flotilla_cost(ship)
		ok, why = self._pay(player, ap, ip)
		if not ok:
			return False, why
		with self._fief_lock():
			ship.civilian = False
			ship.hq_id = None
			navy._crew_ship(ship)
			navy_state["flotilla"].append(str(ship.id))
		text = f"The {ship.name} joins the state's flotilla."
		self._state_log(tag, self.feudal_state(tag), text)
		return True, text

	def state_navy_lines(self, tag):
		navy_state = self._state_navy(tag)
		if not navy_state:
			return []
		hq = self.state_squadron(tag)
		lines = [f"squadron {getattr(hq, 'name', '-')}: " + (f"the player's ({navy_state['how']})" if navy_state.get("patron_hq") else "Rio's"),
				 "flotilla: " + (", ".join(navy_state.get("flotilla", [])) or "none")]
		return lines
