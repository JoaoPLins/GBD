"""Demobilization: an HQ stands its command down at peace (Simulation.demobilize)."""
import contextlib
import io

from politics import War
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def main_hq(sim):
    return sim.main_hq_for(sim.player_nation)


def away(sim, unit):
    """Send the unit somewhere next to home first."""
    data = sim.game_map.get_province_by_id(unit.home)
    unit.location = next(n for n in data.get("nearby_provinces", [])
                         if not sim._is_water_province(sim.game_map.get_province_by_id(n)))
    unit.status = 1


def march(sim, hours=400):
    for _ in range(hours):
        quiet(sim._process_mobilization)
        quiet(sim._process_movements)
        if not sim.demobilizing:
            break


def test_only_at_peace(sim):
    hq = main_hq(sim)
    assert sim.can_demobilize(hq)[0]
    sim.wars.append(War(id=990, name="test war", side_a=[sim.player_nation], side_b=["ARG"]))
    ok, why = sim.can_demobilize(hq)
    assert not ok and why == "Only at peace."
    assert not quiet(sim.demobilize, hq.id)[0]


def test_only_an_hq_of_ours(sim):
    hq = main_hq(sim)
    unit = next(u for u in sim.command_units(hq) if u.type in (1, 2, 3))
    assert not sim.can_demobilize(unit)[0]
    theirs = next(u for u in sim._all_units() if u.type == 5 and u.nation != sim.player_nation)
    assert not sim.can_demobilize(theirs)[0]


def test_units_march_home_and_stand_down(sim):
    hq = main_hq(sim)
    units = sim.demobilize_units(hq)
    for unit in units:
        if unit.type != 5:
            away(sim, unit)
    ok, _ = quiet(sim.demobilize, hq.id)
    assert ok
    march(sim)
    for unit in units:
        assert unit.location == unit.home, unit.name
        if unit.type in (5, 6):
            assert unit.status == {6: 7, 5: 1}[unit.type], (unit.name, unit.status)   # militia secure, HQs ready
        else:
            assert unit.status in (0, 2), (unit.name, unit.status)                  # quartered or reserve


def test_the_main_hq_brings_home_militia_no_hq_commands(sim):
    hq = main_hq(sim)
    commanded = set()
    for other in sim._all_units():
        if other.nation == sim.player_nation and other.type == 5:
            commanded.update(u.id for u in sim.command_units(other))
    loose = next(u for u in sim._all_units() if u.nation == sim.player_nation and u.type == 6)
    for parent in sim._all_units():                    # attached to no HQ, like most province militia
        if loose.id in (getattr(parent, "subordinate_units_ids", None) or []):
            parent.subordinate_units_ids.remove(loose.id)
    away(sim, loose)
    quiet(sim.demobilize, hq.id)
    march(sim)
    assert loose.location == loose.home and loose.status == 7


def test_another_hq_stands_down_only_its_own(sim):
    hq = main_hq(sim)
    other = next((u for u in sim._all_units() if u.nation == sim.player_nation and u.type == 5 and u.id != hq.id), None)
    if other is None:
        return
    mine = {u.id for u in sim.command_units(other)}
    assert {u.id for u in sim.demobilize_units(other)} <= mine


def test_new_orders_cancel_the_stand_down(sim):
    hq = main_hq(sim)
    unit = next(u for u in sim.command_units(hq) if u.type in (1, 2) and u.home is not None)
    away(sim, unit)
    quiet(sim.demobilize, hq.id)
    assert unit.id in sim.demobilizing
    quiet(sim.pathing, unit.id, unit.location)
    assert unit.id not in sim.demobilizing


def test_a_unit_stands_down_only_when_it_gets_home(sim):
    hq = main_hq(sim)
    unit = next(u for u in sim.demobilize_units(hq) if u.type in (1, 2, 3))
    away(sim, unit)
    men = int(unit.soldiers)
    quiet(sim.demobilize, hq.id)
    assert unit.id in sim.demobilizing
    for _ in range(400):
        quiet(sim._process_mobilization)
        quiet(sim._process_movements)
        if unit.location == unit.home:
            break
        assert unit.status in (1, 3, 4) and int(unit.soldiers) == men     # still marching, nobody sent home
    assert unit.location == unit.home and unit.status in (0, 2)
    assert unit.id not in sim.demobilizing
