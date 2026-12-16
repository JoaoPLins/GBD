"""Rio Grande do Sul in the 1904 war and its own power game: the war across the border
(borderWar.py), rival families (fiefRivalry.py), the rising, the coup and the succession
(stateCrisis.py), the ships a family can reach (stateNavy.py), and the fixes to commissions
and postings (statePolitics.py, commandRights.py)."""
import contextlib
import copy
import io
import json

import pytest

import savegame
from test_state_politics import build, SANTA_MARIA, PORTO_ALEGRE
from statePolitics import COMMISSION_TYPES


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


@pytest.fixture
def rgs():
    sim = build("RGS")
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 20, 500
    return sim


@pytest.fixture
def border(rgs):
    """A Blanco rising in Uruguay, a day on."""
    war = quiet(rgs.start_civil_war, "URU", 2)
    assert war is not None
    quiet(rgs.daily_border)
    return rgs


def player(sim):
    return sim.people_manager.get_player()


# --- The fixes -----------------------------------------------------------------------------

def test_a_family_is_never_reposted_and_the_posting_roll_is_seeded_by_the_player(rgs):
    assert rgs.feudal_player()
    assert rgs.monthly_player_posting() is None
    assert rgs.daily_player_posting() is None
    first = rgs._posting_rng("month").random()
    player(rgs).name = player(rgs).name + "x"
    assert rgs._posting_rng("month").random() != first


def test_a_commission_never_gives_a_supply_column_and_prefers_a_unit_with_no_commander(rgs):
    for kind in ("state", "federal"):
        units = rgs.commission_units(kind)
        assert units and all(u.type in COMMISSION_TYPES for u in units)
    units = rgs.commission_units("state")
    pick = rgs._commission_pick(units)
    if any(not u.leader_id for u in units):
        assert not pick.leader_id


def test_a_new_commission_hands_the_old_command_and_the_militia_on(rgs):
    me = player(rgs)
    fief = rgs.fief("RGS", SANTA_MARIA)
    first, second = rgs.commission_units("state")[:2]
    quiet(rgs._give_commission, me, first, rgs.state_governor("RGS"))
    militia = rgs._find_unit_by_id(fief["militia"])
    assert militia.leader_id and militia.leader_id != me.id
    assert first.leader_id == me.id and me.Unit == first.id
    quiet(rgs._give_commission, me, second, rgs.state_governor("RGS"))
    assert second.leader_id == me.id and me.Unit == second.id
    assert first.leader_id != me.id and first.leader_id


def test_the_main_hq_commander_is_not_offered_as_a_free_officer():
    sim = build("BRA")
    for tag in ("BRA", "RGS"):
        main = sim.main_hq_for(tag)
        unit = next(u for u in sim._all_units() if u.nation == tag and u.id != main.id and u.type in (1, 2))
        assert main.leader_id not in {p.id for p in sim.commander_candidates(unit)}


# --- The war across the border -----------------------------------------------------------------

def test_federalist_lords_take_sides_when_the_blancos_rise(border):
    state = border.border_state("RGS")
    assert state["war"] is not None and state["rebel"]
    stances = state["stance"]
    assert "aid" in stances.values()
    for lord_id, stance in stances.items():
        if stance == "aid":
            assert border.people_manager.get_person(int(lord_id)).party == 7
    assert border.border_fiefs("RGS")


def test_rio_closes_the_border_after_a_month_and_patrols_catch_more(border):
    state = border.border_state("RGS")
    pid = border.border_fiefs("RGS")[0]
    before = border.catch_chance("RGS", pid)
    state["since"] = border._state_today() - 31
    quiet(border.daily_border)
    assert state["closed"]
    assert border.catch_chance("RGS", pid) >= before


def test_smugglers_carry_rifles_across_or_are_caught(border):
    state = border.border_state("RGS")
    quiet(border.monthly_border)
    assert state["rifles"] > 0 or state["caught"] > 0
    assert state["volunteers"] >= 0


def test_a_sheltering_lord_hides_the_rebels_who_cross(border):
    state = border.border_state("RGS")
    aid = [int(k) for k, v in state["stance"].items() if v == "aid"]
    fiefs = [pid for pid in border.border_fiefs("RGS", 3) if border.fief("RGS", pid)["lord"] in aid]
    assert fiefs
    assert border.border_shelter("BRA", state["rebel"], fiefs[0])
    assert not border.border_shelter("BRA", "ARG", fiefs[0])


