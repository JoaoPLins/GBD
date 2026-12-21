"""Rio Grande do Sul as fiefs (statePolitics.py), its order of battle and Brazil's, and playing
either: a family of the state commands only its fief's militia, called-up levies and a
commission; the federal player commands the whole federal army and navy."""
import contextlib
import io
import random

import pytest

import test_simulation_logistics as base
from gameMap import Map
from nations import NationManager
from simulation import Simulation
from units import load_starting_trains, load_starting_units

SANTA_MARIA, BAGE, PORTO_ALEGRE = 49, 29, 52


def build(nation):
    random.seed(1)
    with contextlib.redirect_stdout(io.StringIO()):
        game_map = Map(0, 0)
        game_map.load_provinces(str(base.DATA / "provinces.geojson"), str(base.DATA / "nearby_provinces.csv"),
                                str(base.DATA / "province_centers.csv"))
        game_map.load_population(str(base.DATA / "pop.csv"))
        game_map.load_rails(str(base.DATA / "starting_rails.csv"))
        nation_manager = NationManager()
        nation_manager.load_from_json(str(base.DATA / "nations.json"))
        game_map.set_capitals_from_nations(nation_manager)
        game_map.initialize_startup_provinces()
        armies = load_starting_units()
        game_map.initialize_startup_unit_province_data(armies)
        sim = Simulation(nation_manager, game_map, armies, trains=load_starting_trains(), player_nation=nation)
    for manager in sim.logistic_man:
        manager.debug_enabled = False
    return sim


@pytest.fixture(scope="module")
def rgs_start():
    return build("RGS")


@pytest.fixture
def rgs():
    return build("RGS")


@pytest.fixture(scope="module")
def bra():
    return build("BRA")


def names(sim, tag):
    return {u.name: u for u in sim._all_units() if u.nation == tag}


# --- The fiefs ---------------------------------------------------------------------------

def test_every_province_but_the_capital_is_a_fief_with_a_lord_deputy_and_militia(rgs_start):
    sim = rgs_start
    state = sim.feudal_state("RGS")
    owned = {p.province_id for p in sim.game_map.provinceObjects if not p.iswater and p.owner == "RGS"}
    assert set(int(k) for k in state["fiefs"]) == owned - {PORTO_ALEGRE}
    for pid, fief in state["fiefs"].items():
        lord = sim.people_manager.get_person(fief["lord"])
        assert lord is not None and lord.nation == "RGS"
        assert sim.people_manager.get_person(fief["deputy"]) is not None
        unit = sim._find_unit_by_id(fief["militia"])
        assert unit is not None and unit.type == 6 and unit.home == int(pid)
        assert sim.fief_of_unit(unit) == ("RGS", int(pid))


def test_the_historical_leaders_hold_their_towns_and_borges_governs(rgs_start):
    sim = rgs_start
    governor = sim.state_governor("RGS")
    assert governor.familyName == "Borges de Medeiros" and governor.party == 6
    tavares = sim.lord_of("RGS", BAGE)
    assert tavares.familyName == "Tavares" and tavares.party == 7
    assert sim.liege_of("RGS", tavares.id) is governor          # the Federalists' boss of the Campanha


def test_lieges_form_chains_up_to_the_president(rgs_start):
    sim = rgs_start
    state = sim.feudal_state("RGS")
    governor = state["governor"]
    for fief in state["fiefs"].values():
        seen, person = set(), fief["lord"]
        while person != governor:
            assert person not in seen
            seen.add(person)
            person = state["lieges"][str(person)]


def test_the_assembly_has_a_seat_per_fief_and_the_capitals_and_the_prr_leads(rgs_start):
    sim = rgs_start
    state = sim.feudal_state("RGS")
    seats = sim.assembly_seats("RGS")
    assert sum(seats.values()) == len(state["fiefs"]) + state["capital_seats"]
    assert seats[6] > seats.get(7, 0)
    deputies = [d.id for _, d, _ in sim.state_assembly("RGS")]
    assert len(deputies) == len(set(deputies))


def test_the_assembly_elects_the_president_when_the_term_ends(rgs):
    sim = rgs
    state = sim.feudal_state("RGS")
    for fief in state["fiefs"].values():                       # a Federalist assembly
        sim.people_manager.get_person(fief["deputy"]).party = 7
    sim.current_year, sim.current_month = state["term_ends"]
    sim._state_election("RGS", state)
    assert sim.state_governor("RGS").party == 7
    assert state["term_ends"][0] == 1908 + 5


# --- The player's family -------------------------------------------------------------------

def test_the_player_heads_a_family_holding_santa_maria(rgs_start):
    sim = rgs_start
    player = sim.people_manager.get_player()
    assert sim.player_fiefs() == [SANTA_MARIA] and player.party == 6
    militia = sim._find_unit_by_id(sim.fief("RGS", SANTA_MARIA)["militia"])
    assert militia.leader_id == player.id
    assert sim.liege_of("RGS", player.id) is not None


def test_a_family_commands_only_its_militia(rgs_start):
    sim = rgs_start
    commanded = [u for u in sim._all_units() if sim.player_commands(u)]
    assert [u.home for u in commanded] == [SANTA_MARIA] and commanded[0].type == 6
    assert sim.feudal_player() and not sim.player_holds_ministry("war")
    brigada = names(sim, "RGS")["1st Battalion, Brigada Militar"]
    assert sim.command_refusal(brigada, "order")
    assert sim.command_refusal(commanded[0], "order") == ""


