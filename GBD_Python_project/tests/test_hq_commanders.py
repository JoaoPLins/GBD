"""Officers raised from the ranks, and NPC commanders running the units under their HQ."""
import contextlib
import io

import simulation as simulation_module
from simulation import (HQ_DEFY_LOYALTY, MEDDLE_OPINION, RANKS_RISE_GRATITUDE, RANKS_RISE_IP,
                        RANKS_RISE_OPINION)
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def home_army(sim):
    hq = next(u for u in sim._all_units() if u.nation == "URU" and u.name == "Home Army HQ")
    return hq, sim.people_manager.get_person(hq.leader_id)


def commanded_unit_under(sim, hq):
    for unit_id in sorted(sim._oob_descendant_ids(hq)):
        unit = sim._find_unit_by_id(unit_id)
        if unit.leader_id:
            return unit
    raise AssertionError("no commanded unit under the HQ")


def test_raise_from_ranks_makes_a_lieutenant(sim):
    player = sim.people_manager.get_person(1)
    player.influence_points = 50
    unit = next(u for u in sim._all_units() if u.nation == "URU" and u.type != 5 and u.soldiers >= 200
                and len(u.officers) < sim.officer_cap(u))
    soldiers = unit.soldiers
    academy_man = next(p for p in sim.officers_of(sim.main_hq_for("URU")) if p.Personality != 0)
    ok, text, person = quiet(sim.raise_from_ranks, unit.id, by=player)
    assert ok, text
    assert unit.soldiers == soldiers - 1
    assert person.type == 1 and person.rank == 0 and person.from_ranks and person.nation == "URU"
    assert person.id in unit.officers and person.Unit == unit.id
    assert player.influence_points == 50 - RANKS_RISE_IP
    assert ["Raised me from the ranks", RANKS_RISE_GRATITUDE, 36] in person.opinion_modifiers[player.id]
    assert any(m[0] == "Rose from the ranks" and m[1] == RANKS_RISE_OPINION
               for m in academy_man.opinion_modifiers.get(person.id, []))


def test_raise_from_ranks_needs_influence_and_soldiers(sim):
    player = sim.people_manager.get_person(1)
    unit = next(u for u in sim._all_units() if u.nation == "URU" and u.soldiers >= 200)
    player.influence_points = RANKS_RISE_IP - 1
    ok, _ = sim.can_raise_from_ranks(unit, player)
    assert not ok
    player.influence_points = 100
    unit.soldiers = 10
    ok, why = sim.can_raise_from_ranks(unit, player)
    assert not ok and "soldiers" in why


def test_hq_commander_fills_empty_commands(sim):
    hq, leader = home_army(sim)
    unit = commanded_unit_under(sim, hq)
    quiet(sim.relieve_commander, unit.id)
    assert quiet(sim._hq_fill_command, hq, leader, [unit])
    assert unit.leader_id and unit.appointed_by == leader.id
    assert any(m[0] == "Gave me a command" for m in sim.people_manager.get_person(unit.leader_id)
               .opinion_modifiers.get(leader.id, []))


def test_player_appointee_is_safe_unless_hq_commander_is_disloyal(sim):
    hq, leader = home_army(sim)
    unit = commanded_unit_under(sim, hq)
    current = sim.people_manager.get_person(unit.leader_id)
    unit.appointed_by = 1
    leader.opinion_modifiers[current.id] = [["Hates him", -100, 12]]
    leader.loyalty = HQ_DEFY_LOYALTY + 20
    assert not quiet(sim._hq_replace_command, hq, leader, [unit])
    assert unit.leader_id == current.id
    leader.loyalty = HQ_DEFY_LOYALTY - 10
    assert quiet(sim._hq_replace_command, hq, leader, [unit])
    assert unit.leader_id != current.id and unit.appointed_by == leader.id
    player = sim.people_manager.get_person(1)
    assert any(m[0] == "Overruled my appointment" for m in player.opinion_modifiers.get(leader.id, []))


