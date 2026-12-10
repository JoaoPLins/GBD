"""Industry window: the player's provinces, their buildings, and the military
production mix of the selected province.

Each province splits its military industry output between ammo and the
equipment in equipment.csv. The -/+ buttons move an equipment's share by 10%;
ammo always takes whatever share is left.
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, ROW_ACCENT_UP, ROW_ACCENT_DOWN, GOOD, WARN
from provinces import CIVIL_INDUSTRY_SUPLY

SHARE_STEP = 10
SELECTED_ROW = (126, 104, 52)


class IndustryWindow(LogisticsWindow):
    """Reuses the logistics window's panel, list and button drawing."""

    def __init__(self, graphics):
        super().__init__(graphics)
        self.selected_province_id = None

    # --- State --------------------------------------------------------------

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def player_provinces(self):
        """Provinces the player controls that have at least one building, by name."""
        tag = self.graphics.player_nation_tag
        if not tag:
            return []
        provinces = [p for p in self.game.map.provinceObjects
                     if p.controller == tag and not p.iswater and p.buildings]
        return sorted(provinces, key=lambda p: (-p.military_output_points(), str(p.name)))

    def selected_province(self, provinces):
        by_id = {p.province_id: p for p in provinces}
        if self.selected_province_id not in by_id:
            self.selected_province_id = provinces[0].province_id if provinces else None
        return by_id.get(self.selected_province_id)

    def select(self, province_id) -> None:
        self.selected_province_id = province_id
        self._scroll["buildings"] = 0
        self._scroll["mix"] = 0

    def change_share(self, province, equipment_id, delta) -> None:
        current = province.equipment_production.get(equipment_id, 0)
        sim = self.simulation()
        if sim is not None:
            sim.set_equipment_production(province.province_id, equipment_id, current + delta)
        else:
            province.set_equipment_production(equipment_id, current + delta)

    def toggle(self) -> None:
        self.open = not self.open
        if self.open:
            self.graphics.logistics_window.close()

    # --- Sections -----------------------------------------------------------

    def _equipment_text(self, stock):
        types = getattr(self.game, "equipment_types", {}) or {}
        parts = []
        for equipment_id, count in sorted(stock.items()):
            item = types.get(equipment_id)
            parts.append(f"{count:,} {item.name if item else f'#{equipment_id}'}")
        return ", ".join(parts) if parts else "-"

    def _draw_provinces(self, area, provinces, selected):
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 34 - 14, font_w * 6, font_w * 8, font_w * 10, font_w * 10]
        rows = []
        for province in provinces:
            is_selected = selected is not None and province.province_id == selected.province_id
            factories = sum(1 for b in province.buildings if b.building_type == 7)
            color = theme.PANEL_HEADER if is_selected else theme.PANEL_TEXT

            def hook(row_rect, cols, province=province, is_selected=is_selected):
                if is_selected:
                    pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                self._buttons.append((row_rect, lambda: self.select(province.province_id)))

            rows.append(([str(province.name), str(len(province.buildings)), str(factories),
                          f"{int(province.suply):,}", f"{int(province.ammo):,}"],
                         [color, theme.PANEL_TEXT, GOOD if factories else theme.PANEL_TEXT_DIM,
                          theme.PANEL_TEXT, theme.PANEL_TEXT], hook))
        self._list(area, "provinces", ["Province", "Bldg", "Mil.ind", "Supply", "Ammo"], widths, rows,
                   ["left", "right", "right", "right", "right"])

    def _building_output(self, building, province):
        factor = building.production_factor()
        if building.building_type == 3:
            return f"{int(CIVIL_INDUSTRY_SUPLY * factor):,} supply"
        if building.building_type == 4:
            return f"{int(50 * factor):,} food"
        if building.building_type == 7:
            return f"{building.military_output_points():,} pts"
        if building.building_type == 8:
            return f"{int(500 * factor):,} fuel"
        return "-"

    def _draw_buildings(self, area, province):
        if province is None:
            self._text("Select a province.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [font_w * 18, font_w * 5, font_w * 6, font_w * 14, font_w * 8, font_w * 2]
        widths.append(area.width - sum(widths))
        rows = []
        for building in province.buildings:
            efficiency = int(building.production)
            stored = []
            if building.ammo_storage:
                stored.append(f"{int(building.ammo_storage):,} ammo")
            if building.suply_storage:
                stored.append(f"{int(building.suply_storage):,} supply")
            if building.equipment:
                stored.append(self._equipment_text(building.equipment))
            rows.append(([building.name, str(building.building_level), f"{efficiency}%",
                          self._building_output(building, province), f"{int(building.health)}%",
                          None, "; ".join(stored) or "-"],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD if efficiency >= 80 else WARN,
                          theme.PANEL_TEXT, theme.PANEL_TEXT, None, theme.PANEL_TEXT_DIM], None))
        self._list(area, "buildings", ["Building", "Lvl", "Eff.", "Output/day", "Health", "", "Stored"], widths, rows,
                   ["left", "right", "right", "right", "right", "left", "left"])

    def _draw_mix(self, area, province):
        if province is None:
            return
        points = province.military_output_points()
        types = getattr(self.game, "equipment_types", {}) or {}
        sim = self.simulation()
        producible = sim.producible_equipment(province.controller) if sim is not None else list(types.values())
        # Equipment already on the line stays listed even if it could no longer be chosen.
        listed = {item.id: item for item in producible}
        for equipment_id in province.equipment_production:
            if equipment_id in types:
                listed.setdefault(equipment_id, types[equipment_id])

        line_h = self.graphics.ui_font.get_linesize()
        if points <= 0:
            self._text("No military industry here: nothing to produce.", (area.left + 4, area.top + 4),
                       theme.PANEL_TEXT_DIM)
            return
        self._text(f"{points:,} military industry points per day.  Ammo takes the share left over.",
                   (area.left + 4, area.top), theme.PANEL_TEXT_DIM, width=area.width - 8)
        area = pygame.Rect(area.left, area.top + line_h + 6, area.width, area.height - line_h - 6)

        estimate = province.daily_production_estimate(types)
        font_w = self.graphics.ui_font.size("0")[0]
        row_h = line_h + 8
        widths = [row_h * 2 + 8, area.width - font_w * 42 - row_h * 2 - 22, font_w * 7, font_w * 8, font_w * 13, font_w * 14]
        ammo_pct = province.ammo_production_percent
        rows = [([None, "Ammunition", f"{ammo_pct}%", "-", f"{estimate['ammo']:,}/day", "-"],
                 [theme.PANEL_TEXT, theme.PANEL_HEADER, theme.PANEL_HEADER, theme.PANEL_TEXT,
                  GOOD if estimate["ammo"] else theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM], None)]
        for item in sorted(listed.values(), key=lambda e: e.id):
            share = province.equipment_production.get(item.id, 0)
            per_day = estimate["equipment"].get(item.id, 0)
            per_day_text = f"{per_day:,.1f}/day" if per_day < 10 else f"{int(per_day):,}/day"
            if per_day and per_day < 1:
                per_day_text = f"1 per {1 / per_day:,.0f} days"
            in_stock = province.equipment.get(item.id, 0)

            def hook(row_rect, cols, item=item, share=share):
                x, _ = cols[0]
                size = row_rect.height - 2
                minus = pygame.Rect(x, row_rect.top + 1, size, size)
                plus = pygame.Rect(minus.right + 2, row_rect.top + 1, size, size)
                self._button(minus, "-", lambda: self.change_share(province, item.id, -SHARE_STEP),
                             accent=ROW_ACCENT_DOWN, enabled=share > 0)
                self._button(plus, "+", lambda: self.change_share(province, item.id, SHARE_STEP),
                             accent=ROW_ACCENT_UP, enabled=ammo_pct > 0)

            rows.append(([None, f"{item.name} ({item.type_name})", f"{share}%", f"{item.cost:,}",
                          per_day_text if share else "-", f"{in_stock:,}"],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD if share else theme.PANEL_TEXT_DIM,
                          theme.PANEL_TEXT_DIM, GOOD if share else theme.PANEL_TEXT_DIM, theme.PANEL_TEXT], hook))
        self._list(area, "mix", ["", "Product", "Share", "Cost", "Est. output", "Stored here"], widths, rows,
                   ["left", "left", "right", "right", "right", "right"])

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """"Industry" button beside the "Logistics" one."""
        logistics_button = self.graphics.logistics_window.open_button_rect
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (logistics_button.right + 5) if logistics_button is not None else 0
        strip = pygame.Rect(left, 0, font.size("Industry (I)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Industry (I)", font,
                          accent=(126, 104, 52) if self.open else (70, 84, 104))

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        if not self.graphics.player_nation_tag:
            self.open = False
            return

        screen = self.graphics.screen
        screen_w, screen_h = screen.get_size()
        map_w = screen_w - self.graphics.panel_width
        bar_h = self.graphics.ui_font.get_linesize() + 14
        rect = pygame.Rect(16, bar_h + 8, map_w - 32, screen_h - bar_h - 24)
        self.rect = rect

        dim = pygame.Surface((map_w, screen_h), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 90))
        screen.blit(dim, (0, 0))
        self._panel(rect)

        title = self.title_font.render("Industry", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        hint = "Click a province to see its buildings and set what its military industry makes."
        self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                   width=rect.width - title.get_width() - 140)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        provinces = self.player_provinces()
        selected = self.selected_province(provinces)

        list_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.38), inner.height)
        right = pygame.Rect(list_rect.right + pad, inner.top, inner.right - list_rect.right - pad, inner.height)
        buildings_rect = pygame.Rect(right.left, right.top, right.width, int(right.height * 0.48))
        mix_rect = pygame.Rect(right.left, buildings_rect.bottom + pad, right.width,
                               right.bottom - buildings_rect.bottom - pad)

        name = str(selected.name) if selected is not None else "-"
        self._draw_provinces(self._box(list_rect, f"Provinces ({len(provinces)})"), provinces, selected)
        self._draw_buildings(self._box(buildings_rect, f"Buildings - {name}"), selected)
        self._draw_mix(self._box(mix_rect, f"Military production - {name}"), selected)
