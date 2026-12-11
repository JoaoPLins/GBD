"""People window: a Crusader Kings style list of characters and a character sheet
with the actions the player can take on them (talk, approach, convert, recruit).

Opened from the top bar (People, C) or from a province's People button, which
filters the list to that province.
"""

import math

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, WARN, BAD
from politics import (AP_MAX, CHARACTER_ACTIONS, FACTION_DOMINANCE, LOBBY_LEADER_AP_PER_DAY,
                      PERSONALITY_NAMES)

PERSON_TYPES = {0: "Spy", 1: "Army", 2: "Engineer", 3: "Politician", 4: "Agitator", 5: "Notable"}
FILTER_ACCENT = (70, 84, 104)
FILTER_ON = (126, 104, 52)
ACTION_ACCENT = (74, 98, 70)
SELECTED_ROW = (126, 104, 52)
ACTION_ORDER = ("talk", "approach", "convert", "recruit")
PIE_GAP = 2          # px of panel showing between slices


class PeopleWindow(LogisticsWindow):
    """Reuses the logistics window's panel, list and button drawing."""

    def __init__(self, graphics):
        super().__init__(graphics)
        self.filter = "notable"          # notable | province | faction | party:<id> | all
        self.province_id = 0
        self.selected_id = None
        self.last_result = None          # ActionResult of the last action, shown on the sheet
        self.sheet_mode = "person"       # person | faction (the My faction overview)

    # --- State --------------------------------------------------------------

    def politics(self):
        return getattr(getattr(self.game, "simulation", None), "politics", None)

    def people_manager(self):
        return getattr(getattr(self.game, "simulation", None), "people_manager", None)

    def player(self):
        manager = self.people_manager()
        return manager.get_person(1) if manager is not None else None

    def nation_tag(self):
        """The player's nation, or the one a rebel player broke away from (people keep their nation)."""
        tag = self.graphics.player_nation_tag
        nation = self.game.nation_manager.get_nation(tag) if tag else None
        if nation is not None and nation.extra.get("rebel_of"):
            return nation.extra["rebel_of"]
        return tag

    def open_for_province(self, province_id) -> None:
        self.province_id = province_id or 0
        self.set_filter("province" if self.province_id else "notable")
        if not self.open:
            self.toggle()

    def set_filter(self, name) -> None:
        self.filter = name
        self._scroll["people_list"] = 0
        self.sheet_mode = "faction" if name == "faction" else "person"

    def select(self, person_id) -> None:
        if person_id != self.selected_id:
            self.last_result = None
        self.selected_id = person_id
        self.sheet_mode = "person"

    def show_faction(self) -> None:
        self.sheet_mode = "faction"
        self.last_result = None

    def do_action(self, action, target) -> None:
        sim = self.game.simulation
        with sim.state_lock:
            self.last_result = self.politics().do_action(action, self.player(), target)

    def toggle_keep_at_it(self, action, target) -> None:
        """Repeat an action on someone each time it's possible, until it works or you stop it."""
        politics, player = self.politics(), self.player()
        with self.game.simulation.state_lock:
            politics.set_ongoing(player, action, target.id, not politics.is_ongoing(player, action, target.id))

    def stop_ongoing(self, action, target_id) -> None:
        with self.game.simulation.state_lock:
            self.politics().set_ongoing(self.player(), action, target_id, False)

    def toggle_lobby_leader(self) -> None:
        player = self.player()
        with self.game.simulation.state_lock:
            self.politics().set_lobbying_leader(player, not player.lobbying_leader)

    def listed_people(self):
        manager = self.people_manager()
        politics = self.politics()
        player = self.player()
        tag = self.nation_tag()
        if manager is None or not tag:
            return []
        people = [p for p in manager.people_list[1:]
                  if p is not None and p.alive and p.nation == tag and p.age >= 16 and p.id != 1]
        if self.filter == "province":
            people = [p for p in people if p.home == self.province_id or p.location == self.province_id]
        elif self.filter == "faction" and player is not None:
            people = [p for p in people if player.faction and p.faction == player.faction]
        elif self.filter.startswith("party:"):
            party_id = int(self.filter.split(":")[1])
            people = [p for p in people if p.party == party_id]
        elif self.filter == "notable":
            important = set(manager.important_people)
            leaders = {f.leader_id for f in politics.factions.values()} if politics else set()
            people = [p for p in people if p.id in important or p.id in leaders or p.influence >= 60]
        people.sort(key=lambda p: (-(p.id in manager.important_people), -p.influence, p.familyName, p.name))
        return people

    # --- Helpers ------------------------------------------------------------

    def _name(self, person):
        if person is None:
            return "-"
        title = f"{person.title} " if getattr(person, "title", "") else ""
        return f"{title}{person.name} {person.familyName}".strip()

    def _province_name(self, province_id) -> str:
        province = self.game.map.get_province_by_id(province_id)
        return str(province.get("name")) if province and province.get("name") else f"Prov {province_id}"

    def _unit_name(self, unit_id):
        sim = self.game.simulation
        unit = sim._find_unit_by_id(unit_id) if unit_id else None
        return unit.name if unit is not None else None

    # --- Sections -----------------------------------------------------------

    def _draw_filters(self, rect, politics, tag):
        font = self.graphics.ui_font
        x, y = rect.left, rect.top
        h = font.get_linesize() + 8
        options = [("notable", "Notable")]
        if self.province_id:
            options.append(("province", f"In {self._province_name(self.province_id)}"))
        options.append(("faction", "My faction"))
        nation_politics = politics.nation_politics(tag) if politics is not None else None
        for party_id in (nation_politics.parties if nation_politics is not None else []):
            options.append((f"party:{party_id}", politics.party_name(party_id)))
        options.append(("all", "Everyone"))
        for key, label in options:
            w = font.size(label)[0] + 20
            button = pygame.Rect(x, y, w, h)
            self._button(button, label, lambda k=key: self.set_filter(k),
                         accent=FILTER_ON if self.filter == key else FILTER_ACCENT)
            x += w + 6

    def _draw_list(self, area, people, politics, player):
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 41 - 14, font_w * 15, font_w * 10, font_w * 5, font_w * 5, font_w * 6]
        rows = []
        for person in people:
            party = politics.party(person.party) if politics else None
            faction = politics.faction(person.faction) if politics else None
            opinion = politics.opinion(person, player) if politics and player else 0
            selected = person.id == self.selected_id

            def hook(row_rect, cols, person=person, selected=selected):
                if selected:
                    pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                self._buttons.append((row_rect, lambda: self.select(person.id)))

            name_color = theme.PANEL_HEADER if selected else theme.PANEL_TEXT
            rows.append(([self._name(person), faction.name if faction else (party.short if party else "-"),
                          PERSON_TYPES.get(person.type, "?"), str(person.age), str(person.influence), f"{opinion:+d}"],
                         [name_color, faction.color if faction else (party.color if party else theme.PANEL_TEXT_DIM),
                          theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT,
                          GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        self._list(area, "people_list", ["Name", "Faction", "Role", "Age", "Infl.", "You"], widths, rows,
                   ["left", "left", "left", "right", "right", "right"])

    def _stat(self, label, value, pos, width, color=theme.PANEL_TEXT):
        self._text(label, pos, theme.PANEL_TEXT_DIM, width=width // 2)
        self._text(value, (pos[0] + width // 2, pos[1]), color, width=width // 2)

    def _draw_sheet(self, area, person, politics, player):
        if person is None:
            self._text("Pick someone from the list.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        party = politics.party(person.party)
        faction = politics.faction(person.faction)
        known = politics.knows(player, person)

        title = self.title_font.render(self._name(person), True, theme.PANEL_HEADER)
        screen.blit(title, (area.left, area.top))
        y = area.top + title.get_height() + 4
        gender = "woman" if getattr(person, "gender", "m") == "f" else "man"
        self._text(f"{PERSON_TYPES.get(person.type, '?')}, {PERSONALITY_NAMES.get(person.Personality, '?').lower()} {gender}, "
                   f"age {person.age}, from {self._province_name(person.home)}",
                   (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h
        party_text = party.name if party else "No party"
        if faction is not None:
            party_text += f"  -  {faction.name}"
            if faction.leader_id == person.id:
                party_text += " (leader)"
        if party is not None and party.leader_id == person.id:
            party_text += "  -  party leader"
        self._text(party_text, (area.left, y), faction.color if faction else (party.color if party else theme.PANEL_TEXT),
                   width=area.width)
        y += line_h
        unit_name = self._unit_name(person.Unit)
        if unit_name:
            self._text(f"Serves in: {unit_name}", (area.left, y), theme.PANEL_TEXT, width=area.width)
            y += line_h
        y += 4

        # Stats in two columns.
        col_w = (area.width - 12) // 2
        left = [("Influence", str(person.influence), theme.PANEL_TEXT),
                ("Loyalty to state", str(person.loyalty) if known else "?",
                 (GOOD if person.loyalty >= 60 else WARN if person.loyalty >= 35 else BAD) if known else theme.PANEL_TEXT_DIM),
                ("Party loyalty", str(person.party_loyalty) if known else "?", theme.PANEL_TEXT if known else theme.PANEL_TEXT_DIM),
                ("You know", f"{min(100, person.playerInfo)}%", theme.PANEL_TEXT)]
        right = [("Army", str(person.skill_army), theme.PANEL_TEXT),
                 ("Politics", str(person.skill_politics), theme.PANEL_TEXT),
                 ("Administration", str(person.skill_admin), theme.PANEL_TEXT),
                 ("Engineering", str(person.skill_engineer), theme.PANEL_TEXT)]
        for i, ((l_label, l_value, l_color), (r_label, r_value, r_color)) in enumerate(zip(left, right)):
            self._stat(l_label, l_value, (area.left, y + i * line_h), col_w, l_color)
            self._stat(r_label, r_value, (area.left + col_w + 12, y + i * line_h), col_w, r_color)
        y += len(left) * line_h + 8

        # Opinion of you, with its reasons (CK2 style).
        opinion = politics.opinion(person, player)
        self._text(f"Opinion of you: {opinion:+d}", (area.left, y),
                   GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT, width=area.width)
        y += line_h
        for reason, value in politics.opinion_breakdown(person, player):
            self._text(f"   {reason}", (area.left, y), theme.PANEL_TEXT_DIM, width=col_w)
            self._text(f"{value:+d}", (area.left + col_w, y), GOOD if value > 0 else BAD, width=60)
            y += line_h - 2
        y += 6

        # What they think of the leaders, if you know them well enough.
        nation_politics = politics.nation_politics(person.nation)
        if nation_politics is not None:
            leaders = [self.people_manager().get_person(politics.party(pid).leader_id) for pid in nation_politics.parties]
            parts = []
            for leader in leaders:
                if leader is not None and leader.id != person.id:
                    value = politics.opinion(person, leader) if known else None
                    parts.append(f"{leader.familyName}: {value:+d}" if value is not None else f"{leader.familyName}: ?")
            if parts:
                self._text("Thinks of  " + "   ".join(parts), (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
                y += line_h + 4

        # Actions.
        button_h = line_h + 6
        actions_top = max(y + 4, area.bottom - button_h * len(ACTION_ORDER) - line_h * 3 - 12)
        y = actions_top
        for action in ACTION_ORDER:
            spec = CHARACTER_ACTIONS[action]
            available, why = politics.action_available(action, player, person)
            chance = politics.action_chance(action, player, person) if available else None
            button = pygame.Rect(area.left, y, 150, button_h - 4)
            self._button(button, spec["label"], lambda a=action: self.do_action(a, person),
                         accent=ACTION_ACCENT, enabled=available)
            # Keep at it: repeat when off cooldown and you have the points, until it works.
            keeping = politics.is_ongoing(player, action, person.id)
            waiting = politics.action_cooldown(action, person) > 0 or "point" in why or "influence" in why
            keep = pygame.Rect(button.right + 6, y, 92, button_h - 4)
            self._button(keep, "Stop trying" if keeping else "Keep at it",
                         lambda a=action: self.toggle_keep_at_it(a, person),
                         accent=FILTER_ON if keeping else FILTER_ACCENT, enabled=keeping or available or waiting)
            button = keep
            if available:
                cost = f"{spec['ap']} AP" + (f", {spec['ip']} IP" if spec["ip"] else "")
                detail = f"{cost}.  {spec['text']}" if action == "talk" else f"{chance}%, {cost}.  {spec['text']}"
                color = theme.PANEL_TEXT
            else:
                detail, color = why, theme.PANEL_TEXT_DIM
            self._text(detail, (button.right + 10, y + 2), color, width=area.right - button.right - 10)
            y += button_h

        if self.last_result is not None:
            color = GOOD if self.last_result.success else WARN
            words = self.last_result.message.split()
            line, lines = "", []
            for word in words:
                candidate = f"{line} {word}".strip()
                if font.size(candidate)[0] > area.width and line:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            lines.append(line)
            for text in lines[:3]:
                y += 2
                self._text(text, (area.left, y), color, width=area.width)
                y += line_h - 2

    def _draw_pie(self, center, radius, slices):
        """slices: [(value, color)]. Drawn clockwise from 12 o'clock with a PIE_GAP gap between slices."""
        screen = self.graphics.screen
        total = sum(value for value, _ in slices)
        if total <= 0:
            pygame.draw.circle(screen, theme.PANEL_EDGE_DARK, center, radius, 2)
            return
        angle = -math.pi / 2
        cx, cy = center
        for value, color in slices:
            sweep = 2 * math.pi * value / total
            if sweep <= 0:
                continue
            steps = max(2, int(sweep * radius / 4))
            points = [center] + [(cx + radius * math.cos(angle + sweep * i / steps),
                                  cy + radius * math.sin(angle + sweep * i / steps)) for i in range(steps + 1)]
            pygame.draw.polygon(screen, color, points)
            angle += sweep
        # Gaps: panel-coloured spokes on every slice edge, so touching colours never blend.
        if len([s for s in slices if s[0] > 0]) > 1:
            angle = -math.pi / 2
            for value, _ in slices:
                end = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
                pygame.draw.line(screen, theme.PANEL_SECTION, center, end, PIE_GAP)
                angle += 2 * math.pi * value / total

    def _draw_faction(self, area, politics, player):
        """My faction: who leads it, how strong it is, your points, and the nation's factions as a pie."""
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        faction = politics.faction(player.faction)
        if faction is None:
            self._text("You belong to no faction.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        party = politics.party(faction.party)
        pm = self.people_manager()
        title = self.title_font.render(faction.name, True, theme.PANEL_HEADER)
        screen.blit(title, (area.left, area.top))
        y = area.top + title.get_height() + 4
        self._text(f"{party.name}.  {faction.text}", (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h
        leader = pm.get_person(faction.leader_id)
        members = sum(1 for p in pm.people_list[1:] if p is not None and p.alive and p.faction == faction.id)
        share = politics.faction_share(faction.id)
        self._text(f"Leader: {self._name(leader)}    Members: {members}    Strength: {share * 100:.0f}% of the nation",
                   (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        if share > FACTION_DOMINANCE:
            self._text(f"Other factions resent your faction's size: {-(share - FACTION_DOMINANCE) * 100:+.0f} opinion.",
                       (area.left, y), WARN, width=area.width)
            y += line_h
        y += 4

        # Points and where they come from.
        nation_politics = politics.nation_politics(player.nation)
        head = pm.get_person(nation_politics.head_of_state) if nation_politics is not None else None
        skill_ip, size_ip, regard = politics.ip_breakdown(player)
        self._text(f"Action points  {int(player.action_points)} / {AP_MAX}   (+{politics.ap_per_day(player):.1f} a day "
                   f"from your politics skill {player.skill_politics})", (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        self._text(f"Influence  {int(player.influence_points)}   (+{skill_ip + size_ip:.1f} a day)",
                   (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        self._text(f"    {skill_ip:.1f} from members' politics,  {size_ip:.1f} from strength x party leader's "
                   f"opinion ({regard:+d})",
                   (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h + 4
        leader_of_party = politics.party_leader_of(player)
        lobbying = bool(player.lobbying_leader)
        button = pygame.Rect(area.left, y, 190, line_h + 2)
        self._button(button, "Stop lobbying" if lobbying else "Lobby the party leader", self.toggle_lobby_leader,
                     accent=FILTER_ON if lobbying else ACTION_ACCENT, enabled=leader_of_party is not None)
        if leader_of_party is None:
            detail, color = "Your party has no leader to lobby.", theme.PANEL_TEXT_DIM
        else:
            gain = politics.lobby_leader_ip(player)
            stalled = lobbying and player.action_points < LOBBY_LEADER_AP_PER_DAY
            detail = (f"-{LOBBY_LEADER_AP_PER_DAY:g} AP, +{gain:.1f} IP a day; "
                      f"{leader_of_party.familyName.split()[0]} likes you more."
                      + ("  Waiting for action points." if stalled else ""))
            color = WARN if stalled else theme.PANEL_TEXT
        self._text(detail, (button.right + 10, y + 2), color, width=area.right - button.right - 10)
        y += line_h + 8
        # Actions you keep trying.
        for entry in list(player.ongoing):
            target = pm.get_person(entry["target"])
            stop = pygame.Rect(area.left, y, 60, line_h)
            self._button(stop, "Stop", lambda e=entry: self.stop_ongoing(e["action"], e["target"]),
                         accent=CANCEL_ACCENT)
            wait = politics.action_cooldown(entry["action"], target) if target is not None else 0
            note = f"next try in {wait} days" if wait > 0 else "trying when you have the points"
            self._text(f"Keep trying: {CHARACTER_ACTIONS[entry['action']]['label']} {self._name(target)}  ({note})",
                       (stop.right + 10, y + 1), theme.PANEL_TEXT, width=area.right - stop.right - 10)
            y += line_h + 2
        if player.ongoing:
            y += 4
        if self.last_result is not None:
            self._text(self.last_result.message, (area.left, y), GOOD if self.last_result.success else WARN,
                       width=area.width)
            y += line_h
        y += 4

        # Pie of every faction in the nation, legend grouped by party.
        theme.draw_header_bar(screen, pygame.Rect(area.left, y, area.width, line_h + 2), "Strength of the factions", font)
        y += line_h + 10
        strengths = politics.faction_strengths(player.nation)
        factions = [politics.faction(fid) for fid in sorted(strengths)]
        total = sum(strengths.values()) or 1
        radius = max(30, min((area.bottom - y) // 2 - 6, area.width // 5))
        center = (area.left + radius + 8, y + radius + 4)
        self._draw_pie(center, radius, [(strengths[f.id], f.color) for f in factions])
        lx = center[0] + radius + 24
        ly = y
        swatch = font.get_linesize() - 4
        for party_id in (nation_politics.parties if nation_politics is not None else []):
            self._text(politics.party(party_id).name, (lx, ly), theme.PANEL_HEADER, width=area.right - lx)
            ly += line_h
            for f in factions:
                if f.party != party_id:
                    continue
                pygame.draw.rect(screen, f.color, (lx + 6, ly + 3, swatch, swatch), border_radius=2)
                mine = "  (yours)" if f.id == player.faction else ""
                self._text(f"{f.name}{mine}", (lx + swatch + 14, ly), theme.PANEL_TEXT, width=area.right - lx - swatch - 80)
                self._text(f"{strengths[f.id] * 100 / total:.0f}%", (area.right - 60, ly), theme.PANEL_TEXT,
                           width=56, align="right")
                ly += line_h
            ly += 4

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """"People" button beside the "Politics" one."""
        previous = getattr(self.graphics, "politics_window", None)
        anchor = previous.open_button_rect if previous is not None else None
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("People (C)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "People (C)", font,
                          accent=(126, 104, 52) if self.open else (70, 84, 104))

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        politics = self.politics()
        player = self.player()
        tag = self.nation_tag()
        if politics is None or player is None or not tag:
            self.open = False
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

        title = self.title_font.render("People", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        you = (f"You: {self._name(player)}, {politics.party_name(player.party)} - {politics.faction_name(player.faction)}"
               f"     Action points {int(player.action_points)}/{AP_MAX}     Influence {int(player.influence_points)}")
        self._text(you, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                   width=rect.width - title.get_width() - 140)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        line_h = self.graphics.ui_font.get_linesize()
        filters = pygame.Rect(rect.left + pad, quit_rect.bottom + 8, rect.width - 2 * pad, line_h + 8)
        self._draw_filters(filters, politics, tag)
        inner = pygame.Rect(rect.left + pad, filters.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - filters.bottom - 10 - pad)

        people = self.listed_people()
        if self.selected_id not in {p.id for p in people} and people and self.selected_id is None:
            self.selected_id = people[0].id
        selected = self.people_manager().get_person(self.selected_id) if self.selected_id else None

        list_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.50), inner.height)
        sheet_rect = pygame.Rect(list_rect.right + pad, inner.top, inner.right - list_rect.right - pad, inner.height)
        self._draw_list(self._box(list_rect, f"Characters ({len(people)})"), people, politics, player)
        if self.sheet_mode == "faction":
            self._draw_faction(self._box(sheet_rect, "My faction"), politics, player)
        else:
            body = self._box(sheet_rect, "Character")
            if self.filter == "faction":
                back = pygame.Rect(body.right - 130, body.top, 130, self.graphics.ui_font.get_linesize() + 6)
                self._button(back, "Faction overview", self.show_faction, accent=FILTER_ACCENT)
            self._draw_sheet(body, selected, politics, player)
