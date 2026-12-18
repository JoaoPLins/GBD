"""Unit speed: horses ride faster, guns and wagons slower, on the march and in a fight."""
import combat
import unitSpeed
from combat import ATTACK
from test_combat import quiet, at_war, empty_pair, raise_unit, open_battle
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def test_cavalry_marches_faster_and_artillery_slower(sim):
    here, _ = empty_pair(sim)
    foot = raise_unit(sim, "URU", here)
    horse = raise_unit(sim, "URU", here)
    horse.type = 2
    guns = raise_unit(sim, "URU", here)
    guns.type = 3
    hours = {u.type: sim._movement_ticks_for_unit(u) for u in (foot, horse, guns)}
    assert hours[2] < hours[1] < hours[3]
    assert hours[1] == unitSpeed.STEP_HOURS


def test_a_cavalry_charge_closes_faster(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    gaps = {}
    for kind in (1, 2):
        for army in sim.armies.values():
            for uid in [u.id for u in army.units.values() if u.location == here]:
                del army.units[uid]
        sim.combat.battles.clear()
        attacker = raise_unit(sim, "URU", here, soldiers=1000)
        attacker.type = kind
        defender = raise_unit(sim, "ARG", here, soldiers=1000)
        battle = open_battle(sim, attacker, defender)
        battle.stance[attacker.id] = ATTACK
        attacker.units_spoted.append(defender.id)
        battle.distance = 400
        sim.current_hour = 12
        quiet(sim.combat._resolve_hour, battle, True)
        gaps[kind] = 400 - battle.distance
    assert gaps[2] > gaps[1] > 0


def test_a_faster_enemy_runs_down_a_unit_that_falls_back(sim, monkeypatch):
    at_war(sim)
    here, _ = empty_pair(sim)
    guns = raise_unit(sim, "URU", here, soldiers=400)
    guns.type = 3
    horse = raise_unit(sim, "ARG", here, soldiers=1000)
    horse.type = 2
    battle = open_battle(sim, guns, horse)
    battle.stance[horse.id] = ATTACK
    sim.current_hour = 12
    taken_before = sim.combat.war_stats[battle.war_id]["captured"].get("URU", 0)
    quiet(sim.combat._withdraw, battle, guns, "retreats")
    lost = 400 - int(guns.soldiers)
    assert lost == round(400 * min(combat.PURSUIT_MAX, combat.PURSUIT_RATE * (1.6 / 0.7 - 1)))
    assert sim.combat.war_stats[battle.war_id]["captured"].get("URU", 0) > taken_before
    assert any(entry[2] == "Pursuit" for entry in battle.log)


def test_a_unit_as_fast_as_the_enemy_gets_away_clean(sim):
    at_war(sim)
    here, _ = empty_pair(sim)
    horse = raise_unit(sim, "URU", here, soldiers=500)
    horse.type = 2
    foot = raise_unit(sim, "ARG", here, soldiers=3000)
    battle = open_battle(sim, horse, foot)
    battle.stance[foot.id] = ATTACK
    quiet(sim.combat._withdraw, battle, horse, "retreats")
    assert int(horse.soldiers) == 500
