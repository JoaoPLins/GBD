"""Coups (coups.py) and elections (elections.py): plotting with commanders, short and long
coups, a coup that becomes a revolt, a discovered plot, presidential elections and
campaigning politicians."""
import contextlib
import io

import savegame
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def lose_war_ministry(sim):
    politics = sim.politics
    quiet(politics.appoint_minister, "URU", "war", politics.best_minister("URU", "war", faction=1))
    hq = quiet(sim.daily_player_posting)
    assert not sim.holds_war_ministry() and hq is not None
    return hq


def win_over(sim, people, promise="none"):
    """Everyone asked joins (a roll of 0)."""
    sim.people_manager.get_player().action_points = 50
    for person in people:
        ok, text = quiet(sim.approach_conspirator, person.id, promise, roll=0.0)
        assert ok, text


def to_capital(sim):
    led = sim.player_led_unit()
    led.location = sim.capital_id("URU")
    return led


def main_hq_commander(sim):
    main = sim.main_hq_for("URU")
    return sim.people_manager.get_person(main.leader_id)


def all_follow(sim):
    """Every unit under a unit that goes over follows it."""
    sim.follow_chance = lambda unit, player=None: (1.0, [])


def test_only_without_the_war_ministry(sim):
    assert sim.holds_war_ministry()
    assert "War ministry" in sim.coup_refusal()
    ok, _ = sim.approach_conspirator(sim.coup_candidates()[0][0].id)
    assert not ok
    lose_war_ministry(sim)
    assert sim.coup_refusal() == ""


def test_the_chance_to_join_weighs_loyalty_work_ethic_and_promises(sim):
    lose_war_ministry(sim)
    person = sim.coup_candidates()[0][0]
    person.loyalty, person.workethic = 30, 20
    short, _ = sim.coup_join_chance(person, goal="short")
    long_, _ = sim.coup_join_chance(person, goal="long")
    assert long_ > short                                  # idle and disloyal: they want a junta
    person.loyalty, person.workethic = 70, 90
    assert sim.coup_join_chance(person, goal="short")[0] > sim.coup_join_chance(person, goal="long")[0]
    plain = sim.coup_join_chance(person, "none", goal="long")[0]
    assert sim.coup_join_chance(person, "promotion", goal="long")[0] > plain
    assert sim.coup_join_chance(person, "ministry", goal="long")[0] > sim.coup_join_chance(person, "promotion", goal="long")[0]
    assert sim.coup_join_chance(person, "ministry", goal="short")[0] == sim.coup_join_chance(person, "none", goal="short")[0]


def test_a_refusal_is_remembered_and_exposes_the_plot(sim):
    lose_war_ministry(sim)
    player = sim.people_manager.get_player()
    player.action_points = 5
    person = sim.coup_candidates()[0][0]
    ok, _ = quiet(sim.approach_conspirator, person.id, roll=0.99)
    assert not ok and player.action_points == 4
    assert sim.coup_state()["exposure"] > 0
    ok, text = quiet(sim.approach_conspirator, person.id, roll=0.0)
    assert not ok and "refused" in text
    ok, text = quiet(sim.approach_conspirator, sim.coup_candidates()[1][0].id, "ministry")
    assert not ok and "junta" in text                     # a short coup has no ministries to give


def test_striking_needs_the_capital(sim):
    led = lose_war_ministry(sim)
    win_over(sim, [main_hq_commander(sim)])
    led.location = next(p.province_id for p in sim.game_map.provinceObjects
                        if not p.iswater and p.owner == "URU" and p.province_id != sim.capital_id("URU"))
    assert "must be in" in sim.coup_fire_refusal()
    ok, _ = quiet(sim.fire_coup)
    assert not ok


def test_a_short_coup_deposes_the_president_and_calls_elections(sim):
    lose_war_ministry(sim)
    state = sim.politics.nation_politics("URU")
    old_head = state.head_of_state
    all_follow(sim)
    win_over(sim, [main_hq_commander(sim)], "promotion")
    ours, total, share = sim.coup_forces()
    assert share > 0.6
    to_capital(sim)
    ok, text = quiet(sim.fire_coup)
    assert ok, text
    assert sim.player_nation == "URUC" and state.civil_war is not None
    for _ in range(24):
        quiet(sim._advance_one_tick)
        if sim.coup_state() is None:
            break
    assert sim.coup_state() is None and state.civil_war is None and sim.player_nation == "URU"
    assert state.head_of_state != old_head and state.junta is None and state.general_election
    assert sim.holds_war_ministry()                      # the coup gives the army to the player's faction
    assert all(u.nation != "URUC" for u in sim._all_units())
    assert sim.main_hq_for("URU") is not None
    # The promised election: every house and then the president.
    sim.current_year, sim.current_month = state.general_election
    quiet(sim.politics.government_month, "URU")
    assert state.general_election is None
    assert state.houses["deputies"]["last"] == [sim.current_year, sim.current_month]


