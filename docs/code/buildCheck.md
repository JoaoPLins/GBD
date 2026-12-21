# buildCheck.py

`GunboatDiplomacy --check` (or `python __main__.py --check`): plays the built game headless and tests save and load inside it, so a broken build shows up before anyone plays it. The Windows CI build runs it.

It runs the real `Game` with SDL's dummy video and audio drivers and saves to a temporary folder, never to Documents. It prints each step as `[check] OK ...` or `[check] FAIL ...` and returns 0 if everything worked, 1 if not.

## Functions

- **`run_check()`**: the check itself:
  1. Starts Uruguay at 1280x720 and the Blanco rising (`start_civil_war("URU", 2)`).
  2. Plays 48 hours, quicksaves (F5), plays 72 more, quickloads (F9). The date must be back to the saved one and the whole save (`savegame.build_save`, without `saved_at`) identical.
  3. Plays 48 hours and saves as "Build check save". Its header must be readable for the Load list (`read_save_info`). Plays 48 more, checks the Load list shows it, loads it and compares again.
  4. Plays 30 days through a month's end and checks a monthly autosave was written.
  5. Quickloads the first save again and compares.

  Inner helpers: `say` prints a line; `frame` draws one frame and checks for an autosave under the state lock; `play(hours)` advances that many ticks, drawing each; `state()` is the save as plain JSON; `date()` is the game date as text; `expect(ok, what)` records a pass or a failure.
- **`main()`**: runs `run_check`; a crash prints the traceback and "[check] CRASHED" and returns 1.
