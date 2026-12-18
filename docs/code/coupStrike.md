# coupStrike.py

Coup points: how a coup that has struck wins. `CoupStrikeMixin` is mixed into `simulation.Simulation`, alongside `coups.py`, which holds the plot (`coup_state`, `coup_members`, `coup_forces`, `coup_follow_odds`, `follow_chance`).

A coup wins when it reaches 55 coup points within 24 hours; short of them it becomes a revolt. The points come from:
- **Units that turned**: 45 x the coup's share of the nation's land men (its own men against the government's, so fighting moves it). Inland, 60.
- **Ships that flipped** (only where the capital is a port): 20 x the coup's share of the navy's warship tons. A captain in the plot brings their ship; when a naval HQ goes over, each of its ships follows by its captain's chance, and its marines like any unit under it.
- **The capital province**: 10 while the coup controls it (the battle there won, or the garrison gone).
- **Places in the capital** (`QgizFiles/coups.json`): the government's buildings, the police, the telegraph, the newspapers and, in a port, the harbour master. They are worth 35 together (40 inland), in proportion to their points, and can be taken only once the capital province is ours. The player sends each unit there against a place (`assign_coup_unit`); the rest go where they help most (`coup_street_plan`). Every hour each place with men sent against it may fall against its guard, and loyal troops who outnumber ours try to win back what the coup holds.
- **Momentum**: past 30 points, wavering units still loyal may go over each hour, in and next to the capital first; holding the telegraph and the papers spreads the news to the rest of the country.

Rolls are seeded (`random.Random(...)`).

## `coups.json`

`sites`: for each nation tag (and `default`), a list of places: `name`, `kind` (`government`, `police`, `media`, `port`), `points` (their share of the sites' weight) and `guard` (men holding it). Uruguay's: Casa de Gobierno (9, 120 men), the Cabildo (6, 40), the Ministerio de Guerra (5, 60), the Jefatura de Policía (4, 150), the Telégrafo Nacional (4, 20), El Día (3, 10), El Siglo (2, 10), the Capitanía del Puerto (2, 40). Argentina has its own list, with bigger guards.

## Values

| Name | Meaning |
| --- | --- |
| `COUP_WIN` | 55: points that win at once. |
| `COUP_HOURS` | 24: hours to reach them. |
| `ARMY_WEIGHT`, `NAVY_WEIGHT`, `SITES_WEIGHT` | 45, 20 and 35 points for a capital on the water. |
| `INLAND_ARMY_WEIGHT`, `INLAND_SITES_WEIGHT` | 60 and 40 inland, with no navy. |
| `TAKE_RATE` | 0.6: a place falls in an hour with 0.6 x men sent / (men + guard) x our share of the men in the capital. |
| `RETAKE_RATE` | 0.25: loyal troops who outnumber ours win a place back with 0.25 x their share an hour; half that where our men hold it. |
| `MOMENTUM_FROM` | 30: points past which wavering units go over. |
| `MOMENTUM_RATE` | 0.12 an hour x (points - 30) / 100 x the unit's follow chance. |
| `FAR_REACH` | 0.2: the factor on that away from the capital, rising to 1 as we hold the media places. |
| `CAPITAL_POINTS` | 10 for holding the capital province. |
| `STREET_SKIP` | Unit types that don't storm buildings: 4 columns, 5 HQs. |
| `_SITES` | The places loaded from `coups.json` (cached). |

Coup state fields used (`coup_state()`): `nation`, `rebel` (the coup nation's tag), `phase` (`"striking"`, `"revolt"`...), `hq`, `units`, `objectives`, `sites_held` (names), `street_orders` (`{unit id: place}`).

## Functions

- **`site_specs(tag)`**: copies of the nation's places (or the default list).

## `CoupStrikeMixin` methods

- **`coastal_capital(tag)`**: True if the capital is a port, so the navy counts.
- **`coup_sites(tag)`**: the capital's places with their `value` in points (the sites' weight shared by `points`) and their guard. The harbour master only in a port. With the "censor" objective (muzzle the press) the media places' guards are halved.
- **`_counts_for_coup(unit, coastal)`**: land men that count: everyone's, plus the navy's marines and brigades by the water.
- **`coup_ship_odds(unit_odds=None)`**: `{ship id: chance it goes over}`: for each naval HQ whose unit may go over, its warships by that chance x the captain's follow chance; a captain in the plot brings their ship (1.0). Empty for an inland capital or interned ships.
- **`_navy_tons(tag, rebel=None)`**: `(the coup's warship tons, all the nation's)`.
- **`_flip_ships(ships, rebel)`**: the ships go over where they lie. A whole task force changes flag; one only partly flipping splits (a new force at sea, or docked ships in port). Loose flipped ships then group.
- **`_group_coup_ships(rebel)`**: flipped ships out of any task force form one per place, at sea or docked.
- **`_ships_to_sea(rebel)`**: a coup turned revolt: its task forces in port put to sea.
- **`coup_points()`**: `{"army", "navy", "sites", "capital", "total", "coastal"}`. During the strike, from what is held. Before it, what the coup can expect: the navy by the ships' odds, and the places and capital only if our expected men in the capital outnumber the loyal ones (the places then by our expected share).
- **`coup_capital_odds()`**: before the strike, `(our men expected in the capital, loyal men expected)`.
- **`_expected_in_capital(tag)`**: the men in the capital (and the player's own unit, which strikes from there) split by each unit's follow odds.
- **`_men_in_capital(tag, rebel, capital)`**: `(ours, loyal)` men in the capital now.
- **`coup_capital_held()`**: during the strike, True if the coup nation controls the capital province.
- **`coup_street_units()`**: the coup's fighting units in the capital, biggest first.
- **`assign_coup_unit(unit_id, site_name=None)`**: the player sends a unit against a place, or to hold one we have; None lets it choose. Only while striking and holding the capital. Returns `(ok, text)`.
- **`coup_street_plan()`**: `{unit id: (place, by the player?)}`. The player's orders first; the other units, biggest first, go to the open place where they add the most: its value x the rise in men / (men + guard).
- **`street_fighting()`**: an hour in the streets: places are taken and retaken (rates above), and the news is told. Returns it.
- **`coup_momentum(points)`**: past 30 points, rolls each loyal unit of the nation (not the Main HQ) to go over alone, without the units under it. Those that do are transferred to the coup nation under its HQ. Returns them.
