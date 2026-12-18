"""War goals and the government's confidence in the player (mixed into simulation.Simulation).

While the player's country is at war, whoever governs it (the president; in a rising, its
leader) sets the player goals, up to one of each kind at a time:

- take: capture an enemy province (the enemy's capital when our forces are close to it, else the
  biggest enemy town nearest them) by a date;
- hold: keep one of ours the enemy threatens (the capital first) until a date;
- destroy: kill or capture so many enemy soldiers by a date.

A goal met raises the confidence, one failed lowers it; a new goal follows a few days after one
closes. The confidence (0 to 100, start 60) also follows the national morale day by day while at
war (above 60 it rises, below it falls), and the war's end moves it: won, lost, or a white peace.
At peace it drifts back toward 60. There is no government above a player who is the head of
state, plays Brazil (no federal politics yet) or plays a family of a state: they get no goals.

When the confidence runs out (0) the government acts against the player: while their faction
holds the War ministry the president gives it to another faction (the player then loses the Main
HQ, as anyone without the ministry does); otherwise the player is relieved of their command and
sent to the smallest command there is. A popup says so, and the government gives them a new start
(the confidence back to 25) and no second blow for 60 days. Under 15 a warning comes first.

A high confidence pays: every day of war it stands over 70 it adds (confidence - 70) / 30 to the
player's promotion points (a goal met adds 4 more while over 60), and at 30 points the government
promotes the player a rank (up to General); a player without the War ministry may then ask for a
bigger command. Each month the head of state and the war minister think better of the player
the higher it is ((confidence - 50) / 2.5: +20 at 100, -20 at 0).

State in `self.war_goals` (saved): goals, confidence, its recent changes, the wars scored.
"""

CONFIDENCE_START = 60.0
CONFIDENCE_PEACE = 60.0
PEACE_DRIFT = 0.05                 # a day back toward CONFIDENCE_PEACE at peace
MORALE_EVEN = 60.0                 # the morale a speech lifts to: above it the government is pleased
MORALE_RATE = 1 / 300              # a day per point of morale off 60 (100: +4 a month, 30: -3)
NEW_GOAL_DAYS = 5                  # after a goal closes, the next one of its kind
LOG_KEEP = 12
REWARDS = {                        # kind -> (met, failed)
	"take": (12, -10),
	"take_capital": (20, -10),
	"hold": (8, -14),
	"destroy": (10, -6),
}
WAR_WON, WAR_LOST, WAR_WHITE = 20, -25, -5
TAKE_DAYS, TAKE_DAYS_HOP, TAKE_DAYS_MAX = 20, 8, 60
CAPITAL_HOPS = 4                   # the enemy capital is the goal when our forces are this close
HOLD_DAYS, THREAT_HOPS = 30, 2
DESTROY_DAYS, DESTROY_SHARE, DESTROY_MIN = 45, 0.15, 200
KINDS = ("take", "hold", "destroy")
CONFIDENCE_WARNING = 15.0          # under it the player is warned (once until it climbs back)
CONFIDENCE_AFTER_SANCTION = 25.0   # where the confidence stands after the government acts
SANCTION_COOLDOWN_DAYS = 60
PROMOTION_FROM = 70.0              # confidence over it earns promotion points
PROMOTION_POINTS = 30.0            # points for a rank
GOAL_MET_POINTS = 4.0              # a goal met, while confidence is over GOAL_POINTS_FROM
GOAL_POINTS_FROM = 60.0
RELATIONS_EVEN = 50.0              # the superiors' opinion: (confidence - 50) / 2.5
RELATIONS_SCALE = 2.5
RELATIONS_REASON = "Confidence in your command"
KIND_WORDS = {"take": "Take", "hold": "Hold", "destroy": "Destroy"}


def _clip(value, low, high):
	return max(low, min(high, value))


import ranks
from events import Event, EventOption


