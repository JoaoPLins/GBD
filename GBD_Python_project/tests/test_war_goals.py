"""The government's war goals and its confidence in the player (warGoals)."""
import contextlib
import io

import warGoals
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def at_war(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    sim._goal_morale = lambda: warGoals.MORALE_EVEN       # keep the morale term out of the sums
    quiet(sim.daily_war_goals)
    return war


def goal(sim, kind):
    return next(g for g in sim.war_goal_state()["goals"] if g["kind"] == kind and g["status"] == "open")


def next_day(sim, days=1):
    for _ in range(days):
        sim.tick_count += 24
        quiet(sim.daily_war_goals)


def test_at_war_the_president_sets_a_goal_of_each_kind(sim):
    assert sim.player_nation == "URU"
    war = at_war(sim)
    issuer = sim.goal_issuer(war)
    assert issuer is not None and issuer.id == sim.politics.nation_politics("URU").head_of_state
    kinds = sorted(g["kind"] for g in sim.war_goal_state()["goals"])
    assert kinds == ["destroy", "hold", "take"]
    take = goal(sim, "take")
    province = sim.game_map.get_province_object_by_id(take["province"])
    assert sim._get_root_nation_tag(province.controller) == "BLA"
    hold = goal(sim, "hold")
    assert sim._goal_ours(war, hold["province"])
    assert any("orders: take" in m for m in sim.player_messages)


def test_taking_the_province_meets_the_goal_and_a_new_one_follows(sim):
    war = at_war(sim)
    take = goal(sim, "take")
    before = sim.confidence()
    sim.game_map.set_province_controller(take["province"], "URU")
    next_day(sim)
    assert take["status"] == "met"
    key = "take_capital" if take.get("capital") else "take"
    assert round(sim.confidence() - before, 1) == warGoals.REWARDS[key][0]
    assert sim.war_goal_state()["log"][-1][1].startswith("Met: take")
    assert not [g for g in sim.war_goal_state()["goals"] if g["kind"] == "take" and g["status"] == "open"]
    next_day(sim, warGoals.NEW_GOAL_DAYS)
    fresh = [g for g in sim.war_goal_state()["goals"] if g["kind"] == "take" and g["status"] == "open"]
    assert war.active and (fresh or not sim._goal_land({"BLA"}))


def test_a_goal_not_met_by_its_date_fails(sim):
    at_war(sim)
    destroy = goal(sim, "destroy")
    before = sim.confidence()
    sim.tick_count = destroy["due"] * 24 - 24
    next_day(sim)
    assert destroy["status"] == "failed"
    assert sim.confidence() < before
    assert any(m.startswith("Goal failed: kill or capture") for m in sim.player_messages)


def test_losing_the_province_to_hold_fails_at_its_date(sim):
    war = at_war(sim)
    hold = goal(sim, "hold")
    sim.game_map.set_province_controller(hold["province"], "BLA")
    assert sim.goal_progress(hold).startswith("LOST")
    sim.tick_count = hold["due"] * 24 - 24
    before = sim.confidence()
    next_day(sim)
    assert hold["status"] == "failed" and round(before - sim.confidence(), 1) == -warGoals.REWARDS["hold"][1]


def test_the_morale_moves_the_confidence(sim):
    at_war(sim)
    start = sim.confidence()
    sim._goal_morale = lambda: 90
    next_day(sim, 30)
    assert sim.confidence() > start + 2
    high = sim.confidence()
    sim._goal_morale = lambda: 20
    next_day(sim, 30)
    assert sim.confidence() < high - 2
    assert sim.confidence_trend() < 0


def test_winning_the_war_raises_the_confidence_and_clears_the_goals(sim):
    war = at_war(sim)
    before = sim.confidence()
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders"])
    assert war.winner == "URU"
    next_day(sim)
    assert sim.war_goal_state()["goals"] == []
    assert round(sim.confidence() - before, 1) == warGoals.WAR_WON
    assert war.id in sim.war_goal_state()["scored"]


def test_no_goals_for_a_player_who_heads_the_state(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    player = sim.people_manager.get_player()
    sim.politics.nation_politics("URU").head_of_state = player.id
    assert sim.goal_issuer(war) is None
    quiet(sim.daily_war_goals)
    assert sim.war_goal_state()["goals"] == []


def test_a_war_that_starts_pauses_the_game_and_says_who_and_why(sim):
    sim.resume()
    war = quiet(sim.start_civil_war, "URU", 2)
    fired = sim.events.current()
    assert fired is not None and fired.event.id.startswith("war_declared")
    assert sim.is_paused()
    text = fired.event.text
    assert "in arms against the government" in text and sim.nation_label("URU") in text
    assert any(m.startswith(f"{fired.event.title}:") for m in sim.player_messages)
    assert sim.war_announcements[-1][1] == war.id
    quiet(sim.events.choose, 0)
    assert not sim.is_paused() or sim.events.current() is not None


def test_a_power_that_intervenes_is_announced(sim):
    d = sim.diplomacy
    war = quiet(sim.start_civil_war, "URU", 2)
    entry = next(e for e in d.influence if e["nation"] == "URU" and d.backed_side(e, war) is not None)
    quiet(d.intervene, entry, war)
    last = sim.war_announcements[-1]
    assert last[2] == "A power intervenes" and "declares war on" in last[3] and "joins the" in last[3]


def dismiss(sim):
    while sim.events.current():
        sim.events.choose(0)


def test_with_no_confidence_left_the_government_takes_the_war_ministry(sim):
    at_war(sim)
    dismiss(sim)
    assert sim.holds_war_ministry()                       # Uruguay starts with War for the army faction
    sim.war_goal_state()["confidence"] = 10
    next_day(sim)
    assert any("losing patience" in m for m in sim.player_messages)
    sim.war_goal_state()["confidence"] = 0
    next_day(sim)
    assert not sim.holds_war_ministry()
    event = sim.events.current()
    assert event is not None and "War ministry" in event.event.text
    dismiss(sim)
    assert sim.confidence() == warGoals.CONFIDENCE_AFTER_SANCTION
    led = sim.player_led_unit()
    main = sim.main_hq_for(sim.player_nation)
    assert led is None or main is None or led.id != main.id    # no longer at the head of the Main HQ
    # No second blow for a while.
    sim.war_goal_state()["confidence"] = 0
    next_day(sim)
    assert len(sim.war_goal_state()["sanctions"]) == 1


def test_without_the_ministry_the_player_is_sent_to_the_smallest_command(sim):
    at_war(sim)
    dismiss(sim)
    politics = sim.politics
    root = sim._get_root_nation_tag(sim.player_nation)
    assert sim._take_war_ministry(sim.goal_issuer())
    quiet(sim.daily_player_posting)                      # the player leaves the Main HQ
    led = sim.player_led_unit()
    assert led is not None
    others = [u for u in sim._other_hqs(sim.player_nation, exclude={led.id})]
    smallest = min(others, key=lambda u: (sim.command_men(u), str(u.id))) if others else None
    sim.war_goal_state()["confidence"] = 0
    next_day(sim)
    now = sim.player_led_unit()
    assert now is not None and now.id != led.id
    if smallest is not None:
        assert now.id == smallest.id
    assert "relieved" in sim.events.current().event.text
    assert politics.minister(root, "war") is not None


def test_a_high_confidence_earns_a_promotion(sim):
    at_war(sim)
    dismiss(sim)
    player = sim.people_manager.get_player()
    rank = player.rank
    assert sim.promotion_progress() == (0.0, warGoals.PROMOTION_POINTS)
    sim.war_goal_state()["confidence"] = 100
    next_day(sim, 10)
    points, need = sim.promotion_progress()
    assert 9 <= points < need
    next_day(sim, 25)
    assert player.rank == rank + 1
    event = sim.events.current()
    assert event is not None and "promotes you" in event.event.text
    dismiss(sim)
    progress = sim.promotion_progress()
    assert progress is None or progress[0] < 10      # None once a General


def test_a_promoted_player_may_ask_for_a_bigger_command(sim):
    at_war(sim)
    dismiss(sim)
    assert sim._take_war_ministry(sim.goal_issuer())
    quiet(sim.daily_player_posting)
    led = sim.player_led_unit()
    small = quiet(sim._form_field_command, sim.player_nation, 0, __import__("random").Random(3))
    quiet(sim._repost_player, "test", __import__("random").Random(1), demote=True)
    led = sim.player_led_unit()
    bigger = sim._bigger_command_for_player()
    assert bigger is not None and sim.command_men(bigger) > sim.command_men(led)
    quiet(sim.promote_player, sim.goal_issuer())
    event = sim.events.current()
    assert event.event.options[0].effects == {"confidence": "bigger_command"}
    quiet(sim.events.choose, 0)
    assert sim.player_led_unit().id == bigger.id


def test_the_superiors_think_of_the_player_by_the_confidence(sim):
    at_war(sim)
    dismiss(sim)
    player = sim.people_manager.get_player()
    head = sim.goal_issuer()
    sim.war_goal_state()["confidence"] = 100
    sim.war_goal_state()["relations_day"] = 0
    next_day(sim)
    mods = [m for m in head.opinion_modifiers.get(player.id, []) if m[0] == warGoals.RELATIONS_REASON]
    assert mods == [[warGoals.RELATIONS_REASON, 20, 2]]
    sim.war_goal_state()["confidence"] = 10
    sim.war_goal_state()["relations_day"] = 0
    next_day(sim)
    mods = [m for m in head.opinion_modifiers.get(player.id, []) if m[0] == warGoals.RELATIONS_REASON]
    assert mods == [[warGoals.RELATIONS_REASON, -16, 2]]
