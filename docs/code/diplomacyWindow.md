# diplomacyWindow.py

The Diplomacy window (D). The rules behind it live in `diplomacy.py`, `treaties.py` and `regimes.py`, and this window calls them. It has three areas:

- **Left:** every nation, with its class. Rebel nations are listed only while they are at war.
- **Right, top:** one of two views.
  - **The influence index** of the nation picked on the left, by default your own. It shows which major backs which faction. For each major it draws a bar of the pressure to intervene: influence first, then the crisis on top, against the threshold at which the major goes in.
  - **Relations**, shown instead when you pick another government you can treat with. Tabs switch between Relations and Influence.
- **Right, bottom:** your wars.
  - Each side's morale and strength, and who holds diplomacy.
  - Sue for peace. If the enemy agrees to talk, tick terms to see what the deal is worth against what they would give, then propose it. A counter-offer to an AI's peace offer (from the event popup, `open_for_war`) opens the talks with their terms already ticked.
  - "Ask ... for arms" requests rifles and ammo from the major backing your side.

## Values

| Name | Meaning |
| --- | --- |
| `TAB_ACCENT`, `TAB_ON` | Button colours, plain and selected. |
| `INFLUENCE_COLOR` | Blue: the influence part of a pressure bar. |
| `CRISIS_COLOR` | Orange: the crisis part, drawn on top of the influence. |
| `THRESHOLD_COLOR` | Gold: the intervention threshold line, and the nation picked in the list. |
| `CLASS_NAMES` | `diplomacy.MAJOR` "Major power", `diplomacy.MINOR` "Small nation". |

## Functions

- **`_color(text, default)`**: reads `"(r, g, b)"` text as a colour tuple, falling back to `default`.

## `DiplomacyWindow(LogisticsWindow)`

| Attribute | Meaning |
| --- | --- |
| `nation_tag` | The nation picked on the left. Defaults to the player's (`manager.home_of`). |
| `war_id` | The war shown at the bottom. |
| `terms` | Keys of the terms ticked in the talks (`diplomacy.TERMS`). |
| `message` | The result of the last suing or proposal, shown in the title line. |
| `_counter_loaded` | `(war id, id of the counter)` whose terms are already ticked, so they are ticked only once. |
| `aid_message` | The result of the last arms request. |
| `view` | `relations` or `influence`: the top box for another government. |
| `treaty_message` | The result of the last request, claim or war declaration. |
| `regime_pick` | `{nation: faction id}` picked for a regime change. |

**State**

- **`simulation()`**: the simulation.
- **`manager()`**: the `DiplomacyManager`.
- **`player_root()`**: the player's root nation (a state counts as its country).
- **`wars()`**: the player's active wars, newest first.
- **`nations()`**: every nation, leaving out rebels who aren't at war.
- **`class_label(nation)`**: "Rebels in X", "State of X", "Foreign power (off the map)", "Major power" or "Small nation".

**Actions**

Each relations action runs under the state lock and keeps its text in `treaty_message` (`_act`).

- **`pick_nation(tag)`**: picks a nation on the left.
- **`other_government()`**: the root of the picked nation, if it is a government other than ours that both sides can deal with (`can_deal_with`). Otherwise None.
- **`_act(fn, *args)`**: runs `fn` under the state lock and keeps its text.
- **`ask(kind, other)`**: requests `access`, `basing` or `alliance` (`manager.request`).
- **`end_pact(kind, a, b)`**: revokes or cancels a pact (`end_pact`).
- **`claim(pid)`**: makes a claim (`make_claim`).
- **`drop_claim(pid)`**: drops a claim (`drop_claim`).
- **`press_claims(other)`**: declares war over our claims (`press_claims`).
- **`regime_faction(other)`**: `(picked faction id, the factions eligible)` for a regime change (`regime_factions`). It defaults to the first one.
- **`next_regime_faction(other, step)`**: the < and > buttons.
- **`declare_regime_change(other)`**: `declare_regime_change` with the picked faction.
- **`pick_war(war_id)`**: shows another war and clears the ticked terms.
- **`sue(war)`**: `sue_for_peace`.
- **`toggle_term(war, key)`**: ticks or unticks a term. A term is ticked only if `term_allowed` says so given the others, and terms that no longer fit are dropped.
- **`propose(war)`**: proposes the ticked terms (`manager.propose`).
- **`leave_talks(war)`**: leaves the talks (`manager.leave_talks`).
- **`ask_aid(war)`**: `request_aid`, to the major backing our side.
- **`open_for_war(war_id)`**: opens the window on a war. This is the counter-offer path from the event popup.

