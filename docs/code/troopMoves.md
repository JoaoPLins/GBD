# troopMoves.py

Splitting and merging units, and moving troops by sea. `TroopMovesMixin` is mixed into `simulation.Simulation`, so `self` is the simulation. The HQ window's unit card offers Split in half, Split off a third and Merge in. A right click on a place a unit can't march to starts a voyage.

## Values

| Name | Value | Meaning |
| --- | --- | --- |
| `AT_SEA` | 18 | The unit's status while aboard a troop ship. It can't fight, isn't seen and draws no supply. |
| `MARCH_HOURS` | 13 | Hours to march one province, rests included. Used only for the plan's time estimate. |
| `FRIENDLY` | `(navy.HOME, navy.ALLIED)` | Port standings where troops may embark and land. Allied means an alliance or basing rights. |
| `RAISE_STEAM` | 6 | Hours to raise steam before leaving the embarkation port. Used in the estimate. |
| `SPLIT_MIN_MEN` | 10 | Neither part of a split may have fewer men than this. |
| `SPLIT_SHARES` | (0.5, 1/3) | The shares the HQ window offers when splitting. |
| `NO_SPLIT_TYPES` | (5,) | Unit types that can't split, merge or (for now) go by sea: HQs. |

**A sea move** is stored in `self.sea_moves` as `{unit id (str): dict}`. Each dict has these keys:

| Key | Meaning |
| --- | --- |
| `unit_id`, `tf_id` | The unit, and the transport task force carrying it. |
| `embark`, `land` | The embarkation port and the landing port. `land` may change if that port is lost. |
| `destination` | Where the unit marches after landing. |
| `phase` | `to_port` (marching to the ships) or `at_sea` (aboard). |
| `aboard` | `{ship id: men}` aboard each ship. |

## `TroopMovesMixin`

### Splitting

- **`can_split(unit, share)`**: returns `(ok, why not)`. A unit can split when all of these hold:
  - It is not an HQ.
  - Both parts would keep at least 10 men.
  - It is not in battle, not marching and not on a sea move.
  - It is not in reserve (status 0).
- **`split_unit(unit_id, share)`**: splits a new unit off, named "<name>, Detachment N" (`create_unit`, no commander), and returns `(ok, text, new unit)`.
  - The new unit takes the same type, place, home and army.
  - It takes `share` of the men, and the same share (rounded down) of the reserve, horses (`transport_H`), wagons (`transport_V`), supply, ammo, target size and each weapon.
  - It copies morale, organization, experience, fatigue, `out_of_supply` and `preferred_equipment`.
  - It takes `share` of the officers, the most junior first.
  - It is added to the province's lists and to its home's, and is listed in the order of battle right after the unit it came from, under the same parent.
  - Logistics and leadership are recalculated for both parts.
- **`_detachment_name(unit)`**: "<base>, Detachment N" with the first N not in use. Any detachment suffix already on the name is dropped first.

### Merging

