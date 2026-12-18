"""Coups (mixed into Simulation): the player plots with commanders to take the government.

Only a player without the War ministry can plot (HQ window, Coup tab); the bar between the
executive and parliament plays no part.

The plot (self.coup):
* Goal: a short coup removes the president and cabinet and calls a general election
  (SHORT_ELECTION_MONTHS later: every house, then the president); a long coup keeps the
  coup group in power as a junta (no elections). Commanders weigh the goal by their loyalty
  and work ethic: loyal, hard-working officers want a short coup and a quick return to
  order, disloyal or idle ones a long one and its spoils. Changing the goal makes every
  conspirator think again.
* Approaching a commander costs COUP_AP. Whether they join depends on their loyalty (low
  helps), opinion of the player and of the president, the goal, a promise (a promotion; a
  ministry, in a long coup only), their temper, the president's faction and how many have
  joined. A refusal is remembered and exposes the plot; a loyal one may denounce it.
* Exposure grows each month with the number of conspirators. When the plot is found out
  the player chooses: strike now, or give it up (the conspirators are arrested, the
  player loses influence and the president's trust, and can't plot for a year).

Firing (from the capital only, at the head of a unit): the conspirators' units and the
player's own go over to a coup nation, and each unit under one that went over follows it by
a chance (follow_chance: 75% without a commander; else 50 + the commander's disloyalty,
opinions, party and temper, 5 to 95%). A unit that stays loyal keeps the units under it.
They go over to a coup nation (rebel_of the nation, the player's party). Where the capital
is on the water the navy is in it too: admirals can be won over, and the ships of a naval
HQ that goes over follow it by their captains' chances.

Winning is by coup points (coupStrike.py): the land men that turned, the warship tons that
flipped and the places held in the capital (government buildings, police, telegraph,
newspapers, the harbour). COUP_WIN points within COUP_HOURS win at once; if not, the coup
becomes a revolt: the civil war goes on, and if it is won later the coup's goal is applied
then (diplomacy._civil_peace calls coup_takes_power).

All rolls are seeded (random.Random(...)), never the game's random stream.
"""

import random

import ranks
from coupStrike import COUP_HOURS, COUP_WIN

COUP_AP = 1
SHORT_ELECTION_MONTHS = 3
COOLDOWN_MONTHS = 12
JUNTA_SUPPORT = 60           # the officers' support for a new coup government (junta.py)
PROMISES = {"none": ("No promise", 0), "promotion": ("A promotion", 15), "ministry": ("A ministry", 25)}
GOALS = {"short": "Short coup: depose the government, then elections",
         "long": "Long coup: the coup group rules as a junta"}
EXPOSE_REFUSAL = 6
EXPOSE_DENOUNCE = 15
EXPOSE_MONTHLY = 3          # per conspirator
EXPOSE_DECAY = 5
LOYAL_COMMANDER = 70         # a refusal from a commander this loyal may be denounced
GIVE_UP_MONTHS = 6           # giving up a plot of one's own accord: nobody listens for this long
GIVE_UP_OPINION = -10        # what the conspirators think of being dropped
HQ_TYPE = 5
# What the coup promises to do once in power (any of them). Each weighs with every commander
# (coup_join_chance: _objective_appeal) and is carried out by coup_takes_power.
OBJECTIVES = {
	"close_congress": ("Close the congress", "The houses are sent home: the executive rules (the bar -30)."),
	"army_budget": ("More money for the army", "The army's share of the revenue rises by 15 points."),
	"purge": ("Purge the president's faction", "The old president and their faction's leader are arrested."),
	"amnesty": ("Free the political prisoners", "Officers the government holds go free; tension falls."),
	"censor": ("Muzzle the press", "The coup goes for the papers and the telegraph first (their guards count half); in power it closes the papers (tension -10)."),
}
OBJECTIVE_ORDER = ("close_congress", "army_budget", "purge", "amnesty", "censor")
FOLLOW_LEADERLESS = 0.75     # a unit with no commander follows its HQ
FOLLOW_MIN, FOLLOW_MAX = 0.05, 0.95