def test_a_long_coup_keeps_a_junta_with_no_elections(sim):
    lose_war_ministry(sim)
    state = sim.politics.nation_politics("URU")
    quiet(sim.set_coup_goal, "long")
    person = main_hq_commander(sim)
    all_follow(sim)
    win_over(sim, [person], "ministry")
    to_capital(sim)
    quiet(sim.fire_coup)
    for _ in range(24):
        quiet(sim._advance_one_tick)
        if sim.coup_state() is None:
            break
    assert state.junta and person.id in state.junta["members"]
    assert person.id in state.ministries.values()       # the promised ministry
    assert state.balance <= -90
    nxt = list(state.houses["deputies"]["next"])
    sim.current_year, sim.current_month = nxt
    quiet(sim.politics.government_month, "URU")
    assert state.houses["deputies"]["next"] == nxt       # no elections under a junta


def test_a_coup_without_the_army_becomes_a_revolt(sim):
    lose_war_ministry(sim)
    to_capital(sim)
    ok, _ = quiet(sim.fire_coup)
    assert ok
    for _ in range(25):
        quiet(sim._advance_one_tick)
    state = sim.coup_state()
    assert state["phase"] == "revolt"
    war = next(w for w in sim.wars if w.id == state["war"])
    assert war.active and war.name.startswith("Revolt")
    # Won later, the coup's goal is applied by the peace.
    quiet(sim.diplomacy.make_peace, war, "URUC", ["enemy_surrenders"])
    politics = sim.politics.nation_politics("URU")
    assert sim.coup_state() is None and politics.civil_war is None and politics.general_election


def test_a_discovered_plot_can_be_given_up(sim):
    lose_war_ministry(sim)
    person = main_hq_commander(sim)
    win_over(sim, [person])
    sim.coup_state()["exposure"] = 99
    quiet(sim.monthly_coup)
    assert sim.coup_state()["phase"] == "discovered"
    event = sim.events.current()
    assert event is not None and "discovered" in event.event.title
    quiet(sim.events.choose, 1)                          # give it up
    assert sim.coup_state() is None and person.prisoner_of == "URU"
    assert "nobody will listen" in sim.coup_refusal()


def test_a_coup_saves_and_loads(sim, tmp_path):
    lose_war_ministry(sim)
    win_over(sim, [main_hq_commander(sim)])
    to_capital(sim)
    quiet(sim.fire_coup)
    path = tmp_path / "coup.gbs"
    quiet(savegame.save_game, sim, path)
    quiet(savegame.load_game, sim, path)
    assert sim.coup_state()["phase"] == "striking"
    war = next(w for w in sim.wars if w.id == sim.coup_state()["war"])
    assert war.coup == "short"


def _person_named(sim, family):
    return next(p for p in sim.people_manager.people_list[1:] if p is not None and p.familyName == family)


def test_argentinas_electoral_college_elects_the_gran_electors_man(sim):
    politics = sim.politics
    state = politics.nation_politics("ARG")
    roca = state.head_of_state
    assert state.presidency["next"] == [1904, 10]
    assert politics.college_text("ARG") == "Elected by a college of 300 electors"   # twice 120 deputies and 30 senators
    sim.current_year, sim.current_month = 1904, 10
    quiet(politics.government_month, "ARG")
    college = state.presidency["college"]
    assert college["total"] == 300 and college["by"] == "college"
    assert sum(n for _, _, n in college["districts"]) == 300
    assert all(pid != 4 for pid, _ in college["electors"])        # the UCR abstains
    assert state.head_of_state == _person_named(sim, "Quintana").id != roca   # Roca's choice, not himself
    assert state.ruling_party == 3 and state.presidency["next"] == [1910, 10]
    assert "electoral college" in politics.log[-1][2] and "Electors 1904" in politics.college_text("ARG")


def test_without_his_man_the_gran_elector_names_his_own_factions_favourite(sim):
    politics = sim.politics
    state = politics.nation_politics("ARG")
    _person_named(sim, "Quintana").alive = False
    roca = sim.people_manager.get_person(state.head_of_state)
    pick = politics._gran_elector_pick("ARG", 3)
    assert pick is not None and pick.id != roca.id and pick.party == 3 and pick.faction == roca.faction


