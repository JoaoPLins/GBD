"""Logistics window: national supply figures, trains, and the three lists the
player uses to steer the supply planner (units, provinces, open missions).

Units and provinces are listed in priority order. The arrows move a row up or
down; the planner serves rows nearer the top first when trains, logistics
companies or hub stock run short.
"""

import math
from typing import Callable, Optional

import pygame

import uiTheme as theme

TARGET_STEP = 500
PIE_GAP = 2          # px of panel showing between pie slices
ROW_ACCENT_UP = (74, 98, 70)
ROW_ACCENT_DOWN = (104, 90, 62)
CANCEL_ACCENT = (128, 58, 48)
GOOD = (132, 196, 112)
WARN = (226, 180, 86)
BAD = (226, 96, 72)

PERSON_LINK_COLOR = (236, 200, 96)   # as the side panel's linked names (gameGraphics)


class PersonLink(str):
    """A person's name that opens them in the People window when clicked. Use it wherever a
    window takes text (_text, a _list cell); it reads as the plain name everywhere else.
    keep_color: drawn in the colour the caller gives (a column coloured by faction), underlined
    under the mouse; otherwise in the link gold."""

    def __new__(cls, name, person_id, keep_color=False):
        link = super().__new__(cls, name)
        link.person_id = person_id
        link.keep_color = keep_color
        return link


TRAIN_STATUS = {0: "Idle", 1: "Moving", 2: "Stopped", 3: "Loading", 4: "Unloading",
                5: "Maintenance", 6: "Damaged", 7: "Disabled", 8: "Troops"}
PHASE_NAMES = {"to_source": "to pick-up", "loading": "loading", "to_destination": "en route",
               "unloading": "unloading", "returning": "returning"}


