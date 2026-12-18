"""Births and deaths of the game's people, once a month.

The world starts with about one person per PEOPLE_PER_POP inhabitants. Each month every
province has a few births in proportion to its *current* population, so a growing province
grows its pool of people too. Deaths rise with age. One cheap pass over people a month.

Scripted people (party leaders, the head of state) and the player don't die yet: their
succession isn't written.
"""
import random

import ranks

PEOPLE_PER_POP = 1000           # one person in the game per this many inhabitants (as at start)
LIFESPAN_MONTHS = 65 * 12       # births per person a month: keeps the pool about steady
BIRTHS_PER_POP_MONTH = 1 / (PEOPLE_PER_POP * LIFESPAN_MONTHS)

# (age below, chance of dying in a month)
MONTHLY_DEATH = ((40, 0.0003), (55, 0.001), (65, 0.003), (75, 0.008), (999, 0.02))


def death_chance(age):
    for limit, chance in MONTHLY_DEATH:
        if age < limit:
            return chance
    return MONTHLY_DEATH[-1][1]


def births_this_month(population, rng=random):
    """Whole births for a population: the expected number, the fraction drawn at random."""
    expected = max(0, int(population or 0)) * BIRTHS_PER_POP_MONTH
    births = int(expected)
    return births + (1 if rng.random() < expected - births else 0)


def monthly_tick(sim):
    """Run births and deaths. Returns (born, died) lists of people."""
    return _births(sim), _deaths(sim)


def _births(sim):
    people, politics = sim.people_manager, sim.politics
    born = []
    provinces = sim.game_map.provinceObjects
    provinces = provinces.values() if isinstance(provinces, dict) else provinces
    for province in provinces:
        if getattr(province, "iswater", False):
            continue
        population = int(getattr(province, "population", 0) or 0)
        nation = getattr(province, "owner", None)
        if population <= 0 or not nation:
            continue
        for _ in range(births_this_month(population)):
            child = people.born_new_person_(province.province_id, nation=nation)
            nation_politics = politics.nations.get(nation)
            if nation_politics is not None and nation_politics.parties:
                support = getattr(province, "party_support", {}) or {}
                parties = nation_politics.parties
                weights = [max(0.1, support.get(pid, 100 / len(parties))) for pid in parties]
                child.party = random.choices(parties, weights=weights)[0]
                child.faction = politics.pick_faction(child)
            else:
                child.party = 0
            born.append(child)
    return born


def _deaths(sim):
    people, politics = sim.people_manager, sim.politics
    protected = set(getattr(people, "important_people", []) or [])
    died = []
    for person in people.people_list[1:]:
        if person is None or not person.alive or person.Personality == 0 or person.id in protected:
            continue
        if random.random() >= death_chance(person.age):
            continue
        died.append(person)
        _bury(sim, person)
    return died


def _bury(sim, person):
    people, politics = sim.people_manager, sim.politics
    commanded = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
    commanded = commanded if commanded is not None and getattr(commanded, "leader_id", 0) == person.id else None
    sim._detach_person(person)
    person.alive = False
    people.people_alive -= 1
    cohort = getattr(people, f"people_{person.birthdayMonth}", None)
    if cohort is not None and person in cohort:
        cohort.remove(person)
    # A faction that followed them follows its most influential member now.
    for faction in politics.factions.values():
        if faction.leader_id == person.id:
            members = [p for p in people.people_list[1:] if p is not None and p.alive and p.faction == faction.id
                       and p.Personality != 0 and p.age >= ranks.ADULT_AGE]
            faction.leader_id = max(members, key=lambda p: p.influence).id if members else 0
            politics.add_log(person.nation, f"{person.name} {person.familyName}, leader of the {faction.name}, has died.")
    if commanded is not None:
        politics.add_log(person.nation, f"{person.name} {person.familyName}, commander of {commanded.name}, has died.")
