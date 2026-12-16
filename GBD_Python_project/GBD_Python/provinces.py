import random

from equipment import add_stock, remove_stock
from savegame import Saveable

BUILDING_NAMES = {
    1: "Port", 2: "Shipyard", 3: "Civil industry", 4: "Farm", 5: "Army base", 6: "Airbase",
    7: "Military industry", 8: "Fuel industry", 9: "Fort", 10: "Warehouse", 11: "City center", 12: "Mine",
}

# Daily output of a level-1 building at 100% efficiency.
CIVIL_INDUSTRY_SUPLY = 8000
MILITARY_INDUSTRY_POINTS = 15000



class building(Saveable):
    def __init__(self,building_id,building_type,province_id):
        self.building_id = building_id
        self.building_type = building_type
        self.province_id = province_id
        self.health = 100
        self.repair_wait = 0      # days before repairs start after a battle (combat.py)
        self.production = random.randint(50,100) #this is the production effitiency of the building, it will be used to calculate productionlevel of the buidling will depend on the charcter but for now it is not implemented.
        self.charcter_id = 0 #this will be the id of the one managing this building, they will influence the production of the building and the province,and the loyalty as well. but for now it is not implemented.
        self.building_level = 1 #this is the level of the building, it will influence the production of the building and the province, but for now it is not implemented.
        
        self.soldier_capacity = 0
        self.storage_capacity = 0

        self.soldiers = 0 #this is the ammount of soldiers in the building, it will be used to calculate the recruitment and the defence of the province, but for now it is not implemented.
        self.ammo_storage = 0
        # Equipment kept in this building, by equipment id: {equipment_id: count}.
        self.equipment = {}
        # Military industry: points put toward each equipment id that don't yet make a whole piece.
        self.production_progress = {}
        self.suply_storage = 0
        # Economy (economy.py): who owns it (a person id; 0 the state), and what the army took
        # from it since the economy last paid: ammo points and {equipment_id: pieces}.
        self.owner_id = 0
        self.bill_ammo = 0
        self.bill_equipment = {}

        if self.building_type == 5 : 
            self.soldier_capacity= 1000 * self.building_level
            self.storage_capacity = 1000 * self.building_level

        elif self.building_type == 9:
            self.soldier_capacity = 500 * self.building_level
            self.storage_capacity = 1000 * self.building_level

        if self.building_type == 10:
            self.storage_capacity = 1000 * self.building_level
        
    def after_load(self, ctx=None):
        for name, value in (("owner_id", 0), ("bill_ammo", 0)):
            if not hasattr(self, name):
                setattr(self, name, value)
        if not hasattr(self, "bill_equipment"):
            self.bill_equipment = {}

    @property
    def name(self):
        return BUILDING_NAMES.get(self.building_type, f"Building {self.building_type}")

    def production_factor(self):
        # A shelled building makes less until it is repaired (combat.CombatManager.repair_buildings).
        return self.building_level * (self.production / 100) * (getattr(self, "health", 100) / 100)

    def military_output_points(self):
        """Military industry output per day, shared between ammo and equipment."""
        if self.building_type != 7:
            return 0
        return int(MILITARY_INDUSTRY_POINTS * self.production_factor())

    def produce_equipment(self, mix, equipment_types):
        """Turn this factory's equipment share of the day into pieces; returns {id: pieces made}.

        mix is {equipment_id: percent}. Points that don't yet make a whole piece carry over."""
        made = {}
        points = self.military_output_points()
        for equipment_id, percent in mix.items():
            item = equipment_types.get(equipment_id)
            if item is None or percent <= 0 or points <= 0:
                continue
            cost = max(1, item.cost)
            progress = self.production_progress.get(equipment_id, 0) + points * percent // 100
            pieces = progress // cost
            self.production_progress[equipment_id] = progress - pieces * cost
            if pieces:
                add_stock(self.equipment, equipment_id, pieces)
                made[equipment_id] = pieces
        return made

    def production_update(self, ammo_percent=100):
        # Keep production as a multiplier in [0.5, 1.0] with current random setup.
        production_factor = self.building_level * (self.production / 100)

        produced_food = 0
        produced_fuel = 0
        produced_suply = 0
        

        if self.building_type == 3:
            # civil industry produces province supply that is stored in this building
            produced_suply = int(8000 * production_factor)
        elif self.building_type == 4:
            # farm produces food directly
            produced_food = int(50 * production_factor)
        elif self.building_type == 7:
            # military industry: its ammo share of the day is stored in this building
            self.ammo_storage += self.military_output_points() * ammo_percent // 100
        elif self.building_type == 8:
            # fuel industry produces fuel directly
            produced_fuel = int(500 * production_factor)


        return produced_food, produced_fuel, produced_suply

    def recruitment(self):
        #this might change. 
        production_factor = self.building_level * (self.production / 100)
        if self.building_type == 5:
            # army base provides daily recruit capacity
            produced_recruits = int(100 * production_factor)
            return produced_recruits
        return 0
    
    def return_building_type(self):
        '''
        this is where we calculate the effects of the building on the province.
        it will be expanded after the first alpha but currently it is this: 
        0  → NONE (this place is empty.)
        1  → PORT (size of ships/ammount of ships that you have)
        2  → SHIPYARD (to be implemented later)
        3  → INDUSTRY
        4  → FARM
        5  → ARMYBASE (size of possible units in this place + allow creation of units. does not take in consideration reserve units, although units with no quarters will suffer penalties to ORG.)
        6  → AIRBASE (will be there but not yet implemented)
        7  → M.INDUSTRY
        8  → F.INDUSTRY
        9  → Fort (costs money but gives defences and quarter space.)
        10 → warehouse (stores stuff)
        11 → city center
        12 → mine (gives fuel)
        '''
        if self.building_type == 1:
            #port
            pass
        elif self.building_type == 2:
            #shipyard
            pass
        elif self.building_type == 3:
            #civil industry
            pass
        elif self.building_type == 4:
            #farm
            pass
        elif self.building_type == 5:
            #armybase
            pass
        elif self.building_type == 6:
            #airbase
            pass
        elif self.building_type == 7:
            #military industry
            pass
        elif self.building_type == 8:
            #fuel industry
            pass
        elif self.building_type == 9:
            #fort
            pass
        elif self.building_type == 10:
            #warehouse 
            pass
        elif self.building_type == 11:
            #city center 
            pass
        elif self.building_type == 12:
            #mine 
            pass

