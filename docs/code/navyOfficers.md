# navyOfficers.py

The Navy window's Officers tab. It lists a navy's officers by naval rank, with the naval academy's cadets last. It says who leads the navy and whether that gives us its ships, lists its naval HQs (a click on an HQ counter on the map opens this tab too), and shows a card for the officer clicked. The card has the character actions, naval promotion, and appointment as captain of a ship in port or admiral of a naval HQ, picked from a drop-down. "Commission a civilian..." lists people who could be commissioned straight into the navy. Only our own navy's officers are listed. While the navy isn't ours (its chief is of another faction) appointments and promotions cost far more influence and anger the navy faction (`navyCommand.py`).

## Values

| Name | Meaning |
| --- | --- |
| `SELECTED_ROW` | Outline of the selected row. |
| `ACTION_ACCENT`, `MOVE_ACCENT` | Button colours. |
| `COSTLY_ACCENT` | Colour of actions that cost more because the navy isn't ours. |
| `FIELD_BG` | Background of the post drop-down. |

## `NavyOfficersMixin`

Mixed into `shipDesigner.ShipDesignWindow`, which provides `simulation()`, `navy()`, `_ours()` and the `LogisticsWindow` drawing helpers.

| Attribute | Meaning |
| --- | --- |
| `officer_id` | The officer whose card is shown. |
| `hq_id` | The naval HQ picked in the HQ box. |
| `officer_message` | `(ok, text)` result of the last action. |
| `commissioning` | True while the list shows civilians to commission. |
| `appoint_choice` | `(kind, place id)`: the post picked in the drop-down (`"captain"` a ship, `"admiral"` an HQ). |
| `appoint_open` | Whether the drop-down is open. |

### What the player knows of someone

What a player sees of another person depends on how well they know them (`politics.view*`, `reveals`).

- **`player()`**, **`_person(person_id)`**: the player and a person by id.
- **`_fac(person)`**: `(label, colour)` of their faction as the player sees it: the faction, "<party>, unaligned", the party, or "?".
- **`_skill(person, value)`**: a skill as the player sees it (army skills shown).
- **`_view(person, value, what)`**: another value as the player sees it.
- **`_op(person)`**: `(text, value)` of their opinion of the player ("?" if unknown).
- **`_temper(person)`**: their personality in words if known, else "temper unknown".

### Actions

- **`officer_tag()`**: whose officers are listed: our own navy's.
- **`open_hq(hq_id)`**: from an HQ counter: opens the Officers tab with that HQ and its admiral picked.
- **`pick_hq(hq_id)`**: picks an HQ in the box and selects its admiral.
- **`toggle_naval_commissioning()`**: switches the list between officers and civilians to commission.
- **`naval_commission(person_id)`**: commissions them as a naval Lieutenant (`navy.commission_naval`).
- **`select_naval_officer(person_id)`**: shows their card and resets the drop-down.
- **`toggle_appoint_list()`**, **`choose_post(kind, place_id)`**: open and pick in the drop-down.
- **`appoint_chosen(person_id)`**: appoints them to the picked post.
- **`naval_action(action, person)`**: a character action (talk, approach, convert, recruit) through `politics.do_action`.
- **`naval_promote(person_id)`**: `navy.promote_naval`.
- **`naval_appoint(kind, place_id, person_id)`**: `navy.appoint_captain` or `navy.appoint_admiral`.
- **`show_in_people(person_id)`**: opens the People window on them.

### Drawing

- **`_draw_officers_tab(inner)`**: the line on who controls the navy (`navy_control_text`), the officer list (58% of the width) with its count of officers and cadets and the Commission toggle, then the HQ box and the card.
- **`_draw_naval_hqs(area, hqs)`**: each naval HQ with where it is and its admiral, "(chief)" for the chief HQ; under it the picked HQ's ships and staff.
- **`_draw_naval_commission_list(area)`**: up to 120 jobless people who could be commissioned (`commission_candidates`), each with a "Hire N" button (`commission_cost`), what they are now (engineer, politician, agitator, notable, spy), faction, naval skill and opinion of the player. A warning says the naval officers will resent them.
- **`_draw_naval_list(area, groups)`**: officers under a heading for each rank (cadets under "Naval academy (under 18)"), with posting ("Ashore", or "Chief of the navy"), faction, age, naval skill and opinion.
- **`_draw_naval_card(area, person, mine=True)`**: name (a People link), party and faction, temper, age, post, naval and army skill, loyalty, opinion of the player. Buttons: the four character actions, Promote (`naval_promotion`: new rank, cost, whether affordable; not for cadets) and Show in People. Below them, the appointment box if there are posts they could take: HQs they could lead (`admiral_candidates`), ships in port they could captain (`captain_candidates`). Then the last message.
- **`_post_label(kind, place)`**: "Captain of the Saturno (now Lt. Pérez)" or "Admiral of the ... (vacant)".
- **`_draw_appoint_box(area, y, line_h, person, posts, cost, ours, ap, ip)`**: "Appoint (cost)", with the warning when the navy isn't ours, a drop-down of posts and an Appoint button enabled when a post is picked and the player can pay. The open list is drawn last and put first among the clickable areas, so it covers what is under it. Returns the y below.
- **`_button_rows(area, y, buttons, line_h)`**: lays out `(label, action, accent, enabled)` buttons in rows that wrap. Returns the y below.
