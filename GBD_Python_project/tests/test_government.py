"""Government: the two houses, the executive-parliament bar, the cabinet and what each ministry
lets the player do (government.py)."""
import contextlib
import io
import random

import government
from government import dhondt, largest_remainder
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def player(sim):
    return sim.people_manager.get_player()


def first_unit(sim, test):
    return next(u for u in sim._all_units() if u.nation == "URU" and getattr(u, "soldiers", 0) > 0 and test(u))


# --- Seats ---------------------------------------------------------------------------------------

def test_seat_arithmetic():
    assert dhondt({1: 60, 2: 40}, 5) == {1: 3, 2: 2}
    assert dhondt({1: 60, 2: 40}, 1) == {1: 1, 2: 0}           # one seat: the plurality takes it
    assert dhondt({1: 0, 2: 0}, 3) == {1: 0, 2: 0}
    shares = largest_remainder({"a": 250, "b": 30, "c": 20}, 10, minimum=1)
    assert sum(shares.values()) == 10 and min(shares.values()) == 1 and shares == {"a": 7, "b": 2, "c": 1}


def test_uruguay_elects_two_houses(sim):
    uru = sim.politics.nation_politics("URU")
    deputies, senate = uru.houses["deputies"], uru.houses["senate"]
    assert deputies["total"] == 75 and senate["total"] == 23     # a senator per department
    assert deputies["next"] == [1905, 1] and senate["next"] == [1907, 2]
    by_district, districts = sim.politics.house_seats_by_district("URU", "deputies")
    assert len(districts) == 23 and min(by_district.values()) >= 1
    montevideo = by_district[1]
    assert montevideo == max(by_district.values())             # by population
    assert all(n > 0 for n in deputies["seats"].values())


def test_argentina_seats_its_states_and_the_provinces_off_the_map(sim):
    arg = sim.politics.nation_politics("ARG")
    assert arg is not None and sim.politics.politics_of("COR") is arg and sim.politics.politics_of("ETR") is arg
    assert arg.houses["deputies"]["total"] == 120 and arg.houses["senate"]["total"] == 30
    _, districts = sim.politics.house_seats_by_district("ARG", "senate")
    keys = [d["key"] for d in districts]
    assert {"ARG", "COR", "ETR", "Santa Fe", "Jujuy"} <= set(keys)
    assert next(d for d in districts if d["key"] == "ARG")["senators"] == 4      # with the capital
    radicals = 4
    assert sim.politics.abstains(radicals)
    assert all(house["seats"].get(radicals, 0) == 0 for house in arg.houses.values())
    head = sim.people_manager.get_person(arg.head_of_state)
    assert head.familyName == "Roca" and head.party == 3
    argentines = [p for p in sim.people_manager.people_list[1:] if p.nation in ("ARG", "COR", "ETR")]
    assert argentines and all(p.party in (3, 4, 5) for p in argentines)
    assert sim.politics.exclusion_tension("ARG") > 0           # the Radicals stay out


def test_elections_come_when_a_term_ends_and_campaigns_count(sim):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    house = uru.houses["deputies"]
    before = dict(house["seats"])
    uru.campaign_boost = {2: 20}
    house["next"] = [sim.current_year, sim.current_month]
    quiet(politics._elections_due, "URU", uru)
    assert house["seats"][2] > before[2]                         # the Blancos campaigned
    assert house["next"] == [sim.current_year + 3, sim.current_month]
    assert uru.campaign_boost == {}


# --- The bar ---------------------------------------------------------------------------------------

def test_the_bar_follows_the_ruling_partys_hold_on_the_chambers(sim):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    start = politics.balance_target("URU")
    for house in uru.houses.values():
        house["seats"] = {1: house["total"], 2: 0}
    strong = politics.balance_target("URU")
    assert strong < start - 30                                   # an unchecked executive
    assert politics.power_of("URU", 1) > 90
    assert politics.exclusion_tension("URU") == government.EXCLUDED_TENSION
    assert uru.side_of(1) == -1 and uru.side_of(2) == 1          # governing: toward the executive
    quiet(sim.start_civil_war, "URU", 2)
    assert politics.balance_target("URU") < strong               # war strengthens the executive


def test_government_rolls_leave_the_games_random_numbers_alone(sim):
    state = random.getstate()
    for tag in sorted(sim.politics.nations):
        quiet(sim.politics.government_month, tag)
        house = sim.politics.nations[tag].houses["deputies"]
        house["next"] = [sim.current_year, sim.current_month]
        quiet(sim.politics.government_month, tag)
    assert random.getstate() == state


# --- The cabinet -------------------------------------------------------------------------------------

def test_the_player_starts_with_the_war_ministry_only(sim):
    politics = sim.politics
    me = player(sim)
    keys = [s["key"] for s in politics.ministry_specs("URU")]
    assert keys == ["war", "navy", "interior", "economy", "foreign"]
    assert politics.minister("URU", "war").faction == me.faction == 2
    assert politics.minister("URU", "navy").faction == 6           # the Marina
    assert {k: politics.player_holds(k) for k in keys} == {
        "war": True, "navy": False, "interior": False, "economy": False, "foreign": False}
    assert all(politics.minister("URU", k).Personality != 0 for k in keys)   # the player isn't a minister


