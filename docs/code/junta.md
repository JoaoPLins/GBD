# junta.py

The government a coup puts in power: the Junta window's decisions and the officers' support. `JuntaMixin` is mixed into `simulation.Simulation` (`self` is the simulation).

A long coup rules as a junta (`politics.junta`), a short one as an interim government until the general election (`politics.interim`). Either keeps the officers' support (0–100, starting at 60). Each month it drifts toward 50, plus a quarter of what the coup's officers think of the head of state, less a quarter of the tension, +10 while the army keeps its pledged money. Low support breeds the officers' own plots: under 35 it adds to their pressure (`aiCoups.py`). Only the player's own coup government (`by_player`) has the window; an AI junta rules by itself.

## Values

| Name | Meaning |
| --- | --- |
| `DRIFT` | 3: support moves at most this much a month toward its target. |
| `PLEDGE_SUPPORT` | +10 to the target while the budget keeps an `army_pledge`. |
| `LOW_SUPPORT` | 35: under it the officers start to plot. |
| `PURGE_LOYALTY`, `PURGE_MAX` | The purge arrests up to 3 commanders under 35 loyalty. |
| `ELECTION_MONTHS` | 6: months until a promised (or postponed) election. |
| `DECISIONS` | `key: (label, AP, IP, months before it can be taken again, kinds of government it is for, description)`. See below. |
| `DECISION_ORDER` | The order they are listed in. |

| Key | Label | AP, IP, wait | For | Effect |
| --- | --- | --- | --- | --- |
| `reward` | Reward the officers | 1, 25, 6 | both | The coup's officers +10 opinion of the player and the head of state for 2 years; support +12. |
| `martial_law` | Martial law | 1, 20, 6 | both | Tension -20, the bar -10, support -5. |
| `purge` | Purge the disloyal | 1, 40, 12 | both | Arrests every member of a known plot and up to 3 army commanders under 35 loyalty (not the coup's men, the head or the player; not naval units); tension +5, support +5. |
| `pay` | Raise the army's pay | 1, 30, 12 | both | The army's share of revenue +10 points and the pledge +0.10; tension +5, support +10. |
| `reopen_congress` | Reopen the congress | 1, 30, 24 | both | Only with the bar at -70 or lower: the bar to -40, tension -15, support -10. |
| `promise_elections` | Promise elections | 1, 30, 12 | junta | An election in 6 months: the junta becomes an interim government; tension -25, support -15. |
| `postpone` | Postpone the elections | 1, 20, 6 | interim | The election 6 months later; tension +10, support +5. |
| `proclaim_junta` | Proclaim a junta | 1, 40, 12 | interim | No elections; the bar to -90, tension +20, support +5. |

The regime record (`state.junta` or `state.interim`, a dict) holds `members` (the coup's people), `support`, `since` ([year, month]), `by_player`, and `used` (`{decision: [year, month]}` when each was last taken).

## Functions

- **`_months_between(a, b)`**: months from `[year, month]` a to b.

## `JuntaMixin` methods

- **`coup_regime(tag=None)`**: `("junta", record)` or `("interim", record)` for the coup government ruling the nation (the player's country by default), else `(None, None)`. An interim record counts only while a general election is set.
- **`junta_refusal(tag=None)`**: why the player can't decide ("" if they can): no coup government, another plot's junta, or the player dead or a prisoner.
- **`junta_members(tag=None)`**: the coup's people still alive and free.
- **`junta_support(tag=None)`**: the support.
- **`_support_target(tag, regime)`**: where support heads: 50 + the members' average opinion of the head / 4 - tension / 4, +10 with the pledge; 0 to 100.
- **`monthly_junta()`**: in every nation a coup government rules, moves support up to 3 toward its target.
- **`_add_support(regime, value)`**: changes support, kept 0–100.
- **`junta_decisions(tag=None)`**: for the window: `(key, label, AP, IP, possible, why not, description)` of each decision for this kind of government.
- **`_decision_refusal(tag, key)`**: why a decision can't be taken now ("" if it can): the general refusal, the wrong kind of government, its wait not over, the congress already sitting, or too few AP or IP.
- **`take_junta_decision(key, tag=None)`**: pays, runs `_decide_<key>` under the state lock, records the month it was used (on the record as it is afterwards, since promise and proclaim swap the record) and logs it. Returns `(ok, text)`.
- **`_decide_reward`**, **`_decide_martial_law`**, **`_decide_purge`**, **`_decide_pay`**, **`_decide_reopen_congress`**, **`_decide_promise_elections`**, **`_decide_postpone`**, **`_decide_proclaim_junta`** `(tag, state, regime, player)`: each decision's effect (table above); each returns its text. A purge that catches a known plot breaks it (`_ai_plot_broken`). Promising elections moves the record from `junta` to `interim`; proclaiming a junta moves it back and clears the election and campaigners.
- **`junta_summary(tag=None)`**: `(label, value)` lines for the window and the console: kind, head of state, since when, support and its target, tension, the bar, the election date (interim), and a known plot.
