"""Coup points (mixed into Simulation, with coups.py): how a coup that has struck wins.

A coup wins when it reaches COUP_WIN coup points (of 100) within COUP_HOURS; short of them
it becomes a revolt. The points come from three things:

* Units that turned: ARMY_WEIGHT x the coup's share of the nation's land men (its own men
  against the government's, so the fighting moves it).
* Ships that flipped (only where the capital is on the water): NAVY_WEIGHT x the coup's
  share of the navy's warship tons. Admirals and captains can then be won over like any
  commander; a captain in the plot brings their ship, and when a naval HQ goes over each of
  its ships follows by its captain's chance (follow_chance), and its marines like any unit
  under it. Inland, the army's weight takes the navy's.
* The capital province itself: CAPITAL_POINTS while the coup controls it (the battle there won).
* Places held in the capital (QgizFiles/coups.json): the government's buildings, the police,
  the telegraph and the newspapers, and the harbour master where there is a port, worth
  SITES_WEIGHT together, and taken only once the capital province is ours. The player sends
  each unit there against a place (assign_coup_unit); the rest go where they help most
  (coup_street_plan). Every hour each place with men sent against it may fall (against its
  guard), and loyal troops who outnumber ours try to win back what the coup holds.

Momentum: past MOMENTUM_FROM points, wavering units still loyal may go over each hour, in
and next to the capital first; holding the telegraph and the papers spreads the news to the
rest of the country.

Rolls are seeded (random.Random(...)).
"""

import json
import random

from gamePaths import DATA_DIR
from navy import AT_SEA, DOCKED, INTERNED

COUP_WIN = 55
COUP_HOURS = 24
ARMY_WEIGHT = 45
NAVY_WEIGHT = 20
SITES_WEIGHT = 35
INLAND_ARMY_WEIGHT = 60       # no navy: the army weighs more, the sites the rest
INLAND_SITES_WEIGHT = 40
TAKE_RATE = 0.6               # an hour's chance to take a place: x men sent / (men + guard) x our share in the capital
RETAKE_RATE = 0.25            # the loyal troops' hourly chance to win back a place, times their share,
                              # only while they outnumber the coup's men there
MOMENTUM_FROM = 30            # points past which wavering units start to go over
MOMENTUM_RATE = 0.12          # per hour, x (points - MOMENTUM_FROM) / 100 x the unit's follow chance
FAR_REACH = 0.2               # elsewhere than in and next to the capital, without the telegraph and papers
CAPITAL_POINTS = 10           # holding the capital province itself
STREET_SKIP = (4, 5)          # supply columns and HQs don't storm buildings

_SITES = None


def site_specs(tag):
    """The places a coup must take in the nation's capital: [{name, kind, points, guard}]."""
    global _SITES
    if _SITES is None:
        try:
            with open(DATA_DIR / "coups.json", encoding="utf-8") as handle:
                _SITES = json.load(handle).get("sites", {})
        except (OSError, ValueError):
            _SITES = {}
    return [dict(s) for s in (_SITES.get(tag) or _SITES.get("default") or [])]


