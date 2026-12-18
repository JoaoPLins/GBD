"""The message bar along the bottom of the map: messages go there instead of popping up."""
import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from messageBar import MessageBar, COLLAPSED_LINES
from saveMenu import SaveMenu


def build(width=900, height=300):
    pygame.display.init()
    pygame.font.init()
    graphics = SimpleNamespace(
        screen=pygame.Surface((width, height)),
        ui_font=pygame.font.Font(None, 20),
        game=SimpleNamespace(simulation=SimpleNamespace(current_day=3, current_month=9, current_year=1904)),
    )
    graphics.message_bar = MessageBar(graphics)
    graphics.save_menu = SaveMenu(graphics)
    return graphics


def test_messages_go_in_the_bar_with_the_date():
    graphics = build()
    graphics.save_menu.show_message("2nd Cavalry Regiment halts at Salto.")
    graphics.save_menu.show_message("Save failed: disk full", error=True)
    bar = graphics.message_bar
    assert [(d, t, e) for d, t, e, _ in bar.messages] == [
        ("3 Sep 1904", "2nd Cavalry Regiment halts at Salto.", False),
        ("3 Sep 1904", "Save failed: disk full", True)]
    bar.draw(10, 600, 290, 38)
    assert bar.visible and bar.blocks((20, 280)) and not bar.blocks((700, 280))
    # The notice at the top isn't drawn while the bar shows the message.
    graphics.save_menu._draw_message()
    assert graphics.save_menu._message is None


def test_the_notice_still_shows_while_a_window_hides_the_bar():
    graphics = build()
    graphics.message_bar.hide()
    graphics.save_menu.show_message("Ministry refused.", error=True)
    graphics.save_menu._draw_message()
    assert graphics.save_menu._message is not None


def test_the_wheel_scrolls_back_and_a_new_message_returns_to_the_newest():
    graphics = build()
    bar = graphics.message_bar
    for i in range(6):
        bar.add(f"Message {i}")
    bar.draw(10, 600, 290, 38)
    assert bar.handle_wheel(20, 280, 1) and bar.handle_wheel(20, 280, 1)
    bar.draw(10, 600, 290, 38)
    assert bar.scroll == 2
    assert not bar.handle_wheel(700, 280, 1)
    bar.add("Newest")
    assert bar.scroll == 0
    lines = bar._lines(graphics.ui_font, 400, wrap=False)
    assert len(lines) == 7 and lines[-1][1] == "Newest"
    assert lines[0][0] == "3 Sep 1904" and lines[1][0] == ""     # the date on a day's first line only
    assert COLLAPSED_LINES == 2


def test_long_messages_wrap_when_open():
    graphics = build()
    bar = graphics.message_bar
    bar.add("word " * 80)
    assert len(bar._lines(graphics.ui_font, 200, wrap=True)) > 3
    assert len(bar._lines(graphics.ui_font, 200, wrap=False)) == 1