def test_a_split_college_goes_to_congress(sim):
    politics = sim.politics
    state = politics.nation_politics("ARG")
    split = {"electors": [[5, 140], [3, 130], [4, 30]], "total": 300, "districts": []}
    politics.electoral_college = lambda tag, rng=None: split
    sim.current_year, sim.current_month = 1904, 10
    quiet(politics.elect_president, "ARG")
    assert state.presidency["college"]["by"] == "congress"
    assert state.ruling_party == 3                    # Congress, where the PAN holds most seats, chooses
    assert "Congress elects" in politics.log[-1][2]


def test_uruguays_general_assembly_still_elects(sim):
    politics = sim.politics
    state = politics.nation_politics("URU")
    batlle = state.head_of_state
    sim.current_year, sim.current_month = 1907, 3
    quiet(politics.elect_president, "URU")
    assert state.head_of_state != batlle and "college" not in state.presidency
    assert politics.college_text("URU") == ""
    assert "General Assembly" in politics.log[-1][2]


def test_parties_send_politicians_to_campaign_in_the_districts(sim):
    politics = sim.politics
    state = politics.nation_politics("URU")
    sim.current_year, sim.current_month = 1904, 8          # five months before January 1905
    assert politics.campaign_season("URU")
    assert quiet(politics.assign_campaigners, "URU") > 0
    key, party_id, person_id = state.campaigners[0]
    assert politics.district_campaign("URU", key)[party_id] > 0
    district = next(d for d in politics.districts("URU") if d["key"] == key)
    assert politics.district_votes("URU", district)[party_id] > district["support"][party_id]
    player = sim.people_manager.get_player()
    player.influence_points = 50
    ok, text = quiet(politics.campaign_here, player, sim.capital_id("URU"))
    assert ok, text
    assert any(row[2] == player.id for row in state.campaigners)
    quiet(politics.assign_campaigners, "URU")
    assert any(row[2] == player.id for row in state.campaigners)    # the AI leaves the player's choice


def test_the_coup_console_command(sim):
    from debugConsole import DebugConsole

    class FakeGame:
        simulation = sim

    console = DebugConsole(FakeGame())
    lose_war_ministry(sim)
    win_over(sim, [main_hq_commander(sim)], "promotion")
    console.cmd_coup([])
    text = "\n".join(line for line, _ in console.lines)
    assert "plotting short coup" in text and "promised promotion" in text


def test_units_under_an_hq_that_goes_over_follow_it_by_chance(sim):
    lose_war_ministry(sim)
    main = sim.main_hq_for("URU")
    person = main_hq_commander(sim)
    win_over(sim, [person])
    odds = sim.coup_follow_odds()
    assert odds[main.id] == 1.0                                   # a conspirator's own unit is sure
    children = [c for c in sim.oob_children(main) if not sim._naval_unit(c) and c.id != sim.player_led_unit().id]
    assert children and all(c.id in odds for c in sim.oob_children(main) if sim._naval_unit(c))   # Montevideo is a port: the navy's HQs too
    assert all(0.0 < odds[c.id] < 1.0 for c in children)
    leaderless = children[0]
    leaderless.leader_id = 0
    assert sim.follow_chance(leaderless)[0] == 0.75
    sure, expected, total = sim.coup_odds_summary()
    assert sure < expected < total
    # The rolls: some go over, some stay, and a loyal unit keeps the units under it.
    gone = {u.id for u in sim.coup_units()}
    stayed = set(sim.coup_stayed)
    assert gone and main.id in gone and not gone & stayed
    for unit_id in stayed:
        unit = sim._find_unit_by_id(unit_id)
        assert not sim._oob_descendant_ids(unit) & gone


def test_the_presidents_faction_rarely_follows(sim):
    lose_war_ministry(sim)
    win_over(sim, [main_hq_commander(sim)])
    head = sim.people_manager.get_person(sim.politics.nation_politics("URU").head_of_state)
    unit = sim.oob_children(sim.main_hq_for("URU"))[0]
    commander = sim.people_manager.get_person(unit.leader_id) or main_hq_commander(sim)
    unit.leader_id = commander.id
    loyal_before, _ = sim.follow_chance(unit)
    commander.faction, commander.party, commander.loyalty = head.faction, head.party, 95
    loyal, reasons = sim.follow_chance(unit)
    assert loyal < loyal_before and loyal == 0.05
    assert any(r == "The president's faction" for r, _ in reasons)


