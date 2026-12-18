"""Equipment catalog loaded from CSV, and equipment stock in provinces and units."""
from equipment import DEFAULT_EQUIPMENT_CSV, load_equipment
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def write_csv(tmp_path, text):
    path = tmp_path / "equipment.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_game_equipment_csv_loads():
    equipment = load_equipment(DEFAULT_EQUIPMENT_CSV)
    mauser = equipment[1]
    assert mauser.name == "Mauser Model 1895"
    assert (mauser.country_prod, mauser.type, mauser.dd, mauser.ad, mauser.year) == ("BRA", 1, 5, 0, 1895)
    assert equipment[2].ad == 10  # Canet 75mm


def test_long_spreadsheet_headers_work(tmp_path):
    path = write_csv(tmp_path, (
        "id,country_prod,Name,type,DD (damage direct),AD (arty damage),image,year\n"
        "7,ARG,Test Gun,3,4,9,/art/placeholder.png,1900\n"
    ))
    item = load_equipment(path)[7]
    assert (item.name, item.dd, item.ad) == ("Test Gun", 4, 9)


def test_unfinished_rows_are_skipped(tmp_path, capsys):
    path = write_csv(tmp_path, (
        "id,country_prod,name,type,dd,ad,image,year\n"
        "1,BRA,Mauser Model 1895,1,5,0,/art/placeholder.png,1895\n"
        "5,URU,,,,,,\n"
        ",,,,,,,\n"
    ))
    equipment = load_equipment(path)
    assert list(equipment) == [1]
    assert "line 3" in capsys.readouterr().out


def test_duplicate_ids_are_an_error(tmp_path):
    path = write_csv(tmp_path, (
        "id,name\n"
        "1,A\n"
        "1,B\n"
    ))
    try:
        load_equipment(path)
    except ValueError as error:
        assert "used twice" in str(error)
    else:
        raise AssertionError("duplicate id was accepted")


def test_simulation_has_the_catalog(sim):
    assert sim.equipment_types[3].name == "Remington Rolling Block"


def test_unit_takes_equipment_from_its_province(sim):
    province = sim.game_map.get_province_object_by_id(1)
    province.add_equipment(1, 500)
    unit = sim._find_unit_by_id("unit3")  # Presidential Guard, in province 1

    assert sim.equip_unit_from_province(unit.id, 1, 300) == 300
    assert unit.equipment == {1: 300}
    assert province.equipment == {1: 200}

    # Only what the province holds can be taken.
    assert sim.equip_unit_from_province(unit.id, 1, 1000) == 200
    assert unit.equipment == {1: 500}
    assert province.equipment == {}


def test_unit_cannot_take_equipment_from_another_province(sim):
    elsewhere = sim.game_map.get_province_object_by_id(2)
    elsewhere.add_equipment(1, 500)
    unit = sim._find_unit_by_id("unit3")  # in province 1
    assert unit.take_equipment_from(elsewhere, 1, 100) == 0
    assert elsewhere.equipment == {1: 500}


def test_unknown_equipment_id_is_refused(sim):
    sim.game_map.get_province_object_by_id(1).add_equipment(99, 10)
    assert sim.equip_unit_from_province("unit3", 99, 10) == 0


def test_unit_can_hand_equipment_back(sim):
    province = sim.game_map.get_province_object_by_id(1)
    province.add_equipment(2, 4)
    unit = sim._find_unit_by_id("unit6")  # Artillery Regiment, in province 1
    sim.equip_unit_from_province(unit.id, 2, 4)
    assert unit.return_equipment_to(province, 2, 3) == 3
    assert unit.equipment == {2: 1}
    assert province.equipment == {2: 3}


def test_type_names_and_power():
    equipment = load_equipment(DEFAULT_EQUIPMENT_CSV)
    canet = equipment[2]
    assert canet.type_name == "Artillery"
    assert canet.power(3) == 12                       # direct fire: dd 4 x 3
    assert canet.power(3, artillery_fire=True) == 30  # from afar: ad 10 x 3


def test_da_header_means_artillery_damage(tmp_path):
    path = write_csv(tmp_path, "id,name,DD,DA\n1,Gun,2,7\n")
    assert load_equipment(path)[1].ad == 7


def test_add_equipment_on_a_unit(sim):
    unit = sim._find_unit_by_id("unit3")
    unit.add_equipment(1, 100)
    unit.add_equipment(1, 50)
    unit.add_equipment(4, 10)
    assert unit.equipment == {1: 150, 4: 10}


# --- Stock kept in buildings, starting stock CSV, stock overview -------------

from equipment import DEFAULT_EQUIPMENT_START_CSV, load_starting_equipment  # noqa: E402


def test_province_equipment_is_kept_in_a_building(sim):
    province = sim.game_map.get_province_object_by_id(1)  # Montevideo: has an army base
    province.add_equipment(1, 50)
    storage = province.equipment_storage_building()
    assert storage.building_type in (10, 5, 9)
    assert storage.equipment == {1: 50}
    assert province.equipment == {1: 50}


