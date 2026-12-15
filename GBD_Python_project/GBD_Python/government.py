"""Government: a legislature of two houses, the cabinet, and who controls which ministry.

Mixed into PoliticsManager (politics.py). Data: each nation's "legislature", "ministries" and
"start_ministries" in QgizFiles/politics.json.

  * Two houses. The lower house (deputies) shares its seats among the districts by population
    (largest remainder, at least one each), and inside a district among the parties by their
    support (D'Hondt). The senate gives each district the same number of seats. Uruguay's
    districts are its departments (provinces), Argentina's its states on the map (Buenos Aires,
    Corrientes, Entre Ríos) plus the provinces off the map, which have fixed seats and support.
    A party that abstains (Argentina's UCR) takes no seats. Each house is elected again when its
    term ends; campaigns add to a party's support at the next election.
  * The balance of power bar runs from the executive (-100) to parliament (+100). It drifts
    toward a target set by how much of the legislature the ruling party holds (a big majority
    leaves the president unchecked), war (which strengthens the executive) and the president's
    influence. Shutting the opposition out (under a quarter of the seats, or a party abstaining)
    raises tension.
  * The cabinet: the president (the government AI) names a minister for each ministry, weighing
    skill, influence, the faction's strength and their own opinion; a faction keeps a ministry it
    has a claim to (the army faction the War ministry, the Marina the Navy) unless the president
    turns against its leader. Now and then the president reshuffles one ministry.
  * The player never sits in the cabinet: they control a ministry while its minister is of their
    faction, and can lobby the president for one (Ask for a ministry). What each ministry controls
    is checked through player_holds(key): war (the army), navy (the ships, with the chief),
    interior (the Home Army and the militia), economy (the army's share and taxes), foreign
    (diplomacy).

Every roll here uses its own random.Random seeded by the nation and date, so the game's random
numbers are untouched.
"""

import random

ADULT_AGE = 18
MINISTRY_TYPES = (1, 3, 4, 5)     # officers, politicians, notables, engineers
DEFAULT_MINISTRIES = (
    {"key": "war", "name": "Ministry of War", "skill": ["skill_army"]},
    {"key": "navy", "name": "Ministry of the Navy", "skill": ["skill_navy"]},
    {"key": "interior", "name": "Ministry of the Interior", "skill": ["skill_admin", "skill_politics"]},
    {"key": "economy", "name": "Ministry of Finance", "skill": ["skill_admin"]},
    {"key": "foreign", "name": "Ministry of Foreign Affairs", "skill": ["skill_politics"]},
)
MINISTRY_TEXT = {
    "war": "The army: command of the field army and its officers.",
    "navy": "The ships and naval HQs, with the navy's chief; may replace the chief.",
    "interior": "The Home Army HQ and the militia; raising militia.",
    "economy": "The army's share of the revenue and the taxes.",
    "foreign": "Diplomacy: peace talks and asking for help abroad.",
}

# Choosing ministers
FACTION_STRENGTH_WEIGHT = 60      # x the faction's share of influence
CLAIM_BONUS = 40                  # a faction's own ministry (data: "affinity")
HELD_PENALTY = 25                 # per ministry the faction already holds
PRESIDENT_OPINION_WEIGHT = 0.5
CLAIM_BROKEN_OPINION = -25        # the president takes a claimed ministry from a faction they dislike this much
RESHUFFLE_CHANCE = 0.08           # a month
DISMISSED_OPINION = -10           # a dismissed minister's opinion of the president

# The player asking for a ministry
ASK_AP = 1
ASK_IP = 40
ASK_COOLDOWN = 90                 # days
ASK_BASE = 25
ASK_REFUSED_OPINION = -5          # the president, 6 months
TOOK_MINISTRY_OPINION = -15       # the ousted faction's leader toward the player, 2 years

# The bar
LEGISLATURE_WEIGHT = 0.7          # 70 x (1 - 2 x the ruling party's share of the seats)
WAR_PULL = -25                    # a nation at war leans toward the executive
HEAD_INFLUENCE_WEIGHT = 0.2       # (influence - 50) x this, toward the executive
EXCLUDED_SHARE = 0.25             # the opposition under this share of the seats: tension
EXCLUDED_TENSION = 1.0
ABSTAIN_TENSION = 1.0
ELECTION_NOISE = 0.1              # each party's vote in a district x (1 +- this)
ELECTION_TENSION = 2              # a governing party winning more than ELECTION_LANDSLIDE of the seats
ELECTION_LANDSLIDE = 0.75


