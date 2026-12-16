"""Ranks, the minimum age to command, what dismissing and promoting cost, party leaders campaigning."""
import contextlib
import io

import ranks
from politics import CAMPAIGN_SHIFT, CAMPAIGN_TENSION
from test_simulation_logistics import sim  # noqa: F401  (pytest fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def test_army_people_have_ranks_and_minors_are_cadets(sim):
    army = [p for p in sim.people_manager.people_list[2:] if p.type == 1 and p.job != 6]   # 6: navy, own ranks
    assert army
    for person in army:
        if person.age < 18:
            assert person.rank is None and person.title == ranks.CADET
        else:
            assert 0 <= person.rank <= ranks.START_RANK_MAX and person.title == ranks.RANKS[person.rank]
    assert sim.people_manager.get_person(1).rank == ranks.RANKS.index("Brigadier General")


def test_nobody_under_18_commands(sim):
    for unit in sim._all_units():
        leader = sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
        if leader is not None:
            assert leader.age >= 18
            if leader.Personality != 0:
                assert leader.rank >= sim.required_rank(unit)
    unit = sim._find_unit_by_id("unit5")
    assert all(p.age >= 18 for p in sim.commander_candidates(unit))
    # A minor who somehow holds a command loses it at the month's end.
    kid = next(p for p in sim.people_manager.people_list[2:] if p.type == 1 and p.age < 18)
    unit.set_unit_leader(kid.id)
    sim._monthly_ranks()
    assert unit.leader_id == 0


def test_required_rank_grows_with_the_command(sim):
    assert ranks.required_rank(100) == 0 and ranks.required_rank(500) == 2 and ranks.required_rank(50000) == 6
    hq = sim._find_unit_by_id("unit1")
    assert sim.command_men(hq) > hq.soldiers                       # counts its subordinate units
    assert sim.dismissal_cost(hq) > sim.dismissal_cost(sim._find_unit_by_id("unit5"))


def test_under_ranked_officers_need_promoting(sim):
    player = sim.people_manager.get_person(1)
    player.action_points, player.influence_points = 10, 500
    unit = sim._find_unit_by_id("unit5")
    needed = sim.required_rank(unit)
    officer = next(p for p in sim.commander_candidates(unit) if p.Unit == "unit1")       # Main HQ staff
    ranks.set_rank(officer, max(0, needed - 1))
    if needed > 0:
        ok, why = quiet(sim.appoint_commander, unit.id, officer.id, by=player)
        assert not ok and "promote" in why
    ok, _ = quiet(sim.promote, officer.id, by=player)
    assert ok and officer.rank == max(0, needed - 1) + 1
    assert player.influence_points == 500 - ranks.promote_cost(officer.rank)
    assert ("Promoted me", ranks.PROMOTED_OPINION) in sim.politics.opinion_breakdown(officer, player)
    ok, _ = quiet(sim.appoint_commander, unit.id, officer.id, by=player)
    assert ok
    # Nobody is promoted to the player's rank or above.
    ranks.set_rank(officer, player.rank - 1)
    assert not quiet(sim.promote, officer.id, by=player)[0]


def test_dismissing_needs_influence(sim):
    player = sim.people_manager.get_person(1)
    player.action_points, player.influence_points = 10, 0
    unit = sim._find_unit_by_id("unit5")
    ok, why = quiet(sim.relieve_commander, unit.id, by=player)
    assert not ok and "influence" in why and unit.leader_id


def test_party_leaders_campaign(sim):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    uru.balance, uru.tension = 0.0, 50.0
    saravia = sim.people_manager.get_person(politics.party(2).leader_id)
    result = quiet(politics.campaign, saravia, roll=0.0)                  # tempers flare
    assert result.success and uru.campaign_boost[2] == CAMPAIGN_SHIFT and uru.tension == 50 + CAMPAIGN_TENSION
    quiet(politics.campaign, saravia, roll=0.99)                         # calm this time
    assert uru.campaign_boost[2] == 2 * CAMPAIGN_SHIFT and uru.tension == 50 + CAMPAIGN_TENSION
    assert uru.balance == 0.0
