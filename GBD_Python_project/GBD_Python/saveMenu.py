"""Save and Load buttons, the list of saves, and the short message shown after either.

The buttons sit in the top strip after the window tabs. Save writes a save named after the
game date; Load opens a list of saves (newest first) and loads the one clicked. F5 and F9 do a
quicksave and quickload (game.py). The work itself is in savegame.py; the Game does the swap.
"""
import time

import pygame

import savegame
import uiTheme as theme

SAVE_ACCENT = (74, 98, 70)
LOAD_ACCENT = (70, 84, 104)
ERROR_COLOR = (226, 96, 72)
MESSAGE_SECONDS = 4.0
LIST_ROWS = 10


class SaveMenu:
    def __init__(self, graphics):
        self.graphics = graphics
        self.save_button_rect = None
        self.load_button_rect = None
        self.list_open = False
        self.list_rect = None
        self._rows = []             # (rect, path)
        self._panel_cache = {}
        self._message = None        # (text, is_error, shown at)

    @property
    def game(self):
        return self.graphics.game

    # --- Messages ---------------------------------------------------------------------

    def show_message(self, text, error=False):
        self._message = (str(text), bool(error), time.monotonic())
        print(text)

    # --- Drawing ------------------------------------------------------------------------

    def _panel(self, rect):
        if rect.size not in self._panel_cache:
            self._panel_cache[rect.size] = theme.make_steel_panel(rect.size)
        self.graphics.screen.blit(self._panel_cache[rect.size], rect)

    def draw_open_button(self):
        """"Save" and "Load" buttons after the "Diplomacy" one."""
        previous = getattr(self.graphics, "diplomacy_window", None)
        anchor = getattr(previous, "open_button_rect", None)
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        save_w = font.size("Save (F5)")[0] + 24
        load_w = font.size("Load (F9)")[0] + 24
        strip = pygame.Rect(left, 0, save_w + load_w + 20, h)
        self._panel(strip)
        self.save_button_rect = pygame.Rect(strip.left + 5, 4, save_w, h - 8)
        self.load_button_rect = pygame.Rect(self.save_button_rect.right + 5, 4, load_w, h - 8)
        theme.draw_button(self.graphics.screen, self.save_button_rect, "Save (F5)", font, accent=SAVE_ACCENT)
        theme.draw_button(self.graphics.screen, self.load_button_rect, "Load (F9)", font,
                          accent=theme.PANEL_HEADER if self.list_open else LOAD_ACCENT)

    def draw(self):
        if self.list_open:
            self._draw_list()
        else:
            self.list_rect = None
            self._rows = []
        self._draw_message()

    def _draw_list(self):
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 8
        saves = savegame.list_saves()[:LIST_ROWS]
        width = 380
        height = 40 + line_h * max(1, len(saves)) + 10
        anchor = self.load_button_rect or pygame.Rect(0, 0, 0, 30)
        rect = pygame.Rect(anchor.left, anchor.bottom + 8, width, height)
        self.list_rect = rect
        self._panel(rect)
        theme.draw_bevel(self.graphics.screen, rect)
        theme.draw_header_bar(self.graphics.screen, pygame.Rect(rect.left + 4, rect.top + 4, width - 8, 28),
                              "Load a game", font)
        self._rows = []
        y = rect.top + 38
        if not saves:
            label = font.render("No saves yet. Press F5 to quicksave.", True, theme.PANEL_TEXT_DIM)
            self.graphics.screen.blit(label, (rect.left + 12, y + 4))
            return
        mouse = pygame.mouse.get_pos()
        for path in saves:
            row = pygame.Rect(rect.left + 6, y, width - 12, line_h - 2)
            if row.collidepoint(mouse):
                pygame.draw.rect(self.graphics.screen, theme.PANEL_SECTION, row)
            name = path.name[:-len(savegame.SAVE_SUFFIX)]
            stamp = time.strftime("%d %b %H:%M", time.localtime(path.stat().st_mtime))
            label = font.render(name, True, theme.PANEL_TEXT)
            self.graphics.screen.blit(label, label.get_rect(midleft=(row.left + 6, row.centery)))
            label = font.render(stamp, True, theme.PANEL_TEXT_DIM)
            self.graphics.screen.blit(label, label.get_rect(midright=(row.right - 6, row.centery)))
            self._rows.append((row, path))
            y += line_h

    def _draw_message(self):
        if self._message is None:
            return
        text, error, shown = self._message
        if time.monotonic() - shown > MESSAGE_SECONDS:
            self._message = None
            return
        font = self.graphics.ui_font
        screen_w = self.graphics.screen.get_width()
        label = font.render(text, True, ERROR_COLOR if error else theme.PANEL_TEXT)
        rect = label.get_rect()
        rect.inflate_ip(32, 16)
        top = (self.save_button_rect.bottom + 10) if self.save_button_rect is not None else 40
        rect.midtop = (screen_w // 2, top)
        self._panel(rect)
        theme.draw_bevel(self.graphics.screen, rect)
        self.graphics.screen.blit(label, label.get_rect(center=rect.center))

    # --- Clicks ------------------------------------------------------------------------------

    def handle_click(self, sx, sy):
        """Returns True if the click was the menu's."""
        if self.save_button_rect is not None and self.save_button_rect.collidepoint(sx, sy):
            self.list_open = False
            self.game.save_named()
            return True
        if self.load_button_rect is not None and self.load_button_rect.collidepoint(sx, sy):
            self.list_open = not self.list_open
            return True
        if self.list_open and self.list_rect is not None:
            for row, path in self._rows:
                if row.collidepoint(sx, sy):
                    self.list_open = False
                    self.game.load_from(path)
                    return True
            if self.list_rect.collidepoint(sx, sy):
                return True
            self.list_open = False      # a click elsewhere closes the list
        return False
