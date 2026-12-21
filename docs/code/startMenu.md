# startMenu.py

The start screen: whom to play. `python __main__.py --nation RGS` (or the .exe with `--nation`) skips it.

## Values

| Name | Meaning |
| --- | --- |
| `STARTS` | The choices, as `(tag, name, description)`: `URU` Uruguay (a Colorado general), `ARG` Argentina (an officer under Roca), `BRA` Brazil (the federal general in Rio Grande do Sul, with the whole army and navy), `RGS` Rio Grande do Sul (a family of coronéis). |
| `ACCENT` | The buttons' accent colour (RGB). |

## Functions

- **`choose_nation(width=1920, height=1080)`**: opens the display (the same mode as the game, `screenMode.open_screen`), draws a steel panel with the title and one section per start, and loops at 30 frames a second until a choice. Returns the chosen tag, or None if the window is closed or Esc is pressed. F11 toggles fullscreen.
