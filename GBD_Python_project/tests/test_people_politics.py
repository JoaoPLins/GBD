"""Names, factions and the player's character actions."""
import contextlib

import pytest
import io

from politics import LOBBY_LEADER_AP_PER_DAY, LOBBY_LEADER_OPINION
from test_simulation_logistics import sim  # noqa: F401  (pytest fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def funded(sim):
    """The player, with points to spend."""
    player = sim.people_manager.get_person(1)
    player.action_points = 100
    player.influence_points = 1000
    return player


def blanco(sim, **wanted):
    politics = sim.politics
    for person in sim.people_manager.people_list[2:]:
        if person.nation == "URU" and person.party == 2 and person.age >= 18 and not politics.leaders_of(person) \
                and person.faction \
                and all(getattr(person, k) == v for k, v in wanted.items()):
            return person
    raise AssertionError("no such Blanco")


def test_people_have_names_in_their_language(sim):
    people = sim.people_manager.people_list[1:]
    assert all(isinstance(p.name, str) and isinstance(p.familyName, str) for p in people)
    names = sim.people_manager.names
    for person in people:
        language = "pt" if person.nation in ("BRA", "RGS") else "es"
        if person.id in sim.people_manager.important_people:
            continue
        first = names[language]["first_f" if person.gender == "f" else "first"]
        assert person.name in first
        assert person.familyName in names[language]["family"]
    women = sum(1 for p in people if p.gender == "f")
    assert 0.1 * len(people) < women < 0.4 * len(people)


