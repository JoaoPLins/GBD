"""Prisoners: officers taken in battle or arrested, and the court-martial.

* combat.captured_people[captor root] holds the ids of the people a nation holds; each has
  Unit = combat.PRISONER, prisoner_of = the captor, captured_from = the side they served
  (combat sets it when a unit surrenders) and, if arrested, arrest_reason.
* A guard can ask the player to arrest someone of doubtful loyalty (an event, monthly).
* The court-martial (War window, Prisoners tab) decides what happens to a prisoner the
  player's nation holds. Every verdict colours how the prisoner, and the rest of their
  faction, think of the player: leniency wins them over, harshness costs.
"""
import random

import combat as combat_module
import ranks
from savegame import Saveable

COURT_AP = 1                       # each verdict costs the player this many action points

# verdict -> (label, what it does, opinion of the prisoner, opinion of their faction)
VERDICTS = {
    "release": ("Release", "Free to go back to their side.", 20, 5),
    "enlist": ("Pardon and enlist", "Into our army at their rank.", 25, 8),
    "demote": ("Demote and enlist", "Into our army, one rank lower.", -10, -3),
    "discharge": ("Discharge", "Stripped of rank, sent home.", -25, -6),
    "execute": ("Execute", "Their faction will not forget.", 0, -20),
}
OWN_FACTION_LENIENCY = -2          # our faction frowns on going easy on the enemy
EXECUTION_TENSION = 3
ENLIST_LOYALTY = 10
OPINION_MONTHS = 24

# The guard's request to arrest someone.
ARREST_CHANCE = 0.2                # each month, if someone is disloyal enough
ARREST_COOLDOWN_MONTHS = 3
ARREST_LOYALTY = 55                # below this loyalty to the state someone is suspect,
ARREST_OPINION = -30               # or this far against the player,
ARREST_OPPOSITION_LOYALTY = 70     # or of another party than the player's, with loyalty below this
ARRESTED_OPINION = -30             # what the arrested think of the player
ARREST_FACTION_OPINION = -4
MILITIA = 6


