"""National morale, speeches and rallies; who holds diplomacy; the AI suing for peace."""
import contextlib
import io

import diplomacy
import morale
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def rising(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    while sim.events.current() is not None and sim.events.current().event.id.startswith("war_declared"):
        quiet(sim.events.choose, 0)          # the player reads the notice that the war began
    return war


def set_morale(sim, tag, value):
    for unit in sim.morale.units_of(tag):
        unit.morale = value
    sim.morale._cache.clear()


# --- National morale -------------------------------------------------------------------

def test_national_morale_is_the_median_of_the_fighting_units(sim):
    units = sim.morale.units_of("URU")
    assert units and all(u.type not in morale.NON_COMBAT_TYPES for u in units)
    for i, unit in enumerate(units):
        unit.morale = 30 if i < len(units) // 2 else 90
    sim.morale._cache.clear()
    values = sorted(u.morale for u in units)
    mid = len(values) // 2
    expected = values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2
    assert sim.morale.median("URU") == expected
    # at peace the nation sits a little above its units, so morale climbs back after a war
    assert sim.morale.national("URU") == min(100, expected + morale.PEACE_RECOVERY)


def test_units_drift_toward_the_nations_morale_both_ways(sim):
    rising(sim)                                        # at war: no peace recovery
    units = sim.morale.units_of("URU")
    set_morale(sim, "URU", 50)
    high, low = units[0], units[1]
    high.morale, low.morale = 80, 30
    for unit in (high, low):
        unit.status = 1
        unit.out_of_supply = False
    sim.morale._cache.clear()
    for hour in range(0, 4 * 40, 4):
        sim.combat.regain(hour)
        sim.morale._cache.clear()
    assert high.morale == low.morale == 50


def test_a_speech_raises_morale_and_costs_the_player(sim):
    rising(sim)
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    set_morale(sim, sim.player_nation, 50)
    before = sim.morale.national(sim.player_nation)
    ok, text = quiet(sim.morale.speech, player)
    assert ok and "morale" in text
    assert sim.morale.national(sim.player_nation) > before
    assert player.action_points == 5 - morale.SPEECH_AP
    assert player.influence_points == 100 - morale.SPEECH_IP
    ok, why = sim.morale.speech(player)
    assert not ok and "again in" in why                 # one speech a week


def test_a_speech_needs_points_and_a_reason(sim):
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    ok, why = sim.morale.speech(player)
    assert not ok and "won't lift" in why               # morale is full at the start
    set_morale(sim, sim.player_nation, 40)
    player.action_points = 0
    ok, why = sim.morale.speech(player)
    assert not ok and "action point" in why


def test_a_commander_rallies_a_unit_far_below_the_nation(sim):
    rising(sim)
    set_morale(sim, "URU", 70)
    unit = next(u for u in sim.morale.units_of("URU")
                if sim.people_manager.get_person(getattr(u, "leader_id", 0) or 0) is not None
                and sim.people_manager.get_person(u.leader_id).Personality != 0)
    unit.morale = 20
    sim.morale._cache.clear()
    sim.morale.weekly()
    assert unit.morale > 20
    gained = unit.morale
    sim.morale.weekly()                                 # only once a week per unit
    assert unit.morale == gained


def test_leaders_at_war_give_speeches(sim, monkeypatch):
    rising(sim)
    monkeypatch.setattr(morale, "NPC_SPEECH_CHANCE", 1.0)
    quiet(sim.morale.weekly)
    assert not sim.morale.last_speech                    # nobody speaks while morale is high
    set_morale(sim, "URU", 40)
    set_morale(sim, "BLA", 40)
    quiet(sim.morale.weekly)
    assert sim.morale.median("URU") > 40
    assert sim.morale.median("BLA") > 40


# --- Who holds diplomacy ----------------------------------------------------------------------

def test_the_government_holds_diplomacy_until_the_players_faction_holds_foreign_affairs(sim):
    d, politics = sim.diplomacy, sim.politics
    ok, why = d.player_controls()
    assert not ok and "Relaciones Exteriores" in why               # the Batllistas hold it at the start
    quiet(politics.give_player_ministry, "foreign")
    assert d.player_controls()[0]


def test_the_player_cannot_sue_while_the_government_holds_diplomacy(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = False
    ok, why = d.can_sue(war, "URU")
    assert not ok and "government" in why
    d.player_override = True
    assert d.can_sue(war, "URU")[0]


# --- The AI and peace ------------------------------------------------------------------------

def test_low_enemy_morale_makes_them_give_more(sim):
    war = rising(sim)
    d = sim.diplomacy
    set_morale(sim, "BLA", 100)
    _, _, limit_high = d.deal(war, "URU", [])
    set_morale(sim, "BLA", 10)
    _, _, limit_low = d.deal(war, "URU", [])
    assert limit_low > limit_high


def test_an_ai_in_good_shape_fights_on(sim):
    war = rising(sim)
    set_morale(sim, "BLA", 90)
    assert sim.diplomacy.ai_consider(war, "BLA") is None
    assert war.active


def test_a_broken_ai_sues_and_the_government_settles_for_the_player(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = False                    # the government decides for the player's side
    set_morale(sim, "BLA", 5)
    set_morale(sim, "URU", 80)
    result = quiet(d.ai_consider, war, "BLA")
    assert result == "peace" and not war.active


def test_a_peace_offer_goes_to_the_player_who_holds_diplomacy(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = True
    set_morale(sim, "BLA", 5)
    set_morale(sim, "URU", 80)
    assert quiet(d.ai_consider, war, "BLA") == "offered"
    fired = sim.events.current()
    assert fired is not None and fired.event.id == f"peace_offer_{war.id}"
    assert war.active
    assert quiet(d.ai_consider, war, "BLA") is None          # one offer at a time
    quiet(sim.events.choose, 0)
    assert not war.active


def test_refusing_the_offer_keeps_the_war_going(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = True
    set_morale(sim, "BLA", 5)
    quiet(d.ai_consider, war, "BLA")
    quiet(sim.events.choose, 1)
    assert war.active


def test_only_a_desperate_ai_offers_to_surrender(sim):
    war = rising(sim)
    d = sim.diplomacy
    assert not any("we_surrender" in t for t in d.ai_term_sets(war, "BLA", desperate=False))
    assert any("we_surrender" in t for t in d.ai_term_sets(war, "BLA", desperate=True))
    # rebels ask for power sharing first; the government offers it last
    assert "power_sharing" in d.ai_term_sets(war, "BLA", False)[0]
    assert "power_sharing" not in d.ai_term_sets(war, "URU", False)[0]


def test_a_speech_lifts_no_unit_past_the_ceiling(sim):
    rising(sim)
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    set_morale(sim, "URU", 58)
    quiet(sim.morale.speech, player)
    assert max(u.morale for u in sim.morale.units_of("URU")) <= morale.SPEECH_CEILING


def test_a_long_war_wears_the_losing_side_down_faster(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    monkeypatch.setattr(d, "months_at_war", lambda w: 3)
    monkeypatch.setattr(d, "war_score", lambda w, side: (50, []) if "URU" in side else (-50, []))
    assert sim.morale.weariness_rate(war, "BLA") > sim.morale.weariness_rate(war, "URU") > 0
    set_morale(sim, "URU", 80)
    set_morale(sim, "BLA", 80)
    for _ in range(30):
        sim.morale.wear_down()
    sim.morale._cache.clear()
    assert sim.morale.median("BLA") < sim.morale.median("URU") < 80


def test_an_ally_that_joined_tires_too(sim, monkeypatch):
    war = rising(sim)
    war.side_b.append("RGS")                     # a power that went in on the rebels' side
    d = sim.diplomacy
    monkeypatch.setattr(d, "months_at_war", lambda w: 3)
    monkeypatch.setattr(d, "war_score", lambda w, side: (0, []))
    set_morale(sim, "RGS", 80)
    for _ in range(30):
        sim.morale.wear_down()
    sim.morale._cache.clear()
    assert sim.morale.median("RGS") < 80


def test_the_first_month_of_war_costs_no_morale(sim):
    war = rising(sim)
    assert sim.morale.weariness_rate(war, "BLA") == 0


def test_a_beaten_ai_that_finds_no_deal_twice_offers_to_surrender(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = False
    monkeypatch.setattr(d, "position", lambda w, tag: (30, 0.8) if tag == "BLA" else (60, 1.2))
    offered = []
    real = d.ai_term_sets
    monkeypatch.setattr(d, "ai_term_sets", lambda w, tag, desperate: offered.append(desperate) or real(w, tag, desperate))
    monkeypatch.setattr(d, "deal", lambda w, tag, terms: ("we_surrender" in terms, 0, 0))
    monkeypatch.setattr(d, "war_score", lambda w, side: (0, []))
    for _ in range(2):
        assert quiet(d.ai_consider, war, "BLA") == "refused"
        d.cooldown.clear()
    assert quiet(d.ai_consider, war, "BLA") == "peace"
    assert offered == [False, False, True] and not war.active


def test_a_government_with_no_land_and_no_army_gives_up(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = False
    monkeypatch.setattr(d, "position", lambda w, tag: (100, 1.0))      # an ally's army props the ratio up
    monkeypatch.setattr(d, "war_score", lambda w, side: (0, []))
    monkeypatch.setattr(d, "beaten", lambda tag: d._root(tag) == "URU")
    monkeypatch.setattr(d, "deal", lambda w, tag, terms: ("we_surrender" in terms, 0, 0))
    assert quiet(d.ai_consider, war, "URU") == "peace"
    assert not war.active


def test_a_bad_war_score_alone_does_not_make_a_strong_side_sue(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = False
    monkeypatch.setattr(d, "position", lambda w, tag: (100, 0.7))
    monkeypatch.setattr(d, "war_score", lambda w, side: (-60, []))
    assert quiet(d.ai_consider, war, "URU") is None and war.active