class WarGoalsMixin:

	# --- State ------------------------------------------------------------------------------

	def war_goal_state(self):
		state = self.__dict__.get("war_goals")
		if state is None:
			state = self.war_goals = {"goals": [], "confidence": CONFIDENCE_START, "log": [],
									  "scored": sorted(w.id for w in getattr(self, "wars", []) if not w.active),
									  "next": {}, "seq": 0}
		return state

	def confidence(self):
		return float(self.war_goal_state()["confidence"])

	def _goal_day(self):
		return int(getattr(self, "tick_count", 0)) // 24

	def _goal_date_text(self, day=None):
		"""A day number as a date (the calendar's months have 30 days)."""
		today = self._goal_day()
		offset = 0 if day is None else int(day) - today
		d, m, y = int(self.current_day) - 1 + offset, int(self.current_month) - 1, int(self.current_year)
		m += d // 30
		d %= 30
		y += m // 12
		m %= 12
		months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
		return f"{d + 1} {months[m]} {y}"

	# --- Who sets the goals --------------------------------------------------------------

	def goal_war(self):
		"""The war the player's country fights that the goals are about (the oldest active one)."""
		root = self._get_root_nation_tag(self.player_nation)
		wars = [w for w in getattr(self, "wars", []) if w.active and w.sides_of(root) is not None]
		return min(wars, key=lambda w: w.id) if wars else None

	def goal_issuer(self, war=None):
		"""The person who sets the player's goals, or None if no one is above the player."""
		if hasattr(self, "feudal_player") and self.feudal_player():
			return None
		player = self.people_manager.get_player()
		root = self._get_root_nation_tag(self.player_nation)
		politics = getattr(self, "politics", None)
		issuer = None
		nation_politics = politics.politics_of(root) if politics is not None else None
		if nation_politics is not None:
			issuer = self.people_manager.get_person(int(getattr(nation_politics, "head_of_state", 0) or 0))
		elif war is not None and (getattr(war, "leaders", None) or {}).get(root):
			issuer = self.people_manager.get_person(int(war.leaders[root]))
		if issuer is None or not getattr(issuer, "alive", True) or (player is not None and issuer.id == player.id):
			return None
		return issuer

	def goal_issuer_title(self, issuer, war=None):
		root = self._get_root_nation_tag(self.player_nation)
		if war is not None and (getattr(war, "leaders", None) or {}).get(root) == issuer.id:
			return f"{self._person_name(issuer)}, leader of the rising"
		return f"President {self._person_name(issuer)}"

	# --- Confidence ---------------------------------------------------------------------

	def change_confidence(self, amount, reason):
		state = self.war_goal_state()
		before = state["confidence"]
		state["confidence"] = _clip(before + amount, 0.0, 100.0)
		if reason:
			state["log"].append((self._goal_date_text(), reason, round(state["confidence"] - before, 1)))
			del state["log"][:-LOG_KEEP]
		return state["confidence"] - before

	def confidence_trend(self):
		"""Points a month the confidence moves by on its own now (the morale, or the peace drift)."""
		war = self.goal_war()
		if war is None:
			gap = CONFIDENCE_PEACE - self.confidence()
			return 30 * (min(PEACE_DRIFT, abs(gap)) * (1 if gap > 0 else -1)) if gap else 0.0
		return 30 * (self._goal_morale() - MORALE_EVEN) * MORALE_RATE

	def _goal_morale(self):
		morale = getattr(self, "morale", None)
		return morale.national(self._get_root_nation_tag(self.player_nation)) if morale is not None else MORALE_EVEN

	# --- The daily tick -----------------------------------------------------------------

	def daily_war_goals(self):
		state = self.war_goal_state()
		self._score_ended_wars(state)
		war = self.goal_war()
		self._superiors_month(state, war)
		if war is None:
			state["goals"] = []
			gap = CONFIDENCE_PEACE - state["confidence"]
			if gap:
				state["confidence"] += _clip(gap, -PEACE_DRIFT, PEACE_DRIFT)
			return
		issuer = self.goal_issuer(war)
		if issuer is None:
			state["goals"] = []
			return
		state["confidence"] = _clip(state["confidence"] + (self._goal_morale() - MORALE_EVEN) * MORALE_RATE, 0.0, 100.0)
		state["goals"] = [g for g in state["goals"] if g.get("war") == war.id]
		for goal in state["goals"]:
			if goal["status"] == "open":
				self._check_goal(goal, war, issuer)
		today = self._goal_day()
		state["goals"] = [g for g in state["goals"]
						  if g["status"] == "open" or today - g.get("closed", today) < 30]
		self._confidence_consequences(state, war, issuer)
		self._promotion_points(state, war, issuer)
		for kind in KINDS:
			if any(g["kind"] == kind and g["status"] == "open" for g in state["goals"]):
				continue
			if today < int(state["next"].get(kind, 0)):
				continue
			goal = self._new_goal(kind, war)
			if goal is not None:
				state["seq"] += 1
				goal.update(id=state["seq"], war=war.id, kind=kind, status="open", set=today)
				state["goals"].append(goal)
				self._goal_note(f"{self.goal_issuer_title(issuer, war)} orders: {self.goal_text(goal)}.")

	# --- When the confidence runs out ----------------------------------------------------

	def _confidence_consequences(self, state, war, issuer):
		confidence = state["confidence"]
		if confidence >= CONFIDENCE_WARNING:
			state["warned"] = False
			return None
		if confidence > 0:
			if not state.get("warned"):
				state["warned"] = True
				self._goal_note(f"{self.goal_issuer_title(issuer, war)} is losing patience with you: "
								f"the government's confidence is down to {confidence:.0f}. At 0 it will act against you.")
			return None
		if self._goal_day() < int(state.get("sanction_after", 0)):
			return None
		return self.government_acts_against_player(war, issuer)

	def government_acts_against_player(self, war=None, issuer=None):
		"""The confidence is gone: take the War ministry from the player's faction, or else their
		command, putting them at the head of the smallest HQ. Returns what was done ('' if nothing)."""
		state = self.war_goal_state()
		war = war or self.goal_war()
		issuer = issuer or self.goal_issuer(war)
		if issuer is None:
			return ""
		who = self.goal_issuer_title(issuer, war)
		done = ""
		if self.holds_war_ministry() and self._take_war_ministry(issuer):
			done = "ministry"
			text = (f"{who} has lost all confidence in you and takes the War ministry from your faction. "
					f"You no longer command the whole army.")
			led = self.player_led_unit()
			main = self.main_hq_for(self.player_nation)
			if led is not None and main is not None and led.id == main.id:
				target = self._repost_player("lost confidence", self._posting_rng("confidence"), demote=True)
				if target is not None:
					text += f" The Main HQ goes to the minister's pick, and you are sent to {target.name}."
		else:
			led = self.player_led_unit()
			target = self._repost_player("lost confidence", self._posting_rng("confidence"), demote=True)
			if target is None or (led is not None and target.id == led.id):
				return ""
			done = "command"
			text = (f"{who} has lost all confidence in you: you are relieved"
					+ (f" of {led.name}" if led is not None else "")
					+ f" and sent to {target.name} ({self.command_men(target):,} men).")
		before = state["confidence"]
		state["confidence"] = CONFIDENCE_AFTER_SANCTION
		state["log"].append((self._goal_date_text(), "Acted against you" if done == "command" else "Took the War ministry",
							 round(state["confidence"] - before, 1)))
		del state["log"][:-LOG_KEEP]
		state["sanction_after"] = self._goal_day() + SANCTION_COOLDOWN_DAYS
		state["warned"] = False
		state.setdefault("sanctions", []).append((self._goal_date_text(), done))
		self._goal_note(text)
		events = getattr(self, "events", None)
		if events is not None and hasattr(events, "offer"):
			events.offer(Event(id=f"confidence_lost_{len(state['sanctions'])}", title="The government loses confidence",
							   text=text, nation=self.player_nation, options=[EventOption("Understood")]),
						 self.player_nation)
		return done

	def _take_war_ministry(self, issuer):
		"""The president gives the War ministry to the best minister of another faction."""
		politics = getattr(self, "politics", None)
		player = self.people_manager.get_player()
		root = self._get_root_nation_tag(self.player_nation)
		if politics is None or player is None or not hasattr(politics, "best_minister") or root not in politics.nations:
			return False
		mine = [p.id for p in politics._people() if player.faction and p.faction == player.faction]
		pick = politics.best_minister(root, "war", exclude=set(mine))
		if pick is None or not politics.appoint_minister(root, "war", pick, "the government lost confidence in the army's command"):
			return False
		if hasattr(politics, "add_opinion_modifier"):
			politics.add_opinion_modifier(player, issuer.id, "Took the War ministry from us", -15, months=24)
		return True

	# --- When the confidence is high ---------------------------------------------------

	def promotion_progress(self):
		"""(points, points needed), or None when there is no rank to win (General, or no army rank)."""
		player = self.people_manager.get_player()
		rank = getattr(player, "rank", None) if player is not None else None
		if rank is None or rank >= len(ranks.RANKS) - 1:
			return None
		return float(self.war_goal_state().get("promotion", 0.0)), PROMOTION_POINTS

	def _promotion_points(self, state, war, issuer):
		confidence = state["confidence"]
		if confidence > PROMOTION_FROM:
			state["promotion"] = float(state.get("promotion", 0.0)) + min(1.0, (confidence - PROMOTION_FROM) / 30)
		progress = self.promotion_progress()
		if progress is None or progress[0] < PROMOTION_POINTS:
			return None
		return self.promote_player(issuer, war)

	def promote_player(self, issuer, war=None):
		player = self.people_manager.get_player()
		state = self.war_goal_state()
		if player is None or getattr(player, "rank", None) is None or player.rank >= len(ranks.RANKS) - 1:
			return None
		ranks.set_rank(player, player.rank + 1)
		state["promotion"] = 0.0
		state.setdefault("promotions", []).append((self._goal_date_text(), player.rank))
		who = self.goal_issuer_title(issuer, war)
		text = (f"{who} is pleased with your conduct of the war and promotes you to "
				f"{ranks.rank_name(player.rank)}.")
		bigger = self._bigger_command_for_player()
		options = [EventOption("Understood")]
		if bigger is not None:
			text += f" You may ask for a bigger command: {bigger.name} ({self.command_men(bigger):,} men)."
			options = [EventOption("Ask for the bigger command", {"confidence": "bigger_command"}),
					   EventOption("Stay with your men")]
		self._goal_note(text)
		events = getattr(self, "events", None)
		if events is not None and hasattr(events, "offer"):
			events.offer(Event(id=f"confidence_promotion_{len(state['promotions'])}", title="Promoted",
							   text=text, nation=self.player_nation, options=options),
						 self.player_nation)
		return player.rank

	def _bigger_command_for_player(self):
		"""The biggest HQ (not the Main HQ) with more men than the player's, for a player who
		doesn't hold the War ministry (with it they post themselves)."""
		if self.holds_war_ministry() or (hasattr(self, "feudal_player") and self.feudal_player()):
			return None
		led = self.player_led_unit()
		mine = self.command_men(led) if led is not None else 0
		hqs = [u for u in self._other_hqs(self.player_nation, exclude={led.id} if led is not None else ())
			   if self.command_men(u) > mine]
		return max(hqs, key=lambda u: (self.command_men(u), str(u.id))) if hqs else None

	def confidence_event_choice(self, what):
		if what != "bigger_command":
			return None
		target = self._bigger_command_for_player()
		if target is None:
			self._goal_note("There is no bigger command to give you now.")
			return None
		return self._repost_player("a promotion", self._posting_rng("promotion"), bigger=True)

	def _superiors_month(self, state, war):
		"""Monthly, the head of state and the war minister think of the player by the confidence."""
		today = self._goal_day()
		if today < int(state.get("relations_day", 0)):
			return
		state["relations_day"] = today + 30
		player = self.people_manager.get_player()
		issuer = self.goal_issuer(war)
		politics = getattr(self, "politics", None)
		if player is None or issuer is None:
			return
		value = int(round((state["confidence"] - RELATIONS_EVEN) / RELATIONS_SCALE))
		superiors = [issuer]
		minister = politics.minister(self._get_root_nation_tag(self.player_nation), "war") \
			if politics is not None and hasattr(politics, "minister") else None
		if minister is not None and minister.id not in (issuer.id, player.id):
			superiors.append(minister)
		for person in superiors:
			mods = getattr(person, "opinion_modifiers", None)
			if mods is None:
				continue
			kept = [m for m in mods.get(player.id, []) if m[0] != RELATIONS_REASON]
			if value:
				kept.append([RELATIONS_REASON, value, 2])
			if kept:
				mods[player.id] = kept
			else:
				mods.pop(player.id, None)

	def _goal_note(self, text):
		self.__dict__.setdefault("player_messages", []).append(text)

	def _score_ended_wars(self, state):
		root = self._get_root_nation_tag(self.player_nation)
		for war in getattr(self, "wars", []):
			if war.active or war.id in state["scored"]:
				continue
			sides = war.sides_of(root)
			if sides is None:
				continue
			state["scored"].append(war.id)
			if self.goal_issuer(war) is None and not state["goals"]:
				continue
			winner = getattr(war, "winner", "") or ""
			if winner and winner in sides[0]:
				change, word = WAR_WON, "won"
			elif winner:
				change, word = WAR_LOST, "lost"
			else:
				change, word = WAR_WHITE, "ended without a victory"
			self.change_confidence(change, f"The {war.name} {word}")
			self._goal_note(f"The {war.name} {word}: the government's confidence in you {change:+d}.")

	# --- Goals ----------------------------------------------------------------------------

	def goal_text(self, goal):
		name = self.province_label(goal["province"]) if goal.get("province") is not None else ""
		by = self._goal_date_text(goal["due"])
		if goal["kind"] == "take":
			return f"take {name}{' (the enemy capital)' if goal.get('capital') else ''} by {by}"
		if goal["kind"] == "hold":
			return f"hold {name} until {by}"
		return f"kill or capture {goal['target']:,} enemy soldiers by {by}"

	def goal_progress(self, goal):
		"""A short line on where the goal stands."""
		war = next((w for w in getattr(self, "wars", []) if w.id == goal.get("war")), None)
		if goal["status"] != "open":
			return "met" if goal["status"] == "met" else "failed"
		if goal["kind"] == "destroy":
			return f"{self._enemy_losses(war) - goal['base']:,} of {goal['target']:,}"
		ours = self._goal_ours(war, goal["province"]) if war is not None else False
		if goal["kind"] == "take":
			return "taken: hold it" if ours else "in enemy hands"
		return "ours" if ours else "LOST: retake it"

	def _goal_sides(self, war):
		root = self._get_root_nation_tag(self.player_nation)
		ours, theirs = war.sides_of(root)
		r = self._get_root_nation_tag
		return {r(t) for t in ours}, {r(t) for t in theirs}

	def _goal_ours(self, war, pid):
		province = self.game_map.get_province_object_by_id(pid)
		ours, _ = self._goal_sides(war)
		return province is not None and self._get_root_nation_tag(getattr(province, "controller", None)) in ours

	def _enemy_losses(self, war):
		combat = getattr(self, "combat", None)
		if combat is None or war is None:
			return 0
		_, theirs = self._goal_sides(war)
		stats = combat.war_stats[war.id]
		r = self._get_root_nation_tag
		return sum(int(n) for key in ("killed", "captured") for tag, n in stats[key].items() if r(tag) in theirs)

	def _check_goal(self, goal, war, issuer):
		today = self._goal_day()
		met = None
		if goal["kind"] == "destroy":
			if self._enemy_losses(war) - goal["base"] >= goal["target"]:
				met = True
			elif today >= goal["due"]:
				met = False
		elif goal["kind"] == "take":
			if self._goal_ours(war, goal["province"]):
				met = True
			elif today >= goal["due"]:
				met = False
		elif today >= goal["due"]:
			met = self._goal_ours(war, goal["province"])
		if met is None:
			return
		goal["status"] = "met" if met else "failed"
		goal["closed"] = today
		key = "take_capital" if goal["kind"] == "take" and goal.get("capital") else goal["kind"]
		change = REWARDS[key][0 if met else 1]
		text = self.goal_text(goal)
		self.change_confidence(change, f"{'Met' if met else 'Failed'}: {text}")
		if met and self.confidence() > GOAL_POINTS_FROM:
			state = self.war_goal_state()
			state["promotion"] = float(state.get("promotion", 0.0)) + GOAL_MET_POINTS
		self.war_goal_state()["next"][goal["kind"]] = today + NEW_GOAL_DAYS
		who = self.goal_issuer_title(issuer, war)
		self._goal_note(f"{'Goal met' if met else 'Goal failed'}: {text}. {who}'s confidence in you {change:+d}.")

	# --- Choosing a goal ------------------------------------------------------------------

	def _goal_neighbours(self, pid):
		province = self.game_map.get_province_by_id(pid)
		if province is None:
			return []
		out = []
		for near in province.get("nearby_provinces", []):
			other = self.game_map.get_province_by_id(near)
			if other is not None and not self._is_water_province(other):
				out.append(near)
		return out

	def _goal_distances(self, starts, limit=12):
		seen = {s: 0 for s in starts}
		frontier = list(sorted(seen))
		while frontier:
			nxt = []
			for pid in frontier:
				if seen[pid] >= limit:
					continue
				for near in self._goal_neighbours(pid):
					if near not in seen:
						seen[near] = seen[pid] + 1
						nxt.append(near)
			frontier = sorted(nxt)
		return seen

	def _goal_forces(self, war):
		"""Where the player's men stand (else our side's), as province ids."""
		ours, _ = self._goal_sides(war)
		r = self._get_root_nation_tag
		navy = getattr(self, "navy", None)
		units = [u for u in self._all_units() if r(getattr(u, "nation", None)) in ours
				 and int(getattr(u, "soldiers", 0) or 0) > 0 and u.location is not None
				 and int(getattr(u, "status", 0) or 0) != 18
				 and not (navy is not None and navy.is_naval_unit(u))]
		mine = [u for u in units if self.player_commands(u)]
		return sorted({u.location for u in (mine or units)})

	def _goal_land(self, roots):
		r = self._get_root_nation_tag
		return [p for p in self.game_map.provinceObjects
				if not p.iswater and r(getattr(p, "controller", None)) in roots]

	def _new_goal(self, kind, war):
		today = self._goal_day()
		ours, theirs = self._goal_sides(war)
		taken = {g.get("province") for g in self.war_goal_state()["goals"] if g["status"] == "open"}
		if kind == "destroy":
			strength = sum(int(u.soldiers) for u in self._all_units()
						   if self._get_root_nation_tag(getattr(u, "nation", None)) in theirs
						   and int(getattr(u, "soldiers", 0) or 0) > 0)
			if strength <= 0:
				return None
			target = max(DESTROY_MIN, int(round(strength * DESTROY_SHARE / 50.0)) * 50)
			return {"target": target, "base": self._enemy_losses(war), "due": today + DESTROY_DAYS}
		forces = self._goal_forces(war)
		if not forces:
			return None
		dist = self._goal_distances(forces)
		if kind == "take":
			enemy = [p for p in self._goal_land(theirs) if p.province_id in dist and p.province_id not in taken]
			if not enemy:
				return None
			capitals = set()
			diplomacy = getattr(self, "diplomacy", None)
			for tag in sorted(theirs):
				capital = diplomacy.capital(tag) if diplomacy is not None else None
				if capital is not None:
					capitals.add(capital.province_id)
			near_capital = [p for p in enemy if p.province_id in capitals and dist[p.province_id] <= CAPITAL_HOPS]
			if near_capital:
				pick = near_capital[0]
			else:
				nearest = min(dist[p.province_id] for p in enemy)
				pick = max((p for p in enemy if dist[p.province_id] <= nearest + 1),
						   key=lambda p: (int(getattr(p, "population", 0) or 0), -p.province_id))
			hops = dist[pick.province_id]
			return {"province": pick.province_id, "capital": pick.province_id in capitals,
					"due": today + min(TAKE_DAYS_MAX, TAKE_DAYS + TAKE_DAYS_HOP * hops)}
		# hold: one of ours with the enemy close
		enemy_at = sorted({p.province_id for p in self._goal_land(theirs)} |
						  {u.location for u in self._all_units()
						   if self._get_root_nation_tag(getattr(u, "nation", None)) in theirs
						   and int(getattr(u, "soldiers", 0) or 0) > 0 and u.location is not None})
		if not enemy_at:
			return None
		threat = self._goal_distances(enemy_at, THREAT_HOPS)
		mine = [p for p in self._goal_land(ours) if p.province_id in threat and p.province_id not in taken
				and p.province_id not in enemy_at]
		if not mine:
			return None
		root = self._get_root_nation_tag(self.player_nation)
		diplomacy = getattr(self, "diplomacy", None)
		capital = diplomacy.capital(root) if diplomacy is not None else None
		capital_id = capital.province_id if capital is not None else None
		pick = max(mine, key=lambda p: (p.province_id == capital_id, int(getattr(p, "population", 0) or 0),
										-p.province_id))
		return {"province": pick.province_id, "capital": pick.province_id == capital_id, "due": today + HOLD_DAYS}

	# --- For the window and the console -----------------------------------------------------

	def war_goal_rows(self):
		"""(goal, its text, its progress) for the open goals and those closed this month."""
		state = self.war_goal_state()
		return [(g, self.goal_text(g), self.goal_progress(g)) for g in state["goals"]]
