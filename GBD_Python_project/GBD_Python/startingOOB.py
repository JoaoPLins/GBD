"""Starting orders of battle for nations whose army isn't in starting_units.json (QgizFiles/
starting_oob.json): Argentina's army of 1904, a Main HQ over three divisions.

Run once at game start, after the naval HQs exist (so every unit made before keeps its id). For
each nation it makes the units, wires the tree (the units listed in "attach", such as the Home
Army HQ and the naval HQs, go under the new Main HQ), and gives them an officer corps of their
own: officers are made for the commands and the staff, ranked like everyone else, and each unit
gets a commander of the rank it needs and its officers. All of it is rolled on the nation's own
seed and the game's random numbers are put back afterwards, so adding it changes nothing else.
"""
import json
import random

import ranks
from gamePaths import DATA_DIR
from units import create_unit
from statePolitics import load_state_spec

DEFAULT_OOB_JSON = DATA_DIR / "starting_oob.json"
OFFICER_MEN = 100            # an officer for this many men (simulation.OFFICER_MEN)
HQ_OFFICER_MEN = 200         # ... and on an HQ, for this many men under it
ARMY_TYPE = 1                # people type: army officer


def load_oob(path=DEFAULT_OOB_JSON):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        print(f"Starting OOB: can't read {path}: {error}")
        return {}
    return {tag: spec for tag, spec in data.items() if not tag.startswith("_") and isinstance(spec, dict)}


def build_starting_oob(sim, path=DEFAULT_OOB_JSON):
    """Build every nation's starting OOB in the file. Returns {tag: [units made]}."""
    made = {}
    for tag, spec in sorted(load_oob(path).items()):
        if sim.nation_manager is not None and sim.nation_manager.get_nation(tag) is None:
            continue
        if sim.main_hq_for(tag) is not None:
            continue                        # it has an army already
        saved = random.getstate()
        random.seed(str(spec.get("seed", f"oob-{tag}")))
        try:
            made[tag] = _build_nation(sim, tag, spec)
        finally:
            random.setstate(saved)
    return made


def _build_nation(sim, tag, spec):
    by_key, made = {}, []
    group = sim._army_group_for(tag)
    army_id = group.id if group is not None else max(sim.armies or {0: None}) + 1
    for row in spec.get("units", []):
        location = int(row["location"])
        unit = create_unit(sim.armies, name=str(row["name"]), nation=tag, location=location, home=location,
                           army=army_id, soldiers=int(row.get("soldiers", 0)), type_of_unit=int(row.get("type", 1)),
                           leader_id=0, reserve=int(row.get("reserve", 0)), logistics=int(row.get("logistics", 0)),
                           suply=int(row.get("suply", 10)), status=int(row.get("status", 1)))
        army_id = unit.army
        for eq_id, count in sorted((row.get("equipment") or {}).items()):
            unit.add_equipment(int(eq_id), int(count))
        province = sim.game_map.get_province_object_by_id(location)
        if province is not None:
            province.units_in_here.append(unit.id)
            province.units_from_here.append(unit.id)
            province.add_soldiers(unit.soldiers)
        by_key[row.get("key") or unit.id] = unit
        made.append((unit, row.get("parent")))
    for unit, parent_key in made:
        parent = by_key.get(parent_key) if parent_key else None
        if parent is not None:
            parent.subordinate_units_ids.append(unit.id)
    main = sim.main_hq_for(tag)
    if main is not None:
        names = set(spec.get("attach", []))
        for unit in sorted(sim._all_units(), key=lambda u: str(u.id)):
            if unit.nation == tag and unit.name in names and sim.oob_parent(unit.id) is None and unit.id != main.id:
                main.subordinate_units_ids.append(unit.id)
    units = [unit for unit, _ in made]
    _officer_corps(sim, tag, units, int(spec.get("officers_spare", 0)))
    for unit in units:
        unit.calculate_logistics_value()
        unit.calculate_logistic_consumption()
        sim.update_leadership(unit)
    return units


def _posts(sim, unit):
    """Officers a unit takes besides its commander (a Main HQ takes its staff from the spares)."""
    if sim.main_hq_for(unit.nation) is unit:
        return 0
    if unit.type == 5:
        return max(1, round(sim.command_men(unit) / HQ_OFFICER_MEN))
    return max(1, round(int(unit.soldiers) / OFFICER_MEN))


def _officer_corps(sim, tag, units, spare):
    """Make the officers, rank them, and post a commander and officers to every unit."""
    needed = sum(1 + _posts(sim, u) for u in units) + spare
    people = sim.people_manager
    politics = getattr(sim, "politics", None)
    officers = []
    for _ in range(needed):
        home = random.choice(units).home
        name, family = people.random_name(tag, "m")
        person = people.create_person(name, family, random.randint(1845, 1884), random.randint(1, 12), tag, home,
                                      0, random.randint(50, 100), random.randint(10, 70), ARMY_TYPE,
                                      random.randint(1, 4))
        person.party_loyalty = random.randint(30, 90)
        _give_party(sim, politics, person)
        officers.append(person)
    for person_id, rank in ranks.pyramid_ranks(officers).items():
        ranks.set_rank(people.get_person(person_id), rank)
    free = sorted(officers, key=lambda p: (-(p.rank or 0), -p.skill_army, p.id))
    # Commanders first, the biggest commands first: the most senior officer whose rank fits.
    # The player leads their nation's Main HQ (set_player_job), but not in a state of fiefs,
    # where they head a family (statePolitics).
    leads = sim.player_nation == tag and sim.player_nation not in load_state_spec()
    player_main = sim.main_hq_for(tag) if leads else None
    for unit in sorted(units, key=lambda u: (-sim.required_rank(u), str(u.id))):
        if not free:
            break
        if unit is player_main:
            continue                         # the player leads it (simulation.set_player_job)
        needed_rank = sim.required_rank(unit)
        fits = [p for p in free if (p.rank or 0) >= needed_rank]
        leader = min(fits, key=lambda p: (p.rank or 0, -p.skill_army, p.id)) if fits else free[0]
        if (leader.rank or 0) < needed_rank:
            ranks.set_rank(leader, needed_rank)
        free.remove(leader)
        unit.set_unit_leader(leader.id)
        leader.Unit = unit.id
        leader.give_job(1)
    # Then the officers, juniors first, unit by unit.
    free.sort(key=lambda p: (p.rank or 0, p.id))
    for unit in sorted(units, key=lambda u: str(u.id)):
        for _ in range(_posts(sim, unit)):
            if not free:
                break
            sim._post_officer(unit, free.pop(0))
    # The rest join the Main HQ staff (fill_officer_pool does that for everyone free).


def _give_party(sim, politics, person):
    if politics is None:
        return
    state = politics.politics_of(person.nation) if hasattr(politics, "politics_of") else None
    if state is None or not state.parties:
        return
    province = sim.game_map.get_province_object_by_id(person.home)
    support = getattr(province, "party_support", {}) or {}
    parties = state.parties
    weights = [max(0.1, support.get(pid, 100 / len(parties))) for pid in parties]
    person.party = random.choices(parties, weights=weights)[0]
    person.faction = politics.pick_faction(person)
