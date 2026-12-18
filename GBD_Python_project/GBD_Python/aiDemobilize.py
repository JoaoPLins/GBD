"""After a war the AI stands its army down (mixed into simulation.Simulation).

When a war ends (diplomacy.make_peace calls `schedule_demobilization`), every country that
fought it is marked to demobilize DEMOBILIZE_AFTER_DAYS later, a few days for the armies to
disengage and the peace to hold. On that day, if the country is at peace, each of its nations
(the country, its states and provinces) stands down the units it hasn't already sent home: they
march home, militia secure their province, HQs stay ready, the rest are quartered in the home's
army bases and forts as far as there is room or go into reserve (Simulation.stand_down, as the
player's Demobilize does). Units the player commands are left alone: the player is told the war
is over and stands their own command down in the HQ window. The navy's HQs, guards and brigades
and the supply columns keep their posts. A country that goes back to war before the day keeps its
army in the field.

State in `self.ai_demobilize` ({country tag: day number}), saved.
"""

DEMOBILIZE_AFTER_DAYS = 7


class AiDemobilizeMixin:

	def _demob_day(self):
		return int(getattr(self, "tick_count", 0)) // 24

	def _demob_state(self):
		state = self.__dict__.get("ai_demobilize")
		if state is None:
			state = self.ai_demobilize = {}
		return state

	def country_at_war(self, root):
		return any(w.active and w.sides_of(root) is not None for w in getattr(self, "wars", []))

	def schedule_demobilization(self, war):
		"""The war is over: its countries stand down in a few days."""
		state = self._demob_state()
		day = self._demob_day() + DEMOBILIZE_AFTER_DAYS
		for tag in sorted(set(war.side_a) | set(war.side_b)):
			root = self._get_root_nation_tag(tag)
			nation = self.nation_manager.get_nation(root)
			if nation is None or getattr(nation, "type", None) in ("rebel", "offmap"):
				continue
			state[root] = day

	def ai_demobilization_units(self, root):
		"""The units of a country the AI stands down: not the player's, not the navy's, not the
		supply columns, and not those already home and standing down."""
		navy = getattr(self, "navy", None)
		out = []
		for unit in self._all_units():
			if self._get_root_nation_tag(getattr(unit, "nation", None)) != root:
				continue
			if getattr(unit, "home", None) is None or int(getattr(unit, "soldiers", 0) or 0) <= 0:
				continue
			if getattr(unit, "type", None) == 4 or unit.id in self.demobilizing:
				continue
			if navy is not None and navy.is_naval_unit(unit):
				continue
			if self.player_commands(unit):
				continue
			if unit.location == unit.home and getattr(unit, "status", None) in (0, 2, 7):
				continue                  # already stood down
			if getattr(unit, "type", None) == 5 and unit.location == unit.home:
				continue                  # an HQ at home just stays ready
			out.append(unit)
		return out

	def daily_ai_demobilization(self):
		state = self._demob_state()
		today = self._demob_day()
		for root in sorted(state):
			if today < int(state[root]):
				continue
			del state[root]
			if self.country_at_war(root):
				continue                  # back at war: the army stays in the field
			units = self.ai_demobilization_units(root)
			by_nation = {}
			for unit in units:
				by_nation.setdefault(unit.nation, []).append(unit)
			for tag in sorted(by_nation):
				hq = self.main_hq_for(tag) or self.main_hq_for(root)
				if hq is None:
					continue
				self.stand_down(hq, by_nation[tag])          # logs what it did
			player_root = self._get_root_nation_tag(self.player_nation)
			if root == player_root:
				mine = [u for u in self._all_units() if self._get_root_nation_tag(u.nation) == root
						and self.player_commands(u) and getattr(u, "type", None) not in (4,)
						and int(getattr(u, "soldiers", 0) or 0) > 0 and u.location != getattr(u, "home", None)]
				note = (f"The war is over and the army stands down: {len(units)} units march home. "
						+ (f"{len(mine)} of yours are still in the field: stand them down from their HQ "
						   f"(HQ window, Demobilize)." if mine else ""))
				self.__dict__.setdefault("player_messages", []).append(note)