def _ym(value, default):
    try:
        return int(value[0]), int(value[1])
    except (TypeError, ValueError, IndexError):
        return default


def largest_remainder(weights, seats, minimum=0):
    """Share `seats` among the keys of weights {key: weight}: each gets `minimum` first, the rest by
    largest remainder. Ties go to the earlier key."""
    keys = list(weights)
    if not keys or seats <= 0:
        return {k: 0 for k in keys}
    given = {k: minimum for k in keys}
    left = seats - minimum * len(keys)
    if left <= 0:
        return {k: (minimum if i < seats else 0) for i, k in enumerate(keys)} if left < 0 else given
    total = sum(max(0.0, weights[k]) for k in keys)
    if total <= 0:
        quotas = {k: left / len(keys) for k in keys}
    else:
        quotas = {k: left * max(0.0, weights[k]) / total for k in keys}
    for k in keys:
        given[k] += int(quotas[k])
    rest = left - sum(int(q) for q in quotas.values())
    order = sorted(keys, key=lambda k: (-(quotas[k] - int(quotas[k])), keys.index(k)))
    for k in order[:rest]:
        given[k] += 1
    return given


def dhondt(votes, seats):
    """{party: seats} by D'Hondt. Ties go to the bigger vote, then the lower party id."""
    result = {p: 0 for p in votes}
    if seats <= 0 or not votes or sum(votes.values()) <= 0:
        return result
    for _ in range(seats):
        best = max(votes, key=lambda p: (votes[p] / (result[p] + 1), votes[p], -p))
        result[best] += 1
    return result


