# politicsWindow.py

The Politics window (P). It shows the politics of the player's nation. A rebel player sees the politics of the nation they broke away from.

- **Balance of power**: the bar from the executive (-100) to parliament (+100), split into its ranges. A nation without a legislature shows two parties at the ends instead.
- **State of the nation**: government, president or junta, tension, and the player's party.
- **Parties**: each party and its factions.
- **Recent politics**: the politics log.
- **Legislature**: each house as a hemicycle.
- **Cabinet**: the ministries.
- **Provinces**: party support by province, with campaigners in the campaign season.
- **Notable people**: the nation's adults of note.

The rules are in `politics.py`, `government.py` and `elections.py`. This window draws them and calls their actions.

## Values

| Name | Meaning |
| --- | --- |
| `PERSON_TYPES` | Labels for the person types: 0 Spy, 1 Army, 2 Engineer, 3 Politician, 4 Agitator, 5 Notable. |
| `SWITCH_ACCENT` | The purple of the party, campaign and ask-for-a-ministry buttons. |
| `EXECUTIVE_COLOR`, `PARLIAMENT_COLOR` | The two ends of the balance bar. |
| `EMPTY_SEAT` | Grey for a seat no party holds. |
| `TURNCOAT_OPINION`, `TURNCOAT_MONTHS` | -30 for 24 months. The "Turncoat" opinion that every member of the old party takes of a player who changes party. |

Imported from `politics`:

| Name | Meaning |
| --- | --- |
| `CAMPAIGN_COST` | Influence points a campaign costs. |
| `CAMPAIGN_SHIFT` | Vote share gained at the next election, or support where there are no houses. |
| `CAMPAIGN_TENSION`, `CAMPAIGN_TENSION_CHANCE` | The tension a campaign may add, and the chance it does. |
| `PERSONALITY_NAMES` | Temper labels. |

## `PoliticsWindow(LogisticsWindow)`

It has no state of its own. It reuses the logistics window's panel, lists and buttons.

- **`politics()`**: the `PoliticsManager`.
- **`nation_politics()`**: the `NationPolitics` of the player's nation. If the nation has none, it uses the nation it is `rebel_of`.
- **`_person_name(person)`**: "First Family", or "-" for nobody.
- **`switch_player_party(party_id)`**: the player joins another party.
  - Every member of the old party gets a "Turncoat" opinion of them: -30 for 24 months.
  - The player gets a faction of the new party (`pick_faction(aligned=True)`).
  - The factions are recounted, and the move is logged.
  - The button is disabled during a civil war.
- **`lobby()`**: campaigns for the player's party (`politics.campaign`).
- **`campaign_in(province_id)`**: the player campaigns in a province in the campaign season (`campaign_here`, 10 IP). The result appears as a notice.
- **`ask_ministry(key)`**: asks the president for a ministry (`politics.ask_ministry`). The result appears as a notice.
- **`_draw_balance(rect, manager, politics)`**: the bar.
  - Each range (`politics.ranges`) is a segment tinted toward its end. The current range is outlined.
  - A thin line marks where the balance is heading (`last_target`), and a triangle marks where it is.
  - Above the bar: the balance and its drift.
  - Below the bar: the current range's text and its monthly tension.
- **`_draw_state(area, manager, politics)`**:
  - **Government**: the ruling party.
  - **President or Junta**: who holds it, with a note:
    - "N officers, no elections" for a junta.
    - "interim; elections M/Y" while an interim government waits for its election.
    - "until M/Y" for a president.
  - The electoral college tally where there is one (`college_text`).
  - **Tension meter**: green, amber from 50, red past `revolt_tension`, with a mark at the threshold.
  - "CIVIL WAR: ..." while a civil war lasts.
  - **Your party**: the player's party, with a "Join the X" button for each other party (disabled during a civil war).
  - **Campaign**: the button, its cost, what the player has, and what it gives.
- **`_draw_parties(area, manager, politics)`**: one row per party and one under it for each of its factions.

  | Column | Meaning |
  | --- | --- |
  | Party / faction | The name. |
  | Power | For a party, `power_of`. For a faction, its share of the party (`faction_share`). |
  | Popular, Elites | Party support among the people and among the elites. Parties only. |
  | Leader | The party's or the faction's leader. |
- **`_draw_provinces(area, manager, politics)`**: the nation's land provinces, sorted by support for the right party.

  | Column | Meaning |
  | --- | --- |
  | Province | The name. In red, with the holder in brackets, if someone else occupies it. |
  | Held by | The party in political control. |
  | One column per party | That party's support there. |
  | Campaigners | Campaign season only: who campaigns in the district. |

  In the campaign season a click on a row campaigns there for the player.
- **`_draw_people(area, manager, politics)`**: up to 80 adults of the nation who are officers, politicians, agitators or notables, sorted by influence (`sort_value`, which hides what the player doesn't know).

  | Column | Meaning |
  | --- | --- |
  | Name | The name. |
  | Party | The party as the player sees it (`view_party`). |
  | Role | Their person type. |
  | Temper | Personality, if `reveals`. |
  | Loyal | Loyalty, if known. Green from 60, amber from 35, red under that. |
  | You | Their opinion of the player (`view_opinion`), or "?". |
- **`_draw_legislature(area, manager, politics)`**: the houses side by side, the biggest first.
  - Each house shows its name, the hemicycle, and seats by party ("(abst.)" for a party that abstains).
  - Under that: the majority and the next election with its term.
- **`_draw_hemicycle(rect, house, manager, politics)`**: draws the seats as dots.
  - The dots sit on about sqrt(total/4) rows of a half circle. Each row's seats are in proportion to its radius.
  - The dots are coloured by party in the bar's order from left to right. Seats left over are grey.
- **`_draw_cabinet(area, manager, politics)`**: one row per ministry (`ministry_specs`; "Ministry of" is dropped from the name).
  - The minister is shown as a link in their faction's colour, or "vacant".
  - Then "Yours" if the player's faction controls it. Otherwise an "Ask (chance%)" button, with why the player can't ask when they can't (`can_ask_ministry`).
  - Under each row is what the ministry gives (`government.MINISTRY_TEXT`).
  - At the bottom, the rule: asking costs `ASK_AP` and `ASK_IP`.
- **`_draw_log(area, manager)`**: the politics log, newest first.
- **`draw_open_button()`**: the "Politics (P)" button after the Industry button.
- **`draw()`**: dims the map, then draws:
  - The title "Politics - <nation>", with Close.
  - The balance box across the top.
  - **Left column**: state, parties and log.
  - **Middle column**: legislature, cabinet and provinces. Only the provinces if the nation has no houses or ministries.
  - **Right column**: the people.
