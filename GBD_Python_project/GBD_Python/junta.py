"""The government a coup puts in power (junta.py, mixed into Simulation): the Junta window's
decisions and the officers' support.

A long coup rules as a junta (politics.junta), a short one as an interim government until the
general election (politics.interim). Either keeps the officers' support (0-100, starting at
60): it drifts each month toward 50 plus a quarter of what the coup's officers think of the head
of state, less a quarter of the tension, and +10 while the army keeps its pledged money. Low
support breeds the officers' own plots (aiCoups.py): under 35 it adds to their pressure.

Decisions (Junta window, J), each with a cost in AP and IP and a wait before it can be taken
again (DECISIONS):
- Reward the officers: the coup's officers think better of the player and the head, support +12.
- Martial law: tension -20, support -5, the bar -10.
- Purge the disloyal: arrests up to 3 army commanders under 35 loyalty, and every officer in a
  plot the government knows of; tension +5, support +5.
- Raise the army's pay: the army's share +10 points (kept by the budget), support +10, tension +5.
- Reopen the congress (the bar at -70 or lower): the bar to -40, tension -15, support -10.
- Promise elections (a junta): it becomes an interim government with a general election in 6
  months; tension -25, support -15.
- Postpone the elections (interim): 6 months later; tension +10, support +5.
- Proclaim a junta (interim): no elections; the bar to -90, tension +20, support +5.

Only the player's own coup government (by_player) has the window; an AI junta (aiCoups.py) rules
by itself.
"""


DRIFT = 3                    # support moves this much a month toward its target
PLEDGE_SUPPORT = 10
LOW_SUPPORT = 35             # under it the officers start to plot (aiCoups.py)
PURGE_LOYALTY = 35
PURGE_MAX = 3
ELECTION_MONTHS = 6

# key: (label, AP, IP, months to wait, kinds it is for, description)
DECISIONS = {
	"reward": ("Reward the officers", 1, 25, 6, ("junta", "interim"),
			   "Honours and estates for the coup's officers: they think better of you and the head of state; support +12."),
	"martial_law": ("Martial law", 1, 20, 6, ("junta", "interim"),
					"Troops in the streets, meetings banned: tension -20, support -5, the bar -10."),
	"purge": ("Purge the disloyal", 1, 40, 12, ("junta", "interim"),
			  "Arrest up to 3 disloyal commanders (under 35 loyalty) and every known plotter: tension +5, support +5."),
	"pay": ("Raise the army's pay", 1, 30, 12, ("junta", "interim"),
			"The army's share of the revenue +10 points: support +10, tension +5."),
	"reopen_congress": ("Reopen the congress", 1, 30, 24, ("junta", "interim"),
						"The houses sit again (the bar to -40): tension -15, support -10."),
	"promise_elections": ("Promise elections", 1, 30, 12, ("junta",),
						  "A general election in 6 months: the junta becomes an interim government. Tension -25, support -15."),
	"postpone": ("Postpone the elections", 1, 20, 6, ("interim",),
				 "The election 6 months later: tension +10, support +5."),
	"proclaim_junta": ("Proclaim a junta", 1, 40, 12, ("interim",),
					   "No elections: the coup's officers rule. The bar to -90, tension +20, support +5."),
}
DECISION_ORDER = ("reward", "martial_law", "purge", "pay", "reopen_congress", "promise_elections", "postpone",
				  "proclaim_junta")


def _months_between(a, b):
	return (b[0] - a[0]) * 12 + (b[1] - a[1])


