# screenMode.py

The game's display mode, shared by the start screen and the game so going from one to the other changes nothing on the monitor: a fixed 1920x1080 surface, fullscreen, scaled to fit the monitor (`pygame.SCALED`).

## Values

| Name | Meaning |
| --- | --- |
| `SCREEN_SIZE` | `(1920, 1080)`: the size the game draws at, whatever the monitor. |

Environment variables read: `SDL_VIDEODRIVER=dummy` (headless: tests, `--check`) and `GBD_WINDOWED=1` / `true` / `yes` (start in a window instead of fullscreen).

## Functions

- **`_headless()`**: True when SDL runs with the dummy video driver (no real screen).
- **`open_screen(width=1920, height=1080)`**: opens the display and returns its surface. Headless: a plain surface. Otherwise `SCALED`, plus `FULLSCREEN` unless `GBD_WINDOWED` is set; if SDL refuses those flags it falls back to a plain window.
- **`toggle_fullscreen()`**: F11. Switches between fullscreen and a window; does nothing headless or if SDL refuses.
