"""Diplomacy: major and small nations, foreign influence, intervention and peace.

* Nations are major (Argentina, Brazil) or small (Uruguay, and the provinces and states,
  which count as small too). The class comes from nations.json ("class").
* In a small nation with parties, majors back factions (politics.json "foreign_influence":
  Brazil backs the Batllistas, Argentina the Saravistas). Each major has an influence there
  (0-100) that drifts every month toward its base plus the power its factions hold.
* In a war, a major's pressure to intervene is its influence plus the crisis: the war itself,
  its side losing, and the other major having gone in. Once pressure reaches the major's
  threshold it joins the war on the side of the party its factions belong to.
* Any side can sue for peace. If the enemy agrees to talk, the two negotiate terms: release
  prisoners, surrender (either side), amnesty, power sharing. The enemy accepts a deal worth
  no more to you than your war score, plus their war weariness and low morale, minus their
  resolve.
* The government handles diplomacy. The player, who serves in the army, only takes it over
  once their faction is the biggest in their party; until then the window only shows it.
* Every week the AI behind each side weighs its position: when its morale is low or it is
  badly outnumbered it sues, offering the best terms the enemy would take (a surrender only
  when desperate). If the enemy is the player and holds diplomacy, the offer comes as an event:
  accept, fight on, or counter-offer (talks open with their terms as a start, and they take
  anything worth no more to you than their own offer was).
* A small nation at war can ask the major backing its side for arms. If the major's pressure
  is high enough it sends rifles and ammo, landed in a province on their shared border (or,
  with no border, by ship once shipping exists).
* Treaties (access, basing rights, alliances, claims) are in treaties.py, regime change in
  regimes.py, both mixed in here.
* Every attempt (talks, offers, deals, interventions, arms requests) goes into history;
  the debug console's DIPLOLOG shows it.
"""
import json
from pathlib import Path

from events import Event, EventOption
from politics import DEFAULT_POLITICS_JSON
from savegame import Saveable
from treaties import TreatyMixin
from regimes import RegimeMixin

MAJOR, MINOR = "major", "minor"

# Influence.
INFLUENCE_DRIFT = 0.15        # share of the gap to its target influence closes each month
BACKED_POWER_WEIGHT = 40      # influence the backed factions bring at 100% of their nation's power
WINNER_INFLUENCE = 15         # a major on the winning side of a peace gains this much; the loser loses it

# Pressure to intervene, on top of influence.
CRISIS_WAR = 15               # a war is on in the small nation and its factions are in it
CRISIS_LOSING_MAX = 20        # its side is losing: up to this much (war score / 5)
CRISIS_COUNTER = 15           # the other major has gone in against its side

# War score parts (each one's weight).
SCORE_PROVINCES = 40
SCORE_LOSSES = 25
SCORE_BATTLES = 15
SCORE_STRENGTH = 10
SCORE_CAPITAL = 10

# Peace.
WEARINESS_PER_MONTH = 4       # every month of war makes the enemy readier to give ground
WEARINESS_MAX = 30
REBEL_RESOLVE = 20            # whoever started it (rebels, aggressor) wants something for it
TALK_REFUSE_MARGIN = 50       # the enemy won't even talk while their score is this far ahead (less weariness)
TALKS_COOLDOWN_DAYS = 30

# Morale (morale.py) in the war.
SCORE_MORALE = 15             # war score points for a 100-point morale lead
MORALE_EVEN = 70              # an enemy below this morale gives more ground, above it less
MORALE_GIVE = 0.4             # deal points per morale point below MORALE_EVEN

# Arms from a backer.
AID_PRESSURE = 40             # the backer sends arms once its pressure reaches this
AID_COOLDOWN_DAYS = 30
AID_RIFLES_BASE = 100
AID_RIFLES_PER_INFLUENCE = 4
AID_AMMO_PER_RIFLE = 30       # three basic loads for each rifle
AID_INFLUENCE_GAIN = 3        # arms buy the backer a little more say
AID_STORAGE_SEARCH = 4        # provinces inland a landing may look for a store for the rifles
RIFLE_TYPE = 1

FLIP = {"we_surrender": "enemy_surrenders", "enemy_surrenders": "we_surrender"}

# The AI weighing peace, weekly.
AI_SUE_MORALE = 35            # sue below this morale...
AI_SUE_STRENGTH = 0.35        # ...or with fewer than this many men for each of the enemy's
AI_DESPERATE_MORALE = 20      # below these it will offer to surrender
AI_DESPERATE_STRENGTH = 0.2
AI_DESPERATE_SCORE = -35      # or, once suing, with the war score this far against it...
DECISIVE_GRACE_DAYS = 3       # a side that holds no land this long after the war starts has lost it
AI_GIVE_UP_REFUSALS = 2       # ...or once it has looked for a way out this many times in a row
                              # and found nothing the enemy would take short of its surrender

TERMS = {
    "release_prisoners": {"label": "Release prisoners", "text": "Both sides free the soldiers and officers they hold."},
    "enemy_surrenders": {"label": "Enemy surrenders", "text": "They lay down their arms."},
    "we_surrender": {"label": "We surrender", "text": "We lay down our arms."},
    "amnesty": {"label": "Amnesty", "text": "No reprisals against the side that surrenders: its leaders go free."},
    "power_sharing": {"label": "Power sharing", "text": "The rebel party keeps the departments it holds and joins the cabinet (Interior and Finance)."},
}
CIVIL_TERMS = ("release_prisoners", "enemy_surrenders", "we_surrender", "amnesty", "power_sharing")
WAR_TERMS = ("release_prisoners", "enemy_surrenders", "we_surrender")


def _clip(value, low, high):
    return max(low, min(high, value))


