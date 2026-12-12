# Entry point for running the game.

from game import Game


def main() -> None:
    # Create and run the game app.
    nation = "URU"
    # TODO: load configs
    print("main gameloopstarter")
    gameStatus = 2
    while gameStatus != 0:
        if gameStatus == 3:
            # run() holds the whole game loop and returns once the window is closed.
            game.run()
            gameStatus = 0

        elif gameStatus == 2:
            print("game loading")
            game = Game(1920, 1080, nation) 
            gameStatus = 3

        elif gameStatus == 1:
            print("game menu")
            
        else:
            print("game quit")
            gameStatus = 0
    



def run_built_game() -> None:
    """In a built .exe, keep the error on screen and in crash_log.txt instead of closing at once."""
    import traceback
    from gamePaths import WRITE_DIR
    try:
        main()
    except Exception:
        text = traceback.format_exc()
        print(text)
        try:
            (WRITE_DIR / "crash_log.txt").write_text(text, encoding="utf-8")
        except OSError:
            pass
        try:
            input("The game crashed (details in crash_log.txt). Press Enter to close.")
        except (EOFError, RuntimeError):
            pass


if __name__ == "__main__":
    import sys
    from gamePaths import FROZEN
    if "--check" in sys.argv[1:]:
        import buildCheck
        sys.exit(buildCheck.main())
    if FROZEN:
        run_built_game()
    else:
        main()

 