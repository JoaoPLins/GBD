"""What the player knows about people, people outside factions, births and deaths."""
import contextlib
import io
import random

import lifecycle
from politics import KNOWLEDGE_SAME_FACTION, REVEAL
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def stranger(sim, **extra):
    """Someone the player has no reason to know."""
    politics, player = sim.politics, sim.people_manager.get_person(1)
    for person in sim.people_manager.people_list[2:]:
        if (person.alive and person.nation == "URU" and person.faction and person.faction != player.faction
                and person.home != player.home and not politics.is_public_figure(person)
                and person.Unit != player.Unit and person.playerInfo == 0
                and all(getattr(person, k) == v for k, v in extra.items())):
            return person
    raise AssertionError("no stranger found")


def test_strangers_are_hidden(sim):
    politics, player = sim.politics, sim.people_manager.get_person(1)
    person = stranger(sim, type=3)
    assert politics.knowledge(player, person) == 0
    assert politics.view(player, person, person.skill_politics) == "?"
    assert politics.view(player, person, person.loyalty, "loyalty") == "?"
    assert politics.view_faction(player, person) == (None, "?")
    assert politics.view_opinion(player, person) == "?"


def test_talking_reveals_more(sim):
    politics, player = sim.politics, sim.people_manager.get_person(1)
    person = stranger(sim)
    person.playerInfo = REVEAL["skills_rough"]
    rough = politics.view(player, person, person.skill_admin)
    assert rough.startswith("~") and int(rough[1:]) % 20 == 0
    assert politics.view(player, person, person.loyalty, "loyalty") == "?"
    person.playerInfo = REVEAL["loyalty"]
    assert politics.view(player, person, person.skill_admin) == str(person.skill_admin)
    assert politics.view(player, person, person.loyalty, "loyalty") == str(person.loyalty)
    assert politics.view_faction(player, person)[0] is politics.faction(person.faction)


def test_faction_mates_and_public_figures(sim):
    politics, player = sim.politics, sim.people_manager.get_person(1)
    mate = next(p for p in sim.people_manager.people_list[2:] if p.faction == player.faction and p.alive)
    assert politics.knowledge(player, mate) >= KNOWLEDGE_SAME_FACTION
    assert politics.view(player, mate, mate.loyalty, "loyalty") == str(mate.loyalty)
    leader = sim.people_manager.get_person(next(f.leader_id for f in politics.factions.values()
                                               if f.leader_id and f.id != player.faction))
    assert politics.view_faction(player, leader)[0] is politics.faction(leader.faction)
    assert politics.view(player, leader, leader.loyalty, "loyalty") == "?"     # public, not private


def test_service_records_show_army_skill_roughly(sim):
    politics, player = sim.politics, sim.people_manager.get_person(1)
    officer = stranger(sim, type=1)
    if officer.rank is None:
        officer.rank = 0
    assert politics.view(player, officer, officer.skill_army, army=True).startswith("~")
    assert politics.view(player, officer, officer.skill_politics) == "?"


def test_some_people_have_no_faction(sim):
    uru = [p for p in sim.people_manager.people_list[2:] if p.nation == "URU" and p.alive]
    unaligned = [p for p in uru if not p.faction]
    assert 0.1 < len(unaligned) / len(uru) < 0.6


def test_births_follow_population():
    rng = random.Random(3)
    big = sum(lifecycle.births_this_month(1_000_000, rng) for _ in range(120))
    small = sum(lifecycle.births_this_month(50_000, rng) for _ in range(120))
    expected = 120 * 1_000_000 * lifecycle.BIRTHS_PER_POP_MONTH
    assert abs(big - expected) < expected * 0.3
    assert small < big / 5


def test_monthly_births_and_deaths(sim, monkeypatch):
    people = sim.people_manager
    before = sum(1 for p in people.people_list[1:] if p and p.alive)
    born, died = quiet(lifecycle.monthly_tick, sim)
    assert all(child.age == 0 and child.alive for child in born)
    after = sum(1 for p in people.people_list[1:] if p and p.alive)
    assert after == before + len(born) - len(died)
    assert len(people.people_list) == people.counter


def test_a_dead_commander_leaves_his_unit(sim, monkeypatch):
    unit = next(u for u in sim._all_units() if u.leader_id and sim.people_manager.get_person(u.leader_id).Personality != 0
                and u.leader_id not in sim.people_manager.important_people)
    commander = sim.people_manager.get_person(unit.leader_id)
    for person in sim.people_manager.people_list[1:]:
        if person is not commander:
            sim.people_manager.important_people.append(person.id)      # spare everyone else
    monkeypatch.setattr(lifecycle, "MONTHLY_DEATH", ((999, 1.0),))
    _born, died = quiet(lifecycle.monthly_tick, sim)
    assert commander in died and not commander.alive
    assert unit.leader_id == 0
    assert any("has died" in entry[2] for entry in sim.politics.log)
