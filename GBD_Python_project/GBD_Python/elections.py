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

Argentina ("by": "electoral_college", "gran_elector": true) keeps the 1853 constitution:
each district elects a full slate of electors (twice its deputies and senators, the list
with the most votes taking them all); an absolute majority of electors elects, else Congress
picks between the two leaders. The outgoing president, the "gran elector", names his party's
candidate: the scenario's named "candidate" leader while he lives and stays in the party
(Manuel Quintana for 1904), else the one he thinks best of, his own faction's men first. The tally is kept in presidency["college"].

A junta (a long coup, coups.py) holds no elections. A short coup's general election
(politics.general_election [year, month]) elects every house and then the president.
"""

import random

CAMPAIGN_MONTHS = 6
CAMPAIGN_DISTRICT_MAX = 8.0     # points of support one party's campaigners can add in a district
CAMPAIGN_HERE_IP = 10
CONTESTED = (20.0, 60.0)
GRAN_ELECTOR_FACTION = 20      # the outgoing president favours his own faction's men        # a party contests a district where its support is in this range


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

    def _assembly_seats(self, politics):
        seats = {}
        for house in politics.houses.values():
            for party_id, n in house.get("seats", {}).items():
                seats[party_id] = seats.get(party_id, 0) + n
        return seats

    def electoral_college(self, tag, rng=None):
        """Argentina's way (the 1853 constitution): each district elects a full slate of
        electors, twice its deputies and senators, and the list with the most votes takes them
        all. Returns {"electors": [[party, n]], "total": n, "districts": [[name, party, n]]}."""
        deputies, districts = self.house_seats_by_district(tag, "deputies")
        senators, _ = self.house_seats_by_district(tag, "senate")
        electors = {}
        rows = []
        for district in districts:
            n = 2 * (int(deputies.get(district["key"], 0)) + int(senators.get(district["key"], 0)))
            votes = self.district_votes(tag, district, rng)
            if not n or not votes:
                continue
            party_id = max(sorted(votes), key=lambda pid: votes[pid])
            electors[party_id] = electors.get(party_id, 0) + n
            rows.append([district["name"], party_id, n])
        total = sum(electors.values())
        return {"electors": [[pid, electors[pid]] for pid in sorted(electors, key=lambda p: (-electors[p], p))],
                "total": total, "districts": rows}

    def _gran_elector_pick(self, tag, party_id):
        """The outgoing president names his party's candidate (the 'gran elector'): the one he
        thinks best of, of his own faction first, never himself."""
        politics = self.nations[tag]
        head = self._person(politics.head_of_state)
        if head is None or not head.alive or head.party != party_id or head.Personality == 0:
            return None
        people = [p for p in self.simulation.people_manager.people_list[1:]
                  if p is not None and p.alive and p.party == party_id and p.type == 3 and p.age >= 30
                  and p.Personality != 0 and p.id != head.id and getattr(p, "prisoner_of", None) is None
                  and self.country_of(p.nation) == tag]
        named = [(str(spec.get("name", "")), str(spec.get("family", "")))
                 for spec in (getattr(self, "_leader_specs", None) or {}).get(tag, [])
                 if spec.get("role") == "candidate" and int(spec.get("party", 0) or 0) == party_id]
        heir = next((p for p in people if (p.name, p.familyName) in named), None)
        if heir is not None:          # the scenario's man (Quintana in 1904)
            return heir
        score = lambda p: (p.influence + self.opinion(head, p) + (GRAN_ELECTOR_FACTION if p.faction == head.faction else 0))
        return max(people, key=lambda p: (score(p), -p.id), default=None)

    def college_text(self, tag):
        """One line on an electoral college: the last tally, or its size before the first vote."""
        if self.presidency_spec(tag).get("by") != "electoral_college":
            return ""
        politics = self.politics_of(tag)
        college = (getattr(politics, "presidency", None) or {}).get("college")
        if college:
            tally = ", ".join(f"{self.party(pid).short} {n}" for pid, n in college["electors"])
            how = " (Congress chose)" if college.get("by") == "congress" else ""
            return f"Electors {college['year']}: {tally} of {college['total']}{how}"
        size = self.electoral_college(tag)["total"]
        return f"Elected by a college of {size} electors"

    def elect_president(self, tag):
        """Elect the president when the term ends. Returns the person, or None.

        By default the General Assembly (both houses together) elects: the party with the
        most seats names its candidate. With "by": "electoral_college" (Argentina) the
        districts elect electors, and an absolute majority of them elects; short of one,
        Congress chooses between the two leading candidates. Where "gran_elector" is set the
        outgoing president names his party's candidate."""
        politics = self.nations.get(tag)
        if politics is None or not politics.houses:
            return None
        presidency = getattr(politics, "presidency", None) or {}
        spec = self.presidency_spec(tag)
        seats = self._assembly_seats(politics)
        year, month = self._year(), self._month()
        candidates = {}

        def candidate(pid):
            if pid not in candidates:
                person = self._gran_elector_pick(tag, pid) if spec.get("gran_elector") else None
                candidates[pid] = person or self.presidential_candidate(tag, pid)
            return candidates[pid]

        winner = party_id = None
        how = "assembly"
        if spec.get("by") == "electoral_college":
            college = self.electoral_college(tag, random.Random(f"college-{tag}-{year}-{month}"))
            ranked = [pid for pid, _ in college["electors"] if candidate(pid) is not None]
            got = dict((pid, n) for pid, n in college["electors"])
            if ranked and got[ranked[0]] * 2 > college["total"]:
                party_id, how = ranked[0], "college"
            elif ranked:
                pair = ranked[:2]
                party_id = max(pair, key=lambda pid: (seats.get(pid, 0), got[pid], -pid))
                how = "congress"
            presidency["college"] = dict(college, year=year, by=how)
        else:
            ranked = sorted((pid for pid in seats if seats[pid] > 0 and not self.abstains(pid)),
                            key=lambda pid: (-seats[pid], pid))
            party_id = next((pid for pid in ranked if candidate(pid) is not None), None)
        if party_id is not None:
            winner = candidate(party_id)
        if presidency:
            presidency["last"] = [year, month]
            presidency["next"] = _add_months(year, month, 12 * int(presidency.get("term", 4)))
        if winner is None:
            return None
        changed = party_id != politics.ruling_party
        politics.head_of_state = winner.id
        politics.ruling_party = party_id
        if changed:
            self.new_government(tag)
        who = f"{winner.name} {winner.familyName} ({self.party_name(party_id)})"
        if how == "assembly":
            text = f"The General Assembly elects {who} president."
        else:
            college = presidency["college"]
            tally = ", ".join(f"{self.party_name(pid)} {n}" for pid, n in college["electors"])
            text = (f"The electoral college ({tally} of {college['total']} electors) "
                    + (f"elects {who} president." if how == "college"
                       else f"gives nobody a majority: Congress elects {who} president."))
        self.add_log(tag, text)
        return winner

    def general_election(self, tag):
        """Every house, then the president (after a short coup)."""
        politics = self.nations[tag]
        for house_key in sorted(politics.houses):
            self.hold_election(tag, house_key)
        politics.campaign_boost = {}
        politics.general_election = None
        politics.interim = None              # the interim government hands over (junta.py)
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
