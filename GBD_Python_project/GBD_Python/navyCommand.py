"""Who commands a navy: its chief admiral, the navy's faction, the player's control, appointments
and what happens to the ships in a rising. Mixed into navy.NavyManager.

* The chief of a navy is the admiral of its biggest naval HQ (most ships; Uruguay's
  Comandancia General de Marina). A party may have a navy faction (politics.json "navy": true;
  the Colorados' Marina): at the start most naval officers of that party join it, the chief
  always, and the chief leads it.
* The player commands their nation's ships only while the chief is of the player's faction (or
  is the player). Otherwise the navy runs itself, like another nation's AI: it forms its own
  surface and cargo task forces, hunts the enemy's ships and shells enemy troops on the shore,
  so it still fights the player's war. The Navy window's Officers tab lists the officers either
  way.
* Appointments (captains and admirals, swapping posts) and naval promotions cost action points
  and influence. Without control they cost far more (OUTSIDE_IP, OUTSIDE_PROMOTE_FACTOR) and
  every member of the navy faction thinks less of the player for meddling (OUTSIDE_OPINION).
  Appointing an admiral of your own faction to lead the navy (or recruiting the chief) gives
  you the navy.
* The naval academy: at the start, and each month for those who turn 14, some of the young
  officer class (type 1) of a navy's port provinces enter it as naval cadets (job Navy, no
  naval rank); at 18 they are commissioned Lieutenants and wait ashore for a post, first in
  line for one. The player can also commission a civilian straight into the navy, for
  influence (more while the navy isn't theirs) and the naval officers' scorn.
* A ship in one of its own ports can land its crew as a naval brigade (infantry), if the
  province holds the rifles to arm them: the crew goes to 0, the captain leads the brigade and
  the rifles go with it. Re-embarking in the ship's port brings the men (and rifles) back. Like
  the ships, the player commands a naval brigade only while they command the navy; otherwise
  the war AI does, and its counter carries a blue NAVY ribbon.
* In a rising ships go over only if the chief's loyalty is under FLIP_LOYALTY and the chief
  sides with the rising: a ship raising steam in harbour for no reason is noticed, so without
  the chief's cover nobody tries. Then every ship whose captain sides with the rising goes over
  with the chief and puts to sea.
"""
import random

NAVY_JOB = 6
DOCKED, AT_SEA, INTERNED, ANCHORED = 0, 1, 4, 5
IN_PORT = (DOCKED, ANCHORED)
HOME = "home"


def _navy():
    import navy                     # navy imports this module: look it up when used
    return navy


def rank_name(rank):
    return _navy().rank_name(rank)


def captain_rank(crew):
    return _navy().captain_rank(crew)

FLIP_LOYALTY = 35            # the chief's loyalty under which ships may go over in a rising
NAVY_FACTION_SHARE = 0.7     # naval officers of the faction's party who join it at the start
APPOINT_AP = 1
OUTSIDE_IP = 60              # influence for an appointment while the navy isn't ours
OUTSIDE_OPINION = -15        # what each navy-faction member thinks of the player for it
PROMOTE_IP_PER_RANK = 5      # a promotion costs this x the new rank (+1) in influence...
OUTSIDE_PROMOTE_FACTOR = 4   # ...four times that while the navy isn't ours
CHIEF_RANK = 4               # a navy's chief is at least a Commodore
MINISTRY_CHIEF_RANK = 2      # the Navy ministry may name a Commander chief (promoted Commodore)
APPOINTED_OPINION = 10
RELIEVED_OPINION = -20
MEDDLE_REASON = "Meddled in the navy"

NAVAL_CADET_SHARE = 0.3     # of the young officer class of a port province who go to the naval academy
CADET_AGE = 14
ADULT_AGE = 18
CADET_TITLE = "Naval cadet"
CADET_NAVY_GAIN = (1, 2)    # naval skill a cadet gains a month: 1, or 2 on a good month (half the months)
CADET_POLITICS_CHANCE = 0.4 # and a political point in this share of the months (the wardroom and its patrons)
NAVY_COMMISSION_IP = 20      # a civilian's commission into the navy (x OUTSIDE_PROMOTE_FACTOR without control)
COMMISSION_OPINION = -15     # what the naval officers think of someone who bought their way in
BRIGADE_WEAPON_TYPES = (1, 5)   # rifles and shotguns arm a landing party
BRIGADE_SUPPLY_DAYS = 3
BRIGADE_TYPE = 1             # infantry
HQ_UNIT_MEN = 50             # a naval HQ on the map: its staff and clerks
GUARD_MEN = 150              # the marines who guard it (infantry the war AI leaves at its post)
GUARD_TYPE = 1
LAND_HULL = 30               # an AI navy lands the crew of a ship this badly damaged
REQUISITION_AP = 1
REQUISITION_IP_BASE = 5      # + a point per REQUISITION_TONS_PER_IP tons
REQUISITION_TONS_PER_IP = 100
REQUISITION_EVERY_DAYS = 7          # an AI navy short of shipping takes a merchant ship at most this often
PEACE_CHARTERS = 2                  # ... at peace (a charter), at most this many in all
PEACE_CHARTER_NEED = 4000           # ... and only while the planner wants this much more shipped
MERCHANT_OFFICER_TYPES = (2, 5)     # engineers and notables: a merchant ship's own master and mates

AI_BOMBARD_HOPS = 14         # the AI shells shores at most this many water steps away
AI_BOMBARD_MEN = 100         # ...and only troops of at least this many men
AI_BOMBARD_SHELLS = 0.6      # a bombard force goes out again once it has this share of its shells


