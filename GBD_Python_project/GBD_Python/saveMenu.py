"""Save and Load buttons, the Save dialog, the list of saves, and the message shown after either.

The buttons sit in the top strip after the window tabs.
- Save opens a small dialog with the save's name (a suggestion the player can type over).
  Enter or the Save button writes it; a name already in use asks once more before overwriting.
- Load opens the list of saves and autosaves, newest first; a click loads one.
F5 and F9 do a quicksave and quickload (game.py). Files live in Documents/Gunboat Diplomacy/Saves
(savegame.SAVE_DIR); the work itself is in savegame.py and the Game does the swap.
"""
import time

import pygame

import savegame
import uiTheme as theme

SAVE_ACCENT = (74, 98, 70)
LOAD_ACCENT = (70, 84, 104)
CANCEL_ACCENT = (110, 70, 60)
ERROR_COLOR = (226, 96, 72)
WARN_COLOR = (230, 190, 100)
MESSAGE_SECONDS = 4.0
LIST_ROWS = 12
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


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
        self._info_cache = {}       # path -> (mtime, meta)
        # The Save dialog.
        self.dialog_open = False
        self.dialog_rect = None
        self.name_text = ""
        self._confirm_overwrite = None   # the path the player has been warned about
        self._dialog_buttons = {}        # "save"/"cancel" -> rect

    @property
    def game(self):
        return self.graphics.game

    @property
    def blocking(self):
        """True while the Save dialog wants every key and click."""
        return self.dialog_open

    # --- Messages ---------------------------------------------------------------------

    def show_message(self, text, error=False):
        """Every message goes in the message bar along the bottom of the map; while a window
        covers the map (the bar isn't drawn) it also shows here, under the top strip."""
        bar = getattr(self.graphics, "message_bar", None)
        if bar is not None:
            bar.add(text, error)
        self._message = (str(text), bool(error), time.monotonic())
        print(text)

    # --- The Save dialog ----------------------------------------------------------------

    def open_dialog(self, suggestion=""):
        self.list_open = False
        self.dialog_open = True
        self.name_text = savegame.clean_save_name(suggestion)
        self._confirm_overwrite = None

    def close_dialog(self):
        self.dialog_open = False
        self._confirm_overwrite = None

    def _confirm(self):
        name = savegame.clean_save_name(self.name_text)
        if not name:
            self.show_message("Give the save a name.", error=True)
            return
        path = savegame.save_path(name)
        if path.exists() and self._confirm_overwrite != path:
            self._confirm_overwrite = path       # warn once; a second Save overwrites
            return
        if self.game.save_named(name) is not None:
            self.close_dialog()

    def handle_key(self, event):
        """Typing in the Save dialog. Returns True if the key was the dialog's."""
        if not self.dialog_open:
            return False
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._confirm()
        elif event.key == pygame.K_ESCAPE:
            self.close_dialog()
        elif event.key == pygame.K_BACKSPACE:
            if pygame.key.get_mods() & pygame.KMOD_CTRL:
                self.name_text = ""
            else:
                self.name_text = self.name_text[:-1]
            self._confirm_overwrite = None
        elif event.unicode and event.unicode.isprintable() and len(self.name_text) < savegame.NAME_MAX:
            self.name_text += event.unicode
            self._confirm_overwrite = None
        return True

    # --- Drawing ------------------------------------------------------------------------

    def _panel(self, rect):
        if rect.size not in self._panel_cache:
            self._panel_cache[rect.size] = theme.make_steel_panel(rect.size)
        self.graphics.screen.blit(self._panel_cache[rect.size], rect)

    def draw_open_button(self):
        """"Save" and "Load" buttons after the "Diplomacy" one."""
        previous = (getattr(self.graphics, "economy_window", None) or getattr(self.graphics, "ship_design_window", None)
                    or getattr(self.graphics, "diplomacy_window", None))
        anchor = getattr(previous, "open_button_rect", None)
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        save_w = font.size("Save")[0] + 24
        load_w = font.size("Load")[0] + 24
        strip = pygame.Rect(left, 0, save_w + load_w + 20, h)
        self._panel(strip)
        self.save_button_rect = pygame.Rect(strip.left + 5, 4, save_w, h - 8)
        self.load_button_rect = pygame.Rect(self.save_button_rect.right + 5, 4, load_w, h - 8)
        theme.draw_button(self.graphics.screen, self.save_button_rect, "Save", font,
                          accent=theme.PANEL_HEADER if self.dialog_open else SAVE_ACCENT)
        theme.draw_button(self.graphics.screen, self.load_button_rect, "Load", font,
                          accent=theme.PANEL_HEADER if self.list_open else LOAD_ACCENT)

    def draw(self):
        if self.list_open:
            self._draw_list()
        else:
            self.list_rect = None
            self._rows = []
        if self.dialog_open:
            self._draw_dialog()
        else:
            self.dialog_rect = None
            self._dialog_buttons = {}
        self._draw_message()

    def _text(self, text, pos, color=theme.PANEL_TEXT, anchor="midleft"):
        label = self.graphics.ui_font.render(str(text), True, color)
        self.graphics.screen.blit(label, label.get_rect(**{anchor: pos}))
        return label

    def _draw_dialog(self):
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        width, height = 460, 40 + line_h * 2 + 46 + 52
        rect = pygame.Rect(0, 0, width, height)
        rect.center = (screen.get_width() // 2, screen.get_height() // 3)
        self.dialog_rect = rect
        self._panel(rect)
        theme.draw_bevel(screen, rect)
        theme.draw_header_bar(screen, pygame.Rect(rect.left + 4, rect.top + 4, width - 8, 28), "Save game", font)
        y = rect.top + 40
        self._text("Name:", (rect.left + 14, y + line_h // 2), theme.PANEL_TEXT_DIM)
        field = pygame.Rect(rect.left + 14, y + line_h + 4, width - 28, line_h + 12)
        pygame.draw.rect(screen, (28, 30, 31), field)
        theme.draw_bevel(screen, field, inset=True)
        caret = "|" if int(time.monotonic() * 2) % 2 == 0 else " "
        shown = self.graphics._fit_text_with_font(font, self.name_text + caret, field.width - 16) \
            if hasattr(self.graphics, "_fit_text_with_font") else self.name_text + caret
        self._text(shown, (field.left + 8, field.centery))
        y = field.bottom + 8
        if self._confirm_overwrite is not None:
            note, color = f"\"{savegame.save_name(self._confirm_overwrite)}\" exists. Save again to overwrite it.", WARN_COLOR
        else:
            note, color = f"Saved to {savegame.SAVE_DIR}", theme.PANEL_TEXT_DIM
        note = self.graphics._fit_text_with_font(font, note, width - 28) \
            if hasattr(self.graphics, "_fit_text_with_font") else note
        self._text(note, (rect.left + 14, y + line_h // 2), color)
        button_h = line_h + 12
        save_rect = pygame.Rect(rect.right - 14 - 220, rect.bottom - 12 - button_h, 105, button_h)
        cancel_rect = pygame.Rect(save_rect.right + 10, save_rect.top, 105, button_h)
        theme.draw_button(screen, save_rect, "Overwrite" if self._confirm_overwrite else "Save", font,
                          enabled=bool(savegame.clean_save_name(self.name_text)), accent=SAVE_ACCENT)
        theme.draw_button(screen, cancel_rect, "Cancel", font, accent=CANCEL_ACCENT)
        self._dialog_buttons = {"save": save_rect, "cancel": cancel_rect}

    def _info(self, path):
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None
        cached = self._info_cache.get(path)
        if cached is None or cached[0] != mtime:
            cached = self._info_cache[path] = (mtime, savegame.read_save_info(path))
        return cached[1]

    @staticmethod
    def _game_date(info):
        date = (info or {}).get("date")
        if not date or len(date) < 3:
            return "?"
        year, month, day = date[:3]
        return f"{day} {MONTHS[(int(month) - 1) % 12]} {year}"

    def _draw_list(self):
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 8
        saves = savegame.list_saves()[:LIST_ROWS]
        width = 520
        height = 40 + line_h * max(1, len(saves)) + line_h + 12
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
            self._text("No saves yet. Press F5 to quicksave.", (rect.left + 12, y + line_h // 2),
                       theme.PANEL_TEXT_DIM)
            y += line_h
        mouse = pygame.mouse.get_pos()
        for path in saves:
            row = pygame.Rect(rect.left + 6, y, width - 12, line_h - 2)
            if row.collidepoint(mouse):
                pygame.draw.rect(self.graphics.screen, theme.PANEL_SECTION, row)
            info = self._info(path)
            name = savegame.save_name(path)
            label = self._text(name, (row.left + 6, row.centery))
            if savegame.is_autosave(path):
                self._text("autosave", (row.left + 14 + label.get_width(), row.centery), theme.PANEL_TEXT_DIM)
            nation = (info or {}).get("player_nation", "")
            game_date = self._game_date(info) if info is not None else "not readable"
            self._text(f"{nation}  {game_date}", (row.right - 130, row.centery),
                       theme.PANEL_HEADER if info is not None else ERROR_COLOR, "midright")
            stamp = time.strftime("%d/%m %H:%M", time.localtime(path.stat().st_mtime))
            self._text(stamp, (row.right - 6, row.centery), theme.PANEL_TEXT_DIM, "midright")
            self._rows.append((row, path))
            y += line_h
        folder = self.graphics._fit_text_with_font(font, str(savegame.SAVE_DIR), width - 24) \
            if hasattr(self.graphics, "_fit_text_with_font") else str(savegame.SAVE_DIR)
        self._text(folder, (rect.left + 12, y + line_h // 2), theme.PANEL_TEXT_DIM)

    def _draw_message(self):
        if self._message is None:
            return
        text, error, shown = self._message
        bar = getattr(self.graphics, "message_bar", None)
        if time.monotonic() - shown > MESSAGE_SECONDS or (bar is not None and bar.visible):
            self._message = None
            return
        font = self.graphics.ui_font
        screen_w = self.graphics.screen.get_width()
        label = font.render(text, True, ERROR_COLOR if error else theme.PANEL_TEXT)
        rect = label.get_rect()
        rect.inflate_ip(32, 16)
        top = (self.save_button_rect.bottom + 10) if self.save_button_rect is not None else 40
        rect.midtop = (screen_w // 2, top)
        for panel in (self.list_rect, self.dialog_rect):
            if panel is not None and rect.colliderect(panel):
                rect.top = panel.bottom + 8      # never over the list or the dialog
        self._panel(rect)
        theme.draw_bevel(self.graphics.screen, rect)
        self.graphics.screen.blit(label, label.get_rect(center=rect.center))

    # --- Clicks ------------------------------------------------------------------------------

    def handle_click(self, sx, sy):
        """Returns True if the click was the menu's."""
        if self.dialog_open:
            if self._dialog_buttons.get("save") and self._dialog_buttons["save"].collidepoint(sx, sy):
                self._confirm()
            elif self._dialog_buttons.get("cancel") and self._dialog_buttons["cancel"].collidepoint(sx, sy):
                self.close_dialog()
            elif self.save_button_rect is not None and self.save_button_rect.collidepoint(sx, sy):
                self.close_dialog()
            return True                 # the dialog takes every click while it is open
        if self.save_button_rect is not None and self.save_button_rect.collidepoint(sx, sy):
            self.open_dialog(self.game.suggested_save_name())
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
