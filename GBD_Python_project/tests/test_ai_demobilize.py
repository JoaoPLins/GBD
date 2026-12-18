"""After a war the AI stands its army down (aiDemobilize)."""
import contextlib
import io

import aiDemobilize
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def away_units(sim, tag):
    """Move some of tag's fighting units away from home, as a war would leave them."""
    moved = []
    for unit in sim._all_units():
        if unit.nation != tag or unit.type not in (1, 2, 3) or unit.home is None or sim.player_commands(unit):
            continue
        near = next((n for n in sim.game_map.get_province_by_id(unit.home).get("nearby_provinces", [])
                     if not sim._is_water_province(sim.game_map.get_province_by_id(n))), None)
        if near is None:
            continue
        unit.location = near
        unit.status = 1
        moved.append(unit)
        if len(moved) == 3:
            break
    return moved


def test_after_the_peace_the_ai_marches_its_army_home(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    sim.player_nation = "ARG"                     # Uruguay's army is the AI's
    moved = away_units(sim, "URU")
    assert moved
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders"])
    assert sim.ai_demobilize.get("URU") == sim._demob_day() + aiDemobilize.DEMOBILIZE_AFTER_DAYS
    quiet(sim.daily_ai_demobilization)
    assert all(u.id not in sim.demobilizing for u in moved)       # not yet: a few days to disengage
    sim.tick_count += 24 * aiDemobilize.DEMOBILIZE_AFTER_DAYS
    quiet(sim.daily_ai_demobilization)
    assert all(u.id in sim.demobilizing for u in moved)
    assert "URU" not in sim.ai_demobilize


def test_a_country_back_at_war_keeps_its_army_in_the_field(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    sim.player_nation = "ARG"
    moved = away_units(sim, "URU")
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders"])
    quiet(sim.start_civil_war, "URU", 2)
    sim.tick_count += 24 * aiDemobilize.DEMOBILIZE_AFTER_DAYS
    quiet(sim.daily_ai_demobilization)
    assert not any(u.id in sim.demobilizing for u in moved)


def test_the_players_own_units_are_left_to_the_player(sim):
    war = quiet(sim.start_civil_war, "URU", 2)
    mine = [u for u in sim._all_units() if u.nation == "URU" and sim.player_commands(u) and u.type in (1, 2, 3)]
    assert mine
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders"])
    sim.tick_count += 24 * aiDemobilize.DEMOBILIZE_AFTER_DAYS
    quiet(sim.daily_ai_demobilization)
    assert not any(u.id in sim.demobilizing for u in mine)
    assert any("The war is over and the army stands down" in m for m in sim.player_messages)