def test_a_unit_on_the_border_patrols(border):
    me = player(border)
    pid = border.border_fiefs("RGS")[0]
    unit = border._find_unit_by_id(border.fief("RGS", SANTA_MARIA)["militia"])
    assert border.player_commands(unit)
    unit.location = pid
    ok, text = border.order_patrol(unit.id)
    assert ok, text
    assert unit in border.patrolling_units("RGS")
    assert me.action_points == 19


def test_keeping_the_border_helps_commissions_and_looking_away_helps_vassals(border):
    ok, _ = border.set_border_stance("enforce")
    assert ok and border.border_commission_bonus() == 0     # only once Rio closes the border
    border.close_border("RGS")
    assert border.border_commission_bonus() > 0
    ok, _ = border.set_border_stance("blind")
    assert ok and border.border_commission_bonus() == 0
    federalist = next(p for p in border._lords("RGS", 7))
    assert border.border_vassal_bonus(federalist) > 0


def test_rifles_can_only_be_run_from_a_fief_near_the_border(border):
    ok, text = border.run_rifles()
    if not ok:
        assert text
    for pid in border.hunt_targets():
        assert 10 <= border.hunt_chance(pid) <= 85


def test_no_war_no_spillover(rgs):
    quiet(rgs.daily_border)
    assert rgs.border_state("RGS")["war"] is None
    assert rgs.order_patrol(1)[0] is False


# --- Rival families -------------------------------------------------------------------------

def test_a_feud_won_by_three_takes_the_claimed_fief(rgs):
    me = player(rgs)
    rival = next(r for r in rgs.feud_targets() if rgs.claimable_fiefs(me, r))
    claim = rgs.claimable_fiefs(me, rival)[0]
    ok, text = quiet(rgs.declare_feud, rival.id, claim)
    assert ok, text
    assert me.action_points == 19 and me.influence_points == 490
    state = rgs._rivalry("RGS")
    feud = rgs.feud_between("RGS", me.id, rival.id)
    feud["score"][str(me.id)] = 3
    quiet(rgs._settle_feud, "RGS", state, feud)
    assert rgs.fief("RGS", claim)["lord"] == me.id
    assert rgs.feud_between("RGS", me.id, rival.id) is None


def test_a_raid_sends_men_who_fight_the_rivals_militia_in_a_battle(rgs):
    me = player(rgs)
    rival = rgs.feud_targets()[0]
    quiet(rgs.declare_feud, rival.id)
    attack, defence, pid = rgs.raid_odds(rival.id)
    assert pid is not None and attack > 0
    ok, text = quiet(rgs.raid_estancias, rival.id)
    assert ok, text
    assert me.action_points == 18
    state = rgs.feudal_state("RGS")
    raid = state["raids"][0]
    assert raid["pid"] == pid and raid["units"]
    assert not rgs.raid_estancias(rival.id)[0]          # one raid at a time
    fought = False
    for _ in range(24 * 14):
        quiet(rgs._advance_one_tick)
        fought = fought or any(getattr(b, "feud", None) for b in rgs.combat.battles.values())
        if not state["raids"]:
            break
    assert not state["raids"], "the raid settles"
    assert fought, "the two lords' men fight a battle"
    battle = next(b for b in reversed(rgs.combat.finished) if getattr(b, "feud", None))
    assert set(battle.feud.values()) == {me.id, rival.id}
    feud = rgs.feud_between("RGS", me.id, rival.id)
    assert sum(feud["score"].values()) == 1


def test_men_of_lords_at_feud_are_enemies_and_others_are_not(rgs):
    me = player(rgs)
    rival = rgs.feud_targets()[0]
    mine = rgs._find_unit_by_id(rgs.fief("RGS", SANTA_MARIA)["militia"])
    theirs = rgs.lord_units("RGS", rival.id)[0]
    assert not rgs.feud_enemies(mine, theirs)
    quiet(rgs.declare_feud, rival.id)
    assert rgs.feud_enemies(mine, theirs)
    assert rgs.unit_lord(mine) == me.id and rgs.unit_lord(theirs) == rival.id
    assert not rgs.at_war(mine.nation, theirs.nation)    # a feud isn't a war: no land changes hands


