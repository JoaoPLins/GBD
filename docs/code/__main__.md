# __main__.py

The entry point: `python __main__.py` from `GBD_Python/`, or the built `GunboatDiplomacy.exe`.

Command line:
- `--nation TAG` plays that nation (URU, ARG, BRA, RGS) without the start screen.
- `--check` plays the game headless and tests save and load (`buildCheck.main()`), then exits with its result.

## Functions

- **`main(nation=None)`**: without a nation it shows the start screen (`startMenu.choose_nation`) and returns if it is closed. Then it builds a `Game(1920, 1080, nation)` and calls `game.run()`, which holds the whole game loop and returns when the window closes. The `gameStatus` loop is a state machine left over from a planned main menu: 2 loading, 3 running, 1 menu (unused), 0 quit.
- **`run_built_game(nation=None)`**: used in a build (`FROZEN`). Runs `main`; on a crash it prints the traceback, writes it to `crash_log.txt` in `WRITE_DIR` and waits for Enter, so the console window doesn't vanish with the error.
