"""Battles: when they start, the commanders' decision turn, distance, hourly fire, losses,
morale and organization."""
import contextlib
import io
import random
from types import SimpleNamespace

import combat
from combat import ATTACK, DEFEND, GUERRILLA
from politics import War
from units import create_unit

from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def tick(sim, hours=1):
    for _ in range(hours):
        quiet(sim._advance_one_tick)


def at_war(sim, a="URU", b="ARG"):
    sim.wars.append(War(id=900 + len(sim.wars), name="test war", side_a=[a], side_b=[b]))


def empty_pair(sim, here=9):
    """Rivera and a land neighbour, cleared of their units (the guards) so a test's units fight alone."""
    data = sim.game_map.get_province_by_id(here)
    there = next(n for n in data.get("nearby_provinces", [])
                 if not sim._is_water_province(sim.game_map.get_province_by_id(n)))
    for army in sim.armies.values():
        for unit_id in [u.id for u in army.units.values() if u.location in (here, there)]:
            del army.units[unit_id]
    return here, there


def raise_unit(sim, nation, location, soldiers=1000, rifles=True, army=None):
    unit = create_unit(sim.armies, name=f"{nation} test {location}", nation=nation, location=location,
                       home=location, army=army or f"{nation}_test", soldiers=soldiers, type_of_unit=1,
                       leader_id=0, reserve=0, logistics=0, suply=5000)
    if rifles:
        unit.equipment = {1: soldiers}       # Mauser 1895
    sim.combat.issue_basic_load([unit])
    return unit


def commander(personality, skill=70, loyalty=50):
    return SimpleNamespace(Personality=personality, skill_army=skill, loyalty=loyalty,
                           name="Test", familyName="Officer", title="")


def open_battle(sim, a, b):
    sim.combat.find_battles()
    return sim.combat.battles[b.location]


# --- When a battle starts --------------------------------------------------------

def test_enemies_in_the_same_province_fight_and_take_losses(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    uru = raise_unit(sim, "URU", here)
    arg = raise_unit(sim, "ARG", here)
    uru.status = ATTACK                      # its orders; with no commander it keeps them
    tick(sim, 24)
    battle = sim.combat.battles.get(here) or sim.combat.finished[-1]
    assert uru.losses > 0 and arg.losses > 0
    assert uru.soldiers == 1000 - uru.losses and arg.soldiers == 1000 - arg.losses
    assert battle.losses[uru.id] == uru.losses and battle.losses[arg.id] == arg.losses
    assert sim.combat.war_losses["URU"] >= uru.losses
    assert uru.status in combat.STANCES or uru.id not in sim.combat.unit_battle


def test_no_battle_between_nations_at_peace(sim):
    here, _ = empty_pair(sim)
    raise_unit(sim, "URU", here)
    raise_unit(sim, "ARG", here)
    tick(sim, 3)
    assert here not in sim.combat.battles


def test_a_neighbour_only_fights_when_it_marches_in(sim):
    at_war(sim)
    here, there = empty_pair(sim)
    defender = raise_unit(sim, "URU", here)
    marcher = raise_unit(sim, "ARG", there)
    tick(sim, 3)
    assert here not in sim.combat.battles and there not in sim.combat.battles

    quiet(sim.pathing, marcher.id, here)
    tick(sim, 1)
    battle = sim.combat.battles[here]
    assert marcher.id in battle.approaching
    assert battle.distance >= combat.APPROACH_DISTANCE         # far, whoever commands
    assert defender.status in combat.STANCES

    for _ in range(80):
        tick(sim, 1)
        if marcher.location == here:
            break
    tick(sim, 1)
    assert marcher.location == here
    battle = sim.combat.battles.get(here)
    if battle is not None:
        assert marcher.id not in battle.approaching
        assert battle.distance < combat.APPROACH_DISTANCE


def test_a_marcher_that_wont_charge_holds_off_but_keeps_its_orders(sim, monkeypatch):
    at_war(sim)
    here, there = empty_pair(sim)
    raise_unit(sim, "URU", here, soldiers=5000)
    marcher = raise_unit(sim, "ARG", there, soldiers=300)
    marcher.leader_id = 1
    monkeypatch.setattr(sim.combat, "_commander",
                        lambda unit: commander(2) if unit.id == marcher.id else None)
    quiet(sim.pathing, marcher.id, here)
    tick(sim, 3)
    assert marcher.location == there
    assert sim._find_movement_index(marcher.id) is not None      # the attack order stands
    assert marcher.status == GUERRILLA
    battle = sim.combat.battles[here]
    assert marcher.id in battle.approaching and battle.stance[marcher.id] == GUERRILLA


def test_a_disloyal_marcher_that_wont_charge_halts_short(sim, monkeypatch):
    at_war(sim)
    here, there = empty_pair(sim)
    raise_unit(sim, "URU", here, soldiers=5000)
    marcher = raise_unit(sim, "ARG", there, soldiers=300)
    marcher.leader_id = 1
    monkeypatch.setattr(sim.combat, "_commander",
                        lambda unit: commander(2, loyalty=10) if unit.id == marcher.id else None)
    quiet(sim.pathing, marcher.id, here)
    tick(sim, 3)
    assert marcher.location == there
    assert sim._find_movement_index(marcher.id) is None
    assert marcher.status in (DEFEND, GUERRILLA)


def test_a_unit_holding_off_goes_in_once_the_odds_are_good(sim, monkeypatch):
    at_war(sim)
    here, there = empty_pair(sim)
    raise_unit(sim, "URU", here, soldiers=1000)
    marcher = raise_unit(sim, "ARG", there, soldiers=300)
    marcher.leader_id = 1
    monkeypatch.setattr(sim.combat, "_commander",
                        lambda unit: commander(3) if unit.id == marcher.id else None)
    quiet(sim.pathing, marcher.id, here)
    tick(sim, 2)
    assert marcher.status == GUERRILLA and marcher.location == there
    marcher.soldiers = 5000              # the rest of the army has come up
    tick(sim, combat.REDECIDE_HOURS + 1)
    battle = sim.combat.battles.get(here)
    assert battle is None or battle.stance.get(marcher.id) == ATTACK or marcher.location == here
    assert marcher.status != GUERRILLA


def test_a_marcher_that_secures_against_guerrillas_marches_in(sim, monkeypatch):
    at_war(sim)
    here, there = empty_pair(sim)
    raise_unit(sim, "URU", here, soldiers=50)
    marcher = raise_unit(sim, "ARG", there, soldiers=1000)
    real = sim.combat.decide
    monkeypatch.setattr(sim.combat, "decide", lambda battle, unit: (combat.SECURE, "guerrillas about")
                        if unit.id == marcher.id else real(battle, unit))
    quiet(sim.pathing, marcher.id, here)
    tick(sim, 3)
    assert marcher.location == here or sim._find_movement_index(marcher.id) is not None


# --- Decision turn ----------------------------------------------------------------

def decision(sim, monkeypatch, person, ours=1000, theirs=1000, status=1):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here, soldiers=ours)
    enemy = raise_unit(sim, "ARG", here, soldiers=theirs)
    unit.units_spoted.append(enemy.id)       # counted right, no guessing
    unit.spotting_quality.append(1)
    unit.status = status
    battle = open_battle(sim, unit, enemy)
    battle.orders[unit.id] = status
    monkeypatch.setattr(sim.combat, "_commander", lambda u: person if u.id == unit.id else None)
    return sim.combat.decide(battle, unit)[0]