def test_peace_ends_a_feud(rgs):
    rival = rgs.feud_targets()[0]
    quiet(rgs.declare_feud, rival.id)
    ok, _ = quiet(rgs.end_feud, rival.id)
    assert ok and not rgs.feuds_of("RGS", player(rgs).id)


def _lead(sim, rival, points):
    me = player(sim)
    feud = sim.feud_between("RGS", me.id, rival.id)
    feud["score"][str(me.id)] = points
    return feud


def test_terms_open_with_the_lead_tribute_then_fealty_then_a_fief(rgs):
    me = player(rgs)
    rival = next(r for r in rgs.feud_targets() if rgs.claimable_fiefs(me, r))
    quiet(rgs.declare_feud, rival.id)
    assert rgs.terms_open(rival.id) == {}
    _lead(rgs, rival, 1)
    assert set(rgs.terms_open(rival.id)) == {"tribute"}
    assert not quiet(rgs.demand_terms, rival.id, "fealty")[0]
    _lead(rgs, rival, 2)
    assert set(rgs.terms_open(rival.id)) == {"tribute", "fealty"}
    _lead(rgs, rival, 3)
    assert rgs.terms_open(rival.id)["fief"] in rgs.claimable_fiefs(me, rival)
    assert rgs.terms_chance(rival.id, "fief") < rgs.terms_chance(rival.id, "tribute")


def test_a_rival_who_yields_pays_tribute_every_month(rgs, monkeypatch):
    import fiefRivalry
    me = player(rgs)
    rival = rgs.feud_targets()[0]
    quiet(rgs.declare_feud, rival.id)
    _lead(rgs, rival, 1)
    monkeypatch.setattr(rgs, "terms_chance", lambda *a, **k: 100)
    rival.wealth, me.wealth = 2000, 0
    ok, text = quiet(rgs.demand_terms, rival.id, "tribute")
    assert ok, text
    assert rgs.feud_between("RGS", me.id, rival.id) is None
    paid_to, _ = rgs.tributes_of("RGS", me.id)
    assert len(paid_to) == 1
    state = rgs._rivalry("RGS")
    quiet(rgs.monthly_tributes, "RGS", state)
    assert me.wealth == 200 and rival.wealth == 1800
    rgs.tick_count += 24 * 30 * (fiefRivalry.TRIBUTE_MONTHS + 1)
    quiet(rgs.monthly_tributes, "RGS", state)
    assert not state["tributes"]


def test_a_rival_who_yields_swears_fealty_or_gives_up_a_fief(rgs, monkeypatch):
    me = player(rgs)
    monkeypatch.setattr(rgs, "terms_chance", lambda *a, **k: 100)
    rival = next(r for r in rgs.feud_targets() if rgs.claimable_fiefs(me, r))
    quiet(rgs.declare_feud, rival.id)
    _lead(rgs, rival, 2)
    ok, text = quiet(rgs.demand_terms, rival.id, "fealty")
    assert ok, text
    assert rgs.liege_of("RGS", rival.id) is me
    assert rival in rgs.vassals_of("RGS", me.id)
    quiet(rgs.declare_feud, rival.id)
    pid = rgs.claimable_fiefs(me, rival)[0]
    _lead(rgs, rival, 3)
    ok, text = quiet(rgs.demand_terms, rival.id, "fief")
    assert ok, text
    assert rgs.fief("RGS", pid)["lord"] == me.id


def test_a_refusal_angers_the_rival_and_closes_terms_for_a_while(rgs, monkeypatch):
    me = player(rgs)
    rival = rgs.feud_targets()[0]
    quiet(rgs.declare_feud, rival.id)
    _lead(rgs, rival, 1)
    monkeypatch.setattr(rgs, "terms_chance", lambda *a, **k: 0)
    ok, _ = quiet(rgs.demand_terms, rival.id, "tribute")
    assert not ok
    assert rgs.feud_between("RGS", me.id, rival.id) is not None
    assert rgs.terms_open(rival.id) == {}


