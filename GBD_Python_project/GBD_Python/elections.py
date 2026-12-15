"""Presidential elections and campaigning politicians (mixed into PoliticsManager).

Presidency (politics.json, a nation's "presidency": {"term", "next", "by"}): when its term
ends the General Assembly (both houses together) elects the president. The party with the
most seats names its candidate: its leader, unless the leader is the sitting president (no
immediate re-election), else its most influential politician. A new party in power forms a
new cabinet.

Campaigning: in the CAMPAIGN_MONTHS before an election each party sends its politicians
(type 3) out to the districts, one district each: their own if it is contested, else the
most contested one where the party can still win. A campaigner adds support for their
party in that district's vote (influence and political skill), up to CAMPAIGN_DISTRICT_MAX
a party. The player may campaign in a district themselves (CAMPAIGN_HERE_IP influence).
Assignments are kept in politics.campaigners as [district key, party id, person id] and
cleared after the election.

A junta (a long coup, coups.py) holds no elections. A short coup's general election
(politics.general_election [year, month]) elects every house and then the president.
"""

import random

CAMPAIGN_MONTHS = 6
CAMPAIGN_DISTRICT_MAX = 8.0     # points of support one party's campaigners can add in a district
CAMPAIGN_HERE_IP = 10
CONTESTED = (20.0, 60.0)        # a party contests a district where its support is in this range


