"""Diplomacy: major and small nations, the influence index, intervention, and peace."""
import contextlib
import io

import diplomacy
from combat import PRISONER

from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def rising(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    while sim.events.current() is not None and sim.events.current().event.id.startswith("war_declared"):
        quiet(sim.events.choose, 0)          # the player reads the notice that the war began
    return war


def rebel_commanders(sim):
    ids = {u.id for u in sim._all_units() if u.nation == "BLA"}
    return [p for p in sim.people_manager.people_list[1:]
            if p is not None and p.alive and getattr(p, "Unit", 0) in ids and p.Personality != 0]


# --- Nations and influence ------------------------------------------------------------

def test_argentina_and_brazil_are_majors_and_the_rest_small(sim):
    d = sim.diplomacy
    assert d.is_major("ARG") and d.is_major("BRA")
    assert all(d.nation_class(t) == diplomacy.MINOR for t in ("URU", "COR", "ETR", "RGS"))


def test_the_majors_back_uruguayan_factions(sim):
    d = sim.diplomacy
    assert d.backer_of(1) == "BRA"          # Batllistas
    assert d.backer_of(4) == "ARG"          # Saravistas
    assert {e["major"] for e in d.entries("URU")} == {"ARG", "BRA"}


def test_influence_drifts_toward_its_target(sim):
    d = sim.diplomacy
    entry = d.entry("URU", "BRA")
    entry["influence"] = 90
    target = d.target_influence(entry)
    d.monthly_tick()
    assert target < entry["influence"] < 90


def test_at_peace_pressure_is_only_influence(sim):
    entry = sim.diplomacy.entry("URU", "ARG")
    value, parts = sim.diplomacy.pressure(entry)
    assert value == entry["influence"] and len(parts) == 1


def test_a_civil_war_adds_to_the_pressure(sim):
    rising(sim)
    entry = sim.diplomacy.entry("URU", "ARG")
    value, parts = sim.diplomacy.pressure(entry)
    assert value >= entry["influence"] + diplomacy.CRISIS_WAR


def test_each_major_backs_the_side_of_its_factions(sim):
    war = rising(sim)
    d = sim.diplomacy
    assert d.backed_side(d.entry("URU", "ARG"), war) is war.side_b     # Saravistas rose
    assert d.backed_side(d.entry("URU", "BRA"), war) is war.side_a     # Batllistas govern


def test_a_major_past_its_threshold_intervenes(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.entry("URU", "ARG")["influence"] = 70
    quiet(d.daily_tick)
    assert "ARG" in war.side_b and war.interventions
    assert sim.at_war("ARG", "URU") and sim.at_war("COR", "URU")     # its provinces go too
    assert "BRA" not in war.side_a


def test_the_other_major_feels_the_counter_pressure(sim):
    war = rising(sim)
    d = sim.diplomacy
    before, _ = d.pressure(d.entry("URU", "BRA"))
    d.entry("URU", "ARG")["influence"] = 70
    quiet(d.daily_tick)
    after, parts = d.pressure(d.entry("URU", "BRA"))
    assert after >= before + diplomacy.CRISIS_COUNTER - 1
    assert any("other power" in name for name, _ in parts)


# --- Peace talks -------------------------------------------------------------------------

def test_the_enemy_refuses_to_talk_when_it_is_winning(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = True
    monkeypatch.setattr(d, "war_score", lambda w, side: (-80, []))
    ok, text = quiet(d.sue_for_peace, war, "URU")
    assert not ok and "refuses" in text
    assert not d.can_sue(war, "URU")[0]          # and won't hear of it for a while


def test_rejected_terms_close_the_talks_for_a_while(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = True
    monkeypatch.setattr(d, "war_score", lambda w, side: (0, []))
    assert quiet(d.sue_for_peace, war, "URU")[0]
    ok, _ = quiet(d.propose, war, "URU", ["enemy_surrenders"])
    assert not ok and war.active
    assert not d.can_sue(war, "URU")[0]


def test_terms_that_cannot_go_together(sim):
    war = rising(sim)
    d = sim.diplomacy
    assert not d.term_allowed(war, "we_surrender", ["enemy_surrenders"])
    assert not d.term_allowed(war, "amnesty", [])
    assert d.term_allowed(war, "amnesty", ["enemy_surrenders"])
    assert not d.term_allowed(war, "power_sharing", ["enemy_surrenders"])


def test_a_winning_side_gets_a_surrender(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = True
    monkeypatch.setattr(d, "war_score", lambda w, side: (90, []) if "URU" in side else (-90, []))
    monkeypatch.setattr(d, "side_morale", lambda tags: diplomacy.MORALE_EVEN)
    assert quiet(d.sue_for_peace, war, "URU")[0]
    assert d.deal(war, "URU", ["enemy_surrenders"])[0]
    ok, _ = quiet(d.propose, war, "URU", ["enemy_surrenders"])
    assert ok and not war.active


# --- Peace ---------------------------------------------------------------------------------

def test_rebels_who_surrender_with_amnesty_go_home(sim):
    war = rising(sim)
    leaders = rebel_commanders(sim)
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders", "amnesty"])
    assert not war.active and sim.politics.nation_politics("URU").civil_war is None
    assert not sim.at_war("URU", "BLA")
    assert not [u for u in sim._all_units() if u.nation == "BLA"]
    assert not [p for p in sim.game_map.provinceObjects if p.controller == "BLA"]
    assert leaders and all(p.Unit != PRISONER for p in leaders)


def test_rebels_who_surrender_without_amnesty_are_jailed(sim):
    war = rising(sim)
    leaders = rebel_commanders(sim)
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders"])
    assert leaders and all(p.Unit == PRISONER and p.prisoner_of == "URU" for p in leaders)


def test_a_government_that_surrenders_hands_over_power(sim):
    war = rising(sim)
    rebel_units = [u for u in sim._all_units() if u.nation == "BLA"]
    quiet(sim.diplomacy.make_peace, war, "URU", ["we_surrender"])
    state = sim.politics.nation_politics("URU")
    assert state.ruling_party == 2 and state.civil_war is None
    assert rebel_units and all(u.nation == "URU" for u in rebel_units)


def test_power_sharing_leaves_the_rebels_their_departments(sim):
    war = rising(sim)
    held = [p for p in sim.game_map.provinceObjects if p.controller == "BLA"]
    balance = sim.politics.nation_politics("URU").balance
    quiet(sim.diplomacy.make_peace, war, "BLA", ["power_sharing"])
    assert held and all(p.political_control == 2 and p.controller == "URU" for p in held)
    assert sim.politics.nation_politics("URU").balance > balance       # toward the Blancos (+100)


def test_releasing_prisoners_frees_men_and_officers(sim):
    war = rising(sim)
    combat = sim.combat
    officer = rebel_commanders(sim)[0]
    combat.prisoners["URU"]["BLA"] = 300
    combat.prisoners["BLA"]["URU"] = 120
    quiet(sim.diplomacy._imprison, officer, "URU")
    quiet(sim.diplomacy.make_peace, war, "URU", ["release_prisoners", "power_sharing"])
    assert not combat.prisoners["URU"].get("BLA") and not combat.prisoners["BLA"].get("URU")
    assert officer.Unit != PRISONER and officer.prisoner_of is None


def test_peace_ends_the_battles_of_the_war(sim):
    war = rising(sim)
    blanco = next(u for u in sim._all_units() if u.nation == "BLA" and u.type != 5)
    uru = next(u for u in sim._all_units() if u.nation == "URU" and u.type == 1)
    blanco.location = uru.location
    sim.combat.find_battles()
    assert any(b.war_id == war.id for b in sim.combat.battles.values())
    quiet(sim.diplomacy.make_peace, war, "URU", [])
    assert not any(b.war_id == war.id for b in sim.combat.battles.values())


def test_a_white_peace_hands_back_occupied_provinces(sim):
    war = rising(sim)
    quiet(sim.diplomacy.make_peace, war, "URU", [])
    assert all(p.controller == p.owner for p in sim.game_map.provinceObjects
               if not p.iswater and p.owner == "URU")


# --- Counter-offers, arms, history ----------------------------------------------------------

def peace_offer(sim, war, monkeypatch):
    d = sim.diplomacy
    d.player_override = True
    monkeypatch.setattr(d, "position", lambda w, tag: (5, 1.0) if tag == "BLA" else (90, 1.0))
    assert quiet(d.ai_consider, war, "BLA") == "offered"
    return sim.events.current()


def test_a_counter_offer_opens_talks_with_their_terms(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    fired = peace_offer(sim, war, monkeypatch)
    offered = fired.event.options[0].effects["peace"]["terms"]
    labels = [o.label for o in fired.event.options]
    assert "Counter-offer" in labels
    quiet(sim.events.choose, labels.index("Counter-offer"))
    assert war.active and d.talks.get(war.id) == "URU"
    mine = d.counters[war.id]["terms"]
    assert mine == [diplomacy.FLIP.get(t, t) for t in offered]
    # they take their own offer back, seen from our side
    assert d.deal(war, "URU", mine)[0]
    ok, _ = quiet(d.propose, war, "URU", mine)
    assert ok and not war.active
    assert any(h["kind"] == "counter" for h in d.history)


def test_a_greedy_counter_offer_is_rejected(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    fired = peace_offer(sim, war, monkeypatch)
    quiet(sim.events.choose, [o.label for o in fired.event.options].index("Counter-offer"))
    monkeypatch.setattr(d, "war_score", lambda w, side: (-50, []) if "URU" in side else (50, []))
    monkeypatch.setattr(d, "side_morale", lambda tags: 100)
    d.counters[war.id]["value"] = 0
    ok, _ = quiet(d.propose, war, "URU", ["enemy_surrenders"])
    assert not ok and war.active and war.id not in d.counters


def test_refusing_an_offer_is_recorded(sim, monkeypatch):
    war = rising(sim)
    fired = peace_offer(sim, war, monkeypatch)
    quiet(sim.events.choose, [o.label for o in fired.event.options].index("Fight on"))
    assert war.active and "fights on" in sim.diplomacy.history[-1]["text"]


def test_arms_land_on_the_border_with_the_backer(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = True
    entry = d.aid_backer(war, "URU")
    assert entry["major"] == "BRA"
    landing, store = d.aid_landing("URU", "BRA")
    assert landing is not None
    ammo_before = landing.ammo_depot
    rifles_before = sum(store.equipment.values()) if store is not None else 0
    ok, text = quiet(d.request_aid, war, "URU")
    assert ok and "Brazil" in text
    assert landing.ammo_depot > ammo_before
    if store is not None:
        assert sum(store.equipment.values()) > rifles_before
    assert not d.can_request_aid(war, "URU")[0]          # once a month
    assert d.history[-1]["kind"] == "aid"


def test_arms_without_a_border_wait_for_ships(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    monkeypatch.setattr(d, "aid_landing", lambda tag, major: (None, None))
    ok, text = quiet(d.request_aid, war, "BLA")
    assert ok and "ship" in text and d.shipments


def test_a_backer_with_little_pressure_sends_nothing(sim, monkeypatch):
    war = rising(sim)
    d = sim.diplomacy
    monkeypatch.setattr(d, "pressure", lambda entry: (10, []))
    ok, text = quiet(d.request_aid, war, "BLA")
    assert not ok and "won't" in text


def test_majors_do_not_ask_for_arms(sim):
    war = rising(sim)
    assert sim.diplomacy.can_request_aid(war, "BRA")[0] is False


def test_the_government_asks_for_arms_when_it_holds_diplomacy(sim):
    war = rising(sim)
    d = sim.diplomacy
    d.player_override = False
    assert not d.can_request_aid(war, "URU")[0]                  # not the player
    assert d.can_request_aid(war, "URU", by_player=False)[0]     # the government may
    sim.current_day = 7
    quiet(d.weekly_tick)
    assert any(h["kind"] == "aid" and h["from"] == "URU" for h in d.history)


# --- After the Blancos win: everything turns around -------------------------------------------

def test_after_the_blancos_win_the_colorados_can_rise(sim):
    war = rising(sim)
    d = sim.diplomacy
    quiet(d.make_peace, war, "URU", ["we_surrender"])
    state = sim.politics.nation_politics("URU")
    assert state.ruling_party == 2                     # the Blancos govern now
    assert sim.player_nation == "URU"                  # the army chief serves the new government
    second = quiet(sim.start_civil_war, "URU", 1)      # now the Colorados are the opposition
    assert second is not None and second.side_b == ["COL"] and second.side_a == ["URU"]
    # the majors swap sides with their factions
    assert d.backed_side(d.entry("URU", "BRA"), second) is second.side_b
    assert d.backed_side(d.entry("URU", "ARG"), second) is second.side_a
    # the player, a Colorado, follows their party into the rising
    assert sim.player_nation == "COL"
    # the rebels' capital is their Main HQ
    main = sim.main_hq_for("COL")
    assert main is not None and d.capital("COL").province_id == main.location


def test_a_winner_always_takes_the_unconditional_surrender_of_a_beaten_side(sim, monkeypatch):
    war = quiet(sim.start_civil_war, "URU", 2)
    d = sim.diplomacy
    monkeypatch.setattr(d, "war_score", lambda w, side: (-90 if "URU" in side else 90, []))
    assert d.deal(war, "URU", ["we_surrender"])[0]
    assert not d.deal(war, "URU", ["we_surrender", "amnesty"])[0]     # conditions can still be refused


def test_trains_and_ships_the_rising_took_go_back_when_it_ends(sim):
    war = rising(sim)
    train = next(iter(sorted(sim.trains.values(), key=lambda t: str(t.id))))
    quiet(sim.combat.take_train, train, "BLA")
    assert train.nation == "BLA"
    ship = next(s for s in sorted(sim.navy.ships.values(), key=lambda s: s.id) if s.nation == "URU" and not s.civilian)
    ship.nation = "BLA"
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders", "amnesty"])
    assert train.nation == "URU" and ship.nation == "URU"
    managers = {m.nation: m for m in sim.logistic_man}
    assert str(train.id) in managers["URU"].trains
    assert str(train.id) not in getattr(managers.get("BLA"), "trains", [])


def test_a_rising_whose_leader_is_taken_prisoner_has_lost(sim):
    war = rising(sim)
    leader = sim.diplomacy.war_leader(war, "BLA")
    assert leader is not None and war.leaders["BLA"] == leader.id
    quiet(sim.diplomacy.check_decisive)
    assert war.active
    leader.prisoner_of = "URU"
    quiet(sim.diplomacy.check_decisive)
    assert not war.active and war.terms == ["we_surrender"]
    assert sim.politics.nation_politics("URU").ruling_party != 2      # the government stays
    assert not [p for p in sim.game_map.provinceObjects if p.controller == "BLA"]


def test_a_side_that_holds_no_land_has_lost(sim):
    war = rising(sim)
    d = sim.diplomacy
    quiet(d.check_decisive)
    for province in sim.game_map.provinceObjects:
        if not province.iswater and province.controller == "BLA":
            sim.game_map.set_province_controller(province.province_id, "URU")
    quiet(d.check_decisive)
    assert war.active                                         # a few days' grace at the start
    sim.tick_count += 24 * diplomacy.DECISIVE_GRACE_DAYS
    quiet(d.check_decisive)
    assert not war.active and war.terms == ["we_surrender"]
    assert any(h["kind"] == "decided" for h in d.history)
