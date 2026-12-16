"""Who commands the navy (navyCommand.py): naval skill, the Marina faction, the player's control,
appointments, the AI running an uncontrolled navy, and ships going over in a rising."""
import contextlib
import io

import navy
import navyCommand as command
import people as people_module
from test_navy import command_navy
from test_naval_combat import war
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def player(sim):
    return sim.people_manager.get_player()


def test_everyone_has_a_naval_skill_of_their_own(sim):
    everyone = [p for p in sim.people_manager.people_list[1:] if p is not None]
    assert all(0 <= p.skill_navy <= 100 for p in everyone)
    assert len({p.skill_navy for p in everyone}) > 20
    someone = everyone[10]
    assert people_module.naval_skill(someone) == someone.skill_navy          # its own seed: the same each time
    del someone.skill_navy
    someone.after_load(None)                                                  # an older save gets one
    assert someone.skill_navy == people_module.naval_skill(someone)


def test_the_navy_skill_aims_the_guns_and_picks_the_admirals(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    captain = sim.people_manager.get_person(ship.captain_id)
    captain.skill_navy, captain.skill_army = 0, 100
    low = nv.ship_aim(ship)
    captain.skill_navy, captain.skill_army = 100, 0
    assert nv.ship_aim(ship) > low


def test_the_marina_is_a_small_colorado_faction_of_naval_officers(sim):
    politics = sim.politics
    marina = sim.navy.navy_faction("URU")
    assert marina is not None and marina.navy and marina.party == 1
    chief = sim.navy.navy_chief("URU")
    assert chief.faction == marina.id and marina.leader_id == chief.id
    members = [p for p in sim.people_manager.people_list[1:] if p is not None and p.faction == marina.id]
    assert members and all(p.job == navy.NAVY_JOB for p in members)            # nobody else joins it
    assert politics.faction_share(marina.id) < politics.faction_share(2)       # smaller than the army's
    assert all(politics.pick_faction(p, 1, aligned=True) != marina.id for p in members * 5)


def test_the_player_commands_the_navy_only_through_its_chief(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    assert not nv.player_controls_navy() and not nv.player_commands(ship)    # the Marina leads it
    ok, text = nv.navy_control_text()
    assert not ok and "Marina" in text
    command_navy(sim)
    assert nv.player_commands(ship) and nv.navy_control_text()[0]
    assert not nv.player_commands(nv.ships["S10"])                           # never Argentina's


def test_an_uncontrolled_navy_runs_itself_but_fights_our_war(sim, monkeypatch):
    nv = sim.navy
    nv.ai_form_cargo()
    assert nv.ships["S5"].tf_id                                              # our Rio Negro works for the planner
    monkeypatch.setattr(sim, "at_war", lambda a, b: {nv._root(a), nv._root(b)} == {"ARG", "URU"})
    nv.ai_form_surface()
    ours = [t for t in nv.task_forces.values() if t.nation == "URU" and t.mission == "surface"]
    assert ours                                                              # the gunboats go to sea on their own
    ok, why = nv.order_intent(1, None)
    assert not ok


def test_appointing_outside_our_navy_costs_dear_and_angers_the_marina(sim):
    nv = sim.navy
    me = player(sim)
    me.action_points, me.influence_points = 5, 100
    ship = nv.ships["S1"]
    other = next(s for s in nv.ships_of("URU") if s.id != ship.id and s.captain_id)
    newcomer = sim.people_manager.get_person(other.captain_id)
    newcomer.navy_rank = navy.captain_rank(ship.crew)
    old = sim.people_manager.get_person(ship.captain_id)
    ok, text = nv.appoint_captain(ship.id, newcomer.id, by=me)
    assert ok, text
    assert ship.captain_id == newcomer.id and other.captain_id == old.id       # they swap ships
    assert newcomer.Unit == f"ship:{ship.id}" and old.Unit == f"ship:{other.id}"
    assert me.influence_points == 100 - command.OUTSIDE_IP and me.action_points == 4
    marina = nv.navy_faction("URU")
    angry = [p for p in sim.people_manager.people_list[1:] if p is not None and p.faction == marina.id]
    assert all(any(m[0] == command.MEDDLE_REASON for m in p.opinion_modifiers.get(me.id, [])) for p in angry)
    ok, why = nv.appoint_captain(ship.id, old.id, by=me)                     # no more influence for another
    assert not ok and "influence" in why


def test_with_the_navy_ours_appointments_are_cheap(sim):
    nv = sim.navy
    command_navy(sim)
    me = player(sim)
    me.action_points, me.influence_points = 5, 10
    ship, other = nv.ships["S1"], nv.ships["S2"]
    newcomer = sim.people_manager.get_person(other.captain_id)
    newcomer.navy_rank = 3
    ok, text = nv.appoint_captain(ship.id, newcomer.id, by=me)
    assert ok, text
    assert me.influence_points == 10 and me.action_points == 4
    assert not any(m[0] == command.MEDDLE_REASON for p in sim.people_manager.people_list[1:]
                   if p is not None for m in p.opinion_modifiers.get(me.id, []))
    new, cost, can, _ = nv.naval_promotion(newcomer, me)
    assert new == 4 and cost == command.PROMOTE_IP_PER_RANK * 5 and not can  # 25 IP: too dear for 10


def test_merchant_ships_get_no_naval_captain_until_requisitioned(sim):
    nv = sim.navy
    command_navy(sim)
    me = player(sim)
    me.action_points, me.influence_points = 5, 500
    merchant = next(s for s in nv.ships.values() if s.nation == "URU" and s.civilian)
    officer = sim.people_manager.get_person(nv.ships["S2"].captain_id)
    officer.navy_rank = 5
    assert nv.captain_candidates(merchant) == []
    ok, _ = nv.appoint_captain(merchant.id, officer.id, by=me)
    assert not ok and merchant.captain_id != officer.id
    merchant.civilian = False                          # as requisition() leaves it
    assert officer in nv.captain_candidates(merchant)


def test_putting_our_own_admiral_at_the_head_gives_us_the_navy(sim):
    nv = sim.navy
    me = player(sim)
    me.action_points, me.influence_points = 5, 500
    hq = nv.chief_hq("URU")
    officer = sim.people_manager.get_person(hq.staff[0])
    officer.faction = me.faction
    officer.navy_rank = command.CHIEF_RANK - 1
    new, cost, ok, _ = nv.naval_promotion(officer, me)
    assert ok and cost == command.PROMOTE_IP_PER_RANK * 5 * command.OUTSIDE_PROMOTE_FACTOR
    assert nv.promote_naval(officer.id, by=me)[0] and officer.navy_rank == command.CHIEF_RANK
    chief = nv.navy_chief("URU")
    ok, text = nv.appoint_admiral(hq.id, officer.id, by=me)
    assert ok, text
    assert nv.navy_chief("URU") is officer and nv.player_controls_navy()
    assert chief.Unit == f"nhq:{hq.id}" and chief.id in hq.staff              # the old chief takes their staff post


def test_ships_stay_loyal_behind_a_loyal_chief_but_rebel_captains_mutiny(sim, monkeypatch):
    nv = sim.navy
    chief = nv.navy_chief("URU")
    chief.loyalty = 80
    rebels_at_heart = {nv.ships["S2"].captain_id}
    monkeypatch.setattr(sim.politics, "joins_rising", lambda person, leader, head: person.id in rebels_at_heart)
    men = nv.ships["S2"].current_crew
    war(sim)
    assert all(s.nation == "URU" for s in nv.ships.values() if s.id in {"S1", "S2", "S3", "S4", "S5"})
    rebels = sim.politics.nation_politics("URU").civil_war.side_b[0]
    mutineers = [u for u in sim._all_units() if u.nation == rebels and u.name.endswith("Mutineers")]
    assert len(mutineers) == 1 and mutineers[0].soldiers == men
    assert mutineers[0].leader_id in rebels_at_heart
    s2 = nv.ships["S2"]
    assert s2.current_crew == 0 and s2.landed_unit is None and s2.captain_id not in rebels_at_heart
    assert nv.ships["S1"].current_crew > 0
    # The admiral puts a loyal officer in command, and the ship signs on a new crew in port.
    new = sim.people_manager.get_person(s2.captain_id)
    assert new is not None and new.Unit == "ship:S2" and new.id not in s2.officers
    assert s2.recruiting and not s2.can_sail()
    days = 0
    while s2.recruiting and days < 60:
        nv._daily_ships()
        days += 1
    assert s2.current_crew == s2.crew and not s2.recruiting
    assert 1 / navy.CREW_BACK_PER_DAY < days <= s2.crew              # slower than making a crew up


def test_without_an_admiral_nobody_replaces_a_mutineer(sim, monkeypatch):
    nv = sim.navy
    hq = nv.chief_hq("URU")
    nv.ships["S2"].hq_id = hq.id
    rebels_at_heart = {nv.ships["S2"].captain_id, hq.admiral_id}
    monkeypatch.setattr(sim.politics, "joins_rising", lambda person, leader, head: person.id in rebels_at_heart)
    nv.navy_chief("URU").loyalty = 80
    war(sim)
    s2 = nv.ships["S2"]
    assert s2.recruiting and not s2.captain_id               # the first officer takes over in time


def test_a_disloyal_chief_takes_the_ships_whose_captains_rise(sim, monkeypatch):
    nv = sim.navy
    chief = nv.navy_chief("URU")
    chief.loyalty = 10
    rising = {chief.id, nv.ships["S1"].captain_id, nv.ships["S2"].captain_id}
    monkeypatch.setattr(sim.politics, "joins_rising", lambda person, leader, head: person.id in rising)
    war(sim)
    rebels = sim.politics.nation_politics("URU").civil_war.side_b[0]
    assert nv.ships["S1"].nation == rebels and nv.ships["S2"].nation == rebels
    assert nv.ships["S3"].nation == "URU"
    tf = nv.tf_of(nv.ships["S1"])
    assert tf is not None and tf.nation == rebels and tf.route                 # they slip out to sea
    assert nv.chief_hq("URU").admiral_id != chief.id


def test_the_ai_shells_rebels_on_the_shore_when_they_have_no_ships(sim, monkeypatch):
    nv = sim.navy
    war(sim)
    rebels = sim.politics.nation_politics("URU").civil_war.side_b[0]
    target = next(p for p in sim.game_map.provinceObjects
                  if not p.iswater and any(nv.is_water(w) for w in nv._neighbours(p.province_id))
                  and nv.path(nv.ships["S1"], nv.bombard_spot(_probe(nv, ["S1"]), p.province_id) or -1) is not None
                  and p.province_id != nv.ships["S1"].location)
    sim.game_map.set_province_controller(target.province_id, rebels)
    unit = next(u for u in sim._all_units() if u.nation == rebels)
    monkeypatch.setattr(sim, "get_unit_by_location",
                        lambda pid: [unit] if pid == target.province_id else [])
    unit.soldiers = max(unit.soldiers, command.AI_BOMBARD_MEN * 3)
    quiet(nv.ai_bombard)
    shelling = [t for t in nv.task_forces.values() if t.mission == "bombard" and t.nation == "URU"]
    assert shelling and shelling[0].bombard_target == target.province_id


def _probe(nv, ids):
    ships = [nv.ships[i] for i in ids]
    return command._Probe(ships[0].nation, ships[0].location, max(s.draft for s in ships), ships)


# --- The naval academy and commissions ---------------------------------------------------------

def test_the_naval_academy_takes_young_men_of_the_ports_and_commissions_them_at_18(sim):
    nv = sim.navy
    youths = [p for p in sim.people_manager.people_list[1:]
              if p is not None and p.type == 1 and command.CADET_AGE <= p.age < command.ADULT_AGE
              and nv.is_port(p.home) and nv._root(p.nation) in nv._navy_roots()]
    cadets = [p for p in youths if nv.is_naval_cadet(p)]
    assert cadets and len(cadets) < len(youths)
    cadet = cadets[0]
    assert cadet.title == command.CADET_TITLE and cadet.rank is None
    assert nv.person_post(cadet) == "Naval academy"
    groups = dict(nv.naval_officers(cadet.nation))
    assert cadet in groups[None] and list(dict(nv.naval_officers(cadet.nation)))[-1] is None   # cadets listed last
    assert not nv.naval_promotion(cadet, None)[2]
    assert all(cadet not in nv.captain_candidates(s) for s in nv.ships.values())
    cadet.age = command.ADULT_AGE
    sim._monthly_ranks()                                   # the army's academy leaves them be
    assert cadet.rank is None
    nv.academy_tick()
    assert cadet.navy_rank == 0 and cadet.title == "Lieutenant" and cadet.Unit == ""
    assert nv._recruit(cadet.nation, [1]) is cadet          # first in line for a post


def test_a_newborn_has_a_naval_skill(sim):
    child = quiet(sim.people_manager.born_new_person_, 1, "URU", 1)
    assert child.skill_navy == people_module.naval_skill(child) and 0 <= child.skill_navy <= 100


def test_naval_cadets_learn_seamanship_and_politics_every_month(sim):
    nv = sim.navy
    cadet = next(p for p in sim.people_manager.people_list[1:] if p is not None and nv.is_naval_cadet(p))
    cadet.age = command.CADET_AGE
    cadet.skill_navy, cadet.skill_politics = 20, 20
    civilian = next(p for p in sim.people_manager.people_list[1:]
                    if p is not None and p.type == 1 and not p.job and p.age >= 18)
    before = civilian.skill_navy
    months = 24
    for month in range(months):
        sim.current_month = month % 12 + 1
        sim.current_year = 1904 + month // 12
        nv.academy_tick()
    low, high = command.CADET_NAVY_GAIN
    assert 20 + low * months < cadet.skill_navy < 20 + high * months        # every month, more on some
    assert 20 < cadet.skill_politics < 20 + months
    assert civilian.skill_navy == before                                     # only the academy teaches it
    cadet.skill_navy = 100
    nv.academy_tick()
    assert cadet.skill_navy == 100


def test_a_civilian_can_buy_a_naval_commission(sim):
    nv = sim.navy
    me = player(sim)
    me.influence_points = 200
    civilian = nv.commission_candidates("URU")[0]
    cost = nv.commission_cost(me)
    assert cost == command.NAVY_COMMISSION_IP * command.OUTSIDE_PROMOTE_FACTOR       # the navy isn't ours
    ok, text = nv.commission_naval(civilian.id, by=me)
    assert ok, text
    assert civilian.job == navy.NAVY_JOB and civilian.navy_rank == 0 and me.influence_points == 200 - cost
    officer = sim.people_manager.get_person(nv.ships["S1"].captain_id)
    assert any(m[0] == "Bought a commission" for m in officer.opinion_modifiers.get(civilian.id, []))
    assert civilian not in nv.commission_candidates("URU")


# --- Naval brigades ------------------------------------------------------------------------------

def arm(sim, province_id, rifles=500):
    sim.navy._province_object(province_id).add_equipment(3, rifles)       # Remington rifles


def test_a_crew_lands_as_a_brigade_only_with_rifles_in_the_port(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    ok, why = nv.can_land(ship)
    assert not ok and "rifles" in why
    arm(sim, ship.location, ship.current_crew - 1)
    assert not nv.can_land(ship)[0]
    arm(sim, ship.location, 100)
    men = ship.current_crew
    ok, text, unit = nv.land_crew(ship.id)
    assert ok, text
    captain = sim.people_manager.get_person(ship.captain_id)
    assert unit.soldiers == men and ship.current_crew == 0 and not ship.can_sail()
    assert unit.leader_id == captain.id and captain.Unit == unit.id and unit.naval_ship == ship.id
    assert sum(unit.equipment.values()) == men
    assert nv.person_post(captain).startswith("Leads the")
    nv.fill_posts()
    assert ship.captain_id == captain.id                    # still their ship's captain
    assert not nv.mission_check("surface", [ship])[0]       # no task force without its crew


def test_a_naval_brigade_answers_to_whoever_commands_the_navy(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    arm(sim, ship.location)
    _, _, unit = nv.land_crew(ship.id)
    assert not sim.player_commands(unit)                    # the Marina's: the war AI moves it
    command_navy(sim)
    assert sim.player_commands(unit)
    army_unit = next(u for u in sim._all_units() if u.nation == "URU" and not getattr(u, "naval_ship", None))
    assert sim.player_commands(army_unit)


def test_the_brigade_reembarks_in_its_ships_port(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    arm(sim, ship.location)
    province = nv._province_object(ship.location)
    before = province.equipment.get(3, 0)
    _, _, unit = nv.land_crew(ship.id)
    unit.soldiers -= 5                                      # lost men ashore
    unit.location = 2
    ok, why = nv.reembark(ship.id)
    assert not ok and "port" in why
    unit.location = ship.location
    ok, text = nv.reembark(ship.id)
    assert ok, text
    assert ship.current_crew == ship.crew - 5 and ship.landed_unit is None
    assert sim._find_unit_by_id(unit.id) is None and province.equipment.get(3, 0) == before
    assert sim.people_manager.get_person(ship.captain_id).Unit == f"ship:{ship.id}"


def test_a_lost_brigade_leaves_its_ship_without_a_crew(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    arm(sim, ship.location)
    _, _, unit = nv.land_crew(ship.id)
    sim.remove_unit(unit)
    quiet(nv.check_brigades)
    assert ship.landed_unit is None and ship.current_crew == 0
    assert sim.people_manager.get_person(ship.captain_id).Unit == f"ship:{ship.id}"


# --- Naval HQ units, their guards and the officers aboard ----------------------------------------

def test_each_naval_hq_stands_on_the_map_with_a_guard(sim):
    nv = sim.navy
    for hq in nv.hqs.values():
        unit = nv.hq_unit_of(hq.id)
        assert unit is not None and unit.type == 5 and unit.naval_hq == hq.id
        assert unit.location == hq.location and unit.leader_id == hq.admiral_id
        assert unit.officers == list(hq.staff)
        guard = sim._find_unit_by_id(hq.guard_id)
        assert guard.naval_guard == hq.id and guard.soldiers == command.GUARD_MEN
        assert guard.id in unit.subordinate_units_ids and sum(guard.equipment.values()) == command.GUARD_MEN
        leader = sim.people_manager.get_person(guard.leader_id)
        assert leader.job == navy.NAVY_JOB and leader.Unit == guard.id
    uru = nv.hq_unit_of(nv.chief_hq("URU").id)
    guard = sim._find_unit_by_id(nv.chief_hq("URU").guard_id)
    assert not sim.player_commands(uru) and not sim.player_commands(guard)   # the Marina's
    command_navy(sim)
    assert sim.player_commands(uru) and sim.player_commands(guard)


def test_the_hq_unit_follows_its_admiral(sim):
    nv = sim.navy
    hq = nv.chief_hq("URU")
    unit = nv.hq_unit_of(hq.id)
    other = next(p for p in sim.people_manager.people_list[1:]
                 if p is not None and p.alive and p.job == navy.NAVY_JOB and p.id != hq.admiral_id
                 and p.id not in hq.staff and p.age >= 18)
    hq.admiral_id = other.id
    nv.sync_hq_units()
    assert unit.leader_id == other.id and other.rank >= sim.required_rank(unit)


def test_ships_carry_an_officer_for_every_forty_men(sim):
    nv = sim.navy
    for ship in nv.ships.values():
        if ship.civilian:
            continue
        wanted = min(navy.MAX_SHIP_OFFICERS, 1 + ship.crew // navy.CREW_PER_OFFICER)
        assert 1 <= len(ship.officers) <= wanted
    big = max((s for s in nv.ships.values() if not s.civilian), key=lambda s: s.crew)
    assert len(big.officers) > 2


def test_a_brigade_lands_with_its_officers_under_its_naval_hq(sim):
    nv = sim.navy
    ship = nv.ships["S1"]
    arm(sim, ship.location)
    officers = list(ship.officers)
    _, _, unit = nv.land_crew(ship.id)
    assert unit.officers == officers
    assert sim.oob_parent(unit.id) is nv.hq_unit_of(ship.hq_id)


# --- When the AI lands a crew, and mutinies ------------------------------------------------------

def test_the_ai_lands_the_crew_of_a_wreck_or_a_ship_without_coal(sim):
    nv = sim.navy
    wreck, dry, sound = nv.ships["S1"], nv.ships["S2"], nv.ships["S3"]
    for ship in (wreck, dry, sound):
        arm(sim, ship.location, 2000)
    assert nv.ai_runs("URU")
    wreck.hull = command.LAND_HULL - 1
    dry.fuel = 0
    quiet(nv.ai_land_crews)
    assert wreck.landed_unit and dry.landed_unit and not sound.landed_unit
    assert nv.land_reason(sound) is None


def test_the_player_lands_crews_themselves(sim):
    nv = sim.navy
    command_navy(sim)
    ship = nv.ships["S1"]
    arm(sim, ship.location)
    ship.hull = 5
    quiet(nv.ai_land_crews)
    assert not ship.landed_unit                             # the AI leaves the player's ships alone


# --- Merchant shipping ---------------------------------------------------------------------------

def test_every_navy_has_merchant_shipping_out_of_its_hands(sim):
    nv = sim.navy
    for tag in ("URU", "ARG", "BRA"):
        merchants = nv.merchant_ships(tag)
        assert merchants and any(s.issailboat for s in merchants) and any(not s.issailboat for s in merchants)
        for ship in merchants:
            assert ship.captain_id in (0, None) and not ship.officers
            assert not nv.player_commands(ship)
    command_navy(sim)
    merchant = nv.merchant_ships("URU")[0]
    assert not nv.player_commands(merchant)
    tf, text = nv.form_task_force([merchant.id], "cargo")
    assert tf is None and "requisition" in text


def test_requisitioning_a_merchant_ship_costs_more_without_the_navy(sim):
    nv = sim.navy
    me = player(sim)
    ship = nv.merchant_ships("URU")[0]
    ap, ip_outside = nv.requisition_cost(ship, me)
    command_navy(sim)
    _, ip_inside = nv.requisition_cost(ship, me)
    assert ap == command.REQUISITION_AP and ip_outside == ip_inside * command.OUTSIDE_PROMOTE_FACTOR
    me.action_points, me.influence_points = 0, 1000
    assert not nv.can_requisition(ship, me)[0]
    me.action_points = 5
    ok, text = nv.requisition(ship.id, me)
    assert ok, text
    assert me.action_points == 4 and me.influence_points == 1000 - ip_inside
    assert not ship.civilian and ship.hq_id == nv.chief_hq("URU").id
    assert ship.captain_id and nv.player_commands(ship)
    assert nv.ships[ship.id] not in nv.merchant_ships("URU")


def test_an_ai_navy_short_of_shipping_requisitions_a_steamer(sim):
    nv = sim.navy
    war(sim)
    manager = sim._get_logistics_manager("URU")
    sim.current_day = 7
    manager.ship_shortfall = 0
    quiet(nv.ai_requisition)
    assert all(s.civilian for s in nv.merchant_ships("URU")) and len(nv.merchant_ships("URU")) == 5
    manager.ship_shortfall = 500
    quiet(nv.ai_requisition)
    taken = [s for s in nv.ships.values() if s.id.startswith("M") and s.nation == "URU" and not s.civilian]
    assert len(taken) == 1 and not taken[0].issailboat and taken[0].captain_id


def test_the_navy_ministry_names_a_new_chief(sim):
    navy_ = sim.navy
    hq = navy_.chief_hq("URU")
    old = hq.admiral_id
    assert navy_.admiral_candidates(hq) == []                  # nobody else is a Commodore
    politics = sim.politics
    quiet(politics.appoint_minister, "URU", "navy",
          politics.best_minister("URU", "navy", faction=player(sim).faction))
    assert navy_.player_holds_navy_ministry()
    pick = navy_.admiral_candidates(hq)[0]
    assert pick.navy_rank < command.CHIEF_RANK
    player(sim).action_points = 3
    ok, text = quiet(navy_.appoint_admiral, hq.id, pick.id, by=player(sim))
    assert ok, text
    assert hq.admiral_id == pick.id != old and pick.navy_rank == command.CHIEF_RANK
    assert navy_.navy_chief("URU") is pick
