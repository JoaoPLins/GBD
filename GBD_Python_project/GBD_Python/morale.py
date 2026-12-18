"""National morale, speeches and rallies.

* A nation's morale is the median morale of its fighting units, plus a little at peace so it
  recovers after a war. At war only speeches, rallies and victories raise it.
* Every unit drifts toward it: combat.regain moves a unit's morale a point toward its
  nation's morale every few hours, down as well as up.
* Speeches lift the morale of every unit of the nation at once, and so its median. The
  player gives them from the War window (action points and influence); at war the head of
  state and the party leaders of each side give them on their own once morale has sunk.
  A speech can't lift a unit past SPEECH_CEILING: words steady a beaten army, they don't win
  the war.
* Commanders rally their own unit when it has fallen well below the nation's morale.
* War wears a nation down: after the first month every day of war drains its units' morale,
  faster the worse its war score. That is what eventually brings a losing side to surrender.
"""
import random
import statistics
from savegame import Saveable

MORALE_FULL = 100
NON_COMBAT_TYPES = (4, 5)      # headquarters and supply columns don't set the mood

# Units only drift to the median, so without this the median could never climb back:
# at peace the nation's morale sits a little above it and units creep up.
PEACE_RECOVERY = 5

# Speeches.
SPEECH_AP = 1
SPEECH_IP = 15
SPEECH_COOLDOWN_DAYS = 7
SPEECH_BASE = 1
SPEECH_PER_POLITICS = 1 / 40      # politics 80 -> +2
SPEECH_PER_INFLUENCE = 1 / 50     # influence 75 -> +1.5
SPEECH_CEILING = 60               # a speech lifts no unit above this
NPC_SPEECH_CHANCE = 0.15          # each week, for a head of state or party leader at war...
NPC_SPEECH_BELOW = 60             # ...whose nation's morale has sunk below this

# War weariness.
WEARY_AFTER_DAYS = 30             # the first month costs nothing
WEARY_PER_DAY = 0.2               # morale lost per day of war after that...
WEARY_LOSING_PER_DAY = 0.6        # ...plus this much at a war score of -100 (scaled)

# Rallies.
RALLY_COOLDOWN_DAYS = 7
RALLY_GAP = 10                    # a commander rallies a unit this far below the nation's morale
RALLY_BASE = 4
RALLY_PER_SKILL = 1 / 12          # army skill 60 -> +5