class NavyCommandMixin:

    # --- Leadership --------------------------------------------------------------------------

    def _politics(self):
        return getattr(self.sim, "politics", None)

    def navy_faction(self, tag):
        """The navy faction of the party governing this nation (None if it has none)."""
        politics = self._politics()
        if politics is None:
            return None
        nation = politics.nation_politics(self._root(tag)) if hasattr(politics, "nation_politics") else None
        if nation is None:
            return None
        for faction in sorted(politics.factions.values(), key=lambda f: f.id):
            if getattr(faction, "navy", False) and faction.party == nation.ruling_party:
                return faction
        for faction in sorted(politics.factions.values(), key=lambda f: f.id):
            if getattr(faction, "navy", False) and faction.party in nation.parties:
                return faction
        return None

    def chief_hq(self, tag):
        """The naval HQ that leads the nation's navy: its biggest (most ships)."""
        root = self._root(tag)
        hqs = [h for h in self.hqs.values() if h.nation == tag or self._root(h.nation) == root]
        if not hqs:
            return None
        return min(hqs, key=lambda h: (-len(self.ships_of_hq(h.id)), h.id))

    def navy_chief(self, tag):
        hq = self.chief_hq(tag)
        person = self._person(hq.admiral_id) if hq is not None else None
        return person if person is not None and getattr(person, "alive", False) else None

    def player_controls_navy(self, tag=None):
        """Does the player command this nation's navy (by default their own)?"""
        sim = self.sim
        tag = tag or getattr(sim, "player_nation", None)
        if tag is None or self._root(tag) != self._root(getattr(sim, "player_nation", None)):
            return False
        player = sim.people_manager.get_player() if getattr(sim, "people_manager", None) else None
        chief = self.navy_chief(tag)
        if chief is None or player is None:
            return True
        if chief.id == player.id:
            return True
        if bool(getattr(player, "faction", 0)) and chief.faction == player.faction:
            return True
        politics = self._politics()
        if (politics is not None and hasattr(politics, "politics_of")
                and politics.politics_of(politics.country_of(getattr(sim, "player_nation", None))) is None
                and not (hasattr(sim, "feudal_player") and sim.feudal_player())):
            return True          # no government above the player (Brazil): the navy is theirs too
        return self.player_holds_navy_ministry()

    def player_holds_navy_ministry(self):
        """Does the player's faction hold the Navy ministry (government.py)? Only where the nation
        has a cabinet: elsewhere the chief alone decides."""
        politics = self._politics()
        tag = getattr(self.sim, "player_nation", None)
        if politics is None or not hasattr(politics, "has_government") or not politics.has_government(tag):
            return False
        return politics.player_holds("navy", tag)

    def ai_runs(self, nation):
        """Is this nation's navy run by the AI (anyone's but the player's, or the player's while
        they don't hold its leadership)?"""
        if self._root(nation) != self._root(getattr(self.sim, "player_nation", None)):
            return True
        return not self.player_controls_navy(nation)

    def player_commands(self, thing):
        if thing is None or getattr(thing, "civilian", False) or getattr(thing, "mission", None) == "trade":
            return False                                              # a merchant sails for its owner
        if hasattr(self.sim, "state_navy_commands") and self.sim.state_navy_commands(thing):
            return True          # a family's squadron or the state's flotilla (stateNavy.py)
        return thing.nation == self.sim.player_nation and self.player_controls_navy(thing.nation)

    def ai_runs_thing(self, thing):
        """ai_runs for one ship or task force: a family's squadron isn't the AI's."""
        if hasattr(self.sim, "state_navy_commands") and self.sim.state_navy_commands(thing):
            return False
        return self.ai_runs(thing.nation)

    def player_command_side(self, battle):
        """The player's side of a battle, if they command their ships there."""
        side = self.player_side(battle)
        return side if side is not None and self.player_controls_navy() else None

    def navy_control_text(self, tag=None):
        tag = tag or getattr(self.sim, "player_nation", None)
        chief = self.navy_chief(tag)
        politics = self._politics()
        if chief is None:
            return True, "The navy answers to you."
        faction = politics.faction_name(chief.faction) if politics is not None else "-"
        name = self.person_name(chief.id)
        if self.player_controls_navy(tag):
            if chief.faction != getattr(self.sim.people_manager.get_player(), "faction", 0) and self.player_holds_navy_ministry():
                return True, f"The navy answers to your Navy ministry: {name} ({faction}) leads it."
            return True, f"The navy answers to you: {name} ({faction}) leads it."
        return False, (f"{name} ({faction}) leads the navy: its ships fight the war on their own. "
                       f"Put one of your faction at its head, or win the Navy ministry, to command them.")

    # --- Officers ------------------------------------------------------------------------------

    @staticmethod
    def rank_ladder():
        return _navy().NAVY_RANKS

    @staticmethod
    def rank_label(rank, short=False):
        ladder = _navy().NAVY_RANKS_SHORT if short else _navy().NAVY_RANKS
        return ladder[rank] if rank is not None and 0 <= rank < len(ladder) else "?"

    def naval_officers(self, tag):
        """[(naval rank, [people])] of the nation's navy, highest rank first."""
        root = self._root(tag)
        groups = {}
        for person in self.sim.people_manager.people_list[1:]:
            if (person is None or not getattr(person, "alive", False) or getattr(person, "job", 0) != NAVY_JOB
                    or self._root(person.nation) != root):
                continue
            rank = getattr(person, "navy_rank", 0)
            groups.setdefault(None if rank is None else int(rank or 0), []).append(person)
        return [(rank, sorted(groups[rank], key=lambda p: (-int(getattr(p, "skill_navy", 0) or 0), p.id)))
                for rank in sorted(groups, key=lambda r: -1 if r is None else r, reverse=True)]

    def post_of(self, person):
        """("captain" | "officer", ship) or ("admiral" | "staff", hq) or (None, None)."""
        post = str(getattr(person, "Unit", "") or "")
        if post.startswith("ship:"):
            ship = self.ships.get(post[5:])
            if ship is not None:
                return ("captain" if ship.captain_id == person.id else "officer"), ship
        if post.startswith("nhq:"):
            hq = self.hqs.get(post[4:])
            if hq is not None:
                return ("admiral" if hq.admiral_id == person.id else "staff"), hq
        return None, None

    def _join_navy_faction(self, people):
        """At the start: most naval officers of the navy faction's party join it, the chief always."""
        politics = self._politics()
        if politics is None:
            return
        changed = False
        for tag in sorted({self._root(h.nation) for h in self.hqs.values()}):
            faction = self.navy_faction(tag)
            if faction is None:
                continue
            chief = self.navy_chief(tag)
            if chief is not None and chief.Personality != 0:
                if chief.party != faction.party:
                    chief.party = faction.party
                chief.faction = faction.id
                faction.leader_id = chief.id
                changed = True
            for person in people:
                if (person is chief or person.Personality == 0 or self._root(person.nation) != tag
                        or person.party != faction.party):
                    continue
                if random.Random(f"navyfaction-{person.id}").random() < NAVY_FACTION_SHARE:
                    person.faction = faction.id
                    changed = True
        if changed and hasattr(politics, "_factions_changed"):
            politics._factions_changed()

    def appoint_cost(self, by):
        """(action points, influence) for an appointment by this person."""
        if by is None:
            return 0, 0
        return APPOINT_AP, (0 if self.player_controls_navy() else OUTSIDE_IP)

    def naval_promotion(self, person, by):
        """(new rank, influence cost, ok, why)."""
        if self.is_naval_cadet(person):
            return None, 0, False, "Still at the naval academy."
        rank = int(getattr(person, "navy_rank", 0) or 0)
        new = rank + 1
        cost = PROMOTE_IP_PER_RANK * (new + 1) * (1 if by is None or self.player_controls_navy() else OUTSIDE_PROMOTE_FACTOR)
        if getattr(person, "job", 0) != NAVY_JOB:
            return None, 0, False, "Only naval officers hold naval ranks."
        if new >= len(_navy().NAVY_RANKS):
            return new, cost, False, "Already an Admiral."
        if by is not None and by.influence_points < cost:
            return new, cost, False, f"Needs {cost} influence."
        return new, cost, True, ""

    def promote_naval(self, person_id, by=None):
        person = self._person(person_id)
        if person is None:
            return False, "No such person."
        new, cost, ok, why = self.naval_promotion(person, by)
        if not ok:
            return False, why
        with self.sim.state_lock:
            if by is not None:
                by.influence_points -= cost
                politics = self._politics()
                if politics is not None:
                    politics.add_opinion_modifier(person, by.id, "Promoted me", APPOINTED_OPINION, months=24)
                angry = self._navy_backlash(by)
            else:
                angry = 0
            person.navy_rank = new
            person.title = rank_name(new)
        return True, f"{self.person_name(person.id)} is promoted.{self._backlash_note(angry)}"

    def captain_candidates(self, ship):
        """Naval officers of its nation who could take the ship: ranked high enough, not at sea elsewhere.
        Merchant ships have their own masters: the navy puts a captain aboard only by requisitioning them."""
        if getattr(ship, "civilian", False):
            return []
        needed = captain_rank(ship.crew)
        return [p for rank, people in self.naval_officers(ship.nation) if rank is not None for p in people
                if p.id != ship.captain_id and int(getattr(p, "navy_rank", 0) or 0) >= needed
                and p.Personality != 0 and self._free_to_move(p, ship.location)]

    def admiral_candidates(self, hq):
        needed = self.admiral_rank_needed(hq)
        return [p for rank, people in self.naval_officers(hq.nation) if rank is not None for p in people
                if p.id != hq.admiral_id and int(getattr(p, "navy_rank", 0) or 0) >= needed
                and p.Personality != 0 and self._free_to_move(p, None)]

    def admiral_rank_needed(self, hq):
        """The naval rank that can lead the HQ. The chief's HQ needs a Commodore, but the Navy
        ministry names a chief from Commanders up and promotes them (MINISTRY_CHIEF_RANK)."""
        if self.chief_hq(hq.nation) is not hq:
            return CHIEF_RANK - 1
        if self._root(hq.nation) == self._root(getattr(self.sim, "player_nation", None)) \
                and self.player_holds_navy_ministry():
            return MINISTRY_CHIEF_RANK
        return CHIEF_RANK

    def _free_to_move(self, person, port):
        """Not aboard a ship at sea or in a battle (a captain in port elsewhere can be sent for), nor
        leading a brigade ashore."""
        if self.brigade_of(person) is not None:
            return False
        kind, place = self.post_of(person)
        if kind in ("captain", "officer"):
            if place.status not in IN_PORT or (getattr(self, "in_battle", None) and self.tf_of(place)
                                                and self.in_battle(self.tf_of(place))):
                return False
        return True

    def appoint_captain(self, ship_id, person_id, by=None):
        ship = self.ships.get(str(ship_id))
        person = self._person(person_id)
        if ship is None or person is None:
            return False, "No such ship or officer."
        if ship.status not in IN_PORT:
            return False, f"The {ship.name} is at sea: a new captain comes aboard in port."
        if person not in self.captain_candidates(ship):
            return False, (f"{self.person_name(person.id)} can't take the {ship.name} "
                           f"(it needs a {rank_name(captain_rank(ship.crew))}, in port).")
        return self._appoint(person, ("captain", ship), by)

    def appoint_admiral(self, hq_id, person_id, by=None):
        hq = self.hqs.get(str(hq_id))
        person = self._person(person_id)
        if hq is None or person is None:
            return False, "No such HQ or officer."
        if person not in self.admiral_candidates(hq):
            return False, f"{self.person_name(person.id)} can't lead the {hq.name} (rank, or at sea)."
        return self._appoint(person, ("admiral", hq), by)

    def _appoint(self, person, target, by):
        ap, ip = self.appoint_cost(by)
        if by is not None:
            if by.action_points < ap:
                return False, f"Needs {ap} action point."
            if by.influence_points < ip:
                return False, f"Needs {ip} influence: the navy isn't yours to command."
        kind, place = target
        current = self._person(place.captain_id if kind == "captain" else place.admiral_id)
        politics = self._politics()
        navy_faction = self.navy_faction(getattr(self.sim, "player_nation", None))
        # Ousting the navy's own chief (a Marina man) offends the Marina even from the ministry.
        ousts_chief = (by is not None and kind == "admiral" and current is not None and navy_faction is not None
                       and self.chief_hq(place.nation) is place and current.faction == navy_faction.id
                       and getattr(by, "faction", 0) != navy_faction.id)
        with self.sim.state_lock:
            if by is not None:
                by.action_points -= ap
                by.influence_points -= ip
            old = self.post_of(person)
            self._unpost(person)
            if current is not None:
                self._unpost(current)
            promoted = (kind == "admiral" and self.chief_hq(place.nation) is place
                        and int(getattr(person, "navy_rank", 0) or 0) < CHIEF_RANK)
            if promoted:
                person.navy_rank = CHIEF_RANK          # the ministry names its chief a Commodore
            self._put(person, kind, place)
            if current is not None:
                if old[0] is not None:
                    self._put(current, old[0], old[1])        # the old holder takes the new one's post
                else:
                    current.Unit = ""                         # ashore, awaiting a post
            if by is not None and politics is not None:
                politics.add_opinion_modifier(person, by.id, "Gave me a command", APPOINTED_OPINION, months=12)
                if current is not None:
                    politics.add_opinion_modifier(current, by.id, "Relieved me of command", RELIEVED_OPINION, months=12)
            angry = self._navy_backlash(by, force=ousts_chief) if by is not None else 0
        where = f"the {place.name}"
        text = f"{self.person_name(person.id)} takes command of {where}."
        if promoted:
            text = f"Promoted {rank_name(CHIEF_RANK)}, " + text
        if current is not None:
            text += f" {self.person_name(current.id)} " + (
                f"goes to {self._post_label(current)}." if old[0] is not None else "goes ashore.")
        if kind == "admiral" and self.chief_hq(place.nation) is place:
            ok, line = self.navy_control_text(place.nation)
            text += " " + line
        return True, text + self._backlash_note(angry)

    def _post_label(self, person):
        kind, place = self.post_of(person)
        if kind is None:
            return "shore"
        return {"captain": "command the", "officer": "serve on the", "admiral": "lead the",
                "staff": "the staff of the"}[kind] + " " + place.name

    def _unpost(self, person):
        kind, place = self.post_of(person)
        if kind == "captain":
            place.captain_id = 0
        elif kind == "officer":
            place.officers.remove(person.id)
        elif kind == "admiral":
            place.admiral_id = 0
        elif kind == "staff":
            place.staff.remove(person.id)
        person.Unit = ""

    def _put(self, person, kind, place):
        if kind == "captain":
            place.captain_id = person.id
            person.Unit = f"ship:{place.id}"
        elif kind == "officer":
            place.officers.append(person.id)
            person.Unit = f"ship:{place.id}"
        elif kind == "admiral":
            place.admiral_id = person.id
            person.Unit = f"nhq:{place.id}"
        elif kind == "staff":
            place.staff.append(person.id)
            person.Unit = f"nhq:{place.id}"
        person.give_job(NAVY_JOB)
        person.title = rank_name(int(getattr(person, "navy_rank", 0) or 0))

    def _navy_backlash(self, by, force=False):
        """Meddling in a navy that isn't ours (or, force, ousting its own chief): its faction
        resents it. Returns how many."""
        if by is None or getattr(by, "Personality", 0) != 0 or (self.player_controls_navy() and not force):
            return 0
        politics = self._politics()
        faction = self.navy_faction(getattr(self.sim, "player_nation", None))
        if politics is None or faction is None:
            return 0
        angry = 0
        for person in self.sim.people_manager.people_list[1:]:
            if person is None or not getattr(person, "alive", False) or person.faction != faction.id or person is by:
                continue
            mods = person.opinion_modifiers.setdefault(by.id, [])
            mods[:] = [m for m in mods if m[0] != MEDDLE_REASON]
            politics.add_opinion_modifier(person, by.id, MEDDLE_REASON, OUTSIDE_OPINION, months=12)
            angry += 1
        if angry:
            politics.add_log(self._root(by.nation), f"The {faction.name} resents the army's meddling in the navy.")
        return angry

    @staticmethod
    def _backlash_note(angry):
        return f" The navy faction resents it ({angry} officers)." if angry else ""

    # --- A rising -----------------------------------------------------------------------------

    def _sides_with_rising(self, person, party_id, rebel_leader, head_of_state):
        if person is None or not getattr(person, "alive", False):
            return False
        if person.Personality == 0 or rebel_leader is None or head_of_state is None:
            return person.party == party_id
        return self._politics().joins_rising(person, rebel_leader, head_of_state)

    def rising_ships(self, nation_tag, rebel_tag, party_id, rebel_leader, head_of_state):
        """Ships that go over to a rising (behind a chief of low loyalty who rises too), and crews
        that mutiny without the chief's backing: a captain who sides with the rising takes the
        men ashore as a brigade for the rebels, leaving the ship behind. Returns the ships that went over."""
        going = self._ships_go_over(nation_tag, rebel_tag, party_id, rebel_leader, head_of_state)
        self._mutinies(nation_tag, rebel_tag, party_id, rebel_leader, head_of_state, {s.id for s in going})
        return going

    def _mutinies(self, nation_tag, rebel_tag, party_id, rebel_leader, head_of_state, gone):
        sim = self.sim
        found = []
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            if (ship.id in gone or ship.nation != nation_tag or ship.civilian or ship.status not in IN_PORT
                    or self.is_water(ship.location) or getattr(ship, "landed_unit", None) or ship.current_crew <= 0):
                continue
            captain = self._person(ship.captain_id)
            if not self._sides_with_rising(captain, party_id, rebel_leader, head_of_state):
                continue
            tf = self.tf_of(ship)
            if tf is not None and getattr(self, "in_battle", None) and self.in_battle(tf):
                continue
            if tf is not None:
                tf.ship_ids.remove(ship.id)
                ship.tf_id = None
                if not tf.ship_ids:
                    self.task_forces.pop(tf.id, None)
                else:
                    self._sync(tf)
            ok, text, unit = self.land_crew(ship.id, why="the captain takes them over to the rising", armed_only=False)
            if not ok:
                continue
            unit.officers = []                         # the officers stay with the ship
            sim.transfer_unit(unit, rebel_tag)
            unit.name = f"{ship.name} Mutineers"
            ship.captain_id = 0
            ship.landed_unit = None
            ship.recruiting = True                     # a new crew is signed on in port
            found.append(ship)
            self._tell(nation_tag, f"Mutiny on the {ship.name}: {self.person_name(captain.id)} takes "
                                   f"{unit.soldiers} men ashore to join the rising.", public=True)
            self._replace_mutineer(ship, party_id, rebel_leader, head_of_state)
        return found

    def _replace_mutineer(self, ship, party_id, rebel_leader, head_of_state):
        """The ship's admiral puts a new captain aboard: the most senior officer still loyal, or
        else a man from ashore. With no admiral (or one who sides with the rising) nobody does, and
        the first officer takes command in time (fill_posts)."""
        hq = self.hqs.get(str(ship.hq_id)) if ship.hq_id else self.chief_hq(ship.nation)
        admiral = self._person(getattr(hq, "admiral_id", 0) or 0) if hq is not None else None
        if (admiral is None or not admiral.alive
                or self._sides_with_rising(admiral, party_id, rebel_leader, head_of_state)):
            return None
        loyal = [self._person(i) for i in ship.officers]
        loyal = [p for p in loyal if p is not None and p.alive
                 and not self._sides_with_rising(p, party_id, rebel_leader, head_of_state)]
        if loyal:
            person = max(loyal, key=lambda p: (int(getattr(p, "navy_rank", 0) or 0), p.skill_navy, -p.id))
            ship.officers.remove(person.id)
        else:
            person = self._recruit(ship.nation, [ship.home], best=True)
            if person is None:
                return None
        self._post(person, captain_rank(ship.crew), f"ship:{ship.id}")
        ship.captain_id = person.id
        self._tell(ship.nation, f"{self.person_name(admiral.id)} gives {self.person_name(person.id)} "
                                f"command of the {ship.name}, which is recruiting a new crew.")
        return person

    def _ships_go_over(self, nation_tag, rebel_tag, party_id, rebel_leader, head_of_state):
        chief = self.navy_chief(nation_tag)
        if (chief is None or chief.loyalty >= FLIP_LOYALTY
                or not self._sides_with_rising(chief, party_id, rebel_leader, head_of_state)):
            return []
        going = [s for s in sorted(self.ships.values(), key=lambda s: s.id)
                 if s.nation == nation_tag and s.status != INTERNED and not s.civilian
                 and not (self.tf_of(s) and getattr(self, "in_battle", None) and self.in_battle(self.tf_of(s)))
                 and self._sides_with_rising(self._person(s.captain_id), party_id, rebel_leader, head_of_state)]
        if not going:
            return []
        hq = self.chief_hq(nation_tag)
        if hq is not None and hq.admiral_id == chief.id:
            self._unpost(chief)                        # the chief goes over: the HQ needs a new one
        ids = {s.id for s in going}
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            ours = [s for s in self.tf_ships(tf) if s.id in ids]
            if not ours:
                continue
            if len(ours) == len(tf.ship_ids):
                tf.nation = rebel_tag
                for ship in ours:
                    ship.nation = rebel_tag
                self._sync(tf)
                self._put_to_sea(tf)
            else:
                for ship in ours:
                    tf.ship_ids.remove(ship.id)
                    ship.nation = rebel_tag
                group = self._new_tf(rebel_tag, ours, tf.location, self._mission_for(ours))
                group.status = tf.status if self.is_water(tf.location) else DOCKED
                self._sync(tf)
                self._put_to_sea(group)
            ids -= {s.id for s in ours}
        loose = {}
        for ship in going:
            if ship.id in ids:
                ship.nation = rebel_tag
                ship.status = DOCKED if not self.is_water(ship.location) else AT_SEA
                loose.setdefault(ship.location, []).append(ship)
        for location, ships in sorted(loose.items()):
            group = self._new_tf(rebel_tag, ships, location, self._mission_for(ships))
            group.status = DOCKED if not self.is_water(location) else AT_SEA
            self._put_to_sea(group)
        names = ", ".join(s.name for s in going)
        self._tell(nation_tag, f"{self.person_name(chief.id)} takes the navy over to the rising: "
                               f"{names} raise steam and go over.", public=True)
        return going

    def _put_to_sea(self, tf):
        """A force that went over in an enemy port slips out to the nearest water deep enough."""
        tf.automatic = True
        if self.is_water(tf.location):
            return
        draft = self.tf_draft(tf)
        for water in sorted(self._neighbours(tf.location)):
            if self.is_water(water) and self.depth_of(water) >= draft and self.order_move(tf.id, water):
                return

    # --- The AI shells the shore ------------------------------------------------------------------

    def ai_bombard(self):
        """An AI navy at war with an enemy that has no ships to fight shells the enemy's troops on
        the shore: free gun ships in home ports form a bombard task force, and a bombard force
        lying at home with most of its shells goes out again."""
        armed = {self._root(s.nation) for s in self.ships.values() if s.status != INTERNED}
        busy = set()
        for tf in sorted(self.task_forces.values(), key=lambda t: t.number):
            if (tf.mission != "bombard" or not self.ai_runs_thing(tf) or getattr(tf, "bombard_target", None)
                    or tf.route or (getattr(self, "in_battle", None) and self.in_battle(tf))):
                continue
            if tf.status not in IN_PORT:
                if not getattr(tf, "returning", False):
                    self.send_home(tf, "no enemy to shell")
                continue
            if self.tf_shells_share(tf) >= AI_BOMBARD_SHELLS:
                target = self._ai_bombard_target(tf)
                if target is not None:
                    self.order_bombard(tf.id, target)
                    busy.add(target)
        groups = {}
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            root = self._root(ship.nation)
            if (not self.ai_runs_thing(ship) or ship.tf_id or ship.status != DOCKED or ship.guns <= 0
                    or not _navy().is_warship(ship)
                    or not ship.can_sail() or self.port_standing(ship.nation, ship.location) != HOME
                    or not all(b.get("shells", 0) > 0 for b in ship.batteries if b["count"])):
                continue
            enemies = [o for o in sorted(self._war_roots(root)) if o != root]
            if not enemies or any(o in armed for o in enemies):
                continue                               # nobody at war, or ships to fight first
            groups.setdefault((ship.nation, ship.location), []).append(ship)
        for (nation, port), ships in sorted(groups.items()):
            probe = _Probe(nation, port, max(s.draft for s in ships), ships)
            target = self._ai_bombard_target(probe, avoid=busy)
            if target is None:
                continue
            tf, _ = self.form_task_force([s.id for s in ships], "bombard")
            if tf is not None:
                ok, _ = self.order_bombard(tf.id, target)
                if ok:
                    busy.add(target)
                    self._tell(nation, f"{tf.name} puts to sea from {self.province_name(port)} "
                                       f"to shell the enemy at {self.province_name(target)}.")

    def _war_roots(self, root):
        roots = set()
        for war in getattr(self.sim, "wars", []):
            sides = war.sides_of(root) if war.active else None
            if sides is not None:
                roots |= {self._root(t) for t in sides[1]}
        return roots

    def _ai_bombard_target(self, tf, avoid=()):
        """The enemy-held shore province with the most enemy men that the force can reach."""
        best = None
        for province in self.sim.game_map.provinceObjects:
            pid = province.province_id
            if province.iswater or pid in avoid or not self.sim.at_war(tf.nation, getattr(province, "controller", None)):
                continue
            if not any(self.is_water(w) for w in self._neighbours(pid)):
                continue
            men = sum(int(getattr(u, "soldiers", 0) or 0) for u in self._bombard_enemies(tf, pid))
            if men < AI_BOMBARD_MEN:
                continue
            spot = self.bombard_spot(tf, pid)
            if spot is None:
                continue
            route = self.path(tf, spot)
            if route is None or len(route) > AI_BOMBARD_HOPS:
                continue
            key = (-men, len(route), pid)
            if best is None or key < best[0]:
                best = (key, pid)
        return best[1] if best else None