def admirals(sim):
    return [p for p, u in sim.coup_candidates() if getattr(u, "naval_hq", None)]


def test_coup_points_come_from_men_ships_and_places(sim):
    lose_war_ministry(sim)
    assert sim.coastal_capital("URU") and admirals(sim)      # Montevideo is a port: admirals can be won over
    all_follow(sim)
    win_over(sim, [main_hq_commander(sim)] + admirals(sim))
    before = sim.coup_points()
    assert before["army"] > 0 and before["navy"] > 0 and before["coastal"]
    to_capital(sim)
    ok, text = quiet(sim.fire_coup)
    assert ok and "raise our flag" in text
    state = sim.coup_state()
    ships = [sim.navy.ships[s] for s in state["ships"]]
    assert ships and all(s.nation == "URUC" for s in ships)
    assert all(sim.navy.task_forces[s.tf_id].nation == "URUC" for s in ships if s.tf_id)
    sites = {s["name"]: s for s in sim.coup_sites("URU")}
    assert "Casa de Gobierno" in sites and "Capitanía del Puerto" in sites
    assert abs(sum(s["value"] for s in sites.values()) - 35) < 0.01
    for _ in range(24):
        if sim.coup_state() is None:
            break
        points = sim.coup_points()
        assert abs(points["total"] - points["army"] - points["navy"] - points["sites"] - points["capital"]) < 0.01
        quiet(sim._advance_one_tick)
    assert sim.coup_state() is None and sim.player_nation == "URU"       # won
    assert all(s.nation == "URU" for s in ships)                          # the ships come home


def test_places_are_taken_once_the_capital_is_ours_by_the_units_sent(sim):
    lose_war_ministry(sim)
    to_capital(sim)
    quiet(sim.fire_coup)
    state = sim.coup_state()
    capital = sim.capital_id("URU")
    unit = sim.coup_street_units()[0]
    ok, text = sim.assign_coup_unit(unit.id, "Casa de Gobierno")
    assert not ok and "capital first" in text              # the garrison still holds the capital
    for _ in range(6):
        sim.tick_count += 1
        quiet(sim.street_fighting)
    assert not state["sites_held"]                          # no places before the capital
    sim.game_map.set_province_controller(capital, "URUC")
    assert sim.coup_capital_held() and sim.coup_points()["capital"] == 10
    ok, text = sim.assign_coup_unit(unit.id, "Casa de Gobierno")
    assert ok, text
    plan = sim.coup_street_plan()
    assert plan[unit.id] == ("Casa de Gobierno", True)
    assert all(target for target, _ in plan.values())       # the others pick a place of their own
    sim._men_in_capital = lambda tag, rebel, cap: (5000, 0)
    for _ in range(40):
        sim.tick_count += 1
        quiet(sim.street_fighting)
    assert "Casa de Gobierno" in state["sites_held"]
    ok, _ = sim.assign_coup_unit(unit.id, None)              # back to its commander's choice
    assert ok and str(unit.id) not in state["street_orders"]
    sim._men_in_capital = lambda tag, rebel, cap: (0, 5000)
    for _ in range(40):
        sim.tick_count += 1
        quiet(sim.street_fighting)
    assert not state["sites_held"]                          # the loyal troops win them back


def test_flipped_ships_form_a_task_force(sim):
    lose_war_ministry(sim)
    all_follow(sim)
    win_over(sim, admirals(sim))
    to_capital(sim)
    quiet(sim.fire_coup)
    ships = [sim.navy.ships[s] for s in sim.coup_state()["ships"]]
    assert ships and all(s.tf_id for s in ships)
    tfs = {s.tf_id for s in ships}
    assert all(sim.navy.task_forces[t].nation == "URUC" for t in tfs)


def test_an_inland_capital_has_no_navy_in_the_coup(sim):
    lose_war_ministry(sim)
    sim.coastal_capital = lambda tag: False
    assert not admirals(sim)
    all_follow(sim)
    win_over(sim, [main_hq_commander(sim)])
    points = sim.coup_points()
    assert points["navy"] == 0 and not points["coastal"]
    assert all(s.get("kind") != "port" for s in sim.coup_sites("URU"))
    assert abs(sum(s["value"] for s in sim.coup_sites("URU")) - 40) < 0.01
    assert not any(sim._naval_unit(sim._find_unit_by_id(u)) for u in sim.coup_follow_odds())


