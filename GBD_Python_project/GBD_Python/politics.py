"""Politics: parties, a balance of power between them, tension, and character opinions.

The system is meant to run on its own, without events. Events (written by hand)
can push the same numbers, but a civil war can also grow out of the simulation:

  * Each nation with parties has a balance of power bar (as in Hearts of Iron IV)
    from -100 (the "left" party rules everything) to +100 (the "right" party does).
    Every month it drifts toward a target made of popular support (province support
    weighted by population), elite support (the influence of the nation's politicians,
    officers and agitators by party) and the government's patronage.
  * The range the bar sits in sets how tension moves each month.
  * Characters' loyalty to the government drifts with their party and the tension.
  * Opinions between characters work as in Crusader Kings: a sum of reasons
    (same party, rival party, personalities, stored modifiers that fade).
  * When tension passes a nation's revolt_tension, the opposition leader may rise.
    Whether they do depends on their personality. The rising itself is
    Simulation.start_civil_war.

Data: QgizFiles/politics.json (parties, nations, leaders, ranges) and
QgizFiles/party_support.csv (support and control of each province). Both are
meant to be edited to mod the game.
"""

import csv
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "QgizFiles"
DEFAULT_POLITICS_JSON = DATA_DIR / "politics.json"
DEFAULT_PARTY_SUPPORT_CSV = DATA_DIR / "party_support.csv"

# How the monthly balance target is made: popular support, elite influence, government patronage.
POPULAR_WEIGHT = 0.5
ELITE_WEIGHT = 0.3
GOVERNMENT_WEIGHT = 0.2
BALANCE_DRIFT = 0.15        # share of the gap to the target closed each month
BALANCE_NOISE = 2.0
LOYALTY_DRIFT = 0.1
OPINION_MODIFIER_LIMIT = 100

# People types that count as political elites: army, politician, revolutionary, NEPO.
ELITE_TYPES = (1, 3, 4, 5)
ADULT_AGE = 18

# Monthly chance (percent) that an opposition leader rises once tension passes revolt_tension.
REVOLT_CHANCE_BY_PERSONALITY = {1: 40, 2: 5, 3: 15, 4: 25}
PERSONALITY_NAMES = {0: "Player", 1: "Aggressive", 2: "Defensive", 3: "Balanced", 4: "Opportunistic"}


@dataclass
class Party:
    id: int
    nation: str
    name: str
    short: str
    color: tuple
    side: int                 # -1 left end of the bar, +1 right end
    base_support: int = 50
    rebel_tag: str = ""
    rebel_name: str = ""
    leader_id: int = 0


@dataclass
class BalanceRange:
    name: str
    min: float
    max: float
    tension: float = 0.0
    text: str = ""

    def holds(self, balance):
        return self.min <= balance <= self.max


@dataclass
class NationPolitics:
    tag: str
    parties: list                     # party ids, left one first
    ruling_party: int
    balance: float = 0.0
    tension: float = 0.0
    revolt_tension: float = 75.0
    rising_rate: float = 0.04         # share of a rebel province's supporters who take up arms
    ranges: list = field(default_factory=list)
    head_of_state: int = 0
    civil_war: object = None          # War, while a civil war is on
    last_target: float = 0.0

    @property
    def left_party(self):
        return self.parties[0]

    @property
    def right_party(self):
        return self.parties[-1]

    def side_of(self, party_id):
        if party_id == self.left_party:
            return -1
        if party_id == self.right_party:
            return 1
        return 0

    def current_range(self):
        for balance_range in self.ranges:
            if balance_range.holds(self.balance):
                return balance_range
        return None

    def power_share(self, party_id):
        """A party's share of power (0-100) read off the bar."""
        side = self.side_of(party_id)
        if side == 0:
            return 0.0
        return (100 + side * self.balance) / 2

    def opposition(self):
        return [p for p in self.parties if p != self.ruling_party]


def _to_int(value, default=0):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


@dataclass
class War:
    id: int
    name: str
    side_a: list                      # nation tags
    side_b: list
    kind: str = "war"                 # "civil" for a party's rising
    started: tuple = (0, 0, 0)        # (year, month, day)
    nation: str = ""                  # civil war: the nation that split
    party_id: int = 0                 # civil war: the party that rose
    active: bool = True

    def sides_of(self, tag):
        if tag in self.side_a:
            return self.side_a, self.side_b
        if tag in self.side_b:
            return self.side_b, self.side_a
        return None