def test_province_without_storage_building_cannot_hold_equipment(sim):
    province = sim.game_map.get_province_object_by_id(1)
    province.buildings = [b for b in province.buildings if b.building_type not in (10, 5, 9, 1)]
    assert province.add_equipment(1, 50) == 0
    assert province.equipment == {}


def test_game_starting_equipment_csv(sim):
    applied = load_starting_equipment(sim.equipment_types, sim.armies, sim.game_map, DEFAULT_EQUIPMENT_START_CSV)
    assert applied == 17
    assert sim._find_unit_by_id("unit6").equipment == {1: 400, 2: 5}   # rifles and Canet guns
    assert sim._find_unit_by_id("unit4").equipment == {1: 1000}        # the RGS infantry
    assert sim.game_map.get_province_object_by_id(1).equipment == {1: 6495}

    uruguay = sim.equipment_stock("URU")
    assert uruguay[1] == {"units": 3400, "provinces": 6495, "total": 9895}
    assert uruguay[2]["units"] == 5 and uruguay[4]["units"] == 100
    # Argentina's arsenals: Buenos Aires and Bahia Blanca, and the states' own.
    assert sim.game_map.get_province_object_by_id(94).equipment == {14: 12000, 6: 30}
    assert sim.equipment_stock("ARG")[14]["provinces"] == 14000
    assert sim.game_map.get_province_object_by_id(73).equipment == {3: 1500}


def test_bad_starting_rows_are_skipped(sim, tmp_path, capsys):
    path = tmp_path / "equipment_start.csv"
    path.write_text(
        "equipment id,tag,unit id,province id,ammount\n"
        "99,URU,1,0,10\n"      # unknown equipment
        "1,BRA,1,0,10\n"       # unit1 is Uruguayan
        "1,URU,0,0,10\n"       # neither a unit nor a province
        "1,URU,1,1,10\n"       # both
        "1,URU,999,0,10\n"     # no such unit
        "1,URU,1,0,10\n",      # fine
        encoding="utf-8",
    )
    assert load_starting_equipment(sim.equipment_types, sim.armies, sim.game_map, path) == 1
    assert capsys.readouterr().out.count("skipping") == 5
    assert sim._find_unit_by_id("unit1").equipment == {1: 10}


# --- Arming units from the stores where they stand (combat.arm_units) -----------------------

def _raised(sim, nation, province_id, men, unit_type=1):
    from units import create_unit
    army = next(iter(sim.armies))
    return create_unit(sim.armies, name="Test Unit", nation=nation, location=province_id, home=province_id,
                       army=army, soldiers=men, type_of_unit=unit_type, leader_id=0, reserve=0, logistics=0,
                       suply=10, status=1)


def test_a_raised_unit_draws_the_best_rifles_where_it_stands(sim):
    buenos_aires = sim.game_map.get_province_object_by_id(94)
    buenos_aires.add_equipment(3, 500)          # Remingtons
    buenos_aires.add_equipment(14, 300)         # Mausers
    unit = _raised(sim, "ARG", 94, 600)
    assert sim.combat.armed_men(unit) == 0
    sim.combat.arm_units()
    assert unit.equipment == {14: 300, 3: 300}  # the Mausers first
    assert sim.combat.armed_men(unit) == 600
    sim.combat.arm_units()
    assert unit.equipment == {14: 300, 3: 300}  # nothing more once armed


def test_artillery_takes_guns_and_nobody_draws_from_enemy_stores(sim):
    buenos_aires = sim.game_map.get_province_object_by_id(94)
    buenos_aires.add_equipment(6, 30)
    buenos_aires.add_equipment(14, 1000)
    guns = _raised(sim, "ARG", 94, 400, unit_type=3)
    sim.combat.arm_units()
    assert guns.equipment.get(6) == 400 // 80 and guns.equipment.get(14) == 400
    intruder = _raised(sim, "URU", 94, 200)
    sim.combat.arm_units()
    assert intruder.equipment == {}


def test_militia_draw_rifles_from_their_province_after_the_army(sim):
    ba = sim.game_map.get_province_object_by_id(94)
    guard = next(u for u in sim._all_units() if u.location == 94 and u.type == 6)
    guard.equipment = {}
    for built in ba.buildings:
        built.equipment.clear()
    army = next(u for u in sim._all_units() if u.nation == "ARG" and u.type == 1)
    army.location, army.equipment = 94, {}
    ba.add_equipment(14, army.soldiers + 100)          # rifles for the army and 100 more
    sim.combat.arm_units()
    assert sim.combat.armed_men(army) == army.soldiers   # the army draws first
    assert sim.combat.armed_men(guard) == 100
    manager = next(m for m in sim.logistic_man if m.nation == "ARG")
    assert all(r["unit_id"] != guard.id for r in manager._generate_equipment_requests())
