"""How fast a unit moves, by its type: horsemen ride faster than men on foot, guns and wagons
are slower.

- On the march a province takes STEP_HOURS / speed hours of marching (rests come on top, as
  before): infantry and militia 16, cavalry 10, supply columns 19, artillery 23.
- In battle (combat.py) an attack closes the distance at the attackers' pace (their speed,
  weighted by men), and guerrillas pull back at theirs.
- A unit that breaks or falls back is run down by a faster enemy that attacked it: the faster
  the pursuers against it (and the more of them), the more of its men are cut down or taken
  (combat.CombatManager._pursue). Cavalry catches infantry and guns; infantry gets away from
  guns but not from horsemen; a unit as fast as the enemy gets away clean.
"""

STEP_HOURS = 16
SPEED_BY_TYPE = {
	1: 1.0,     # infantry
	2: 1.6,     # cavalry
	3: 0.7,     # artillery: guns, limbers and caissons
	4: 0.85,    # supply columns: wagons
	5: 1.0,     # HQs
	6: 1.0,     # militia
}
TYPE_NAMES = {1: "infantry", 2: "cavalry", 3: "artillery", 4: "supply column", 5: "HQ", 6: "militia"}


def speed(unit):
	"""The unit's pace against infantry's (1.0)."""
	try:
		kind = int(getattr(unit, "type", 1) or 1)
	except (TypeError, ValueError):
		kind = 1
	return SPEED_BY_TYPE.get(kind, 1.0)


def step_hours(unit):
	"""Hours of marching for one province."""
	return max(1, int(round(STEP_HOURS / speed(unit))))


def group_speed(units):
	"""The pace of a body of units moving together in a fight: their speed weighted by men."""
	men = [(max(1, int(getattr(u, "soldiers", 0) or 0)), speed(u)) for u in units]
	total = sum(m for m, _ in men)
	return sum(m * v for m, v in men) / total if total else 1.0