def test_an_ai_lord_ahead_sends_the_player_terms_in_an_event(rgs):
    me = player(rgs)
    rival = rgs.feud_targets()[0]
    quiet(rgs.declare_feud, rival.id)
    feud = rgs.feud_between("RGS", me.id, rival.id)
    feud["score"][str(rival.id)] = 1
    offered = []
    rgs.events.offer = lambda event, nation: offered.append(event)
    ok, _ = quiet(rgs.demand_terms, me.id, "tribute", by=rival)
    assert ok and offered
    yield_option = offered[0].options[0]
    text = quiet(rgs.state_event_choice, yield_option.effects["state"])
    assert "tribute" in text
    assert rgs.tributes_of("RGS", me.id)[1]


def test_an_heirless_fief_next_door_can_be_seized(rgs):
    me = player(rgs)
    near = rgs._land_within(SANTA_MARIA, 1)
    pid = next(p for p in sorted(near) if rgs.fief("RGS", p) is not None and p != SANTA_MARIA)
    militia = rgs._find_unit_by_id(rgs.fief("RGS", pid).get("militia") or 0)
    if militia is not None:
        militia.soldiers = 0
    quiet(rgs.fief_left_vacant, "RGS", pid)
    assert pid in rgs.seizable_fiefs()
    ok, text = quiet(rgs.seize_fief, pid)
    assert ok, text
    assert pid in rgs.fiefs_of("RGS", me.id)


def test_a_courted_lord_can_be_won_as_a_vassal(rgs, monkeypatch):
    me = player(rgs)
    lord = rgs.vassal_targets()[0]
    assert not rgs.offer_vassalage(lord.id)[0]            # court them first
    ok, text = quiet(rgs.approach_lord, lord.id)
    assert ok, text
    monkeypatch.setattr(rgs, "vassal_chance", lambda *a, **k: 100)
    ok, text = quiet(rgs.offer_vassalage, lord.id, "protection")
    assert ok, text
    assert rgs.liege_of("RGS", lord.id).id == me.id
    assert lord in rgs.vassals_of("RGS", me.id)


def test_paying_a_lord_costs_the_money(rgs, monkeypatch):
    me = player(rgs)
    lord = rgs.vassal_targets()[0]
    quiet(rgs.approach_lord, lord.id)
    monkeypatch.setattr(rgs, "vassal_chance", lambda *a, **k: 100)
    wealth = me.wealth
    ok, _ = quiet(rgs.offer_vassalage, lord.id, "money", 1000)
    assert ok and me.wealth == wealth - 1000


def test_out_influencing_the_boss_takes_the_post_and_its_vassals(rgs, monkeypatch):
    me = player(rgs)
    region, boss, _, _ = rgs.player_boss_challenge()
    vassals = [v for v in rgs.vassals_of("RGS", boss.id) if v.id != me.id]
    monkeypatch.setattr(rgs, "lord_power", lambda tag, person: 1000 if person.id == me.id else 10)
    monkeypatch.setattr(rgs, "boss_chance", lambda: 100)
    ok, text = quiet(rgs.challenge_boss)
    assert ok, text
    assert rgs.boss_of("RGS", region, me.party).id == me.id
    assert rgs.liege_of("RGS", boss.id).id == me.id
    for vassal in vassals:
        region_of = next((f["region"] for f in rgs.feudal_state("RGS")["fiefs"].values() if f["lord"] == vassal.id), "")
        if region_of == region:
            assert rgs.liege_of("RGS", vassal.id).id == me.id


def test_a_weak_family_cannot_challenge_the_boss(rgs, monkeypatch):
    me = player(rgs)
    monkeypatch.setattr(rgs, "lord_power", lambda tag, person: 10 if person.id == me.id else 1000)
    ok, _ = rgs.challenge_boss()
    assert not ok and me.action_points == 20


# --- The rising, the coup, the succession ---------------------------------------------------

def test_the_maragatos_rise_and_go_home(rgs):
    war = quiet(rgs.start_state_rising, "RGS", None, False)
    assert war is not None and war.side_a == ["BRA"]
    rebel = war.side_b[0]
    assert rgs.nation_manager.get_nation(rebel) is not None
    assert any(u.nation == rebel for u in rgs._all_units())
    assert rgs.state_rising_war("RGS") is war
    tension = rgs.state_tension("RGS")
    quiet(rgs.state_rising_ended, war, False)
    assert rgs._crisis("RGS")["rising"] is None
    assert rgs.state_tension("RGS") <= tension