def test_aggressive_commanders_attack_at_fair_odds(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(1)) == ATTACK


def test_defensive_commanders_hold_at_fair_odds(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(2)) == DEFEND


def test_balanced_commanders_attack_only_with_the_odds(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(3), ours=3000, theirs=1000) == ATTACK


def test_outnumbered_commanders_go_guerrilla(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(3, skill=100), ours=400, theirs=1000) == GUERRILLA


def test_commanders_who_expect_to_lose_retreat(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(3, skill=100), ours=300, theirs=3000) == combat.RETREAT


def test_unhurt_commanders_do_not_run_from_a_bad_but_not_hopeless_fight(sim, monkeypatch):
    # 1 to 4 is under a balanced commander's limit, but the unit hasn't bled yet
    assert decision(sim, monkeypatch, commander(3, skill=100), ours=250, theirs=1000) != combat.RETREAT


def test_hurt_commanders_retreat_from_a_bad_fight(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here, soldiers=250)
    enemy = raise_unit(sim, "ARG", here, soldiers=1000)
    unit.units_spoted.append(enemy.id)
    unit.spotting_quality.append(1)
    battle = open_battle(sim, unit, enemy)
    battle.losses[unit.id] = 40              # lost 40 of 290
    monkeypatch.setattr(sim.combat, "_commander", lambda u: commander(3, skill=100) if u.id == unit.id else None)
    assert sim.combat.decide(battle, unit)[0] == combat.RETREAT


def test_in_a_standoff_the_intruder_attacks(sim):
    at_war(sim)
    here, _ = empty_pair(sim)                # Rivera is Uruguayan
    holder = raise_unit(sim, "URU", here)
    intruder = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, holder, intruder)
    battle.stance = {holder.id: DEFEND, intruder.id: DEFEND}
    sim.combat._standoff(battle)
    assert battle.stance[intruder.id] == ATTACK and intruder.id in battle.members()
    assert holder.id in battle.members() and holder.id not in sim.combat.retreating


