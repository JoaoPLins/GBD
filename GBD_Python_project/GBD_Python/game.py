from gamePaths import PROJECT_DIR
import pygame
from pathlib import Path
from nations import NationManager

from units import create_logistics_unit, create_unit, load_starting_trains, load_starting_units
from simulation import Simulation
from equipment import load_equipment, load_starting_equipment

from gameMap import Map
from gameGraphics import Graphics
from debugConsole import DebugConsole
import savegame
from savegame import SaveError
from screenMode import open_screen, toggle_fullscreen

# Ammo is counted in rounds: a soldier carries 10, so 1,000 is a basic load for 100 men.
TARGET_AMMO_STEP = 1000


class Game:
    def __init__(self, width: int = 800, height: int = 600, nation: str = "URU") -> None:
        pygame.init()

        # Window/screen setup
        self.screen = open_screen(width, height)
        pygame.display.set_caption("GBD")
        print("Game initialized with screen size:", width, "x", height)
        # Load game data
        
        self.map = Map(0, 0)
        print("Map object created.")
        self.running = True
        self.nation = nation
        geojson_path = PROJECT_DIR / "QgizFiles" / "provinces.geojson"
        nearby_csv_path = PROJECT_DIR / "QgizFiles" / "nearby_provinces.csv"
        centers_csv_path = PROJECT_DIR / "QgizFiles" / "province_centers.csv"
        pop_csv_path = PROJECT_DIR / "QgizFiles" / "pop.csv"
        rails_csv_path = PROJECT_DIR / "QgizFiles" / "starting_rails.csv"
        print("loading provinces")
        self.map.load_provinces(str(geojson_path), str(nearby_csv_path), str(centers_csv_path))
        print("provinces loaded, loading population")
        self.map.load_population(str(pop_csv_path))
        if rails_csv_path.exists():
            self.map.load_rails(str(rails_csv_path))
            print(f"rails loaded: {len(self.map.get_all_rails())}")
        else:
            print(f"WARNING: rails file not found at {rails_csv_path}")
        print("population loaded, loading nations")
        self.nation_manager = NationManager()
        nations_json_path = PROJECT_DIR / "QgizFiles" / "nations.json"
        self.nation_manager.load_from_json(str(nations_json_path))
        print("setting capitals from nations")
        self.map.set_capitals_from_nations(self.nation_manager)
        print("initializing startup province data (pre-units)")
        self.map.initialize_startup_provinces()
        

        # Load units and armies
        print("loading starting units")
        self.armies = load_starting_units()
        self.trains = load_starting_trains()
        print(f"starting trains loaded: {len(self.trains)}")
        self.equipment_types = load_equipment()
        print(f"equipment types loaded: {len(self.equipment_types)}")
        added_armybases = self.map.initialize_startup_unit_province_data(self.armies)
        print(f"startup province init complete ({added_armybases} army bases added)")
        applied = load_starting_equipment(self.equipment_types, self.armies, self.map)
        print(f"starting equipment rows applied: {applied}")
        

        # Simulation runs in its own thread (independent from render FPS)
        self.simulation = Simulation(
            nation_manager=self.nation_manager,
            game_map=self.map,
            armies=self.armies,
            trains=self.trains,
            equipment_types=self.equipment_types,
            player_nation=self.nation,
            tick_seconds=1.0,
            speed_multiplier=1.0,
        )
        self.simulation.pause()

        # Rendering helper
        art_path = PROJECT_DIR / "Art"
        self.graphics = Graphics(self, self.screen, str(art_path))
        self.simulation.on_player_nation_changed = self._on_player_nation_changed
        # Debug console: the ' key opens it.
        self.debug_console = DebugConsole(self)

        # Start zoomed out over the whole playable area.
        self.graphics.fit_playable_area()
        self.unit_selected = 0
        self.unit_multi_selected = []
        self.train_selected = None
        self.tf_selected = None
        self.province_selected = 0
        self._drag_select_active = False
        self._drag_select_moved = False
        self._drag_select_start = (0, 0)
        self._drag_select_current = (0, 0)
        self._autosave_month = (self.simulation.current_year, self.simulation.current_month)

    # --- Save and load -------------------------------------------------------------------

    def _save_extra(self):
        """UI-side state the game needs back after a load (unit numbering lives on Game)."""
        return {"unit_numbers": dict(getattr(self, "unit_numbers", {}))}

    def _order_ship(self, pos):
        """Right click with a task force selected: sail there (water, or a port), or shell an enemy shore."""
        navy = getattr(self.simulation, "navy", None)
        tf = navy.task_forces.get(str(self.tf_selected)) if navy is not None else None
        if tf is None or not navy.player_commands(tf):
            return
        wx, wy = self.graphics.screen_to_world(*pos)
        province = self.map.get_province_at_point(wx, wy)
        if province is None:
            return
        if pygame.key.get_mods() & pygame.KMOD_CTRL or navy.wants_bombard(tf, province["id"]):
            # Ctrl + right click (any task force with guns: it goes on shore bombardment), or a
            # plain right click on an enemy shore with a bombard task force: shell it (Shift: close in).
            stance = "close_in" if pygame.key.get_mods() & pygame.KMOD_SHIFT else "stand_off"
            with self.simulation.state_lock:
                ok, text = navy.order_bombard(tf.id, province["id"], stance)
            if not ok:
                self._message(f"{tf.name} can't bombard: {text}", error=True)
            return
        with self.simulation.state_lock:
            route = navy.player_order_move(tf.id, province["id"])
        if not route and navy.refusal:
            self._message(navy.refusal, error=True)

    def _show_navy_messages(self):
        """What happened to our ships (put in at a foreign port, asked to leave, interned...),
        the economy's news and the commanders' reports, all into the message bar."""
        navy = getattr(self.simulation, "navy", None)
        economy = getattr(self.simulation, "economy", None)
        notes = getattr(self.simulation, "player_messages", None)       # command, commanders' schemes
        for queue in (getattr(navy, "player_messages", None), getattr(economy, "player_messages", None), notes):
            while queue:
                self._message(queue.pop(0))

    def _message(self, text, error=False):
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(text, error)
        else:
            print(text)

    def save_to(self, path, what="Saved"):
        try:
            path = savegame.save_game(self.simulation, path, self._save_extra())
        except (SaveError, OSError) as error:
            self._message(f"Save failed: {error}", error=True)
            return None
        self._message(f"{what}: {savegame.save_name(path)}")
        return path

    def quicksave(self):
        return self.save_to(savegame.save_path(savegame.QUICKSAVE_NAME), "Quicksaved")

    def suggested_save_name(self):
        """What the Save dialog offers: the player's nation and the game date."""
        sim = self.simulation
        nation = None
        if self.nation_manager is not None and hasattr(self.nation_manager, "get_nation"):
            nation = self.nation_manager.get_nation(sim.player_nation)
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        label = getattr(nation, "name", None) or sim.player_nation
        return f"{label} {sim.current_day} {months[(sim.current_month - 1) % 12]} {sim.current_year}"

    def save_named(self, name=None):
        """Save under a name the player chose (the suggestion if none)."""
        try:
            path = savegame.save_path(name or self.suggested_save_name())
        except SaveError as error:
            self._message(f"Save failed: {error}", error=True)
            return None
        return self.save_to(path)

    def quickload(self):
        return self.load_from(savegame.save_path(savegame.QUICKSAVE_NAME))

    def load_from(self, path):
        """Load a save into the running game. On failure the game carries on untouched."""
        try:
            extra = savegame.load_game(self.simulation, path)
        except SaveError as error:
            self._message(f"Load failed: {error}", error=True)
            return False
        self._after_load(extra or {})
        sim = self.simulation
        self._message(f"Loaded {savegame.save_name(path)} "
                      f"({sim.current_day}/{sim.current_month}/{sim.current_year})")
        return True

    def _after_load(self, extra):
        """Point the UI at the loaded state: the simulation swapped its armies, trains and people."""
        sim = self.simulation
        self.armies = sim.armies
        self.trains = sim.trains
        self.map = sim.game_map
        self.nation_manager = sim.nation_manager
        numbers = extra.get("unit_numbers") or {}
        if numbers:
            self.unit_numbers = dict(numbers)
        else:
            self.__dict__.pop("unit_numbers", None)
        self._on_player_nation_changed(sim.player_nation)
        self.unit_selected = 0
        self.unit_multi_selected = []
        self.train_selected = None
        self.tf_selected = None
        self.province_selected = 0
        self._drag_select_active = False
        graphics = self.graphics
        for name in ("logistics_window", "industry_window", "politics_window", "people_window",
                     "hq_window", "war_window", "diplomacy_window", "port_window", "ship_design_window",
                     "naval_battle_window", "economy_window", "junta_window", "state_window"):
            window = getattr(graphics, name, None)
            if window is not None and getattr(window, "open", False) and hasattr(window, "close"):
                window.close()
        if hasattr(graphics, "close_people_overlay"):
            graphics.close_people_overlay()
        # Map drawings are cached by camera and tick; a load can go back to the same tick.
        graphics._map_cache = None
        graphics._map_cache_key_value = None
        graphics._fog_cache_key = None
        graphics._base_map_cache_key = None
        self._autosave_month = (sim.current_year, sim.current_month)

    def _check_autosave(self):
        """Autosave on the first day of each game month, keeping the last few."""
        sim = self.simulation
        month = (sim.current_year, sim.current_month)
        if month == self._autosave_month:
            return
        self._autosave_month = month      # the first frame of a new month (its first day in play)
        try:
            path = savegame.autosave(sim, self._save_extra())
        except (SaveError, OSError) as error:
            self._message(f"Autosave failed: {error}", error=True)
            return
        self._message(f"Autosaved: {savegame.save_name(path)}")

    def _on_player_nation_changed(self, tag):
        """The player changed sides (they follow their party in a civil war)."""
        self.nation = tag
        self.graphics.player_nation_tag = tag

    @staticmethod
    def _make_screen_rect(start: tuple[int, int], end: tuple[int, int]) -> pygame.Rect:
        left = min(start[0], end[0])
        top = min(start[1], end[1])
        width = abs(end[0] - start[0])
        height = abs(end[1] - start[1])
        return pygame.Rect(left, top, width, height)

    def _find_train_by_id(self, train_id):
        if train_id is None:
            return None
        return self.trains.get(str(train_id))

    def _get_next_army_id(self):
        highest_id = 0
        for army_id in self.armies.keys():
            try:
                numeric_id = int(army_id)
            except (TypeError, ValueError):
                continue
            if numeric_id > highest_id:
                highest_id = numeric_id
        return highest_id + 1

    def _get_player_army_id(self):
        for army_id, army in self.armies.items():
            if getattr(army, "nation", None) == self.nation:
                return army_id

        for army_id, army in self.armies.items():
            if self.graphics._is_player_side_nation(getattr(army, "nation", None)):
                return army_id

        return self._get_next_army_id()

    @staticmethod
    def ordinal(number):
        """1 -> "1st", 2 -> "2nd", 11 -> "11th", 23 -> "23rd"."""
        number = int(number)
        if 10 <= number % 100 <= 20:
            suffix = "th"
        else:
            suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
        return f"{number}{suffix}"

    def peek_unit_number(self, nation):
        """The national number the nation's next new unit will get.

        Counting starts after the units the nation already has, and a number
        is never handed out twice, even after a unit is lost.
        """
        counters = self.__dict__.setdefault("unit_numbers", {})
        if nation not in counters:
            counters[nation] = sum(
                1 for army in self.armies.values() for unit in army.units.values()
                if getattr(unit, "nation", None) == nation
            )
        return counters[nation] + 1

    def _take_unit_number(self, nation):
        number = self.peek_unit_number(nation)
        self.unit_numbers[nation] = number
        return number

    def _order_columns_to_unit(self, wx, wy):
        """Right click on one of our units with logistics units selected: they work for it.
        Returns True if that's what the click did."""
        target = self.graphics.get_unit_at_point(wx, wy)
        if target is None or getattr(target, "type", None) == 4:
            return False
        selected_ids = list(getattr(self, "unit_multi_selected", [])) or [self.unit_selected]
        columns = [self.graphics.get_unit_by_id(i) for i in selected_ids]
        columns = [c for c in columns if c is not None and c.id != target.id and self.simulation.player_commands(c)]
        if not columns or any(getattr(c, "type", None) != 4 for c in columns):
            return False
        messages = []
        for column in columns:
            ok, text = self.simulation.assign_logistics_to_unit(column.id, target.id)
            messages.append(text)
        print(" ".join(messages))
        return True

    def _order_bombard(self, province_id):
        """Ctrl + right click: the selected units with guns shell that neighbouring province."""
        selected_ids = list(getattr(self, "unit_multi_selected", [])) or [self.unit_selected]
        combat = self.simulation.combat
        messages = []
        with self.simulation._state_lock:
            for unit_id in selected_ids:
                unit = self.graphics.get_unit_by_id(unit_id)
                if unit is None or not self.simulation.player_commands(unit):
                    continue
                ok, text = combat.order_bombard(unit.id, province_id)
                if not ok:
                    text = f"{unit.name} can't bombard: {text}"
                messages.append(text)
            for text in dict.fromkeys(messages):
                combat.report(self.simulation.player_nation, text, public=True)
                print(text)

    def create_unit_in_province(self, province_id, name, type_of_unit, target_size):
        """Raise a new unit from a province's recruits.

        The unit starts with up to 100 recruits and fills up to target_size
        while it stays quartered at home. Returns (unit or None, message).
        """
        if not province_id:
            return None, "Select a province first."

        province = self.map.get_province_by_id(province_id)
        province_obj = self.map.get_province_object_by_id(province_id)
        if province is None or province_obj is None:
            return None, "Selected province is unavailable."

        if not self.graphics.can_create_unit_in_selected_province(province, province_obj):
            return None, "This province cannot create a unit right now."

        target_size = int(target_size)
        if target_size <= 0:
            return None, "Target size must be greater than 0."

        recruit_count = min(100, target_size, int(getattr(province_obj, "province_recruits", 0)))
        if recruit_count <= 0:
            return None, "No recruits available in this province."
        sim = getattr(self, "simulation", None)
        refuse = getattr(sim, "ministry_refusal", None)
        refusal = refuse("interior" if int(type_of_unit) == 6 else "war") if refuse is not None else ""
        if refusal:
            return None, refusal
        player = sim.people_manager.get_player() if sim is not None else None
        cost = sim.unit_creation_cost(target_size, type_of_unit) if sim is not None else 0
        if player is not None and player.influence_points < cost:
            return None, f"Raising this unit needs {cost} influence; you have {int(player.influence_points)}."
        if player is not None:
            player.influence_points -= cost

        base_name = str(name).strip() or f"{province.get('name', province_id)} Unit"
        number = self._take_unit_number(self.nation)
        name = f"{self.ordinal(number)} {base_name}"
        is_logistics = int(type_of_unit) == 4
        unit = self.create_unit(
            name=name,
            nation=self.nation,
            location=province_id,
            home=province_id,
            army=self._get_player_army_id(),
            soldiers=recruit_count,
            type_of_unit=int(type_of_unit),
            leader_id=0,
            reserve=0,
            # Logistics companies get horse wagons to carry supply for others.
            logistics=max(50, recruit_count // 2) if is_logistics else 0,
            suply=10,
            status=1,
        )
        unit.targetsize = target_size

        province_obj.add_soldiers(recruit_count)
        if unit.id not in province_obj.units_in_here:
            province_obj.units_in_here.append(unit.id)
        if unit.id not in province_obj.units_from_here:
            province_obj.units_from_here.append(unit.id)

        self.unit_selected = unit.id
        self.unit_multi_selected = [unit.id]
        self.train_selected = None
        self.tf_selected = None
        return unit, f"Created {name} ({unit.id})."

    def create_unit(
        self,
        *,
        name,
        nation,
        location,
        home,
        army,
        soldiers,
        type_of_unit,
        leader_id,
        reserve,
        logistics,
        suply,
        status=1,
        unit_id=None,
    ):
        """Create a new unit and store it in the selected army."""
        return create_unit(
            self.armies,
            name=name,
            nation=nation,
            location=location,
            home=home,
            army=army,
            soldiers=soldiers,
            type_of_unit=type_of_unit,
            leader_id=leader_id,
            reserve=reserve,
            logistics=logistics,
            suply=suply,
            status=status,
            unit_id=unit_id,
        )

    def create_logistics_unit(
        self,
        *,
        nation,
        location,
        home,
        army,
        name="Logistics Unit",
        soldiers=0,
        leader_id=0,
        reserve=0,
        logistics=10,
        suply=0,
        status=1,
        unit_id=None,
    ):
        """Create a logistics unit using the normal unit storage flow."""
        return create_logistics_unit(
            self.armies,
            nation=nation,
            location=location,
            home=home,
            army=army,
            name=name,
            soldiers=soldiers,
            leader_id=leader_id,
            reserve=reserve,
            logistics=logistics,
            suply=suply,
            status=status,
            unit_id=unit_id,
        )

    def toggle_selected_province_logistics_hub(self):
        """Toggle logistics hub state for selected province when player-side controlled."""
        if not self.province_selected:
            return False, "Select a province first."

        province = self.map.get_province_by_id(self.province_selected)
        province_obj = self.map.get_province_object_by_id(self.province_selected)
        if province is None or province_obj is None:
            return False, "Selected province is unavailable."

        if not self.graphics.can_toggle_logistic_hub_in_selected_province(province, province_obj):
            return False, "Only player-side provinces can change logistic hub state."

        is_hub = bool(getattr(province_obj, "logistic_hub", False))
        new_state = not is_hub
        province_obj.set_logistic_hub(new_state)

        if hasattr(self, "simulation") and self.simulation is not None:
            province_nation = getattr(province_obj, "controller", None) or getattr(province_obj, "owner", None) or self.nation
            self.simulation.set_logistics_hub(province_nation, self.province_selected, new_state)

        state = "enabled" if province_obj.is_logistic_hub() else "disabled"
        return True, f"Logistics hub {state} for province {self.province_selected}."

    def change_selected_province_target_suply(self, delta: int):
        """Adjust selected province target supply by delta for logistics planning."""
        if not self.province_selected:
            return False, "Select a province first."

        province = self.map.get_province_by_id(self.province_selected)
        province_obj = self.map.get_province_object_by_id(self.province_selected)
        if province is None or province_obj is None:
            return False, "Selected province is unavailable."

        if not self.graphics.can_toggle_logistic_hub_in_selected_province(province, province_obj):
            return False, "Only player-side provinces can change target supply."

        with self.simulation._state_lock:
            return self.simulation.change_province_target(self.province_selected, "suply", delta // 500)

    def change_selected_province_target_ammo(self, delta: int):
        """Adjust the selected province's ammo target: trains keep that much stockpiled there."""
        if not self.province_selected:
            return False, "Select a province first."
        province = self.map.get_province_by_id(self.province_selected)
        province_obj = self.map.get_province_object_by_id(self.province_selected)
        if province is None or province_obj is None:
            return False, "Selected province is unavailable."
        if not self.graphics.can_toggle_logistic_hub_in_selected_province(province, province_obj):
            return False, "Only player-side provinces can change target ammo."
        with self.simulation._state_lock:
            return self.simulation.change_province_target(self.province_selected, "ammo", delta // TARGET_AMMO_STEP)

    def key_handler(self) -> None:
        if self.debug_console.open:
            return                       # the arrow keys page the console's history
        if self.graphics.save_menu.blocking:
            return                       # "-" and "+" are typed into the save's name
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT]:
            self.graphics.move(-20 / max(self.graphics.camera_scale, 0.0001), 0)
        if keys[pygame.K_RIGHT]:
            self.graphics.move(20 / max(self.graphics.camera_scale, 0.0001), 0)
        if keys[pygame.K_UP]:
            self.graphics.move(0, 20 / max(self.graphics.camera_scale, 0.0001))
        if keys[pygame.K_DOWN]:
            self.graphics.move(0, -20 / max(self.graphics.camera_scale, 0.0001))
        if keys[pygame.K_EQUALS] or keys[pygame.K_PLUS]:
            self.graphics.zoom(1.1)
        if keys[pygame.K_MINUS]:
            self.graphics.zoom(0.9)

    def event_handler(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.MOUSEMOTION:
                if self._drag_select_active and event.buttons and event.buttons[0]:
                    self._drag_select_current = event.pos
                    dx = self._drag_select_current[0] - self._drag_select_start[0]
                    dy = self._drag_select_current[1] - self._drag_select_start[1]
                    if (dx * dx + dy * dy) >= 64:
                        self._drag_select_moved = True
            elif event.type == pygame.MOUSEWHEEL:
                if self.graphics.unit_creation_window.open or self.graphics.save_menu.blocking:
                    continue
                if event.y != 0:
                    if self.debug_console.blocks(pygame.mouse.get_pos()):
                        self.debug_console.handle_wheel(event.y * -3)
                        continue
                    if self.graphics.event_window.handle_wheel(*pygame.mouse.get_pos(), event.y):
                        continue
                    if self.graphics.message_bar.handle_wheel(*pygame.mouse.get_pos(), event.y):
                        continue
                    if self.graphics.logistics_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.industry_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.politics_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.people_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.hq_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.war_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.diplomacy_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.economy_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.junta_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.state_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.port_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.ship_design_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.naval_battle_window.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    if self.graphics.battle_panel.handle_wheel(*pygame.mouse.get_pos(), event.y * -3):
                        continue
                    self.graphics.scroll_people_overlay(event.y * -3)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if self.debug_console.blocks(event.pos):
                    continue
                if event.button == 1 and self.graphics.event_window.handle_click(*event.pos):
                    continue
                if event.button == 1 and self.graphics.save_menu.handle_click(*event.pos):
                    continue
                if self.graphics.event_window.active:
                    continue
                creation_window = self.graphics.unit_creation_window
                if creation_window.open:
                    if event.button == 1:
                        creation_window.handle_click(*event.pos)
                    continue
                if event.button == 1 and self.graphics.handle_person_link_click(*event.pos):
                    self._drag_select_active = False
                    continue
                sea_battle_window = self.graphics.naval_battle_window
                if event.button == 1 and sea_battle_window.handle_click(*event.pos):
                    continue
                if sea_battle_window.rect is not None and sea_battle_window.rect.collidepoint(event.pos):
                    continue
                design_window = self.graphics.ship_design_window
                if event.button == 1 and design_window.handle_click(*event.pos):
                    continue
                if design_window.rect is not None and design_window.rect.collidepoint(event.pos):
                    continue
                port_window = self.graphics.port_window
                if event.button == 1 and port_window.handle_click(*event.pos):
                    continue
                if port_window.rect is not None and port_window.rect.collidepoint(event.pos):
                    continue
                logistics_window = self.graphics.logistics_window
                if event.button == 1 and logistics_window.handle_click(*event.pos):
                    continue
                if logistics_window.rect is not None and logistics_window.rect.collidepoint(event.pos):
                    continue
                industry_window = self.graphics.industry_window
                if event.button == 1 and industry_window.handle_click(*event.pos):
                    continue
                if industry_window.rect is not None and industry_window.rect.collidepoint(event.pos):
                    continue
                politics_window = self.graphics.politics_window
                if event.button == 1 and politics_window.handle_click(*event.pos):
                    continue
                if politics_window.rect is not None and politics_window.rect.collidepoint(event.pos):
                    continue
                people_window = self.graphics.people_window
                if event.button == 1 and people_window.handle_click(*event.pos):
                    continue
                if people_window.rect is not None and people_window.rect.collidepoint(event.pos):
                    continue
                hq_window = self.graphics.hq_window
                if event.button == 1 and hq_window.handle_click(*event.pos):
                    continue
                if hq_window.rect is not None and hq_window.rect.collidepoint(event.pos):
                    continue
                war_window = self.graphics.war_window
                if event.button == 1 and war_window.handle_click(*event.pos):
                    continue
                if war_window.rect is not None and war_window.rect.collidepoint(event.pos):
                    continue
                diplomacy_window = self.graphics.diplomacy_window
                if event.button == 1 and diplomacy_window.handle_click(*event.pos):
                    continue
                if diplomacy_window.rect is not None and diplomacy_window.rect.collidepoint(event.pos):
                    continue
                economy_window = self.graphics.economy_window
                if event.button == 1 and economy_window.handle_click(*event.pos):
                    continue
                if economy_window.rect is not None and economy_window.rect.collidepoint(event.pos):
                    continue
                junta_window = self.graphics.junta_window
                if event.button == 1 and junta_window.handle_click(*event.pos):
                    continue
                if junta_window.rect is not None and junta_window.rect.collidepoint(event.pos):
                    continue
                state_window = self.graphics.state_window
                if event.button == 1 and state_window.handle_click(*event.pos):
                    continue
                if state_window.rect is not None and state_window.rect.collidepoint(event.pos):
                    continue
                if self.graphics.battle_panel.blocks(event.pos):
                    continue
                if event.button == 1 and self.graphics.handle_map_mode_click(*event.pos):
                    continue
                if self.graphics.message_bar.blocks(event.pos):
                    continue
                if event.button == 1:  # Left click
                    mx, my = event.pos
                    self._drag_select_active = True
                    self._drag_select_moved = False
                    self._drag_select_start = (mx, my)
                    self._drag_select_current = (mx, my)

                    if self.graphics.handle_people_ui_click(mx, my):
                        self._drag_select_active = False
                        continue

                    if self.graphics.is_province_logistics_hub_checkbox_point(mx, my):
                        changed, message = self.toggle_selected_province_logistics_hub()
                        print(message)
                        self._drag_select_active = False
                        continue

                    if self.graphics.is_province_target_suply_minus_point(mx, my):
                        changed, message = self.change_selected_province_target_suply(-500)
                        self.graphics.save_menu.show_message(message, error=not changed)
                        self._drag_select_active = False
                        continue

                    if self.graphics.is_province_target_suply_plus_point(mx, my):
                        changed, message = self.change_selected_province_target_suply(500)
                        self.graphics.save_menu.show_message(message, error=not changed)
                        self._drag_select_active = False
                        continue

                    if self.graphics.is_province_target_ammo_minus_point(mx, my):
                        changed, message = self.change_selected_province_target_ammo(-TARGET_AMMO_STEP)
                        self.graphics.save_menu.show_message(message, error=not changed)
                        self._drag_select_active = False
                        continue

                    if self.graphics.is_province_target_ammo_plus_point(mx, my):
                        changed, message = self.change_selected_province_target_ammo(TARGET_AMMO_STEP)
                        self.graphics.save_menu.show_message(message, error=not changed)
                        self._drag_select_active = False
                        continue

                    if self.graphics.is_province_create_unit_panel_point(mx, my):
                        self.graphics.unit_creation_window.open_for(self.province_selected)
                        self._drag_select_active = False
                        continue

                    if self.train_selected is not None:
                        selected_train = self._find_train_by_id(self.train_selected)
                        can_edit_train_status = self.graphics.can_edit_train_status(selected_train)
                        if can_edit_train_status and self.graphics.is_train_automatic_button_point(mx, my):
                            enabled = selected_train.set_automatic(not getattr(selected_train, "automatic", True))
                            print(f"Train {selected_train.id} automatic logistics {'on' if enabled else 'off'}")
                            self._drag_select_active = False
                            continue
                        if can_edit_train_status:
                            status_code = self.graphics.get_unit_status_option_at_point(mx, my)
                            if status_code is not None:
                                possible_status_fn = getattr(selected_train, "return_possible_status", None)
                                if (
                                    selected_train is not None
                                    and callable(possible_status_fn)
                                    and status_code in possible_status_fn()
                                ):
                                    selected_train.update_status(status_code)
                                    self.graphics._unit_status_dropdown_open = False
                                    status_getter = getattr(selected_train, "get_status", None)
                                    applied_status = status_getter() if callable(status_getter) else getattr(selected_train, "status", status_code)
                                    print(f"Set train {selected_train.id} status to {applied_status}")
                                self._drag_select_active = False
                                continue

                            if self.graphics._unit_status_combobox_rect and self.graphics._unit_status_combobox_rect.collidepoint(mx, my):
                                self._drag_select_active = False
                                self.graphics.toggle_unit_status_dropdown()
                                continue

                            if self.graphics.is_unit_status_panel_point(mx, my):
                                self._drag_select_active = False
                                continue
                        else:
                            self.graphics._unit_status_dropdown_open = False

                    if self.unit_selected != 0:
                        selected_unit = self.graphics.get_unit_by_id(self.unit_selected)
                        can_edit_status = self.graphics.can_edit_unit_status(selected_unit)
                        if can_edit_status:
                            can_edit_target_size = (
                                selected_unit is not None
                                and getattr(selected_unit, "location", None) == getattr(selected_unit, "home", None)
                            )
                            if can_edit_target_size:
                                if self.graphics.is_unit_target_size_panel_point(mx, my):
                                    self._drag_select_active = False
                                    self.graphics.begin_unit_target_size_input(selected_unit)
                                    continue
                                else:
                                    self.graphics.end_unit_target_size_input()
                            else:
                                self.graphics.end_unit_target_size_input()

                            if self.graphics.is_unit_target_size_panel_point(mx, my):
                                self._drag_select_active = False
                                continue

                            status_code = self.graphics.get_unit_status_option_at_point(mx, my)
                            if status_code is not None:
                                if selected_unit is not None and status_code in selected_unit.possible_status():
                                    selected_unit.update_status(status_code)
                                    self.graphics._unit_status_dropdown_open = False
                                    print(f"Set unit {selected_unit.id} status to {selected_unit.return_status()}")
                                self._drag_select_active = False
                                continue

                            if self.graphics._unit_status_combobox_rect and self.graphics._unit_status_combobox_rect.collidepoint(mx, my):
                                self._drag_select_active = False
                                self.graphics.toggle_unit_status_dropdown()
                                continue

                            if self.graphics.is_unit_status_panel_point(mx, my):
                                self._drag_select_active = False
                                continue
                        else:
                            self.graphics._unit_status_dropdown_open = False
                            self.graphics.end_unit_target_size_input()

                    wx, wy = self.graphics.screen_to_world(mx, my)

                    # Ships first: their markers sit on the water and just off the coast.
                    sea_battle = self.graphics.get_sea_battle_at_point(wx, wy)
                    if sea_battle is not None:
                        self.graphics.naval_battle_window.open_battle(sea_battle)
                        continue
                    port = self.graphics.get_port_at_point(wx, wy)
                    if port is not None:
                        self.graphics.port_window.open_port(port)
                        self.province_selected = port
                        continue
                    tf = self.graphics.get_ship_at_point(wx, wy, after=self.tf_selected)
                    if tf is not None:
                        self.train_selected = None
                        self.tf_selected = tf.id
                        self.unit_selected = 0
                        self.unit_multi_selected = []
                        self.province_selected = tf.location
                        self.graphics.close_people_overlay()
                        self.graphics._unit_status_dropdown_open = False
                        self.graphics.end_unit_target_size_input()
                        continue

                    # Check train clicks first.
                    train = self.graphics.get_train_at_point(wx, wy)
                    if train is not None:
                        self.train_selected = str(train.id)
                        self.tf_selected = None
                        self.unit_selected = 0
                        self.unit_multi_selected = []
                        self.province_selected = getattr(train, "location", 0)
                        self.graphics.close_people_overlay()
                        self.graphics._unit_status_dropdown_open = False
                        self.graphics.end_unit_target_size_input()
                        print(f"Clicked on train {train.id} (Nation: {train.nation})")
                        continue

                    # Check for unit clicks first (they're on top)
                    unit = self.graphics.get_unit_at_point(wx, wy)
                    if unit:
                        if unit.id == self.unit_selected:
                            cycled = self.graphics.get_next_visible_unit_in_province(unit.id)
                            if cycled is not None:
                                unit = cycled

                        print(f"Clicked on unit {unit.id} (Army {unit.army}, Nation: {unit.nation})")
                        self.train_selected = None
                        self.tf_selected = None
                        self.unit_selected = unit.id
                        self.unit_multi_selected = [unit.id]
                        self.province_selected = unit.location
                        self.graphics.close_people_overlay()
                        self.graphics._unit_status_dropdown_open = False
                        self.graphics.end_unit_target_size_input()
                    else:
                        # Then check for province clicks
                        province = self.map.get_province_at_point(wx, wy)
                        if province:
                            self.province_selected = province["id"]
                            self.train_selected = None
                            self.tf_selected = None
                            self.unit_selected = 0  # Deselect unit if clicked on a province
                            self.unit_multi_selected = []
                            self.graphics.close_people_overlay()
                            self.graphics._unit_status_dropdown_open = False
                            self.graphics.end_unit_target_size_input()
                            print(f"Clicked on province {province['id']}")
                        else:
                            print("Clicked outside any province or unit")
                            self.train_selected = None
                            self.tf_selected = None
                            self.unit_selected = 0  # Deselect unit if clicked on empty space
                            self.unit_multi_selected = []
                            self.province_selected = 0
                            self.graphics.close_people_overlay()
                            self.graphics._unit_status_dropdown_open = False
                            self.graphics.end_unit_target_size_input()
            elif event.type == pygame.MOUSEBUTTONUP:
                if self.graphics.save_menu.blocking:
                    self._drag_select_active = False
                    continue
                if self.graphics.event_window.active:
                    self._drag_select_active = False
                    continue
                if self.graphics.unit_creation_window.open:
                    self._drag_select_active = False
                    continue
                logistics_rect = self.graphics.logistics_window.rect
                if logistics_rect is not None and logistics_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                industry_rect = self.graphics.industry_window.rect
                if industry_rect is not None and industry_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                politics_rect = self.graphics.politics_window.rect
                if politics_rect is not None and politics_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                people_rect = self.graphics.people_window.rect
                if people_rect is not None and people_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                hq_rect = self.graphics.hq_window.rect
                if hq_rect is not None and hq_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                war_rect = self.graphics.war_window.rect
                if war_rect is not None and war_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                diplomacy_rect = self.graphics.diplomacy_window.rect
                if diplomacy_rect is not None and diplomacy_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                economy_rect = self.graphics.economy_window.rect
                if economy_rect is not None and economy_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                junta_rect = self.graphics.junta_window.rect
                if junta_rect is not None and junta_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                state_rect = self.graphics.state_window.rect
                if state_rect is not None and state_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                design_rect = self.graphics.ship_design_window.rect
                if design_rect is not None and design_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                port_rect = self.graphics.port_window.rect
                if port_rect is not None and port_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                sea_battle_rect = self.graphics.naval_battle_window.rect
                if sea_battle_rect is not None and sea_battle_rect.collidepoint(event.pos) and not self._drag_select_active:
                    self._drag_select_active = False
                    continue
                if event.button == 1 and self._drag_select_active:
                    self._drag_select_current = event.pos
                    if self._drag_select_moved:
                        selection_rect = self._make_screen_rect(self._drag_select_start, self._drag_select_current)
                        selected_units = self.graphics.get_units_in_screen_rect(selection_rect)

                        if selected_units:
                            selected_ids = [unit.id for unit in selected_units]
                            self.train_selected = None
                            self.tf_selected = None
                            self.unit_multi_selected = selected_ids
                            self.unit_selected = selected_ids[0]
                            self.province_selected = getattr(selected_units[0], "location", 0)
                            self.graphics.close_people_overlay()
                            self.graphics._unit_status_dropdown_open = False
                            self.graphics.end_unit_target_size_input()
                            print(f"Drag-selected {len(selected_ids)} units")
                        else:
                            self.train_selected = None
                            self.tf_selected = None
                            self.unit_multi_selected = []
                            self.unit_selected = 0

                    self._drag_select_active = False
                    self._drag_select_moved = False
                elif event.button == 3:  # Right click
                    if self.tf_selected is not None:
                        self._order_ship(event.pos)
                        continue
                    if self.train_selected is not None:
                        train = self._find_train_by_id(self.train_selected)
                        if train is None:
                            print("Selected train was not found.")
                            continue

                        mx, my = event.pos
                        wx, wy = self.graphics.screen_to_world(mx, my)
                        province = self.map.get_province_at_point(wx, wy)
                        if province is None:
                            print("Right click on a province to set train destination.")
                            continue

                        path = self.simulation.train_pathing(train.id, province["id"])
                        if path:
                            print(f"Queued train {train.id} movement via rail path: {path}")
                        else:
                            print("No rail path to destination.")
                        continue

                    if self.unit_selected != 0:
                        mx, my = event.pos
                        wx, wy = self.graphics.screen_to_world(mx, my)
                        if self._order_columns_to_unit(wx, wy):
                            continue
                        province = self.map.get_province_at_point(wx, wy)
                        if province and pygame.key.get_mods() & pygame.KMOD_CTRL:
                            self._order_bombard(province["id"])
                            continue
                        if province:
                            selected_ids = list(getattr(self, "unit_multi_selected", []))
                            if not selected_ids:
                                selected_ids = [self.unit_selected]

                            queued_count = 0
                            blocked_ids = []
                            failed_ids = []

                            for unit_id in selected_ids:
                                unit = self.graphics.get_unit_by_id(unit_id)
                                if unit is None:
                                    failed_ids.append(unit_id)
                                    continue

                                if not self.simulation.player_commands(unit):
                                    continue           # someone else's unit: look, don't touch
                                if province["id"] == unit.location and unit.status != 18:
                                    # A right click on its own province cancels the march.
                                    stopped, text = self.simulation.stop_unit(unit.id)
                                    if text:
                                        self._message(text)
                                    queued_count += 1 if stopped else 0
                                    continue
                                if unit.status in (0, 11, 13, 18):
                                    if unit.status == 18:
                                        self._message(f"{unit.name} is at sea: new orders once it lands.", error=True)
                                    blocked_ids.append(unit.id)
                                    continue

                                self.simulation.cancel_sea_move(unit.id)
                                # Through its commander, who may stall, lose or refuse it (commanderSchemes);
                                # with no way by land, by troop ship between friendly ports (troopMoves).
                                outcome, text = self.simulation.order_unit_move(unit.id, province["id"])
                                if outcome == "none":
                                    if text and not getattr(self.simulation, "path_refusal", None):
                                        self._message(text, error=True)
                                        blocked_ids.append(unit.id)
                                    else:
                                        failed_ids.append(unit.id)
                                else:
                                    queued_count += 1
                                    if text and outcome == "moving":
                                        self._message(text)

                            if queued_count > 0:
                                print(f"Queued movement for {queued_count} unit(s) to province {province['id']}.")
                            if blocked_ids:
                                print(f"Blocked (status): {blocked_ids}")
                            refusal = getattr(self.simulation, "path_refusal", None)
                            if refusal and failed_ids:
                                self._message(refusal, error=True)
                            if failed_ids and queued_count == 0:
                                print("No valid route found for selected units.")
                            elif failed_ids:
                                print(f"No route for: {failed_ids}")
                        else:
                            print("Right click on a province to set destination.")
                    else:
                        print("Select a unit first with left click.")
                    
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                toggle_fullscreen()
            elif event.type == pygame.KEYDOWN:
                if self.debug_console.handle_key(event):
                    continue
                if self.graphics.save_menu.handle_key(event):
                    continue                     # typing a save's name
                if event.key == pygame.K_F5:
                    self.quicksave()
                    continue
                if event.key == pygame.K_F9:
                    self.quickload()
                    continue
                if self.graphics.event_window.active:
                    continue                     # an event waits for its answer
                if self.graphics.unit_creation_window.handle_key(event):
                    continue
                selected_unit = self.graphics.get_unit_by_id(self.unit_selected) if self.unit_selected else None
                if (
                    selected_unit is not None
                    and self.graphics.can_edit_unit_status(selected_unit)
                    and self.graphics.is_unit_target_size_input_active()
                ):
                    if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        ok, message = self.graphics.commit_unit_target_size_input(selected_unit)
                        print(message)
                        if ok:
                            self.graphics.end_unit_target_size_input()
                        continue
                    if event.key == pygame.K_BACKSPACE:
                        self.graphics.backspace_unit_target_size_input()
                        continue
                    if event.key == pygame.K_ESCAPE:
                        self.graphics.end_unit_target_size_input()
                        continue
                    if event.unicode and event.unicode.isdigit():
                        self.graphics.append_unit_target_size_digit(event.unicode)
                        continue

                if event.key == pygame.K_0:
                    self.simulation.set_speed(0.0)
                    print("Simulation speed set to 0.0x")
                elif event.key == pygame.K_1:
                    self.simulation.set_speed(1.0)
                    print("Simulation speed set to 1.0x")
                elif event.key == pygame.K_2:
                    self.simulation.set_speed(2.0)
                    print("Simulation speed set to 2.0x")
                elif event.key == pygame.K_3:
                    self.simulation.set_speed(3.0)
                    print("Simulation speed set to 3.0x")
                elif event.key == pygame.K_4:
                    self.simulation.set_speed(5.0)
                    print("Simulation speed set to 5.0x")
                elif event.key == pygame.K_5:
                    self.simulation.set_speed(24.0)
                    print("Simulation speed set to 24.0x (a day a second)")
                elif event.key == pygame.K_l:
                    self.graphics.logistics_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.logistics_window.open:
                    self.graphics.logistics_window.close()
                elif event.key == pygame.K_i:
                    self.graphics.industry_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.industry_window.open:
                    self.graphics.industry_window.close()
                elif event.key == pygame.K_p:
                    self.graphics.politics_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.politics_window.open:
                    self.graphics.politics_window.close()
                elif event.key == pygame.K_c:
                    self.graphics.people_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.people_window.open:
                    self.graphics.people_window.close()
                elif event.key == pygame.K_h:
                    self.graphics.hq_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.hq_window.open:
                    self.graphics.hq_window.close()
                elif event.key == pygame.K_w:
                    self.graphics.war_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.war_window.open:
                    self.graphics.war_window.close()
                elif event.key == pygame.K_d:
                    self.graphics.diplomacy_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.diplomacy_window.open:
                    self.graphics.diplomacy_window.close()
                elif event.key == pygame.K_e:
                    self.graphics.economy_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.economy_window.open:
                    self.graphics.economy_window.close()
                elif event.key == pygame.K_j:
                    self.graphics.junta_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.junta_window.open:
                    self.graphics.junta_window.close()
                elif event.key == pygame.K_f:
                    self.graphics.state_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.state_window.open:
                    self.graphics.state_window.close()
                elif event.key == pygame.K_n:
                    self.graphics.ship_design_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.ship_design_window.open:
                    self.graphics.ship_design_window.close()
                elif event.key == pygame.K_b:
                    self.graphics.naval_battle_window.toggle()
                elif event.key == pygame.K_ESCAPE and self.graphics.naval_battle_window.open:
                    self.graphics.naval_battle_window.close()
                elif event.key == pygame.K_ESCAPE and self.graphics.port_window.open:
                    self.graphics.port_window.close()
                elif event.key == pygame.K_TAB:
                    self.graphics.cycle_map_mode()
                elif event.key == pygame.K_F3:
                    self.graphics.show_debug_connections = not self.graphics.show_debug_connections
                elif event.key == pygame.K_SPACE:
                    paused = self.simulation.toggle_pause()
                    print(f"Simulation {'paused' if paused else 'resumed'}")
        return True
    
    
    def run(self) -> None:
        clock = pygame.time.Clock()
        self.simulation.start()

        try:
            while self.running:
                # Input and drawing read and change the same state the simulation
                # thread updates, so do them while holding the simulation lock.
                with self.simulation.state_lock:
                    self.event_handler()

                    self.key_handler()

                    self.graphics.draw()

                    self._check_autosave()
                    self._show_navy_messages()

                # Wait for the next frame outside the lock so the simulation can tick.
                clock.tick(60)
        finally:
            self.simulation.stop()
            self.simulation.join(timeout=1.0)
            pygame.quit()

    
    

