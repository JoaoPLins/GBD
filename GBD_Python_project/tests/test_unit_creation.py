"""Creating a unit from the creation window: name, type and target size.

The unit starts with up to 100 of the province's recruits and keeps the
player's target size, which it fills while quartered at home.
"""
from GBD_Python.game import Game
from GBD_Python.provinces import Province

PROVINCE_ID = 14


class FakeMap:
    def __init__(self, province):
        self.province = province

    def get_province_by_id(self, province_id):
        return {"id": province_id, "name": "Canelones"} if province_id == PROVINCE_ID else None

    def get_province_object_by_id(self, province_id):
        return self.province if province_id == PROVINCE_ID else None


class FakeGraphics:
    def can_create_unit_in_selected_province(self, province, province_obj):
        return getattr(province_obj, "province_recruits", 0) > 0


def make_game(recruits=500):
    province = Province(PROVINCE_ID, "Canelones", "URU", "URU", 0, 0, 1)
    province.province_recruits = recruits
    game = Game.__new__(Game)  # skip pygame and map loading
    game.map = FakeMap(province)
    game.graphics = FakeGraphics()
    game.armies = {}
    game.nation = "URU"
    return game, province


def test_creates_named_unit_of_chosen_type_with_target_size():
    game, _ = make_game()

    unit, message = game.create_unit_in_province(PROVINCE_ID, "Canelones Rifles", 2, 400)

    assert unit is not None, message
    assert unit.name == "1st Canelones Rifles"  # national number goes in front
    assert unit.type == 2
    assert unit.soldiers == 100  # first draft of recruits
    assert unit.targetsize == 400  # fills to this at home
    assert unit.location == unit.home == PROVINCE_ID
    assert game.unit_selected == unit.id


def test_small_target_takes_only_what_it_needs():
    game, _ = make_game()
    unit, _ = game.create_unit_in_province(PROVINCE_ID, "Escort", 1, 40)
    assert unit.soldiers == 40
    assert unit.targetsize == 40


def test_logistics_units_get_wagons_others_do_not():
    game, _ = make_game()
    logistics, _ = game.create_unit_in_province(PROVINCE_ID, "Wagons", 4, 100)
    infantry, _ = game.create_unit_in_province(PROVINCE_ID, "Rifles", 1, 100)
    assert logistics.type == 4 and logistics.transport_H > 0
    assert infantry.transport_H == 0


def test_rejects_bad_target_and_empty_province():
    game, _ = make_game()
    unit, message = game.create_unit_in_province(PROVINCE_ID, "None", 1, 0)
    assert unit is None and "greater than 0" in message

    game, _ = make_game(recruits=0)
    unit, _ = game.create_unit_in_province(PROVINCE_ID, "None", 1, 100)
    assert unit is None
    assert game.armies == {}


def test_blank_name_gets_a_default():
    game, _ = make_game()
    unit, _ = game.create_unit_in_province(PROVINCE_ID, "   ", 1, 100)
    assert unit.name == "1st Canelones Unit"


def test_national_number_counts_up_and_is_never_reused():
    game, _ = make_game()
    names = [game.create_unit_in_province(PROVINCE_ID, "Rifles", 1, 10)[0].name for _ in range(4)]
    assert names == ["1st Rifles", "2nd Rifles", "3rd Rifles", "4th Rifles"]

    # Losing a unit doesn't free its number.
    army = next(iter(game.armies.values()))
    army.units.pop(next(iter(army.units)))
    assert game.create_unit_in_province(PROVINCE_ID, "Rifles", 1, 10)[0].name == "5th Rifles"


def test_numbering_starts_after_the_units_a_nation_already_has():
    game, _ = make_game()
    for _ in range(11):
        game.create_unit_in_province(PROVINCE_ID, "Old", 1, 10)
    fresh = make_game()[0]
    fresh.armies = game.armies  # 11 existing units, no counter yet
    assert fresh.peek_unit_number("URU") == 12
    assert fresh.create_unit_in_province(PROVINCE_ID, "New", 1, 10)[0].name == "12th New"
    assert fresh.peek_unit_number("ARG") == 1  # each nation counts its own


def test_ordinals():
    assert [Game.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111, 112)] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "101st", "111th", "112th"]


class FakePlayer:
    influence_points = 30


class FakePeople:
    def __init__(self, player):
        self.player = player

    def get_person(self, person_id):
        return self.player

    def get_player(self):
        return self.player


class FakeSimulation:
    def __init__(self, player):
        self.people_manager = FakePeople(player)

    @staticmethod
    def unit_creation_cost(target_size, type_of_unit):
        from GBD_Python.simulation import Simulation
        return Simulation.unit_creation_cost(None, target_size, type_of_unit)


def test_raising_a_unit_costs_influence():
    game, _ = make_game()
    player = FakePlayer()
    game.simulation = FakeSimulation(player)
    cost = game.simulation.unit_creation_cost(400, 1)
    assert cost == 5 + 400 // 50
    assert game.simulation.unit_creation_cost(400, 3) > cost          # artillery costs more
    unit, _ = game.create_unit_in_province(PROVINCE_ID, "Rifles", 1, 400)
    assert unit is not None and player.influence_points == 30 - cost
    unit, message = game.create_unit_in_province(PROVINCE_ID, "Rifles", 1, 1000)
    assert unit is None and "influence" in message
