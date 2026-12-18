"""The officers' own coups (aiCoups.py, mixed into Simulation), how the player defuses them, and
the government moving against the player's plot.

Plots (`ai_plots`, one per nation, monthly, each roll on its own seed):
- Pressure: the nation's tension, plus what a coup government's support lacks of 35 (junta.py).
  Over 45 a disloyal commander (under 40 loyalty: the least loyal, most influential and
  ambitious) may start a plot ((pressure - 45) / 150 a month, at most 40%).
- Each month the plot recruits up to two more commanders (by their disloyalty, their opinion of
  its leader and the pressure) and its exposure grows by 4 per plotter. At 25 it is known: the
  rumours reach the government.
- It strikes when its expected coup points (army: 45 x its share of the nation's land men, 60
  inland; the capital: 10 + 35 x its share of the men there, when it outnumbers the garrison)
  reach 50, or once its exposure passes 70. The units of its commanders go over, and every unit
  under them follows by its commander's chance (as a player's coup's, against the plot's
  leader). 55 points or more and the government falls: the leader heads a junta of the plotters'
  faction (the bar at -90, tension +25, a new cabinet), and a junta the player led falls with it.
  Short of it the coup fails: its officers are arrested and tension rises 10.
- An AI junta (not the player's) promises elections after 24 months once tension is under 30.

Defusing, while the player is in power (with the War ministry, or at the head of their own coup
government): when the plot becomes known an event offers
- Arrest them (1 AP, 20 IP): they may strike first (20% + 8% per plotter);
- Relieve the ringleader (1 AP): demoted and sent to the staff; they may strike early (35%),
  otherwise the next plotter leads, or the plot breaks up;
- Seek a compromise (30 IP): the government meets the officers' grievances (the army's share +5
  points) or the junta makes concessions (support +15); the plotters gain 10 loyalty and the
  plot may dissolve (by their leader's opinion);
- Ignore it.
Otherwise the government arrests the ringleader (50% a month once it is known), and they may
strike first. Relieving any plotter of a command, by anyone, may make the plot strike at once
(40%), with whatever it has.

The player's own plot (coups.py): the government suspects its conspirators by the plot's
exposure (exposure / 200 a month from 20) and relieves and demotes the most suspect one. Whenever
someone but the player takes a command from one of the player's conspirators, an event offers to
strike at once (from wherever the player stands) or wait.
"""

import random

import ranks

START_PRESSURE = 45
START_MAX = 0.4
PLOT_LOYALTY = 40
JOIN_LOYALTY = 55
RECRUITS_A_MONTH = 2
EXPOSE_PER_PLOTTER = 4
KNOWN_AT = 25
DESPERATE_AT = 70
STRIKE_AT = 50               # expected points to strike
GOV_ARREST = 0.5             # a month, once known, when the player isn't in power
ARREST_FIRST = 0.2           # + ARREST_FIRST_EACH a plotter: they strike before the guards come
ARREST_FIRST_EACH = 0.08
RELIEVE_FIRES = 0.35
REMOVED_FIRES = 0.4
EARLY_FACTOR = 0.85          # striking unready
ARREST_AP, ARREST_IP = 1, 20
RELIEVE_AP = 1
COMPROMISE_IP = 30
SUSPECT_FROM = 20            # the player's plot: exposure from which the government suspects
AI_JUNTA_ELECTIONS = 24      # months before an AI junta lets an election come (tension < 30)


def _cap(value, low, high):
	return max(low, min(high, value))


