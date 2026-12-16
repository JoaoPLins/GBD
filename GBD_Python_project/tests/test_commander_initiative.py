"""Commanders' own doings (commanderSchemes, commanderInitiative, commanderGraft): rivals, feigned
illness, demobilization, the AI's orders, war parties, glory hunting, fraternizing, political
generals, hoarding, selling army goods, leaking positions, inflated reports and requisitioning."""
import contextlib
import io

from combat import Battle
from test_simulation_logistics import sim  # noqa: F401  (fixture)

SARAVISTAS = 4


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def lead(sim, unit_id, person=None):
    """Give the unit an NPC commander (its own, or a grown-up from its province)."""
    unit = sim._find_unit_by_id(unit_id)
    if person is None:
        person = sim.people_manager.get_person(unit.leader_id)
    if person is None or person.Personality == 0:
        person = next(p for p in sim.people_manager.get_people_in_province(unit.location)
                      if p.get_age() > 25 and p.Personality != 0 and not getattr(p, "Unit", 0))
    quiet(unit.set_unit_leader, person.id)
    person.Unit = unit.id
    return unit, person


def blanco(sim, person):
    person.faction, person.party = SARAVISTAS, sim.politics.faction(SARAVISTAS).party


def civil_war(sim):
    return quiet(sim.start_civil_war, "URU", 2)


def every_day(sim, fn, days, *args):
    found = []
    for _ in range(days):
        sim.tick_count += 24
        found += quiet(fn, *args) or []
    return found


def every_month(sim, fn, months=36):
    found = []
    for n in range(months):
        sim.current_year, sim.current_month = 1904 + n // 12, 1 + n % 12
        sim.tick_count += 24 * 30
        found += quiet(fn) or []
    return found


def fake_battle(sim, province_id, winner_unit, loser_unit, winner_side="a"):
    battle = Battle(99, province_id, winner_unit.nation, loser_unit.nation)
    battle.sides = {"a": [winner_unit.id], "b": [loser_unit.id]}
    battle.side_losses = {"a": 50, "b": 200}
    battle.winner = winner_side
    battle.name = "Battle of Testing"
    return battle


def enemy_unit(sim, location):
    """A unit of a nation at war with Uruguay, standing at location."""
    war = civil_war(sim)
    rebels = war.side_b[0]
    unit = next(u for u in sim._all_units() if u.nation == rebels and u.type in (1, 2, 6))
    old = sim.game_map.get_province_object_by_id(unit.location)
    if unit.id in old.units_in_here:
        old.units_in_here.remove(unit.id)
    unit.location = location
    sim.game_map.get_province_object_by_id(location).units_in_here.append(unit.id)
    return war, unit


# --- 12. Rivals ----------------------------------------------------------------------------------

def test_a_commander_is_in_no_hurry_to_help_a_rival(sim):
    unit, person = lead(sim, "unit5")
    helper, rival = lead(sim, "unit6")
    war, enemy = enemy_unit(sim, 3)
    battle = Battle(7, 3, "URU", enemy.nation)
    battle.sides = {"a": [helper.id], "b": [enemy.id]}
    sim.combat.battles[3] = battle
    sim.politics.add_opinion_modifier(person, rival.id, "Old feud", -80, months=12)
    trust, parts = sim.order_trust(unit, 3)
    assert any(name.startswith("No love lost") for name, _ in parts)
    assert sim._rival_in_fight(person, unit, 3).id == rival.id


# --- 16. Feigned illness -------------------------------------------------------------------------

