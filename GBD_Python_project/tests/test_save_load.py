"""Save and load: a loaded game must carry on exactly as if it had never stopped.

1. Round trip: save a war in progress, load it into a fresh game, save again: identical.
2. Continue: run the original and the loaded game on, with the same random state: still identical.
3. Field coverage: every attribute of every saved object is either saved or listed, with a
   reason, in its class's NOT_SAVED. A new attribute with neither fails here.
4. Per system: one object of each system goes through to_save/from_save on its own.
5. Bad saves (wrong version, damaged) are refused with a message and change nothing.
"""
import contextlib
import copy
import io
import json
import os
import random
import sys
import time
from pathlib import Path

import pytest

import savegame
from combat import Battle, CombatManager
from diplomacy import DiplomacyManager
from events import Event, EventManager, EventOption, FiredEvent
from incursions import IncursionManager
from morale import MoraleManager
from people import People, PeopleManager
from politics import Faction, NationPolitics, Party, PoliticsManager, War
from prisoners import PrisonManager
from savegame import LoadContext, SaveContext, SaveError, Saveable
from simulation import Simulation, logisticsManager
from units import Unit, trainUnits

from test_simulation_logistics import add_test_front, build_sim, manager

SCENARIO_HOURS = 250


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def tick(sim, hours):
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(hours):
            sim._advance_one_tick()


def snapshot(sim):
    """The save as it would be written to disk (through JSON), minus the wall-clock time."""
    data = json.loads(json.dumps(savegame.build_save(sim)))
    data["meta"].pop("saved_at")
    return data


