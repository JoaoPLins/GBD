"""The game's window: fullscreen at a fixed 1920x1080 drawn to fit the monitor (pygame.SCALED).

The start screen and the game share this mode, so moving from one to the other changes nothing
on the monitor. F11 switches between fullscreen and a window. GBD_WINDOWED=1 starts in a window;
headless runs (SDL_VIDEODRIVER=dummy) always get a plain surface.
"""

import os

import pygame

SCREEN_SIZE = (1920, 1080)


def _headless() -> bool:
    return os.environ.get("SDL_VIDEODRIVER", "").lower() == "dummy"


def open_screen(width: int = SCREEN_SIZE[0], height: int = SCREEN_SIZE[1]) -> pygame.Surface:
    if _headless():
        return pygame.display.set_mode((width, height))
    flags = pygame.SCALED
    if os.environ.get("GBD_WINDOWED", "") not in ("1", "true", "yes"):
        flags |= pygame.FULLSCREEN
    try:
        return pygame.display.set_mode((width, height), flags)
    except pygame.error:
        return pygame.display.set_mode((width, height))


def toggle_fullscreen() -> None:
    if _headless():
        return
    try:
        pygame.display.toggle_fullscreen()
    except pygame.error:
        pass
