"""The coup government (junta.py) and the officers' own coups (aiCoups.py): decisions, support,
plots that start, grow, strike or are defused, and the government moving against the
player's plot."""
import random

import junta
from test_coups import quiet, lose_war_ministry, win_over, main_hq_commander
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def take_power(sim, goal="long"):
    lose_war_ministry(sim)
    person = main_hq_commander(sim)
    quiet(sim.coup_takes_power, "URU", goal, [person.id], {}, [])
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 20, 500
    return person


def commanders(sim, n=3):
    """n commanders of Uruguay's army units, not the player."""
    juntas = {p.id for p in sim.junta_members("URU")}
    head = sim.politics.nation_politics("URU").head_of_state
    out = [p for p, _ in sim._army_commanders("URU") if p.Personality != 0 and p.id not in juntas and p.id != head]
    return out[:n]


def held(person):
    return getattr(person, "prisoner_of", None) is not None


def test_a_long_coup_gives_the_player_a_junta_with_decisions(sim):
    assert sim.junta_refusal("URU")
    take_power(sim, "long")
    kind, regime = sim.coup_regime("URU")
    assert kind == "junta" and regime["by_player"] and regime["support"] == 60
    assert sim.junta_refusal("URU") == ""
    keys = [d[0] for d in sim.junta_decisions("URU")]
    assert "promise_elections" in keys and "postpone" not in keys
    state = sim.politics.nation_politics("URU")
    tension = state.tension
    ok, text = quiet(sim.take_junta_decision, "martial_law")
    assert ok, text
    assert state.tension == max(0, tension - 20) and regime["support"] == 55
    ok, text = sim.take_junta_decision("martial_law")
    assert not ok and "month" in text                          # waits before it is taken again
    assert sim.junta_summary("URU")[0][1] == "Military junta"


def test_a_junta_can_promise_elections_and_an_interim_can_postpone_or_proclaim(sim):
    take_power(sim, "long")
    state = sim.politics.nation_politics("URU")
    ok, _ = quiet(sim.take_junta_decision, "promise_elections")
    assert ok and state.junta is None and state.general_election
    kind, _ = sim.coup_regime("URU")
    assert kind == "interim"
    when = list(state.general_election)
    ok, _ = quiet(sim.take_junta_decision, "postpone")
    assert ok and state.general_election != when
    ok, _ = quiet(sim.take_junta_decision, "proclaim_junta")
    assert ok and state.junta and state.general_election is None and state.balance == -90


def test_a_short_coup_rules_as_an_interim_government_until_the_election(sim):
    take_power(sim, "short")
    state = sim.politics.nation_politics("URU")
    assert sim.coup_regime("URU")[0] == "interim"
    quiet(sim.politics.general_election, "URU")
    assert state.interim is None and sim.coup_regime("URU") == (None, None)


def test_the_purge_arrests_the_disloyal_and_breaks_a_known_plot(sim):
    take_power(sim, "long")
    people = commanders(sim, 3)
    people[0].loyalty = 10
    sim._plots()["URU"] = {"leader": people[1].id, "members": [people[2].id], "since": [1904, 1],
                           "exposure": 30.0, "known": True, "warned": True}
    ok, text = quiet(sim.take_junta_decision, "purge")
    assert ok, text
    assert all(held(p) for p in people)
    assert sim.ai_plot("URU") is None


def test_support_drifts_toward_its_target(sim):
    take_power(sim, "long")
    _, regime = sim.coup_regime("URU")
    regime["support"] = 100
    quiet(sim.monthly_junta)
    assert regime["support"] == 100 - junta.DRIFT


def test_disloyal_officers_start_a_plot_under_pressure(sim):
    state = sim.politics.nation_politics("URU")
    state.tension = 20
    assert quiet(sim._maybe_start_plot, "URU") is None
    state.tension = 100
    for person in commanders(sim, 5):
        person.loyalty = 15
    plot = None
    for month in range(1, 13):
        sim.current_month = month
        plot = quiet(sim._maybe_start_plot, "URU")
        if plot:
            break
    assert plot and sim.people_manager.get_person(plot["leader"]).loyalty < 40