def test_an_unwanted_posting_brings_on_an_illness_or_a_request_to_be_excused(sim):
    player = sim.people_manager.get_player()
    unit = sim._find_unit_by_id("unit9")                    # 3rd Cavalry, far up the Uruguay
    answers = set()
    for person in [p for p in sim.people_manager.people_list[1:]
                   if p is not None and p.alive and p.Personality in (2, 3, 4) and p.get_age() > 25][:200]:
        if sim._hops_between(unit.location, person.home, 5) not in (None, 5):
            continue
        sim.politics.add_opinion_modifier(person, player.id, "Dislike", -60, months=12)
        answer, days, why = sim.posting_reluctance(person, unit, player)
        answers.add(answer)
        if answer == "sick":
            assert 3 <= days <= 10 and why == "far from home"
            note = sim.report_sick(person, unit, days, why)
            assert "reports sick" in note
            quiet(unit.set_unit_leader, person.id)
            outcome, text = quiet(sim.order_unit_move, unit.id, 1)
            assert outcome == "stalled" and "hasn't taken up" in text
        if {"sick", "excused"} <= answers:
            break
    assert {"sick", "excused"} <= answers


# --- 23. Demobilization --------------------------------------------------------------------------

def test_an_army_man_keeps_their_men_in_the_field_for_a_while(sim):
    unit, person = lead(sim, "unit7")
    person.Personality, person.loyalty = 1, 10
    sim.politics.add_opinion_modifier(person, sim.people_manager.get_player().id, "Dislike", -60, months=12)
    reason = ""
    for _ in range(30):
        reason = sim.demobilization_balk(unit)
        if reason:
            break
        sim.tick_count += 1
    assert reason
    person.loyalty = 100
    sim.politics.add_opinion_modifier(person, sim.people_manager.get_player().id, "Dislike", 100, months=12)
    assert all(not sim.demobilization_balk(unit) for _ in range(5))     # trusting: stands down
    quiet(sim.hold_demobilization, unit, 2, reason)
    order = sim.stalled_orders[unit.id]
    assert order["kind"] == "demobilize" and order["due"] - sim.tick_count >= 7 * 24
    sim.tick_count = order["due"]
    quiet(sim.hourly_orders)
    assert unit.id not in sim.stalled_orders
    assert sim.demobilizing.get(unit.id) == 2 or unit.status == 2


# --- 24. The AI's orders -------------------------------------------------------------------------

def test_the_war_ai_s_orders_go_through_the_commander_too(sim):
    unit, person = lead(sim, "unit129")                     # Argentina's army
    assert unit.nation == "ARG"
    chief = sim._ai_chief("ARG")
    assert chief is not None and chief.id != person.id
    person.loyalty = 90
    assert sim.ai_order_heeded(unit, unit.location)
    person.loyalty = 0
    sim.politics.add_opinion_modifier(person, chief.id, "Hatred", -100, months=12)
    days = [sim.__setattr__("tick_count", sim.tick_count + 24) or sim.ai_order_heeded(unit, 93) for _ in range(20)]
    assert not all(days)


# --- 20. War parties -----------------------------------------------------------------------------

def test_an_aggressive_governing_officer_beside_claimed_land_provokes_the_neighbour(sim):
    diplomacy = sim.diplomacy
    claimed = diplomacy.claims_by("URU")
    assert claimed                                           # Rincon de Artigas, from Brazil
    target = sim.game_map.get_province_by_id(claimed[0])
    beside = next(p for p in target.get("nearby_provinces", [])
                  if sim._get_root_nation_tag(sim.game_map.get_province_object_by_id(p).controller) == "URU")
    unit, person = lead(sim, "unit10")
    old = sim.game_map.get_province_object_by_id(unit.location)
    old.units_in_here.remove(unit.id)
    unit.location = beside
    sim.game_map.get_province_object_by_id(beside).units_in_here.append(unit.id)
    _, ruling = diplomacy._government_party("URU")
    person.party, person.Personality = ruling, 1
    owner, across = sim._claims_target(person, unit)
    assert owner == "BRA" and across is not None
    before = diplomacy.relation("BRA", "URU")
    incidents = every_month(sim, sim.monthly_provocations)
    assert incidents and all(i["kind"] == "claims" for i in incidents)
    assert diplomacy.relation("BRA", "URU") < before
    assert not any(w.active and "URU" in w.side_a and "BRA" in w.side_b for w in sim.wars)   # Brazil is a major


# --- 11. Glory hunting ---------------------------------------------------------------------------

