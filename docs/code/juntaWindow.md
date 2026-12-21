# juntaWindow.py

The Junta window (J): the government that a coup put in power (`junta.py`). Its button shows under the Logistics button only while a coup government rules the player's country.

- Left box: what kind of government it is (a junta from a long coup, an interim government from a short one), the head of state, how long it has ruled, the officers' support and its trend, tension, the executive-parliament bar, the election (interim) and any plot among the officers that the government knows of. Under that, the coup's officers with their opinion of the player and of the head of state.
- Right box: the decisions, each with its cost, a Take button, what it does and why it can't be taken now. Only the player's own coup government decides; another plot's junta is shown but not run.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Colours of the "Junta (J)" button, closed and open. |
| `ACTION_ACCENT` | Colour of the Take buttons. |
| `BAD` | Red for bad values. `GOOD` and `WARN` come from `logisticsWindow`. |

## `JuntaWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `message` | `(ok, text)` result of the last decision, shown under the decisions. |
| `open_button_rect` | Where the "Junta (J)" button was drawn, None when hidden. |

- **`simulation()`**: the game's simulation, or None.
- **`tag()`**: the player's country (`politics.country_of` the player's nation; a state counts with its nation).
- **`available()`**: True while a coup government rules that country (`sim.coup_regime(tag)[0]` is "junta" or "interim").
- **`toggle()`**: opens or closes; won't open when not available.
- **`decide(key)`**: takes a decision (`sim.take_junta_decision`) and shows the result as a notice too.
- **`draw_open_button()`**: draws "Junta (J)" on a second row under the top strip, only while available.
- **`_draw_summary(area, sim, tag)`**: the left box: `sim.junta_summary` as label/value rows (support coloured green 50+, amber 35+, red under; a known plot red), then the list of `sim.junta_members` with their opinions of the player and of the head of state (names are People-window links).
- **`_draw_decisions(area, sim, tag)`**: the right box: the reason nobody can decide (`sim.junta_refusal`) if any, then each of `sim.junta_decisions` as `(key, label, AP, IP, possible, why not, text)`, and the last result.
- **`draw()`**: draws the window over the map (dimmed behind it): the title ("Military junta" or "Interim government"), a hint, Close, and the two boxes, drawn under the simulation's state lock. It closes itself if the coup government is gone.