def test_a_strong_plot_takes_power_and_a_weak_one_is_arrested(sim):
    state = sim.politics.nation_politics("URU")
    main = sim.main_hq_for("URU")
    leader = main_hq_commander(sim)
    player = sim.people_manager.get_player()
    if leader is None or leader is player:
        lose_war_ministry(sim)
        leader = main_hq_commander(sim)
    sim._plot_follow_chance = lambda commander, leader, head: 1.0
    sim._plots()["URU"] = {"leader": leader.id, "members": [], "since": [1904, 1], "exposure": 0.0,
                           "known": False, "warned": False}
    assert sim._expected_plot_points("URU", sim.ai_plot("URU")) >= 55
    won, text = quiet(sim.ai_coup_strike, "URU")
    assert won, text
    assert state.junta and state.junta["leader"] == leader.id and not state.junta["by_player"]
    assert state.head_of_state == leader.id and sim.ai_plot("URU") is None
    assert main.leader_id == leader.id

    weak = [p for p, u in sim._army_commanders("URU") if p is not leader and p.Personality != 0
            and u.id != main.id][0]
    sim._plot_follow_chance = lambda commander, leader, head: 0.0
    sim._plots()["URU"] = {"leader": weak.id, "members": [], "since": [1904, 1], "exposure": 0.0,
                           "known": False, "warned": False}
    won, _ = quiet(sim.ai_coup_strike, "URU")
    assert not won and held(weak)


def test_the_player_in_power_is_warned_and_can_defuse_a_plot(sim):
    assert sim.player_in_power("URU")
    people = commanders(sim, 3)
    sim._plot_follow_chance = lambda commander, leader, head: 0.0     # too weak to strike
    plot = {"leader": people[0].id, "members": [people[1].id], "since": [1904, 1], "exposure": 24.0,
            "known": False, "warned": False}
    sim._plots()["URU"] = plot
    offered = []
    sim.events.offer = lambda event, nation: offered.append(event)
    quiet(sim._plot_month, "URU", plot)
    assert plot["known"] and plot["warned"] and offered
    assert {o.effects["ai_coup"][1] for o in offered[0].options} == {"arrest", "relieve", "compromise", "ignore"}
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    struck = []
    sim.ai_coup_strike = lambda tag, early=False: struck.append(early) or (False, "")
    for seed in range(40):                           # an arrest either works or they strike first
        sim.tick_count = seed
        sim._plots()["URU"] = dict(plot)
        player.action_points, player.influence_points = 5, 100
        ok, text = quiet(sim.ai_coup_event_choice, "URU", "arrest")
        assert ok
        if struck:
            break
    assert struck == [True]


def test_a_compromise_may_dissolve_the_plot(sim):
    people = commanders(sim, 2)
    player = sim.people_manager.get_player()
    outcomes = set()
    for seed in range(30):
        sim.tick_count = seed
        sim._plots()["URU"] = {"leader": people[0].id, "members": [people[1].id], "since": [1904, 1],
                               "exposure": 30.0, "known": True, "warned": True}
        player.influence_points = 100
        ok, text = quiet(sim.ai_coup_event_choice, "URU", "compromise")
        assert ok
        outcomes.add(sim.ai_plot("URU") is None)
    assert outcomes == {True, False}


def test_relieving_a_plotter_may_make_the_plot_strike(sim):
    people = commanders(sim, 2)
    struck = []
    sim.ai_coup_strike = lambda tag, early=False: struck.append(early) or (False, "")
    for seed in range(30):
        sim.tick_count = seed
        sim._plots()["URU"] = {"leader": people[0].id, "members": [people[1].id], "since": [1904, 1],
                               "exposure": 0.0, "known": False, "warned": False}
        quiet(sim.commander_removed, people[1])
    assert True in struck and len(struck) < 30


def test_the_government_relieving_a_conspirator_offers_an_early_strike(sim):
    lose_war_ministry(sim)
    person = [p for p, _ in sim._army_commanders("URU") if p.Personality != 0][0]
    win_over(sim, [person])
    state = sim.coup_state()
    state["exposure"] = 100
    offered = []
    sim.events.offer = lambda event, nation: offered.append(event)
    gone = None
    for month in range(1, 13):
        sim.current_month = month
        gone = quiet(sim._suspect_players_plot)
        if gone:
            break
    assert gone is person and offered
    assert [o.effects["coup"] for o in offered[0].options] == ["strike_early", "wait"]
    quiet(sim.coup_event_choice, "wait")
    assert sim.coup_state()["phase"] == "plotting"
    quiet(sim.coup_event_choice, "strike_early")
    assert sim.coup_state()["phase"] == "striking"


def test_ai_coups_save_and_load(sim, tmp_path):
    import savegame
    take_power(sim, "long")
    people = commanders(sim, 2)
    sim._plots()["URU"] = {"leader": people[0].id, "members": [people[1].id], "since": [1904, 1],
                           "exposure": 10.0, "known": False, "warned": False}
    path = tmp_path / "junta.gbs"
    quiet(savegame.save_game, sim, path)
    random.seed(1)
    quiet(savegame.load_game, sim, path)
    assert sim.ai_plot("URU")["leader"] == people[0].id
    assert sim.coup_regime("URU")[0] == "junta"
