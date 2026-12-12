"""`GunboatDiplomacy --check`: play the built game headless and test save and load in it.

Runs the real Game (no window: SDL's dummy video driver), plays a few days of the 1904 rising,
quicksaves, plays on, quickloads and checks the game is exactly as it was saved; then saves
under a typed name and loads it from the Load list. Saves go to a temporary folder, not to
Documents. Prints each step and exits 0 if everything worked, 1 if not.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import traceback


def run_check() -> int:
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    from pathlib import Path
    import savegame
    real_documents = savegame.default_save_dir()
    savegame.SAVE_DIR = Path(tempfile.mkdtemp(prefix="gbd_check_"))   # never fill the real folder
    from gamePaths import DATA_DIR, FROZEN
    from game import Game

    def say(text):
        print(f"[check] {text}", flush=True)

    say(f"built game: {FROZEN}; data folder: {DATA_DIR}")
    say(f"saves would normally go to: {real_documents}")
    say(f"this check saves to: {savegame.SAVE_DIR}")
    quiet = contextlib.redirect_stdout(io.StringIO())
    with quiet:
        game = Game(1280, 720, "URU")
    sim = game.simulation

    def frame():
        with sim.state_lock:
            game.graphics.draw()
            game._check_autosave()

    def play(hours):
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(hours):
                sim._advance_one_tick()
                frame()

    def state():
        data = json.loads(json.dumps(savegame.build_save(sim)))
        data["meta"].pop("saved_at")
        return data

    def date():
        return f"{sim.current_day}/{sim.current_month}/{sim.current_year} {sim.current_hour:02d}:00"

    failures = []

    def expect(ok, what):
        say(("OK    " if ok else "FAIL  ") + what)
        if not ok:
            failures.append(what)

    with contextlib.redirect_stdout(io.StringIO()):
        sim.start_civil_war("URU", 2)
    play(48)
    say(f"played to {date()}")

    with contextlib.redirect_stdout(io.StringIO()):
        path = game.quicksave()
    expect(path is not None and path.exists(), f"F5 quicksave wrote {path.name if path else 'nothing'}")
    saved, saved_date = state(), date()

    play(72)
    say(f"played on to {date()}")
    with contextlib.redirect_stdout(io.StringIO()):
        loaded = game.quickload()
    expect(loaded and date() == saved_date, f"F9 quickload went back to {date()}")
    expect(state() == saved, "the loaded game is exactly the saved one")

    play(48)
    with contextlib.redirect_stdout(io.StringIO()):
        named = game.save_named("Build check save")
    expect(named is not None and named.name == "Build check save.gbs", "named save written")
    info = savegame.read_save_info(named) if named else None
    expect(bool(info) and info.get("player_nation") == "URU", "its header is readable for the Load list")
    second, second_date = state(), date()
    play(48)
    listed = savegame.list_saves()
    expect(named in listed, f"Load list shows {len(listed)} saves")
    with contextlib.redirect_stdout(io.StringIO()):
        game.load_from(named)
    expect(date() == second_date and state() == second, f"loaded the named save ({date()})")

    play(24 * 30)                        # through a month's end
    autos = list(savegame.autosave_dir().glob("*" + savegame.SAVE_SUFFIX))
    expect(len(autos) >= 1, f"monthly autosave written ({', '.join(p.name for p in autos)})")

    with contextlib.redirect_stdout(io.StringIO()):
        game.quickload()
    expect(date() == saved_date and state() == saved, "loaded the first save again")

    import pygame
    pygame.quit()
    say("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED")
    return 0 if not failures else 1


def main() -> int:
    try:
        return run_check()
    except Exception:
        traceback.print_exc()
        print("[check] CRASHED", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
