# commandRights.py

Who commands what. `CommandRightsMixin` is mixed into `simulation.Simulation` (`self` is the simulation).

- **With the War ministry** (the player's faction holds it), the player commands the whole army: orders, appointing and relieving commanders, moving units around the order of battle, new HQs.
- **Without it**, the player commands only their "command": the HQ they lead and everything under it, all the way down (militia only while they also hold the Interior). There they give orders, appoint commanders to the units under them and move those units between the HQs of their command. They can't relieve anyone, create HQs or touch the rest of the army.
- The Main HQ answers to the ministry. A player left at its head without the ministry is moved by the government to another HQ. Now and then (8% a month) the government moves them again, by the minister's opinion of them: to a bigger command, a smaller one, or with their HQ put under another.

The rank rules (`appoint_rank_limit`, `outranked_by`, `player_can_lead`, `commander_candidates`) and `ministry_of_unit` / `player_holds_ministry` live in `simulation.py`; a family's commands (`fief_commands`, `feudal_player`) in `statePolitics.py`.

## Values

| Name | Meaning |
| --- | --- |
| `NEW_HQ_MEN` | 50: the staff and escort a new HQ takes from the province's recruits. |
| `NEW_HQ_AP` | 1: AP for the player to create an HQ. |
| `POSTING_CHANCE` | 0.08: each month, the chance the government reconsiders the player's command. |
| `LIKED`, `DISLIKED` | 30 and -20: the war minister's opinion of the player from which they get a bigger, or a smaller, command. |

## `CommandRightsMixin` methods

- **`player_led_unit()`**: the unit the player commands in person, if it belongs to the player's country (a commission in a sibling nation's army counts). Else None.
- **`player_command_ids()`**: ids of the HQ the player leads and every unit under it. Empty while they lead the Main HQ, which answers to the ministry.
- **`under_player_command(unit)`**: True if the unit is in the player's command and its ministry is War, or one the player holds (Interior for militia).
- **`holds_war_ministry()`**: `player_holds_ministry("war")`.
- **`command_refusal(unit, action, parent=None)`**: why the player can't do `action` to the unit, "" if they can. Actions: `order`, `appoint`, `relieve`, `reorganize` (put it under `parent`), `create_hq`.
  - A family's fief militia may be ordered and given a commander, nothing else.
  - Another nation's unit is "Not our unit" unless it is in the player's command in a sibling nation.
  - With the unit's ministry, everything is allowed.
  - Without it: order units in the command; appoint commanders under the player's own HQ, but not to it; reorganize between HQs of the command. Relieving and creating HQs need the War ministry. Each refusal adds why the ministry isn't ours (`ministry_refusal`).
- **`create_hq(parent_id, by=None, name=None)`**: a new HQ under an HQ, in its province, with 50 men from the province's recruits. For the player (`by` with Personality 0) it checks `command_refusal` and charges 1 AP. Returns `(ok, text, hq)`.
- **`_form_hq(parent, name)`**: creates the HQ unit: 50 men, no commander, logistics 40, supply 50, ready. It goes into the province, and into the parent's list before the parent's HQs of other ministries (Home Army, navy).
- **`_new_hq_name(nation, kind="Brigade")`**: the first free "Nth Brigade HQ" (or Division).
- **`_form_field_command(nation, opinion, rng)`**: when there is no HQ to send the player to, forms "Nth Division HQ" under the Main HQ with a share of its regiments (War-ministry infantry, cavalry and artillery, not naval). The minister liking the player gives half the men, the biggest first; disliking, a quarter, the smallest first; otherwise a third, at random.
- **`_posting_rng(what)`**: a random generator seeded by the date and the player, so not every game reposts on the same day.
- **`daily_player_posting()`**: a player at the head of the Main HQ without the War ministry is given another HQ (not for a family).
- **`monthly_player_posting()`**: with 8% a month (not while holding War, not a family): with no command the player gets one; with a middling opinion, half the time their HQ is put under another; otherwise they are reposted.
- **`_minister_opinion_of_player()`**: the war minister's opinion of the player (0 if none).
- **`_other_hqs(nation, exclude=())`**: the nation's War-ministry HQs except the Main HQ, naval ones and those excluded.
- **`_repost_player(why, rng, demote=False, bigger=False)`**: moves the player to another HQ. `demote` gives the smallest; `bigger`, or the minister liking them, the biggest; dislike the smallest; otherwise one at random. If there is none, a field command is formed. The player leaves their old unit (the Main HQ gets the minister's pick), the target's commander goes to the staff, and the player takes the target. They are told. Returns the new HQ.
- **`_fill_main_hq(main)`**: the war minister's pick (`pick_person`) for the Main HQ from its candidates, promoted to the rank it needs.
- **`_reattach_player_hq(led, rng)`**: puts the player's HQ under another HQ outside the player's command, or under the Main HQ, chosen at random; the player is told.
- **`_tell_player(text)`**: writes to the country's politics log and to `player_messages`, which `game.py` shows in the message bar.

## Functions

- **`_ordinal(n)`**: 1 → "1st", 2 → "2nd", 11 → "11th".
