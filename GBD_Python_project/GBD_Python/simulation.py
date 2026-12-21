from gamePaths import PROJECT_DIR
import json
import threading
import time
from pathlib import Path
import heapq
import random

from people import PeopleManager
from ai import create_nation_ais
from equipment import load_equipment
from nations import Nation
from politics import PoliticsManager, War
from events import EventManager, Event, EventOption
from combat import CombatManager
from equipmentLogistics import EquipmentLogisticsMixin
from diplomacy import DiplomacyManager
from morale import MoraleManager
from prisoners import PrisonManager
from incursions import IncursionManager
from navy import NavyManager
from economy import EconomyManager
from shipLogistics import ShipLogisticsMixin
from troopMoves import TroopMovesMixin
from startingOOB import build_starting_oob
from commandRights import CommandRightsMixin
from commanderSchemes import CommanderSchemesMixin
from commanderInitiative import CommanderInitiativeMixin
from commanderGraft import CommanderGraftMixin
from coups import CoupsMixin
from coupStrike import CoupStrikeMixin
from junta import JuntaMixin
from aiCoups import AiCoupsMixin
from statePolitics import StatePoliticsMixin, load_state_spec
from borderWar import BorderWarMixin
from fiefRivalry import FiefRivalryMixin
from stateCrisis import StateCrisisMixin
from stateNavy import StateNavyMixin
from warGoals import WarGoalsMixin
from aiDemobilize import AiDemobilizeMixin
import unitSpeed
import logisticsLog
from guards import place_guard_units
import lifecycle
import ranks
from units import UnitGroup, create_unit
from savegame import Saveable

# Appointing or relieving a commander is something your character does: it costs action points.
COMMAND_CHANGE_AP = 1
APPOINTED_OPINION = 10
RELIEVED_OPINION = -20
# Raising a unit costs influence: UNIT_IP_BASE + target size / UNIT_IP_PER_MEN, x1.5 for artillery.
# Officers: one per OFFICER_MEN men in a unit (HQs: per HQ_OFFICER_MEN men commanded).
OFFICER_MEN = 100
HQ_OFFICER_MEN = 200
OFFICER_INFLUENCE = 1         # a commander's influence per officer under him
OFFICER_OPINION = 5           # an officer's opinion of his commander
OFFICER_REQUEST_CHANCE = 0.5  # a month, for a commander short of officers
HOME_ARMY_HQ_NAME = "Home Army HQ"
MILITARY_BUILDING_TYPES = (5, 6, 9)    # army base (quarters), airbase, fort
BUILDING_COMMAND_SHARE = 2             # a building's soldiers count this many times less than a unit's
COMMISSION_IP = 20                     # influence to commission someone with no job
# Province targets (province panel, Logistics window): how much one - or + changes a
# province's supply or ammo target. Raising or lowering a target costs nothing.
TARGET_STEPS = {"suply": 500, "ammo": 1000}   # a - or + on a province's target
COMMISSION_OPINION = -15               # what the officer corps thinks of a bought commission
RANKS_RISE_IP = 10                     # influence to raise a soldier to lieutenant
RANKS_RISE_OPINION = -5                # the academy men look down on him
RANKS_RISE_GRATITUDE = 15              # he owes the one who raised him
RANKS_RISE_MIN_SOLDIERS = 50           # a unit this small has no veteran to spare
HQ_ACTION_CHANCE = 0.5                 # a month an NPC HQ commander looks over their command
HQ_DISLIKE = -15                       # opinion of a commander below which they want them out
HQ_DEFY_LOYALTY = 30                   # below this loyalty they replace even the player's appointees
MEDDLE_OPINION = -10                   # the player changed a commander under their HQ
MEDDLE_OFFICER_OPINION = -5            # ... or an officer
MEDDLE_TRUST = 40                      # an HQ commander who likes the player this much doesn't mind
UNIT_IP_BASE = 5
UNIT_IP_PER_MEN = 50
UNIT_IP_TYPE_FACTOR = {3: 1.5}

PLAYER_CHARACTERS_JSON = PROJECT_DIR / "QgizFiles" / "player_characters.json"

# A civil war rising: the smallest volunteer unit a rebel province raises.
RISING_MIN_SOLDIERS = 100
RISING_SUPPLY_DAYS = 3
# Rebels live off the land: each day a province they hold feeds this much supply per inhabitant,
# shared by every rebel unit in it. A big army in one province goes hungry; spread out, it eats.
FORAGE_PER_PERSON = 0.05
SUPPLY_COLUMN_SIZE = 200        # men an AI HQ raises a supply column to
SUPPLY_COLUMN_MIN_RECRUITS = 50
SUPPLY_COLUMN_UNITS = 4         # an AI HQ keeps about one column per this many units under it
SUPPLY_COLUMN_COOLDOWN_DAYS = 14
HUNGRY_DAYS = 2                 # a unit with less than this many days of supply is undersupplied
RESERVE_RATION_DAYS = 3        # units dip into a province's target stockpile only to keep this many days
# A rebel province flips at the rising if the party controls it or has this much support.
REBEL_SUPPORT_TO_FLIP = 60
# Every month a rising holds a province, this share of the party's supporters there volunteers.
VOLUNTEER_RATE = 0.003

