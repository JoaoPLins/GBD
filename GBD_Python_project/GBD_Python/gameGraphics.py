import pygame
import math
from typing import Optional, Tuple, Dict
from pathlib import Path

from shapely.geometry import Polygon as ShapelyPolygon
from shapely.ops import unary_union

import uiTheme as theme
import combat
import navy as naval
import navalCombat as naval_combat
from types import SimpleNamespace
from politics import AP_MAX
from ranks import rank_name
from logisticsWindow import LogisticsWindow
from industryWindow import IndustryWindow
from politicsWindow import PoliticsWindow
from peopleWindow import PeopleWindow
from hqWindow import HQWindow
from battlePanel import BattlePanel
from warWindow import WarWindow
from diplomacyWindow import DiplomacyWindow
from economyWindow import EconomyWindow
from juntaWindow import JuntaWindow
from stateWindow import StateWindow
from portWindow import PortWindow
from navalBattleWindow import NavalBattleWindow
from shipDesigner import ShipDesignWindow
from saveMenu import SaveMenu
from messageBar import MessageBar
import unitSpeed
from eventWindow import EventWindow
from unitCreationWindow import UnitCreationWindow


NAVY_RIBBON = (40, 84, 176)        # a naval brigade the player doesn't command
MINISTRY_RIBBONS = {"interior": ("INTERIOR", (52, 112, 64)),   # militia and the Home Army: the Interior's
                    "war": ("GOVT", (122, 58, 46))}           # the army, while the War ministry isn't ours

