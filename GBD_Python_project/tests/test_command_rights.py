"""Who commands what (commandRights.py): the whole army with the War ministry, the player's own
HQ without it; the government moves the player around; the Argentine order of battle."""
import contextlib
import io

from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def lose_war_ministry(sim):
    politics = sim.politics
    other = politics.best_minister("URU", "war", faction=1)
    quiet(politics.appoint_minister, "URU", "war", other)
    assert not sim.holds_war_ministry()


def test_with_the_ministry_the_player_commands_the_army_and_creates_hqs(sim):
    main = sim.main_hq_for("URU")
    player = sim.people_manager.get_player()
    assert sim.holds_war_ministry() and sim.player_led_unit().id == main.id
    unit = sim._find_unit_by_id("unit7")
    assert sim.player_commands(unit)
    assert sim.command_refusal(unit, "relieve") == ""
    province = sim.game_map.get_province_object_by_id(main.location)
    province.province_recruits = 200
    player.action_points = 3
    ok, text, hq = quiet(sim.create_hq, main.id, by=player)
    assert ok, text
    assert hq.type == 5 and hq.id in main.subordinate_units_ids and hq.soldiers == 50
    assert province.province_recruits == 150 and player.action_points == 2
    ok, _ = quiet(sim.attach_unit, unit.id, hq.id, by=player)
    assert ok and unit.id in hq.subordinate_units_ids


def test_without_the_ministry_the_player_is_given_a_field_command(sim):
    main = sim.main_hq_for("URU")
    player = sim.people_manager.get_player()
    lose_war_ministry(sim)
    assert not sim.player_commands(sim._find_unit_by_id("unit7"))
    hq = quiet(sim.daily_player_posting)
    assert hq is not None and hq.id != main.id
    assert sim.player_led_unit().id == hq.id and player.Unit == hq.id
    assert main.leader_id and main.leader_id != player.id          # the minister's pick
    assert hq.subordinate_units_ids                                  # a share of the regiments
    assert sim.player_messages
    mine = sim.player_command_ids()
    assert hq.id in mine
    for unit_id in hq.subordinate_units_ids:
        assert sim.player_commands(sim._find_unit_by_id(unit_id))
    others = [i for i in main.subordinate_units_ids if i not in mine]
    assert not any(sim.player_commands(sim._find_unit_by_id(i)) for i in others)
    assert quiet(sim.daily_player_posting) is None                   # settled


def test_without_the_ministry_the_player_appoints_only_under_their_hq_and_relieves_nobody(sim):
    main = sim.main_hq_for("URU")
    player = sim.people_manager.get_player()
    lose_war_ministry(sim)
    hq = quiet(sim.daily_player_posting)
    sub = sim._find_unit_by_id(hq.subordinate_units_ids[0])
    assert sim.command_refusal(sub, "appoint") == ""
    assert sim.command_refusal(hq, "appoint")                         # not their own post
    assert sim.command_refusal(sub, "relieve")
    outside = next(sim._find_unit_by_id(i) for i in main.subordinate_units_ids
                   if i not in sim.player_command_ids() and sim._find_unit_by_id(i).type in (1, 2, 3))
    assert sim.command_refusal(outside, "appoint")
    ok, _ = quiet(sim.relieve_commander, sub.id, by=player)
    assert not ok
    player.action_points = 3
    ok, text, _ = quiet(sim.create_hq, hq.id, by=player)
    assert not ok and "War ministry" in text
    ok, _ = quiet(sim.attach_unit, outside.id, hq.id, by=player)      # can't take units in
    assert not ok and outside.id not in hq.subordinate_units_ids
    ok, _ = quiet(sim.attach_unit, sub.id, main.id, by=player)        # nor give them away
    assert not ok


def test_the_government_moves_the_player_now_and_then(sim):
    lose_war_ministry(sim)
    first = quiet(sim.daily_player_posting)
    moved = 0
    for day in range(1, 29):
        for month in range(1, 13):
            sim.current_day, sim.current_month = day, month
            if quiet(sim.monthly_player_posting) is not None:
                moved += 1
    assert moved                                                      # 8% a month
    assert sim.player_led_unit() is not None
    assert first is not None


def test_argentina_starts_with_an_order_of_battle(sim):
    main = sim.main_hq_for("ARG")
    assert main is not None
    names = {sim._find_unit_by_id(i).name for i in main.subordinate_units_ids}
    assert {"1st Division HQ", "2nd Division HQ", "3rd Division HQ"} <= names
    division = next(sim._find_unit_by_id(i) for i in main.subordinate_units_ids
                    if sim._find_unit_by_id(i).name == "1st Division HQ")
    assert len(division.subordinate_units_ids) == 4
    for unit_id in division.subordinate_units_ids:
        unit = sim._find_unit_by_id(unit_id)
        assert unit.leader_id and unit.nation == "ARG"
        leader = sim.people_manager.get_person(unit.leader_id)
        assert leader.Unit == unit.id


def test_with_the_ministry_the_player_can_take_a_command_themselves(sim):
    main = sim.main_hq_for("URU")
    player = sim.people_manager.get_player()
    unit = sim._find_unit_by_id("unit7")
    assert player in sim.commander_candidates(unit, include_player=True)
    assert player not in sim.commander_candidates(unit)              # never the AI's pick
    player.action_points = 3
    ok, text = quiet(sim.appoint_commander, unit.id, player.id, by=player)
    assert ok, text
    assert unit.leader_id == player.id and player.Unit == unit.id and sim.player_led_unit() is unit
    assert main.leader_id != player.id
    ok, text = quiet(sim.appoint_commander, main.id, player.id, by=player)   # and back
    assert ok, text
    assert sim.player_led_unit() is main and unit.leader_id != player.id
    lose_war_ministry(sim)
    assert player not in sim.commander_candidates(unit, include_player=True)


def test_without_the_ministry_the_player_appoints_only_officers_below_their_rank(sim):
    import ranks
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 10, 500
    assert sim.appoint_rank_limit(player, sim.main_hq_for("URU")) is None     # the War ministry appoints
    lose_war_ministry(sim)
    hq = quiet(sim.daily_player_posting)
    sub = sim._find_unit_by_id(hq.subordinate_units_ids[0])
    quiet(sim.relieve_commander, sub.id)
    ranks.set_rank(player, 2)
    assert sim.appoint_rank_limit(player, sub) == 2
    fit = [p for p in sim.commander_candidates(sub) if sim.can_command(p, sub)[0]]
    senior = next((p for p in fit if (p.rank or 0) >= 2), None)
    if senior is None:
        senior = fit[0]
        ranks.set_rank(senior, 3)
    ok, text = quiet(sim.appoint_commander, sub.id, senior.id, by=player)
    assert not ok and "below your own rank" in text
    junior = next((p for p in fit if (p.rank or 0) < 2 and p is not senior), None)
    if junior is not None and sim.can_command(junior, sub)[0]:
        ok, text = quiet(sim.appoint_commander, sub.id, junior.id, by=player)
        assert ok, text
