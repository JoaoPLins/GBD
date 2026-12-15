"""Politics window: the balance of power between the executive and parliament, tension, the
legislature's two houses (seats by party), the cabinet (who holds each ministry, and asking the
president for one), the parties' strength, province loyalties and the nation's notable people.
"""

import math

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, WARN, BAD
from politics import CAMPAIGN_COST, CAMPAIGN_SHIFT, CAMPAIGN_TENSION, CAMPAIGN_TENSION_CHANCE, PERSONALITY_NAMES

PERSON_TYPES = {0: "Spy", 1: "Army", 2: "Engineer", 3: "Politician", 4: "Agitator", 5: "Notable"}
SWITCH_ACCENT = (92, 76, 120)
EXECUTIVE_COLOR = (176, 92, 60)
PARLIAMENT_COLOR = (88, 132, 176)
EMPTY_SEAT = (70, 70, 70)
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

    def campaign_in(self, province_id):
        sim = self.game.simulation
        with sim.state_lock:
            ok, text = self.politics().campaign_here(sim.people_manager.get_player(), province_id)
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(text, not ok)

    def ask_ministry(self, key):
        sim = self.game.simulation
        with sim.state_lock:
            ok, text = self.politics().ask_ministry(sim.people_manager.get_player(), key)
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(text, not ok)

    # --- Sections -----------------------------------------------------------

    def _draw_balance(self, rect, manager, politics):
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        legislature = bool(politics.houses)
        if legislature:
            ends = (("Executive", EXECUTIVE_COLOR), ("Parliament", PARLIAMENT_COLOR))
        else:
            left, right = manager.party(politics.left_party), manager.party(politics.right_party)
            ends = ((left.short, left.color), (right.short, right.color))
        (left_name, left_color), (right_name, right_color) = ends

        bar = pygame.Rect(rect.left + 150, rect.top + line_h + 10, rect.width - 300, 22)
        self._text(left_name, (rect.left, bar.top + 2), left_color, width=140, align="right")
        self._text(right_name, (bar.right + 10, bar.top + 2), right_color, width=140)

        def x_of(value):
            return bar.left + int((value + 100) / 200 * bar.width)

        for balance_range in politics.ranges:
            segment = pygame.Rect(x_of(balance_range.min), bar.top, max(1, x_of(balance_range.max) - x_of(balance_range.min)), bar.height)
            middle = (balance_range.min + balance_range.max) / 2
            color = left_color if middle < 0 else right_color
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
        toward = right_name if politics.last_target > politics.balance else left_name
        drift = f"drifting toward {toward.lower() if legislature else 'the ' + toward}"
        why = ("; it follows the ruling party's hold on the chambers, war and the president's influence"
               if legislature else "")
        self._text(f"Balance {politics.balance:+.0f}  ({drift}; thin line = where it is heading{why})",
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
        junta = getattr(politics, "junta", None)
        self._text("Junta" if junta else "President", (area.left, y), theme.PANEL_TEXT_DIM, width=120)
        presidency = getattr(politics, "presidency", None) or {}
        general = getattr(politics, "general_election", None)
        if junta:
            note = f" ({len(junta.get('members', []))} officers, no elections)"
        elif general:
            note = f" (interim; elections {general[1]}/{general[0]})"
        elif len(presidency.get("next") or []) == 2:
            note = f" (until {presidency['next'][1]}/{presidency['next'][0]})"
        else:
            note = ""
        self._text(self._person_name(head) + note, (area.left + 120, y), theme.PANEL_TEXT, width=area.width - 120)
        y += line_h
        college_text = manager.college_text(politics.tag) if hasattr(manager, "college_text") else ""
        if college_text and not junta:
            self._text(college_text, (area.left + 120, y), theme.PANEL_TEXT_DIM, width=area.width - 120)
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
                if x + width > area.right and x > area.left + 230:
                    x = area.left + 230
                    y += line_h + 2
                button = pygame.Rect(x, y - 2, width, line_h)
                self._button(button, label, lambda pid=party_id: self.switch_player_party(pid),
                             accent=SWITCH_ACCENT, enabled=politics.civil_war is None)
                x += width + 6
            y += line_h + 4
            label = f"Campaign ({CAMPAIGN_COST} influence)"
            button = pygame.Rect(area.left + 120, y - 2, font.size(label)[0] + 20, line_h)
            self._button(button, label, self.lobby, accent=SWITCH_ACCENT,
                         enabled=politics.civil_war is None and player.influence_points >= CAMPAIGN_COST)
            gain = (f"+{CAMPAIGN_SHIFT}% votes for your party at the next election" if politics.houses
                    else f"+{CAMPAIGN_SHIFT} for your party")
            self._text(f"Have {int(player.influence_points)}; {gain}, "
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
            if person is not None and person.alive and manager.country_of(person.nation) == politics.tag and person.faction:
                members[person.faction] = members.get(person.faction, 0) + 1
        rows = []
        for party_id in politics.parties:
            party = manager.party(party_id)
            leader = sim.people_manager.get_person(party.leader_id)
            rows.append(([party.short, f"{manager.power_of(politics.tag, party_id):.0f}%", f"{popular.get(party_id, 0):.0f}%",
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
        provinces = [p for p in self.game.map.provinceObjects
                     if manager.country_of(p.owner) == politics.tag and not p.iswater]
        provinces.sort(key=lambda p: -p.party_support.get(politics.right_party, 0))
        season = hasattr(manager, "campaign_season") and manager.campaign_season(politics.tag)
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
            if season:
                key = manager.district_of(politics.tag, province.province_id)
                names = [f"{person.familyName} ({manager.party(pid).short[:3]}.)"
                         for pid, person in manager.campaigners_in(politics.tag, key)]
                cells.append(", ".join(names) or "-")
                colors.append(theme.PANEL_TEXT_DIM)

                def hook(row_rect, cols, province_id=province.province_id):
                    self._buttons.append((row_rect, lambda: self.campaign_in(province_id)))
            else:
                hook = None
            rows.append((cells, colors, hook))
        headers = ["Province", "Held by"] + [manager.party_name(pid) for pid in politics.parties]
        aligns = ["left", "left"] + ["right"] * len(politics.parties)
        widths = widths[:len(headers)]
        if season:
            headers.append("Campaigners (click: you, 10 IP)")
            aligns.append("left")
            widths = [font_w * 12, font_w * 8] + [font_w * 6] * len(politics.parties)
            widths.append(max(font_w * 10, area.width - sum(widths) - 14))
        self._list(area, "politics_provinces", headers, widths, rows, aligns)

    def _draw_people(self, area, manager, politics):
        sim = self.game.simulation
        player = sim.people_manager.get_player()
        people = [p for p in sim.people_manager.people_list[1:]
                  if p is not None and p.alive and manager.country_of(p.nation) == politics.tag and p.age >= 18 and p.id != sim.people_manager.player_id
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

    def _draw_legislature(self, area, manager, politics):
        """Each house as a half circle of seats coloured by party, with its next election."""
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 2
        houses = [politics.houses[k] for k in sorted(politics.houses, key=lambda k: -politics.houses[k].get("total", 0))]
        if not houses:
            self._text("No legislature.", (area.left, area.top), theme.PANEL_TEXT_DIM)
            return
        width = (area.width - 10 * (len(houses) - 1)) // len(houses)
        for i, house in enumerate(houses):
            cell = pygame.Rect(area.left + i * (width + 10), area.top, width, area.height)
            self._text(house["name"], (cell.left, cell.top), theme.PANEL_HEADER, width=cell.width, align="center")
            legend_h = line_h * 3
            circle = pygame.Rect(cell.left, cell.top + line_h + 2, cell.width, cell.height - line_h - 2 - legend_h)
            self._draw_hemicycle(circle, house, manager, politics)
            y = circle.bottom + 2
            x = cell.left
            for pid in politics.parties:
                seats = house["seats"].get(pid, 0)
                party = manager.party(pid)
                label = f"{party.short} {seats}" + (" (abst.)" if getattr(party, "abstains", False) else "")
                w = font.size(label)[0] + 10
                if x + w > cell.right and x > cell.left:
                    x = cell.left
                    y += line_h
                self._text(label, (x, y), party.color, width=w)
                x += w
            nxt = house.get("next") or []
            if len(nxt) == 2:
                majority = house.get("total", 0) // 2 + 1
                self._text(f"Majority {majority}. Next election {nxt[1]}/{nxt[0]} ({house.get('term', 0)}-year term).",
                           (cell.left, y + line_h), theme.PANEL_TEXT_DIM, width=cell.width)

    def _draw_hemicycle(self, rect, house, manager, politics):
        """Seats on rows of a half circle, the parties in bar order from left to right."""
        total = int(house.get("total", 0) or 0)
        radius = min(rect.width / 2, rect.height) - 4
        if total <= 0 or radius < 10:
            return
        rows = max(1, int(round(math.sqrt(total / 4))))
        radii = [radius * (0.42 + 0.58 * (i / (rows - 1) if rows > 1 else 1)) for i in range(rows)]
        counts = [max(1, int(round(total * r / sum(radii)))) for r in radii]
        counts[-1] += total - sum(counts)
        seats = []
        for r, n in zip(radii, counts):
            for j in range(max(0, n)):
                angle = math.pi * (j + 0.5) / n if n > 1 else math.pi / 2
                seats.append((math.pi - angle, r))
        seats.sort(key=lambda a_r: (-a_r[0], a_r[1]))
        colors = []
        for pid in politics.parties:
            colors += [manager.party(pid).color] * int(house["seats"].get(pid, 0))
        dot = max(2, int(min(radius * 0.58 / rows * 0.42, math.pi * radii[-1] / max(1, counts[-1]) * 0.42)))
        cx, cy = rect.centerx, rect.top + radius + 2
        screen = self.graphics.screen
        for i, (angle, r) in enumerate(seats):
            x, y = cx + r * math.cos(angle), cy - r * math.sin(angle)
            color = colors[i] if i < len(colors) else EMPTY_SEAT
            pygame.draw.circle(screen, color, (int(x), int(y)), dot)
            pygame.draw.circle(screen, theme.PANEL_EDGE_DARK, (int(x), int(y)), dot, 1)

    def _draw_cabinet(self, area, manager, politics):
        """Each ministry, its minister and their faction; ours, or a button to ask for it."""
        sim = self.game.simulation
        player = sim.people_manager.get_player()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 6
        if not politics.ministries:
            self._text("No cabinet.", (area.left, area.top), theme.PANEL_TEXT_DIM)
            return
        col_name = int(area.width * 0.30)
        col_who = int(area.width * 0.36)
        y = area.top
        from government import ASK_AP, ASK_IP, MINISTRY_TEXT
        for spec in manager.ministry_specs(politics.tag):
            key = spec["key"]
            if y + line_h > area.bottom:
                break
            minister = manager.minister(politics.tag, key)
            short = spec["name"]
            for prefix in ("Ministerio de ", "Ministerio del ", "Ministry of the ", "Ministry of "):
                if short.startswith(prefix):
                    short = short[len(prefix):]
                    break
            self._text(short[:1].upper() + short[1:], (area.left, y), theme.PANEL_TEXT, width=col_name - 6)
            if minister is not None:
                faction = manager.factions.get(minister.faction)
                link = PersonLink(self._person_name(minister), minister.id, keep_color=True)
                self._text(link, (area.left + col_name, y), faction.color if faction else theme.PANEL_TEXT_DIM,
                           width=col_who - 6)
            else:
                self._text("vacant", (area.left + col_name, y), theme.PANEL_TEXT_DIM, width=col_who - 6)
            x = area.left + col_name + col_who
            note = MINISTRY_TEXT.get(key, "")
            if manager.player_holds(key, politics.tag) and player is not None and manager.country_of(player.nation) == politics.tag:
                self._text("Yours", (x, y), GOOD, width=area.right - x)
            elif player is not None:
                ok, why = manager.can_ask_ministry(player, key)
                label = f"Ask ({manager.ask_ministry_chance(player, key)}%)" if ok else "Ask"
                rect = pygame.Rect(x, y - 2, font.size(label)[0] + 16, line_h - 2)
                self._button(rect, label, lambda k=key: self.ask_ministry(k), accent=SWITCH_ACCENT, enabled=ok)
                if not ok:
                    note = f"{note}  Ask: {why}"
            y += line_h
            self._text(note, (area.left + 10, y - 6), theme.PANEL_TEXT_DIM, width=area.width - 10)
            y += line_h - 6
        if y + line_h <= area.bottom:
            self._text(f"Your faction controls a ministry while its minister is one of yours. Asking the president "
                       f"costs {ASK_AP} AP and {ASK_IP} IP; the chance grows with his opinion of you and your faction's size.",
                       (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)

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
        state_rect = pygame.Rect(inner.left, rest_top, col_w, line_h * 9 + 60)
        rows = len(politics.parties) + sum(len(manager.party_factions(p)) for p in politics.parties)
        parties_rect = pygame.Rect(inner.left, state_rect.bottom + pad, col_w, (line_h + 8) * (rows + 1) + 46)
        log_rect = pygame.Rect(inner.left, parties_rect.bottom + pad, col_w, inner.bottom - parties_rect.bottom - pad)
        middle = state_rect.right + pad
        if politics.houses or politics.ministries:
            legislature_rect = pygame.Rect(middle, rest_top, col_w, int(rest_h * 0.34))
            cabinet_rect = pygame.Rect(middle, legislature_rect.bottom + pad, col_w,
                                       (line_h * 2 + 6) * 5 + line_h * 3 + 40)
            provinces_rect = pygame.Rect(middle, cabinet_rect.bottom + pad, col_w, inner.bottom - cabinet_rect.bottom - pad)
            self._draw_legislature(self._box(legislature_rect, "Legislature"), manager, politics)
            self._draw_cabinet(self._box(cabinet_rect, "Cabinet"), manager, politics)
        else:
            provinces_rect = pygame.Rect(middle, rest_top, col_w, rest_h)
        people_rect = pygame.Rect(provinces_rect.right + pad, rest_top, inner.right - provinces_rect.right - pad, rest_h)

        self._draw_state(self._box(state_rect, "State of the nation"), manager, politics)
        self._draw_parties(self._box(parties_rect, "Parties"), manager, politics)
        self._draw_log(self._box(log_rect, "Recent politics"), manager)
        self._draw_provinces(self._box(provinces_rect, "Provinces - loyalties"), manager, politics)
        self._draw_people(self._box(people_rect, "Notable people"), manager, politics)