class Graphics:
    def __init__(self, game, screen, art_path: str = "Art"):
        self.game = game
        self.screen = screen
        self.art_path = Path(art_path)

        # Camera state (world -> screen transform)
        self.camera_origin: Tuple[float, float] = (0.0, 0.0)
        self.camera_scale: float = 1.0
        
        # Image cache
        self.images: Dict[str, pygame.Surface] = {}
        self.base_map_image: Optional[pygame.Surface] = None
        self.base_map_world_origin: Tuple[float, float] = (0.0, 0.0)
        self.base_map_pixels_per_unit: float = 1.0
        self._base_map_screen_cache: Optional[pygame.Surface] = None
        self._base_map_cache_key: Optional[Tuple[float, float, float, int, int]] = None
        self.rbar_image: Optional[pygame.Surface] = None
        _screen_h = screen.get_height()
        _ui_font_size = max(14, min(22, _screen_h // 50))
        self.ui_font: pygame.font.Font = pygame.font.Font(None, _ui_font_size)
        self._unit_portrait_cache: Dict[str, Optional[pygame.Surface]] = {}
        self._unit_icon_cache: Dict[str, Optional[pygame.Surface]] = {}
        self._unit_flag_cache: Dict[str, Optional[pygame.Surface]] = {}
        self.fog_of_war = 1 #0 = off. 1 = on
        self.player_nation_tag = self._get_player_nation_tag()
        self._unit_status_dropdown_open: bool = False
        self._unit_status_combobox_rect: Optional[pygame.Rect] = None
        self._unit_status_dropdown_rects: list[tuple[pygame.Rect, int]] = []
        self._unit_target_size_input_rect: Optional[pygame.Rect] = None
        self._unit_target_size_input_active: bool = False
        self._unit_target_size_input_text: str = ""
        self._unit_screen_rects: Dict[int, pygame.Rect] = {}
        self._unit_draw_order: list[int] = []
        self._unit_stack_hitboxes: list[tuple[pygame.Rect, list[int]]] = []
        self._train_screen_rects: Dict[str, pygame.Rect] = {}
        self._ship_screen_rects: Dict[str, pygame.Rect] = {}
        self._port_screen_rects: Dict[int, pygame.Rect] = {}
        self._train_draw_order: list[str] = []
        self._province_create_unit_button_rect: Optional[pygame.Rect] = None
        self._province_logistics_hub_checkbox_rect: Optional[pygame.Rect] = None
        self._province_target_suply_minus_rect: Optional[pygame.Rect] = None
        self._province_target_suply_plus_rect: Optional[pygame.Rect] = None
        self._province_target_ammo_minus_rect: Optional[pygame.Rect] = None
        self._province_target_ammo_plus_rect: Optional[pygame.Rect] = None
        self._people_button_rect: Optional[pygame.Rect] = None
        self._train_automatic_button_rect: Optional[pygame.Rect] = None

        # Theme / map rendering caches
        self.show_debug_connections: bool = False  # F3 toggles the province-connection debug lines
        self._paper_texture: Optional[pygame.Surface] = None
        self._steel_panel: Optional[pygame.Surface] = None
        self._nation_border_key = None
        self._nation_border_rings: list = []  # world-coordinate rings of nation and coast borders
        self._label_fonts: Dict[int, pygame.font.Font] = {}
        self.panel_width: int = 304
        self.map_mode: str = "political"
        self._map_mode_button_rects: list = []  # (rect, mode key)
        # Unit filters ("militia", "all", "others"): units the player chose not to see on the map.
        self.unit_filters: set = set()
        self._unit_filter_button_rects: list = []  # (rect, filter key)
        
        self.logistics_window = LogisticsWindow(self)
        self.industry_window = IndustryWindow(self)
        self.politics_window = PoliticsWindow(self)
        self.people_window = PeopleWindow(self)
        self._person_links: list = []
        self.event_window = EventWindow(self)
        self.hq_window = HQWindow(self)
        self.battle_panel = BattlePanel(self)
        self.war_window = WarWindow(self)
        self.diplomacy_window = DiplomacyWindow(self)
        self.economy_window = EconomyWindow(self)
        self.junta_window = JuntaWindow(self)
        self.state_window = StateWindow(self)
        self.port_window = PortWindow(self)
        self.ship_design_window = ShipDesignWindow(self)
        self.naval_battle_window = NavalBattleWindow(self)
        self.save_menu = SaveMenu(self)
        self.message_bar = MessageBar(self)
        self.unit_creation_window = UnitCreationWindow(self)

        # Load base map if available
        self._load_base_map()
        self._load_ui_assets()

    def _get_player_nation_tag(self) -> Optional[str]:
        """Return the player nation tag configured on the game, if any."""
        nation_tag = str(getattr(self.game, "nation", "")).strip()
        return nation_tag or None

    def _get_root_nation_tag(self, nation_tag: Optional[str]) -> Optional[str]:
        """Return the top-level nation tag for a nation or substate."""
        if not nation_tag:
            return nation_tag

        manager = getattr(self.game, "nation_manager", None)
        if manager is None:
            return nation_tag

        current_tag = nation_tag
        visited = set()
        while current_tag and current_tag not in visited:
            visited.add(current_tag)
            nation = manager.get_nation(current_tag)
            if nation is None or not nation.parent:
                return current_tag
            current_tag = nation.parent

        return nation_tag

    def _is_player_side_nation(self, nation_tag: Optional[str]) -> bool:
        """Return True when a nation belongs to the player side or one of its substates."""
        player_root = self._get_root_nation_tag(self._get_player_nation_tag())
        if player_root is None:
            return False

        return self._get_root_nation_tag(nation_tag) == player_root

    def _province_is_player_controlled(self, province: dict) -> bool:
        """Return True when the province is owned or controlled by the player side."""
        for tag_key in ("controler", "owner"):
            if self._is_player_side_nation(province.get(tag_key)):
                return True
        return False

    def _province_has_player_side_unit(self, province: dict) -> bool:
        """Return True when a player-side unit is stationed in the province."""
        province_id = province.get("id")
        if province_id is None:
            return False

        armies = getattr(self.game, "armies", {})
        for army in armies.values():
            for unit in army.get_all_units():
                if getattr(unit, "location", None) == province_id and self._is_player_side_nation(getattr(unit, "nation", None)):
                    return True

        return False

    def _province_is_visible_under_fog(self, province: dict) -> bool:
        """Return True when a province should stay lit under fog of war."""
        if not self.fog_of_war:
            return True

        if self._province_is_player_controlled(province):
            return True

        if self._province_has_player_side_unit(province):
            return True

        # Our ships light the water they sail and the shores beside it (navy.lit_by).
        if province.get("id") in self._naval_sight()[0]:
            return True

        for nearby_id in province.get("nearby_provinces", []):
            nearby_province = self.game.map.get_province_by_id(nearby_id)
            if nearby_province and (
                self._province_is_player_controlled(nearby_province)
                or self._province_has_player_side_unit(nearby_province)
            ):
                return True

        return False

    def _is_unit_visible_to_player(self, unit) -> bool:
        """Return True when a unit should be visible to the player under fog of war."""
        if not self.fog_of_war:
            return True

        if self._is_player_side_nation(getattr(unit, "nation", None)):
            return True

        for spotter_id in getattr(unit, "spoted_by", []):
            spotter = self._find_unit_by_id(spotter_id)
            if spotter is not None and self._is_player_side_nation(getattr(spotter, "nation", None)):
                return True

        # Units our task forces have spotted ashore (navy.spot_land).
        return getattr(unit, "id", None) in self._naval_sight()[1]

    @staticmethod
    def _shade_color(color: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
        """Darken a color by multiplying each channel by factor."""
        return tuple(max(0, min(255, int(channel * factor))) for channel in color)

    def _load_ui_assets(self) -> None:
        """Load UI overlays such as Art/UI/RBar.png."""
        screen_h = self.screen.get_height()
        if screen_h >= 1080:
            candidates = [
                self.art_path / "UI" / "RBar1080.png",
                self.art_path / "ui" / "RBar1080.png",
                self.art_path / "UI" / "RBar.png",
                self.art_path / "ui" / "RBar.png",
            ]
        else:
            candidates = [
                self.art_path / "UI" / "RBar.png",
                self.art_path / "ui" / "RBar.png",
            ]

        for ui_path in candidates:
            if ui_path.exists():
                try:
                    self.rbar_image = pygame.image.load(str(ui_path)).convert_alpha()
                    print(f"Loaded UI bar: {ui_path}")
                    break
                except Exception as e:
                    print(f"Failed to load UI bar {ui_path}: {e}")

        if self.rbar_image is None:
            print("UI bar not found (expected Art/UI/RBar.png or Art/ui/RBar.png)")

    def _load_base_map(self) -> None:
        """Load the base map image from Art/baseMap/provincemapbase.png"""
        print(f"Art path: {self.art_path}")
        print(f"Art path exists: {self.art_path.exists()}")
        
        base_map_path = self.art_path / "baseMap" / "provincemapbase.png"
        
        print(f"Looking for base map at: {base_map_path}")
        print(f"Full path: {base_map_path.resolve()}")
        
        if base_map_path.exists():
            try:
                self.base_map_image = pygame.image.load(str(base_map_path))
                # Grey out the rest of the continent: it's outside the playable area.
                self.base_map_image.fill(theme.OUT_OF_PLAY, special_flags=pygame.BLEND_MULT)
                print(f"✓ Loaded base map: {base_map_path}")
                print(f"  Base map size: {self.base_map_image.get_size()}")
                print(f"  Screen size: {self.screen.get_size()}")
                print("  Base map world mapping: ix=x, iy=-y")
            except Exception as e:
                print(f"✗ Failed to load base map: {e}")
        else:
            print(f"✗ Base map not found at: {base_map_path}")
            # List what's in the Art directory
            if self.art_path.exists():
                print(f"Contents of {self.art_path}:")
                for item in self.art_path.iterdir():
                    print(f"  - {item.name}")

    def _base_map_level_for_zoom(self):
        """Pick the smallest pre-shrunk copy of the base map that is still at least screen resolution.

        Rescaling the full 10000px image on every camera move was the main cost when panning.
        """
        levels = getattr(self, "_base_map_levels", None)
        if levels is None:
            levels = [(self.base_map_image, self.base_map_pixels_per_unit)]
            image, ppu = levels[0]
            while image.get_width() > 1500:
                image = pygame.transform.smoothscale(image, (image.get_width() // 2, image.get_height() // 2))
                ppu /= 2.0
                # Display pixel format makes blits much faster.
                levels.append((image.convert_alpha() if pygame.display.get_surface() else image, ppu))
            self._base_map_levels = levels
        for image, ppu in reversed(levels):
            # Allow up to ~1.7x upscaling: it's a greyed-out background, slight softness is fine.
            if ppu >= self.camera_scale * 0.6:
                return image, ppu
        return levels[0]

    def _draw_base_map(self) -> None:
        """Draw only the visible world-aligned crop of the base map."""
        if self.base_map_image is None:
            return

        screen_w, screen_h = self.screen.get_size()
        ox, oy = self.camera_origin
        cache_key = (round(ox, 3), round(oy, 3), round(self.camera_scale, 5), screen_w, screen_h)

        if self._base_map_screen_cache is not None and self._base_map_cache_key == cache_key:
            self.screen.blit(self._base_map_screen_cache, (0, 0))
            return

        bx, by = self.base_map_world_origin
        image, ppu = self._base_map_level_for_zoom()
        if ppu <= 0:
            return

        # Visible world rectangle.
        w_left, w_top = self.screen_to_world(0, 0)
        w_right, w_bottom = self.screen_to_world(screen_w, screen_h)

        min_wx = min(w_left, w_right)
        max_wx = max(w_left, w_right)
        min_wy = min(w_top, w_bottom)
        max_wy = max(w_top, w_bottom)

        # World -> image mapping: ix = (x - bx) * ppu, iy = (by - y) * ppu
        ix0 = int((min_wx - bx) * ppu)
        ix1 = int((max_wx - bx) * ppu)
        iy0 = int((by - max_wy) * ppu)
        iy1 = int((by - min_wy) * ppu)

        img_w, img_h = image.get_size()
        crop_left = max(0, min(ix0, ix1))
        crop_top = max(0, min(iy0, iy1))
        crop_right = min(img_w, max(ix0, ix1))
        crop_bottom = min(img_h, max(iy0, iy1))

        if crop_right <= crop_left or crop_bottom <= crop_top:
            return

        crop_rect = pygame.Rect(crop_left, crop_top, crop_right - crop_left, crop_bottom - crop_top)
        crop_surface = image.subsurface(crop_rect)

        # Convert crop bounds back to world to place the image correctly on screen.
        world_left = bx + crop_left / ppu
        world_right = bx + crop_right / ppu
        world_top = by - crop_top / ppu
        world_bottom = by - crop_bottom / ppu

        s_left, s_top = self.world_to_screen(world_left, world_top)
        s_right, s_bottom = self.world_to_screen(world_right, world_bottom)

        dest_x = min(s_left, s_right)
        dest_y = min(s_top, s_bottom)
        dest_w = abs(s_right - s_left)
        dest_h = abs(s_bottom - s_top)
        if dest_w <= 0 or dest_h <= 0:
            return

        scaled = pygame.transform.scale(crop_surface, (dest_w, dest_h))
        cached_surface = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
        cached_surface.blit(scaled, (dest_x, dest_y))

        self._base_map_screen_cache = cached_surface
        self._base_map_cache_key = cache_key
        self.screen.blit(cached_surface, (0, 0))
    
    def load_image(self, image_path: str) -> Optional[pygame.Surface]:
        """Load an image from the art directory and cache it."""
        if image_path in self.images:
            return self.images[image_path]
        
        full_path = self.art_path / image_path
        
        if not full_path.exists():
            print(f"Image not found: {full_path}")
            return None
        
        try:
            image = pygame.image.load(str(full_path))
            self.images[image_path] = image
            return image
        except Exception as e:
            print(f"Failed to load image {full_path}: {e}")
            return None

    def reset_camera(self) -> None:
        """Reset the camera to fit the entire map."""
        bbox = self.game.map.get_bbox()
        if bbox is None:
            return
        self._set_camera_from_bbox(bbox)

    def _set_camera_from_bbox(self, bbox: Tuple[float, float, float, float]) -> None:
        min_x, min_y, max_x, max_y = bbox
        width = max_x - min_x
        height = max_y - min_y

        screen_w, screen_h = self.screen.get_size()

        if width <= 0 or height <= 0:
            self.camera_scale = 1.0
        else:
            # Leave a bit of padding to avoid clipping to the screen edges.
            padding = 0.85
            self.camera_scale = min(screen_w / width, screen_h / height) * padding

        # Center the camera on the bounding box center
        self.camera_origin = ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
        self._base_map_cache_key = None

    def pan_to_province(self, province_id: int) -> None:
        """Move the view so the province is in the middle of the map area, keeping the zoom."""
        province = self.game.map.get_province_by_id(province_id)
        if province is None:
            return
        x, y = self._get_province_center(province)
        # The side panel covers the right of the screen: aim at the middle of what's left.
        self.camera_origin = (x + self.panel_width * 0.5 / max(self.camera_scale, 0.0001), y)

    def center_on_province_id(self, province_id: int) -> None:
        """Center the view on the given province ID."""
        province = self.game.map.get_province_by_id(province_id)
        if province is None:
            self.reset_camera()
            return

        bbox = self.game.map.get_bbox(province)
        if bbox is None:
            return

        self._set_camera_from_bbox(bbox)

    def fit_playable_area(self) -> None:
        """Zoom out to show every land province, centred in the map area left of the side panel."""
        pts = []
        for province in self.game.map.get_all_provinces():
            if province.get("is_water"):
                continue
            for poly in province["polygons"]:
                pts.extend(poly)
        if not pts:
            self.reset_camera()
            return
        min_x = min(p[0] for p in pts)
        max_x = max(p[0] for p in pts)
        min_y = min(p[1] for p in pts)
        max_y = max(p[1] for p in pts)
        screen_w, screen_h = self.screen.get_size()
        map_w = max(100, screen_w - self.panel_width)
        width = max(1e-9, max_x - min_x)
        height = max(1e-9, max_y - min_y)
        self.camera_scale = min(map_w / width, screen_h / height) * 0.9
        # Shift the camera right by half the panel so the map is centred in the visible area.
        shift = (self.panel_width / 2.0) / self.camera_scale
        self.camera_origin = ((min_x + max_x) / 2.0 + shift, (min_y + max_y) / 2.0)
        self._base_map_cache_key = None

    def move(self, dx: float, dy: float) -> None:
        """Move (pan) the viewport by (dx, dy) in world coordinates."""
        ox, oy = self.camera_origin
        self.camera_origin = (ox + dx, oy + dy)
        self._base_map_cache_key = None

    def zoom(self, factor: float) -> None:
        """Zoom the camera by a factor (e.g., 1.1 to zoom in, 0.9 to zoom out)."""
        self.camera_scale *= factor
        # Clamp to reasonable bounds
        self.camera_scale = max(0.1, min(100.0, self.camera_scale))
        self._base_map_cache_key = None

    def world_to_screen(self, x: float, y: float) -> Tuple[int, int]:
        """Transform a point in world coordinates to screen coordinates."""
        screen_w, screen_h = self.screen.get_size()
        ox, oy = self.camera_origin

        sx = (x - ox) * self.camera_scale + screen_w * 0.5
        sy = screen_h * 0.5 - (y - oy) * self.camera_scale

        return int(sx), int(sy)

    def screen_to_world(self, sx: int, sy: int) -> Tuple[float, float]:
        """Transform a point in screen coordinates to world coordinates."""
        screen_w, screen_h = self.screen.get_size()
        ox, oy = self.camera_origin

        x = (sx - screen_w * 0.5) / self.camera_scale + ox
        y = (screen_h * 0.5 - sy) / self.camera_scale + oy

        return x, y

    def _calculate_centroid(self, polygon: list) -> Tuple[float, float]:
        """Calculate the centroid (center point) of a polygon."""
        if not polygon:
            return 0.0, 0.0
        
        x_coords = [p[0] for p in polygon]
        y_coords = [p[1] for p in polygon]
        
        return sum(x_coords) / len(x_coords), sum(y_coords) / len(y_coords)

    def _parse_rgb_color(self, value) -> Optional[Tuple[int, int, int]]:
        """Parse a color in the form '(r, g, b)' into an RGB tuple."""
        if not isinstance(value, str):
            return None

        s = value.strip()
        if len(s) < 5 or not s.startswith("(") or not s.endswith(")"):
            return None

        parts = [p.strip() for p in s[1:-1].split(",")]
        if len(parts) != 3:
            return None

        try:
            r, g, b = (int(parts[0]), int(parts[1]), int(parts[2]))
        except ValueError:
            return None

        return (
            max(0, min(255, r)),
            max(0, min(255, g)),
            max(0, min(255, b)),
        )

    def _get_province_color(self, province: dict) -> Tuple[int, int, int]:
        """Resolve province draw color from owner/controller nation color data."""
        manager = getattr(self.game, "nation_manager", None)
        if manager is None:
            return (200, 200, 200)

        for tag_key in ("controler", "owner"):
            nation_tag = province.get(tag_key)
            if not nation_tag:
                continue

            nation = manager.get_nation(nation_tag)
            if nation is None:
                continue

            rgb = self._parse_rgb_color(nation.extra.get("color"))
            if rgb is not None:
                return rgb

        return (200, 200, 200)

    def _get_province_center(self, province: dict) -> Tuple[float, float]:
        """Get the center point of a province by averaging all polygon centroids."""
        center = self.game.map.get_province_center(province)
        if center is not None:
            return center

        # Legacy in-graphics center calculation kept for reference.
        # if not province["polygons"]:
        #     return 0.0, 0.0
        #
        # centroids = [self._calculate_centroid(poly) for poly in province["polygons"]]
        # avg_x = sum(c[0] for c in centroids) / len(centroids)
        # avg_y = sum(c[1] for c in centroids) / len(centroids)
        #
        # return avg_x, avg_y

        return 0.0, 0.0

    def draw_nearby_connections(self, color: Tuple[int, int, int] = (255, 0, 0), width: int = 2) -> None:
        """Draw lines connecting nearby provinces."""
        #print(">>> DRAW_NEARBY_CONNECTIONS CALLED")
        lines_drawn = 0
        for province in self.game.map.get_all_provinces():
            if not province.get("nearby_provinces"):
                continue
            
            center = self._get_province_center(province)
            center_screen = self.world_to_screen(center[0], center[1])
            
            for nearby_id in province["nearby_provinces"]:
                nearby_province = self.game.map.get_province_by_id(nearby_id)
                if nearby_province:
                    nearby_center = self._get_province_center(nearby_province)
                    nearby_center_screen = self.world_to_screen(nearby_center[0], nearby_center[1])
                    
                    # Draw line between the two centers
                    pygame.draw.line(self.screen, color, center_screen, nearby_center_screen, width)
                    lines_drawn += 1
        
        if lines_drawn == 0:
            print("WARNING: No nearby province lines drawn - check if nearby_provinces data is loaded")

    def draw_rails(self, color: Tuple[int, int, int] = (214, 204, 180), width: int = 2) -> None:
        """Draw rail lines by connecting the centers of provinces in each rail path."""
        rails = getattr(self.game.map, "get_all_rails", lambda: [])()
        if not rails:
            return

        underlay = (52, 44, 36)
        cap_radius = max(2, width // 2)

        for rail in rails:
            points = rail.get("points", [])
            if len(points) < 2:
                continue

            for idx in range(len(points) - 1):
                start_province = self.game.map.get_province_by_id(points[idx])
                end_province = self.game.map.get_province_by_id(points[idx + 1])
                if not start_province or not end_province:
                    continue

                start_center = self._get_province_center(start_province)
                end_center = self._get_province_center(end_province)
                start_screen = self.world_to_screen(start_center[0], start_center[1])
                end_screen = self.world_to_screen(end_center[0], end_center[1])
                # Outline + light core keeps rails visible on mixed map colors.
                pygame.draw.line(self.screen, underlay, start_screen, end_screen, width + 2)
                pygame.draw.line(self.screen, color, start_screen, end_screen, width)
                pygame.draw.circle(self.screen, underlay, start_screen, cap_radius + 1)
                pygame.draw.circle(self.screen, color, start_screen, cap_radius)
                pygame.draw.circle(self.screen, underlay, end_screen, cap_radius + 1)
                pygame.draw.circle(self.screen, color, end_screen, cap_radius)

    def _get_unit_color(self, unit) -> Tuple[int, int, int]:
        """Get the color of a unit based on its nation."""
        manager = getattr(self.game, "nation_manager", None)
        if manager is None:
            return (100, 100, 100)
        
        nation = manager.get_nation(unit.nation)
        if nation is None:
            return (100, 100, 100)
        
        rgb = self._parse_rgb_color(nation.extra.get("color"))
        if rgb is not None:
            return rgb
        
        return (100, 100, 100)

    def _get_train_color(self, train) -> Tuple[int, int, int]:
        """Get train color based on nation color."""
        manager = getattr(self.game, "nation_manager", None)
        if manager is None:
            return (170, 170, 170)

        nation = manager.get_nation(getattr(train, "nation", None))
        if nation is None:
            return (170, 170, 170)

        rgb = self._parse_rgb_color(nation.extra.get("color"))
        return rgb if rgb is not None else (170, 170, 170)

    def _draw_single_train(self, train, cx: int, cy: int, size: int) -> None:
        """Draw one train marker and register click rect."""
        rect = pygame.Rect(cx - size // 2, cy - size // 2, size, size)
        train_id = str(getattr(train, "id", ""))
        self._train_screen_rects[train_id] = rect
        self._train_draw_order.append(train_id)

        # Small dark rail badge with a nation-coloured stripe.
        rect.width = int(size * 1.3)
        rect.center = (cx, cy)
        self._train_screen_rects[train_id] = rect
        selected = str(getattr(self.game, "train_selected", "")) == train_id
        pygame.draw.rect(self.screen, (38, 36, 34), rect)
        stripe = pygame.Rect(rect.left, rect.top, max(3, rect.width // 5), rect.height)
        pygame.draw.rect(self.screen, theme.counter_body_color(self._get_train_color(train)), stripe)
        pygame.draw.rect(self.screen, theme.SELECT_GOLD if selected else theme.COUNTER_INK, rect, 2 if selected else 1)
        # Wheels and cab: a tiny locomotive glyph.
        body = pygame.Rect(stripe.right + 2, rect.top + rect.height // 4, rect.right - stripe.right - 5, rect.height // 3)
        pygame.draw.rect(self.screen, (214, 204, 180), body)
        cab = pygame.Rect(body.right - body.width // 3, body.top - body.height // 2, body.width // 3, body.height // 2)
        pygame.draw.rect(self.screen, (214, 204, 180), cab)
        wheel_r = max(1, rect.height // 9)
        for wx in (body.left + wheel_r + 1, body.centerx, body.right - wheel_r - 1):
            pygame.draw.circle(self.screen, (214, 204, 180), (wx, body.bottom + wheel_r + 1), wheel_r)

    def draw_trains(self) -> None:
        """Draw trains on map with unit-like markers."""
        trains = getattr(self.game, "trains", {})
        if not trains:
            self._train_screen_rects = {}
            self._train_draw_order = []
            return

        self._train_screen_rects = {}
        self._train_draw_order = []

        marker_size = max(12, int(self._get_unit_draw_size() * 0.52))
        stacked: Dict[int, int] = {}  # trains already drawn per province
        occupied = self._provinces_with_units()
        for train in trains.values():
            province = self.game.map.get_province_by_id(getattr(train, "location", None))
            if province is None:
                continue

            # Keep same visibility logic spirit as units under fog.
            if self.fog_of_war and not self._province_is_visible_under_fog(province):
                if not self._is_player_side_nation(getattr(train, "nation", None)):
                    continue

            center = self._get_province_center(province)
            cx, cy = self.world_to_screen(center[0], center[1])
            # On the rail at the province centre; if units are there too, sit to the
            # left of their counters so both can be seen and clicked.
            stack_index = stacked.get(province.get("id"), 0)
            stacked[province.get("id")] = stack_index + 1
            if province.get("id") in occupied:
                counter_w, _ = self._counter_size(self._get_unit_draw_size())
                cx -= counter_w // 2 + int(marker_size * 0.65) + 6
            cy += stack_index * (marker_size + 3)
            self._draw_single_train(train, cx, cy, marker_size)

    def get_train_at_point(self, wx: float, wy: float):
        """Return top-most clicked train from cached train rects."""
        sx, sy = self.world_to_screen(wx, wy)
        for train_id in reversed(self._train_draw_order):
            rect = self._train_screen_rects.get(train_id)
            if rect is None or not rect.collidepoint(sx, sy):
                continue
            return getattr(self.game, "trains", {}).get(str(train_id))
        return None
    
    # --- Ships ---------------------------------------------------------------------------

    SHIP_ROUTE = (110, 170, 226)
    SHIP_ROUTE_SELECTED = (160, 206, 246)

    def _navy(self):
        sim = getattr(self.game, "simulation", None)
        return getattr(sim, "navy", None) if sim is not None else None

    def _ship_anchor(self, province_id):
        """Where a province's ships are drawn: on the water at its centre; in a port, just off
        the coast (toward the nearest water province) so the army's counters stay clear."""
        navy = self._navy()
        province = self.game.map.get_province_by_id(province_id)
        if province is None or navy is None:
            return None
        cx, cy = self._get_province_center(province)
        if not navy.is_water(province_id):
            waters = [n for n in province.get("nearby_provinces", []) if navy.is_water(n)]
            if waters:
                wx, wy = self._get_province_center(self.game.map.get_province_by_id(min(waters)))
                cx, cy = cx + (wx - cx) * 0.45, cy + (wy - cy) * 0.45
        return self.world_to_screen(cx, cy)

    def _player_roots(self):
        root = self._get_root_nation_tag(self._get_player_nation_tag())
        return {root} if root else set()

    def _naval_sight(self):
        """(provinces our ships light, land units they watch, provinces where our ships are,
        their task forces we have spotted),
        worked out once a frame."""
        navy = self._navy()
        key = (getattr(getattr(self.game, "simulation", None), "tick_count", 0), id(navy))
        cache = getattr(self, "_naval_sight_cache", None)
        if cache is not None and cache[0] == key:
            return cache[1]
        if navy is None:
            sight = (set(), set(), set(), set())
        else:
            roots = self._player_roots()
            ours = {s.location for s in navy.ships.values() if self._get_root_nation_tag(s.nation) in roots}
            sight = (navy.lit_by(roots), navy.units_seen_by(roots), ours, navy.tfs_seen_by(roots))
        self._naval_sight_cache = (key, sight)
        return sight

    def _ship_visible(self, ship) -> bool:
        """Ours always. At sea, theirs only when one of our ships is in the same province; in a
        port, when we can see the port."""
        if self._is_player_side_nation(getattr(ship, "nation", None)) or not self.fog_of_war:
            return True
        navy = self._navy()
        if navy is not None and navy.is_water(ship.location):
            tf = navy.tf_of(ship)
            return tf is not None and tf.id in self._naval_sight()[3]
        province = self.game.map.get_province_by_id(ship.location)
        return province is not None and self._province_is_visible_under_fog(province)

    def _tf_visible(self, tf) -> bool:
        """Ours always; theirs at sea once one of our task forces has spotted it (navy.spot_ships),
        in port when we can see the port."""
        navy = self._navy()
        if navy is None or not navy.tf_ships(tf):
            return False
        if self._is_player_side_nation(tf.nation) or not self.fog_of_war:
            return True
        if navy.is_water(tf.location):
            return tf.id in self._naval_sight()[3]
        return self._ship_visible(navy.tf_ships(tf)[0])

    def draw_ships(self) -> None:
        """Ports with ships in them: an anchor with how many lie there (click: the port window).
        Task forces at sea: a hull in the nation's colour with how many ships it has."""
        self._ship_screen_rects = {}
        self._port_screen_rects = {}
        navy = self._navy()
        if navy is None:
            return
        size = max(14, int(self._get_unit_draw_size() * 0.6))
        font = self._label_font(max(12, size // 2))
        for port in navy.ports_with_ships():
            ships = [s for s in navy.docked_at(port) if self._ship_visible(s)]
            if ships:
                anchor = self._ship_anchor(port)
                if anchor is not None:
                    self._draw_port_marker(port, ships, anchor, size, font)
        selected = str(getattr(self.game, "tf_selected", "") or "")
        groups: Dict[int, list] = {}
        for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
            if navy.is_water(tf.location) and self._tf_visible(tf):
                groups.setdefault(tf.location, []).append(tf)
        for province_id, fleets in groups.items():
            anchor = self._ship_anchor(province_id)
            if anchor is None:
                continue
            for index, tf in enumerate(sorted(fleets, key=lambda t: (t.nation, t.number))):
                cx, cy = anchor[0], anchor[1] + index * (size + 4)
                self._draw_tf_marker(navy, tf, cx, cy, size, selected, font)
        self._draw_sea_battles(navy, size)

    def _draw_sea_battles(self, navy, size) -> None:
        """A red badge with crossed guns over the water where a sea battle we can see is fought."""
        self._sea_battle_rects = {}
        window = getattr(self, "naval_battle_window", None)
        for battle in navy.active_battles():
            seen = navy.player_side(battle) is not None or any(
                tf_id in navy.task_forces and self._tf_visible(navy.task_forces[tf_id])
                for side in ("a", "b") for tf_id in battle.tfs[side])
            anchor = self._ship_anchor(battle.location) if seen else None
            if anchor is None:
                continue
            r = max(8, size // 2 + 2)
            cx, cy = anchor[0] + int(size * 1.4), anchor[1] - int(size * 0.9)
            rect = pygame.Rect(cx - r, cy - r, 2 * r, 2 * r)
            self._sea_battle_rects[battle.id] = rect
            pygame.draw.circle(self.screen, (24, 26, 22), (cx + 2, cy + 2), r)
            pygame.draw.circle(self.screen, (176, 52, 40), (cx, cy), r)
            ink, k = (246, 236, 214), int(r * 0.55)
            pygame.draw.line(self.screen, ink, (cx - k, cy - k), (cx + k, cy + k), max(2, r // 4))
            pygame.draw.line(self.screen, ink, (cx - k, cy + k), (cx + k, cy - k), max(2, r // 4))
            chosen = window is not None and window.open and window.battle_id == battle.id
            pygame.draw.circle(self.screen, theme.SELECT_GOLD if chosen else theme.COUNTER_INK, (cx, cy), r, 2)

    def get_sea_battle_at_point(self, wx: float, wy: float):
        """The id of the sea battle whose badge is under the point, or None."""
        sx, sy = self.world_to_screen(wx, wy)
        for battle_id, rect in getattr(self, "_sea_battle_rects", {}).items():
            if rect.collidepoint(sx, sy):
                return battle_id
        return None

    def _draw_port_marker(self, port, ships, anchor, size, font) -> None:
        """An anchor on a dark tile, striped in the colour of who holds the port."""
        navy = self._navy()
        h = size
        w = int(size * 1.5)
        rect = pygame.Rect(anchor[0] - w // 2, anchor[1] - h // 2, w, h)
        self._port_screen_rects[port] = rect
        owner = navy.port_owner(port)
        color = theme.counter_body_color(self._get_unit_color(SimpleNamespace(nation=owner)))
        shadow = pygame.Surface(rect.size, pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 80))
        self.screen.blit(shadow, rect.move(2, 2))
        pygame.draw.rect(self.screen, (28, 36, 48), rect)
        stripe = pygame.Rect(rect.left, rect.top, max(3, w // 6), h)
        pygame.draw.rect(self.screen, color, stripe)
        ink = (214, 204, 180)
        cx = (stripe.right + rect.right) // 2
        top, bottom = rect.top + max(3, h // 6), rect.bottom - max(3, h // 6)
        line = max(1, h // 10)
        pygame.draw.circle(self.screen, ink, (cx, top + line), max(2, h // 9), line)
        pygame.draw.line(self.screen, ink, (cx, top + 2 * line), (cx, bottom), line + 1)
        arm = max(3, int(h * 0.32))
        pygame.draw.line(self.screen, ink, (cx - arm // 2, top + h // 4), (cx + arm // 2, top + h // 4), line)
        pygame.draw.arc(self.screen, ink, pygame.Rect(cx - arm, bottom - arm, 2 * arm, arm + 1), math.pi, 2 * math.pi, line + 1)
        badge = font.render(str(len(ships)), True, (246, 240, 222))
        box = badge.get_rect(topright=(rect.right + 2, rect.top - 6)).inflate(6, 2)
        foreign = any(not self._is_player_side_nation(s.nation) for s in ships)
        pygame.draw.rect(self.screen, (24, 26, 22), box)
        pygame.draw.rect(self.screen, (226, 96, 72) if foreign else theme.COUNTER_INK, box, 1)
        self.screen.blit(badge, badge.get_rect(center=box.center))
        port_window = getattr(self, "port_window", None)
        chosen = port_window is not None and port_window.open and port_window.port == port
        pygame.draw.rect(self.screen, theme.SELECT_GOLD if chosen else theme.COUNTER_INK, rect, 2 if chosen else 1)

    def _draw_tf_marker(self, navy, tf, cx, cy, size, selected, font) -> None:
        w, h = int(size * 1.9), size
        rect = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
        self._ship_screen_rects[tf.id] = rect
        color = theme.counter_body_color(self._get_unit_color(tf))
        chosen = tf.id == selected
        shadow = pygame.Surface(rect.size, pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 80))
        self.screen.blit(shadow, rect.move(2, 2))
        pygame.draw.rect(self.screen, (28, 36, 48), rect)
        stripe = pygame.Rect(rect.left, rect.top, max(3, w // 6), h)
        pygame.draw.rect(self.screen, color, stripe)
        # A hull with a funnel: the naval counter.
        hull_top = rect.top + int(h * 0.55)
        left, right = stripe.right + 3, rect.right - 4
        hull = [(left, hull_top), (right, hull_top), (right - int(h * 0.35), rect.bottom - 3), (left + 2, rect.bottom - 3)]
        pygame.draw.polygon(self.screen, (214, 204, 180), hull)
        deck = pygame.Rect(left + (right - left) // 3, rect.top + int(h * 0.32), (right - left) // 3, hull_top - rect.top - int(h * 0.32))
        pygame.draw.rect(self.screen, (214, 204, 180), deck)
        funnel = pygame.Rect(deck.centerx - max(1, h // 12), rect.top + 3, max(2, h // 6), deck.top - rect.top - 3)
        pygame.draw.rect(self.screen, (214, 204, 180), funnel)
        count = len(tf.ship_ids)
        if count > 1:
            badge = font.render(str(count), True, (246, 240, 222))
            box = badge.get_rect(topright=(rect.right + 2, rect.top - 6)).inflate(6, 2)
            pygame.draw.rect(self.screen, (24, 26, 22), box)
            pygame.draw.rect(self.screen, theme.COUNTER_INK, box, 1)
            self.screen.blit(badge, badge.get_rect(center=box.center))
        if tf.route:
            pygame.draw.circle(self.screen, self.SHIP_ROUTE, (rect.left + 4, rect.bottom - 4), max(2, h // 8))
        pygame.draw.rect(self.screen, theme.SELECT_GOLD if chosen else theme.COUNTER_INK, rect, 2 if chosen else 1)
        if chosen or self._is_player_side_nation(tf.nation):
            label = font.render(tf.name if not chosen else f"{tf.name}: {tf.mission_label()}", True, (246, 240, 222))
            box = label.get_rect(midtop=(rect.centerx, rect.bottom + 3)).inflate(8, 2)
            pygame.draw.rect(self.screen, (24, 26, 22), box)
            self.screen.blit(label, label.get_rect(center=box.center))

    def draw_ship_routes(self) -> None:
        """Our task forces under way: a blue line through the water provinces to the destination."""
        navy = self._navy()
        if navy is None:
            return
        selected = str(getattr(self.game, "tf_selected", "") or "")
        width = max(2, min(5, self._get_unit_draw_size() // 16))
        font = self._label_font(18)
        for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
            if not tf.route or not self._is_player_side_nation(tf.nation):
                continue
            points = [self._ship_anchor(tf.location)] + [self._ship_anchor(p) for p in tf.route]
            if any(p is None for p in points) or len(points) < 2:
                continue
            color = self.SHIP_ROUTE_SELECTED if tf.id == selected else self.SHIP_ROUTE
            pygame.draw.lines(self.screen, self.ROUTE_OUTLINE, False, points, width + 3)
            pygame.draw.lines(self.screen, color, False, points, width)
            self._draw_arrowhead(points[-2], points[-1], color, width)
            if tf.id == selected:
                info = navy.route_info(tf)
                if info is not None:
                    text = (f"raising steam, arrives in {info[1]} h" if tf.status == 2 else f"arrives in {info[1]} h")
                    label = font.render(text, True, (246, 240, 222))
                    box = label.get_rect(midbottom=(points[-1][0], points[-1][1] - 10)).inflate(8, 4)
                    pygame.draw.rect(self.screen, (24, 26, 22), box)
                    pygame.draw.rect(self.screen, color, box, 1)
                    self.screen.blit(label, label.get_rect(center=box.center))

    def get_ship_at_point(self, wx: float, wy: float, after=None):
        """The task force under the point (at sea), or None. Clicking again (after = the
        selected one) picks the next one there."""
        navy = self._navy()
        if navy is None:
            return None
        sx, sy = self.world_to_screen(wx, wy)
        hits = [tid for tid, rect in getattr(self, "_ship_screen_rects", {}).items()
                if rect.collidepoint(sx, sy) and tid in navy.task_forces]
        if not hits:
            return None
        hits.sort(key=lambda tid: (navy.task_forces[tid].nation, navy.task_forces[tid].number))
        if after in hits:
            return navy.task_forces.get(hits[(hits.index(after) + 1) % len(hits)])
        return navy.task_forces.get(hits[0])

    def get_port_at_point(self, wx: float, wy: float):
        """The port whose anchor marker is under the point, or None."""
        sx, sy = self.world_to_screen(wx, wy)
        for port, rect in getattr(self, "_port_screen_rects", {}).items():
            if rect.collidepoint(sx, sy):
                return port
        return None

    def _draw_tf_panel(self, tf, panel_x, panel_y, content_w, blit_fitted_text) -> None:
        """The side panel for the selected task force: its mission, who leads it, its ships."""
        navy = self._navy()
        line_h = self.ui_font.get_linesize()
        preview = pygame.Rect(panel_x, panel_y, content_w, max(60, line_h * 3))
        pygame.draw.rect(self.screen, (28, 36, 48), preview, border_radius=6)
        pygame.draw.rect(self.screen, theme.counter_body_color(self._get_unit_color(tf)),
                         pygame.Rect(preview.left, preview.top, 10, preview.height), border_radius=6)
        title = self._label_font(max(20, line_h + 4)).render(tf.name, True, (236, 228, 206))
        self.screen.blit(title, (preview.left + 18, preview.top + 6))
        self.screen.blit(self.ui_font.render(tf.mission_label(), True, (190, 196, 204)),
                         (preview.left + 18, preview.top + 8 + title.get_height()))
        y = preview.bottom + 8
        place = navy.province_name(tf.location)
        lines = [
            f"Nation: {tf.nation}",
            f"{'In port at' if not navy.is_water(tf.location) else 'At sea off'} {place}",
            f"Status: {tf.label()}",
            ("Commander: ", navy.commander_id(tf), navy.person_name(navy.commander_id(tf))),
            f"Speed {navy.tf_speed(tf):.0f} kn   Draft {navy.tf_draft(tf):g} m",
        ]
        if not navy.is_water(tf.location):
            standing = navy.port_standing(tf.nation, tf.location)
            if standing in ("foreign", "neutral"):
                lines.append(f"{naval.STANDING_LABELS[standing]}: {max(0, naval.PORT_VISIT_HOURS - tf.port_hours)} h left")
        if self._is_player_side_nation(tf.nation):
            lines.append(f"Watching {len(tf.units_spoted)} units ashore, {len(tf.tfs_spoted)} task forces in sight")
            lines.append(f"Eyes {navy.tf_spotting(tf)} (sea here costs {navy.size_penalty(tf.location)})")
            reach, idle = navy.range_hours(tf), navy.idle_hours(tf)
            lines.append("Coal: sails" if reach is None else
                         f"Coal for {reach:.0f} h at {navy.tf_speed(tf):.0f} kn, {idle:.0f} h idle"
                         + ("  (OUT OF COAL)" if tf.out_of_fuel else ""))
        battle = navy.battle_of(tf)
        if battle is not None:
            side = battle.side_of_root(navy._root(tf.nation))
            lines.append(f"IN BATTLE ({battle.hours} h): {naval_combat.INTENT_LABELS[battle.intent[side]].lower()}"
                         if side else "IN BATTLE")
            lines.append("Click the red badge or press B for the battle")
        elif tf.mission == "surface" and self._is_player_side_nation(tf.nation):
            hunted = navy.task_forces.get(tf.hunt_target or "")
            if tf.prize:
                lines.append("A prize, bound for our port")
            elif tf.returning:
                lines.append("Returning to port")
            elif tf.manual:
                lines.append("Sailing where you sent it; hunts again once there")
            elif hunted is not None:
                lines.append(f"Hunting {hunted.name} ({hunted.nation})")
            elif navy.patrol_knots(tf):
                lines.append(f"Patrolling at {navy.patrol_knots(tf):.0f} kn: seeks the enemy it sights")
            else:
                lines.append("Will sail to intercept any enemy we sight (at war)")
        if tf.mission == "cargo" and self._is_player_side_nation(tf.nation):
            supply_t, ammo_t, cap_t = navy.cargo_tons(tf)
            lines.append(f"Cargo: {supply_t:.0f} t supply, {ammo_t:.0f} t ammo of {cap_t} t")
            manager = getattr(self.game.simulation, "_get_logistics_manager", lambda t: None)(
                self.game.simulation._get_root_nation_tag(tf.nation))
            order = manager.ship_order_of(tf.id) if manager is not None and hasattr(manager, "ship_order_of") else None
            if order is not None:
                lines.append(f"Order: {navy.province_name(order['source_province_id'])} > "
                             f"{navy.province_name(order['destination_province_id'])} ({order['phase'].replace('_', ' ')})")
            elif tf.cargo_mode:
                lines.append(f"{naval.CARGO_MODES[tf.cargo_mode]} at {navy.handling_tons(tf)} t an hour")
            else:
                lines.append("Automatic: the planner's to use" if tf.automatic else "Under your orders (port window)")
        if tf.mission == "bombard" and self._is_player_side_nation(tf.nation):
            shells = [s.shells_share() for s in navy.tf_ships(tf) if s.batteries]
            share = f"{min(shells) * 100:.0f}%" if shells else "none"
            if tf.bombard_target is not None:
                stance = naval.BOMBARD_STANCES.get(tf.bombard_stance, tf.bombard_stance)
                lines.append(f"Shelling {navy.province_name(tf.bombard_target)}: {stance.lower()} at "
                             f"{navy.bombard_yards(tf):,} yd")
                guns = navy.shore_guns(tf, tf.bombard_target)
                if guns:
                    lines.append("Shore guns: " + ", ".join(f"{n}x{c:g} in. ({r:,} yd)" for c, n, r in guns))
            elif navy.player_commands(tf):
                lines.append("Right click an enemy shore to shell it (with Shift: close in)")
            lines.append(f"Shells: {share} (lowest ship); longest range {navy.longest_range(tf):,} yd")
        info = navy.route_info(tf)
        if info is not None:
            lines.append(f"Bound for {navy.province_name(info[0][-1])}: {info[1]} h")
        elif navy.player_commands(tf):
            lines.append("Right click water or a port to sail; its own water to stop and idle.")
        lines.append("")
        lines.append("Ships:")
        for ship in navy.tf_ships(tf):
            lines.append(f"  {naval.KIND_SHORT.get(ship.kind, '')} {ship.name}  hull {ship.hull:g}  {ship.armament_text()}")
            lines.append(f"     crew {ship.current_crew}/{ship.crew}  coal {ship.fuel:.0f}/{ship.fuelCapacity}  "
                         f"food {ship.supply}")
        for line in lines:
            if isinstance(line, tuple):  # (label, person id, name): the name links to the People window
                self._draw_person_link(line[0], line[1], line[2], panel_x, y, content_w)
            else:
                blit_fitted_text(line, y)
            y += line_h

    # --- Names that open the People window ----------------------------------

    PERSON_LINK_COLOR = (236, 200, 96)

    def _draw_person_link(self, label: str, person_id, name: str, x: int, y: int, max_w: int) -> None:
        """Draw "label name"; the name is gold, underlined under the mouse, and opens the People window."""
        font = self.ui_font
        label_surface = font.render(label, True, theme.PANEL_TEXT)
        self.screen.blit(label_surface, (x, y))
        name_x = x + label_surface.get_width()
        if not person_id:
            self.screen.blit(font.render(self._fit_text_with_font(font, name, max_w - (name_x - x)), True,
                                         theme.PANEL_TEXT), (name_x, y))
            return
        name_surface = font.render(self._fit_text_with_font(font, name, max_w - (name_x - x)), True,
                                   self.PERSON_LINK_COLOR)
        rect = name_surface.get_rect(topleft=(name_x, y))
        self.screen.blit(name_surface, rect)
        if rect.collidepoint(pygame.mouse.get_pos()):
            pygame.draw.line(self.screen, self.PERSON_LINK_COLOR, (rect.left, rect.bottom - 1), (rect.right, rect.bottom - 1))
        self._person_links.append((rect, person_id))

    def handle_person_link_click(self, sx: int, sy: int) -> bool:
        """A click on a linked name opens the People window on that person."""
        for rect, person_id in self._person_links:
            if rect.collidepoint(sx, sy):
                self.people_window.show_person(person_id)
                return True
        return False

    def _get_unit_screen_position(self, unit):
        """Get the screen position of a unit based on its location (province ID)."""
        province = self.game.map.get_province_by_id(unit.location)
        if province is None:
            return None
        
        center = self._get_province_center(province)
        screen_pos = self.world_to_screen(center[0], center[1])
        return screen_pos

    def _get_unit_draw_size(self) -> int:
        """Scale unit marker with zoom; keep small size only when very zoomed out."""
        # At very low zoom, keep marker compact. Otherwise ramp quickly to larger sizes.
        if self.camera_scale <= 0.35:
            return 24

        zoom_factor = min(1.0, self.camera_scale / 4.0)
        return int(24 + (44 * zoom_factor))

    def _get_unit_type_key(self, unit) -> str:
        type_aliases = {
            1: "infantry",
            2: "cav",
            3: "arty",
            4: "logi",
            5: "hq",
            6: "militia",
            7: "engineer",
            8: "mountaineer",
        }

        raw_type = getattr(unit, "type", None)
        if raw_type is not None:
            try:
                type_id = int(raw_type)
                if type_id in type_aliases:
                    return type_aliases[type_id]
            except (TypeError, ValueError):
                type_str = str(raw_type).strip().lower()
                if type_str:
                    return type_str.replace("-", "_").replace(" ", "_")

        raw_name = str(getattr(unit, "name", "")).strip().lower()
        if raw_name:
            return raw_name.replace("-", "_").replace(" ", "_")

        return "unit"

    def _get_unit_icon(self, unit, size: int) -> Optional[pygame.Surface]:
        unit_key = self._get_unit_type_key(unit)
        cache_key = f"{unit_key}:{size}"
        if cache_key in self._unit_icon_cache:
            return self._unit_icon_cache[cache_key]

        base_key = unit_key.split("_")[0]
        candidates = [
            f"ui/{unit_key}.png",
            f"ui/{unit_key}.jpg",
            f"ui/{base_key}.png",
            f"ui/{base_key}.jpg",
            "ui/unit.png",
            "ui/default_unit.png",
        ]

        for image_path in candidates:
            image = self.load_image(image_path)
            if image is not None:
                src_w, src_h = image.get_size()
                if src_w <= 0 or src_h <= 0:
                    continue

                ratio = min(size / src_w, size / src_h)
                target_w = max(1, int(src_w * ratio))
                target_h = max(1, int(src_h * ratio))
                scaled = pygame.transform.smoothscale(image, (target_w, target_h))
                self._unit_icon_cache[cache_key] = scaled
                return scaled

        self._unit_icon_cache[cache_key] = None
        return None

    def _get_unit_flag(self, unit, max_width: int, max_height: int) -> Optional[pygame.Surface]:
        """Return scaled nation flag image for a unit, if available."""
        nation_tag = str(getattr(unit, "nation", "")).strip().upper()
        if not nation_tag:
            return None

        root_tag = self._get_root_nation_tag(nation_tag)
        candidate_tags = [nation_tag]
        if root_tag:
            candidate_tags.append(str(root_tag).strip().upper())

        for tag in candidate_tags:
            cache_key = f"{tag}:{max_width}x{max_height}"
            if cache_key in self._unit_flag_cache:
                return self._unit_flag_cache[cache_key]

            for image_path in (f"flags/{tag}.png", f"flags/{tag}.jpg"):
                image = self.load_image(image_path)
                if image is None:
                    continue

                try:
                    scaled = self._get_scaled_surface_to_fit(image, max_width, max_height)
                except Exception:
                    scaled = None
                self._unit_flag_cache[cache_key] = scaled
                return scaled

            self._unit_flag_cache[cache_key] = None

        return None

    def _get_scaled_surface_to_fit(
        self,
        surface: pygame.Surface,
        max_width: int,
        max_height: int,
    ) -> Optional[pygame.Surface]:
        """Scale a surface to fit inside bounds while preserving aspect ratio."""
        src_w, src_h = surface.get_size()
        if src_w <= 0 or src_h <= 0 or max_width <= 0 or max_height <= 0:
            return None

        ratio = min(max_width / src_w, max_height / src_h)
        target_w = max(1, int(src_w * ratio))
        target_h = max(1, int(src_h * ratio))

        # Some image formats (palette/indexed) are not compatible with smoothscale.
        # Convert first and fallback to regular scale if smoothscale still fails.
        try:
            return pygame.transform.smoothscale(surface, (target_w, target_h))
        except Exception:
            try:
                converted = surface.convert_alpha()
                return pygame.transform.smoothscale(converted, (target_w, target_h))
            except Exception:
                try:
                    converted = surface.convert()
                    return pygame.transform.scale(converted, (target_w, target_h))
                except Exception:
                    try:
                        return pygame.transform.scale(surface, (target_w, target_h))
                    except Exception:
                        return None

    def _get_unit_stat_line(self, unit) -> str:
        """Return compact attack/defense string shown inside large unit boxes."""
        attack = getattr(unit, "attack", None)
        defense = getattr(unit, "defense", None)
        if attack is None or defense is None:
            return ""
        return f"{attack}|{defense}"

    def _get_unit_status_text(self, unit) -> str:
        """Return human-readable unit status for marker overlay text."""
        status_fn = getattr(unit, "return_status", None)
        if callable(status_fn):
            return str(status_fn())

        return str(getattr(unit, "status", ""))

    @staticmethod
    def _get_status_label(status_code: int) -> str:
        labels = {
            0: "Reserve",
            1: "Deployed",
            2: "Quartered",
            3: "Moving",
            4: "Resting",
            5: "Defending",
            6: "Improving Defenses",
            7: "Securing Province",
            8: "Disorganized",
            9: "Guerrilla/Recon",
            10: "Attacking",
            11: "Mobilizing",
            12: "Strategic Redeployment",
            13: "Forming Up",
            17: "Bombarding",
            18: "At sea",
        }
        return labels.get(status_code, f"Status {status_code}")

    @staticmethod
    def _get_train_status_label(status_code: int) -> str:
        labels = {
            0: "Idle",
            1: "Moving",
            2: "Stopped",
            3: "Loading",
            4: "Unloading",
            5: "Maintenance",
            6: "Damaged",
            7: "Disabled",
            8: "Loading/Unloading Troops",
        }
        return labels.get(status_code, f"Status {status_code}")

    def _get_unit_status_options(self, unit) -> list[tuple[int, str, bool]]:
        """Return available unit status options as (code, label, is_current)."""
        possible_status_fn = getattr(unit, "possible_status", None)
        if not callable(possible_status_fn):
            return []

        current_status = getattr(unit, "status", None)
        seen_statuses = set()
        options: list[tuple[int, str, bool]] = []
        for status_code in possible_status_fn():
            if status_code in seen_statuses:
                continue
            seen_statuses.add(status_code)
            options.append((status_code, self._get_status_label(status_code), status_code == current_status))

        return options

    def _get_train_status_options(self, train) -> list[tuple[int, str, bool]]:
        """Return available train status options as (code, label, is_current)."""
        possible_status_fn = getattr(train, "return_possible_status", None)
        if not callable(possible_status_fn):
            return []

        current_status = getattr(train, "status", None)
        seen_statuses = set()
        options: list[tuple[int, str, bool]] = []
        for status_code in possible_status_fn():
            if status_code in seen_statuses:
                continue
            seen_statuses.add(status_code)
            options.append((status_code, self._get_train_status_label(status_code), status_code == current_status))

        return options

    def can_edit_train_status(self, train) -> bool:
        """Return True when status controls should be shown for a train."""
        return train is not None and self._is_player_side_nation(getattr(train, "nation", None))

    def _draw_train_status_panel(self, train, panel_x: int, start_y: int, content_w: int) -> int:
        """Draw combo box dropdown for train status selection."""
        self._unit_status_dropdown_rects = []
        self._unit_status_combobox_rect = None

        options = self._get_train_status_options(train)
        if not options:
            return start_y

        base = self.ui_font.size("A")[1]
        title_font = pygame.font.Font(None, max(18, base + 6))
        item_font = pygame.font.Font(None, max(14, base + 2))
        heading = title_font.render("Train Status", True, (240, 240, 240))
        self.screen.blit(heading, (panel_x, start_y))

        combobox_top = start_y + max(22, base + 8)
        combobox_height = max(26, base + 14)
        combobox_rect = pygame.Rect(panel_x, combobox_top, content_w, combobox_height)
        self._unit_status_combobox_rect = combobox_rect

        current_status = getattr(train, "status", None)
        current_label = self._get_train_status_label(current_status)

        pygame.draw.rect(self.screen, (42, 48, 56), combobox_rect, border_radius=4)
        pygame.draw.rect(self.screen, (120, 120, 120), combobox_rect, 1, border_radius=4)

        text = self._fit_text(current_label, content_w - 20)
        text_surface = item_font.render(text, True, (245, 245, 245))
        text_rect = text_surface.get_rect(midleft=(panel_x + 8, combobox_rect.centery))
        self.screen.blit(text_surface, text_rect)

        if self._unit_status_dropdown_open:
            dropdown_top = combobox_top + combobox_height + 2
            item_height = max(22, base + 10)
            for index, (status_code, label, is_current) in enumerate(options):
                item_rect = pygame.Rect(panel_x, dropdown_top + (index * item_height), content_w, item_height)
                fill_color = (70, 110, 150) if is_current else (55, 60, 70)
                pygame.draw.rect(self.screen, fill_color, item_rect)
                pygame.draw.rect(self.screen, (100, 100, 100), item_rect, 1)

                item_text = self._fit_text(label, content_w - 16)
                item_surface = item_font.render(item_text, True, (240, 240, 240))
                item_text_rect = item_surface.get_rect(midleft=(panel_x + 8, item_rect.centery))
                self.screen.blit(item_surface, item_text_rect)

                self._unit_status_dropdown_rects.append((item_rect, status_code))

            return dropdown_top + (len(options) * item_height)

        return combobox_top + combobox_height

    def begin_unit_target_size_input(self, unit) -> None:
        """Focus target-size input and prefill with current value."""
        current_target = int(getattr(unit, "targetsize", getattr(unit, "soldiers", 0)))
        self._unit_target_size_input_text = str(current_target)
        self._unit_target_size_input_active = True

    def end_unit_target_size_input(self) -> None:
        """Unfocus target-size input."""
        self._unit_target_size_input_active = False

    def append_unit_target_size_digit(self, digit: str) -> None:
        """Append one numeric digit to target-size input."""
        if digit.isdigit() and len(self._unit_target_size_input_text) < 9:
            self._unit_target_size_input_text += digit

    def backspace_unit_target_size_input(self) -> None:
        """Remove one character from target-size input."""
        self._unit_target_size_input_text = self._unit_target_size_input_text[:-1]

    def commit_unit_target_size_input(self, unit) -> tuple[bool, str]:
        """Apply typed target-size value with reserve-only downsizing rule."""
        raw = self._unit_target_size_input_text.strip()
        if not raw:
            return False, "Type a target size first."

        try:
            new_target = int(raw)
        except ValueError:
            return False, "Target size must be a number."

        if new_target <= 0:
            return False, "Target size must be greater than 0."

        current_target = int(getattr(unit, "targetsize", getattr(unit, "soldiers", 0)))
        if new_target < current_target and getattr(unit, "status", None) != 0:
            return False, "Can't reduce target size unless unit is in Reserve."

        set_target_fn = getattr(unit, "set_target_size", None)
        if callable(set_target_fn):
            set_target_fn(new_target)
        elif getattr(unit, "home", None) == getattr(unit, "location", None):
            unit.targetsize = new_target

        if int(getattr(unit, "targetsize", current_target)) != new_target:
            return False, "unit can't change it's size because its not at home,"

        self._unit_target_size_input_text = str(new_target)
        self._unit_target_size_input_active = False
        return True, f"Set unit {unit.id} target size to {new_target}"

    def get_unit_by_id(self, unit_id):
        """Return a unit by id from any army."""
        return self._find_unit_by_id(unit_id)

    def can_edit_unit_status(self, unit) -> bool:
        """Return True when status controls should be shown for the unit."""
        return unit is not None and self.player_commands(unit)

    def get_unit_status_option_at_point(self, sx: int, sy: int) -> Optional[int]:
        """Return the status code for a clicked dropdown item, if any."""
        for rect, status_code in self._unit_status_dropdown_rects:
            if rect.collidepoint(sx, sy):
                return status_code
        return None

    def is_unit_status_panel_point(self, sx: int, sy: int) -> bool:
        """Return True when the screen point falls inside the combo box or dropdown."""
        if self._unit_status_combobox_rect and self._unit_status_combobox_rect.collidepoint(sx, sy):
            return True
        return any(rect.collidepoint(sx, sy) for rect, _ in self._unit_status_dropdown_rects)

    def is_unit_target_size_panel_point(self, sx: int, sy: int) -> bool:
        """Return True when the point falls inside target-size input box."""
        return self._unit_target_size_input_rect is not None and self._unit_target_size_input_rect.collidepoint(sx, sy)

    def toggle_unit_status_dropdown(self) -> None:
        """Toggle the unit status dropdown open/closed."""
        self._unit_status_dropdown_open = not self._unit_status_dropdown_open

    def is_unit_target_size_input_active(self) -> bool:
        """Return True when target-size input has focus."""
        return self._unit_target_size_input_active

    def can_create_unit_in_selected_province(self, province: dict, province_obj) -> bool:
        """Return True when the selected province can spawn a new unit."""
        if province is None or province_obj is None:
            return False

        if not self._province_is_player_controlled(province):
            return False

        return getattr(province_obj, "province_recruits", 0) > 0

    def can_toggle_logistic_hub_in_selected_province(self, province: dict, province_obj) -> bool:
        """Return True when player-side ownership/control allows editing hub state."""
        if province is None or province_obj is None:
            return False

        return self._province_is_player_controlled(province)

    def is_province_create_unit_panel_point(self, sx: int, sy: int) -> bool:
        """Return True when a click lands on the province recruit button."""
        return self._province_create_unit_button_rect is not None and self._province_create_unit_button_rect.collidepoint(sx, sy)

    def is_train_automatic_button_point(self, sx: int, sy: int) -> bool:
        """Return True when a click lands on the selected train's Automatic on/off button."""
        return self._train_automatic_button_rect is not None and self._train_automatic_button_rect.collidepoint(sx, sy)

    def is_province_create_logistics_panel_point(self, sx: int, sy: int) -> bool:
        """Return True when a click lands on the province logistics recruit button."""
        return self._province_create_logistics_button_rect is not None and self._province_create_logistics_button_rect.collidepoint(sx, sy)

    def is_province_logistics_hub_checkbox_point(self, sx: int, sy: int) -> bool:
        """Return True when a click lands on the province logistics hub checkbox."""
        return self._province_logistics_hub_checkbox_rect is not None and self._province_logistics_hub_checkbox_rect.collidepoint(sx, sy)

    def is_province_target_suply_minus_point(self, sx: int, sy: int) -> bool:
        """Return True when a click lands on the province target-supply decrement button."""
        return self._province_target_suply_minus_rect is not None and self._province_target_suply_minus_rect.collidepoint(sx, sy)

    def is_province_target_suply_plus_point(self, sx: int, sy: int) -> bool:
        """Return True when a click lands on the province target-supply increment button."""
        return self._province_target_suply_plus_rect is not None and self._province_target_suply_plus_rect.collidepoint(sx, sy)

    def is_province_target_ammo_minus_point(self, sx: int, sy: int) -> bool:
        return self._province_target_ammo_minus_rect is not None and self._province_target_ammo_minus_rect.collidepoint(sx, sy)

    def is_province_target_ammo_plus_point(self, sx: int, sy: int) -> bool:
        return self._province_target_ammo_plus_rect is not None and self._province_target_ammo_plus_rect.collidepoint(sx, sy)

    def _draw_unit_status_panel(self, unit, panel_x: int, start_y: int, content_w: int, screen_h: int) -> int:
        """Draw a combo box dropdown for unit status selection."""
        self._unit_status_dropdown_rects = []
        self._unit_status_combobox_rect = None

        options = self._get_unit_status_options(unit)
        if not options:
            return start_y

        base = self.ui_font.size("A")[1]
        title_font = pygame.font.Font(None, max(18, base + 6))
        item_font = pygame.font.Font(None, max(14, base + 2))
        heading = title_font.render("Status", True, (240, 240, 240))
        self.screen.blit(heading, (panel_x, start_y))

        combobox_top = start_y + max(22, base + 8)
        combobox_height = max(26, base + 14)
        combobox_rect = pygame.Rect(panel_x, combobox_top, content_w, combobox_height)
        self._unit_status_combobox_rect = combobox_rect

        current_status = getattr(unit, "status", None)
        current_label = self._get_status_label(current_status)

        pygame.draw.rect(self.screen, (42, 48, 56), combobox_rect, border_radius=4)
        pygame.draw.rect(self.screen, (120, 120, 120), combobox_rect, 1, border_radius=4)

        text = self._fit_text(current_label, content_w - 20)
        text_surface = item_font.render(text, True, (245, 245, 245))
        text_rect = text_surface.get_rect(midleft=(panel_x + 8, combobox_rect.centery))
        self.screen.blit(text_surface, text_rect)

        if self._unit_status_dropdown_open:
            dropdown_top = combobox_top + combobox_height + 2
            item_height = max(22, base + 10)
            for index, (status_code, label, is_current) in enumerate(options):
                item_rect = pygame.Rect(panel_x, dropdown_top + (index * item_height), content_w, item_height)
                fill_color = (70, 110, 150) if is_current else (55, 60, 70)
                pygame.draw.rect(self.screen, fill_color, item_rect)
                pygame.draw.rect(self.screen, (100, 100, 100), item_rect, 1)

                item_text = self._fit_text(label, content_w - 16)
                item_surface = item_font.render(item_text, True, (240, 240, 240))
                item_text_rect = item_surface.get_rect(midleft=(panel_x + 8, item_rect.centery))
                self.screen.blit(item_surface, item_text_rect)

                self._unit_status_dropdown_rects.append((item_rect, status_code))

            dropdown_bottom = dropdown_top + (len(options) * item_height)
            return dropdown_bottom
        else:
            return combobox_top + combobox_height

    def _draw_unit_target_size_panel(self, unit, panel_x: int, start_y: int, content_w: int) -> int:
        """Draw target-size text input when at home; otherwise show explanation text."""
        self._unit_target_size_input_rect = None

        if getattr(unit, "location", None) != getattr(unit, "home", None):
            self._unit_target_size_input_active = False
            message_font = pygame.font.Font(None, max(14, self.ui_font.size("A")[1] + 1))
            msg = "unit can't change it's size because its not at home,"
            fitted = self._fit_text(msg, content_w)
            if fitted:
                self.screen.blit(message_font.render(fitted, True, (230, 200, 200)), (panel_x, start_y))
            return start_y + (message_font.get_linesize() + 6)

        base = self.ui_font.size("A")[1]
        title_font = pygame.font.Font(None, max(18, base + 6))
        item_font = pygame.font.Font(None, max(14, base + 2))
        heading = title_font.render("Target Size", True, (240, 240, 240))
        self.screen.blit(heading, (panel_x, start_y))

        input_top = start_y + max(22, base + 8)
        input_h = max(26, base + 14)
        input_rect = pygame.Rect(panel_x, input_top, content_w, input_h)
        self._unit_target_size_input_rect = input_rect

        if not self._unit_target_size_input_active:
            self._unit_target_size_input_text = str(int(getattr(unit, "targetsize", getattr(unit, "soldiers", 0))))

        current_target = int(getattr(unit, "targetsize", getattr(unit, "soldiers", 0)))
        fill = (50, 56, 64) if self._unit_target_size_input_active else (42, 48, 56)
        border = (160, 190, 230) if self._unit_target_size_input_active else (120, 120, 120)
        pygame.draw.rect(self.screen, fill, input_rect, border_radius=4)
        pygame.draw.rect(self.screen, border, input_rect, 1, border_radius=4)

        if self._unit_target_size_input_active:
            # Keep empty text visible while editing and show a blinking cursor.
            cursor = "|" if (pygame.time.get_ticks() // 450) % 2 == 0 else ""
            show_text = f"{self._unit_target_size_input_text}{cursor}"
        else:
            show_text = str(current_target)

        text = self._fit_text(show_text, content_w - 20)
        text_surface = item_font.render(text, True, (245, 245, 245))
        text_rect = text_surface.get_rect(midleft=(panel_x + 8, input_rect.centery))
        self.screen.blit(text_surface, text_rect)
        hint = self._fit_text("Type number and press Enter", content_w)
        if hint:
            self.screen.blit(item_font.render(hint, True, (205, 205, 205)), (panel_x, input_rect.bottom + 3))
        return input_rect.bottom + item_font.get_linesize() + 3
    
    @staticmethod
    def _counter_size(unit_size: int) -> Tuple[int, int]:
        """Counter is wider than tall, like a board-wargame counter."""
        return int(unit_size * 1.4), unit_size

    def _draw_single_unit(self, unit, cx: int, cy: int, unit_size: int, draw_icon: bool, show_stats: bool, text_font: "pygame.font.Font") -> None:
        """Render one unit counter centred on (cx, cy) and cache its screen rect.

        Layout: nation-coloured body, military symbol box, flag, soldiers,
        name (when zoomed in) and an organisation bar along the bottom.
        """
        counter_w, counter_h = self._counter_size(unit_size)
        rect = pygame.Rect(cx - counter_w // 2, cy - counter_h // 2, counter_w, counter_h)
        self._unit_screen_rects[unit.id] = rect
        self._unit_draw_order.append(unit.id)

        body = theme.counter_body_color(self._get_unit_color(unit))
        selected_ids = set(getattr(self.game, "unit_multi_selected", []))
        is_selected = getattr(self.game, "unit_selected", 0) == unit.id
        is_multi = unit.id in selected_ids

        # Drop shadow, body with a light top edge, dark outline.
        shadow = pygame.Surface(rect.size, pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 90))
        self.screen.blit(shadow, rect.move(2, 2))
        pygame.draw.rect(self.screen, body, rect)
        pygame.draw.line(self.screen, theme.shade(body, 1.25), rect.topleft, (rect.right - 1, rect.top))
        pygame.draw.line(self.screen, theme.shade(body, 1.25), rect.topleft, (rect.left, rect.bottom - 1))
        pygame.draw.rect(self.screen, theme.COUNTER_INK, rect, 1)

        pad = max(2, counter_h // 12)
        bar_h = max(3, counter_h // 9)
        symbol_font = self._label_font(max(10, int(counter_h * 0.32)))

        # Military symbol box.
        sym_h = max(8, int(counter_h * (0.42 if show_stats else 0.5)))
        sym_w = max(12, int(sym_h * 1.5))
        sym_rect = pygame.Rect(0, 0, sym_w, sym_h)
        sym_rect.midtop = (rect.centerx, rect.top + pad)
        theme.draw_unit_symbol(self.screen, sym_rect, self._get_unit_type_key(unit), symbol_font)

        # Flag in the top-left corner.
        if counter_h >= 30:
            flag = self._get_unit_flag(unit, max(10, counter_w // 5), max(7, counter_h // 6))
            if flag is not None:
                self.screen.blit(flag, flag.get_rect(topleft=(rect.left + pad, rect.top + pad)))

        # Out of supply: red corner flag.
        if getattr(unit, "out_of_supply", False):
            corner = max(6, counter_h // 5)
            pygame.draw.polygon(self.screen, (200, 46, 36), [(rect.right - corner, rect.top), (rect.right - 1, rect.top), (rect.right - 1, rect.top + corner)])

        # In battle: crossed swords in the top-right corner.
        sim = getattr(self.game, "simulation", None)
        if sim is not None and getattr(sim, "combat", None) is not None and sim.combat.in_battle(unit.id):
            size = max(6, counter_h // 4)
            x0, y0 = rect.right - size - pad, rect.top + pad + (max(6, counter_h // 5) if getattr(unit, "out_of_supply", False) else 0)
            for start, end in (((x0, y0), (x0 + size, y0 + size)), ((x0 + size, y0), (x0, y0 + size))):
                pygame.draw.line(self.screen, (24, 22, 20), start, end, 4)
                pygame.draw.line(self.screen, (236, 196, 72), start, end, 2)

        # A naval HQ, guard or brigade the player doesn't command (the navy isn't theirs): a blue NAVY ribbon.
        if sim is not None and getattr(sim, "navy", None) is not None and sim.navy.is_naval_unit(unit) \
                and self._is_player_side_nation(getattr(unit, "nation", None)) \
                and not sim.navy.player_controls_navy(unit.nation):
            self._draw_navy_ribbon(rect, counter_h)
        elif sim is not None and getattr(unit, "nation", None) == getattr(sim, "player_nation", None) \
                and hasattr(sim, "ministry_of_unit") and not sim.player_commands(unit):
            word, color = MINISTRY_RIBBONS.get(sim.ministry_of_unit(unit), ("GOVT", (122, 58, 46)))
            self._draw_navy_ribbon(rect, counter_h, word, color)

        # Organisation bar along the bottom.
        bar_rect = pygame.Rect(rect.left + pad, rect.bottom - pad - bar_h, rect.width - pad * 2, bar_h)
        pygame.draw.rect(self.screen, (24, 22, 20), bar_rect)
        org = max(0, min(100, int(getattr(unit, "organization", 100) or 0)))
        fill_rect = bar_rect.inflate(-2, -2)
        fill_rect.width = max(0, int(fill_rect.width * org / 100))
        if fill_rect.width > 0:
            pygame.draw.rect(self.screen, theme.strength_color(org / 100), fill_rect)

        # Soldiers (and name when zoomed in) between the symbol and the bar.
        text_color = (240, 234, 216)
        if counter_h >= 34:
            y = sym_rect.bottom + 1
            soldiers = self._fit_text_with_font(text_font, f"{getattr(unit, 'soldiers', 0)}", counter_w - 4)
            label = text_font.render(soldiers, True, text_color)
            self.screen.blit(label, label.get_rect(midtop=(rect.centerx, y)))
            y += text_font.get_linesize() - 2
            if show_stats and y + text_font.get_linesize() <= bar_rect.top + 2:
                name = self._fit_text_with_font(text_font, str(getattr(unit, "name", "")), counter_w - 6)
                label = text_font.render(name, True, text_color)
                self.screen.blit(label, label.get_rect(midtop=(rect.centerx, y)))

        if is_selected or is_multi:
            outline = theme.SELECT_GOLD if is_selected else (198, 214, 246)
            pygame.draw.rect(self.screen, outline, rect.inflate(2, 2), 2)

    def _draw_navy_ribbon(self, rect, counter_h, text="NAVY", color=NAVY_RIBBON) -> None:
        """A ribbon across the top-right corner with a word: NAVY (blue) for the navy's units,
        INTERIOR or GOVT for units a ministry the player doesn't hold commands."""
        size = max(18, int(counter_h * 0.62))
        ribbon = pygame.Surface((size, size), pygame.SRCALPHA)
        band = max(6, size // 3)
        pygame.draw.polygon(ribbon, color, [(size - 2 * band, 0), (size - band, 0), (size, band), (size, 2 * band)])
        font = self._label_font(max(6, band - 2 - max(0, len(text) - 4)))
        word = font.render(text, True, (240, 240, 250))
        word = pygame.transform.rotate(word, -45)
        centre = (size - band * 0.75, band * 0.75)
        ribbon.blit(word, word.get_rect(center=(int(centre[0]), int(centre[1]))))
        self.screen.blit(ribbon, (rect.right - size, rect.top))

    @staticmethod
    def _fit_text_with_font(font: "pygame.font.Font", text: str, max_width: int) -> str:
        if font.size(text)[0] <= max_width:
            return text
        while text and font.size(text + "…")[0] > max_width:
            text = text[:-1]
        return text + "…" if text else ""

    def draw_units(self) -> None:
        """Draw all visible units as overlapped card stacks per province."""
        unit_size = self._get_unit_draw_size()
        draw_icon = unit_size >= 40
        show_stats = unit_size >= 55
        text_font = self._label_font(max(13, unit_size // 4))
        stack_dx = max(3, unit_size // 8)
        stack_dy = max(3, unit_size // 8)

        def _unit_sort_key(unit) -> tuple[int, int, str]:
            raw_id = getattr(unit, "id", "")
            as_text = str(raw_id)

            # Keep numeric IDs ordered numerically when possible.
            try:
                return (0, int(raw_id), as_text)
            except (TypeError, ValueError):
                pass

            # Fallback for IDs like "unit1": extract digits and sort naturally.
            digits = "".join(ch for ch in as_text if ch.isdigit())
            if digits:
                return (1, int(digits), as_text)

            # Final fallback: lexical order for non-numeric IDs.
            return (2, 0, as_text)

        armies = getattr(self.game, "armies", {})
        if not armies:
            return

        self._unit_screen_rects = {}
        self._unit_draw_order = []
        self._unit_stack_hitboxes = []

        # Group visible units by province.
        province_groups: Dict[int, list] = {}
        for army in armies.values():
            for unit in army.get_all_units():
                if not self._is_unit_visible_to_player(unit) or self._unit_hidden_by_filter(unit):
                    continue
                loc = getattr(unit, "location", None)
                if loc is None:
                    continue
                if loc not in province_groups:
                    province_groups[loc] = []
                province_groups[loc].append(unit)

        for province_id, units in province_groups.items():
            province = self.game.map.get_province_by_id(province_id)
            if province is None:
                continue

            units.sort(key=_unit_sort_key)
            selected_id = getattr(self.game, "unit_selected", 0)
            if selected_id:
                units.sort(key=lambda u: getattr(u, "id", None) == selected_id)

            center = self._get_province_center(province)
            cx, cy = self.world_to_screen(center[0], center[1])
            count = len(units)
            counter_w, counter_h = self._counter_size(unit_size)
            half_w, half_h = counter_w // 2, counter_h // 2

            base_cx = cx - ((count - 1) * stack_dx) // 2
            base_cy = cy - ((count - 1) * stack_dy) // 2

            stack_unit_ids: list[int] = []

            for idx, unit in enumerate(units):
                unit_cx = base_cx + idx * stack_dx
                unit_cy = base_cy + idx * stack_dy
                self._draw_single_unit(unit, unit_cx, unit_cy, unit_size, draw_icon, show_stats, text_font)
                stack_unit_ids.append(unit.id)

            if stack_unit_ids:
                last_cx = base_cx + (count - 1) * stack_dx
                last_cy = base_cy + (count - 1) * stack_dy
                left = min(base_cx, last_cx) - half_w
                top = min(base_cy, last_cy) - half_h
                right = max(base_cx, last_cx) + half_w
                bottom = max(base_cy, last_cy) + half_h
                stack_rect = pygame.Rect(left, top, max(1, right - left), max(1, bottom - top))
                stack_rect.inflate_ip(max(6, unit_size // 6), max(6, unit_size // 6))
                self._unit_stack_hitboxes.append((stack_rect, stack_unit_ids))
    
    # --- Routes and battles on the map ---------------------------------------------

    ROUTE_DONE = (236, 214, 120)
    ROUTE_LEFT = (104, 170, 92)
    ROUTE_SELECTED = (150, 214, 120)
    ROUTE_OUTLINE = (20, 22, 18)

    def _province_screen_center(self, province_id):
        province = self.game.map.get_province_by_id(province_id)
        if province is None:
            return None
        center = self._get_province_center(province)
        return self.world_to_screen(center[0], center[1])

    def draw_unit_routes(self) -> None:
        """HoI-style arrows: the road each of our moving units takes, the stretch already
        marched in gold, and an arrowhead at the destination. The selected unit's arrow also
        says when it arrives."""
        sim = getattr(self.game, "simulation", None)
        if sim is None or not hasattr(sim, "route_info"):
            return
        selected = getattr(self.game, "unit_selected", 0)
        width = max(2, min(6, self._get_unit_draw_size() // 14))
        font = self._label_font(18)
        for unit_id in [m[0] for m in list(sim.moviment_list) if m]:
            unit = self._find_unit_by_id(unit_id)
            if (unit is None or not self._is_player_side_nation(getattr(unit, "nation", None))
                    or self._unit_hidden_by_filter(unit)):
                continue
            info = sim.route_info(unit_id)
            if info is None:
                continue
            points = [self._province_screen_center(pid) for pid in info["path"]]
            if any(p is None for p in points):
                continue
            is_selected = unit_id == selected
            color = self.ROUTE_SELECTED if is_selected else self.ROUTE_LEFT
            pygame.draw.lines(self.screen, self.ROUTE_OUTLINE, False, points, width + 3)
            pygame.draw.lines(self.screen, color, False, points, width)
            # The stretch marched so far on the current step.
            (x0, y0), (x1, y1) = points[0], points[1]
            done = (int(x0 + (x1 - x0) * info["progress"]), int(y0 + (y1 - y0) * info["progress"]))
            if info["progress"] > 0:
                pygame.draw.line(self.screen, self.ROUTE_DONE, points[0], done, width)
            pygame.draw.circle(self.screen, self.ROUTE_OUTLINE, done, width + 2)
            pygame.draw.circle(self.screen, self.ROUTE_DONE, done, width + 1)
            self._draw_arrowhead(points[-2], points[-1], color, width)
            if is_selected:
                text = (f"mobilizing {info['mobilizing']} h, arrives in {info['eta']} h" if info["mobilizing"]
                        else f"arrives in {info['eta']} h")
                label = font.render(text, True, (246, 240, 222))
                unit_rect = self._unit_screen_rects.get(unit_id)
                anchor = (unit_rect.centerx, unit_rect.bottom + 4) if unit_rect is not None else (points[0][0], points[0][1] + 12)
                box = label.get_rect(midtop=anchor).inflate(8, 4)
                pygame.draw.rect(self.screen, (24, 26, 22), box)
                pygame.draw.rect(self.screen, color, box, 1)
                self.screen.blit(label, label.get_rect(center=box.center))

    def _draw_arrowhead(self, start, end, color, width):
        import math
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        if length < 1:
            return
        ux, uy = dx / length, dy / length
        size = 4 * width + 6
        back = (end[0] - ux * size, end[1] - uy * size)
        left = (back[0] - uy * size * 0.6, back[1] + ux * size * 0.6)
        right = (back[0] + uy * size * 0.6, back[1] - ux * size * 0.6)
        pygame.draw.polygon(self.screen, self.ROUTE_OUTLINE, [end, left, right])
        inner = [end, (left[0] * 0.85 + end[0] * 0.15, left[1] * 0.85 + end[1] * 0.15),
                 (right[0] * 0.85 + end[0] * 0.15, right[1] * 0.85 + end[1] * 0.15)]
        pygame.draw.polygon(self.screen, color, inner)

    BATTLE_COLORS = {"Fighting": (214, 64, 48), "Shelling": (226, 132, 52), "Closing in": (220, 186, 70),
                     "Searching": (170, 170, 170), "Marching in": (220, 186, 70)}

    def draw_battle_markers(self) -> None:
        """A badge over each battle we can see, saying what is going on there, and a red
        arrow from every unit still marching in."""
        sim = getattr(self.game, "simulation", None)
        combat = getattr(sim, "combat", None) if sim is not None else None
        if combat is None:
            return
        font = self._label_font(18)
        unit_size = self._get_unit_draw_size()
        for province_id, battle in list(combat.battles.items()):
            ids = battle.sides["a"] + battle.sides["b"]
            units = [u for u in (self._find_unit_by_id(i) for i in ids) if u is not None]
            if not any(self._is_unit_visible_to_player(u) for u in units):
                continue
            center = self._province_screen_center(province_id)
            if center is None:
                continue
            for unit in units:
                if unit.id in battle.approaching and unit.location != province_id and self._is_unit_visible_to_player(unit):
                    start = self._province_screen_center(unit.location)
                    if start is not None:
                        pygame.draw.line(self.screen, self.ROUTE_OUTLINE, start, center, 6)
                        pygame.draw.line(self.screen, (214, 64, 48), start, center, 3)
                        self._draw_arrowhead(start, center, (214, 64, 48), 3)
            phase, detail = combat.battle_phase(battle)
            color = self.BATTLE_COLORS.get(phase, (200, 200, 200))
            text = f"{phase}" + (f" - {detail}" if detail else "")
            label = font.render(text, True, (246, 240, 222))
            box = label.get_rect(midbottom=(center[0], center[1] - unit_size // 2 - 8)).inflate(26, 6)
            pygame.draw.rect(self.screen, (28, 24, 22), box)
            pygame.draw.rect(self.screen, color, box, 2)
            # crossed swords
            x0, y0, size = box.left + 5, box.centery - 6, 12
            for a, b in (((x0, y0), (x0 + size, y0 + size)), ((x0 + size, y0), (x0, y0 + size))):
                pygame.draw.line(self.screen, color, a, b, 2)
            self.screen.blit(label, label.get_rect(midleft=(box.left + 21, box.centery)))

    def draw_bombardments(self) -> None:
        """A dashed orange line from guns (and ships) we can see to the province they shell, with a burst."""
        sim = getattr(self.game, "simulation", None)
        combat = getattr(sim, "combat", None) if sim is not None else None
        navy = getattr(sim, "navy", None) if sim is not None else None
        shelling = []
        if combat is not None:
            for unit_id, province_id in list(combat.bombardments.items()):
                unit = self._find_unit_by_id(unit_id)
                if unit is not None and self._is_unit_visible_to_player(unit):
                    shelling.append((unit.location, province_id))
        if navy is not None:
            for tf in list(navy.task_forces.values()):
                if getattr(tf, "bombard_target", None) is not None and not tf.route and self._tf_visible(tf):
                    shelling.append((tf.location, tf.bombard_target))
        if not shelling:
            return
        color = (236, 140, 40)
        for location, province_id in shelling:
            start, end = self._province_screen_center(location), self._province_screen_center(province_id)
            if start is None or end is None:
                continue
            dx, dy = end[0] - start[0], end[1] - start[1]
            length = max(1.0, (dx * dx + dy * dy) ** 0.5)
            dashes = int(length // 14)
            for i in range(0, dashes, 2):
                a = (start[0] + dx * i / dashes, start[1] + dy * i / dashes)
                b = (start[0] + dx * (i + 1) / dashes, start[1] + dy * (i + 1) / dashes)
                pygame.draw.line(self.screen, self.ROUTE_OUTLINE, a, b, 6)
                pygame.draw.line(self.screen, color, a, b, 3)
            for k in range(8):                      # a shell burst over the target
                angle = k * 3.14159 / 4
                tip = (end[0] + 11 * math.cos(angle), end[1] + 11 * math.sin(angle))
                pygame.draw.line(self.screen, color, end, tip, 2)
            pygame.draw.circle(self.screen, (250, 220, 120), (int(end[0]), int(end[1])), 4)

    def get_unit_at_point(self, wx: float, wy: float):
        """Get the unit at a given world position using cached screen rects."""
        test_sx, test_sy = self.world_to_screen(wx, wy)

        # Prefer stack-level hitboxes so clicking anywhere on a grouped stack picks its top unit.
        for stack_rect, stack_unit_ids in reversed(self._unit_stack_hitboxes):
            if not stack_rect.collidepoint(test_sx, test_sy):
                continue

            top_to_bottom = list(reversed(stack_unit_ids))
            return self._find_unit_by_id(top_to_bottom[0])

        hit_unit_ids: list[int] = []
        for unit_id in self._unit_draw_order:
            rect = self._unit_screen_rects.get(unit_id)
            if rect is not None and rect.collidepoint(test_sx, test_sy):
                hit_unit_ids.append(unit_id)

        if not hit_unit_ids:
            return None

        # Draw order is bottom -> top, so reverse for click priority.
        top_to_bottom = list(reversed(hit_unit_ids))
        return self._find_unit_by_id(top_to_bottom[0])

    def get_next_visible_unit_in_province(self, unit_id):
        """Return next visible unit in the same province, cycling by stable id order."""
        current = self._find_unit_by_id(unit_id)
        if current is None:
            return None

        province_id = getattr(current, "location", None)
        if province_id is None:
            return current

        same_province_units = []
        armies = getattr(self.game, "armies", {})
        for army in armies.values():
            for unit in army.get_all_units():
                if getattr(unit, "location", None) != province_id:
                    continue
                if not self._is_unit_visible_to_player(unit) or self._unit_hidden_by_filter(unit):
                    continue
                same_province_units.append(unit)

        if len(same_province_units) <= 1:
            return current

        def _unit_sort_key(unit) -> tuple[int, int, str]:
            raw_id = getattr(unit, "id", "")
            as_text = str(raw_id)
            try:
                return (0, int(raw_id), as_text)
            except (TypeError, ValueError):
                digits = "".join(ch for ch in as_text if ch.isdigit())
                if digits:
                    return (1, int(digits), as_text)
                return (2, 0, as_text)

        same_province_units.sort(key=_unit_sort_key)
        for idx, unit in enumerate(same_province_units):
            if getattr(unit, "id", None) == unit_id:
                return same_province_units[(idx + 1) % len(same_province_units)]

        return same_province_units[0]

    def player_commands(self, unit) -> bool:
        sim = getattr(self.game, "simulation", None)
        if sim is None:
            return self._is_player_side_nation(getattr(unit, "nation", None))
        return sim.player_commands(unit)

    def get_units_in_screen_rect(self, selection_rect: pygame.Rect):
        """Return the player's units whose markers intersect the given screen-space rectangle
        (a box selects only units the player can give orders to)."""
        if selection_rect.width <= 0 or selection_rect.height <= 0:
            return []

        found_units = []
        found_ids = set()
        for unit_id in reversed(self._unit_draw_order):
            unit_rect = self._unit_screen_rects.get(unit_id)
            if unit_rect is None or not unit_rect.colliderect(selection_rect):
                continue

            unit = self._find_unit_by_id(unit_id)
            if unit is None or unit_id in found_ids or not self.player_commands(unit):
                continue

            found_units.append(unit)
            found_ids.add(unit_id)

        return found_units

    def _find_unit_by_id(self, unit_id):
        armies = getattr(self.game, "armies", {})
        for army in armies.values():
            unit = army.get_unit(unit_id)
            if unit is not None:
                return unit
        return None

    def _fit_text(self, text: str, max_width: int) -> str:
        """Trim text with ellipsis so it fits within max_width pixels."""
        if max_width <= 0:
            return ""

        if self.ui_font.size(text)[0] <= max_width:
            return text

        ellipsis = "..."
        if self.ui_font.size(ellipsis)[0] > max_width:
            return ""

        trimmed = text
        while trimmed and self.ui_font.size(f"{trimmed}{ellipsis}")[0] > max_width:
            trimmed = trimmed[:-1]

        return f"{trimmed}{ellipsis}"

    def _unit_leader_name(self, unit) -> str:
        sim = getattr(self.game, "simulation", None)
        person = sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0) if sim is not None else None
        if person is None:
            return "none"
        title = f"{person.title} " if getattr(person, "title", "") else ""
        return f"{title}{person.name} {person.familyName}"

    def close_people_overlay(self) -> None:
        """Kept for the map's click handlers; the People window closes itself."""
        return None

    def handle_people_ui_click(self, sx: int, sy: int) -> bool:
        """The province panel's People button opens the People window on that province."""
        if self._people_button_rect and self._people_button_rect.collidepoint(sx, sy):
            self.people_window.open_for_province(getattr(self.game, "province_selected", 0))
            return True
        return False

    def scroll_people_overlay(self, delta: int) -> None:
        """Kept for the wheel handler; the People window scrolls its own lists."""
        return None

    def _get_unit_portrait(self, unit, size: int = 85) -> Optional[pygame.Surface]:
        unit_type = str(getattr(unit, "name", "")).strip().lower()
        if not unit_type:
            return None

        cache_key = f"{unit_type}:{size}.jpg"
        if cache_key in self._unit_portrait_cache:
            return self._unit_portrait_cache[cache_key]

        image = self.load_image(f"picture/{unit_type}.jpg")
        if image is None:
            self._unit_portrait_cache[cache_key] = None
            return None

        scaled = pygame.transform.smoothscale(image, (size, size))
        self._unit_portrait_cache[cache_key] = scaled
        return scaled

    MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    # Speed keys 1-5 map to these multipliers in game.py (5: a day a second, for long voyages and trade).
    SPEED_STEPS = (1.0, 2.0, 3.0, 5.0, 24.0)

    def _draw_top_bar(self, year: int, month: int, day: int, hour: int, speed: float, paused: bool, map_right: int) -> None:
        """Date, speed pips and pause state, in the top-right corner of the map (the window buttons fill the left)."""
        font = self.ui_font
        month_name = self.MONTH_NAMES[(month - 1) % 12] if month else "?"
        date_text = f"{day} {month_name} {year}  {hour:02d}:00"
        bar_h = font.get_linesize() + 14
        pip_w, pip_gap = 10, 4
        pips_w = len(self.SPEED_STEPS) * (pip_w + pip_gap)
        state_text = "PAUSED" if paused else ""
        width = font.size(date_text)[0] + pips_w + font.size("PAUSED")[0] + 60
        rect = pygame.Rect(0, 0, width, bar_h)
        rect.topright = (map_right - 6, 0)

        cache = getattr(self, "_top_bar_panels", None)
        if cache is None:
            cache = self._top_bar_panels = {}
        if rect.size not in cache:
            cache[rect.size] = theme.make_steel_panel(rect.size)
        self.screen.blit(cache[rect.size], rect)
        x = rect.left + 12
        label = font.render(date_text, True, theme.PANEL_TEXT)
        self.screen.blit(label, label.get_rect(midleft=(x, rect.centery)))
        x += label.get_width() + 16

        active = sum(1 for step in self.SPEED_STEPS if speed >= step)
        for i in range(len(self.SPEED_STEPS)):
            pip = pygame.Rect(x + i * (pip_w + pip_gap), rect.centery - 6, pip_w, 12)
            color = (92, 170, 70) if (i < active and not paused) else (70, 72, 70)
            pygame.draw.rect(self.screen, color, pip)
            theme.draw_bevel(self.screen, pip)
        x += pips_w + 12

        if state_text:
            label = font.render(state_text, True, (226, 96, 72))
            self.screen.blit(label, label.get_rect(midleft=(x, rect.centery)))
        self._draw_points_hud(rect)

    def _draw_points_hud(self, date_rect) -> None:
        """The player's action and influence points, just left of the date."""
        sim = getattr(self.game, "simulation", None)
        politics = getattr(sim, "politics", None)
        player = sim.people_manager.get_player() if sim is not None else None
        if politics is None or player is None:
            return
        font = self.ui_font
        ip_day = politics.ip_per_day(player)
        if getattr(player, "lobbying_leader", False):
            ip_day += politics.lobby_leader_ip(player)
        text = (f"AP {player.action_points:.1f}/{AP_MAX}   "
                f"IP {int(player.influence_points)} (+{ip_day:.1f}/day)")
        segments = [(text, theme.PANEL_TEXT)]
        segments += self._morale_confidence_segments(sim)
        gap = 18
        width = sum(font.size(t)[0] for t, _ in segments) + gap * (len(segments) - 1)
        rect = pygame.Rect(0, 0, width + 24, date_rect.height)
        rect.topright = (date_rect.left - 4, 0)
        buttons = getattr(getattr(self, "save_menu", None), "load_button_rect", None)
        if buttons is not None and rect.left < buttons.right + 8:
            rect.topright = (date_rect.right, date_rect.bottom + 2)    # no room in the bar: under the date
        cache = self._top_bar_panels
        if rect.size not in cache:
            cache[rect.size] = theme.make_steel_panel(rect.size)
        self.screen.blit(cache[rect.size], rect)
        x = rect.left + 12
        for part, color in segments:
            label = font.render(part, True, color)
            self.screen.blit(label, label.get_rect(midleft=(x, rect.centery)))
            x += label.get_width() + gap
        self.points_hud_rect = rect
        self._draw_confidence_tooltip(sim)

    @staticmethod
    def _score_color(value):
        if value >= 60:
            return (126, 196, 106)
        if value >= 35:
            return (230, 190, 100)
        return (226, 96, 72)

    def _morale_confidence_segments(self, sim):
        """The nation's morale and, while a government sets the player goals, its confidence
        in the player (warGoals), for the top strip."""
        out = []
        morale = getattr(sim, "morale", None)
        tag = getattr(sim, "player_nation", None)
        if morale is not None and tag:
            value = morale.national(sim._get_root_nation_tag(tag))
            out.append((f"Morale {value:.0f}", self._score_color(value)))
        if hasattr(sim, "goal_issuer") and sim.goal_issuer(sim.goal_war()) is not None:
            value = sim.confidence()
            trend = sim.confidence_trend()
            arrow = " +" if trend > 0.5 else (" -" if trend < -0.5 else "")
            out.append((f"Confidence {value:.0f}{arrow}", self._score_color(value)))
            progress = sim.promotion_progress() if hasattr(sim, "promotion_progress") else None
            if progress is not None:
                out.append((f"Promotion {int(progress[0])}/{int(progress[1])}",
                            (126, 196, 106) if progress[0] > 0 else theme.PANEL_TEXT_DIM))
        return out

    def _confidence_tooltip_lines(self, sim):
        """What the confidence means, for the mouse over the top strip's counters."""
        if not hasattr(sim, "goal_issuer"):
            return []
        war = sim.goal_war()
        issuer = sim.goal_issuer(war)
        if issuer is None:
            return []
        import warGoals
        value = sim.confidence()
        lines = [f"Confidence {value:.0f}: {sim.goal_issuer_title(issuer, war)}'s trust in you "
                 f"({sim.confidence_trend():+.1f} a month).",
                 "Goals met and good morale raise it; failed goals and bad morale lower it."]
        progress = sim.promotion_progress()
        if progress is not None:
            lines.append(f"Over {warGoals.PROMOTION_FROM:.0f} at war it earns promotion points: "
                         f"{progress[0]:.0f}/{progress[1]:.0f} for the next rank.")
        lines.append(f"Your superiors' opinion of you: {(value - warGoals.RELATIONS_EVEN) / warGoals.RELATIONS_SCALE:+.0f} from it.")
        lines.append(f"Under {warGoals.CONFIDENCE_WARNING:.0f} you are warned; at 0 the government takes "
                     "the War ministry or your command.")
        return lines

    def _draw_confidence_tooltip(self, sim):
        rect = getattr(self, "points_hud_rect", None)
        if rect is None or not rect.collidepoint(pygame.mouse.get_pos()):
            return
        lines = self._confidence_tooltip_lines(sim)
        if not lines:
            return
        font = self.ui_font
        line_h = font.get_linesize() + 2
        width = max(font.size(line)[0] for line in lines) + 20
        box = pygame.Rect(0, 0, width, line_h * len(lines) + 12)
        box.topright = (rect.right, rect.bottom + 4)
        box.left = max(4, box.left)
        pygame.draw.rect(self.screen, (24, 26, 24), box)
        pygame.draw.rect(self.screen, theme.PANEL_HEADER, box, 1)
        for i, line in enumerate(lines):
            self.screen.blit(font.render(line, True, theme.PANEL_TEXT), (box.left + 10, box.top + 6 + i * line_h))

    def _draw_ui_overlay(self) -> None:
        """Draw top UI bar and simulation time text above map layers."""
        screen_w, screen_h = self.screen.get_size()
        bar_w = self.panel_width
        bar_x = max(0, screen_w - bar_w)
        if self._steel_panel is None or self._steel_panel.get_size() != (bar_w, screen_h):
            self._steel_panel = theme.make_steel_panel((bar_w, screen_h))
        self.screen.blit(self._steel_panel, (bar_x, 0))

        panel_padding = 10
        content_x = bar_x + panel_padding
        content_w = max(80, bar_w - (panel_padding * 2))

        def blit_fitted_text(text: str, y: int) -> None:
            fitted = self._fit_text(text, content_w)
            if fitted:
                self.screen.blit(self.ui_font.render(fitted, True, text_color), (content_x, y))

        sim = getattr(self.game, "simulation", None)
        if sim is None:
            return

        state = sim.get_state_snapshot()
        year = state.get("current_year", 0)
        month = state.get("current_month", 0)
        day = state.get("current_day", 0)
        hour = state.get("current_hour", 0)
        speed = state.get("speed_multiplier", 1.0)
        paused = state.get("paused", False)
        status = "PAUSED" if paused else "RUNNING"

        text_color = theme.PANEL_TEXT
        line_h = self.ui_font.get_linesize()
        top_y = max(4, line_h // 4)

        self._draw_top_bar(year, month, day, hour, speed, paused, bar_x)

        # Panel title: the player's nation.
        header_rect = pygame.Rect(bar_x + 6, top_y, bar_w - 12, line_h * 3 - 4)
        nation_name = self.player_nation_tag or ""
        manager = getattr(self.game, "nation_manager", None)
        nation = manager.get_nation(self.player_nation_tag) if (manager and self.player_nation_tag) else None
        if nation is not None:
            nation_name = getattr(nation, "name", None) or nation_name
        theme.draw_header_bar(self.screen, header_rect, f"{nation_name} - Army Command", self.ui_font)

        selected_id = getattr(self.game, "unit_selected", 0)
        selected_train_id = getattr(self.game, "train_selected", None)
        selected_province_id = getattr(self.game, "province_selected", 0)
        panel_x = content_x
        panel_y = top_y + line_h * 3 + 12
        preview_size = max(90, min(160, content_w))
        line_h = self.ui_font.get_linesize()

        selected_tf_id = getattr(self.game, "tf_selected", None)
        navy = self._navy()
        if selected_tf_id is not None and navy is not None and str(selected_tf_id) in navy.task_forces:
            self._draw_tf_panel(navy.task_forces[str(selected_tf_id)], panel_x, panel_y, content_w, blit_fitted_text)
            self._train_automatic_button_rect = None
            self._unit_status_dropdown_rects = []
            self._unit_status_combobox_rect = None
            self._unit_status_dropdown_open = False
            self._unit_target_size_input_rect = None
            self._unit_target_size_input_active = False
            self._people_button_rect = None
            return

        if selected_train_id is not None:
            train = getattr(self.game, "trains", {}).get(str(selected_train_id))
            if train is not None:
                preview_rect = pygame.Rect(panel_x, panel_y, preview_size, preview_size)
                fill = self._shade_color(self._get_train_color(train), 0.8)
                pygame.draw.rect(self.screen, fill, preview_rect, border_radius=8)
                pygame.draw.rect(self.screen, (30, 30, 30), preview_rect, 2, border_radius=8)

                title_font = pygame.font.Font(None, max(28, preview_size // 3))
                self.screen.blit(title_font.render("TRAIN", True, (20, 20, 20)), (panel_x + 8, panel_y + 8))

                train_status = self._get_train_status_label(getattr(train, "status", 0))
                route = list(getattr(train, "route", []))
                loaded_units = list(getattr(train, "loaded_units", []))

                data_y = panel_y + preview_size + 6
                blit_fitted_text(f"Train: {getattr(train, 'id', '?')}", data_y)
                blit_fitted_text(f"Nation: {getattr(train, 'nation', '-')}", data_y + line_h)
                blit_fitted_text(f"Prov: {getattr(train, 'location', '-')}", data_y + (line_h * 2))
                blit_fitted_text(f"Status: {train_status}", data_y + (line_h * 3))
                blit_fitted_text(f"Health: {getattr(train, 'health', 0)}", data_y + (line_h * 4))
                blit_fitted_text(f"Speed: {getattr(train, 'speed', 0)}", data_y + (line_h * 5))
                blit_fitted_text(f"Suply: {getattr(train, 'suply', 0)}", data_y + (line_h * 6))
                blit_fitted_text(f"Ammo: {getattr(train, 'ammo', 0)}", data_y + (line_h * 7))
                blit_fitted_text(f"Lvl: {getattr(train, 'lvl', 1)}", data_y + (line_h * 8))
                blit_fitted_text(f"Loaded Units: {len(loaded_units)}", data_y + (line_h * 9))
                next_stop = route[0] if route else "-"
                blit_fitted_text(f"Next Stop: {next_stop}", data_y + (line_h * 10))

                if self.can_edit_train_status(train):
                    # Automatic on: the logistics AI may use this train. Off: only the player's orders move it.
                    automatic = getattr(train, "automatic", True)
                    button_h = max(26, line_h + 8)
                    self._train_automatic_button_rect = pygame.Rect(panel_x, data_y + (line_h * 11) + 8, content_w, button_h)
                    theme.draw_button(
                        self.screen, self._train_automatic_button_rect,
                        f"Automatic: {'ON' if automatic else 'OFF'}", self.ui_font,
                        accent=(70, 110, 80) if automatic else (110, 70, 70),
                    )
                    self._draw_train_status_panel(train, panel_x, self._train_automatic_button_rect.bottom + 8, content_w)
                else:
                    self._train_automatic_button_rect = None
                    self._unit_status_dropdown_rects = []
                    self._unit_status_combobox_rect = None
                    self._unit_status_dropdown_open = False
                self._unit_target_size_input_rect = None
                self._unit_target_size_input_active = False
                self._people_button_rect = None
                return

        unit = self._find_unit_by_id(selected_id) if selected_id else None
        if unit is not None:
            portrait = self._get_unit_portrait(unit, size=preview_size)
            if portrait is not None:
                self.screen.blit(portrait, (panel_x, panel_y))

            blit_fitted_text(f"{unit.name}", panel_y - 12)

            data_y = panel_y + preview_size + 6
            sim = self.game.simulation
            blit_fitted_text(f"Unit: {unit.id}   Needs a {rank_name(sim.required_rank(unit))}", data_y)
            self._draw_person_link("Leader: ", getattr(unit, "leader_id", 0) or 0, self._unit_leader_name(unit),
                                   content_x, data_y + line_h, content_w)
            blit_fitted_text(f"Nation: {unit.nation}", data_y + (line_h * 2))
            blit_fitted_text(f"Prov: {unit.location}", data_y + (line_h * 3))
            blit_fitted_text(f"Home: {getattr(unit, 'home', '-')}", data_y + (line_h * 4))
            soldiers_text = f"Soldiers: {getattr(unit, 'soldiers', 0)}"
            if getattr(sim, "combat", None) is not None and getattr(unit, "type", None) in combat.ARMED_TYPES:
                unarmed = int(getattr(unit, "soldiers", 0) or 0) - sim.combat.armed_men(unit)
                if unarmed > 0:
                    soldiers_text += f"  ({unarmed} UNARMED: logistics bring rifles)"
            blit_fitted_text(soldiers_text, data_y + (line_h * 5))
            blit_fitted_text(f"Target Size: {getattr(unit, 'targetsize', getattr(unit, 'soldiers', 0))}", data_y + (line_h * 6))
            blit_fitted_text(f"Status: {self._get_status_label(getattr(unit, 'status', 1))}   "
                             f"Pace: {unitSpeed.step_hours(unit)} h a province", data_y + (line_h * 7))
            blit_fitted_text(f"Morale: {getattr(unit, 'morale', 100)}", data_y + (line_h * 8))
            blit_fitted_text(f"Org: {getattr(unit, 'organization', 100)}", data_y + (line_h * 9))
            supply_text = f"Supply: {getattr(unit, 'suply', 0)}"
            if getattr(unit, 'out_of_supply', False):
                supply_text += "  OUT OF SUPPLY"
            blit_fitted_text(supply_text, data_y + (line_h * 10))
            blit_fitted_text(f"Ammo: {getattr(unit, 'ammo', 0)}", data_y + (line_h * 11))
            blit_fitted_text(f"Fuel: {getattr(unit, 'fuel', 0)}", data_y + (line_h * 12))
            blit_fitted_text(f"Sup Rate: {getattr(unit, 'suply_consumption', 0)}/day", data_y + (line_h * 13))
            blit_fitted_text(f"Ammo Rate: {getattr(unit, 'ammo_consumption', 0)}", data_y + (line_h * 14))
            battle_text = f"Losses: {getattr(unit, 'losses', 0)}"
            battle = sim.combat.battle_of(unit.id) if getattr(sim, "combat", None) is not None else None
            if battle is not None:
                stance = combat.STANCE_NAMES.get(battle.stance.get(unit.id), "deciding")
                battle_text += f"  |  In battle: {stance} at {battle.distance}"
            shelling = sim.combat.bombardments.get(unit.id) if getattr(sim, "combat", None) is not None else None
            if shelling is not None:
                target = sim.game_map.get_province_object_by_id(shelling)
                battle_text += f"  |  Bombarding {getattr(target, 'name', shelling)}"
            elif sim.combat is not None and sim.combat.guns(unit, sim.equipment_types):
                battle_text += "  |  Ctrl+right click: bombard"
            blit_fitted_text(battle_text, data_y + (line_h * 15))
            blit_fitted_text(f"Vehicles: {getattr(unit, 'transport_V', 0)}", data_y + (line_h * 16))
            blit_fitted_text(f"Horse Wagons: {getattr(unit, 'transport_H', 0)}", data_y + (line_h * 17))
            blit_fitted_text(f"Logistic value: {getattr(unit, 'logistics_value', 0)}", data_y + (line_h * 18))
            if getattr(unit, "type", None) == 4:
                parent = sim.oob_parent(unit.id)
                works_for = (parent.name if parent is not None and getattr(parent, "type", None) != 5
                             else (f"{parent.name}'s units" if parent is not None else "anyone"))
                blit_fitted_text(f"Works for: {works_for} (right-click a unit)", data_y + (line_h * 19))
            else:
                columns = [c for c in sim.oob_children(unit) if getattr(c, "type", None) == 4]
                blit_fitted_text(f"Supply columns: {len(columns)}", data_y + (line_h * 19))
            if self.can_edit_unit_status(unit):
                next_y = self._draw_unit_target_size_panel(unit, panel_x, data_y + (line_h * 20) + 6, content_w)
                self._draw_unit_status_panel(unit, panel_x, next_y + 8, content_w, self.screen.get_height())
            else:
                self._unit_status_dropdown_rects = []
                self._unit_status_combobox_rect = None
                self._unit_status_dropdown_open = False
                self._unit_target_size_input_rect = None
                self._unit_target_size_input_active = False
            return

        self._unit_status_dropdown_rects = []
        self._unit_status_combobox_rect = None
        self._unit_status_dropdown_open = False
        self._unit_target_size_input_rect = None
        self._unit_target_size_input_active = False
        self._province_create_unit_button_rect = None
        self._province_logistics_hub_checkbox_rect = None
        self._province_target_suply_minus_rect = None
        self._province_target_suply_plus_rect = None
        self._province_target_ammo_minus_rect = None
        self._province_target_ammo_plus_rect = None

        if not selected_province_id:
            self._people_button_rect = None
            self._province_create_unit_button_rect = None
            self._province_logistics_hub_checkbox_rect = None
            self._province_target_suply_minus_rect = None
            self._province_target_suply_plus_rect = None
            self._province_target_ammo_minus_rect = None
            self._province_target_ammo_plus_rect = None
            return

        province = self.game.map.get_province_by_id(selected_province_id)
        if province is None:
            self._province_create_unit_button_rect = None
            self._province_logistics_hub_checkbox_rect = None
            self._province_target_suply_minus_rect = None
            self._province_target_suply_plus_rect = None
            self._province_target_ammo_minus_rect = None
            self._province_target_ammo_plus_rect = None
            return

        preview_rect = pygame.Rect(panel_x, panel_y, preview_size, preview_size)
        pygame.draw.rect(self.screen, (28, 32, 36), preview_rect)
        pygame.draw.rect(self.screen, (90, 90, 90), preview_rect, 1)
        placeholder = self.ui_font.render("No image", True, (190, 190, 190))
        placeholder_rect = placeholder.get_rect(center=preview_rect.center)
        self.screen.blit(placeholder, placeholder_rect)

        province_name = str(province.get("name") or f"Province {province.get('id', '?')}")
        blit_fitted_text(province_name, panel_y - 12)

        data_y = panel_y + preview_size + 6
        owner = province.get("owner", "-")
        controler = province.get("controler", "-")
        terrain = province.get("terrain", "-")
        province_obj = self.game.map.get_province_object_by_id(selected_province_id)

        blit_fitted_text(f"Owner: {owner}", data_y)
        blit_fitted_text(f"Ctrl: {controler}", data_y + line_h)
        blit_fitted_text(f"Terrain: {terrain}", data_y + (line_h * 2))
        blit_fitted_text(f"Nearby: {len(province.get('nearby_provinces', []))}", data_y + (line_h * 3))

        if province_obj is None:
            self._province_create_unit_button_rect = None
            self._province_logistics_hub_checkbox_rect = None
            self._province_target_suply_minus_rect = None
            self._province_target_suply_plus_rect = None
            self._province_target_ammo_minus_rect = None
            self._province_target_ammo_plus_rect = None
            return

        blit_fitted_text(f"Pop: {province_obj.population}", data_y + (line_h * 4))
        blit_fitted_text(f"Current Recruits: {province_obj.province_recruits}", data_y + (line_h * 5))
        blit_fitted_text(f"Max Recruits: {province_obj.province_recrutable}", data_y + (line_h * 6))

        blit_fitted_text(f"Soldiers: {province_obj.province_soldiers}", data_y + (line_h * 10))
        blit_fitted_text(f"Buildings: {len(province_obj.buildings)}", data_y + (line_h * 11))
        blit_fitted_text(
            f"U Here/Home: {len(province_obj.units_in_here)}/{len(province_obj.units_from_here)}",
            data_y + (line_h * 12),
        )
        blit_fitted_text(
            f"Sup/Food/Fuel: {province_obj.suply}/{province_obj.food}/{province_obj.fuel}",
            data_y + (line_h * 13),
        )
        blit_fitted_text(f"Ammo: {province_obj.ammo}", data_y + (line_h * 14))

        target_suply = int(getattr(province_obj, "target_suply", 0) or 0)
        target_ammo = int(getattr(province_obj, "target_ammo", 0) or 0)
        target_label_y = data_y + (line_h * 15)

        can_toggle_hub = self.can_toggle_logistic_hub_in_selected_province(province, province_obj)
        hub_checked = bool(getattr(province_obj, "logistic_hub", False))
        checkbox_size = max(14, min(20, line_h + 2))
        target_btn_size = max(18, min(24, line_h + 8))
        target_btn_gap = 6
        target_total_w = (target_btn_size * 2) + target_btn_gap
        target_btn_x = panel_x + max(0, content_w - target_total_w)
        row_h = target_btn_size + 4

        # One row per target: the label on the left, - and + on the right.
        rects = {}
        for i, (key, label) in enumerate((("suply", f"Target Supply: {target_suply:,}"),
                                          ("ammo", f"Target Ammo: {target_ammo:,}"))):
            row_y = target_label_y + i * row_h
            blit_fitted_text(label, row_y + max(0, (target_btn_size - line_h) // 2))
            if can_toggle_hub:
                minus = pygame.Rect(target_btn_x, row_y, target_btn_size, target_btn_size)
                plus = pygame.Rect(target_btn_x + target_btn_size + target_btn_gap, row_y, target_btn_size, target_btn_size)
                theme.draw_button(self.screen, minus, "-", self.ui_font)
                theme.draw_button(self.screen, plus, "+", self.ui_font)
                rects[key] = (minus, plus)
        self._province_target_suply_minus_rect, self._province_target_suply_plus_rect = rects.get("suply", (None, None))
        self._province_target_ammo_minus_rect, self._province_target_ammo_plus_rect = rects.get("ammo", (None, None))
        target_btn_y = target_label_y + 2 * row_h - target_btn_size

        checkbox_y = target_btn_y + target_btn_size + 8

        if can_toggle_hub:
            self._province_logistics_hub_checkbox_rect = pygame.Rect(panel_x, checkbox_y, checkbox_size, checkbox_size)

            checkbox_fill = (70, 115, 70) if hub_checked else (58, 58, 58)
            checkbox_border = (145, 175, 145)
            pygame.draw.rect(self.screen, checkbox_fill, self._province_logistics_hub_checkbox_rect, border_radius=3)
            pygame.draw.rect(self.screen, checkbox_border, self._province_logistics_hub_checkbox_rect, 1, border_radius=3)

            if hub_checked:
                x0 = self._province_logistics_hub_checkbox_rect.left + 3
                y0 = self._province_logistics_hub_checkbox_rect.centery
                x1 = self._province_logistics_hub_checkbox_rect.left + 7
                y1 = self._province_logistics_hub_checkbox_rect.bottom - 4
                x2 = self._province_logistics_hub_checkbox_rect.right - 3
                y2 = self._province_logistics_hub_checkbox_rect.top + 4
                pygame.draw.lines(self.screen, (230, 245, 230), False, [(x0, y0), (x1, y1), (x2, y2)], 2)

            hub_label_surface = self.ui_font.render("Logistics Hub", True, (240, 240, 240))
            self.screen.blit(
                hub_label_surface,
                (self._province_logistics_hub_checkbox_rect.right + 6, checkbox_y + max(0, (checkbox_size - hub_label_surface.get_height()) // 2)),
            )
            btn_y = checkbox_y + checkbox_size + 10
        else:
            self._province_logistics_hub_checkbox_rect = None
            btn_y = checkbox_y + checkbox_size + 10

        btn_w = max(80, min(130, content_w))
        btn_h = max(24, min(36, line_h * 2))
        btn_x = panel_x

        can_create = self.can_create_unit_in_selected_province(province, province_obj)

        self._province_create_unit_button_rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
        theme.draw_button(self.screen, self._province_create_unit_button_rect, "Create Unit", self.ui_font, enabled=can_create, accent=(74, 98, 70))
        btn_y += btn_h + 6

        self._people_button_rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)

        theme.draw_button(self.screen, self._people_button_rect, "People", self.ui_font, accent=(70, 84, 104))

    # --- Map layers -----------------------------------------------------

    def _province_owner_tag(self, province: dict) -> Optional[str]:
        return province.get("controler") or province.get("owner")

    def _ensure_paper_texture(self) -> pygame.Surface:
        size = self.screen.get_size()
        if self._paper_texture is None or self._paper_texture.get_size() != size:
            self._paper_texture = theme.make_paper_texture(size)
        return self._paper_texture

    def _rebuild_nation_borders_if_needed(self) -> None:
        """Merge provinces by controller once, keeping only the outlines between nations and the coast."""
        provinces = self.game.map.get_all_provinces()
        key = tuple((p["id"], self._province_owner_tag(p), bool(p.get("is_water"))) for p in provinces)
        if key == self._nation_border_key:
            return
        groups: Dict[str, list] = {}
        for province in provinces:
            if province.get("is_water"):
                continue
            tag = self._province_owner_tag(province) or "?"
            for poly in province["polygons"]:
                if len(poly) >= 3:
                    groups.setdefault(tag, []).append(ShapelyPolygon(poly).buffer(0))
        rings = []
        # Grow then shrink by a hair: closes the thin gaps between neighbouring
        # province shapes so they don't get outlined as borders.
        gap = 1.5
        for polys in groups.values():
            merged = unary_union([poly.buffer(gap) for poly in polys]).buffer(-gap)
            parts = getattr(merged, "geoms", [merged])
            for part in parts:
                if part.is_empty or not hasattr(part, "exterior"):
                    continue
                rings.append(list(part.exterior.coords))
                for interior in part.interiors:
                    if ShapelyPolygon(interior).area > 200:  # skip leftover slivers
                        rings.append(list(interior.coords))
        self._nation_border_rings = rings
        self._nation_border_key = key

    def _label_font(self, size: int) -> pygame.font.Font:
        size = max(10, min(40, size))
        if size not in self._label_fonts:
            self._label_fonts[size] = pygame.font.Font(None, size)
        return self._label_fonts[size]

    def _map_cache_key(self):
        sim = getattr(self.game, "simulation", None)
        tick = getattr(sim, "tick_count", 0) if sim is not None else 0
        return (
            round(self.camera_origin[0], 4), round(self.camera_origin[1], 4), round(self.camera_scale, 5),
            self.screen.get_size(), getattr(self.game, "province_selected", 0), tick, self.fog_of_war, self.map_mode,
            tuple(sorted((str(u.id), getattr(u, "location", None)) for a in getattr(self.game, "armies", {}).values() for u in a.get_all_units())),
        )

    def _draw_map(self) -> None:
        """Background, greyed base map and the playable map, cached until something changes."""
        key = self._map_cache_key()
        cached = getattr(self, "_map_cache", None)
        if cached is not None and getattr(self, "_map_cache_key_value", None) == key:
            self.screen.blit(cached, (0, 0))
            return
        surface = pygame.Surface(self.screen.get_size())
        real_screen = self.screen
        self.screen = surface  # draw helpers render into self.screen
        try:
            surface.fill(theme.OUT_OF_PLAY_BG)
            self._draw_base_map()
            self._draw_map_layers()
        finally:
            self.screen = real_screen
        self._map_cache = surface
        self._map_cache_key_value = key
        self.screen.blit(surface, (0, 0))

    def _draw_map_layers(self) -> None:
        """Provinces in muted paper colours, paper grain, nation borders and province names."""
        screen_w, screen_h = self.screen.get_size()
        layer = self.screen
        selected_id = getattr(self.game, "province_selected", 0)
        selected_polys = []
        label_jobs = []

        # Fog only changes when the simulation ticks or units move, not when the camera pans.
        fog_key = self._map_cache_key()[5:]
        if getattr(self, "_fog_cache_key", None) != fog_key:
            self._fog_cache = {p.get("id"): self._province_is_visible_under_fog(p) for p in self.game.map.get_all_provinces()}
            self._fog_cache_key = fog_key

        for province in self.game.map.get_all_provinces():
            is_water = bool(province.get("is_water"))
            visible = self._fog_cache.get(province.get("id"), True)
            if is_water:
                fill = theme.SEA
                border = theme.SEA_BORDER
            else:
                fill = self._province_mode_color(province, visible)
                border = theme.shade(fill, 0.72)
            if self.fog_of_war and not visible and not is_water:
                fill = theme.fogged(fill)
                border = theme.shade(fill, 0.72)

            min_sx = min_sy = 10 ** 9
            max_sx = max_sy = -(10 ** 9)
            for polygon in province["polygons"]:
                pts = [self.world_to_screen(x, y) for x, y in polygon]
                if len(pts) < 3:
                    continue
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                min_sx, max_sx = min(min_sx, min(xs)), max(max_sx, max(xs))
                min_sy, max_sy = min(min_sy, min(ys)), max(max_sy, max(ys))
                if max(xs) < 0 or min(xs) > screen_w or max(ys) < 0 or min(ys) > screen_h:
                    continue
                pygame.draw.polygon(layer, fill, pts)
                pygame.draw.aalines(layer, border, True, pts)
                if province.get("id") == selected_id:
                    selected_polys.append(pts)

            if not is_water and max_sx > 0:
                label_jobs.append((province, max_sx - min_sx, max_sy - min_sy))

        # Old-paper grain over the whole map.
        self.screen.blit(self._ensure_paper_texture(), (0, 0), special_flags=pygame.BLEND_MULT)

        # Thick borders between nations and along the coast.
        self._rebuild_nation_borders_if_needed()
        border_w = 3 if self.camera_scale > 1.2 else 2
        for ring in self._nation_border_rings:
            pts = [self.world_to_screen(x, y) for x, y in ring]
            if len(pts) >= 3:
                pygame.draw.lines(self.screen, theme.NATION_BORDER, True, pts, border_w)

        for pts in selected_polys:
            pygame.draw.lines(self.screen, theme.SELECT_GOLD, True, pts, 3)

        if self.map_mode == "supply":
            self._draw_logistics_hub_markers()

        self._draw_province_labels(label_jobs)

    def _draw_province_labels(self, jobs) -> None:
        """Province names, only where they fit inside the province on screen."""
        if self.camera_scale < 0.9:
            return
        font = self._label_font(int(11 + self.camera_scale * 2.2))
        occupied = self._provinces_with_units()
        unit_offset = int(self._get_unit_draw_size() * 0.75)
        for province, screen_w, screen_h in jobs:
            name = str(province.get("name", ""))
            if not name:
                continue
            text_w, text_h = font.size(name)
            if text_w + 6 > screen_w or text_h + 4 > screen_h:
                continue
            cx, cy = self._get_province_center(province)
            sx, sy = self.world_to_screen(cx, cy)
            # Sit just below the centre so unit counters on the centre don't hide it.
            offset = unit_offset if province.get("id") in occupied else 0
            theme.draw_text_with_halo(self.screen, font, name, (sx, sy + offset))

    def _provinces_with_units(self) -> set:
        locations = set()
        for army in getattr(self.game, "armies", {}).values():
            for unit in army.get_all_units():
                if self._is_unit_visible_to_player(unit):
                    locations.add(getattr(unit, "location", None))
        return locations

    # --- Map modes -----------------------------------------------------
    # (key, button label, legend title). Add a mode here and in _province_mode_color.
    MAP_MODES = (
        ("political", "POL", "Political"),
        ("terrain", "TER", "Terrain"),
        ("supply", "SUP", "Supply stock"),
        ("population", "POP", "Population"),
        ("internal", "INT", "Internal"),
    )

    def set_map_mode(self, mode: str) -> None:
        if any(key == mode for key, _, _ in self.MAP_MODES):
            self.map_mode = mode

    def cycle_map_mode(self) -> None:
        keys = [key for key, _, _ in self.MAP_MODES]
        self.map_mode = keys[(keys.index(self.map_mode) + 1) % len(keys)] if self.map_mode in keys else keys[0]

    def _province_mode_color(self, province: dict, visible: bool) -> Tuple[int, int, int]:
        """Land colour for the current map mode."""
        if self.map_mode == "terrain":
            return theme.TERRAIN_COLORS.get(province.get("terrain"), theme.NO_DATA)

        province_obj = self.game.map.get_province_object_by_id(province.get("id"))
        if self.map_mode == "supply":
            # Only your own side's stockpiles are known.
            if province_obj is None or not self._province_is_player_controlled(province):
                return theme.NO_DATA
            return theme.supply_color(int(province_obj.suply or 0), int(getattr(province_obj, "maxsuply", 0) or 0))
        if self.map_mode == "population":
            if province_obj is None:
                return theme.NO_DATA
            most = getattr(self, "_max_population", None)
            if most is None:
                most = self._max_population = max(1, max(int(getattr(p, "population", 0) or 0) for p in self.game.map.provinceObjects))
            # Square root: otherwise Buenos Aires dwarfs everything and the rest look the same.
            return theme.ramp_color((int(province_obj.population or 0) / most) ** 0.5)

        if self.map_mode == "internal":
            return self._internal_color(province_obj)

        return theme.map_land_color(self._get_province_color(province))

    # --- Internal map mode: who holds the land inside a nation -----------------------
    # A state of fiefs (Rio Grande do Sul) shows its families, in their party's tint; the state's
    # capital the president's party; elsewhere the party that controls the province.

    def _party_color(self, party_id):
        politics = getattr(getattr(self.game, "simulation", None), "politics", None)
        party = politics.parties.get(int(party_id or 0)) if politics is not None else None
        return tuple(party.color[:3]) if party is not None and getattr(party, "color", None) else None

    def _family_color(self, family: str, party_id) -> Tuple[int, int, int]:
        """Each family its own colour, spread round the wheel (golden-ratio steps over the sorted
        family names, so neighbours rarely match), tinted toward its party's."""
        import colorsys
        index = self._family_index().get(str(family), 0)
        hue = (index * 0.61803398875) % 1.0
        r, g, b = colorsys.hsv_to_rgb(hue, (0.45, 0.65, 0.55)[index % 3], (0.88, 0.74, 0.62)[(index // 3) % 3])
        own = (int(r * 255), int(g * 255), int(b * 255))
        party = self._party_color(party_id)
        return theme.mix(own, party, 0.25) if party is not None else own

    def _family_index(self) -> dict:
        sim = getattr(self.game, "simulation", None)
        names = set()
        for state in (sim._states().values() if sim is not None and hasattr(sim, "_states") else []):
            for fief in state["fiefs"].values():
                lord = sim.people_manager.get_person(fief.get("lord") or 0)
                if lord is not None:
                    names.add(str(lord.familyName))
        key = tuple(sorted(names))
        if getattr(self, "_family_index_key", None) != key:
            self._family_index_key = key
            self._family_index_map = {name: i for i, name in enumerate(key)}
        return self._family_index_map

    def _internal_fief(self, province_obj):
        """(state tag, fief or None, lord or None) when the province belongs to a state of fiefs."""
        sim = getattr(self.game, "simulation", None)
        if sim is None or province_obj is None or not hasattr(sim, "_states"):
            return None
        for tag, state in sorted(sim._states().items()):
            fief = state["fiefs"].get(str(province_obj.province_id))
            if fief is not None:
                return tag, fief, sim.people_manager.get_person(fief.get("lord") or 0)
            if province_obj.province_id == state.get("capital"):
                return tag, None, sim.state_governor(tag)
        return None

    def _internal_color(self, province_obj) -> Tuple[int, int, int]:
        if province_obj is None:
            return theme.NO_DATA
        found = self._internal_fief(province_obj)
        if found is not None:
            _, fief, person = found
            if person is None:
                return theme.NO_DATA                      # a fief with no lord: vacant
            if fief is None:                              # the capital: the state government
                party = self._party_color(person.party)
                return theme.mix(party, (240, 236, 224), 0.55) if party else theme.NO_DATA
            return self._family_color(person.familyName, person.party)
        party = self._party_color(getattr(province_obj, "political_control", 0))
        return theme.map_land_color(party) if party is not None else theme.NO_DATA

    def _internal_party_rows(self) -> list:
        """A row for each party controlling provinces outside the states of fiefs, most first."""
        sim = getattr(self.game, "simulation", None)
        politics = getattr(sim, "politics", None)
        if politics is None:
            return []
        counts = {}
        for province in self.game.map.provinceObjects:
            if province.iswater or self._internal_fief(province) is not None:
                continue
            party = int(getattr(province, "political_control", 0) or 0)
            if party in politics.parties:
                counts[party] = counts.get(party, 0) + 1
        rows = []
        for party_id, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:6]:
            party = politics.parties[party_id]
            name = getattr(party, "name", None) or getattr(party, "short", str(party_id))
            rows.append((theme.map_land_color(self._party_color(party_id)), f"{name} ({n})"))
        return rows

    def _internal_legend(self) -> list:
        sim = getattr(self.game, "simulation", None)
        states = sim._states() if sim is not None and hasattr(sim, "_states") else {}
        parties = self._internal_party_rows()
        if not states:
            return parties or [(None, "The party controlling each province")]
        tag = sim.player_nation if sim.player_nation in states else sorted(states)[0]
        state = states[tag]
        counts = {}
        for fief in state["fiefs"].values():
            lord = sim.people_manager.get_person(fief.get("lord") or 0)
            if lord is not None:
                key = (lord.familyName, int(lord.party or 0))
                counts[key] = counts.get(key, 0) + 1
        families = []
        player = sim.people_manager.get_player()
        mine = (player.familyName, int(player.party or 0)) if player is not None and player.nation == tag else None
        feudal_player = sim.player_nation in states
        top = sorted(counts.items(), key=lambda kv: (kv[0] != mine, -kv[1], kv[0][0]))[:8 if feudal_player else 4]
        for (family, party), n in top:
            politics = getattr(sim, "politics", None)
            short = getattr(politics.parties.get(party), "short", "") if politics is not None and politics.parties.get(party) else ""
            label = f"{family} ({short + ', ' if short else ''}{n} fief{'s' if n != 1 else ''})" + \
                (" - yours" if (family, party) == mine else "")
            families.append((self._family_color(family, party), label))
        others = len(counts) - len(top)
        if others > 0:
            families.append((None, f"and {others} more families"))
        governor = sim.state_governor(tag)
        party = self._party_color(governor.party) if governor is not None else None
        if party is not None:
            families.append((theme.mix(party, (240, 236, 224), 0.55), "The state government"))
        families.append((theme.NO_DATA, "Vacant fief / no data"))
        state_name = getattr(sim.nation_manager.get_nation(tag), "name", tag)
        if feudal_player:
            return families + ([(None, "Elsewhere, the party in control:")] + parties if parties else [])
        return parties + [(None, f"{state_name}: its families")] + families

    def _draw_logistics_hub_markers(self) -> None:
        """Supply mode: a small depot diamond beside the centre of every logistics hub."""
        counter_w, counter_h = self._counter_size(self._get_unit_draw_size())
        half = max(4, int(counter_w * 0.18))
        # Off to the lower-left of the province centre, so it sits beside a unit stack, not under it.
        dx = -int(counter_w * 0.6)
        dy = int(counter_h * 0.55)
        for province in self.game.map.get_all_provinces():
            province_obj = self.game.map.get_province_object_by_id(province.get("id"))
            if province_obj is None or not getattr(province_obj, "logistic_hub", False):
                continue
            cx, cy = self.world_to_screen(*self._get_province_center(province))
            x, y = cx + dx, cy + dy
            diamond = [(x, y - half), (x + half, y), (x, y + half), (x - half, y)]
            pygame.draw.polygon(self.screen, (196, 150, 64), diamond)  # muted ochre, unlike the cream rail stops
            pygame.draw.polygon(self.screen, (40, 36, 30), diamond, 1)

    def _map_mode_legend(self) -> list:
        """(colour, label) rows for the current mode."""
        if self.map_mode == "terrain":
            return [(theme.TERRAIN_COLORS[k], name) for k, name in theme.TERRAIN_NAMES.items()]
        if self.map_mode == "supply":
            return [
                (theme.supply_color(0, 1000), "Empty"),
                (theme.supply_color(300, 1000), "Below storage"),
                (theme.supply_color(1000, 1000), "At storage"),
                (theme.supply_color(2000, 1000), "Over storage (spoiling)"),
                (theme.NO_DATA, "Not yours / unknown"),
                (None, "Diamond = logistics hub"),
            ]
        if self.map_mode == "population":
            return [(theme.ramp_color(0.0), "Few people"), (theme.ramp_color(1.0), "Most people")]
        if self.map_mode == "internal":
            return self._internal_legend()
        return []

    def _draw_map_mode_bar(self) -> None:
        """Buttons to switch map mode, bottom-right of the map, with a legend above."""
        font = self.ui_font
        screen_w, screen_h = self.screen.get_size()
        right = screen_w - self.panel_width - 10
        btn_w, btn_h, gap = 46, 26, 4
        total_w = len(self.MAP_MODES) * (btn_w + gap) - gap + 12
        bar = pygame.Rect(right - total_w, screen_h - btn_h - 22, total_w, btn_h + 12)
        cache = getattr(self, "_top_bar_panels", None)
        if cache is None:
            cache = self._top_bar_panels = {}
        if bar.size not in cache:
            cache[bar.size] = theme.make_steel_panel(bar.size)
        self.screen.blit(cache[bar.size], bar)

        self._map_mode_button_rects = []
        x = bar.left + 6
        for key, label, _title in self.MAP_MODES:
            rect = pygame.Rect(x, bar.top + 6, btn_w, btn_h)
            active = key == self.map_mode
            theme.draw_button(self.screen, rect, label, font, accent=(126, 104, 52) if active else None)
            if active:
                pygame.draw.rect(self.screen, theme.SELECT_GOLD, rect, 1)
            self._map_mode_button_rects.append((rect, key))
            x += btn_w + gap

        title = next(t for k, _, t in self.MAP_MODES if k == self.map_mode)
        rows = self._map_mode_legend()
        line_h = font.get_linesize() + 2
        legend_h = 10 + line_h * (len(rows) + 1)
        legend_w = max(bar.width, 16 + max([font.size(title)[0]] + [font.size(r[1])[0] + 22 for r in rows]))
        legend = pygame.Rect(bar.right - legend_w, bar.top - legend_h - 4, legend_w, legend_h)
        theme.draw_section(self.screen, legend)
        self.screen.blit(font.render(title, True, theme.PANEL_HEADER), (legend.left + 8, legend.top + 5))
        y = legend.top + 5 + line_h
        for color, text in rows:
            if color is not None:
                swatch = pygame.Rect(legend.left + 8, y + 2, 14, line_h - 6)
                pygame.draw.rect(self.screen, color, swatch)
                pygame.draw.rect(self.screen, theme.COUNTER_INK, swatch, 1)
            self.screen.blit(font.render(text, True, theme.PANEL_TEXT), (legend.left + 28, y))
            y += line_h

    # (key, button label): the unit filters, bottom of the map beside the map modes.
    UNIT_FILTERS = (
        ("militia", "Hide militia"),
        ("others", "Hide others"),
        ("all", "Hide all units"),
    )

    def toggle_unit_filter(self, key: str) -> None:
        if key in self.unit_filters:
            self.unit_filters.discard(key)
        elif any(k == key for k, _ in self.UNIT_FILTERS):
            self.unit_filters.add(key)

    def _unit_hidden_by_filter(self, unit) -> bool:
        """True when the player's unit filters keep this unit off the map: militia, units
        they don't command (foreign, or the navy's while it isn't theirs), or all of them."""
        filters = self.unit_filters
        if not filters:
            return False
        if "all" in filters:
            return True
        if "militia" in filters and self._get_unit_type_key(unit) == "militia":
            return True
        return "others" in filters and not self.player_commands(unit)

    def _draw_unit_filter_bar(self) -> None:
        """Toggles that hide militia, units not under the player's command, or all units;
        left of the map mode buttons. A lit button means those units are hidden."""
        if not self._map_mode_button_rects:
            return
        font = self.ui_font
        first = self._map_mode_button_rects[0][0]
        btn_h, gap = first.height, 4
        widths = [font.size(label)[0] + 16 for _, label in self.UNIT_FILTERS]
        total_w = sum(widths) + gap * (len(widths) - 1) + 12
        bar = pygame.Rect(first.left - 6 - 8 - total_w, first.top - 6, total_w, btn_h + 12)
        self._unit_filter_bar_rect = bar
        cache = getattr(self, "_top_bar_panels", None)
        if cache is None:
            cache = self._top_bar_panels = {}
        if bar.size not in cache:
            cache[bar.size] = theme.make_steel_panel(bar.size)
        self.screen.blit(cache[bar.size], bar)
        self._unit_filter_button_rects = []
        x = bar.left + 6
        for (key, label), w in zip(self.UNIT_FILTERS, widths):
            rect = pygame.Rect(x, bar.top + 6, w, btn_h)
            active = key in self.unit_filters
            theme.draw_button(self.screen, rect, label, font, accent=(126, 104, 52) if active else None)
            if active:
                pygame.draw.rect(self.screen, theme.SELECT_GOLD, rect, 1)
            self._unit_filter_button_rects.append((rect, key))
            x += w + gap

    def handle_map_mode_click(self, sx: int, sy: int) -> bool:
        """Switch map mode if a mode button was clicked. Returns True if the click was used."""
        for rect, key in self._map_mode_button_rects:
            if rect.collidepoint(sx, sy):
                self.set_map_mode(key)
                return True
        for rect, key in self._unit_filter_button_rects:
            if rect.collidepoint(sx, sy):
                self.toggle_unit_filter(key)
                return True
        return False

    def draw(self, debug_draw_connections: Optional[bool] = None):
        self._person_links = []  # (rect, person id) of linked names drawn this frame (side panel and windows)
        if debug_draw_connections is None:
            debug_draw_connections = self.show_debug_connections

        # Greyed-out continent, playable provinces, borders and names (cached).
        self._draw_map()

        # Debug: lines between neighbouring provinces (F3).
        if debug_draw_connections:
            self.draw_nearby_connections()

        # Draw rails above debug nearby lines so they remain visible.
        self.draw_rails()

        # Draw trains as separate markers.
        self.draw_trains()

        # Ships on the water and in port, and where ours are sailing.
        self.draw_ships()
        self.draw_ship_routes()

        # The units, where ours are marching (over the counters, as in HoI), then battles.
        self.draw_units()
        self.draw_unit_routes()
        self.draw_bombardments()
        self.draw_battle_markers()

        # Map mode buttons and legend (hidden under the logistics window).
        if self.logistics_window.open or self.industry_window.open or self.politics_window.open or self.people_window.open or self.hq_window.open or self.war_window.open or self.diplomacy_window.open or self.ship_design_window.open or self.naval_battle_window.open or self.economy_window.open or self.junta_window.open or self.state_window.open:
            self._map_mode_button_rects = []
            self._unit_filter_button_rects = []
            self.message_bar.hide()
        else:
            self._draw_map_mode_bar()
            self._draw_unit_filter_bar()
            bar = getattr(self, "_unit_filter_bar_rect", None)
            if bar is not None:
                self.message_bar.draw(10, bar.left - 8, bar.bottom, bar.height)
            else:
                self.message_bar.hide()

        # Battle panel on the left while the selected unit is fighting (under the windows).
        self.battle_panel.draw()

        # Logistics window (over the map, beside the side panel) and its button.
        self.logistics_window.draw_open_button()
        self.industry_window.draw_open_button()
        self.politics_window.draw_open_button()
        self.people_window.draw_open_button()
        self.hq_window.draw_open_button()
        self.war_window.draw_open_button()
        self.diplomacy_window.draw_open_button()
        self.ship_design_window.draw_open_button()
        self.economy_window.draw_open_button()
        self.junta_window.draw_open_button()
        self.state_window.draw_open_button()
        self.save_menu.draw_open_button()
        self.logistics_window.draw()
        self.industry_window.draw()
        self.politics_window.draw()
        self.people_window.draw()
        self.hq_window.draw()
        self.war_window.draw()
        self.diplomacy_window.draw()
        self.ship_design_window.draw()
        self.economy_window.draw()
        self.junta_window.draw()
        self.state_window.draw()
        self.port_window.draw()
        self.naval_battle_window.draw()

        # Draw UI on top of all world elements
        self._draw_ui_overlay()
        self.unit_creation_window.draw()
        self.event_window.draw()
        self.save_menu.draw()          # over a waiting event: the player may load instead
        console = getattr(self.game, "debug_console", None)
        if console is not None:
            console.draw(self.screen)

        if getattr(self.game, "_drag_select_active", False):
            start = getattr(self.game, "_drag_select_start", None)
            current = getattr(self.game, "_drag_select_current", None)
            moved = getattr(self.game, "_drag_select_moved", False)
            if start is not None and current is not None and moved:
                left = min(start[0], current[0])
                top = min(start[1], current[1])
                width = abs(current[0] - start[0])
                height = abs(current[1] - start[1])
                rect = pygame.Rect(left, top, width, height)
                if rect.width > 0 and rect.height > 0:
                    fill = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                    fill.fill((120, 175, 255, 45))
                    self.screen.blit(fill, rect.topleft)
                    pygame.draw.rect(self.screen, (120, 175, 255), rect, 1)

        # Update the display
        pygame.display.flip()