class PoliticsManager:
    def __init__(self, simulation=None):
        self.simulation = simulation
        self.parties = {}            # id -> Party
        self.nations = {}            # tag -> NationPolitics
        self.log = []                # (date text, nation tag, message), newest last
        self._leader_specs = {}      # tag -> leader rows from politics.json

    # --- Loading ------------------------------------------------------------

    def load(self, json_path=DEFAULT_POLITICS_JSON):
        path = Path(json_path)
        if not path.exists():
            print(f"Politics: no {path.name}, nations will have no parties.")
            return self
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)

        for row in data.get("parties", []):
            party = Party(
                id=_to_int(row.get("id")),
                nation=str(row.get("nation", "")).strip(),
                name=str(row.get("name", "")).strip(),
                short=str(row.get("short") or row.get("name", "")).strip(),
                color=tuple(row.get("color", (200, 200, 200))),
                side=-1 if str(row.get("side", "left")).lower() == "left" else 1,
                base_support=_to_int(row.get("base_support"), 50),
                rebel_tag=str(row.get("rebel_tag", "")).strip(),
                rebel_name=str(row.get("rebel_name", "")).strip(),
            )
            if party.id <= 0 or party.id in self.parties:
                print(f"Politics: skipping party row {row} (missing or repeated id).")
                continue
            self.parties[party.id] = party

        for row in data.get("nations", []):
            tag = str(row.get("tag", "")).strip()
            party_ids = sorted((p.id for p in self.parties.values() if p.nation == tag),
                               key=lambda pid: self.parties[pid].side)
            if not tag or not party_ids:
                print(f"Politics: skipping nation {tag or row} (no parties).")
                continue
            ranges = [
                BalanceRange(name=str(r.get("name", "")), min=float(r.get("min", -100)), max=float(r.get("max", 100)),
                             tension=float(r.get("tension", 0)), text=str(r.get("text", "")))
                for r in row.get("ranges", [])
            ]
            ruling = _to_int(row.get("ruling_party"), party_ids[0])
            self.nations[tag] = NationPolitics(
                tag=tag,
                parties=party_ids,
                ruling_party=ruling if ruling in party_ids else party_ids[0],
                balance=max(-100.0, min(100.0, float(row.get("balance", 0)))),
                tension=max(0.0, min(100.0, float(row.get("tension", 0)))),
                revolt_tension=float(row.get("revolt_tension", 75)),
                rising_rate=float(row.get("rising_rate", 0.04)),
                ranges=ranges,
            )
            self._leader_specs[tag] = list(row.get("leaders", []))
        return self

    def load_province_support(self, game_map, csv_path=DEFAULT_PARTY_SUPPORT_CSV):
        """Give every province party_support {party: percent} and political_control (party id).

        CSV rows set one party's support (and optionally the controlling party); the
        rest of 100% is split evenly among the nation's other parties. Provinces not
        in the file use the parties' base_support."""
        rows = {}
        path = Path(csv_path)
        if path.exists():
            with open(path, newline="", encoding="utf-8") as handle:
                for line_number, row in enumerate(csv.DictReader(handle), start=2):
                    row = {str(k).strip().lower(): v for k, v in row.items() if k}
                    province_id = _to_int(row.get("province_id"))
                    party_id = _to_int(row.get("party_id"))
                    if province_id <= 0 or party_id not in self.parties:
                        print(f"Politics: skipping {path.name} line {line_number}.")
                        continue
                    entry = rows.setdefault(province_id, {"support": {}, "control": 0})
                    entry["support"][party_id] = max(0, min(100, _to_int(row.get("support"))))
                    if _to_int(row.get("control")):
                        entry["control"] = _to_int(row.get("control"))

        for province in getattr(game_map, "provinceObjects", []):
            politics = self.nations.get(getattr(province, "owner", None))
            if politics is None or province.iswater:
                province.party_support = {}
                province.political_control = 0
                continue
            given = dict(rows.get(province.province_id, {}).get("support", {}))
            if not given:
                given = {pid: self.parties[pid].base_support for pid in politics.parties}
            rest = [pid for pid in politics.parties if pid not in given]
            left_over = max(0, 100 - sum(given.values()))
            for pid in rest:
                given[pid] = left_over / len(rest)
            province.party_support = {pid: float(given.get(pid, 0)) for pid in politics.parties}
            control = rows.get(province.province_id, {}).get("control", 0)
            if control not in politics.parties:
                control = max(province.party_support, key=province.party_support.get)
            province.political_control = control

    # --- Setting up people ----------------------------------------------------

    def setup_people(self, people_manager, game_map):
        """Create the parties' leaders and give everyone a party that fits their home."""
        for tag, specs in self._leader_specs.items():
            politics = self.nations[tag]
            for spec in specs:
                party_id = _to_int(spec.get("party"))
                if party_id not in politics.parties:
                    continue
                person = people_manager.create_person(
                    str(spec.get("name", "Leader")), str(spec.get("family", "")),
                    _to_int(spec.get("born"), 1860), _to_int(spec.get("month"), 1), tag,
                    _to_int(spec.get("home"), 1), party_id, _to_int(spec.get("loyalty"), 50),
                    _to_int(spec.get("influence"), 50), _to_int(spec.get("type"), 3),
                    _to_int(spec.get("personality"), 3),
                )
                people_manager.important_people.append(person.id)
                party = self.parties[party_id]
                if not party.leader_id:
                    party.leader_id = person.id
                if spec.get("role") == "head_of_state":
                    politics.head_of_state = person.id

        provinces = {p.province_id: p for p in getattr(game_map, "provinceObjects", [])}
        for person in people_manager.people_list[1:]:
            if person is None or person.id in people_manager.important_people:
                continue
            politics = self.nations.get(person.nation)
            if politics is None:
                person.party = 0
                continue
            if person.Personality == 0:      # the player picks their own party
                if person.party not in politics.parties:
                    person.party = politics.ruling_party
                continue
            support = getattr(provinces.get(person.home), "party_support", {}) or {}
            weights = [max(0.1, support.get(pid, 100 / len(politics.parties))) for pid in politics.parties]
            person.party = random.choices(politics.parties, weights=weights)[0]

    # --- Queries --------------------------------------------------------------

    def party(self, party_id):
        return self.parties.get(party_id)

    def party_name(self, party_id):
        party = self.parties.get(party_id)
        return party.short if party else "None"

    def nation_politics(self, tag):
        return self.nations.get(tag)

    def _people(self):
        sim = self.simulation
        return [p for p in sim.people_manager.people_list[1:] if p is not None and p.alive] if sim else []

    def _person(self, person_id):
        sim = self.simulation
        return sim.people_manager.get_person(person_id) if sim and person_id else None

    def popular_support(self, tag):
        """Population-weighted support of each party across the nation's own provinces."""
        politics = self.nations[tag]
        totals = {pid: 0.0 for pid in politics.parties}
        population = 0
        for province in getattr(self.simulation.game_map, "provinceObjects", []):
            if province.owner != tag or province.iswater:
                continue
            weight = max(1, int(getattr(province, "population", 0) or 0))
            population += weight
            for pid, share in (getattr(province, "party_support", {}) or {}).items():
                if pid in totals:
                    totals[pid] += share * weight
        if population <= 0:
            return {pid: 100 / len(politics.parties) for pid in politics.parties}
        return {pid: value / population for pid, value in totals.items()}

    def elite_support(self, tag):
        """Share of the nation's elite influence each party holds."""
        politics = self.nations[tag]
        totals = {pid: 0.0 for pid in politics.parties}
        for person in self._people():
            if person.nation == tag and person.party in totals and person.type in ELITE_TYPES and person.age >= ADULT_AGE:
                totals[person.party] += max(0, person.influence)
        total = sum(totals.values())
        if total <= 0:
            return {pid: 100 / len(politics.parties) for pid in politics.parties}
        return {pid: value * 100 / total for pid, value in totals.items()}

    def balance_target(self, tag):
        politics = self.nations[tag]
        popular = self.popular_support(tag)
        elite = self.elite_support(tag)
        right = politics.right_party
        government = 100.0 if politics.ruling_party == right else 0.0
        right_share = (POPULAR_WEIGHT * popular.get(right, 0) + ELITE_WEIGHT * elite.get(right, 0)
                       + GOVERNMENT_WEIGHT * government)
        return 2 * right_share - 100

    def tension_change(self, tag):
        """This month's tension change from the range the bar is in."""
        politics = self.nations[tag]
        current = politics.current_range()
        return current.tension if current else 0.0

    # --- Opinions (Crusader Kings style) --------------------------------------

    def opinion_breakdown(self, person, target):
        """[(reason, value)] for what person thinks of target."""
        if person is None or target is None or person.id == target.id:
            return []
        reasons = []
        politics = self.nations.get(person.nation)
        if person.party and person.party == target.party:
            reasons.append(("Same party", 20))
        elif person.party and target.party and politics is not None:
            reasons.append(("Rival party", -int(10 + politics.tension / 5)))
        if politics is not None and target.id == politics.head_of_state:
            if person.party == politics.ruling_party:
                reasons.append(("Our president", 10))
            else:
                reasons.append(("Rival president", -10))
        a, b = person.Personality, target.Personality
        if a and b:
            if a == b:
                reasons.append(("Kindred spirit", 5))
            elif {a, b} == {1, 2}:
                reasons.append(("Clashing temperament", -10))
        for reason, value, _months in person.opinion_modifiers.get(target.id, []):
            reasons.append((reason, value))
        return reasons

    def joins_rising(self, person, rebel_leader, head_of_state):
        """Would this person side with the rebel leader over the head of state?

        Opinion of each leader decides, but loyalty to the state holds people back:
        every point of loyalty above 50 counts 1.5 against rising (below 50, for it)."""
        score = self.opinion(person, rebel_leader) - self.opinion(person, head_of_state)
        score -= (person.loyalty - 50) * 1.5
        return score > 0

    def opinion(self, person, target):
        total = sum(value for _, value in self.opinion_breakdown(person, target))
        return max(-OPINION_MODIFIER_LIMIT, min(OPINION_MODIFIER_LIMIT, total))

    @staticmethod
    def add_opinion_modifier(person, target_id, reason, value, months=12):
        person.opinion_modifiers.setdefault(target_id, []).append([reason, int(value), int(months)])

    def _decay_opinion_modifiers(self, people):
        for person in people:
            for target_id in list(person.opinion_modifiers):
                kept = []
                for reason, value, months in person.opinion_modifiers[target_id]:
                    if months > 1:
                        kept.append([reason, value, months - 1])
                if kept:
                    person.opinion_modifiers[target_id] = kept
                else:
                    del person.opinion_modifiers[target_id]

    # --- Monthly tick ---------------------------------------------------------

    def add_log(self, tag, message):
        sim = self.simulation
        date = f"{sim.current_day} {sim.current_month}/{sim.current_year}" if sim else ""
        self.log.append((date, tag, message))
        del self.log[:-60]
        print(f"[POLITICS][{tag}] {message}")

    def loyalty_target(self, person, politics):
        if person.party == politics.ruling_party:
            return 75
        return max(0, 50 - politics.tension * 0.4)

    def monthly_tick(self):
        people = self._people()
        for tag, politics in self.nations.items():
            target = self.balance_target(tag)
            politics.last_target = target
            if politics.civil_war is None:
                before = politics.current_range()
                drift = (target - politics.balance) * BALANCE_DRIFT + random.uniform(-BALANCE_NOISE, BALANCE_NOISE)
                politics.balance = max(-100.0, min(100.0, politics.balance + drift))
                politics.tension = max(0.0, min(100.0, politics.tension + self.tension_change(tag)))
                after = politics.current_range()
                if before is not after and after is not None:
                    self.add_log(tag, f"Balance of power: {after.name}.")

            for person in people:
                if person.nation != tag or person.Personality == 0 or person.age < ADULT_AGE:
                    continue
                if person.party not in politics.parties:
                    continue
                goal = self.loyalty_target(person, politics)
                person.loyalty = int(round(person.loyalty + (goal - person.loyalty) * LOYALTY_DRIFT))

            if politics.civil_war is None:
                self._check_revolt(tag, politics)
        self._decay_opinion_modifiers(people)

    def _check_revolt(self, tag, politics):
        if politics.tension < politics.revolt_tension:
            return
        for party_id in politics.opposition():
            leader = self._person(self.parties[party_id].leader_id)
            if leader is None or not leader.alive or leader.Personality == 0:
                continue
            chance = REVOLT_CHANCE_BY_PERSONALITY.get(leader.Personality, 15)
            chance += (politics.tension - politics.revolt_tension) / 2
            if random.uniform(0, 100) < chance:
                self.add_log(tag, f"{leader.name} {leader.familyName} calls the {self.parties[party_id].short} to arms!")
                if self.simulation is not None:
                    self.simulation.start_civil_war(tag, party_id)
                return
