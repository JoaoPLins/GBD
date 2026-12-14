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
APPOINTED_OPINION = 10
RELIEVED_OPINION = -20
MEDDLE_REASON = "Meddled in the navy"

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
        return bool(getattr(player, "faction", 0)) and chief.faction == player.faction

    def ai_runs(self, nation):
        """Is this nation's navy run by the AI (anyone's but the player's, or the player's while
        they don't hold its leadership)?"""
        if self._root(nation) != self._root(getattr(self.sim, "player_nation", None)):
            return True
        return not self.player_controls_navy(nation)

    def player_commands(self, thing):
        return (thing is not None and thing.nation == self.sim.player_nation
                and self.player_controls_navy(thing.nation))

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
            return True, f"The navy answers to you: {name} ({faction}) leads it."
        return False, (f"{name} ({faction}) leads the navy: its ships fight the war on their own. "
                       f"Put one of your faction at its head to command them.")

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
            groups.setdefault(int(getattr(person, "navy_rank", 0) or 0), []).append(person)
        return [(rank, sorted(groups[rank], key=lambda p: (-int(getattr(p, "skill_navy", 0) or 0), p.id)))
                for rank in sorted(groups, reverse=True)]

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
        """Naval officers of its nation who could take the ship: ranked high enough, not at sea elsewhere."""
        needed = captain_rank(ship.crew)
        return [p for _, people in self.naval_officers(ship.nation) for p in people
                if p.id != ship.captain_id and int(getattr(p, "navy_rank", 0) or 0) >= needed
                and p.Personality != 0 and self._free_to_move(p, ship.location)]

    def admiral_candidates(self, hq):
        needed = CHIEF_RANK if self.chief_hq(hq.nation) is hq else CHIEF_RANK - 1
        return [p for _, people in self.naval_officers(hq.nation) for p in people
                if p.id != hq.admiral_id and int(getattr(p, "navy_rank", 0) or 0) >= needed
                and p.Personality != 0 and self._free_to_move(p, None)]

    def _free_to_move(self, person, port):
        """Not aboard a ship at sea or in a battle (a captain in port elsewhere can be sent for)."""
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
        with self.sim.state_lock:
            if by is not None:
                by.action_points -= ap
                by.influence_points -= ip
            old = self.post_of(person)
            self._unpost(person)
            if current is not None:
                self._unpost(current)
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
            angry = self._navy_backlash(by) if by is not None else 0
        where = f"the {place.name}"
        text = f"{self.person_name(person.id)} takes command of {where}."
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

    def _navy_backlash(self, by):
        """Meddling in a navy that isn't ours: its faction resents it. Returns how many."""
        if by is None or getattr(by, "Personality", 0) != 0 or self.player_controls_navy():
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
        """Ships that go over to a rising: only behind a chief of low loyalty who rises too.
        Returns the ships."""
        chief = self.navy_chief(nation_tag)
        if (chief is None or chief.loyalty >= FLIP_LOYALTY
                or not self._sides_with_rising(chief, party_id, rebel_leader, head_of_state)):
            return []
        going = [s for s in sorted(self.ships.values(), key=lambda s: s.id)
                 if s.nation == nation_tag and s.status != INTERNED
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
            if (tf.mission != "bombard" or not self.ai_runs(tf.nation) or getattr(tf, "bombard_target", None)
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
            if (not self.ai_runs(ship.nation) or ship.tf_id or ship.status != DOCKED or ship.guns <= 0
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


class _Probe:
    """Stands in for a task force not yet formed, for route finding."""

    def __init__(self, nation, location, draft, ships):
        self.nation, self.location, self.draft, self._ships = nation, location, draft, ships
        self.ship_ids = [s.id for s in ships]