def test_naming_the_deputy_and_the_militia_commander(rgs):
    sim = rgs
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    other = next(p for p in sim.deputy_candidates(player, SANTA_MARIA) if p.id != sim.fief("RGS", SANTA_MARIA)["deputy"])
    ok, text = sim.fief_appoint_deputy(SANTA_MARIA, other.id)
    assert ok, text
    assert sim.fief("RGS", SANTA_MARIA)["deputy"] == other.id
    kin = next(p for p in sim.militia_candidates(player, SANTA_MARIA) if p.id != player.id)
    ok, text = sim.fief_appoint_commander(SANTA_MARIA, kin.id)
    assert ok, text
    militia = sim._find_unit_by_id(sim.fief("RGS", SANTA_MARIA)["militia"])
    assert militia.leader_id == kin.id and sim.player_commands(militia)    # still the lord's men


def test_a_levy_raises_men_from_the_recruits(rgs):
    sim = rgs
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    province = sim.game_map.get_province_object_by_id(SANTA_MARIA)
    province.province_recruits = 1000
    militia = sim._find_unit_by_id(sim.fief("RGS", SANTA_MARIA)["militia"])
    before = militia.soldiers
    ok, text = sim.fief_raise_levy(SANTA_MARIA)
    assert ok, text
    assert militia.soldiers == before + 400                   # 2% of 20,000


def test_swearing_fealty_and_calling_a_vassals_levy(rgs):
    sim = rgs
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    old = sim.liege_of("RGS", player.id)
    governor = sim.state_governor("RGS")
    ok, text = sim.swear_fealty(governor.id)
    assert ok, text
    assert sim.liege_of("RGS", player.id) is governor
    assert any(r == "Broke fealty to me" for r, _, _ in old.opinion_modifiers.get(player.id, []))
    assert not sim.swear_fealty(old.id)[0]                    # not again so soon
    vassal = sim.lord_of("RGS", 48)                           # Sao Sepe swears to the player
    sim.feudal_state("RGS")["lieges"][str(vassal.id)] = player.id
    militia = sim._find_unit_by_id(sim.fief("RGS", 48)["militia"])
    assert not sim.player_commands(militia)
    ok, text = sim.call_levy(vassal.id)
    assert ok, text
    assert sim.player_commands(militia)
    sim.tick_count += 24 * 91
    assert not sim.player_commands(militia)


def test_a_commission_gives_the_player_a_unit_they_command(rgs):
    sim = rgs
    player = sim.people_manager.get_player()
    player.action_points, player.influence_points = 5, 100
    player.influence = 300                                     # sure to get it
    ok, text = sim.seek_commission("federal")
    assert ok, text
    led = sim.player_led_unit()
    assert led is not None and led.nation == "BRA" and sim.player_commands(led)
    militia = sim._find_unit_by_id(sim.fief("RGS", SANTA_MARIA)["militia"])
    assert militia.leader_id != player.id and sim.player_commands(militia)
    assert not sim.seek_commission("federal")[0]               # once in 90 days


def test_lords_inherit_and_fill_their_posts(rgs):
    sim = rgs
    lord = sim.lord_of("RGS", BAGE)
    lord.alive = False
    sim.monthly_state_politics()
    heir = sim.lord_of("RGS", BAGE)
    assert heir is not lord and heir.alive
    militia = sim._find_unit_by_id(sim.fief("RGS", BAGE)["militia"])
    assert militia.leader_id


def test_the_player_earns_influence_from_their_fief(rgs_start):
    sim = rgs_start
    assert sim.politics.ip_per_day(sim.people_manager.get_player()) > 0


def test_the_state_survives_a_save(rgs, tmp_path):
    import savegame
    sim = rgs
    path = tmp_path / "rgs.gbs"
    with contextlib.redirect_stdout(io.StringIO()):
        savegame.save_game(sim, path)
        before = sim.state_debug_lines("RGS")
        savegame.load_game(sim, path)
    assert sim.state_debug_lines("RGS") == before


def test_a_month_runs(rgs):
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(24 * 32):
            rgs._advance_one_tick()
    assert rgs.feudal_state("RGS")["fiefs"]


# --- Orders of battle and Brazil -------------------------------------------------------------

def test_rio_grande_do_sul_has_the_brigada_militar(rgs_start):
    units = names(rgs_start, "RGS")
    main = rgs_start.main_hq_for("RGS")
    assert main is not None and main.leader_id != rgs_start.people_manager.get_player().id
    assert "Brigada Militar HQ" in units and "Cavalry Regiment, Brigada Militar" in units


def test_brazil_has_its_federal_army_in_the_state_and_the_player_leads_it(bra):
    units = names(bra, "BRA")
    for name in ("6th Military District HQ", "Frontier Brigade HQ", "3rd Cavalry Regiment", "1st Horse Artillery Regiment"):
        assert name in units
    player = bra.people_manager.get_player()
    assert bra.main_hq_for("BRA").leader_id == player.id
    assert all(bra.player_commands(u) for u in units.values() if not bra._naval_unit(u))
    assert bra.navy.player_controls_navy("BRA")
    assert not any(bra.player_commands(u) for u in bra._all_units() if u.nation == "RGS")
    assert not bra.feudal_player() and bra.player_holds_ministry("war")
    assert bra.politics.ip_per_day(player) > 0


def test_the_states_logistics_are_brazils_while_a_family_plays_it(rgs_start):
    sim = rgs_start
    assert sim._get_logistics_manager("RGS").defers_to_root()
    assert "RGS" in sim._get_logistics_manager("BRA").served_nation_tags()
