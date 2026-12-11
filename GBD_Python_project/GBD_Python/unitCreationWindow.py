"""Small window for raising a new unit in the selected province.

The player names the unit, picks its type and sets the target size. The unit
starts with up to 100 of the province's recruits and fills up to the target
while it stays quartered at home.
"""

from typing import Callable, Optional

import pygame

import uiTheme as theme
from ranks import rank_name, required_rank

# (unit type code, label). Codes match Unit.type in units.py.
UNIT_TYPES = [
    (1, "Infantry"),
    (2, "Cavalry"),
    (3, "Artillery"),
    (4, "Logistics"),
    (6, "Militia"),
    (7, "Engineers"),
]
DEFAULT_TARGET_SIZE = 100
MILITIA = 6
MAX_NAME_LENGTH = 40
MAX_TARGET_DIGITS = 6

FIELD_BG = (30, 33, 35)
FIELD_FOCUS = (236, 200, 96)
CREATE_ACCENT = (74, 98, 70)
CLOSE_ACCENT = (128, 58, 48)
ERROR = (226, 96, 72)


class UnitCreationWindow:
    def __init__(self, graphics):
        self.graphics = graphics
        self.open = False
        self.province_id: Optional[int] = None
        self.name_text = ""
        self.target_text = str(DEFAULT_TARGET_SIZE)
        self.type_index = 0
        self.focus: Optional[str] = "name"  # "name", "target" or None
        self.dropdown_open = False
        self.message = ""
        self.rect: Optional[pygame.Rect] = None
        self._buttons: list[tuple[pygame.Rect, Callable[[], None]]] = []
        self._panel_cache: dict = {}
        self.title_font = pygame.font.Font(None, max(26, graphics.ui_font.get_linesize() + 8))

    # --- State --------------------------------------------------------------

    @property
    def game(self):
        return self.graphics.game

    def open_for(self, province_id) -> None:
        self.open = True
        self.province_id = province_id
        self.name_text = ""
        self.target_text = str(DEFAULT_TARGET_SIZE)
        self.type_index = 0
        self.focus = "name"
        self.dropdown_open = False
        self.message = ""

    def close(self) -> None:
        self.open = False
        self.dropdown_open = False
        self.focus = None

    def type_code(self) -> int:
        return UNIT_TYPES[self.type_index][0]

    def type_label(self) -> str:
        return UNIT_TYPES[self.type_index][1]

    def province_name(self) -> str:
        province = self.game.map.get_province_by_id(self.province_id)
        if province and province.get("name"):
            return str(province.get("name"))
        return f"Province {self.province_id}"

    def default_name(self) -> str:
        return f"{self.province_name()} {self.type_label()}"

    def submit(self) -> bool:
        """Create the unit. Returns True and closes on success; otherwise shows why."""
        try:
            target = int(self.target_text)
        except ValueError:
            self.message = "Target size must be a number."
            self.focus = "target"
            return False
        name = self.name_text.strip() or self.default_name()
        unit, message = self.game.create_unit_in_province(self.province_id, name, self.type_code(), target)
        print(message)
        if unit is None:
            self.message = message
            return False
        self.close()
        return True

    # --- Input --------------------------------------------------------------

    def handle_click(self, sx: int, sy: int) -> bool:
        """The window is modal: every click is used while it is open."""
        if not self.open:
            return False
        for rect, action in self._buttons:
            if rect.collidepoint(sx, sy):
                action()
                return True
        self.dropdown_open = False
        if self.rect is not None and not self.rect.collidepoint(sx, sy):
            self.focus = None
        return True

    def handle_key(self, event) -> bool:
        """Typing goes to the focused field. Returns True while the window is open."""
        if not self.open:
            return False
        key = event.key
        if key == pygame.K_ESCAPE:
            if self.dropdown_open:
                self.dropdown_open = False
            else:
                self.close()
            return True
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.submit()
            return True
        if key == pygame.K_TAB:
            self.focus = "target" if self.focus == "name" else "name"
            return True
        if self.focus == "name":
            if key == pygame.K_BACKSPACE:
                self.name_text = self.name_text[:-1]
            elif event.unicode and event.unicode.isprintable() and len(self.name_text) < MAX_NAME_LENGTH:
                self.name_text += event.unicode
        elif self.focus == "target":
            if key == pygame.K_BACKSPACE:
                self.target_text = self.target_text[:-1]
            elif event.unicode and event.unicode.isdigit() and len(self.target_text) < MAX_TARGET_DIGITS:
                self.target_text = (self.target_text + event.unicode).lstrip("0") or "0"
        return True

    # --- Drawing ------------------------------------------------------------

    def _panel(self, rect: pygame.Rect) -> None:
        if rect.size not in self._panel_cache:
            self._panel_cache[rect.size] = theme.make_steel_panel(rect.size)
        self.graphics.screen.blit(self._panel_cache[rect.size], rect)

    def _button(self, rect, label, action, accent=None, enabled=True):
        theme.draw_button(self.graphics.screen, rect, label, self.graphics.ui_font, enabled=enabled, accent=accent)
        if enabled:
            self._buttons.append((rect, action))

    def _field(self, rect, text, placeholder, focused, on_click, prefix=""):
        """Text box. prefix is fixed text in front (the unit's national number)."""
        screen = self.graphics.screen
        font = self.graphics.ui_font
        pygame.draw.rect(screen, FIELD_BG, rect)
        theme.draw_bevel(screen, rect, inset=True)
        if focused:
            pygame.draw.rect(screen, FIELD_FOCUS, rect, 1)
        x = rect.left + 8
        if prefix:
            prefix_label = font.render(prefix, True, theme.PANEL_HEADER)
            screen.blit(prefix_label, prefix_label.get_rect(midleft=(x, rect.centery)))
            x += prefix_label.get_width() + font.size(" ")[0]
        shown = text if text else placeholder
        color = theme.PANEL_TEXT if text else theme.PANEL_TEXT_DIM
        shown = self.graphics._fit_text_with_font(font, shown, rect.right - 8 - x)
        label = font.render(shown, True, color)
        screen.blit(label, label.get_rect(midleft=(x, rect.centery)))
        if focused and (pygame.time.get_ticks() // 500) % 2 == 0:
            x = x + (font.size(text)[0] if text else 0)
            pygame.draw.line(screen, theme.PANEL_TEXT, (x + 1, rect.top + 5), (x + 1, rect.bottom - 6))
        self._buttons.append((rect, on_click))

    def _focus(self, field):
        def action():
            self.focus = field
            self.dropdown_open = False
        return action

    def _pick_type(self, index):
        def action():
            self.type_index = index
            self.dropdown_open = False
        return action

    def _toggle_dropdown(self):
        self.dropdown_open = not self.dropdown_open
        self.focus = None

    def draw(self) -> None:
        self._buttons = []
        if not self.open:
            self.rect = None
            return
        province_obj = self.game.map.get_province_object_by_id(self.province_id)
        if province_obj is None:
            self.close()
            return

        screen = self.graphics.screen
        font = self.graphics.ui_font
        screen_w, screen_h = screen.get_size()
        map_w = screen_w - self.graphics.panel_width
        line_h = font.get_linesize()
        field_h = line_h + 14

        rect = pygame.Rect(0, 0, 560, 430)
        rect.center = (map_w // 2, screen_h // 2)
        self.rect = rect

        dim = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 110))
        screen.blit(dim, (0, 0))
        self._panel(rect)

        # Flag, title and province.
        flag_box = pygame.Rect(rect.left + 18, rect.top + 18, 72, 96)
        theme.draw_section(screen, flag_box)
        flag = self._flag(flag_box.width - 8, flag_box.height - 8)
        if flag is not None:
            screen.blit(flag, flag.get_rect(center=flag_box.center))

        close_rect = pygame.Rect(rect.right - 44, rect.top + 14, 30, 30)
        self._button(close_rect, "X", self.close, accent=CLOSE_ACCENT)

        title_rect = pygame.Rect(flag_box.right + 16, rect.top + 54, 220, field_h)
        theme.draw_header_bar(screen, title_rect, "CREATING A UNIT IN:", font)
        place_rect = pygame.Rect(title_rect.right + 10, title_rect.top, rect.right - 20 - title_rect.right - 10, field_h)
        theme.draw_section(screen, place_rect)
        place = self.title_font.render(self.graphics._fit_text_with_font(self.title_font, self.province_name(), place_rect.width - 12),
                                       True, theme.PANEL_HEADER)
        screen.blit(place, place.get_rect(center=place_rect.center))

        recruits = max(0, int(getattr(province_obj, "province_recruits", 0) or 0))
        info = font.render(f"Recruits available: {recruits:,}", True, theme.PANEL_TEXT_DIM)
        screen.blit(info, (title_rect.left, title_rect.bottom + 8))

        # Fields.
        label_x = rect.left + 110
        field_x = rect.left + 240
        field_w = rect.right - 40 - field_x
        y = flag_box.bottom + 34
        rows = []
        for label in ("Name", "Type", "Target Size"):
            text = font.render(label, True, theme.PANEL_TEXT)
            screen.blit(text, text.get_rect(midleft=(label_x, y + field_h // 2)))
            rows.append(pygame.Rect(field_x, y, field_w, field_h))
            y += field_h + 10
        name_rect, type_rect, target_rect = rows

        prefix = self.game.ordinal(self.game.peek_unit_number(self.game.nation))
        self._field(name_rect, self.name_text, self.default_name(), self.focus == "name", self._focus("name"), prefix=prefix)
        self._field(target_rect, self.target_text, str(DEFAULT_TARGET_SIZE), self.focus == "target", self._focus("target"))

        try:
            target = int(self.target_text)
        except ValueError:
            target = 0
        starting = min(100, recruits, target)
        sim = self.game.simulation
        player = sim.people_manager.get_person(1)
        cost = sim.unit_creation_cost(target, self.type_code())
        have = int(player.influence_points) if player is not None else 0
        affordable = have >= cost
        hint = f"Starts with {starting:,}, fills to {target:,} while quartered at home."
        hint_surface = font.render(self.graphics._fit_text_with_font(font, hint, rect.right - 40 - label_x), True, theme.PANEL_TEXT_DIM)
        screen.blit(hint_surface, (label_x, target_rect.bottom + 8))
        cost_text = f"Costs {cost} influence (you have {have})."
        cost_surface = font.render(cost_text, True, theme.PANEL_TEXT if affordable else ERROR)
        screen.blit(cost_surface, (label_x, target_rect.bottom + 8 + line_h + 2))
        rank_text = f"At full size its commander should be a {rank_name(required_rank(max(0, target)))}."
        rank_surface = font.render(self.graphics._fit_text_with_font(font, rank_text, rect.right - 40 - label_x),
                                   True, theme.PANEL_TEXT_DIM)
        screen.blit(rank_surface, (label_x, target_rect.bottom + 8 + 2 * (line_h + 2)))
        if self.type_code() == MILITIA:
            # Militia at home are fed by home, a ration per man a day.
            farms, town, industry, feeds = province_obj.militia_upkeep()
            eaten = sum(int(getattr(u, "suply_consumption", 0) or 0) for u in self._local_militia(province_obj))
            food_text = (f"Home feeds about {feeds:,} militia a day (farms {farms:,}, town {town:,}, "
                         f"industry {industry:,}); local militia eat {eaten:,}. "
                         f"Food stored: {int(province_obj.food):,}.")
            color = theme.PANEL_TEXT if feeds - eaten >= target else ERROR
            for i, line in enumerate(self._wrap(food_text, font, rect.right - 40 - label_x)):
                surface = font.render(line, True, color)
                screen.blit(surface, (label_x, target_rect.bottom + 8 + (3 + i) * (line_h + 2)))

        create_rect = pygame.Rect(0, 0, 200, field_h + 4)
        create_rect.midbottom = (rect.centerx, rect.bottom - 18)
        self._button(create_rect, f"Create ({cost} IP)", self.submit, accent=CREATE_ACCENT,
                     enabled=recruits > 0 and affordable)
        if self.message:
            message = font.render(self.graphics._fit_text_with_font(font, self.message, rect.width - 40), True, ERROR)
            screen.blit(message, message.get_rect(midbottom=(rect.centerx, create_rect.top - 6)))

        # Type combobox last so its list draws over the fields below it.
        pygame.draw.rect(screen, FIELD_BG, type_rect)
        theme.draw_bevel(screen, type_rect, inset=True)
        label = font.render(self.type_label(), True, theme.PANEL_TEXT)
        screen.blit(label, label.get_rect(midleft=(type_rect.left + 8, type_rect.centery)))
        arrow_x, arrow_y = type_rect.right - 16, type_rect.centery
        pygame.draw.polygon(screen, theme.PANEL_HEADER, [(arrow_x - 5, arrow_y - 3), (arrow_x + 5, arrow_y - 3), (arrow_x, arrow_y + 4)])
        if self.dropdown_open:
            item_h = line_h + 10
            # Picking from the list must win over the fields underneath.
            items = []
            for index, (_code, name) in enumerate(UNIT_TYPES):
                item = pygame.Rect(type_rect.left, type_rect.bottom + index * item_h, type_rect.width, item_h)
                fill = (126, 104, 52) if index == self.type_index else (58, 61, 62)
                pygame.draw.rect(screen, fill, item)
                pygame.draw.rect(screen, theme.PANEL_EDGE_DARK, item, 1)
                text = font.render(name, True, theme.PANEL_TEXT)
                screen.blit(text, text.get_rect(midleft=(item.left + 8, item.centery)))
                items.append((item, self._pick_type(index)))
            self._buttons[:0] = items
        self._buttons.insert(0, (type_rect, self._toggle_dropdown))

    def _local_militia(self, province_obj):
        sim = self.game.simulation
        units = (sim._find_unit_by_id(uid) for uid in getattr(province_obj, "units_in_here", []))
        return [u for u in units if u is not None and u.type == MILITIA and u.location == u.home]

    @staticmethod
    def _wrap(text, font, width):
        lines, line = [], ""
        for word in text.split():
            candidate = f"{line} {word}".strip()
            if font.size(candidate)[0] > width and line:
                lines.append(line)
                line = word
            else:
                line = candidate
        return lines + [line]

    def _flag(self, max_w: int, max_h: int):
        nation = self.game.nation
        cache = getattr(self, "_flag_cache", None)
        if cache is not None and cache[0] == (nation, max_w, max_h):
            return cache[1]
        flag = None
        for path in (f"flags/{nation}.png", f"flags/{nation}.jpg"):
            image = self.graphics.load_image(path)
            if image is not None:
                # Hang the flag upright to fill the tall box. Rotating and then
                # mirroring keeps the emblem in the top-left corner, as on a
                # banner hung vertically.
                if image.get_width() > image.get_height():
                    image = pygame.transform.flip(pygame.transform.rotate(image, -90), True, False)
                flag = self.graphics._get_scaled_surface_to_fit(image, max_w, max_h)
                break
        self._flag_cache = ((nation, max_w, max_h), flag)
        return flag