**Drawing**

- **`draw_open_button()`**: draws "Diplomacy (D)" after the War button.
- **`draw()`**: draws the window.
  - The title, with the last message, and Close.
  - The nations take 30% of the width on the left.
  - On the right is the top box: Relations or Influence, with tabs when another government is picked. It takes 60% of the height for relations and 48% otherwise.
  - The wars box fills the rest.
- **`_draw_nations(rect, manager)`**: lists tag, name and class. Majors come first, then states, then rebels. A click picks a nation. Ours is green and the picked one is gold.
- **`_draw_influence(rect, manager)`**: the influence index.
  - **For a major:** where it backs factions, with its influence and its pressure against the threshold.
  - **For a nation nobody has a stake in, or a state:** a note saying so.
  - **Otherwise:**
    - Each faction, with its party, its share of power and who backs it (`backer_of`).
    - Then one block per major:
      - What it backs.
      - Its pressure and status: "has intervened", "intervenes only in a war", or "intervenes at N".
      - The bar (`_pressure_bar`).
      - The parts that make up the pressure (`manager.pressure`).
- **`_draw_view_tabs(rect)`**: the Relations and Influence tab buttons. Returns the area below them.
- **`_draw_relations(rect, manager, other)`**: two columns.
  - **Left column:**
    - Their regard for us and ours for them.
    - The reasons for their regard (`relation_breakdown`).
    - The pacts in force:
      - An alliance, or "access/basing: ours in their land" or "theirs in ours", each with since when.
      - Revoke for one we granted, Cancel for one we hold. Both are enabled only while the player holds diplomacy.
    - Any regime installed in either country (`regime_text`).
    - The regime-change row, if they have politics.
  - **Right column:**
    - **Ask them for** military access, naval basing rights or an alliance. Each request shows its score against what it needs (`request_score`) and whether they would agree, or why it can't be asked (`can_request`).
    - The last treaty message, and why the player doesn't control diplomacy if they don't.
    - **Claims** (`CLAIM_IP` each): our claims on them, then their border provinces we could claim, each with Drop or Claim.
    - **Declare war over our claims**, showing its cost (`WAR_AP`, `WAR_IP`) or why it can't be declared.
- **`_draw_regime_row(box, manager, mine, other)`**: "Regime change". It has < faction (party) > buttons, then **War for regime change**. That shows its cost (`REGIME_AP`, `REGIME_IP`, then a garrison to hold it), or why it can't be declared (`can_regime_change`).
- **`_regard_color(value)`**: green from 25, red below 0, amber between.
- **`_pressure_bar(bar, entry, parts)`**: the influence in blue, the rest of the pressure in orange on top of it, capped at 100, and a gold line at the threshold.
- **`_draw_wars(rect, manager)`**: the wars box.
  - **At peace:** "Your nation is at peace." and the last 3 treaties.
  - **At war, the header:**
    - A tab for each war.
    - The sides and the months at war.
    - The war score as the player's reports give it (`reported_war_score`, which inflated reports can distort; see `commanderGraft`) and its parts.
    - Morale against morale, and our men per enemy man (`position`).
    - Who holds diplomacy (`player_controls`).
  - **Not in talks:**
    - **Sue for peace**, or why it can't be done (`can_sue`).
    - **Ask <major> for arms**, with its last result or why it can't be asked (`can_request_aid`).
  - **In talks:**
    - A counter-offer, if one is open: the terms the enemy offered and what they are worth to us. Those terms are ticked once.
    - Each available term, with a tick box, its value to us given the other terms (`term_value`) and its text.
    - The deal: what it is worth to us against what they'd give, and whether they would accept (`manager.deal`).
    - **Propose peace** and **Leave talks**.
