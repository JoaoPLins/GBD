"""Map buttons that hide militia, units the player doesn't command, or all units."""
from types import SimpleNamespace

from gameGraphics import Graphics


def build_graphics():
    graphics = Graphics.__new__(Graphics)
    graphics.unit_filters = set()
    commanded = {"inf"}
    graphics.player_commands = lambda unit: unit.id in commanded
    return graphics


def unit(uid, type_id):
    return SimpleNamespace(id=uid, type=type_id)


def test_no_filter_hides_nothing():
    graphics = build_graphics()
    assert not graphics._unit_hidden_by_filter(unit("inf", 1))


def test_each_filter_hides_its_units():
    graphics = build_graphics()
    ours, militia, foreign = unit("inf", 1), unit("mil", 6), unit("enemy", 1)

    graphics.toggle_unit_filter("militia")
    assert graphics._unit_hidden_by_filter(militia)
    assert not graphics._unit_hidden_by_filter(ours) and not graphics._unit_hidden_by_filter(foreign)

    graphics.toggle_unit_filter("militia")
    graphics.toggle_unit_filter("others")
    assert graphics._unit_hidden_by_filter(foreign) and graphics._unit_hidden_by_filter(militia)
    assert not graphics._unit_hidden_by_filter(ours)

    graphics.toggle_unit_filter("others")
    graphics.toggle_unit_filter("all")
    assert all(graphics._unit_hidden_by_filter(u) for u in (ours, militia, foreign))

    graphics.toggle_unit_filter("all")
    assert not graphics.unit_filters


def test_clicking_through_a_stack_skips_hidden_units():
    """Cycling the units of a province (a second click) passes over the ones the filters hide."""
    graphics = build_graphics()
    stack = [SimpleNamespace(id=i, type=t, location=1) for i, t in ((1, 1), (2, 6), (3, 1))]
    by_id = {u.id: u for u in stack}
    graphics.game = SimpleNamespace(armies={"a": SimpleNamespace(get_all_units=lambda: stack, get_unit=by_id.get)})
    graphics._is_unit_visible_to_player = lambda u: True
    graphics.toggle_unit_filter("militia")
    seen = []
    current = stack[0]
    for _ in range(4):
        current = graphics.get_next_visible_unit_in_province(current.id)
        seen.append(current.id)
    assert seen == [3, 1, 3, 1]
