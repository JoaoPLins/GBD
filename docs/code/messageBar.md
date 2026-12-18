# messageBar.py

The message bar: a black strip along the bottom of the map, left of the unit filters. Messages that used to pop up as a notice under the top strip are written here instead, the newest at the bottom with the game date in front: commanders stalling or refusing, units halting, ships, the economy, saves. It keeps only the last `MAX_MESSAGES` lines. The mouse over it opens it upward to `EXPANDED_LINES` lines, with long messages wrapped, and the wheel scrolls back. While a window covers the map the bar isn't drawn, and the notice at the top shows the message as before (`saveMenu`).

## Values

| Name | Meaning |
| --- | --- |
| `MAX_MESSAGES` | 80: lines kept. |
| `COLLAPSED_LINES` | 2: lines shown normally. |
| `EXPANDED_LINES` | 10: lines shown with the mouse over the bar. |
| `NEW_SECONDS` | 6.0: a new message is lit (`NEW_COLOR`) for this many real seconds. |
| `BAR_COLOR` | Background, black with alpha 225. |
| `NEW_COLOR`, `ERROR_COLOR`, `DATE_COLOR` | Colours of a new message, an error and the date. |
| `MONTHS` | Short month names for the date. |

## `MessageBar`

| Attribute | Meaning |
| --- | --- |
| `graphics` | The `GameGraphics` it draws on. |
| `messages` | A deque (at most 80) of `(date text, text, is_error, real time added)`. |
| `rect` | Where it was drawn this frame; None when not drawn. |
| `scroll` | How many lines back from the newest the view is. |
| `_surfaces` | Cached background surfaces by size. |
| `visible` (property) | True when the bar was drawn this frame. |

- **`_date_text()`**: the game date as "30 Sep 1904", or "" without a simulation.
- **`add(text, error=False)`**: adds a message with today's date (whitespace collapsed; empty text ignored) and scrolls back to the newest.
- **`hide()`**: marks it not drawn this frame.
- **`draw(left, right, bottom, height)`**: draws the bar between x `left` and `right` with its bottom edge at `bottom`. It is not drawn if narrower than 120 px. With the mouse over it, it grows upward to show up to 10 wrapped lines; otherwise 2 lines, cut to fit. The date shows only on a day's first message. Errors are red, new messages gold, the newest plain and older ones dim. When there are more lines than shown, a corner hint gives the scroll position or the message count. With no messages it shows a placeholder.
- **`_lines(font, text_w, wrap)`**: the messages as display lines, oldest first: `(date, text, error, added, first line of its message)`.
- **`_wrap(font, text, width)`** (static): splits a message into lines that fit.
- **`blocks(pos)`**: True if the point is on the bar, so map clicks there are ignored.
- **`handle_wheel(sx, sy, dy)`**: over the bar the wheel scrolls back (up) or forward (down); returns True if it was ours.