- **`can_merge(unit, other)`**: returns `(ok, why not)` for merging `other` into `unit`. The merge is allowed when all of these hold:
  - They are two different units, and neither is an HQ.
  - They are of the same root nation and the same type, in the same province.
  - Both are naval units, or neither is.
  - `other` is not led by the player (the player's own unit can only be the one merged into).
  - Neither is in battle, marching, on a sea move, mobilizing or in reserve (status 0).
- **`merge_candidates(unit)`**: `[(other, ok, why)]` for every unit of the same type and army standing in the same province. The HQ window lists them.
- **`merge_units(unit_id, other_id)`**: `other` joins `unit`, and `other` is removed. Returns `(ok, text)`.
  - Morale, organization, experience and fatigue are averaged by men.
  - Men, reserve, horses, wagons, supply, ammo, target size and weapons are added together.
  - `other`'s commander takes over `unit` if it has no commander. Otherwise they join the Main HQ staff (`_relieved_to_staff`).
  - `other`'s officers come along, the most senior first, while `officer_cap` allows. The rest go to the Main HQ, or are left without a post.
  - The units under `other` now answer to `unit`.

### Moving by sea

The navy carries the army's men whoever commands it: a navy run by its own chief lends its troop ships too. A new order cancels the voyage while the unit is still marching to the ships, but not once the men are aboard.

- **`_sea_moves()`**: the `sea_moves` dict. It is created if missing.
- **`sea_move_of(unit_id)`**: the unit's voyage, or None.
- **`cancel_sea_move(unit_id)`**: ends a voyage still in `to_port`. Returns False if the men are already aboard.
- **`_land_hops(unit, start)`**: `{land province: provinces to march}` from `start`, counted the way pathing would send the unit.
  - Supply columns avoid the provinces `blocked_for` them.
  - Every unit avoids neutral land, unless it is standing on it.
- **`_friendly_ports(nation)`**: the ports that are home or allied for the nation.
- **`_troop_lifts(nation)`**: `[(port, ships, task force or None)]`, the troop ships free to carry men. There are two kinds of lift:
  - All the docked troop ships of the root nation in a port that are in no task force, can sail and have no crew landed.
  - Each transport task force in port that is idle, not in battle and not already on a voyage.
- **`plan_sea_move(unit, destination)`**: returns `(plan, why not)`.
  - It refuses these cases:
    - The destination is water.
    - The unit is an HQ.
    - There is no friendly port the unit can march to.
    - There is no friendly port near the objective (one it can march on from).
    - There are no free troop ships.
    - No lift has room for every man. The text then gives the most it can carry and says to split the unit.
  - Otherwise it tries every lift, embarkation port and landing port, and picks the soonest arrival. The estimate is: the later of the march to the port and the ships' sail there, plus 6 hours of steam, plus the voyage, plus the march from the landing port. Each step takes the time of the slowest ship (`navy.step_hours`), and the routes respect the deepest draft (`navy.path`).
  - The plan holds `port`, `ships`, `tf_id`, `embark`, `land` and `hours`.
- **`order_sea_move(unit_id, destination)`**: carries out the plan and returns `(ok, text)`, with the ports and about how many days.
  - It forms a transport task force from loose ships if needed.
  - It marches the unit to the embarkation port and sails the ships there.
  - It records the move in phase `to_port`.
- **`_place_name(province_id)`**: a province's name.
- **`_sea_note(unit, text)`**: a message to the unit's nation, through the navy's messages (`navy._tell`).
- **`sea_moves_tick()`**: runs every hour and moves each voyage on. A voyage whose unit is gone empties its ships.
- **`_sea_to_port(unit, move, tf)`**: the `to_port` phase.
  - **Calling it off.** The voyage ends, with a note, if:
    - the ships are gone
    - the unit can no longer march to the port
    - the ships can't sail there
  - **Embarking.** Once both are in port, the unit is standing still and it is out of battle, the men go aboard ship by ship (`ship.troops`, `aboard`). It fails if the men no longer fit, and the note says to split the unit.
  - **Sailing.** The task force sails for the landing port. The unit leaves the province, takes status `AT_SEA`, and its spotting and detectability are recalculated. The phase becomes `at_sea`.
- **`_sea_voyage(unit, move, tf)`**: the `at_sea` phase.
  - **Losses.** Men aboard a ship that has left the task force (sunk) are lost. If no one is left, the unit is removed: "went down with its ships".
  - **Moving.** The unit moves with the ships.
  - **Landing.** In port at the landing port, it goes ashore (`_go_ashore`).
  - **Lost port.** If the landing port stops being friendly, or the ships can't sail there, they make for the nearest friendly port, which becomes the new landing port.
- **`_go_ashore(unit, move, tf)`**: lands the unit at the landing port.
  - The ships are emptied.
  - The unit takes status 1 (ready) and joins the province.
  - It marches on to its destination.
- **`_unload_ships(move, tf)`**: takes the men listed in `aboard` off the ships.
- **`_leave_province(unit)`**: removes the unit from its province's `units_in_here`.