def _date_after(year, month, months):
    total = year * 12 + (month - 1) + months
    return [total // 12, total % 12 + 1]


class CoupsMixin:

	# --- State ---------------------------------------------------------------------

	def coup_state(self):
		"""The plot being hatched or carried out, or None."""
		return self.__dict__.get("coup")

	def _new_plot(self):
		player = self.people_manager.get_player()
		tag = self.politics.country_of(self.player_nation)
		self.coup = {"nation": tag, "goal": "short", "members": {}, "refused": [], "exposure": 0.0,
					 "phase": "plotting", "rebel": None, "war": None, "fired_tick": None, "hq": None,
					 "hq_name": None, "player": player.id if player else 0}
		return self.coup

	def _coup_politics(self):
		tag = self.politics.country_of(self.player_nation)
		return tag, self.politics.politics_of(tag)

	def coup_members(self):
		state = self.coup_state()
		if not state:
			return []
		people = [self.people_manager.get_person(int(pid)) for pid in sorted(state["members"], key=int)]
		return [p for p in people if p is not None and p.alive and getattr(p, "prisoner_of", None) is None]

	# --- Can the player plot? ---------------------------------------------------------

	def coup_refusal(self):
		"""Why the player can't plot a coup now ('' if they can)."""
		player = self.people_manager.get_player()
		if player is None:
			return "There is no player."
		state = self.coup_state()
		if state and state["phase"] in ("striking", "revolt"):
			return ""
		if getattr(player, "prisoner_of", None) is not None:
			return "You are a prisoner."
		tag, politics = self._coup_politics()
		if politics is None or not politics.ministries:
			return "There is no government here to overthrow."
		if self.holds_war_ministry():
			return "You hold the War ministry: the army is already yours."
		if politics.civil_war is not None:
			return "Not during a civil war."
		cooldown = self.__dict__.get("coup_cooldown")
		if cooldown and (self.current_year, self.current_month) < tuple(cooldown):
			why = self.__dict__.get("coup_cooldown_why") or "The plot was broken up"
			return f"{why}; nobody will listen until {cooldown[1]}/{cooldown[0]}."
		return ""

	# --- Recruiting ----------------------------------------------------------------------

	def coup_candidates(self):
		"""Commanders of our land units (and, by the water, the admirals of our naval HQs and the
		captains of our warships) who could be approached: [(person, unit or ship)]."""
		tag, _ = self._coup_politics()
		player = self.people_manager.get_player()
		coastal = self.coastal_capital(tag)
		found = []
		for unit in self._all_units():
			if self.politics.country_of(unit.nation) != tag:
				continue
			if self._naval_unit(unit) and not (coastal and getattr(unit, "naval_hq", None)):
				continue
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if person is None or not person.alive or person.Personality == 0 or person.id == getattr(player, "id", 0):
				continue
			found.append((person, unit))
		navy = getattr(self, "navy", None)
		if coastal and navy is not None:
			seen = {p.id for p, _ in found}
			for ship in sorted(navy.ships.values(), key=lambda s: str(s.id)):
				if ship.civilian or self.politics.country_of(ship.nation) != tag or ship.status == 4:
					continue
				person = self.people_manager.get_person(ship.captain_id or 0)
				if person is None or not person.alive or person.Personality == 0 or person.id in seen:
					continue
				seen.add(person.id)
				found.append((person, ship))
		found.sort(key=lambda pu: (-self.coup_candidate_men(pu[1]), pu[0].id))
		return found

	@staticmethod
	def coup_candidate_men(post):
		"""Men of a candidate's post: a unit's soldiers, a ship's crew aboard."""
		if hasattr(post, "soldiers"):
			return int(post.soldiers)
		return int(getattr(post, "current_crew", 0) or 0)

	def _head_of_state(self):
		_, politics = self._coup_politics()
		return self.people_manager.get_person(politics.head_of_state) if politics is not None else None

	def coup_objectives(self):
		return list((self.coup_state() or {}).get("objectives", []))

	def _objective_appeal(self, person, key, head=None):
		"""What an objective of the coup is worth to a commander (points, + or -)."""
		politics = self.politics
		player = self.people_manager.get_player()
		disloyal = (50 - person.loyalty)          # + for the disloyal
		diligent = (person.workethic - 50)        # + for the hard-working
		if key == "close_congress":
			value = disloyal * 0.25 - diligent * 0.1 + {1: 4, 2: -4}.get(person.Personality, 0)
			if player is not None and person.party != player.party:
				value -= 10                           # the opposition lives in the congress
			return round(max(-15, min(12, value)))
		if key == "army_budget":
			return 10 if person.type == 1 or getattr(person, "job", 0) == 6 else 3
		if key == "purge":
			if head is None:
				return 0
			if person.faction and person.faction == head.faction:
				return -25
			opinion = politics.opinion(person, head)
			value = -opinion * 0.3 - max(0, person.loyalty - 60) * 0.3 + (4 if person.Personality == 1 else 0)
			return round(max(-12, min(15, value)))
		if key == "amnesty":
			value = (12 if player is not None and person.party != player.party else 2)
			value += {1: -8, 3: 2}.get(person.Personality, 0)
			if head is not None and person.faction and person.faction == head.faction:
				value -= 6
			return round(value)
		if key == "censor":
			value = disloyal * 0.15 - diligent * 0.1 + {1: 5, 2: -5, 4: 3}.get(person.Personality, 0)
			return round(max(-10, min(8, value)))
		return 0

	def coup_join_chance(self, person, promise="none", goal=None, objectives=None):
		"""(chance 0-1, [(reason, points)]) that the person joins the plot."""
		state = self.coup_state() or {}
		goal = goal or state.get("goal", "short")
		objectives = state.get("objectives", []) if objectives is None else objectives
		politics = self.politics
		player = self.people_manager.get_player()
		head = self._head_of_state()
		reasons = [("Base", 30)]
		reasons.append(("Loyalty to the state", round((50 - person.loyalty) * 0.6)))
		reasons.append(("Opinion of you", round(politics.opinion(person, player) * 0.4)))
		if head is not None:
			reasons.append(("Opinion of the president", round(-politics.opinion(person, head) * 0.3)))
		order = (person.loyalty + person.workethic) / 2 - 50       # wants order back: a short coup
		fit = round(order * 0.4) if goal == "short" else round(-order * 0.4)
		reasons.append(("Short coup" if goal == "short" else "Long coup", fit))
		label, value = PROMISES.get(promise, PROMISES["none"])
		if promise == "ministry" and goal != "long":
			value = 0
		if value:
			reasons.append((label, value))
		temper = {1: 5, 2: -10, 4: 10}.get(person.Personality, 0)
		if temper:
			reasons.append(("Temper", temper))
		for key in OBJECTIVE_ORDER:
			if key in objectives:
				value = self._objective_appeal(person, key, head)
				if value:
					reasons.append((OBJECTIVES[key][0], value))
		if head is not None and person.faction and person.faction == head.faction:
			reasons.append(("The president's faction", -15))
		if player is not None and person.party != player.party:
			reasons.append(("Another party", -10))
		joined = len(self.coup_members())
		if joined:
			reasons.append(("Others have joined", min(15, 3 * joined)))
		score = sum(v for _, v in reasons)
		return max(0.05, min(0.9, score / 100.0)), reasons

	def approach_conspirator(self, person_id, promise="none", roll=None):
		"""Sound out a commander. (ok, text)"""
		why = self.coup_refusal()
		if why:
			return False, why
		person = self.people_manager.get_person(person_id)
		player = self.people_manager.get_player()
		state = self.coup_state() or self._new_plot()
		if state["phase"] != "plotting":
			return False, "The coup has begun."
		if person is None or not person.alive:
			return False, "No such person."
		if str(person.id) in state["members"]:
			return False, "They are already with you."
		if person.id in state["refused"] and self._refused_terms(state, person.id) == self._coup_terms(state):
			return False, "They have refused you once already. Change the goal or the objectives to ask again."
		if promise == "ministry" and state["goal"] != "long":
			return False, "Only a junta has ministries to promise."
		if player.action_points < COUP_AP:
			return False, f"Approaching a commander needs {COUP_AP} action point."
		player.action_points -= COUP_AP
		chance, _ = self.coup_join_chance(person, promise)
		if roll is None:
			roll = random.Random(f"coup-ask-{person.id}-{self.tick_count}").random()
		name = self._person_name(person)
		if roll < chance:
			if person.id in state["refused"]:
				state["refused"].remove(person.id)
			state["members"][str(person.id)] = promise
			self.politics.add_opinion_modifier(person, player.id, "Plotting with me", 10, months=24)
			return True, f"{name} joins the plot."
		if person.id not in state["refused"]:
			state["refused"].append(person.id)
		state.setdefault("refused_terms", {})[str(person.id)] = self._coup_terms(state)
		state["exposure"] = min(100.0, state["exposure"] + EXPOSE_REFUSAL + max(0, person.loyalty - 50) / 4)
		text = f"{name} refuses."
		if person.loyalty >= LOYAL_COMMANDER and random.Random(f"coup-denounce-{person.id}").random() < 0.5:
			state["exposure"] = min(100.0, state["exposure"] + EXPOSE_DENOUNCE)
			text += " They may talk: the plot is more exposed."
		return False, text

	def set_coup_goal(self, goal):
		"""Change the plot's goal; each conspirator thinks again. (ok, text)"""
		why = self.coup_refusal()
		if why:
			return False, why
		if goal not in GOALS:
			return False, "No such goal."
		state = self.coup_state() or self._new_plot()
		if state["phase"] != "plotting":
			return False, "The coup has begun."
		if state["goal"] == goal:
			return True, GOALS[goal]
		state["goal"] = goal
		return True, GOALS[goal] + "." + self._reconsider(state, f"goal-{goal}")

	def toggle_coup_objective(self, key):
		"""Add or drop an objective of the coup; each conspirator thinks again. (ok, text)"""
		why = self.coup_refusal()
		if why:
			return False, why
		if key not in OBJECTIVES:
			return False, "No such objective."
		state = self.coup_state() or self._new_plot()
		if state["phase"] != "plotting":
			return False, "The coup has begun."
		objectives = state.setdefault("objectives", [])
		if key in objectives:
			objectives.remove(key)
			text = f"Dropped: {OBJECTIVES[key][0].lower()}."
		else:
			objectives.append(key)
			objectives.sort(key=OBJECTIVE_ORDER.index)
			text = f"{OBJECTIVES[key][0]}: {OBJECTIVES[key][1]}"
		return True, text + self._reconsider(state, f"obj-{'-'.join(objectives) or 'none'}")

	@staticmethod
	def _coup_terms(state):
		return state.get("goal", "short") + "|" + ",".join(sorted(state.get("objectives", [])))

	@staticmethod
	def _refused_terms(state, person_id):
		return (state.get("refused_terms") or {}).get(str(person_id), CoupsMixin._coup_terms(state))

	def _reconsider(self, state, seed):
		"""The terms changed: each conspirator thinks again (a chance well above joining's)."""
		left = []
		for person in self.coup_members():
			promise = state["members"][str(person.id)]
			if promise == "ministry" and state["goal"] != "long":
				promise = "none"
			chance, _ = self.coup_join_chance(person, promise)
			if random.Random(f"coup-{seed}-{person.id}-{self.tick_count}").random() >= min(0.95, chance + 0.3):
				del state["members"][str(person.id)]
				state["refused"].append(person.id)
				state.setdefault("refused_terms", {})[str(person.id)] = self._coup_terms(state)
				state["exposure"] = min(100.0, state["exposure"] + 5)
				left.append(self._person_name(person))
			else:
				state["members"][str(person.id)] = promise
		if not left:
			return ""
		return f" {', '.join(left)} leave{'s' if len(left) == 1 else ''} the plot."

	def give_up_plot(self):
		"""The player calls the plot off before it is found out: nobody is arrested, but the
		conspirators resent it and nobody listens for GIVE_UP_MONTHS. (ok, text)"""
		state = self.coup_state()
		if not state:
			return False, "There is no plot."
		if state["phase"] != "plotting":
			return False, "The coup has begun." if state["phase"] != "discovered" else "The plot is found out: strike or give it up."
		player = self.people_manager.get_player()
		for person in self.coup_members():
			if player is not None:
				self.politics.add_opinion_modifier(person, player.id, "Gave up our plot", GIVE_UP_OPINION, months=24)
		self.coup_cooldown = _date_after(self.current_year, self.current_month, GIVE_UP_MONTHS)
		self.coup_cooldown_why = "You called the last plot off"
		count = len(state["members"])
		self._end_plot("given up")
		when = self.coup_cooldown
		return True, (f"The plot is called off; {count} conspirator{'s' if count != 1 else ''} go home disappointed. "
					  f"Nobody will listen to another until {when[1]}/{when[0]}.")

	# --- Forces ---------------------------------------------------------------------------

	def follow_chance(self, unit, player=None):
		"""(chance 0-1, [(reason, points)]) that a unit follows its HQ into the coup. The men of a
		unit with no commander follow their HQ's lead; a commander weighs it like joining."""
		commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if (commander is None or not commander.alive) and getattr(unit, "type", None) == HQ_TYPE:
			return 1.0, [("An HQ with no commander: its staff goes over", 100)]
		return self._person_follow_chance(commander, player)

	def _person_follow_chance(self, commander, player=None):
		"""follow_chance for a commander (a unit's, or a ship's captain)."""
		player = player or self.people_manager.get_player()
		members = {p.id for p in self.coup_members()}
		if commander is None or not commander.alive:
			return FOLLOW_LEADERLESS, [("No commander: the men follow their HQ", round(FOLLOW_LEADERLESS * 100))]
		if commander.id in members or commander.Personality == 0:
			return 1.0, [("In the plot", 100)]
		politics = self.politics
		head = self._head_of_state()
		reasons = [("Their HQ goes over", 50),
				   ("Loyalty to the state", round((50 - commander.loyalty) * 0.6)),
				   ("Opinion of you", round(politics.opinion(commander, player) * 0.4))]
		if head is not None:
			reasons.append(("Opinion of the president", round(-politics.opinion(commander, head) * 0.3)))
			if commander.faction and commander.faction == head.faction:
				reasons.append(("The president's faction", -30))
		if player is not None:
			reasons.append(("Your party" if commander.party == player.party else "Another party",
							10 if commander.party == player.party else -20))
		temper = {1: 5, 2: -10, 4: 10}.get(commander.Personality, 0)
		if temper:
			reasons.append(("Temper", temper))
		chance = sum(v for _, v in reasons) / 100.0
		return max(FOLLOW_MIN, min(FOLLOW_MAX, chance)), reasons

	def _coup_heads(self):
		members = {p.id for p in self.coup_members()}
		coastal = self.coastal_capital((self.coup_state() or {}).get("nation") or self.politics.country_of(self.player_nation))
		heads = []
		led = self.player_led_unit()
		if led is not None:
			heads.append(led)
		tag = (self.coup_state() or {}).get("nation") or self.politics.country_of(self.player_nation)
		for unit in self._all_units():
			if unit in heads or (self._naval_unit(unit) and not coastal):
				continue
			if getattr(unit, "leader_id", 0) in members:
				heads.append(unit)
			elif self._leaderless_hq(unit, tag):
				heads.append(unit)              # nobody holds the staff back
		return heads

	def _leaderless_hq(self, unit, tag):
		if getattr(unit, "type", None) != HQ_TYPE or self.politics.country_of(unit.nation) != tag:
			return False
		commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		return commander is None or not commander.alive

	def coup_follow_odds(self):
		"""{unit id: chance it goes over}: the player's unit and the conspirators' are sure; a
		unit under them goes over if its HQ does and it follows (follow_chance)."""
		player = self.people_manager.get_player()
		coastal = self._coup_coastal()
		odds = {}
		stack = [(head, 1.0) for head in self._coup_heads()]
		while stack:
			unit, chance = stack.pop()
			if (self._naval_unit(unit) and not coastal) or odds.get(unit.id, 0.0) >= chance:
				continue
			odds[unit.id] = chance
			for child in self.oob_children(unit):
				stack.append((child, chance * self.follow_chance(child, player)[0]))
		return odds

	def coup_units(self, roll=True):
		"""Units that go over when the coup strikes: the heads, then, from the top down, each unit
		under a unit that went over, if it follows (a seeded roll; roll=False: everyone who
		might). A unit that stays loyal keeps the units under it."""
		player = self.people_manager.get_player()
		coastal = self._coup_coastal()
		found = {}
		stayed = []
		stack = list(reversed(self._coup_heads()))
		heads = {u.id for u in stack}
		while stack:
			unit = stack.pop()
			if unit.id in found or (self._naval_unit(unit) and not coastal):
				continue
			if unit.id not in heads:
				chance, _ = self.follow_chance(unit, player)
				if roll and random.Random(f"coup-follow-{unit.id}-{self.tick_count}").random() >= chance:
					stayed.append(unit)
					continue
			found[unit.id] = unit
			stack.extend(reversed(self.oob_children(unit)))
		self.__dict__["coup_stayed"] = [u.id for u in stayed]
		return [found[k] for k in sorted(found, key=str)]

	def _coup_coastal(self):
		return self.coastal_capital((self.coup_state() or {}).get("nation") or self.politics.country_of(self.player_nation))

	def coup_ships(self, roll=True):
		"""Warships that go over with their naval HQs (by the water only): each by its captain's
		chance, a seeded roll."""
		odds = self.coup_ship_odds()
		going = []
		for ship_id in sorted(odds):
			ship = self.navy.ships.get(ship_id)
			if ship is None:
				continue
			if roll and random.Random(f"coup-ship-{ship_id}-{self.tick_count}").random() >= odds[ship_id]:
				continue
			going.append(ship)
		return going

	def coup_odds_summary(self):
		"""(men sure to go over, men expected to, the nation's land men) before the strike."""
		_, total, _ = self.coup_forces()
		odds = self.coup_follow_odds()
		sure = expected = 0.0
		for unit_id, chance in odds.items():
			unit = self._find_unit_by_id(unit_id)
			men = int(unit.soldiers) if unit is not None else 0
			expected += men * chance
			if chance >= 1.0:
				sure += men
		return int(sure), int(round(expected)), total

	def coup_forces(self):
		"""(men with the coup, the nation's land men, share). Before the strike, the men
		expected to go over (coup_follow_odds); after it, the coup nation's."""
		state = self.coup_state() or {}
		tag = state.get("nation") or self.politics.country_of(self.player_nation)
		rebel = state.get("rebel")
		total = ours = 0
		odds = None if state.get("phase") in ("striking", "revolt") else self.coup_follow_odds()
		coastal = self.coastal_capital(tag)
		for unit in self._all_units():
			if self._naval_unit(unit) and not coastal:
				continue
			nation = unit.nation
			if nation != rebel and self.politics.country_of(nation) != tag:
				continue
			men = int(unit.soldiers)
			total += men
			if odds is not None:
				ours += men * odds.get(unit.id, 0.0)
			elif nation == rebel:
				ours += men
		ours = int(round(ours))
		return ours, total, (ours / total if total else 0.0)

	def capital_id(self, tag):
		nation = self.nation_manager.get_nation(tag)
		try:
			return nation.return_capital_id_int() if nation is not None else None
		except Exception:
			return None

	def coup_fire_refusal(self):
		why = self.coup_refusal()
		if why:
			return why
		state = self.coup_state()
		if state and state["phase"] != "plotting":
			return "The coup has begun."
		led = self.player_led_unit()
		if led is None:
			return "You must lead a unit to strike."
		capital = self.capital_id(state["nation"] if state else self.politics.country_of(self.player_nation))
		if led.location != capital:
			name = self._province_label(capital) if capital is not None else "the capital"
			return f"You must be in {name} to strike."
		return ""

	# --- Firing ----------------------------------------------------------------------------

	def fire_coup(self, force=False):
		"""Strike. force: the plot was found out, strike from wherever we are. (ok, text)"""
		why = "" if force else self.coup_fire_refusal()
		if why:
			return False, why
		from nations import Nation
		from politics import War
		state = self.coup_state() or self._new_plot()
		tag = state["nation"]
		player = self.people_manager.get_player()
		party = self.politics.party(player.party)
		politics = self.politics.nation_politics(tag)
		nation = self.nation_manager.get_nation(tag)
		capital = self.capital_id(tag)
		with self._state_lock:
			units = self.coup_units()
			ships = self.coup_ships() if getattr(self, "navy", None) is not None else []
			rebel = f"{tag}C"
			n = 1
			while self.nation_manager.get_nation(rebel) is not None:
				n += 1
				rebel = f"{tag}C{n}"
			color = tuple(party.color[:3]) if party is not None else (90, 90, 90)
			self.nation_manager.nations[rebel] = Nation(
				tag=rebel, name=f"{getattr(nation, 'name', tag)} junta" if state["goal"] == "long" else f"{getattr(nation, 'name', tag)} coup",
				nation_type="rebel", capital_id=str(capital) if capital else None, government="military junta",
				parties=[party.name] if party is not None else [], color="(%d, %d, %d)" % color,
				rebel_of=tag, party_id=player.party)
			war = War(id=len(self.wars) + 1, name=f"Coup of {self.current_year}", side_a=[tag], side_b=[rebel],
					  kind="civil", started=(self.current_year, self.current_month, self.current_day),
					  nation=tag, party_id=player.party)
			war.coup = state["goal"]
			self.wars.append(war)
			politics.civil_war = war
			head = self.people_manager.get_person(getattr(politics, "head_of_state", 0) or 0)
			aim = "rule as a junta" if state["goal"] == "long" else "depose the government and call elections"
			self.announce_war(war, f"{self._person_name(player)}'s coup in {self.nation_label(tag)} has become a revolt: "
								   f"the units that went over fight the government"
								   f"{' of President ' + self._person_name(head) if head is not None else ''} to {aim}.",
							  title=f"Coup of {self.current_year}")
			led = self.player_led_unit()
			state["parents"] = self._oob_links()
			for unit in units:
				self.transfer_unit(unit, rebel)
			if led is not None:
				state["hq"], state["hq_name"] = led.id, led.name
				led.name = "Main HQ"
			self._relink(units, state["parents"], top=led)
			if ships:
				self._flip_ships(ships, rebel)
			state.update(phase="striking", rebel=rebel, war=war.id, fired_tick=self.tick_count,
						 units=[u.id for u in units], ships=[s.id for s in ships], sites_held=[])
			self.set_player_nation(rebel, message="The coup begins.")
			self._register_new_nation(rebel)
			if getattr(self, "diplomacy", None) is not None:
				self.diplomacy.note_start(war)
			men = sum(int(u.soldiers) for u in units)
			self.street_fighting()
			stayed = [self._find_unit_by_id(uid) for uid in self.__dict__.get("coup_stayed", [])]
			stayed = [u for u in stayed if u is not None]
			self.politics.add_log(tag, f"Coup! {len(units)} units ({men:,} men) rise against the government.")
			loyal = ""
			if stayed:
				names = ", ".join(u.name for u in stayed[:3]) + (f" and {len(stayed) - 3} more" if len(stayed) > 3 else "")
				loyal = f" {names} stay{'s' if len(stayed) == 1 else ''} loyal."
			navy = ""
			if ships:
				tons = sum(int(s.displacement or 0) for s in ships)
				navy = f" {len(ships)} ship{'s' if len(ships) != 1 else ''} ({tons:,} t) raise our flag."
			points = self.coup_points()["total"]
			text = (f"The coup begins: {len(units)} units, {men:,} men.{navy}{loyal} We have {points:.0f} coup points; "
					f"{COUP_WIN} within {COUP_HOURS} hours win (take the government's buildings, the police, the "
					f"telegraph and the papers in {self._province_label(capital) if capital is not None else 'the capital'}), "
					f"or it becomes a revolt.")
			self._tell_player(text)
			return True, text

	def hourly_coup(self):
		state = self.coup_state()
		if not state or state["phase"] != "striking":
			return
		with self._state_lock:
			if self.tick_count != state["fired_tick"]:
				self.street_fighting()
			points = self.coup_points()
			state["points"] = round(points["total"], 1)
			if points["total"] >= COUP_WIN:
				self._coup_succeeds()
				return
			self.coup_momentum(points["total"])
			if self.tick_count - (state["fired_tick"] or 0) >= COUP_HOURS:
				self._coup_to_revolt(points)

	def _coup_war(self):
		state = self.coup_state() or {}
		return next((w for w in self.wars if w.id == state.get("war")), None)

	def _coup_succeeds(self):
		state = self.coup_state()
		tag, rebel = state["nation"], state["rebel"]
		war = self._coup_war()
		diplomacy = getattr(self, "diplomacy", None)
		if diplomacy is not None and war is not None:
			diplomacy._end_battles(war)
		self._restore_coup_hq()
		self._units_home(tag, rebel)
		for province in self.game_map.provinceObjects:
			if not province.iswater and province.controller == rebel:
				self.game_map.set_province_controller(province.province_id, tag)
		if diplomacy is not None:
			diplomacy._return_rebel_vehicles(rebel, tag)
		if war is not None:
			war.active = False
			war.ended = f"{self.current_day}/{self.current_month}/{self.current_year}"
			war.terms = ["coup"]
		self.politics.nation_politics(tag).civil_war = None
		self.set_player_nation(tag, message="The coup has won.")
		text = self.coup_takes_power(tag, state["goal"], [p.id for p in self.coup_members()], state["members"])
		self._tell_player(text)
		self._end_plot("won")
		return text

	def _oob_links(self):
		"""[[child id, parent id]] of the whole order of battle, to put it back afterwards."""
		links = []
		for unit in self._all_units():
			for child in list(getattr(unit, "subordinate_units_ids", None) or []):
				links.append([child, unit.id])
		return links

	def _relink(self, units, links, top=None):
		"""Put the units back under their old parents where those are with them; the rest
		answer to top."""
		ids = {u.id for u in units}
		for unit in units:      # units that stay loyal no longer answer to a coup unit
			unit.subordinate_units_ids = [c for c in getattr(unit, "subordinate_units_ids", []) if c in ids]
		placed = set()
		for child, parent in links or []:
			if child in ids and parent in ids:
				unit = self._find_unit_by_id(parent)
				if unit is not None and child not in unit.subordinate_units_ids:
					unit.subordinate_units_ids.append(child)
				placed.add(child)
		if top is not None:
			for unit in units:
				if unit.id not in placed and unit.id != top.id and unit.id not in top.subordinate_units_ids:
					top.subordinate_units_ids.append(unit.id)

	def _units_home(self, tag, rebel):
		"""The coup's units go back to the nation, under their old parents."""
		units = [u for u in self._all_units() if u.nation == rebel]
		for unit in units:
			self.transfer_unit(unit, tag)
		self._restore_links(tag, units)

	def _restore_links(self, tag, units):
		state = self.coup_state() or {}
		everyone = list(self._all_units())
		links = state.get("parents") or []
		parent_ids = {}
		for child, parent in links:
			parent_ids.setdefault(child, parent)
		moved = {u.id for u in units}
		for unit in units:
			parent = self._find_unit_by_id(parent_ids.get(unit.id)) if unit.id in parent_ids else None
			if parent is None:
				parent = self.main_hq_for(tag)
			if parent is not None and parent.id != unit.id and unit.id not in parent.subordinate_units_ids:
				parent.subordinate_units_ids.append(unit.id)
		# Units that answered to a coup unit before the coup stay with it (restored above).
		for child, parent in links:
			if parent in moved and child not in moved:
				unit = self._find_unit_by_id(parent)
				if unit is not None and child not in unit.subordinate_units_ids \
						and any(u.id == child for u in everyone):
					unit.subordinate_units_ids.append(child)

	def _restore_coup_hq(self):
		state = self.coup_state() or {}
		unit = self._find_unit_by_id(state.get("hq")) if state.get("hq") else None
		if unit is not None and state.get("hq_name"):
			unit.name = state["hq_name"]

	def _coup_to_revolt(self, points):
		state = self.coup_state()
		state["phase"] = "revolt"
		war = self._coup_war()
		if war is not None:
			war.name = f"Revolt of {self.current_year}"
		self._ships_to_sea(state["rebel"])
		capital = self.capital_id(state["nation"])
		if capital is not None:
			ours, loyal = self._men_in_capital(state["nation"], state["rebel"], capital)
			if ours and not loyal:
				self.game_map.set_province_controller(capital, state["rebel"])
		parts = (f"army {points['army']:.0f}, " + (f"navy {points['navy']:.0f}, " if points["coastal"] else "")
				 + f"capital {points['capital']:.0f}, ")
		text = (f"The coup has failed to win in a day ({points['total']:.0f} of {COUP_WIN} coup points: "
				f"{parts}places {points['sites']:.0f}): it is a revolt now.")
		self.politics.add_log(state["nation"], text)
		self._tell_player(text)

	def _end_plot(self, how):
		state = self.coup_state()
		if state:
			history = self.__dict__.setdefault("coup_history", [])
			history.append([f"{self.current_day}/{self.current_month}/{self.current_year}", state["nation"],
							state["goal"], how, len(state["members"])])
		self.coup = None

	def coup_ended(self, war, won):
		"""Diplomacy: a coup's civil war has ended (won: the coup took power)."""
		state = self.coup_state()
		if not state or state.get("war") != war.id:
			return
		if not won:
			player = self.people_manager.get_player()
			if player is not None:
				player.influence = max(0, player.influence - 20)
		self._restore_coup_hq()
		if won:
			units = [self._find_unit_by_id(uid) for uid in state.get("units", [])]
			self._restore_links(state["nation"], [u for u in units if u is not None and u.nation == state["nation"]])
		self._end_plot("won" if won else "lost")

	# --- Taking power ---------------------------------------------------------------------

	def coup_takes_power(self, tag, goal, member_ids, promises=None, objectives=None):
		"""The coup holds the capital: the government falls. Returns the text."""
		if objectives is None:
			objectives = (self.coup_state() or {}).get("objectives", [])
		politics_manager = self.politics
		state = politics_manager.nation_politics(tag)
		player = self.people_manager.get_player()
		promises = promises or {}
		members = [self.people_manager.get_person(pid) for pid in member_ids]
		members = [p for p in members if p is not None and p.alive]
		old_head = self.people_manager.get_person(state.head_of_state)
		if old_head is not None and old_head.Personality != 0:
			old_head.influence = max(0, old_head.influence - 40)
			if player is not None:
				politics_manager.add_opinion_modifier(old_head, player.id, "Overthrew my government", -50, months=120)
		state.ruling_party = player.party
		state.coalition = []
		senior = sorted(members, key=lambda p: (-(p.rank or 0), -p.influence, p.id))
		if goal == "long":
			leader = senior[0] if senior else self._faction_head(player)
			state.junta = {"leader": leader.id if leader else 0, "members": [p.id for p in members],
						   "since": [self.current_year, self.current_month], "support": JUNTA_SUPPORT,
						   "by_player": True, "used": {}}
			state.interim = None
			state.general_election = None
			state.campaigners = []
			state.balance = -90.0
			state.tension = min(100.0, state.tension + 25)
		else:
			leader = self._faction_head(player, exclude=old_head) or (senior[0] if senior else None)
			state.junta = None
			state.general_election = _date_after(self.current_year, self.current_month, SHORT_ELECTION_MONTHS)
			state.interim = {"leader": leader.id if leader else 0, "members": [p.id for p in members],
							 "since": [self.current_year, self.current_month], "support": JUNTA_SUPPORT,
							 "by_player": True, "used": {}}
			state.balance = -50.0
			state.tension = min(100.0, state.tension + 15)
		if leader is not None:
			state.head_of_state = leader.id
		if hasattr(politics_manager, "new_government"):
			politics_manager.new_government(tag)
		war_minister = politics_manager.best_minister(tag, "war", faction=player.faction)
		if war_minister is not None:
			politics_manager.appoint_minister(tag, "war", war_minister, "the coup")
		if goal == "long":
			keys = [k for k in ("interior", "economy", "foreign", "navy") if k in state.ministries]
			for person in members:
				if promises.get(str(person.id)) == "ministry" and keys:
					politics_manager.appoint_minister(tag, keys.pop(0), person, "a promise of the coup")
		for person in members:
			if promises.get(str(person.id)) == "promotion":
				ranks.set_rank(person, min(len(ranks.RANKS) - 1, (person.rank or 0) + 1))
			politics_manager.add_opinion_modifier(person, player.id, "Led the coup with me", 15, months=36)
		player.influence = min(100, player.influence + 10)
		who = self._person_name(leader) if leader is not None else "nobody"
		if goal == "long":
			text = f"The government falls. A junta under {who} takes power; there will be no elections."
		else:
			when = state.general_election
			text = (f"The government falls. {who} is interim president until the elections of "
					f"{when[1]}/{when[0]}.")
		done = self._carry_out_objectives(tag, objectives, old_head, leader, player)
		if done:
			text += " " + " ".join(done)
		return text

	def _carry_out_objectives(self, tag, objectives, old_head, leader, player):
		"""What the coup promised. Returns the sentences that say what was done."""
		politics_manager = self.politics
		state = politics_manager.nation_politics(tag)
		done = []
		if "close_congress" in objectives:
			state.balance = max(-100.0, state.balance - 30)
			state.tension = min(100.0, state.tension + 10)
			done.append("The congress is closed.")
		if "army_budget" in objectives:
			economy = getattr(self, "economy", None)
			if economy is not None:
				root = self._get_root_nation_tag(tag)
				budget = economy.budget.setdefault(root, {})
				budget["army_pledge"] = round(float(budget.get("army_pledge", 0)) + 0.15, 2)
				share = float(economy.taxes(tag).get("army_share", 0))
				economy.set_rate(tag, "army_share", share + 0.15)
				done.append("The army's share of the revenue rises by 15 points.")
		prisons = getattr(self, "prisons", None)
		if "purge" in objectives and prisons is not None and old_head is not None:
			faction = politics_manager.faction(old_head.faction) if old_head.faction else None
			targets = [old_head]
			chief = self.people_manager.get_person(faction.leader_id) if faction is not None else None
			if chief is not None and chief is not old_head:
				targets.append(chief)
			arrested = []
			for person in targets:
				if (person.alive and person.Personality != 0 and person is not leader
						and getattr(person, "prisoner_of", None) is None
						and not (player is not None and person.faction == player.faction)):
					prisons.arrest(person, tag, "the coup's purge")
					arrested.append(self._person_name(person))
			if faction is not None:
				for person in self.people_manager.people_list[1:]:
					if person is not None and person.alive and person.faction == faction.id and person.Personality != 0:
						person.influence = max(0, person.influence - 15)
			if arrested:
				done.append(f"{', '.join(arrested)} {'is' if len(arrested) == 1 else 'are'} arrested.")
		if "amnesty" in objectives and prisons is not None:
			root = self._get_root_nation_tag(tag)
			freed = [p for p in prisons.held_by(tag)
					 if self._get_root_nation_tag(getattr(p, "captured_from", None) or p.nation) == root
					 and getattr(p, "arrest_reason", "") != "the coup's purge"]
			for person in freed:
				prisons._unhold(person)
				prisons._to_staff(person, tag)
				if player is not None:
					politics_manager.add_opinion_modifier(person, player.id, "Freed me", 20, months=36)
			state.tension = max(0.0, state.tension - 10)
			done.append(f"{len(freed)} political prisoner{'s' if len(freed) != 1 else ''} go free.")
		if "censor" in objectives:
			state.tension = max(0.0, state.tension - 10)
			done.append("The opposition papers are closed.")
		return done

	def _faction_head(self, player, exclude=None):
		faction = self.politics.faction(player.faction) if player is not None and player.faction else None
		person = self.people_manager.get_person(faction.leader_id) if faction is not None else None
		if person is None or not person.alive or person.Personality == 0 or person is exclude:
			return None
		return person

	# --- The government keeps its HQs staffed ------------------------------------------------

	def daily_staff_hqs(self):
		"""An HQ with no commander goes over to a coup whole, so the government (its war minister,
		else the HQ above) puts someone at its head every day it can. The player's own command,
		and the whole army while the player holds the War ministry, are the player's to staff."""
		players = self.player_command_ids()
		player_root = self._get_root_nation_tag(self.player_nation)
		war_is_players = self.holds_war_ministry()
		state = self.coup_state() or {}
		filled = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if getattr(unit, "type", None) != HQ_TYPE or self._naval_unit(unit) or unit.id in players:
				continue
			leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if leader is not None and leader.alive:
				continue
			root = self._get_root_nation_tag(unit.nation)
			if (war_is_players and root == player_root) or unit.nation == state.get("rebel"):
				continue
			politics = self.politics.politics_of(self.politics.country_of(unit.nation))
			chooser, above = None, False
			if politics is not None:
				chooser = self.people_manager.get_person((politics.ministries or {}).get("war") or 0)
			if chooser is None and hasattr(self, "state_governor"):
				chooser = self.state_governor(unit.nation)     # a state of fiefs: its president
			if chooser is None:
				parent = next((u for u in self._all_units() if unit.id in (getattr(u, "subordinate_units_ids", None) or [])), None)
				chooser = self.people_manager.get_person(getattr(parent, "leader_id", 0) or 0) if parent is not None else None
				above = True                                   # the HQ above's commander: below their rank
			pick = self.pick_person(chooser, self._hq_candidates(unit, chooser if above else None))
			if pick is None:
				continue
			with self._state_lock:
				self._detach_person(pick)
				unit.set_unit_leader(pick.id)
				unit.appointed_by = chooser.id if chooser is not None else 0
				pick.Unit = unit.id
				pick.give_job(1)
				self.update_leadership(unit)
			if chooser is not None:
				self.politics.add_opinion_modifier(pick, chooser.id, "Gave me a command", 5, months=12)
			self.politics.add_log(root, f"{self._person_name(pick)} takes command of {unit.name}, which had no commander.")
			filled.append(unit)
		return filled

	# --- Months: exposure and discovery -------------------------------------------------------

	def monthly_coup(self):
		state = self.coup_state()
		if not state or state["phase"] != "plotting":
			return
		for pid in list(state["members"]):
			person = self.people_manager.get_person(int(pid))
			if person is None or not person.alive or getattr(person, "prisoner_of", None) is not None:
				del state["members"][pid]
		if self.holds_war_ministry():
			self.politics.add_log(state["nation"], "With the War ministry ours the plot is shelved.")
			self._end_plot("shelved")
			return
		count = len(state["members"])
		state["exposure"] = max(0.0, min(100.0, state["exposure"] + EXPOSE_MONTHLY * count - EXPOSE_DECAY))
		rng = random.Random(f"coup-found-{self.current_year}-{self.current_month}")
		if state["exposure"] >= 100 or (count and rng.random() < state["exposure"] / 500.0):
			self._plot_discovered()

	def _plot_discovered(self):
		from events import Event, EventOption
		state = self.coup_state()
		state["phase"] = "discovered"
		text = (f"The government has wind of the plot ({len(state['members'])} conspirators). "
				f"Strike now, from wherever you stand, or give it up: the conspirators will be arrested and "
				f"you will lose influence and the president's trust.")
		self.events.offer(Event(f"coup_found_{self.tick_count}", "The plot is discovered", text, self.player_nation,
								options=[EventOption("Strike now", {"coup": "strike"}),
										 EventOption("Give it up", {"coup": "abandon"})]), self.player_nation)

	def coup_event_choice(self, choice):
		state = self.coup_state()
		if not state:
			return
		if choice == "wait":
			return
		if choice == "strike_early":
			if state.get("phase") == "plotting":
				self.fire_coup(force=True)
			return
		if choice == "strike":
			state["phase"] = "plotting"
			self.fire_coup(force=True)
			return
		player = self.people_manager.get_player()
		head = self._head_of_state()
		prisons = getattr(self, "prisons", None)
		for person in self.coup_members():
			if prisons is not None:
				prisons.arrest(person, state["nation"], "plotting a coup")
		if player is not None:
			player.influence = max(0, player.influence - 30)
			if head is not None:
				self.politics.add_opinion_modifier(head, player.id, "Plotted against me", -40, months=60)
		self.coup_cooldown = _date_after(self.current_year, self.current_month, COOLDOWN_MONTHS)
		self.coup_cooldown_why = "The plot was broken up"
		self.politics.add_log(state["nation"], "A plot against the government is broken up; its officers are arrested.")
		self._end_plot("abandoned")