class JuntaMixin:

	# --- The regime -------------------------------------------------------------------------

	def coup_regime(self, tag=None):
		"""(kind, record) of the coup government ruling the nation: ("junta", politics.junta) or
		("interim", politics.interim); (None, None) if there is none."""
		tag = tag or self.politics.country_of(self.player_nation)
		state = self.politics.nation_politics(tag) if tag else None
		if state is None:
			return None, None
		if getattr(state, "junta", None):
			return "junta", state.junta
		if getattr(state, "interim", None) and getattr(state, "general_election", None):
			return "interim", state.interim
		return None, None

	def junta_refusal(self, tag=None):
		"""Why the player has no Junta window ('' if they have one)."""
		kind, regime = self.coup_regime(tag)
		if kind is None:
			return "No coup government rules: the Junta window opens after a successful coup."
		if not regime.get("by_player"):
			return "The junta is not yours: it was another plot that took power."
		player = self.people_manager.get_player()
		if player is None or not player.alive or getattr(player, "prisoner_of", None) is not None:
			return "You are in no position to decide."
		return ""

	def junta_members(self, tag=None):
		_, regime = self.coup_regime(tag)
		people = [self.people_manager.get_person(pid) for pid in (regime or {}).get("members", [])]
		return [p for p in people if p is not None and p.alive and getattr(p, "prisoner_of", None) is None]

	def junta_support(self, tag=None):
		_, regime = self.coup_regime(tag)
		return float((regime or {}).get("support", 0))

	def _support_target(self, tag, regime):
		state = self.politics.nation_politics(tag)
		head = self.people_manager.get_person(state.head_of_state)
		members = [p for p in (self.people_manager.get_person(i) for i in regime.get("members", []))
				   if p is not None and p.alive and p is not head]
		opinion = 0.0
		if head is not None and members:
			opinion = sum(self.politics.opinion(p, head) for p in members) / len(members)
		target = 50 + opinion / 4 - state.tension / 4
		economy = getattr(self, "economy", None)
		if economy is not None:
			budget = economy.budget.get(self._get_root_nation_tag(tag), {})
			if float(budget.get("army_pledge", 0) or 0) > 0:
				target += PLEDGE_SUPPORT
		return max(0.0, min(100.0, target))

	def monthly_junta(self):
		"""Support drifts toward its target in every nation a coup government rules."""
		for tag in sorted(self.politics.nations):
			kind, regime = self.coup_regime(tag)
			if kind is None:
				continue
			support = float(regime.get("support", 50))
			target = self._support_target(tag, regime)
			step = max(-DRIFT, min(DRIFT, target - support))
			regime["support"] = round(max(0.0, min(100.0, support + step)), 1)

	def _add_support(self, regime, value):
		regime["support"] = round(max(0.0, min(100.0, float(regime.get("support", 50)) + value)), 1)

	# --- Decisions --------------------------------------------------------------------------

	def junta_decisions(self, tag=None):
		"""[(key, label, ap, ip, available, why, description)] for the Junta window."""
		tag = tag or self.politics.country_of(self.player_nation)
		kind, regime = self.coup_regime(tag)
		out = []
		for key in DECISION_ORDER:
			label, ap, ip, _, kinds, text = DECISIONS[key]
			if kind not in kinds:
				continue
			why = self._decision_refusal(tag, key)
			out.append((key, label, ap, ip, not why, why, text))
		return out

	def _decision_refusal(self, tag, key):
		why = self.junta_refusal(tag)
		if why:
			return why
		kind, regime = self.coup_regime(tag)
		label, ap, ip, wait, kinds, _ = DECISIONS[key]
		if kind not in kinds:
			return f"Not for a{'n interim government' if kind == 'interim' else ' junta'}."
		used = (regime.get("used") or {}).get(key)
		if used:
			left = wait - _months_between(used, [self.current_year, self.current_month])
			if left > 0:
				return f"Again in {left} month{'s' if left != 1 else ''}."
		state = self.politics.nation_politics(tag)
		if key == "reopen_congress" and state.balance > -70:
			return "The congress already sits."
		player = self.people_manager.get_player()
		if player.action_points < ap:
			return f"Needs {ap} AP."
		if player.influence_points < ip:
			return f"Needs {ip} IP."
		return ""

	def take_junta_decision(self, key, tag=None):
		"""(ok, text)"""
		tag = tag or self.politics.country_of(self.player_nation)
		if key not in DECISIONS:
			return False, "No such decision."
		why = self._decision_refusal(tag, key)
		if why:
			return False, why
		label, ap, ip, _, _, _ = DECISIONS[key]
		player = self.people_manager.get_player()
		state = self.politics.nation_politics(tag)
		kind, regime = self.coup_regime(tag)
		with self._state_lock:
			player.action_points -= ap
			player.influence_points -= ip
			text = getattr(self, f"_decide_{key}")(tag, state, regime, player)
			_, regime = self.coup_regime(tag)            # promise/proclaim change the record
			if regime is not None:
				regime.setdefault("used", {})[key] = [self.current_year, self.current_month]
		self.politics.add_log(tag, f"{label}: {text}")
		return True, text

	def _decide_reward(self, tag, state, regime, player):
		head = self.people_manager.get_person(state.head_of_state)
		for person in self.junta_members(tag):
			self.politics.add_opinion_modifier(person, player.id, "Rewarded the coup's officers", 10, months=24)
			if head is not None and head is not person and head is not player:
				self.politics.add_opinion_modifier(person, head.id, "Rewarded the coup's officers", 10, months=24)
		self._add_support(regime, 12)
		return "The coup's officers are rewarded with honours and land."

	def _decide_martial_law(self, tag, state, regime, player):
		state.tension = max(0.0, state.tension - 20)
		state.balance = max(-100.0, state.balance - 10)
		self._add_support(regime, -5)
		return "Martial law is declared: troops patrol the streets."

	def _decide_purge(self, tag, state, regime, player):
		prisons = getattr(self, "prisons", None)
		members = {p.id for p in self.junta_members(tag)}
		head = state.head_of_state
		arrested = []
		known = set()
		plot = (getattr(self, "ai_plots", None) or {}).get(tag)
		if plot and plot.get("known"):
			known = {int(i) for i in plot.get("members", [])} | {int(plot.get("leader", 0))}
		commanders = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if self._get_root_nation_tag(unit.nation) != self._get_root_nation_tag(tag) or self._naval_unit(unit):
				continue
			person = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if person is None or not person.alive or person.Personality == 0 or person.id in members or person.id == head:
				continue
			commanders.append(person)
		disloyal = sorted((p for p in commanders if p.loyalty < PURGE_LOYALTY and p.id not in known),
						  key=lambda p: (p.loyalty, p.id))[:PURGE_MAX]
		plotters = [self.people_manager.get_person(i) for i in sorted(known)]
		for person in [p for p in plotters if p is not None and p.alive] + disloyal:
			if getattr(person, "prisoner_of", None) is not None or person in arrested:
				continue
			if prisons is not None:
				prisons.arrest(person, tag, "the junta's purge")
			arrested.append(person)
		if known:
			self._ai_plot_broken(tag, "purged")
		state.tension = min(100.0, state.tension + 5)
		self._add_support(regime, 5)
		if not arrested:
			return "The purge finds nobody to arrest."
		return "Arrested: " + ", ".join(self._person_name(p) for p in arrested) + "."

	def _decide_pay(self, tag, state, regime, player):
		economy = getattr(self, "economy", None)
		if economy is not None:
			budget = economy.budget.setdefault(self._get_root_nation_tag(tag), {})
			budget["army_pledge"] = round(float(budget.get("army_pledge", 0)) + 0.10, 2)
			economy.set_rate(tag, "army_share", float(economy.taxes(tag).get("army_share", 0)) + 0.10)
		state.tension = min(100.0, state.tension + 5)
		self._add_support(regime, 10)
		return "The army's share of the revenue rises by 10 points."

	def _decide_reopen_congress(self, tag, state, regime, player):
		state.balance = -40.0
		state.tension = max(0.0, state.tension - 15)
		self._add_support(regime, -10)
		return "The congress sits again."

	def _decide_promise_elections(self, tag, state, regime, player):
		from coups import _date_after
		state.general_election = _date_after(self.current_year, self.current_month, ELECTION_MONTHS)
		state.interim = dict(regime)
		state.junta = None
		state.tension = max(0.0, state.tension - 25)
		self._add_support(state.interim, -15)
		when = state.general_election
		return f"A general election is called for {when[1]}/{when[0]}."

	def _decide_postpone(self, tag, state, regime, player):
		from coups import _date_after
		state.general_election = _date_after(state.general_election[0], state.general_election[1], ELECTION_MONTHS)
		state.tension = min(100.0, state.tension + 10)
		self._add_support(regime, 5)
		when = state.general_election
		return f"The election is put off to {when[1]}/{when[0]}."

	def _decide_proclaim_junta(self, tag, state, regime, player):
		state.junta = dict(regime)
		state.interim = None
		state.general_election = None
		state.campaigners = []
		state.balance = -90.0
		state.tension = min(100.0, state.tension + 20)
		self._add_support(state.junta, 5)
		return "The officers proclaim a junta: there will be no elections."

	def junta_summary(self, tag=None):
		"""Lines for the Junta window and the console."""
		tag = tag or self.politics.country_of(self.player_nation)
		kind, regime = self.coup_regime(tag)
		if kind is None:
			return []
		state = self.politics.nation_politics(tag)
		head = self.people_manager.get_person(state.head_of_state)
		since = regime.get("since") or [self.current_year, self.current_month]
		months = _months_between(since, [self.current_year, self.current_month])
		lines = [("Government", "Military junta" if kind == "junta" else "Interim government"),
				 ("Head of state", self._person_name(head)),
				 ("In power since", f"{since[1]}/{since[0]} ({months} month{'s' if months != 1 else ''})"),
				 ("Officers' support", f"{regime.get('support', 0):.0f} (heading to {self._support_target(tag, regime):.0f})"),
				 ("Tension", f"{state.tension:.0f}"),
				 ("Executive-parliament bar", f"{state.balance:.0f}")]
		if kind == "interim":
			when = state.general_election
			lines.append(("General election", f"{when[1]}/{when[0]}"))
		plot = (getattr(self, "ai_plots", None) or {}).get(tag)
		if plot and plot.get("known"):
			leader = self.people_manager.get_person(int(plot.get("leader", 0)))
			others = len(plot.get("members", []))
			lines.append(("Known plot", self._person_name(leader) + (f" and {others} other{'s' if others != 1 else ''}"
																	  if others else "")))
		return lines


__all__ = ["JuntaMixin", "DECISIONS", "DECISION_ORDER", "LOW_SUPPORT"]
