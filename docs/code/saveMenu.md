# saveMenu.py

The Save and Load buttons, the Save dialog, the list of saves, and the short notice shown after either. The buttons sit in the top strip after the window tabs.

- Save opens a small dialog with the save's name, a suggestion the player can type over (`game.suggested_save_name`: the nation and date). Enter or the Save button writes it; a name already in use asks once more ("Overwrite") before overwriting.
- Load opens the list of saves and autosaves, newest first; a click loads one.
- F5 and F9 (quicksave, quickload) are handled in `game.py`. The files live in `savegame.SAVE_DIR`; the saving is in `savegame.py`, and the `Game` swaps the loaded state in.

`show_message` is also the game's general way to show a message: it goes into the message bar, and shows under the top strip while a window hides the bar.

## Values

| Name | Meaning |
| --- | --- |
| `SAVE_ACCENT`, `LOAD_ACCENT`, `CANCEL_ACCENT` | Button colours. |
| `ERROR_COLOR`, `WARN_COLOR` | Red for errors and unreadable saves; amber for the overwrite warning. |
| `MESSAGE_SECONDS` | 4.0: real seconds the notice stays. |
| `LIST_ROWS` | 12: saves shown in the Load list. |
| `MONTHS` | Short month names. |

## `SaveMenu`

| Attribute | Meaning |
| --- | --- |
| `graphics` | The `GameGraphics`. |
| `save_button_rect`, `load_button_rect` | Where the two buttons were drawn. |
| `list_open`, `list_rect` | Whether the Load list is open, and where. |
| `_rows` | `(rect, path)` of each listed save. |
| `_panel_cache` | Steel panels by size. |
| `_message` | `(text, is_error, real time shown)` of the notice, or None. |
| `_info_cache` | `{path: (modified time, header)}` so headers aren't read every frame. |
| `dialog_open`, `dialog_rect` | Whether the Save dialog is open, and where. |
| `name_text` | The name typed. |
| `_confirm_overwrite` | The path the player was warned about; a second Save overwrites it. |
| `_dialog_buttons` | `{"save": rect, "cancel": rect}`. |
| `game` (property) | `graphics.game`. |
| `blocking` (property) | True while the dialog is open, so it takes every key and click. |

- **`show_message(text, error=False)`**: adds the message to the message bar, keeps it as the notice and prints it.
- **`open_dialog(suggestion="")`**: opens the dialog (closing the list) with the cleaned suggestion (`savegame.clean_save_name`).
- **`close_dialog()`**: closes it.
- **`_confirm()`**: Save pressed: an empty name gives an error; an existing file is warned about once; otherwise `game.save_named(name)`, closing the dialog on success.
- **`handle_key(event)`**: typing in the dialog: Enter saves, Esc closes, Backspace deletes a character (Ctrl+Backspace all), printable characters are added up to `savegame.NAME_MAX`. Returns True while the dialog is open.
- **`_panel(rect)`**: draws a cached steel panel.
- **`draw_open_button()`**: the Save and Load buttons after the last window tab (Economy, else Navy, else Diplomacy), lit while their dialog or list is open.
- **`draw()`**: the list, the dialog and the notice, as open.
- **`_text(text, pos, color, anchor)`**: draws one label; returns its surface.
- **`_draw_dialog()`**: the dialog: a name field with a blinking caret, a note (the folder, or the overwrite warning), and Save/Overwrite and Cancel.
- **`_info(path)`**: a save's header (`savegame.read_save_info`), cached by modified time.
- **`_game_date(info)`** (static): the header's game date as "1 Sep 1904", or "?".
- **`_draw_list()`**: the Load list under the Load button: each save's name ("autosave" tag for autosaves), nation and game date ("not readable" in red if the header can't be read) and file time, with the save folder at the bottom. With none, it says F5 quicksaves.
- **`_draw_message()`**: the notice under the top strip, for 4 seconds, only while the message bar isn't visible, moved below the list or dialog if it would cover them.
- **`handle_click(sx, sy)`**: dialog buttons (the dialog takes every click while open); the Save button opens the dialog; Load toggles the list; a row loads that save (`game.load_from`); a click elsewhere closes the list. Returns True if the click was the menu's.
