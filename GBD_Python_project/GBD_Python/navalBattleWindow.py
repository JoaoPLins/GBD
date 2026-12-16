"""Naval battle window: opens on a click on a battle's marker at sea, or with B for the selected
task force's battle.

Top: where, how long, the light, the positioning and the range between the lines, and each
side's intent. For our side the signals: leave it to the commander, engage, hold the range or
break off. Then our ships and theirs: hull, engines, crew, morale in battle, the range to the
nearest enemy, the target, shells and state, with a Withdraw order for each of ours in the line
(its captain may refuse). Bottom: the battle's log, newest first.
"""
import pygame

import uiTheme as theme
import navalCombat as nc
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, WARN, BAD

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)


class NavalBattleWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.battle_id = None
        self.message = ""
        self.message_ok = True

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def navy(self):
        sim = self.simulation()
        return getattr(sim, "navy", None) if sim is not None else None

    def open_battle(self, battle_id) -> None:
        if self.battle_id != battle_id:
            self.message = ""
        self.battle_id = str(battle_id)
        self.open = True

    def close(self) -> None:
        self.open = False

    def toggle(self) -> None:
        """B: the selected task force's battle, else one of ours, else close."""
        if self.open:
            self.open = False
            return
        navy = self.navy()
        if navy is None:
            return
        tf = navy.task_forces.get(str(getattr(self.game, "tf_selected", "") or ""))
        battle = navy.battle_of(tf) if tf is not None else None
        if battle is None:
            battle = next((b for b in navy.active_battles() if navy.player_side(b) is not None), None)
        if battle is not None:
            self.open_battle(battle.id)

    def draw_open_button(self) -> None:
        self.open_button_rect = None

    # --- Orders --------------------------------------------------------------------------------

    def signal(self, intent):
        sim = self.simulation()
        with sim.state_lock:
            ok, text = self.navy().order_intent(self.battle_id, intent)
        self.message, self.message_ok = text, ok

    def withdraw(self, ship_id):
        sim = self.simulation()
        with sim.state_lock:
            ok, text = self.navy().order_withdraw(ship_id)
        self.message, self.message_ok = text, ok and "refuses" not in text

    # --- Drawing -------------------------------------------------------------------------------

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        navy = self.navy()
        battle = navy.battles.get(self.battle_id) if navy is not None and self.battle_id else None
        if not self.open or battle is None:
            self.rect = None
            self.open = False
            return
        screen = self.graphics.screen
        screen_w, screen_h = screen.get_size()
        map_w = screen_w - self.graphics.panel_width
        bar_h = self.graphics.ui_font.get_linesize() + 14
        line_h = self.graphics.ui_font.get_linesize()
        width = min(900, map_w - 32)
        height = min(640, screen_h - bar_h - 60)
        rect = pygame.Rect(16, bar_h + 40, width, height)
        self.rect = rect
        self._panel(rect)

        where = navy.province_name(battle.location)
        title = self.title_font.render(f"Battle off {where}", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)
        ours = navy.player_side(battle) or "a"
        theirs = nc.other(ours)
        light = navy._light()
        state = "under way" if battle.active else "over"
        self._text(f"{battle.sides[ours]} against {battle.sides[theirs]}  -  begun {battle.started}, "
                   f"{battle.hours} h, {state}  -  {light}, sight {nc.SIGHT_YARDS[light]:,} yd",
                   (rect.left + 24 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                   width=quit_rect.left - rect.left - 40 - title.get_width())

        pad = 12
        x, y = rect.left + pad, quit_rect.bottom + 10
        position = battle.position if ours == "a" else 100 - battle.position
        bar = pygame.Rect(x + 140, y + 3, 220, line_h - 6)
        self._text("Positioning", (x, y), theme.PANEL_TEXT)
        pygame.draw.rect(screen, (90, 40, 36), bar)
        pygame.draw.rect(screen, (60, 120, 70), pygame.Rect(bar.left, bar.top, int(bar.width * position / 100), bar.height))
        pygame.draw.rect(screen, theme.PANEL_EDGE_LIGHT, bar, 1)
        ours_x, theirs_x = navy._centre(battle, ours, nc.IN_FIGHT), navy._centre(battle, theirs, nc.IN_FIGHT)
        gap = f"{abs(ours_x - theirs_x):,.0f} yd between the lines" if ours_x is not None and theirs_x is not None else ""
        self._text(f"{position:.0f}% ours   {gap}", (bar.right + 10, y), theme.PANEL_TEXT_DIM)
        y += line_h + 8
        for side, label in ((ours, "Us"), (theirs, "Them")):
            who = navy.side_commander(battle, side)
            name = f"{getattr(who, 'title', '')} {who.name} {who.familyName}".strip() if who is not None else "-"
            by = "your signal" if battle.orders.get(side) else "the commander"
            line = (f"{label}: {nc.INTENT_LABELS[battle.intent[side]].lower()} ({by}), "
                    f"wants {battle.pref[side]:,.0f} yd  -  commander ")
            self._text(line, (x, y), theme.PANEL_TEXT, width=rect.width - 2 * pad)
            name_x = x + self.graphics.ui_font.size(line)[0]
            self._text(PersonLink(name, who.id) if who is not None else name, (name_x, y), theme.PANEL_TEXT,
                       width=max(0, rect.right - pad - name_x))
            y += line_h + 2
        if battle.active and navy.player_command_side(battle) is not None:
            bx = x
            font = self.graphics.ui_font
            for intent, text in ((None, "Commander decides"), (nc.ENGAGE, "Engage"), (nc.HOLD, "Hold the range"),
                                 (nc.BREAK, "Break off")):
                w = font.size(text)[0] + 22
                on = battle.orders.get(ours) == intent
                self._button(pygame.Rect(bx, y + 2, w, line_h + 6), text, lambda i=intent: self.signal(i),
                             accent=TAB_ON if on else TAB_ACCENT)
                bx += w + 6
            if self.message:
                self._text(self.message, (bx + 8, y + 5), GOOD if self.message_ok else BAD, width=rect.right - bx - 20)
            y += line_h + 12
        elif battle.active and navy.player_side(battle) is not None:
            self._text(navy.navy_control_text()[1], (x, y + 4), theme.PANEL_TEXT_DIM, width=rect.width - 2 * pad)
            y += line_h + 12
        inner = pygame.Rect(rect.left + pad, y, rect.width - 2 * pad, rect.bottom - y - pad)
        log_h = max(line_h * 5, int(inner.height * 0.28))
        list_h = (inner.height - log_h - 2 * pad) // 2
        self._draw_side(pygame.Rect(inner.left, inner.top, inner.width, list_h), navy, battle, ours, True)
        self._draw_side(pygame.Rect(inner.left, inner.top + list_h + pad, inner.width, list_h), navy, battle, theirs, False)
        log = pygame.Rect(inner.left, inner.bottom - log_h, inner.width, log_h)
        area = self._box(log, "Log")
        rows = [([line], [theme.PANEL_TEXT_DIM], None) for line in reversed(battle.log)]
        self._list(area, f"naval_log_{battle.id}", [""], [area.width], rows)

    def _draw_side(self, rect, navy, battle, side, ours):
        records = [(i, r) for i, r in sorted(battle.ships.items()) if r["side"] == side]
        area = self._box(rect, f"{'Our' if ours else 'Their'} ships ({battle.sides[side]})")
        fractions = [0.15, 0.12, 0.05, 0.05, 0.08, 0.07, 0.07, 0.13, 0.06, 0.12]
        widths = [int(area.width * f) for f in fractions]
        widths.append(area.width - sum(widths))
        rows = []
        commands = ours and battle.active and navy.player_command_side(battle) == side
        foes = navy.side_ships(battle, nc.other(side))
        for ship_id, rec in records:
            ship = navy.ships.get(ship_id)
            name, ship_class = battle.names.get(ship_id, ["?", "?", "?"])[:2]
            state = nc.STATE_LABELS.get(rec["state"], rec["state"])
            if rec.get("disobeys"):
                state += " (own call)"
            state_color = (BAD if rec["state"] in (nc.SUNK, nc.CAPTURED, nc.STRUCK)
                           else WARN if rec["state"] in (nc.WITHDRAWING, nc.ESCAPED) else theme.PANEL_TEXT)
            if ship is None or rec["state"] in (nc.SUNK, nc.CAPTURED, nc.ESCAPED):
                cells = [name, ship_class, "-", "-", "-", "-", "-", "-", "-", state, None]
                colors = [theme.PANEL_TEXT_DIM] * 9 + [state_color, None]
                rows.append((cells, colors, None))
                continue
            morale = navy.battle_morale(battle, ship)
            near = min((navy._gap(battle, ship_id, f.id) for f in foes), default=None)
            target = navy.ships.get(rec.get("target") or "")
            hull_color = GOOD if ship.hull >= 70 else WARN if ship.hull >= 40 else BAD
            morale_color = GOOD if morale >= 60 else WARN if morale >= 35 else BAD
            cells = [name, ship_class, f"{ship.hull:.0f}", f"{ship.engine:.0f}", f"{ship.current_crew}/{ship.crew}",
                     f"{morale:.0f}", f"{near:,.0f}" if near is not None else "-",
                     target.name if target is not None else "-", f"{ship.shells_share() * 100:.0f}%", state, None]
            colors = [theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, hull_color, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM,
                      morale_color, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, state_color, None]
            hook = None
            if commands and rec["state"] == nc.LINE:
                def hook(row_rect, cols, ship_id=ship_id):
                    x, w = cols[-1]
                    self._button(pygame.Rect(x + 2, row_rect.top + 1, w - 4, row_rect.height - 2), "Withdraw",
                                 lambda: self.withdraw(ship_id), accent=CANCEL_ACCENT)
            rows.append((cells, colors, hook))
        self._list(area, f"naval_{battle.id}_{side}", ["Ship", "Class", "Hull", "Eng", "Crew", "Morale", "Range",
                                                        "Target", "Shells", "State", ""], widths, rows)