class CoupStrikeMixin:

	# --- The capital and its places ------------------------------------------------------

	def coastal_capital(self, tag):
		navy = getattr(self, "navy", None)
		capital = self.capital_id(tag)
		return navy is not None and capital is not None and navy.is_port(capital)

	def coup_sites(self, tag):
		"""The capital's places with their coup points (scaled to the sites' weight)."""
		coastal = self.coastal_capital(tag)
		censor = "censor" in (self.coup_state() or {}).get("objectives", [])
		sites = [s for s in site_specs(tag) if coastal or s.get("kind") != "port"]
		weight = SITES_WEIGHT if coastal else INLAND_SITES_WEIGHT
		total = sum(float(s.get("points", 1)) for s in sites) or 1.0
		for site in sites:
			site["value"] = weight * float(site.get("points", 1)) / total
			site["guard"] = int(site.get("guard", 0))
			if censor and site.get("kind") == "media":
				site["guard"] //= 2
		return sites

	def _counts_for_coup(self, unit, coastal):
		"""Land men that count: everyone's, the navy's marines and brigades only by the water."""
		return coastal or not self._naval_unit(unit)

	# --- The navy ------------------------------------------------------------------------

	def coup_ship_odds(self, unit_odds=None):
		"""{ship id: chance it goes over}: the ships of each naval HQ whose unit goes over, each
		by its captain's chance. Nothing for an inland capital."""
		state = self.coup_state() or {}
		tag = state.get("nation") or self.politics.country_of(self.player_nation)
		navy = getattr(self, "navy", None)
		if navy is None or not self.coastal_capital(tag):
			return {}
		unit_odds = self.coup_follow_odds() if unit_odds is None else unit_odds
		player = self.people_manager.get_player()
		odds = {}
		for hq in sorted(navy.hqs.values(), key=lambda h: str(h.id)):
			if self.politics.country_of(hq.nation) != tag:
				continue
			chance = unit_odds.get(hq.unit_id, 0.0) if hq.unit_id else 0.0
			if chance <= 0:
				continue
			for ship in sorted(navy.ships_of_hq(hq.id), key=lambda s: str(s.id)):
				if ship.civilian or self.politics.country_of(ship.nation) != tag or ship.status == INTERNED:
					continue
				captain = self.people_manager.get_person(ship.captain_id or 0)
				follow = self._person_follow_chance(captain, player)[0]
				odds[ship.id] = chance * follow
		members = {p.id for p in self.coup_members()}
		for ship in sorted(navy.ships.values(), key=lambda s: str(s.id)):   # a captain in the plot brings their ship
			if (ship.captain_id in members and not ship.civilian and ship.status != INTERNED
					and self.politics.country_of(ship.nation) == tag):
				odds[ship.id] = 1.0
		return odds

	def _navy_tons(self, tag, rebel=None):
		"""(the coup's warship tons, all the nation's)."""
		navy = getattr(self, "navy", None)
		if navy is None:
			return 0, 0
		ours = total = 0
		for ship in navy.ships.values():
			if ship.civilian:
				continue
			if ship.nation == rebel and rebel:
				ours += int(ship.displacement or 0)
				total += int(ship.displacement or 0)
			elif self.politics.country_of(ship.nation) == tag:
				total += int(ship.displacement or 0)
		return ours, total

	def _flip_ships(self, ships, rebel):
		"""The ships go over where they lie; a task force splits if only some of it does."""
		navy = self.navy
		ids = {s.id for s in ships}
		for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
			ours = [s for s in navy.tf_ships(tf) if s.id in ids]
			if not ours:
				continue
			if len(ours) == len(tf.ship_ids):
				tf.nation = rebel
			else:
				for ship in ours:
					tf.ship_ids.remove(ship.id)
					ship.tf_id = None
				navy._sync(tf)
				if navy.is_water(tf.location):
					group = navy._new_tf(rebel, ours, tf.location, navy._mission_for(ours))
					group.status = tf.status
				else:
					for ship in ours:
						ship.status = DOCKED
		for ship in ships:
			ship.nation = rebel
		for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
			if any(s.nation == rebel for s in navy.tf_ships(tf)):
				tf.nation = rebel
		self._group_coup_ships(rebel)

	def _group_coup_ships(self, rebel):
		"""Flipped ships out of any task force form one where they lie (one per port or water),
		under the coup's flag."""
		navy = self.navy
		loose = {}
		for ship in sorted(navy.ships.values(), key=lambda s: str(s.id)):
			if ship.nation == rebel and not ship.tf_id:
				loose.setdefault(ship.location, []).append(ship)
		formed = []
		for location, ships in sorted(loose.items(), key=lambda kv: str(kv[0])):
			group = navy._new_tf(rebel, ships, location, navy._mission_for(ships))
			group.status = AT_SEA if navy.is_water(location) else DOCKED
			for ship in ships:
				ship.status = group.status
			formed.append(group)
		return formed

	def _ships_to_sea(self, rebel):
		"""A coup turned revolt: its ships slip out of the government's harbours."""
		navy = getattr(self, "navy", None)
		if navy is None:
			return
		self._group_coup_ships(rebel)
		for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
			if tf.nation == rebel and not navy.is_water(tf.location):
				navy._put_to_sea(tf)

	# --- Points ----------------------------------------------------------------------------

	def coup_points(self):
		"""{"army", "navy", "sites", "total", "coastal"} now. Before the strike, what it can
		expect from the units and ships alone (the places are still to be taken)."""
		state = self.coup_state() or {}
		tag = state.get("nation") or self.politics.country_of(self.player_nation)
		coastal = self.coastal_capital(tag)
		striking = state.get("phase") in ("striking", "revolt")
		army_weight = ARMY_WEIGHT if coastal else INLAND_ARMY_WEIGHT
		_, _, share = self.coup_forces()
		army = army_weight * share
		navy = 0.0
		if coastal:
			if striking:
				ours, total = self._navy_tons(tag, state.get("rebel"))
			else:
				odds = self.coup_ship_odds()
				ours = sum(int(self.navy.ships[s].displacement or 0) * p for s, p in odds.items() if s in self.navy.ships)
				_, total = self._navy_tons(tag)
			navy = NAVY_WEIGHT * (ours / total) if total else 0.0
		if striking:
			held = set(state.get("sites_held", []))
			sites = sum(s["value"] for s in self.coup_sites(tag) if s["name"] in held)
			capital = CAPITAL_POINTS if self.coup_capital_held() else 0.0
		else:
			ours, loyal = self._expected_in_capital(tag)
			weight = SITES_WEIGHT if coastal else INLAND_SITES_WEIGHT
			takes = ours > loyal                  # the streets are ours only if the garrison is beaten
			sites = weight * ours / (ours + loyal) if takes else 0.0
			capital = CAPITAL_POINTS if takes else 0.0
		return {"army": army, "navy": navy, "sites": sites, "capital": capital,
				"total": army + navy + sites + capital, "coastal": coastal}

	def coup_capital_odds(self):
		"""Before the strike: (our men expected in the capital, loyal men expected there)."""
		state = self.coup_state() or {}
		return self._expected_in_capital(state.get("nation") or self.politics.country_of(self.player_nation))

	def _expected_in_capital(self, tag):
		"""(men in the capital expected to be ours, expected to stay loyal)."""
		capital = self.capital_id(tag)
		if capital is None:
			return 0.0, 0.0
		coastal = self.coastal_capital(tag)
		odds = self.coup_follow_odds()
		led = self.player_led_unit()
		ours = loyal = 0.0
		for unit in self._all_units():
			if self.politics.country_of(unit.nation) != tag or not self._counts_for_coup(unit, coastal):
				continue
			here = unit.location == capital or (unit is led)       # the player strikes from the capital
			if not here:
				continue
			chance = odds.get(unit.id, 0.0)
			ours += int(unit.soldiers) * chance
			loyal += int(unit.soldiers) * (1 - chance)
		return ours, loyal

	# --- The hours of the strike -----------------------------------------------------------

	def _men_in_capital(self, tag, rebel, capital):
		coastal = self.coastal_capital(tag)
		ours = loyal = 0
		for unit in self.get_unit_by_location(capital) if capital is not None else []:
			if not self._counts_for_coup(unit, coastal):
				continue
			if unit.nation == rebel:
				ours += int(unit.soldiers)
			elif self.politics.country_of(unit.nation) == tag:
				loyal += int(unit.soldiers)
		return ours, loyal

	def coup_capital_held(self):
		"""The coup controls the capital province (its loyal troops beaten or gone)."""
		state = self.coup_state() or {}
		if state.get("phase") not in ("striking", "revolt"):
			return False
		capital = self.capital_id(state["nation"])
		province = self.game_map.get_province_object_by_id(capital) if capital is not None else None
		return province is not None and province.controller == state.get("rebel")

	def coup_street_units(self):
		"""The coup's fighting units in the capital (HQs and supply columns don't storm buildings)."""
		state = self.coup_state() or {}
		capital = self.capital_id(state.get("nation")) if state.get("nation") else None
		if capital is None or not state.get("rebel"):
			return []
		units = [u for u in self.get_unit_by_location(capital)
				 if u.nation == state["rebel"] and int(u.soldiers) > 0 and getattr(u, "type", None) not in STREET_SKIP]
		return sorted(units, key=lambda u: (-int(u.soldiers), str(u.id)))

	def assign_coup_unit(self, unit_id, site_name=None):
		"""The player sends a unit in the capital against a place (or to hold one we have);
		None gives it back to its commander's judgement. (ok, text)"""
		state = self.coup_state()
		if not state or state["phase"] != "striking":
			return False, "There is no coup in the streets."
		if not self.coup_capital_held():
			return False, "Take the capital first: the loyal troops still hold it."
		unit = next((u for u in self.coup_street_units() if u.id == unit_id), None)
		if unit is None:
			return False, "That unit isn't one of ours in the capital."
		orders = state.setdefault("street_orders", {})
		if site_name is None:
			orders.pop(str(unit.id), None)
			return True, f"{unit.name} picks its own target."
		if site_name not in {s["name"] for s in self.coup_sites(state["nation"])}:
			return False, "No such place."
		orders[str(unit.id)] = site_name
		verb = "holds" if site_name in state.get("sites_held", []) else "goes for"
		return True, f"{unit.name} {verb} the {site_name}."

	def coup_street_plan(self):
		"""{unit id: (place, by the player?)}: where each of our units in the capital fights. The
		player's orders first; the others, biggest first, go where their men add the most: the
		place's worth x how much they raise men / (men + guard), to the places still to take."""
		state = self.coup_state() or {}
		if not self.coup_capital_held():
			return {}
		sites = {s["name"]: s for s in self.coup_sites(state["nation"])}
		held = set(state.get("sites_held", []))
		orders = state.get("street_orders", {})
		plan, sent = {}, {name: 0 for name in sites}
		free = []
		for unit in self.coup_street_units():
			target = orders.get(str(unit.id))
			if target in sites:
				plan[unit.id] = (target, True)
				sent[target] += int(unit.soldiers)
			else:
				free.append(unit)
		open_sites = [name for name in sites if name not in held]

		def gain(name, men):              # what sending these men adds to the place's odds, by its worth
			guard, already = sites[name]["guard"], sent[name]
			before = already / (already + guard) if already + guard else 1.0
			return sites[name]["value"] * ((already + men) / (already + men + guard) - before)

		for unit in free:
			if not open_sites:
				break
			men = int(unit.soldiers)
			target = max(open_sites, key=lambda n: (gain(n, men), n))
			plan[unit.id] = (target, False)
			sent[target] += men
		return plan

	def street_fighting(self):
		"""An hour in the capital. Once the coup holds the capital province, each place still to
		take falls with TAKE_RATE x the men sent against it / (them + its guard), times our share of
		the men in the capital; loyal troops who outnumber ours win a place back (RETAKE_RATE x
		their share; half that where our men hold it)."""
		state = self.coup_state()
		tag, rebel = state["nation"], state["rebel"]
		capital = self.capital_id(tag)
		ours, loyal = self._men_in_capital(tag, rebel, capital)
		held = list(state.setdefault("sites_held", []))
		plan = self.coup_street_plan()
		sent = {}
		for unit in self.coup_street_units():
			if unit.id in plan:
				sent[plan[unit.id][0]] = sent.get(plan[unit.id][0], 0) + int(unit.soldiers)
		share = ours / (ours + loyal) if ours + loyal else 0.0
		news = []
		for site in self.coup_sites(tag):
			rng = random.Random(f"coup-site-{site['name']}-{self.tick_count}")
			men = sent.get(site["name"], 0)
			if site["name"] in held:
				chance = RETAKE_RATE * loyal / (loyal + ours) if loyal > ours else 0.0
				if men:
					chance /= 2
				if chance and rng.random() < chance:
					held.remove(site["name"])
					news.append(f"loyal troops retake the {site['name']}")
			elif men and rng.random() < TAKE_RATE * men / (men + site["guard"]) * share:
				held.append(site["name"])
				news.append(f"we take the {site['name']}")
		state["sites_held"] = held
		if news:
			self._tell_player("Coup: " + "; ".join(news) + ".")
		return news

	def coup_momentum(self, points):
		"""Wavering units go over once the coup looks like winning."""
		if points <= MOMENTUM_FROM:
			return []
		state = self.coup_state()
		tag, rebel = state["nation"], state["rebel"]
		capital = self.capital_id(tag)
		coastal = self.coastal_capital(tag)
		near = {capital} | set((self.game_map.get_province_by_id(capital) or {}).get("nearby_provinces", []))
		media = [s for s in self.coup_sites(tag) if s.get("kind") == "media"]
		media_total = sum(s["value"] for s in media) or 1.0
		media_held = sum(s["value"] for s in media if s["name"] in set(state.get("sites_held", [])))
		far = FAR_REACH + (1 - FAR_REACH) * media_held / media_total
		hq = self._find_unit_by_id(state.get("hq")) if state.get("hq") else None
		gone = []
		for unit in sorted(self._all_units(), key=lambda u: str(u.id)):
			if self.politics.country_of(unit.nation) != tag or unit.nation == rebel or not self._counts_for_coup(unit, coastal):
				continue
			if self.main_hq_for(unit.nation) is unit or int(unit.soldiers) <= 0:
				continue
			chance = MOMENTUM_RATE * (points - MOMENTUM_FROM) / 100 * self.follow_chance(unit)[0]
			chance *= 1.0 if unit.location in near else far
			if random.Random(f"coup-momentum-{unit.id}-{self.tick_count}").random() < chance:
				gone.append(unit)
		for unit in gone:
			unit.subordinate_units_ids = []        # it goes alone; the units under it stay loyal
			self.transfer_unit(unit, rebel)
			if hq is not None and unit.id not in hq.subordinate_units_ids:
				hq.subordinate_units_ids.append(unit.id)
			state.setdefault("units", []).append(unit.id)
		if gone:
			names = ", ".join(u.name for u in gone[:3]) + (f" and {len(gone) - 3} more" if len(gone) > 3 else "")
			self._tell_player(f"Coup: {names} come{'s' if len(gone) == 1 else ''} over to us.")
		return gone