class Simulation(TroopMovesMixin, CommandRightsMixin, CommanderSchemesMixin, CommanderInitiativeMixin,
				 CommanderGraftMixin, CoupsMixin, CoupStrikeMixin, JuntaMixin, AiCoupsMixin, StatePoliticsMixin,
				 BorderWarMixin, FiefRivalryMixin, StateCrisisMixin, StateNavyMixin, WarGoalsMixin, AiDemobilizeMixin, threading.Thread, Saveable):
	"""Background simulation loop running independently from render framerate."""
	SAVE_KIND = "sim"
	NOT_SAVED = {
		**{name: "threading.Thread internals; the thread is the running game's, not the save's"
		   for name in vars(threading.Thread())},
		"_state_lock": "a threading.RLock: belongs to the running game",
		"_stop_event": "threading.Event for shutting the thread down",
		"_pause_event": "threading.Event; the pause state is saved as $extra.paused",
		"on_player_nation_changed": "callback into the UI (set by Game)",
		"debug_sink": "callback into the debug console",
		"equipment_types": "static catalog from equipment.csv, loaded by every new game",
		"_feud_unit_cache": "fiefRivalry's hourly cache of who fights for which lord",
	}

	def save_key(self):
		return "sim"

	def save_extra(self):
		return {"paused": self.is_paused()}

	def load_extra(self, extra, ctx):
		if extra.get("paused"):
			self.pause()
		else:
			self.resume()

	def after_load(self, ctx):
		# A save from before the economy: owners, wealth and treasuries are set up as in a new game.
		if getattr(self, "economy", None) is None:
			self.economy = EconomyManager(self)
			self.economy.setup()

	def __init__(self, nation_manager, game_map, armies, trains=None, tick_seconds: float = 1.0, speed_multiplier: float = 1.0, equipment_types=None, player_nation="URU"):
		super().__init__(daemon=True)
		# {equipment_id: EquipmentType} from equipment.csv; loaded here if the caller didn't.
		self.equipment_types = equipment_types if equipment_types is not None else load_equipment()
		self.nation_manager = nation_manager
		self.game_map = game_map
		self.armies = armies
		self.trains = trains or {}
		self.logistic_man = []
		self.logistic_get = {}

		# One simulation tick represents one in-game hour.
		self.tick_seconds = max(0.01, float(tick_seconds))
		self.speed_multiplier = max(0.0, float(speed_multiplier))

		self.tick_count = 0
		self.current_hour = 0
		self.current_day = 1
		self.current_month = 1
		self.current_year = 1904 #this gonna be changed to be loaded from the simulation 
		self.start_date = (1904, 1, 1)  # (year, month, day)
		
		self.moviment_list = []
		self.moviment_time = []
		self.train_moviment_list = []
		self.train_moviment_time = []
		self.combat_list = []
		# [unit_id, ticks_remaining] — units waiting to enter Moving status
		self.mobilization_queue = []
		self.suply_list = []

		#load player
		self.player_nation = player_nation or "URU"
		self.player_home = 1 #this will be relevant after.  

		self.people_manager = PeopleManager()
		self.people_manager.nation_languages = {
			nation.tag: nation.extra.get("language", "es") for nation in self.nation_manager.get_all_nations()
		}
		self.create_player_character()
		self._people_generated = False
		self.generate_people()
		self.wars = []
		self.on_player_nation_changed = None   # set by Game: called with the new tag
		self.debug_sink = None                 # set by the debug console: called with (kind, tag, text)
		self.politics = PoliticsManager(self).load()
		self.politics.load_province_support(self.game_map)
		self.politics.setup_people(self.people_manager, self.game_map)
		self.assign_ranks()
		self.events = EventManager(self)
		self.set_player_job()
		self.guards = place_guard_units(self.armies, self.game_map, self.nation_manager)
		self.starting_oob()
		self._build_home_army()
		self.starter_jobs()
		# The navies find their captains and admirals among those the army hasn't posted yet.
		self.navy = NavyManager(self).load()
		self.navy.assign_crews()
		self.navy.build_hq_units()
		# Armies that aren't in starting_units.json (Argentina's): made after everything else so
		# the other units keep their ids, and rolled on their own seed (startingOOB.py).
		built = build_starting_oob(self)
		if self.player_nation in built:
			self.set_player_job()
		self.fill_officer_pool()
		self._fit_player_rank()
		# The legislatures are elected and the cabinets named once the navy has its officers
		# (the Marina names the navy minister).
		self.politics.setup_government()
		# Brazil's states as fiefs (statePolitics.py): families, lords, lieges and the assembly.
		self.setup_state_politics()
		for unit in self._all_units():
			if hasattr(unit, "officers"):         # tests may use stand-in units
				self.update_leadership(unit)
		self.start_logistics()
		self.combat = CombatManager(self)
		self.combat.issue_basic_load(self._all_units())
		self.morale = MoraleManager(self)
		self.prisons = PrisonManager(self)
		self.incursions = IncursionManager(self)
		self.demobilizing = {}          # unit id -> status it takes when it reaches home (demobilize)
		self.path_refusal = None        # why the last pathing() call found no route, for the player
		self.diplomacy = DiplomacyManager(self).load()
		# Owners, wealth and treasuries: after the people, the navy's merchant ships and the units.
		self.economy = EconomyManager(self)
		self.economy.setup()
		self.nation_ais = create_nation_ais(self)

		self.debug_logistics()


		self.Suply_tick = False #daily supply ticks happen at 6
		self._last_logistics_planning_day = None

		self._stop_event = threading.Event()
		self._pause_event = threading.Event()
		# Reentrant so a whole tick (or a whole UI frame) can hold it while the
		# smaller locked sections inside still work. Use `state_lock` from other threads.
		self._state_lock = threading.RLock()

	@property
	def state_lock(self):
		"""Lock to hold while reading or changing shared game state from another thread."""
		return self._state_lock

	def run(self) -> None:
		"""Main simulation loop based on monotonic time."""
		next_tick_time = time.monotonic()

		while not self._stop_event.is_set():
			if self._pause_event.is_set() or self.speed_multiplier <= 0.0:
				time.sleep(0.02)
				next_tick_time = time.monotonic()
				continue

			tick_interval = self.tick_seconds / self.speed_multiplier
			now = time.monotonic()

			if now >= next_tick_time:
				# Hold the lock for the whole tick so the UI never sees a half-finished hour.
				with self._state_lock:
					self._advance_one_tick()
				next_tick_time += tick_interval

				# If delayed, recover smoothly without executing an excessive burst.
				if now - next_tick_time > tick_interval:
					next_tick_time = now + tick_interval
			else:
				time.sleep(min(0.01, next_tick_time - now))

	def _advance_one_tick(self) -> None:
		"""Advance simulation by one in-game hour."""
		run_daily_province_tick = False
		with self._state_lock:
			self.tick_count += 1
			# Time representation
			self.current_hour += 1
			if self.current_hour >= 24:
				self.current_hour = 0
				self.current_day += 1
				run_daily_province_tick = True
				self.daily_player_posting()           # the Main HQ answers to the War ministry
				self.daily_staff_hqs()                # no HQ left without a commander (coups)
				self.daily_commanders()               # glory, truces, leaks, reports (commanderInitiative)
				self.daily_state_politics()           # influence from fiefs (statePolitics)
				self.daily_border()                   # the war across the border (borderWar)
				self.daily_rivalry()                  # raids between feuding lords (fiefRivalry)
				self.daily_war_goals()                # the government's goals and confidence (warGoals)
				self.daily_ai_demobilization()        # armies go home after a war (aiDemobilize)
				if self.current_day % 7 == 0:
					self._weekly_hq_logistics()
				if self.current_day > 30:
					self.people_manager.update_month()
					lifecycle.monthly_tick(self)
					self.politics.monthly_tick()
					self.diplomacy.monthly_tick()
					self._monthly_ranks()
					self._monthly_officers()
					self._monthly_hq_commanders()
					self.monthly_player_posting()
					self.monthly_provocations()
					self.monthly_commanders()             # truces, graft (commanderInitiative, commanderGraft)
					self.monthly_coup()                   # a plot's exposure (coups)
					self.monthly_junta()                  # a coup government's support (junta)
					self.monthly_ai_coups()               # the officers' own plots (aiCoups)
					self.monthly_state_politics()         # heirs, posts, fealty, the state's election
					self.monthly_border()                 # smuggling, patrols, the family's stance
					self.monthly_rivalry()                # feuds, heirless fiefs, boss posts (fiefRivalry)
					self.monthly_state_crisis()           # tension, risings, the plot, succession
					self.monthly_state_navy()             # the squadron a family won
					self.events.monthly_tick()
					self.prisons.monthly_tick()
					self.incursions.monthly_tick()
					self._monthly_volunteers()
					economy = getattr(self, "economy", None)
					if economy is not None:
						economy.monthly_tick()
					self.current_day = 1
					self.current_month += 1
					if self.current_month > 12:
						self.current_month = 1
						self.current_year += 1

			# Daily supply tick happens once per day at 06:00.
			self.Suply_tick = (self.current_hour == 6)

			# - self.game_map
			# - self.nation_manager
			# - self.armies

		if run_daily_province_tick:
			self.game_map.run_daily_province_simulation(self.equipment_types)
			self.politics.daily_tick()
			with self._state_lock:
				self.morale.daily_tick()
				self.diplomacy.daily_tick()
				self.incursions.daily_tick()
				economy = getattr(self, "economy", None)
				if economy is not None:
					economy.daily_tick()

		self._process_mobilization()
		self.hourly_orders()                      # stalled and lost orders (commanderSchemes)
		self._process_movements()
		self._process_train_movements()
		navy = getattr(self, "navy", None)
		if navy is not None:
			with self._state_lock:
				navy.hourly_tick()
				self.sea_moves_tick()
		economy = getattr(self, "economy", None)
		if economy is not None:
			with self._state_lock:
				economy.hourly_tick()
		self.Unit_spotting()
		self.hourly_coup()                        # a coup must win within a day (coups)
		self.hourly_leaks()                       # commanders telling the enemy where we are
		with self._state_lock:
			self.combat.tick()
		self.Unit_tick()
		self.train_tick()
		self.Autonumous_logi()

	#this might require a name change
	def _process_mobilization(self) -> None:
		"""Tick down mobilization delays and promote units to Moving status when ready."""
		with self._state_lock:
			unit_ids = [entry[0] for entry in self.mobilization_queue if entry]

		for unit_id in unit_ids:
			with self._state_lock:
				idx = next((i for i, e in enumerate(self.mobilization_queue) if e and e[0] == unit_id), None)
				if idx is None:
					continue
				self.mobilization_queue[idx][1] -= 1
				if self.mobilization_queue[idx][1] <= 0:
					del self.mobilization_queue[idx]
					unit = self._find_unit_by_id(unit_id)
					if unit is not None:
						unit.status = 3
						unit.counter = 0

	def _get_capital_province_ids(self):
		"""Collect all valid capital province IDs from loaded nations."""
		capital_ids = set()
		if self.nation_manager is None:
			return capital_ids
 
		for nation in self.nation_manager.get_all_nations():
			capital_id = nation.return_capital_id_int()
			if capital_id is not None:
				capital_ids.add(capital_id)

		return capital_ids

	def _get_province_owner_tag(self, province_id):
		"""Return province owner tag for nation assignment, or None when unavailable."""
		province = self.game_map.get_province_by_id(province_id)
		if province is not None:
			owner = province.get("owner")
			if owner:
				return owner

		province_obj = self.game_map.get_province_object_by_id(province_id)
		if province_obj is not None:
			owner = getattr(province_obj, "owner", None)
			if owner:
				return owner

		return None

	def create_player_character(self, json_path=None):
		"""The player's person (always person 1): a placeholder from player_characters.json for their
		nation, or a random officer, until character creation exists."""
		path = Path(json_path) if json_path else PLAYER_CHARACTERS_JSON
		spec = {}
		if path.exists():
			with open(path, encoding="utf-8") as handle:
				spec = (json.load(handle).get("characters") or {}).get(self.player_nation) or {}
		gender = str(spec.get("gender", "m"))
		first_name, family_name = self.people_manager.random_name(self.player_nation, gender)
		home = int(spec.get("home", self.player_home) or self.player_home)
		self.player_home = home
		person = self.people_manager.create_player(
			spec.get("name", first_name), spec.get("family", family_name),
			int(spec.get("born", 1866)), int(spec.get("month", 1)), self.player_nation, home,
			int(spec.get("party", 0) or 0), int(spec.get("loyalty", 100)), int(spec.get("influence", 50)), 1, 0)
		person.gender = gender
		person.title = str(spec.get("title", ""))
		person.rank = ranks.rank_from_title(person.title)
		person.bio = str(spec.get("bio", ""))
		person.faction = int(spec.get("faction", 0) or 0)
		self.player_start_party = (int(spec.get("party", 0) or 0), person.faction)   # for statePolitics
		person.party_loyalty = int(spec.get("party_loyalty", 80))
		person.action_points = float(spec.get("action_points", 3))
		person.influence_points = float(spec.get("influence_points", 25))
		person.leads_faction = bool(spec.get("leads_faction", False))
		person.workethic = int(spec.get("workethic", person.workethic))
		skills = spec.get("skills") or {}
		for key, attr in (("army", "skill_army"), ("politics", "skill_politics"),
						  ("admin", "skill_admin"), ("engineer", "skill_engineer")):
			if key in skills:
				setattr(person, attr, int(skills[key]))
		return person

	def generate_people(self):
		"""Startup seeding: 100 in capitals, then one person per 1,000 inhabitants of each province (0.1%)."""
		if self._people_generated:
			return

		capital_ids = self._get_capital_province_ids()

		for capital_id in capital_ids:
			if self.game_map.get_province_object_by_id(capital_id) is None:
				continue
			nation_tag = self._get_province_owner_tag(capital_id)
			self.people_manager.generate_people(location=capital_id, nation=nation_tag, ammount=100)

		for province in getattr(self.game_map, "provinceObjects", []):
			population = getattr(province, "population", 0) or 0
			try:
				population = int(population)
			except (TypeError, ValueError):
				population = 0

			ammount = population // 1000
			if ammount > 0:
				nation_tag = getattr(province, "owner", None) or self._get_province_owner_tag(province.province_id)
				self.people_manager.generate_people(location=province.province_id, nation=nation_tag, ammount=ammount)

		self._people_generated = True

	def _find_unit_by_id(self, unit_id):
		"""Find a unit object across all armies by unit ID."""
		for army in self.armies.values():
			unit = army.get_unit(unit_id)
			if unit is not None:
				return unit
		return None

	def _find_main_hq_unit_for_nation(self, nation_tag):
		"""Return the first Main HQ unit found for a specific nation tag."""
		if not nation_tag:
			return None

		for army in self.armies.values():
			for unit in army.units.values():
				if getattr(unit, "nation", None) != nation_tag:
					continue
				if str(getattr(unit, "name", "")).strip().lower() == "main hq":
					return unit

		return None

	def _find_train_by_id(self, train_id):
		if train_id is None:
			return None
		return self.trains.get(str(train_id))

	def _movement_ticks_for_unit(self, unit) -> int:
		"""Hours of marching for one province: cavalry rides faster, guns and wagons are slower
		(unitSpeed)."""
		return unitSpeed.step_hours(unit)

	def _find_movement_index(self, unit_id):
		for idx, movement in enumerate(self.moviment_list):
			if movement and movement[0] == unit_id:
				return idx
		return None

	def _find_timer_index(self, unit_id):
		for idx, timer_entry in enumerate(self.moviment_time):
			if timer_entry and timer_entry[0] == unit_id:
				return idx
		return None

	def _train_movement_ticks_for_train(self, train) -> int:
		speed_value = getattr(train, "speed", 1)
		#gonna have to touch on this later
		try:
			speed_value = float(speed_value)
		except (TypeError, ValueError):
			speed_value = 1.0
		if speed_value <= 0:
			return 16
		return max(1, int(round(16.0 / speed_value)))

	def _find_train_movement_index(self, train_id):
		for idx, movement in enumerate(self.train_moviment_list):
			if movement and movement[0] == str(train_id):
				return idx
		return None

	def _find_train_timer_index(self, train_id):
		for idx, timer_entry in enumerate(self.train_moviment_time):
			if timer_entry and timer_entry[0] == str(train_id):
				return idx
		return None

	MARCH_HOURS = 8      # moveunit: hours on the road before a rest
	REST_HOURS = 6

	def route_info(self, unit_id):
		"""Where a unit is going, for the map: {"path": [here, next, ..., destination],
		"progress": share of the current step done (0-1), "eta": hours to arrive,
		"mobilizing": hours before it sets off}. None when it has no route."""
		with self._state_lock:
			movement_idx = self._find_movement_index(unit_id)
			timer_idx = self._find_timer_index(unit_id)
			unit = self._find_unit_by_id(unit_id)
			if movement_idx is None or unit is None:
				return None
			path = list(self.moviment_list[movement_idx])[1:]
			if not path or path[0] != unit.location:
				path = [unit.location] + path
			if len(path) < 2:
				return None
			step = self._movement_ticks_for_unit(unit)
			left = self.moviment_time[timer_idx][1] if timer_idx is not None else step
			progress = max(0.0, min(1.0, 1 - left / max(1, step)))
			mobilizing = next((e[1] for e in self.mobilization_queue if e and e[0] == unit_id), 0)
			marching = left + (len(path) - 2) * step
			counter = getattr(unit, "counter", 0) or 0
			if getattr(unit, "status", None) == 4:
				resting_left, done = self.REST_HOURS - counter, 0
			else:
				resting_left, done = 0, counter if getattr(unit, "status", None) == 3 else 0
			rests = (done + marching) // self.MARCH_HOURS
			eta = mobilizing + resting_left + marching + rests * self.REST_HOURS
			return {"path": path, "progress": progress, "eta": int(eta), "mobilizing": int(mobilizing)}

	def _process_movements(self) -> None:
		"""Tick movement countdowns for all queued units."""
		with self._state_lock:
			unit_ids = [entry[0] for entry in self.moviment_time if entry]

		for unit_id in unit_ids:
			self.moveunit(unit_id)

	def _process_train_movements(self) -> None:
		"""Tick movement countdowns for all queued trains."""
		with self._state_lock:
			train_ids = [entry[0] for entry in self.train_moviment_time if entry]

		for train_id in train_ids:
			self.movetrain(train_id)


	def set_speed(self, multiplier: float) -> None:
		"""Set simulation speed multiplier (0 pauses progression)."""
		with self._state_lock:
			self.speed_multiplier = max(0.0, float(multiplier))

	def get_speed(self) -> float:
		with self._state_lock:
			return self.speed_multiplier

	def nation_label(self, tag):
		nation = self.nation_manager.get_nation(tag) if tag else None
		return getattr(nation, "name", None) or str(tag)

	def announce_war(self, war, text, title="War declared"):
		"""Any war that starts, or a nation that enters one, stops the game: a popup tells the
		player who went to war with whom and why (the message bar keeps it too)."""
		log = self.__dict__.setdefault("war_announcements", [])
		log.append((f"{self.current_day} {self.current_month}/{self.current_year}", getattr(war, "id", 0), title, text))
		del log[:-40]
		self.__dict__.setdefault("player_messages", []).append(f"{title}: {text}")
		events = getattr(self, "events", None)
		if events is None or not hasattr(events, "offer"):
			self.pause()
			return
		event = Event(id=f"war_declared_{getattr(war, 'id', 0)}_{len(log)}", title=title, text=text,
					  nation=self.player_nation, options=[EventOption("Understood")])
		events.offer(event, self.player_nation)

	def pause(self) -> None:
		self._pause_event.set()

	def resume(self) -> None:
		self._pause_event.clear()

	def toggle_pause(self) -> bool:
		"""Toggle pause state. Returns True if paused after toggle."""
		if self._pause_event.is_set():
			self._pause_event.clear()
			return False
		self._pause_event.set()
		return True

	def is_paused(self) -> bool:
		return self._pause_event.is_set()

	def stop(self) -> None:
		self._stop_event.set()

	def get_state_snapshot(self) -> dict:
		"""Return thread-safe counters for UI/debug display."""
		with self._state_lock:
			return {
				"tick_count": self.tick_count,
				"current_hour": self.current_hour,
				"current_day": self.current_day,
				"current_month": self.current_month,
				"current_year": self.current_year,
				"speed_multiplier": self.speed_multiplier,
				"paused": self._pause_event.is_set(),
			}

	def moveunit(self, unit_id):
		"""Advance one queued movement step for a unit when timer reaches zero."""
		with self._state_lock:
			timer_idx = self._find_timer_index(unit_id)
			movement_idx = self._find_movement_index(unit_id)

			if timer_idx is None or movement_idx is None:
				return False

			unit = self._find_unit_by_id(unit_id)
			if unit is None:
				del self.moviment_list[movement_idx]
				del self.moviment_time[timer_idx]
				return False

			# Resting phase (status 4): count 6 ticks then resume moving
			if unit.status == 4:
				unit.counter += 1
				# Rest costs no extra supply: the daily meal already uses the marching rate.
				if unit.counter >= 6:
					unit.counter = 0
					unit.status = 3
				return False

			# Only process movement when status is Moving (3)
			if unit.status != 3:
				return False

			# Count moving ticks; after 8, force a rest
			unit.counter += 1
			if unit.counter >= 8:
				unit.counter = 0
				unit.status = 4
				return False

			# Decrement per-province-step timer
			self.moviment_time[timer_idx][1] -= 1
			if self.moviment_time[timer_idx][1] > 0:
				return False

			# Step to next province
			movement = self.moviment_list[movement_idx]
			if len(movement) <= 1:
				del self.moviment_list[movement_idx]
				del self.moviment_time[timer_idx]
				unit.status = 1
				unit.counter = 0
				self._demobilized_home(unit)
				return False

			next_province_id = movement[1]
			if getattr(unit, "type", None) == 4 and next_province_id in self.blocked_for(unit.nation):
				# A supply column won't march into enemy-held land: stop; its order finds another way.
				del self.moviment_list[movement_idx]
				del self.moviment_time[timer_idx]
				unit.status = 1
				unit.counter = 0
				return False
			if unit.is_spotted():
				for spotter_id in list(unit.return_spoted_by()):
					unit_looking = self._find_unit_by_id(spotter_id)
					if unit_looking is None:
						if spotter_id in unit.spoted_by:
							unit.spoted_by.remove(spotter_id)
						continue
					if unit_looking.location == next_province_id:
						pass   # marching into the spotter: combat.CombatManager.find_battles opens the battle
					elif unit.location == unit_looking.location:
						print("unit see the other unit running away")
					else:
						unit_looking.pop_the_unit_from_unit_spoted(unit.id)
						if unit_looking.id in unit.spoted_by:
							unit.spoted_by.remove(unit_looking.id)
						print(f"{unit_looking.name} no longer spots {unit.name} after it moved to province {next_province_id}.")
				for aspoted in unit.units_spoted:
					theUnit = self._find_unit_by_id(aspoted)
					if theUnit is None:
						continue
					if theUnit.location == next_province_id:
						pass   # combat.CombatManager.find_battles opens the battle
					elif theUnit.location == unit.location:
						print(f"{unit.name} is still spotting {theUnit.name} after it moved to province {next_province_id} running away.")
					else:
						unit.pop_the_unit_from_unit_spoted(aspoted)
						if unit.id in theUnit.spoted_by:
							theUnit.spoted_by.remove(unit.id)
						print(f"{unit.name} no longer spots {theUnit.name} after it moved to province {next_province_id}.")

			unit.location = next_province_id
			del movement[1]

			if len(movement) == 1:
				del self.moviment_list[movement_idx]
				del self.moviment_time[timer_idx]
				unit.status = 1
				unit.counter = 0
				self._demobilized_home(unit)
			else:
				self.moviment_time[timer_idx][1] = self._movement_ticks_for_unit(unit)

			return True

	def movetrain(self, train_id):
		"""Advance one queued movement step for a train when timer reaches zero."""
		with self._state_lock:
			timer_idx = self._find_train_timer_index(train_id)
			movement_idx = self._find_train_movement_index(train_id)

			if timer_idx is None or movement_idx is None:
				return False

			train = self._find_train_by_id(train_id)
			if train is None:
				del self.train_moviment_list[movement_idx]
				del self.train_moviment_time[timer_idx]
				return False

			if getattr(train, "status", 0) != 1:
				return False

			self.train_moviment_time[timer_idx][1] -= 1
			if self.train_moviment_time[timer_idx][1] > 0:
				return False

			movement = self.train_moviment_list[movement_idx]
			if len(movement) <= 1:
				del self.train_moviment_list[movement_idx]
				del self.train_moviment_time[timer_idx]
				train.status = 0
				train.route = []
				return False

			next_province_id = movement[1]
			if next_province_id in self.blocked_for(getattr(train, "nation", None)):
				# The line ahead fell to the enemy: stop here; its order finds another way or fails.
				del self.train_moviment_list[movement_idx]
				del self.train_moviment_time[timer_idx]
				train.status = 0
				train.route = []
				return False
			train.location = next_province_id
			del movement[1]

			# Train-unit coupling intentionally disabled for now.

			if len(movement) == 1:
				del self.train_moviment_list[movement_idx]
				del self.train_moviment_time[timer_idx]
				train.status = 0
				train.route = []
			else:
				train.route = movement[1:]
				self.train_moviment_time[timer_idx][1] = self._train_movement_ticks_for_train(train)

			return True
	
	def get_unit_by_location(self, province_id):
		"""Return list of units currently located in the specified province."""
		units_in_province = []
		for army in self.armies.values():
			for unit in army.units.values():
				if unit.location == province_id:
					units_in_province.append(unit)
		return units_in_province

	def _get_root_nation_tag(self, nation_tag):
		"""Return the top-level nation tag for a nation/substate chain."""
		if not nation_tag or self.nation_manager is None:
			return nation_tag

		current_tag = nation_tag
		visited = set()
		while current_tag and current_tag not in visited:
			visited.add(current_tag)
			nation = self.nation_manager.get_nation(current_tag)
			if nation is None or not nation.parent:
				return current_tag
			current_tag = nation.parent

		return nation_tag

	def _same_side(self, unit_a, unit_b):
		return self._get_root_nation_tag(unit_a.nation) == self._get_root_nation_tag(unit_b.nation)

	def _spot_units_in_province(self, spotter, province_id, spotting_index):
		#spotting_index: 0 for nearby provinces, 1 for same province (higher chance)
		units_in_province = self.get_unit_by_location(province_id)
		for unit in units_in_province:
			if unit.id == spotter.id or self._same_side(unit, spotter) or unit.id in spotter.units_spoted:
				if unit.id in spotter.units_spoted:
					roll = random.randint(0,100)
					add = (spotter.return_spotting(spotting_index)+roll) // 10 
					spotter.edit_spotQuality_from_unit_id(unit.id, add)
				continue
			print(f"{spotter.name} is attempting to spot {unit.name} in province {province_id}...")	
			spotting_power = spotter.return_spotting(spotting_index)
			spot_chance = (spotting_power + unit.visibility)//2
			if random.randint(0, 100) < spot_chance:
				spotter.units_spoted.append(unit.id)
				spotter.unitCurrentSpoting += 1
				spotter.spotting_quality.append(1)
				unit.spoted_by.append(spotter.id)
				print(f"{spotter.name} spotted {unit.name} in province {province_id}! (chance {spot_chance}%)")
				

	def spotting(self, spotter, province_id):
		# First check for units in the same province.
		self._spot_units_in_province(spotter, province_id, 1)

		# Now check for units in nearby provinces.
		province = self.game_map.get_province_by_id(province_id)
		if not province:
			return

		for nearby_province_id in province.get("nearby_provinces", []):
			self._spot_units_in_province(spotter, nearby_province_id, 0)

	def _get_nearby_province_objects(self, province_id):
		"""Return nearby provinces as Province objects for the given province id."""
		province_data = self.game_map.get_province_by_id(province_id)
		if not province_data:
			return []

		nearby_objects = []
		for nearby_id in province_data.get("nearby_provinces", []):
			province_obj = self.game_map.get_province_object_by_id(nearby_id)
			if province_obj is not None:
				nearby_objects.append(province_obj)

		return nearby_objects

	def drawable_suply(self, province, unit):
		"""Supply a unit may take from a province: what's above the province's target, or, from
		the reserve, only enough to keep RESERVE_RATION_DAYS of rations. A target is a stockpile
		the player wants kept, not a store for units to fill their wagons from."""
		stock = max(0, int(province.return_suply()))
		target = max(0, int(getattr(province, "target_suply", 0) or 0))
		above = max(0, stock - target)
		short = max(0, unit.ration_reserve(days=RESERVE_RATION_DAYS) - int(getattr(unit, "suply", 0) or 0))
		return max(above, min(stock, short))

	def _get_richest_supply_province(self, province_objects):
		"""Return the province object with the highest available supply."""
		richest = None
		highest_supply = -1
		for province_obj in province_objects:
			if province_obj is None:
				continue
			suply_amount = province_obj.return_suply()
			if suply_amount > highest_supply:
				highest_supply = suply_amount
				richest = province_obj
		return richest

	def Unit_spotting(self):
		for army in self.armies.values():
			for unit in army.units.values():
				unit.update_spotting()
				self.spotting(unit, unit.location)

	def Unit_tick(self):
		for army in self.armies.values():
			for unit in army.units.values():
				self.unit_simulation(unit.id)

	def train_tick(self):
		for train in self.trains.values():
			self.train_simulation(train.id)

	def unit_simulation(self, unit_id):
		unit = self._find_unit_by_id(unit_id)
		if unit is None:
			return
		province = self.game_map.get_province_object_by_id(unit.location)
		if province is None:
			return
		# Keep logistics capacity current as soldier count and transport assets change.
		unit.calculate_logistics_value()
		nearby_provinces = self._get_nearby_province_objects(unit.location)
		nearby_has_supply = any(p.return_suply() > 0 for p in nearby_provinces)
		unit_home = unit.return_home()
		if unit_home == unit.location:
			if unit.soldiers < unit.targetsize:
				if unit.status == 2 or unit.status == 13:
					if province.province_recruits > 100:
						unit.add_soldiers(100)
						province.add_soldiers(100)
		
		marching = unit.status == 3 or (unit.status == 4 and self._find_movement_index(unit.id) is not None)
		unit.calculate_logistic_consumption(marching=marching)

		if unit.eats_local_food():
			# Militia at home live off the province's food; they draw no army supply.
			pass
		elif province.return_suply() > 0:
			#for now it won't take into account other units in the same province... to change this to let the player set prioririties or home priority.
			unit.calculate_logistic_request()
			take = min(unit.suply_request, self.drawable_suply(province, unit), unit.free_suply_capacity())
			if unit.type == 4:
				# A logistics unit only takes its own rations from a province; cargo is
				# loaded by its assignment, so it never soaks back up what it just unloaded.
				take = min(take, max(0, unit.ration_reserve(days=3) - unit.suply))
			if take > 0:
				unit.add_suply(take)
				province.transfer_suply(take)
		
		elif unit.has_logistics_capacity() and nearby_has_supply and unit.type != 4:
			# Part of the unit goes to a neighbouring province to fetch supply with its wagons/trucks.
			max_delivery = unit.calculate_logistic_request_nextProvince()
			unit.calculate_logistic_request()
			source_province = self._get_richest_supply_province(nearby_provinces)

			if source_province is not None and unit.suply_request > 0 and max_delivery > 0:
				delivery_amount = min(max_delivery, self.drawable_suply(source_province, unit), unit.suply_request,
									  unit.free_suply_capacity())
				if delivery_amount > 0 and self.Suply_tick:
					logisticsLog.log(f"Unit {unit.name} is requesting {delivery_amount} supply from nearby province {source_province.province_id}.")
					unit.add_suply(delivery_amount)
					source_province.transfer_suply(delivery_amount)
		

		if self.Suply_tick:
			if unit.eats_local_food():
				self._feed_from_local_food(unit, province)
			elif self.forages(unit, province):
				self._forage(unit, province)
			else:
				unit.use_suply()

		if unit.status == 11:
			# Mobilizing needs supply on hand, but only costs the normal daily meal.
			if unit.suply > 0:
				unit.mobilize(10*province.infrastructure)
		#think this is it for now correct?

	

	def _feed_from_local_food(self, unit, province):
		"""Daily meal at home: the province's food stock, then what the town spares today, then
		the province's supply stock; whatever is still missing comes from the unit's own supply."""
		needed = max(0, int(unit.suply_consumption))
		if hasattr(province, "take_food"):
			from_food = province.take_food(needed)
		else:
			from_food = min(needed, max(0, int(getattr(province, "food", 0) or 0)))
			province.food -= from_food
		needed -= from_food
		if needed and hasattr(province, "daily_town_food"):
			day = (self.current_year, self.current_month, self.current_day)
			if getattr(province, "_town_food_day", None) != day:
				province._town_food_day = day
				province.town_food_left = province.daily_town_food()
			from_town = min(needed, province.town_food_left)
			province.town_food_left -= from_town
			needed -= from_town
		if needed:
			from_stock = min(needed, max(0, int(getattr(province, "suply", 0) or 0)))
			if hasattr(province, "transfer_suply"):
				province.transfer_suply(from_stock)
			else:
				province.suply -= from_stock
			needed -= from_stock
		unit.use_suply(needed)

	def forages(self, unit, province):
		"""Rebel units live off the land in provinces their side holds."""
		if province is None or province.controller != getattr(unit, "nation", None):
			return False
		nation = self.nation_manager.get_nation(unit.nation) if self.nation_manager is not None else None
		return nation is not None and nation.type == "rebel"

	def _forage(self, unit, province):
		"""Daily meal from the countryside; whatever it can't give comes from the unit's own supply."""
		day = (self.current_year, self.current_month, self.current_day)
		if getattr(province, "_forage_day", None) != day:
			province._forage_day = day
			province.forage_left = int(int(getattr(province, "population", 0) or 0) * FORAGE_PER_PERSON)
		needed = max(0, int(unit.suply_consumption))
		from_land = min(needed, province.forage_left)
		province.forage_left -= from_land
		unit.use_suply(needed - from_land)

	def producible_equipment(self, nation_tag):
		"""Equipment a nation's factories can make: made by it or its parent nation, and invented by now."""
		tags = {nation_tag, self._get_root_nation_tag(nation_tag)}
		return [
			item for item in sorted(self.equipment_types.values(), key=lambda e: e.id)
			if item.can_be_produced_by(tags, self.current_year)
		]

	def set_equipment_production(self, province_id, equipment_id, percent):
		"""Set the share (0-100%) of a province's military industry spent on one equipment;
		ammo gets the rest. Refused for equipment the province's controller can't make.
		Returns the share actually set."""
		province = self.game_map.get_province_object_by_id(province_id)
		if province is None:
			return 0
		allowed = {item.id for item in self.producible_equipment(province.controller)}
		if int(equipment_id) not in allowed:
			return province.equipment_production.get(int(equipment_id), 0)
		with self._state_lock:
			return province.set_equipment_production(int(equipment_id), percent)

	def equipment_stock(self, nation_tag):
		"""A nation's equipment: {equipment_id: {"units": n, "provinces": n, "total": n}}.

		"units" is what its units carry; "provinces" is what is stored in the buildings
		of the provinces it controls."""
		stock = {}

		def add(equipment_id, where, count):
			entry = stock.setdefault(equipment_id, {"units": 0, "provinces": 0, "total": 0})
			entry[where] += count
			entry["total"] += count

		for army in self.armies.values():
			for unit in army.units.values():
				if unit.nation == nation_tag:
					for equipment_id, count in unit.equipment.items():
						add(equipment_id, "units", count)
		for province in getattr(self.game_map, "provinceObjects", []):
			if province.controller == nation_tag:
				for equipment_id, count in province.equipment.items():
					add(equipment_id, "provinces", count)
		return stock

	def equip_unit_from_province(self, unit_id, equipment_id, count):
		"""Hand count of equipment_id from the province's stock to a unit standing in it.

		Returns how many were moved (less than asked if the province holds fewer)."""
		equipment_id = int(equipment_id)
		if equipment_id not in self.equipment_types:
			print(f"Unknown equipment id {equipment_id}.")
			return 0
		unit = self._find_unit_by_id(unit_id)
		if unit is None:
			return 0
		province = self.game_map.get_province_object_by_id(unit.location)
		with self._state_lock:
			return unit.take_equipment_from(province, equipment_id, count)

	def train_simulation(self, train_id):
		train = self._find_train_by_id(train_id)
		if train is None:
			return
		province = self.game_map.get_province_object_by_id(train.location)
		if province is None:
			return

		# Trains on a logistics assignment are loaded/unloaded by the assignment itself;
		# the hand-set Loading/Unloading statuses below are for trains the player runs.
		if self.is_train_reserved(train.id):
			if self.Suply_tick:
				train.train_usage()
			return

		if train.status == 3 :
			if province.return_suply() > 0:
				
				if 1000 < province.suply:
					train.loading_suply(1000)
					province.transfer_suply(1000)
				else:
					train.loading_suply(province.suply)
					province.transfer_suply(province.suply)
		
		if train.status == 4:
			if train.suply > 0:
				province.add_suply(train.unloading_suply(1000))

		if train.status == 0:
			if train.health < 80:
				train.update_status(5)

		if train.status == 5:
			train.repair()

		if self.Suply_tick:
			train.train_usage()
		

				
		
		

	# --- Order of battle -------------------------------------------------------

	def oob_parent(self, unit_id):
		"""The unit this one is under, or None."""
		for unit in self._all_units():
			if unit_id in (getattr(unit, "subordinate_units_ids", None) or []):
				return unit
		return None

	def oob_children(self, unit):
		children = []
		for child_id in getattr(unit, "subordinate_units_ids", None) or []:
			child = self._find_unit_by_id(child_id)
			if child is not None:
				children.append(child)
		return children

	def oob_tree(self, nation_tag):
		"""[(unit, depth)] for a nation, parents before their units; units under nobody are roots."""
		units = [u for u in self._all_units() if u.nation == nation_tag]
		ids = {u.id for u in units}
		has_parent = set()
		for unit in units:
			has_parent.update(c for c in (unit.subordinate_units_ids or []) if c in ids)
		roots = [u for u in units if u.id not in has_parent]
		roots.sort(key=lambda u: (str(u.name).strip().lower() != "main hq", str(u.name)))
		rows, seen = [], set()

		def walk(unit, depth):
			if unit.id in seen:
				return
			seen.add(unit.id)
			rows.append((unit, depth))
			for child in self.oob_children(unit):
				if child.nation == nation_tag:
					walk(child, depth + 1)

		for root in roots:
			walk(root, 0)
		return rows

	def _oob_descendant_ids(self, unit):
		found, stack = set(), list(self.oob_children(unit))
		while stack:
			child = stack.pop()
			if child.id in found:
				continue
			found.add(child.id)
			stack.extend(self.oob_children(child))
		return found

	def attach_unit(self, unit_id, parent_id, by=None):
		"""Put a unit under another unit of its nation. by: the person doing it (the player: within
		what they command, commandRights). Returns (ok, message)."""
		unit = self._find_unit_by_id(unit_id)
		parent = self._find_unit_by_id(parent_id) if parent_id else None
		if unit is None:
			return False, "No such unit."
		if parent_id and parent is None:
			return False, "No such unit to attach to."
		if by is not None and getattr(by, "Personality", None) == 0 and self._same_country_as_player(unit):
			refusal = self.command_refusal(unit, "reorganize", parent)
			if refusal:
				return False, refusal
		if parent is not None:
			if parent.id == unit.id:
				return False, "A unit can't command itself."
			if parent.nation != unit.nation:
				return False, "Units of another nation."
			if parent.id in self._oob_descendant_ids(unit):
				return False, f"{parent.name} is already under {unit.name}."
		with self._state_lock:
			old = self.oob_parent(unit.id)
			if old is not None:
				old.subordinate_units_ids.remove(unit.id)
			if parent is not None:
				parent.subordinate_units_ids.append(unit.id)
		if parent is None:
			return True, f"{unit.name} now answers to nobody."
		return True, f"{unit.name} placed under {parent.name}."

	def _nation_people_tags(self, nation_tag):
		"""People keep their nation in a civil war: a rebel nation draws on the nation it broke from."""
		nation = self.nation_manager.get_nation(nation_tag) if self.nation_manager is not None else None
		rebel_of = nation.extra.get("rebel_of") if nation is not None else None
		party_id = nation.extra.get("party_id") if nation is not None else None
		return {rebel_of or nation_tag}, party_id

	def player_can_lead(self, unit):
		"""Whether the player may appoint themselves to lead the unit: with the War ministry,
		any army unit of their nation they don't lead already."""
		player = self.people_manager.get_player()
		if player is None or not player.alive or unit is None or unit.nation != self.player_nation:
			return False
		if self._naval_unit(unit) or getattr(unit, "leader_id", 0) == player.id:
			return False
		return self.holds_war_ministry()

	def commander_candidates(self, unit, include_player=False):
		"""Army people of the unit's side who could lead it: free, or already an officer of this unit.
		include_player: the player too, first, where they may take the command themselves."""
		if include_player and self.player_can_lead(unit):
			player = self.people_manager.get_player()
			return [player] + self.commander_candidates(unit)
		tags, party_id = self._nation_people_tags(unit.nation)
		main = self.main_hq_for(unit.nation)
		free_postings = {0, None, "", unit.id} | ({main.id} if main is not None else set())   # staff officers too
		candidates = []
		for person in self.people_manager.people_list[1:]:
			if person is None or not person.alive or person.Personality == 0 or person.type != 1:
				continue
			if person.nation not in tags or person.age < ranks.ADULT_AGE or person.id == getattr(unit, "leader_id", 0):
				continue
			if party_id and person.party != party_id:
				continue
			if getattr(person, "Unit", 0) not in free_postings:
				continue
			if main is not None and person.Unit == main.id and person.id == getattr(main, "leader_id", 0) and unit.id != main.id:
				continue                 # the Main HQ's commander isn't one of its free staff officers
			candidates.append(person)
		needed = self.required_rank(unit)
		candidates.sort(key=lambda p: ((p.rank or 0) < needed, -p.skill_army, -p.loyalty))
		return candidates

	def appoint_rank_limit(self, by, unit):
		"""The rank an appointer's picks must stay below: their own. None when nobody's rank limits
		it: no appointer, an appointer with no army rank (a minister, the state's president), or the
		player acting as the War ministry."""
		if by is None or getattr(by, "rank", None) is None:
			return None
		if getattr(by, "Personality", None) == 0 and self.holds_war_ministry() and self._same_country_as_player(unit):
			return None
		return by.rank

	def outranked_by(self, by, person, unit):
		"""Whether by may give person a command: person's rank is lower than by's."""
		limit = self.appoint_rank_limit(by, unit)
		return limit is None or person is by or (getattr(person, "rank", None) or 0) < limit

	# --- Ranks -------------------------------------------------------------

	def assign_ranks(self):
		"""Starting ranks for army people, a pyramid per nation (the player's comes from their title)."""
		by_nation = {}
		for person in self.people_manager.people_list[1:]:
			if person is None or person.Personality == 0 or person.type != 1:
				continue
			if person.age < ranks.ADULT_AGE:
				ranks.set_rank(person, None)
			else:
				by_nation.setdefault(person.nation, []).append(person)
		for people in by_nation.values():
			for person_id, rank in ranks.pyramid_ranks(people).items():
				ranks.set_rank(self.people_manager.get_person(person_id), rank)

	def command_men(self, unit):
		"""Men under a unit's commander: its own and all its subordinate units'."""
		total = int(getattr(unit, "soldiers", 0) or 0)
		for unit_id in self._oob_descendant_ids(unit):
			child = self._find_unit_by_id(unit_id)
			if child is not None:
				total += int(getattr(child, "soldiers", 0) or 0)
		return total

	def required_rank(self, unit):
		return ranks.required_rank(self.command_men(unit))

	def change_province_target(self, province_id, what, steps):
		"""Raise (steps > 0) or lower a province's supply ("suply") or ammo target by whole
		steps (TARGET_STEPS). Returns (ok, text)."""
		province = self.game_map.get_province_object_by_id(province_id)
		if province is None or what not in TARGET_STEPS:
			return False, "No such province."
		attr = "target_suply" if what == "suply" else "target_ammo"
		current = max(0, int(getattr(province, attr, 0) or 0))
		label = "supply" if what == "suply" else "ammo"
		if int(steps) == 0:
			return False, "Nothing to change."
		new = max(0, current + int(steps) * TARGET_STEPS[what])
		(province.set_target_suply if what == "suply" else province.set_target_ammo)(new)
		return True, f"{province.name}: target {label} set to {new:,}."

	def dismissal_cost(self, unit):
		"""Influence it costs to remove a unit's commander: more for bigger commands."""
		return ranks.dismiss_cost(self.required_rank(unit))

	def can_command(self, person, unit):
		if person.age < ranks.ADULT_AGE or person.rank is None:
			return False, f"{person.name} {person.familyName} is too young to command."
		needed = self.required_rank(unit)
		if person.rank < needed:
			return False, f"{unit.name} needs a {ranks.rank_name(needed)}; promote them first."
		return True, ""

	def promotion(self, person, by):
		"""(new rank, influence cost, ok, why) for promoting person one rank."""
		if person.rank is None:
			return None, 0, False, "Only officers can be promoted."
		new = person.rank + 1
		cost = ranks.promote_cost(new)
		if new >= len(ranks.RANKS):
			return new, cost, False, "Already a General."
		if by is not None and by.rank is not None and new >= by.rank:
			return new, cost, False, f"You can promote up to {ranks.rank_name(by.rank - 1)}."
		if by is not None and by.influence_points < cost:
			return new, cost, False, f"Needs {cost} influence."
		return new, cost, True, ""

	def promote(self, person_id, by=None):
		person = self.people_manager.get_person(person_id)
		if person is None:
			return False, "No such person."
		new, cost, ok, why = self.promotion(person, by)
		if not ok:
			return False, why
		with self._state_lock:
			if by is not None:
				by.influence_points -= cost
				self.politics.add_opinion_modifier(person, by.id, "Promoted me", ranks.PROMOTED_OPINION, months=24)
			ranks.set_rank(person, new)
		return True, f"{person.name} {person.familyName} is promoted to {ranks.rank_name(new)}."

	# --- Officers --------------------------------------------------------------
	# A unit's commander can have officers under him: one per OFFICER_MEN men (HQs: per
	# HQ_OFFICER_MEN men commanded). They raise the unit's leadership and the commander's
	# influence. Officers without a posting serve on the Main HQ staff, which has no cap.

	def main_hq_for(self, nation_tag):
		return self._find_main_hq_unit_for_nation(nation_tag)

	def officer_cap(self, unit):
		"""Most officers the unit can have; None for a Main HQ (the staff takes everyone)."""
		main = self.main_hq_for(unit.nation)
		if main is not None and main.id == unit.id:
			return None
		if self._naval_unit(unit):
			return max(1, round(int(getattr(unit, "soldiers", 0) or 0) / OFFICER_MEN), len(getattr(unit, "officers", [])))
		if getattr(unit, "type", None) == 5:
			return max(1, round(self.command_men(unit) / HQ_OFFICER_MEN))
		return max(1, round(int(getattr(unit, "soldiers", 0) or 0) / OFFICER_MEN))   # 599 men still get 6

	def officers_of(self, unit):
		people = self.people_manager
		return [p for p in (people.get_person(i) for i in getattr(unit, "officers", None) or []) if p is not None]

	def _effective_skill(self, person):
		return person.skill_army

	def pick_person(self, chooser, candidates):
		"""Whom someone in power picks for a post, by their work ethic (People.workethic):
		high picks the best for the job, low picks friends, low and opportunistic picks whoever
		strengthens their position. In between it's a blend."""
		candidates = list(candidates)
		if not candidates:
			return None
		if chooser is None:
			return max(candidates, key=self._effective_skill)
		ethic = max(0, min(100, getattr(chooser, "workethic", 50))) / 100
		opportunist = chooser.Personality == 4

		def personal(person):
			if opportunist:     # loyal allies of weight: their own faction, influential people
				return min(100, person.influence * 0.7 + (30 if chooser.faction and person.faction == chooser.faction else 0))
			return (self.politics.opinion(person, chooser) + 100) / 2      # friends: who likes them

		return max(candidates, key=lambda p: ethic * self._effective_skill(p) + (1 - ethic) * personal(p))

	def update_leadership(self, unit):
		"""Leadership 0-100: half from the commander, half from the officers (their average,
		scaled by how full the officer posts are). Both by army skill."""
		leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		command = self._effective_skill(leader) if leader is not None else 0
		officers = self.officers_of(unit)
		cap = self.officer_cap(unit) or max(1, len(officers))
		staff = (sum(self._effective_skill(p) for p in officers) / len(officers)) if officers else 0
		fill = min(1.0, len(officers) / cap)
		unit.leadership = int(round(0.5 * command + 0.5 * staff * fill))
		return unit.leadership

	def _detach_person(self, person):
		"""Take someone off whatever unit or building they serve in."""
		if getattr(person, "building", None):
			self._leave_building(person, to_staff=False)
		unit = self._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
		if unit is not None:
			if person.id in unit.officers:
				unit.officers.remove(person.id)
				commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
				if commander is not None and commander.Personality != 0:
					commander.influence = max(0, commander.influence - OFFICER_INFLUENCE)
				self.update_leadership(unit)
			if getattr(unit, "leader_id", 0) == person.id:
				unit.set_unit_leader(0)
				self.update_leadership(unit)
		person.Unit = 0
		person.give_job(0)

	def _post_officer(self, unit, person):
		self._detach_person(person)
		unit.officers.append(person.id)
		person.Unit = unit.id
		person.give_job(1)
		commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if commander is not None and commander.Personality != 0:
			commander.influence = min(100, commander.influence + OFFICER_INFLUENCE)
		if commander is not None and commander.id != person.id:
			self.politics.add_opinion_modifier(person, commander.id, "My commander", OFFICER_OPINION, months=12)
		self.update_leadership(unit)

	def can_be_officer(self, person, unit):
		if person.type != 1 or person.Personality == 0 or not person.alive:
			return False, "Only army officers."
		if person.age < ranks.ADULT_AGE or person.rank is None:
			return False, f"{person.name} {person.familyName} is still at the academy."
		tags, party_id = self._nation_people_tags(unit.nation)
		if person.nation not in tags or (party_id and person.party != party_id):
			return False, f"{person.name} {person.familyName} serves another army."
		posted = self._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
		if posted is not None and getattr(posted, "leader_id", 0) == person.id:
			return False, f"{person.name} {person.familyName} commands {posted.name}."
		if person.id in unit.officers:
			return False, "Already serves there."
		cap = self.officer_cap(unit)
		if cap is not None and len(unit.officers) >= cap:
			return False, f"{unit.name} has all the officers its size allows ({cap})."
		return True, ""

	def add_officer(self, unit_id, person_id, by=None):
		unit = self._find_unit_by_id(unit_id)
		person = self.people_manager.get_person(person_id)
		if unit is None or person is None:
			return False, "No such unit or person."
		ok, why = self.can_be_officer(person, unit)
		if not ok:
			return False, why
		with self._state_lock:
			self._post_officer(unit, person)
			angry = self._meddled(unit, by, officer=True)
		return True, f"{person.name} {person.familyName} joins {unit.name} as an officer.{self._meddle_note(angry)}"

	def remove_officer(self, unit_id, person_id, by=None):
		"""Send an officer back to the Main HQ staff."""
		unit = self._find_unit_by_id(unit_id)
		person = self.people_manager.get_person(person_id)
		if unit is None or person is None or person.id not in unit.officers:
			return False, "Not an officer of this unit."
		main = self.main_hq_for(unit.nation)
		if main is None or main.id == unit.id:
			return False, "The Main HQ staff is where free officers serve."
		with self._state_lock:
			self._post_officer(main, person)
			angry = self._meddled(unit, by, officer=True)
		return True, f"{person.name} {person.familyName} returns to the Main HQ staff.{self._meddle_note(angry)}"

	def officer_pool(self, nation_tag):
		main = self.main_hq_for(nation_tag)
		return self.officers_of(main) if main is not None else []

	def fill_officer_pool(self):
		"""Adult officers with no posting join their nation's Main HQ staff."""
		for person in self.people_manager.people_list[1:]:
			if person is None or not person.alive or person.type != 1 or person.Personality == 0:
				continue
			if person.age < ranks.ADULT_AGE or person.rank is None or getattr(person, "Unit", 0) not in (0, None, ""):
				continue
			if getattr(person, "building", None):
				continue
			main = self.main_hq_for(person.nation)
			if main is not None:
				self._post_officer(main, person)

	def _monthly_officers(self):
		"""Commanders ask the Main HQ for officers (more often the harder they work)."""
		self.fill_officer_pool()
		for unit in self._all_units():
			leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			cap = self.officer_cap(unit)
			if leader is None or leader.Personality == 0 or cap is None or len(unit.officers) >= cap:
				continue
			if self._naval_unit(unit):
				continue             # the navy's units take naval officers (navyCommand)
			if random.random() >= OFFICER_REQUEST_CHANCE:
				continue
			pool = [p for p in self.officer_pool(unit.nation) if self.can_be_officer(p, unit)[0]]
			pick = self.pick_person(leader, pool)
			if pick is not None:
				self._post_officer(unit, pick)
		for unit in self._all_units():
			self.update_leadership(unit)

	# --- From the ranks -----------------------------------------------------------

	def can_raise_from_ranks(self, unit, by=None):
		if unit is None:
			return False, "No such unit."
		if int(getattr(unit, "soldiers", 0) or 0) < RANKS_RISE_MIN_SOLDIERS:
			return False, f"Needs at least {RANKS_RISE_MIN_SOLDIERS} soldiers to pick a veteran from."
		if by is not None and by.Personality == 0:
			if self._get_root_nation_tag(unit.nation) != self._get_root_nation_tag(self.player_nation):
				return False, "Not your army."
			if by.influence_points < RANKS_RISE_IP:
				return False, f"Needs {RANKS_RISE_IP} influence."
		return True, ""

	def raise_from_ranks(self, unit_id, by=None):
		"""Make the unit's best sergeant a lieutenant: a new officer with field experience but no
		academy. The unit loses a soldier; the academy men look down on him. Returns (ok, msg, person)."""
		unit = self._find_unit_by_id(unit_id)
		ok, why = self.can_raise_from_ranks(unit, by)
		if not ok:
			return False, why, None
		tags, party_id = self._nation_people_tags(unit.nation)
		nation_tag = next(iter(tags))
		people = self.people_manager
		with self._state_lock:
			if by is not None and by.Personality == 0:
				by.influence_points -= RANKS_RISE_IP
			home = getattr(unit, "home", None) or unit.location
			gender = "m"
			name, family = people.random_name(nation_tag, gender)
			person = people.create_person(name, family, self.current_year - random.randint(24, 40),
										  random.randint(1, 12), nation_tag, home, party_id or 0,
										  random.randint(50, 90), random.randint(0, 10), 1, random.randint(1, 4))
			person.skill_army = random.randint(30, 75)      # learned in the field, not at the academy
			person.from_ranks = True
			if not party_id:
				province = self.game_map.get_province_object_by_id(home)
				support = getattr(province, "party_support", {}) or {}
				parties = self.politics.nations[nation_tag].parties if nation_tag in self.politics.nations else []
				if parties:
					weights = [max(0.1, support.get(pid, 100 / len(parties))) for pid in parties]
					person.party = random.choices(parties, weights=weights)[0]
			person.faction = self.politics.pick_faction(person)
			person.type = 1
			ranks.set_rank(person, 0)
			unit.soldiers = max(0, int(unit.soldiers) - 1)
			if by is not None:
				self.politics.add_opinion_modifier(person, by.id, "Raised me from the ranks", RANKS_RISE_GRATITUDE, months=36)
			for officer in people.people_list[1:]:
				if (officer is not None and officer.alive and officer.type == 1 and officer.rank is not None
						and officer.nation == nation_tag and officer.id != person.id and officer.Personality != 0
						and not getattr(officer, "from_ranks", False)):
					self.politics.add_opinion_modifier(officer, person.id, "Rose from the ranks",
													   RANKS_RISE_OPINION, months=24)
			cap = self.officer_cap(unit)
			if cap is None or len(unit.officers) < cap:
				self._post_officer(unit, person)
				where = unit.name
			else:
				main = self.main_hq_for(unit.nation)
				if main is not None:
					self._post_officer(main, person)
				where = "the Main HQ staff (the unit has all its officers)"
			angry = self._meddled(unit, by, officer=True)
		return True, f"Sergeant {person.name} {person.familyName} is made a Lieutenant and joins {where}.{self._meddle_note(angry)}", person

	# --- HQ commanders ------------------------------------------------------------
	# A commander holding an HQ runs the units under it: fills empty commands, replaces
	# commanders they dislike (never the player's appointees unless they're really disloyal),
	# finds officers, commissioning civilians or raising sergeants when the staff runs dry.

	def hq_commanders_over(self, unit):
		"""NPC commanders of the HQs above this unit, nearest first, up to the player's own HQ
		(what is under the player's command is theirs to change)."""
		found, seen = [], set()
		parent = self.oob_parent(unit.id)
		while parent is not None and parent.id not in seen:
			seen.add(parent.id)
			if getattr(parent, "type", None) == 5:
				leader = self.people_manager.get_person(getattr(parent, "leader_id", 0) or 0)
				if leader is not None and leader.Personality == 0:
					break
				if leader is not None:
					found.append(leader)
			parent = self.oob_parent(parent.id)
		return found

	def _meddled(self, unit, by, officer=False):
		"""The player changed someone in a unit under an NPC's HQ: those commanders may resent it."""
		if by is None or by.Personality != 0:
			return []
		angry = []
		for leader in self.hq_commanders_over(unit):
			if self.politics.opinion(leader, by) >= MEDDLE_TRUST:
				continue
			mods = leader.opinion_modifiers.setdefault(by.id, [])
			mods[:] = [m for m in mods if m[0] != "Meddled with my command"]
			self.politics.add_opinion_modifier(leader, by.id, "Meddled with my command",
											   MEDDLE_OFFICER_OPINION if officer else MEDDLE_OPINION, months=12)
			angry.append(leader)
		return angry

	# --- Supply columns ------------------------------------------------------------
	# A logistics unit works first for the unit it sits under in the order of battle (and
	# the units under that one); under an HQ it works first for the HQ's units.

	def logistics_served_ids(self, logistics_unit):
		"""Ids of the units this logistics unit works for first, or an empty set."""
		parent = self.oob_parent(logistics_unit.id)
		if parent is None:
			return set()
		served = {parent.id} | self._oob_descendant_ids(parent)
		served.discard(logistics_unit.id)
		return served

	def assign_logistics_to_unit(self, logistics_id, unit_id):
		"""Set a logistics unit to work for a unit: it goes under that unit in the OOB."""
		column = self._find_unit_by_id(logistics_id)
		unit = self._find_unit_by_id(unit_id)
		if column is None or unit is None:
			return False, "No such unit."
		if getattr(column, "type", None) != 4:
			return False, f"{column.name} isn't a logistics unit."
		if getattr(unit, "type", None) == 4:
			return False, "A logistics unit can't work for another logistics unit."
		if self._get_root_nation_tag(unit.nation) != self._get_root_nation_tag(column.nation):
			return False, f"{unit.name} isn't one of ours."
		ok, text = self.attach_unit(column.id, unit.id)
		if not ok:
			return False, text
		return True, f"{column.name} now works for {unit.name}."

	def hungry(self, unit):
		"""Undersupplied: out of supply, or under HUNGRY_DAYS of it (militia at home eat locally)."""
		if getattr(unit, "type", None) in (4, 5) or unit.eats_local_food():
			return False
		daily = max(1, int(getattr(unit, "suply_consumption", 0) or getattr(unit, "soldiers", 0) or 0))
		return bool(getattr(unit, "out_of_supply", False)) or int(getattr(unit, "suply", 0) or 0) < daily * HUNGRY_DAYS

	def _weekly_hq_logistics(self):
		"""NPC HQ commanders raise a supply column when a unit under them goes hungry. AI nations
		do the same for their units under no HQ. The player's own commands are left to the player."""
		player_root = self._get_root_nation_tag(self.player_nation)
		groups = []
		for hq, leader in list(self._hq_units()):
			under = [self._find_unit_by_id(i) for i in self._oob_descendant_ids(hq)]
			groups.append((hq, leader, hq.nation, [u for u in under if u is not None]))
		covered = {u.id for _hq, _leader, _tag, under in groups for u in under} | {hq.id for hq, *_ in groups}
		loose = {}
		for unit in self._all_units():
			if unit.id in covered or self._get_root_nation_tag(unit.nation) == player_root:
				continue
			loose.setdefault(unit.nation, []).append(unit)
		groups.extend((None, None, tag, units) for tag, units in loose.items())

		today = self.current_day_number()
		for hq, leader, tag, under in groups:
			holder = hq if hq is not None else self.__dict__.setdefault("_nation_column_days", {})
			last = getattr(hq, "last_column_day", -999) if hq is not None else holder.get(tag, -999)
			if today - last < SUPPLY_COLUMN_COOLDOWN_DAYS:
				continue
			columns = [u for u in under if getattr(u, "type", None) == 4]
			fighting = [u for u in under if getattr(u, "type", None) not in (4, 5)]
			hungry = sorted((u for u in fighting if self.hungry(u)), key=lambda u: int(getattr(u, "suply", 0) or 0))
			if not hungry or len(columns) >= 1 + len(fighting) // SUPPLY_COLUMN_UNITS:
				continue
			# The hungriest unit that has no column working for it.
			has_column = set()
			for column in columns:
				parent = self.oob_parent(column.id)
				if parent is not None and getattr(parent, "type", None) != 5:
					has_column |= self.logistics_served_ids(column)
			target = next((u for u in hungry if u.id not in has_column), None)
			if target is None:
				continue
			column = self.raise_supply_column(tag, target)
			if column is None:
				continue
			if hq is not None:
				hq.last_column_day = today
				who = f"{self._person_name(leader)} ({hq.name})"
			else:
				holder[tag] = today
				who = tag
			self.politics.add_log(self._get_root_nation_tag(tag), f"{who} raises {column.name} to supply {target.name}.")

	def current_day_number(self):
		return (self.current_year * 12 + self.current_month) * 30 + self.current_day

	def raise_supply_column(self, nation_tag, target):
		"""Raise a logistics unit from the recruits of a province near the target and put it
		under the target. Returns the unit, or None if no province near has the men."""
		manager = self._get_logistics_manager(self._get_root_nation_tag(nation_tag)) or self._get_logistics_manager(nation_tag)
		best = None
		for province in self.game_map.provinceObjects:
			if province.iswater or province.controller != nation_tag:
				continue
			recruits = int(getattr(province, "province_recruits", 0) or 0)
			if recruits < SUPPLY_COLUMN_MIN_RECRUITS:
				continue
			hops = manager._distance_hops(province.province_id, target.location) if manager is not None else 0
			if hops == float("inf"):
				continue
			key = (not getattr(province, "logistic_hub", False), hops)
			if best is None or key < best[0]:
				best = (key, province)
		if best is None:
			return None
		province = best[1]
		start = min(100, SUPPLY_COLUMN_SIZE, int(province.province_recruits))
		group = self._army_group_for(nation_tag)
		number = 1 + sum(1 for u in self._all_units() if u.nation == nation_tag and getattr(u, "type", None) == 4)
		with self._state_lock:
			column = create_unit(self.armies, name=f"{province.name} Supply Column {number}", nation=nation_tag,
								 location=province.province_id, home=province.province_id, army=group.id,
								 soldiers=start, type_of_unit=4, leader_id=0, reserve=0,
								 logistics=max(50, start // 2), suply=start * 3, status=1)
			column.targetsize = SUPPLY_COLUMN_SIZE
			province.add_soldiers(start)
			province.units_in_here.append(column.id)
			province.units_from_here.append(column.id)
			self.attach_unit(column.id, target.id)
		return column

	def _meddle_note(self, angry):
		if not angry:
			return ""
		return " " + ", ".join(self._person_name(p) for p in angry) + " resents the meddling."

	def _hq_units(self):
		for unit in self._all_units():
			if getattr(unit, "type", None) != 5:
				continue
			leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if leader is not None and leader.Personality != 0 and leader.alive:
				yield unit, leader

	def _monthly_hq_commanders(self):
		players = self.player_command_ids()          # the player's own command is theirs to staff
		for hq, leader in list(self._hq_units()):
			if random.random() >= HQ_ACTION_CHANCE:
				continue
			under = [self._find_unit_by_id(i) for i in self._oob_descendant_ids(hq)]
			under = [u for u in under if u is not None and u.nation == hq.nation and u.id not in players
					 and self.fief_of_unit(u) is None]      # a fief's militia is its lord's
			if self._hq_fill_command(hq, leader, under):
				continue
			if self._hq_replace_command(hq, leader, under):
				continue
			self._hq_find_officer(hq, leader, under)

	def _hq_candidates(self, unit, by=None):
		"""Who an HQ's commander (by) may put at the head of a unit: fit for it, and of a lower rank."""
		return [p for p in self.commander_candidates(unit) if self.can_command(p, unit)[0]
				and (by is None or self.outranked_by(by, p, unit))]

	def _hq_appoint(self, hq, leader, unit, person):
		with self._state_lock:
			self._detach_person(person)
			unit.set_unit_leader(person.id)
			unit.appointed_by = leader.id
			person.Unit = unit.id
			person.give_job(1)
			self.update_leadership(unit)
			self.politics.add_opinion_modifier(person, leader.id, "Gave me a command", APPOINTED_OPINION, months=12)

	def _hq_fill_command(self, hq, leader, under):
		for unit in under:
			if getattr(unit, "leader_id", 0):
				continue
			pick = self.pick_person(leader, self._hq_candidates(unit, leader))
			if pick is None:
				continue
			self._hq_appoint(hq, leader, unit, pick)
			self.politics.add_log(self._get_root_nation_tag(hq.nation),
								  f"{self._person_name(leader)} ({hq.name}) gives {unit.name} to {self._person_name(pick)}.")
			return True
		return False

	def _hq_replace_command(self, hq, leader, under):
		player = self.people_manager.get_player()
		for unit in under:
			current = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if current is None or current.Personality == 0 or current.id == leader.id:
				continue
			if self.politics.opinion(leader, current) >= HQ_DISLIKE:
				continue
			players_man = player is not None and getattr(unit, "appointed_by", 0) == player.id
			if players_man and leader.loyalty >= HQ_DEFY_LOYALTY:
				continue
			options = [p for p in self._hq_candidates(unit, leader) if self.politics.opinion(leader, p) > HQ_DISLIKE]
			pick = self.pick_person(leader, options)
			if pick is None:
				continue
			with self._state_lock:
				self._relieved_to_staff(unit, current)
				self.politics.add_opinion_modifier(current, leader.id, "Relieved me of command", RELIEVED_OPINION, months=12)
			self._hq_appoint(hq, leader, unit, pick)
			self.commander_removed(current, by=leader)                  # a plotter may strike (aiCoups)
			tag = self._get_root_nation_tag(hq.nation)
			if players_man:
				self.politics.add_log(tag, f"{self._person_name(leader)} defies you: your appointee {self._person_name(current)} "
										   f"is replaced by {self._person_name(pick)} in {unit.name}.")
				self.politics.add_opinion_modifier(player, leader.id, "Overruled my appointment", -15, months=12)
			else:
				self.politics.add_log(tag, f"{self._person_name(leader)} replaces {self._person_name(current)} with "
										   f"{self._person_name(pick)} in {unit.name}.")
			return True
		return False

	def _hq_find_officer(self, hq, leader, under):
		"""Officers for a short unit under the HQ: the staff first, then a civilian commission
		(low work ethic: a friend) or a sergeant raised from the ranks (high work ethic)."""
		short = [u for u in [hq] + under
				 if self.officer_cap(u) is not None and len(u.officers) < self.officer_cap(u)]
		if not short:
			return False
		unit = min(short, key=lambda u: len(u.officers) / max(1, self.officer_cap(u)))
		tag = self._get_root_nation_tag(hq.nation)
		if self.main_hq_for(unit.nation) is not None:
			pool = [p for p in self.officer_pool(unit.nation) if self.can_be_officer(p, unit)[0]]
			if pool:
				return False      # the monthly requests to the Main HQ cover it
		else:                     # no staff: officers with no posting
			free = [p for p in self.people_manager.people_list[1:]
					if p is not None and getattr(p, "Unit", 0) in (0, None, "") and not getattr(p, "building", None)
					and self.can_be_officer(p, unit)[0]]
			pick = self.pick_person(leader, free)
			if pick is not None:
				with self._state_lock:
					self._post_officer(unit, pick)
				return True
		if random.random() * 100 < getattr(leader, "workethic", 50):
			ok, _msg, person = self.raise_from_ranks(unit.id, by=leader)
			if ok:
				self.politics.add_log(tag, f"{self._person_name(leader)} raises {self._person_name(person)} from the ranks of {unit.name}.")
			return ok
		tags, party_id = self._nation_people_tags(unit.nation)
		civilians = [p for p in self.people_manager.people_list[1:]
					 if p is not None and p.nation in tags and (not party_id or p.party == party_id)
					 and self.can_commission(p, None)[0]]
		pick = self.pick_person(leader, civilians)
		if pick is None:
			return False
		self.commission(pick.id, by=None)
		self.politics.add_opinion_modifier(pick, leader.id, "Gave me a commission", APPOINTED_OPINION, months=24)
		if self.can_be_officer(pick, unit)[0]:
			with self._state_lock:
				self._post_officer(unit, pick)
		self.politics.add_log(tag, f"{self._person_name(leader)} commissions {self._person_name(pick)} into {unit.name}. The officers grumble.")
		return True

	def _person_name(self, person):
		return f"{person.name} {person.familyName}" if person is not None else "nobody"

	# --- Military buildings -------------------------------------------------------
	# Army bases (quarters), forts and airbases have a commander (building.charcter_id).
	# The rank they need follows the soldiers the building holds.

	def military_buildings(self, nation_tag):
		"""[(province, building)] of the military buildings in provinces the nation controls."""
		found = []
		provinces = self.game_map.provinceObjects
		provinces = provinces.values() if isinstance(provinces, dict) else provinces
		for province in sorted(provinces, key=lambda p: p.province_id):
			if getattr(province, "controller", None) != nation_tag:
				continue
			for item in province.buildings:
				if item.building_type in MILITARY_BUILDING_TYPES:
					found.append((province, item))
		return found

	def find_building(self, province_id, building_id):
		province = self.game_map.get_province_object_by_id(province_id)
		if province is None:
			return None, None
		return province, next((b for b in province.buildings if b.building_id == building_id), None)

	def building_rank(self, item):
		"""A garrison post counts as half a field command of the same size: quarters for 1,000 need a
		Major, a fort for 500 a Captain."""
		return ranks.required_rank(max(item.soldier_capacity // BUILDING_COMMAND_SHARE, 100))

	def building_candidates(self, province, item):
		"""Officers of the nation holding the building who could command it: free or on the staff."""
		main = self.main_hq_for(province.controller)
		free = {0, None, ""} | ({main.id} if main is not None else set())
		tags, party_id = self._nation_people_tags(province.controller)
		people = [p for p in self.people_manager.people_list[1:]
				  if p is not None and p.alive and p.type == 1 and p.Personality != 0 and p.nation in tags
				  and (not party_id or p.party == party_id) and p.rank is not None
				  and getattr(p, "Unit", 0) in free and not getattr(p, "building", None)]
		needed = self.building_rank(item)
		people.sort(key=lambda p: ((p.rank or 0) < needed, -p.skill_army))
		return people

	def appoint_building_commander(self, province_id, building_id, person_id, by=None):
		province, item = self.find_building(province_id, building_id)
		person = self.people_manager.get_person(person_id)
		if item is None or person is None:
			return False, "No such building or person."
		if person not in self.building_candidates(province, item):
			return False, f"{person.name} {person.familyName} can't take this post."
		if (person.rank or 0) < self.building_rank(item):
			return False, f"The {item.name.lower()} needs a {ranks.rank_name(self.building_rank(item))}; promote them first."
		current = self.people_manager.get_person(item.charcter_id) if item.charcter_id else None
		cost = ranks.dismiss_cost(self.building_rank(item)) if current is not None else 0
		with self._state_lock:
			ok, why = self._pay_for_command_change(by, cost)
			if not ok:
				return False, why
			if current is not None:
				self._leave_building(current)
				if by is not None:
					self.politics.add_opinion_modifier(current, by.id, "Relieved me of command", RELIEVED_OPINION, months=12)
					self.politics.dismissal_backlash(current, by)
			self._detach_person(person)
			item.charcter_id = person.id
			person.building = (province.province_id, item.building_id)
			person.give_job(1)
			if by is not None:
				self.politics.add_opinion_modifier(person, by.id, "Gave me a command", APPOINTED_OPINION, months=12)
		return True, f"{person.name} {person.familyName} takes command of the {item.name.lower()} at {province.name}."

	def relieve_building_commander(self, province_id, building_id, by=None):
		province, item = self.find_building(province_id, building_id)
		current = self.people_manager.get_person(item.charcter_id) if item is not None and item.charcter_id else None
		if current is None:
			return False, "Nobody commands it."
		with self._state_lock:
			ok, why = self._pay_for_command_change(by, ranks.dismiss_cost(self.building_rank(item)))
			if not ok:
				return False, why
			self._leave_building(current)
			if by is not None:
				self.politics.add_opinion_modifier(current, by.id, "Relieved me of command", RELIEVED_OPINION, months=12)
				self.politics.dismissal_backlash(current, by)
		return True, f"{current.name} {current.familyName} is relieved of the {item.name.lower()} at {province.name}."

	def _leave_building(self, person, to_staff=True):
		post = getattr(person, "building", None)
		if post:
			_, item = self.find_building(*post)
			if item is not None and item.charcter_id == person.id:
				item.charcter_id = 0
		person.building = None
		person.give_job(0)
		main = self.main_hq_for(person.nation)
		if to_staff and main is not None:
			self._post_officer(main, person)

	# --- Commissions: civilians bought into the officer corps -------------------

	def can_commission(self, person, by):
		if person is None or not person.alive or person.Personality == 0:
			return False, "No such person."
		if person.type == 1:
			return False, "Already in the army."
		if person.age < ranks.ADULT_AGE:
			return False, "Too young."
		if getattr(person, "job", 0):
			return False, "They already have a job."
		if self.politics.leaders_of(person):
			return False, "A leader won't take a lieutenant's commission."
		if by is not None and person.nation != by.nation:
			return False, "Not of your nation."
		if by is not None and by.influence_points < COMMISSION_IP:
			return False, f"Needs {COMMISSION_IP} influence."
		return True, ""

	def commission(self, person_id, by=None):
		"""Give someone with no job a lieutenant's commission. Costs influence, and the officer
		corps resents someone who didn't come up through the academy."""
		person = self.people_manager.get_person(person_id)
		ok, why = self.can_commission(person, by)
		if not ok:
			return False, why
		with self._state_lock:
			if by is not None:
				by.influence_points -= COMMISSION_IP
				self.politics.add_opinion_modifier(person, by.id, "Gave me a commission", APPOINTED_OPINION, months=24)
			person.type = 1
			person.commissioned = True
			ranks.set_rank(person, 0)
			for officer in self.people_manager.people_list[1:]:
				if (officer is not None and officer.alive and officer.type == 1 and officer.rank is not None
						and officer.nation == person.nation and officer.id != person.id and officer.Personality != 0):
					self.politics.add_opinion_modifier(officer, person.id, "Bought his commission",
													   COMMISSION_OPINION, months=24)
			main = self.main_hq_for(person.nation)
			if main is not None:
				self._post_officer(main, person)
		return True, f"{person.name} {person.familyName} is commissioned a Lieutenant. The officers grumble."

	def _fit_player_rank(self):
		"""The player holds at least the rank their command needs."""
		player = self.people_manager.get_player()
		unit = self._find_unit_by_id(getattr(player, "Unit", 0)) if player is not None else None
		if unit is not None and (player.rank or 0) < self.required_rank(unit):
			ranks.set_rank(player, self.required_rank(unit))

	# --- Home Army --------------------------------------------------------------

	def _build_home_army(self):
		"""A Home Army HQ per nation with militia, under its Main HQ, with every militia under it."""
		by_nation = {}
		for unit in self._all_units():
			if getattr(unit, "type", None) == 6:
				by_nation.setdefault(unit.nation, []).append(unit)
		for nation_tag, militia in sorted(by_nation.items()):
			main = self.main_hq_for(nation_tag)
			if any(u.nation == nation_tag and u.name == HOME_ARMY_HQ_NAME for u in self._all_units()):
				continue
			location = main.location if main is not None else militia[0].home
			hq = create_unit(self.armies, name=HOME_ARMY_HQ_NAME, nation=nation_tag, location=location, home=location,
							 army=main.army if main is not None else militia[0].army, soldiers=50, type_of_unit=5,
							 leader_id=0, reserve=0, logistics=20, suply=200, status=1)
			militia_ids = {u.id for u in militia}
			for unit in self._all_units():
				unit.subordinate_units_ids = [i for i in (unit.subordinate_units_ids or []) if i not in militia_ids]
			hq.subordinate_units_ids = sorted(militia_ids, key=str)
			if main is not None:
				main.subordinate_units_ids.append(hq.id)
			province = self.game_map.get_province_object_by_id(location)
			if province is not None:
				province.units_in_here.append(hq.id)
				province.units_from_here.append(hq.id)

	def _monthly_ranks(self):
		"""Cadets who came of age become lieutenants; nobody under age keeps a command."""
		for person in self.people_manager.people_list[1:]:
			if person is None or person.Personality == 0 or person.type != 1 or getattr(person, "job", 0) == 6:
				continue             # naval cadets leave their own academy (navyCommand.academy_tick)
			if person.rank is None and person.age >= ranks.ADULT_AGE:
				ranks.set_rank(person, 0)
			elif person.age < ranks.ADULT_AGE and getattr(person, "Unit", 0):
				self._detach_person(person)
		for unit in self._all_units():
			leader = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
			if leader is not None and leader.Personality != 0 and leader.age < ranks.ADULT_AGE:
				unit.set_unit_leader(0)
				leader.Unit = 0
				leader.give_job(0)

	def unit_creation_cost(self, target_size, type_of_unit):
		"""Influence it costs to raise a unit."""
		factor = UNIT_IP_TYPE_FACTOR.get(int(type_of_unit), 1.0)
		return int(round((UNIT_IP_BASE + max(0, int(target_size)) / UNIT_IP_PER_MEN) * factor))

	def _pay_for_command_change(self, by, ip=0):
		if by is None:
			return True, ""
		if by.action_points < COMMAND_CHANGE_AP:
			return False, f"Needs {COMMAND_CHANGE_AP} action point."
		if by.influence_points < ip:
			return False, f"Needs {ip} influence to remove the current commander."
		by.action_points -= COMMAND_CHANGE_AP
		by.influence_points -= ip
		return True, ""

	def _naval_unit(self, unit):
		navy = getattr(self, "navy", None)
		return navy is not None and navy.is_naval_unit(unit)

	def appoint_commander(self, unit_id, person_id, by=None):
		"""Give a unit a new commander. by: the person doing it (the player pays action points)."""
		unit = self._find_unit_by_id(unit_id)
		person = self.people_manager.get_person(person_id)
		if unit is None or person is None:
			return False, "No such unit or person."
		if self._naval_unit(unit):
			return False, "The navy appoints its own commanders: see the Navy window's Officers tab."
		if by is not None and getattr(by, "Personality", None) == 0 and self._same_country_as_player(unit):
			refusal = self.command_refusal(unit, "appoint")
			if refusal:
				return False, refusal
		current = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if current is not None and current.Personality == 0:
			return False, "You command this unit yourself."
		himself = person.Personality == 0
		if person not in self.commander_candidates(unit, include_player=himself):
			return False, f"{person.name} {person.familyName} can't take this command."
		ok, why = self.can_command(person, unit)
		if not ok:
			return False, why
		if not himself and not self.outranked_by(by, person, unit):
			limit = self.appoint_rank_limit(by, unit)
			return False, (f"{person.name} {person.familyName} is a {ranks.rank_name(person.rank)}: you can only give "
						   f"commands to officers below your own rank ({ranks.rank_name(limit)}).")
		if himself:
			answer, sick_days, unwanted = "", 0, ""
		else:
			answer, sick_days, unwanted = self.posting_reluctance(person, unit, by)     # commanderSchemes
		if answer == "excused":
			return False, f"{person.name} {person.familyName} asks to be excused from {unit.name} ({unwanted})."
		with self._state_lock:
			ok, why = self._pay_for_command_change(by, self.dismissal_cost(unit) if current is not None else 0)
			if not ok:
				return False, why
			if current is not None:
				self._relieved_to_staff(unit, current)
				if by is not None:
					self.politics.add_opinion_modifier(current, by.id, "Relieved me of command", RELIEVED_OPINION, months=12)
					self.politics.dismissal_backlash(current, by)
			self._detach_person(person)
			unit.set_unit_leader(person.id)
			person.Unit = unit.id
			person.give_job(1)
			self.update_leadership(unit)
			unit.appointed_by = by.id if by is not None else 0
			if by is not None and by is not person:
				self.politics.add_opinion_modifier(person, by.id, "Gave me a command", APPOINTED_OPINION, months=12)
			angry = self._meddled(unit, by)
		sick = self.report_sick(person, unit, sick_days, unwanted) if answer == "sick" else ""
		if current is not None:
			self.commander_removed(current, by=by)
		if himself:
			return True, f"You take command of {unit.name}.{self._meddle_note(angry)}"
		return True, f"{person.name} {person.familyName} takes command of {unit.name}.{self._meddle_note(angry)}{sick}"

	def relieve_commander(self, unit_id, by=None):
		unit = self._find_unit_by_id(unit_id)
		if unit is None:
			return False, "No such unit."
		if self._naval_unit(unit):
			return False, "The navy appoints its own commanders: see the Navy window's Officers tab."
		if by is not None and getattr(by, "Personality", None) == 0 and self._same_country_as_player(unit):
			refusal = self.command_refusal(unit, "relieve")
			if refusal:
				return False, refusal
		current = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if current is None:
			return False, "The unit has no commander."
		if current.Personality == 0:
			return False, "You command this unit yourself."
		with self._state_lock:
			ok, why = self._pay_for_command_change(by, self.dismissal_cost(unit))
			if not ok:
				return False, why
			self._relieved_to_staff(unit, current)
			if by is not None:
				self.politics.add_opinion_modifier(current, by.id, "Relieved me of command", RELIEVED_OPINION, months=12)
				self.politics.dismissal_backlash(current, by)
			angry = self._meddled(unit, by)
		self.commander_removed(current, by=by)
		return True, f"{current.name} {current.familyName} is relieved of command.{self._meddle_note(angry)}"

	def _relieved_to_staff(self, unit, person):
		"""A relieved commander joins the Main HQ staff (or has no posting if there's none)."""
		unit.set_unit_leader(0)
		person.Unit = 0
		person.give_job(0)
		main = self.main_hq_for(unit.nation)
		if main is not None and main.id != unit.id and person.type == 1 and person.rank is not None:
			self._post_officer(main, person)
		self.update_leadership(unit)

	# --- Wars ---------------------------------------------------------------

	# --- Demobilization ----------------------------------------------------------------------

	def command_units(self, hq):
		"""The HQ and every unit under it, all the way down."""
		found, stack, seen = [], [hq], set()
		while stack:
			unit = stack.pop(0)
			if unit is None or unit.id in seen:
				continue
			seen.add(unit.id)
			found.append(unit)
			stack.extend(self.oob_children(unit))
		return found

	def quarters_capacity(self, province_id):
		"""Soldiers the province's army bases and forts can quarter."""
		province = self.game_map.get_province_object_by_id(province_id)
		return sum(int(getattr(b, "soldier_capacity", 0) or 0) for b in getattr(province, "buildings", []) or [])

	def can_demobilize(self, hq):
		"""(may demobilize, why not): the player's HQ, at peace."""
		if hq is None or getattr(hq, "type", None) != 5:
			return False, "Only a headquarters can stand its command down."
		if not self.player_commands(hq):
			return False, "That isn't our command."
		root = self._get_root_nation_tag(hq.nation)
		if any(w.active and w.sides_of(root) is not None for w in self.wars):
			return False, "Only at peace."
		return True, ""

	def demobilize_units(self, hq):
		"""The units an HQ stands down: everything under it, and for the nation's Main HQ also
		every unit no HQ commands (the province militia, mostly). Supply columns keep working."""
		units = self.command_units(hq)
		main = self.main_hq_for(hq.nation)
		if main is not None and main.id == hq.id:
			covered = {u.id for u in units}
			for other in self._all_units():
				if other.nation == hq.nation and other.type == 5 and other.id not in covered:
					covered.update(u.id for u in self.command_units(other))
			units += [u for u in self._all_units() if u.nation == hq.nation and u.id not in covered]
		return [u for u in units if getattr(u, "home", None) is not None and getattr(u, "type", None) != 4
				and getattr(u, "soldiers", 0) > 0]

	def demobilize(self, hq_id):
		"""Every unit under the HQ (the whole army for the Main HQ) marches home. There militia
		secure the province and HQs stay ready to command; the others are quartered in its army
		bases and forts, artillery first, as far as there is room, and the rest go into reserve.
		Returns (ok, message)."""
		with self._state_lock:
			hq = self._find_unit_by_id(hq_id)
			ok, why = self.can_demobilize(hq)
			if not ok:
				return False, why
			return self.stand_down(hq, self.demobilize_units(hq))

	def stand_down(self, hq, units):
		"""Send the units home to stand down (demobilize does it for the player; after a war the
		AI does it for the units the player doesn't command: aiDemobilize). Returns (True, text)."""
		with self._state_lock:
			by_home = {}
			for unit in units:
				by_home.setdefault(unit.home, []).append(unit)
			marching = quartered = reserve = held = 0
			for home, group in by_home.items():
				staying = [u for u in self._all_units() if u.location == home and u.status == 2
						   and u not in group]
				room = self.quarters_capacity(home) - sum(int(u.soldiers) for u in staying)
				# Artillery takes the quarters first, then the rest (bigger units first).
				group.sort(key=lambda u: (u.type != 3, -int(u.soldiers), str(u.id)))
				for unit in group:
					if unit.type == 6:
						status = 7                      # militia secure their home province
					elif unit.type == 5:
						status = 1                      # an HQ stays ready to command
					elif int(unit.soldiers) <= room:
						status, room = 2, room - int(unit.soldiers)
						quartered += 1
					else:
						status = 0
						reserve += 1
					balk = self.demobilization_balk(unit)       # commanderSchemes: keeps the men in the field
					if balk:
						self.hold_demobilization(unit, status, balk)
						held += 1
						continue
					if self._demobilize_one(unit, status):
						marching += 1
			militia = sum(1 for u in units if u.type == 6)
			text = (f"{hq.name} stands down {len(units)} units ({militia} militia): {marching} march home, "
					f"{quartered} quartered, {reserve} to reserve."
					+ (f" {held} commanders keep their men in the field for now." if held else ""))
			self.politics.add_log(hq.nation, text)
			return True, text

	def _demobilize_one(self, unit, status):
		"""The unit goes home to stand down with that status. True if it marches there."""
		home = unit.home
		if unit.location == home:
			self.demobilizing[unit.id] = status
			self._demobilized_home(unit)
			return False
		if self.pathing(unit.id, home):
			self.demobilizing[unit.id] = status
			return True
		return False

	def _demobilized_home(self, unit):
		"""A demobilizing unit that reached home takes its peace-time status."""
		status = self.demobilizing.get(unit.id)
		if status is None or unit.location != unit.home:
			return
		del self.demobilizing[unit.id]
		mob = next((i for i, e in enumerate(self.mobilization_queue) if e and e[0] == unit.id), None)
		if mob is not None:
			del self.mobilization_queue[mob]
		unit.counter = 0
		unit.update_status(status)

	def player_commands(self, unit):
		"""Does the player command this unit? Their own nation's units by their ministries:
		playing Brazil doesn't give them Rio Grande do Sul's. Of a sibling nation (a state and its
		country) only what they lead in person and what is under it (a commission), and in a state
		of fiefs their fief's militia and their vassals' called-up levies (statePolitics)."""
		nation = getattr(unit, "nation", None)
		if not nation:
			return False
		if nation != self.player_nation:
			if self._get_root_nation_tag(nation) != self._get_root_nation_tag(self.player_nation):
				return False
			return self.under_player_command(unit) or self.fief_commands(unit)
		navy = getattr(self, "navy", None)
		if navy is not None and navy.is_naval_unit(unit):
			return navy.player_controls_navy(nation)    # naval HQs, guards and brigades: the navy's
		return (self.player_holds_ministry(self.ministry_of_unit(unit)) or self.under_player_command(unit)
				or self.fief_commands(unit))

	def _same_country_as_player(self, unit):
		return self._get_root_nation_tag(getattr(unit, "nation", None)) == self._get_root_nation_tag(self.player_nation)

	def ministry_of_unit(self, unit):
		"""The ministry a unit answers to: the Interior for the Home Army HQ and the militia, the
		War ministry for the rest of the army (the navy's units go by the navy's own rules)."""
		if getattr(unit, "type", None) == 6 or str(getattr(unit, "name", "")) == HOME_ARMY_HQ_NAME:
			return "interior"
		return "war"

	def player_holds_ministry(self, key):
		"""Does the player's faction hold this ministry (politics: government.py)? True where there
		is no cabinet above the player. In a state of fiefs only its president holds them."""
		if self.feudal_player():
			return False
		politics = getattr(self, "politics", None)
		return politics is None or not hasattr(politics, "player_holds") or politics.player_holds(key)

	def ministry_refusal(self, key):
		"""Why the player can't do what that ministry does, or '' if they can."""
		if self.player_holds_ministry(key):
			return ""
		if self.feudal_player():
			governor = self.state_governor(self.player_nation)
			return f"The state government ({self._person_name(governor)}) commands that."
		return self.politics.ministry_text(key)

	def at_war(self, tag_a, tag_b):
		"""True when the two nations (or their parent nations) are on opposite sides of an active war."""
		a, b = self._get_root_nation_tag(tag_a), self._get_root_nation_tag(tag_b)
		if not a or not b or a == b:
			return False
		for war in self.wars:
			if not war.active:
				continue
			sides = war.sides_of(a)
			if sides is not None and b in sides[1]:
				return True
		incursions = getattr(self, "incursions", None)
		return incursions is not None and incursions.clashing(a, b)    # a border clash

	def blocked_for(self, nation_tag):
		"""Province ids held by nations at war with nation_tag: supply never goes through them."""
		wars = tuple(w.id for w in self.wars if w.active)
		if not wars or not nation_tag:
			return frozenset()
		key = (self._get_root_nation_tag(nation_tag), wars, getattr(self.game_map, "control_version", 0))
		cache = self.__dict__.setdefault("_blocked_cache", {})
		if key not in cache:
			if len(cache) > 32:
				cache.clear()
			cache[key] = frozenset(p.province_id for p in self.game_map.provinceObjects
								   if not p.iswater and self.at_war(p.controller, nation_tag))
		return cache[key]

	def _all_units(self):
		units = []
		for army in self.armies.values():
			units.extend(army.units.values())
		return units

	def _army_group_for(self, nation_tag):
		for group_id, group in self.armies.items():
			if getattr(group, "nation", None) == nation_tag:
				return group
		numeric = [k for k in self.armies if isinstance(k, int)]
		group_id = (max(numeric) + 1) if numeric else f"{nation_tag}_army"
		self.armies[group_id] = UnitGroup(group_id, nation_tag)
		return self.armies[group_id]

	def remove_unit(self, unit):
		"""Strike a unit off (it surrendered or was disbanded): out of its army, the order of
		battle (its own units go to its parent), movement queues and supply orders."""
		with self._state_lock:
			parent = self.oob_parent(unit.id)
			children = list(getattr(unit, "subordinate_units_ids", None) or [])
			for group in self.armies.values():
				if unit.id in group.units:
					group.remove_unit(unit.id)
			for other in self._all_units():
				subordinates = getattr(other, "subordinate_units_ids", None)
				if subordinates and unit.id in subordinates:
					subordinates.remove(unit.id)
			if parent is not None:
				parent.subordinate_units_ids.extend(c for c in children if c not in parent.subordinate_units_ids)
			for lst in (self.moviment_list, self.moviment_time, self.mobilization_queue):
				lst[:] = [entry for entry in lst if not entry or entry[0] != unit.id]
			for other in self._all_units():
				if unit.id in getattr(other, "units_spoted", []):
					other.pop_the_unit_from_unit_spoted(unit.id)
				if unit.id in getattr(other, "spoted_by", []):
					other.spoted_by.remove(unit.id)
			for manager in self.logistic_man:
				for key in ("logistics_unit_id", "destination_unit_id"):
					manager._cancel_open_assignments_for(manager.manual_logistics_assignments, key, unit.id, "unit-gone")

	def transfer_unit(self, unit, nation_tag):
		"""Hand a unit to another nation (a defection or a rising)."""
		for group in self.armies.values():
			if unit.id in group.units:
				group.remove_unit(unit.id)
		for other in self._all_units():
			subordinates = getattr(other, "subordinate_units_ids", None)
			if subordinates and unit.id in subordinates:
				subordinates.remove(unit.id)
		group = self._army_group_for(nation_tag)
		unit.nation = nation_tag
		unit.army = group.id
		group.add_unit(unit)

	def _unit_joins_rising(self, unit, party_id, rebel_leader, head_of_state):
		commander = self.people_manager.get_person(getattr(unit, "leader_id", 0) or 0)
		if commander is None:
			return False
		if commander.Personality == 0:     # the player's own unit follows the player's party
			return commander.party == party_id
		if rebel_leader is None or head_of_state is None:
			return commander.party == party_id
		return self.politics.joins_rising(commander, rebel_leader, head_of_state)

	def start_civil_war(self, nation_tag, party_id):
		"""party_id rises against nation_tag's government. Returns the War, or None.

		A rebel nation is made from the party. Commanders of the party who prefer the
		rebel leader take their units over; provinces the party controls (or where it
		has REBEL_SUPPORT_TO_FLIP support) go over unless a loyal unit holds them, and
		their militia go with them. Each rebel province raises volunteers."""
		politics = self.politics.nation_politics(nation_tag)
		party = self.politics.party(party_id)
		if politics is None or party is None or politics.civil_war is not None:
			return None
		if party_id not in politics.parties or party_id == politics.ruling_party:
			return None

		with self._state_lock:
			people = self.people_manager
			rebel_leader = people.get_person(party.leader_id)
			head_of_state = people.get_person(politics.head_of_state)
			rebel_tag = party.rebel_tag or f"{nation_tag}{party_id}R"
			capital = rebel_leader.home if rebel_leader is not None else None
			if self.nation_manager.get_nation(rebel_tag) is None:
				self.nation_manager.nations[rebel_tag] = Nation(
					tag=rebel_tag, name=party.rebel_name or f"{party.short} rebels", nation_type="rebel",
					capital_id=str(capital) if capital else None, government="revolutionary junta",
					parties=[party.name], color="(%d, %d, %d)" % tuple(party.color[:3]), rebel_of=nation_tag, party_id=party_id,
				)

			war = War(id=len(self.wars) + 1, name=f"{party.short} rising", side_a=[nation_tag], side_b=[rebel_tag],
					  kind="civil", started=(self.current_year, self.current_month, self.current_day),
					  nation=nation_tag, party_id=party_id)
			if rebel_leader is not None:
				war.leaders[rebel_tag] = rebel_leader.id
			self.wars.append(war)
			politics.civil_war = war
			leader_name = self._person_name(rebel_leader) if rebel_leader is not None else f"The {party.short}"
			against = f" of President {self._person_name(head_of_state)}" if head_of_state is not None else ""
			self.announce_war(war, f"{leader_name} has raised the {party.name} in arms against the government{against} "
								   f"of {self.nation_label(nation_tag)}: the {self.nation_label(rebel_tag)} fights to take "
								   f"power by force.",
							  title=f"{party.short} rising")

			# 1. Commanders choose a side.
			government_units = [u for u in self._all_units() if getattr(u, "nation", None) == nation_tag]
			defecting = [u for u in government_units if not self._naval_unit(u)
						 and self._unit_joins_rising(u, party_id, rebel_leader, head_of_state)]
			defecting_ids = {u.id for u in defecting}

			# 2. Provinces the party holds go over unless a loyal unit stands in them.
			loyal_locations = {u.location for u in government_units if u.id not in defecting_ids}
			rebel_provinces = []
			for province in self.game_map.provinceObjects:
				if province.iswater or province.controller != nation_tag:
					continue
				claim = (getattr(province, "political_control", 0) == party_id
						 or (getattr(province, "party_support", {}) or {}).get(party_id, 0) >= REBEL_SUPPORT_TO_FLIP)
				if claim and province.province_id not in loyal_locations:
					self.game_map.set_province_controller(province.province_id, rebel_tag)
					province.logistic_hub = False
					rebel_provinces.append(province)
			rebel_ids = {p.province_id for p in rebel_provinces}

			# Militia with no commander serve the province they come from.
			for unit in government_units:
				if unit.id in defecting_ids or getattr(unit, "type", None) != 6:
					continue
				if getattr(unit, "home", None) in rebel_ids and not getattr(unit, "leader_id", 0):
					defecting.append(unit)
					defecting_ids.add(unit.id)

			for unit in defecting:
				self.transfer_unit(unit, rebel_tag)
			navy = getattr(self, "navy", None)
			ships = navy.rising_ships(nation_tag, rebel_tag, party_id, rebel_leader, head_of_state) if navy else []

			# 3. The rising: a headquarters for the leader and volunteers in every rebel province.
			raised = self._raise_rebels(rebel_tag, party_id, rebel_leader, rebel_provinces, politics.rising_rate)
			self._staff_go_over(nation_tag, rebel_tag, party_id, rebel_leader, head_of_state)

			# 4. The player follows their own party.
			player = people.get_player()
			if self.player_nation == nation_tag and player is not None and player.party == party_id:
				self.set_player_nation(rebel_tag)

			self._register_new_nation(rebel_tag)
			if getattr(self, "diplomacy", None) is not None:
				self.diplomacy.note_start(war)
			self.politics.add_log(nation_tag, f"Civil war! The {party.short} rise: {len(rebel_provinces)} provinces, "
										  f"{len(defecting)} units go over and {raised} volunteers take up arms."
										  + (f" {len(ships)} ships go over with them." if ships else ""))
			return war

	def _raise_rebels(self, rebel_tag, party_id, rebel_leader, rebel_provinces, rising_rate):
		"""Create the rebel Main HQ and volunteer units. Returns how many soldiers were raised."""
		taken = {getattr(u, "leader_id", 0) for u in self._all_units()}
		group = self._army_group_for(rebel_tag)
		hq_location = rebel_leader.home if rebel_leader is not None else None
		if hq_location not in {p.province_id for p in rebel_provinces}:
			hq_location = rebel_provinces[0].province_id if rebel_provinces else hq_location
		hq_units = []
		if hq_location is not None and self._find_main_hq_unit_for_nation(rebel_tag) is None:
			hq = create_unit(self.armies, name="Main HQ", nation=rebel_tag, location=hq_location, home=hq_location,
							 army=group.id, soldiers=100, type_of_unit=5,
							 leader_id=rebel_leader.id if rebel_leader is not None else 0,
							 reserve=0, logistics=150, suply=300, status=1)
			if rebel_leader is not None:
				self._detach_person(rebel_leader)
				rebel_leader.Unit = hq.id
				rebel_leader.give_job(1)
			hq_units.append(hq)

		raised = 0
		for province in rebel_provinces:
			support = (getattr(province, "party_support", {}) or {}).get(party_id, 0)
			soldiers = int(int(getattr(province, "population", 0) or 0) * support / 100 * rising_rate)
			soldiers = max(RISING_MIN_SOLDIERS, soldiers // 50 * 50)
			commander = next((p for p in self.people_manager.get_people_in_province(province.province_id)
							  if p.party == party_id and p.type == 1 and p.id not in taken and p.age >= 18), None)
			unit = create_unit(self.armies, name=f"{province.name} Volunteers", nation=rebel_tag,
							   location=province.province_id, home=province.province_id, army=group.id,
							   soldiers=soldiers, type_of_unit=2, leader_id=commander.id if commander else 0,
							   reserve=0, logistics=50, suply=soldiers * RISING_SUPPLY_DAYS, status=1)
			if commander is not None:
				taken.add(commander.id)
				self._detach_person(commander)
				commander.Unit = unit.id
				commander.give_job(1)
				if (commander.rank or 0) < self.required_rank(unit):
					ranks.set_rank(commander, self.required_rank(unit))
			raised += soldiers

		hq = self._find_main_hq_unit_for_nation(rebel_tag)
		if hq is not None:
			hq.subordinate_units_ids = [u.id for u in group.units.values() if u.id != hq.id]
		return raised

	def _monthly_volunteers(self):
		"""A rising at war recruits where it holds the land: supporters volunteer each month.
		They join a rebel unit in the province, or gather until there are enough for a new one."""
		pool = self.__dict__.setdefault("volunteer_pool", {})
		for war in self.wars:
			if not war.active or getattr(war, "kind", None) != "civil":
				continue
			for rebel_tag in war.side_b:
				nation = self.nation_manager.get_nation(rebel_tag)
				party_id = (getattr(nation, "extra", {}) or {}).get("party_id", getattr(war, "party_id", None))
				group = self._army_group_for(rebel_tag)
				for province in self.game_map.provinceObjects:
					if province.iswater or self._get_root_nation_tag(province.controller) != rebel_tag:
						continue
					support = (getattr(province, "party_support", {}) or {}).get(party_id, 0)
					men = int(int(getattr(province, "population", 0) or 0) * support / 100 * VOLUNTEER_RATE)
					key = (rebel_tag, province.province_id)
					pool[key] = pool.get(key, 0) + men
					here = [u for u in self.get_unit_by_location(province.province_id)
							if u.nation == rebel_tag and u.type in (1, 2, 3) and u.soldiers > 0]
					if here:
						unit = min(here, key=lambda u: (u.soldiers, str(u.id)))
						unit.add_soldiers(pool.pop(key))
					elif pool[key] >= RISING_MIN_SOLDIERS:
						soldiers = pool.pop(key)
						unit = create_unit(self.armies, name=f"{province.name} Volunteers", nation=rebel_tag,
										   location=province.province_id, home=province.province_id, army=group.id,
										   soldiers=soldiers, type_of_unit=2, leader_id=0, reserve=0, logistics=50,
										   suply=soldiers * RISING_SUPPLY_DAYS, status=1)
						hq = self._find_main_hq_unit_for_nation(rebel_tag)
						if hq is not None and unit.id not in hq.subordinate_units_ids:
							hq.subordinate_units_ids.append(unit.id)
						self.politics.add_log(rebel_tag, f"{soldiers} volunteers rise in {province.name}.")

	def _staff_go_over(self, nation_tag, rebel_tag, party_id, rebel_leader, head_of_state):
		"""Officers waiting on the government's staff choose a side; those who rise join the rebel staff."""
		old_hq = self._find_main_hq_unit_for_nation(nation_tag)
		new_hq = self._find_main_hq_unit_for_nation(rebel_tag)
		if old_hq is None or new_hq is None:
			return 0
		moved = 0
		for person_id in list(getattr(old_hq, "officers", [])):
			person = self.people_manager.get_person(person_id)
			if person is None or person.party != party_id or person.Personality == 0:
				continue
			if rebel_leader is not None and head_of_state is not None:
				if not self.politics.joins_rising(person, rebel_leader, head_of_state):
					continue
			self._post_officer(new_hq, person)
			moved += 1
		return moved

	def _register_new_nation(self, tag):
		"""Give a nation made during play its logistics manager and AI, and rebuild logistics."""
		if self._get_logistics_manager(tag) is None:
			self.logistic_get[tag] = len(self.logistic_man)
			self.logistic_man.append(logisticsManager(tag, simulation=self))
		self.initialize_logistics()
		self.nation_ais = create_nation_ais(self)

	def debug_note(self, kind, tag, text):
		"""Pass a message to the debug console, if one listens. kind: "log" or "act"."""
		sink = self.debug_sink
		if sink is not None:
			try:
				sink(kind, tag, text)
			except Exception as exc:     # the console must never break the game
				print(f"[DEBUG] console error: {exc}")

	def set_player_nation(self, tag, message="You follow your party."):
		"""Switch the nation the player plays (following their party in a civil war)."""
		if tag == self.player_nation:
			return
		self.player_nation = tag
		self.nation_ais = create_nation_ais(self)
		if message:
			self.politics.add_log(tag, message)
		if callable(self.on_player_nation_changed):
			self.on_player_nation_changed(tag)

	def combat(self, province_id):
		pass
	
	def activeCombat(self, unit_ida, unit_idb, province_id):
		pass

	def _is_water_province(self, province) -> bool:
		"""Return True when the province is considered water for pathing."""
		if not province:
			return False

		is_water = province.get("is_water")
		if isinstance(is_water, bool):
			return is_water
		if isinstance(is_water, (int, float)):
			return bool(is_water)
		if isinstance(is_water, str):
			return is_water.strip().lower() in {"1", "true", "t", "yes", "y", "water"}

		terrain = province.get("terrain")
		if isinstance(terrain, str):
			return terrain.strip().lower() == "water"

		return False
	
	def stop_unit(self, unit_id):
		"""Cancel a unit's march (a right click on the province it stands in): its route, a
		mobilization still counting down for it, an order its commander is sitting on, and a
		voyage it hasn't boarded yet. It stays where it is. Returns (stopped, text)."""
		with self._state_lock:
			unit = self._find_unit_by_id(unit_id)
			if unit is None:
				return False, ""
			stopped = False
			idx = self._find_movement_index(unit_id)
			if idx is not None:
				del self.moviment_list[idx]
				stopped = True
			idx = self._find_timer_index(unit_id)
			if idx is not None:
				del self.moviment_time[idx]
			before = len(self.mobilization_queue)
			self.mobilization_queue = [e for e in self.mobilization_queue if not (e and e[0] == unit_id)]
			stopped = stopped or len(self.mobilization_queue) != before
			for orders in (getattr(self, "stalled_orders", None), getattr(self, "lost_orders", None)):
				if orders and orders.pop(unit_id, None) is not None:
					stopped = True
			if self.demobilizing.pop(unit_id, None) is not None:
				stopped = True
			if hasattr(self, "sea_move_of") and self.sea_move_of(unit_id) is not None and self.cancel_sea_move(unit_id):
				stopped = True
			if unit.status in (3, 4):        # marching or resting on the march
				unit.status = 1
				unit.counter = 0
		return stopped, (f"{unit.name} halts at {self.province_label(unit.location)}." if stopped else "")

	def pathing(self, unit_id, destination_province_id, avoid_enemy=False, allow_neutral=False):
		"""Queue shortest path movement using A* over already-loaded nearby provinces.
		avoid_enemy: keep out of enemy-held provinces (the war AI gathering its army).
		allow_neutral: a nation at war may go onto neutral land (a unit falling back over the
		border). Otherwise its units march around neutral land and can't be sent into it (the
		host would intern them); self.path_refusal says why. A unit already on neutral land
		may cross it on its way out."""
		with self._state_lock:
			self.path_refusal = None
			unit = self._find_unit_by_id(unit_id)
			if unit is None:
				return []
			self.demobilizing.pop(unit_id, None)       # new orders: it no longer heads home to stand down

			start_province_id = unit.location
			if start_province_id == destination_province_id:
				return [start_province_id]

			destination_province = self.game_map.get_province_by_id(destination_province_id)
			if destination_province is None or self._is_water_province(destination_province):
				return []
			# Supply columns keep out of enemy-held provinces.
			blocked = self.blocked_for(unit.nation) if (avoid_enemy or getattr(unit, "type", None) == 4) else frozenset()
			if destination_province_id in blocked:
				return []
			incursions = getattr(self, "incursions", None)
			neutral = incursions.neutral_land(getattr(unit, "nation", None)) if incursions is not None else frozenset()
			if neutral and not allow_neutral and start_province_id not in neutral:
				if destination_province_id in neutral:
					host = self.game_map.get_province_object_by_id(destination_province_id)
					self.path_refusal = (f"{getattr(host, 'name', destination_province_id)} is neutral ground: "
										 f"troops sent over the border would be interned.")
					return []
				blocked = blocked | neutral

			open_heap = []
			heapq.heappush(open_heap, (0, start_province_id))

			came_from = {}
			g_cost = {start_province_id: 0}

			while open_heap:
				_, current = heapq.heappop(open_heap)

				if current == destination_province_id:
					break

				province = self.game_map.get_province_by_id(current)
				if province is None:
					continue

				for neighbor in province.get("nearby_provinces", []):
					neighbor_province = self.game_map.get_province_by_id(neighbor)
					if neighbor_province is None or self._is_water_province(neighbor_province) or neighbor in blocked:
						continue

					tentative_cost = g_cost[current] + 1
					if tentative_cost < g_cost.get(neighbor, float("inf")):
						came_from[neighbor] = current
						g_cost[neighbor] = tentative_cost
						# Heuristic is 0 for now -> Dijkstra behavior (shortest hops).
						heapq.heappush(open_heap, (tentative_cost, neighbor))

			if destination_province_id not in g_cost:
				return []

			path = [destination_province_id]
			while path[-1] != start_province_id:
				path.append(came_from[path[-1]])
			path.reverse()

			# Store movement queue as requested: [unit_id, next_province, ..., objective]
			route_entry = [unit_id] + path[1:]

			# Determine when the unit can start moving based on current status
			if unit.status == 1:  # Active -> start moving immediately
				unit.status = 3
				unit.counter = 0
			elif unit.status != 3:  # Not already moving -> apply mobilization delay
				delay = 72 if unit.status == 0 else 12
				# Replace any existing mobilization entry for this unit
				mob_idx = next((i for i, e in enumerate(self.mobilization_queue) if e and e[0] == unit_id), None)
				if mob_idx is not None:
					self.mobilization_queue[mob_idx][1] = delay
				else:
					self.mobilization_queue.append([unit_id, delay])

			existing_movement_idx = self._find_movement_index(unit_id)
			existing_timer_idx = self._find_timer_index(unit_id)

			if existing_movement_idx is not None:
				self.moviment_list[existing_movement_idx] = route_entry
			else:
				self.moviment_list.append(route_entry)

			ticks_for_step = self._movement_ticks_for_unit(unit)
			timer_entry = [unit_id, ticks_for_step]

			if existing_timer_idx is not None:
				self.moviment_time[existing_timer_idx] = timer_entry
			else:
				self.moviment_time.append(timer_entry)

			return path

	def train_pathing(self, train_id, destination_province_id):
		"""Queue shortest rail-only movement path for a train."""
		with self._state_lock:
			train = self._find_train_by_id(train_id)
			if train is None:
				return []

			start_province_id = getattr(train, "location", None)
			if start_province_id is None:
				return []

			if start_province_id == destination_province_id:
				return [start_province_id]

			destination_province = self.game_map.get_province_by_id(destination_province_id)
			if destination_province is None:
				return []

			path = self.game_map.find_rail_path(start_province_id, destination_province_id,
												blocked=self.blocked_for(getattr(train, "nation", None)))
			if len(path) < 2:
				return []

			route_entry = [str(train_id)] + path[1:]
			train.status = 1
			train.route = path[1:]

			existing_movement_idx = self._find_train_movement_index(train_id)
			existing_timer_idx = self._find_train_timer_index(train_id)

			if existing_movement_idx is not None:
				self.train_moviment_list[existing_movement_idx] = route_entry
			else:
				self.train_moviment_list.append(route_entry)

			ticks_for_step = self._train_movement_ticks_for_train(train)
			timer_entry = [str(train_id), ticks_for_step]

			if existing_timer_idx is not None:
				self.train_moviment_time[existing_timer_idx] = timer_entry
			else:
				self.train_moviment_time.append(timer_entry)

			return path

	def update_suply_list(self):
		self.suply_list = []
		self.logistics_units = []
		for army in self.armies.values():
			for unit in army.units.values():
				self.add_suply_request(unit)
					
	def set_player_job(self):
		"""Assign the player person to the nation's Main HQ and set that unit's leader."""
		player = self.people_manager.get_player()  # Player is created first.
		if player is None:
			return False

		if self.player_nation in load_state_spec():
			return False          # a family of a state of fiefs leads its own militia (statePolitics)
		main_hq_unit = self._find_main_hq_unit_for_nation(self.player_nation)
		if main_hq_unit is None:
			print(f"No Main HQ unit found for nation {self.player_nation}.")
			return False

		# Keep both systems in sync: people job assignment and unit leader assignment.
		self.people_manager.give_player_job(main_hq_unit.id, 1)
		main_hq_unit.set_unit_leader(player.id)
		return True
	
	def starter_jobs(self):
		"""Assign startup unit leaders/officers from Army-type people in each unit home province.

		Rules:
		- Skip units that already have a leader.
		- Only people with type == 1 (Army) are eligible.
		- A person can only be assigned to one unit (via person.Unit).
		- Leader is assigned first; officers are then filled from remaining local candidates.
		"""
		def _is_unassigned(person):
			return getattr(person, "Unit", 0) in (0, None, "")

		def _province_army_candidates(province_id):
			candidates = []
			for person in self.people_manager.get_people_in_province(province_id):
				if getattr(person, "type", 0) != 1 or person.age < ranks.ADULT_AGE:
					continue
				if not _is_unassigned(person) or person.Personality == 0:
					continue
				candidates.append(person)
			candidates.sort(key=lambda p: (-(p.rank or 0), getattr(p, "id", 0)))
			return candidates

		all_units = []
		for army in self.armies.values():
			all_units.extend(list(army.units.values()))

		# Deterministic assignment order improves repeatability.
		all_units.sort(key=lambda u: str(getattr(u, "id", "")))

		leaders_assigned = 0
		officers_assigned = 0

		for unit in all_units:
			current_leader = getattr(unit, "leader_id", 0)
			if current_leader not in (0, None, ""):
				continue

			home_province = getattr(unit, "home", None)
			if home_province is None:
				continue

			candidates = _province_army_candidates(home_province)
			if not candidates:
				continue

			# The officer whose rank fits the command best: the lowest rank that's enough,
			# else the most senior (who is then promoted to it).
			needed = self.required_rank(unit)
			candidates.sort(key=lambda p: (0, p.rank or 0, -p.skill_army) if (p.rank or 0) >= needed
							else (1, -(p.rank or 0), -p.skill_army))
			leader = candidates[0]
			if (leader.rank or 0) < needed:
				ranks.set_rank(leader, needed)      # they hold the rank of the command they start with
			unit.set_unit_leader(leader.id)
			leader.give_job(1)
			leader.Unit = unit.id
			leaders_assigned += 1

			# The commander picks officers from the local army people, up to what the unit allows
			# (who he picks depends on his work ethic). The rest join the Main HQ staff later.
			cap = self.officer_cap(unit) or 0
			while len(unit.officers) < cap:
				pool = [p for p in _province_army_candidates(home_province) if self.can_be_officer(p, unit)[0]]
				pick = self.pick_person(leader, pool)
				if pick is None:
					break
				self._post_officer(unit, pick)
				officers_assigned += 1

		print(f"Starter jobs complete: leaders assigned={leaders_assigned}, officers assigned={officers_assigned}")

	def starting_oob(self):
		"""Build initial OOB: each nation's Main HQ gets all same-nation units as subordinates."""
		units_by_nation = {}
		main_hq_by_nation = {}

		for army in self.armies.values():
			for unit in army.units.values():
				nation = getattr(unit, "nation", None)
				if not nation:
					continue

				if nation not in units_by_nation:
					units_by_nation[nation] = []
				units_by_nation[nation].append(unit)

				if str(getattr(unit, "name", "")).strip().lower() == "main hq" and nation not in main_hq_by_nation:
					main_hq_by_nation[nation] = unit

		for nation, hq_unit in main_hq_by_nation.items():
			# Rebuild from scratch to avoid duplicates/stale references.
			hq_unit.subordinate_units_ids = []

			for unit in units_by_nation.get(nation, []):
				if unit.id == hq_unit.id:
					continue
				hq_unit.subordinate_units_ids.append(unit.id)

		print(f"Starting OOB complete: {len(main_hq_by_nation)} Main HQ units wired.")

	#will require to see if this is working as it should... it probably will need to be changed 

	def start_logistics(self):
		identifier = 0
		for nation in self.nation_manager.get_all_nations():
			if getattr(nation, "offmap", False):
				continue          # a foreign power beyond the map: no logistics of its own
			logisticsLog.log(f"Initializing logistics for nation {nation.tag}...")
			logistics_manager = logisticsManager(nation.tag, simulation=self)
			logisticsLog.log(f"Logistics manager created for nation {nation.tag}.")
			self.logistic_get[nation.tag] = identifier
			logisticsLog.log(f"Logistics manager ID {identifier} assigned to nation {nation.tag}.")
			logisticsLog.log(f"the current logistics manager dict: {self.logistic_get}")
			self.logistic_man.append(logistics_manager)
			logisticsLog.log(f"Logistics manager for nation {nation.tag} stored in simulation.")
			identifier += 1

		self.initialize_logistics()

	def _get_logistics_manager(self, nation_tag):
		if not nation_tag:
			return None
		index = self.logistic_get.get(nation_tag)
		if index is None:
			return None
		if index < 0 or index >= len(self.logistic_man):
			return None
		return self.logistic_man[index]

	def _get_logistics_managers_for_nation(self, nation_tag):
		"""Return nation and root-nation logistics managers for shared logistics assets."""
		managers = []
		seen_tags = set()

		for tag in (nation_tag, self._get_root_nation_tag(nation_tag)):
			if not tag or tag in seen_tags:
				continue
			seen_tags.add(tag)
			manager = self._get_logistics_manager(tag)
			if manager is not None:
				managers.append(manager)

		return managers
		
	def _get_nation_family_tags(self, nation_tag):
		"""Return the root nation tag plus every substate under that root."""
		root_tag = self._get_root_nation_tag(nation_tag)
		tags = [root_tag] if root_tag else []
		if self.nation_manager is None:
			return tags
		for nation in self.nation_manager.get_all_nations():
			if nation.tag != root_tag and self._get_root_nation_tag(nation.tag) == root_tag:
				tags.append(nation.tag)
		return tags

	def is_train_reserved(self, train_id):
		"""True if any logistics manager has an open assignment using this train.

		Trains are shared by every manager in a nation family, so a train is only
		free when no manager in the whole simulation is using it.
		"""
		for manager in self.logistic_man:
			if manager._train_busy_local(train_id):
				return True
		return False

	def initialize_logistics(self):
		"""Populate nation logistics from map control, rail lines, and trains."""
		#this might not be necessary... 
		for manager in self.logistic_man:
			manager.bind_context(self)
			manager.reset_runtime_lists()

		for province in getattr(self.game_map, "provinceObjects", []):
			nation_tag = getattr(province, "controller", None)
			managers = self._get_logistics_managers_for_nation(nation_tag)
			if not managers:
				continue

			if province.iswater:
				continue

			for manager in managers:
				manager.add_province(province.province_id)

			if getattr(province, "logistic_hub", False):
				for manager in managers:
					manager.add_logistics_hub(province.province_id)

			for rail_id in getattr(province, "railid", []):
				for manager in managers:
					manager.add_rail(rail_id)

			for built in getattr(province, "buildings", []):
				building_type = getattr(built, "building_type", None)
				for manager in managers:
					if building_type == 3:
						manager.add_production_suply(province.province_id)
					elif building_type == 7:
						manager.add_production_ammo(province.province_id)

		# Trains are a family asset: a Brazilian train can serve Rio Grande do Sul,
		# and a Corrientes train can serve Entre Rios. is_train_reserved() stops two
		# managers from booking the same train.
		for train in self.trains.values():
			nation_tag = getattr(train, "nation", None)
			managers = [
				self._get_logistics_manager(tag)
				for tag in self._get_nation_family_tags(nation_tag)
			]
			managers = [manager for manager in managers if manager is not None]
			if not managers:
				continue
			for manager in managers:
				manager.add_train(getattr(train, "id", None), getattr(train, "location", None))

		for army in self.armies.values():
			for unit in army.units.values():
				manager = self._get_logistics_manager(getattr(unit, "nation", None))
				if manager is None:
					continue
				manager.add_suply_request(unit)

		for manager in self.logistic_man:
			manager.refresh_province_stockpiles()

	def debug_logistics(self):
		for manager in self.logistic_man:
			manager.debug_print()

	def set_logistics_hub(self, nation_tag, province_id, enabled=True):
		# Mirror initialize_logistics(): a substate's hub is also known to its root nation.
		managers = self._get_logistics_managers_for_nation(nation_tag)
		if not managers:
			print(f"No logistics manager found for nation {nation_tag}.")
			return False
		for manager in managers:
			if enabled:
				manager.add_logistics_hub(province_id)
			else:
				manager.remove_logistics_hub(province_id)
		state_text = "set" if enabled else "cleared"
		logisticsLog.log(f"Logistics hub {state_text} for nation {nation_tag} in province {province_id}.")
		return True


	def Autonumous_logi(self):
		for manager in self.logistic_man:
			manager.execute_manual_train_assignments_tick()
			manager.execute_manual_logistics_assignments_tick()
			manager.execute_ship_assignments_tick()

		if not self.Suply_tick:
			return

		if self._last_logistics_planning_day == self.current_day:
			return

		self._last_logistics_planning_day = self.current_day

		for nation_ai in getattr(self, "nation_ais", {}).values():
			nation_ai.daily_decisions()
		if getattr(self, "ai_commands_player_army", False):
			# Debug AIARMY: the war AI moves the player's army too.
			from warAI import WarPlanner
			tag = self.player_nation
			if getattr(self, "player_war_planner", None) is None or self.player_war_planner.tag != tag:
				self.player_war_planner = WarPlanner(self, tag)
			self.player_war_planner.run()

		for manager in self.logistic_man:
			manager.routine()

COLUMN_WAIT_HOPS = 2         # a unit this close to a hub with supply on the way waits for it
COLUMN_WAIT_DAYS = 2         # unless it has less than this many days of supply left


class logisticsManager(EquipmentLogisticsMixin, ShipLogisticsMixin, Saveable):
	SAVE_KIND = "logistics"

	def save_key(self):
		return str(self.nation)

	
	# Units ask for ammo once they have spent this share of a full load.
	AMMO_REQUEST_SHARE = 0.25

	def __init__(self, nation, simulation=None):
		self.nation = nation
		self.simulation = simulation
		self.debug_enabled = True
		self.source_surplus_buffer = 3000
		# Trains keep a big buffer at the hubs they load from; logistics units exist to
		# empty front hubs, so they may take everything above the hub's target.
		self.logistics_source_buffer = 0
		self.provinces = []
		self.suply_list = []
		self.ammo_list = []
		self.pending_supply_requests = []
		self.pending_province_supply_requests = []
		self._request_counter = 0
		
		self.logistics_units = []

		
		self.suply_production = []
		self.ammo_production = []
		self.logistics_hubs = []
		self.rails = [] #the rail ids that the nation has control. 
		self.trains = []#the train ids that the nation has control.
		self.train_locations = {}
		self.manual_train_assignments = []
		self._train_assignment_counter = 0
		self.manual_logistics_assignments = []
		self._logistics_assignment_counter = 0
		# Cargo task forces' orders (shipLogistics.py).
		self.manual_ship_assignments = []
		self._ship_assignment_counter = 0
		# Player priority lists: the earlier an id is, the sooner the planner serves it.
		# Ids not in a list come after the listed ones, in the planner's own order.
		self.unit_priority = []
		self.province_priority = []

	def _debug(self, message):
		if logisticsLog.ENABLED:
			print(f"[LOGI][{self.nation}] {message}")

	def bind_context(self, simulation):
		self.simulation = simulation

	def reset_runtime_lists(self):
		self.provinces = []
		self.suply_list = []
		self.ammo_list = []
		self.pending_supply_requests = []
		self.suply_production = []
		self.ammo_production = []
		self.logistics_hubs = []
		self.rails = []
		self.trains = []
		self.train_locations = {}

	def debug_print(self):
		print(f"Logistics Manager for nation {self.nation}:")
		print(f"  Provinces: {self.provinces}")
		print(f"  Supply Requests: {self.suply_list}")
		print(f"  Ammo Requests: {self.ammo_list}")
		print(f"  Supply Production: {self.suply_production}")
		print(f"  Ammo Production: {self.ammo_production}")
		print(f"  Logistics Hubs: {self.logistics_hubs}")
		print(f"  Rails: {self.rails}")
		print(f"  Trains: {self.trains}")
		print(f"  Train Locations: {self.train_locations}")
		print(f"  Logistics Units: {self.logistics_units}")
		print(f"  Pending Supply Requests: {self.pending_supply_requests}")
		print(f"  Pending Province Supply Requests: {self.pending_province_supply_requests}")
		print(f"  Manual Train Assignments: {self.manual_train_assignments}")
		print(f"  Manual Logistics Assignments: {self.manual_logistics_assignments}")

	def add_province(self, province_id,current_suply=0, current_ammo=0):
		for entry in self.provinces:
			if entry[0] == province_id:
				entry[1] = current_suply
				entry[2] = current_ammo
				return
		self.provinces.append([province_id,current_suply, current_ammo])

	def _get_province_object(self, province_id):
		if self.simulation is None:
			return None
		return self.simulation.game_map.get_province_object_by_id(province_id)

	def _get_train(self, train_id):
		if self.simulation is None:
			return None
		return self.simulation.trains.get(str(train_id))

	def _next_train_assignment_id(self):
		self._train_assignment_counter += 1
		return f"{self.nation}-TRN-{self._train_assignment_counter}"

	def _next_logistics_assignment_id(self):
		self._logistics_assignment_counter += 1
		return f"{self.nation}-LOGI-{self._logistics_assignment_counter}"

	def _blocked(self):
		"""Enemy-held provinces supply must avoid (none for stand-in simulations)."""
		blocked_for = getattr(self.simulation, "blocked_for", None)
		return blocked_for(self.nation) if blocked_for is not None else frozenset()

	def _rail_path_exists(self, source_province_id, destination_province_id):
		if self.simulation is None:
			return False
		blocked = self._blocked()
		game_map = self.simulation.game_map
		if blocked:
			path = game_map.find_rail_path(source_province_id, destination_province_id, blocked=blocked)
		else:
			path = game_map.find_rail_path(source_province_id, destination_province_id)
		return len(path) > 1

	def _is_train_automatic(self, train):
		if train is None:
			return False
		if getattr(train, "automatic", True) is False:
			return False
		if getattr(train, "manual_order", False):
			return False
		if getattr(train, "manual_assignment", None):
			return False
		if getattr(train, "automation_locked", False):
			return False
		return True

	def _get_unit(self, unit_id):
		if self.simulation is None:
			return None
		return self.simulation._find_unit_by_id(unit_id)

	def _is_logistics_unit_automatic(self, unit):
		if unit is None:
			return False
		if getattr(unit, "type", None) != 4:
			return False
		if getattr(unit, "logistics_automatic", True) is False:
			return False
		if getattr(unit, "manual_order", False):
			return False
		if getattr(unit, "manual_assignment", None):
			return False
		if getattr(unit, "automation_locked", False):
			return False
		return True

	def _source_is_train_eligible(self, source_province_id):
		province = self._get_province_object(source_province_id)
		if province is None:
			return False
		current_suply = self._province_suply_value(province)
		target_suply = max(0, int(getattr(province, "target_suply", 0) or 0))
		return current_suply > (target_suply + self.source_surplus_buffer)

	def _source_is_logistics_eligible(self, source_province_id):
		# Logistics companies load from hubs in this phase.
		if source_province_id not in self.logistics_hubs:
			return False
		province = self._get_province_object(source_province_id)
		if province is None:
			return False
		current_suply = self._province_suply_value(province)
		target_suply = max(0, int(getattr(province, "target_suply", 0) or 0))
		return current_suply > (target_suply + self.logistics_source_buffer)

	def _logistics_stock_snapshot(self):
		"""Supply each hub can still give logistics units: what's above its target,
		minus what open logistics assignments are still going to load there."""
		stock = {}
		for hub_id in self.logistics_hubs:
			province = self._get_province_object(hub_id)
			if province is None:
				continue
			target_suply = max(0, int(getattr(province, "target_suply", 0) or 0))
			stock[hub_id] = max(0, self._province_suply_value(province) - target_suply - self.logistics_source_buffer)
		for assignment in self.manual_logistics_assignments:
			if not self._assignment_is_open(assignment) or assignment.get("phase") not in ("to_source", "loading"):
				continue
			hub_id = assignment.get("source_province_id")
			if hub_id in stock:
				still_to_load = max(0, int(assignment.get("target_amount", 0)) + int(assignment.get("ration_amount", 0)) - int(assignment.get("loaded_amount", 0)))
				stock[hub_id] = max(0, stock[hub_id] - still_to_load)
		return stock

	# --- Player priorities -------------------------------------------------

	def _priority_list(self, kind):
		if kind == "unit":
			return self.unit_priority
		if kind == "province":
			return self.province_priority
		raise ValueError(f"unknown priority kind {kind!r}")

	@staticmethod
	def _priority_key(kind, item_id):
		return str(item_id) if kind == "unit" else int(item_id)

	def priority_rank(self, kind, item_id):
		"""Position in the player's list (0 = most urgent); unlisted ids rank after all listed ones."""
		order = self._priority_list(kind)
		key = self._priority_key(kind, item_id)
		try:
			return order.index(key)
		except ValueError:
			return len(order)

	def priority_order(self, kind, item_ids):
		"""Return item_ids sorted by the player's priority; unlisted ids keep their given order at the end."""
		keyed = [self._priority_key(kind, item_id) for item_id in item_ids]
		return sorted(keyed, key=lambda item: self.priority_rank(kind, item))

	def move_priority(self, kind, item_id, delta, current_ids):
		"""Move an item up (delta < 0) or down (delta > 0) in the list shown to the player.

		current_ids is everything the player sees, so the stored list is rebuilt
		in that order first: ids that no longer exist drop out and new ones join at the end.
		"""
		order = self.priority_order(kind, current_ids)
		key = self._priority_key(kind, item_id)
		if key not in order:
			return False
		index = order.index(key)
		new_index = max(0, min(len(order) - 1, index + int(delta)))
		order.pop(index)
		order.insert(new_index, key)
		self._priority_list(kind)[:] = order
		return new_index != index

	def cancel_assignment(self, assignment_id):
		"""Cancel one open order. A player order hands its vehicle back to the AI."""
		for assignments, id_key, get_vehicle in (
			(self.manual_train_assignments, "train_id", self._get_train),
			(self.manual_logistics_assignments, "logistics_unit_id", self._get_unit),
			(self._ship_orders(), "tf_id", lambda tf_id: None),
		):
			for assignment in assignments:
				if assignment.get("assignment_id") != assignment_id or not self._assignment_is_open(assignment):
					continue
				assignment["status"] = "cancelled"
				assignment["reason"] = "cancelled-by-player"
				if assignment.get("created_by") == "player":
					still_ordered = any(
						other is not assignment
						and other.get(id_key) == assignment.get(id_key)
						and other.get("created_by") == "player"
						and self._assignment_is_open(other)
						for other in assignments
					)
					vehicle = get_vehicle(assignment.get(id_key))
					if vehicle is not None and not still_ordered:
						vehicle.manual_order = False
					assignment["vehicle_released"] = True
				self._debug(f"Assignment {assignment_id} cancelled by player")
				return True
		return False

	def open_assignments(self):
		"""All open train, logistics and ship orders, trains first."""
		return [a for a in self.manual_train_assignments if self._assignment_is_open(a)] + [
			a for a in self.manual_logistics_assignments if self._assignment_is_open(a)
		] + [a for a in self._ship_orders() if self._assignment_is_open(a)]

	def _assignment_is_open(self, assignment):
		return assignment.get("status") not in ("completed", "failed", "cancelled")

	def _distance_hops(self, start_id, goal_id):
		if start_id == goal_id:
			return 0
		if self.simulation is None or start_id is None or goal_id is None:
			return float("inf")

		visited = {start_id}
		queue = [(start_id, 0)]

		while queue:
			current, distance = queue.pop(0)
			province = self.simulation.game_map.get_province_by_id(current)
			if not province:
				continue
			for neighbor in province.get("nearby_provinces", []):
				if neighbor in visited:
					continue
				if neighbor == goal_id:
					return distance + 1
				visited.add(neighbor)
				queue.append((neighbor, distance + 1))

		return float("inf")

	def _nearest_hub(self, province_id, candidate_hubs):
		best_hub = None
		best_distance = float("inf")
		for hub_id in candidate_hubs:
			distance = self._distance_hops(province_id, hub_id)
			if distance < best_distance:
				best_distance = distance
				best_hub = hub_id
		return best_hub, best_distance

	def _train_busy(self, train_id):
		is_train_reserved = getattr(self.simulation, "is_train_reserved", None)
		if callable(is_train_reserved):
			return is_train_reserved(train_id)
		return self._train_busy_local(train_id)

	def _train_busy_local(self, train_id):
		for assignment in self.manual_train_assignments:
			if not self._assignment_is_open(assignment):
				continue
			if assignment.get("train_id") == str(train_id):
				return True
		return False

	def _logistics_unit_busy(self, unit_id):
		for assignment in self.manual_logistics_assignments:
			if not self._assignment_is_open(assignment):
				continue
			if assignment.get("logistics_unit_id") == str(unit_id):
				return True
		return False

	# --- Order authorship -------------------------------------------------
	# Orders are created either by the player ("player") or by the AI planner
	# ("planner"). A player order takes the vehicle away from the AI
	# (manual_order = True) until the order ends or the player releases it.

	def _cancel_open_assignments_for(self, assignments, id_key, vehicle_id, reason):
		for assignment in assignments:
			if self._assignment_is_open(assignment) and assignment.get(id_key) == str(vehicle_id):
				assignment["status"] = "cancelled"
				assignment["reason"] = reason
				self._debug(f"Assignment {assignment.get('assignment_id')} cancelled: {reason}")

	def _release_vehicles_of_finished_player_orders(self, assignments, id_key, get_vehicle):
		"""Hand vehicles back to the AI once their player orders have ended."""
		still_ordered = {
			assignment.get(id_key)
			for assignment in assignments
			if assignment.get("created_by") == "player" and self._assignment_is_open(assignment)
		}
		for assignment in assignments:
			if assignment.get("created_by") != "player" or self._assignment_is_open(assignment):
				continue
			if assignment.get("vehicle_released"):
				continue
			assignment["vehicle_released"] = True
			vehicle_id = assignment.get(id_key)
			if vehicle_id in still_ordered:
				continue
			vehicle = get_vehicle(vehicle_id)
			if vehicle is not None:
				vehicle.manual_order = False
				self._debug(f"Vehicle {vehicle_id} returned to automatic control")

	def release_train(self, train_id):
		"""Cancel the player's order for a train and hand it back to the AI."""
		self._cancel_open_assignments_for(self.manual_train_assignments, "train_id", train_id, "released-by-player")
		train = self._get_train(train_id)
		if train is not None:
			train.manual_order = False

	def release_logistics_unit(self, unit_id):
		"""Cancel the player's order for a logistics company and hand it back to the AI."""
		self._cancel_open_assignments_for(self.manual_logistics_assignments, "logistics_unit_id", unit_id, "released-by-player")
		unit = self._get_unit(unit_id)
		if unit is not None:
			unit.manual_order = False

	def _has_open_delivery_for_unit(self, destination_unit_id):
		for assignment in self.manual_logistics_assignments:
			if not self._assignment_is_open(assignment):
				continue
			if assignment.get("destination_unit_id") == str(destination_unit_id):
				return True
		return False

	def _has_open_delivery_for_province(self, destination_province_id):
		for assignment in self.manual_logistics_assignments:
			if not self._assignment_is_open(assignment):
				continue
			if assignment.get("destination_province_id") == int(destination_province_id):
				return True
		return False

	def _available_trains_for_planning(self):
		trains = []
		for train_id in self.trains:
			train = self._get_train(train_id)
			if train is None:
				continue
			if not self._is_train_automatic(train):
				continue
			if getattr(train, "status", 0) != 0:
				continue  # only idle trains: not moving, loading by hand, in repair, damaged...
			if self._train_busy(train.id):
				continue
			trains.append(train)
		self._debug(f"Planner train pool: {[str(getattr(t, 'id', '')) for t in trains]}")
		return trains

	def _available_logistics_units_for_planning(self):
		units = []
		for unit in self._iter_nation_units() or []:
			if getattr(unit, "type", None) != 4:
				continue
			if not self._is_logistics_unit_automatic(unit):
				continue
			if getattr(unit, "status", 0) in (3, 4):
				continue
			if self._logistics_unit_busy(unit.id):
				continue
			units.append(unit)
		self._debug(f"Planner logistics pool: {[str(getattr(u, 'id', '')) for u in units]}")
		return units

	def _available_hub_stockpiles_for_planning(self):
		stock_by_hub = {}
		for province_id, current_suply, _ in self.provinces:
			if province_id not in self.logistics_hubs:
				continue
			province = self._get_province_object(province_id)
			target_suply = max(0, int(getattr(province, "target_suply", 0) or 0)) if province is not None else 0
			current_suply = max(0, int(current_suply or 0))
			# A port that ships feed for a railway beyond (chained_hub_needs) passes on all it has.
			buffer = 0 if province_id in (getattr(self, "chained_gateways", None) or []) else self.source_surplus_buffer
			reservable_surplus = max(0, current_suply - (target_suply + buffer))
			stock_by_hub[province_id] = reservable_surplus
		self._debug(
			f"Planner hub reservable surplus snapshot (buffer={self.source_surplus_buffer}): {stock_by_hub}"
		)
		return stock_by_hub

	def _create_train_assignment_for_plan(self, train, source_hub, destination_hub, amount):
		assignment = self.create_manual_train_supply_assignment(
			train_id=train.id,
			source_province_id=source_hub,
			destination_province_id=destination_hub,
			amount=amount,
			created_by="planner",
		)
		if assignment is not None:
			self._debug(
				f"Planner created train assignment {assignment['assignment_id']} train={assignment['train_id']} "
				f"{source_hub}->{destination_hub} amount={amount}"
			)
		else:
			self._debug(
				f"Planner failed to create train assignment train={getattr(train, 'id', None)} "
				f"{source_hub}->{destination_hub} amount={amount}"
			)
		return assignment

	def _create_logistics_assignment_for_plan(self, logistics_unit, source_hub, amount, destination_unit_id=None, destination_province_id=None):
		assignment = self.create_manual_logistics_supply_assignment(
			logistics_unit_id=logistics_unit.id,
			source_hub_province_id=source_hub,
			destination_unit_id=destination_unit_id,
			destination_province_id=destination_province_id,
			amount=amount,
			created_by="planner",
		)
		if assignment is not None:
			if destination_unit_id is not None:
				destination_text = f"unit={destination_unit_id}"
			else:
				destination_text = f"province={destination_province_id}"
			self._debug(
				f"Planner created logistics assignment {assignment['assignment_id']} unit={assignment['logistics_unit_id']} "
				f"source_hub={source_hub} -> {destination_text} amount={amount}"
			)
		else:
			if destination_unit_id is not None:
				destination_text = f"unit={destination_unit_id}"
			else:
				destination_text = f"province={destination_province_id}"
			self._debug(
				f"Planner failed to create logistics assignment unit={getattr(logistics_unit, 'id', None)} "
				f"source_hub={source_hub} -> {destination_text} amount={amount}"
			)
		return assignment

	def _allocate_train_refill_for_hub(self, front_hub, needed, available_hubs, available_trains, reserved_stock):
		"""Send one train toward front_hub. It loads as much as it can carry and the richest
		reachable source can spare (a trip costs the same full or empty). Returns the amount sent."""
		if not available_trains or needed <= 0:
			return 0
		best = None
		for hub_id in available_hubs:
			spare = reserved_stock.get(hub_id, 0)
			if hub_id == front_hub or spare <= 0 or not self._rail_path_exists(hub_id, front_hub):
				continue
			if best is None or spare > best[1]:
				best = (hub_id, spare)
		if best is None:
			return 0
		source, spare = best
		# The nearest train that can get to the source.
		choice = None
		for idx, train in enumerate(available_trains):
			location = getattr(train, "location", None)
			hops = 0 if location == source else self._distance_hops(location, source)
			if hops == float("inf") or (location != source and not self._rail_path_exists(location, source)):
				continue
			if choice is None or hops < choice[1]:
				choice = (idx, hops)
		if choice is None:
			self._debug(f"  Hub refill skipped: no available train can reach source {source} by rail")
			return 0
		train = available_trains[choice[0]]
		capacity = max(0, int(getattr(train, "suplyCapacity", 0) or 0) - int(getattr(train, "suply", 0) or 0))
		amount = min(capacity, spare)
		if amount <= 0:
			return 0
		assignment = self._create_train_assignment_for_plan(train, source, front_hub, amount)
		if assignment is None:
			return 0
		available_trains.pop(choice[0])
		reserved_stock[source] = max(0, spare - assignment["target_amount"])
		self._debug(f"  Hub refill: train {train.id} {source}->{front_hub} carries {assignment['target_amount']} (need {needed})")
		return assignment["target_amount"]

	def _supply_coming_near(self, location, hubs):
		"""Is a train or ship bringing supply to the hub nearest location (within
		COLUMN_WAIT_HOPS)? Then a column needn't march off to a far hub for it."""
		hub_id, hops = self._nearest_hub(location, hubs)
		if hub_id is None or hops is None or hops > COLUMN_WAIT_HOPS:
			return False
		return self._in_transit_to_hub(hub_id) > 0

	def _in_transit_to_hub(self, hub_id):
		"""Supply open train and ship orders will still unload at the hub."""
		total = 0
		for assignment in self.manual_train_assignments + self._ship_orders():
			if self._assignment_is_open(assignment) and assignment.get("destination_province_id") == hub_id:
				total += max(0, int(assignment.get("target_amount", 0)) - int(assignment.get("delivered_amount", 0)))
		return total

	def hub_needs(self, unit_requests=None, province_requests=None):
		"""{hub: supply it still needs}: its target plus what the units and provinces it serves
		ask for, minus what it holds and what trains are already bringing."""
		unit_requests = self.pending_supply_requests if unit_requests is None else unit_requests
		province_requests = self.pending_province_supply_requests if province_requests is None else province_requests
		hubs = list(self.logistics_hubs)
		needs, stock = {}, {}
		for hub_id in hubs:
			province = self._get_province_object(hub_id)
			if province is None:
				continue
			needs[hub_id] = max(0, int(getattr(province, "target_suply", 0) or 0))
			stock[hub_id] = self._province_suply_value(province)
		for request in unit_requests:
			hub_id, _ = self._nearest_hub(request.get("location"), hubs)
			if hub_id in needs:
				needs[hub_id] += max(0, int(request.get("requested_suply", 0) or 0))
		for request in province_requests:
			province_id = int(request.get("province_id"))
			if province_id in needs:
				continue                     # a hub's own target is counted above
			hub_id, _ = self._nearest_hub(province_id, hubs)
			if hub_id in needs:
				needs[hub_id] += max(0, int(request.get("requested_suply", 0) or 0))
		for hub_id in needs:
			needs[hub_id] = max(0, needs[hub_id] - stock[hub_id] - self._in_transit_to_hub(hub_id))
		return needs

	def _plan_hub_refills(self, available_hubs, available_trains, reserved_stock):
		"""Trains first: fill every hub's need, most urgent hubs first, with full trains."""
		needs = self.hub_needs()
		order = sorted((h for h, need in needs.items() if need > 0),
					   key=lambda h: (self.priority_rank("province", h), -needs[h]))
		sent = 0
		for hub_id in order:
			need = needs[hub_id]
			while need > 0 and available_trains:
				amount = self._allocate_train_refill_for_hub(hub_id, need, available_hubs, available_trains, reserved_stock)
				if not amount:
					break
				need -= amount
				sent += 1
		return sent

	def _logistics_unit_capacity(self, logistics_unit):
		logistics_unit.calculate_logistics_value()
		return max(0, int(getattr(logistics_unit, "logistics_value", 0) or 0) - int(getattr(logistics_unit, "suply", 0) or 0))

	def _trip_rations(self, logistics_unit, source_province_id, destination_province_id):
		"""Supply a company eats marching from the hub to the destination (one day per province, plus two spare)."""
		hops = self._distance_hops(source_province_id, destination_province_id)
		if hops == float("inf"):
			hops = 0
		marching_daily = max(0, int(getattr(logistics_unit, "soldiers", 0) or 0)) * 3 // 2
		return marching_daily * (int(hops) + 2)

	def _assign_logistics_delivery(self, destination_location, requested_suply, available_logistics_units, logistics_stock, destination_unit_id=None, destination_province_id=None, allowed=None):
		"""Send the logistics unit with the shortest trip (unit -> stocked hub -> destination).
		allowed: only consider logistics units this returns True for."""
		if not available_logistics_units:
			self._debug("  Logistics: no available logistics units")
			return False

		best = None
		for idx, logistics_unit in enumerate(available_logistics_units):
			if allowed is not None and not allowed(logistics_unit):
				continue
			capacity = self._logistics_unit_capacity(logistics_unit)
			if capacity <= 0:
				continue
			unit_location = getattr(logistics_unit, "location", None)
			for hub_id, stock in logistics_stock.items():
				if stock <= 0:
					continue
				trip = self._distance_hops(unit_location, hub_id) + self._distance_hops(hub_id, destination_location)
				if trip == float("inf"):
					continue
				rations = self._trip_rations(logistics_unit, hub_id, destination_location)
				amount = min(requested_suply, stock - rations, capacity - rations)
				if amount <= 0:
					continue
				key = (trip, -amount)
				if best is None or key < best[0]:
					best = (key, idx, hub_id, amount)

		if best is None:
			self._debug("  Logistics: no logistics unit can reach a stocked hub and the destination")
			return False

		_, idx, hub_id, amount = best
		logistics_unit = available_logistics_units[idx]
		assignment = self._create_logistics_assignment_for_plan(
			logistics_unit,
			source_hub=hub_id,
			amount=amount,
			destination_unit_id=destination_unit_id,
			destination_province_id=destination_province_id,
		)
		if assignment is None:
			return False
		available_logistics_units.pop(idx)
		logistics_stock[hub_id] = max(0, logistics_stock[hub_id] - amount - assignment.get("ration_amount", 0))
		return True

	def _generate_province_target_requests(self):
		"""Create daily requests for provinces below player-defined target supply."""
		self.pending_province_supply_requests = []

		for province_id, current_suply, _ in self.provinces:
			province = self._get_province_object(province_id)
			if province is None:
				continue

			# Root managers also track substate provinces; only the controller asks for
			# deliveries, so the same province is not supplied twice.
			if getattr(province, "controller", None) not in self.served_nation_tags():
				continue

			target_suply = max(0, int(getattr(province, "target_suply", 0) or 0))
			if target_suply <= 0:
				continue

			current_suply = max(0, int(current_suply or 0))
			requested_amount = max(0, target_suply - current_suply)
			if requested_amount <= 0:
				continue

			request_id = f"{self.nation}-PRVREQ-{province_id}"
			request_entry = {
				"request_id": request_id,
				"province_id": int(province_id),
				"nation": self.nation,
				"current_suply": current_suply,
				"target_suply": target_suply,
				"requested_suply": requested_amount,
			}
			self.pending_province_supply_requests.append(request_entry)
			self._debug(
				f"Generated province target request {request_id} province={province_id} "
				f"current={current_suply} target={target_suply} requested={requested_amount}"
			)

		self._debug(f"Province target request generation done: {len(self.pending_province_supply_requests)} requests")

	def _run_daily_logistics_planner(self):
		"""Create daily transport assignments from requests without moving inventories."""
		total_requests = len(self.pending_supply_requests) + len(self.pending_province_supply_requests)
		self._debug(
			f"Daily planner start: unit_requests={len(self.pending_supply_requests)} "
			f"province_requests={len(self.pending_province_supply_requests)}"
		)
		if total_requests <= 0:
			self._debug("Daily planner exit: no pending requests")
			return {"train_assignments": 0, "logistics_assignments": 0, "ship_assignments": 0}

		available_trains = self._available_trains_for_planning()
		available_logistics_units = self._available_logistics_units_for_planning()
		available_hubs = list(self.logistics_hubs)
		if not available_hubs:
			self._debug("Daily planner exit: no logistics hubs available")
			return {"train_assignments": 0, "logistics_assignments": 0, "ship_assignments": 0}

		reserved_stock = self._available_hub_stockpiles_for_planning()
		logistics_stock = self._logistics_stock_snapshot()
		train_created = self._plan_hub_refills(available_hubs, available_trains, reserved_stock)
		ship_created = self._plan_ship_refills(available_trains)
		logistics_created = 0

		# Units first: the player's priority list, then whoever runs out soonest.
		def days_left(req):
			daily = max(1, int(req.get("daily_consumption", 0) or 0))
			return int(req.get("projected_after_daily", 0) or 0) / daily

		requests = sorted(
			self.pending_supply_requests,
			key=lambda req: (
				self.priority_rank("unit", req.get("unit_id")),
				days_left(req),
				-int(req.get("requested_suply", 0)),
			),
		)

		# Columns working for a unit serve it before anyone else.
		served_by = {}
		if self.simulation is not None:
			for column in available_logistics_units:
				for served_id in self.simulation.logistics_served_ids(column):
					served_by.setdefault(str(served_id), set()).add(column.id)
		for request in requests:
			unit_id = request.get("unit_id")
			own = served_by.get(str(unit_id))
			if not own or self._has_open_delivery_for_unit(unit_id):
				continue
			requested_suply = max(0, int(request.get("requested_suply", 0) or 0))
			if requested_suply > 0 and self._assign_logistics_delivery(
				destination_location=request.get("location"), requested_suply=requested_suply,
				available_logistics_units=available_logistics_units, logistics_stock=logistics_stock,
				destination_unit_id=unit_id, allowed=lambda column, own=own: column.id in own,
			):
				logistics_created += 1

		for request in requests:
			unit_id = request.get("unit_id")
			unit_location = request.get("location")
			requested_suply = max(0, int(request.get("requested_suply", 0) or 0))
			self._debug(
				f"Planner request {request.get('request_id')} unit={unit_id} loc={unit_location} requested={requested_suply}"
			)
			if requested_suply <= 0:
				self._debug("  Skipped: requested supply <= 0")
				continue
			if self._has_open_delivery_for_unit(unit_id):
				self._debug(f"  Skipped: unit {unit_id} already has open delivery assignment")
				continue
			if self._supply_coming_near(unit_location, available_hubs) and days_left(request) >= COLUMN_WAIT_DAYS:
				self._debug(f"  Skipped: a train or ship is bringing supply to a hub beside unit {unit_id}")
				continue

			if self._assign_logistics_delivery(
				destination_location=unit_location,
				requested_suply=requested_suply,
				available_logistics_units=available_logistics_units,
				logistics_stock=logistics_stock,
				destination_unit_id=unit_id,
			):
				logistics_created += 1

		# Then provinces below their target, in the player's priority order.
		province_requests = sorted(
			self.pending_province_supply_requests,
			key=lambda req: (self.priority_rank("province", req.get("province_id")), -int(req.get("requested_suply", 0))),
		)
		for request in province_requests:
			province_id = int(request.get("province_id"))
			requested_suply = max(0, int(request.get("requested_suply", 0) or 0))
			self._debug(
				f"Planner province request {request.get('request_id')} province={province_id} requested={requested_suply}"
			)
			if requested_suply <= 0:
				self._debug("  Skipped: requested supply <= 0")
				continue
			if self._has_open_delivery_for_province(province_id):
				self._debug(f"  Skipped: province {province_id} already has open delivery assignment")
				continue

			if province_id in self.logistics_hubs:
				continue                     # trains fill hubs (above); wagons serve the rest
			front_hub, _ = self._nearest_hub(province_id, available_hubs)
			if front_hub is None:
				self._debug("  Skipped: no reachable front hub")
				continue

			if self._assign_logistics_delivery(
				destination_location=province_id,
				requested_suply=requested_suply,
				available_logistics_units=available_logistics_units,
				logistics_stock=logistics_stock,
				destination_province_id=province_id,
			):
				logistics_created += 1

		self._debug(
			f"Daily planner done: train_assignments={train_created}, logistics_assignments={logistics_created}"
		)

		return {
			"train_assignments": train_created,
			"logistics_assignments": logistics_created,
			"ship_assignments": ship_created,
		}

	def create_manual_train_supply_assignment(self, train_id, source_province_id, destination_province_id, amount, created_by="player", ammo=0, equipment=None):
		"""Create a train supply transfer order. ammo: ammunition to carry as well (an order
		may carry only ammo, with amount 0); equipment: weapons by kind, {"arms": n, "guns": n}
		(equipmentLogistics.py).

		created_by is "player" or "planner". The planner may only use automatic,
		idle trains. A player order may use any train: it replaces the train's
		current order and keeps the AI away from it until the order ends.
		"""
		train = self._get_train(train_id)
		if train is None:
			self._debug(f"Train assignment rejected: train {train_id} not found")
			return None
		if created_by != "player" and not self._is_train_automatic(train):
			self._debug(f"Train assignment rejected: train {train_id} is under player control")
			return None

		source = int(source_province_id)
		destination = int(destination_province_id)
		amount = max(0, int(amount or 0))
		ammo = max(0, int(ammo or 0))
		equipment = self._clean_equipment_request(equipment)
		if amount <= 0 and ammo <= 0 and not equipment:
			self._debug("Train assignment rejected: amount <= 0")
			return None

		if amount > 0:
			current_suply = max(0, int(getattr(train, "suply", 0) or 0))
			capacity = max(0, int(getattr(train, "suplyCapacity", 0) or 0))
			amount = min(amount, max(0, capacity - current_suply))
		if ammo > 0:
			ammo_room = max(0, int(getattr(train, "ammoCapacity", 0) or 0) - int(getattr(train, "ammo", 0) or 0))
			ammo = min(ammo, ammo_room)
		if amount <= 0 and ammo <= 0 and not equipment:
			self._debug("Train assignment rejected: no available train capacity")
			return None

		if source == destination:
			self._debug("Train assignment rejected: source equals destination")
			return None
		if destination not in self.logistics_hubs:
			self._debug(f"Train assignment rejected: destination {destination} is not a logistics hub")
			return None
		if amount > 0 and not self._source_is_train_eligible(source):
			self._debug(f"Train assignment rejected: source {source} is not eligible")
			return None
		if amount <= 0 and ammo > 0 and self._province_ammo_value(self._get_province_object(source)) <= 0:
			self._debug(f"Train assignment rejected: source {source} has no ammo")
			return None
		if amount <= 0 and ammo <= 0 and not self._source_has_equipment(source, equipment):
			self._debug(f"Train assignment rejected: source {source} has no weapons")
			return None
		if not self._rail_path_exists(source, destination):
			self._debug(f"Train assignment rejected: no rail path {source}->{destination}")
			return None

		assignment = {
			"assignment_id": self._next_train_assignment_id(),
			"assignment_type": "manual_train_supply",
			"created_by": created_by,
			"train_id": str(train.id),
			"source_province_id": source,
			"destination_province_id": destination,
			"target_amount": amount,
			"loaded_amount": 0,
			"delivered_amount": 0,
			"ammo_target": ammo,
			"ammo_loaded": 0,
			"ammo_delivered": 0,
			"equipment_target": equipment,
			"equipment_loaded": {},
			"equipment_delivered": {},
			"phase": "to_source",
			"status": "planned",
		}

		if created_by == "player":
			self._cancel_open_assignments_for(self.manual_train_assignments, "train_id", train.id, "replaced-by-player-order")
			train.manual_order = True
			if int(getattr(train, "location", 0)) != source and self.simulation is not None:
				# Replace whatever route the train was on with the way to the new source.
				self.simulation.train_pathing(train.id, source)

		self.manual_train_assignments.append(assignment)
		self._debug(
			f"Train assignment created: id={assignment['assignment_id']} train={assignment['train_id']} "
			f"{source}->{destination} target={amount}"
		)
		return assignment

	def create_manual_logistics_supply_assignment(self, logistics_unit_id, source_hub_province_id, amount, destination_unit_id=None, destination_province_id=None, created_by="player", ammo=0, equipment=None):
		"""Create a logistics-company supply order. ammo: ammunition to carry as well (an
		order may carry only ammo, with amount 0); equipment: weapons by kind, handed to the
		destination unit (equipmentLogistics.py).

		created_by is "player" or "planner". The planner may only use automatic
		companies. A player order may use any logistics company: it replaces the
		company's current order and keeps the AI away from it until the order ends.
		"""
		logistics_unit = self._get_unit(logistics_unit_id)
		if logistics_unit is None:
			self._debug(f"Logistics assignment rejected: logistics unit {logistics_unit_id} not found")
			return None
		if getattr(logistics_unit, "type", None) != 4:
			self._debug(f"Logistics assignment rejected: unit {logistics_unit_id} is not a logistics company")
			return None
		if created_by != "player" and not self._is_logistics_unit_automatic(logistics_unit):
			self._debug(f"Logistics assignment rejected: unit {logistics_unit_id} is under player control")
			return None

		source = int(source_hub_province_id)

		has_destination_unit = destination_unit_id is not None
		has_destination_province = destination_province_id is not None
		if has_destination_unit == has_destination_province:
			self._debug("Logistics assignment rejected: destination must be exactly one of unit or province")
			return None

		destination_unit = None
		destination_province = None
		if has_destination_unit:
			destination_unit = self._get_unit(destination_unit_id)
			if destination_unit is None:
				self._debug(f"Logistics assignment rejected: destination unit {destination_unit_id} not found")
				return None
			if getattr(destination_unit, "nation", None) not in self.served_nation_tags() and getattr(destination_unit, "nation", None) != self.nation:
				self._debug(f"Logistics assignment rejected: destination unit {destination_unit_id} not in nation {self.nation}")
				return None
			if getattr(destination_unit, "type", None) == 4:
				self._debug("Logistics assignment rejected: destination unit is logistics type")
				return None
		else:
			destination_province = self._get_province_object(int(destination_province_id))
			if destination_province is None:
				self._debug(f"Logistics assignment rejected: destination province {destination_province_id} not found")
				return None

		amount = max(0, int(amount or 0))
		ammo = max(0, int(ammo or 0))
		equipment = self._clean_equipment_request(equipment)
		if amount <= 0 and ammo <= 0 and not equipment:
			self._debug("Logistics assignment rejected: amount <= 0")
			return None
		if amount > 0 and not self._source_is_logistics_eligible(source):
			self._debug(f"Logistics assignment rejected: source hub {source} not eligible")
			return None
		if amount <= 0 and ammo > 0 and (source not in self.logistics_hubs
							or self._province_ammo_value(self._get_province_object(source)) <= 0):
			self._debug(f"Logistics assignment rejected: source hub {source} has no ammo")
			return None
		if amount <= 0 and ammo <= 0 and not self._source_has_equipment(source, equipment):
			# Weapons alone load wherever our buildings store them, a hub or not.
			self._debug(f"Logistics assignment rejected: source {source} has no weapons")
			return None

		assignment = {
			"assignment_id": self._next_logistics_assignment_id(),
			"assignment_type": "manual_logistics_supply",
			"created_by": created_by,
			"logistics_unit_id": str(logistics_unit.id),
			"source_province_id": source,
			"destination_unit_id": str(destination_unit.id) if destination_unit is not None else None,
			"destination_province_id": int(destination_province_id) if destination_province is not None else None,
			"target_amount": amount,
			# Food the company eats on the way out is loaded on top of the cargo.
			"ration_amount": self._trip_rations(logistics_unit, source, destination_unit.location if destination_unit is not None else int(destination_province_id)),
			"loaded_amount": 0,
			"delivered_amount": 0,
			"ammo_target": ammo,
			"ammo_loaded": 0,
			"ammo_delivered": 0,
			"equipment_target": equipment,
			"equipment_loaded": {},
			"equipment_delivered": {},
			"phase": "to_source",
			"status": "planned",
		}

		if created_by == "player":
			self._cancel_open_assignments_for(self.manual_logistics_assignments, "logistics_unit_id", logistics_unit.id, "replaced-by-player-order")
			logistics_unit.manual_order = True
			if int(getattr(logistics_unit, "location", 0)) != source and self.simulation is not None:
				# Replace whatever route the company was on with the way to the new source.
				self.simulation.pathing(logistics_unit.id, source)

		self.manual_logistics_assignments.append(assignment)
		if destination_unit is not None:
			destination_text = f"destination_unit={assignment['destination_unit_id']}"
		else:
			destination_text = f"destination_province={assignment['destination_province_id']}"
		self._debug(
			f"Logistics assignment created: id={assignment['assignment_id']} logi_unit={assignment['logistics_unit_id']} "
			f"source_hub={source} {destination_text} target={amount}"
		)
		return assignment

	def _execute_single_train_assignment_tick(self, assignment):
		if self.simulation is None:
			assignment["status"] = "failed"
			assignment["reason"] = "no-simulation"
			self._debug(f"Train assignment {assignment.get('assignment_id')} failed: no simulation")
			return

		train = self._get_train(assignment["train_id"])
		if train is None:
			assignment["status"] = "failed"
			assignment["reason"] = "train-missing"
			self._debug(f"Train assignment {assignment.get('assignment_id')} failed: train missing")
			return
		if assignment.get("created_by") != "player" and not self._is_train_automatic(train):
			# The player took this train over; the AI's order no longer applies.
			assignment["status"] = "cancelled"
			assignment["reason"] = "taken-over-by-player"
			self._debug(f"Train assignment {assignment.get('assignment_id')} cancelled: train under player control")
			return

		source = assignment["source_province_id"]
		destination = assignment["destination_province_id"]

		if assignment["phase"] == "to_source":
			if int(getattr(train, "location", 0)) != source:
				if self.simulation._find_train_movement_index(train.id) is None:
					if not self.simulation.train_pathing(train.id, source):
						assignment["status"] = "failed"
						assignment["reason"] = "no-rail-route"
						self._debug(
							f"Train assignment {assignment.get('assignment_id')} failed: no rail route "
							f"from {getattr(train, 'location', None)} to source {source}"
						)
						return
					self._debug(f"Train assignment {assignment.get('assignment_id')} pathing train {train.id} to source {source}")
				assignment["status"] = "active"
				return
			assignment["phase"] = "loading"
			self._debug(f"Train assignment {assignment.get('assignment_id')} reached source {source}, switching to loading")
			assignment["status"] = "active"

		if assignment["phase"] == "loading":
			train.status = 3  # Loading
			province = self._get_province_object(source)
			if province is None:
				assignment["status"] = "failed"
				assignment["reason"] = "source-missing"
				self._debug(f"Train assignment {assignment.get('assignment_id')} failed: source province missing")
				return
			self._load_ammo(train, "ammo", int(getattr(train, "ammoCapacity", 0) or 0), province, assignment)
			self._stow_leftover_equipment(train, province)
			self._load_equipment(train, int(getattr(train, "ammoCapacity", 0) or 0) - int(getattr(train, "ammo", 0) or 0)
								 - self._cargo_weight(train), province, assignment)

			remaining_to_load = max(0, int(assignment["target_amount"] - assignment["loaded_amount"]))
			if remaining_to_load <= 0:
				assignment["phase"] = "to_destination"
				self._debug(f"Train assignment {assignment.get('assignment_id')} already loaded target, switching to destination")
				return

			current_suply = max(0, int(getattr(train, "suply", 0) or 0))
			capacity = max(0, int(getattr(train, "suplyCapacity", 0) or 0))
			free_capacity = max(0, capacity - current_suply)
			source_available = self._province_suply_value(province)

			load_amount = min(1000, remaining_to_load, free_capacity, source_available)
			if load_amount <= 0:
				# Wait at source until enough supply is available to finish the assigned load.
				self._debug(
					f"Train assignment {assignment.get('assignment_id')} waiting at source={source} "
					f"remaining_to_load={remaining_to_load} source_available={source_available} free_capacity={free_capacity}"
				)
				return

			province.transfer_suply(load_amount)
			train.suply = current_suply + load_amount
			assignment["loaded_amount"] += load_amount
			assignment["status"] = "active"
			self._debug(
				f"Train assignment {assignment.get('assignment_id')} loaded {load_amount} at source={source} "
				f"loaded_total={assignment['loaded_amount']} train_suply={getattr(train, 'suply', 0)}"
			)

			remaining_to_load = max(0, int(assignment["target_amount"] - assignment["loaded_amount"]))
			if remaining_to_load <= 0:
				assignment["phase"] = "to_destination"
				self._debug(f"Train assignment {assignment.get('assignment_id')} switching to destination phase")
			return

		if assignment["phase"] == "to_destination":
			if int(getattr(train, "location", 0)) != destination:
				if self.simulation._find_train_movement_index(train.id) is None:
					if not self.simulation.train_pathing(train.id, destination):
						assignment["status"] = "failed"
						assignment["reason"] = "no-rail-route"
						self._debug(
							f"Train assignment {assignment.get('assignment_id')} failed: no rail route "
							f"from {getattr(train, 'location', None)} to destination {destination}"
						)
						return
					self._debug(f"Train assignment {assignment.get('assignment_id')} pathing train {train.id} to destination {destination}")
				assignment["status"] = "active"
				return
			assignment["phase"] = "unloading"
			self._debug(f"Train assignment {assignment.get('assignment_id')} reached destination {destination}, switching to unloading")
			assignment["status"] = "active"

		if assignment["phase"] == "unloading":
			train.status = 4  # Unloading
			province = self._get_province_object(destination)
			if province is None:
				assignment["status"] = "failed"
				assignment["reason"] = "destination-missing"
				self._debug(f"Train assignment {assignment.get('assignment_id')} failed: destination province missing")
				return
			self._unload_ammo(train, "ammo", province, assignment)
			self._unload_equipment(train, province, assignment)

			remaining_to_deliver = max(0, int(assignment["loaded_amount"] - assignment["delivered_amount"]))
			train_suply = max(0, int(getattr(train, "suply", 0) or 0))
			unload_amount = min(1000, remaining_to_deliver, train_suply)

			if unload_amount <= 0:
				assignment["status"] = "completed"
				self._debug(f"Train assignment {assignment.get('assignment_id')} completed with unload_amount=0")
				return

			train.suply = train_suply - unload_amount
			province.add_suply(unload_amount)
			assignment["delivered_amount"] += unload_amount
			assignment["status"] = "active"
			self._debug(
				f"Train assignment {assignment.get('assignment_id')} unloaded {unload_amount} at destination={destination} "
				f"delivered_total={assignment['delivered_amount']} train_suply={getattr(train, 'suply', 0)}"
			)

			remaining_to_deliver = max(0, int(assignment["loaded_amount"] - assignment["delivered_amount"]))
			if remaining_to_deliver <= 0:
				assignment["status"] = "completed"
				self._debug(f"Train assignment {assignment.get('assignment_id')} completed")

	def execute_manual_train_assignments_tick(self):
		"""Execute existing manual train assignments without creating new plans."""
		for assignment in self.manual_train_assignments:
			if assignment.get("status") in ("completed", "failed", "cancelled"):
				continue
			self._execute_single_train_assignment_tick(assignment)
			if not self._assignment_is_open(assignment):
				train = self._get_train(assignment.get("train_id"))
				if train is not None and train.status in (3, 4):
					train.status = 0  # done loading/unloading: idle
		self._release_vehicles_of_finished_player_orders(self.manual_train_assignments, "train_id", self._get_train)

	def _execute_single_logistics_assignment_tick(self, assignment):
		if self.simulation is None:
			assignment["status"] = "failed"
			assignment["reason"] = "no-simulation"
			self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: no simulation")
			return

		logistics_unit = self._get_unit(assignment["logistics_unit_id"])
		if logistics_unit is None:
			assignment["status"] = "failed"
			assignment["reason"] = "logistics-unit-missing"
			self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: logistics unit missing")
			return
		if assignment.get("created_by") != "player" and not self._is_logistics_unit_automatic(logistics_unit):
			# The player took this company over; the AI's order no longer applies.
			assignment["status"] = "cancelled"
			assignment["reason"] = "taken-over-by-player"
			self._debug(f"Logistics assignment {assignment.get('assignment_id')} cancelled: unit under player control")
			return

		destination_unit_id = assignment.get("destination_unit_id")
		destination_province_id = assignment.get("destination_province_id")
		destination_unit = None
		destination_province = None
		if destination_unit_id is not None:
			destination_unit = self._get_unit(destination_unit_id)
			if destination_unit is None:
				assignment["status"] = "failed"
				assignment["reason"] = "destination-unit-missing"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: destination unit missing")
				return
			destination = int(getattr(destination_unit, "location", 0) or 0)
		elif destination_province_id is not None:
			destination_province = self._get_province_object(int(destination_province_id))
			if destination_province is None:
				assignment["status"] = "failed"
				assignment["reason"] = "destination-province-missing"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: destination province missing")
				return
			destination = int(destination_province_id)
		else:
			assignment["status"] = "failed"
			assignment["reason"] = "invalid-destination"
			self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: invalid destination")
			return

		source = assignment["source_province_id"]

		if assignment["phase"] == "to_source":
			if int(getattr(logistics_unit, "location", 0) or 0) != source:
				if self.simulation._find_movement_index(logistics_unit.id) is None:
					if not self.simulation.pathing(logistics_unit.id, source):
						assignment["status"] = "failed"
						assignment["reason"] = "no-safe-route"
						self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: no route to source {source} clear of the enemy")
						return
					self._debug(f"Logistics assignment {assignment.get('assignment_id')} pathing unit {logistics_unit.id} to source {source}")
				assignment["status"] = "active"
				return
			assignment["phase"] = "loading"
			self._debug(f"Logistics assignment {assignment.get('assignment_id')} reached source {source}, switching to loading")
			assignment["status"] = "active"

		if assignment["phase"] == "loading":
			logistics_unit.status = 15  # Logistics work
			province = self._get_province_object(source)
			if province is None:
				assignment["status"] = "failed"
				assignment["reason"] = "source-missing"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: source province missing")
				return

			if assignment["target_amount"] > 0 and not self._source_is_logistics_eligible(source):
				# (An order for ammo or weapons alone loads whatever the hub has of those.)
				assignment["status"] = "failed"
				assignment["reason"] = "source-not-eligible"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: source {source} not eligible")
				return

			logistics_unit.calculate_logistics_value()
			current_suply = max(0, int(getattr(logistics_unit, "suply", 0) or 0))
			capacity = max(0, int(getattr(logistics_unit, "logistics_value", 0) or 0))
			self._load_ammo(logistics_unit, "ammo_cargo", capacity, province, assignment)
			self._stow_leftover_equipment(logistics_unit, province)
			self._load_equipment(logistics_unit, capacity - current_suply - int(getattr(logistics_unit, "ammo_cargo", 0) or 0)
								 - self._cargo_weight(logistics_unit), province, assignment)
			free_capacity = max(0, capacity - current_suply - self._cargo_weight(logistics_unit))
			remaining_to_load = max(0, int(assignment["target_amount"] + assignment.get("ration_amount", 0) - assignment["loaded_amount"]))
			source_available = self._province_suply_value(province)

			load_amount = min(1000, remaining_to_load, free_capacity, source_available)
			if load_amount <= 0:
				if (assignment["loaded_amount"] <= 0 and assignment.get("ammo_loaded", 0) <= 0
						and not any((assignment.get("equipment_loaded") or {}).values())):
					assignment["status"] = "failed"
					assignment["reason"] = "nothing-loaded"
					self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: nothing loaded")
					return
				assignment["phase"] = "to_destination"
				logistics_unit.status = 1  # loaded: ready to march at once
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} switching to destination with partial load")
				return

			province.transfer_suply(load_amount)
			logistics_unit.load_suply(load_amount)
			assignment["loaded_amount"] += load_amount
			assignment["status"] = "active"
			self._debug(
				f"Logistics assignment {assignment.get('assignment_id')} loaded {load_amount} at source={source} "
				f"loaded_total={assignment['loaded_amount']} unit_suply={getattr(logistics_unit, 'suply', 0)}"
			)

			remaining_to_load = max(0, int(assignment["target_amount"] + assignment.get("ration_amount", 0) - assignment["loaded_amount"]))
			current_suply = max(0, int(getattr(logistics_unit, "suply", 0) or 0))
			free_capacity = max(0, capacity - current_suply)
			if remaining_to_load <= 0 or free_capacity <= 0:
				assignment["phase"] = "to_destination"
				logistics_unit.status = 1  # loaded: ready to march at once
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} switching to destination phase")
			return

		if assignment["phase"] == "to_destination":
			current_location = int(getattr(logistics_unit, "location", 0) or 0)
			if current_location != destination:
				if self.simulation._find_movement_index(logistics_unit.id) is None:
					if not self.simulation.pathing(logistics_unit.id, destination):
						assignment["status"] = "failed"
						assignment["reason"] = "no-safe-route"
						self._debug(f"Logistics assignment {assignment.get('assignment_id')} failed: no route to destination {destination} clear of the enemy")
						return
					self._debug(f"Logistics assignment {assignment.get('assignment_id')} pathing unit {logistics_unit.id} to destination {destination}")
				assignment["status"] = "active"
				return
			assignment["phase"] = "unloading"
			self._debug(f"Logistics assignment {assignment.get('assignment_id')} reached destination {destination}, switching to unloading")
			assignment["status"] = "active"

		if assignment["phase"] == "unloading":
			logistics_unit.status = 15  # Logistics work
			# Ammo is dropped in the province: the unit there draws it once a day.
			self._unload_ammo(logistics_unit, "ammo_cargo", self._get_province_object(destination), assignment)
			# Weapons go straight to the unit they were asked for.
			self._unload_equipment(logistics_unit, self._get_province_object(destination), assignment, unit=destination_unit)
			remaining_to_deliver = max(0, int(min(assignment["target_amount"], assignment["loaded_amount"]) - assignment["delivered_amount"]))
			carrier_suply = max(0, int(getattr(logistics_unit, "suply", 0) or 0))
			unload_amount = min(1000, remaining_to_deliver, carrier_suply)
			# Keep enough rations to get back.
			logistics_unit.last_moviment_suply_estimate()

			if unload_amount <= 0:
				assignment["status"] = "completed"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} completed with unload_amount=0")
				return

			actual_unloaded = logistics_unit.unload_suply(unload_amount)
			actual_unloaded = max(0, int(actual_unloaded or 0))
			if actual_unloaded <= 0:
				assignment["status"] = "completed"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} completed with actual_unloaded=0")
				return

			if destination_unit is not None:
				# Supply is dropped in the province the unit is in; the unit draws it from there.
				drop_province = self._get_province_object(destination)
				if drop_province is None:
					logistics_unit.add_suply(actual_unloaded)
					assignment["status"] = "failed"
					assignment["reason"] = "destination-province-missing"
					return
				drop_province.add_suply(actual_unloaded)
				assignment["unloaded_in_province_id"] = destination
				destination_text = f"province={destination} for unit={destination_unit.id}"
			else:
				destination_province.add_suply(actual_unloaded)
				destination_text = f"province={destination}"
			assignment["delivered_amount"] += actual_unloaded
			assignment["status"] = "active"
			self._debug(
				f"Logistics assignment {assignment.get('assignment_id')} unloaded {actual_unloaded} to {destination_text} "
				f"delivered_total={assignment['delivered_amount']} carrier_suply={getattr(logistics_unit, 'suply', 0)}"
			)

			remaining_to_deliver = max(0, int(min(assignment["target_amount"], assignment["loaded_amount"]) - assignment["delivered_amount"]))
			if remaining_to_deliver <= 0:
				assignment["status"] = "completed"
				self._debug(f"Logistics assignment {assignment.get('assignment_id')} completed")

	def execute_manual_logistics_assignments_tick(self):
		"""Execute existing manual logistics-company assignments without auto planning."""
		for assignment in self.manual_logistics_assignments:
			if assignment.get("status") in ("completed", "failed", "cancelled"):
				continue
			self._execute_single_logistics_assignment_tick(assignment)
			if not self._assignment_is_open(assignment):
				logistics_unit = self._get_unit(assignment.get("logistics_unit_id"))
				if logistics_unit is not None and logistics_unit.status == 15:
					logistics_unit.status = 1  # done: deployed and ready for the next order
		self._release_vehicles_of_finished_player_orders(self.manual_logistics_assignments, "logistics_unit_id", self._get_unit)

	def _load_ammo(self, carrier, attr, capacity, province, assignment):
		"""Load the order's ammo at its source, as much as the source has and the carrier
		can take. What isn't there isn't waited for: the order goes with what it got."""
		want = int(assignment.get("ammo_target", 0) or 0) - int(assignment.get("ammo_loaded", 0) or 0)
		if want <= 0 or province is None or not hasattr(province, "take_ammo"):
			return 0
		held = int(getattr(carrier, attr, 0) or 0)
		taken = province.take_ammo(min(want, max(0, capacity - held)))
		setattr(carrier, attr, held + taken)
		assignment["ammo_loaded"] = int(assignment.get("ammo_loaded", 0) or 0) + taken
		assignment["ammo_target"] = assignment["ammo_loaded"]
		if taken:
			self._debug(f"Assignment {assignment.get('assignment_id')} loaded {taken} ammo")
		return taken

	def _unload_ammo(self, carrier, attr, province, assignment):
		left = int(assignment.get("ammo_loaded", 0) or 0) - int(assignment.get("ammo_delivered", 0) or 0)
		held = int(getattr(carrier, attr, 0) or 0)
		amount = min(left, held)
		if amount <= 0 or province is None or not hasattr(province, "add_ammo"):
			return 0
		setattr(carrier, attr, held - amount)
		province.add_ammo(amount)
		assignment["ammo_delivered"] = int(assignment.get("ammo_delivered", 0) or 0) + amount
		self._debug(f"Assignment {assignment.get('assignment_id')} unloaded {amount} ammo")
		return amount

	def _ammo_on_the_way(self, assignments, key, value):
		"""Ammo open orders are still bringing to a unit or hub."""
		return sum(max(0, int(a.get("ammo_target", 0) or 0) - int(a.get("ammo_delivered", 0) or 0))
				   for a in assignments if self._assignment_is_open(a) and a.get(key) == value)

	def _generate_ammo_requests(self):
		"""Fighting units that have spent a good part of their ammo and can't refill where they stand."""
		combat = getattr(self.simulation, "combat", None)
		if combat is None:
			return []
		root = self.simulation._get_root_nation_tag(self.nation)
		requests = []
		for unit in self._iter_nation_units() or []:
			if getattr(unit, "type", None) in (4, 5) or not combat.can_fight(unit):
				continue
			load = combat.ammo_load(unit)
			short = load - int(getattr(unit, "ammo", 0) or 0)
			hoards = getattr(self.simulation, "hoards", None)
			share = 0.1 if hoards is not None and hoards(unit) else self.AMMO_REQUEST_SHARE
			if load <= 0 or short < load * share:
				continue
			province = self._get_province_object(unit.location)
			if province is not None and self.simulation._get_root_nation_tag(getattr(province, "controller", None)) == root:
				short -= self._province_ammo_value(province)      # it refills from there
			short -= self._ammo_on_the_way(self.manual_logistics_assignments, "destination_unit_id", str(unit.id))
			if short > 0:
				requests.append({"unit_id": unit.id, "location": unit.location, "requested_ammo": short})
		return sorted(requests, key=lambda r: (self.priority_rank("unit", r["unit_id"]), -r["requested_ammo"]))

	def _plan_ammo(self):
		"""Daily: columns take ammo from hubs to units short of it, riding along with the
		supply they already carry when they can; trains bring ammo from arsenals to the
		hubs that can't cover what their units ask for."""
		requests = self._generate_ammo_requests()
		targets = self._ammo_target_shortfalls()
		if not self.logistics_hubs:
			requests = []                # columns load at hubs: without one only the targets count
		if not targets and not requests:
			return 0
		hubs = list(self.logistics_hubs)
		hub_stock = {h: self._province_ammo_value(self._get_province_object(h)) for h in hubs}
		for a in self.manual_logistics_assignments:
			if self._assignment_is_open(a) and a.get("phase") == "to_source" and a.get("source_province_id") in hub_stock:
				hub_stock[a["source_province_id"]] -= int(a.get("ammo_target", 0) or 0)
		columns = self._available_logistics_units_for_planning()
		hub_short = {}
		created = 0
		for request in requests:
			need = request["requested_ammo"]
			unit_id = str(request["unit_id"])
			# A column already heading for the unit takes ammo along.
			for a in self.manual_logistics_assignments:
				if (need > 0 and self._assignment_is_open(a) and a.get("phase") == "to_source"
						and a.get("destination_unit_id") == unit_id and hub_stock.get(a.get("source_province_id"), 0) > 0):
					take = min(need, hub_stock[a["source_province_id"]])
					a["ammo_target"] = int(a.get("ammo_target", 0) or 0) + take
					hub_stock[a["source_province_id"]] -= take
					need -= take
			if need > 0 and columns:
				best = None
				for idx, column in enumerate(columns):
					for hub_id in hubs:
						if hub_stock.get(hub_id, 0) <= 0:
							continue
						trip = self._distance_hops(column.location, hub_id) + self._distance_hops(hub_id, request["location"])
						if trip != float("inf") and (best is None or trip < best[0]):
							best = (trip, idx, hub_id)
				if best is not None:
					_, idx, hub_id = best
					column = columns[idx]
					column.calculate_logistics_value()
					take = min(need, hub_stock[hub_id], max(0, int(column.logistics_value) - int(getattr(column, "ammo_cargo", 0) or 0)))
					if take > 0 and self.create_manual_logistics_supply_assignment(
							column.id, hub_id, 0, destination_unit_id=request["unit_id"], created_by="planner", ammo=take):
						columns.pop(idx)
						hub_stock[hub_id] -= take
						need -= take
						created += 1
			if need > 0:
				hub_id, _ = self._nearest_hub(request["location"], hubs)
				if hub_id is not None:
					hub_short[hub_id] = hub_short.get(hub_id, 0) + need

		# Provinces kept stocked ahead of a fight: their ammo target on top of what units asked.
		for province_id, short in targets.items():
			hub_short[province_id] = hub_short.get(province_id, 0) + short
		created += self._plan_hub_ammo(hub_short)
		return created

	def _ammo_target_shortfalls(self):
		"""{hub: ammo below its target}, for our logistics hubs with an ammo target (trains
		deliver only to hubs, so a target elsewhere waits until the province is made one)."""
		short = {}
		for province_id in sorted(self.logistics_hubs):
			province = self._get_province_object(province_id)
			if province is None or getattr(province, "controller", None) not in self.served_nation_tags():
				continue
			target = max(0, int(getattr(province, "target_ammo", 0) or 0))
			missing = target - self._province_ammo_value(province)
			if target > 0 and missing > 0:
				short[province_id] = missing
		return short

	def _province_spare_ammo(self, province):
		"""Ammo a province can send away: what it holds above its own ammo target."""
		if province is None:
			return 0
		return max(0, self._province_ammo_value(province) - max(0, int(getattr(province, "target_ammo", 0) or 0)))

	def _plan_hub_ammo(self, hub_short):
		"""Trains bring ammo to hubs: on supply trains already going there, then on their own."""
		created = 0
		trains = None
		for hub_id, need in sorted(hub_short.items(), key=lambda kv: -kv[1]):
			need -= self._ammo_on_the_way(self.manual_train_assignments, "destination_province_id", hub_id)
			for a in self.manual_train_assignments:
				if need <= 0:
					break
				if (self._assignment_is_open(a) and a.get("phase") == "to_source"
						and a.get("destination_province_id") == hub_id):
					train = self._get_train(a.get("train_id"))
					source = self._province_spare_ammo(self._get_province_object(a.get("source_province_id")))
					room = max(0, int(getattr(train, "ammoCapacity", 0) or 0) - int(getattr(train, "ammo", 0) or 0)
							   - int(a.get("ammo_target", 0) or 0)) if train is not None else 0
					take = min(need, source, room)
					if take > 0:
						a["ammo_target"] = int(a.get("ammo_target", 0) or 0) + take
						need -= take
			if need <= 0:
				continue
			if trains is None:
				trains = self._available_trains_for_planning()
			# The richest store of ammo the rails reach.
			sources = sorted(((self._province_spare_ammo(self._get_province_object(p)), p) for p, _, _ in self.provinces
							  if p != hub_id), reverse=True)
			for stock, source in sources:
				if need <= 0 or not trains or stock <= 0:
					break
				if not self._rail_path_exists(source, hub_id):
					continue
				choice = None
				for idx, train in enumerate(trains):
					location = getattr(train, "location", None)
					if location != source and not self._rail_path_exists(location, source):
						continue
					hops = self._distance_hops(location, source)
					if choice is None or hops < choice[1]:
						choice = (idx, hops)
				if choice is None:
					continue
				train = trains[choice[0]]
				take = min(need, stock)
				assignment = self.create_manual_train_supply_assignment(train.id, source, hub_id, 0, created_by="planner", ammo=take)
				if assignment is not None:
					trains.pop(choice[0])
					need -= assignment["ammo_target"]
					created += 1
			if need > 0:
				before = len(self._ship_orders())
				self._plan_ship_ammo(hub_id, need)
				created += len(self._ship_orders()) - before
		return created

	def _province_ammo_value(self, province):
		if province is None:
			return 0
		return max(0, int(getattr(province, "ammo", 0) or 0))

	def _province_suply_value(self, province):
		if province is None:
			return 0
		return max(0, int(getattr(province, "suply", 0) or 0))

	def refresh_province_stockpiles(self):
		"""Snapshot current province supply/ammo from game state into planner cache."""
		for entry in self.provinces:
			province_id = entry[0]
			province = self._get_province_object(province_id)
			entry[1] = self._province_suply_value(province)
			entry[2] = self._province_ammo_value(province)

	def _daily_factory_output(self):
		"""Return total daily supply output from factories (building type 3)."""
		total_suply = 0
		for province_id in self.suply_production:
			province = self._get_province_object(province_id)
			if province is None:
				continue
			for built in getattr(province, "buildings", []):
				if getattr(built, "building_type", None) == 3:
					production_factor = getattr(built, "building_level", 1) * (getattr(built, "production", 100) / 100)
					total_suply += int(8000 * production_factor)
		return total_suply

	def _daily_arsenal_output(self):
		"""Return total daily ammo output from arsenals (building type 7)."""
		total_ammo = 0
		for province_id in self.ammo_production:
			province = self._get_province_object(province_id)
			if province is None:
				continue
			for built in getattr(province, "buildings", []):
				if getattr(built, "building_type", None) == 7:
					total_ammo += built.military_output_points() * province.ammo_production_percent // 100
		return total_ammo

	def _build_supply_entry(self, unit):
		current_suply = max(0, int(getattr(unit, "suply", 0) or 0))
		daily_consumption = max(0, int(getattr(unit, "suply_consumption", 0) or 0))
		eats_local_food = getattr(unit, "eats_local_food", None)
		if callable(eats_local_food) and eats_local_food():
			daily_consumption = 0  # fed by the province's food, not army supply
		projected_after_daily = max(0, current_suply - daily_consumption)
		return [
			getattr(unit, "id", None),
			getattr(unit, "location", None),
			current_suply,
			daily_consumption,
			projected_after_daily,
		]

	def _iter_nation_units(self):
		if self.simulation is None:
			return
		served = self.served_nation_tags()
		for army in self.simulation.armies.values():
			for unit in army.units.values():
				if getattr(unit, "nation", None) in served and getattr(unit, "status", None) != 18:
					yield unit

	def _next_request_id(self):
		self._request_counter += 1
		return f"{self.nation}-SUPREQ-{self._request_counter}"

	def _collect_unit_supply_cycle(self):
		"""Refresh manager-side unit supply state for this logistics cycle."""
		self.suply_list = []
		for unit in self._iter_nation_units() or []:
			self.add_suply_request(unit)

	def _is_low_supply(self, current_suply, daily_consumption, projected_after_daily):
		if daily_consumption <= 0:
			return False
		if projected_after_daily <= 0:
			return True
		return projected_after_daily < (daily_consumption * 2)

	def _generate_supply_requests(self):
		"""Create daily supply requests for units projected to run low."""
		self.pending_supply_requests = []

		for entry in self.suply_list:
			if not entry or len(entry) < 5:
				continue

			unit_id = entry[0]
			location = entry[1]
			current_suply = max(0, int(entry[2] or 0))
			daily_consumption = max(0, int(entry[3] or 0))
			projected_after_daily = max(0, int(entry[4] or 0))

			requesting_unit = self._get_unit(unit_id)
			hoards = getattr(self.simulation, "hoards", None)
			hoarding = bool(hoards(requesting_unit)) if hoards is not None and requesting_unit is not None else False
			if hoarding:
				# A hoarding commander asks sooner and for more (commanderGraft).
				if not (daily_consumption > 0 and projected_after_daily < daily_consumption * 4):
					continue
			elif not self._is_low_supply(current_suply, daily_consumption, projected_after_daily):
				continue
			if requesting_unit is not None and getattr(requesting_unit, "type", None) == 4:
				continue  # logistics units feed themselves at the hubs they load from

			target_buffer = daily_consumption * (6 if hoarding else 3)
			requested_amount = max(0, target_buffer - projected_after_daily)
			if requested_amount <= 0:
				continue

			request_entry = {
				"request_id": self._next_request_id(),
				"unit_id": str(unit_id),
				"nation": self.nation,
				"location": location,
				"current_suply": current_suply,
				"daily_consumption": daily_consumption,
				"projected_after_daily": projected_after_daily,
				"requested_suply": requested_amount,
			}
			self.pending_supply_requests.append(request_entry)
			self._debug(
				f"Generated request {request_entry['request_id']} unit={request_entry['unit_id']} "
				f"loc={location} current={current_suply} daily={daily_consumption} "
				f"projected={projected_after_daily} requested={requested_amount}"
			)

		self._debug(f"Request generation done: {len(self.pending_supply_requests)} requests")

	def _player_nation(self):
		return getattr(self.simulation, "player_nation", None)

	def defers_to_root(self):
		"""A state's logistics are planned by its parent nation (BRA plans for RGS),
		unless the player controls the state (a family of a state of fiefs doesn't: the
		state's logistics aren't theirs, statePolitics)."""
		if self.simulation is None:
			return False
		if self.nation == self._player_nation() and not (
				hasattr(self.simulation, "feudal_player") and self.simulation.feudal_player()):
			return False
		root_tag = self.simulation._get_root_nation_tag(self.nation)
		return root_tag != self.nation and self.simulation._get_logistics_manager(root_tag) is not None

	def served_nation_tags(self):
		"""Nations whose units and provinces this manager plans for."""
		if self.simulation is None:
			return [self.nation]
		if self.defers_to_root():
			return []
		tags = [self.nation]
		if self.simulation._get_root_nation_tag(self.nation) == self.nation:
			for tag in self.simulation._get_nation_family_tags(self.nation):
				if tag == self.nation:
					continue
				state_manager = self.simulation._get_logistics_manager(tag)
				if state_manager is not None and state_manager.defers_to_root():
					tags.append(tag)
		return tags

	def _controls_land_province(self, province_id):
		province = self._get_province_object(province_id)
		if province is None or province.iswater:
			return False
		return getattr(province, "controller", None) in self.served_nation_tags()

	def _nearest_controlled_rail_province(self, province_id, max_hops=3):
		"""Closest province this nation controls that has a railroad, within max_hops."""
		if self.simulation is None or province_id is None:
			return None
		visited = {province_id}
		queue = [(province_id, 0)]
		while queue:
			current, distance = queue.pop(0)
			province = self._get_province_object(current)
			if province is not None and province.hasRailroad and self._controls_land_province(current):
				return current
			if distance >= max_hops:
				continue
			province_data = self.simulation.game_map.get_province_by_id(current)
			for neighbor in (province_data or {}).get("nearby_provinces", []):
				if neighbor not in visited:
					visited.add(neighbor)
					queue.append((neighbor, distance + 1))
		return None

	def routine(self):
		if self.defers_to_root():
			# The parent nation plans this state's logistics; open orders still run each tick.
			return
		self._debug("Daily logistics routine start")
		self.refresh_province_stockpiles()
		self._collect_unit_supply_cycle()
		self._generate_supply_requests()
		self._generate_province_target_requests()
		planner_result = self._run_daily_logistics_planner()
		planner_result["ammo_assignments"] = self._plan_ammo()
		planner_result["equipment_assignments"] = self._plan_equipment()
		total_suply = sum(entry[1] for entry in self.provinces)
		total_ammo = sum(entry[2] for entry in self.provinces)
		factory_output = self._daily_factory_output()
		arsenal_output = self._daily_arsenal_output()
		total_suply_needed = self.suply_cost()
		logisticsLog.log(
			f"Nation {self.nation} stockpiles -> supply={total_suply}, ammo={total_ammo}, "
			f"daily_factory_supply={factory_output}, daily_arsenal_ammo={arsenal_output}, "
			f"daily_unit_consumption={total_suply_needed}, generated_supply_requests={len(self.pending_supply_requests)}, "
			f"planner_train_assignments={planner_result['train_assignments']}, "
			f"planner_logistics_assignments={planner_result['logistics_assignments']}"
		)
		self._debug("Daily logistics routine end")

	def suply_cost(self):
		#this takes all the unit costs and adds them up to see how much supply is needed for the nation and provide that info for the player 
		suply_needed = 0
		for unit_entry in self.suply_list:
			if not unit_entry:
				continue
			if len(unit_entry) >= 4:
				suply_needed += unit_entry[3]
		return suply_needed
	
	
	
	def add_suply_request(self, unit_or_id):
		if hasattr(unit_or_id, "id"):
			unit_entry = self._build_supply_entry(unit_or_id)
			if unit_entry[0] is None:
				return
			for idx, existing in enumerate(self.suply_list):
				if existing and existing[0] == unit_entry[0]:
					self.suply_list[idx] = unit_entry
					break
			else:
				self.suply_list.append(unit_entry)
			if getattr(unit_or_id, "type", None) == 4 and unit_entry[0] not in self.logistics_units:
				self.logistics_units.append(unit_entry[0])
			return

		unit_id = unit_or_id
		if unit_id not in [entry[0] for entry in self.suply_list if entry]:
			self.suply_list.append([unit_id, None, 0, 0])

	def add_production_suply(self, province_id):
		if province_id not in self.suply_production:
			self.suply_production.append(province_id)

	def add_production_ammo(self, province_id):
		if province_id not in self.ammo_production:
			self.ammo_production.append(province_id)
	
	def add_logistics_hub(self, province_id):
		if province_id not in self.logistics_hubs:
			self.logistics_hubs.append(province_id)
			logisticsLog.log(f"Logistics hub added on the manager for nation {self.nation} in province {province_id}." )

	def remove_logistics_hub(self, province_id):
		if province_id in self.logistics_hubs:
			self.logistics_hubs.remove(province_id) 
			logisticsLog.log(f"Logistics hub removed from the manager for nation {self.nation} in province {province_id}.")

	def add_rail(self, rail_id):
		if rail_id not in self.rails:
			self.rails.append(rail_id)

	def add_train(self, train_id, location=None):
		if train_id is None:
			return
		if train_id not in self.trains:
			self.trains.append(train_id)
		if location is not None:
			self.train_locations[train_id] = location

	def update_train_location(self, train_id, new_location):
		if train_id in self.train_locations:
			self.train_locations[train_id] = new_location
	
	def update_province_suply(self, province_id, new_suply):
		for entry in self.provinces:
			if entry[0] == province_id:
				entry[1] = new_suply
				return
		self.provinces.append([province_id, new_suply, 0])

	def update_province_ammo(self, province_id, new_ammo):
		for entry in self.provinces:
			if entry[0] == province_id:
				entry[2] = new_ammo
				return
		self.provinces.append([province_id, 0, new_ammo])
	
	



	

	