class MoraleManager(Saveable):
    SAVE_KIND = "morale"
    NOT_SAVED = {"_cache": "median morale per nation for the current tick; recomputed on the next tick"}

    def save_key(self):
        return "morale"

    def after_load(self, ctx):
        self._cache = {}

    def __init__(self, simulation):
        self.sim = simulation
        self.last_speech = {}         # person id -> day
        self.last_rally = {}          # unit id -> day
        self._cache = {}              # root tag -> (tick, median)
        self._weariness = {}          # root tag -> morale drain not yet taken (fractions)

    def _root(self, tag):
        return self.sim._get_root_nation_tag(tag)

    def _today(self):
        return getattr(self.sim, "tick_count", 0) // 24

    # --- National morale --------------------------------------------------------------

    def units_of(self, tag):
        root = self._root(tag)
        return [u for u in self.sim._all_units()
                if self._root(getattr(u, "nation", None)) == root and getattr(u, "soldiers", 0) > 0
                and hasattr(u, "morale") and getattr(u, "type", None) not in NON_COMBAT_TYPES]

    def median(self, tag):
        root = self._root(tag)
        tick = getattr(self.sim, "tick_count", 0)
        cached = self._cache.get(root)
        if cached is not None and cached[0] == tick:
            return cached[1]
        values = [u.morale for u in self.units_of(root)]
        value = statistics.median(values) if values else MORALE_FULL
        self._cache[root] = (tick, value)
        return value

    def national(self, tag):
        """The morale every unit of the nation drifts toward (0-100)."""
        root = self._root(tag)
        value = self.median(root)
        if not self.at_war(root):
            value += PEACE_RECOVERY
        return max(0.0, min(MORALE_FULL, value))

    def at_war(self, root):
        return any(w.active and (root in w.side_a or root in w.side_b) for w in self.sim.wars)

    def target(self, unit):
        return self.national(getattr(unit, "nation", None))

    def lift(self, tag, amount, ceiling=MORALE_FULL):
        """Raise the morale of every unit of the nation, none past ceiling (or lower it)."""
        for unit in self.units_of(tag):
            if amount > 0 and unit.morale >= ceiling:
                continue
            raised = unit.morale + amount
            unit.morale = max(0, min(MORALE_FULL, int(round(min(raised, ceiling) if amount > 0 else raised))))
        self._cache.pop(self._root(tag), None)

    # --- Speeches and rallies --------------------------------------------------------------

    def serving_nation(self, person):
        """The nation someone speaks for: their unit's (rebels serve the rebel nation)."""
        if person is not None and getattr(person, "Personality", 1) == 0:
            return self.sim.player_nation
        unit = self.sim._find_unit_by_id(getattr(person, "Unit", 0)) if getattr(person, "Unit", 0) else None
        return getattr(unit, "nation", None) or getattr(person, "nation", None)

    def speech_value(self, person):
        return round(SPEECH_BASE + getattr(person, "skill_politics", 0) * SPEECH_PER_POLITICS
                     + getattr(person, "influence", 0) * SPEECH_PER_INFLUENCE, 1)

    def can_speak(self, person):
        wait = self.last_speech.get(person.id, -SPEECH_COOLDOWN_DAYS) + SPEECH_COOLDOWN_DAYS - self._today()
        if wait > 0:
            return False, f"Spoke recently: again in {wait} days."
        if self.median(self.serving_nation(person)) >= SPEECH_CEILING:
            return False, f"Morale is above {SPEECH_CEILING}: a speech won't lift it."
        if person.Personality == 0:
            if person.action_points < SPEECH_AP:
                return False, f"A speech needs {SPEECH_AP} action point."
            if person.influence_points < SPEECH_IP:
                return False, f"A speech needs {SPEECH_IP} influence."
        return True, ""

    def speech(self, person):
        """Speak to the nation: its morale rises for a while. Returns (done, message)."""
        ok, why = self.can_speak(person)
        if not ok:
            return False, why
        if person.Personality == 0:
            person.action_points -= SPEECH_AP
            person.influence_points -= SPEECH_IP
        tag = self.serving_nation(person)
        value = self.speech_value(person)
        self.lift(tag, value, SPEECH_CEILING)
        self.last_speech[person.id] = self._today()
        who = "You speak" if person.Personality == 0 else f"{person.name} {person.familyName} speaks"
        message = f"{who} to the nation: morale +{value:.0f} (now {self.national(tag):.0f})."
        politics = getattr(self.sim, "politics", None)
        if politics is not None:
            politics.add_log(tag, message)
        return True, message

    def rally(self, unit, commander):
        """A commander rallies their unit: its morale jumps toward the nation's."""
        if self.last_rally.get(unit.id, -RALLY_COOLDOWN_DAYS) + RALLY_COOLDOWN_DAYS > self._today():
            return 0
        gain = int(RALLY_BASE + getattr(commander, "skill_army", 0) * RALLY_PER_SKILL)
        unit.morale = min(MORALE_FULL, unit.morale + gain)
        self.last_rally[unit.id] = self._today()
        self.sim.debug_note("act", unit.nation, f"{commander.name} {commander.familyName} ({commander.id}) "
                                                f"rallies {unit.name}: morale +{gain} to {unit.morale}.")
        return gain

    # --- Ticks ----------------------------------------------------------------------------------

    def daily_tick(self):
        self._cache.clear()
        self.wear_down()
        if getattr(self.sim, "current_day", 1) % 7 == 0:
            self.weekly()

    def weariness_rate(self, war, tag):
        """Morale a side loses per day of this war."""
        diplomacy = getattr(self.sim, "diplomacy", None)
        if diplomacy is None or diplomacy.months_at_war(war) * 30 < WEARY_AFTER_DAYS:
            return 0.0
        sides = war.sides_of(self._root(tag))
        score = diplomacy.war_score(war, sides[0])[0] if sides is not None else 0
        return WEARY_PER_DAY + WEARY_LOSING_PER_DAY * max(0, -score) / 100

    def wear_down(self):
        roots = {}
        for war in [w for w in self.sim.wars if w.active]:
            for tag in list(war.side_a) + list(war.side_b):     # allies who joined tire too
                root = self._root(tag)
                roots[root] = max(roots.get(root, 0.0), self.weariness_rate(war, root))
        for root, rate in sorted(roots.items()):
            if rate <= 0:
                continue
            owed = self._weariness.get(root, 0.0) + rate
            whole = int(owed)
            self._weariness[root] = owed - whole
            if whole:
                self.lift(root, -whole)

    def weekly(self):
        sim = self.sim
        people = sim.people_manager
        combat = getattr(sim, "combat", None)
        # Commanders rally units that have sunk well below the nation.
        for unit in sim._all_units():
            if not hasattr(unit, "morale") or getattr(unit, "soldiers", 0) <= 0:
                continue
            if combat is not None and combat.in_battle(unit.id):
                continue
            commander = people.get_person(getattr(unit, "leader_id", 0) or 0)
            if commander is None or commander.Personality == 0:
                continue
            if unit.morale < self.target(unit) - RALLY_GAP:
                self.rally(unit, commander)
        # At war, leaders speak.
        politics = getattr(sim, "politics", None)
        if politics is None:
            return
        for war in [w for w in sim.wars if w.active]:
            for side in (war.side_a, war.side_b):
                if self.national(side[0]) >= NPC_SPEECH_BELOW:
                    continue
                for person in self._war_speakers(war, side[0]):
                    if random.random() < NPC_SPEECH_CHANCE and self.can_speak(person)[0]:
                        self.speech(person)

    def _war_speakers(self, war, tag):
        """Who speaks for a side: the head of state, and the leaders of the parties on that side."""
        sim, politics = self.sim, self.sim.politics
        people = sim.people_manager
        speakers = []
        nation = self.home_politics(tag)
        if nation is None:
            return speakers
        if war.kind == "civil":
            parties = [war.party_id] if tag == war.side_b[0] else [p for p in nation.parties if p != war.party_id]
        else:
            parties = list(nation.parties)
        if not (war.kind == "civil" and tag == war.side_b[0]):
            speakers.append(people.get_person(nation.head_of_state))
        for party_id in parties:
            party = politics.party(party_id)
            speakers.append(people.get_person(getattr(party, "leader_id", 0) or 0))
        seen, result = set(), []
        for person in speakers:
            if person is not None and person.alive and person.Personality != 0 and person.id not in seen:
                seen.add(person.id)
                result.append(person)
        return result

    def home_politics(self, tag):
        diplomacy = getattr(self.sim, "diplomacy", None)
        home = diplomacy.home_of(tag) if diplomacy is not None else self._root(tag)
        return self.sim.politics.nation_politics(home)