class LogisticsWindow:
    def __init__(self, graphics):
        self.graphics = graphics
        self.open = False
        self.rect: Optional[pygame.Rect] = None
        self._buttons: list[tuple[pygame.Rect, Callable[[], None]]] = []
        self._scroll: dict[str, int] = {}
        self._scroll_areas: list[tuple[pygame.Rect, str, int]] = []  # rect, list key, max offset
        self._panel_cache: dict = {}
        self.open_button_rect: Optional[pygame.Rect] = None
        self.title_font = pygame.font.Font(None, max(26, graphics.ui_font.get_linesize() + 8))
        self.message = None              # (ok, text) of the last order given here

    # --- State --------------------------------------------------------------

    @property
    def game(self):
        return self.graphics.game

    def manager(self):
        sim = getattr(self.game, "simulation", None)
        tag = self.graphics.player_nation_tag
        if sim is None or not tag:
            return None
        return sim._get_logistics_manager(tag)

    def toggle(self) -> None:
        """Open or close; only one of the big windows is open at a time."""
        self.open = not self.open
        if self.open:
            for name in ("logistics_window", "industry_window", "politics_window", "people_window", "hq_window",
                         "war_window", "diplomacy_window", "ship_design_window", "naval_battle_window",
                         "economy_window"):
                other = getattr(self.graphics, name, None)
                if other is not None and other is not self:
                    other.close()

    def close(self) -> None:
        self.open = False

    def _province_name(self, province_id) -> str:
        province = self.game.map.get_province_by_id(province_id)
        if province and province.get("name"):
            return str(province.get("name"))
        return f"Prov {province_id}"

    def _player_units(self, manager):
        units = [u for u in (manager._iter_nation_units() or []) if getattr(u, "type", None) != 4]
        by_id = {str(u.id): u for u in units}
        return [by_id[i] for i in manager.priority_order("unit", list(by_id))]

    def _player_provinces(self, manager):
        ids = [entry[0] for entry in manager.provinces]
        return manager.priority_order("province", ids)

    # --- Input --------------------------------------------------------------

    def handle_click(self, sx: int, sy: int) -> bool:
        """Returns True when the click belongs to the window or its open button."""
        if self.open_button_rect is not None and self.open_button_rect.collidepoint(sx, sy):
            self.toggle()
            return True
        if not self.open:
            return False
        for rect, action in self._buttons:
            if rect.collidepoint(sx, sy):
                action()
                return True
        # Clicks anywhere inside the window must not reach the map below.
        return self.rect is not None and self.rect.collidepoint(sx, sy)

    def handle_wheel(self, sx: int, sy: int, rows: int) -> bool:
        if not self.open:
            return False
        for rect, key, max_offset in self._scroll_areas:
            if rect.collidepoint(sx, sy):
                self._scroll[key] = max(0, min(max_offset, self._scroll.get(key, 0) + rows))
                return True
        return self.rect is not None and self.rect.collidepoint(sx, sy)

    # --- Drawing helpers ----------------------------------------------------

    def _panel(self, rect: pygame.Rect) -> None:
        if rect.size not in self._panel_cache:
            self._panel_cache[rect.size] = theme.make_steel_panel(rect.size)
        self.graphics.screen.blit(self._panel_cache[rect.size], rect)

    def _text(self, text, pos, color=theme.PANEL_TEXT, font=None, align="left", width=None):
        font = font or self.graphics.ui_font
        person_id = getattr(text, "person_id", None)
        if person_id and not getattr(text, "keep_color", False):
            color = PERSON_LINK_COLOR
        text = str(text)
        if width is not None:
            text = self.graphics._fit_text_with_font(font, text, width)
        surface = font.render(text, True, color)
        x, y = pos
        if align == "right" and width is not None:
            x = x + width - surface.get_width()
        elif align == "center" and width is not None:
            x = x + (width - surface.get_width()) // 2
        self.graphics.screen.blit(surface, (x, y))
        if person_id:
            rect = surface.get_rect(topleft=(x, y))
            if rect.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.line(self.graphics.screen, color, (rect.left, rect.bottom - 1), (rect.right, rect.bottom - 1))
            links = getattr(self.graphics, "_person_links", None)
            if links is not None:
                links.append((rect, person_id))

    def _button(self, rect, label, action, accent=None, enabled=True):
        theme.draw_button(self.graphics.screen, rect, label, self.graphics.ui_font, enabled=enabled, accent=accent)
        if enabled:
            self._buttons.append((rect, action))

    def _box(self, rect: pygame.Rect, title: str) -> pygame.Rect:
        """Section with a header strip. Returns the content area."""
        line_h = self.graphics.ui_font.get_linesize()
        header = pygame.Rect(rect.left, rect.top, rect.width, line_h + 8)
        theme.draw_header_bar(self.graphics.screen, header, title, self.graphics.ui_font)
        body = pygame.Rect(rect.left, header.bottom + 2, rect.width, rect.bottom - header.bottom - 2)
        theme.draw_section(self.graphics.screen, body)
        return body.inflate(-12, -10)

    def _columns(self, x, widths):
        positions = []
        for w in widths:
            positions.append((x, w))
            x += w
        return positions

    def _list(self, area: pygame.Rect, key: str, headers, widths, rows, aligns=None) -> None:
        """Scrollable table. rows are (cells, colors, row_hook) where row_hook draws extra controls."""
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        row_h = line_h + 8
        aligns = aligns or ["left"] * len(widths)
        cols = self._columns(area.left, widths)
        for (x, w), label, align in zip(cols, headers, aligns):
            if label:
                self._text(label, (x + 2, area.top), theme.PANEL_HEADER, width=w - 4, align=align)
        pygame.draw.line(self.graphics.screen, theme.PANEL_EDGE_LIGHT,
                         (area.left, area.top + line_h + 2), (area.right, area.top + line_h + 2))

        list_rect = pygame.Rect(area.left, area.top + line_h + 6, area.width, area.height - line_h - 6)
        visible = max(1, list_rect.height // row_h)
        max_offset = max(0, len(rows) - visible)
        offset = min(self._scroll.get(key, 0), max_offset)
        self._scroll[key] = offset
        self._scroll_areas.append((list_rect, key, max_offset))

        if not rows:
            self._text("Nothing to show.", (list_rect.left + 4, list_rect.top + 4), theme.PANEL_TEXT_DIM)
            return

        screen = self.graphics.screen
        for i, (cells, colors, hook) in enumerate(rows[offset:offset + visible]):
            y = list_rect.top + i * row_h
            row_rect = pygame.Rect(list_rect.left, y, list_rect.width - 10, row_h - 2)
            if (offset + i) % 2:
                shade = pygame.Surface(row_rect.size, pygame.SRCALPHA)
                shade.fill((255, 255, 255, 14))
                screen.blit(shade, row_rect)
            for (x, w), cell, color, align in zip(cols, cells, colors, aligns):
                if cell is not None:
                    self._text(cell, (x + 2, y + 4), color, width=w - 4, align=align)
            if hook is not None:
                hook(row_rect, cols)

        if max_offset > 0:
            track = pygame.Rect(list_rect.right - 6, list_rect.top, 6, list_rect.height)
            pygame.draw.rect(screen, theme.PANEL_EDGE_DARK, track)
            thumb_h = max(16, track.height * visible // len(rows))
            thumb_y = track.top + (track.height - thumb_h) * offset // max_offset
            pygame.draw.rect(screen, theme.PANEL_HEADER, (track.left, thumb_y, 6, thumb_h))

    def _draw_pie(self, center, radius, slices):
        """slices: [(value, color)]. Drawn clockwise from 12 o'clock with a PIE_GAP gap between slices."""
        screen = self.graphics.screen
        total = sum(value for value, _ in slices)
        if total <= 0:
            pygame.draw.circle(screen, theme.PANEL_EDGE_DARK, center, radius, 2)
            return
        angle = -math.pi / 2
        cx, cy = center
        for value, color in slices:
            sweep = 2 * math.pi * value / total
            if sweep <= 0:
                continue
            steps = max(2, int(sweep * radius / 4))
            points = [center] + [(cx + radius * math.cos(angle + sweep * i / steps),
                                  cy + radius * math.sin(angle + sweep * i / steps)) for i in range(steps + 1)]
            pygame.draw.polygon(screen, color, points)
            angle += sweep
        # Gaps: panel-coloured spokes on every slice edge, so touching colours never blend.
        if len([s for s in slices if s[0] > 0]) > 1:
            angle = -math.pi / 2
            for value, _ in slices:
                end = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
                pygame.draw.line(screen, theme.PANEL_SECTION, center, end, PIE_GAP)
                angle += 2 * math.pi * value / total

    def _arrow_hook(self, manager, kind, item_id, all_ids, rank, total):
        def hook(row_rect, cols):
            x, w = cols[0]
            size = row_rect.height - 2
            up = pygame.Rect(x, row_rect.top + 1, size, size)
            down = pygame.Rect(up.right + 2, row_rect.top + 1, size, size)
            self._button(up, "^", lambda: manager.move_priority(kind, item_id, -1, all_ids),
                         accent=ROW_ACCENT_UP, enabled=rank > 0)
            self._button(down, "v", lambda: manager.move_priority(kind, item_id, 1, all_ids),
                         accent=ROW_ACCENT_DOWN, enabled=rank < total - 1)
        return hook

    # --- Sections -----------------------------------------------------------

    def _draw_stats(self, area, manager):
        units = list(manager._iter_nation_units() or [])
        stock = capacity = 0
        for province_id, _s, _a in manager.provinces:
            province = manager._get_province_object(province_id)
            if province is None:
                continue
            stock += manager._province_suply_value(province)
            capacity += max(0, int(getattr(province, "maxsuply", 0) or 0))
        production = manager._daily_factory_output()
        consumption = sum(max(0, int(getattr(u, "suply_consumption", 0) or 0)) for u in units)
        carried = sum(max(0, int(getattr(u, "suply", 0) or 0)) for u in units)
        net = production - consumption
        days = (stock // consumption) if consumption > 0 else None
        out = sum(1 for u in units if getattr(u, "out_of_supply", False))
        low = sum(1 for u in units if getattr(u, "type", None) != 4 and getattr(u, "suply_consumption", 0)
                  and getattr(u, "suply", 0) < 2 * getattr(u, "suply_consumption", 0) and not getattr(u, "out_of_supply", False))
        trains = [manager._get_train(t) for t in manager.trains]
        trains = [t for t in trains if t is not None]
        busy_trains = sum(1 for t in trains if manager._train_busy(t.id))
        logi = [u for u in units if getattr(u, "type", None) == 4]
        busy_logi = sum(1 for u in logi if manager._logistics_unit_busy(u.id))

        over = stock > capacity
        left = [
            ("Supply in storage", f"{stock:,}", BAD if over else theme.PANEL_TEXT),
            ("Storage capacity", f"{capacity:,}", theme.PANEL_TEXT),
            ("Carried by units", f"{carried:,}", theme.PANEL_TEXT),
            ("Reserves last", f"{days} days" if days is not None else "-", WARN if (days is not None and days < 30) else theme.PANEL_TEXT),
            ("Logistics hubs", f"{len(manager.logistics_hubs)}", theme.PANEL_TEXT),
        ]
        right = [
            ("Production / day", f"{production:,}", theme.PANEL_TEXT),
            ("Consumption / day", f"{consumption:,}", theme.PANEL_TEXT),
            ("Balance / day", f"{net:+,}", GOOD if net >= 0 else BAD),
            ("Trains busy", f"{busy_trains} / {len(trains)}", theme.PANEL_TEXT),
            ("Logistics cos. busy", f"{busy_logi} / {len(logi)}", theme.PANEL_TEXT),
        ]
        line_h = self.graphics.ui_font.get_linesize() + 4
        half = area.width // 2 - 8
        for column, x in ((left, area.left), (right, area.left + half + 16)):
            for i, (label, value, color) in enumerate(column):
                y = area.top + i * line_h
                self._text(label, (x, y), theme.PANEL_TEXT_DIM, width=half * 3 // 5)
                self._text(value, (x + half * 3 // 5, y), color, width=half * 2 // 5, align="right")
        y = area.top + len(left) * line_h + 4
        if out or low:
            parts = []
            if out:
                parts.append(f"{out} unit(s) OUT OF SUPPLY")
            if low:
                parts.append(f"{low} unit(s) running low")
            self._text(", ".join(parts), (area.left, y), BAD if out else WARN, width=area.width)
        if over:
            self._text("Storage over capacity: the excess spoils every day.", (area.left, y + line_h), WARN, width=area.width)

    def _mission_text(self, assignment) -> str:
        if assignment.get("destination_unit_id"):
            target = self._unit_name(assignment.get("destination_unit_id"))
        else:
            target = self._province_name(assignment.get("destination_province_id"))
        return f"{self._province_name(assignment.get('source_province_id'))} > {target}"

    def _unit_name(self, unit_id) -> str:
        unit = self.graphics._find_unit_by_id(unit_id)
        return str(getattr(unit, "name", None) or unit_id)

    def _draw_trains(self, area, manager):
        open_by_train = {}
        for assignment in manager.manual_train_assignments:
            if manager._assignment_is_open(assignment):
                open_by_train.setdefault(assignment.get("train_id"), assignment)
        rows = []
        for train_id in manager.trains:
            train = manager._get_train(train_id)
            if train is None:
                continue
            assignment = open_by_train.get(str(train.id))
            held = getattr(train, "manual_order", False)
            if assignment is not None:
                job = self._mission_text(assignment)
            else:
                job = TRAIN_STATUS.get(getattr(train, "status", 0), "?")
            cargo = f"{getattr(train, 'suply', 0):,}/{getattr(train, 'suplyCapacity', 0):,}"

            def hook(row_rect, cols, train=train, held=held):
                x, w = cols[-1]
                btn = pygame.Rect(x + 2, row_rect.top + 1, w - 4, row_rect.height - 2)
                self._button(btn, "Release", lambda: manager.release_train(train.id), enabled=held)

            rows.append((
                [f"Train {train.id}", self._province_name(getattr(train, "location", 0)),
                 "You" if held else "AI", job, cargo, None],
                [theme.PANEL_TEXT, theme.PANEL_TEXT, WARN if held else theme.PANEL_TEXT_DIM,
                 theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT],
                hook,
            ))
        w = area.width - 10
        widths = [int(w * 0.13), int(w * 0.18), int(w * 0.07), int(w * 0.35), int(w * 0.14)]
        widths.append(w - sum(widths))
        self._list(area, "trains", ["Train", "Location", "By", "Doing", "Cargo", ""], widths, rows,
                   ["left", "left", "left", "left", "right", "left"])

    def _draw_units(self, area, manager):
        units = self._player_units(manager)
        ids = [str(u.id) for u in units]
        rows = []
        for rank, unit in enumerate(units):
            supply = max(0, int(getattr(unit, "suply", 0) or 0))
            carry = max(0, int(getattr(unit, "logistics_value", 0) or 0))
            need = max(0, int(getattr(unit, "suply_consumption", 0) or 0))
            days = supply // need if need else None
            if getattr(unit, "out_of_supply", False) or supply <= 0:
                color = BAD
            elif days is not None and days < 2:
                color = WARN
            else:
                color = theme.PANEL_TEXT
            incoming = "+" if manager._has_open_delivery_for_unit(unit.id) else ""
            armed, men, short = self._armed(manager, unit)
            rows.append((
                [None, str(rank + 1), getattr(unit, "name", unit.id), self._province_name(unit.location),
                 f"{supply:,}/{carry:,}", ("-" if days is None else f"{days}d") + incoming,
                 "-" if men is None or armed >= men else f"{men - armed:,}", None],
                [None, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, color, color,
                 WARN if short else theme.PANEL_TEXT, None],
                self._unit_row_hook(manager, unit, ids, rank, len(units), short),
            ))
        w = area.width - 10
        widths = [44, 24, int((w - 68) * 0.25), int((w - 68) * 0.11), int((w - 68) * 0.20), int((w - 68) * 0.10),
                  int((w - 68) * 0.18)]
        widths.append(w - sum(widths))
        self._list(area, "units", ["", "#", "Unit", "Location", "Supply", "Days", "Unarmed", ""], widths, rows,
                   ["left", "right", "left", "left", "right", "right", "right", "left"])

    def _armed(self, manager, unit):
        """(men armed, men, short of rifles or guns) for a unit that draws weapons, else (0, None, False)."""
        combat = getattr(self.game.simulation, "combat", None)
        if combat is None or not hasattr(manager, "_unit_shortfall"):
            return 0, None, False
        from combat import ARMED_TYPES
        if getattr(unit, "type", None) not in ARMED_TYPES:
            return 0, None, False
        men = int(getattr(unit, "soldiers", 0) or 0)
        return combat.armed_men(unit), men, bool(manager._unit_shortfall(unit))

    def _unit_row_hook(self, manager, unit, ids, rank, total, short):
        arrows = self._arrow_hook(manager, "unit", unit.id, ids, rank, total)

        def hook(row_rect, cols):
            arrows(row_rect, cols)
            if short:
                x, w = cols[-1]
                self._button(pygame.Rect(x + 2, row_rect.top + 1, w - 4, row_rect.height - 2), "Arm",
                             lambda: self.send_weapons(manager, unit), accent=ROW_ACCENT_UP)
        return hook

    def change_target(self, province, steps) -> None:
        """- and + on a province's target supply: raising it costs AP and IP (simulation)."""
        sim = self.game.simulation
        with sim._state_lock:
            self.message = sim.change_province_target(province.province_id, "suply", steps)

    def send_weapons(self, manager, unit) -> None:
        """Order the best weapons we have for what the unit lacks (rifles first, then guns)."""
        sim = self.game.simulation
        with sim._state_lock:
            result = (False, f"{unit.name} lacks nothing.")
            for kind in sorted(manager._unit_shortfall(unit)):
                result = manager.order_weapons(unit.id, kind)
                if result[0]:
                    break
        self.message = result

    def _draw_provinces(self, area, manager):
        ids = self._player_provinces(manager)
        rows = []
        for rank, province_id in enumerate(ids):
            province = manager._get_province_object(province_id)
            if province is None:
                continue
            stock = manager._province_suply_value(province)
            capacity = max(0, int(getattr(province, "maxsuply", 0) or 0))
            target = max(0, int(getattr(province, "target_suply", 0) or 0))
            if capacity and stock > capacity:
                color = WARN
            elif target and stock < target:
                color = BAD
            else:
                color = theme.PANEL_TEXT
            hub = "Hub" if province_id in manager.logistics_hubs else ""
            arrows = self._arrow_hook(manager, "province", province_id, ids, rank, len(ids))

            def hook(row_rect, cols, province=province, arrows=arrows):
                arrows(row_rect, cols)
                x, w = cols[-1]
                size = row_rect.height - 2
                minus = pygame.Rect(x + 2, row_rect.top + 1, size, size)
                plus = pygame.Rect(minus.right + 2, row_rect.top + 1, size, size)
                current = max(0, int(getattr(province, "target_suply", 0) or 0))
                self._button(minus, "-", lambda: self.change_target(province, -1), enabled=current > 0)
                self._button(plus, "+", lambda: self.change_target(province, 1))

            rows.append((
                [None, str(rank + 1), self._province_name(province_id), hub, f"{stock:,}/{capacity:,}",
                 f"{target:,}" if target else "-", None],
                [None, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT, theme.PANEL_HEADER, color, theme.PANEL_TEXT, None],
                hook,
            ))
        w = area.width - 10
        rest = w - 44 - 24 - 50
        widths = [44, 24, int(rest * 0.36), int(rest * 0.12), int(rest * 0.32), int(rest * 0.20)]
        widths.append(w - sum(widths))
        self._list(area, "provinces", ["", "#", "Province", "", "Stock", "Target", ""], widths, rows,
                   ["left", "right", "left", "left", "right", "right", "left"])

    def _draw_missions(self, area, manager):
        rows = []
        for assignment in manager.open_assignments():
            if assignment.get("train_id") is not None:
                vehicle = f"Train {assignment.get('train_id')}"
            elif assignment.get("tf_id") is not None:
                navy = getattr(self.game.simulation, "navy", None)
                tf = navy.task_forces.get(assignment["tf_id"]) if navy is not None else None
                vehicle = tf.name if tf is not None else assignment["tf_id"]
            else:
                vehicle = self._unit_name(assignment.get("logistics_unit_id"))
            by_player = assignment.get("created_by") == "player"
            amount = f"{assignment.get('delivered_amount', 0):,}/{assignment.get('target_amount', 0):,}"
            if assignment.get("ammo_target"):
                ammo = f"{assignment.get('ammo_delivered', 0):,}/{assignment.get('ammo_target', 0):,} ammo"
                amount = ammo if not assignment.get("target_amount") else f"{amount} + {ammo}"
            loaded = sum((assignment.get("equipment_loaded") or {}).values())
            pieces = loaded or sum((assignment.get("equipment_target") or {}).values())
            if pieces:
                delivered = sum((assignment.get("equipment_delivered") or {}).values())
                arms = f"{delivered:,}/{pieces:,} weapons"
                amount = (arms if not assignment.get("target_amount") and not assignment.get("ammo_target")
                          else f"{amount} + {arms}")
            phase = PHASE_NAMES.get(assignment.get("phase"), str(assignment.get("phase", "")))
            assignment_id = assignment.get("assignment_id")

            def hook(row_rect, cols, assignment_id=assignment_id):
                x, w = cols[-1]
                btn = pygame.Rect(x + 2, row_rect.top + 1, w - 4, row_rect.height - 2)
                self._button(btn, "X", lambda: manager.cancel_assignment(assignment_id), accent=CANCEL_ACCENT)

            rows.append((
                [vehicle, self._mission_text(assignment), amount, phase, "You" if by_player else "AI", None],
                [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM,
                 WARN if by_player else theme.PANEL_TEXT_DIM, None],
                hook,
            ))
        w = area.width - 10
        rest = w - 26
        widths = [int(rest * 0.22), int(rest * 0.34), int(rest * 0.18), int(rest * 0.16)]
        widths.append(rest - sum(widths))
        widths.append(26)
        self._list(area, "missions", ["Vehicle", "Route", "Delivered", "Phase", "By", ""], widths, rows,
                   ["left", "left", "right", "center", "left", "left"])

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """Small "Logistics" button in the top-left corner of the map."""
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        strip = pygame.Rect(0, 0, font.size("Logistics (L)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Logistics (L)", font,
                          accent=(126, 104, 52) if self.open else (70, 84, 104))

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        manager = self.manager()
        if manager is None:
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

        title = self.title_font.render("Logistics", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        hint = ("Higher in a list = served first when transport or stock runs short.  Raising a target "
                "costs 0.1 AP and 2 IP a step.  Wheel scrolls a list.")
        hint_color = theme.PANEL_TEXT_DIM
        if self.message is not None:
            hint, hint_color = self.message[1], (GOOD if self.message[0] else BAD)
        self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), hint_color,
                   width=rect.width - title.get_width() - 140)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        top_h = int(inner.height * 0.30)
        stats_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.40), top_h)
        trains_rect = pygame.Rect(stats_rect.right + pad, inner.top, inner.right - stats_rect.right - pad, top_h)
        col_w = (inner.width - 2 * pad) // 3
        bottom_top = inner.top + top_h + pad
        bottom_h = inner.bottom - bottom_top
        units_rect = pygame.Rect(inner.left, bottom_top, col_w, bottom_h)
        provinces_rect = pygame.Rect(units_rect.right + pad, bottom_top, col_w, bottom_h)
        missions_rect = pygame.Rect(provinces_rect.right + pad, bottom_top, inner.right - provinces_rect.right - pad, bottom_h)

        self._draw_stats(self._box(stats_rect, "National supply"), manager)
        self._draw_trains(self._box(trains_rect, "Trains"), manager)
        self._draw_units(self._box(units_rect, "Units - supply priority"), manager)
        self._draw_provinces(self._box(provinces_rect, "Provinces - supply priority"), manager)
        self._draw_missions(self._box(missions_rect, "Supply missions"), manager)