class AiCoupsMixin:

	def _plots(self):
		return self.__dict__.setdefault("ai_plots", {})

	def ai_plot(self, tag):
		return self._plots().get(tag)

	def _plot_people(self, plot):
		ids = [int(plot.get("leader", 0))] + [int(i) for i in plot.get("members", [])]
		people = [self.people_manager.get_person(i) for i in ids]
		return [p for p in people if p is not None and p.alive and getattr(p, "prisoner_of", None) is None]

	def player_in_power(self, tag):
		"""Does the player hold power in this country: the War ministry, or their own coup government?"""
		if self._get_root_nation_tag(self.player_nation) != self._get_root_nation_tag(tag):
			return False
		kind, regime = self.coup_regime(tag)
		if kind is not None and regime.get("by_player"):
			return True
		return self.holds_war_ministry()

	def _army_commanders(self, tag):
		"""(person, unit) for every army unit of the country led by someone (not the navy)."""
		root = self._get_root_nation_tag(tag)
		out = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if self._get_root_nation_tag(unit.nation) != root or self._naval_unit(unit):
				continue
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if person is not None and person.alive and getattr(person, "prisoner_of", None) is None:
				out.append((person, unit))
		return out

	def coup_pressure(self, tag):
		state = self.politics.nation_politics(tag)
		pressure = float(state.tension)
		kind, regime = self.coup_regime(tag)
		if kind is not None:
			from junta import LOW_SUPPORT
			pressure += max(0.0, LOW_SUPPORT - float(regime.get("support", 50)))
		return pressure

	# --- Monthly ----------------------------------------------------------------------------

	def monthly_ai_coups(self):
		for tag in sorted(self.politics.nations):
			state = self.politics.nation_politics(tag)
			nation = self.nation_manager.get_nation(tag)
			if state is None or nation is None or getattr(nation, "nation_type", "") == "rebel":
				continue
			if not (getattr(state, "junta", None) or self.politics.has_government(tag)):
				continue
			self._ai_junta_month(tag, state)
			if state.civil_war is not None:
				continue
			mine = self.coup_state() or {}
			if mine.get("phase") == "striking" and mine.get("nation") == tag:
				continue
			plot = self.ai_plot(tag)
			if plot is None:
				self._maybe_start_plot(tag)
			else:
				self._plot_month(tag, plot)
		self._suspect_players_plot()

	def _ai_junta_month(self, tag, state):
		from coups import _date_after
		junta = getattr(state, "junta", None)
		if not junta or junta.get("by_player"):
			return
		since = junta.get("since") or [self.current_year, self.current_month]
		months = (self.current_year - since[0]) * 12 + self.current_month - since[1]
		if months >= AI_JUNTA_ELECTIONS and state.tension < 30:
			state.general_election = _date_after(self.current_year, self.current_month, 6)
			state.interim = dict(junta)
			state.junta = None
			when = state.general_election
			self.politics.add_log(tag, f"The junta calls a general election for {when[1]}/{when[0]}.")

	def _plot_candidates(self, tag, plot=None):
		state = self.politics.nation_politics(tag)
		head = self.people_manager.get_person(state.head_of_state)
		mine = {p.id for p in self.coup_members()} if self.coup_state() else set()
		taken = {p.id for p in self._plot_people(plot)} if plot else set()
		out = []
		for person, unit in self._army_commanders(tag):
			if person.Personality == 0 or person.id in mine or person.id in taken or person is head:
				continue
			if not plot and head is not None and person.faction and person.faction == head.faction:
				continue
			out.append((person, unit))
		return out

	def _maybe_start_plot(self, tag):
		pressure = self.coup_pressure(tag)
		if pressure <= START_PRESSURE:
			return None
		rng = random.Random(f"aicoup-start-{tag}-{self.current_year}-{self.current_month}")
		if rng.random() >= _cap((pressure - START_PRESSURE) / 150.0, 0.0, START_MAX):
			return None
		pool = [(p, u) for p, u in self._plot_candidates(tag) if p.loyalty < PLOT_LOYALTY]
		if not pool:
			return None
		leader = max(pool, key=lambda pu: ((PLOT_LOYALTY - pu[0].loyalty) + pu[0].influence / 2
										   + (10 if pu[0].Personality in (1, 4) else 0), -pu[0].id))[0]
		plot = {"leader": leader.id, "members": [], "since": [self.current_year, self.current_month],
				"exposure": 0.0, "known": False, "warned": False}
		self._plots()[tag] = plot
		return plot

	def _plot_month(self, tag, plot):
		people = self._plot_people(plot)
		leader = self.people_manager.get_person(int(plot.get("leader", 0)))
		if leader is None or leader not in people:
			if not self._next_ringleader(tag, plot):
				return
			leader = self.people_manager.get_person(int(plot["leader"]))
		plot["members"] = [p.id for p in people if p is not leader]
		pressure = self.coup_pressure(tag)
		added = 0
		for person, _ in self._plot_candidates(tag, plot):
			if added >= RECRUITS_A_MONTH or person.loyalty >= JOIN_LOYALTY:
				continue
			chance = (0.10 + (50 - person.loyalty) / 200.0 + self.politics.opinion(person, leader) / 300.0
					  + (pressure - 50) / 300.0)
			rng = random.Random(f"aicoup-join-{tag}-{self.current_year}-{self.current_month}-{person.id}")
			if rng.random() < _cap(chance, 0.0, 0.6):
				plot["members"].append(person.id)
				added += 1
		plot["exposure"] = round(min(100.0, plot["exposure"] + EXPOSE_PER_PLOTTER * (1 + len(plot["members"]))), 1)
		if plot["exposure"] >= KNOWN_AT and not plot["known"]:
			plot["known"] = True
			self.politics.add_log(tag, f"Rumours of a plot among the officers, around {self._person_name(leader)}.")
		if self._expected_plot_points(tag, plot) >= STRIKE_AT and plot["members"] or plot["exposure"] >= DESPERATE_AT:
			self.ai_coup_strike(tag)
			return
		if not plot["known"]:
			return
		if self.player_in_power(tag):
			if not plot["warned"]:
				plot["warned"] = True
				self._offer_defuse(tag, plot)
			return
		rng = random.Random(f"aicoup-gov-{tag}-{self.current_year}-{self.current_month}")
		if rng.random() < GOV_ARREST:
			self._arrest_plot(tag, plot, rng)

	# --- Strength ---------------------------------------------------------------------------

	def _plot_follow_chance(self, commander, leader, head):
		if commander is None or not commander.alive:
			return 0.75
		if commander.Personality == 0:
			return 0.0                 # the player decides for themselves
		politics = self.politics
		value = 50 + (50 - commander.loyalty) * 0.6 + politics.opinion(commander, leader) * 0.4
		if head is not None:
			value -= politics.opinion(commander, head) * 0.3
			if commander.faction and commander.faction == head.faction:
				value -= 30
		value += 10 if commander.party == leader.party else -20
		value += {1: 5, 2: -10, 4: 10}.get(commander.Personality, 0)
		return _cap(value / 100.0, 0.05, 0.95)

	def _plot_forces(self, tag, plot, rng=None):
		"""Men going over: expected (rng None) or rolled. (coup men, all men, coup men in the
		capital, loyal men there, ids of the units that go)."""
		state = self.politics.nation_politics(tag)
		head = self.people_manager.get_person(state.head_of_state)
		leader = self.people_manager.get_person(int(plot.get("leader", 0)))
		plotters = {p.id for p in self._plot_people(plot)}
		root = self._get_root_nation_tag(tag)
		units = [u for u in self._all_units() if self._get_root_nation_tag(u.nation) == root
				 and not self._naval_unit(u) and getattr(u, "type", None) != 4]
		odds = {}
		for unit in sorted(units, key=lambda u: str(u.id)):
			if getattr(unit, "leader_id", 0) in plotters:
				odds[unit.id] = 1.0
		frontier = list(sorted(odds))
		while frontier:
			parent_id = frontier.pop(0)
			parent = self._find_unit_by_id(parent_id)
			for child in self.oob_children(parent):
				if child.id in odds or self._naval_unit(child):
					continue
				commander = self.people_manager.get_person(getattr(child, "leader_id", 0) or 0)
				chance = self._plot_follow_chance(commander, leader, head) if leader is not None else 0.0
				if rng is None:
					odds[child.id] = odds[parent_id] * chance
				elif rng.random() < chance:
					odds[child.id] = 1.0
				else:
					continue
				frontier.append(child.id)
		capital = self.capital_id(tag)
		total = sum(int(getattr(u, "soldiers", 0) or 0) for u in units)
		coup = sum(int(getattr(u, "soldiers", 0) or 0) * odds.get(u.id, 0.0) for u in units)
		in_cap = [u for u in units if u.location == capital]
		cap_coup = sum(int(getattr(u, "soldiers", 0) or 0) * odds.get(u.id, 0.0) for u in in_cap)
		cap_all = sum(int(getattr(u, "soldiers", 0) or 0) for u in in_cap)
		going = [uid for uid, p in odds.items() if p >= 1.0]
		return coup, total, cap_coup, cap_all - cap_coup, going

	def _plot_points(self, tag, forces):
		from coupStrike import ARMY_WEIGHT, INLAND_ARMY_WEIGHT, SITES_WEIGHT, CAPITAL_POINTS
		coup, total, cap_coup, cap_loyal, _ = forces
		weight = ARMY_WEIGHT if self.coastal_capital(tag) else INLAND_ARMY_WEIGHT
		points = weight * (coup / total if total else 0.0)
		if cap_coup > cap_loyal:
			points += CAPITAL_POINTS + SITES_WEIGHT * cap_coup / (cap_coup + cap_loyal)
		return round(points, 1)

	def _expected_plot_points(self, tag, plot):
		return self._plot_points(tag, self._plot_forces(tag, plot))

	# --- Striking ---------------------------------------------------------------------------

	def ai_coup_strike(self, tag, early=False):
		"""The officers' plot strikes. (won, text)"""
		from coupStrike import COUP_WIN
		plot = self.ai_plot(tag)
		if plot is None:
			return False, "No plot."
		rng = random.Random(f"aicoup-strike-{tag}-{self.tick_count}")
		forces = self._plot_forces(tag, plot, rng)
		points = self._plot_points(tag, forces) * (EARLY_FACTOR if early else 1.0)
		leader = self.people_manager.get_person(int(plot["leader"]))
		with self._state_lock:
			if points >= COUP_WIN:
				text = self._ai_coup_takes_power(tag, plot)
				won = True
			else:
				text = self._ai_coup_fails(tag, plot)
				won = False
		plot_points = f" ({points:.0f} coup points of {COUP_WIN})"
		self.politics.add_log(tag, text + plot_points)
		if self._get_root_nation_tag(self.player_nation) == self._get_root_nation_tag(tag):
			self._tell_player(f"Coup by {self._person_name(leader)}: {text}{plot_points}")
		return won, text

	def _ai_coup_takes_power(self, tag, plot):
		politics = self.politics
		state = politics.nation_politics(tag)
		people = self._plot_people(plot)
		leader = self.people_manager.get_person(int(plot["leader"]))
		old_head = self.people_manager.get_person(state.head_of_state)
		player = self.people_manager.get_player()
		kind, regime = self.coup_regime(tag)
		players_fell = kind is not None and regime.get("by_player")
		if old_head is not None and old_head.Personality != 0:
			old_head.influence = max(0, old_head.influence - 40)
			politics.add_opinion_modifier(old_head, leader.id, "Overthrew my government", -50, months=120)
		state.ruling_party = leader.party
		state.coalition = []
		state.head_of_state = leader.id
		state.junta = {"leader": leader.id, "members": [p.id for p in people if p is not leader],
					   "since": [self.current_year, self.current_month], "support": 60, "by_player": False, "used": {}}
		state.interim = None
		state.general_election = None
		state.campaigners = []
		state.balance = -90.0
		state.tension = min(100.0, state.tension + 25)
		if hasattr(politics, "new_government"):
			politics.new_government(tag)
		war_minister = politics.best_minister(tag, "war", faction=leader.faction) if leader.faction else None
		if war_minister is not None:
			politics.appoint_minister(tag, "war", war_minister, "the coup")
		del self._plots()[tag]
		mine = self.coup_state()
		if mine and mine.get("phase") == "plotting" and mine.get("nation") == tag:
			self._end_plot("shelved")
		if player is not None and self._get_root_nation_tag(player.nation) == self._get_root_nation_tag(tag):
			player.influence = max(0, player.influence - (25 if players_fell else 10))
		text = f"The government falls. {self._person_name(leader)} heads a military junta."
		if players_fell:
			text += " Your junta is overthrown."
		return text

	def _ai_coup_fails(self, tag, plot):
		state = self.politics.nation_politics(tag)
		prisons = getattr(self, "prisons", None)
		people = self._plot_people(plot)
		for person in people:
			if prisons is not None:
				prisons.arrest(person, tag, "a failed coup")
		state.tension = min(100.0, state.tension + 10)
		del self._plots()[tag]
		return f"The coup fails; {len(people)} officer{'s' if len(people) != 1 else ''} are arrested."

	def _tell_player(self, text):
		self.__dict__.setdefault("player_messages", []).append(text)

	# --- Breaking a plot --------------------------------------------------------------------

	def _ai_plot_broken(self, tag, why):
		if tag in self._plots():
			del self._plots()[tag]
			self.politics.add_log(tag, f"The officers' plot is broken up ({why}).")

	def _next_ringleader(self, tag, plot):
		people = [p for p in self._plot_people(plot) if p.id != int(plot.get("leader", 0))]
		if len(people) < 2:
			self._ai_plot_broken(tag, "its leader is gone")
			return False
		leader = max(people, key=lambda p: ((p.rank or 0), p.influence, -p.id))
		plot["leader"] = leader.id
		plot["members"] = [p.id for p in people if p is not leader]
		plot["exposure"] = round(plot["exposure"] / 2, 1)
		return True

	def _arrest_plot(self, tag, plot, rng):
		"""The government moves to arrest them: they may strike first."""
		count = len(self._plot_people(plot))
		if rng.random() < ARREST_FIRST + ARREST_FIRST_EACH * count:
			self.ai_coup_strike(tag, early=True)
			return "strike"
		prisons = getattr(self, "prisons", None)
		for person in self._plot_people(plot):
			if prisons is not None:
				prisons.arrest(person, tag, "plotting a coup")
		self._ai_plot_broken(tag, f"{count} officers arrested")
		return "arrested"

	def commander_removed(self, person, by=None):
		"""Someone lost a command (relieved, replaced): a plotter's plot may strike at once, and the
		player is asked whether to strike if it was one of their conspirators."""
		for tag in sorted(self._plots()):
			plot = self._plots()[tag]
			ids = {int(plot.get("leader", 0))} | {int(i) for i in plot.get("members", [])}
			if person.id not in ids:
				continue
			rng = random.Random(f"aicoup-removed-{tag}-{person.id}-{self.tick_count}")
			if rng.random() < REMOVED_FIRES:
				self.ai_coup_strike(tag, early=True)
			elif person.id == int(plot.get("leader", 0)):
				self._next_ringleader(tag, plot)
		state = self.coup_state()
		player = self.people_manager.get_player()
		if (state and state.get("phase") == "plotting" and str(person.id) in state.get("members", {})
				and (by is None or by is not player)):
			self._offer_early_strike(person)

	# --- Events -----------------------------------------------------------------------------

	def _offer_defuse(self, tag, plot):
		from events import Event, EventOption
		leader = self.people_manager.get_person(int(plot["leader"]))
		count = len(self._plot_people(plot))
		kind, regime = self.coup_regime(tag)
		compromise = ("Make concessions to the officers" if kind is not None and regime.get("by_player")
					  else "Ask the government for a compromise")
		text = (f"Officers around {self._person_name(leader)} are plotting a coup ({count} commanders, "
				f"{self._expected_plot_points(tag, plot):.0f} coup points expected). Arresting them or relieving "
				f"their leader may make them strike at once.")
		self.events.offer(Event(f"aicoup_{tag}_{self.tick_count}", "A plot among the officers", text, self.player_nation,
								options=[EventOption(f"Arrest them ({ARREST_AP} AP, {ARREST_IP} IP)", {"ai_coup": [tag, "arrest"]}),
										 EventOption(f"Relieve the ringleader ({RELIEVE_AP} AP)", {"ai_coup": [tag, "relieve"]}),
										 EventOption(f"{compromise} ({COMPROMISE_IP} IP)", {"ai_coup": [tag, "compromise"]}),
										 EventOption("Ignore it", {"ai_coup": [tag, "ignore"]})]), self.player_nation)

	def ai_coup_event_choice(self, tag, choice):
		"""(ok, text) for the player's answer to a known plot."""
		plot = self.ai_plot(tag)
		if plot is None:
			return False, "The plot is no more."
		player = self.people_manager.get_player()
		rng = random.Random(f"aicoup-defuse-{tag}-{choice}-{self.tick_count}")
		if choice == "arrest":
			if player.action_points < ARREST_AP or player.influence_points < ARREST_IP:
				return False, f"Needs {ARREST_AP} AP and {ARREST_IP} IP."
			player.action_points -= ARREST_AP
			player.influence_points -= ARREST_IP
			result = self._arrest_plot(tag, plot, rng)
			return True, "They struck first." if result == "strike" else "The plotters are arrested."
		if choice == "relieve":
			if player.action_points < RELIEVE_AP:
				return False, f"Needs {RELIEVE_AP} AP."
			player.action_points -= RELIEVE_AP
			leader = self.people_manager.get_person(int(plot["leader"]))
			if rng.random() < RELIEVE_FIRES:
				self.ai_coup_strike(tag, early=True)
				return True, f"{self._person_name(leader)} strikes before the order arrives."
			self._demote(leader, player)
			if self._next_ringleader(tag, plot):
				return True, f"{self._person_name(leader)} is relieved; the others carry on."
			return True, f"{self._person_name(leader)} is relieved; the plot falls apart."
		if choice == "compromise":
			if player.influence_points < COMPROMISE_IP:
				return False, f"Needs {COMPROMISE_IP} IP."
			player.influence_points -= COMPROMISE_IP
			return True, self._compromise(tag, plot, player, rng)
		return True, "The plot is left alone."

	def _demote(self, person, by=None):
		unit = self._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
		if unit is not None and getattr(unit, "leader_id", 0) == person.id:
			self._relieved_to_staff(unit, person)
		if person.rank:
			ranks.set_rank(person, person.rank - 1)
		if by is not None:
			self.politics.add_opinion_modifier(person, by.id, "Demoted me", -30, months=36)

	def _compromise(self, tag, plot, player, rng):
		state = self.politics.nation_politics(tag)
		kind, regime = self.coup_regime(tag)
		leader = self.people_manager.get_person(int(plot["leader"]))
		if kind is not None and regime.get("by_player"):
			self._add_support(regime, 15)
			judge = player
			done = "The junta makes concessions to the officers."
		else:
			economy = getattr(self, "economy", None)
			if economy is not None:
				economy.set_rate(tag, "army_share", float(economy.taxes(tag).get("army_share", 0)) + 0.05)
			judge = self.people_manager.get_person(state.head_of_state) or player
			done = "The government gives the army 5 more points of the revenue."
		for person in self._plot_people(plot):
			person.loyalty = min(100, person.loyalty + 10)
		chance = 0.5 + self.politics.opinion(leader, judge) / 200.0
		if rng.random() < _cap(chance, 0.1, 0.9):
			self._ai_plot_broken(tag, "a compromise")
			return done + " The plotters stand down."
		return done + " The plotters take it and keep plotting."

	def _offer_early_strike(self, person):
		from events import Event, EventOption
		text = (f"{self._person_name(person)}, one of your conspirators, has lost their command. "
				f"The government may be onto the plot. Strike now, from wherever you stand, or wait?")
		self.events.offer(Event(f"coup_early_{person.id}_{self.tick_count}", "A conspirator is relieved", text,
								self.player_nation,
								options=[EventOption("Strike now", {"coup": "strike_early"}),
										 EventOption("Wait", {"coup": "wait"})]), self.player_nation)

	def _suspect_players_plot(self):
		"""The government relieves and demotes the most suspect of the player's conspirators."""
		state = self.coup_state()
		if not state or state.get("phase") != "plotting" or state.get("exposure", 0) < SUSPECT_FROM:
			return None
		rng = random.Random(f"coup-suspect-{self.current_year}-{self.current_month}")
		if rng.random() >= state["exposure"] / 200.0:
			return None
		suspects = []
		for person in self.coup_members():
			unit = self._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
			if unit is not None and getattr(unit, "leader_id", 0) == person.id and not self._naval_unit(unit):
				suspects.append(person)
		if not suspects:
			return None
		person = min(suspects, key=lambda p: (p.loyalty, p.id))
		minister = self.people_manager.get_person(
			self.politics.nation_politics(state["nation"]).ministries.get("war", 0) or 0)
		self._demote(person, minister)
		self.politics.add_log(state["nation"], f"{self._person_name(person)} is relieved of command on suspicion.")
		self.commander_removed(person, by=minister)
		return person

	def ai_coups_summary(self):
		lines = []
		for tag in sorted(self._plots()):
			plot = self._plots()[tag]
			leader = self.people_manager.get_person(int(plot["leader"]))
			lines.append(f"{tag}: {self._person_name(leader)} + {len(plot['members'])}, exposure {plot['exposure']:.0f}"
						 f"{' (known)' if plot['known'] else ''}, expected points {self._expected_plot_points(tag, plot):.0f}")
		return lines