def test_asking_the_president_for_a_ministry(sim):
    politics = sim.politics
    me = player(sim)
    me.action_points, me.influence_points = 5, 200
    ok, why = politics.can_ask_ministry(me, "interior")
    assert ok, why
    head = sim.people_manager.get_person(politics.nation_politics("URU").head_of_state)
    ok, text = quiet(politics.ask_ministry, me, "interior", roll=100)
    assert not ok and not politics.player_holds("interior")
    assert any(m[0] == "Pestered me for a ministry" for m in head.opinion_modifiers.get(me.id, []))
    assert not politics.can_ask_ministry(me, "interior")[0]       # not again for 90 days
    me.last_action_day.pop("ask_ministry")
    old = politics.minister("URU", "interior")
    ok, text = quiet(politics.ask_ministry, me, "interior", roll=1)
    assert ok, text
    assert politics.player_holds("interior") and politics.minister("URU", "interior").faction == me.faction
    assert any(m[0] == "Took our ministry" for m in old.opinion_modifiers.get(me.id, []))
    assert me.action_points == 5 - 2 * government.ASK_AP and me.influence_points == 200 - 2 * government.ASK_IP


def test_a_vacant_ministry_is_filled_and_a_claimed_one_kept(sim, monkeypatch):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    minister = politics.minister("URU", "economy")
    minister.alive = False
    monkeypatch.setattr(government, "RESHUFFLE_CHANCE", 1.0)
    for month in range(1, 13):
        sim.current_month = month
        quiet(politics.cabinet_month, "URU")
        assert politics.minister("URU", "war").faction == 2      # the army faction's claim holds
    assert politics.minister("URU", "economy").alive
    assert uru.ministries["economy"] != minister.id


# --- What the ministries do --------------------------------------------------------------------------

def test_the_interior_commands_the_militia_and_the_war_ministry_the_army(sim):
    politics = sim.politics
    militia = first_unit(sim, lambda u: u.type == 6)
    field = first_unit(sim, lambda u: u.type in (1, 2, 3) and not sim.navy.is_naval_unit(u))
    assert sim.player_commands(field) and not sim.player_commands(militia)
    assert "Interior" in sim.ministry_refusal("interior")
    quiet(politics.give_player_ministry, "interior")
    assert sim.player_commands(militia)
    # Lose the War ministry and the war AI takes the army.
    other = politics.best_minister("URU", "war", faction=1)
    quiet(politics.appoint_minister, "URU", "war", other)
    assert not sim.player_commands(field)


def test_requisitioning_ships_needs_the_navy(sim):
    nv, me = sim.navy, player(sim)
    me.action_points, me.influence_points = 10, 1000
    ship = nv.merchant_ships("URU")[0]
    ok, why = nv.can_requisition(ship, me)
    assert not ok and "navy isn't ours" in why
    quiet(sim.politics.give_player_ministry, "navy")
    assert nv.player_controls_navy() and "ministry" in nv.navy_control_text()[1]
    assert nv.can_requisition(ship, me)[0]


def test_the_navy_minister_replacing_the_chief_angers_the_marina(sim):
    nv, me = sim.navy, player(sim)
    me.action_points, me.influence_points = 10, 1000
    quiet(sim.politics.give_player_ministry, "navy")
    hq = nv.chief_hq("URU")
    chief = nv.navy_chief("URU")
    candidates = [p for p in nv.admiral_candidates(hq) if p.id != chief.id]
    if not candidates:
        return
    ok, text = quiet(nv.appoint_admiral, hq.id, candidates[0].id, me)
    assert ok, text
    marina = [p for p in sim.people_manager.people_list[1:] if p.faction == 6 and p.alive and p.id != candidates[0].id]
    assert any(m[0] == "Meddled in the navy" for p in marina for m in p.opinion_modifiers.get(me.id, []))


def test_finance_sets_the_armys_share(sim):
    economy, politics = sim.economy, sim.politics
    base = economy.taxes("URU")["army_share"]
    quiet(sim.start_civil_war, "URU", 2)
    quiet(politics.government_month, "URU")
    assert economy.taxes("URU")["army_share"] == round(base + 0.15, 2)    # the government arms itself
    quiet(politics.give_player_ministry, "economy")
    assert economy.set_rate("URU", "army_share", 0.9) == 0.7               # within its limits
    assert economy.taxes("URU")["government_share"] == 0.2
    quiet(politics.government_month, "URU")
    assert economy.taxes("URU")["army_share"] == 0.7                       # ours to set now


def test_power_sharing_puts_the_rising_in_the_cabinet(sim):
    politics = sim.politics
    uru = politics.nation_politics("URU")
    quiet(politics.share_power, "URU", 2)
    assert 2 in uru.coalition and uru.side_of(2) == -1
    for key in ("interior", "economy"):
        assert politics.minister("URU", key).party == 2
    uru.ruling_party = 2
    uru.head_of_state = politics.party(2).leader_id
    quiet(politics.new_government, "URU")
    assert all(politics.minister("URU", k).party == 2 for k in uru.ministries)
    assert not politics.player_holds("war")                 # the Blancos run the army now