class DiplomacyManager(RegimeMixin, TreatyMixin, Saveable):
    SAVE_KIND = "diplomacy"

    def save_key(self):
        return "diplomacy"

    def __init__(self, simulation):
        self.sim = simulation
        self.influence = []          # dicts: nation, major, backs, influence, base, threshold, intervened
        self.talks = {}              # war id -> nation tag that sued and is negotiating
        self.cooldown = {}           # war id -> day talks open again
        self.treaties = []           # (date, war name, terms, text)
        self.player_override = None  # debug DIP on/off: force who holds diplomacy
        self.history = []            # dicts: date, kind, from, to, war, text (DIPLOLOG)
        self.counters = {}           # war id -> {"from", "terms", "value"}: the AI offer a counter answers
        self.aid_cooldown = {}       # root tag -> day it may ask for arms again
        self.shipments = []          # arms waiting for ships: (date, major, to, rifles, ammo)
        self.refusals = {}           # (war id, tag) -> times in a row the AI sued and found no deal
        self._treaty_state()         # pacts, claims, regard (treaties.py)
        self._regime_state()         # regime change wars and the regimes they install (regimes.py)

    NOT_SAVED = {"base_relations": "static starting relations from diplomacy.json, read by every game"}

    def after_load(self, ctx=None):
        """A save from before treaties gets empty pacts and claims, and the starting claims."""
        self.load_treaties(start=not hasattr(self, "pacts"))
        self._regime_state()

    def load(self, json_path=DEFAULT_POLITICS_JSON):
        self.load_treaties()
        path = Path(json_path)
        if not path.exists():
            return self
        with open(path, encoding="utf-8") as handle:
            rows = json.load(handle).get("foreign_influence", [])
        for row in rows:
            self.influence.append({
                "nation": str(row["nation"]), "major": str(row["major"]),
                "backs": [int(f) for f in row.get("backs", [])],
                "influence": float(row.get("influence", 0)), "base": float(row.get("base", 0)),
                "threshold": float(row.get("threshold", 75)), "intervened": None,
            })
        return self

    # --- Nations ------------------------------------------------------------------

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    def _nation(self, tag):
        manager = getattr(self.sim, "nation_manager", None)
        return manager.get_nation(tag) if manager is not None and tag else None

    def nation_class(self, tag):
        nation = self._nation(tag)
        if nation is None:
            return MINOR
        return str((getattr(nation, "extra", {}) or {}).get("class", MINOR)).lower()

    def is_major(self, tag):
        return self.nation_class(tag) == MAJOR

    def home_of(self, tag):
        """The small nation whose politics a tag lives under: a rebel nation's is the nation it rose in."""
        nation = self._nation(tag)
        rebel_of = (getattr(nation, "extra", {}) or {}).get("rebel_of") if nation is not None else None
        return rebel_of or self._root(tag)

    def entries(self, nation_tag):
        return [e for e in self.influence if e["nation"] == nation_tag]

    def entry(self, nation_tag, major):
        return next((e for e in self.influence if e["nation"] == nation_tag and e["major"] == major), None)

    def backer_of(self, faction_id):
        return next((e["major"] for e in self.influence if faction_id in e["backs"]), None)

    def _today(self):
        return getattr(self.sim, "tick_count", 0) // 24

    def _date(self):
        sim = self.sim
        return f"{sim.current_day} {sim.current_month}/{sim.current_year}"

    def record(self, kind, frm, to, text, war=None):
        self.history.append({"date": self._date(), "kind": kind, "from": frm, "to": to,
                             "war": getattr(war, "name", ""), "text": text})
        self.sim.debug_note("act", frm, f"[diplomacy] {text}")

    def _log(self, tag, text):
        politics = getattr(self.sim, "politics", None)
        if politics is not None and tag:
            politics.add_log(tag, text)

    # --- Influence and intervention ---------------------------------------------------

    def war_in(self, nation_tag):
        """The active war a small nation is in, its civil war first."""
        politics = self.sim.politics.nation_politics(nation_tag)
        if politics is not None and politics.civil_war is not None and politics.civil_war.active:
            return politics.civil_war
        root = self._root(nation_tag)
        return next((w for w in self.sim.wars if w.active and w.sides_of(root) is not None), None)

    def backed_side(self, entry, war):
        """The side of the war the major's factions stand on (None if none of them is in it)."""
        if war.kind == "civil":
            parties = {self.sim.politics.faction(f).party for f in entry["backs"]
                       if self.sim.politics.faction(f) is not None}
            if war.party_id in parties:
                return war.side_b                  # the rising
            return war.side_a if parties else None
        return war.side_a if self._root(entry["nation"]) in war.side_a else war.side_b

    def target_influence(self, entry):
        share = sum(self.sim.politics.faction_share(f) for f in entry["backs"])
        return _clip(entry["base"] + BACKED_POWER_WEIGHT * share, 0, 100)

    def pressure(self, entry):
        """(pressure to intervene, [(reason, amount)])."""
        parts = [("Influence", entry["influence"])]
        war = self.war_in(entry["nation"])
        side = self.backed_side(entry, war) if war is not None else None
        if side is not None:
            parts.append((f"War: {war.name}", CRISIS_WAR))
            score, _ = self.war_score(war, side)
            if score < 0:
                parts.append(("Its side is losing", min(CRISIS_LOSING_MAX, -score / 5)))
            other = war.side_b if side is war.side_a else war.side_a
            if any(o["major"] in other for o in self.influence if o is not entry and o["nation"] == entry["nation"]):
                parts.append(("The other power went in", CRISIS_COUNTER))
            incursions = getattr(self.sim, "incursions", None)
            added = incursions.pressure.get(self._root(entry["major"]), 0) if incursions is not None else 0
            if added >= 0.5:
                parts.append(("Foreign troops crossed its border", round(added, 1)))
        return sum(v for _, v in parts), parts

    def monthly_tick(self):
        self.treaties_month()
        self.regimes_month()
        for entry in self.influence:
            entry["influence"] += (self.target_influence(entry) - entry["influence"]) * INFLUENCE_DRIFT
            entry["influence"] = _clip(entry["influence"], 0, 100)

    def daily_tick(self):
        for entry in self.influence:
            if entry["intervened"] is not None:
                continue
            war = self.war_in(entry["nation"])
            if war is None or self.backed_side(entry, war) is None:
                continue
            value, _ = self.pressure(entry)
            if value >= entry["threshold"]:
                self.intervene(entry, war)
        self.check_calls()
        self.check_decisive()
        if getattr(self.sim, "current_day", 1) % 7 == 0:
            self.weekly_tick()

    # --- A war decided: the leader taken, or no land left -------------------------------------

    def war_leader(self, war, tag):
        """Who leads a side: a rising's leader (kept on the war), else the nation's head of state."""
        root = self._root(tag)
        people = self.sim.people_manager
        leaders = getattr(war, "leaders", None) or {}
        if tag in leaders or root in leaders:
            return people.get_person(leaders.get(tag, leaders.get(root)))
        politics = getattr(self.sim, "politics", None)
        state = politics.nation_politics(root) if politics is not None else None
        head = getattr(state, "head_of_state", None) if state is not None else None
        return people.get_person(head) if head else None

    def decided(self, war, tag):
        """Why the side led by tag has lost the war outright, or '': its leader is a prisoner of
        the other side (or, for a rising, dead), or it holds no land once the war is under way."""
        ours, theirs = self._sides(war, tag)
        enemies = {self._root(t) for t in theirs}
        leader = self.war_leader(war, tag)
        if leader is not None:
            captor = getattr(leader, "prisoner_of", None)
            name = f"{leader.name} {leader.familyName}"
            if captor and self._root(captor) in enemies:
                return f"{name} is taken prisoner"
            rising = self._root(tag) in {self._root(t) for t in (getattr(war, "leaders", None) or {})}
            if rising and not leader.alive:
                return f"{name} is dead"
        first = self.__dict__.setdefault("war_seen", {}).setdefault(str(war.id), self._today())
        if self._today() - first >= DECISIVE_GRACE_DAYS and not self._holdings([self._root(tag)]):
            return "it holds no land"
        return ""

    def check_decisive(self):
        """Daily: a side whose leader is taken, or which holds no land, surrenders at once; the
        other side wins."""
        for war in [w for w in self.sim.wars if w.active]:
            for side in (war.side_a, war.side_b):
                if not war.active or not side:
                    continue
                why = self.decided(war, side[0])
                if not why:
                    continue
                name = getattr(self._nation(side[0]), "name", side[0])
                self.record("decided", side[0], war.side_b[0] if side is war.side_a else war.side_a[0],
                            f"{name} has lost the {war.name}: {why}.", war)
                text = self.make_peace(war, side[0], ["we_surrender"])
                player = self.sim.player_nation
                if player is not None and war.sides_of(self._root(player)) is not None:
                    self.sim.__dict__.setdefault("player_messages", []).append(f"The {war.name} is over: {why}. {text}")

    def intervene(self, entry, war):
        side = self.backed_side(entry, war)
        major = entry["major"]
        if side is None or war.sides_of(major) is not None:
            return False
        side.append(major)
        entry["intervened"] = war.id
        war.interventions.append((major, side[0], self._date()))
        major_name = getattr(self._nation(major), "name", major)
        text = f"{major_name} intervenes in the {war.name} on the side of {side[0]}!"
        other = war.side_b if side is war.side_a else war.side_a
        backed = [getattr(self.sim.politics.faction(f), "name", None) for f in entry.get("backs", [])]
        backed = " and ".join(name for name in backed if name)
        self.sim.announce_war(war, f"{major_name} declares war on {self._name(other[0]) if other else 'the enemy'} "
                                   f"and joins the {war.name} on the side of {self._name(side[0])}"
                                   f"{', backing the ' + backed if backed else ''}.", title="A power intervenes")
        for tag in {entry["nation"], major, war.side_a[0], war.side_b[0]}:
            self._log(tag, text)
        self.record("intervention", major, side[0], text, war)
        return True

    # --- War score -----------------------------------------------------------------------

    def _holdings(self, tags):
        root = self._root
        tags = set(tags)
        return sum(1 for p in self.sim.game_map.provinceObjects
                   if not p.iswater and root(getattr(p, "controller", None)) in tags)

    def note_start(self, war):
        """Remember how much each nation holds when the war starts (or joins it)."""
        for tag in list(war.side_a) + list(war.side_b):
            root = self._root(tag)
            if root not in war.start_holdings:
                war.start_holdings[root] = self._holdings([root])

    def war_score(self, war, side_tags):
        """(-100..100 for side_tags, [(part, points)])."""
        self.note_start(war)
        sim, root = self.sim, self._root
        ours = {root(t) for t in side_tags}
        sides = war.sides_of(next(iter(ours))) if ours else None
        if sides is None:
            return 0, []
        theirs = {root(t) for t in sides[1]}
        parts = []

        gain = lambda tags: sum(self._holdings([t]) - war.start_holdings.get(t, 0) for t in tags)
        start_total = sum(war.start_holdings.get(t, 0) for t in ours | theirs)
        parts.append(("Ground taken", SCORE_PROVINCES * (gain(ours) - gain(theirs)) / max(10, start_total)))

        combat = getattr(sim, "combat", None)
        if combat is not None:
            stats = combat.war_stats[war.id]
            lost = lambda tags: sum(stats["killed"].get(t, 0) + stats["captured"].get(t, 0) for t in tags)
            ours_lost, theirs_lost = lost(ours), lost(theirs)
            parts.append(("Losses", SCORE_LOSSES * (theirs_lost - ours_lost) / (theirs_lost + ours_lost + 200)))
            battles = [b for b in combat.battles_of_war(war.id) if not b.active and b.winner is not None]
            won = sum(1 for b in battles if root(b.tags[b.winner]) in ours)
            parts.append(("Battles", SCORE_BATTLES * (2 * won - len(battles)) / (len(battles) + 2)))

        s_ours, s_theirs = self.strength(ours), self.strength(theirs)
        parts.append(("Strength", SCORE_STRENGTH * (s_ours - s_theirs) / (s_ours + s_theirs + 1)))
        if getattr(sim, "morale", None) is not None:
            parts.append(("Morale", SCORE_MORALE * (self.side_morale(ours) - self.side_morale(theirs)) / 100))

        capitals = 0
        for tags, sign in ((theirs, 1), (ours, -1)):
            for tag in tags:
                capital = self._capital(tag)
                if capital is not None and root(getattr(capital, "controller", None)) in (ours if sign > 0 else theirs):
                    capitals += sign * SCORE_CAPITAL
        if capitals:
            parts.append(("Capitals", capitals))
        score = _clip(sum(v for _, v in parts), -100, 100)
        return round(score), [(name, round(v)) for name, v in parts]

    def strength(self, tags):
        root = self._root
        tags = {root(t) for t in tags}
        return sum(int(u.soldiers) for u in self.sim._all_units()
                   if root(u.nation) in tags and getattr(u, "soldiers", 0) > 0)

    def side_morale(self, tags):
        """The mean national morale of a side's nations."""
        morale = getattr(self.sim, "morale", None)
        roots = {self._root(t) for t in tags}
        if morale is None or not roots:
            return MORALE_EVEN
        return sum(morale.national(t) for t in roots) / len(roots)

    def capital(self, tag):
        """The province that counts as tag's capital: a rebel nation has none, so its Main
        HQ's province stands for it (it moves with the HQ)."""
        return self._capital(tag)

    def _capital(self, tag):
        nation = self._nation(tag)
        if getattr(nation, "type", None) == "rebel":
            main = self.sim.main_hq_for(tag) if hasattr(self.sim, "main_hq_for") else None
            return self.sim.game_map.get_province_object_by_id(main.location) if main is not None else None
        try:
            capital_id = int(getattr(nation, "capital_id", None) or 0)
        except (TypeError, ValueError):
            capital_id = 0
        return self.sim.game_map.get_province_object_by_id(capital_id) if capital_id else None

    # --- Peace talks ------------------------------------------------------------------------

    def _sides(self, war, tag):
        sides = war.sides_of(self._root(tag))
        if sides is None:
            raise ValueError(f"{tag} is not in the {war.name}")
        return sides

    def months_at_war(self, war):
        year, month, _ = war.started or (0, 0, 0)
        if not year:
            return 0
        return max(0, (self.sim.current_year - year) * 12 + self.sim.current_month - month)

    def weariness(self, war):
        return min(WEARINESS_MAX, self.months_at_war(war) * WEARINESS_PER_MONTH)

    def enemy_resolve(self, war, tag):
        """Rebels rose for a reason: they want something before they stop."""
        _, theirs = self._sides(war, tag)
        return REBEL_RESOLVE if war.kind == "civil" and theirs is war.side_b else 0

    def can_sue(self, war, tag):
        if not war.active:
            return False, "The war is over."
        if self.is_player_side(war, tag) and not self.player_controls()[0]:
            return False, "The government handles diplomacy."
        if war.id in self.talks:
            return True, "Talks are open."
        wait = self.cooldown.get(war.id, 0) - self._today()
        if wait > 0:
            return False, f"They won't talk again for {wait} days."
        return True, ""

    def sue_for_peace(self, war, tag):
        """Ask the enemy to talk. Returns (accepted, message)."""
        ok, why = self.can_sue(war, tag)
        if not ok:
            return False, why
        if war.id in self.talks:
            return True, why
        ours, theirs = self._sides(war, tag)
        score, _ = self.war_score(war, ours)
        if -score > TALK_REFUSE_MARGIN + self.weariness(war):
            self.cooldown[war.id] = self._today() + TALKS_COOLDOWN_DAYS
            text = f"{theirs[0]} refuses to talk: they think they are winning (war score {score})."
            self._log(tag, text)
            self.record("sue", self._root(tag), theirs[0], f"{self._root(tag)} sues for peace; {text}", war)
            return False, text
        self.talks[war.id] = self._root(tag)
        text = f"{theirs[0]} agrees to talk peace."
        self._log(tag, text)
        self.record("sue", self._root(tag), theirs[0], f"{self._root(tag)} sues for peace; {text}", war)
        return True, text

    def available_terms(self, war):
        return CIVIL_TERMS if war.kind == "civil" else WAR_TERMS

    def term_allowed(self, war, key, terms):
        if key not in self.available_terms(war):
            return False
        if key == "enemy_surrenders" and "we_surrender" in terms:
            return False
        if key == "we_surrender" and "enemy_surrenders" in terms:
            return False
        if key == "amnesty" and not ({"enemy_surrenders", "we_surrender"} & set(terms)):
            return False                           # an amnesty is for a side that surrenders
        if key == "power_sharing" and ({"enemy_surrenders", "we_surrender"} & set(terms)):
            return False                           # power is shared in a settlement, not a surrender
        return True

    def _prisoners_between(self, holders, origins):
        combat = getattr(self.sim, "combat", None)
        if combat is None:
            return 0
        holders, origins = set(holders), set(origins)
        return sum(n for captor, held in combat.prisoners.items() if self._root(captor) in holders
                   for origin, n in held.items() if self._root(origin) in origins)

    def term_value(self, war, tag, key, terms=()):
        """What a term is worth to the side of tag (positive: good for them)."""
        ours, theirs = self._sides(war, tag)
        civil = war.kind == "civil"
        if key == "release_prisoners":
            ours_held = self._prisoners_between(theirs, ours)
            theirs_held = self._prisoners_between(ours, theirs)
            return round(_clip((ours_held - theirs_held) / 100, -15, 15))
        occupied = lambda holders, owners: sum(
            1 for p in self.sim.game_map.provinceObjects
            if not p.iswater and self._root(getattr(p, "controller", None)) in holders
            and self._root(getattr(p, "owner", None)) in owners and p.controller != p.owner)
        if key == "enemy_surrenders":
            return 60 if civil else 20 + 5 * occupied({self._root(t) for t in ours}, {self._root(t) for t in theirs})
        if key == "we_surrender":
            return -(60 if civil else 20 + 5 * occupied({self._root(t) for t in theirs}, {self._root(t) for t in ours}))
        if key == "amnesty":
            return 10 if "we_surrender" in terms else -10
        if key == "power_sharing":
            return 25 if war.side_b[0] in ours else -25
        return 0

    def deal(self, war, tag, terms):
        """(will they accept, what the deal is worth to us, the most they'll give)."""
        ours, theirs = self._sides(war, tag)
        terms = [t for t in terms if t in self.available_terms(war)]
        value = sum(self.term_value(war, tag, t, terms) for t in terms)
        score, _ = self.war_score(war, ours)
        limit = score + self.weariness(war) - self.enemy_resolve(war, tag)
        if getattr(self.sim, "morale", None) is not None:
            limit += round((MORALE_EVEN - self.side_morale(theirs)) * MORALE_GIVE)
        counter = self.counters.get(war.id)
        if counter is not None and self.talks.get(war.id) == self._root(tag):
            limit = max(limit, counter["value"])     # they'll take what they themselves offered
        if "we_surrender" in terms and (score <= AI_DESPERATE_SCORE or self.beaten(tag)):
            # A side that is truly beaten has nothing more to give: they take its surrender
            # without conditions (a rising just begun is weak, not beaten).
            limit = max(limit, self.term_value(war, tag, "we_surrender", terms))
        return value <= limit, value, limit

    def propose(self, war, tag, terms):
        """Offer a peace on these terms. Returns (accepted, message)."""
        if self.talks.get(war.id) != self._root(tag):
            return False, "Sue for peace first."
        accepted, value, limit = self.deal(war, tag, terms)
        _, theirs = self._sides(war, tag)
        kind = "counter" if war.id in self.counters else "propose"
        labels = self.terms_label(terms)
        self.counters.pop(war.id, None)
        if not accepted:
            self.talks.pop(war.id, None)
            self.cooldown[war.id] = self._today() + TALKS_COOLDOWN_DAYS
            text = f"{theirs[0]} rejects the terms (worth {value} to us, they'd give {limit})."
            self._log(tag, text)
            self.record(kind, self._root(tag), theirs[0], f"{self._root(tag)} offers {labels}; {text}", war)
            return False, text
        self.record(kind, self._root(tag), theirs[0], f"{self._root(tag)} offers {labels}; {theirs[0]} accepts.", war)
        text = self.make_peace(war, tag, terms)
        return True, text

    def leave_talks(self, war):
        if war.id in self.talks:
            self.record("leave", self.talks[war.id], "", f"{self.talks[war.id]} leaves the talks.", war)
        self.talks.pop(war.id, None)
        self.counters.pop(war.id, None)

    @staticmethod
    def terms_label(terms):
        return ", ".join(TERMS[t]["label"].lower() for t in terms if t in TERMS) or "white peace"

    # --- Answering an AI's offer -------------------------------------------------------------

    def accept_offer(self, war, tag, terms):
        _, theirs = self._sides(war, tag)
        self.record("offer", tag, theirs[0], f"{theirs[0]} accepts {tag}'s offer ({self.terms_label(terms)}).", war)
        return self.make_peace(war, tag, terms)

    def refuse_offer(self, war, tag, terms):
        _, theirs = self._sides(war, tag)
        text = f"{theirs[0]} refuses {tag}'s offer ({self.terms_label(terms)}) and fights on."
        self._log(theirs[0], text)
        self.record("offer", tag, theirs[0], text, war)

    def open_counter(self, war, tag, terms):
        """The player answers an AI's offer with their own terms: talks open, starting from
        the AI's terms seen from the player's side."""
        _, theirs = self._sides(war, tag)
        player_root = self._root(theirs[0])
        mine = [FLIP.get(t, t) for t in terms]
        value = sum(self.term_value(war, player_root, t, mine) for t in mine)
        self.counters[war.id] = {"from": tag, "terms": mine, "value": value}
        self.talks[war.id] = player_root
        self.record("offer", tag, player_root, f"{player_root} answers {tag}'s offer ({self.terms_label(terms)}) "
                                               f"with a counter-offer.", war)
        return mine

    # --- Who holds diplomacy ------------------------------------------------------------------

    def player_controls(self):
        """(does the player hold diplomacy, why). The government does, unless the player's
        faction holds the foreign ministry (government.py); where there is no cabinet, unless the
        player's faction is the biggest in their party."""
        if self.player_override is not None:
            return self.player_override, "Debug: " + ("you hold diplomacy." if self.player_override
                                                      else "the government holds diplomacy.")
        sim = self.sim
        player = sim.people_manager.get_player()
        politics = getattr(sim, "politics", None)
        if player is None or politics is None:
            return False, "The government handles diplomacy."
        home = self.home_of(sim.player_nation)
        if politics.nation_politics(home) is None:
            return True, "No government above you: you handle diplomacy."
        # A rising has no cabinet: its biggest faction speaks for it (below).
        if home == self._root(sim.player_nation) and hasattr(politics, "has_government") and politics.has_government(home):
            if politics.player_holds("foreign", home):
                return True, "Your faction holds the foreign ministry: you handle diplomacy."
            return False, "The government handles diplomacy. " + politics.ministry_text("foreign", home)
        strengths = politics.faction_strengths(home)
        ours = {f.id: strengths.get(f.id, 0) for f in politics.factions.values() if f.party == player.party}
        if player.faction not in ours:
            return False, "The government handles diplomacy: you have no faction in your party."
        biggest = max(ours, key=lambda fid: (ours[fid], fid == player.faction))
        if biggest == player.faction:
            return True, "Your faction leads your party: you handle diplomacy."
        return False, (f"The government handles diplomacy until your faction outgrows "
                       f"{politics.faction_name(biggest)} ({ours[player.faction]:.0f} to {ours[biggest]:.0f}).")

    def is_player_side(self, war, tag):
        sides = war.sides_of(self._root(self.sim.player_nation))
        return sides is not None and self._root(tag) in {self._root(t) for t in sides[0]}

    def ai_runs(self, war, tag):
        return not (self.is_player_side(war, tag) and self.player_controls()[0])

    # --- The AI weighing peace -------------------------------------------------------------------

    def position(self, war, tag):
        """(our own nation's morale, men our side has for each of theirs). A nation judges
        peace by its own morale: an ally's fresh army doesn't lift a broken one."""
        ours, theirs = self._sides(war, tag)
        return self.side_morale([tag]), self.strength(ours) / max(1, self.strength(theirs))

    def beaten(self, tag):
        """Has the nation lost all its land and its fighting units (its allies' don't count)?"""
        root = self._root(tag)
        if self._holdings([root]):
            return False
        return not any(self._root(u.nation) == root and getattr(u, "soldiers", 0) > 0
                       and getattr(u, "type", None) not in (4, 5) for u in self.sim._all_units())

    def ai_term_sets(self, war, tag, desperate):
        """Peace terms the AI would offer, best for it first."""
        ours, _ = self._sides(war, tag)
        civil = war.kind == "civil"
        sets = [["release_prisoners"], []]
        if civil:
            sharing = [["power_sharing", "release_prisoners"], ["power_sharing"]]
            sets = sharing + sets if ours is war.side_b else sets + sharing
        if desperate:
            if civil:
                sets += [["we_surrender", "amnesty", "release_prisoners"], ["we_surrender", "amnesty"]]
            sets += [["we_surrender", "release_prisoners"], ["we_surrender"]]
        return [t for t in sets if all(self.term_allowed(war, k, t) for k in t)]

    def weekly_tick(self):
        for war in [w for w in self.sim.wars if w.active]:
            for side in (war.side_a, war.side_b):
                if war.active:
                    self.ai_consider(war, side[0])
            for side in (war.side_a, war.side_b):
                if war.active and self.ai_runs(war, side[0]) and self.can_request_aid(war, side[0], False)[0]:
                    self.request_aid(war, side[0], by_player=False)

    # --- Arms from a backer ----------------------------------------------------------------------

    def aid_backer(self, war, tag):
        """The influence entry of the major backing tag's side in this war, if any."""
        root = self._root(tag)
        enemies = {self._root(t) for t in self._sides(war, tag)[1]}
        for entry in self.entries(self.home_of(tag)):
            side = self.backed_side(entry, war)
            if side is not None and root in {self._root(t) for t in side} and self._root(entry["major"]) not in enemies:
                return entry
        return None

    def can_request_aid(self, war, tag, by_player=True):
        """(may ask, why not, the backer's entry). The AI asks with by_player=False."""
        if not war.active or war.sides_of(self._root(tag)) is None:
            return False, "Not at war.", None
        if self.is_major(self.home_of(tag)):
            return False, "A major power arms itself.", None
        entry = self.aid_backer(war, tag)
        if entry is None:
            return False, "No power backs your side.", None
        if by_player and self.is_player_side(war, tag) and not self.player_controls()[0]:
            return False, "The government handles diplomacy.", entry
        wait = self.aid_cooldown.get(self._root(tag), 0) - self._today()
        if wait > 0:
            return False, f"Asked recently: again in {wait} days.", entry
        return True, "", entry

    def aid_landing(self, tag, major):
        """A province of tag's on the border with the major (its states included), with a store
        for rifles if one is close; None when they share no border."""
        root, game_map = self._root(tag), self.sim.game_map
        major = self._root(major)
        border = []
        for province in game_map.provinceObjects:
            if province.iswater or self._root(getattr(province, "controller", None)) != root:
                continue
            for near in game_map.get_nearby_provinces(province.province_id):
                other = game_map.get_province_object_by_id(near["id"])
                if other is not None and not other.iswater and self._root(getattr(other, "controller", None)) == major:
                    border.append(province)
                    break
        if not border:
            return None, None
        with_store = [p for p in border if p.equipment_storage_building() is not None]
        landing = max(with_store or border, key=lambda p: (int(getattr(p, "population", 0) or 0), -p.province_id))
        return landing, self._store_near(landing, root)

    def _store_near(self, start, root):
        """The province nearest start (start first, then inland through tag's provinces) with a store."""
        game_map = self.sim.game_map
        frontier, seen = [start], {start.province_id}
        for _ in range(AID_STORAGE_SEARCH + 1):
            for province in frontier:
                if province.equipment_storage_building() is not None:
                    return province
            following = []
            for province in frontier:
                for near in game_map.get_nearby_provinces(province.province_id):
                    other = game_map.get_province_object_by_id(near["id"])
                    if (other is not None and other.province_id not in seen and not other.iswater
                            and self._root(getattr(other, "controller", None)) == root):
                        seen.add(other.province_id)
                        following.append(other)
            frontier = following
        return None

    def aid_rifle(self, major):
        """The rifle a major sends: its own make if it has one, else the newest rifle there is."""
        rifles = [e for e in self.sim.equipment_types.values() if e.type == RIFLE_TYPE]
        own = [e for e in rifles if e.country_prod == self._root(major)]
        return max(own or rifles, key=lambda e: (e.year, e.id)) if rifles else None

    def request_aid(self, war, tag, by_player=True):
        """Ask the backer for arms. Returns (sent, message)."""
        ok, why, entry = self.can_request_aid(war, tag, by_player)
        if not ok:
            return False, why
        root, major = self._root(tag), entry["major"]
        major_name = getattr(self._nation(major), "name", major)
        self.aid_cooldown[root] = self._today() + AID_COOLDOWN_DAYS
        value, _ = self.pressure(entry)
        if value < AID_PRESSURE:
            text = f"{major_name} won't send arms to {root} yet (pressure {value:.0f}, needs {AID_PRESSURE})."
            self._log(root, text)
            self.record("aid", root, major, text, war)
            return False, text
        rifles = int(AID_RIFLES_BASE + entry["influence"] * AID_RIFLES_PER_INFLUENCE)
        ammo = rifles * AID_AMMO_PER_RIFLE
        entry["influence"] = _clip(entry["influence"] + AID_INFLUENCE_GAIN, 0, 100)
        landing, store = self.aid_landing(tag, major)
        if landing is None:
            self.shipments.append((self._date(), major, root, rifles, ammo))
            text = (f"{major_name} agrees to send {root} {rifles} rifles and {ammo:,} rounds; with no shared "
                    f"border they will come by ship once shipping exists.")
        else:
            landing.add_ammo(ammo)
            rifle = self.aid_rifle(major)
            stored = store.add_equipment(rifle.id, rifles) if (store is not None and rifle is not None) else 0
            text = f"{major_name} sends {root} {ammo:,} rounds across the border at {landing.name}"
            if stored:
                text += f", and {stored} {rifle.name} rifles" + (f" to {store.name}" if store is not landing else "")
            else:
                text += "; the rifles wait for a store to keep them"
                self.shipments.append((self._date(), major, root, rifles, 0))
            text += "."
        self._log(root, text)
        self.record("aid", root, major, text, war)
        return True, text

    def ai_consider(self, war, tag):
        """Should the AI behind this side sue? Returns "peace", "offered", "refused" or None."""
        if not war.active or not self.ai_runs(war, tag) or war.id in self.talks:
            return None
        if self.cooldown.get(war.id, 0) > self._today():
            return None
        morale, ratio = self.position(war, tag)
        ours, theirs = self._sides(war, tag)
        score, _ = self.war_score(war, ours)
        beaten = self.beaten(tag)            # no land and no army of its own: allies can't save it
        # The war score alone doesn't make a side sue: a rising's first rush can put it far
        # behind while its army is whole. Once it does sue, a bad score makes it give in.
        if morale >= AI_SUE_MORALE and ratio >= AI_SUE_STRENGTH and not beaten:
            return None
        why = ("nothing left to fight with" if beaten else f"morale {morale:.0f}" if morale < AI_SUE_MORALE
               else f"outnumbered {1 / max(ratio, 0.01):.1f} to 1")
        refusals = self.__dict__.setdefault("refusals", {})
        key = (war.id, self._root(tag))
        desperate = (beaten or morale < AI_DESPERATE_MORALE or ratio < AI_DESPERATE_STRENGTH
                     or score <= AI_DESPERATE_SCORE or refusals.get(key, 0) >= AI_GIVE_UP_REFUSALS)
        terms = next((t for t in self.ai_term_sets(war, tag, desperate) if self.deal(war, tag, t)[0]), None)
        refusals[key] = refusals.get(key, 0) + 1 if terms is None else 0
        self.sim.debug_note("act", tag, f"{tag} weighs peace in the {war.name} ({why}): "
                                        f"{'offers ' + (', '.join(terms) or 'white peace') if terms is not None else 'nothing they would take'}.")
        if terms is None:
            self.cooldown[war.id] = self._today() + TALKS_COOLDOWN_DAYS
            text = f"{tag} looks for a way out of the {war.name} ({why}), but {theirs[0]} won't settle."
            self._log(tag, text)
            self.record("ai_sue", tag, theirs[0], text, war)
            return "refused"
        if self.is_player_side(war, theirs[0]) and self.player_controls()[0]:
            events = getattr(self.sim, "events", None)
            if events is not None:
                if any(p.event.id == f"peace_offer_{war.id}" for p in events.pending):
                    return None
                self.cooldown[war.id] = self._today() + TALKS_COOLDOWN_DAYS
                events.offer(self.peace_offer_event(war, tag, terms, why), self.sim.player_nation)
                self.record("ai_sue", tag, theirs[0], f"{tag} sues ({why}) and offers {theirs[0]} "
                                                      f"{self.terms_label(terms)}; the player decides.", war)
                return "offered"
        self.record("ai_sue", tag, theirs[0], f"{tag} sues ({why}) and offers {self.terms_label(terms)}; "
                                              f"{theirs[0]} accepts.", war)
        self.make_peace(war, tag, terms)
        return "peace"

    def peace_offer_event(self, war, tag, terms, why):
        """The event that brings the player an AI's peace offer (terms are from tag's side)."""
        seen_by_enemy = {"we_surrender": "they surrender", "enemy_surrenders": "you surrender"}
        label = ", ".join(seen_by_enemy.get(t, TERMS[t]["label"].lower()) for t in terms) or "white peace"
        name = getattr(self._nation(tag), "name", tag)
        text = (f"{name} sues for peace in the {war.name} ({why}). They offer: {label}.\n"
                f"Accepting ends the war on these terms.")
        return Event(id=f"peace_offer_{war.id}", title=f"{name} sues for peace", text=text, nation=self.sim.player_nation,
                     options=[EventOption("Accept the peace", {"peace": {"war": war.id, "from": tag, "terms": list(terms),
                                                                          "label": label}}),
                              EventOption("Counter-offer", {"counter": {"war": war.id, "from": tag, "terms": list(terms)}}),
                              EventOption("Fight on", {"peace_refused": {"war": war.id, "from": tag, "terms": list(terms)}})])

    # --- Peace ----------------------------------------------------------------------------

    def make_peace(self, war, tag, terms):
        sim = self.sim
        terms = list(terms)
        ours, theirs = self._sides(war, tag)
        if "enemy_surrenders" in terms:
            winners, losers = ours, theirs
        elif "we_surrender" in terms:
            winners, losers = theirs, ours
        else:
            winners = losers = None
        with sim.state_lock:
            self._end_battles(war)
            if "release_prisoners" in terms:
                self.release_prisoners(war)
            if war.kind == "civil":
                text = self._civil_peace(war, winners, "amnesty" in terms, "power_sharing" in terms)
            else:
                text = (self.regime_peace(war, winners) if war.kind == "regime" else None) \
                    or self._war_peace(war, winners, losers)
                self.regime_aims.pop(str(war.id), None)
            self._revert_occupations(war)
            war.active = False
            war.ended = self._date()
            war.terms = list(terms)          # its own copy: the treaty log keeps another
            war.winner = winners[0] if winners else ""
            if hasattr(sim, "schedule_demobilization"):
                sim.schedule_demobilization(war)         # the armies go home in a few days (aiDemobilize)
            for entry in self.influence:
                if entry["intervened"] == war.id:
                    entry["intervened"] = None
                side = war.sides_of(entry["major"])
                if winners is not None and side is not None:
                    gain = WINNER_INFLUENCE if side[0] is winners else -WINNER_INFLUENCE
                    entry["influence"] = _clip(entry["influence"] + gain, 0, 100)
            self.talks.pop(war.id, None)
            self.counters.pop(war.id, None)
            labels = ", ".join(TERMS[t]["label"] for t in terms) or "white peace"
            text = f"Peace in the {war.name} ({labels}). {text}"
            self.treaties.append((self._date(), war.name, list(terms), text))
            for side_tag in set(war.side_a + war.side_b):
                self._log(side_tag, text)
        return text

    def _end_battles(self, war):
        combat = getattr(self.sim, "combat", None)
        if combat is None:
            return
        for province_id, battle in list(combat.battles.items()):
            if battle.war_id == war.id:
                combat._end(battle)
                del combat.battles[province_id]

    def release_prisoners(self, war):
        """Free the soldiers and officers the two sides hold of each other. Soldiers go home
        (to their capital's recruits); officers back to their army's staff."""
        sim, combat = self.sim, getattr(self.sim, "combat", None)
        if combat is None:
            return 0
        tags = {self._root(t) for t in war.side_a + war.side_b}
        freed = 0
        for captor in list(combat.prisoners):
            if self._root(captor) not in tags:
                continue
            for origin in list(combat.prisoners[captor]):
                if self._root(origin) in tags and self._root(origin) != self._root(captor):
                    men = combat.prisoners[captor].pop(origin)
                    freed += men
                    home = self._capital(self.home_of(origin))
                    if home is not None:
                        home.province_recrutable = int(getattr(home, "province_recrutable", 0) or 0) + men
        for captor in list(combat.captured_people):
            if self._root(captor) not in tags:
                continue
            for person_id in list(combat.captured_people[captor]):
                person = sim.people_manager.get_person(person_id)
                combat.captured_people[captor].remove(person_id)
                if person is not None and person.alive:
                    self._free(person, self.home_of(captor) if war.kind == "civil" else person.nation)
        return freed

    def _free(self, person, nation_tag):
        person.prisoner_of = None
        person.Unit = 0
        person.give_job(0)
        self._to_staff(person, nation_tag)

    def _to_staff(self, person, nation_tag):
        sim = self.sim
        main = sim.main_hq_for(nation_tag) if hasattr(sim, "main_hq_for") else None
        if main is not None and person.type == 1 and getattr(person, "rank", None) is not None:
            sim._post_officer(main, person)
        else:
            sim._detach_person(person)

    def _imprison(self, person, captor):
        import combat as combat_module
        sim = self.sim
        sim._detach_person(person)
        person.Unit = combat_module.PRISONER
        person.give_job(0)
        person.prisoner_of = captor
        sim.combat.captured_people[captor].append(person.id)

    def _people_on(self, unit_ids):
        unit_ids = set(unit_ids)
        return [p for p in self.sim.people_manager.people_list[1:]
                if p is not None and p.alive and getattr(p, "Unit", 0) in unit_ids]

    def _civil_peace(self, war, winners, amnesty, power_sharing):
        sim = self.sim
        politics = sim.politics
        nation, rebels = war.nation, war.side_b[0]
        state = politics.nation_politics(nation)
        party = politics.party(war.party_id)
        party_name = getattr(party, "short", str(war.party_id))
        side = state.side_of(war.party_id) if state is not None else 0
        rebel_units = [u for u in sim._all_units() if u.nation == rebels]
        rebel_ids = {u.id for u in rebel_units}
        rebel_provinces = [p for p in sim.game_map.provinceObjects
                           if not p.iswater and getattr(p, "controller", None) == rebels]
        player = sim.people_manager.get_player()

        if winners is not None and rebels in winners:            # the government gives in
            for unit in rebel_units:
                if str(getattr(unit, "name", "")).strip().lower() == "main hq":
                    unit.name = f"{party_name} HQ"
                sim.transfer_unit(unit, nation)
            old_head = sim.people_manager.get_person(state.head_of_state) if state is not None else None
            coup = getattr(war, "coup", None)
            text = f"The government gives in: the {party_name} take power."
            if coup and state is not None:            # a coup turned revolt wins: its goal now
                coup_state = sim.coup_state() or {}
                ids = [int(k) for k in sorted(coup_state.get("members", {}), key=int)]
                text = sim.coup_takes_power(nation, coup, ids, coup_state.get("members", {}))
                old_head = None
            elif state is not None:
                state.ruling_party = war.party_id
                if party is not None and party.leader_id:
                    state.head_of_state = party.leader_id
                state.balance = -50.0             # a government made by the sword rules by decree
                state.tension = 30.0
                if hasattr(politics, "new_government"):
                    politics.new_government(nation)
            # The rebels freed their own: the government's prisons open.
            self._free_held_by(nation, nation, war)
            self._free_held_by(rebels, nation, war)
            if old_head is not None and not amnesty and old_head.Personality != 0:
                old_head.influence = max(0, old_head.influence - 40)
                if party is not None and party.leader_id:
                    politics.add_opinion_modifier(old_head, party.leader_id, "Overthrew my government", -40, months=60)
        else:
            government_won = winners is not None
            for person in self._people_on(rebel_ids):
                if person.Personality == 0:
                    self._to_staff(person, nation)
                elif government_won and not amnesty:
                    self._imprison(person, nation)
                else:
                    self._to_staff(person, nation)
            for unit in rebel_units:
                home = sim.game_map.get_province_object_by_id(getattr(unit, "home", None))
                if home is not None:
                    home.province_recrutable = int(getattr(home, "province_recrutable", 0) or 0) + int(unit.soldiers)
                sim.remove_unit(unit)
            self._free_held_by(rebels, nation, war)     # the rebels' prisoners go home
            if state is not None:
                if government_won:
                    state.balance = _clip(state.balance - side * 20, -100, 100)
                    state.tension = max(0.0, state.tension - 30)
                    text = f"The {party_name} lay down their arms" + (" under an amnesty." if amnesty else "; their leaders are jailed.")
                elif power_sharing:
                    for province in rebel_provinces:
                        province.political_control = war.party_id
                    state.balance = _clip(state.balance + side * 25, -100, 100)
                    if hasattr(politics, "share_power"):
                        politics.share_power(nation, war.party_id)    # they take ministries too
                    state.tension = max(0.0, state.tension - 20)
                    text = f"A pact: the {party_name} disband and keep {len(rebel_provinces)} departments."
                else:
                    state.balance = _clip(state.balance - side * 10, -100, 100)
                    state.tension = max(0.0, state.tension - 20)
                    text = f"A pact: the {party_name} disband and go home."
            else:
                text = "The rising ends."
        for province in rebel_provinces:
            sim.game_map.set_province_controller(province.province_id, nation)
        self._return_rebel_vehicles(rebels, nation)
        if state is not None:
            state.civil_war = None
        if getattr(war, "coup", None) and hasattr(sim, "coup_ended"):
            sim.coup_ended(war, winners is not None and rebels in winners)
        if hasattr(sim, "state_rising_ended"):
            sim.state_rising_ended(war, winners is not None and rebels in winners)    # stateCrisis
        if sim.player_nation == rebels:
            sim.set_player_nation(nation, message="The rising is over: you serve the government again.")
        return text

    def _return_rebel_vehicles(self, rebels, nation):
        """However a rising ends, the trains it took and the ships that went over (or were taken
        as prizes) go back to the nation, with no orders."""
        sim = self.sim
        combat = getattr(sim, "combat", None)
        for train_id in sorted(getattr(sim, "trains", {}), key=str):
            train = sim.trains[train_id]
            if getattr(train, "nation", None) != rebels:
                continue
            if combat is not None:
                combat.hand_over_train(train, nation)
            else:
                train.nation = nation
        navy = getattr(sim, "navy", None)
        if navy is None:
            return
        for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
            if tf.nation == rebels:
                tf.nation = nation
        for ship in sorted(navy.ships.values(), key=lambda s: str(s.id)):
            if ship.nation == rebels:
                ship.nation = nation

    def _free_held_by(self, captor, nation_tag, war):
        """Everyone captor holds from the other side of the war goes free (to nation_tag's staff)."""
        combat = getattr(self.sim, "combat", None)
        if combat is None:
            return
        tags = {self._root(t) for t in war.side_a + war.side_b}
        for person_id in list(combat.captured_people.get(captor, [])):
            person = self.sim.people_manager.get_person(person_id)
            combat.captured_people[captor].remove(person_id)
            if person is not None and person.alive:
                self._free(person, nation_tag)
        held = combat.prisoners.get(captor, {})
        for origin in [o for o in held if self._root(o) in tags]:
            men = held.pop(origin)
            home = self._capital(self.home_of(origin))
            if home is not None:
                home.province_recrutable = int(getattr(home, "province_recrutable", 0) or 0) + men

    def _war_peace(self, war, winners, losers):
        if winners is None:
            return "Everyone goes home: occupied provinces are handed back."
        win_roots = {self._root(t) for t in winners}
        lose_roots = {self._root(t) for t in losers}
        if any(self.claims_by(w, on=l) for w in sorted(win_roots) for l in sorted(lose_roots)):
            ceded = self.settle_claims(winners, losers)      # a war over claims: only the claims change hands
            return f"{losers[0]} surrenders and cedes the {ceded} provinces claimed."
        ceded = 0
        for province in self.sim.game_map.provinceObjects:
            if province.iswater:
                continue
            if self._root(province.controller) in win_roots and self._root(getattr(province, "owner", None)) in lose_roots:
                province.owner = province.controller
                data = self.sim.game_map.get_province_by_id(province.province_id)
                if data is not None:
                    data["owner"] = province.controller
                ceded += 1
        return f"{losers[0]} surrenders and cedes {ceded} provinces."

    def _revert_occupations(self, war):
        """Provinces still held by someone else than their owner go back."""
        tags = {self._root(t) for t in war.side_a + war.side_b}
        for province in self.sim.game_map.provinceObjects:
            if province.iswater or not getattr(province, "owner", None):
                continue
            controller = getattr(province, "controller", None)
            if controller != province.owner and self._root(controller) in tags and self._root(province.owner) in tags:
                self.sim.game_map.set_province_controller(province.province_id, province.owner)
