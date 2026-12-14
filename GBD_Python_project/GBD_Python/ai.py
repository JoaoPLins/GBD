"""Decisions for everything the player doesn't control.

Every nation the player isn't playing gets a NationAI. Like the player, a
nation has two sides that decide separately:

    nation -> GovernmentAI -> decisions -> simulation
           -> ArmyAI       -> decisions -> simulation

The AI only *decides*: it acts through the same simulation calls the player's
UI uses (e.g. Simulation.set_logistics_hub), so the simulation stays the one
place where game state changes.
"""

from savegame import Saveable


class GovernmentAI(Saveable):
    """Government decisions: budget, goals, events, confidence (not built yet)."""
    SAVE_KIND = "government_ai"

    def save_key(self):
        return str(self.nation_ai.tag)

    def __init__(self, nation_ai):
        self.nation_ai = nation_ai

    def daily_decisions(self):
        pass


class ArmyAI(Saveable):
    """Army decisions: where to put logistics hubs and, at war, where to march (warAI.py)."""
    SAVE_KIND = "army_ai"

    def save_key(self):
        return str(self.nation_ai.tag)

    def __init__(self, nation_ai):
        self.nation_ai = nation_ai
        self.planner = None

    @property
    def simulation(self):
        return self.nation_ai.simulation

    @property
    def tag(self):
        return self.nation_ai.tag

    def daily_decisions(self):
        manager = self.simulation._get_logistics_manager(self.tag)
        if manager is None or manager.defers_to_root():
            # A state's army logistics are run by its parent nation (BRA runs RGS).
            return
        self.place_logistics_hubs(manager)
        self.wage_war()

    def commands_army(self):
        """The AI moves a root nation's army, unless the player commands it."""
        sim = self.simulation
        if sim._get_root_nation_tag(self.tag) != self.tag:
            return False                    # a state's units march with its parent nation's
        # A player in a state (RGS) leaves the rest of the parent's army (BRA) to the AI;
        # the war AI never moves the player's own units (WarPlanner.field_units).
        return sim.player_nation != self.tag

    def wage_war(self):
        if not self.commands_army():
            return None
        from warAI import WarPlanner
        if self.planner is None:
            self.planner = WarPlanner(self.simulation, self.tag)
        return self.planner.run()

    def place_logistics_hubs(self, manager):
        """Hubs at the capitals, at rail provinces with a civil industry (where trains
        load) and on the rail province nearest each unit (where trains unload)."""
        wanted = []
        for tag in manager.served_nation_tags():
            nation = self.simulation.nation_manager.get_nation(tag)
            capital_id = nation.return_capital_id_int() if nation is not None else None
            if capital_id is not None and manager._controls_land_province(capital_id):
                wanted.append(capital_id)
        for province_id in manager.suply_production:
            province = manager._get_province_object(province_id)
            if province is not None and province.hasRailroad and manager._controls_land_province(province_id):
                wanted.append(province_id)
        for unit in manager._iter_nation_units() or []:
            if getattr(unit, "type", None) == 4:
                continue
            hub_id = manager._nearest_controlled_rail_province(getattr(unit, "location", None))
            if hub_id is not None:
                wanted.append(hub_id)

        for province_id in wanted:
            if province_id in manager.logistics_hubs:
                continue
            province = manager._get_province_object(province_id)
            if province is None:
                continue
            province.set_logistic_hub(True)
            # Register the hub with the province's own nation (and through it, the parent).
            self.simulation.set_logistics_hub(province.controller, province_id, True)
            manager._debug(f"AI placed logistics hub in province {province_id}")


class NationAI(Saveable):
    SAVE_KIND = "nation_ai"

    def save_key(self):
        return str(self.tag)

    def __init__(self, tag, simulation):
        self.tag = tag
        self.simulation = simulation
        self.government = GovernmentAI(self)
        self.army = ArmyAI(self)

    def daily_decisions(self):
        self.government.daily_decisions()
        self.army.daily_decisions()


def create_nation_ais(simulation):
    """One NationAI for every nation the player isn't playing."""
    return {
        nation.tag: NationAI(nation.tag, simulation)
        for nation in simulation.nation_manager.get_all_nations()
        if nation.tag != simulation.player_nation and not getattr(nation, "offmap", False)
    }
