# shipDesigner.py

The Navy window (N, or "Ship designs" in a port window). It has three tabs:

- **Task forces**: our navy's task forces (`navyTaskForces.py`, mixed in).
- **Ship designs**: our navy's classes and a drawing board for new ones, in the manner of Rule the Waves (this file).
- **Officers**: our navy's officers and who leads it (`navyOfficers.py`, mixed in).

Other navies' designs and officers are not shown.

The Ship designs tab has two halves. On the left are our designs, each with the number of ships built to it. On the right is the design on the drawing board:

- Every number on it has - and + buttons. Hold Shift for the bigger step.
- Under the numbers are the weights, the tons left over, what the design gives and what is wrong with it.
- A design that ships have been built to can't be saved over. Copy it and save the copy.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Button colours, plain and selected. |
| `FIELDS` | The design's numbers on the board. Each is `(field, label, step, big step (Shift), lowest, highest, format)`. |

The `FIELDS` entries:

| Field | Label | Step / big step | Range |
| --- | --- | --- | --- |
| `displacement` | tons | 25 / 500 | 100 to 15,000 |
| `length` | metres | 1 / 10 | 15 to 250 |
| `draft` | metres | 0.1 / 1 | 1 to 9 |
| `speed` | knots | 0.5 / 2 | 4 to 26 |
| `belt` | armour, inches | 0.5 / 2 | 0 to 14 |
| `deck` | armour, inches | 0.25 / 1 | 0 to 4 |
| `turret` | armour, inches | 0.5 / 2 | 0 to 14 |
| `fuel` | coal, tons | 10 / 100 | 0 to 3,000 |
| `torpedoes` | tubes | 1 / 2 | 0 to 8 |
| `cargo` | holds, tons | 50 / 500 | 0 to 10,000 |
| `troops` | men | 25 / 250 | 0 to 3,000 |
| `spot` | lookouts and optics | 1 / 1 | 1 to 3 |
| `fire_control` | fire control (see `shipDesign.FIRE_CONTROL`) | 1 / 1 | 0 to 3 |

## `ShipDesignWindow(NavyTaskForcesMixin, NavyOfficersMixin, LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `nation` | The navy shown. It is always ours (the root nation of the player's). |
| `draft` | The `shipDesign.ShipDesign` on the board. It is a copy until saved. |
| `message`, `message_ok` | The last action's result, and whether it was good (green) or bad (red). |
| `tab` | `"taskforces"`, `"designs"` or `"officers"`. |
| `tf_message` | `(ok, text)` after the last task force action. Used by `navyTaskForces`. |
| `officer_id`, `officer_message`, `hq_id`, `commissioning` | State of the Officers tab. Used by `navyOfficers`. |

Methods:

- **`simulation()`**, **`navy()`**: the simulation and its `NavyManager`.
- **`_ours()`**: the root tag of the player's nation (a state counts with its country).
- **`open_for()`**: opens the window on the Ship designs tab. The port window calls it.
- **`editable()`**: True if the design on the board is ours.
- **`_step()`**: True while Shift is held, which means the big step.
- **`pick(design_id)`**: puts a copy of a saved design on the board.
- **`new()`**: puts a new design on the board, "New design N", with a main battery of two 4.7 in. guns and this year's date.
- **`copy()`**: copies the board under a new id as "<name> mod. N", with the first free N, dated this year.
- **`save()`**: `navy.save_design` on a copy of the board, under the state lock.
- **`delete()`**: `navy.delete_design`, which refuses a design that ships are built to. On success it clears the board.
- **`_year()`**: the game year (1904 if there is no date).
- **`change(field, sign)`**: moves a `FIELDS` number one step (or the big step) up or down, kept inside its range. Integer fields stay integers.
- **`cycle(field, options)`**: sets a field to the next option in the list. Used for the type (`shipDesign.KINDS`) and the hull (`shipDesign.HULLS`).
- **`_battery(role)`**: the design's battery of that role (`main`, `secondary` or `tertiary`). If there is none it adds an empty one, kept in role order.
- **`calibre(role, sign)`**: moves the battery to the next or previous calibre in `shipDesign.CALIBRES`. 0 means none.
  - Going to none sets 0 guns.
  - Going from none sets 2 guns.
  - If the mounting doesn't take the new calibre, it changes to the first one that does.
- **`count(role, sign)`**: guns in the battery, 1 at a time (4 with Shift), up to `shipDesign.LIMITS["count"]`.
- **`mount(role)`**: moves to the next mounting that takes the calibre (`MOUNT_ORDER`, with each mounting's `min`/`max` calibre).
- **`rounds(role, sign)`**: shells carried per gun, 10 at a time (50 with Shift), within `LIMITS["rounds"]`.
- **`_tidy()`**: drops batteries that have no guns or no calibre.
- **`draw_open_button()`**: the "Navy (N)" button after the Diplomacy button.
- **`draw()`**: draws the window.
  - At the top: the title, Close and the three tab buttons.
  - The Officers and Task forces tabs are drawn by their mixins (`_draw_officers_tab`, `_draw_task_forces_tab`).
  - The designs tab is the list on the left (30% of the width) and the board on the right.
- **`_draw_list(rect, navy)`**: our classes in a table: class (a button that picks it), type, tons and ships built. Under it the New, Copy and Delete buttons. Delete works only on our own saved design with no ships built to it.
- **`_draw_board(rect, navy)`**: draws the design on the board.
  - Left column: type and hull (buttons that cycle through them), every `FIELDS` number, and the three batteries.
  - Right column: the weights of each part over half a ton (tons and the share of the displacement), then the spare tons, or the overweight in red.
  - Then what the design gives:
    - horsepower, and coal burnt per hour at top speed
    - range in nautical miles and hours at top speed
    - crew and minimum crew, and troops
    - how big it looks to lookouts (`navy.ship_size`, at most 50), and length over beam
    - armour, and fire control with its aim multiplier
    - each battery's range, armour penetration and shell weight
  - Then up to five problems (`design.problems()`), or "The design is sound."
  - Save design is enabled only for a sound design of ours that no ships are built to.
- **`_number_row(x, y, w, label, value, field, edit)`**: one row of the board: the label, then -, the value and +.
- **`_battery_row(x, y, w, role, b, edit)`**: one battery: the calibre with < and >, the gun count with - and +, the mounting button, and rounds with - and +.

## Functions

- **`line_h(window)`**: the height of a line in the UI font.
- **`design_label(kind)`**, **`design_short(kind)`**: a ship type's long and short labels (`navy.KIND_LABELS`, `navy.KIND_SHORT`).
- **`ship_size_of(plan)`**: `navy.ship_size(displacement, length)` for a design.