def test_a_winning_rising_makes_a_federalist_president(rgs):
    war = quiet(rgs.start_state_rising, "RGS", None, False)
    quiet(rgs.state_rising_ended, war, True)
    assert rgs.state_governor("RGS").party == 7
    assert rgs._crisis("RGS")["governing_party"] == 7


def test_a_coup_with_the_capital_makes_the_player_president(rgs, monkeypatch):
    me = player(rgs)
    monkeypatch.setattr(rgs, "_ours_in_capital", lambda tag, state: (5000, 10))
    monkeypatch.setattr(rgs, "_brigada_share", lambda tag, state: 1.0)
    old = rgs.state_governor("RGS")
    ok, text = quiet(rgs.strike_state_coup)
    assert ok, text
    assert rgs.state_governor("RGS").id == me.id
    assert getattr(old, "prisoner_of", None)


def test_a_coup_without_men_fails(rgs, monkeypatch):
    monkeypatch.setattr(rgs, "_ours_in_capital", lambda tag, state: (10, 5000))
    monkeypatch.setattr(rgs, "_brigada_share", lambda tag, state: 0.0)
    governor = rgs.state_governor("RGS")
    ok, _ = quiet(rgs.strike_state_coup)
    assert not ok
    assert rgs.state_governor("RGS").id == governor.id
    assert not rgs.can_strike_state()[0]                 # lying low


def test_no_strike_without_men_in_porto_alegre(rgs):
    ok, why = rgs.can_strike_state()
    assert not ok and why


def test_the_party_picks_the_next_president(rgs):
    standings = rgs.succession_standings("RGS")
    assert standings and all(p.party == 6 for p, _, _ in standings)
    winner = quiet(rgs.run_succession, "RGS", "Borges steps down")
    assert winner.id == standings[0][0].id
    assert rgs.state_governor("RGS").id == winner.id


def test_canvassing_raises_the_lords_opinion(rgs):
    me = player(rgs)
    lord = next(l for l in rgs._lords("RGS", 6) if l.id != me.id)
    before = rgs.politics.opinion(lord, me)
    ok, _ = quiet(rgs.canvass_party)
    assert ok and rgs.politics.opinion(lord, me) > before


# --- Ships ---------------------------------------------------------------------------------

def test_the_squadron_answers_to_a_family_that_wins_its_admiral(rgs, monkeypatch):
    hq = rgs.state_squadron("RGS")
    assert hq is not None
    ship = rgs.navy.ships_of_hq(hq.id)[0]
    assert not rgs.navy.player_commands(ship)
    monkeypatch.setattr(rgs, "court_admiral_chance", lambda: 100)
    ok, text = quiet(rgs.court_admiral)
    assert ok, text
    assert rgs.navy.player_commands(ship)
    quiet(rgs.lose_squadron, "RGS", "test")
    assert not rgs.navy.player_commands(ship)


def test_rios_delegado_commands_the_squadron(rgs, monkeypatch):
    hq = rgs.state_squadron("RGS")
    monkeypatch.setattr(rgs, "delegado_chance", lambda: 100)
    ok, text = quiet(rgs.seek_delegado)
    assert ok, text
    assert all(rgs.navy.player_commands(s) for s in rgs.navy.ships_of_hq(hq.id))


def test_the_brigadas_commander_raises_a_flotilla_of_state_steamers(rgs, monkeypatch):
    me = player(rgs)
    assert not rgs.can_raise_flotilla()
    monkeypatch.setattr(rgs, "_flotilla_commander", lambda tag: me)
    candidates = rgs.flotilla_candidates()
    assert candidates
    ship = candidates[0]
    ok, text = quiet(rgs.raise_flotilla_ship, ship.id)
    assert ok, text
    assert not ship.civilian and rgs.navy.player_commands(ship)


# --- Saving ---------------------------------------------------------------------------------

def test_the_border_feuds_and_plots_survive_a_save(border):
    rival = border.feud_targets()[0]
    quiet(border.declare_feud, rival.id)
    quiet(border.monthly_border)
    data = json.loads(json.dumps(savegame.build_save(border)))
    fresh = build("RGS")
    quiet(savegame.load_into, fresh, copy.deepcopy(data))
    state = fresh.feudal_state("RGS")
    assert state["border"]["war"] == border.border_state("RGS")["war"]
    assert state["border"]["stance"] == border.border_state("RGS")["stance"]
    assert fresh.feud_between("RGS", player(fresh).id, rival.id) is not None