def test_in_a_standoff_an_outmatched_intruder_leaves(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    holder = raise_unit(sim, "URU", here, soldiers=3000)
    intruder = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, holder, intruder)
    battle.stance = {holder.id: DEFEND, intruder.id: DEFEND}
    sim.combat._standoff(battle)
    assert intruder.id in sim.combat.retreating
    assert holder.id in battle.members()


def test_good_commanders_read_the_battle_better_than_poor_ones(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here)
    enemy = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, unit, enemy)
    skills = {unit.id: 95}
    monkeypatch.setattr(sim.combat, "_skill", lambda u: skills[u.id])
    random.seed(4)
    good = [sim.combat.outlook(battle, unit, 0.5) for _ in range(200)]
    skills[unit.id] = 50
    poor = [sim.combat.outlook(battle, unit, 0.5) for _ in range(200)]
    assert max(good) - min(good) < max(poor) - min(poor)
    assert all(abs(o - 0.5) < 0.05 for o in good)


def test_a_retreating_commander_leaves_the_battle(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    weak = raise_unit(sim, "URU", here, soldiers=200)
    strong = raise_unit(sim, "ARG", here, soldiers=4000)
    weak.leader_id = 1
    monkeypatch.setattr(sim.combat, "_commander", lambda u: commander(3, skill=100) if u.id == weak.id else None)
    tick(sim, 1)
    assert weak.id in sim.combat.retreating
    assert sim._find_movement_index(weak.id) is not None


def test_loyal_commanders_keep_the_stance_they_were_given(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(2, loyalty=80), status=ATTACK) == ATTACK


def test_doubtful_commanders_decide_for_themselves(sim, monkeypatch):
    assert decision(sim, monkeypatch, commander(2, loyalty=30), status=ATTACK) == DEFEND


def test_disorganized_units_cannot_attack(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here, soldiers=5000)
    enemy = raise_unit(sim, "ARG", here, soldiers=500)
    unit.organization = 20
    battle = open_battle(sim, unit, enemy)
    monkeypatch.setattr(sim.combat, "_commander", lambda u: commander(1))
    assert sim.combat.decide(battle, unit)[0] == DEFEND


# --- Distance ----------------------------------------------------------------------

def test_a_better_defender_keeps_the_attacker_further_away(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    attacker = raise_unit(sim, "URU", here)
    defender = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, attacker, defender)
    battle.stance = {attacker.id: ATTACK, defender.id: DEFEND}
    monkeypatch.setattr(combat.random, "randint", lambda a, b: 0)
    skills = {}
    monkeypatch.setattr(sim.combat, "_skill", lambda u: skills[u.id])
    skills.update({attacker.id: 60, defender.id: 90})
    far = sim.combat._close_distance(battle)
    skills.update({attacker.id: 90, defender.id: 60})
    near = sim.combat._close_distance(battle)
    assert far > near


# --- The hour -----------------------------------------------------------------------

def hour_setup(sim, monkeypatch, stances, distance=50, hour=12):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    battle.stance = {a.id: stances[0], b.id: stances[1]}
    battle.distance = distance
    sim.current_hour = hour
    monkeypatch.setattr(sim.combat, "_sees", lambda *args: True)
    monkeypatch.setattr(sim.combat, "_break", lambda *args: None)
    return battle, a, b


def test_attackers_and_defenders_burn_more_ammo_than_a_standoff(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (ATTACK, DEFEND))
    full = a.ammo
    sim.combat._resolve_hour(battle, close=True)
    fighting = full - a.ammo, full - b.ammo

    battle, c, d = hour_setup(sim, monkeypatch, (DEFEND, DEFEND))
    sim.combat._resolve_hour(battle, close=True)
    standoff = full - c.ammo

    battle, e, f = hour_setup(sim, monkeypatch, (GUERRILLA, DEFEND))
    sim.combat._resolve_hour(battle, close=True)
    guerrilla = full - e.ammo
    assert fighting[0] > fighting[1] > standoff
    assert fighting[1] > guerrilla > standoff


def test_no_rifle_fire_beyond_direct_range(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (DEFEND, DEFEND), distance=300)
    sim.combat._resolve_hour(battle, close=True)
    assert a.losses == b.losses == 0
    assert a.ammo == sim.combat.ammo_load(a)


def test_the_side_with_better_weapons_kills_more(sim, monkeypatch):
    random.seed(3)
    battle, a, b = hour_setup(sim, monkeypatch, (DEFEND, ATTACK))
    b.equipment = {}                          # no rifles on record: bare hands
    for _ in range(5):
        sim.combat._resolve_hour(battle, close=True)
    assert b.losses > a.losses * 2


def test_guns_fire_by_day_and_not_at_night(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (DEFEND, DEFEND), distance=500, hour=2)
    a.equipment = {2: 6}                      # Canet 75mm
    a.ammo = 1000
    sim.combat._resolve_hour(battle, close=True)
    assert a.ammo == 1000

    sim.current_hour = 12
    random.seed(1)
    for _ in range(6):
        sim.combat._resolve_hour(battle, close=True)
    assert a.ammo < 1000
    assert b.losses > 0 and a.losses == 0


def test_heavy_losses_cost_morale_and_organization(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (DEFEND, DEFEND))
    sim.combat._apply(battle, {a.id: 100.0, b.id: 5.0}, set(), fought=True)
    assert a.soldiers == 900 and b.soldiers == 995
    assert a.morale < b.morale < 100
    assert a.organization < b.organization < 100


def test_a_unit_that_breaks_falls_back(sim):
    at_war(sim)
    sim.nation_ais = {}          # no war AI chasing it while it falls back
    here, there = empty_pair(sim)
    a = raise_unit(sim, "URU", here)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    a.morale = 5
    sim.combat._apply(battle, {}, set())
    assert a.id not in battle.members()
    assert a.id in sim.combat.retreating
    refuge = sim.combat.retreating[a.id]
    assert refuge != here and sim._find_movement_index(a.id) is not None
    tick(sim, 60)
    assert a.location == refuge


def test_a_bigger_guerrilla_is_easier_to_find(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    spotter = raise_unit(sim, "URU", here, soldiers=1000)
    small = raise_unit(sim, "ARG", here, soldiers=200)
    big = raise_unit(sim, "ARG", here, soldiers=3000)
    battle = open_battle(sim, spotter, small)
    battle.distance = 200
    for unit in (small, big):
        battle.stance[unit.id] = GUERRILLA
        spotter.units_spoted.append(unit.id)
        spotter.spotting_quality.append(1)
    random.seed(2)
    seen_small = sum(sim.combat._sees(battle, spotter, small, 1.0) for _ in range(400))
    seen_big = sum(sim.combat._sees(battle, spotter, big, 1.0) for _ in range(400))
    assert seen_big > seen_small


# --- Organization and ammo ------------------------------------------------------------

def test_organization_comes_back_except_quartered_or_mobilizing(sim):
    here, _ = empty_pair(sim)
    deployed = raise_unit(sim, "URU", here)
    quartered = raise_unit(sim, "URU", here)
    mobilizing = raise_unit(sim, "URU", here)
    for unit in (deployed, quartered, mobilizing):
        unit.organization = 40
    quartered.status, mobilizing.status = 2, 11
    for hour in range(10):
        sim.combat.regain(hour)
    assert deployed.organization == 50
    assert quartered.organization == mobilizing.organization == 40


def test_units_refill_ammo_from_the_arsenal_they_stand_in(sim):
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    store = SimpleNamespace(ammo_storage=4000)
    province.buildings.append(store)
    unit.ammo = 0
    sim.combat.refill_ammo()
    assert unit.ammo == 4000 and store.ammo_storage == 0


# --- Control of the province ----------------------------------------------------------

def test_the_winner_takes_the_province(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    defender = raise_unit(sim, "URU", here, soldiers=300)
    attacker = raise_unit(sim, "ARG", here, soldiers=3000)
    attacker.status = ATTACK
    for _ in range(120):
        tick(sim, 1)
        if here not in sim.combat.battles:
            break
    assert here not in sim.combat.battles
    assert sim.combat.finished[-1].winner is not None
    assert province.controller == "ARG"
    assert sim.game_map.get_province_by_id(here)["controler"] == "ARG"


def test_an_undefended_enemy_province_is_taken(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    raise_unit(sim, "ARG", here)
    tick(sim, 1)
    assert province.controller == "ARG"


def test_no_capture_at_peace(sim):
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    raise_unit(sim, "ARG", here)
    tick(sim, 2)
    assert province.controller == "URU"


# --- Shelled buildings -------------------------------------------------------------------

def shelled_province(sim, health):
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    from provinces import building
    province.buildings = [building(1, 3, here)]
    sim.combat.shell_buildings(here, power=(100 - health) / combat.BUILDING_DAMAGE)
    return here, province.buildings[0]


def test_artillery_damages_buildings_and_output(sim):
    random.seed(0)
    here, factory = shelled_province(sim, 60)
    assert factory.health < 100
    assert factory.production_factor() < factory.building_level * factory.production / 100


def test_lightly_damaged_buildings_repair_right_after_the_battle(sim, monkeypatch):
    monkeypatch.setattr(combat.random, "uniform", lambda a, b: 1.0)
    here, factory = shelled_province(sim, 80)
    sim.combat.battles[here] = object()      # still fighting: no repairs
    sim.combat.repair_buildings()
    assert factory.health == 80
    del sim.combat.battles[here]
    sim.combat._start_repairs(here)
    sim.combat.repair_buildings()
    assert factory.health == 80 + combat.REPAIR_PER_DAY


def test_badly_damaged_buildings_wait_before_repairs(sim, monkeypatch):
    monkeypatch.setattr(combat.random, "uniform", lambda a, b: 1.0)
    here, factory = shelled_province(sim, 50)
    sim.combat._start_repairs(here)
    for _ in range(combat.REPAIR_COOLDOWN_DAYS):
        sim.combat.repair_buildings()
    assert factory.health == 50
    sim.combat.repair_buildings()
    assert factory.health == 50 + combat.REPAIR_PER_DAY


# --- Guerrillas don't hold ground ---------------------------------------------------------

def test_a_province_held_only_by_guerrillas_goes_to_the_enemy(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    partisans = raise_unit(sim, "URU", here, soldiers=400)
    occupier = raise_unit(sim, "ARG", here, soldiers=1500)
    partisans.status = GUERRILLA                      # its orders; no commander, so kept
    monkeypatch.setattr(sim.combat, "_withdraw", lambda *args: None)
    tick(sim, 1)
    assert sim.combat.battle_of(partisans.id) is not None
    assert province.controller == "ARG"


def test_a_province_still_defended_stays_put(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    raise_unit(sim, "URU", here, soldiers=1500)
    raise_unit(sim, "ARG", here, soldiers=400)
    tick(sim, 1)
    assert province.controller == "URU"


def test_guerrillas_do_not_stop_an_occupation(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    province = sim.game_map.get_province_object_by_id(here)
    province.controller = "URU"
    partisans = raise_unit(sim, "URU", here, soldiers=300)
    partisans.status = GUERRILLA
    occupier = raise_unit(sim, "ARG", here)
    sim.combat.occupy()
    assert province.controller == "ARG"


# --- Supply keeps out of enemy-held land --------------------------------------------------

def test_trains_route_around_enemy_held_provinces(sim):
    at_war(sim)
    direct = sim.game_map.find_rail_path(1, 9)
    middle = direct[len(direct) // 2]
    sim.game_map.set_province_controller(middle, "ARG")
    train = next(t for t in sim.trains.values() if t.nation == "URU" and t.location == 1)
    path = quiet(sim.train_pathing, train.id, 9)
    assert middle not in path
    assert not sim._get_logistics_manager("URU")._rail_path_exists(1, middle)


def test_a_train_stops_when_the_line_ahead_falls(sim):
    at_war(sim)
    train = next(t for t in sim.trains.values() if t.nation == "URU" and t.location == 1)
    path = quiet(sim.train_pathing, train.id, 9)
    sim.game_map.set_province_controller(path[1], "ARG")
    for _ in range(48):
        quiet(sim.movetrain, train.id)
    assert train.location == 1
    assert sim._find_train_movement_index(train.id) is None


def test_supply_columns_march_around_enemy_land_but_troops_do_not(sim):
    at_war(sim)
    here, there = empty_pair(sim)
    for pid in (here, there):
        sim.game_map.set_province_controller(pid, "ARG")
    start = next(n for n in sim.game_map.get_province_by_id(there)["nearby_provinces"]
                 if n != here and not sim._is_water_province(sim.game_map.get_province_by_id(n)))
    sim.game_map.set_province_controller(start, "URU")
    column = quiet(sim.raise_supply_column, "URU", raise_unit(sim, "URU", start))
    troops = raise_unit(sim, "URU", start)
    assert quiet(sim.pathing, column.id, here) == []          # its destination is enemy-held
    assert quiet(sim.pathing, troops.id, here)


# --- The battle log --------------------------------------------------------------------------

def test_the_battle_records_every_phase(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here)
    a.equipment[2] = 4                                  # a battery too
    sim.combat.issue_basic_load([a])
    b = raise_unit(sim, "ARG", here)
    a.status = ATTACK
    sim.current_hour = 9
    tick(sim, 8)
    battle = sim.combat.battles.get(here) or sim.combat.finished[-1]
    phases = {entry[2] for entry in battle.log}
    assert {"Decision", "Distance", "Time", "Sight", "Fire", "Losses"} <= phases
    assert any(entry[2] == "Artillery" and a.id in entry[4] for entry in battle.log)
    assert all(entry[0] >= 1 for entry in battle.log)


# --- Cornered units and surrender ------------------------------------------------------------

def test_a_cornered_unit_fights_on_until_its_ammo_runs_out(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    monkeypatch.setattr(sim.combat, "_refuge", lambda unit: None)
    a.morale = 5
    sim.combat._apply(battle, {}, set())
    assert a.id in battle.cornered and a.id in battle.sides[battle.side_of(a.id)]
    assert sim._find_unit_by_id(a.id) is a              # still fighting
    a.ammo = 0
    sim.combat._cornered_hour(battle)
    assert sim._find_unit_by_id(a.id) is None           # struck off
    assert sim.combat.prisoners["ARG"]["URU"] == 1000


def test_a_commander_with_nowhere_to_go_does_not_retreat(sim, monkeypatch):
    monkeypatch.setattr(sim.combat, "_refuge", lambda unit: None)
    stance = decision(sim, monkeypatch, commander(3, skill=100), ours=300, theirs=3000)
    assert stance == DEFEND


def test_surrender_takes_the_men_and_the_officers_but_the_player_escapes(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    officer = next(p for p in sim.people_manager.people_list[1:]
                   if p is not None and p.alive and p.type == 1 and p.Personality != 0)
    a.set_unit_leader(officer.id)
    officer.Unit = a.id
    a.equipment = {1: 1000}
    province = sim.game_map.get_province_object_by_id(here)
    before = province.equipment.get(1, 0)
    sim.combat.surrender(battle, a, "test")
    assert officer.Unit == combat.PRISONER and officer.prisoner_of == "ARG"
    assert officer.id in sim.combat.captured_people["ARG"]
    assert province.equipment.get(1, 0) == before + 1000
    assert sim.combat.prisoners_held("ARG") == 1000
    assert sim._find_unit_by_id(a.id) is None

    player = sim.people_manager.get_person(1)
    c = raise_unit(sim, "URU", here)
    battle.sides[battle.other(battle.side_of(b.id))].append(c.id)
    c.set_unit_leader(player.id)
    player.Unit = c.id
    sim.combat.surrender(battle, c, "test")
    assert player.Unit != combat.PRISONER and getattr(player, "prisoner_of", None) is None


# --- Guerrillas ---------------------------------------------------------------------------------

def test_guerrillas_raid_supply_and_ammo(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (GUERRILLA, DEFEND), distance=300)
    a.suply, a.ammo = 0, 0
    b.suply, b.ammo = 5000, 10000
    monkeypatch.setattr(combat.random, "randint", lambda lo, hi: lo)
    sim.combat._raids(battle, {"a": [a], "b": [b]}, {a.id: [b], b.id: []}, 1.0)
    assert a.suply > 0 and a.ammo > 0
    assert b.suply == 5000 - a.suply and b.ammo == 10000 - a.ammo


def test_securing_the_province_guards_against_raids(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (GUERRILLA, combat.SECURE), distance=300)
    rolls = iter([60] * 10)
    monkeypatch.setattr(combat.random, "randint", lambda lo, hi: next(rolls))
    b.suply = 5000
    a.suply = 0
    sim.combat._raids(battle, {"a": [a], "b": [b]}, {a.id: [b], b.id: []}, 0.3)
    assert a.suply == 0                       # 60 beats the halved chance; unguarded it would pass
    battle.stance[b.id] = DEFEND
    rolls = iter([60] * 10)
    sim.combat._raids(battle, {"a": [a], "b": [b]}, {a.id: [b], b.id: []}, 0.3)
    assert a.suply > 0


def test_guerrillas_close_in_at_night_and_pull_back_by_day(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (GUERRILLA, DEFEND), distance=300, hour=2)
    sim.combat._resolve_hour(battle, close=True)
    assert battle.distance == 300 - combat.GUERRILLA_NIGHT_ADVANCE
    sim.current_hour = 12
    sim.combat._resolve_hour(battle, close=True)
    assert battle.distance == 300 - combat.GUERRILLA_NIGHT_ADVANCE + combat.GUERRILLA_WITHDRAW


def test_guerrillas_attack_at_night_with_their_own_light(sim, monkeypatch):
    battle, a, b = hour_setup(sim, monkeypatch, (GUERRILLA, DEFEND), distance=50, hour=2)
    assert sim.combat._attacking(battle, a.id, combat.light(2))
    assert sim.combat._fire_rate(battle, a, "b", combat.light(2)) == combat.FIRE_RATE_ATTACKING
    assert sim.combat._fire_rate(battle, b, "a", combat.light(2)) == combat.FIRE_RATE_DEFENDING
    assert sim.combat._own_light(battle, a, combat.light(2)) == combat.GUERRILLA_NIGHT_LIGHT
    assert sim.combat._own_light(battle, b, combat.light(2)) == combat.light(2)
    assert not sim.combat._attacking(battle, a.id, 1.0)


def test_commanders_secure_the_province_against_guerrillas(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here, soldiers=1500)
    enemy = raise_unit(sim, "ARG", here, soldiers=500)
    battle = open_battle(sim, unit, enemy)
    battle.stance[enemy.id] = GUERRILLA
    monkeypatch.setattr(sim.combat, "_commander", lambda u: commander(3, skill=90) if u.id == unit.id else None)
    assert sim.combat.decide(battle, unit)[0] == combat.SECURE


def test_securing_units_find_hidden_guerrillas_more_often(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    spotter = raise_unit(sim, "URU", here)
    hider = raise_unit(sim, "ARG", here, soldiers=500)
    battle = open_battle(sim, spotter, hider)
    battle.distance = 200
    battle.stance[hider.id] = GUERRILLA
    spotter.units_spoted.append(hider.id)
    spotter.spotting_quality.append(1)
    random.seed(7)
    seen_defending = sum(sim.combat._sees(battle, spotter, hider, 1.0) for _ in range(400))
    battle.stance[spotter.id] = combat.SECURE
    seen_securing = sum(sim.combat._sees(battle, spotter, hider, 1.0) for _ in range(400))
    assert seen_securing > seen_defending


# --- Home ground -----------------------------------------------------------------------------------

def test_units_fighting_at_home_shoot_better_and_hold_their_nerve(sim, monkeypatch):
    random.seed(3)
    battle, a, b = hour_setup(sim, monkeypatch, (DEFEND, DEFEND))
    assert a.home == battle.province_id
    b.home = -1
    assert sim.combat.at_home(battle, a) and not sim.combat.at_home(battle, b)
    sim.combat._apply(battle, {a.id: 50.0, b.id: 50.0}, set())
    assert a.morale > b.morale
    sim.combat._resolve_hour(battle, close=True)
    fire = {e[3].split(":")[0]: e[3] for e in battle.log if e[2] == "Fire" and "DD" in e[3]}
    assert "home ground" in fire[a.name] and "home ground" not in fire[b.name]


# --- Wiped out ------------------------------------------------------------------------------------

def test_a_unit_with_no_soldiers_left_is_struck_off_and_its_commander_dies(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here, soldiers=100)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    army_people = [p for p in sim.people_manager.people_list[1:]
                   if p is not None and p.alive and p.type == 1 and p.Personality != 0]
    leader, officer = army_people[0], army_people[1]
    a.set_unit_leader(leader.id)
    leader.Unit = a.id
    a.officers.append(officer.id)
    officer.Unit = a.id
    sim.combat._apply(battle, {a.id: 500.0}, set())
    assert sim._find_unit_by_id(a.id) is None
    assert not leader.alive
    assert officer.alive and officer.Unit != a.id
    assert sim.combat.war_stats[battle.war_id]["destroyed"]["URU"] == 1


def test_the_player_survives_the_loss_of_their_unit(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here, soldiers=100)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    player = sim.people_manager.get_person(1)
    a.set_unit_leader(player.id)
    player.Unit = a.id
    sim.combat._apply(battle, {a.id: 500.0}, set())
    assert sim._find_unit_by_id(a.id) is None
    assert player.alive


# --- War statistics ------------------------------------------------------------------------------

def test_war_statistics_add_up(sim):
    from warWindow import WarWindow
    at_war(sim)
    war = sim.wars[-1]
    here, _ = empty_pair(sim)
    sim.game_map.get_province_object_by_id(here).controller = "URU"
    a = raise_unit(sim, "URU", here, soldiers=3000)
    b = raise_unit(sim, "ARG", here, soldiers=300)
    a.status = ATTACK
    for _ in range(120):
        tick(sim, 1)
        if here not in sim.combat.battles:
            break
    battles = sim.combat.battles_of_war(war.id)
    assert battles and all(bt.war_id == war.id for bt in battles)
    window = SimpleNamespace(simulation=lambda: sim)
    ours = WarWindow.side_stats(window, war, ["URU"], ["ARG"])
    theirs = WarWindow.side_stats(window, war, ["ARG"], ["URU"])
    assert ours["killed"] == sum(bt.killed["a" if bt.tags["a"] == "URU" else "b"] for bt in battles)
    assert sum(sum(bt.killed.values()) for bt in battles) > 0          # someone fell (who: the dice)
    assert theirs["killed"] + theirs["captured"] == sum(
        bt.side_losses["a" if bt.tags["a"] == "ARG" else "b"] for bt in battles)
    assert ours["won"] == 1 and theirs["won"] == 0
    assert ours["soldiers"] >= a.soldiers


def test_a_battle_broken_off_has_no_winner(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    a = raise_unit(sim, "URU", here)
    b = raise_unit(sim, "ARG", here)
    battle = open_battle(sim, a, b)
    a.location = -5                           # marched off on its own
    sim.combat._fight_hour(battle)
    assert not battle.active and battle.winner is None


# --- Trains ------------------------------------------------------------------------

def test_a_train_left_in_enemy_hands_is_captured_with_its_cargo(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    train = sim.trains["1"]
    train.location, train.suply, train.ammo = here, 900, 400
    quiet(sim.train_pathing, "1", 1)
    sim.game_map.set_province_controller(here, "ARG")
    sim.combat.capture_trains()
    assert train.nation == "ARG" and train.suply == 900 and train.ammo == 400
    assert sim._find_train_movement_index("1") is None
    uru = sim._get_logistics_manager("URU")
    arg = sim._get_logistics_manager("ARG")
    assert "1" not in uru.trains and "1" in arg.trains
    war = sim.combat._war_for("ARG", "URU")
    assert sim.combat.war_stats[war]["trains"]["ARG"] == 1


def test_a_guarded_train_is_not_captured(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    raise_unit(sim, "URU", here)
    train = sim.trains["1"]
    train.location = here
    sim.game_map.set_province_controller(here, "ARG")
    sim.combat.capture_trains()
    assert train.nation == "URU"


def test_trains_at_peace_are_left_alone(sim):
    here, _ = empty_pair(sim)
    train = sim.trains["1"]
    train.location = here
    sim.game_map.set_province_controller(here, "ARG")
    sim.combat.capture_trains()
    assert train.nation == "URU"


def test_capturing_a_train_cancels_its_orders(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    uru = sim._get_logistics_manager("URU")
    uru.manual_train_assignments.append({"assignment_id": "x", "train_id": "1", "status": "to_source",
                                         "created_by": "player"})
    train = sim.trains["1"]
    train.location = here
    sim.game_map.set_province_controller(here, "ARG")
    sim.combat.capture_trains()
    assert uru.manual_train_assignments[-1]["status"] == "cancelled"
    assert uru.manual_train_assignments[-1]["reason"] == "captured"


# --- Hunger and bombardment -----------------------------------------------------------

def test_hungry_units_count_for_less_and_shoot_worse(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here, soldiers=1000)
    fed = sim.combat._strength([unit])
    unit.out_of_supply = True
    assert sim.combat.hungry(unit)
    assert sim.combat._strength([unit]) == fed * combat.HUNGRY_STRENGTH


def test_a_starving_unit_that_breaks_may_surrender(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    unit = raise_unit(sim, "URU", here, soldiers=500)
    enemy = raise_unit(sim, "ARG", here, soldiers=3000)
    battle = open_battle(sim, unit, enemy)
    unit.out_of_supply = True
    gave_up = []
    monkeypatch.setattr(sim.combat, "surrender", lambda b, u, why: gave_up.append((u.id, why)))
    monkeypatch.setattr(combat.random, "random", lambda: 0.0)
    sim.combat._withdraw(battle, unit, "breaks")
    assert gave_up == [(unit.id, "starving and broken")]


def test_guns_bombard_a_neighbouring_province(sim, monkeypatch):
    at_war(sim)
    here, there = empty_pair(sim)
    guns = raise_unit(sim, "URU", here, soldiers=200)
    guns.equipment = {2: 6}                  # Canet 75mm
    guns.ammo = 5000
    target = raise_unit(sim, "ARG", there, soldiers=1000)
    guns.units_spoted.append(target.id)
    guns.spotting_quality.append(100)
    ok, _ = quiet(sim.combat.order_bombard, guns.id, there)
    assert ok and guns.status == combat.BOMBARD
    far = next(p.province_id for p in sim.game_map.provinceObjects
               if not p.iswater and p.province_id not in sim.combat._land_neighbours(here) and p.province_id != here)
    assert not sim.combat.can_bombard(guns, far)[0]
    sim.current_hour = 12
    random.seed(3)
    for _ in range(8):
        quiet(sim.combat.bombard_hour)
    assert guns.ammo < 5000
    assert target.losses > 0 and target.soldiers > 0


def test_a_unit_holding_off_too_long_calls_the_attack_off(sim, monkeypatch):
    at_war(sim)
    here, there = empty_pair(sim)
    raise_unit(sim, "URU", here, soldiers=5000)
    marcher = raise_unit(sim, "ARG", there, soldiers=300)
    marcher.leader_id = 1
    monkeypatch.setattr(sim.combat, "_commander",
                        lambda unit: commander(2) if unit.id == marcher.id else None)
    quiet(sim.pathing, marcher.id, here)
    tick(sim, 2)
    assert marcher.status == GUERRILLA
    tick(sim, combat.HOLD_OFF_HOURS + combat.REDECIDE_HOURS + 1)
    assert sim._find_movement_index(marcher.id) is None
    assert marcher.id not in sim.combat.holding_off and not sim.combat.in_battle(marcher.id)
