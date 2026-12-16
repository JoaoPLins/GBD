"""Cargo ships carry weapons port to port like supply and ammo (equipmentLogistics.py)."""
import contextlib
import io

from test_ship_logistics import cargo_tf, province, run
from test_simulation_logistics import manager, sim  # noqa: F401  (fixture)

REMINGTON = 3


def clear(sim, *ids):
    for pid in ids:
        for built in province(sim, pid).buildings:
            built.equipment.clear()


def test_a_cargo_ship_carries_rifles_to_another_port_and_they_take_room(sim):
    clear(sim, 1, 15)
    province(sim, 1).add_equipment(REMINGTON, 800)
    tf = cargo_tf(sim)
    uru = manager(sim, "URU")
    room = sim.navy.cargo_room_points(tf)
    with contextlib.redirect_stdout(io.StringIO()):
        order = uru.create_ship_supply_assignment(tf.id, 1, 15, 0, equipment={"arms": 500})
        assert order is not None and order["equipment_target"] == {"arms": 500}
        run(sim, 2)
        assert sum(order["equipment_loaded"].values()) == 500
        assert sim.navy.cargo_room_points(tf) == room - 500    # a rifle is a point of the hold
        run(sim, 24 * 4)
    assert order["status"] == "completed"
    assert province(sim, 15).equipment.get(REMINGTON) == 500   # in the port's sheds
    assert province(sim, 1).equipment.get(REMINGTON) == 300
    assert sim.navy.cargo_room_points(tf) == room


def test_the_planner_ships_rifles_to_the_port_nearest_a_unit(sim):
    clear(sim, 1, 15)
    province(sim, 1).add_equipment(REMINGTON, 20000)     # (the units at Montevideo keep theirs)
    cargo_tf(sim)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        made = uru._plan_ship_equipment({(15, "arms"): 300})
    assert len(made) == 1
    order, tf, source, port, take = made[0]
    assert (source, port, take) == (1, 15, 300)
    with contextlib.redirect_stdout(io.StringIO()):
        assert uru._plan_ship_equipment({(15, "arms"): 300}) == []   # already on the way


def test_a_ship_left_with_rifles_aboard_lands_them_in_its_home_port(sim):
    clear(sim, 1)
    province(sim, 1).add_equipment(REMINGTON, 400)
    tf = cargo_tf(sim)
    uru = manager(sim, "URU")
    with contextlib.redirect_stdout(io.StringIO()):
        order = uru.create_ship_supply_assignment(tf.id, 1, 15, 0, equipment={"arms": 400})
        run(sim, 2)
        assert province(sim, 1).equipment.get(REMINGTON, 0) == 0
        order["status"] = "failed"                     # the voyage is called off in port
        sim.navy.stop(tf.id)
        run(sim, 1)
    assert province(sim, 1).equipment.get(REMINGTON) == 400
    assert all(not getattr(s, "equipment_cargo", None) for s in sim.navy.tf_ships(tf))
