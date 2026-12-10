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
