"""Port window: opens on a click on a port's anchor marker.

Top: the ships lying in the port, ours and (where we can see them) others', with their crew,
state and what they can carry. Tick our free ships, pick a mission and form a task force.
Bottom: the task forces in the port; "Select" picks one on the map (right click then sails
it), "Disband" turns its ships back into the port's ships.
"""
import pygame

import uiTheme as theme
import navy as naval
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, WARN, BAD

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)


class PortWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.port = None
        self.picked = []             # ship ids ticked for a new task force
        self.mission = None
        self.message = ""
        self.message_ok = True

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def navy(self):
        sim = self.simulation()
        return getattr(sim, "navy", None) if sim is not None else None

    def open_port(self, port) -> None:
        if self.port != port:
            self.picked, self.mission, self.message = [], None, ""
        self.port = port
        self.open = True

    def close(self) -> None:
        self.open = False

    def toggle(self) -> None:
        self.open = not self.open and self.port is not None

    # --- Actions -------------------------------------------------------------

    def _ours(self, ship):
        return self.navy().player_commands(ship)

    def _free(self, ship):
        return self._ours(ship) and not ship.tf_id and ship.status == naval.DOCKED

    def toggle_ship(self, ship_id):
        if ship_id in self.picked:
            self.picked.remove(ship_id)
        else:
            self.picked.append(ship_id)

    def pick_all(self, ships):
        free = [s.id for s in ships if self._free(s)]
        self.picked = [] if set(free) <= set(self.picked) else free

    def pick_mission(self, key):
        self.mission = key

    def form(self):
        sim = self.simulation()
        with sim.state_lock:
            tf, text = self.navy().form_task_force(self.picked, self.mission)
        self.message, self.message_ok = text, tf is not None
        if tf is not None:
            self.picked = []

    def select(self, tf_id):
        game = self.game
        game.tf_selected = tf_id
        game.unit_selected = 0
        game.unit_multi_selected = []
        game.train_selected = None
        self.close()

    def disband(self, tf_id):
        sim = self.simulation()
        with sim.state_lock:
            ok, text = self.navy().disband(tf_id)
        self.message, self.message_ok = text, ok
        if ok and str(getattr(self.game, "tf_selected", "")) == str(tf_id):
            self.game.tf_selected = None

    # --- Drawing -------------------------------------------------------------

    def draw_open_button(self) -> None:
        self.open_button_rect = None

    def _visible(self, ship):
        graphics = self.graphics
        return graphics._ship_visible(ship) if hasattr(graphics, "_ship_visible") else True

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        navy = self.navy()
        if not self.open or navy is None or self.port is None:
            self.rect = None
            self.open = False
            return
        screen = self.graphics.screen
        screen_w, screen_h = screen.get_size()
        map_w = screen_w - self.graphics.panel_width
        bar_h = self.graphics.ui_font.get_linesize() + 14
        line_h = self.graphics.ui_font.get_linesize()
        width = min(820, map_w - 32)
        height = min(600, screen_h - bar_h - 60)
        rect = pygame.Rect(16, bar_h + 40, width, height)
        self.rect = rect
        self._panel(rect)

        port = self.port
        owner = navy.port_owner(port)
        title = self.title_font.render(f"Port of {navy.province_name(port)}", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)
        tag = self.graphics.player_nation_tag
        standing = navy.port_standing(tag, port) if tag else naval.HOME
        color = GOOD if standing in (naval.HOME, naval.ALLIED) else BAD if standing == naval.ENEMY else WARN
        note = f"held by {owner}  -  {naval.STANDING_LABELS[standing]}"
        if standing in (naval.HOME, naval.ALLIED):
            note += ": ships repair here"
        self._text(note, (rect.left + 24 + title.get_width(), rect.top + 14), color,
                   width=quit_rect.left - rect.left - 40 - title.get_width())

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        ships = [s for s in navy.docked_at(port) if self._visible(s)]
        self.picked = [i for i in self.picked if i in navy.ships and self._free(navy.ships[i])]
        ships_h = int(inner.height * 0.46)
        self._draw_ships(pygame.Rect(inner.left, inner.top, inner.width, ships_h), ships)
        form_h = line_h * 3 + 52
        form = pygame.Rect(inner.left, inner.top + ships_h + pad, inner.width, form_h)
        self._draw_form(form, navy, ships)
        tfs = pygame.Rect(inner.left, form.bottom + pad, inner.width, inner.bottom - form.bottom - pad)
        self._draw_task_forces(tfs, navy)

    def _draw_ships(self, rect, ships):
        navy = self.navy()
        area = self._box(rect, f"Ships in port ({len(ships)})")
        line_h = self.graphics.ui_font.get_linesize()
        fractions = [0.04, 0.20, 0.15, 0.12, 0.06, 0.06, 0.06, 0.09, 0.09]
        widths = [int(area.width * f) for f in fractions]
        widths.append(area.width - sum(widths))
        rows = []
        for ship in ships:
            ours = self._ours(ship)
            free = self._free(ship)
            if ship.status == naval.INTERNED:
                where, where_color = f"interned by {ship.interned_by}", BAD
            elif ship.tf_id:
                tf = navy.task_forces.get(ship.tf_id)
                where, where_color = (tf.name if tf else "-"), theme.PANEL_TEXT
            else:
                where, where_color = "in port", theme.PANEL_TEXT_DIM
            if not ours:
                where = f"{ship.nation}, {where}"
            if ship.kind == naval.TROOP_SHIP:
                carry = f"{ship.troopCapacity - ship.crew} men"
            elif ship.kind == naval.CARGO_SHIP:
                carry = f"{ship.cargocapacity} t"
            else:
                carry = f"{ship.guns} guns"
            crew_color = BAD if ship.current_crew < ship.neededCrew else (
                WARN if ship.current_crew < ship.crew else theme.PANEL_TEXT)
            hull_color = GOOD if ship.hull >= 90 else WARN if ship.hull >= 50 else BAD
            if ship.issailboat:
                fuel, fuel_color = "sails", theme.PANEL_TEXT_DIM
            else:
                share = ship.fuel / ship.fuelCapacity if ship.fuelCapacity else 0
                fuel = f"{ship.fuel:.0f}/{ship.fuelCapacity}"
                fuel_color = theme.PANEL_TEXT_DIM if share >= 0.5 else WARN if share >= 0.2 else BAD
            name_color = theme.PANEL_TEXT if ours else theme.PANEL_TEXT_DIM

            def hook(row_rect, cols, ship=ship, free=free):
                if not free:
                    return
                x, w = cols[0]
                box = pygame.Rect(x + 2, row_rect.top + 2, min(w - 4, row_rect.height - 4), row_rect.height - 4)
                ticked = ship.id in self.picked
                self._button(box, "x" if ticked else "", lambda i=ship.id: self.toggle_ship(i),
                             accent=TAB_ON if ticked else TAB_ACCENT)

            rows.append(([None, ship.name, ship.kind_label(), f"{ship.current_crew}/{ship.crew} ({ship.neededCrew})",
                          str(ship.hull), str(ship.engine), str(ship.supply), fuel, carry, where],
                         [None, name_color, theme.PANEL_TEXT_DIM, crew_color, hull_color, theme.PANEL_TEXT_DIM,
                          theme.PANEL_TEXT_DIM, fuel_color, theme.PANEL_TEXT_DIM, where_color], hook))
        self._list(area, f"port_ships_{self.port}", ["", "Ship", "Type", "Crew (min)", "Hull", "Eng", "Food",
                                                   "Coal", "Carries", "Where"], widths, rows)

    def _draw_form(self, rect, navy, ships):
        area = self._box(rect, "Form a task force")
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        x, y = area.left, area.top
        free = [s for s in ships if self._free(s)]
        label = "All" if not free or not set(s.id for s in free) <= set(self.picked) else "None"
        self._button(pygame.Rect(x, y, 56, line_h + 6), label, lambda: self.pick_all(ships), accent=TAB_ACCENT,
                     enabled=bool(free))
        x += 64
        for key in naval.MISSION_ORDER:
            text = naval.MISSIONS[key]["label"]
            w = font.size(text)[0] + 18
            if x + w > area.right:
                break
            self._button(pygame.Rect(x, y, w, line_h + 6), text, lambda k=key: self.pick_mission(k),
                         accent=TAB_ON if key == self.mission else TAB_ACCENT)
            x += w + 6
        y += line_h + 12
        picked = [navy.ships[i] for i in self.picked if i in navy.ships]
        if self.mission:
            ok, why = navy.mission_check(self.mission, picked)
            info = naval.MISSIONS[self.mission]["text"]
            if picked:
                info += f"  {len(picked)} ships picked." + (f"  {why}" if why else "")
        else:
            ok, info = False, "Tick the ships, then pick a mission." if free else "No free ships of ours here."
        self._text(info, (area.left, y), theme.PANEL_TEXT if ok else theme.PANEL_TEXT_DIM, width=area.width - 170)
        self._button(pygame.Rect(area.right - 160, y - 4, 160, line_h + 8), "Form task force", self.form,
                     accent=TAB_ON, enabled=ok)
        y += line_h + 8
        if self.message:
            self._text(self.message, (area.left, y), GOOD if self.message_ok else BAD, width=area.width)

    def _draw_task_forces(self, rect, navy):
        tfs = [t for t in navy.task_forces_at(self.port) if navy.player_commands(t)]
        area = self._box(rect, f"Our task forces in port ({len(tfs)})")
        fractions = [0.10, 0.20, 0.08, 0.32]
        widths = [int(area.width * f) for f in fractions]
        widths.append(area.width - sum(widths))
        rows = []
        for tf in tfs:
            names = ", ".join(s.name for s in navy.tf_ships(tf))

            def hook(row_rect, cols, tf=tf):
                x, w = cols[-1]
                half = (w - 8) // 2
                self._button(pygame.Rect(x + 2, row_rect.top + 1, half, row_rect.height - 2), "Select",
                             lambda i=tf.id: self.select(i), accent=TAB_ON)
                self._button(pygame.Rect(x + 6 + half, row_rect.top + 1, half, row_rect.height - 2), "Disband",
                             lambda i=tf.id: self.disband(i), accent=CANCEL_ACCENT)

            rows.append(([tf.name, tf.mission_label(), str(len(tf.ship_ids)), names, None],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, None], hook))
        self._list(area, f"port_tfs_{self.port}", ["Task force", "Mission", "#", "Ships", ""], widths, rows)