def test_an_ambitious_aggressive_commander_attacks_a_weak_enemy_without_orders(sim):
    unit, person = lead(sim, "unit7")                         # 1st Cavalry Regiment, 500 men
    person.Personality = 1
    while sim.ambition(person) < 60:
        person = next(p for p in sim.people_manager.people_list[1:]
                      if p is not None and p.alive and p.id > person.id and p.Personality != 0 and p.get_age() > 25)
        lead(sim, "unit7", person)
        person.Personality = 1
    unit.status = 1
    target = sorted(sim.game_map.get_province_by_id(unit.location)["nearby_provinces"])[0]
    war, enemy = enemy_unit(sim, target)
    enemy.soldiers = 100
    for _ in range(200):
        sim.tick_count += 24
        if unit.id in quiet(sim.glory_hunting):
            break
    assert unit.id in sim.glory_attacks
    assert sim.glory_attacks[unit.id]["target"] == target
    assert any("chasing glory" in m for m in sim.player_messages)
    influence = person.influence
    quiet(sim.after_battle, fake_battle(sim, target, unit, enemy))
    assert person.influence == min(100, influence + 5) and unit.id not in sim.glory_attacks


# --- 18. Political generals ----------------------------------------------------------------------

def test_a_political_general_campaigns_on_victories_and_asks_for_the_war_ministry(sim):
    unit, person = lead(sim, "unit7")
    person.influence = 80
    person.faction, person.party = 1, sim.politics.faction(1).party            # a Batllista
    enemy = next(u for u in sim._all_units() if u.nation == "BRA")
    for n in range(3):
        battle = fake_battle(sim, unit.location, unit, enemy)
        battle.id = 100 + n
        quiet(sim.after_battle, battle)
    assert person.victories == 3
    state = sim.politics.nation_politics("URU")
    assert state.campaign_boost.get(person.party, 0) > 0
    assert any("asks the president for the War ministry" in m or "win the Batllistas the War ministry" in m
               for _, _, m in sim.politics.log)


# --- 21. Fraternizing ----------------------------------------------------------------------------

def test_commanders_who_lean_to_the_rising_keep_local_truces_and_may_go_over(sim):
    war = civil_war(sim)
    rebels = war.side_b[0]
    rebel = next(u for u in sim._all_units() if u.nation == rebels and u.type in (1, 2, 6))
    loyal = [u for u in sim._all_units() if u.nation == "URU" and u.type in (1, 2, 3, 6) and u.leader_id
             and sim.people_manager.get_person(u.leader_id).Personality != 0]
    unit = loyal[0]
    person = sim.people_manager.get_person(unit.leader_id)
    person.party = war.party_id
    old = sim.game_map.get_province_object_by_id(unit.location)
    old.units_in_here.remove(unit.id)
    unit.location = rebel.location
    sim.game_map.get_province_object_by_id(rebel.location).units_in_here.append(unit.id)
    quiet(sim.fraternizing)
    assert unit.id in sim.truces and sim.truces[unit.id]["rebels"] == rebels
    assert ("Local truce with the rebels", -20) in sim.truce_penalty(person, unit, rebel.location)
    sim.diplomacy.war_score = lambda w, side: (50, [])        # the rebels are winning
    gone = every_month(sim, sim.truce_defections, 24)
    assert unit.id in gone and unit.nation == rebels


# --- 13. Hoarding --------------------------------------------------------------------------------

def test_a_hoarder_asks_for_supply_sooner_and_for_more(sim):
    unit, person = lead(sim, "unit5")
    person.Personality = 3
    assert not sim.hoards(unit)
    person.Personality = 2
    assert sim.hoards(unit)


# --- 14. Selling army goods ----------------------------------------------------------------------

def test_an_opportunist_sells_army_stores_and_may_be_arrested(sim):
    unit, person = lead(sim, "unit5")                         # Montevideo
    person.Personality, person.loyalty = 4, 10
    province = sim.game_map.get_province_object_by_id(unit.location)
    store = province.equipment_storage_building()
    rifle = sim._rifle_ids()[0]
    store.equipment[rifle] = store.equipment.get(rifle, 0) + 2000
    province.suply = 5000
    sim.holds_war_ministry = lambda: False                   # the government deals with it
    wealth = person.wealth
    sold = every_month(sim, sim.sell_army_goods, 60)
    assert sold
    assert sold[0]["rifles"] > 0 and person.wealth > wealth
    assert any(s["traced"] == "arrested" for s in sold) or len(sold) < 4


