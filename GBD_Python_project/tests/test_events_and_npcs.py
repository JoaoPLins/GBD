"""Ongoing actions, influence from the faction, characters acting on their own, dismissals, events."""
import contextlib
import io
import random

import pytest

from politics import CAMPAIGN_COST, DISMISSAL_OPINION, DISMISSAL_TENSION, IP_POLITICS_DIVISOR
from test_simulation_logistics import sim  # noqa: F401  (pytest fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def test_player_leads_their_faction(sim):
    player = sim.people_manager.get_person(1)
    assert sim.politics.faction(player.faction).leader_id == player.id


def test_influence_from_members_and_party_leader(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    skill, size, regard = politics.ip_breakdown(player)
    assert skill == pytest.approx(politics.faction_politics_points(player.faction) / IP_POLITICS_DIVISOR)
    assert skill > 0 and size > 0
    assert politics.ip_per_day(player) == pytest.approx(skill + size)
    batlle = sim.people_manager.get_person(politics.party(1).leader_id)
    politics.add_opinion_modifier(batlle, player.id, "Test", 40)
    assert politics.ip_breakdown(player)[1] > size and politics.ip_breakdown(player)[0] == skill


def test_keep_at_it_repeats_until_it_works(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    target = next(p for p in sim.people_manager.people_list[2:]
                  if p.nation == "URU" and p.age >= 18 and not politics.leaders_of(p))
    politics.set_ongoing(player, "approach", target.id, True)
    assert politics.is_ongoing(player, "approach", target.id)
    player.action_points = 0
    quiet(politics._run_ongoing, player)             # no points: waits, stays on the list
    assert politics.is_ongoing(player, "approach", target.id)
    random.seed(1)
    tries = 0
    while politics.is_ongoing(player, "approach", target.id) and tries < 40:
        player.action_points = 5
        quiet(politics._run_ongoing, player)
        sim.tick_count += 24 * 31                    # past the cooldown
        tries += 1
    assert not politics.is_ongoing(player, "approach", target.id)
    assert any(m[0] == "Befriended" for m in target.opinion_modifiers.get(player.id, []))


def test_characters_act_on_their_own(sim):
    politics = sim.politics
    random.seed(3)
    done = []
    for _ in range(6):
        done += quiet(politics.npc_actions, "URU")
    assert done
    actors = {actor.id for _, actor, _, _ in done}
    assert 1 not in actors and all(target is None or target.id != 1 for _, _, target, _ in done)
    assert {action for action, *_ in done} <= {"approach", "convert", "recruit", "agitate", "riot", "calm", "patronage"}
    assert all(target is None for action, _, target, _ in done if action in ("agitate", "riot", "calm", "patronage"))


def test_dismissing_another_factions_officer(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    player.action_points = 50
    uru = politics.nation_politics("URU")
    unit = next(u for u in sim._all_units() if getattr(u, "nation", "") == "URU" and getattr(u, "leader_id", 0)
                and sim.people_manager.get_person(u.leader_id).Personality != 0 and sim.player_commands(u))
    officer = sim.people_manager.get_person(unit.leader_id)
    officer.faction = 1 if player.faction != 1 else 3
    mate = next(p for p in sim.people_manager.people_list[2:] if p.faction == officer.faction and p is not officer)
    tension = uru.tension
    ok, _ = quiet(sim.relieve_commander, unit.id, by=player)
    assert ok
    assert any(m[0] == "Dismissed one of ours" and m[1] == DISMISSAL_OPINION
               for m in mate.opinion_modifiers.get(player.id, []))
    assert uru.tension == pytest.approx(min(100, tension + DISMISSAL_TENSION))


def test_events_queue_for_the_player_and_apply(sim):
    events = sim.events
    assert "gaucho_unrest" in events.events
    uru = sim.politics.nation_politics("URU")
    uru.tension = 50
    fired = quiet(events.fire, "harvest_festival", "URU")
    assert fired.for_player and events.current() is fired and sim.is_paused()
    player = sim.people_manager.get_person(1)
    ip = player.influence_points
    quiet(events.choose, 0)
    assert uru.tension == 46 and player.influence_points == ip + 5
    assert events.current() is None and not sim.is_paused()
    assert not events.can_fire(events.events["harvest_festival"], "URU")   # cooldown


def test_event_conditions(sim):
    events = sim.events
    uru = sim.politics.nation_politics("URU")
    uru.tension = 10
    assert not events.conditions_hold(events.events["gaucho_unrest"], "URU")       # min_tension 30
    assert not events.conditions_hold(events.events["war_volunteers"], "URU")      # needs a civil war
    uru.tension = 60
    assert events.conditions_hold(events.events["gaucho_unrest"], "URU")
