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
  * Parties hold factions (Uruguay: Batllistas, the army faction, ...). Faction mates
    like each other, and a faction's militancy pushes its members toward or away
    from a rising.
  * The player acts on people (approach, talk, convert, recruit to their faction):
    see CHARACTER_ACTIONS.
  * When tension passes a nation's revolt_tension, the opposition leader may rise.
    Whether they do depends on their personality. The rising itself is
    Simulation.start_civil_war.

Data: QgizFiles/politics.json (parties, nations, leaders, ranges) and
QgizFiles/party_support.csv (support and control of each province). Both are
meant to be edited to mod the game.
"""

from gamePaths import PROJECT_DIR
import csv
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from savegame import Saveable
from government import GovernmentMixin
from elections import ElectionsMixin

DATA_DIR = PROJECT_DIR / "QgizFiles"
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

# What the player can do with a person. cooldown is in days; chances are percent.
# How each personality takes being approached or courted: opportunists are easy, hotheads aren't.
PERSONALITY_RECEPTIVENESS = {1: -10, 2: -5, 3: 5, 4: 15}
# ap: action points spent; ip: influence points spent.
CHARACTER_ACTIONS = {
    "talk": {"label": "Talk", "cooldown": 7, "ap": 1, "ip": 0,
             "text": "Learn what they think. Raises what you know about them."},
    "approach": {"label": "Approach", "cooldown": 30, "ap": 1, "ip": 0,
                 "text": "Try to win their friendship: a lasting boost to their opinion of you."},
    "convert": {"label": "Convert party", "cooldown": 90, "ap": 1, "ip": 25,
                "text": "Ask them to join your party. Depends on their opinion of you, party loyalty and personality."},
    "recruit": {"label": "Invite to faction", "cooldown": 60, "ap": 1, "ip": 10,
                "text": "Ask a member of your party to join your faction."},
}

# Lobbying the party leader is an ongoing activity: while it's on, it costs action points
# every day and brings in influence every day, and the leader thinks better of you.
LOBBY_LEADER_AP_PER_DAY = 0.8
LOBBY_LEADER_IP_BASE = 1.0
LOBBY_LEADER_IP_PER_POLITICS = 1 / 40   # politics 40 -> +1 a day on top of the base
LOBBY_LEADER_OPINION = 15

# Other characters act too. Each month an adult politician, agitator or notable acts with this
# chance (faction leaders with FACTION_LEADER_ACT_CHANCE). They never touch the army.
NPC_ACTOR_TYPES = (3, 4, 5)
NPC_ACT_CHANCE = 0.12
FACTION_LEADER_ACT_CHANCE = 0.6
NPC_SAMPLE = 8                # candidates an actor weighs before picking a target
NPC_MIN_CHANCE = 25           # they don't bother with long shots
# Agitators want tension as high as it will go. They act more often than others: each month
# they stir things up (tension rises with their influence), and past RIOT_MIN_TENSION a
# well-known one may raise a riot in their home province. Getting caught costs them.
AGITATOR_ACT_CHANCE = 0.5
AGITATE_TENSION = 0.25        # + influence / 200 tension a success
NOTORIETY = 1                 # influence an agitator gains each time they're heard
RIOT_MIN_TENSION = 50
RIOT_MIN_INFLUENCE = 30
RIOT_CHANCE = 0.15            # of an agitator's act, once tension and influence allow
RIOT_TENSION = 3
RIOT_LOYALTY = -5             # to everyone living in the province
RIOT_SUPPORT = 2              # their party gains support in the province
ARREST_CHANCE = 0.25          # of a failed agitation
ARREST_INFLUENCE = -10
# Politicians want to keep their power: first their standing with their leaders and their
# influence, then, once secure, they calm things down.
POLITICIAN_ACT_CHANCE = 0.2
SECURE_INFLUENCE = 60         # influence at which a politician feels secure
SECURE_OPINION = 30           # their party leader's opinion of them at which they feel secure
PATRONAGE_INFLUENCE = (1, 3)  # influence a successful favour-trading month brings
CALM_TENSION = 0.1            # + influence / 400 tension a success takes away

# Dismissing (relieving) a commander of another faction: that faction resents you, tension rises.
DISMISSAL_OPINION = -10
DISMISSAL_TENSION = 2

# Action points: refill daily with political skill, up to a cap.
AP_BASE_PER_DAY = 0.5
AP_PER_POLITICS = 1 / 50      # politics 50 -> +1 a day
AP_MAX = 10
# Influence points a day = the political skill of your faction's members / IP_POLITICS_DIVISOR
#   + your faction's share of the nation's influence (0-1) x IP_SIZE_SCALE x your party leader's
#     regard for you: (their opinion of you + 100) / 100, so 0x to 2x.
IP_POLITICS_DIVISOR = 4000
IP_SIZE_SCALE = 6
# A faction holding more than this share of the nation's influence is resented by the others:
# -1 opinion per point of share above it, from members of every other faction.
FACTION_DOMINANCE = 0.35
# Campaigning: spend influence to move the balance of power toward your party.
CAMPAIGN_COST = 50
CAMPAIGN_SHIFT = 4
CAMPAIGN_BOOST_MAX = 20       # support a party's campaigns can add before an election
# Party leaders campaign on their own (free for them), each month with LEADER_CAMPAIGN_CHANCE.
# Any campaign may stir things up: CAMPAIGN_TENSION_CHANCE of +CAMPAIGN_TENSION tension.
LEADER_CAMPAIGN_CHANCE = 0.3
CAMPAIGN_TENSION_CHANCE = 0.4
CAMPAIGN_TENSION = 3
# Below this much knowledge, a person's loyalties are hidden (faction mates and public figures are known).
KNOWN_INFO = 25
# Knowledge (0-100) the player has of someone: what they learned talking (People.playerInfo)
# plus what comes from where the person stands. Each stat on the sheets shows from its threshold.
KNOWLEDGE_SAME_FACTION = 60     # you know your faction mates well
KNOWLEDGE_PUBLIC_FIGURE = 40    # leaders and the very influential are in the papers
KNOWLEDGE_YOUR_COMMAND = 35     # officers serving in your own unit (your staff)
KNOWLEDGE_SAME_HOME = 15        # people from your home province
PUBLIC_INFLUENCE = 60           # influence from which someone is a public figure
REVEAL = {
    "party": 10, "influence": 10, "skills_rough": 20, "opinion": 25, "faction": 40,
    "personality": 35, "skills": 50, "loyalty": 50, "work_ethic": 60, "opinion_reasons": 50,
    "thinks_of": 60,
}
# Share of people in no faction, by type (0 spy, 1 army, 2 engineer, 3 politician, 4 revolutionary, 5 nepo).
UNALIGNED_SHARE = {0: 0.5, 1: 0.35, 2: 0.45, 3: 0.1, 4: 0.2, 5: 0.25}


@dataclass
class Party(Saveable):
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
    abstains: bool = False    # stays out of elections (Argentina's UCR): no seats, more tension


@dataclass
class Faction(Saveable):
    id: int
    party: int
    name: str
    color: tuple
    militancy: int = 0            # added to a member's wish to join a rising of their party
    weights: dict = field(default_factory=dict)   # person type -> how likely that type joins
    text: str = ""
    leader_id: int = 0
    navy: bool = False            # the navy's own faction: naval officers join it, nobody else


@dataclass
class ActionResult:
    success: bool
    message: str


@dataclass
class BalanceRange(Saveable):
    name: str
    min: float
    max: float
    tension: float = 0.0
    text: str = ""

    def holds(self, balance):
        return self.min <= balance <= self.max


@dataclass
class NationPolitics(Saveable):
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
    own_rolls: bool = False           # setup rolls on each person's own seed (government.py)
    houses: dict = field(default_factory=dict)       # house key -> seats and terms (government.py)
    ministries: dict = field(default_factory=dict)   # ministry key -> minister's person id
    campaign_boost: dict = field(default_factory=dict)  # party id -> support added at the next election
    coalition: list = field(default_factory=list)       # other parties in the government (a peace's power sharing)
    campaigners: list = field(default_factory=list)     # [district key, party id, person id] (elections.py)
    presidency: dict = field(default_factory=dict)      # term, next and last presidential election (elections.py)
    junta: object = None                                # {leader, members, since} after a long coup (coups.py)
    general_election: object = None                     # [year, month] of the election a short coup promised
    interim: object = None                              # {leader, since, support, ...} until a short coup's election (junta.py)

    def after_load(self, ctx=None):
        for name in ("junta", "general_election", "interim"):
            if not hasattr(self, name):
                setattr(self, name, None)
        for name, default in (("own_rolls", False), ("houses", {}), ("ministries", {}),
                              ("campaign_boost", {}), ("coalition", []),
                              ("campaigners", []), ("presidency", {})):
            if not hasattr(self, name) or getattr(self, name) is None:
                setattr(self, name, type(default)(default))

    @property
    def left_party(self):
        return self.parties[0]

    @property
    def right_party(self):
        return self.parties[-1]

    def side_of(self, party_id):
        """Which end of the bar the party pulls toward: the parties in government toward the
        executive (-1), the others toward parliament (+1); 0 for no party of ours."""
        if party_id not in self.parties:
            return 0
        if party_id == self.ruling_party or party_id in (self.coalition or []):
            return -1
        return 1

    def current_range(self):
        for balance_range in self.ranges:
            if balance_range.holds(self.balance):
                return balance_range
        return None

    def opposition(self):
        return [p for p in self.parties if p != self.ruling_party]


def _to_int(value, default=0):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


@dataclass
class War(Saveable):
    SAVE_KIND = "war"

    id: int
    name: str
    side_a: list                      # nation tags
    side_b: list
    kind: str = "war"                 # "civil" for a party's rising
    started: tuple = (0, 0, 0)        # (year, month, day)
    nation: str = ""                  # civil war: the nation that split
    party_id: int = 0                 # civil war: the party that rose
    active: bool = True
    start_holdings: dict = field(default_factory=dict)   # root tag -> provinces held when it entered
    interventions: list = field(default_factory=list)    # (major, side leader, date)
    ended: str = ""
    terms: list = field(default_factory=list)            # peace terms it ended with
    leaders: dict = field(default_factory=dict)          # tag -> person id leading that side (a rising's leader)
    winner: str = ""                                     # the winning side's leader tag once over ('' for a white peace)

    def sides_of(self, tag):
        if tag in self.side_a:
            return self.side_a, self.side_b
        if tag in self.side_b:
            return self.side_b, self.side_a
        return None


class PoliticsManager(GovernmentMixin, ElectionsMixin, Saveable):
    SAVE_KIND = "politics"
    NOT_SAVED = {
        "_leader_specs": "static leader rows from politics.json, read by every new game",
        "_player_factions": "static start factions from politics.json, read by every new game",
        "_gov_specs": "static houses and ministries from politics.json, read by every new game",
    }

    def save_key(self):
        return "politics"

    def after_load(self, ctx=None):
        """A save from before the government (government.py) gets its houses and cabinet now."""
        if not hasattr(self, "_faction_shares"):
            self._faction_shares = None
        for tag in sorted(self.nations):
            politics = self.nations[tag]
            politics.after_load(ctx)
            spec = (getattr(self, "_gov_specs", None) or {}).get(tag) or {}
            if not politics.houses and not politics.ministries and (spec.get("legislature") or spec.get("ministries")):
                self.setup_government(only=tag)

    def __init__(self, simulation=None):
        self.simulation = simulation
        self.debug_eye = False       # debug EYE: the player knows everything about everyone
        self.parties = {}            # id -> Party
        self.factions = {}           # id -> Faction
        self._player_factions = {}   # tag -> the faction the player starts in
        self.nations = {}            # tag -> NationPolitics
        self.log = []                # (date text, nation tag, message), newest last
        self._leader_specs = {}      # tag -> leader rows from politics.json
        self._gov_specs = {}         # tag -> {"legislature", "ministries", "start_ministries"} from politics.json
        self._faction_shares = None  # {faction id: share of its nation's influence}, rebuilt on demand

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
                abstains=bool(row.get("abstains", False)),
            )
            if party.id <= 0 or party.id in self.parties:
                print(f"Politics: skipping party row {row} (missing or repeated id).")
                continue
            self.parties[party.id] = party

        for row in data.get("factions", []):
            faction = Faction(
                id=_to_int(row.get("id")),
                party=_to_int(row.get("party")),
                name=str(row.get("name", "")).strip(),
                color=tuple(row.get("color", (200, 200, 200))),
                militancy=_to_int(row.get("militancy")),
                weights={_to_int(k): float(v) for k, v in (row.get("weights") or {}).items()},
                text=str(row.get("text", "")).strip(),
                navy=bool(row.get("navy", False)),
            )
            if faction.id <= 0 or faction.id in self.factions or faction.party not in self.parties:
                print(f"Politics: skipping faction row {row} (bad id or party).")
                continue
            self.factions[faction.id] = faction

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
                own_rolls=bool(row.get("own_rolls", False)),
            )
            self._leader_specs[tag] = list(row.get("leaders", []))
            self._gov_specs[tag] = {"legislature": dict(row.get("legislature") or {}),
                                    "ministries": list(row.get("ministries") or []),
                                    "start_ministries": dict(row.get("start_ministries") or {}),
                                    "presidency": dict(row.get("presidency") or {})}
            self._player_factions[tag] = _to_int(row.get("player_faction"))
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
            politics = self.politics_of(getattr(province, "owner", None))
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
            # A nation marked own_rolls makes its leaders on a seed of its own and puts the
            # game's random numbers back, so adding its politics changes nothing else.
            saved_state = random.getstate() if politics.own_rolls else None
            if saved_state is not None:
                random.seed(f"leaders-{tag}")
            self._create_leaders(people_manager, politics, specs)
            if saved_state is not None:
                random.setstate(saved_state)
        self._setup_parties(people_manager, game_map)

    def _create_leaders(self, people_manager, politics, specs):
        tag = politics.tag
        for spec in specs:
            party_id = _to_int(spec.get("party"))
            if party_id not in politics.parties:
                continue
            person = people_manager.create_person(
                str(spec.get("name", "Leader")), str(spec.get("family", "")),
                _to_int(spec.get("born"), 1860), _to_int(spec.get("month"), 1), str(spec.get("nation") or tag),
                _to_int(spec.get("home"), 1), party_id, _to_int(spec.get("loyalty"), 50),
                _to_int(spec.get("influence"), 50), _to_int(spec.get("type"), 3),
                _to_int(spec.get("personality"), 3),
                gender=str(spec.get("gender", "m")),
            )
            people_manager.important_people.append(person.id)
            person.party_loyalty = 100
            faction_id = _to_int(spec.get("faction"))
            if self.factions.get(faction_id) is not None and self.factions[faction_id].party == party_id:
                person.faction = faction_id
                if not self.factions[faction_id].leader_id:
                    self.factions[faction_id].leader_id = person.id
            party = self.parties[party_id]
            if not party.leader_id:
                party.leader_id = person.id
            if spec.get("role") == "head_of_state":
                politics.head_of_state = person.id

    def _setup_parties(self, people_manager, game_map):
        provinces = {p.province_id: p for p in getattr(game_map, "provinceObjects", [])}
        for person in people_manager.people_list[1:]:
            if person is None or person.id in people_manager.important_people:
                continue
            politics = self.politics_of(person.nation)
            if politics is None:
                person.party = 0
                continue
            if person.Personality == 0:      # the player picks their own party
                if person.party not in politics.parties:
                    person.party = politics.ruling_party
                own = self.factions.get(person.faction)
                start = self.factions.get(self._player_factions.get(politics.tag, 0))
                if own is not None and own.party == person.party:
                    pass                     # set by player_characters.json
                elif start is not None and start.party == person.party:
                    person.faction = start.id
                else:
                    person.faction = self.pick_faction(person, aligned=True)
                continue
            support = getattr(provinces.get(person.home), "party_support", {}) or {}
            weights = [max(0.1, support.get(pid, 100 / len(politics.parties))) for pid in politics.parties]
            # A nation marked own_rolls rolls on each person's own seed, so adding its politics
            # takes nothing from the game's random numbers.
            rng = random.Random(f"party-{person.id}-{person.name}") if politics.own_rolls else random
            person.party = rng.choices(politics.parties, weights=weights)[0]
            person.faction = self.pick_faction(person, rng=rng)

        # The player may lead their faction (player_characters.json "leads_faction").
        player = people_manager.get_player()
        if player is not None and getattr(player, "leads_faction", False):
            faction = self.factions.get(player.faction)
            if faction is not None:
                faction.leader_id = player.id
        # Factions without a named leader follow their most influential member.
        for faction in self.factions.values():
            if faction.leader_id:
                continue
            members = [p for p in people_manager.people_list[1:]
                       if p is not None and p.faction == faction.id and p.Personality != 0 and p.age >= ADULT_AGE]
            if members:
                faction.leader_id = max(members, key=lambda p: p.influence).id

    def pick_faction(self, person, party_id=None, aligned=False, rng=None):
        """A faction of the person's party (or party_id), weighted by their type. 0 if the party has
        none, or (unless aligned) for the share of their type that stays out of factions.
        rng: the generator to roll with (the game's random by default)."""
        rng = rng or random
        party_id = person.party if party_id is None else party_id
        if not aligned and rng.random() < UNALIGNED_SHARE.get(person.type, 0.3):
            return 0
        options = [f for f in self.factions.values() if f.party == party_id and not getattr(f, "navy", False)]
        if not options:
            return 0
        weights = [max(0.01, f.weights.get(person.type, 1.0)) for f in options]
        return rng.choices(options, weights=weights)[0].id

    def faction(self, faction_id):
        return self.factions.get(faction_id)

    def faction_name(self, faction_id):
        faction = self.factions.get(faction_id)
        return faction.name if faction else "-"

    def party_factions(self, party_id):
        return [f for f in self.factions.values() if f.party == party_id]

    # --- Queries --------------------------------------------------------------

    def party(self, party_id):
        return self.parties.get(party_id)

    def party_name(self, party_id):
        party = self.parties.get(party_id)
        return party.short if party else "None"

    def country_of(self, tag):
        """The country a nation tag belongs to (a state or province counts with its nation:
        Corrientes with Argentina)."""
        sim = self.simulation
        root = getattr(sim, "_get_root_nation_tag", None) if sim is not None else None
        return root(tag) if root is not None and tag else tag

    def politics_of(self, tag):
        """The NationPolitics a nation tag answers to: its own, or its country's."""
        politics = self.nations.get(tag)
        return politics if politics is not None or not tag else self.nations.get(self.country_of(tag))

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
            if self.country_of(province.owner) != tag or province.iswater:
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
            if self.country_of(person.nation) == tag and person.party in totals and person.type in ELITE_TYPES and person.age >= ADULT_AGE:
                totals[person.party] += max(0, person.influence)
        total = sum(totals.values())
        if total <= 0:
            return {pid: 100 / len(politics.parties) for pid in politics.parties}
        return {pid: value * 100 / total for pid, value in totals.items()}

    def balance_target(self, tag):
        """Where the bar heads: executive (-100) to parliament (+100) where the nation has a
        legislature (government.py); else, the old party bar: popular, elite and government
        support of the right party."""
        politics = self.nations[tag]
        if politics.houses:
            return self.legislature_target(tag)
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
        return (current.tension if current else 0.0) + self.exclusion_tension(tag)

    # --- Opinions (Crusader Kings style) --------------------------------------

    def opinion_breakdown(self, person, target):
        """[(reason, value)] for what person thinks of target."""
        if person is None or target is None or person.id == target.id:
            return []
        reasons = []
        politics = self.politics_of(person.nation)
        if person.party and person.party == target.party:
            reasons.append(("Same party", 20))
            if person.faction and person.faction == target.faction:
                reasons.append(("Same faction", 15))
                faction = self.factions.get(person.faction)
                if faction is not None and faction.leader_id == target.id:
                    reasons.append(("Our faction's leader", 10))
        elif person.party and target.party and politics is not None:
            reasons.append(("Rival party", -int(10 + politics.tension / 5)))
        if politics is not None and target.id == politics.head_of_state:
            if person.party == politics.ruling_party:
                reasons.append(("Our president", 10))
            else:
                reasons.append(("Rival president", -10))
        if target.faction and person.faction != target.faction:
            share = self.faction_share(target.faction)
            if share > FACTION_DOMINANCE:
                reasons.append(("Their faction grows too strong", -int(round((share - FACTION_DOMINANCE) * 100))))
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
        faction = self.factions.get(person.faction)
        if faction is not None and faction.party == rebel_leader.party:
            score += faction.militancy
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
        if sim is not None:
            sim.debug_note("log", tag, message)

    def loyalty_target(self, person, politics):
        if person.party == politics.ruling_party:
            return 75
        return max(0, 50 - politics.tension * 0.4)

    def monthly_tick(self):
        self._faction_shares = None
        people = self._people()
        for tag, politics in self.nations.items():
            self.government_month(tag)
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
                if self.country_of(person.nation) != tag or person.Personality == 0 or person.age < ADULT_AGE:
                    continue
                if person.party not in politics.parties:
                    continue
                goal = self.loyalty_target(person, politics)
                person.loyalty = int(round(person.loyalty + (goal - person.loyalty) * LOYALTY_DRIFT))

            if politics.civil_war is None:
                self._check_revolt(tag, politics)
            self.npc_actions(tag, people)
            self.leader_campaigns(tag)
        self._decay_opinion_modifiers(people)

    def _check_revolt(self, tag, politics):
        if politics.tension < politics.revolt_tension:
            return
        for party_id in politics.opposition():
            if not self.parties[party_id].rebel_tag:
                continue                     # a party with no rising in it (Argentina's Socialists)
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

    # --- Faction strength -------------------------------------------------------

    def faction_strengths(self, tag):
        """{faction id: summed influence of its adult members} for one nation."""
        strengths = {f.id: 0 for f in self.factions.values()
                     if self.parties[f.party].nation == tag}
        for person in self._people():
            if self.country_of(person.nation) == tag and person.faction in strengths and person.age >= ADULT_AGE:
                strengths[person.faction] += max(0, person.influence)
        return strengths

    def faction_share(self, faction_id):
        """A faction's share (0-1) of its nation's faction influence."""
        if self._faction_shares is None:
            shares = {}
            for tag in self.nations:
                strengths = self.faction_strengths(tag)
                total = sum(strengths.values())
                for fid, value in strengths.items():
                    shares[fid] = value / total if total else 0.0
            self._faction_shares = shares
        return self._faction_shares.get(faction_id, 0.0)

    def _factions_changed(self):
        self._faction_shares = None

    # --- Action and influence points ---------------------------------------------

    @staticmethod
    def ap_per_day(person):
        return AP_BASE_PER_DAY + person.skill_politics * AP_PER_POLITICS

    def faction_politics_points(self, faction_id):
        """Summed political skill of a faction's adult members."""
        return sum(p.skill_politics for p in self._people()
                   if p.faction == faction_id and p.age >= ADULT_AGE)

    def ip_breakdown(self, person):
        """(from members' political skill, from faction size x party leader's regard, regard opinion)."""
        if not person.faction or self.politics_of(person.nation) is None:
            return 0.0, 0.0, 0
        skill_part = self.faction_politics_points(person.faction) / IP_POLITICS_DIVISOR
        party = self.parties.get(person.party)
        leader = self._person(party.leader_id) if party is not None else None
        regard_opinion = 0
        if leader is not None and leader.id != person.id:
            regard_opinion = self.opinion(leader, person)
        regard = max(0.0, min(2.0, (regard_opinion + 100) / 100))
        size_part = self.faction_share(person.faction) * IP_SIZE_SCALE * regard
        return skill_part, size_part, regard_opinion

    def ip_per_day(self, person):
        """Influence a day: members' political skill + faction size x the party leader's regard for you."""
        skill_part, size_part, _ = self.ip_breakdown(person)
        sim = self.simulation
        extra = sim.state_ip_per_day(person) if hasattr(sim, "state_ip_per_day") else 0.0   # statePolitics
        return skill_part + size_part + extra

    # --- Lobbying the party leader (ongoing) ----------------------------------------

    def lobby_leader_ip(self, person):
        return LOBBY_LEADER_IP_BASE + person.skill_politics * LOBBY_LEADER_IP_PER_POLITICS

    def party_leader_of(self, person):
        party = self.parties.get(person.party)
        leader = self._person(party.leader_id) if party is not None else None
        return leader if leader is not None and leader.id != person.id and leader.alive else None

    def set_lobbying_leader(self, person, on):
        person.lobbying_leader = bool(on) and self.party_leader_of(person) is not None
        return person.lobbying_leader

    def _lobby_leader_day(self, person):
        """One day of lobbying the party leader: pay action points, earn influence, keep their favour."""
        leader = self.party_leader_of(person)
        if leader is None:
            person.lobbying_leader = False
            return
        if person.action_points < LOBBY_LEADER_AP_PER_DAY:
            return                                   # no points today: the work waits
        person.action_points -= LOBBY_LEADER_AP_PER_DAY
        person.influence_points += self.lobby_leader_ip(person)
        mods = leader.opinion_modifiers.setdefault(person.id, [])
        for mod in mods:
            if mod[0] == "Lobbies on my behalf":
                mod[2] = 2                           # fades a month or two after you stop
                return
        mods.append(["Lobbies on my behalf", LOBBY_LEADER_OPINION, 2])

    def daily_tick(self):
        """The player's points refill, ongoing activities run."""
        sim = self.simulation
        player = sim.people_manager.get_player() if sim is not None else None
        if player is None or not player.alive:
            return
        player.action_points = min(AP_MAX, player.action_points + self.ap_per_day(player))
        player.influence_points += self.ip_per_day(player)
        if getattr(player, "lobbying_leader", False):
            self._lobby_leader_day(player)
        self._run_ongoing(player)

    def campaign(self, person, roll=None):
        """Campaign for the person's party: CAMPAIGN_SHIFT more support everywhere at the next
        election (where the nation has a legislature; else the bar moves toward the party). The
        player pays CAMPAIGN_COST influence; party leaders campaign for free. Tension may rise."""
        politics = self.politics_of(person.nation)
        is_player = person.Personality == 0
        if politics is None or politics.side_of(person.party) == 0:
            return ActionResult(False, "You have no party to campaign for.")
        if politics.civil_war is not None:
            return ActionResult(False, "Nobody campaigns in a civil war.")
        if is_player and person.influence_points < CAMPAIGN_COST:
            return ActionResult(False, f"Campaigning needs {CAMPAIGN_COST} influence.")
        if is_player:
            person.influence_points -= CAMPAIGN_COST
        who = "You campaign" if is_player else f"{person.name} {person.familyName} campaigns"
        message = f"{who} for the {self.party_name(person.party)}."
        if politics.houses:
            boost = politics.campaign_boost
            boost[person.party] = min(CAMPAIGN_BOOST_MAX, boost.get(person.party, 0) + CAMPAIGN_SHIFT)
            message += f" +{CAMPAIGN_SHIFT}% support at the next election."
        else:
            politics.balance = max(-100.0, min(100.0, politics.balance + CAMPAIGN_SHIFT * politics.side_of(person.party)))
        if (roll if roll is not None else random.random()) < CAMPAIGN_TENSION_CHANCE:
            politics.tension = min(100.0, politics.tension + CAMPAIGN_TENSION)
            message += f" Tempers flare: tension +{CAMPAIGN_TENSION}."
        self.add_log(person.nation, message)
        return ActionResult(True, message)

    def leader_campaigns(self, tag):
        """Each party leader may campaign this month. Returns the results."""
        politics = self.nations.get(tag)
        if politics is None or politics.civil_war is not None:
            return []
        results = []
        for party_id in politics.parties:
            party = self.parties.get(party_id)
            leader = self._person(party.leader_id) if party is not None else None
            if leader is None or not leader.alive or leader.Personality == 0:
                continue
            if random.random() < LEADER_CAMPAIGN_CHANCE:
                results.append(self.campaign(leader))
                if self.simulation is not None:
                    result = results[-1]
                    self.simulation.debug_note("act", tag, f"{leader.name} {leader.familyName} ({leader.id}) campaigns: "
                                                           f"{getattr(result, 'message', '')}")
        return results

    # --- Ongoing ("keep at it") actions ----------------------------------------------

    def is_ongoing(self, person, action, target_id):
        return any(o["action"] == action and o["target"] == target_id for o in getattr(person, "ongoing", []))

    def set_ongoing(self, person, action, target_id, on):
        """Keep trying an action on someone until it works (or stops making sense)."""
        person.ongoing = [o for o in getattr(person, "ongoing", [])
                          if not (o["action"] == action and o["target"] == target_id)]
        if on and action in CHARACTER_ACTIONS:
            person.ongoing.append({"action": action, "target": target_id})

    def _ongoing_done(self, action, actor, target, result):
        if action == "talk":
            return self.knows(actor, target) and target.playerInfo >= 60
        return result.success

    def _run_ongoing(self, person):
        for entry in list(getattr(person, "ongoing", [])):
            action, target = entry["action"], self._person(entry["target"])
            if target is None or not target.alive:
                person.ongoing.remove(entry)
                continue
            ok, why = self.action_available(action, person, target)
            if not ok:
                waiting = self.action_cooldown(action, target) > 0 or "point" in why or "influence" in why
                if not waiting:                       # no longer possible: drop it
                    person.ongoing.remove(entry)
                    self.add_log(person.nation, f"You stop trying to {CHARACTER_ACTIONS[action]['label'].lower()} "
                                                f"{target.name} {target.familyName}: {why}")
                continue
            result = self.do_action(action, person, target)
            if self._ongoing_done(action, person, target, result) and entry in person.ongoing:
                person.ongoing.remove(entry)

    # --- Other characters' politics --------------------------------------------------

    def npc_actions(self, tag, people=None):
        """A month of politicking by the nation's characters (not the player)."""
        politics = self.nations.get(tag)
        if politics is None:
            return []
        people = [p for p in (people if people is not None else self._people())
                  if self.country_of(p.nation) == tag and p.Personality != 0 and p.age >= ADULT_AGE and p.party in politics.parties]
        if not people:
            return []
        leaders = {f.leader_id for f in self.factions.values()}
        done = []
        for actor in people:
            is_leader = actor.id in leaders
            if not is_leader and actor.type not in NPC_ACTOR_TYPES:
                continue
            chance = (FACTION_LEADER_ACT_CHANCE if is_leader else AGITATOR_ACT_CHANCE if actor.type == 4
                      else POLITICIAN_ACT_CHANCE if actor.type == 3 else NPC_ACT_CHANCE)
            if random.random() >= chance:
                continue
            choice = self._npc_choose(actor, people, is_leader, politics)
            if choice is None:
                continue
            action, target = choice
            if target is None:                       # something they do on their own
                done.append((action, actor, None, getattr(self, f"_solo_{action}")(actor, politics)))
                continue
            done.append((action, actor, target, self._npc_act(action, actor, target)))
        if done:
            self._factions_changed()
        if self.simulation is not None:
            for action, actor, target, result in done:
                who = f"{actor.name} {actor.familyName} ({actor.id})"
                whom = f" -> {target.name} {target.familyName} ({target.id})" if target is not None else ""
                outcome = "ok" if getattr(result, "success", False) else "failed"
                self.simulation.debug_note("act", tag, f"{who} {action}{whom}: {outcome}. {getattr(result, 'message', '')}")
        return done

    def _npc_choose(self, actor, people, is_leader, politics):
        """(action, target) an actor goes for this month, or None."""
        sample = random.sample(people, min(NPC_SAMPLE, len(people)))
        if is_leader:
            options = [p for p in sample if p.party == actor.party and p.faction != actor.faction
                       and not self.leaders_of(p)]
            action = "recruit"
        elif actor.type == 4:
            if politics.civil_war is not None:
                return None                  # the war they wanted is here
            if (politics.tension >= RIOT_MIN_TENSION and actor.influence >= RIOT_MIN_INFLUENCE
                    and random.random() < RIOT_CHANCE):
                return "riot", None
            return "agitate", None
        elif actor.type == 3 and not is_leader:
            return self._politician_choice(actor, politics)
        elif actor.Personality in (1, 4):
            options = [p for p in sample if p.party != actor.party and not self.leaders_of(p)]
            action = "convert"
            if politics.civil_war is not None:
                return None                  # in a civil war people pick sides, not parties
        else:
            leader = self.party_leader_of(actor)
            faction = self.factions.get(actor.faction)
            faction_leader = self._person(faction.leader_id) if faction is not None else None
            options = [p for p in (leader, faction_leader) if p is not None and p.id != actor.id and p.Personality != 0]
            action = "approach"
        if not options:
            return None
        best = max(options, key=lambda p: self.action_chance(action, actor, p))
        if action != "approach" and self.action_chance(action, actor, best) < NPC_MIN_CHANCE:
            return None
        return action, best

    def _politician_choice(self, actor, politics):
        """Power first: their leader's favour, then their own influence; once secure, calm things."""
        leader = self.party_leader_of(actor)
        if leader is not None and leader.id != actor.id and leader.Personality != 0 \
                and self.opinion(leader, actor) < SECURE_OPINION:
            return "approach", leader
        if actor.influence < SECURE_INFLUENCE:
            return "patronage", None
        if politics.civil_war is None and politics.tension > 0:
            return "calm", None
        return "patronage", None

    @staticmethod
    def _solo_chance(actor):
        return max(5, min(90, int(25 + actor.skill_politics * 0.4 + actor.influence * 0.2)))

    def _solo_agitate(self, actor, politics):
        """An agitator stirs up the streets: tension rises. If it fails they may be arrested."""
        name = f"{actor.name} {actor.familyName}"
        if random.randint(1, 100) <= self._solo_chance(actor):
            rise = AGITATE_TENSION + actor.influence / 200
            politics.tension = min(100.0, politics.tension + rise)
            actor.influence = min(100, actor.influence + NOTORIETY)      # the loud ones become known
            if actor.influence == RIOT_MIN_INFLUENCE:
                self.add_log(actor.nation, f"{name} has become a well-known agitator.")
            return ActionResult(True, f"{name} stirs up the streets (tension +{rise:.1f}).")
        if random.random() < ARREST_CHANCE:
            actor.influence = max(0, actor.influence + ARREST_INFLUENCE)
            head = self._person(politics.head_of_state)
            if head is not None:
                self.add_opinion_modifier(actor, head.id, "Had me arrested", -20, months=24)
            if actor.influence >= 20:
                self.add_log(actor.nation, f"{name} is arrested for agitation.")
            return ActionResult(False, f"{name} is arrested.")
        return ActionResult(False, f"{name}'s speeches fall flat.")

    def _solo_riot(self, actor, politics):
        """A well-known agitator raises a riot at home: tension jumps, locals turn on the
        state, their party gains ground there."""
        name = f"{actor.name} {actor.familyName}"
        sim = self.simulation
        province = sim.game_map.get_province_object_by_id(actor.home) if sim is not None else None
        place = province.name if province is not None else "the capital"
        politics.tension = min(100.0, politics.tension + RIOT_TENSION)
        for person in self._people():
            if person.home == actor.home and person.Personality != 0:
                person.loyalty = max(0, person.loyalty + RIOT_LOYALTY)
        support = getattr(province, "party_support", None) if province is not None else None
        if support and actor.party in support:
            support[actor.party] = min(100, support[actor.party] + RIOT_SUPPORT)
            total = sum(support.values()) or 1
            for pid in support:
                support[pid] = support[pid] * 100 / total
        message = f"Riot in {place}! {name} has the streets up in arms (tension +{RIOT_TENSION})."
        self.add_log(actor.nation, message)
        return ActionResult(True, message)

    def _solo_calm(self, actor, politics):
        """A secure politician brokers calm: tension falls."""
        name = f"{actor.name} {actor.familyName}"
        if random.randint(1, 100) <= self._solo_chance(actor):
            fall = CALM_TENSION + actor.influence / 400
            politics.tension = max(0.0, politics.tension - fall)
            return ActionResult(True, f"{name} brokers calm (tension -{fall:.1f}).")
        return ActionResult(False, f"{name}'s appeals for calm go unheard.")

    def _solo_patronage(self, actor, politics):
        """Trading favours to build their position: influence."""
        name = f"{actor.name} {actor.familyName}"
        if random.randint(1, 100) <= self._solo_chance(actor):
            gain = random.randint(*PATRONAGE_INFLUENCE)
            actor.influence = min(100, actor.influence + gain)
            return ActionResult(True, f"{name} trades favours (influence +{gain}).")
        return ActionResult(False, f"{name}'s favours buy nothing this month.")

    def _npc_act(self, action, actor, target):
        """Characters use the same chances and effects as the player, without points or cooldowns."""
        success = random.randint(1, 100) <= self.action_chance(action, actor, target)
        name = f"{target.name} {target.familyName}"
        result = getattr(self, f"_action_{action}")(actor, target, success, name)
        notable = target.influence >= 60 or actor.influence >= 80
        if success and action in ("convert", "recruit") and notable:
            self.add_log(target.nation, f"{actor.name} {actor.familyName}: {result.message}")
        return result

    # --- Character actions (the People window) --------------------------------

    def _today(self):
        sim = self.simulation
        return sim.tick_count // 24 if sim is not None else 0

    def knows(self, actor, target):
        """Whether actor knows target's private loyalties."""
        if self.debug_eye:
            return True
        if target.id == actor.id or target.playerInfo >= KNOWN_INFO:
            return True
        if actor.faction and actor.faction == target.faction:
            return True
        sim = self.simulation
        return sim is not None and target.id in sim.people_manager.important_people

    def is_public_figure(self, person):
        sim = self.simulation
        return (person.influence >= PUBLIC_INFLUENCE or self.leaders_of(person)
                or (sim is not None and person.id in sim.people_manager.important_people))

    def knowledge(self, actor, target):
        """0-100: how well actor (the player) knows target."""
        if actor is None or target is None or actor.id == target.id or self.debug_eye:
            return 100
        known = int(getattr(target, "playerInfo", 0) or 0)
        floor = 0
        if actor.faction and actor.faction == target.faction:
            floor = max(floor, KNOWLEDGE_SAME_FACTION)
        if self.is_public_figure(target):
            floor = max(floor, KNOWLEDGE_PUBLIC_FIGURE)
        if getattr(actor, "Unit", 0) and getattr(target, "Unit", 0) == actor.Unit:
            floor = max(floor, KNOWLEDGE_YOUR_COMMAND)
        if getattr(actor, "home", None) == getattr(target, "home", None):
            floor = max(floor, KNOWLEDGE_SAME_HOME)
        return min(100, max(known, floor))

    def reveals(self, actor, target, what):
        """Whether actor knows this much about target (see REVEAL)."""
        return self.knowledge(actor, target) >= REVEAL[what]

    # --- What the player sees (windows use these, never the raw numbers) -------

    def _seen_knowledge(self, actor, target, army=False):
        k = self.knowledge(actor, target)
        if army and target.type == 1 and target.rank is not None and actor is not None and target.nation == actor.nation:
            k = max(k, REVEAL["skills_rough"])        # service records
        return k

    def seen_value(self, actor, target, value, what="skills", army=False):
        """The number as the actor knows it: exact, rounded ("~60") for skills known roughly, or None."""
        k = self._seen_knowledge(actor, target, army)
        if k >= REVEAL[what]:
            return int(value)
        if what == "skills" and k >= REVEAL["skills_rough"]:
            return int(round(value / 20) * 20)
        return None

    def view(self, actor, target, value, what="skills", army=False, signed=False):
        """seen_value as text: "57", "~60" or "?"."""
        seen = self.seen_value(actor, target, value, what, army)
        if seen is None:
            return "?"
        exact = self._seen_knowledge(actor, target, army) >= REVEAL[what]
        text = f"{seen:+d}" if signed else str(seen)
        return text if exact else f"~{text}"

    def sort_value(self, actor, target, value, what="skills", army=False):
        """For sorting lists by what the actor can see (unknown last)."""
        seen = self.seen_value(actor, target, value, what, army)
        return -1 if seen is None else seen

    def view_opinion(self, actor, target):
        """Target's opinion of actor as text, or "?" if actor can't read them."""
        if target.Personality == 0 or self.reveals(actor, target, "opinion"):
            return f"{self.opinion(target, actor):+d}"
        return "?"

    def view_faction(self, actor, target):
        """(faction or None, label). Label is the faction's name, "Unaligned" or "?"."""
        if not target.faction:
            return None, "Unaligned" if self.reveals(actor, target, "faction") or self.is_public_figure(target) else "?"
        faction = self.factions.get(target.faction)
        if faction is not None and self.faction_known(actor, target):
            return faction, faction.name
        return None, "?"

    def view_party(self, actor, target):
        """(party or None, label)."""
        party = self.parties.get(target.party)
        if party is None:
            return None, "No party"
        if (target.Personality == 0 or self.reveals(actor, target, "party") or self.faction_known(actor, target)
                and target.faction):
            return party, party.short
        return None, "?"

    def faction_known(self, actor, target):
        """Factions are private: you see one if you know the person well, it's yours,
        or they are a prominent member (its leader, or a public figure)."""
        if actor is None or target is None or actor.id == target.id or not target.faction:
            return True
        if actor.faction == target.faction:
            return True
        faction = self.factions.get(target.faction)
        if faction is not None and faction.leader_id == target.id:
            return True
        return self.is_public_figure(target) or self.reveals(actor, target, "faction")

    def leaders_of(self, person):
        """Faction and party leaders refuse to be talked out of what they lead."""
        if any(p.leader_id == person.id for p in self.parties.values()):
            return True
        return any(f.leader_id == person.id for f in self.factions.values())

    def action_cooldown(self, action, target):
        """Days until the action can be tried on target again (0: now)."""
        last = target.last_action_day.get(action)
        if last is None:
            return 0
        return max(0, CHARACTER_ACTIONS[action]["cooldown"] - (self._today() - last))

    def same_country(self, a, b):
        """Are they of the same country (a state counts with its nation: Rio Grande do Sul with Brazil)?
        Character actions work only on our own people; others can be looked at from a name link."""
        sim = self.simulation
        root = getattr(sim, "_get_root_nation_tag", None) if sim is not None else None
        if root is None:
            return a.nation == b.nation
        return root(a.nation) == root(b.nation)

    def action_available(self, action, actor, target):
        """(can do it, why not)."""
        if action not in CHARACTER_ACTIONS:
            return False, "Unknown action."
        if target is None or actor is None or target.id == actor.id:
            return False, "Pick someone else."
        if not target.alive:
            return False, "They are dead."
        if target.age < ADULT_AGE:
            return False, "Too young for politics."
        if not self.same_country(actor, target):
            return False, "Not one of our people: we can only look."
        if action == "convert":
            if not actor.party or target.party == actor.party:
                return False, "Already in your party."
            if self.politics_of(target.nation) is None or actor.party not in self.politics_of(target.nation).parties:
                return False, "Your party isn't theirs to join."
            if self.leaders_of(target):
                return False, "Leaders don't change party."
        if action == "recruit":
            if not actor.faction:
                return False, "You have no faction."
            if target.party != actor.party:
                return False, "Not in your party."
            if target.faction == actor.faction:
                return False, "Already in your faction."
            if self.leaders_of(target):
                return False, "They lead their own faction."
        wait = self.action_cooldown(action, target)
        if wait:
            return False, f"Tried recently: {wait} more days."
        spec = CHARACTER_ACTIONS[action]
        if actor.action_points < spec["ap"]:
            return False, f"Needs {spec['ap']} action point{'s' if spec['ap'] > 1 else ''}."
        if actor.influence_points < spec["ip"]:
            return False, f"Needs {spec['ip']} influence."
        return True, ""

    def action_chance(self, action, actor, target):
        """Percent chance the action works (talk always does)."""
        if action == "talk":
            return 100
        opinion = self.opinion(target, actor)
        receptive = PERSONALITY_RECEPTIVENESS.get(target.Personality, 0)
        charm = actor.skill_politics / 4
        if action == "approach":
            chance = 50 + opinion / 2 + receptive + charm
        elif action == "convert":
            # Opportunists switch for advantage; the party-loyal and hotheads don't.
            chance = 15 + opinion / 2 + receptive * 1.5 + charm - (target.party_loyalty - 50) * 0.6
        elif action == "recruit":
            faction = self.factions.get(target.faction)
            leader = self._person(faction.leader_id) if faction is not None else None
            tie = self.opinion(target, leader) / 4 if leader is not None else 0
            chance = 35 + opinion / 2 + receptive + charm - tie
        else:
            return 0
        return int(max(2, min(95, round(chance))))

    def do_action(self, action, actor, target, roll=None):
        """Try an action; returns ActionResult. roll (1-100) is for tests."""
        ok, why = self.action_available(action, actor, target)
        if not ok:
            return ActionResult(False, why)
        target.last_action_day[action] = self._today()
        spec = CHARACTER_ACTIONS[action]
        actor.action_points -= spec["ap"]
        actor.influence_points -= spec["ip"]
        chance = self.action_chance(action, actor, target)
        roll = random.randint(1, 100) if roll is None else roll
        success = roll <= chance
        name = f"{target.name} {target.familyName}"
        handler = getattr(self, f"_action_{action}")
        result = handler(actor, target, success, name)
        if action in ("convert", "recruit") and success:
            self._factions_changed()
        if action != "talk":
            self.add_log(target.nation, result.message)
        return result

    def _action_talk(self, actor, target, success, name):
        if actor.Personality == 0:
            target.playerInfo = min(100, target.playerInfo + random.randint(20, 35))
        if self.opinion(target, actor) >= 0:
            self.add_opinion_modifier(target, actor.id, "Good conversation", 5, months=6)
        return ActionResult(True, f"You talk with {name}. {self.read_person(target)}")

    def _action_approach(self, actor, target, success, name):
        if actor.Personality == 0:
            target.playerInfo = min(100, target.playerInfo + 10)
        you = "you" if actor.Personality == 0 else f"{actor.name} {actor.familyName}"
        if success:
            self.add_opinion_modifier(target, actor.id, "Befriended", 20, months=24)
            return ActionResult(True, f"{name} warms to {you}.")
        self.add_opinion_modifier(target, actor.id, "Rebuffed advances", -5, months=6)
        return ActionResult(False, f"{name} keeps {you} at a distance.")

    def _action_convert(self, actor, target, success, name):
        if not success:
            self.add_opinion_modifier(target, actor.id, "Pressured to switch sides", -15, months=12)
            return ActionResult(False, f"{name} refuses to leave the {self.party_name(target.party)}.")
        old_faction = target.faction
        sim = self.simulation
        if sim is not None:
            for person in sim.people_manager.people_list[1:]:
                if old_faction and person is not None and person.faction == old_faction and person.id != target.id:
                    self.add_opinion_modifier(person, target.id, "Turncoat", -30, months=24)
        target.party = actor.party
        target.faction = actor.faction if actor.faction else self.pick_faction(target)
        target.party_loyalty = 40
        self.add_opinion_modifier(target, actor.id, "Brought me over", 10, months=24)
        return ActionResult(True, f"{name} joins the {self.party_name(actor.party)}!")

    def _action_recruit(self, actor, target, success, name):
        if not success:
            self.add_opinion_modifier(target, actor.id, "Poached", -5, months=6)
            return ActionResult(False, f"{name} stays with the {self.faction_name(target.faction)}.")
        target.faction = actor.faction
        self.add_opinion_modifier(target, actor.id, "Brought into the faction", 10, months=24)
        return ActionResult(True, f"{name} joins the {self.faction_name(actor.faction)}.")

    def dismissal_backlash(self, dismissed, by):
        """by relieved dismissed of a command. If they're of another faction, that faction resents it
        and tension rises."""
        if by is None or not dismissed.faction or dismissed.faction == by.faction:
            return False
        for person in self._people():
            if person.faction == dismissed.faction and person.id != by.id:
                self.add_opinion_modifier(person, by.id, "Dismissed one of ours", DISMISSAL_OPINION, months=12)
        politics = self.politics_of(dismissed.nation)
        if politics is not None:
            politics.tension = min(100.0, politics.tension + DISMISSAL_TENSION)
        self.add_log(dismissed.nation, f"The {self.faction_name(dismissed.faction)} resent the dismissal of "
                                       f"{dismissed.name} {dismissed.familyName}.")
        return True

    def read_person(self, person):
        """What a conversation reveals about where someone stands."""
        politics = self.politics_of(person.nation)
        if politics is None or not person.party:
            return "They have little interest in politics."
        parts = []
        if person.party != politics.ruling_party:
            head = self._person(politics.head_of_state)
            rival = self._person(self.parties[person.party].leader_id)
            if head is not None and rival is not None and self.joins_rising(person, rival, head):
                parts.append(f"They would follow {rival.name} {rival.familyName} if it came to arms.")
            else:
                parts.append("They grumble about the government but would not take up arms.")
        elif person.loyalty < 40:
            parts.append("Their loyalty to the government is wearing thin.")
        else:
            parts.append("They stand with the government.")
        if person.party_loyalty < 40:
            parts.append(f"Their heart isn't in the {self.party_name(person.party)}.")
        elif person.party_loyalty > 80:
            parts.append(f"They are {self.party_name(person.party)} to the bone.")
        return " ".join(parts)