def test_factions_inside_parties(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    assert politics.faction_name(player.faction) == "Army faction"
    assert politics.faction(player.faction).party == player.party == 1
    unaligned = 0
    for person in sim.people_manager.people_list[1:]:
        with_parties = politics.politics_of(person.nation) is not None     # Uruguay, Argentina and its states
        with_parties = with_parties or bool(sim.feudal_state(person.nation))   # Rio Grande do Sul's fiefs
        if with_parties and person.faction:
            assert politics.faction(person.faction).party == person.party
        elif person.nation == "URU":
            unaligned += 1
        elif not with_parties:
            assert person.faction == 0
    assert unaligned > 0                       # some people stay out of factions
    batlle = sim.people_manager.get_person(sim.politics.nation_politics("URU").head_of_state)
    assert politics.faction_name(batlle.faction) == "Batllistas"
    assert politics.faction(batlle.faction).leader_id == batlle.id
    assert all(f.leader_id for f in politics.factions.values())


def test_faction_mates_like_each_other(sim):
    politics = sim.politics
    a = blanco(sim)
    b = next(p for p in sim.people_manager.people_list[2:] if p.party == 2 and p.id != a.id)
    b.faction = a.faction
    assert ("Same faction", 15) in politics.opinion_breakdown(a, b)
    b.faction = next(f.id for f in politics.party_factions(2) if f.id != a.faction)
    assert all(reason != "Same faction" for reason, _ in politics.opinion_breakdown(a, b))


def test_militancy_pushes_toward_the_rising(sim):
    politics = sim.politics
    pm = sim.people_manager
    batlle = pm.get_person(politics.nation_politics("URU").head_of_state)
    saravia = pm.get_person(politics.party(2).leader_id)
    person = blanco(sim)

    def joins(faction, loyalty):
        person.faction, person.loyalty = faction, loyalty
        return politics.joins_rising(person, saravia, batlle)

    # Doctores (-15) hold back at loyalties where Saravistas (+25) already ride.
    assert any(joins(4, loyalty) and not joins(5, loyalty) for loyalty in range(0, 101))
    assert all(joins(4, loyalty) for loyalty in range(0, 101) if joins(5, loyalty))


def test_talk_reveals_and_has_a_cooldown(sim):
    politics = sim.politics
    player = funded(sim)
    target = blanco(sim)
    target.playerInfo = 0
    assert not politics.knows(player, target)
    result = quiet(politics.do_action, "talk", player, target)
    assert result.success and "talk with" in result.message
    assert target.playerInfo >= 20
    ok, why = politics.action_available("talk", player, target)
    assert not ok and "days" in why
    sim.tick_count += 24 * 7
    assert politics.action_available("talk", player, target)[0]


def test_approach_success_and_failure(sim):
    politics = sim.politics
    player = funded(sim)
    target = blanco(sim)
    before = politics.opinion(target, player)
    assert quiet(politics.do_action, "approach", player, target, roll=1).success
    assert politics.opinion(target, player) == before + 20
    other = blanco(sim, Personality=target.Personality) if False else next(
        p for p in sim.people_manager.people_list[2:] if p.party == 2 and p.id != target.id and p.age >= 18
        and not politics.leaders_of(p))
    before = politics.opinion(other, player)
    assert not quiet(politics.do_action, "approach", player, other, roll=100).success
    assert politics.opinion(other, player) == before - 5


def test_convert_depends_on_party_loyalty_and_personality(sim):
    politics = sim.politics
    player = funded(sim)
    target = blanco(sim)
    target.Personality = 4
    target.party_loyalty = 20
    easy = politics.action_chance("convert", player, target)
    target.Personality = 1
    target.party_loyalty = 95
    hard = politics.action_chance("convert", player, target)
    assert easy > hard
    old_faction = target.faction
    mate = next(p for p in sim.people_manager.people_list[2:] if p.faction == old_faction and p.id != target.id)
    result = quiet(politics.do_action, "convert", player, target, roll=1)
    assert result.success
    assert target.party == 1 and target.faction == player.faction
    assert ("Turncoat", -30) in politics.opinion_breakdown(mate, target)
    # Leaders can't be converted.
    saravia = sim.people_manager.get_person(politics.party(2).leader_id)
    assert not politics.action_available("convert", player, saravia)[0]


def test_recruit_into_faction(sim):
    politics = sim.politics
    player = funded(sim)
    colorado = next(p for p in sim.people_manager.people_list[2:] if p.party == 1 and p.faction != player.faction
                    and p.age >= 18 and not politics.leaders_of(p))
    assert not politics.action_available("recruit", player, blanco(sim))[0]   # other party
    assert quiet(politics.do_action, "recruit", player, colorado, roll=1).success
    assert colorado.faction == player.faction


def test_actions_cost_points(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    target = blanco(sim)
    player.action_points = 0
    ok, why = politics.action_available("talk", player, target)
    assert not ok and "action point" in why
    player.action_points = 3
    player.influence_points = 5
    quiet(politics.do_action, "talk", player, target)
    assert player.action_points == 2
    ok, why = politics.action_available("convert", player, target)
    assert not ok and "influence" in why


def test_placeholder_player_character(sim):
    player = sim.people_manager.get_person(1)
    assert (player.title, player.name, player.familyName) == ("Brigadier General", "Tomás", "Larrañaga")
    assert sim.politics.faction_name(player.faction) == "Army faction"
    assert player.skill_politics == 40 and player.skill_army == 65


def test_points_refill_daily(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    player.action_points = 0
    player.influence_points = 0
    quiet(politics.daily_tick)
    assert player.action_points == pytest.approx(0.5 + 40 / 50)
    expected = politics.ip_per_day(player)
    assert expected > 0 and player.influence_points == pytest.approx(expected)
    player.action_points = 9.9
    quiet(politics.daily_tick)
    assert player.action_points == 10                       # capped
    # A party leader who likes you more gives more influence.
    batlle = sim.people_manager.get_person(politics.nation_politics("URU").head_of_state)
    before = politics.ip_per_day(player)
    politics.add_opinion_modifier(batlle, player.id, "Test", 50)
    assert politics.ip_per_day(player) > before


def test_lobbying_the_party_leader(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    batlle = sim.people_manager.get_person(politics.party(1).leader_id)
    assert politics.set_lobbying_leader(player, True)
    before = politics.opinion(batlle, player)
    player.action_points, player.influence_points = 5.0, 0.0
    expected_ip = politics.ip_per_day(player) + politics.lobby_leader_ip(player)
    quiet(politics.daily_tick)
    gain = politics.ap_per_day(player) - LOBBY_LEADER_AP_PER_DAY
    assert player.action_points == pytest.approx(5.0 + gain)
    assert player.influence_points == pytest.approx(expected_ip)
    assert politics.opinion(batlle, player) == before + LOBBY_LEADER_OPINION
    quiet(politics.daily_tick)                                          # doesn't stack
    assert politics.opinion(batlle, player) == before + LOBBY_LEADER_OPINION
    # Out of points: the work waits, no influence from it.
    player.action_points, player.influence_points = -2.0, 0.0
    quiet(politics.daily_tick)
    assert player.influence_points == pytest.approx(politics.ip_per_day(player))
    politics.set_lobbying_leader(player, False)
    assert not player.lobbying_leader


def test_oversized_faction_is_resented(sim):
    politics = sim.politics
    pm = sim.people_manager
    player = pm.get_person(1)
    other = next(p for p in pm.people_list[2:] if p.nation == "URU" and p.faction not in (0, player.faction))
    assert all(r != "Their faction grows too strong" for r, _ in politics.opinion_breakdown(other, player))
    for person in pm.people_list[2:]:
        if person.nation == "URU" and person.party == 1 and person.age >= 18 and not politics.leaders_of(person):
            person.faction = player.faction
    politics._factions_changed()
    share = politics.faction_share(player.faction)
    assert share > 0.35
    penalty = dict(politics.opinion_breakdown(other, player))["Their faction grows too strong"]
    assert penalty == -int(round((share - 0.35) * 100))


def test_lobbying_moves_the_balance(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    uru = politics.nation_politics("URU")
    uru.balance = 0.0
    player.influence_points = 10
    assert not quiet(politics.campaign, player).success
    player.influence_points = 60
    assert quiet(politics.campaign, player).success
    # A campaign wins votes at the next election; the bar follows the legislature.
    assert uru.balance == 0.0 and player.influence_points == 10
    assert uru.campaign_boost == {1: 4}


def test_character_actions_work_only_on_our_own_people(sim):
    """A name link can open anyone's card, but the actions are for our own nation's people."""
    politics = sim.politics
    player = funded(sim)
    argentine = next(p for p in sim.people_manager.people_list[1:]
                     if p is not None and p.alive and p.nation == "ARG" and p.age >= 18)
    for action in ("talk", "approach", "convert", "recruit"):
        ok, why = politics.action_available(action, player, argentine)
        assert not ok and "our people" in why
    before = (player.action_points, player.influence_points)
    assert not quiet(politics.do_action, "talk", player, argentine).success
    assert (player.action_points, player.influence_points) == before        # nothing spent
    gaucho = next(p for p in sim.people_manager.people_list[1:]
                  if p is not None and p.alive and p.nation == "RGS" and p.age >= 18)
    brazilian = next(p for p in sim.people_manager.people_list[1:]
                     if p is not None and p.alive and p.nation == "BRA" and p.age >= 18)
    assert politics.same_country(gaucho, brazilian)                           # a state counts with its nation
    assert politics.action_available("talk", player, blanco(sim))[0]          # our own opposition still can
