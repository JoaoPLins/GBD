"""Event popup: a modal window for an event that reached the player. The game stays paused
until an option is chosen; several events queue one after another."""

import pygame

import uiTheme as theme
from events import describe_effects
from logisticsWindow import LogisticsWindow

OPTION_ACCENT = (74, 98, 70)
WIDTH = 520


class EventWindow(LogisticsWindow):
    def manager(self):
        return getattr(getattr(self.game, "simulation", None), "events", None)

    @property
    def active(self):
        manager = self.manager()
        return manager is not None and manager.current() is not None

    def choose(self, index) -> None:
        manager = self.manager()
        if manager is None:
            return
        fired = manager.current()
        manager.choose(index)
        if fired is None:
            return
        option = fired.event.options[max(0, min(index, len(fired.event.options) - 1))]
        counter = option.effects.get("counter")
        window = getattr(self.graphics, "diplomacy_window", None)
        if counter and window is not None:
            window.open_for_war(counter.get("war"))   # pick the terms of the counter-offer

    def handle_click(self, sx, sy) -> bool:
        """While an event waits, every click belongs to it."""
        if not self.active:
            return False
        for rect, action in self._buttons:
            if rect.collidepoint(sx, sy):
                action()
                break
        return True

    def handle_wheel(self, sx, sy, rows) -> bool:
        return self.active

    def _wrap(self, text, font, width):
        lines = []
        for paragraph in str(text).split("\n"):
            line = ""
            for word in paragraph.split():
                candidate = f"{line} {word}".strip()
                if font.size(candidate)[0] > width and line:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            lines.append(line)
        return lines

    def draw(self) -> None:
        self._buttons = []
        manager = self.manager()
        fired = manager.current() if manager is not None else None
        if fired is None:
            self.rect = None
            return
        sim = self.game.simulation
        if not sim.is_paused():
            sim.pause()                       # the game waits for the choice
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        event = fired.event
        inner = WIDTH - 32
        lines = self._wrap(event.text, font, inner)
        button_h = line_h + 10
        height = (self.title_font.get_linesize() + 24 + len(lines) * line_h + 18
                  + len(event.options) * (button_h + line_h + 8) + 30)
        screen_w, screen_h = screen.get_size()
        self.rect = pygame.Rect(0, 0, WIDTH, height)
        self.rect.center = (screen_w // 2, screen_h // 2)

        shade = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 110))
        screen.blit(shade, (0, 0))
        self._panel(self.rect)
        theme.draw_bevel(screen, self.rect)
        x, y = self.rect.left + 16, self.rect.top + 14
        self._text(event.title, (x, y), theme.PANEL_TEXT, font=self.title_font, width=inner)
        y += self.title_font.get_linesize() + 10
        for line in lines:
            self._text(line, (x, y), theme.PANEL_TEXT)
            y += line_h
        y += 18
        for i, option in enumerate(event.options):
            rect = pygame.Rect(x, y, inner, button_h)
            self._button(rect, option.label, lambda i=i: self.choose(i), accent=OPTION_ACCENT)
            y += button_h + 1
            effects = describe_effects(option.effects, self.game.simulation.politics.faction_name)
            self._text(effects, (x + 6, y), theme.PANEL_TEXT_DIM, width=inner - 6)
            y += line_h + 7
        if len(manager.pending) > 1:
            self._text(f"{len(manager.pending) - 1} more waiting", (x, y + 4), theme.PANEL_TEXT_DIM)