def _add_months(year, month, months):
    total = year * 12 + (month - 1) + int(months)
    return [total // 12, total % 12 + 1]


class ElectionsMixin:

    # --- Data ----------------------------------------------------------------------

    def presidency_spec(self, tag):
        return (self.gov_spec(tag).get("presidency") or {})

    def setup_presidency(self, tag):
        politics = self.nations.get(tag)
        spec = self.presidency_spec(tag)
        if politics is None or not spec:
            return
        if not getattr(politics, "presidency", None):
            politics.presidency = {"term": int(spec.get("term", 4)),
                                   "next": list(spec.get("next") or [self._year() + int(spec.get("term", 4)), 1]),
                                   "last": []}

    def junta_of(self, tag):
        politics = self.politics_of(tag)
        return getattr(politics, "junta", None) if politics is not None else None

    # --- Campaigning ------------------------------------------------------------------

    def next_election(self, tag):
        """(year, month) of the next election of any kind, or None."""
        politics = self.politics_of(tag)
        if politics is None or self.junta_of(tag):
            return None
        dates = [tuple(h.get("next")) for h in politics.houses.values() if len(h.get("next") or []) == 2]
        presidency = getattr(politics, "presidency", None) or {}
        if len(presidency.get("next") or []) == 2:
            dates.append(tuple(presidency["next"]))
        general = getattr(politics, "general_election", None)
        if general:
            dates.append(tuple(general))
        return min(dates) if dates else None

    def campaign_season(self, tag):
        nxt = self.next_election(tag)
        if nxt is None:
            return False
        now = self._year() * 12 + self._month()
        return 0 <= nxt[0] * 12 + nxt[1] - now <= CAMPAIGN_MONTHS

    def district_of(self, tag, province_id):
        """The key of the district a province votes in."""
        sim = self.simulation
        province = sim.game_map.get_province_object_by_id(province_id) if sim is not None else None
        if province is None:
            return None
        mode = str((self.gov_spec(tag).get("legislature") or {}).get("districts", "provinces"))
        return province.owner if mode == "states" else province.province_id

    def campaigners_in(self, tag, district_key):
        """[(party id, person)] campaigning in the district."""
        politics = self.politics_of(tag)
        found = []
        for key, party_id, person_id in getattr(politics, "campaigners", None) or []:
            if key == district_key:
                person = self._person(person_id)
                if person is not None and person.alive:
                    found.append((party_id, person))
        return found

    @staticmethod
    def campaigner_shift(person):
        return 1.0 + person.influence / 25.0 + getattr(person, "skill_politics", 0) / 50.0

    def district_campaign(self, tag, district_key):
        """{party: support added by its campaigners in the district}."""
        added = {}
        for party_id, person in self.campaigners_in(tag, district_key):
            added[party_id] = min(CAMPAIGN_DISTRICT_MAX, added.get(party_id, 0.0) + self.campaigner_shift(person))
        return added

    def _politicians(self, tag, party_id):
        return [p for p in self.simulation.people_manager.people_list[1:]
                if p is not None and p.alive and p.party == party_id and p.type == 3 and getattr(p, "job", 0) in (0, 3)
                and p.age >= 18 and p.Personality != 0 and getattr(p, "prisoner_of", None) is None
                and self.country_of(p.nation) == tag]

    def assign_campaigners(self, tag):
        """Each party sends its politicians out (AI). The player's own assignment stays."""
        politics = self.nations.get(tag)
        if politics is None or not self.campaign_season(tag):
            return 0
        districts = [d for d in self.districts(tag) if not d.get("offmap")]
        if not districts:
            return 0
        player = self._player()
        kept = [row for row in (politics.campaigners or []) if player is not None and row[2] == player.id]
        count = {}
        for party_id in politics.parties:
            if self.abstains(party_id):
                continue
            people = sorted(self._politicians(tag, party_id), key=lambda p: (-p.influence, p.id))
            for person in people:
                own = self.district_of(tag, person.home)
                choice = None
                home = next((d for d in districts if d["key"] == own), None)
                if home is not None and CONTESTED[0] <= home["support"].get(party_id, 0) <= CONTESTED[1]:
                    choice = home
                if choice is None:
                    contested = [d for d in districts if CONTESTED[0] <= d["support"].get(party_id, 0) <= CONTESTED[1]]
                    pool = contested or districts
                    choice = min(pool, key=lambda d: (count.get((d["key"], party_id), 0),
                                                      -d["population"], str(d["key"])))
                kept.append([choice["key"], party_id, person.id])
                count[(choice["key"], party_id)] = count.get((choice["key"], party_id), 0) + 1
        politics.campaigners = kept
        return len(kept)

    def campaign_here(self, person, province_id):
        """The player campaigns in the district of the province. (ok, text)"""
        tag = self.country_of(person.nation)
        politics = self.politics_of(tag)
        if politics is None or not politics.houses:
            return False, "Your nation holds no elections."
        if politics.civil_war is not None:
            return False, "Nobody campaigns in a civil war."
        if not self.campaign_season(tag):
            nxt = self.next_election(tag)
            return False, ("No election to campaign for." if nxt is None
                           else f"The campaign opens {CAMPAIGN_MONTHS} months before the election of {nxt[1]}/{nxt[0]}.")
        if person.influence_points < CAMPAIGN_HERE_IP:
            return False, f"Campaigning needs {CAMPAIGN_HERE_IP} influence."
        key = self.district_of(tag, province_id)
        if key is None:
            return False, "No such district."
        person.influence_points -= CAMPAIGN_HERE_IP
        politics.campaigners = [row for row in (politics.campaigners or []) if row[2] != person.id]
        politics.campaigners.append([key, person.party, person.id])
        name = next((d["name"] for d in self.districts(tag) if d["key"] == key), str(key))
        self.add_log(tag, f"You campaign in {name} for the {self.party_name(person.party)}.")
        return True, f"You campaign in {name}: +{self.campaigner_shift(person):.1f}% for your party there."

    # --- The presidency ----------------------------------------------------------------

    def presidential_candidate(self, tag, party_id):
        politics = self.nations[tag]
        party = self.party(party_id)
        leader = self._person(getattr(party, "leader_id", 0)) if party is not None else None
        if leader is not None and leader.alive and leader.id != politics.head_of_state and leader.Personality != 0 \
                and getattr(leader, "prisoner_of", None) is None:
            return leader
        people = [p for p in self.simulation.people_manager.people_list[1:]
                  if p is not None and p.alive and p.party == party_id and p.age >= 30 and p.Personality != 0
                  and p.id != politics.head_of_state and getattr(p, "prisoner_of", None) is None
                  and self.country_of(p.nation) == tag]
        politicians = [p for p in people if p.type == 3] or people
        return max(politicians, key=lambda p: (p.influence, getattr(p, "skill_politics", 0), -p.id), default=None)

    def elect_president(self, tag):
        """The General Assembly elects the president. Returns the person, or None."""
        politics = self.nations.get(tag)
        if politics is None or not politics.houses:
            return None
        seats = {}
        for house in politics.houses.values():
            for party_id, n in house.get("seats", {}).items():
                seats[party_id] = seats.get(party_id, 0) + n
        ranked = sorted((pid for pid in seats if seats[pid] > 0 and not self.abstains(pid)),
                        key=lambda pid: (-seats[pid], pid))
        winner = None
        party_id = None
        for pid in ranked:
            winner = self.presidential_candidate(tag, pid)
            if winner is not None:
                party_id = pid
                break
        presidency = getattr(politics, "presidency", None)
        if presidency:
            presidency["last"] = [self._year(), self._month()]
            presidency["next"] = _add_months(self._year(), self._month(), 12 * int(presidency.get("term", 4)))
        if winner is None:
            return None
        changed = party_id != politics.ruling_party
        politics.head_of_state = winner.id
        politics.ruling_party = party_id
        if changed:
            self.new_government(tag)
        self.add_log(tag, f"The General Assembly elects {winner.name} {winner.familyName} "
                          f"({self.party_name(party_id)}) president.")
        return winner

    def general_election(self, tag):
        """Every house, then the president (after a short coup)."""
        politics = self.nations[tag]
        for house_key in sorted(politics.houses):
            self.hold_election(tag, house_key)
        politics.campaign_boost = {}
        politics.general_election = None
        president = self.elect_president(tag)
        politics.campaigners = []
        return president

    def elections_month(self, tag):
        """Monthly: campaigners, a general election, the presidency. (Houses: _elections_due.)"""
        politics = self.nations.get(tag)
        if politics is None:
            return
        if self.junta_of(tag):
            return
        now = (self._year(), self._month())
        general = getattr(politics, "general_election", None)
        if general and tuple(general) <= now:
            self.general_election(tag)
            return
        self.assign_campaigners(tag)
        presidency = getattr(politics, "presidency", None) or {}
        if len(presidency.get("next") or []) == 2 and tuple(presidency["next"]) <= now and politics.civil_war is None:
            self.elect_president(tag)
            politics.campaigners = []
