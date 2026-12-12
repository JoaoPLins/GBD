"""Politics window: the balance of power between the parties, tension, the
parties' strength, province loyalties and the nation's notable people.
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, WARN, BAD
from politics import CAMPAIGN_COST, CAMPAIGN_SHIFT, CAMPAIGN_TENSION, CAMPAIGN_TENSION_CHANCE, PERSONALITY_NAMES

PERSON_TYPES = {0: "Spy", 1: "Army", 2: "Engineer", 3: "Politician", 4: "Agitator", 5: "Notable"}
SWITCH_ACCENT = (92, 76, 120)
TURNCOAT_OPINION = -30
TURNCOAT_MONTHS = 24


class PoliticsWindow(LogisticsWindow):
    """Reuses the logistics window's panel, list and button drawing."""

    def __init__(self, graphics):
        super().__init__(graphics)

    def politics(self):
        sim = getattr(self.game, "simulation", None)
        return getattr(sim, "politics", None)

    def nation_politics(self):
        """The player's nation, or the nation a rebel player broke away from."""
        manager = self.politics()
        tag = self.graphics.player_nation_tag
        if manager is None or not tag:
            return None
        politics = manager.nation_politics(tag)
        if politics is None:
            nation = self.game.nation_manager.get_nation(tag)
            rebel_of = nation.extra.get("rebel_of") if nation is not None else None
            politics = manager.nation_politics(rebel_of) if rebel_of else None
        return politics

    def _person_name(self, person):
        if person is None:
            return "-"
        return f"{person.name} {person.familyName}".strip()

    def switch_player_party(self, party_id):
        """The player changes party. Their old comrades remember it."""
        sim = self.game.simulation
        manager = self.politics()
        player = sim.people_manager.get_player()
        if player is None or player.party == party_id:
            return
        with sim.state_lock:
            old_party = player.party
            for person in sim.people_manager.people_list[1:]:
                if person is not None and person.party == old_party and person.id != player.id:
                    manager.add_opinion_modifier(person, player.id, "Turncoat", TURNCOAT_OPINION, TURNCOAT_MONTHS)
            player.party = party_id
            player.faction = manager.pick_faction(player, aligned=True)
            manager._factions_changed()
            manager.add_log(player.nation, f"You join the {manager.party_name(party_id)}.")

    def lobby(self):
        sim = self.game.simulation
        with sim.state_lock:
            self.politics().campaign(sim.people_manager.get_player())

    # --- Sections -----------------------------------------------------------

    def _draw_balance(self, rect, manager, politics):
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        left, right = manager.party(politics.left_party), manager.party(politics.right_party)

        bar = pygame.Rect(rect.left + 150, rect.top + line_h + 10, rect.width - 300, 22)
        self._text(left.short, (rect.left, bar.top + 2), left.color, width=140, align="right")
        self._text(right.short, (bar.right + 10, bar.top + 2), right.color, width=140)

        def x_of(value):
            return bar.left + int((value + 100) / 200 * bar.width)

        for balance_range in politics.ranges:
            segment = pygame.Rect(x_of(balance_range.min), bar.top, max(1, x_of(balance_range.max) - x_of(balance_range.min)), bar.height)
            middle = (balance_range.min + balance_range.max) / 2
            color = left.color if middle < 0 else right.color
            strength = min(1.0, abs(middle) / 100 + 0.15) if middle else 0.0
            fill = tuple(int(60 + (c - 60) * strength * 0.7) for c in color)
            active = balance_range is politics.current_range()
            pygame.draw.rect(screen, fill, segment)
            pygame.draw.rect(screen, theme.PANEL_HEADER if active else theme.PANEL_EDGE_DARK, segment, 2 if active else 1)
            label = self.graphics._fit_text_with_font(font, balance_range.name, segment.width - 6)
            surface = font.render(label, True, theme.PANEL_HEADER if active else theme.PANEL_TEXT_DIM)
            screen.blit(surface, (segment.centerx - surface.get_width() // 2, bar.bottom + 4))

        target_x = x_of(politics.last_target)
        pygame.draw.line(screen, theme.PANEL_TEXT_DIM, (target_x, bar.top - 4), (target_x, bar.bottom + 2), 1)
        marker_x = x_of(politics.balance)
        pygame.draw.polygon(screen, theme.PANEL_HEADER,
                            [(marker_x - 7, bar.top - 9), (marker_x + 7, bar.top - 9), (marker_x, bar.top + 3)])
        pygame.draw.line(screen, theme.PANEL_HEADER, (marker_x, bar.top), (marker_x, bar.bottom), 2)

        current = politics.current_range()
        y = bar.bottom + line_h + 12
        drift = f"drifting toward the {(right if politics.last_target > politics.balance else left).short}"
        self._text(f"Balance {politics.balance:+.0f}  ({drift}; thin line = where it is heading)",
                   (rect.left, rect.top), theme.PANEL_TEXT_DIM, width=rect.width)
        if current is not None:
            self._text(f"{current.name}: {current.text}  Tension {current.tension:+g}/month.",
                       (rect.left, y), theme.PANEL_TEXT, width=rect.width)

    def _draw_state(self, area, manager, politics):
        sim = self.game.simulation
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        y = area.top
        ruling = manager.party(politics.ruling_party)
        head = sim.people_manager.get_person(politics.head_of_state)
        self._text("Government", (area.left, y), theme.PANEL_TEXT_DIM, width=120)
        self._text(f"{ruling.name}", (area.left + 120, y), ruling.color, width=area.width - 120)
        y += line_h
        self._text("President", (area.left, y), theme.PANEL_TEXT_DIM, width=120)
        self._text(self._person_name(head), (area.left + 120, y), theme.PANEL_TEXT, width=area.width - 120)
        y += line_h

        # Tension meter with the revolt threshold.
        self._text("Tension", (area.left, y), theme.PANEL_TEXT_DIM, width=120)
        meter = pygame.Rect(area.left + 120, y + 2, area.width - 180, line_h - 6)
        pygame.draw.rect(self.graphics.screen, theme.PANEL_EDGE_DARK, meter)
        filled = meter.copy()
        filled.width = int(meter.width * politics.tension / 100)
        color = BAD if politics.tension >= politics.revolt_tension else WARN if politics.tension >= 50 else GOOD
        pygame.draw.rect(self.graphics.screen, color, filled)
        mark = meter.left + int(meter.width * politics.revolt_tension / 100)
        pygame.draw.line(self.graphics.screen, theme.PANEL_HEADER, (mark, meter.top - 3), (mark, meter.bottom + 3), 2)
        self._text(f"{politics.tension:.0f}", (meter.right + 6, y), color, width=50)
        y += line_h
        if politics.civil_war is not None:
            war = politics.civil_war
            self._text(f"CIVIL WAR: {war.name} since {war.started[2]}/{war.started[1]}/{war.started[0]}",
                       (area.left, y), BAD, width=area.width)
        else:
            self._text(f"Past {politics.revolt_tension:.0f} the opposition may rise in arms.",
                       (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h + 4

        # The player's party, and a way to change it while there is peace.
        player = sim.people_manager.get_player()
        if player is not None:
            self._text("Your party", (area.left, y), theme.PANEL_TEXT_DIM, width=120)
            party = manager.party(player.party)
            self._text(party.short if party else "None", (area.left + 120, y), party.color if party else theme.PANEL_TEXT,
                       width=110)
            x = area.left + 230
            for party_id in politics.parties:
                if party_id == player.party:
                    continue
                label = f"Join the {manager.party_name(party_id)}"
                width = font.size(label)[0] + 20
                button = pygame.Rect(x, y - 2, width, line_h)
                self._button(button, label, lambda pid=party_id: self.switch_player_party(pid),
                             accent=SWITCH_ACCENT, enabled=politics.civil_war is None)
                x += width + 6
            y += line_h + 4
            label = f"Campaign ({CAMPAIGN_COST} influence)"
            button = pygame.Rect(area.left + 120, y - 2, font.size(label)[0] + 20, line_h)
            self._button(button, label, self.lobby, accent=SWITCH_ACCENT,
                         enabled=politics.civil_war is None and player.influence_points >= CAMPAIGN_COST)
            self._text(f"Have {int(player.influence_points)}; +{CAMPAIGN_SHIFT} for your party, "
                       f"{CAMPAIGN_TENSION_CHANCE:.0%} chance of +{CAMPAIGN_TENSION} tension",
                       (button.right + 8, y), theme.PANEL_TEXT_DIM, width=area.right - button.right - 8)

    def _draw_parties(self, area, manager, politics):
        sim = self.game.simulation
        popular = manager.popular_support(politics.tag)
        elite = manager.elite_support(politics.tag)
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [font_w * 16, font_w * 7, font_w * 8, font_w * 7]
        widths.append(area.width - sum(widths) - 14)
        members = {}
        for person in sim.people_manager.people_list[1:]:
            if person is not None and person.alive and person.nation == politics.tag and person.faction:
                members[person.faction] = members.get(person.faction, 0) + 1
        rows = []
        for party_id in politics.parties:
            party = manager.party(party_id)
            leader = sim.people_manager.get_person(party.leader_id)
            rows.append(([party.short, f"{politics.power_share(party_id):.0f}%", f"{popular.get(party_id, 0):.0f}%",
                          f"{elite.get(party_id, 0):.0f}%", self._person_name(leader)],
                         [party.color, theme.PANEL_HEADER, theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT], None))
            for faction in manager.party_factions(party_id):
                faction_leader = sim.people_manager.get_person(faction.leader_id)
                rows.append((["  " + faction.name, f"{manager.faction_share(faction.id) * 100:.0f}%", None,
                              None, self._person_name(faction_leader)],
                             [faction.color, theme.PANEL_TEXT_DIM, None, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM], None))
        self._list(area, "parties", ["Party / faction", "Power", "Popular", "Elites", "Leader"], widths, rows,
                   ["left", "right", "right", "right", "left"])

    def _draw_provinces(self, area, manager, politics):
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 30 - 14, font_w * 11]
        widths += [font_w * 9] * len(politics.parties)
        provinces = [p for p in self.game.map.provinceObjects if p.owner == politics.tag and not p.iswater]
        provinces.sort(key=lambda p: -p.party_support.get(politics.right_party, 0))
        rows = []
        for province in provinces:
            control = manager.party(getattr(province, "political_control", 0))
            held_by = province.controller if province.controller != province.owner else ""
            name = f"{province.name} ({held_by})" if held_by else str(province.name)
            cells = [name, control.short if control else "-"]
            colors = [BAD if held_by else theme.PANEL_TEXT, control.color if control else theme.PANEL_TEXT_DIM]
            for party_id in politics.parties:
                cells.append(f"{province.party_support.get(party_id, 0):.0f}%")
                colors.append(manager.party(party_id).color)
            rows.append((cells, colors, None))
        headers = ["Province", "Held by"] + [manager.party_name(pid) for pid in politics.parties]
        self._list(area, "politics_provinces", headers, widths[:len(headers)], rows,
                   ["left", "left"] + ["right"] * len(politics.parties))

    def _draw_people(self, area, manager, politics):
        sim = self.game.simulation
        player = sim.people_manager.get_player()
        people = [p for p in sim.people_manager.people_list[1:]
                  if p is not None and p.alive and p.nation == politics.tag and p.age >= 18 and p.id != sim.people_manager.player_id
                  and p.type in (1, 3, 4, 5)]
        people.sort(key=lambda p: -manager.sort_value(player, p, p.influence, "influence"))
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 45 - 14, font_w * 10, font_w * 10, font_w * 13, font_w * 6, font_w * 6]
        rows = []
        dim = theme.PANEL_TEXT_DIM
        for person in people[:80]:
            party, party_label = manager.view_party(player, person)
            opinion_text = manager.view_opinion(player, person)
            opinion = manager.opinion(person, player) if opinion_text != "?" else 0
            loyal_known = manager.reveals(player, person, "loyalty")
            loyalty_color = (GOOD if person.loyalty >= 60 else WARN if person.loyalty >= 35 else BAD) if loyal_known else dim
            temper = PERSONALITY_NAMES.get(person.Personality, "?") if manager.reveals(player, person, "personality") else "?"
            rows.append(([self._person_name(person), party_label, PERSON_TYPES.get(person.type, "?"),
                          temper, manager.view(player, person, person.loyalty, "loyalty"), opinion_text],
                         [theme.PANEL_TEXT, party.color if party else dim, dim,
                          dim, loyalty_color, GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT],
                         None))
        self._list(area, "people", ["Name", "Party", "Role", "Temper", "Loyal", "You"], widths, rows,
                   ["left", "left", "left", "left", "right", "right"])

    def _draw_log(self, area, manager):
        line_h = self.graphics.ui_font.get_linesize() + 2
        entries = list(reversed(manager.log))
        y = area.top
        if not entries:
            self._text("Nothing yet.", (area.left, y), theme.PANEL_TEXT_DIM)
        for date, _tag, message in entries:
            if y + line_h > area.bottom:
                break
            self._text(f"{date}  {message}", (area.left, y), theme.PANEL_TEXT, width=area.width)
            y += line_h

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """"Politics" button beside the "Industry" one."""
        previous = getattr(self.graphics, "industry_window", None)
        anchor = previous.open_button_rect if previous is not None else self.graphics.logistics_window.open_button_rect
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("Politics (P)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Politics (P)", font,
                          accent=(126, 104, 52) if self.open else (70, 84, 104))

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        manager = self.politics()
        politics = self.nation_politics()
        if manager is None or politics is None:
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

        nation = self.game.nation_manager.get_nation(politics.tag)
        title = self.title_font.render(f"Politics - {nation.name if nation else politics.tag}", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        line_h = self.graphics.ui_font.get_linesize()
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        balance_rect = pygame.Rect(inner.left, inner.top, inner.width, line_h * 4 + 56)
        self._draw_balance(self._box(balance_rect, "Balance of power"), manager, politics)

        rest_top = balance_rect.bottom + pad
        col_w = (inner.width - 2 * pad) // 3
        rest_h = inner.bottom - rest_top
        state_rect = pygame.Rect(inner.left, rest_top, col_w, line_h * 8 + 52)
        rows = len(politics.parties) + sum(len(manager.party_factions(p)) for p in politics.parties)
        parties_rect = pygame.Rect(inner.left, state_rect.bottom + pad, col_w, (line_h + 8) * (rows + 1) + 46)
        log_rect = pygame.Rect(inner.left, parties_rect.bottom + pad, col_w, inner.bottom - parties_rect.bottom - pad)
        provinces_rect = pygame.Rect(state_rect.right + pad, rest_top, col_w, rest_h)
        people_rect = pygame.Rect(provinces_rect.right + pad, rest_top, inner.right - provinces_rect.right - pad, rest_h)

        self._draw_state(self._box(state_rect, "State of the nation"), manager, politics)
        self._draw_parties(self._box(parties_rect, "Parties"), manager, politics)
        self._draw_log(self._box(log_rect, "Recent politics"), manager)
        self._draw_provinces(self._box(provinces_rect, "Provinces - loyalties"), manager, politics)
        self._draw_people(self._box(people_rect, "Notable people"), manager, politics)