class PrisonManager(Saveable):
    SAVE_KIND = "prisons"

    def save_key(self):
        return "prisons"

    def __init__(self, simulation):
        self.sim = simulation
        self.last_arrest_month = None
        self.verdicts = []          # (date, person id, name, verdict)

    # --- Who is held ------------------------------------------------------------------------

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    def _combat(self):
        return getattr(self.sim, "combat", None)

    def held_by(self, tag):
        """People the nation holds prisoner."""
        combat = self._combat()
        if combat is None:
            return []
        people = self.sim.people_manager
        held = [people.get_person(pid) for pid in combat.captured_people.get(self._root(tag), [])]
        return [p for p in held if p is not None and p.alive]

    def ours_held(self, tag):
        """Our people held by others: those taken while serving our nation."""
        combat = self._combat()
        if combat is None:
            return []
        root = self._root(tag)
        people = self.sim.people_manager
        result = []
        for captor, ids in combat.captured_people.items():
            if self._root(captor) == root:
                continue
            for pid in ids:
                person = people.get_person(pid)
                if person is not None and person.alive and self._root(getattr(person, "captured_from", None)
                                                                      or person.nation) == root:
                    result.append(person)
        return result

    def soldiers_held(self, tag):
        """{origin: men} the nation holds."""
        combat = self._combat()
        return dict(combat.prisoners.get(self._root(tag), {})) if combat is not None else {}

    # --- Arrest ----------------------------------------------------------------------------------

    def arrest(self, person, captor, reason=""):
        sim = self.sim
        captor = self._root(captor)
        sim._detach_person(person)
        person.Unit = combat_module.PRISONER
        person.give_job(0)
        person.prisoner_of = captor
        person.captured_from = captor if not getattr(person, "captured_from", None) else person.captured_from
        person.arrest_reason = reason or "arrested"
        combat = self._combat()
        if combat is not None and person.id not in combat.captured_people[captor]:
            combat.captured_people[captor].append(person.id)
        player = sim.people_manager.get_player()
        politics = getattr(sim, "politics", None)
        if politics is not None and player is not None:
            politics.add_opinion_modifier(person, player.id, "Had me arrested", ARRESTED_OPINION, months=OPINION_MONTHS)
            self._faction_opinion(person, player, "Arrested one of us", ARREST_FACTION_OPINION)
            politics.add_log(captor, f"{sim._person_name(person)} is arrested ({person.arrest_reason}).")

    def suspects(self, tag):
        """Army people of the nation whose loyalty or feelings toward the player make them suspect."""
        sim = self.sim
        root = self._root(tag)
        player = sim.people_manager.get_player()
        politics = getattr(sim, "politics", None)
        units = {u.id for u in sim._all_units() if self._root(u.nation) == root}
        found = []
        for person in sim.people_manager.people_list[1:]:
            if person is None or not person.alive or person.Personality == 0 or person.age < ranks.ADULT_AGE:
                continue
            if getattr(person, "Unit", 0) not in units:
                continue
            opinion = politics.opinion(person, player) if politics is not None and player is not None else 0
            opposition = player is not None and person.party != player.party
            if (person.loyalty < ARREST_LOYALTY or opinion < ARREST_OPINION
                    or (opposition and person.loyalty < ARREST_OPPOSITION_LOYALTY)):
                found.append(person)
        return sorted(found, key=lambda p: (p.loyalty, p.id))

    def guard_for(self, person, tag):
        """The guard (militia) that would make the arrest: one in the suspect's province if any."""
        root = self._root(tag)
        unit = self.sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
        location = getattr(unit, "location", None)
        guards = [u for u in self.sim._all_units() if getattr(u, "type", None) == MILITIA
                  and self._root(u.nation) == root and u is not unit]
        local = [g for g in guards if g.location == location]
        return (local or guards or [None])[0]

    def arrest_event(self, person, tag):
        from events import Event, EventOption
        sim = self.sim
        guard = self.guard_for(person, tag)
        unit = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
        who = f"{person.title + ' ' if person.title else ''}{sim._person_name(person)}"
        where = f" of {unit.name}" if unit is not None else ""
        asker = f"The {guard.name}" if guard is not None else "A guard captain"
        text = (f"{asker} reports that {who}{where} has been heard speaking against the government "
                f"(loyalty {person.loyalty:.0f}). They ask for your order to arrest them.\n"
                f"An arrest angers the {sim.politics.faction_name(person.faction)}.")
        return Event(id=f"arrest_{person.id}", title="A guard asks to make an arrest", text=text,
                     nation=sim.player_nation,
                     options=[EventOption("Arrest them", {"arrest": {"person": person.id, "reason": "spoke against the government"}}),
                              EventOption("Leave them be", {})])

    def monthly_tick(self):
        """Now and then a guard asks the player to arrest a suspect."""
        sim = self.sim
        events = getattr(sim, "events", None)
        if events is None:
            return None
        month = getattr(events, "month_index", 0)
        if self.last_arrest_month is not None and month - self.last_arrest_month < ARREST_COOLDOWN_MONTHS:
            return None
        if random.random() >= ARREST_CHANCE:
            return None
        return self.request_arrest(sim.player_nation)

    def request_arrest(self, tag, person=None):
        sim = self.sim
        events = getattr(sim, "events", None)
        if person is None:
            suspects = self.suspects(tag)
            if not suspects:
                return None
            person = suspects[0]
        self.last_arrest_month = getattr(events, "month_index", 0)
        return events.offer(self.arrest_event(person, tag), sim.player_nation)

    # --- Court-martial ---------------------------------------------------------------------------

    def _faction_opinion(self, prisoner, player, reason, value):
        politics = getattr(self.sim, "politics", None)
        if politics is None or not value:
            return
        for person in self.sim.people_manager.people_list[1:]:
            if (person is not None and person.alive and person.id not in (prisoner.id, player.id)
                    and person.faction == prisoner.faction):
                politics.add_opinion_modifier(person, player.id, reason, value, months=OPINION_MONTHS)

    def same_country(self, person, tag):
        diplomacy = getattr(self.sim, "diplomacy", None)
        home = diplomacy.home_of if diplomacy is not None else self._root
        origin = getattr(person, "captured_from", None) or person.nation
        return home(origin) == home(tag) or home(person.nation) == home(tag)

    def can_judge(self, person, verdict):
        """(allowed, why not)."""
        sim = self.sim
        player = sim.people_manager.get_player()
        if verdict not in VERDICTS:
            return False, "No such verdict."
        if player is None:
            return False, "Nobody to judge."
        if person not in self.held_by(sim.player_nation):
            return False, "We don't hold them."
        if getattr(person, "interned", False):
            return False, "Interned: we hold them only until their war ends."
        if player.action_points < COURT_AP:
            return False, f"A verdict needs {COURT_AP} action point."
        if verdict in ("enlist", "demote") and not self.same_country(person, sim.player_nation):
            return False, "A foreigner won't serve in our army."
        if verdict in ("enlist", "demote") and getattr(person, "rank", None) is None:
            return False, "They hold no rank to serve at."
        if verdict == "demote" and person.rank == 0:
            return False, "Already at the lowest rank."
        return True, ""

    def judge(self, person, verdict):
        """The player's verdict on a prisoner. Returns (done, message)."""
        ok, why = self.can_judge(person, verdict)
        if not ok:
            return False, why
        sim = self.sim
        player = sim.people_manager.get_player()
        politics = sim.politics
        tag = sim.player_nation
        root = self._root(tag)
        label, _, own_opinion, faction_opinion = VERDICTS[verdict]
        name = sim._person_name(person)
        player.action_points -= COURT_AP
        self._unhold(person)
        if verdict == "release":
            back = self._release_to(person)
            self._to_staff(person, back)
            text = f"{name} is released and goes back to {back}."
        elif verdict in ("enlist", "demote"):
            if verdict == "demote":
                ranks.set_rank(person, person.rank - 1)
            person.loyalty = min(100, person.loyalty + ENLIST_LOYALTY)
            person.captured_from = None
            self._to_staff(person, root)
            text = (f"{name} is pardoned and joins our army" if verdict == "enlist"
                    else f"{name} is demoted to {person.title} and joins our army") + "."
        elif verdict == "discharge":
            ranks.set_rank(person, None)
            person.title = ""
            person.Unit = 0
            person.give_job(0)
            text = f"{name} is stripped of rank and sent home."
        else:
            import lifecycle
            lifecycle._bury(sim, person)
            state = politics.nation_politics(sim.diplomacy.home_of(tag)) if getattr(sim, "diplomacy", None) else None
            if state is not None:
                state.tension = min(100.0, state.tension + EXECUTION_TENSION)
            text = f"{name} is executed by firing squad."
        if verdict != "execute" and own_opinion:
            politics.add_opinion_modifier(person, player.id, f"Court-martial: {label.lower()}", own_opinion,
                                          months=OPINION_MONTHS)
        self._faction_opinion(person, player, f"Court-martial of {name}: {label.lower()}", faction_opinion)
        if verdict in ("release", "enlist") and person.faction != player.faction:
            for other in sim.people_manager.people_list[1:]:
                if other is not None and other.alive and other.faction == player.faction and other.id != player.id:
                    politics.add_opinion_modifier(other, player.id, "Soft on the enemy", OWN_FACTION_LENIENCY,
                                                  months=OPINION_MONTHS)
        person.arrest_reason = None
        self.verdicts.append((f"{sim.current_day} {sim.current_month}/{sim.current_year}", person.id, name, verdict))
        politics.add_log(root, f"Court-martial: {text}")
        sim.debug_note("act", root, f"Court-martial of {name} ({person.id}): {verdict}.")
        return True, text

    def _unhold(self, person):
        combat = self._combat()
        if combat is not None:
            for ids in combat.captured_people.values():
                if person.id in ids:
                    ids.remove(person.id)
        person.prisoner_of = None
        person.Unit = 0
        person.give_job(0)

    def _release_to(self, person):
        """The side a released prisoner goes back to: the one they served, if it still exists."""
        sim = self.sim
        origin = getattr(person, "captured_from", None)
        if origin and sim.nation_manager.get_nation(origin) is not None and origin != getattr(person, "prisoner_of", None):
            return origin
        diplomacy = getattr(sim, "diplomacy", None)
        return diplomacy.home_of(person.nation) if diplomacy is not None else person.nation

    def _to_staff(self, person, nation_tag):
        sim = self.sim
        main = sim.main_hq_for(nation_tag) if hasattr(sim, "main_hq_for") else None
        if main is not None and person.type == 1 and getattr(person, "rank", None) is not None:
            sim._post_officer(main, person)
        else:
            sim._detach_person(person)
