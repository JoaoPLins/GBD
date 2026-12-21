"""Debug console: a bar opened with the ' key to send commands to the game engine.

Type DEBUG on first; the other commands only work in debug mode.

    DEBUG on|off   turn debug mode on or off
    HELP           list the commands
    TAG            show who you play
    TAG <nation>   play a nation (as its army chief, or its best-known officer)
    TAG <id>       play that person (and their nation)
    FOG [on|off]   fog of war
    REV [nation] [party]   the opposition rises now (default: your nation, first opposition party)
    LOG [on|off]   every log message of every nation, to this console, the terminal and debug_log.txt
    LOGI [on|off]  the logistics log in the terminal: hubs, stockpiles, the planner, trains,
                   columns and units drawing supply (off unless turned on here)
    EYE [on|off]   see everything about everyone: loyalty, personality, opinions, skills
    ACT [on|off]   show every action the other characters take (monthly politicking, campaigns)
    INF <major> [nation] <value>   set a major's influence in a small nation (default: yours)
    PEACE [terms]  end your first war now, on these terms (release_prisoners enemy_surrenders
                   we_surrender amnesty power_sharing); none for a white peace
    DIP [on|off|auto]   who holds diplomacy: you, the government, or the rule (your faction
                   must hold the foreign ministry)
    GOV [nation]   the legislature (seats by house, next elections) and the cabinet
    MINISTRY <key>   your faction takes a ministry now (war, navy, interior, economy, foreign)
    ELECTION [nation]   elect every house of a nation now
    RELATIONS [nation]   how each government regards that one (default: yours) and why, its
                   pacts, claims and regimes, and what it would answer to each request
    MORALE [nation] [value]   a nation's morale; with a value, set all its units to it
    AIPEACE        every AI at war weighs peace now (it does so weekly)
    DIPLOLOG [n] [nation]   the last n diplomacy attempts (default 20): talks, offers,
                   counter-offers, deals, interventions, arms requests
    AID [nation]   that side (default: yours) asks its backer for arms now
    ARREST [id]    a guard asks you to arrest that person (default: the likeliest suspect)
    AIARMY [on|off]   the war AI commands your army too (to watch a war play out)
    PLAN [nation]  the war AI's plan: strategy, goal, main body, target, raids
    SHIPS [nation]  task forces and ships (default: yours): where, mission, crew, voyage, log
    INCURSIONS [n] [nation]   troops on neutral land now, border clashes, border guards,
                   pressure, interned men, and the last n incursions (default 20)
    SCHEMES [nation]   what commanders are up to (default: everyone): stalled, lost and
                   held orders, commanders off sick, glory attacks, truces, leaks, inflated
                   reports, hoarders and the last border incidents
    COUP           the plot: phase, goal, exposure, forces, conspirators and past coups
    GOALS          the government's war goals, its confidence in you and what moved it
    STATE [tag]    a state of fiefs: president, assembly, every fief's lord, liege, deputy, militia
    CLEAR          clear the console
"""
from gamePaths import WRITE_DIR
from pathlib import Path

import pygame

import logisticsLog
import uiTheme as theme

LOG_FILE = WRITE_DIR / "debug_log.txt"
OUTPUT_LINES = 400          # lines the console keeps
VISIBLE_LINES = 14
HISTORY = 50                # commands kept for the up/down keys
TOGGLE_KEYS = (pygame.K_QUOTE, pygame.K_BACKQUOTE)   # ' on US keyboards; the key left of 1 on ABNT2
TOGGLE_CHARS = ("'", "`")

INFO = (226, 220, 204)
GOOD = (130, 200, 120)
BAD = (226, 110, 96)
DIM = (168, 162, 148)
LOG_COLOR = (150, 180, 220)
ACT_COLOR = (214, 190, 126)