# --- 15. Leaking positions -----------------------------------------------------------------------

def test_a_commander_of_the_enemy_s_party_shows_the_enemy_where_we_are(sim):
    war = civil_war(sim)
    rebels = war.side_b[0]
    rebel = next(u for u in sim._all_units() if u.nation == rebels and u.type in (1, 2, 6))
    unit, person = lead(sim, next(u.id for u in sim._all_units() if u.nation == "URU" and u.type == 1))
    person.party = war.party_id
    beside = sorted(sim.game_map.get_province_by_id(rebel.location)["nearby_provinces"])[0]
    old = sim.game_map.get_province_object_by_id(unit.location)
    old.units_in_here.remove(unit.id)
    unit.location = beside
    sim.game_map.get_province_object_by_id(beside).units_in_here.append(unit.id)
    quiet(sim.find_leakers)
    assert sim.leakers.get(unit.id) == rebels
    quiet(sim.hourly_leaks)
    assert unit.id in rebel.units_spoted


# --- 17. Inflated reports ------------------------------------------------------------------------

def test_an_opportunist_inflates_the_report_until_the_truth_comes_out(sim):
    war, enemy = enemy_unit(sim, 3)
    unit, person = lead(sim, "unit5")
    person.Personality = 4
    battle = fake_battle(sim, 3, unit, enemy)
    battle.war_id = war.id
    inflated = sim.battle_report_inflation(battle)
    assert inflated == {"a": (0.6, 1.5)}
    report = sim.inflated_reports[-1]
    assert report["reported"] == 300 and report["real"] == 200
    sim.combat.war_stats[war.id]["killed"]["URU"] = 50
    sim.combat.war_stats[war.id]["killed"][enemy.nation] = 200
    real, _ = sim.diplomacy.war_score(war, war.side_a)
    shown, parts = sim.reported_war_score(war, war.side_a)
    assert shown >= real
    sim.tick_count = report["until"]
    quiet(sim.reports_come_out)
    assert not sim.inflated_reports
    assert any("The truth about" in m for m in sim.player_messages)


# --- 22. Requisitioning for themselves -----------------------------------------------------------

def test_a_commander_at_home_takes_food_from_rivals_estancias(sim):
    unit, person = lead(sim, "unit7")
    person.Personality, person.loyalty = 4, 20
    person.home = unit.location
    province = sim.game_map.get_province_object_by_id(unit.location)
    estancias = [b for b in province.buildings if b.building_type == 4]
    assert estancias
    owners = [sim.people_manager.get_person(b.owner_id) for b in estancias]
    for owner in owners:
        if owner is not None and owner.id != person.id:
            sim.politics.add_opinion_modifier(person, owner.id, "Rival", -80, months=12)
    province.food = 5000
    supply = unit.suply
    taken = every_month(sim, sim.requisition_for_themselves, 60)
    assert taken and unit.suply > supply
    victim = sim.people_manager.get_person(taken[0]["victims"][0])
    assert any(r[0] == "Requisitioned my goods" for r in victim.opinion_modifiers.get(person.id, []))


def test_the_schemes_console_command_lists_what_commanders_are_up_to(sim):
    from debugConsole import DebugConsole

    class FakeGame:
        simulation = sim

    console = DebugConsole(FakeGame())
    unit, person = lead(sim, "unit5")
    sim._schemes_state()
    sim.stalled_orders[unit.id] = {"destination": 3, "due": sim.tick_count + 5, "reason": "finds the roads too muddy",
                                   "commander": person.id}
    console.cmd_schemes([])
    text = "\n".join(line for line, _ in console.lines)
    assert "finds the roads too muddy" in text and "Hoarders" in text
