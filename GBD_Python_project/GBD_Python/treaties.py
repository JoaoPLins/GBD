"""Treaties: relations between governments, military access, naval basing rights, alliances
and claims. Mixed into DiplomacyManager (diplomacy.py); shown in the Diplomacy window (D).

* Relations: how a nation's government regards another (-100..100), a sum of visible reasons:
  the starting relations (QgizFiles/diplomacy.json), a major backing the government's party
  (or its enemies), pacts, claims on each other's land, a shared enemy or an enemy's friend,
  and remembered deeds that fade month by month. At war with each other it is -100.
* Requests (by a nation's government; the player while holding diplomacy, see
  DiplomacyManager.player_controls): military access, naval basing rights and alliances.
  The other government agrees when its regard for the asker, plus the asker's strength
  against its own, plus the war situation, reaches what the request needs. A refusal is
  remembered a little and the request waits 30 days.
  - Military access: the asker's troops cross the grantor's land at war; they aren't
    intruders there (incursions.py) and can be ordered in (Simulation.pathing).
  - Naval basing rights: the asker's ships use the grantor's ports as allied ports: repairs,
    coal and food, no visit limit or internment (navy.port_standing).
  - Alliance: both ways access and basing, and each is called to arms when the other is
    attacked (the defender of a war, or a government facing a rising). The AI answers by its
    regard for the ally; the player, holding diplomacy, through an event. Refusing ends the
    alliance and the ally doesn't forget it.
  Granting access to a nation at war angers its enemies. A grantor whose regard for the
  beneficiary falls below zero withdraws access and basing (monthly).
* Claims: a nation claims another's province next to its own land (the player for IP). A
  claim sours the owner's regard. A nation with a claim can press it: declare war on the
  owner (its allies are called in). A surrender hands the winner the claimed provinces it
  holds; the rest of the occupied land goes back.

The AI answers requests and calls to arms; asking for things on its own and declaring wars
are for later (peacetime AI).
"""
import json
import math

from events import Event, EventOption
from gamePaths import DATA_DIR

DIPLOMACY_JSON = DATA_DIR / "diplomacy.json"

PACT_KINDS = ("access", "basing", "alliance")
PACT_NAMES = {"access": "Military access", "basing": "Naval basing rights", "alliance": "Alliance"}
NEEDS = {"access": 25, "basing": 35, "alliance": 50}       # score the other government wants to agree
REQUEST_COOLDOWN_DAYS = 30
REFUSED_MEMORY = (-3, 6)                                    # (regard, months) toward a nation turned down
GRANTED_MEMORY = (5, 12)                                    # the asker's regard for a grantor

# Regard (relation) parts.
BACKS_GOVERNMENT = 20         # a major backing factions of the government's party
BACKS_OPPOSITION = -15        # ...of an opposition party
BACKS_RISING = -35            # ...of a party in arms against the government
ALLIANCE_REGARD = 25
PACT_REGARD = 5               # each access or basing pact between them
CLAIM_REGARD = -15            # each claim on the other's land (theirs on ours)
CLAIM_REGARD_MAX = -45
COMMON_ENEMY = 15
ENEMY_OF_FRIEND = -25         # at war with one of our allies
OPENED_TO_ENEMY = (-20, 12)   # granting our enemy access or basing

# Request scores.
STRENGTH_WEIGHT = 15          # x log2(the asker's strength / ours), within +-STRENGTH_CAP
STRENGTH_CAP = 20
AT_PEACE = 10                 # access in peacetime is harmless
SIDES_WITH_ENEMY = -20        # we like the asker's enemy better
COMMON_WAR = 20               # an alliance with a nation fighting our enemy

# Claims and war.
CLAIM_IP = 25
WAR_AP = 1
WAR_IP = 50
BETRAYED = (-40, 60)          # an ally that refused the call

CALL_REGARD = 0               # an AI ally answers the call while it regards the caller at least this much


