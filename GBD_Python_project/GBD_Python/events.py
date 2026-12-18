"""Events: placeholders for now. They don't script the story; they push the same numbers the
politics uses (tension, balance of power, opinions, the player's points).

Each month every event whose conditions hold fires with its chance. Events for the player's
nation queue for the player and pause the game; the AI takes the first option everywhere else.
Data: QgizFiles/events.json.
"""

from gamePaths import PROJECT_DIR
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from savegame import Saveable

EVENTS_JSON = PROJECT_DIR / "QgizFiles" / "events.json"


@dataclass
class EventOption(Saveable):
    SAVE_BY_VALUE = True

    label: str
    effects: dict = field(default_factory=dict)


@dataclass
class Event(Saveable):
    SAVE_BY_VALUE = True

    id: str
    title: str
    text: str
    nation: str = ""
    chance: float = 0.05
    cooldown_months: int = 12
    conditions: dict = field(default_factory=dict)
    options: list = field(default_factory=list)


@dataclass
class FiredEvent(Saveable):
    event: Event
    nation: str
    for_player: bool


def describe_effects(effects, faction_name=None):
    """Short text for an option's effects, e.g. 'Tension +3, -1 AP, party leader +5'."""
    parts = []
    if effects.get("tension"):
        parts.append(f"Tension {effects['tension']:+g}")
    if effects.get("balance"):
        parts.append(f"Balance {abs(effects['balance']):g} toward the {'Colorados' if effects['balance'] < 0 else 'Blancos'}")
    if effects.get("toward_player_party"):
        parts.append(f"Balance {effects['toward_player_party']:+g} toward your party")
    if effects.get("ip"):
        parts.append(f"{effects['ip']:+g} influence")
    if effects.get("ap"):
        parts.append(f"{effects['ap']:+g} AP")
    spec = effects.get("faction_opinion")
    if spec:
        who = "your faction" if spec.get("faction") == "player" else (
            faction_name(spec.get("faction")) if faction_name else "a faction")
        parts.append(f"{who} {spec.get('value', 0):+g} opinion")
    spec = effects.get("leader_opinion")
    if spec:
        parts.append(f"party leader {spec.get('value', 0):+g} opinion")
    if effects.get("arrest"):
        parts.append("Arrest; their faction resents it")
    if effects.get("peace_refused"):
        parts.append("The war goes on; they won't offer again for a month")
    if effects.get("counter"):
        parts.append("Open talks with their terms as a start")
    spec = effects.get("incursion")
    if spec:
        parts.append({"intern": "Disarm them and hold them until their war ends; a commander who refuses "
                                "starts a border clash",
                      "shelter": "Let them stay and leave in their own time"}.get(
            spec.get("choice"), "A border clash: our units fight them on our land, no land changes hands"))
    spec = effects.get("state")
    if spec and spec.get("label"):
        parts.append(spec["label"])
    spec = effects.get("ally_call")
    if spec:
        parts.append("Join the war on our ally's side" if spec.get("join")
                     else "The alliance ends; our ally won't forget it")
    if effects.get("confidence") == "bigger_command":
        parts.append("Take the bigger command")
    spec = effects.get("peace")
    if spec:
        parts.append("Peace: " + (spec.get("label") or ", ".join(t.replace("_", " ") for t in spec.get("terms", ()))
                                  or "white peace"))
    return ", ".join(parts) or "No effect"


