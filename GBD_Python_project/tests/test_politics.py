"""Politics: parties, the balance of power, opinions, and a civil war that grows out of them."""
import contextlib
import io
import random

import pytest

from test_simulation_logistics import sim, run_days, manager  # noqa: F401  (pytest fixture)


def uru(simulation):
    return simulation.politics.nation_politics("URU")


def quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)


def test_uruguay_has_two_parties_and_leaders(sim):
    politics = uru(sim)
    names = [sim.politics.party_name(pid) for pid in politics.parties]
    assert names == ["Colorados", "Blancos"]
    assert politics.ruling_party == 1
    head = sim.people_manager.get_person(politics.head_of_state)
    assert head.familyName == "Batlle y Ordóñez" and head.party == 1
    rebel_leader = sim.people_manager.get_person(sim.politics.party(2).leader_id)
    assert rebel_leader.familyName == "Saravia"
    # Everyone in Uruguay has a real party; people of nations without parties have none.
    uruguayans = [p for p in sim.people_manager.people_list[1:] if p.nation == "URU"]
    assert uruguayans and all(p.party in (1, 2) for p in uruguayans)
    assert all(p.party == 0 for p in sim.people_manager.people_list[1:] if p.nation == "BRA")
    # The player starts as a Colorado.
    assert sim.people_manager.get_person(1).party == 1


def test_province_support_and_control(sim):
    melo = sim.game_map.get_province_object_by_id(18)
    montevideo = sim.game_map.get_province_object_by_id(1)
    assert melo.party_support == {1: 25.0, 2: 75.0} and melo.political_control == 2
    assert montevideo.party_support[1] == 70 and montevideo.political_control == 1
    popular = sim.politics.popular_support("URU")
    assert popular[1] > popular[2]          # Montevideo's weight


def test_balance_drifts_toward_target_and_ranges_move_tension(sim, monkeypatch):
    import politics as politics_module
    monkeypatch.setattr(politics_module, "LEADER_CAMPAIGN_CHANCE", 0.0)     # campaigns stir tension too
    monkeypatch.setattr(politics_module, "AGITATOR_ACT_CHANCE", 0.0)        # so do agitators
    monkeypatch.setattr(politics_module, "POLITICIAN_ACT_CHANCE", 0.0)      # and politicians calm it
    politics = uru(sim)
    politics.balance = 80.0
    politics.tension = 50.0
    random.seed(4)
    quiet(sim.politics.monthly_tick)
    assert politics.balance < 80.0          # pulled back toward the target set by the legislature
    assert politics.current_range().name == "Parliamentary rule"
    assert politics.tension == pytest.approx(54.0)
    politics.balance = 0.0
    quiet(sim.politics.monthly_tick)
    assert politics.tension < 54.0          # balanced powers calm things


def test_opinions_and_modifiers(sim):
    politics = uru(sim)
    people = sim.people_manager
    batlle = people.get_person(politics.head_of_state)
    saravia = people.get_person(sim.politics.party(2).leader_id)
    blanco = next(p for p in people.people_list[1:] if p.party == 2 and p.id != saravia.id)
    assert sim.politics.opinion(blanco, saravia) > 0
    assert sim.politics.opinion(blanco, batlle) < 0
    reasons = dict(sim.politics.opinion_breakdown(blanco, batlle))
    assert "Rival party" in reasons and "Rival president" in reasons
    before = sim.politics.opinion(blanco, saravia)
    sim.politics.add_opinion_modifier(blanco, saravia.id, "Insulted", -40, months=2)
    assert sim.politics.opinion(blanco, saravia) == before - 40
    quiet(sim.politics.monthly_tick)
    quiet(sim.politics.monthly_tick)
    assert sim.politics.opinion(blanco, saravia) == before   # faded


def test_tension_past_threshold_starts_civil_war(sim):
    politics = uru(sim)
    politics.tension = 100.0
    saravia = sim.people_manager.get_person(sim.politics.party(2).leader_id)
    saravia.Personality = 1                  # aggressive: 40% + 12.5% a month
    random.seed(0)
    for _ in range(12):
        quiet(sim.politics.monthly_tick)
        if politics.civil_war is not None:
            break
    assert politics.civil_war is not None
    assert sim.at_war("URU", "BLA") and sim.at_war("BLA", "URU")
    assert not sim.at_war("BRA", "BLA")