class DebugConsole:
    def __init__(self, game):
        self.game = game
        self.open = False
        self.enabled = False         # DEBUG on
        self.text = ""
        self.lines = []              # (text, colour)
        self.history = []
        self._history_at = None
        self.scroll = 0
        self.rect = None
        self.show_log = False
        self.show_act = False
        self._font = None
        self.commands = {
            "HELP": self.cmd_help,
            "TAG": self.cmd_tag,
            "FOG": self.cmd_fog,
            "REV": self.cmd_rev,
            "LOG": self.cmd_log,
            "LOGI": self.cmd_logi,
            "EYE": self.cmd_eye,
            "ACT": self.cmd_act,
            "INF": self.cmd_inf,
            "PEACE": self.cmd_peace,
            "DIP": self.cmd_dip,
            "MORALE": self.cmd_morale,
            "AIPEACE": self.cmd_aipeace,
            "DIPLOLOG": self.cmd_diplolog,
            "AID": self.cmd_aid,
            "ARREST": self.cmd_arrest,
            "AIARMY": self.cmd_aiarmy,
            "PLAN": self.cmd_plan,
            "INCURSIONS": self.cmd_incursions,
            "SHIPS": self.cmd_ships,
            "GOV": self.cmd_gov,
            "MINISTRY": self.cmd_ministry,
            "ELECTION": self.cmd_election,
            "RELATIONS": self.cmd_relations,
            "SCHEMES": self.cmd_schemes,
            "COUP": self.cmd_coup,
            "GOALS": self.cmd_goals,
            "STATE": self.cmd_state,
            "CLEAR": self.cmd_clear,
        }
        self.write("Debug console. Type DEBUG on to use commands, HELP for the list.", DIM)

    # --- Plumbing ------------------------------------------------------------------

    @property
    def sim(self):
        return self.game.simulation

    def write(self, text, color=INFO):
        for line in str(text).split("\n"):
            self.lines.append((line, color))
        del self.lines[:-OUTPUT_LINES]
        self.scroll = 0

    def _listen(self):
        """Hook into the simulation's messages while LOG or ACT are on."""
        self.sim.debug_sink = self.on_message if (self.show_log or self.show_act) else None

    def on_message(self, kind, tag, text):
        if kind == "log" and not self.show_log:
            return
        if kind == "act" and not self.show_act:
            return
        sim = self.sim
        line = f"{sim.current_day}/{sim.current_month}/{sim.current_year} {sim.current_hour:02d}h [{tag}] {text}"
        self.write(line, ACT_COLOR if kind == "act" else LOG_COLOR)
        if self.show_log:
            print(f"[DEBUG][{kind.upper()}] {line}")
            try:
                with open(LOG_FILE, "a", encoding="utf-8") as handle:
                    handle.write(f"[{kind.upper()}] {line}\n")
            except OSError:
                pass

    @staticmethod
    def _switch(args, current):
        """on / off / nothing (flip)."""
        if args and args[0].upper() in ("ON", "1", "TRUE"):
            return True
        if args and args[0].upper() in ("OFF", "0", "FALSE"):
            return False
        return not current

    # --- Keys ----------------------------------------------------------------------

    def is_toggle(self, event):
        return event.key in TOGGLE_KEYS or getattr(event, "unicode", "") in TOGGLE_CHARS

    def handle_key(self, event):
        """True when the console took the key."""
        if self.is_toggle(event):
            self.open = not self.open
            return True
        if not self.open:
            return False
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            line, self.text = self.text.strip(), ""
            if line:
                self.history.append(line)
                del self.history[:-HISTORY]
                self.execute(line)
            self._history_at = None
        elif event.key == pygame.K_ESCAPE:
            self.open = False
        elif event.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif event.key in (pygame.K_UP, pygame.K_DOWN) and self.history:
            if self._history_at is None:
                self._history_at = len(self.history)
            step = -1 if event.key == pygame.K_UP else 1
            self._history_at = max(0, min(len(self.history), self._history_at + step))
            self.text = self.history[self._history_at] if self._history_at < len(self.history) else ""
        elif event.key == pygame.K_PAGEUP:
            self.scroll = min(max(0, len(self.lines) - VISIBLE_LINES), self.scroll + VISIBLE_LINES // 2)
        elif event.key == pygame.K_PAGEDOWN:
            self.scroll = max(0, self.scroll - VISIBLE_LINES // 2)
        elif event.unicode and event.unicode.isprintable():
            self.text += event.unicode
        return True                  # while open, every key is typing

    def handle_wheel(self, dy):
        if self.open:
            self.scroll = max(0, min(max(0, len(self.lines) - VISIBLE_LINES), self.scroll - dy))

    def blocks(self, pos):
        return self.open and self.rect is not None and self.rect.collidepoint(pos)

    # --- Commands --------------------------------------------------------------------

    def execute(self, line):
        self.write(f"> {line}", DIM)
        words = line.split()
        name, args = words[0].upper(), words[1:]
        if name == "DEBUG":
            self.enabled = self._switch(args, self.enabled)
            self.write(f"Debug mode {'on' if self.enabled else 'off'}.", GOOD if self.enabled else INFO)
            return
        command = self.commands.get(name)
        if command is None:
            self.write(f"Unknown command {name}. HELP lists them.", BAD)
            return
        if not self.enabled and name != "HELP":
            self.write("Debug mode is off: type DEBUG on first.", BAD)
            return
        try:
            with self.sim.state_lock:
                command(args)
        except Exception as exc:     # a bad command must not take the game down
            self.write(f"{name} failed: {exc!r}", BAD)

    def cmd_help(self, args):
        self.write(__doc__.split("\n\n", 2)[2].rstrip(), INFO)

    def cmd_state(self, args):
        tag = args[0].upper() if args else "RGS"
        sim = self.sim
        lines = list(sim.state_debug_lines(tag))
        if sim.feudal_state(tag):
            lines += sim.border_lines(tag) + sim.crisis_lines(tag) + sim.state_navy_lines(tag)
            for feud in (sim._rivalry(tag) or {}).get("feuds", []):
                lines.append(f"Feud {feud['a']} v {feud['b']} (claim {feud.get('claim')}): {feud['score']}")
            for tribute in (sim._rivalry(tag) or {}).get("tributes", []):
                lines.append(f"Tribute {tribute['payer']} -> {tribute['payee']} until day {tribute['until']}, "
                             f"paid {tribute.get('paid', 0)}")
        for line in lines:
            self.write(f"  {line}", LOG_COLOR)

    def cmd_goals(self, args):
        sim = self.sim
        war = sim.goal_war()
        issuer = sim.goal_issuer(war)
        self.write(f"  Confidence {sim.confidence():.1f} ({sim.confidence_trend():+.1f} a month), "
                   f"set by {sim.goal_issuer_title(issuer, war) if issuer else 'nobody above you'}; "
                   f"war: {war.name if war else 'none'}", LOG_COLOR)
        for goal, text, progress in sim.war_goal_rows():
            self.write(f"    [{goal['status']}] {text}: {progress}", LOG_COLOR)
        for date, reason, change in sim.war_goal_state()["log"]:
            self.write(f"    {date} {change:+.0f} {reason}", LOG_COLOR)

    def cmd_coup(self, args):
        sim = self.sim
        state = sim.coup_state()
        why = sim.coup_refusal()
        if why:
            self.write(f"  Can't plot: {why}", LOG_COLOR)
        if not state:
            self.write("  No plot.", LOG_COLOR)
        else:
            ours, total, share = sim.coup_forces()
            self.write(f"  {state['phase']} {state['goal']} coup in {state['nation']}: exposure {state['exposure']:.0f}, "
                       f"forces {ours:,}/{total:,} ({share:.0%})", LOG_COLOR)
            points = sim.coup_points()
            self.write(f"  Coup points {points['total']:.0f}: army {points['army']:.0f}, navy {points['navy']:.0f}, "
                       f"places {points['sites']:.0f}; places held: {', '.join(state.get('sites_held', [])) or 'none'}; "
                       f"ships {len(state.get('ships', []))}", LOG_COLOR)
            self.write(f"  Objectives: {', '.join(state.get('objectives', [])) or 'none'}", LOG_COLOR)
            for person in sim.coup_members():
                self.write(f"    {person.name} {person.familyName}: promised {state['members'][str(person.id)]}", LOG_COLOR)
        for row in sim.__dict__.get("coup_history", []):
            self.write(f"  {row[0]} {row[1]} {row[2]} coup: {row[3]} ({row[4]} conspirators)", LOG_COLOR)
        for tag in sorted(sim.politics.nations):
            kind, regime = sim.coup_regime(tag)
            if kind is not None:
                self.write(f"  {tag}: {kind} ({'yours' if regime.get('by_player') else 'not yours'}), "
                           f"support {regime.get('support', 0):.0f}", LOG_COLOR)
        for line in sim.ai_coups_summary():
            self.write(f"  Officers' plot, {line}", LOG_COLOR)

    def cmd_schemes(self, args):
        sim = self.sim
        tag = args[0].upper() if args else None
        sim._schemes_state()
        sim._initiative_state()
        sim._graft_state()
        person = lambda pid: sim.people_manager.get_person(pid)
        name = lambda pid: (f"{person(pid).name} {person(pid).familyName}" if person(pid) is not None else "?")
        unit_of = lambda uid: sim._find_unit_by_id(uid)
        mine = lambda uid: unit_of(uid) is not None and (tag is None or sim._get_root_nation_tag(unit_of(uid).nation) == tag)
        label = lambda uid: unit_of(uid).name if unit_of(uid) is not None else uid
        hours = lambda tick: max(0, tick - sim.tick_count)
        for uid, order in sorted(sim.stalled_orders.items()):
            if mine(uid):
                kind = "demobilization held" if order.get("kind") == "demobilize" else "stalled"
                self.write(f"  {label(uid)}: {kind} by {name(order['commander'])}, {order['reason']} "
                           f"({hours(order['due'])} h left)", LOG_COLOR)
        for uid, order in sorted(sim.lost_orders.items()):
            if mine(uid):
                self.write(f"  {label(uid)}: order 'lost' by {name(order['commander'])}", LOG_COLOR)
        for uid, absent in sorted(sim.absent_commanders.items()):
            if mine(uid):
                self.write(f"  {label(uid)}: {name(absent['person'])} {absent['why']} ({hours(absent['until'])} h)", LOG_COLOR)
        for uid, glory in sorted(sim.glory_attacks.items()):
            if mine(uid):
                self.write(f"  {label(uid)}: {name(glory['person'])} attacks province {glory['target']} without orders", LOG_COLOR)
        for uid, truce in sorted(sim.truces.items()):
            if mine(uid):
                self.write(f"  {label(uid)}: local truce with {truce['rebels']}", LOG_COLOR)
        for uid, enemy in sorted(sim.leakers.items()):
            if mine(uid):
                self.write(f"  {label(uid)}: {name(unit_of(uid).leader_id)} leaks our positions to {enemy}", BAD)
        for report in sim.inflated_reports:
            self.write(f"  {report['battle']}: {name(report['person'])} reported {report['reported']} enemy losses "
                       f"(really {report['real']})", LOG_COLOR)
        hoarders = [u for u in sim._all_units() if mine(u.id) and sim.hoards(u)]
        self.write(f"  Hoarders: {len(hoarders)}" + (": " + ", ".join(u.name for u in hoarders[:8]) if hoarders else ""), DIM)
        for incident in sim.provocations[-8:]:
            if tag is None or incident["nation"] == tag:
                self.write(f"  Incident ({incident['kind']}) by {name(incident['by'])}: {incident['text']}", LOG_COLOR)

    def cmd_clear(self, args):
        self.lines = []

    def cmd_tag(self, args):
        sim = self.sim
        people = sim.people_manager
        if not args:
            player = people.get_player()
            who = f"{player.name} {player.familyName} ({player.id})" if player is not None else "nobody"
            self.write(f"You play {sim.player_nation} as {who}.")
            return
        target = args[0]
        if target.isdigit():
            person = people.get_person(int(target))
            if person is None or not person.alive:
                self.write(f"No living person {target}.", BAD)
                return
        else:
            tag = target.upper()
            if sim.nation_manager.get_nation(tag) is None:
                self.write(f"No nation {tag}.", BAD)
                return
            person = self._leader_of(tag)
            if person is None:
                self.write(f"{tag} has nobody to play.", BAD)
                return
        people.set_player(person)
        sim.set_player_nation(person.nation, message=None)
        self.game._on_player_nation_changed(person.nation)
        self.write(f"You now play {person.nation} as {person.name} {person.familyName} ({person.id}).", GOOD)

    def _leader_of(self, tag):
        """The person to play a nation as: the commander of its Main HQ, else its most
        influential adult officer, else its most influential adult."""
        sim = self.sim
        hq = sim._find_main_hq_unit_for_nation(tag)
        leader = sim.people_manager.get_person(getattr(hq, "leader_id", 0) or 0) if hq is not None else None
        if leader is not None and leader.alive:
            return leader
        adults = [p for p in sim.people_manager.people_list[1:]
                  if p is not None and p.alive and p.nation == tag and p.age >= 18]
        officers = [p for p in adults if p.type == 1]
        pool = officers or adults
        return max(pool, key=lambda p: p.influence) if pool else None

    def cmd_fog(self, args):
        graphics = self.game.graphics
        on = self._switch(args, bool(graphics.fog_of_war))
        graphics.fog_of_war = 1 if on else 0
        self.write(f"Fog of war {'on' if on else 'off'}.", GOOD)

    def cmd_rev(self, args):
        sim = self.sim
        tag = args[0].upper() if args else sim._get_root_nation_tag(sim.player_nation)
        politics = sim.politics.nation_politics(tag)
        if politics is None:
            self.write(f"{tag} has no parties to rise.", BAD)
            return
        if politics.civil_war is not None:
            self.write(f"{tag} is already in a civil war.", BAD)
            return
        candidates = politics.opposition()
        if len(args) > 1:
            wanted = args[1].upper()
            candidates = [p for p in candidates
                          if str(p) == wanted or str(getattr(sim.politics.party(p), "short", "")).upper() == wanted]
        if not candidates:
            self.write(f"No opposition party in {tag} to rise.", BAD)
            return
        party_id = candidates[0]
        party = sim.politics.party(party_id)
        war = sim.start_civil_war(tag, party_id)
        if war is None:
            self.write(f"The {getattr(party, 'name', party_id)} could not rise in {tag}.", BAD)
        else:
            self.write(f"The {getattr(party, 'name', party_id)} rises in {tag}: {war.name}.", GOOD)

    def cmd_logi(self, args):
        on = logisticsLog.set_enabled(self._switch(args, logisticsLog.enabled()))
        self.write("Logistics log on: the supply planner's notes go to the terminal." if on
                   else "Logistics log off.", GOOD)

    def cmd_log(self, args):
        self.show_log = self._switch(args, self.show_log)
        self._listen()
        if not self.show_log:
            self.write("Log off.", GOOD)
            return
        self.write(f"Log on: every message goes here, to the terminal and to {LOG_FILE}.", GOOD)
        sim = self.sim
        backlog = [(date, tag, text) for date, tag, text in getattr(sim.politics, "log", [])]
        seen = {text for _, _, text in backlog}
        backlog += [r for r in getattr(sim.combat, "reports", []) if r[2] not in seen]
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write("--- backlog ---\n")
                for date, tag, text in backlog:
                    handle.write(f"[LOG] {date} [{tag}] {text}\n")
        except OSError:
            pass
        for date, tag, text in backlog:
            line = f"{date} [{tag}] {text}"
            print(f"[DEBUG][LOG] {line}")
            self.write(line, LOG_COLOR)

    def cmd_eye(self, args):
        politics = self.sim.politics
        politics.debug_eye = self._switch(args, politics.debug_eye)
        self.write(f"Eye {'on: you see everything about everyone' if politics.debug_eye else 'off'}.", GOOD)

    def _politics_tag(self, args):
        politics = self.sim.politics
        tag = politics.country_of(args[0].upper() if args else self.sim.player_nation)
        return tag if tag in politics.nations else None

    def cmd_gov(self, args):
        politics = self.sim.politics
        tag = self._politics_tag(args)
        if tag is None:
            self.write("That nation has no politics.", BAD)
            return
        state = politics.nations[tag]
        self.write(f"{tag}: balance {state.balance:+.0f} (target {politics.balance_target(tag):+.0f}), "
                   f"tension {state.tension:.0f}/{state.revolt_tension:.0f}", GOOD)
        for key, house in sorted(state.houses.items()):
            seats = ", ".join(f"{politics.party_name(p)} {n}" for p, n in house["seats"].items())
            self.write(f"  {house['name']}: {seats} (of {house['total']}); next {house['next'][1]}/{house['next'][0]}")
        head = self.sim.people_manager.get_person(state.head_of_state)
        presidency = getattr(state, "presidency", None) or {}
        nxt = presidency.get("next") or []
        self.write(f"  President: {head.name + ' ' + head.familyName if head else 'none'}"
                   + (f"; next election {nxt[1]}/{nxt[0]}" if len(nxt) == 2 else ""))
        if hasattr(politics, "college_text") and politics.college_text(tag):
            self.write(f"  {politics.college_text(tag)}")
        for spec in politics.ministry_specs(tag):
            minister = politics.minister(tag, spec["key"])
            who = f"{minister.name} {minister.familyName} ({minister.id}, {politics.faction_name(minister.faction)})" \
                if minister is not None else "vacant"
            mine = " - yours" if politics.player_holds(spec["key"], tag) and politics.country_of(self.sim.player_nation) == tag else ""
            self.write(f"  {spec['name']}: {who}{mine}")

    def cmd_relations(self, args):
        d = self.sim.diplomacy
        tag = d._root(args[0].upper()) if args else d._root(self.sim.player_nation)
        if not d.can_deal_with(tag):
            self.write("Not a government on the map.", BAD)
            return
        others = sorted(n.tag for n in self.sim.nation_manager.get_all_nations()
                        if d.can_deal_with(n.tag) and n.tag != tag and n.type != "rebel")
        self.write(f"{tag}: power {d.power(tag):.0f} (navy {d.naval_power(tag)} t)", GOOD)
        for other in others:
            why = ", ".join(f"{r} {v:+.0f}" for r, v in d.relation_breakdown(other, tag))
            self.write(f"  {other} regards {tag} {d.relation(other, tag):+.0f}: {why or 'nothing'}")
            asks = []
            for kind in ("access", "basing", "alliance"):
                score, need, _ = d.request_score(kind, tag, other)
                asks.append(f"{kind} {score:+.0f}/{need}")
            self.write(f"    if {tag} asked: " + ", ".join(asks), DIM)
        for pact in d.pacts_of(tag):
            self.write(f"  pact: {pact['kind']} {pact['a']} from {pact['b']} since {pact['since'] or 'start'}")
        for regime in d.regimes:
            if tag in (regime["by"], regime["nation"]):
                self.write(f"  regime in {regime['nation']}: " + d.regime_text(regime), DIM)
        for claim in d.claims:
            if tag in (claim["by"], d._root(getattr(self.sim.game_map.get_province_object_by_id(claim["province"]), "owner", None))):
                self.write(f"  claim: {claim['by']} on {claim['province']} {claim.get('note', '')}")

    def cmd_ministry(self, args):
        if not args:
            self.write("MINISTRY <war|navy|interior|economy|foreign>", BAD)
            return
        with self.sim.state_lock:
            ok, text = self.sim.politics.give_player_ministry(args[0].lower())
        self.write(text, GOOD if ok else BAD)

    def cmd_election(self, args):
        politics = self.sim.politics
        tag = self._politics_tag(args)
        if tag is None or not politics.nations[tag].houses:
            self.write("That nation has no legislature.", BAD)
            return
        with self.sim.state_lock:
            for key in sorted(politics.nations[tag].houses):
                politics.hold_election(tag, key)
        self.cmd_gov([tag])

    def cmd_act(self, args):
        self.show_act = self._switch(args, self.show_act)
        self._listen()
        self.write("Act on: characters' actions show here as they happen (politics runs monthly)."
                   if self.show_act else "Act off.", GOOD)

    def cmd_inf(self, args):
        sim = self.sim
        diplomacy = sim.diplomacy
        if len(args) < 2:
            self.write("INF <major> [nation] <value>", BAD)
            return
        major = args[0].upper()
        nation = args[1].upper() if len(args) > 2 else diplomacy.home_of(sim.player_nation)
        entry = diplomacy.entry(nation, major)
        if entry is None:
            self.write(f"{major} has no influence entry in {nation}.", BAD)
            return
        entry["influence"] = max(0.0, min(100.0, float(args[-1])))
        value, _ = diplomacy.pressure(entry)
        self.write(f"{major} influence in {nation}: {entry['influence']:.0f} (pressure {value:.0f}, "
                   f"intervenes at {entry['threshold']:.0f}).", GOOD)

    def cmd_peace(self, args):
        sim = self.sim
        root = sim._get_root_nation_tag(sim.player_nation)
        war = next((w for w in sim.wars if w.active and w.sides_of(root) is not None), None)
        if war is None:
            self.write("You are at peace.", BAD)
            return
        terms = [a.lower() for a in args]
        unknown = [t for t in terms if t not in sim.diplomacy.available_terms(war)]
        if unknown:
            self.write(f"Unknown terms for this war: {', '.join(unknown)}.", BAD)
            return
        self.write(sim.diplomacy.make_peace(war, root, terms), GOOD)

    def cmd_dip(self, args):
        diplomacy = self.sim.diplomacy
        word = args[0].upper() if args else ""
        if word == "AUTO":
            diplomacy.player_override = None
        elif word:
            diplomacy.player_override = self._switch(args, False)
        holds, why = diplomacy.player_controls()
        self.write(why, GOOD if holds else INFO)

    def cmd_morale(self, args):
        sim = self.sim
        tag = sim.player_nation
        if args and not args[0].replace(".", "").isdigit():
            tag, args = args[0].upper(), args[1:]
        morale = sim.morale
        if args:
            value = max(0, min(100, int(float(args[0]))))
            units = morale.units_of(tag)
            for unit in units:
                unit.morale = value
            morale._cache.clear()
            self.write(f"{len(units)} units of {tag} set to morale {value}.", GOOD)
        root = sim._get_root_nation_tag(tag)
        self.write(f"{root} morale {morale.national(root):.0f} (median of its units {morale.median(root):.0f}).", INFO)

    def cmd_aipeace(self, args):
        sim = self.sim
        wars = [w for w in sim.wars if w.active]
        if not wars:
            self.write("No war is on.", BAD)
            return
        for war in wars:
            for side in (war.side_a, war.side_b):
                if not war.active:
                    break
                sim.diplomacy.cooldown.pop(war.id, None)
                morale, ratio = sim.diplomacy.position(war, side[0])
                result = sim.diplomacy.ai_consider(war, side[0])
                self.write(f"{side[0]} in the {war.name}: morale {morale:.0f}, {ratio:.2f} men per enemy -> "
                           f"{result or ('player decides' if not sim.diplomacy.ai_runs(war, side[0]) else 'fights on')}.",
                           INFO)

    def cmd_diplolog(self, args):
        count, tag = 20, None
        for arg in args:
            if arg.isdigit():
                count = int(arg)
            else:
                tag = arg.upper()
        history = self.sim.diplomacy.history
        if tag:
            history = [h for h in history if tag in (h["from"], h["to"])]
        if not history:
            self.write("No diplomacy yet.", DIM)
            return
        for h in history[-count:]:
            self.write(f"{h['date']} [{h['kind']}] {h['text']}", LOG_COLOR)

    def cmd_aid(self, args):
        sim = self.sim
        tag = args[0].upper() if args else sim._get_root_nation_tag(sim.player_nation)
        war = next((w for w in sim.wars if w.active and w.sides_of(tag) is not None), None)
        if war is None:
            self.write(f"{tag} is not at war.", BAD)
            return
        diplomacy = sim.diplomacy
        diplomacy.aid_cooldown.pop(tag, None)
        ok, text = diplomacy.request_aid(war, tag, by_player=False)
        self.write(text, GOOD if ok else BAD)

    def cmd_arrest(self, args):
        sim = self.sim
        person = sim.people_manager.get_person(int(args[0])) if args and args[0].isdigit() else None
        if args and person is None:
            self.write(f"No person {args[0]}.", BAD)
            return
        fired = sim.prisons.request_arrest(sim.player_nation, person)
        self.write("A guard asks for your order (see the event)." if fired else "Nobody is suspect.",
                   GOOD if fired else BAD)

    def cmd_aiarmy(self, args):
        sim = self.sim
        sim.ai_commands_player_army = self._switch(args, getattr(sim, "ai_commands_player_army", False))
        self.write("The war AI commands your army (each morning)." if sim.ai_commands_player_army
                   else "You command your army.", GOOD)

    def cmd_ships(self, args):
        sim = self.sim
        navy = getattr(sim, "navy", None)
        if navy is None:
            self.write("No navies.", BAD)
            return
        tag = args[0].upper() if args else sim._get_root_nation_tag(sim.player_nation)
        ships = [s for s in navy.ships.values() if sim._get_root_nation_tag(s.nation) == tag or s.nation == tag]
        if not ships:
            self.write(f"{tag} has no ships.", DIM)
            return
        name = lambda pid: getattr(sim.game_map.get_province_object_by_id(pid), "name", pid)
        for hq in sorted({s.hq_id for s in ships if s.hq_id}):
            entry = navy.hqs.get(hq)
            if entry is not None:
                self.write(f"{entry.name} at {name(entry.location)}: {navy.person_name(entry.admiral_id)}", INFO)
        for tf in sorted(navy.task_forces.values(), key=lambda t: t.number):
            if not (sim._get_root_nation_tag(tf.nation) == tag or tf.nation == tag):
                continue
            info = navy.route_info(tf)
            voyage = f", to {name(info[0][-1])} in {info[1]} h" if info else ""
            self.write(f"{tf.name} ({tf.mission_label()}) at {name(tf.location)}: {tf.label()}{voyage}; "
                       f"{navy.person_name(navy.commander_id(tf))}; {len(tf.units_spoted)} units ashore in sight", INFO)
        for ship in sorted(ships, key=lambda s: s.id):
            tf = navy.tf_of(ship)
            where = f"in {tf.name}" if tf else ship.label()
            self.write(f"  {ship.id} {ship.name} ({ship.kind_label()}) at {name(ship.location)}: {where}; "
                       f"crew {ship.current_crew}/{ship.crew}, hull {ship.hull}; {navy.person_name(ship.captain_id)}",
                       LOG_COLOR)
        for date, nation, text in navy.log[-8:]:
            if sim._get_root_nation_tag(nation) == tag:
                self.write(f"  {date}: {text}", DIM)

    def cmd_incursions(self, args):
        count, tag = 20, None
        for arg in args:
            if arg.isdigit():
                count = int(arg)
            else:
                tag = arg.upper()
        sim = self.sim
        inc = sim.incursions
        mine = lambda *tags: tag is None or tag in tags
        name = lambda pid: getattr(sim.game_map.get_province_object_by_id(pid), "name", pid)
        today = inc._today()
        found = [(k, v) for k, v in sorted(inc.intruders().items(), key=lambda kv: str(kv[0])) if mine(k[0], k[1])]
        self.write(f"On neutral land now: {len(found) or 'nobody'}", INFO)
        for (host, intruder, pid), units in found:
            choices = {(inc.decided.get(u.id) or (None, None))[1] or "waiting" for u in units}
            days = max(today - inc.seen.get(u.id, today) for u in units)
            self.write(f"  {intruder} in {host} at {name(pid)}: {len(units)} unit(s), "
                       f"{sum(int(u.soldiers) for u in units)} men, {days} day(s), {'/'.join(sorted(choices))}", LOG_COLOR)
        clashes = [(k, v) for k, v in inc.clashes.items() if mine(*k)]
        for (host, intruder), began in clashes:
            self.write(f"  Border clash: {host} against {intruder} for {today - began} day(s)", BAD)
        guards = [(i, g) for i, g in inc.guards.items() if sim._find_unit_by_id(i) is not None
                  and mine(sim._get_root_nation_tag(sim._find_unit_by_id(i).nation))]
        for unit_id, guard in guards:
            unit = sim._find_unit_by_id(unit_id)
            self.write(f"  Border guard: {unit.nation} {unit.name} at {name(unit.location)} for {name(guard['post'])} "
                       f"(back to {name(guard['from'])} after day {guard['until']})", DIM)
        pressure = {h: round(p, 1) for h, p in inc.pressure.items() if mine(h)}
        if pressure:
            self.write(f"  Pressure from incursions: {pressure}", DIM)
        interned = {}
        for record in inc.interned:
            if mine(record["host"], record["origin"]):
                key = f"{record['origin']} held by {record['host']}"
                interned[key] = interned.get(key, 0) + record["men"]
        if interned:
            self.write(f"  Interned: {interned}", DIM)
        history = [h for h in inc.history if mine(h[1], h[2])]
        if not history:
            self.write("No incursions yet.", DIM)
            return
        for entry in history[-count:]:
            date, host, intruder, pid, choice = entry[:5]
            note = entry[5] if len(entry) > 5 else ""
            what = (f"{host} guards {name(pid)}" if choice == "guard"
                    else f"{intruder} into {host} at {name(pid)}: {choice}")
            self.write(f"{date} {what}" + (f" ({note})" if note else ""), LOG_COLOR)

    def cmd_plan(self, args):
        sim = self.sim
        tag = args[0].upper() if args else sim._get_root_nation_tag(sim.player_nation)
        from warAI import WarPlanner
        nation_ai = sim.nation_ais.get(tag)
        planner = (nation_ai.army.planner if nation_ai is not None else getattr(sim, "player_war_planner", None))
        if planner is None or planner.tag != tag:
            planner = WarPlanner(sim, tag)
            plan = dict(planner.plan)
            war = planner.war()
            if war is None:
                self.write(f"{tag} is at peace.", DIM)
                return
            objective, target = planner.objective(war)
            units = planner.field_units()
            staging, step, defense = planner.pick_target(war, objective, sum(int(u.soldiers) for u in units))
            plan = {"mode": "(not run yet)", "objective": objective, "target": target, "staging": staging,
                    "next": step, "defense": defense, "strength": sum(int(u.soldiers) for u in units)}
        else:
            plan = planner.plan
        if not plan:
            self.write(f"{tag} has no war plan.", DIM)
            return
        name = lambda pid: self.game.simulation.game_map.get_province_object_by_id(pid).name if pid else "-"
        strategy = f" [{plan['strategy']}: goal {name(plan.get('goal'))}]" if plan.get("strategy") else ""
        self.write(f"{tag} {plan.get('mode')}{strategy}: objective {name(plan.get('objective'))} ({plan.get('target')}), "
                   f"main body at {name(plan.get('main'))}, staging {name(plan.get('staging'))}, "
                   f"next {name(plan.get('next'))} (defended by {plan.get('defense', 0)}), "
                   f"main body {plan.get('strength', 0)} men"
                   + (f", {len(plan['orders'])} orders today" if plan.get("orders") else "")
                   + (f", {len(plan['raids'])} raids" if plan.get("raids") else "")
                   + (f", {len(plan['garrisons'])} garrisons hold" if plan.get("garrisons") else ""), INFO)

    # --- Drawing -------------------------------------------------------------------------

    def draw(self, screen):
        if not self.open:
            self.rect = None
            return
        if self._font is None:
            self._font = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", 15)
        font = self._font
        line_h = font.get_linesize()
        width = screen.get_width()
        height = line_h * (VISIBLE_LINES + 1) + 14
        self.rect = pygame.Rect(0, screen.get_height() - height, width, height)
        panel = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        panel.fill((16, 17, 18, 225))
        screen.blit(panel, self.rect.topleft)
        pygame.draw.line(screen, theme.PANEL_HEADER, self.rect.topleft, self.rect.topright, 1)

        # Wrap long lines to the width of the bar (the font is monospaced).
        per_line = max(20, (width - 16) // max(1, font.size("M")[0]))
        end = len(self.lines) - self.scroll
        shown = []
        for text, color in reversed(self.lines[max(0, end - VISIBLE_LINES):end]):
            pieces = [text[i:i + per_line] for i in range(0, len(text), per_line)] or [""]
            shown[:0] = [(piece if i == 0 else "  " + piece, color) for i, piece in enumerate(pieces)]
            if len(shown) >= VISIBLE_LINES:
                break
        shown = shown[-VISIBLE_LINES:]
        y = self.rect.top + 4
        for text, color in shown:
            screen.blit(font.render(text, True, color), (8, y))
            y += line_h

        mode = "DEBUG" if self.enabled else "debug off"
        flags = " ".join(f for f, on in (("LOG", self.show_log), ("LOGI", logisticsLog.enabled()),
                                         ("ACT", self.show_act),
                                         ("EYE", self.sim.politics.debug_eye),
                                         ("NOFOG", not self.game.graphics.fog_of_war)) if on)
        status = font.render(f"{mode} {flags}".strip(), True, GOOD if self.enabled else DIM)
        input_y = self.rect.bottom - line_h - 4
        pygame.draw.line(screen, (60, 62, 64), (0, input_y - 3), (width, input_y - 3), 1)
        cursor = "_" if (pygame.time.get_ticks() // 500) % 2 == 0 else " "
        screen.blit(font.render(f"] {self.text}{cursor}", True, INFO), (8, input_y))
        screen.blit(status, (width - status.get_width() - 10, input_y))
        if self.scroll:
            more = font.render(f"-- {self.scroll} lines below (PgDn) --", True, DIM)
            screen.blit(more, (width - more.get_width() - 10, self.rect.top + 4))
