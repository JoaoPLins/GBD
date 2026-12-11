"""Agitators push tension up (and riot once they're well known); politicians guard their
power first and calm things once they're secure. Agitators are rare."""
import collections
import contextlib
import io
import random

import politics as politics_module
from people import TYPE_WEIGHTS
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def person_of(sim, type_, **wanted):
    politics = sim.politics
    for person in sim.people_manager.people_list[2:]:
        if (person.alive and person.nation == "URU" and person.type == type_ and person.age >= 18
                and not politics.leaders_of(person) and all(getattr(person, k) == v for k, v in wanted.items())):
            return person
    raise AssertionError("nobody fits")


def test_agitators_are_rare(sim):
    adults = [p for p in sim.people_manager.people_list[2:] if p.alive and p.age >= 18]
    share = collections.Counter(p.type for p in adults)[4] / len(adults)
    assert TYPE_WEIGHTS[4] < min(w for t, w in TYPE_WEIGHTS.items() if t != 4)
    assert share < 0.12


def test_agitating_raises_tension_and_notoriety(sim, monkeypatch):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    agitator = person_of(sim, 4)
    agitator.influence, agitator.skill_politics = 20, 100
    uru.tension = 40.0
    monkeypatch.setattr(random, "randint", lambda a, b: a)             # every roll succeeds
    result = politics._solo_agitate(agitator, uru)
    assert result.success and uru.tension > 40.0 and agitator.influence == 21


def test_failed_agitation_can_end_in_arrest(sim, monkeypatch):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    agitator = person_of(sim, 4)
    agitator.influence = 25
    monkeypatch.setattr(random, "randint", lambda a, b: b)             # every roll fails
    monkeypatch.setattr(random, "random", lambda: 0.0)                 # and they're caught
    result = quiet(politics._solo_agitate, agitator, uru)
    assert not result.success and agitator.influence == 25 + politics_module.ARREST_INFLUENCE
    assert any(m[0] == "Had me arrested" for m in agitator.opinion_modifiers.get(uru.head_of_state, []))


def test_well_known_agitators_riot_when_tension_is_high(sim):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    agitator = person_of(sim, 4)
    agitator.influence = politics_module.RIOT_MIN_INFLUENCE
    neighbour = next(p for p in sim.people_manager.people_list[2:] if p.home == agitator.home and p is not agitator)
    loyalty = neighbour.loyalty
    uru.tension = politics_module.RIOT_MIN_TENSION
    choices = collections.Counter()
    for seed in range(40):
        random.seed(seed)
        choice = politics._npc_choose(agitator, [agitator], False, uru)
        choices[choice[0]] += 1
    assert choices["riot"] and choices["agitate"]
    quiet(politics._solo_riot, agitator, uru)
    assert uru.tension == politics_module.RIOT_MIN_TENSION + politics_module.RIOT_TENSION
    assert neighbour.loyalty == max(0, loyalty + politics_module.RIOT_LOYALTY)
    assert any("Riot in" in entry[2] for entry in politics.log)
    uru.tension = politics_module.RIOT_MIN_TENSION - 1
    random.seed(0)
    assert all(politics._npc_choose(agitator, [agitator], False, uru)[0] == "agitate" for _ in range(20))


def test_politicians_put_power_before_calm(sim):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    politician = person_of(sim, 3)
    leader = politics.party_leader_of(politician)
    uru.tension = 60.0
    leader.opinion_modifiers[politician.id] = [["Distrusts him", -100, 12]]
    assert politics._politician_choice(politician, uru) == ("approach", leader)     # standing first
    leader.opinion_modifiers[politician.id] = [["Old friend", 100, 12]]
    politician.influence = politics_module.SECURE_INFLUENCE - 1
    assert politics._politician_choice(politician, uru) == ("patronage", None)      # then influence
    politician.influence = politics_module.SECURE_INFLUENCE
    assert politics._politician_choice(politician, uru) == ("calm", None)           # then calm


def test_calming_lowers_tension(sim, monkeypatch):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    politician = person_of(sim, 3)
    uru.tension = 60.0
    monkeypatch.setattr(random, "randint", lambda a, b: a)
    assert politics._solo_calm(politician, uru).success and uru.tension < 60.0
