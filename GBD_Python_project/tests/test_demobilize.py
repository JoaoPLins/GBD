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
    units = [u for u in sim.command_units(hq) if u.home is not None]
    for unit in units:
        if unit.type != 5:
            away(sim, unit)
    ok, _ = quiet(sim.demobilize, hq.id)
    assert ok
    march(sim)
    for unit in units:
        assert unit.location == unit.home, unit.name
        assert unit.status in ((7,) if unit.type == 6 else (0, 2)), (unit.name, unit.status)


def test_artillery_takes_the_quarters_first_and_the_rest_go_to_reserve(sim, monkeypatch):
    hq = main_hq(sim)
    units = [u for u in sim.command_units(hq) if u.type in (1, 2, 3)]
    home = units[0].home
    for unit in units[:3]:
        unit.home = home
    guns = units[2]
    guns.type = 3
    room = int(guns.soldiers) + 1             # room for the guns and nothing else
    monkeypatch.setattr(sim, "quarters_capacity", lambda province_id: room if province_id == home else 0)
    for unit in sim._all_units():
        if unit.location == home and unit.status == 2 and unit not in units[:3]:
            unit.status = 1
    quiet(sim.demobilize, hq.id)
    march(sim)
    assert guns.status == 2
    others = [u for u in units[:2] if int(u.soldiers) > 1]
    assert others and all(u.status == 0 for u in others)


def test_new_orders_cancel_the_stand_down(sim):
    hq = main_hq(sim)
    unit = next(u for u in sim.command_units(hq) if u.type in (1, 2) and u.home is not None)
    away(sim, unit)
    quiet(sim.demobilize, hq.id)
    assert unit.id in sim.demobilizing
    quiet(sim.pathing, unit.id, unit.location)
    assert unit.id not in sim.demobilizing
