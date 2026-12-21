# eventWindow.py

The event popup: a modal window for an event that reached the player (`events.EventManager`). The game pauses until an option is chosen; several events queue one after another.

## Values

| Name | Meaning |
| --- | --- |
| `OPTION_ACCENT` | Accent colour of the option buttons. |
| `WIDTH` | 520: the window's width in pixels. |

## `EventWindow(LogisticsWindow)`

It reuses the drawing helpers of `logisticsWindow.LogisticsWindow` (`_panel`, `_text`, `_button`, `_buttons`, `title_font`; see that file).

| Attribute | Meaning |
| --- | --- |
| `rect` | The window's rectangle, or None when no event waits. |
| `_buttons` | `(rect, action)` pairs drawn this frame. |
| `active` (property) | True while an event waits (`manager().current()` is not None). |

- **`manager()`**: the simulation's `EventManager`, or None.
- **`choose(index)`**: picks option `index` of the current event (`manager.choose`). If the option has a `counter` effect (a counter-offer in peace talks), it opens the Diplomacy window on that war so the player can pick the terms.
- **`handle_click(sx, sy)`**: while an event waits every click belongs to it: runs the action of the button under the mouse and returns True. False when no event waits.
- **`handle_wheel(sx, sy, rows)`**: swallows the mouse wheel while an event waits.
- **`_wrap(text, font, width)`**: splits text into lines that fit the width, keeping the text's own line breaks.
- **`draw()`**: if an event waits: pauses the game, shades the screen, draws the window centred with the title, the wrapped text and one button per option, each with its effects in words under it (`events.describe_effects`), and "N more waiting" when others queue.