def test_civil_war_splits_provinces_units_and_logistics(sim):
    politics = uru(sim)
    war = quiet(sim.start_civil_war, "URU", 2)
    assert war is not None and war.kind == "civil"
    assert quiet(sim.start_civil_war, "URU", 2) is None      # only one at a time
    rebel_provinces = [p for p in sim.game_map.provinceObjects if p.controller == "BLA"]
    assert rebel_provinces
    # Provinces go over only where the Blancos hold power or have strong support...
    for province in rebel_provinces:
        assert province.political_control == 2 or province.party_support[2] >= 60
        assert province.owner == "URU"                        # still Uruguay's by right
        assert sim.game_map.get_province_by_id(province.province_id)["controler"] == "BLA"
    # ...and never where a loyal unit stands.
    loyal_locations = {u.location for u in sim._all_units() if u.nation == "URU"}
    assert not loyal_locations & {p.province_id for p in rebel_provinces}
    rebels = [u for u in sim._all_units() if u.nation == "BLA"]
    hq = sim._find_main_hq_unit_for_nation("BLA")
    assert hq is not None and hq.leader_id == sim.politics.party(2).leader_id
    assert {u.id for u in rebels} - {hq.id} == set(hq.subordinate_units_ids)
    assert any(u.name.endswith("Volunteers") for u in rebels)
    # The player (a Colorado) keeps playing the government.
    assert sim.player_nation == "URU"
    assert sim._find_unit_by_id("unit1").nation == "URU"
    # The rebels run their own logistics and AI.
    assert manager(sim, "BLA") is not None
    assert {entry[0] for entry in manager(sim, "BLA").provinces} == {p.province_id for p in rebel_provinces}
    assert "BLA" in sim.nation_ais and "URU" not in sim.nation_ais
    run_days(sim, 2)


def test_defection_weighs_loyalty_against_opinion(sim):
    politics = uru(sim)
    people = sim.people_manager
    batlle = people.get_person(politics.head_of_state)
    saravia = people.get_person(sim.politics.party(2).leader_id)
    blanco = next(p for p in people.people_list[1:] if p.party == 2 and p.Personality not in (0,) and p.id != saravia.id)
    blanco.faction = 0                       # no faction militancy: loyalty against opinion only
    blanco.loyalty = 95
    assert not sim.politics.joins_rising(blanco, saravia, batlle)
    blanco.loyalty = 40
    assert sim.politics.joins_rising(blanco, saravia, batlle)
    colorado = next(p for p in people.people_list[1:] if p.party == 1 and p.id not in (1, batlle.id))
    colorado.loyalty = 60
    assert not sim.politics.joins_rising(colorado, saravia, batlle)


def test_player_follows_their_party(sim):
    changed = []
    sim.on_player_nation_changed = changed.append
    sim.people_manager.get_person(1).party = 2
    quiet(sim.start_civil_war, "URU", 2)
    assert sim.player_nation == "BLA" and changed == ["BLA"]
    assert sim._find_unit_by_id("unit1").nation == "BLA"    # the player's HQ went with them
    assert "URU" in sim.nation_ais and "BLA" not in sim.nation_ais


def test_rebels_forage_in_their_provinces(sim):
    quiet(sim.start_civil_war, "URU", 2)
    rebels = [u for u in sim._all_units() if u.nation == "BLA" and u.name.endswith("Volunteers")]
    unit = rebels[0]
    province = sim.game_map.get_province_object_by_id(unit.location)
    assert sim.forages(unit, province)
    assert not sim.forages(sim._find_unit_by_id("unit1"), sim.game_map.get_province_object_by_id(1))
    unit.suply = 0
    unit.calculate_logistic_consumption()
    sim._forage(unit, province)
    assert not unit.out_of_supply       # the land fed it
    assert province.forage_left == int(province.population * 0.05) - unit.suply_consumption
