"""State window (F): a state of fiefs (statePolitics.py), for the family the player heads.

Its button appears under the Logistics one while the player plays a state of fiefs (Rio Grande do
Sul).
- Left, "Your family": the state's president and assembly, the player's fief (its militia, its
  deputy), their liege and vassals, and the actions that need no list: raise a levy, seek a
  command in the Brigada Militar or the federal army.
- Right, tabs: Deputy (whom the fief sends to the assembly), Militia (who leads it), Fealty (whom
  to swear to), Vassals (call up their levies), Fiefs (every fief of the state), Assembly (every
  seat), Border (the war across it: your stance, patrols, running rifles, hunting smugglers;
  borderWar.py), Rivals (feuds and raids, winning vassals, the boss post, heirless fiefs;
  fiefRivalry.py) and Power (tension and the rising, the plot against the president, the
  succession and ships; stateCrisis.py, stateNavy.py).
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, WARN
from statePolitics import (COMMANDER_AP, DEPUTY_IP, LEVY_AP, LEVY_IP, FEALTY_AP, FEALTY_IP, CALL_AP,
                           COMMISSION_AP, COMMISSION_IP)
import borderWar
import fiefRivalry
import stateCrisis
import stateNavy

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
ACTION_ACCENT = (96, 74, 40)
BAD = (196, 92, 80)
TABS = [("deputy", "Deputy"), ("militia", "Militia"), ("fealty", "Fealty"), ("vassals", "Vassals"),
        ("fiefs", "Fiefs"), ("assembly", "Assembly"), ("border", "Border"), ("rivals", "Rivals"), ("power", "Power")]


class StateWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.message = None
        self.open_button_rect = None
        self.tab = "deputy"
        self.fief_index = 0

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def tag(self):
        return self.graphics.player_nation_tag

    def available(self):
        sim = self.simulation()
        return sim is not None and hasattr(sim, "feudal_state") and bool(sim.feudal_state(self.tag()))

    def toggle(self) -> None:
        if not self.open and not self.available():
            return
        super().toggle()

    def _act(self, result):
        self.message = result
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(result[1], not result[0])

    def _do(self, fn, *args):
        sim = self.simulation()
        with sim.state_lock:
            self._act(fn(*args))

    def draw_open_button(self) -> None:
        """"State (F)" under the "Logistics" button, while the player plays a state of fiefs."""
        if not self.available():
            self.open_button_rect = None
            return
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = 0
        junta = getattr(self.graphics, "junta_window", None)
        if junta is not None and junta.open_button_rect is not None:
            left = junta.open_button_rect.right + 6
        strip = pygame.Rect(left, h, font.size("State (F)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "State (F)", font,
                          accent=TAB_ON if self.open else TAB_ACCENT)

    # --- Helpers ------------------------------------------------------------

    def _name(self, sim, person, title=True):
        if person is None:
            return "-"
        prefix = f"{person.title} " if title and getattr(person, "title", "") else ""
        return PersonLink(f"{prefix}{person.name} {person.familyName}", person.id)

    def _party(self, sim, person):
        party = sim.politics.parties.get(getattr(person, "party", 0)) if person is not None else None
        return (party.short, tuple(party.color)) if party is not None else ("-", theme.PANEL_TEXT_DIM)

    def _fief(self, sim):
        fiefs = sim.player_fiefs()
        if not fiefs:
            return None
        self.fief_index %= len(fiefs)
        return fiefs[self.fief_index]

    def _row_button(self, label, action, enabled=True):
        font = self.graphics.ui_font
        width = font.size(label)[0] + 24

        def hook(row_rect, cols):
            self._button(pygame.Rect(row_rect.right - width - 4, row_rect.top + 1, width, row_rect.height - 2),
                         label, action, accent=ACTION_ACCENT, enabled=enabled)
        return hook

    def _row_buttons(self, items):
        """Several buttons at a row's right end: [(label, action, enabled)], the last rightmost."""
        font = self.graphics.ui_font

        def hook(row_rect, cols):
            x = row_rect.right - 4
            for label, action, enabled in reversed(items):
                width = font.size(label)[0] + 20
                x -= width
                self._button(pygame.Rect(x, row_rect.top + 1, width, row_rect.height - 2), label, action,
                             accent=ACTION_ACCENT, enabled=enabled)
                x -= 6
        return hook

    def _lines(self, area, lines):
        """Text lines at the top of a tab; returns the area left below them."""
        line_h = self.graphics.ui_font.get_linesize() + 2
        y = area.top
        for text, color in lines:
            self._text(text, (area.left + 4, y), color, width=area.width - 8)
            y += line_h
        return pygame.Rect(area.left, y + 4, area.width, area.bottom - y - 4)

    def _action_row(self, area, items):
        """A row of buttons across a tab: [(label, action, enabled)]; returns the area below."""
        font = self.graphics.ui_font
        h = font.get_linesize() + 6
        x = area.left + 4
        for label, action, enabled in items:
            width = font.size(label)[0] + 24
            if x + width > area.right:
                x = area.left + 4
                area = pygame.Rect(area.left, area.top + h + 6, area.width, area.height - h - 6)
            self._button(pygame.Rect(x, area.top, width, h), label, action, accent=ACTION_ACCENT, enabled=enabled)
            x += width + 8
        return pygame.Rect(area.left, area.top + h + 8, area.width, area.height - h - 8)

    # --- Border, Rivals, Power ----------------------------------------------

    def _draw_border(self, area, sim, player):
        tag = self.tag()
        border = sim.border_state(tag)
        font_w = self.graphics.ui_font.size("0")[0]
        if not border or border.get("war") is None:
            self._lines(area, [("There is no war across the border.", theme.PANEL_TEXT_DIM),
                               ("When the Blancos rise in Uruguay, the Federalist coronéis help them from here: "
                                "you will choose whether to look away or keep the border.", theme.PANEL_TEXT_DIM)])
            return
        nation = sim.nation_manager.get_nation(border["rebel"])
        stance = border.get("player", "neutral")
        area = self._lines(area, [
            (f"War across the border with the {getattr(nation, 'name', border['rebel'])}: the border is "
             + ("closed by Rio." if border["closed"] else "open."), WARN if border["closed"] else theme.PANEL_TEXT),
            (f"Across it so far: {border['rifles']:,} rifles and {border['volunteers']:,} volunteers; "
             f"{border['caught']} smugglers caught.", theme.PANEL_TEXT),
            (f"Your stance: {borderWar.STANCE_WORDS.get(stance, stance)}.", GOOD)])
        area = self._action_row(area, [
            ("Turn a blind eye", lambda: self._do(sim.set_border_stance, "blind"), stance != "blind"),
            ("Keep the border", lambda: self._do(sim.set_border_stance, "enforce"), stance != "enforce"),
            ("Stand aside", lambda: self._do(sim.set_border_stance, "neutral"), stance != "neutral"),
            (f"Run rifles across ({borderWar.RUN_AP} AP, {borderWar.RUN_IP} IP)", lambda: self._do(sim.run_rifles),
             player.action_points >= borderWar.RUN_AP and player.influence_points >= borderWar.RUN_IP)])
        top = pygame.Rect(area.left, area.top, area.width, area.height // 2 - 4)
        bottom = pygame.Rect(area.left, top.bottom + 8, area.width, area.bottom - top.bottom - 8)
        fiefs = set(sim.border_fiefs(tag))
        patrolling = {u.id for u in sim.patrolling_units(tag)}
        rows = []
        for unit in sorted(sim._all_units(), key=lambda u: str(u.id)):
            if not sim.player_commands(unit) or unit.location not in fiefs or int(getattr(unit, "soldiers", 0) or 0) <= 0:
                continue
            on = unit.id in patrolling
            rows.append(([unit.name, sim.province_label(unit.location), f"{int(unit.soldiers):,}", "patrols" if on else ""],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD],
                         self._row_button(f"Patrol ({borderWar.PATROL_AP} AP, {borderWar.PATROL_DAYS} days)",
                                          lambda u=unit.id: self._do(sim.order_patrol, u),
                                          player.action_points >= borderWar.PATROL_AP)))
        widths = [area.width - font_w * 64, font_w * 18, font_w * 9, font_w * 37]
        self._list(top, "state_patrols", ["Your units on the border", "Where", "Men", ""], widths, rows,
                   ["left", "left", "right", "left"])
        rows = []
        for pid in sim.hunt_targets():
            lord = sim.lord_of(tag, pid)
            chance = sim.hunt_chance(pid)
            rows.append(([sim.province_label(pid), self._name(sim, lord, title=False), f"{sim.catch_chance(tag, pid) * 100:.0f}%"],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT],
                         self._row_button(f"Hunt smugglers ({chance}%, {borderWar.HUNT_AP} AP)",
                                          lambda p=pid: self._do(sim.hunt_smugglers, p),
                                          player.action_points >= borderWar.HUNT_AP)))
        widths = [font_w * 20, area.width - font_w * 64, font_w * 12, font_w * 32]
        self._list(bottom, "state_hunt", ["Smugglers' fief", "Lord", "Patrols", ""], widths, rows,
                   ["left", "left", "right", "left"])

    def _draw_rivals(self, area, sim, player):
        tag = self.tag()
        font_w = self.graphics.ui_font.size("0")[0]
        lines = [(f"Your money: {int(getattr(player, 'wealth', 0) or 0):,}.  Feuds: "
                  + (", ".join(sim._person_name(sim.people_manager.get_person(f['b'] if f['a'] == player.id else f['a']))
                               + f" {f['score'].get(str(player.id), 0)}-"
                               + f"{f['score'].get(str(f['b'] if f['a'] == player.id else f['a']), 0)}"
                               for f in sim.feuds_of(tag, player.id)) or "none") + ".", theme.PANEL_TEXT)]
        found = sim.player_boss_challenge()
        items = []
        if found is not None:
            region, boss, mine, theirs = found
            lines.append((f"Boss of {region} for your party: {sim._person_name(boss)} (power {theirs}; yours {mine}).",
                          theme.PANEL_TEXT))
            items.append((f"Challenge for the post ({sim.boss_chance()}%, {fiefRivalry.CHALLENGE_AP} AP, "
                          f"{fiefRivalry.CHALLENGE_IP} IP)", lambda: self._do(sim.challenge_boss),
                          mine >= 0.8 * theirs and player.influence_points >= fiefRivalry.CHALLENGE_IP))
        paid_to, paid_by = sim.tributes_of(tag, player.id)
        if paid_to or paid_by:
            lines.append(("Tribute: " + "; ".join(
                [f"{sim._person_name(sim.people_manager.get_person(t['payer']))} pays you" for t in paid_to]
                + [f"you pay {sim._person_name(sim.people_manager.get_person(t['payee']))} "
                   f"{sim.tribute_amount(player):,} a month" for t in paid_by]) + ".", theme.PANEL_TEXT))
        names = {"tribute": "tribute from", "fealty": "fealty of", "fief": "from"}
        for feud in sim.feuds_of(tag, player.id):
            rival_id = feud["b"] if feud["a"] == player.id else feud["a"]
            rival = sim.people_manager.get_person(rival_id)
            for term, pid in sim.terms_open(rival_id).items():
                what = (f"Demand {sim.province_label(pid)} from {sim._person_name(rival)}" if term == "fief"
                        else f"Demand {names[term]} {sim._person_name(rival)}")
                items.append((f"{what} ({sim.terms_chance(rival_id, term)}%, {fiefRivalry.TERMS_AP} AP)",
                              lambda r=rival_id, t=term: self._do(sim.demand_terms, r, t),
                              player.action_points >= fiefRivalry.TERMS_AP))
        for pid in sim.seizable_fiefs():
            items.append((f"Seize {sim.province_label(pid)} ({fiefRivalry.SEIZE_AP} AP, {fiefRivalry.SEIZE_IP} IP)",
                          lambda p=pid: self._do(sim.seize_fief, p), player.influence_points >= fiefRivalry.SEIZE_IP))
        area = self._lines(area, lines)
        if items:
            area = self._action_row(area, items)
        area = pygame.Rect(area.left, area.top, area.width, area.height - self.graphics.ui_font.get_linesize() - 6)
        lords = []
        for person in sim.feud_targets() + sim.vassal_targets():
            if person not in lords:
                lords.append(person)
        rows = []
        targets = sim.feud_targets()
        for lord in lords:
            short, color = self._party(sim, lord)
            opinion = sim.politics.opinion(lord, player)
            feud = sim.feud_between(tag, player.id, lord.id)
            buttons = []
            if feud is not None:
                attack, defence, pid = sim.raid_odds(lord.id)
                buttons.append((f"Raid {attack:,.0f} v {defence:,.0f}", lambda p=lord.id: self._do(sim.raid_estancias, p),
                                attack > 0 and player.action_points >= fiefRivalry.RAID_AP))
                buttons.append(("Peace", lambda p=lord.id: self._do(sim.end_feud, p),
                                player.influence_points >= fiefRivalry.PEACE_IP))
            elif lord in targets:
                claims = sim.claimable_fiefs(player, lord)
                if claims:
                    buttons.append((f"Feud for {sim.province_label(claims[0])}",
                                    lambda p=lord.id, c=claims[0]: self._do(sim.declare_feud, p, c),
                                    player.influence_points >= fiefRivalry.FEUD_IP))
                else:
                    buttons.append(("Feud", lambda p=lord.id: self._do(sim.declare_feud, p),
                                    player.influence_points >= fiefRivalry.FEUD_IP))
            if lord in sim.vassal_targets():
                if sim.approached(lord.id):
                    money = fiefRivalry.MONEY_OFFERS[1]
                    buttons.append((f"Protect {sim.vassal_chance(lord, 'protection')}%",
                                    lambda p=lord.id: self._do(sim.offer_vassalage, p, "protection"),
                                    player.influence_points >= fiefRivalry.PROTECTION_IP))
                    buttons.append((f"Pay {money:,} {sim.vassal_chance(lord, 'money', money)}%",
                                    lambda p=lord.id: self._do(sim.offer_vassalage, p, "money", money),
                                    int(getattr(player, "wealth", 0) or 0) >= money))
                else:
                    buttons.append(("Court", lambda p=lord.id: self._do(sim.approach_lord, p),
                                    player.action_points >= fiefRivalry.APPROACH_AP))
            fiefs = ", ".join(sim.province_label(p) for p in sim.fiefs_of(tag, lord.id))
            rows.append(([self._name(sim, lord, title=False), short, fiefs, f"{opinion:+.0f}"],
                         [theme.PANEL_TEXT, color, theme.PANEL_TEXT, GOOD if opinion >= 0 else BAD],
                         self._row_buttons(buttons)))
        widths = [font_w * 20, font_w * 8, font_w * 15, font_w * 8, area.width - font_w * 51]
        self._list(area, "state_rivals", ["Lord", "Party", "Fiefs", "Of you", ""], widths, rows,
                   ["left", "left", "left", "right", "left"])
        self._text(f"Feud {fiefRivalry.FEUD_AP} AP, {fiefRivalry.FEUD_IP} IP; raid {fiefRivalry.RAID_AP} AP; peace "
                   f"{fiefRivalry.PEACE_IP} IP; terms {fiefRivalry.TERMS_AP} AP (tribute 1 ahead, fealty 2, fief 3); "
                   f"court {fiefRivalry.APPROACH_AP} AP, protect {fiefRivalry.PROTECTION_IP} IP.",
                   (area.left + 4, area.bottom - self.graphics.ui_font.get_linesize() - 2), theme.PANEL_TEXT_DIM,
                   width=area.width - 8)

    def _draw_power(self, area, sim, player):
        tag = self.tag()
        font_w = self.graphics.ui_font.size("0")[0]
        state = sim._crisis(tag)
        tension = state["tension"]
        threshold = stateCrisis.RISING_THRESHOLD
        war = sim.state_rising_war(tag)
        lines = [(f"Tension {tension:.0f} (the Maragatos may rise past {threshold})"
                  + (": the Federalists are up in arms!" if war is not None else "."), BAD if war is not None else theme.PANEL_TEXT)]
        standings = sim.succession_standings(tag)[:4]
        governor = sim.state_governor(tag)
        ill = " (gravely ill)" if state.get("ill") else ""
        lines.append((f"President {sim._person_name(governor)}{ill}. The party would pick: "
                      + ", ".join(f"{sim._person_name(p)} ({v} lords)" for p, v, _ in standings) + ".", theme.PANEL_TEXT))
        plot = state["coup"]
        points, share, ours, loyal = sim.state_coup_preview()
        if governor is not None and governor.id != player.id:
            lines.append((f"Your plot: {len(plot['members'])} in it, exposure {plot['exposure']} of "
                          f"{stateCrisis.FOUND_EXPOSURE}. Expected {points} coup points of {stateCrisis.COUP_WIN} "
                          f"({share * 100:.0f}% of the Brigada; {ours:,} of ours against {loyal:,} in "
                          f"{sim.province_label(state['capital'])}).", WARN if plot["exposure"] >= 40 else theme.PANEL_TEXT))
        navy_state = sim._state_navy(tag)
        squadron = sim.state_squadron(tag)
        if squadron is not None:
            how = {"admiral": "its admiral is your friend", "delegado": "you are Rio's delegado"}.get(navy_state.get("how"), "")
            lines.append((f"{squadron.name}: " + (f"answers to you ({how})." if how else "answers to Rio.")
                          + f" State flotilla: {len(navy_state.get('flotilla', []))} steamer(s).", theme.PANEL_TEXT))
        area = self._lines(area, lines)
        can_call, _ = sim.can_call_rising()
        can_strike, _ = sim.can_strike_state()
        items = [
            (f"Call the Maragatos to arms ({stateCrisis.CALL_RISING_AP} AP, {stateCrisis.CALL_RISING_IP} IP)",
             lambda: self._do(sim.call_rising), can_call),
            (f"Canvass the party ({stateCrisis.CANVASS_AP} AP, {stateCrisis.CANVASS_IP} IP)", lambda: self._do(sim.canvass_party),
             player.party == state.get("governing_party") and governor is not None and governor.id != player.id),
            (f"Strike ({stateCrisis.STRIKE_AP} AP)", lambda: self._do(sim.strike_state_coup), can_strike),
            ("Give up the plot", lambda: self._do(sim.give_up_state_plot), bool(plot["members"])),
        ]
        if squadron is not None and not navy_state.get("patron_hq"):
            items.append((f"Court the admiral ({sim.court_admiral_chance()}%, {stateNavy.COURT_AP} AP, {stateNavy.COURT_IP} IP)",
                          lambda: self._do(sim.court_admiral), player.influence_points >= stateNavy.COURT_IP))
            items.append((f"Seek to be Rio's delegado ({sim.delegado_chance()}%, {stateNavy.DELEGADO_AP} AP, "
                          f"{stateNavy.DELEGADO_IP} IP)", lambda: self._do(sim.seek_delegado),
                          player.influence_points >= stateNavy.DELEGADO_IP))
        if sim.can_raise_flotilla():
            for ship in sim.flotilla_candidates()[:2]:
                ap, ip = sim.flotilla_cost(ship)
                items.append((f"Requisition the {ship.name} ({ap} AP, {ip} IP)",
                              lambda i=ship.id: self._do(sim.raise_flotilla_ship, i), player.influence_points >= ip))
        area = self._action_row(area, items)
        rows = []
        for person in sim.state_coup_candidates():
            short, color = self._party(sim, person)
            unit = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
            post = unit.name if unit is not None and getattr(unit, "leader_id", 0) == person.id else ", ".join(
                sim.province_label(p) for p in sim.fiefs_of(tag, person.id))
            chance = sim.state_coup_join_chance(person)
            rows.append(([self._name(sim, person, title=False), short, post, f"{sim.politics.opinion(person, player):+.0f}"],
                         [theme.PANEL_TEXT, color, theme.PANEL_TEXT, theme.PANEL_TEXT],
                         self._row_button(f"Approach ({chance}%, {stateCrisis.PLOT_AP} AP)",
                                          lambda p=person.id: self._do(sim.state_approach_conspirator, p),
                                          player.action_points >= stateCrisis.PLOT_AP)))
        widths = [font_w * 24, font_w * 8, area.width - font_w * 70, font_w * 8, font_w * 30]
        self._list(area, "state_plot", ["Plot with", "Party", "Post", "Of you", ""], widths, rows,
                   ["left", "left", "left", "right", "left"])

    # --- Left: the family ---------------------------------------------------

    def _draw_family(self, area, sim):
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 2
        tag = self.tag()
        y = area.top

        def row(label, value, color=theme.PANEL_TEXT):
            nonlocal y
            self._text(label, (area.left + 4, y), theme.PANEL_TEXT_DIM, width=area.width // 2 - 8)
            self._text(value, (area.left + area.width // 2, y), color, width=area.width // 2 - 8)
            y += line_h

        for label, value in sim.state_summary(tag):
            if label == "President of the state":
                value = self._name(sim, sim.state_governor(tag), title=False)
            row(label, value)
        y += 6
        player = sim.people_manager.get_player()
        pid = self._fief(sim)
        self._text("Your family", (area.left + 4, y), theme.PANEL_HEADER, width=area.width)
        y += line_h
        if pid is None:
            self._text("You hold no fief.", (area.left + 4, y), WARN, width=area.width - 8)
            y += line_h
        else:
            fief = sim.fief(tag, pid)
            fiefs = sim.player_fiefs()
            label = sim.province_label(pid) + (f"  ({self.fief_index + 1} of {len(fiefs)})" if len(fiefs) > 1 else "")
            row("Fief", label)
            if len(fiefs) > 1:
                self._button(pygame.Rect(area.right - 70, y - line_h, 64, line_h), "Next",
                             lambda: setattr(self, "fief_index", self.fief_index + 1), accent=TAB_ACCENT)
            unit = sim._find_unit_by_id(fief.get("militia")) if fief.get("militia") else None
            commander = sim.people_manager.get_person(getattr(unit, "leader_id", 0) or 0) if unit else None
            row("Militia", f"{unit.name}, {int(unit.soldiers):,} men" if unit else "none")
            row("Led by", self._name(sim, commander))
            row("Deputy", self._name(sim, sim.people_manager.get_person(fief.get("deputy") or 0)))
            men, cap = sim.fief_levy_size(pid)
            ok = men > 0 and player.action_points >= LEVY_AP and player.influence_points >= LEVY_IP
            self._button(pygame.Rect(area.left + 4, y, area.width - 8, line_h + 2),
                         (f"Raise a levy: {men:,} men ({LEVY_AP} AP, {LEVY_IP} IP; at most {cap:,})" if men > 0
                          else f"No recruits to raise now (at most {cap:,} under arms)"),
                         lambda: self._do(sim.fief_raise_levy, pid), accent=ACTION_ACCENT, enabled=ok)
            y += line_h + 8
        liege = sim.liege_of(tag, player.id)
        row("Your liege", self._name(sim, liege))
        row("Your vassals", str(len(sim.vassals_of(tag, player.id))))
        led = sim.player_led_unit()
        if led is not None and sim.fief_of_unit(led) is None:
            row("Your commission", led.name, GOOD)
        y += 6
        self._text("A commission", (area.left + 4, y), theme.PANEL_HEADER, width=area.width)
        y += line_h
        for kind, label in (("state", "the Brigada Militar"), ("federal", "the federal army")):
            chance = sim.commission_chance(kind)
            ok = bool(sim.commission_units(kind)) and player.action_points >= COMMISSION_AP \
                and player.influence_points >= COMMISSION_IP
            self._button(pygame.Rect(area.left + 4, y, area.width - 8, line_h + 2),
                         f"Seek a command in {label} ({chance}%; {COMMISSION_AP} AP, {COMMISSION_IP} IP)",
                         lambda k=kind: self._do(sim.seek_commission, k), accent=ACTION_ACCENT, enabled=ok)
            y += line_h + 6
        if self.message is not None and y + line_h <= area.bottom:
            self._text(self.message[1], (area.left + 4, y + 4), GOOD if self.message[0] else BAD, width=area.width - 8)

    # --- Right: the lists ---------------------------------------------------

    def _draw_tabs(self, area):
        font = self.graphics.ui_font
        x = area.left
        h = font.get_linesize() + 6
        for key, label in TABS:
            w = font.size(label)[0] + 24
            self._button(pygame.Rect(x, area.top, w, h), label, lambda k=key: setattr(self, "tab", k),
                         accent=TAB_ON if self.tab == key else TAB_ACCENT)
            x += w + 6
        return pygame.Rect(area.left, area.top + h + 8, area.width, area.height - h - 8)

    def _draw_list(self, area, sim):
        tag = self.tag()
        player = sim.people_manager.get_player()
        font_w = self.graphics.ui_font.size("0")[0]
        pid = self._fief(sim)
        fief = sim.fief(tag, pid) if pid is not None else None
        if self.tab == "border":
            return self._draw_border(area, sim, player)
        if self.tab == "rivals":
            return self._draw_rivals(area, sim, player)
        if self.tab == "power":
            return self._draw_power(area, sim, player)
        if self.tab in ("deputy", "militia") and fief is None:
            self._text("You hold no fief.", (area.left + 4, area.top), WARN)
            return
        if self.tab == "deputy":
            rows = []
            for person in sim.deputy_candidates(player, pid):
                short, color = self._party(sim, person)
                sits = fief.get("deputy") == person.id
                rows.append(([self._name(sim, person), short, str(person.skill_politics), str(person.influence),
                              "sits" if sits else ""],
                             [theme.PANEL_TEXT, color, theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD],
                             None if sits else self._row_button(f"Name ({DEPUTY_IP} IP)",
                                                                lambda p=person.id: self._do(sim.fief_appoint_deputy, pid, p),
                                                                player.influence_points >= DEPUTY_IP)))
            widths = [area.width - font_w * 52, font_w * 12, font_w * 9, font_w * 9, font_w * 22]
            self._list(area, "state_deputy", ["Who", "Party", "Politics", "Influence", ""], widths, rows,
                       ["left", "left", "right", "right", "left"])
        elif self.tab == "militia":
            rows = []
            for person in sim.militia_candidates(player, pid):
                leads = fief.get("commander") == person.id
                rows.append(([self._name(sim, person), str(person.skill_army), str(person.get_age()), "leads" if leads else ""],
                             [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD],
                             None if leads else self._row_button(f"Lead ({COMMANDER_AP} AP)",
                                                                 lambda p=person.id: self._do(sim.fief_appoint_commander, pid, p),
                                                                 player.action_points >= COMMANDER_AP)))
            widths = [area.width - font_w * 42, font_w * 8, font_w * 6, font_w * 28]
            self._list(area, "state_militia", ["Who", "Army", "Age", ""], widths, rows, ["left", "right", "right", "left"])
        elif self.tab == "fealty":
            rows = []
            liege = sim.liege_of(tag, player.id)
            for person in sim.liege_options(player):
                short, color = self._party(sim, person)
                opinion = sim.politics.opinion(person, player)
                current = liege is not None and liege.id == person.id
                rows.append(([self._name(sim, person, title=False), short, f"{opinion:+.0f}", "your liege" if current else ""],
                             [theme.PANEL_TEXT, color, GOOD if opinion >= 0 else BAD, GOOD],
                             None if current else self._row_button(f"Swear ({FEALTY_AP} AP, {FEALTY_IP} IP)",
                                                                   lambda p=person.id: self._do(sim.swear_fealty, p),
                                                                   player.action_points >= FEALTY_AP)))
            widths = [area.width - font_w * 52, font_w * 12, font_w * 8, font_w * 32]
            self._list(area, "state_fealty", ["Lord", "Party", "Of you", ""], widths, rows, ["left", "left", "right", "left"])
        elif self.tab == "vassals":
            rows = []
            for person in sim.vassals_of(tag, player.id):
                short, color = self._party(sim, person)
                opinion = sim.politics.opinion(person, player)
                fiefs = ", ".join(sim.province_label(p) for p in sim.fiefs_of(tag, person.id))
                rows.append(([self._name(sim, person, title=False), short, fiefs, f"{opinion:+.0f}"],
                             [theme.PANEL_TEXT, color, theme.PANEL_TEXT, GOOD if opinion >= 0 else BAD],
                             self._row_button(f"Call levy ({CALL_AP} AP)", lambda p=person.id: self._do(sim.call_levy, p),
                                              player.action_points >= CALL_AP)))
            widths = [area.width - font_w * 64, font_w * 12, font_w * 22, font_w * 8, font_w * 22]
            self._list(area, "state_vassals", ["Vassal", "Party", "Fiefs", "Of you", ""], widths, rows,
                       ["left", "left", "left", "right", "left"])
        elif self.tab == "fiefs":
            rows = []
            state = sim.feudal_state(tag)
            for key, row in sorted(state["fiefs"].items(), key=lambda kv: (kv[1]["region"], int(kv[0]))):
                lord = sim.people_manager.get_person(row["lord"])
                liege = sim.liege_of(tag, row["lord"])
                unit = sim._find_unit_by_id(row.get("militia")) if row.get("militia") else None
                short, color = self._party(sim, lord)
                rows.append(([sim.province_label(int(key)), row["region"], self._name(sim, lord, title=False), short,
                              self._name(sim, liege, title=False), f"{int(unit.soldiers):,}" if unit else "-"],
                             [theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT, color, theme.PANEL_TEXT,
                              theme.PANEL_TEXT], None))
            rest = (area.width - font_w * 60 - 18) // 2
            widths = [font_w * 22, font_w * 12, rest, font_w * 13, rest, font_w * 13]
            self._list(area, "state_fiefs", ["Fief", "Region", "Lord", "Party", "Liege", "Militia"], widths, rows,
                       ["left", "left", "left", "left", "left", "right"])
        else:
            rows = []
            for pid_seat, deputy, named_by in sim.state_assembly(tag):
                short, color = self._party(sim, deputy)
                rows.append(([sim.province_label(pid_seat), self._name(sim, deputy, title=False), short,
                              self._name(sim, named_by, title=False)],
                             [theme.PANEL_TEXT, theme.PANEL_TEXT, color, theme.PANEL_TEXT], None))
            widths = [font_w * 20, (area.width - font_w * 34) // 2, font_w * 14, (area.width - font_w * 34) // 2]
            self._list(area, "state_assembly", ["Seat", "Deputy", "Party", "Named by"], widths, rows)

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        sim = self.simulation()
        if sim is None or not self.available():
            self.open = False
            self.rect = None
            return

        screen = self.graphics.screen
        screen_w, screen_h = screen.get_size()
        map_w = screen_w - self.graphics.panel_width
        bar_h = self.graphics.ui_font.get_linesize() + 14
        rect = pygame.Rect(16, bar_h + 8, map_w - 32, screen_h - bar_h - 24)
        self.rect = rect

        dim = pygame.Surface((map_w, screen_h), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 90))
        screen.blit(dim, (0, 0))
        self._panel(rect)

        with sim.state_lock:
            nation = sim.nation_manager.get_nation(self.tag()) if sim.nation_manager is not None else None
            title = self.title_font.render(str(getattr(nation, "name", None) or self.tag()), True, theme.PANEL_HEADER)
            screen.blit(title, (rect.left + 14, rect.top + 10))
            hint = "You head a family: your fief's militia answers to you, and you name its deputy."
            self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                       width=rect.width - title.get_width() - 300)
            quit_rect = pygame.Rect(rect.right - 250, rect.top + 8, 62, title.get_height() + 4)   # clear of the AP box
            self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

            pad = 12
            inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                                rect.bottom - quit_rect.bottom - 10 - pad)
            left = pygame.Rect(inner.left, inner.top, int(inner.width * 0.38), inner.height)
            right = pygame.Rect(left.right + pad, inner.top, inner.right - left.right - pad, inner.height)
            self._draw_family(self._box(left, "Your family"), sim)
            self._draw_list(self._draw_tabs(self._box(right, dict(TABS)[self.tab])), sim)
