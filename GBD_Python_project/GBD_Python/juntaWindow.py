"""Junta window (J): the government a coup put in power (junta.py).

Its button appears under the Logistics one while a coup government rules the player's country.
- The junta: the kind of government, the head of state, how long it has ruled, the officers'
  support and where it is heading, tension, the bar, the election (an interim government) and a
  plot among the officers the government knows of; then the coup's officers with their opinion
  of the player and of the head of state.
- Decisions: each with its cost, Take, what it does, and why it can't be taken now. Only the
  player's own coup government decides; another plot's junta is shown, not run.
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, WARN

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
ACTION_ACCENT = (96, 74, 40)
BAD = (196, 92, 80)


class JuntaWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.message = None
        self.open_button_rect = None

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def tag(self):
        sim = self.simulation()
        if sim is None or not self.graphics.player_nation_tag:
            return None
        return sim.politics.country_of(self.graphics.player_nation_tag)

    def available(self):
        sim = self.simulation()
        tag = self.tag()
        return sim is not None and tag is not None and hasattr(sim, "coup_regime") and sim.coup_regime(tag)[0] is not None

    def toggle(self) -> None:
        if not self.open and not self.available():
            return
        super().toggle()

    def decide(self, key):
        sim = self.simulation()
        self.message = sim.take_junta_decision(key, self.tag())
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(self.message[1], not self.message[0])

    def draw_open_button(self) -> None:
        """"Junta (J)" under the "Logistics" button, only while a coup government rules."""
        if not self.available():
            self.open_button_rect = None
            return
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        strip = pygame.Rect(0, h, font.size("Junta (J)")[0] + 34, h)      # a second row: the top one is full
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Junta (J)", font,
                          accent=TAB_ON if self.open else TAB_ACCENT)

    # --- Sections -----------------------------------------------------------

    def _draw_summary(self, area, sim, tag):
        line_h = self.graphics.ui_font.get_linesize() + 2
        y = area.top
        for label, value in sim.junta_summary(tag):
            color = theme.PANEL_TEXT
            if label == "Officers' support":
                support = sim.junta_support(tag)
                color = GOOD if support >= 50 else WARN if support >= 35 else BAD
            elif label == "Known plot":
                color = BAD
            self._text(label, (area.left + 4, y), theme.PANEL_TEXT_DIM, width=area.width // 2)
            self._text(value, (area.left + area.width // 2, y), color, width=area.width // 2 - 8)
            y += line_h
        y += 6
        self._text("The coup's officers", (area.left + 4, y), theme.PANEL_HEADER, width=area.width)
        y += line_h
        player = sim.people_manager.get_player()
        state = sim.politics.nation_politics(tag)
        head = sim.people_manager.get_person(state.head_of_state)
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 18, font_w * 9, font_w * 9]
        rows = []
        for person in sim.junta_members(tag):
            you = sim.politics.opinion(person, player) if player is not None else 0
            them = sim.politics.opinion(person, head) if head is not None and head is not person else 0
            rows.append(([PersonLink(f"{person.title + ' ' if person.title else ''}{person.name} {person.familyName}", person.id),
                          f"{you:+.0f}", f"{them:+.0f}" if head is not None and head is not person else "-"],
                         [theme.PANEL_TEXT, GOOD if you >= 0 else BAD, GOOD if them >= 0 else BAD], None))
        self._list(pygame.Rect(area.left, y, area.width, area.bottom - y), "junta_members",
                   ["Officer", "Of you", "Of head"], widths, rows, ["left", "right", "right"])

    def _draw_decisions(self, area, sim, tag):
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 2
        refusal = sim.junta_refusal(tag)
        y = area.top
        if refusal:
            self._text(refusal, (area.left + 4, y), WARN, width=area.width - 8)
            y += line_h + 4
        btn_w = font.size("Take")[0] + 30
        for key, label, ap, ip, ok, why, text in sim.junta_decisions(tag):
            if y + line_h * 3 > area.bottom:
                break
            self._text(f"{label}  ({ap} AP, {ip} IP)", (area.left + 4, y + 3), theme.PANEL_HEADER,
                       width=area.width - btn_w - 16)
            self._button(pygame.Rect(area.right - btn_w - 4, y, btn_w, line_h + 2), "Take",
                         lambda k=key: self.decide(k), accent=ACTION_ACCENT, enabled=ok)
            y += line_h + 4
            self._text(text, (area.left + 14, y), theme.PANEL_TEXT, width=area.width - 20)
            y += line_h
            if why and not refusal:
                self._text(why, (area.left + 14, y), theme.PANEL_TEXT_DIM, width=area.width - 20)
                y += line_h
            y += 6
        if self.message is not None and y + line_h <= area.bottom:
            self._text(self.message[1], (area.left + 4, y), GOOD if self.message[0] else BAD, width=area.width - 8)

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        sim = self.simulation()
        tag = self.tag()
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

        kind, _ = sim.coup_regime(tag)
        title = self.title_font.render("Military junta" if kind == "junta" else "Interim government", True,
                                       theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        hint = ("The coup rules. Keep the officers' support up: under 35 they start plotting a coup of their own.")
        self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                   width=rect.width - title.get_width() - 140)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        left = pygame.Rect(inner.left, inner.top, int(inner.width * 0.4), inner.height)
        right = pygame.Rect(left.right + pad, inner.top, inner.right - left.right - pad, inner.height)
        with sim.state_lock:
            self._draw_summary(self._box(left, "The junta" if kind == "junta" else "The interim government"), sim, tag)
            self._draw_decisions(self._box(right, "Decisions"), sim, tag)