class NavyPeopleMixin:
    """The naval academy, commissions and naval brigades (see the module notes)."""

    # --- The academy ----------------------------------------------------------------------------

    def _navy_roots(self):
        return {self._root(h.nation) for h in self.hqs.values()}

    def academy_tick(self):
        """Enrol the young of the navies' ports (14-17) and commission the cadets who came of age."""
        roots = self._navy_roots()
        sim = self.sim
        for person in sim.people_manager.people_list[1:]:
            if person is None or not getattr(person, "alive", False) or person.Personality == 0:
                continue
            if self.is_naval_cadet(person):
                self._train_cadet(person)
                if person.age >= ADULT_AGE:
                    person.navy_rank = 0
                    person.title = rank_name(0)
                    self._tell(person.nation, f"{self.person_name(person.id)} leaves the naval academy "
                                              f"a Lieutenant.")
                continue
            if (person.type != 1 or getattr(person, "job", 0) or getattr(person, "Unit", 0) not in (0, None, "")
                    or not CADET_AGE <= person.age < ADULT_AGE or self._root(person.nation) not in roots
                    or not self.is_port(person.home)):
                continue
            if random.Random(f"naval-academy-{person.id}").random() < NAVAL_CADET_SHARE:
                person.give_job(NAVY_JOB)
                person.navy_rank = None
                person.title = CADET_TITLE
                person.Unit = ""

    def _train_cadet(self, person):
        """A month at the academy: naval skill, and some politics. Rolled on the cadet's own seed
        for the month, so it takes nothing from the game's random numbers."""
        sim = self.sim
        roll = random.Random(f"cadet-{person.id}-{getattr(sim, 'current_year', 0)}-{getattr(sim, 'current_month', 0)}")
        low, high = CADET_NAVY_GAIN
        person.skill_navy = min(100, int(person.skill_navy) + (high if roll.random() < 0.5 else low))
        if roll.random() < CADET_POLITICS_CHANCE:
            person.skill_politics = min(100, int(person.skill_politics) + 1)

    @staticmethod
    def is_naval_cadet(person):
        return getattr(person, "job", 0) == NAVY_JOB and getattr(person, "navy_rank", 0) is None

    def commission_candidates(self, tag):
        """Civilians of the nation who could be commissioned into the navy, best seamen first."""
        root = self._root(tag)
        politics = self._politics()
        found = [p for p in self.sim.people_manager.people_list[1:]
                 if p is not None and getattr(p, "alive", False) and p.Personality != 0 and p.age >= ADULT_AGE
                 and self._root(p.nation) == root and not getattr(p, "job", 0) and p.type != 1
                 and getattr(p, "Unit", 0) in (0, None, "")
                 and not (politics is not None and politics.leaders_of(p))]
        return sorted(found, key=lambda p: (-int(getattr(p, "skill_navy", 0) or 0), p.id))

    def commission_cost(self, by):
        if by is None:
            return 0
        return NAVY_COMMISSION_IP * (1 if self.player_controls_navy() else OUTSIDE_PROMOTE_FACTOR)

    def commission_naval(self, person_id, by=None):
        person = self._person(person_id)
        if person is None or person not in self.commission_candidates(person.nation):
            return False, "They can't take a naval commission."
        if by is not None and self._root(person.nation) != self._root(by.nation):
            return False, "Not of your nation."
        cost = self.commission_cost(by)
        if by is not None and by.influence_points < cost:
            return False, f"Needs {cost} influence."
        politics = self._politics()
        with self.sim.state_lock:
            if by is not None:
                by.influence_points -= cost
                if politics is not None:
                    politics.add_opinion_modifier(person, by.id, "Gave me a commission", APPOINTED_OPINION, months=24)
            person.give_job(NAVY_JOB)
            person.navy_rank = 0
            person.title = rank_name(0)
            person.Unit = ""
            if politics is not None:
                for _, people in self.naval_officers(person.nation):
                    for officer in people:
                        if officer.id != person.id and officer.Personality != 0 and officer.navy_rank is not None:
                            politics.add_opinion_modifier(officer, person.id, "Bought a commission",
                                                          COMMISSION_OPINION, months=24)
            angry = self._navy_backlash(by) if by is not None else 0
        return True, (f"{self.person_name(person.id)} is commissioned a Lieutenant in the navy. "
                      f"The naval officers grumble.{self._backlash_note(angry)}")

    # --- Naval brigades ---------------------------------------------------------------------------

    def brigade_weapons(self, province_id):
        """{equipment id: count} of rifles and shotguns in the province, best first."""
        province = self._province_object(province_id)
        if province is None:
            return {}
        types = getattr(self.sim, "equipment_types", {}) or {}
        stock = {}
        for eid, count in sorted(getattr(province, "equipment", {}).items(),
                                 key=lambda kv: (-getattr(types.get(int(kv[0])), "dd", 0), int(kv[0]))):
            item = types.get(int(eid))
            if item is not None and item.type in BRIGADE_WEAPON_TYPES and count > 0:
                stock[int(eid)] = int(count)
        return stock

    # --- Naval HQs on the map ------------------------------------------------------------------------

    @staticmethod
    def is_naval_unit(unit):
        return bool(getattr(unit, "naval_ship", None) or getattr(unit, "naval_hq", None)
                    or getattr(unit, "naval_guard", None))

    def _rifle_for(self, nation):
        types = getattr(self.sim, "equipment_types", {}) or {}
        rifles = [e for e in types.values() if e.type == 1]
        if not rifles:
            return None
        root = self._root(nation)
        return max(rifles, key=lambda e: (e.country_prod in (nation, root), e.dd, -e.id)).id

    def _place_unit(self, unit, parent):
        province = self._province_object(unit.location)
        if province is not None:
            province.units_in_here.append(unit.id)
            province.units_from_here.append(unit.id)
        if parent is not None and unit.id not in parent.subordinate_units_ids:
            parent.subordinate_units_ids.append(unit.id)

    def build_hq_units(self):
        """Each naval HQ stands on the map as an HQ unit (led by its admiral, its staff the
        officers) with a guard of marines under it, led by a naval officer."""
        from units import create_unit
        sim = self.sim
        for hq in sorted(self.hqs.values(), key=lambda h: h.id):
            if sim._find_unit_by_id(getattr(hq, "unit_id", None)) is not None:
                continue
            group = sim._army_group_for(hq.nation)
            unit = create_unit(sim.armies, name=hq.name, nation=hq.nation, location=hq.location, home=hq.location,
                               army=group.id, soldiers=HQ_UNIT_MEN, type_of_unit=5, leader_id=hq.admiral_id or 0,
                               reserve=0, logistics=20, suply=HQ_UNIT_MEN * BRIGADE_SUPPLY_DAYS, status=1)
            unit.naval_hq = hq.id
            unit.officers = list(hq.staff)
            hq.unit_id = unit.id
            self._place_unit(unit, sim.main_hq_for(hq.nation))
            guard = create_unit(sim.armies, name=f"{hq.name} Guard", nation=hq.nation, location=hq.location,
                                home=hq.location, army=group.id, soldiers=GUARD_MEN, type_of_unit=GUARD_TYPE,
                                leader_id=0, reserve=0, logistics=20, suply=GUARD_MEN * BRIGADE_SUPPLY_DAYS,
                                status=1)
            guard.naval_guard = hq.id
            rifle = self._rifle_for(hq.nation)
            if rifle is not None:
                guard.equipment[rifle] = guard.equipment.get(rifle, 0) + GUARD_MEN
            hq.guard_id = guard.id
            self._place_unit(guard, unit)
            self._guard_commander(hq, guard)
            self._fit_rank(self._person(hq.admiral_id), unit)
            sim.update_leadership(unit)

    def _guard_commander(self, hq, guard):
        leader = self._person(getattr(guard, "leader_id", 0) or 0)
        if leader is not None and leader.alive and getattr(leader, "Unit", None) == guard.id:
            return
        person = self._recruit(hq.nation, [hq.location])
        if person is None:
            return
        self._post(person, max(1, int(getattr(person, "navy_rank", 0) or 0)), "")
        person.Unit = guard.id
        guard.set_unit_leader(person.id)
        self._fit_rank(person, guard)
        self.sim.update_leadership(guard)

    def sync_hq_units(self):
        """Daily: the HQ unit follows its admiral and staff (and the HQ follows the unit); the guard
        gets a new commander if it lost one."""
        sim = self.sim
        for hq in sorted(self.hqs.values(), key=lambda h: h.id):
            unit = sim._find_unit_by_id(getattr(hq, "unit_id", None))
            if unit is None:
                continue
            if getattr(unit, "leader_id", 0) != (hq.admiral_id or 0):
                unit.set_unit_leader(hq.admiral_id or 0)
                self._fit_rank(self._person(hq.admiral_id), unit)
            unit.officers = [i for i in hq.staff]
            if unit.nation == hq.nation and unit.location != hq.location and not self.is_water(unit.location):
                hq.location = unit.location
            sim.update_leadership(unit)
            guard = sim._find_unit_by_id(getattr(hq, "guard_id", None))
            if guard is not None:
                self._guard_commander(hq, guard)

    def _fit_rank(self, person, unit):
        """A naval officer leading a unit on land holds the army rank it needs (their naval title stays)."""
        if person is None:
            return
        needed = self.sim.required_rank(unit)
        if getattr(person, "rank", None) is None or person.rank < needed:
            person.rank = needed

    def hq_unit_of(self, hq_id):
        hq = self.hqs.get(str(hq_id))
        return self.sim._find_unit_by_id(getattr(hq, "unit_id", None)) if hq is not None else None

    def _brigade_parent(self, ship):
        return self.hq_unit_of(ship.hq_id) or self.sim.main_hq_for(ship.nation)

    # --- When an AI navy lands its crews -------------------------------------------------------------

    def _land_spot(self, ship):
        """Where the crew could go ashore: its port, or (a ship out of coal at sea) a shore of ours
        beside it with the rifles for them."""
        if not self.is_water(ship.location):
            return ship.location
        tf = self.tf_of(ship)
        stranded = (not ship.issailboat and ship.fuel <= 0) or (tf is not None and getattr(tf, "out_of_fuel", False))
        if not stranded:
            return None
        for pid in sorted(self._neighbours(ship.location)):
            if (not self.is_water(pid) and self.port_standing(ship.nation, pid) == HOME
                    and sum(self.brigade_weapons(pid).values()) >= ship.current_crew):
                return pid
        return None

    def land_reason(self, ship):
        """Why an AI captain would take the crew ashore: the ship is wrecked or out of coal (or None)."""
        if ship.civilian or getattr(ship, "landed_unit", None) or ship.current_crew <= 0:
            return None
        if ship.hull < LAND_HULL:
            return "the ship is too badly damaged to fight"
        if not ship.issailboat and ship.fuel <= 0:
            return "the ship has no coal"
        return None

    def ai_land_crews(self):
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            if not self.ai_runs_thing(ship):
                continue
            why = self.land_reason(ship)
            if why is None or (self.tf_of(ship) and getattr(self, "in_battle", None) and self.in_battle(self.tf_of(ship))):
                continue
            where = self._land_spot(ship)
            if where is None:
                continue
            tf = self.tf_of(ship)
            if tf is not None and not self.is_water(where) and where == ship.location:
                if len(tf.ship_ids) == 1:
                    self._dissolve(tf, ship.status if ship.status in IN_PORT else DOCKED)
                elif not self.detach(ship.id)[0]:
                    continue
            ok, text, _ = self.land_crew(ship.id, where=where, why=why)

    # --- Merchant shipping ---------------------------------------------------------------------------

    def merchant_ships(self, tag):
        root = self._root(tag)
        return sorted((s for s in self.ships.values() if s.civilian and self._root(s.nation) == root),
                      key=lambda s: s.id)

    def requisition_cost(self, ship, by):
        """(action points, influence) to take a merchant ship into the navy."""
        if by is None:
            return 0, 0
        ip = REQUISITION_IP_BASE + ship.displacement // REQUISITION_TONS_PER_IP
        return REQUISITION_AP, ip * (1 if self.player_controls_navy() else OUTSIDE_PROMOTE_FACTOR)

    def can_requisition(self, ship, by=None):
        if ship is None or not ship.civilian:
            return False, "Not a merchant ship."
        if by is not None and self._root(ship.nation) != self._root(by.nation):
            return False, "Only our own merchant ships."
        if by is not None and getattr(by, "Personality", None) == 0 and not self.player_controls_navy(ship.nation):
            return False, "The navy isn't ours: hold the Navy ministry or put one of your faction at its head."
        if ship.status not in IN_PORT or self.port_standing(ship.nation, ship.location) != HOME:
            return False, f"The {ship.name} must lie in one of our ports."
        ap, ip = self.requisition_cost(ship, by)
        if by is not None and (by.action_points < ap or by.influence_points < ip):
            return False, f"Needs {ap} AP and {ip} IP."
        return True, ""

    def requisition(self, ship_id, by=None):
        """A merchant ship joins the navy: under the chief HQ, with a captain and officers."""
        ship = self.ships.get(str(ship_id))
        ok, why = self.can_requisition(ship, by)
        if not ok:
            return False, why
        ap, ip = self.requisition_cost(ship, by)
        with self.sim.state_lock:
            if by is not None:
                by.action_points -= ap
                by.influence_points -= ip
            ship.civilian = False
            hq = self.chief_hq(ship.nation)
            ship.hq_id = hq.id if hq is not None else None
            self._crew_ship(ship)
            angry = self._navy_backlash(by) if by is not None else 0
        text = f"The navy requisitions the {ship.name} ({ship.kind_label().lower()}, {ship.cargocapacity} t)."
        self._tell(ship.nation, text)
        return True, text + self._backlash_note(angry)

    def _crew_ship(self, ship):
        """A captain and officers for a requisitioned ship: naval officers if any are free, or else
        its own master and mates (engineers and notables of the port) take naval rank."""
        if not ship.captain_id:
            person = (self._recruit(ship.nation, [ship.home], best=True)
                      or self._recruit(ship.nation, [ship.home], best=True, types=MERCHANT_OFFICER_TYPES))
            if person is not None:
                self._post(person, captain_rank(ship.crew), f"ship:{ship.id}")
                ship.captain_id = person.id
        wanted = min(_navy().MAX_SHIP_OFFICERS, 1 + ship.crew // _navy().CREW_PER_OFFICER)
        while len(ship.officers) < wanted:
            person = (self._recruit(ship.nation, [ship.home])
                      or self._recruit(ship.nation, [ship.home], types=MERCHANT_OFFICER_TYPES))
            if person is None:
                break
            self._post(person, 0, f"ship:{ship.id}")
            ship.officers.append(person.id)

    def ai_requisition(self):
        """An AI navy whose supply planner wanted more shipping than it had takes a merchant ship
        (a steamer before a sailing ship, the biggest first), at most once a week; at peace only
        while it wants more than a ship's load, and at most PEACE_CHARTERS in all."""
        sim = self.sim
        day = getattr(sim, "current_day", 0)
        if day % REQUISITION_EVERY_DAYS:
            return
        for root in sorted({self._root(s.nation) for s in self.ships.values() if s.civilian}):
            if not self.ai_runs(root):
                continue
            manager = sim._get_logistics_manager(root) if hasattr(sim, "_get_logistics_manager") else None
            if manager is None or getattr(manager, "ship_shortfall", 0) <= 0:
                continue
            at_war = bool(self._war_roots(root))
            if not at_war:
                charters = self.__dict__.setdefault("peace_charters", {})
                if charters.get(root, 0) >= PEACE_CHARTERS or manager.ship_shortfall < PEACE_CHARTER_NEED:
                    continue
            pool = [s for s in self.merchant_ships(root) if self.can_requisition(s)[0] and s.kind == "cargo_ship"]
            if not pool:
                continue
            ship = min(pool, key=lambda s: (s.issailboat, -s.cargocapacity, s.id))
            self.requisition(ship.id)
            if not at_war:
                charters[root] = charters.get(root, 0) + 1

    def can_land(self, ship, where=None):
        """(ok, why not) for landing the ship's crew as a naval brigade: in its port, or (where) on a
        shore beside it."""
        if ship is None:
            return False, "No such ship."
        if ship.civilian:
            return False, f"The {ship.name} is a merchant ship."
        if getattr(ship, "landed_unit", None):
            return False, f"The {ship.name}'s crew is already ashore."
        where = ship.location if where is None else where
        if self.is_water(where):
            return False, f"The {ship.name} must lie in port."
        if where == ship.location and (ship.status not in IN_PORT or ship.tf_id):
            return False, (f"Take the {ship.name} out of its task force first." if ship.tf_id
                           else f"The {ship.name} must lie in port.")
        if self.port_standing(ship.nation, where) != HOME:
            return False, "Only in one of our own ports."
        captain = self._person(ship.captain_id)
        if captain is None or not captain.alive or getattr(captain, "Unit", None) != f"ship:{ship.id}":
            return False, f"The {ship.name} has no captain to lead them."
        if ship.current_crew <= 0:
            return False, f"The {ship.name} has no crew aboard."
        arms = sum(self.brigade_weapons(where).values())
        if arms < ship.current_crew:
            return False, (f"{self.province_name(where)} holds {arms} rifles: "
                           f"{ship.current_crew} are needed.")
        return True, ""

    def land_crew(self, ship_id, where=None, why=None, armed_only=True):
        """The crew goes ashore as a naval brigade under the captain, the officers with them.
        (ok, message, unit). armed_only=False: mutineers, who take what rifles there are."""
        from units import create_unit
        ship = self.ships.get(str(ship_id))
        where = ship.location if ship is not None and where is None else where
        ok, reason = self.can_land(ship, where)
        if not ok and (armed_only or "rifles" not in reason):
            return False, reason, None
        sim = self.sim
        province = self._province_object(where)
        captain = self._person(ship.captain_id)
        men = int(ship.current_crew)
        with sim.state_lock:
            group = sim._army_group_for(ship.nation)
            unit = create_unit(sim.armies, name=f"{ship.name} Naval Brigade", nation=ship.nation,
                               location=where, home=where, army=group.id, soldiers=men,
                               type_of_unit=BRIGADE_TYPE, leader_id=captain.id, reserve=0, logistics=20,
                               suply=men * BRIGADE_SUPPLY_DAYS, status=1)
            unit.naval_ship = ship.id
            need = men
            for eid, count in self.brigade_weapons(where).items():
                if need <= 0:
                    break
                need -= unit.take_equipment_from(province, eid, min(count, need))
            self._place_unit(unit, self._brigade_parent(ship))
            unit.officers = [i for i in ship.officers if getattr(self._person(i), "alive", False)]
            captain.Unit = unit.id
            self._fit_rank(captain, unit)
            sim.update_leadership(unit)
            ship.current_crew = 0
            ship.landed_unit = unit.id
        text = f"The {ship.name}'s {men} men go ashore at {self.province_name(where)} as the {unit.name}."
        if why:
            text = f"{text[:-1]}: {why}."
        self._tell(ship.nation, text)
        return True, text, unit

    def brigade_of(self, person):
        """The ship whose brigade this captain leads ashore, or None."""
        unit_id = getattr(person, "Unit", None)
        if not unit_id or str(unit_id).startswith(("ship:", "nhq:", "wreck:")):
            return None
        for ship in self.ships.values():
            if getattr(ship, "landed_unit", None) == unit_id and ship.captain_id == person.id:
                return ship
        return None

    def ship_of_brigade(self, unit):
        ship = self.ships.get(str(getattr(unit, "naval_ship", "") or ""))
        return ship if ship is not None and getattr(ship, "landed_unit", None) == unit.id else None

    def can_reembark(self, ship):
        if ship is None or not getattr(ship, "landed_unit", None):
            return False, "Its crew is aboard."
        unit = self.sim._find_unit_by_id(ship.landed_unit)
        if unit is None:
            return False, "The brigade is gone."
        if unit.location != ship.location or ship.status not in IN_PORT:
            return False, f"The {unit.name} must be in port with the {ship.name} ({self.province_name(ship.location)})."
        if getattr(self.sim, "combat", None) is not None and self.sim.combat.in_battle(unit.id):
            return False, f"The {unit.name} is fighting."
        return True, ""

    def reembark(self, ship_id):
        """The brigade goes back aboard: its men (up to the ship's crew) and its rifles."""
        ship = self.ships.get(str(ship_id))
        ok, why = self.can_reembark(ship)
        if not ok:
            return False, why
        sim = self.sim
        unit = sim._find_unit_by_id(ship.landed_unit)
        province = self._province_object(ship.location)
        with sim.state_lock:
            men = min(int(unit.soldiers), ship.crew)
            for eid, count in sorted(dict(unit.equipment).items()):
                unit.return_equipment_to(province, eid, count)
            captain = self._person(getattr(unit, "leader_id", 0) or 0)
            sim.remove_unit(unit)
            for lst in (province.units_in_here, province.units_from_here):
                if unit.id in lst:
                    lst.remove(unit.id)
            ship.current_crew = men
            ship.landed_unit = None
            if captain is not None and captain.alive and captain.id == ship.captain_id:
                captain.Unit = f"ship:{ship.id}"
                captain.give_job(NAVY_JOB)
        text = f"The {unit.name} goes back aboard the {ship.name}: {men} men."
        self._tell(ship.nation, text)
        return True, text

    def check_brigades(self):
        """A brigade that is gone (destroyed, surrendered): its ship stays without its men; the
        captain, if alive and free, goes back aboard."""
        sim = self.sim
        for ship in sorted(self.ships.values(), key=lambda s: s.id):
            unit_id = getattr(ship, "landed_unit", None)
            if not unit_id or sim._find_unit_by_id(unit_id) is not None:
                continue
            ship.landed_unit = None
            captain = self._person(ship.captain_id)
            if (captain is not None and captain.alive and getattr(captain, "prisoner_of", None) is None
                    and getattr(captain, "Unit", None) in (unit_id, 0, None, "")):
                captain.Unit = f"ship:{ship.id}"
                captain.give_job(NAVY_JOB)
            self._tell(ship.nation, f"The {ship.name}'s naval brigade is lost; the ship has no crew.", public=True)


class _Probe:
    """Stands in for a task force not yet formed, for route finding."""

    def __init__(self, nation, location, draft, ships):
        self.nation, self.location, self.draft, self._ships = nation, location, draft, ships
        self.ship_ids = [s.id for s in ships]
