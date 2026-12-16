"""The Navy window's Task forces tab: every task force of our navy in one list.

Picking a row selects that task force (the side panel shows it, as a click on its
marker would) and shows it here with its ships. "Go to" pans the map to it and
closes the window; "Disband" breaks it up when it lies at a berth.
"""

import pygame

import uiTheme as theme
from logisticsWindow import PersonLink, CANCEL_ACCENT, GOOD, WARN, BAD

ROW_PICKED = (126, 104, 52)
GO_ACCENT = (74, 98, 70)


class NavyTaskForcesMixin:
    """Mixed into ShipDesignWindow (the Navy window), which provides navy(), _ours() and the drawing helpers."""

    # --- State -------------------------------------------------------------------------------

    def our_task_forces(self):
        navy = self.navy()
        ours = self._ours()
        if navy is None or ours is None:
            return []
        forces = [tf for tf in navy.task_forces.values()
                  if navy._root(tf.nation) == ours and tf.mission != "trade"]   # merchants are their owners'
        return sorted(forces, key=lambda tf: (tf.number, tf.id))

    def picked_task_force(self):
        navy = self.navy()
        tf_id = getattr(self.game, "tf_selected", None)
        tf = navy.task_forces.get(str(tf_id)) if (navy is not None and tf_id is not None) else None
        return tf if tf is not None and tf in self.our_task_forces() else None

    # --- Actions -----------------------------------------------------------------------------

    def pick_task_force(self, tf_id):
        """Select it the way a click on its map marker does."""
        navy = self.navy()
        tf = navy.task_forces.get(str(tf_id)) if navy is not None else None
        if tf is None:
            return
        game = self.game
        game.tf_selected = tf.id
        game.train_selected = None
        game.unit_selected = 0
        game.unit_multi_selected = []
        game.province_selected = tf.location
        self.tf_message = None

    def go_to_task_force(self, tf_id):
        self.pick_task_force(tf_id)
        tf = self.picked_task_force()
        if tf is not None:
            self.graphics.pan_to_province(tf.location)
            self.close()

    def disband_task_force(self, tf_id):
        sim = self.simulation()
        with sim.state_lock:
            self.tf_message = self.navy().disband(tf_id)
        if self.tf_message[0] and str(getattr(self.game, "tf_selected", None)) == str(tf_id):
            self.game.tf_selected = None

    # --- Drawing -----------------------------------------------------------------------------

    def _tf_where(self, navy, tf):
        place = navy.province_name(tf.location)
        return f"At sea off {place}" if navy.is_water(tf.location) else f"In port, {place}"

    def _draw_task_forces_tab(self, inner):
        navy = self.navy()
        forces = self.our_task_forces()
        picked = self.picked_task_force()
        line_h = self.graphics.ui_font.get_linesize()

        ours, control_text = navy.navy_control_text(self._ours())
        self._text(control_text, (inner.left, inner.top + 3), GOOD if ours else BAD, width=inner.width)
        top = inner.top + line_h + 14
        list_rect = pygame.Rect(inner.left, top, int(inner.width * 0.56), inner.bottom - top)
        card_rect = pygame.Rect(list_rect.right + 12, top, inner.right - list_rect.right - 12, inner.bottom - top)
        self._draw_tf_list(self._box(list_rect, f"Task forces ({len(forces)})"), navy, forces, picked)
        self._draw_tf_card(self._box(card_rect, picked.name if picked else "Task force"), navy, picked)

    def _draw_tf_list(self, area, navy, forces, picked):
        rows = []
        for tf in forces:
            chosen = picked is not None and tf.id == picked.id
            ships = navy.tf_ships(tf)
            in_battle = navy.battle_of(tf) is not None
            status = "IN BATTLE" if in_battle else tf.label()

            def hook(row_rect, cols, tf=tf, chosen=chosen):
                if chosen:
                    pygame.draw.rect(self.graphics.screen, ROW_PICKED, row_rect, 1)
                self._buttons.append((row_rect, lambda: self.pick_task_force(tf.id)))

            rows.append((
                [tf.name, tf.mission_label(), self._tf_where(navy, tf), status, str(len(ships)),
                 PersonLink(navy.person_name(navy.commander_id(tf)), navy.commander_id(tf))],
                [theme.PANEL_HEADER if chosen else theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM,
                 BAD if in_battle else (WARN if tf.out_of_fuel else theme.PANEL_TEXT), theme.PANEL_TEXT,
                 theme.PANEL_TEXT_DIM],
                hook,
            ))
        w = area.width - 10
        widths = [int(w * f) for f in (0.10, 0.17, 0.25, 0.14, 0.07)]
        widths.append(w - sum(widths))
        if not rows:
            self._text("No task forces. Form one in a port's window (click an anchor on the map).",
                       (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM, width=area.width - 8)
            return
        self._list(area, "navy_task_forces", ["Name", "Mission", "Where", "Status", "Ships", "Commander"],
                   widths, rows, ["left", "left", "left", "left", "center", "left"])

    def _draw_tf_card(self, area, navy, tf):
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        if tf is None:
            self._text("Pick a task force from the list.", (area.left, area.top), theme.PANEL_TEXT_DIM, width=area.width)
            return
        x, y = area.left, area.top
        self._text(f"{tf.mission_label()}  -  {self._tf_where(navy, tf)}", (x, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        self.graphics._draw_person_link("Commander: ", navy.commander_id(tf), navy.person_name(navy.commander_id(tf)),
                                        x, y, area.width)
        y += line_h
        battle = navy.battle_of(tf)
        status = f"IN BATTLE ({battle.hours} h)" if battle is not None else tf.label()
        self._text(f"Status: {status}", (x, y), BAD if battle is not None else theme.PANEL_TEXT, width=area.width)
        y += line_h
        info = navy.route_info(tf)
        if info is not None:
            self._text(f"Bound for {navy.province_name(info[0][-1])}: {info[1]} h", (x, y), theme.PANEL_TEXT,
                       width=area.width)
            y += line_h
        self._text(f"Speed {navy.tf_speed(tf):.0f} kn   Draft {navy.tf_draft(tf):g} m", (x, y), theme.PANEL_TEXT,
                   width=area.width)
        y += line_h
        reach, idle = navy.range_hours(tf), navy.idle_hours(tf)
        coal = ("Coal: sails" if reach is None else
                f"Coal for {reach:.0f} h at {navy.tf_speed(tf):.0f} kn, {idle:.0f} h idle"
                + ("  (OUT OF COAL)" if tf.out_of_fuel else ""))
        self._text(coal, (x, y), BAD if tf.out_of_fuel else theme.PANEL_TEXT, width=area.width)
        y += line_h + 6

        # Buttons.
        btn_h = font.get_linesize() + 8
        go = pygame.Rect(x, y, 110, btn_h)
        self._button(go, "Go to", lambda: self.go_to_task_force(tf.id), accent=GO_ACCENT)
        can_disband = navy.player_commands(tf) and not navy.is_water(tf.location)
        disband = pygame.Rect(go.right + 8, y, 110, btn_h)
        self._button(disband, "Disband", lambda: self.disband_task_force(tf.id), accent=CANCEL_ACCENT,
                     enabled=can_disband)
        hint = ("Go to: show it on the map. Right click water or a port there to sail."
                if navy.player_commands(tf) else "The navy isn't ours: we can watch, not order.")
        self._text(hint, (disband.right + 10, y + 4), theme.PANEL_TEXT_DIM, width=area.right - disband.right - 10)
        y += btn_h + 6
        message = getattr(self, "tf_message", None)
        if message:
            self._text(message[1], (x, y), GOOD if message[0] else BAD, width=area.width)
            y += line_h
        y += 4

        # Ships.
        ships = navy.tf_ships(tf)
        rows = []
        for i, ship in enumerate(ships):
            hull_color = GOOD if ship.hull >= 70 else (WARN if ship.hull >= 40 else BAD)
            shells = f"{ship.shells_share() * 100:.0f}%" if ship.batteries else "-"
            name = f"{ship.name}{' (flag)' if i == 0 else ''}"
            rows.append((
                [f"{navy_kind_short(ship)} {name}", f"{ship.hull:g}", f"{ship.current_crew}/{ship.crew}",
                 f"{ship.fuel:.0f}/{ship.fuelCapacity}", str(ship.supply), shells],
                [theme.PANEL_TEXT, hull_color, theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT],
                None,
            ))
        ships_area = pygame.Rect(x, y, area.width, area.bottom - y)
        w = ships_area.width - 10
        widths = [int(w * f) for f in (0.40, 0.10, 0.15, 0.15, 0.10)]
        widths.append(w - sum(widths))
        self._list(ships_area, "navy_tf_ships", ["Ship", "Hull", "Crew", "Coal", "Food", "Shells"], widths, rows,
                   ["left", "right", "right", "right", "right", "right"])


def navy_kind_short(ship):
    import navy  # navy imports much of the game: look it up when used
    return navy.KIND_SHORT.get(ship.kind, "")