def test_npc_appointee_replaced_when_disliked(sim):
    hq, leader = home_army(sim)
    unit = commanded_unit_under(sim, hq)
    current = sim.people_manager.get_person(unit.leader_id)
    unit.appointed_by = 0
    leader.loyalty = 90
    leader.opinion_modifiers[current.id] = [["Hates him", -100, 12]]
    assert quiet(sim._hq_replace_command, hq, leader, [unit])
    assert unit.leader_id != current.id


def test_player_meddling_angers_the_hq_commander(sim):
    hq, leader = home_army(sim)
    player = sim.people_manager.get_person(1)
    player.action_points = 50
    player.influence_points = 200
    assert not sim.relieve_commander(commanded_unit_under(sim, hq).id, by=player)[0]   # the Interior's men
    quiet(sim.politics.give_player_ministry, "interior")
    leader.opinion_modifiers.pop(player.id, None)
    unit = commanded_unit_under(sim, hq)
    ok, text = quiet(sim.relieve_commander, unit.id, by=player)
    assert ok and "resents" in text
    assert ["Meddled with my command", MEDDLE_OPINION, 12] in leader.opinion_modifiers[player.id]
    # Repeating it refreshes the grudge instead of stacking it.
    candidate = next(p for p in sim.commander_candidates(unit) if sim.can_command(p, unit)[0])
    quiet(sim.appoint_commander, unit.id, candidate.id, by=player)
    meddles = [m for m in leader.opinion_modifiers[player.id] if m[0] == "Meddled with my command"]
    assert len(meddles) == 1
    assert unit.appointed_by == player.id


def test_hq_commander_finds_officers_when_staff_is_empty(sim, monkeypatch):
    hq, leader = home_army(sim)
    monkeypatch.setattr(sim, "officer_pool", lambda tag: [])
    unit = next(sim._find_unit_by_id(i) for i in sorted(sim._oob_descendant_ids(hq))
                if sim._find_unit_by_id(i).soldiers >= 200)
    for other in [hq] + [sim._find_unit_by_id(i) for i in sim._oob_descendant_ids(hq)]:
        if other is not unit:
            other.officers = list(range(-sim.officer_cap(other), 0)) if sim.officer_cap(other) else other.officers
    unit.officers = []
    leader.workethic = 100            # merit: a sergeant from the ranks
    assert quiet(sim._hq_find_officer, hq, leader, [unit])
    raised = sim.people_manager.get_person(unit.officers[-1])
    assert raised.from_ranks
    leader.workethic = 0              # patronage: a civilian commission
    assert quiet(sim._hq_find_officer, hq, leader, [unit])
    commissioned = sim.people_manager.get_person(unit.officers[-1])
    assert commissioned.commissioned and commissioned.id != raised.id


def test_monthly_hq_commanders_run(sim, monkeypatch):
    monkeypatch.setattr(simulation_module, "HQ_ACTION_CHANCE", 1.0)
    hq, _leader = home_army(sim)
    empty = lambda: sum(1 for i in sim._oob_descendant_ids(hq) if not sim._find_unit_by_id(i).leader_id)
    before = empty()
    assert before > 0
    quiet(sim._monthly_hq_commanders)
    assert empty() == before - 1                              # one empty command a month is filled


def test_an_hq_commander_gives_commands_only_to_officers_of_lower_rank(sim):
    hq, leader = home_army(sim)
    unit = commanded_unit_under(sim, hq)
    quiet(sim.relieve_commander, unit.id)
    fit = [p for p in sim.commander_candidates(unit) if sim.can_command(p, unit)[0]]
    assert fit
    leader.rank = min((p.rank or 0) for p in fit) + 1
    picks = sim._hq_candidates(unit, leader)
    assert picks and all((p.rank or 0) < leader.rank for p in picks)
    assert len(picks) < len(fit) or all((p.rank or 0) < leader.rank for p in fit)
    assert quiet(sim._hq_fill_command, hq, leader, [unit])
    assert sim.people_manager.get_person(unit.leader_id).rank < leader.rank
