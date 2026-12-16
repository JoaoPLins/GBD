"""Prisoners, the guard's arrest request and the court-martial."""
import contextlib
import io

import prisoners
from combat import PRISONER
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def rising(sim):
    return quiet(sim.start_civil_war, "URU", 2)


def army_officer(sim, tag="URU"):
    units = {u.id for u in sim._all_units() if u.nation == tag}
    return next(p for p in sim.people_manager.people_list[1:]
                if p is not None and p.alive and p.Personality != 0 and getattr(p, "Unit", 0) in units
                and p.rank is not None and p.rank > 0 and p.type == 1)


def captured_rebel(sim):
    rising(sim)
    rebel = army_officer(sim, "BLA")
    rebel.captured_from = "BLA"
    quiet(sim.prisons.arrest, rebel, "URU", "taken in battle")
    return rebel


def faction_mate(sim, person):
    return next(p for p in sim.people_manager.people_list[1:]
                if p is not None and p.alive and p.faction == person.faction and p.id != person.id and p.Personality != 0)


def test_an_arrest_makes_a_prisoner_we_hold(sim):
    person = army_officer(sim)
    player = sim.people_manager.get_player()
    before = sim.politics.opinion(person, player)
    quiet(sim.prisons.arrest, person, "URU", "spoke against the government")
    assert person.Unit == PRISONER and person.prisoner_of == "URU"
    assert person in sim.prisons.held_by("URU")
    assert sim.politics.opinion(person, player) < before


def test_a_guard_asks_to_arrest_a_suspect(sim):
    suspect = sim.prisons.suspects("URU")[0]
    fired = sim.prisons.request_arrest("URU")
    assert fired is not None and fired.event.id == f"arrest_{suspect.id}"
    quiet(sim.events.choose, 0)
    assert suspect in sim.prisons.held_by("URU")


def test_leaving_the_suspect_be_arrests_nobody(sim):
    suspect = sim.prisons.suspects("URU")[0]
    sim.prisons.request_arrest("URU")
    quiet(sim.events.choose, 1)
    assert getattr(suspect, "prisoner_of", None) is None


def test_the_monthly_arrest_request_waits_between_requests(sim, monkeypatch):
    monkeypatch.setattr(prisoners, "ARREST_CHANCE", 1.0)
    assert sim.prisons.monthly_tick() is not None
    assert sim.prisons.monthly_tick() is None       # cooldown


def test_ours_held_by_the_enemy(sim):
    rising(sim)
    ours = army_officer(sim, "URU")
    ours.captured_from = "URU"
    quiet(sim.prisons.arrest, ours, "BLA", "taken in battle")
    assert ours in sim.prisons.ours_held("URU")


def test_pardon_and_enlist_a_rebel_wins_over_their_faction(sim):
    rebel = captured_rebel(sim)
    player = sim.people_manager.get_player()
    player.action_points = 3
    mate = faction_mate(sim, rebel)
    before = sim.politics.opinion(mate, player)
    ok, text = quiet(sim.prisons.judge, rebel, "enlist")
    assert ok and "joins our army" in text
    assert rebel.prisoner_of is None and rebel not in sim.prisons.held_by("URU")
    main = sim.main_hq_for("URU")
    assert rebel.Unit == main.id
    assert sim.politics.opinion(mate, player) > before
    assert player.action_points == 3 - prisoners.COURT_AP


def test_demotion_lowers_the_rank(sim):
    rebel = captured_rebel(sim)
    sim.people_manager.get_player().action_points = 3
    rank = rebel.rank
    ok, _ = quiet(sim.prisons.judge, rebel, "demote")
    assert ok and rebel.rank == rank - 1


def test_release_sends_them_back_to_their_side(sim):
    rebel = captured_rebel(sim)
    sim.people_manager.get_player().action_points = 3
    ok, text = quiet(sim.prisons.judge, rebel, "release")
    assert ok and "BLA" in text
    assert rebel.Unit == sim.main_hq_for("BLA").id


def test_execution_angers_the_faction(sim):
    rebel = captured_rebel(sim)
    player = sim.people_manager.get_player()
    player.action_points = 3
    mate = faction_mate(sim, rebel)
    before = sim.politics.opinion(mate, player)
    ok, _ = quiet(sim.prisons.judge, rebel, "execute")
    assert ok and not rebel.alive
    assert sim.politics.opinion(mate, player) < before


def test_a_foreigner_cannot_be_enlisted_and_verdicts_need_points(sim):
    person = army_officer(sim, "BRA")
    person.captured_from = "BRA"
    quiet(sim.prisons.arrest, person, "URU", "taken in battle")
    player = sim.people_manager.get_player()
    player.action_points = 3
    assert not sim.prisons.can_judge(person, "enlist")[0]
    assert sim.prisons.can_judge(person, "release")[0]
    player.action_points = 0
    ok, why = sim.prisons.judge(person, "release")
    assert not ok and "action point" in why
