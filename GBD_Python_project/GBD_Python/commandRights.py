"""Who commands what (mixed into simulation.Simulation).

With the War ministry (their faction holds it) the player commands the whole army: they give
orders, appoint and relieve commanders, move units around the order of battle and create new
HQs.

Without it the player commands only what is under the HQ they lead (their "command"): their HQ
and the units under it, all the way down (militia only while they also hold the Interior). There
they give orders, appoint commanders to the units under them and move those units between the
HQs of their command; they can't relieve anyone, create HQs or touch the rest of the army. The
Main HQ answers to the ministry: a player left at its head without the ministry is moved by the
government to another HQ, and now and then the government moves them again, as the player
moves units: by the minister's opinion of them, to a bigger command, a smaller one, or with
their HQ put under another.
"""
import random

import ranks

NEW_HQ_MEN = 50                 # the staff and escort a new HQ takes from the province's recruits
NEW_HQ_AP = 1
POSTING_CHANCE = 0.08           # a month: the government reconsiders the player's command
LIKED, DISLIKED = 30, -20       # the minister's opinion of the player for a bigger or smaller command


class CommandRightsMixin:

	# --- What the player commands -----------------------------------------------------------

	def player_led_unit(self):
		"""The unit the player commands in person (of their nation), or None."""
		player = self.people_manager.get_player()
		if player is None:
			return None
		unit = self._find_unit_by_id(getattr(player, "Unit", 0)) if getattr(player, "Unit", 0) else None
		if (unit is not None and unit.leader_id == player.id
				and self._get_root_nation_tag(unit.nation) == self._get_root_nation_tag(self.player_nation)):
			return unit          # a commission in a sibling nation's army counts (statePolitics)
		return None

	def player_command_ids(self):
		"""Ids of the units the player commands through their posting: the HQ they lead and
		everything under it. Empty while they lead the Main HQ (it answers to the ministry)."""
		led = self.player_led_unit()
		if led is None:
			return set()
		main = self.main_hq_for(led.nation)
		if main is not None and main.id == led.id:
			return set()
		return {led.id} | set(self._oob_descendant_ids(led))

	def under_player_command(self, unit):
		if unit is None or getattr(unit, "id", None) not in self.player_command_ids():
			return False
		key = self.ministry_of_unit(unit)
		return key == "war" or self.player_holds_ministry(key)

	def holds_war_ministry(self):
		return self.player_holds_ministry("war")

	def command_refusal(self, unit, action, parent=None):
		"""Why the player can't do this to the unit ('' if they can). Actions: order, appoint,
		relieve, reorganize (put it under parent; None: answer to nobody), create_hq."""
		if unit is None:
			return "No such unit."
		if self.fief_of_unit(unit) is not None and self.fief_commands(unit):
			if action in ("order", "appoint"):
				return ""
			return "Your fief's militia answers to you, but only the state government can do that."
		if unit.nation != self.player_nation and not (
				self._get_root_nation_tag(unit.nation) == self._get_root_nation_tag(self.player_nation)
				and self.under_player_command(unit)):
			return "Not our unit."
		key = self.ministry_of_unit(unit)
		if self.player_holds_ministry(key):
			return ""
		ministry = self.ministry_refusal(key)
		mine = self.under_player_command(unit)
		led = self.player_led_unit()
		if action == "order":
			return "" if mine else f"Not under your command. {ministry}"
		if action == "appoint":
			if mine and (led is None or unit.id != led.id):
				return ""
			return f"You can appoint commanders only under your own HQ. {ministry}"
		if action == "reorganize":
			if mine and parent is not None and self.under_player_command(parent) and (led is None or unit.id != led.id):
				return ""
			return f"You can move units only between the HQs of your own command. {ministry}"
		if action == "relieve":
			return f"Relieving a commander takes the War ministry. {ministry}"
		if action == "create_hq":
			return f"Creating an HQ takes the War ministry. {ministry}"
		return ministry

	# --- New HQs ----------------------------------------------------------------------------

	def create_hq(self, parent_id, by=None, name=None):
		"""A new HQ under a unit, in its province, with NEW_HQ_MEN men from the province's
		recruits (1 AP). Returns (ok, text, hq)."""
		parent = self._find_unit_by_id(parent_id)
		if parent is None:
			return False, "No such unit.", None
		if by is not None and getattr(by, "Personality", None) == 0:
			refusal = self.command_refusal(parent, "create_hq")
			if refusal:
				return False, refusal, None
			if getattr(by, "action_points", 0) < NEW_HQ_AP:
				return False, f"Creating an HQ takes {NEW_HQ_AP} AP.", None
		if getattr(parent, "type", None) != 5:
			return False, "A new HQ goes under another HQ.", None
		province = self.game_map.get_province_object_by_id(parent.location)
		recruits = int(getattr(province, "province_recruits", 0) or 0) if province is not None else 0
		if recruits < NEW_HQ_MEN:
			return False, f"{getattr(province, 'name', 'The province')} has too few recruits for an HQ ({NEW_HQ_MEN} needed).", None
		with self._state_lock:
			province.province_recruits = recruits - NEW_HQ_MEN
			hq = self._form_hq(parent, name or self._new_hq_name(parent.nation))
			if by is not None and getattr(by, "Personality", None) == 0:
				by.action_points -= NEW_HQ_AP
		return True, f"{hq.name} formed under {parent.name}: appoint a commander and put units under it.", hq

	def _form_hq(self, parent, name):
		"""An HQ of NEW_HQ_MEN men under parent, in its province, with no commander."""
		from units import create_unit
		province = self.game_map.get_province_object_by_id(parent.location)
		hq = create_unit(self.armies, name=name, nation=parent.nation, location=parent.location,
						 home=parent.location, army=parent.army, soldiers=NEW_HQ_MEN, type_of_unit=5,
						 leader_id=0, reserve=0, logistics=40, suply=50, status=1)
		if province is not None:
			province.units_in_here.append(hq.id)
			province.units_from_here.append(hq.id)
		# Listed before the parent's other HQs whose units answer to another ministry (Home Army, navy).
		apart = [i for i, uid in enumerate(parent.subordinate_units_ids)
				 if (u := self._find_unit_by_id(uid)) is not None and getattr(u, "type", None) == 5
				 and (self.ministry_of_unit(u) != "war" or self._naval_unit(u))]
		parent.subordinate_units_ids.insert(apart[0] if apart else len(parent.subordinate_units_ids), hq.id)
		hq.calculate_logistics_value()
		hq.calculate_logistic_consumption()
		return hq

	def _new_hq_name(self, nation, kind="Brigade"):
		names = {u.name for u in self._all_units() if u.nation == nation}
		number = 1
		while f"{_ordinal(number)} {kind} HQ" in names:
			number += 1
		return f"{_ordinal(number)} {kind} HQ"

	def _form_field_command(self, nation, opinion, rng):
		"""No HQ to send the player to: the ministry forms a division under the Main HQ and gives
		it a share of the Main HQ's own regiments (half the men if the minister likes the player,
		a quarter if not, else a third)."""
		main = self.main_hq_for(nation)
		if main is None:
			return None
		led = self.player_led_unit()
		units = [self._find_unit_by_id(i) for i in main.subordinate_units_ids]
		units = [u for u in units if u is not None and getattr(u, "type", None) in (1, 2, 3)
				 and self.ministry_of_unit(u) == "war" and not self._naval_unit(u)
				 and (led is None or u.id != led.id)]
		if not units:
			return None
		total = sum(self.command_men(u) for u in units)
		if opinion >= LIKED:
			share, units = 0.5, sorted(units, key=lambda u: (-self.command_men(u), str(u.id)))
		elif opinion <= DISLIKED:
			share, units = 0.25, sorted(units, key=lambda u: (self.command_men(u), str(u.id)))
		else:
			share = 1 / 3
			units = sorted(units, key=lambda u: str(u.id))
			rng.shuffle(units)
		hq = self._form_hq(main, self._new_hq_name(nation, "Division"))
		men = 0
		for unit in units:
			if men and men + self.command_men(unit) > share * total:
				continue
			self.attach_unit(unit.id, hq.id)
			men += self.command_men(unit)
		return hq

	# --- The government moves the player ----------------------------------------------------

	def _posting_rng(self, what):
		"""Seeded by the date and the player, so not every game reposts on the same day."""
		player = self.people_manager.get_player()
		who = f"{getattr(player, 'id', 0)}-{getattr(player, 'name', '')}-{getattr(player, 'familyName', '')}-{self.player_nation}"
		return random.Random(f"posting-{what}-{who}-{self.current_year}-{self.current_month}-{self.current_day}")

	def daily_player_posting(self):
		"""The Main HQ answers to the War ministry: a player at its head without the ministry
		is given another HQ (by the minister's opinion of them)."""
		led = self.player_led_unit()
		if led is None or self.holds_war_ministry() or self.feudal_player():
			return None
		main = self.main_hq_for(led.nation)
		if main is None or main.id != led.id:
			return None
		return self._repost_player("lost the ministry", self._posting_rng("main"))

	def monthly_player_posting(self):
		"""Now and then the government moves the player: a bigger command if the minister likes
		them, a smaller one if not, or their HQ under another HQ."""
		if self.holds_war_ministry() or self.feudal_player():
			return None            # a family's commands come from the commissions it seeks (statePolitics)
		rng = self._posting_rng("month")
		if rng.random() >= POSTING_CHANCE:
			return None
		led = self.player_led_unit()
		if led is None:
			return self._repost_player("a new posting", rng)
		opinion = self._minister_opinion_of_player()
		if DISLIKED < opinion < LIKED and rng.random() < 0.5:
			return self._reattach_player_hq(led, rng)
		return self._repost_player("a new posting", rng)

	def _minister_opinion_of_player(self):
		politics = getattr(self, "politics", None)
		player = self.people_manager.get_player()
		minister = politics.minister(self._get_root_nation_tag(self.player_nation), "war") \
			if politics is not None and hasattr(politics, "minister") else None
		if minister is None or player is None:
			return 0
		return politics.opinion(minister, player)

	def _other_hqs(self, nation, exclude=()):
		main = self.main_hq_for(nation)
		return [u for u in sorted(self._all_units(), key=lambda u: str(u.id))
				if u.nation == nation and getattr(u, "type", None) == 5 and u.id not in exclude
				and (main is None or u.id != main.id) and self.ministry_of_unit(u) == "war"
				and not self._naval_unit(u)]

	def _repost_player(self, why, rng, demote=False, bigger=False):
		"""Give the player another HQ: the biggest if the minister likes them, the smallest if not,
		else one at random. Its commander goes to the staff; the Main HQ (if the player left it)
		gets the minister's pick."""
		player = self.people_manager.get_player()
		led = self.player_led_unit()
		nation = self.player_nation
		hqs = self._other_hqs(nation, exclude={led.id} if led is not None else ())
		if player is None:
			return None
		opinion = self._minister_opinion_of_player()
		if not hqs:
			formed = self._form_field_command(nation, opinion, rng)
			if formed is None:
				return None
			hqs = [formed]
		if demote:
			target = min(hqs, key=lambda u: (self.command_men(u), str(u.id)))
			mood = "a backwater command"
		elif bigger or opinion >= LIKED:
			target = max(hqs, key=lambda u: (self.command_men(u), str(u.id)))
			mood = "a bigger command"
		elif opinion <= DISLIKED:
			target = min(hqs, key=lambda u: (self.command_men(u), str(u.id)))
			mood = "a backwater command"
		else:
			target = hqs[rng.randrange(len(hqs))]
			mood = "a new command"
		with self._state_lock:
			main = self.main_hq_for(nation)
			if led is not None:
				led.set_unit_leader(0)
				player.Unit = 0
				if main is not None and led.id == main.id:
					self._fill_main_hq(main)
			current = self.people_manager.get_person(getattr(target, "leader_id", 0) or 0)
			if current is not None:
				self._relieved_to_staff(target, current)
			self._detach_person(player)
			target.set_unit_leader(player.id)
			player.Unit = target.id
			player.give_job(1)
			self.update_leadership(target)
			if led is not None:
				self.update_leadership(led)
		text = f"The War ministry gives you {mood}: {target.name} ({self.command_men(target):,} men)."
		self._tell_player(text)
		return target

	def _fill_main_hq(self, main):
		"""The minister's pick for the Main HQ: from its staff and the free officers."""
		politics = getattr(self, "politics", None)
		minister = politics.minister(self._get_root_nation_tag(main.nation), "war") if politics is not None else None
		candidates = [p for p in self.commander_candidates(main) if self.can_command(p, main)[0]]
		if not candidates:
			candidates = [p for p in self.commander_candidates(main)]
		pick = self.pick_person(minister, candidates)
		if pick is None:
			return
		self._detach_person(pick)
		needed = self.required_rank(main)
		if (pick.rank or 0) < needed:
			ranks.set_rank(pick, needed)
		main.set_unit_leader(pick.id)
		pick.Unit = main.id
		pick.give_job(1)
		self.update_leadership(main)

	def _reattach_player_hq(self, led, rng):
		"""The player's HQ is put under another HQ (not one of its own)."""
		mine = {led.id} | set(self._oob_descendant_ids(led))
		parent = self.oob_parent(led.id)
		options = [u for u in self._other_hqs(led.nation, exclude=mine) if parent is None or u.id != parent.id]
		main = self.main_hq_for(led.nation)
		if main is not None and (parent is None or parent.id != main.id):
			options.append(main)
		if not options:
			return None
		target = options[rng.randrange(len(options))]
		ok, _ = self.attach_unit(led.id, target.id)
		if ok:
			self._tell_player(f"The War ministry puts {led.name} under {target.name}.")
			return target
		return None

	def _tell_player(self, text):
		politics = getattr(self, "politics", None)
		if politics is not None and hasattr(politics, "add_log"):
			politics.add_log(self._get_root_nation_tag(self.player_nation), text)
		self.__dict__.setdefault("player_messages", []).append(text)      # shown by game.py


def _ordinal(n):
	suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
	return f"{n}{suffix}"