def differences(a, b, path="save", found=None, limit=20):
    """Where two saves differ, as readable paths (an empty list when they match)."""
    found = [] if found is None else found
    if len(found) >= limit:
        return found
    if type(a) is not type(b):
        found.append(f"{path}: {str(a)[:80]} != {str(b)[:80]}")
    elif isinstance(a, dict):
        for key in list(a) + [k for k in b if k not in a]:
            if key not in a or key not in b:
                found.append(f"{path}.{key}: only in the {'second' if key not in a else 'first'}")
            else:
                differences(a[key], b[key], f"{path}.{key}", found, limit)
    elif isinstance(a, list):
        if len(a) != len(b):
            found.append(f"{path}: {len(a)} items != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            differences(x, y, f"{path}[{i}]", found, limit)
    elif a != b:
        found.append(f"{path}: {a!r} != {b!r}")
    return found


def build_war_game():
    """A civil war in progress: battles, logistics orders, a prisoner, peace talks and an event
    waiting for the player, a few hundred hours in."""
    sim = build_sim()
    # Logistics: a player hub with a manual train order (ammo and supply) and an AI-made one.
    add_test_front(sim, "URU", 1, 9)
    sim.game_map.get_province_object_by_id(1).add_ammo(3000)
    uru = manager(sim, "URU")
    quiet(uru.create_manual_train_supply_assignment, "1", 1, 9, 2000, ammo=1500)
    quiet(uru.create_manual_train_supply_assignment, "2", 1, 9, 1000, created_by="planner")
    uru.unit_priority = [u.id for u in sim._all_units() if u.nation == "URU"][:3]
    # The war, and talks opened on its first day.
    war = quiet(sim.start_civil_war, "URU", 2)
    sim.diplomacy.player_override = True
    quiet(sim.diplomacy.sue_for_peace, war, "URU")
    # A task force at sea, watching the coast.
    tf, _ = sim.navy.form_task_force(["S1", "S2"], "surface")
    sim.navy.order_move(tf.id, 117)
    tick(sim, 24)
    # A prisoner, and an event waiting for the player.
    rebel_units = {u.id for u in sim._all_units() if u.nation == "BLA"}
    rebel = next(p for p in sim.people_manager.people_list[1:]
                 if p is not None and p.alive and getattr(p, "Unit", 0) in rebel_units
                 and p.id != sim.people_manager.player_id)
    quiet(sim.prisons.arrest, rebel, "URU", "test")
    quiet(sim.events.offer, sim.prisons.arrest_event(rebel, "URU"), "URU")
    tick(sim, SCENARIO_HOURS - 24)
    # Stop with a battle under way (they come and go every few days).
    for _ in range(24 * 20):
        if any(b.active for b in sim.combat.battles.values()):
            break
        tick(sim, 1)
    # And a sea battle: the rebels have seized the San Martin, and it meets our gunboats.
    navy = sim.navy
    navy.ships["S11"].nation = "BLA"
    rebels, _ = navy.form_task_force(["S11"], "surface")
    for force in (tf, rebels):
        force.location, force.status, force.route = 117, 1, []
        navy._sync(force)
    quiet(navy._open_battle, tf, rebels)
    # And a crew ashore as a naval brigade.
    landed = next(s for s in navy.ships_of("URU") if not s.tf_id and navy.can_land(s)[1].endswith("needed."))
    navy._province_object(landed.location).add_equipment(3, landed.current_crew)
    ok, text, _ = quiet(navy.land_crew, landed.id)
    assert ok, text
    return sim


def load_fresh(data):
    """Load a save into a brand-new game (not the one that made it)."""
    fresh = build_sim()
    quiet(savegame.load_into, fresh, copy.deepcopy(data))
    return fresh


@pytest.fixture(scope="module")
def played():
    """(original game, its save, a fresh game loaded from that save, the loaded game's save taken
    right after loading). Treat as read-only."""
    state = random.getstate()
    original = build_war_game()
    data = snapshot(original)
    loaded = load_fresh(data)
    resaved = snapshot(loaded)
    random.setstate(state)
    return original, data, loaded, resaved


# --- 1. Round trip ------------------------------------------------------------------------

def test_the_scenario_has_everything_worth_saving(played):
    original, _, _, _ = played
    assert any(b.active for b in original.combat.battles.values()), "no battle running"
    assert original.diplomacy.talks, "no peace talks open"
    assert any(original.combat.captured_people.values()), "nobody held prisoner"
    assert original.events.pending, "no event waiting for the player"
    orders = manager(original, "URU").manual_train_assignments
    assert {o.get("created_by") for o in orders} >= {"player", "planner"}


def test_a_loaded_game_saves_exactly_the_same(played):
    _, data, _, resaved = played
    assert differences(data, resaved) == []


def test_loading_keeps_the_running_games_objects(played):
    _, _, loaded, _ = played
    # Managers are filled in place, so the simulation thread and the UI keep valid references.
    assert loaded.combat.sim is loaded and loaded.politics.simulation is loaded
    province = loaded.game_map.get_province_object_by_id(9)
    assert province in loaded.game_map.provinceObjects
    # Shared objects stay shared: the civil war is one War, named by the list and the politics.
    war = next(w for w in loaded.wars if w.kind == "civil")
    assert loaded.politics.nation_politics("URU").civil_war is war
    people = loaded.people_manager
    rolling = [p for i in range(1, 13) for p in getattr(people, f"people_{i}") if p is not None]
    assert rolling and all(p is people.people_list[p.id] for p in rolling)
    # A unit's army holds the same object the battles find by id.
    battle = next(b for b in loaded.combat.battles.values() if b.active)
    unit_id = next(iter(battle.members()))
    assert loaded._find_unit_by_id(unit_id).id == unit_id


def test_the_random_state_comes_back(played):
    _, data, loaded, _ = played
    state = random.getstate()
    try:
        quiet(savegame.load_into, loaded, copy.deepcopy(data))
        first = [random.random() for _ in range(5)]
        quiet(savegame.load_into, loaded, copy.deepcopy(data))
        assert [random.random() for _ in range(5)] == first
    finally:
        random.setstate(state)


# --- 2. Continue after load ---------------------------------------------------------------

def test_original_and_loaded_game_stay_identical_as_they_play_on():
    state = random.getstate()
    original = build_war_game()
    data = snapshot(original)
    loaded = load_fresh(data)
    try:
        for day in range(1, 41):      # through a month's end, with its monthly ticks
            rng = random.getstate()
            tick(original, 24)
            after = random.getstate()
            random.setstate(rng)
            tick(loaded, 24)
            assert random.getstate() == after, f"the games drew different random numbers on day {day}"
            if day % 5 == 0 or day == 40:
                assert differences(snapshot(original), snapshot(loaded)) == [], f"diverged by day {day}"
    finally:
        random.setstate(state)


# --- 3. Field coverage --------------------------------------------------------------------

class _Collector(SaveContext):
    """A SaveContext that also remembers every object it writes in place."""

    def __init__(self):
        super().__init__()
        self.objects = []

    def encode(self, value, path="", by_value=False):
        if isinstance(value, Saveable) and value.SAVE_KIND is None:
            self.objects.append(value)
        return super().encode(value, path, by_value)


def saved_objects(sim):
    ctx = _Collector()
    ctx.ref(sim, "sim")
    ctx.drain()
    return list(ctx.entities.values()) + ctx.objects


def test_every_attribute_is_saved_or_explained(played):
    original, _, _, _ = played
    problems = []
    for obj in saved_objects(original):
        cls = type(obj)
        not_saved = cls.not_saved()
        saved = set(obj.to_save(SaveContext())) - {"$extra"}
        for name in vars(obj):
            if name not in saved and name not in not_saved:
                problems.append(f"{cls.__name__}.{name} is neither saved nor in NOT_SAVED")
            if name in saved and name in not_saved:
                problems.append(f"{cls.__name__}.{name} is saved but also listed in NOT_SAVED")
        for name, reason in not_saved.items():
            if not isinstance(reason, str) or not reason.strip():
                problems.append(f"{cls.__name__}.NOT_SAVED[{name!r}] has no reason")
    assert sorted(set(problems)) == []


def test_every_saveable_class_is_checked_by_the_scenario(played):
    # Field coverage only checks classes the scenario has objects of; make sure that's all of them.
    original, _, _, _ = played
    met = {savegame.class_name(type(obj)) for obj in saved_objects(original)}
    # (Some tests also import the game as the GBD_Python package: those are second copies of the
    # same classes, which the game itself never uses.)
    game_classes = {name for name in savegame.saveable_classes()
                    if not name.startswith(("test_", "conftest", "GBD_Python."))}
    assert game_classes - met == set()


def test_not_saved_fields_are_rebuilt_after_loading(played):
    original, _, loaded, _ = played
    for obj in saved_objects(loaded):
        for name in type(obj).not_saved():
            if name in ("debug_sink", "on_player_nation_changed"):
                continue           # set by the UI
            if isinstance(obj, Simulation) and not hasattr(original, name):
                continue
            assert hasattr(obj, name), f"{type(obj).__name__}.{name} missing after load"


def test_a_new_attribute_is_saved_without_being_listed(played):
    _, data, _, _ = played
    game = load_fresh(data)
    unit = next(iter(game._all_units()))
    unit.brand_new_field = {"a": [1, 2]}
    assert unit.to_save()["brand_new_field"] == {"a": [1, 2]}


def test_something_that_cannot_be_saved_fails_loudly(played):
    _, data, _, _ = played
    game = load_fresh(data)
    next(iter(game._all_units())).callback = lambda: None
    with pytest.raises(SaveError, match="callback|function"):
        savegame.build_save(game)


def test_a_mutable_value_shared_by_two_objects_fails_loudly(played):
    _, data, _, _ = played
    game = load_fresh(data)
    first, second = list(game._all_units())[:2]
    second.officers = first.officers
    with pytest.raises(SaveError, match="two separate copies"):
        savegame.build_save(game)


# --- 4. One system at a time ---------------------------------------------------------------

def object_round_trip(obj, world):
    """to_save -> JSON -> from_save for one object; references resolve into `world`'s entities."""
    data = json.loads(json.dumps(obj.to_save(SaveContext())))
    ctx = LoadContext(registry=savegame.collect_entities(world), sim=world)
    copy_ = type(obj).from_save(copy.deepcopy(data), ctx)
    assert copy_ is not obj
    assert json.loads(json.dumps(copy_.to_save(SaveContext()))) == data
    return copy_


def entities(data, kind):
    return data["entities"].get(kind, {})


def test_units_round_trip(played):
    original, data, loaded, _ = played
    unit = next(u for u in original._all_units() if u.nation == "URU")
    copy_ = object_round_trip(unit, original)
    assert isinstance(copy_, Unit) and vars(copy_) == vars(unit)
    assert entities(data, "unit") == entities(snapshot(loaded), "unit")
    train = object_round_trip(original.trains["1"], original)
    assert isinstance(train, trainUnits) and vars(train) == vars(original.trains["1"])


def test_people_round_trip(played):
    original, data, loaded, _ = played
    player = original.people_manager.get_player()
    copy_ = object_round_trip(player, original)
    assert isinstance(copy_, People) and vars(copy_) == vars(player)
    assert (copy_.action_points, copy_.influence_points) == (player.action_points, player.influence_points)
    object_round_trip(original.people_manager, original)
    assert entities(data, "person") == entities(snapshot(loaded), "person")


def test_logistics_round_trip(played):
    original, data, loaded, _ = played
    uru = manager(original, "URU")
    copy_ = object_round_trip(uru, original)
    assert isinstance(copy_, logisticsManager)
    assert copy_.manual_train_assignments == uru.manual_train_assignments
    assert copy_.logistics_hubs == uru.logistics_hubs and copy_.unit_priority == uru.unit_priority
    assert entities(data, "logistics") == entities(snapshot(loaded), "logistics")
    assert entities(data, "train") == entities(snapshot(loaded), "train")


def test_combat_round_trip(played):
    original, data, loaded, _ = played
    battle = next(b for b in original.combat.battles.values() if b.active)
    copy_ = object_round_trip(battle, original)
    assert isinstance(copy_, Battle)
    assert (copy_.sides, copy_.distance, copy_.decided_at, copy_.log) == (
        battle.sides, battle.distance, battle.decided_at, battle.log)
    manager_copy = object_round_trip(original.combat, original)
    assert isinstance(manager_copy, CombatManager)
    assert manager_copy.prisoners == original.combat.prisoners
    assert manager_copy.prisoners.default_factory is original.combat.prisoners.default_factory
    assert entities(data, "battle") == entities(snapshot(loaded), "battle")
    assert entities(data, "combat") == entities(snapshot(loaded), "combat")
    object_round_trip(original.prisons, original)


def test_politics_round_trip(played):
    original, data, loaded, _ = played
    politics = object_round_trip(original.politics, original)
    assert isinstance(politics, PoliticsManager)
    uru = politics.nation_politics("URU")
    assert isinstance(uru, NationPolitics)
    assert uru.balance == original.politics.nation_politics("URU").balance
    assert uru.civil_war is original.politics.nation_politics("URU").civil_war   # by reference
    assert all(isinstance(p, Party) for p in politics.parties.values())
    assert all(isinstance(f, Faction) for f in politics.factions.values())
    war = object_round_trip(original.wars[-1], original)
    assert isinstance(war, War) and vars(war) == vars(original.wars[-1])
    assert entities(data, "politics") == entities(snapshot(loaded), "politics")


def test_diplomacy_round_trip(played):
    original, data, loaded, _ = played
    for system, cls in ((original.diplomacy, DiplomacyManager), (original.morale, MoraleManager),
                        (original.incursions, IncursionManager)):
        copy_ = object_round_trip(system, original)
        assert isinstance(copy_, cls)
    assert object_round_trip(original.diplomacy, original).talks == original.diplomacy.talks
    for kind in ("diplomacy", "morale", "incursions"):
        assert entities(data, kind) == entities(snapshot(loaded), kind)


def test_events_round_trip(played):
    original, data, loaded, _ = played
    events = object_round_trip(original.events, original)
    assert isinstance(events, EventManager)
    assert "events" not in original.events.to_save()            # static: not saved...
    assert events.events.keys() == original.events.events.keys()  # ...but reloaded from events.json
    fired = original.events.pending[0]
    assert isinstance(fired, FiredEvent)
    waiting = loaded.events.pending[0]
    assert (waiting.event.id, waiting.event.text, waiting.nation, waiting.for_player) == (
        fired.event.id, fired.event.text, fired.nation, fired.for_player)
    assert [o.effects for o in waiting.event.options] == [o.effects for o in fired.event.options]
    assert all(isinstance(o, EventOption) for o in waiting.event.options) and isinstance(waiting.event, Event)
    assert entities(data, "events") == entities(snapshot(loaded), "events")


def test_ai_round_trip(played):
    original, data, loaded, _ = played
    for kind in ("nation_ai", "army_ai", "government_ai"):
        assert entities(data, kind), f"no {kind} in the save"
        assert entities(data, kind) == entities(snapshot(loaded), kind)
    planners = [ai.army.planner for ai in loaded.nation_ais.values() if ai.army.planner is not None]
    assert planners and all(p.sim is loaded and p._dist_cache == {} for p in planners)
    assert any(p.plan for p in planners)


def test_map_round_trip(played):
    original, data, loaded, _ = played
    for kind in ("map", "rails", "province", "nation", "nations"):
        assert entities(data, kind) == entities(snapshot(loaded), kind)
    # The static map data is the new game's own, and its indexes are rebuilt.
    game_map = loaded.game_map
    assert game_map.get_province_by_id(9)["polygons"]
    assert game_map.get_province_object_by_id(9).province_id == 9
    for province in original.game_map.provinceObjects:
        assert game_map.get_province_by_id(province.province_id)["controler"] == \
            original.game_map.get_province_by_id(province.province_id)["controler"]
    rail = original.game_map.rails.rails[0]
    assert game_map.rails.get_rail_by_id(rail["id"]) == rail


def test_the_simulation_clock_and_player_round_trip(played):
    original, _, loaded, _ = played
    for name in ("tick_count", "current_hour", "current_day", "current_month", "current_year",
                 "speed_multiplier", "player_nation"):
        assert getattr(loaded, name) == getattr(original, name)
    assert loaded.is_paused() == original.is_paused()
    assert loaded.people_manager.player_id == original.people_manager.player_id


# --- 5. Bad saves --------------------------------------------------------------------------

def test_a_save_of_another_version_is_refused_and_changes_nothing(played):
    _, data, loaded, _ = played
    before = snapshot(loaded)
    old = copy.deepcopy(data)
    old["save_version"] = savegame.SAVE_VERSION + 1
    with pytest.raises(SaveError, match="version"):
        savegame.load_into(loaded, old)
    assert differences(before, snapshot(loaded)) == []


def test_a_file_that_is_no_save_is_refused(played):
    _, _, loaded, _ = played
    with pytest.raises(SaveError, match="not a Gunboat Diplomacy save"):
        savegame.load_into(loaded, {"something": "else"})


@pytest.mark.parametrize("damage", ["dangling reference", "unknown class", "bad field", "no root"])
def test_a_damaged_save_is_refused_and_changes_nothing(played, damage):
    original, data, _, _ = played
    game = load_fresh(data)
    before = snapshot(game)
    broken = copy.deepcopy(data)
    unit_key = next(iter(broken["entities"]["unit"]))
    if damage == "dangling reference":
        broken["entities"]["combat"]["combat"]["f"]["sim"] = {"$ref": ["unit", "no such unit"]}
    elif damage == "unknown class":
        broken["entities"]["unit"][unit_key]["cls"] = "units.NoSuchUnit"
    elif damage == "bad field":
        broken["entities"]["unit"][unit_key]["f"]["equipment"] = {"$obj": "nowhere.Thing", "f": {}}
    else:
        broken["root"] = {"$ref": ["sim", "other"]}
    with pytest.raises(SaveError):
        savegame.load_into(game, broken)
    assert differences(before, snapshot(game)) == []


# --- Files -----------------------------------------------------------------------------------

def test_save_and_load_files(played, tmp_path):
    _, data, _, _ = played
    game = load_fresh(data)
    path = savegame.save_game(game, savegame.save_path("test", tmp_path))
    assert path.exists() and path.name == "test" + savegame.SAVE_SUFFIX
    before = snapshot(game)
    tick(game, 30)
    game.resume()
    quiet(savegame.load_game, game, path)
    assert differences(before, snapshot(game)) == []


def test_loading_a_missing_or_broken_file_keeps_the_game(played, tmp_path):
    _, data, _, _ = played
    game = load_fresh(data)
    before = snapshot(game)
    with pytest.raises(SaveError, match="No save"):
        savegame.load_game(game, tmp_path / "nothing.json.gz")
    junk = tmp_path / "junk.gbs"
    junk.write_bytes(b"not a save at all")
    with pytest.raises(SaveError, match="not a Gunboat Diplomacy save"):
        savegame.load_game(game, junk)
    cut = savegame.save_game(game, savegame.save_path("cut", tmp_path))
    cut.write_bytes(cut.read_bytes()[:5000])          # a save cut short (disk full, crash...)
    with pytest.raises(SaveError, match="could not be read"):
        savegame.load_game(game, cut)
    assert differences(before, snapshot(game)) == []


def test_extra_data_from_the_ui_comes_back(played, tmp_path):
    _, data, _, _ = played
    game = load_fresh(data)
    path = savegame.save_game(game, savegame.save_path("extra", tmp_path), extra={"unit_numbers": {"URU": 7}})
    assert quiet(savegame.load_game, game, path) == {"unit_numbers": {"URU": 7}}


def test_autosaves_keep_the_last_three(played, tmp_path):
    _, data, _, _ = played
    game = load_fresh(data)
    for month in range(1, 6):
        game.current_month = month
        savegame.autosave(game, folder=tmp_path)
    kept = sorted(p.name for p in tmp_path.glob("autosave_*"))
    assert len(kept) == 3
    assert kept[-1].startswith(f"autosave_{game.current_year:04d}-05")


def test_the_players_war_planner_is_saved_with_the_ai_ones(played):
    # AIARMY on: the player's army gets a WarPlanner of its own, beside the AI nations' planners.
    _, data, _, _ = played
    game = load_fresh(data)
    game.ai_commands_player_army = True
    tick(game, 48)
    assert game.player_war_planner.tag == game.player_nation
    again = load_fresh(snapshot(game))
    assert again.ai_commands_player_army and again.player_war_planner.sim is again
    assert again.player_war_planner.plan == game.player_war_planner.plan


# --- The .gbs file -----------------------------------------------------------------------------

def test_a_save_file_is_a_gbs_with_a_readable_header(played, tmp_path):
    _, data, _, _ = played
    game = load_fresh(data)
    path = savegame.save_game(game, savegame.save_path("Uruguay 1904", tmp_path))
    assert path.name == "Uruguay 1904.gbs"
    assert path.read_bytes().startswith(savegame.SAVE_MAGIC)
    info = savegame.read_save_info(path)
    assert info["player_nation"] == game.player_nation
    assert info["date"][:3] == [game.current_year, game.current_month, game.current_day]
    assert savegame.save_name(path) == "Uruguay 1904"


def test_a_file_of_another_kind_is_refused_by_name(tmp_path):
    other = tmp_path / "01.gbs"
    other.write_bytes(b"\x1f\x8b some other game's save")
    with pytest.raises(SaveError, match="not a Gunboat Diplomacy save"):
        savegame.read_save(other)
    assert savegame.read_save_info(other) is None


@pytest.mark.parametrize("typed,expected", [
    ("My war", "My war"),
    ("  spaces  ", "spaces"),
    ("a/b\\c:d*e?f", "a_b_c_d_e_f"),
    ("already.gbs", "already"),
    ("CON", "_CON"),
    ("...", ""),
    ("x" * 200, "x" * savegame.NAME_MAX),
])
def test_save_names_the_player_types_are_made_safe(typed, expected):
    assert savegame.clean_save_name(typed) == expected


def test_an_empty_name_is_refused():
    with pytest.raises(SaveError, match="name"):
        savegame.save_path("   ")


def test_saves_go_to_documents_and_autosaves_to_their_own_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("GBD_SAVE_DIR", raising=False)
    monkeypatch.setattr(savegame, "documents_folder", lambda: tmp_path / "Documents")
    assert savegame.default_save_dir() == tmp_path / "Documents" / "Gunboat Diplomacy" / "Saves"
    assert savegame.autosave_dir(tmp_path) == tmp_path / "AutoSave"


def test_the_load_list_has_saves_and_autosaves_newest_first(played, tmp_path):
    _, data, _, _ = played
    game = load_fresh(data)
    first = savegame.save_game(game, savegame.save_path("first", tmp_path))
    auto = savegame.autosave(game, folder=savegame.autosave_dir(tmp_path))
    os.utime(first, (time.time() - 100, time.time() - 100))
    listed = savegame.list_saves(tmp_path)
    assert listed == [auto, first]
    assert savegame.is_autosave(auto) and not savegame.is_autosave(first)


# --- Found in play -----------------------------------------------------------------------------

def test_a_game_saves_after_peace_is_made(played):
    # The peace stored one terms list in both the war and the treaty log: saving failed after it.
    _, data, _, _ = played
    game = load_fresh(data)
    war = next(w for w in game.wars if w.kind == "civil" and w.active)
    quiet(game.diplomacy.make_peace, war, "URU", ["we_surrender", "amnesty"])
    assert not war.active
    after_peace = snapshot(game)                       # strict: raises if anything is shared
    again = load_fresh(after_peace)
    assert differences(after_peace, snapshot(again)) == []


def test_a_real_autosave_loads_and_saves_through_the_peace_that_broke_saving():
    """A player's autosave (1 Sep 1904); on 7 Sep the Blancos surrender and saving used to fail."""
    state = random.getstate()
    try:
        data = savegame.read_save(Path(__file__).parent / "data" / "autosave_1904-09-01.gbs")
        game = build_sim()
        quiet(savegame.load_into, game, data)
        assert (game.current_day, game.current_month, game.current_year) == (1, 9, 1904)
        game.resume()
        while (game.current_month, game.current_day, game.current_hour) < (9, 9, 23):
            tick(game, 1)
        assert not any(w.active for w in game.wars) and game.diplomacy.treaties
        saved = snapshot(game)                         # strict
        assert differences(saved, snapshot(load_fresh(saved))) == []
    finally:
        random.setstate(state)


def test_a_save_names_classes_the_running_game_has_not_imported_yet(played, monkeypatch):
    # warAI is imported only once a war needs a planner; a save made later must still load
    # into a game that was just started.
    _, data, _, _ = played
    game = load_fresh(data)
    classes = {k: v for k, v in savegame._CLASSES.items() if not k.startswith("warAI.")}
    monkeypatch.setattr(savegame, "_CLASSES", classes)
    monkeypatch.delitem(sys.modules, "warAI", raising=False)
    quiet(savegame.load_into, game, copy.deepcopy(data))
    assert any(ai.army.planner is not None for ai in game.nation_ais.values())


def test_a_players_save_never_fails_over_a_shared_list(played, tmp_path):
    # Tests are strict about values shared by two places; the game's own saves write a copy
    # and print a warning, so the player can always save.
    _, data, _, _ = played
    game = load_fresh(data)
    first, second = list(game._all_units())[:2]
    second.officers = first.officers
    with pytest.raises(SaveError, match="two separate copies"):
        savegame.build_save(game)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        path = savegame.save_game(game, savegame.save_path("lenient", tmp_path))
    assert path.exists() and "[save] warning" in out.getvalue()
    quiet(savegame.load_game, game, path)
