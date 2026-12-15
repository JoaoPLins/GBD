"""State window (F): a state of fiefs (statePolitics.py), for the family the player heads.

Its button appears under the Logistics one while the player plays a state of fiefs (Rio Grande do
Sul).
- Left, "Your family": the state's president and assembly, the player's fief (its militia, its
  deputy), their liege and vassals, and the actions that need no list: raise a levy, seek a
  command in the Brigada Militar or the federal army.
- Right, tabs: Deputy (whom the fief sends to the assembly), Militia (who leads it), Fealty (whom
  to swear to), Vassals (call up their levies), Fiefs (every fief of the state) and Assembly
  (every seat).
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, WARN
from statePolitics import (COMMANDER_AP, DEPUTY_IP, LEVY_AP, LEVY_IP, FEALTY_AP, FEALTY_IP, CALL_AP,
                           COMMISSION_AP, COMMISSION_IP)

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
ACTION_ACCENT = (96, 74, 40)
BAD = (196, 92, 80)
TABS = [("deputy", "Deputy"), ("militia", "Militia"), ("fealty", "Fealty"), ("vassals", "Vassals"),
        ("fiefs", "Fiefs"), ("assembly", "Assembly")]


class StateWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.message = None
        self.open_button_rect = None
        self.tab = "deputy"
        self.fief_index = 0

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def tag(self):
        return self.graphics.player_nation_tag

    def available(self):
        sim = self.simulation()
        return sim is not None and hasattr(sim, "feudal_state") and bool(sim.feudal_state(self.tag()))

    def toggle(self) -> None:
        if not self.open and not self.available():
            return
        super().toggle()

    def _act(self, result):
        self.message = result
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(result[1], not result[0])

    def _do(self, fn, *args):
        sim = self.simulation()
        with sim.state_lock:
            self._act(fn(*args))

    def draw_open_button(self) -> None:
        """"State (F)" under the "Logistics" button, while the player plays a state of fiefs."""
        if not self.available():
            self.open_button_rect = None
            return
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = 0
        junta = getattr(self.graphics, "junta_window", None)
        if junta is not None and junta.open_button_rect is not None:
            left = junta.open_button_rect.right + 6
        strip = pygame.Rect(left, h, font.size("State (F)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "State (F)", font,
                          accent=TAB_ON if self.open else TAB_ACCENT)

    # --- Helpers ------------------------------------------------------------

    def _name(self, sim, person, title=True):
        if person is None:
            return "-"
        prefix = f"{person.title} " if title and getattr(person, "title", "") else ""
        return PersonLink(f"{prefix}{person.name} {person.familyName}", person.id)

    def _party(self, sim, person):
        party = sim.politics.parties.get(getattr(person, "party", 0)) if person is not None else None
        return (party.short, tuple(party.color)) if party is not None else ("-", theme.PANEL_TEXT_DIM)

    def _fief(self, sim):
        fiefs = sim.player_fiefs()
        if not fiefs:
            return None
        self.fief_index %= len(fiefs)
        return fiefs[self.fief_index]

    def _row_button(self, label, action, enabled=True):
        font = self.graphics.ui_font
        width = font.size(label)[0] + 24

        def hook(row_rect, cols):
            self._button(pygame.Rect(row_rect.right - width - 4, row_rect.top + 1, width, row_rect.height - 2),
                         label, action, accent=ACTION_ACCENT, enabled=enabled)
        return hook

    # --- Left: the family ---------------------------------------------------

    def _draw_family(self, area, sim):
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 2
        tag = self.tag()
        y = area.top

        def row(label, value, color=theme.PANEL_TEXT):
            nonlocal y
            self._text(label, (area.left + 4, y), theme.PANEL_TEXT_DIM, width=area.width // 2 - 8)
            self._text(value, (area.left + area.width // 2, y), color, width=area.width // 2 - 8)
            y += line_h

        for label, value in sim.state_summary(tag):
            if label == "President of the state":
                value = self._name(sim, sim.state_governor(tag), title=False)
            row(label, value)
        y += 6
        player = sim.people_manager.get_player()
        pid = self._fief(sim)
        self._text("Your family", (area.left + 4, y), theme.PANEL_HEADER, width=area.width)
        y += line_h
        if pid is None:
            self._text("You hold no fief.", (area.left + 4, y), WARN, width=area.width - 8)
            y += line_h
        else:
            fief = sim.fief(tag, pid)
            fiefs = sim.player_fiefs()
            label = sim.province_label(pid) + (f"  ({self.fief_index + 1} of {len(fiefs)})" if len(fiefs) > 1 else "")
            row("Fief", label)
            if len(fiefs) > 1:
                self._button(pygame.Rect(area.right - 70, y - line_h, 64, line_h), "Next",
                             lambda: setattr(self, "fief_index", self.fief_index + 1), accent=TAB_ACCENT)
            unit = sim._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
            commander = sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0) if unit else None
            row("Militia", f"{unit.name}, {int(unit.soldiers):,} men" if unit else "none")
            row("Led by", self._name(sim, commander))
            row("Deputy", self._name(sim, sim.people_manager.get_person(fief.get("deputy") or 0)))
            men, cap = sim.fief_levy_size(pid)
            ok = men > 0 and player.action_points >= LEVY_AP and player.influence_points >= LEVY_IP
            self._button(pygame.Rect(area.left + 4, y, area.width - 8, line_h + 2),
                         (f"Raise a levy: {men:,} men ({LEVY_AP} AP, {LEVY_IP} IP; at most {cap:,})" if men > 0
                          else f"No recruits to raise now (at most {cap:,} under arms)"),
                         lambda: self._do(sim.fief_raise_levy, pid), accent=ACTION_ACCENT, enabled=ok)
            y += line_h + 8
        liege = sim.liege_of(tag, player.id)
        row("Your liege", self._name(sim, liege))
        row("Your vassals", str(len(sim.vassals_of(tag, player.id))))
        led = sim.player_led_unit()
        if led is not None and sim.fief_of_unit(led) is None:
            row("Your commission", led.name, GOOD)
        y += 6
        self._text("A commission", (area.left + 4, y), theme.PANEL_HEADER, width=area.width)
        y += line_h
        for kind, label in (("state", "the Brigada Militar"), ("federal", "the federal army")):
            chance = sim.commission_chance(kind)
            ok = bool(sim.commission_units(kind)) and player.action_points >= COMMISSION_AP \
                and player.influence_points >= COMMISSION_IP
            self._button(pygame.Rect(area.left + 4, y, area.width - 8, line_h + 2),
                         f"Seek a command in {label} ({chance}%; {COMMISSION_AP} AP, {COMMISSION_IP} IP)",
                         lambda k=kind: self._do(sim.seek_commission, k), accent=ACTION_ACCENT, enabled=ok)
            y += line_h + 6
        if self.message is not None and y + line_h <= area.bottom:
            self._text(self.message[1], (area.left + 4, y + 4), GOOD if self.message[0] else BAD, width=area.width - 8)

    # --- Right: the lists ---------------------------------------------------

    def _draw_tabs(self, area):
        font = self.graphics.ui_font
        x = area.left
        h = font.get_linesize() + 6
        for key, label in TABS:
            w = font.size(label)[0] + 24
            self._button(pygame.Rect(x, area.top, w, h), label, lambda k=key: setattr(self, "tab", k),
                         accent=TAB_ON if self.tab == key else TAB_ACCENT)
            x += w + 6
        return pygame.Rect(area.left, area.top + h + 8, area.width, area.height - h - 8)

    def _draw_list(self, area, sim):
        tag = self.tag()
        player = sim.people_manager.get_player()
        font_w = self.graphics.ui_font.size("0")[0]
        pid = self._fief(sim)
        fief = sim.fief(tag, pid) if pid is not None else None
        if self.tab in ("deputy", "militia") and fief is None:
            self._text("You hold no fief.", (area.left + 4, area.top), WARN)
            return
        if self.tab == "deputy":
            rows = []
            for person in sim.deputy_candidates(player, pid):
                short, color = self._party(sim, person)
                sits = fief.get("deputy") == person.id
                rows.append(([self._name(sim, person), short, str(person.skill_politics), str(person.influence),
                              "sits" if sits else ""],
                             [theme.PANEL_TEXT, color, theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD],
                             None if sits else self._row_button(f"Name ({DEPUTY_IP} IP)",
                                                                lambda p=person.id: self._do(sim.fief_appoint_deputy, pid, p),
                                                                player.influence_points >= DEPUTY_IP)))
            widths = [area.width - font_w * 52, font_w * 12, font_w * 9, font_w * 9, font_w * 22]
            self._list(area, "state_deputy", ["Who", "Party", "Politics", "Influence", ""], widths, rows,
                       ["left", "left", "right", "right", "left"])
        elif self.tab == "militia":
            rows = []
            for person in sim.militia_candidates(player, pid):
                leads = fief.get("commander") == person.id
                rows.append(([self._name(sim, person), str(person.skill_army), str(person.get_age()), "leads" if leads else ""],
                             [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD],
                             None if leads else self._row_button(f"Lead ({COMMANDER_AP} AP)",
                                                                 lambda p=person.id: self._do(sim.fief_appoint_commander, pid, p),
                                                                 player.action_points >= COMMANDER_AP)))
            widths = [area.width - font_w * 42, font_w * 8, font_w * 6, font_w * 28]
            self._list(area, "state_militia", ["Who", "Army", "Age", ""], widths, rows, ["left", "right", "right", "left"])
        elif self.tab == "fealty":
            rows = []
            liege = sim.liege_of(tag, player.id)
            for person in sim.liege_options(player):
                short, color = self._party(sim, person)
                opinion = sim.politics.opinion(person, player)
                current = liege is not None and liege.id == person.id
                rows.append(([self._name(sim, person, title=False), short, f"{opinion:+.0f}", "your liege" if current else ""],
                             [theme.PANEL_TEXT, color, GOOD if opinion >= 0 else BAD, GOOD],
                             None if current else self._row_button(f"Swear ({FEALTY_AP} AP, {FEALTY_IP} IP)",
                                                                   lambda p=person.id: self._do(sim.swear_fealty, p),
                                                                   player.action_points >= FEALTY_AP)))
            widths = [area.width - font_w * 52, font_w * 12, font_w * 8, font_w * 32]
            self._list(area, "state_fealty", ["Lord", "Party", "Of you", ""], widths, rows, ["left", "left", "right", "left"])
        elif self.tab == "vassals":
            rows = []
            for person in sim.vassals_of(tag, player.id):
                short, color = self._party(sim, person)
                opinion = sim.politics.opinion(person, player)
                fiefs = ", ".join(sim.province_label(p) for p in sim.fiefs_of(tag, person.id))
                rows.append(([self._name(sim, person, title=False), short, fiefs, f"{opinion:+.0f}"],
                             [theme.PANEL_TEXT, color, theme.PANEL_TEXT, GOOD if opinion >= 0 else BAD],
                             self._row_button(f"Call levy ({CALL_AP} AP)", lambda p=person.id: self._do(sim.call_levy, p),
                                              player.action_points >= CALL_AP)))
            widths = [area.width - font_w * 64, font_w * 12, font_w * 22, font_w * 8, font_w * 22]
            self._list(area, "state_vassals", ["Vassal", "Party", "Fiefs", "Of you", ""], widths, rows,
                       ["left", "left", "left", "right", "left"])
        elif self.tab == "fiefs":
            rows = []
            state = sim.feudal_state(tag)
            for key, row in sorted(state["fiefs"].items(), key=lambda kv: (kv[1]["region"], int(kv[0]))):
                lord = sim.people_manager.get_person(row["lord"])
                liege = sim.liege_of(tag, row["lord"])
                unit = sim._find_unit_by_id(row.get("militia")) if row.get("militia") else None
                short, color = self._party(sim, lord)
                rows.append(([sim.province_label(int(key)), row["region"], self._name(sim, lord, title=False), short,
                              self._name(sim, liege, title=False), f"{int(unit.soldiers):,}" if unit else "-"],
                             [theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT, color, theme.PANEL_TEXT,
                              theme.PANEL_TEXT], None))
            rest = (area.width - font_w * 60 - 18) // 2
            widths = [font_w * 22, font_w * 12, rest, font_w * 13, rest, font_w * 13]
            self._list(area, "state_fiefs", ["Fief", "Region", "Lord", "Party", "Liege", "Militia"], widths, rows,
                       ["left", "left", "left", "left", "left", "right"])
        else:
            rows = []
            for pid_seat, deputy, named_by in sim.state_assembly(tag):
                short, color = self._party(sim, deputy)
                rows.append(([sim.province_label(pid_seat), self._name(sim, deputy, title=False), short,
                              self._name(sim, named_by, title=False)],
                             [theme.PANEL_TEXT, theme.PANEL_TEXT, color, theme.PANEL_TEXT], None))
            widths = [font_w * 20, (area.width - font_w * 34) // 2, font_w * 14, (area.width - font_w * 34) // 2]
            self._list(area, "state_assembly", ["Seat", "Deputy", "Party", "Named by"], widths, rows)

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        sim = self.simulation()
        if sim is None or not self.available():
            self.open = False
            self.rect = None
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

        with sim.state_lock:
            nation = sim.nation_manager.get_nation(self.tag()) if sim.nation_manager is not None else None
            title = self.title_font.render(str(getattr(nation, "name", None) or self.tag()), True, theme.PANEL_HEADER)
            screen.blit(title, (rect.left + 14, rect.top + 10))
            hint = "You head a family: your fief's militia answers to you, and you name its deputy."
            self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                       width=rect.width - title.get_width() - 300)
            quit_rect = pygame.Rect(rect.right - 250, rect.top + 8, 62, title.get_height() + 4)   # clear of the AP box
            self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

            pad = 12
            inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                                rect.bottom - quit_rect.bottom - 10 - pad)
            left = pygame.Rect(inner.left, inner.top, int(inner.width * 0.38), inner.height)
            right = pygame.Rect(left.right + pad, inner.top, inner.right - left.right - pad, inner.height)
            self._draw_family(self._box(left, "Your family"), sim)
            self._draw_list(self._draw_tabs(self._box(right, dict(TABS)[self.tab])), sim)
