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
    



if __name__ == "__main__":
    main()

 