class TreatyMixin:
    """Relations, pacts and claims (see the module docstring)."""

    # --- State ------------------------------------------------------------------------

    def _treaty_state(self):
        """The saved state, made on first use (old saves have none)."""
        if not hasattr(self, "pacts"):
            self.pacts = []                # {kind, a, b, since}: a gets it from b (an alliance both ways)
            self.claims = []               # {by, province, since, note}
            self.relation_mods = []        # [viewer, other, reason, value, months]
            self.request_cooldown = {}     # "kind|asker|asked" -> day
            self.calls = {}                # "war id|ally" -> "joined" | "refused" | "asked"
            self.pact_version = 0
        return self

    def load_treaties(self, json_path=DIPLOMACY_JSON, start=True):
        """Starting relations (and, for a new game, the starting claims and pacts) from diplomacy.json."""
        self._treaty_state()
        self.base_relations = {}
        try:
            with open(json_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            data = {}
        for row in data.get("relations", []):
            self.base_relations[self._pair(row["a"], row["b"])] = float(row.get("value", 0))
        if not start:
            return self
        for row in data.get("claims", []):
            self.claims.append({"by": str(row["by"]), "province": int(row["province"]), "since": "",
                                "note": str(row.get("note", ""))})
        for row in data.get("pacts", []):
            self._add_pact(str(row["kind"]), str(row["a"]), str(row["b"]))
        return self

    @staticmethod
    def _pair(a, b):
        return "|".join(sorted((a, b)))

    def _bump(self):
        self._treaty_state()
        self.pact_version += 1

    # --- Who can deal ---------------------------------------------------------------------

    def can_deal_with(self, tag):
        """A nation on the map with its own foreign policy: not a state, not off the map."""
        nation = self._nation(tag)
        return (nation is not None and not getattr(nation, "parent", None) and not getattr(nation, "offmap", False)
                and getattr(nation, "type", "") != "offmap")

    def _name(self, tag):
        return getattr(self._nation(tag), "name", tag)

    def power(self, tag):
        """Men under arms plus the navy's tonnage / 10: what a government weighs another by."""
        root = self._root(tag)
        navy = getattr(self.sim, "navy", None)
        tons = 0
        if navy is not None:
            tons = sum(int(getattr(s, "displacement", 0) or 0) for s in navy.ships.values()
                       if self._root(s.nation) == root and not getattr(s, "civilian", False))
        return self.strength([root]) + tons / 10

    def naval_power(self, tag):
        root = self._root(tag)
        navy = getattr(self.sim, "navy", None)
        if navy is None:
            return 0
        return sum(int(getattr(s, "displacement", 0) or 0) for s in navy.ships.values()
                   if self._root(s.nation) == root and not getattr(s, "civilian", False))

    # --- Pacts ------------------------------------------------------------------------------

    def pact(self, kind, a, b):
        """The pact of this kind giving a its rights from b (an alliance either way), or None."""
        self._treaty_state()
        a, b = self._root(a), self._root(b)
        for pact in self.pacts:
            if pact["kind"] != kind:
                continue
            if (pact["a"], pact["b"]) == (a, b) or (kind == "alliance" and (pact["b"], pact["a"]) == (a, b)):
                return pact
        return None

    def allied(self, a, b):
        return self._root(a) != self._root(b) and self.pact("alliance", a, b) is not None

    def has_access(self, a, b):
        """May a's troops cross b's land?"""
        return self.pact("access", a, b) is not None or self.allied(a, b)

    def has_basing(self, a, b):
        """May a's ships use b's ports as their own?"""
        return self.pact("basing", a, b) is not None or self.allied(a, b)

    def allies_of(self, tag):
        root = self._root(tag)
        self._treaty_state()
        found = []
        for pact in self.pacts:
            if pact["kind"] == "alliance" and root in (pact["a"], pact["b"]):
                found.append(pact["b"] if pact["a"] == root else pact["a"])
        return sorted(found)

    def pacts_of(self, tag):
        root = self._root(tag)
        self._treaty_state()
        return [p for p in self.pacts if root in (p["a"], p["b"])]

    def _add_pact(self, kind, a, b):
        a, b = self._root(a), self._root(b)
        if self.pact(kind, a, b) is None:
            self.pacts.append({"kind": kind, "a": a, "b": b, "since": self._date()})
            self._bump()

    def end_pact(self, kind, a, b, by=None, why=""):
        """End a pact. Returns the text. by: who ends it (the other side resents it)."""
        pact = self.pact(kind, a, b)
        if pact is None:
            return f"There is no {PACT_NAMES[kind].lower()}."
        self.pacts.remove(pact)
        self._bump()
        other = pact["a"] if by == pact["b"] else pact["b"]
        if by is not None and kind == "alliance":
            self.add_relation_mod(other, by, "Broke our alliance", -30, 36)
        elif by is not None:
            self.add_relation_mod(other, by, f"Withdrew {PACT_NAMES[kind].lower()}", -10, 12)
        text = f"{PACT_NAMES[kind]}: {self._name(pact['a'])} and {self._name(pact['b'])} - ended" + (f" ({why})." if why else ".")
        for tag in (pact["a"], pact["b"]):
            self._log(tag, text)
        self.record("pact", by or pact["a"], other, text)
        return text

    # --- Regard ------------------------------------------------------------------------------

    def add_relation_mod(self, viewer, other, reason, value, months):
        """viewer's government remembers something other did."""
        self._treaty_state()
        viewer, other = self._root(viewer), self._root(other)
        self.relation_mods = [m for m in self.relation_mods if not (m[0] == viewer and m[1] == other and m[2] == reason)]
        self.relation_mods.append([viewer, other, reason, int(value), int(months)])

    def _government_party(self, tag):
        """(politics of the country, the party governing tag): a rebel nation's is its party."""
        politics = getattr(self.sim, "politics", None)
        nation = self._nation(tag)
        extra = getattr(nation, "extra", {}) or {}
        if politics is None:
            return None, 0
        if extra.get("rebel_of"):
            return politics.nation_politics(extra["rebel_of"]), int(extra.get("party_id", 0) or 0)
        state = politics.nation_politics(self._root(tag))
        return state, (state.ruling_party if state is not None else 0)

    def _backing(self, viewer, other):
        """[(reason, value)]: a major in an influence entry backing factions of the government
        (viewer or other being the small nation's government, the other the major)."""
        reasons = []
        politics = getattr(self.sim, "politics", None)
        if politics is None:
            return reasons
        for small, major in ((viewer, other), (other, viewer)):
            state, party = self._government_party(small)
            if state is None:
                continue
            for entry in self.entries(state.tag):
                if self._root(entry["major"]) != self._root(major):
                    continue
                parties = {getattr(politics.faction(f), "party", 0) for f in entry["backs"]}
                if party in parties:
                    reasons.append((f"Backs the {politics.party_name(party)}", BACKS_GOVERNMENT))
                elif state.civil_war is not None and state.civil_war.active and (
                        state.civil_war.party_id in parties or party == state.civil_war.party_id):
                    reasons.append(("Backs the other side of our civil war", BACKS_RISING))
                else:
                    names = ", ".join(sorted(politics.party_name(p) for p in parties if p))
                    reasons.append((f"Backs the opposition ({names})", BACKS_OPPOSITION))
        return reasons

    def relation_breakdown(self, viewer, other):
        """[(reason, value)] for how viewer's government regards other's."""
        self._treaty_state()
        viewer, other = self._root(viewer), self._root(other)
        if not viewer or not other or viewer == other:
            return []
        if self.sim.at_war(viewer, other):
            return [("At war with us", -100)]
        reasons = []
        base = getattr(self, "base_relations", {}).get(self._pair(viewer, other), 0)
        if base:
            reasons.append(("Old ties" if base > 0 else "Old rivalry", base))
        reasons += self._backing(viewer, other)
        if self.allied(viewer, other):
            reasons.append(("Our ally", ALLIANCE_REGARD))
        for kind in ("access", "basing"):
            if self.pact(kind, viewer, other) is not None or self.pact(kind, other, viewer) is not None:
                reasons.append((PACT_NAMES[kind], PACT_REGARD))
        theirs = len(self.claims_by(other, on=viewer))
        if theirs:
            reasons.append((f"Claims {theirs} of our provinces", max(CLAIM_REGARD_MAX, CLAIM_REGARD * theirs)))
        ours = len(self.claims_by(viewer, on=other))
        if ours:
            reasons.append(("We claim their land", max(CLAIM_REGARD_MAX, CLAIM_REGARD * ours) // 3))
        my_enemies = self._enemies(viewer)
        their_enemies = self._enemies(other)
        if my_enemies & their_enemies:
            reasons.append(("A common enemy", COMMON_ENEMY))
        if their_enemies & set(self.allies_of(viewer)):
            reasons.append(("At war with our ally", ENEMY_OF_FRIEND))
        for v, o, reason, value, _months in self.relation_mods:
            if v == viewer and o == other:
                reasons.append((reason, value))
        return reasons

    def relation(self, viewer, other):
        total = sum(v for _, v in self.relation_breakdown(viewer, other))
        return max(-100, min(100, total))

    def _enemies(self, tag):
        root = self._root(tag)
        found = set()
        for war in self.sim.wars:
            if war.active:
                sides = war.sides_of(root)
                if sides is not None:
                    found |= {self._root(t) for t in sides[1]}
        return found

    # --- Requests --------------------------------------------------------------------------

    def request_score(self, kind, asker, asked):
        """(score, need, [(reason, value)]): will asked's government agree to give asker this?"""
        asker, asked = self._root(asker), self._root(asked)
        parts = [("Their regard for us", self.relation(asked, asker))]
        if kind == "basing":
            ours, theirs = self.naval_power(asker), self.naval_power(asked)
        else:
            ours, theirs = self.power(asker), self.power(asked)
        ratio = (ours + 1) / (theirs + 1)
        weight = 0.5 if kind == "alliance" else 1.0
        strength = max(-STRENGTH_CAP, min(STRENGTH_CAP, STRENGTH_WEIGHT * math.log2(ratio))) * weight
        parts.append(("Our strength against theirs" if kind != "basing" else "Our navy against theirs", round(strength)))
        enemies = self._enemies(asker)
        if not enemies and kind == "access":
            parts.append(("We are at peace", AT_PEACE))
        for enemy in sorted(enemies):
            if self.relation(asked, enemy) > self.relation(asked, asker):
                parts.append((f"They prefer {self._name(enemy)}", SIDES_WITH_ENEMY))
            if kind == "alliance" and enemy in self._enemies(asked):
                parts.append((f"Both at war with {self._name(enemy)}", COMMON_WAR))
        return sum(v for _, v in parts), NEEDS[kind], parts

    def can_request(self, kind, asker, asked, by_player=True):
        """(may ask, why not)."""
        self._treaty_state()
        asker, asked = self._root(asker), self._root(asked)
        if kind not in PACT_KINDS:
            return False, "Unknown request."
        if not asked or asker == asked or not self.can_deal_with(asked) or not self.can_deal_with(asker):
            return False, "Not a government we can treat with."
        if by_player and not self.player_controls()[0]:
            return False, "The government handles diplomacy."
        if self.sim.at_war(asker, asked):
            return False, "We are at war with them."
        if self.pact(kind, asker, asked) is not None or (kind != "alliance" and self.allied(asker, asked)):
            return False, "We have it already."
        if kind == "basing" and not self._ports_of(asked):
            return False, "They have no ports."
        if kind == "alliance" and set(self.allies_of(asked)) & self._enemies(asker):
            return False, "They are allied to our enemy."
        wait = self.request_cooldown.get(f"{kind}|{asker}|{asked}", 0) - self._today()
        if wait > 0:
            return False, f"Asked recently: again in {wait} days."
        return True, ""

    def _ports_of(self, tag):
        """The nation's land provinces on the water."""
        navy = getattr(self.sim, "navy", None)
        if navy is None:
            return []
        root = self._root(tag)
        return [p.province_id for p in self.sim.game_map.provinceObjects
                if not p.iswater and self._root(getattr(p, "controller", None)) == root and navy.is_port(p.province_id)]

    def request(self, kind, asker, asked, by_player=True):
        """Ask asked's government for a pact. Returns (agreed, text)."""
        ok, why = self.can_request(kind, asker, asked, by_player)
        if not ok:
            return False, why
        asker, asked = self._root(asker), self._root(asked)
        score, need, _ = self.request_score(kind, asker, asked)
        name = PACT_NAMES[kind].lower()
        if score < need:
            self.request_cooldown[f"{kind}|{asker}|{asked}"] = self._today() + REQUEST_COOLDOWN_DAYS
            self.add_relation_mod(asker, asked, f"Refused us {name}", *REFUSED_MEMORY)
            text = f"{self._name(asked)} refuses {self._name(asker)} {name} ({score:+.0f}, needs {need})."
            self._log(asker, text)
            self.record("request", asker, asked, text)
            return False, text
        self._add_pact(kind, asker, asked)
        self.add_relation_mod(asker, asked, f"Granted us {name}" if kind != "alliance" else "Allied with us",
                              *GRANTED_MEMORY)
        if kind == "alliance":
            self.add_relation_mod(asked, asker, "Allied with us", *GRANTED_MEMORY)
        for enemy in sorted(self._enemies(asker)):
            if kind != "alliance":
                self.add_relation_mod(enemy, asked, f"Gave {self._name(asker)} {name}", *OPENED_TO_ENEMY)
        text = (f"{self._name(asked)} and {self._name(asker)} sign an alliance." if kind == "alliance"
                else f"{self._name(asked)} grants {self._name(asker)} {name}.")
        for tag in (asker, asked):
            self._log(tag, text)
        self.record("request", asker, asked, text)
        if kind == "alliance":
            self.check_calls()
        return True, text

    # --- Calls to arms -----------------------------------------------------------------------

    def defenders(self, war):
        """The side being attacked: a government facing a rising, or the side declared on."""
        if war.kind == "civil":
            return war.side_a
        return war.side_b

    def check_calls(self):
        """Allies of a nation under attack are called to arms (daily)."""
        self._treaty_state()
        sim = self.sim
        for war in list(sim.wars):
            if not war.active:
                continue
            side = self.defenders(war)
            other = war.side_a if side is war.side_b else war.side_b
            for defender in sorted({self._root(t) for t in side}):
                for ally in self.allies_of(defender):
                    key = f"{war.id}|{ally}"
                    if key in self.calls or war.sides_of(ally) is not None:
                        continue
                    if any(self.allied(ally, self._root(t)) for t in other):
                        self.calls[key] = "torn"          # allied to both sides: it stays out
                        continue
                    if self._root(sim.player_nation) == ally and self.player_controls()[0]:
                        self.calls[key] = "asked"
                        events = getattr(sim, "events", None)
                        if events is not None:
                            events.offer(self.call_event(war, defender, ally), sim.player_nation)
                        continue
                    join = self.relation(ally, defender) >= CALL_REGARD
                    self.answer_call(war, defender, ally, join)

    def call_event(self, war, defender, ally):
        text = (f"{self._name(defender)} calls on our alliance: they are at war ({war.name}). "
                f"Honouring it takes us into the war on their side; refusing ends the alliance, "
                f"and {self._name(defender)} won't forget it.")
        spec = {"war": war.id, "defender": defender, "ally": ally}
        return Event(id=f"call_{war.id}_{ally}", title=f"{self._name(defender)} calls us to arms", text=text,
                     nation=self.sim.player_nation,
                     options=[EventOption("Honour the alliance", {"ally_call": dict(spec, join=True)}),
                              EventOption("Stay out of it", {"ally_call": dict(spec, join=False)})])

    def answer_call(self, war, defender, ally, join):
        self._treaty_state()
        key = f"{war.id}|{ally}"
        if not war.active or war.sides_of(ally) is not None:
            self.calls[key] = "joined" if war.sides_of(ally) is not None else "over"
            return "The war is over." if not war.active else "Already in it."
        if join:
            side = war.sides_of(self._root(defender))[0]
            side.append(ally)
            self.note_start(war)
            war.interventions.append((ally, side[0], self._date()))
            self.calls[key] = "joined"
            text = f"{self._name(ally)} honours its alliance and joins the {war.name} on the side of {self._name(defender)}!"
            enemy = war.sides_of(self._root(defender))[1]
            sim_ = self.sim
            sim_.announce_war(war, f"{self._name(ally)} declares war on {self._name(enemy[0]) if enemy else 'the enemy'}: "
                                   f"it honours its alliance with {self._name(defender)} in the {war.name}.",
                              title="An ally goes to war")
        else:
            self.calls[key] = "refused"
            pact = self.pact("alliance", ally, defender)
            if pact is not None:
                self.pacts.remove(pact)
                self._bump()
            self.add_relation_mod(defender, ally, "Betrayed our alliance", *BETRAYED)
            text = f"{self._name(ally)} stays out of the {war.name}: its alliance with {self._name(defender)} is over."
        for tag in {ally, defender, war.side_a[0], war.side_b[0]}:
            self._log(tag, text)
        self.record("alliance", ally, defender, text, war)
        return text

    # --- Claims --------------------------------------------------------------------------------

    def claims_by(self, tag, on=None):
        """Province ids tag claims (on one nation's land, if given)."""
        self._treaty_state()
        root = self._root(tag)
        found = []
        for claim in self.claims:
            if claim["by"] != root:
                continue
            province = self.sim.game_map.get_province_object_by_id(claim["province"])
            if province is None:
                continue
            if on is None or self._root(getattr(province, "owner", None)) == self._root(on):
                found.append(claim["province"])
        return sorted(found)

    def claimable(self, tag, on):
        """Provinces of on's next to tag's own land that tag doesn't claim yet."""
        root, owner = self._root(tag), self._root(on)
        game_map = self.sim.game_map
        claimed = set(self.claims_by(root))
        found = []
        for province in game_map.provinceObjects:
            if province.iswater or self._root(getattr(province, "owner", None)) != owner or province.province_id in claimed:
                continue
            for near in game_map.get_nearby_provinces(province.province_id):
                other = game_map.get_province_object_by_id(near["id"])
                if other is not None and not other.iswater and self._root(getattr(other, "owner", None)) == root:
                    found.append(province)
                    break
        return sorted(found, key=lambda p: p.province_id)

    def can_claim(self, tag, province_id, by_player=True):
        province = self.sim.game_map.get_province_object_by_id(province_id)
        root = self._root(tag)
        if province is None or province.iswater:
            return False, "Not land."
        owner = self._root(getattr(province, "owner", None))
        if not owner or owner == root or not self.can_deal_with(owner):
            return False, "Not another government's land."
        if province_id in self.claims_by(root):
            return False, "We claim it already."
        if province not in self.claimable(root, owner):
            return False, "Only land next to our own."
        if by_player:
            if not self.player_controls()[0]:
                return False, "The government handles diplomacy."
            player = self.sim.people_manager.get_player()
            if player is not None and player.influence_points < CLAIM_IP:
                return False, f"Needs {CLAIM_IP} influence."
        return True, ""

    def make_claim(self, tag, province_id, by_player=True, note=""):
        ok, why = self.can_claim(tag, province_id, by_player)
        if not ok:
            return False, why
        root = self._root(tag)
        province = self.sim.game_map.get_province_object_by_id(province_id)
        if by_player:
            player = self.sim.people_manager.get_player()
            if player is not None:
                player.influence_points -= CLAIM_IP
        self.claims.append({"by": root, "province": int(province_id), "since": self._date(), "note": note})
        owner = self._root(province.owner)
        text = f"{self._name(root)} claims {province.name} from {self._name(owner)}."
        for t in (root, owner):
            self._log(t, text)
        self.record("claim", root, owner, text)
        return True, text

    def drop_claim(self, tag, province_id):
        root = self._root(tag)
        before = len(self.claims)
        self.claims = [c for c in self.claims if not (c["by"] == root and c["province"] == int(province_id))]
        if len(self.claims) == before:
            return False, "No such claim."
        province = self.sim.game_map.get_province_object_by_id(province_id)
        text = f"{self._name(root)} drops its claim on {getattr(province, 'name', province_id)}."
        self._log(root, text)
        self.record("claim", root, self._root(getattr(province, "owner", None)), text)
        return True, text

    def can_press_claims(self, tag, on, by_player=True):
        root, owner = self._root(tag), self._root(on)
        if not self.claims_by(root, on=owner):
            return False, "We have no claim on their land."
        if self.sim.at_war(root, owner):
            return False, "We are at war with them already."
        if self.allied(root, owner):
            return False, "They are our ally."
        if by_player:
            if not self.player_controls()[0]:
                return False, "The government handles diplomacy."
            player = self.sim.people_manager.get_player()
            if player is not None and (player.action_points < WAR_AP or player.influence_points < WAR_IP):
                return False, f"Needs {WAR_AP} AP and {WAR_IP} IP."
        return True, ""

    def press_claims(self, tag, on, by_player=True):
        """Declare war on the owner of our claims. Returns (ok, text)."""
        ok, why = self.can_press_claims(tag, on, by_player)
        if not ok:
            return False, why
        from politics import War
        sim = self.sim
        root, owner = self._root(tag), self._root(on)
        if by_player:
            player = sim.people_manager.get_player()
            if player is not None:
                player.action_points -= WAR_AP
                player.influence_points -= WAR_IP
        war = War(id=len(sim.wars) + 1, name=f"{self._name(root)}-{self._name(owner)} War", side_a=[root], side_b=[owner],
                  kind="war", started=(sim.current_year, sim.current_month, sim.current_day))
        sim.wars.append(war)
        self.note_start(war)
        claimed = sorted({sim.province_label(pid) for pid in self.claims_by(root, on=owner)})
        sim.announce_war(war, f"{self._name(root)} declares war on {self._name(owner)} over its claims to "
                              f"{', '.join(claimed) if claimed else 'their land'}.")
        for pact in [p for p in self.pacts if p["kind"] != "alliance" and {p["a"], p["b"]} == {root, owner}]:
            self.pacts.remove(pact)
        self._bump()
        claimed = ", ".join(getattr(sim.game_map.get_province_object_by_id(p), "name", str(p))
                            for p in self.claims_by(root, on=owner))
        text = f"{self._name(root)} declares war on {self._name(owner)} to take {claimed}!"
        for t in (root, owner):
            self._log(t, text)
        self.record("war", root, owner, text, war)
        self.check_calls()
        return True, text

    def settle_claims(self, winners, losers):
        """A surrender: the winners keep the claimed provinces they hold; claims met are dropped.
        Returns how many changed hands."""
        win_roots = {self._root(t) for t in winners}
        lose_roots = {self._root(t) for t in losers}
        game_map = self.sim.game_map
        ceded = 0
        kept = []
        for claim in self.claims:
            province = game_map.get_province_object_by_id(claim["province"])
            if (province is not None and claim["by"] in win_roots
                    and self._root(getattr(province, "owner", None)) in lose_roots
                    and self._root(getattr(province, "controller", None)) in win_roots):
                province.owner = province.controller
                data = game_map.get_province_by_id(province.province_id)
                if data is not None:
                    data["owner"] = province.controller
                ceded += 1
                continue
            kept.append(claim)
        self.claims = kept
        if ceded:
            self._bump()
        return ceded

    # --- Monthly -------------------------------------------------------------------------------

    def treaties_month(self):
        """Remembered deeds fade; a grantor that has turned against a beneficiary withdraws."""
        self._treaty_state()
        kept = []
        for mod in self.relation_mods:
            if mod[4] > 1:
                kept.append([mod[0], mod[1], mod[2], mod[3], mod[4] - 1])
        self.relation_mods = kept
        for pact in list(self.pacts):
            if pact["kind"] == "alliance" or pact.get("regime"):
                continue                    # a regime's garrison rights last as long as it does
            grantor = pact["b"]
            if self._root(self.sim.player_nation) == grantor and self.player_controls()[0]:
                continue                    # the player decides for their own nation
            if self.relation(grantor, pact["a"]) < 0:
                self.end_pact(pact["kind"], pact["a"], grantor, by=grantor, why="they no longer trust us")

    def answer_for_player(self, kind, asker):
        """The player's nation, asked by asker: what the government would answer (for the UI)."""
        return self.request_score(kind, asker, self.sim.player_nation)