class GovernmentMixin:
    """Legislature, cabinet and ministry control (see the module docstring)."""

    # --- Data ------------------------------------------------------------------

    def gov_spec(self, tag):
        return (getattr(self, "_gov_specs", None) or {}).get(tag) or {}

    def ministry_specs(self, tag):
        """[{key, name, skill, affinity}] for the nation, in order."""
        given = {str(m.get("key")): m for m in self.gov_spec(tag).get("ministries", []) if m.get("key")}
        if not given and not self.gov_spec(tag).get("legislature"):
            return []
        specs = []
        for default in DEFAULT_MINISTRIES:
            row = dict(default)
            row.update(given.get(default["key"], {}))
            row["affinity"] = int(row.get("affinity", 0) or 0)
            specs.append(row)
        return specs

    def ministry_name(self, tag, key):
        for spec in self.ministry_specs(tag):
            if spec["key"] == key:
                return spec["name"]
        return key.title()

    def has_government(self, tag):
        politics = self.politics_of(tag)
        return politics is not None and bool(politics.ministries)

    # --- Setting up ---------------------------------------------------------------

    def setup_government(self, only=None):
        """Elect the houses and name the first cabinet of every nation with a legislature."""
        for tag in sorted(self.nations):
            if only is not None and tag != only:
                continue
            politics = self.nations[tag]
            spec = self.gov_spec(tag)
            if not spec.get("legislature") and not spec.get("ministries"):
                continue
            for house_key, house in sorted((spec.get("legislature") or {}).items()):
                if not isinstance(house, dict) or not ("seats" in house or "per_district" in house):
                    continue
                politics.houses[house_key] = {
                    "name": str(house.get("name", house_key.title())),
                    "seats": {},
                    "total": 0,
                    "term": int(house.get("term", 4)),
                    "next": list(_ym(house.get("next"), (self._year() + int(house.get("term", 4)), 1))),
                    "last": [],
                }
                self.hold_election(tag, house_key, first=True)
            self.form_cabinet(tag, start=True)
            self.setup_presidency(tag)
            politics.last_target = self.balance_target(tag)

    def _year(self):
        sim = self.simulation
        return int(getattr(sim, "current_year", 1904) or 1904) if sim is not None else 1904

    def _month(self):
        sim = self.simulation
        return int(getattr(sim, "current_month", 1) or 1) if sim is not None else 1

    # --- Districts and elections ------------------------------------------------------

    def districts(self, tag):
        """[{key, name, population, support {party: %}, deputies (fixed or None), senators}]."""
        spec = self.gov_spec(tag).get("legislature") or {}
        mode = str(spec.get("districts", "provinces"))
        senators = int((spec.get("senate") or {}).get("per_district", 1))
        politics = self.nations[tag]
        sim = self.simulation
        provinces = [p for p in getattr(getattr(sim, "game_map", None), "provinceObjects", [])
                     if not p.iswater and self.country_of(getattr(p, "owner", None)) == tag]
        districts = []
        if mode == "states":
            groups = {}
            for province in provinces:
                groups.setdefault(province.owner, []).append(province)
            nations = getattr(sim, "nation_manager", None)
            for owner in sorted(groups):
                members = groups[owner]
                nation = nations.get_nation(owner) if nations is not None else None
                own = int((spec.get("district_senators") or {}).get(owner, senators))
                districts.append(self._district(owner, getattr(nation, "name", owner), members, politics, own))
        else:
            for province in sorted(provinces, key=lambda p: p.province_id):
                districts.append(self._district(province.province_id, getattr(province, "name", str(province.province_id)),
                                                [province], politics, senators))
        for row in spec.get("offmap_districts", []):
            support = {int(k): float(v) for k, v in (row.get("support") or {}).items()}
            districts.append({"key": str(row.get("name")), "name": str(row.get("name")), "population": 0,
                              "support": {pid: support.get(pid, 0.0) for pid in politics.parties},
                              "deputies": int(row.get("deputies", 1)), "senators": int(row.get("senators", senators)),
                              "offmap": True})
        return districts

    @staticmethod
    def _district(key, name, provinces, politics, senators):
        population = sum(max(1, int(getattr(p, "population", 0) or 0)) for p in provinces)
        support = {pid: 0.0 for pid in politics.parties}
        for province in provinces:
            weight = max(1, int(getattr(province, "population", 0) or 0))
            for pid, share in (getattr(province, "party_support", {}) or {}).items():
                if pid in support:
                    support[pid] += share * weight / population
        return {"key": key, "name": name, "population": population, "support": support,
                "deputies": None, "senators": senators, "offmap": False}

    def abstains(self, party_id):
        return bool(getattr(self.parties.get(party_id), "abstains", False))

    def district_votes(self, tag, district, rng=None):
        """{party: votes} in a district: support plus campaigns, noise; abstainers get nothing."""
        politics = self.nations[tag]
        campaign = self.district_campaign(tag, district["key"]) if hasattr(self, "district_campaign") else {}
        votes = {}
        for pid in politics.parties:
            if self.abstains(pid):
                continue
            value = max(0.0, district["support"].get(pid, 0.0) + float(politics.campaign_boost.get(pid, 0))
                        + campaign.get(pid, 0.0))
            if rng is not None:
                value *= 1 + rng.uniform(-ELECTION_NOISE, ELECTION_NOISE)
            votes[pid] = value
        return votes

    def house_seats_by_district(self, tag, house_key):
        """{district key: seats} for the house."""
        spec = (self.gov_spec(tag).get("legislature") or {}).get(house_key) or {}
        districts = self.districts(tag)
        if "per_district" in spec:
            return {d["key"]: int(d["senators"]) for d in districts}, districts
        total = int(spec.get("seats", len(districts)))
        fixed = {d["key"]: d["deputies"] for d in districts if d["deputies"] is not None}
        free = [d for d in districts if d["deputies"] is None]
        shared = largest_remainder({d["key"]: d["population"] for d in free},
                                   max(len(free), total - sum(fixed.values())), minimum=1)
        shared.update(fixed)
        return shared, districts

    def hold_election(self, tag, house_key, first=False):
        """Elect a house. Returns {party: seats}."""
        politics = self.nations[tag]
        house = politics.houses.get(house_key)
        if house is None:
            return {}
        year, month = self._year(), self._month()
        rng = random.Random(f"election-{tag}-{house_key}-{year}-{month}")
        by_district, districts = self.house_seats_by_district(tag, house_key)
        seats = {pid: 0 for pid in politics.parties}
        for district in districts:
            won = dhondt(self.district_votes(tag, district, rng), by_district.get(district["key"], 0))
            for pid, n in won.items():
                seats[pid] = seats.get(pid, 0) + n
        house["seats"] = seats
        house["total"] = sum(seats.values())
        house["last"] = [year, month]
        if not first:
            house["next"] = [year + int(house.get("term", 4)), month]
        text = ", ".join(f"{self.party_name(pid)} {n}" for pid, n in sorted(seats.items(), key=lambda kv: -kv[1]) if n)
        if not first:
            self.add_log(tag, f"Elections to the {house['name']}: {text}.")
            ruling = seats.get(politics.ruling_party, 0) / house["total"] if house["total"] else 0
            if ruling > ELECTION_LANDSLIDE:
                politics.tension = min(100.0, politics.tension + ELECTION_TENSION)
        return seats

    def seat_share(self, tag, party_id):
        """The party's share (0-1) of the legislature, the houses counted alike."""
        politics = self.politics_of(tag)
        if politics is None or not politics.houses:
            return 0.0
        shares = [house["seats"].get(party_id, 0) / house["total"]
                  for house in politics.houses.values() if house.get("total")]
        return sum(shares) / len(shares) if shares else 0.0

    def _elections_due(self, tag, politics):
        if getattr(politics, "junta", None):
            return                       # a junta holds no elections
        now = (self._year(), self._month())
        for house_key in sorted(politics.houses):
            house = politics.houses[house_key]
            if tuple(_ym(house.get("next"), now)) <= now:
                self.hold_election(tag, house_key)
                politics.campaign_boost = {}
                politics.campaigners = []

    # --- The bar ----------------------------------------------------------------------

    def legislature_target(self, tag):
        """Where the bar heads: the ruling party's hold on the legislature, war and the president."""
        politics = self.nations[tag]
        share = self.seat_share(tag, politics.ruling_party)
        target = 100 * (1 - 2 * share) * LEGISLATURE_WEIGHT
        if self._nation_at_war(tag):
            target += WAR_PULL
        head = self._person(politics.head_of_state)
        if head is not None and head.alive:
            target -= (head.influence - 50) * HEAD_INFLUENCE_WEIGHT
        return max(-100.0, min(100.0, target))

    def _nation_at_war(self, tag):
        sim = self.simulation
        if sim is None:
            return False
        if self.nations.get(tag) is not None and self.nations[tag].civil_war is not None:
            return True
        for war in getattr(sim, "wars", []) or []:
            if getattr(war, "active", False) and war.sides_of(tag) is not None:
                return True
        return False

    def exclusion_tension(self, tag):
        """Tension a month from shutting the opposition out."""
        politics = self.nations[tag]
        if not politics.houses:
            return 0.0
        extra = 0.0
        opposition = sum(self.seat_share(tag, pid) for pid in politics.opposition())
        if opposition < EXCLUDED_SHARE:
            extra += EXCLUDED_TENSION
        if any(self.abstains(pid) for pid in politics.parties):
            extra += ABSTAIN_TENSION
        return extra

    def power_of(self, tag, party_id):
        """A party's share of power (0-100): the executive (presidency and cabinet) and the
        legislature, weighed by where the bar stands."""
        politics = self.politics_of(tag)
        if politics is None:
            return 0.0
        executive_weight = (100 - politics.balance) / 200
        cabinet = list(politics.ministries.values())
        held = sum(1 for pid in cabinet if getattr(self._person(pid), "party", 0) == party_id)
        cabinet_share = held / len(cabinet) if cabinet else (1.0 if party_id == politics.ruling_party else 0.0)
        executive = 0.5 * (1.0 if party_id == politics.ruling_party else 0.0) + 0.5 * cabinet_share
        legislature = self.seat_share(tag, party_id) if politics.houses else executive
        return 100 * (executive_weight * executive + (1 - executive_weight) * legislature)

    # --- The cabinet -------------------------------------------------------------------

    def minister(self, tag, key):
        politics = self.politics_of(tag)
        if politics is None:
            return None
        return self._person(politics.ministries.get(key, 0))

    def ministry_of(self, person):
        """The ministry key the person holds, or None."""
        politics = self.politics_of(getattr(person, "nation", None))
        if politics is None:
            return None
        for key, pid in politics.ministries.items():
            if pid == person.id:
                return key
        return None

    def parties_in_power(self, politics):
        return [politics.ruling_party] + [p for p in getattr(politics, "coalition", []) or []
                                          if p in politics.parties and p != politics.ruling_party]

    def _eligible(self, person, tag, politics, parties):
        return (person is not None and person.alive and person.Personality != 0 and person.age >= ADULT_AGE
                and person.type in MINISTRY_TYPES and self.country_of(person.nation) == tag
                and person.party in parties and person.id != politics.head_of_state
                and not getattr(person, "prisoner_of", None))

    def _minister_score(self, person, spec, politics, held_by_faction):
        skill = sum(getattr(person, name, 0) for name in spec.get("skill", [])) / max(1, len(spec.get("skill", [])))
        score = skill + person.influence / 2
        if person.faction:
            score += FACTION_STRENGTH_WEIGHT * self.faction_share(person.faction)
            if person.faction == spec.get("affinity"):
                score += CLAIM_BONUS
            score -= HELD_PENALTY * held_by_faction.get(person.faction, 0)
        head = self._person(politics.head_of_state)
        if head is not None:
            score += PRESIDENT_OPINION_WEIGHT * self.opinion(head, person)
        return score

    def _held_by_faction(self, politics, skip_key=None):
        held = {}
        for key, pid in politics.ministries.items():
            person = self._person(pid)
            if key != skip_key and person is not None and person.faction:
                held[person.faction] = held.get(person.faction, 0) + 1
        return held

    def best_minister(self, tag, key, faction=None, exclude=()):
        """The president's pick for the ministry (from one faction if given)."""
        politics = self.nations[tag]
        spec = next((s for s in self.ministry_specs(tag) if s["key"] == key), None)
        if spec is None:
            return None
        parties = self.parties_in_power(politics)
        sitting = {pid for k, pid in politics.ministries.items() if k != key}
        held = self._held_by_faction(politics, skip_key=key)
        best, best_score = None, None
        for person in self._people():
            if person.id in sitting or person.id in exclude or not self._eligible(person, tag, politics, parties):
                continue
            if faction is not None and person.faction != faction:
                continue
            score = self._minister_score(person, spec, politics, held)
            if best_score is None or score > best_score or (score == best_score and person.id < best.id):
                best, best_score = person, score
        return best

    def appoint_minister(self, tag, key, person, why=""):
        politics = self.nations[tag]
        old = self._person(politics.ministries.get(key, 0))
        if person is None or (old is not None and old.id == person.id):
            return False
        politics.ministries[key] = person.id
        head = self._person(politics.head_of_state)
        if old is not None and old.alive and head is not None and old.Personality != 0:
            self.add_opinion_modifier(old, head.id, "Dismissed me from the cabinet", DISMISSED_OPINION, months=24)
        faction = f" ({self.faction_name(person.faction)})" if person.faction else ""
        self.add_log(tag, f"{person.name} {person.familyName}{faction} takes the {self.ministry_name(tag, key)}"
                          + (f": {why}" if why else "."))
        return True

    def form_cabinet(self, tag, start=False):
        """Fill every ministry (start: the data's start_ministries name the factions)."""
        politics = self.nations.get(tag)
        if politics is None:
            return
        wanted = self.gov_spec(tag).get("start_ministries", {}) if start else {}
        if not start:
            politics.ministries = {}
        for spec in self.ministry_specs(tag):
            key = spec["key"]
            faction = int(wanted.get(key, 0) or 0) or None
            person = self.best_minister(tag, key, faction=faction) if faction else None
            person = person or self.best_minister(tag, key)
            if person is not None:
                politics.ministries[key] = person.id

    def _president_tolerates(self, tag, politics, faction_id):
        head = self._person(politics.head_of_state)
        faction = self.factions.get(faction_id)
        leader = self._person(faction.leader_id) if faction is not None else None
        return head is None or leader is None or self.opinion(head, leader) >= CLAIM_BROKEN_OPINION

    def _claim_holds(self, tag, politics, key):
        """Does the faction with a claim to the ministry hold it, with the president's goodwill?"""
        spec = next((s for s in self.ministry_specs(tag) if s["key"] == key), {})
        minister = self._person(politics.ministries.get(key, 0))
        if not spec.get("affinity") or minister is None or minister.faction != spec["affinity"]:
            return False
        head = self._person(politics.head_of_state)
        faction = self.factions.get(spec["affinity"])
        leader = self._person(faction.leader_id) if faction is not None else None
        if head is None or leader is None:
            return True
        return self.opinion(head, leader) >= CLAIM_BROKEN_OPINION

    def cabinet_month(self, tag):
        """Vacancies are filled, and now and then the president reshuffles a ministry."""
        politics = self.nations.get(tag)
        if politics is None or not politics.ministries:
            return
        parties = self.parties_in_power(politics)
        for spec in self.ministry_specs(tag):
            key = spec["key"]
            minister = self._person(politics.ministries.get(key, 0))
            if minister is None or not self._eligible(minister, tag, politics, parties):
                # The faction with a claim to it fills it first, while the president likes its leader.
                claim = spec.get("affinity")
                person = (self.best_minister(tag, key, faction=claim)
                          if claim and self._president_tolerates(tag, politics, claim) else None)
                person = person or self.best_minister(tag, key)
                if person is not None:
                    self.appoint_minister(tag, key, person, "the post was empty")
        rng = random.Random(f"reshuffle-{tag}-{self._year()}-{self._month()}")
        if politics.civil_war is not None or rng.random() >= RESHUFFLE_CHANCE:
            return
        keys = [s["key"] for s in self.ministry_specs(tag) if not self._claim_holds(tag, politics, s["key"])]
        if not keys:
            return
        key = rng.choice(keys)
        person = self.best_minister(tag, key)
        if person is not None and person.id != politics.ministries.get(key):
            self.appoint_minister(tag, key, person, "a cabinet reshuffle")

    def government_month(self, tag):
        politics = self.nations.get(tag)
        if politics is None:
            return
        self._elections_due(tag, politics)
        if hasattr(self, "elections_month"):
            if not getattr(politics, "presidency", None):
                self.setup_presidency(tag)
            self.elections_month(tag)
        self.cabinet_month(tag)
        sim = self.simulation
        economy = getattr(sim, "economy", None) if sim is not None else None
        if economy is not None and hasattr(economy, "government_budget") and not self.player_holds("economy", tag):
            economy.government_budget(tag, at_war=self._nation_at_war(tag))

    # --- The player and the ministries --------------------------------------------------

    def _player(self):
        sim = self.simulation
        return sim.people_manager.get_player() if sim is not None and getattr(sim, "people_manager", None) else None

    def player_holds(self, key, tag=None):
        """Does the player control this ministry of their nation (by default)? A nation without a
        cabinet has nobody above the player: yes."""
        sim = self.simulation
        tag = tag or getattr(sim, "player_nation", None)
        player = self._player()
        politics = self.politics_of(tag)
        if politics is None or not politics.ministries or key not in politics.ministries:
            return True
        if player is None or self.country_of(player.nation) != self.country_of(tag):
            return False
        minister = self._person(politics.ministries.get(key, 0))
        return (minister is not None and bool(player.faction) and minister.faction == player.faction)

    def ministry_text(self, key, tag=None):
        """Who holds the ministry, for the player."""
        sim = self.simulation
        tag = tag or getattr(sim, "player_nation", None)
        politics = self.politics_of(tag)
        if politics is None or key not in politics.ministries:
            return "No government above you."
        name = self.ministry_name(self.country_of(tag), key)
        minister = self._person(politics.ministries.get(key, 0))
        if minister is None:
            return f"The {name} is vacant."
        who = f"{minister.name} {minister.familyName}"
        faction = self.faction_name(minister.faction) if minister.faction else "no faction"
        if self.player_holds(key, tag):
            return f"Your faction holds the {name} ({who})."
        return f"The {name} is {who}'s ({faction}): ask for it in the Politics window."

    def ask_ministry_chance(self, player, key):
        tag = self.country_of(player.nation)
        politics = self.politics_of(tag)
        head = self._person(politics.head_of_state) if politics is not None else None
        opinion = self.opinion(head, player) if head is not None else 0
        held = self._held_by_faction(politics).get(player.faction, 0) if politics is not None else 0
        chance = ASK_BASE + opinion / 2 + 60 * self.faction_share(player.faction) - 15 * held
        if politics is not None and self._claim_holds(tag, politics, key):
            chance -= 20
        return int(max(5, min(90, round(chance))))

    def ask_cooldown(self, player):
        last = getattr(player, "last_action_day", {}).get("ask_ministry")
        return 0 if last is None else max(0, ASK_COOLDOWN - (self._today() - last))

    def can_ask_ministry(self, player, key):
        if player is None:
            return False, "No player."
        tag = self.country_of(player.nation)
        politics = self.politics_of(tag)
        if politics is None or key not in politics.ministries:
            return False, "There is no cabinet to ask."
        if self.player_holds(key, tag):
            return False, "Your faction already holds it."
        if politics.civil_war is not None:
            return False, "No cabinet changes in a civil war."
        if player.party not in self.parties_in_power(politics):
            return False, "Your party isn't in the government."
        if not player.faction:
            return False, "You have no faction to put forward."
        if self.best_minister(tag, key, faction=player.faction) is None:
            return False, "Your faction has nobody to put forward."
        wait = self.ask_cooldown(player)
        if wait:
            return False, f"The president won't hear it again for {wait} days."
        if player.action_points < ASK_AP or player.influence_points < ASK_IP:
            return False, f"Needs {ASK_AP} AP and {ASK_IP} IP."
        return True, ""

    def ask_ministry(self, player, key, roll=None):
        """Lobby the president for a ministry: on success your faction's best candidate takes it."""
        ok, why = self.can_ask_ministry(player, key)
        if not ok:
            return False, why
        tag = self.country_of(player.nation)
        politics = self.nations[tag]
        player.last_action_day["ask_ministry"] = self._today()
        player.action_points -= ASK_AP
        player.influence_points -= ASK_IP
        chance = self.ask_ministry_chance(player, key)
        roll = random.Random(f"ask-{player.id}-{key}-{self._today()}").randint(1, 100) if roll is None else roll
        head = self._person(politics.head_of_state)
        name = self.ministry_name(tag, key)
        if roll > chance:
            if head is not None:
                self.add_opinion_modifier(head, player.id, "Pestered me for a ministry", ASK_REFUSED_OPINION, months=6)
            return False, f"The president keeps the {name} as it is ({chance}% chance)."
        old = self._person(politics.ministries.get(key, 0))
        person = self.best_minister(tag, key, faction=player.faction)
        self.appoint_minister(tag, key, person, "your faction's man in the cabinet")
        if old is not None and old.faction and old.faction != player.faction:
            faction = self.factions.get(old.faction)
            leader = self._person(faction.leader_id) if faction is not None else None
            for someone in (old, leader):
                if someone is not None and someone.Personality != 0:
                    self.add_opinion_modifier(someone, player.id, "Took our ministry", TOOK_MINISTRY_OPINION, months=24)
        return True, f"{person.name} {person.familyName} takes the {name}: it is yours."

    def give_player_ministry(self, key, tag=None):
        """Debug and tests: the best of the player's faction takes the ministry. (ok, text)"""
        player = self._player()
        tag = self.country_of(tag or getattr(self.simulation, "player_nation", None))
        if player is None or tag not in self.nations or key not in self.nations[tag].ministries:
            return False, "No such ministry."
        person = self.best_minister(tag, key, faction=player.faction)
        if person is None:
            return False, "Your faction has nobody to put forward."
        self.appoint_minister(tag, key, person, "debug")
        return True, f"{person.name} {person.familyName} takes the {self.ministry_name(tag, key)}."

    # --- A rising and its peace ------------------------------------------------------------

    def new_government(self, tag):
        """A new ruling party: a new cabinet (after a revolution)."""
        politics = self.nations.get(tag)
        if politics is not None and self.ministry_specs(tag):
            politics.coalition = []
            self.form_cabinet(tag)

    def share_power(self, tag, party_id, ministries=("interior", "economy")):
        """A pact: the party joins the government and takes these ministries."""
        politics = self.nations.get(tag)
        if politics is None or not politics.ministries:
            return
        coalition = list(getattr(politics, "coalition", []) or [])
        if party_id not in coalition:
            coalition.append(party_id)
        politics.coalition = coalition
        for key in ministries:
            best = None
            for faction in self.party_factions(party_id):
                person = self.best_minister(tag, key, faction=faction.id)
                if person is not None and (best is None or person.influence > best.influence):
                    best = person
            if best is not None:
                self.appoint_minister(tag, key, best, "the peace shares out the cabinet")