def test_a_coup_turned_revolt_takes_its_ships_to_sea(sim):
    lose_war_ministry(sim)
    all_follow(sim)
    win_over(sim, admirals(sim))
    to_capital(sim)
    quiet(sim.fire_coup)
    state = sim.coup_state()
    for _ in range(25):
        quiet(sim._advance_one_tick)
        if state["phase"] != "striking":
            break
    assert state["phase"] == "revolt"
    ships = [sim.navy.ships[s] for s in state["ships"] if s in sim.navy.ships]
    assert ships and all(s.nation == "URUC" and s.tf_id for s in ships)


def captains(sim):
    return [(p, post) for p, post in sim.coup_candidates() if not hasattr(post, "soldiers")]


def test_ship_captains_can_be_won_over_and_bring_their_ships(sim):
    lose_war_ministry(sim)
    found = captains(sim)
    assert found                                          # Montevideo is a port: the captains are listed
    person, ship = found[0]
    assert sim.coup_candidate_men(ship) == ship.current_crew
    win_over(sim, [person])
    assert sim.coup_ship_odds()[ship.id] == 1.0           # a captain in the plot brings their ship
    to_capital(sim)
    quiet(sim.fire_coup)
    assert ship.nation == "URUC"


def other_hq(sim):
    players = sim.player_command_ids()
    main = sim.main_hq_for("URU")
    return next(u for u in sim._all_units() if u.nation == "URU" and getattr(u, "type", None) == 5
                and not sim._naval_unit(u) and u.id not in players and u is not main)


def test_an_hq_with_no_commander_goes_over_and_the_government_fills_it(sim):
    lose_war_ministry(sim)
    hq = other_hq(sim)
    commander = sim.people_manager.get_person(hq.leader_id)
    if commander is not None:
        sim._detach_person(commander)
    hq.leader_id = 0
    assert hq in sim._coup_heads() and sim.coup_follow_odds()[hq.id] == 1.0
    assert sim.follow_chance(hq)[0] == 1.0
    filled = quiet(sim.daily_staff_hqs)
    assert hq in filled and hq.leader_id
    assert hq not in sim._coup_heads()
    # The player's own command is theirs to staff.
    led = sim.player_led_unit()
    assert led.id in sim.player_command_ids()


def test_objectives_win_people_over_and_let_the_refused_be_asked_again(sim):
    lose_war_ministry(sim)
    person = sim.coup_candidates()[0][0]
    person.loyalty, person.workethic = 20, 30
    sim.people_manager.get_player().action_points = 10
    ok, _ = quiet(sim.approach_conspirator, person.id, roll=0.99)
    assert not ok
    ok, text = quiet(sim.approach_conspirator, person.id, roll=0.0)
    assert not ok and "refused" in text
    before = sim.coup_join_chance(person)[0]
    ok, _ = sim.toggle_coup_objective("army_budget")
    assert ok and "army_budget" in sim.coup_objectives()
    assert sim.coup_join_chance(person)[0] > before
    ok, text = quiet(sim.approach_conspirator, person.id, roll=0.0)     # new terms: ask again
    assert ok, text
    sim.toggle_coup_objective("army_budget")
    assert not sim.coup_objectives()


def test_objectives_are_carried_out_in_power(sim):
    lose_war_ministry(sim)
    state = sim.politics.nation_politics("URU")
    old_head = sim.people_manager.get_person(state.head_of_state)
    for key in ("close_congress", "army_budget", "purge"):
        quiet(sim.toggle_coup_objective, key)
    share = float(sim.economy.taxes("URU")["army_share"])
    text = quiet(sim.coup_takes_power, "URU", "short", [], {})
    assert "congress is closed" in text and state.balance <= -80
    assert float(sim.economy.taxes("URU")["army_share"]) >= share + 0.149
    sim.economy.government_budget("URU")                  # the government keeps the pledge
    assert float(sim.economy.taxes("URU")["army_share"]) >= share + 0.149
    assert old_head.prisoner_of == "URU"


def test_the_player_can_give_up_the_plot(sim):
    lose_war_ministry(sim)
    person = main_hq_commander(sim)
    win_over(sim, [person])
    ok, text = quiet(sim.give_up_plot)
    assert ok and sim.coup_state() is None
    assert "called the last plot off" in sim.coup_refusal()
    assert tuple(sim.coup_cooldown) > (sim.current_year, sim.current_month)
    assert getattr(person, "prisoner_of", None) is None   # nobody is arrested
    ok, _ = quiet(sim.give_up_plot)
    assert not ok