class Province(Saveable):
    SAVE_KIND = "province"

    def save_key(self):
        return str(self.province_id)

    def __init__(self,province_id,name,owner,controller,iswater,iscoastal,terrain):
        
        #comes from mapdata 
        self.province_id = province_id
        self.name = name
        self.owner = owner
        self.controller = controller
        self.iswater = iswater
        self.iscoastal = iscoastal
        self.terrain = terrain
        #-------------------------------#

        #comes from population.csv
        self.population = 0
        
        #comes from nations.py
        self.iscapital = 0

        #means the ammount of buildings it fits, currently it takes a set value from the terrain type, with the exception that capitals that are 6. 0->0 1 -> 4 2 -> 3  3 -> 2 4 -> 1 
        self.size = 0
        #stores the buildings in this, and uses to run operations on them. 
        self.buildings = []

        #THIS WILL BE DONE LATER 
        self.hasRailroad = False

        #currently if it is a costal one it is considered to have a port. will work on it later.
        self.hasPort = False

        #store the future id of the railroad that goes through this province, if it has one.
        self.railid = []

        #thie first time this value is calculated its after the province adds buildings... then it will be set to the ammount of buildings. after that the player will be able to improve this and then be able to improve buildings( also this value is taken to calculate the desirable population and give a future bonus for the speed)
        self.infrastructure = 0

        #this value is calculated by the level the buildings (warehouse + Mindustry + port + armybase + fort )
        self.maxsuply = 0
        self.suply = 0
        self.target_suply = 0
        # Ammo the logistics planner keeps stockpiled here (trains bring it up to this).
        self.target_ammo = 0

        #self explanatory; 
        self.fuel = 0
        self.food = 0
        self.ammo = 0
        # Ammo brought in by trains and columns, kept outside the buildings' own stores.
        self.ammo_depot = 0

        #here its just for calculating the recruitment ammount; this is broken, gonna implement differently. 
        self.units_in_here = []
        self.units_from_here = []
        self.units_recrinting_here = []

        #ammount of possible recuits 
        self.province_recrutable = 0
        self.province_recruits = 100
        
        #number of soldiers in the province( active and reserve)
        self.province_soldiers = 0
        
        #number of deaths by war. this will be used to calculate the population loyalty. and statistics.
        self.province_deaths = []

        self.logistic_hub = False

        # What the military industry makes besides ammo: {equipment_id: percent of output}.
        self.equipment_production = {}

        # Economy (economy.py): supply and food made here by privately owned buildings and not
        # yet taken (fresh), and what the army took of it since the economy last paid (bill).
        self.fresh_suply = 0
        self.fresh_food = 0
        self.bill_suply = 0
        self.bill_food = 0

    def after_load(self, ctx=None):
        for name in ("fresh_suply", "fresh_food", "bill_suply", "bill_food"):
            if not hasattr(self, name):
                setattr(self, name, 0)

    # --- Military production mix ---------------------------------------------
    # equipment_production is {equipment_id: percent}; ammo gets what's left of 100%.

    @property
    def ammo_production_percent(self):
        return max(0, 100 - sum(self.equipment_production.values()))

    def set_equipment_production(self, equipment_id, percent):
        """Set an equipment's share of military output; ammo gives or takes the difference.
        The share is capped so the total never goes above 100%. Returns the share set."""
        current = self.equipment_production.get(equipment_id, 0)
        percent = max(0, min(int(percent), current + self.ammo_production_percent))
        if percent:
            self.equipment_production[equipment_id] = percent
        else:
            self.equipment_production.pop(equipment_id, None)
        return percent

    def military_output_points(self):
        return sum(b.military_output_points() for b in self.buildings)

    # Militia at home are fed by home: farms first, then what the town spares, then a share of
    # the province's industrial supply (taken from the stock the army would otherwise get).
    TOWN_FEEDS_PER_PERSON = 0.001       # a town of 20,000 keeps 20 guards fed
    MILITIA_SUPLY_SHARE = 0.05          # of the daily civil industry output

    def daily_food_estimate(self):
        """Food the province's farms make in a day."""
        return sum(int(50 * b.production_factor()) for b in self.buildings if b.building_type == 4)

    def daily_town_food(self):
        """Rations the townsfolk can spare for their own militia each day."""
        return int(int(self.population or 0) * self.TOWN_FEEDS_PER_PERSON)

    def daily_militia_suply(self):
        """Supply from local industry that can go to the militia each day."""
        made = sum(int(CIVIL_INDUSTRY_SUPLY * b.production_factor()) for b in self.buildings if b.building_type == 3)
        return int(made * self.MILITIA_SUPLY_SHARE)

    def militia_upkeep(self):
        """Men a day the province can feed as militia: (farms, town, industry, total)."""
        farms, town, industry = self.daily_food_estimate(), self.daily_town_food(), self.daily_militia_suply()
        return farms, town, industry, farms + town + industry

    def daily_production_estimate(self, equipment_types):
        """What this province makes in a day: supply, ammo, and pieces per equipment id."""
        points = self.military_output_points()
        equipment = {}
        for equipment_id, percent in self.equipment_production.items():
            item = equipment_types.get(equipment_id)
            if item is not None:
                equipment[equipment_id] = points * percent / 100 / max(1, item.cost)
        return {
            "suply": sum(int(CIVIL_INDUSTRY_SUPLY * b.production_factor()) for b in self.buildings if b.building_type == 3),
            "ammo": points * self.ammo_production_percent // 100,
            "equipment": equipment,
        }

    def sim_update(self, equipment_types=None):
        #this is where we will update the province day tick, it will calculate the the new suply, the new fuel and food, and so on. 
        #first check the production of the buildings.
        produced_food = 0
        produced_fuel = 0
        produced_suply = 0
        recruits = 0

        private_food = 0
        private_suply = 0
        ammo_percent = self.ammo_production_percent
        for building in self.buildings:
            food_gain, fuel_gain, suply_gain  = building.production_update(ammo_percent)
            if getattr(building, "owner_id", 0):
                private_food += food_gain
                private_suply += suply_gain
            if equipment_types and self.equipment_production:
                building.produce_equipment(self.equipment_production, equipment_types)
            produced_food += food_gain
            produced_fuel += fuel_gain
            produced_suply += suply_gain

            recruits += building.recruitment()

            #this didn't work. 
            #for unit in self.units_recrinting_here:
            #    if unit.return_soldiers_target_delta() > 0:
            #        # If the unit still needs soldiers, try to recruit.
            #        building_recruits = building.recruitment()
            #        #this is not working but uh maybe I gonna end up with that twice?
            #        unit.add_soldiers(building_recruits)
            #        self.province_soldiers += building_recruits
            #        self.province_recrutable -= building_recruits
            
        
            

        self.food += produced_food
        self.fuel += produced_fuel
        if self.province_recrutable >= self.province_recruits + recruits:
            self.province_recruits += recruits
        

        # Province totals are derived from building storage.
        self.ammo = sum(b.ammo_storage for b in self.buildings) + int(getattr(self, "ammo_depot", 0) or 0)
        self.suply += produced_suply
        self.spoil_excess_suply()
        # What private owners made is theirs until the army takes it (and pays: economy.py).
        self.fresh_suply = max(0, min(int(self.suply), int(getattr(self, "fresh_suply", 0) or 0) + private_suply))
        self.fresh_food = max(0, min(int(self.food), int(getattr(self, "fresh_food", 0) or 0) + private_food))

    # Share of the supply above storage capacity that spoils each day (whole numbers: 1 in 20 = 5%).
    SUPLY_SPOIL_DIVISOR = 20

    def spoil_excess_suply(self):
        """Supply above what the province's buildings can store slowly spoils.

        Provinces may hold more than their capacity, but the extra degrades,
        which makes it worth keeping big stockpiles in well-built rear provinces.
        Returns the amount lost.
        """
        self.calculate_max_suply()
        excess = self.suply - self.maxsuply
        if excess <= 0:
            return 0
        lost = max(1, excess // self.SUPLY_SPOIL_DIVISOR)
        self.suply -= lost
        return lost
            

    def define_population(self,population):
        self.population = population    

    def load_extra_data(self):
        #this is where the we get the extra data from the province and calculate the new values. for loading a new map
        self.calculate_size()
        self.Generate_starting_buildings()
        self.infrastructure = self.size
        self.calculate_max_suply()
        self.set_starting_recruitable()

    def set_starting_recruitable(self):
        self.province_recrutable = self.population // 100

    def add_soldiers(self, soldiers):
        self.province_soldiers += soldiers
        self.province_recruits -= soldiers

    def kill_soldiers(self, soldiers):
        self.province_soldiers -= soldiers
    
    def take_ammo(self, amount):
        """Take up to amount of ammo, from the depot first and then the buildings' stores;
        returns what was taken."""
        depot = int(getattr(self, "ammo_depot", 0) or 0)
        taken = min(depot, max(0, int(amount)))
        self.ammo_depot = depot - taken
        for building in self.buildings:
            if taken >= amount:
                break
            stored = int(getattr(building, "ammo_storage", 0) or 0)
            take = min(stored, amount - taken)
            if take > 0:
                building.ammo_storage = stored - take
                taken += take
                if getattr(building, "owner_id", 0):
                    building.bill_ammo = int(getattr(building, "bill_ammo", 0) or 0) + take
        self.ammo = sum(int(getattr(b, "ammo_storage", 0) or 0) for b in self.buildings) + self.ammo_depot
        return taken

    def add_ammo(self, amount):
        """Ammo delivered to the province goes to its depot."""
        amount = max(0, int(amount))
        self.ammo_depot = int(getattr(self, "ammo_depot", 0) or 0) + amount
        self.ammo = int(getattr(self, "ammo", 0) or 0) + amount
        return amount

    def transfer_suply(self, suply):
        """Supply taken out of the province (by units, trains, columns, ships). What private
        owners made here is billed to the army (economy.py)."""
        self.suply -= suply
        self._bill("suply", suply)

    def take_food(self, amount):
        """Take up to amount of the province's food; returns what was taken."""
        taken = min(max(0, int(amount)), max(0, int(getattr(self, "food", 0) or 0)))
        self.food -= taken
        self._bill("food", taken)
        return taken

    def _bill(self, what, amount):
        fresh = int(getattr(self, f"fresh_{what}", 0) or 0)
        billed = min(fresh, max(0, int(amount)))
        if billed > 0:
            setattr(self, f"fresh_{what}", fresh - billed)
            setattr(self, f"bill_{what}", int(getattr(self, f"bill_{what}", 0) or 0) + billed)

    def calculate_max_suply(self):
        #this is where we calculate the max suply of the province based on the buildings it has. (lvls will mutiply the value by the level)
        self.maxsuply = 0
        for building in self.buildings:
            if building.building_type == 1:
                #port
                self.maxsuply += 1000
            elif building.building_type == 2:
                #shipyard
                self.maxsuply += 500
            elif building.building_type == 3:
                #civil industry
                self.maxsuply += 300
            elif building.building_type == 4:
                #farm
                self.maxsuply += 200
            elif building.building_type == 5:
                #armybase
                self.maxsuply += 400
            elif building.building_type == 6:
                #airbase
                self.maxsuply += 300
            elif building.building_type == 7:
                #military industry
                self.maxsuply += 500
            elif building.building_type == 8:
                #fuel industry
                self.maxsuply += 400
            elif building.building_type == 9:
                #fort
                self.maxsuply += 200
            elif building.building_type == 10:
                #warehouse 
                self.maxsuply += 3000
            elif building.building_type == 11:
                #city center 
                self.maxsuply += 1000
            elif building.building_type == 12:
                #mine 
                self.maxsuply += 500

    def Generate_starting_buildings(self):
        
        if self.iscapital == 1:
            self.add_building(0,11)
            self.add_building(1,5)
            self.add_building(2,3)
            self.add_building(3,7)
            #lmao this is wrong
            if self.iscoastal == 1:
                self.add_building(4,1)
                #self.add_building(5,2) # this is the shipyard, but it is not implemented yet.
        else:
            # Generate random buildings for non-capital provinces based on population
            if self.population > 35000:
                self.add_building(0,11)  # City Center
                self.add_building(1,3)  # Civil Industry
                if self.iscoastal == 1:
                    self.add_building(2,1)  # Port
                if self.size > 3:
                    for size in range(self.size -3 ):
                        self.add_building(2 + size, random.choice([3, 4, 5, 7, 8, 10]))
            else:
                for size in range(self.size):
                    self.add_building(size, random.choice([ 4, 5, 9, 10]))  # Random building

    def add_building(self,building_slot,building_type):
        #add the new building to the province.
        self.buildings.append(building(building_slot,building_type,self.province_id))
    

    def set_capital(self):
        self.iscapital = 1
    
    def calculate_size(self):
        #I remember thisnow but I'm not sure yet what this was for max building slots 
        #capital has the max
        if self.iscapital == 1:
            self.size = 6
        #nothing on water    
        elif self.iswater == 1:
            self.size = 0
        #plains is 5
        elif self.terrain == 1:
            self.size = 5
        #hills is 4
        elif self.terrain == 2:
            self.size = 4
        #mountains is 3
        elif self.terrain == 3:
            self.size = 3
        else:
            self.size = 3

    def return_target_suply(self):
        return self.target_suply
    
    def set_target_suply(self, target_suply):
        self.target_suply = target_suply

    def set_target_ammo(self, target_ammo):
        self.target_ammo = max(0, int(target_ammo))

    def return_buildings(self):
        return self.buildings
    
    def return_suply(self):
        return self.suply
    
    def add_suply(self,suply_amount):
        
        self.suply += suply_amount

    # Equipment is kept in buildings; the province's stock is the total of its buildings.
    EQUIPMENT_STORAGE_PREFERENCE = (10, 5, 9, 1)  # warehouse, army base, fort, port (its sheds)

    @property
    def equipment(self):
        """All equipment stored in this province's buildings: {equipment_id: count}."""
        total = {}
        for built in self.buildings:
            for equipment_id, count in built.equipment.items():
                total[equipment_id] = total.get(equipment_id, 0) + count
        return total

    def equipment_storage_building(self):
        """The building new equipment goes into: a warehouse, else an army base, else a fort,
        else a port's sheds (weapons landed from ships)."""
        for building_type in self.EQUIPMENT_STORAGE_PREFERENCE:
            for built in self.buildings:
                if built.building_type == building_type:
                    return built
        return None

    def add_equipment(self, equipment_id, count):
        """Store equipment in the province's storage building; returns how many were stored
        (0 if the province has no warehouse, army base or fort to keep it in)."""
        storage = self.equipment_storage_building()
        if storage is None:
            return 0
        return add_stock(storage.equipment, equipment_id, count)

    def remove_equipment(self, equipment_id, count):
        """Take up to count out of the province's buildings; returns how many were taken."""
        taken = 0
        for built in self.buildings:
            if taken >= count:
                break
            got = remove_stock(built.equipment, equipment_id, count - taken)
            taken += got
            if got and built.building_type == 7 and getattr(built, "owner_id", 0):
                # Fresh from a private arms works: the army pays for it (economy.py).
                bill = getattr(built, "bill_equipment", None)
                if bill is None:
                    bill = built.bill_equipment = {}
                bill[equipment_id] = bill.get(equipment_id, 0) + got
        return taken

    def set_logistic_hub(self, enabled=True):
        self.logistic_hub = bool(enabled)

    def clear_logistic_hub(self):
        self.logistic_hub = False

    def is_logistic_hub(self):
        return self.logistic_hub

    