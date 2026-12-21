# elections.py

Presidential elections and campaigning politicians. `ElectionsMixin` is mixed into `politics.PoliticsManager` (`self` is the politics manager; `self.nations` is `{tag: nation politics}`). House elections and seat counts are in `government.py`.

- **Presidency** (`politics.json`: a nation's `presidency` with `term`, `next`, `by`, `gran_elector`). When the term ends the General Assembly (both houses together) elects the president. The party with the most seats names its candidate: its leader, unless the leader is the sitting president (no immediate re-election), else its most influential politician. A new party in power forms a new cabinet.
- **Argentina** (`"by": "electoral_college"`, `"gran_elector": true`) keeps the 1853 constitution. Each district elects a full slate of electors, twice its deputies and senators, and the list with the most votes takes them all. An absolute majority of electors elects; short of one, Congress picks between the two leaders by its seats. The outgoing president, the "gran elector", names his party's candidate: the scenario's `"role": "candidate"` leader while he lives and stays in the party (Manuel Quintana for 1904), else the one he thinks best of, his own faction's men first. The tally is kept in `presidency["college"]`.
- **Campaigning.** In the 6 months before any election each party sends its politicians (people type 3) out, one district each: their own if it is contested (the party has 20–60% there), else the least covered contested district (the most populous first). A campaigner adds `1 + influence / 25 + political skill / 50` to their party's vote there, up to 8 a party in a district. The player may campaign in a district themselves for 10 IP. Assignments are kept in `politics.campaigners` as `[district key, party id, person id]` and cleared after the election.
- A junta holds no elections. A short coup's general election (`politics.general_election`, `[year, month]`) elects every house and then the president.

## Values

| Name | Meaning |
| --- | --- |
| `CAMPAIGN_MONTHS` | 6: the campaign season before an election. |
| `CAMPAIGN_DISTRICT_MAX` | 8.0: the most support one party's campaigners can add in a district. |
| `CAMPAIGN_HERE_IP` | 10: IP for the player to campaign. |
| `CONTESTED` | (20, 60): a district is contested for a party whose support there is in this range. |
| `GRAN_ELECTOR_FACTION` | +20 to the score of the outgoing president's own faction's men. |

Nation politics fields used: `presidency` (`term` in years, `next` and `last` as `[year, month]`, `college`), `campaigners`, `general_election`, `interim`, `junta`, `campaign_boost`.

## Functions

- **`_add_months(year, month, months)`**: `[year, month]` that many months later.

## `ElectionsMixin` methods

- **`presidency_spec(tag)`**: the nation's `presidency` entry from `politics.json` (`gov_spec`).
- **`setup_presidency(tag)`**: makes `politics.presidency` from it if missing (term, next election, last).
- **`junta_of(tag)`**: the junta record, if a junta rules.
- **`next_election(tag)`**: `(year, month)` of the soonest election of any kind (a house, the presidency, a general election); None under a junta or with none.
- **`campaign_season(tag)`**: True within 6 months of the next election.
- **`district_of(tag, province_id)`**: the key of the district a province votes in: the province's owner where districts are states (Argentina), else the province id.
- **`campaigners_in(tag, district_key)`**: `[(party id, person)]` campaigning there, living ones only.
- **`campaigner_shift(person)`** (static): what one campaigner adds.
- **`district_campaign(tag, district_key)`**: `{party: support added}` in the district, each party capped at 8.
- **`_politicians(tag, party_id)`**: the party's free adult politicians of the country (type 3, job 0 or 3, not the player, not prisoners).
- **`assign_campaigners(tag)`**: in the campaign season, sends every non-abstaining party's politicians out, most influential first, keeping the player's own assignment. Returns how many are out.
- **`campaign_here(person, province_id)`**: the player campaigns in the province's district: checks there are elections, no civil war, the season, and 10 IP. Returns `(ok, text)`.
- **`presidential_candidate(tag, party_id)`**: the party's leader if alive, free, not the player and not the sitting president; else its most influential politician aged 30+ (anyone of the party if it has no politicians).
- **`_assembly_seats(politics)`**: `{party: seats}` in both houses together.
- **`electoral_college(tag, rng=None)`**: the electors by district (`house_seats_by_district`, `district_votes`). Returns `{"electors": [[party, n]], "total": n, "districts": [[name, party, n]]}`.
- **`_gran_elector_pick(tag, party_id)`**: the outgoing president's pick for his party, if he is of it: the scenario's named candidate if alive in the party, else the politician aged 30+ with the best influence + the president's opinion of them (+20 for his faction). Never himself.
- **`college_text(tag)`**: a line for the Politics window and `GOV`: the last tally, or the college's size before the first vote. "" where there is no college.
- **`elect_president(tag)`**: elects the president (see above), seeding the college's vote on the date. Sets the next election, the head of state and ruling party, forms a new government if the party changed, and logs it. Returns the winner, or None.
- **`general_election(tag)`**: every house in turn (`hold_election`), then the president; clears the campaign, the general election and the interim government.
- **`elections_month(tag)`**: monthly: nothing under a junta. Otherwise holds a due general election, or assigns campaigners and elects the president when the term is up and there is no civil war. House elections come from `_elections_due` in `government.py`.
