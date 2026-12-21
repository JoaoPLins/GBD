# fiefRivalry.py

Rivalry between the families of a Brazilian state of fiefs. It covers feuds and raids, ending a feud on terms, heirless fiefs, winning vassals, and the regional boss post. `FiefRivalryMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. In the UI it is the State window's Rivals tab.

The state is kept in `self.state_politics[tag]`, under the keys "feuds", "vacant", "approached", "raids" and "tributes". The fief structure (fiefs, lieges, bosses, governor) belongs to statePolitics.py. Every roll uses its own seeded `random.Random`.

A feud is no war:

- no land changes hands in battle;
- nobody is taken prisoner;
- no glory is won.

While a feud lasts, the two lords' men fight wherever they meet. `combat.py` asks `feud_enemies`, and such a battle carries `battle.feud = {"a": lord, "b": lord}`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `FEUD_HOPS` | 2 | A lord can feud with lords holding a fief within 2 provinces of one of theirs. |
| `RAID_HOPS` | 2 | Raiders come from within 2 provinces of the target fief. |
| `FEUD_AP`, `FEUD_IP` | 1, 10 | The player's cost to declare a feud. |
| `RAID_AP` | 1 | The player's cost to raid. |
| `PEACE_IP` | 20 | The player's cost to end a feud without terms. |
| `FEUD_WIN` | 3 | Points ahead at which a claimant takes the claimed fief. |
| `HOME_BONUS` | 1.25 | The defender's strength multiplier in the odds shown. |
| `RAID_DAYS` | 12 | A raid not settled by then fails. |
| `RAID_TYPES` | (1, 2, 3, 6) | Unit types that ride on a raid: infantry, cavalry, artillery, militia. |
| `RAID_DAMAGE` | 15 | Estancia (building type 4) health lost; it doesn't go below 10. |
| `RAID_LOOT`, `RAID_LOOT_CAP` | 0.12, 600 | Share of the rival's money carried off, capped. |
| `AI_FEUD_OPINION` | -30 | AI lords feud only with rivals they rate at this or worse. |
| `AI_FEUD_CHANCE` | 0.04 | Monthly chance an AI lord declares a feud: ×2 if aggressive, ×0.5 if defensive. |
| `AI_RAID_CHANCE` | 0.4 | Monthly chance an AI lord raids, if attack > 0.6 × defence. |
| `TERMS_AP` | 1 | The player's cost to demand terms. |
| `TERMS_LEAD` | tribute 1, fealty 2, fief 3 | Points ahead each term needs. |
| `TERMS_HARSH` | tribute 0, fealty 10, fief 20 | Subtracted from the chance the rival accepts. |
| `TERMS_WAIT` | 30 | Days before the same lord can demand terms again after a refusal. |
| `TRIBUTE_SHARE`, `TRIBUTE_MONTHS`, `TRIBUTE_MIN` | 0.10, 24, 20 | The tribute: 10% of the payer's money a month (at least 20), for 24 months. |
| `AI_TERMS_CHANCE` | 0.25 | Monthly chance an AI lord who is ahead demands terms. |
| `VACANT_DAYS` | 30 | Days an heirless fief stays open to seizure. |
| `SEIZE_AP`, `SEIZE_IP` | 1, 25 | The player's cost to seize a vacant fief. |
| `APPROACH_AP`, `APPROACH_DAYS` | 1, 60 | Courting a lord, and how long they listen to an offer. |
| `OFFER_AP`, `PROTECTION_IP` | 1, 20 | The cost of an offer: protection costs AP + IP, money costs AP + the money. |
| `MONEY_OFFERS` | (500, 1000, 2000) | The money offers available. |
| `CHALLENGE_AP`, `CHALLENGE_IP` | 1, 40 | The cost to challenge the boss. |
| `AI_BOSS_MARGIN`, `AI_BOSS_CHANCE` | 15, 0.08 | AI lords more than 15 power above the boss take the post with 8% a month. |
| `FAMILY_START_WEALTH` | 1500 | Not used in the code (the families' starting money is set elsewhere). |
| `FARM` | 4 | The estancia building type. |

## State entries

| Key | Shape |
|---|---|
| `feuds` | [{a, b (lord ids; a declared it), claim (province id or 0), since (day), score {str(id): points}, wait? {str(id): day}}] |
| `raids` | [{raider, rival, pid, units [ids], homes {unit id: home province}, since, fought}] |
| `tributes` | [{payer, payee, until (day), paid}] |
| `vacant` | {pid str: day the seizure window closes} |
| `approached` | {lord id str: day until which they listen to an offer} |

## FiefRivalryMixin

### Who fights whom

- **`_rivalry(tag)`**: the state's dict, with these keys filled in. None for a nation that isn't a state of fiefs.
- **`_feud_units()`**: {unit id: lord id} for every feuding lord's men. Cached per tick and per number of feuds.
- **`unit_lord(unit)`**: the feuding lord whose men these are.
- **`feud_enemies(unit_a, unit_b)`**: asked by combat.py. Whether these are the men of two lords at feud.
- **`feud_intruder(battle)`**: for combat's stand-off, the side whose lord doesn't hold the fief. That side has to move.

### Strength

- **`lord_units(tag, lord_id)`**: the units a lord can send.
  - For the player: every unit they command of types 1, 2, 3 and 6.
  - For any other lord: the militia of their fiefs and their vassals' fiefs.
- **`lord_strength(tag, lord_id, pid, hops=2)`**: men × (0.5 + morale/100) within `hops` of `pid`. Units at sea or in battle don't count.
- **`lord_power(tag, person)`**: influence + 5 per vassal + men / 200 (men count only if the person holds fiefs).

### Feuds

- **`feud_between(tag, a, b)`**, **`feuds_of(tag, person_id)`**: lookups.
- **`feud_targets(person=None)`**: lords holding a fief within 2 provinces of the person's fiefs, except the president.
- **`claimable_fiefs(person, rival)`**: the rival's fiefs next to one of the person's.
- **`declare_feud(rival_id, claim=0, by=None)`**: starts a feud.
  - The player pays 1 AP and 10 IP.
  - Any tribute between the two ends.
  - The rival holds "Feuds with my family" -30 for 36 months, and the president holds -5 for 12.
- **`_raid_target(tag, feud, raider_id)`**: returns (rival, fief): the claimed fief, else the first of the rival's fiefs near the raider, else any of their fiefs.
- **`raid_odds(rival_id, by=None)`**: returns (attack, defence, target). Defence is the rival's strength within 1 province × 1.25.
- **`raid_estancias(rival_id, by=None)`**: launches a raid.
  - Only one raid at a time per rival.
  - The player pays 1 AP.
  - Every raider that can path to the target marches, and its home is recorded.
- **`_raiders(tag, lord_id, pid)`**: the lord's units near the target that are of `RAID_TYPES` and not quartered, at sea, on another raid or in battle.
- **`daily_rivalry()`**: settles raids daily.
  - A feud battle at the target with raiders in it: the raid is marked `fought` and keeps going.
  - The feud ended: the raiders go home.
  - Raiders standing on the fief with no defenders: `won=True`.
  - No raiders left, none there or on the way, or more than 12 days out: `won=False`.
- **`_raid_done(tag, state, raid, feud, units, won)`**: settles a raid.
  - The winner of the raid scores a point.
  - A won raid burns the estancias; the raider gains 2 influence and the rival loses 3.
  - The raiders go home, then `_settle_feud` runs.
- **`_raid_home(state, raid, units)`**: removes the raid and marches the units home.
- **`_burn_estancias(pid, raider, rival)`**: estancias lose 15 health. Moves 12% of the rival's money, at most 600, to the raider. Returns the loot.
- **`_settle_feud(tag, state, feud)`**: a claimant (always `a`) 3 points ahead takes the claimed fief, and the feud ends.
- **`end_feud(rival_id)`**: the player pays 20 IP. The rival thinks +15 of the player for 24 months.

### Terms

- **`feud_lead(feud, person_id)`**: the person's score minus the other side's.
- **`terms_fiefs(by, rival)`**: the fiefs the winner may demand, the claimed one first.
- **`terms_open(rival_id, by=None)`**: {term: fief or 0} that may be demanded. It is empty while a refusal's wait lasts.
  - tribute: 1 point ahead.
  - fealty: 2 points ahead, if the rival isn't already their vassal and isn't the president.
  - fief: 3 points ahead, with a fief to take.
- **`tribute_amount(payer)`**: 10% of the payer's money, at least 20.
- **`terms_chance(rival_id, term, by=None)`**: the chance the rival accepts, clamped to 5-95%. It is the sum of:
  - 35;
  - 15 per point past what the term needs;
  - minus the term's harshness;
  - our men near their fiefs against all of theirs: +20 at 1.5× or more, +5 at even or more, else -15;
  - aggressive -15, defensive +15;
  - their opinion of us / 5.
- **`demand_terms(rival_id, term, by=None)`**: the player pays 1 AP. A player rival gets an event; an AI rival rolls the chance.
- **`_terms_label(by, rival, term, pid)`**: the text describing the terms.
- **`_accept_terms(tag, state, feud, by, rival, term, pid)`**: ends the feud and its raids. The winner gains 3 influence and the loser loses 3.
  - **tribute**: an entry is added for 24 months, and the payer holds -15 against the winner.
  - **fealty**: the rival swears to the winner (`_swear`). If the winner was the rival's own vassal, the winner's liege becomes the rival's old liege (or the governor). The rival holds -20.
  - **fief**: `grant_fief`.
- **`_refuse_terms(...)`**: the winner must wait 30 days before demanding terms again, and the rival holds "Demanded too much" -10.
- **`_offer_terms_event(tag, by, rival, term, pid)`**: the player's event, with "Yield" and "Fight on". The effect is `{"state": {kind: "feud_terms", ...}}`.
- **`answer_feud_terms(spec)`**: carries out the event's choice. It is called through `stateCrisis.state_event_choice`.
- **`monthly_tributes(tag, state)`**: each payer pays what they can. A tribute ends at its date, when either side dies, or when the payer has no fiefs left.
- **`tributes_of(tag, person_id)`**: returns (paid to them, paid by them).
- **`_ai_terms(tag, state, rng)`**: AI lords who are ahead demand terms (25%). Aggressive lords try fief, then fealty, then tribute; the others fealty, then tribute, then fief.
- **`grant_fief(tag, pid, person, why="")`**: the fief passes to `person`.
  - **The old lord**: holds "Took my land" -50 for 10 years. If left landless, they leave the lieges, and their vassals move to the new lord's liege.
  - **The new lord**: if they have no liege, it becomes their region's party boss, else the governor.
  - **The militia's commander**:
    - the old one is cleared;
    - for an AI lord, the first of `militia_candidates`;
    - for the player, someone else, unless the player leads no unit and has nobody else (then the player).
  - **The deputy**: replaced if not of the new family; the player names themselves.
  - Logs it and returns the text.

### Heirless fiefs

- **`fief_left_vacant(tag, pid)`**: called by statePolitics when a lord dies with no heir. The fief is vacant for 30 days.
- **`seizable_fiefs(person=None)`**: vacant fiefs next to the person's.
- **`_fief_garrison(tag, pid)`**: men in the fief's militia.
- **`seize_fief(pid, by=None)`**: needs strength within 1 province ≥ half the garrison. The player pays 1 AP and 25 IP. The president holds -5.
- **`_vacant_month(tag, state, rng)`**: monthly.
  - Neighbouring AI lords strong enough take a vacant fief with 50% (the strongest wins).
  - Once the window closes, the province's most influential notable gets it (`_pick_lord`).

### Vassals

- **`vassal_targets()`**: lords the player may try to win. They must be:
  - in the player's regions, or within 2 provinces;
  - not the player's vassals already;
  - not in the player's liege chain;
  - not the president.
- **`approach_lord(lord_id)`**: 1 AP. The lord listens to an offer for 60 days and holds "Courted me" +5. Returns the current odds.
- **`approached(lord_id)`**: whether the courting window is still open.
- **`vassal_chance(lord, offer, money=0)`**: the chance the lord swears to the player, clamped to 5-90%. It is the sum of:
  - 10;
  - the lord's opinion of the player / 2;
  - minus their opinion of their liege / 2;
  - (the player's influence - the liege's) / 3;
  - +10 for the same party, else -15;
  - the offer:
    - **protection**: our men near their fiefs against theirs (+20 at 1.5×, +5 at even, else -10), and +15 if the lord is in a feud;
    - **money**: money / 50;
  - `border_vassal_bonus` (borderWar).
- **`offer_vassalage(lord_id, offer="protection", money=1000)`**: the lord must have been courted.
  - **Money offers**: the money is paid at once; on a failure half comes back and the lord holds "Tried to buy me" -5.
  - **A failure**: the liege holds "Courts my vassals" -10.
  - **Success**: the lord swears to the player (`_swear`).

### The boss post

- **`boss_of(tag, region, party)`**: the region's boss for that party.
- **`player_boss_challenge()`**: (region, boss, the player's power, the boss's power) for the region of the player's first fief, or None.
- **`boss_chance()`**: 50 + 2 × (the player's power - the boss's), clamped to 5-90%.
- **`challenge_boss()`**: needs ≥ 80% of the boss's power, plus 1 AP and 40 IP.
  - **Failure**: the player loses 5 influence, and the boss holds -20.
  - **Success**: `_take_boss_post`.
- **`_take_boss_post(tag, region, person, boss)`**:
  - the person becomes boss and answers to the governor;
  - the old boss's vassals in the region, and the old boss, now answer to the person;
  - the old boss holds -30 for 5 years, and the person's old liege holds -10.

### Monthly

- **`monthly_rivalry()`**: for each state: vacant fiefs, tributes, AI feuds and raids, AI terms, AI bosses.
- **`_ai_feuds(tag, state, rng)`**:
  - A feud with a dead lord ends.
  - AI lords raid (40%) when attack > 0.6 × defence.
  - AI lords not already feuding may feud (4%, adjusted by temper) with the rival they rate lowest, at -30 or worse. Aggressive lords also claim a fief.
- **`_ai_bosses(tag, state, rng)`**: AI lords more than 15 power above their boss take the post (8%).