class EventManager(Saveable):
    SAVE_KIND = "events"
    NOT_SAVED = {"events": "static catalog from events.json, loaded by every new game "
                           "(pending events keep their own copy of the event they show)"}

    def save_key(self):
        return "events"

    def after_load(self, ctx):
        if ctx.created(self):
            self.events = {}
            self.load(EVENTS_JSON)

    def __init__(self, simulation, path=EVENTS_JSON):
        self.simulation = simulation
        self.events = {}
        self.last_fired = {}        # (event id, nation) -> month index
        self.pending = []           # FiredEvent waiting for the player
        self.month_index = 0
        self.load(path)

    def load(self, path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for spec in data.get("events", []):
            options = [EventOption(o["label"], dict(o.get("effects", {}))) for o in spec.get("options", [])]
            if not options:
                options = [EventOption("OK")]
            self.events[spec["id"]] = Event(spec["id"], spec.get("title", spec["id"]), spec.get("text", ""),
                                            spec.get("nation", ""), float(spec.get("chance", 0.05)),
                                            int(spec.get("cooldown_months", 12)), dict(spec.get("conditions", {})),
                                            options)

    # --- Firing ----------------------------------------------------------------------

    def _politics(self):
        return self.simulation.politics

    def player_nation(self):
        """The nation whose events reach the player (rebel players keep their old nation's politics)."""
        player = self.simulation.people_manager.get_player()
        return player.nation if player is not None else ""

    def conditions_hold(self, event, tag):
        politics = self._politics().nation_politics(tag)
        if politics is None:
            return False
        c = event.conditions
        if "civil_war" in c and bool(c["civil_war"]) != (politics.civil_war is not None):
            return False
        if politics.tension < c.get("min_tension", -1e9) or politics.tension > c.get("max_tension", 1e9):
            return False
        if politics.balance < c.get("min_balance", -1e9) or politics.balance > c.get("max_balance", 1e9):
            return False
        if "player_party" in c:
            player = self.simulation.people_manager.get_player()
            if player is None or player.party != c["player_party"] or player.nation != tag:
                return False
        return True

    def can_fire(self, event, tag):
        last = self.last_fired.get((event.id, tag))
        if last is not None and self.month_index - last < event.cooldown_months:
            return False
        if any(p.event.id == event.id and p.nation == tag for p in self.pending):
            return False
        return self.conditions_hold(event, tag)

    def monthly_tick(self):
        """Roll every event for every nation with politics. Returns the events fired."""
        self.month_index += 1
        fired = []
        for tag in list(self._politics().nations):
            for event in self.events.values():
                if event.nation and event.nation != tag:
                    continue
                if not self.can_fire(event, tag) or random.random() >= event.chance:
                    continue
                fired.append(self.fire(event.id, tag))
        return fired

    def fire(self, event_id, tag):
        event = self.events[event_id]
        self.last_fired[(event.id, tag)] = self.month_index
        fired = FiredEvent(event, tag, tag == self.player_nation())
        if fired.for_player:
            self.pending.append(fired)
            self.simulation.pause()
        else:
            self.apply(fired, 0)
        return fired

    def offer(self, event, tag):
        """Put a one-off event (made by the code, not events.json) before the player."""
        fired = FiredEvent(event, tag, True)
        self.pending.append(fired)
        self.simulation.pause()
        return fired

    # --- Choosing ----------------------------------------------------------------------

    def current(self):
        return self.pending[0] if self.pending else None

    def choose(self, index):
        """The player picks an option of the event at the head of the queue."""
        if not self.pending:
            return None
        fired = self.pending.pop(0)
        with self.simulation.state_lock:
            self.apply(fired, index)
        if not self.pending:
            self.simulation.resume()
        return fired

    def apply(self, fired, index):
        option = fired.event.options[max(0, min(index, len(fired.event.options) - 1))]
        manager = self._politics()
        politics = manager.nation_politics(fired.nation)
        player = self.simulation.people_manager.get_player()
        effects = option.effects
        if politics is not None:
            if "tension" in effects:
                politics.tension = max(0.0, min(100.0, politics.tension + effects["tension"]))
            shift = effects.get("balance", 0)
            if effects.get("toward_player_party") and player is not None and player.nation == fired.nation:
                shift += effects["toward_player_party"] * politics.side_of(player.party)
            if shift and politics.civil_war is None:
                politics.balance = max(-100.0, min(100.0, politics.balance + shift))
        if fired.for_player and player is not None:
            player.influence_points = max(0.0, player.influence_points + effects.get("ip", 0))
            player.action_points = max(0.0, player.action_points + effects.get("ap", 0))
            spec = effects.get("faction_opinion")
            if spec:
                faction_id = player.faction if spec.get("faction") == "player" else spec.get("faction")
                for person in self.simulation.people_manager.people_list[1:]:
                    if person is not None and person.alive and person.faction == faction_id and person.id != player.id:
                        manager.add_opinion_modifier(person, player.id, spec.get("reason", fired.event.title),
                                                     spec.get("value", 0), months=spec.get("months", 12))
            spec = effects.get("leader_opinion")
            leader = manager.party_leader_of(player) if spec else None
            if leader is not None:
                manager.add_opinion_modifier(leader, player.id, spec.get("reason", fired.event.title),
                                             spec.get("value", 0), months=spec.get("months", 12))
        manager.add_log(fired.nation, f"{fired.event.title}: {option.label}." if fired.for_player
                        else f"{fired.event.title}.")
        diplomacy = getattr(self.simulation, "diplomacy", None)
        for key in ("peace", "counter", "peace_refused"):
            spec = effects.get(key)
            if not spec or diplomacy is None:
                continue
            war = next((w for w in self.simulation.wars if w.id == spec.get("war") and w.active), None)
            if war is None:
                continue
            if key == "peace":
                diplomacy.accept_offer(war, spec.get("from"), spec.get("terms", ()))
            elif key == "counter":
                diplomacy.open_counter(war, spec.get("from"), spec.get("terms", ()))
            else:
                diplomacy.refuse_offer(war, spec.get("from"), spec.get("terms", ()))
        spec = effects.get("incursion")
        incursions = getattr(self.simulation, "incursions", None)
        if spec and incursions is not None:
            incursions.resolve(spec["host"], spec["intruder"], spec["province"], spec["choice"])
        spec = effects.get("ally_call")
        if spec and diplomacy is not None and hasattr(diplomacy, "answer_call"):
            war = next((w for w in self.simulation.wars if w.id == spec.get("war")), None)
            if war is not None:
                diplomacy.answer_call(war, spec["defender"], spec["ally"], bool(spec.get("join")))
        spec = effects.get("state")
        if spec and hasattr(self.simulation, "state_event_choice"):
            text = self.simulation.state_event_choice(spec)
            if text:
                self.simulation.__dict__.setdefault("player_messages", []).append(text)
        if effects.get("confidence") and hasattr(self.simulation, "confidence_event_choice"):
            self.simulation.confidence_event_choice(effects["confidence"])
        if effects.get("coup") and hasattr(self.simulation, "coup_event_choice"):
            self.simulation.coup_event_choice(effects["coup"])
        spec = effects.get("ai_coup")
        if spec and hasattr(self.simulation, "ai_coup_event_choice"):
            ok, text = self.simulation.ai_coup_event_choice(spec[0], spec[1])
            self.simulation.__dict__.setdefault("player_messages", []).append(text)
        spec = effects.get("arrest")
        prisons = getattr(self.simulation, "prisons", None)
        if spec and prisons is not None:
            person = self.simulation.people_manager.get_person(spec.get("person", 0))
            if person is not None and person.alive and getattr(person, "prisoner_of", None) is None:
                prisons.arrest(person, self.simulation.player_nation, spec.get("reason", ""))
        return option
