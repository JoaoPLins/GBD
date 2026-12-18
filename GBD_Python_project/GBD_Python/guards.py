"""Guards: militia units placed around the map at game start, one per populated province
that has none, sized by what it can feed every day (farms, the town, local industry). At home they eat the province's food (Unit.eats_local_food).
Simulation puts every militia of a nation under its Home Army HQ."""

from units import create_unit

GUARD_MIN_POPULATION = 10000
GUARD_SHARE = 0.003            # most of the population under arms as guards
GUARD_MIN = 10                 # a province that can't feed this many gets none
GUARD_NATION_TYPES = ("nation", "state", "province")
GUARD_SUPLY_DAYS = 5
MILITIA = 6


def guard_size(province):
    """As many men as the province can feed every day (farms, town, local industry),
    up to GUARD_SHARE of its people. 0 when that's under GUARD_MIN."""
    population = int(getattr(province, "population", 0) or 0)
    feeds = province.militia_upkeep()[3] if hasattr(province, "militia_upkeep") else int(population * GUARD_SHARE)
    men = min(int(population * GUARD_SHARE), feeds)
    return men if men >= GUARD_MIN else 0


def _army_for(armies, nation_tag):
    for group_id, group in armies.items():
        if getattr(group, "nation", None) == nation_tag:
            return group_id
    numeric = [k for k in armies if isinstance(k, int)]
    return (max(numeric) + 1) if numeric else f"{nation_tag}_army"


def place_guard_units(armies, game_map, nation_manager):
    """Add a guard to every province of a real nation with GUARD_MIN_POPULATION people and no
    militia from there yet, and link it to the province. Returns the units."""
    guarded = {u.home for group in armies.values() for u in group.units.values() if getattr(u, "type", None) == MILITIA}
    placed = []
    provinces = getattr(game_map, "provinceObjects", None) or []
    provinces = provinces.values() if isinstance(provinces, dict) else provinces
    for province in sorted(provinces, key=lambda p: p.province_id):
        nation = nation_manager.get_nation(province.owner) if province.owner else None
        if nation is None or nation.type not in GUARD_NATION_TYPES:
            continue
        population = int(getattr(province, "population", 0) or 0)
        if population < GUARD_MIN_POPULATION or province.province_id in guarded:
            continue
        soldiers = guard_size(province)
        if not soldiers:
            continue
        unit = create_unit(armies, name=f"{province.name} Guard", nation=nation.tag, location=province.province_id,
                           home=province.province_id, army=_army_for(armies, nation.tag), soldiers=soldiers,
                           type_of_unit=MILITIA, leader_id=0, reserve=0, logistics=0,
                           suply=soldiers * GUARD_SUPLY_DAYS, status=1)
        province.units_in_here.append(unit.id)
        province.units_from_here.append(unit.id)
        province.province_soldiers += soldiers      # guards are raised already, recruits stay
        guarded.add(province.province_id)
        placed.append(unit)
    return placed
