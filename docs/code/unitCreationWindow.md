# unitCreationWindow.py

A small modal window for raising a new unit in the selected province. The player names the unit, picks its type and sets the target size. The unit starts with up to 100 of the province's recruits and fills up to the target while it stays quartered at home. It costs influence (`sim.unit_creation_cost`). The work is done by `game.create_unit_in_province`.

## Values

| Name | Meaning |
| --- | --- |
| `UNIT_TYPES` | `(type code, label)` offered: 1 Infantry, 2 Cavalry, 3 Artillery, 4 Logistics (supply column), 6 Militia, 7 Engineers. |
| `DEFAULT_TARGET_SIZE` | 100: the default target. |
| `MILITIA` | 6. |
| `MAX_NAME_LENGTH` | 40 characters. |
| `MAX_TARGET_DIGITS` | 6 digits. |
| `FIELD_BG`, `FIELD_FOCUS` | Text field background and focus outline. |
| `CREATE_ACCENT`, `CLOSE_ACCENT` | Button colours. |
| `ERROR` | Red for errors and an unaffordable cost. |

## `UnitCreationWindow`

| Attribute | Meaning |
| --- | --- |
| `graphics` | The `GameGraphics`. |
| `open` | Whether it is shown. |
| `province_id` | Where the unit is raised. |
| `name_text`, `target_text` | What is typed in the two fields. |
| `type_index` | The chosen row of `UNIT_TYPES`. |
| `focus` | The field that takes typing: `"name"`, `"target"` or None. |
| `dropdown_open` | Whether the type list is open. |
| `message` | The last error. |
| `rect` | Where it was drawn. |
| `_buttons` | `(rect, action)` clickable areas this frame (the dropdown's items first). |
| `_panel_cache`, `_flag_cache` | Cached panel surfaces and the flag image. |
| `title_font` | Font for the province name. |
| `game` (property) | `graphics.game`. |

- **`open_for(province_id)`**: opens it for a province with empty fields.
- **`close()`**: closes it.
- **`type_code()`**, **`type_label()`**: the chosen type's code and label.
- **`province_name()`**: the province's name, or "Province N".
- **`default_name()`**: "<province> <type>", used when the name is left empty.
- **`submit()`**: checks the target is a number and creates the unit (`game.create_unit_in_province(province, name, type, target)`). On success it closes and returns True; otherwise it shows why.
- **`handle_click(sx, sy)`**: modal, so every click is used: runs the button under it; a click elsewhere closes the dropdown, and outside the window drops the focus.
- **`handle_key(event)`**: Esc closes the dropdown, then the window; Enter submits; Tab switches fields; typing and Backspace edit the focused field (digits only for the target, no leading zeros).
- **`_panel(rect)`**, **`_button(rect, label, action, accent, enabled)`**: draw a panel and a button.
- **`_field(rect, text, placeholder, focused, on_click, prefix="")`**: a text box with a blinking caret; `prefix` is fixed text in front: the unit's national number ("12th"), from `game.peek_unit_number`.
- **`_focus(field)`**, **`_pick_type(index)`**, **`_toggle_dropdown()`**: actions for the fields and the type list.
- **`draw()`**: the window: the nation's flag, "CREATING A UNIT IN:" and the province, the recruits available, the three fields, then what the unit starts with and fills to, the IP cost (red if unaffordable), the rank its commander should have at full size (`ranks.required_rank`). For militia it adds how many the home province can feed a day (`province.militia_upkeep`: farms, town, industry), what local militia eat and the food stored (red if it can't feed the target). Then Create, enabled with recruits and enough IP, and the type dropdown drawn last so its list covers the fields below.
- **`_local_militia(province_obj)`**: militia at home in the province.
- **`_wrap(text, font, width)`** (static): wraps text into lines.
- **`_flag(max_w, max_h)`**: the nation's flag from `flags/<tag>.png` or `.jpg`, hung upright (rotated and mirrored so the emblem stays top left) and scaled to fit; cached.
