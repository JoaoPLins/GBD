"""The message bar: a black strip along the bottom of the map, left of the unit filters.

What used to pop up as a notice under the top strip (commanders stalling or refusing, units
halting, ships put in at a foreign port, a save written...) is written here instead, the newest
line at the bottom with the game date in front. It isn't a full log: it keeps the last
MAX_MESSAGES lines. The mouse over it opens it upward to EXPANDED_LINES lines (long messages
wrapped), and the wheel scrolls back through the older ones. While a window covers the map the
bar isn't drawn, and the notice at the top shows the message as before (saveMenu).
"""
import time
from collections import deque

import pygame

import uiTheme as theme

MAX_MESSAGES = 80
COLLAPSED_LINES = 2
EXPANDED_LINES = 10
NEW_SECONDS = 6.0          # a new message is lit for this long
BAR_COLOR = (8, 8, 9, 225)
NEW_COLOR = (240, 214, 140)
ERROR_COLOR = (226, 96, 72)
DATE_COLOR = (140, 134, 120)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class MessageBar:
    def __init__(self, graphics):
        self.graphics = graphics
        self.messages = deque(maxlen=MAX_MESSAGES)   # (date text, text, is_error, added at)
        self.rect = None           # where it was drawn this frame (None: not drawn)
        self.scroll = 0            # lines back from the newest
        self._surfaces = {}

    # --- Messages ---------------------------------------------------------------------

    def _date_text(self):
        sim = getattr(getattr(self.graphics, "game", None), "simulation", None)
        try:
            return f"{int(sim.current_day)} {MONTHS[(int(sim.current_month) - 1) % 12]} {int(sim.current_year)}"
        except (AttributeError, TypeError, ValueError):
            return ""

    def add(self, text, error=False):
        text = " ".join(str(text).split())
        if not text:
            return
        self.messages.append((self._date_text(), text, bool(error), time.monotonic()))
        self.scroll = 0            # a new message brings the bar back to the newest

    @property
    def visible(self):
        """True when the bar was drawn this frame (no window over the map)."""
        return self.rect is not None

    # --- Drawing ------------------------------------------------------------------------

    def hide(self):
        self.rect = None

    def draw(self, left, right, bottom, height):
        """Draw the bar from x left to right, its bottom edge at bottom (the filter bar's)."""
        graphics = self.graphics
        screen = graphics.screen
        font = graphics.ui_font
        line_h = font.get_linesize() + 1
        width = right - left
        if width < 120:
            self.rect = None
            return
        base = pygame.Rect(left, bottom - height, width, height)
        hovered = base.collidepoint(pygame.mouse.get_pos()) or (
            self.rect is not None and self.rect.collidepoint(pygame.mouse.get_pos()))
        date_w = font.size("30 Sep 1904")[0] + 12
        text_w = width - 16 - date_w - 40
        lines = self._lines(font, text_w, wrap=hovered)
        shown = EXPANDED_LINES if hovered else COLLAPSED_LINES
        shown = max(COLLAPSED_LINES, min(shown, len(lines))) if hovered else COLLAPSED_LINES
        height = max(height, shown * line_h + 10)
        rect = pygame.Rect(left, bottom - height, width, height)
        self.rect = rect
        self.scroll = max(0, min(self.scroll, max(0, len(lines) - shown)))

        if rect.size not in self._surfaces:
            panel = pygame.Surface(rect.size, pygame.SRCALPHA)
            panel.fill(BAR_COLOR)
            self._surfaces[rect.size] = panel
        screen.blit(self._surfaces[rect.size], rect)
        theme.draw_bevel(screen, rect, inset=True)

        if not lines:
            label = font.render("Messages from your commanders and the government appear here.",
                                True, DATE_COLOR)
            screen.blit(label, label.get_rect(midleft=(rect.left + 10, rect.centery)))
            return
        end = len(lines) - self.scroll
        window = lines[max(0, end - shown):end]
        y = rect.bottom - 5 - line_h * len(window)
        now = time.monotonic()
        newest = len(lines) - 1
        for index, (date, text, error, added, first) in enumerate(window, start=end - len(window)):
            if first and date:
                screen.blit(font.render(date, True, DATE_COLOR), (rect.left + 10, y))
            if error:
                color = ERROR_COLOR
            elif now - added < NEW_SECONDS:
                color = NEW_COLOR
            elif index == newest or (not hovered and index >= newest - 1 and now - added < 60):
                color = theme.PANEL_TEXT
            else:
                color = theme.PANEL_TEXT_DIM
            screen.blit(font.render(text, True, color), (rect.left + 10 + date_w, y))
            y += line_h
        if len(lines) > shown:
            hint = f"{self.scroll} lines back" if self.scroll else f"{len(self.messages)} messages"
            label = font.render(hint + (" (wheel: older)" if hovered and not self.scroll else ""), True, DATE_COLOR)
            screen.blit(label, label.get_rect(topright=(rect.right - 8, rect.top + 5)))

    def _lines(self, font, text_w, wrap):
        """The messages as display lines, oldest first: (date, text, error, added, first line)."""
        fit = getattr(self.graphics, "_fit_text_with_font", None)
        lines, last_date = [], None
        for date, text, error, added in self.messages:
            if date == last_date:
                date = ""          # the date only on a day's first message
            else:
                last_date = date
            if wrap:
                parts = self._wrap(font, text, text_w)
            else:
                parts = [fit(font, text, text_w) if fit else text]
            for i, part in enumerate(parts):
                lines.append((date, part, error, added, i == 0))
        return lines

    @staticmethod
    def _wrap(font, text, width):
        words, rows, row = text.split(" "), [], ""
        for word in words:
            trial = f"{row} {word}" if row else word
            if row and font.size(trial)[0] > width:
                rows.append(row)
                row = word
            else:
                row = trial
        if row:
            rows.append(row)
        return rows or [""]

    # --- Input --------------------------------------------------------------------------

    def blocks(self, pos):
        return self.rect is not None and self.rect.collidepoint(pos)

    def handle_wheel(self, sx, sy, dy):
        """The wheel over the bar scrolls back (up) and forward (down). True if it was ours."""
        if not self.blocks((sx, sy)):
            return False
        self.scroll = max(0, self.scroll + (1 if dy > 0 else -1))
        return True
