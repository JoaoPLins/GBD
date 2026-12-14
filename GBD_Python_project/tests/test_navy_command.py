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


def test_ships_stay_loyal_behind_a_loyal_chief(sim):
    nv = sim.navy
    chief = nv.navy_chief("URU")
    chief.loyalty = 80
    for ship in nv.ships_of("URU"):
        sim.people_manager.get_person(ship.captain_id).party = 2
    war(sim)
    assert all(s.nation == "URU" for s in nv.ships.values() if s.id in {"S1", "S2", "S3", "S4", "S5"})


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
