"""Order of battle window: the chain of command as a tree, who leads each unit,
and controls to move a unit under another and to change its commander.

Kept simple on purpose (it will be reworked later): pick a unit on the left,
act on it on the right. "Move under..." then waits for a click on the new
parent in the tree.
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, WARN, BAD
from politics import PERSONALITY_NAMES
from simulation import COMMAND_CHANGE_AP
from unitCreationWindow import UNIT_TYPES
from ranks import RANKS, rank_name, rank_short

UNIT_TYPE_NAMES = dict(UNIT_TYPES)
UNIT_TYPE_NAMES.update({5: "Headquarters"})
SELECTED_ROW = (126, 104, 52)
TARGET_ROW = (96, 150, 96)
ACTION_ACCENT = (74, 98, 70)
MOVE_ACCENT = (70, 84, 104)


class OOBWindow(LogisticsWindow):
    """Reuses the logistics window's panel, list and button drawing."""

    def __init__(self, graphics):
        super().__init__(graphics)
        self.selected_id = None
        self.picking_parent = False      # "Move under...": the next tree click picks the parent
        self.choosing_commander = False
        self.message = None              # (ok, text) of the last change

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def player(self):
        sim = self.simulation()
        return sim.people_manager.get_person(1) if sim is not None else None

    def close(self) -> None:
        super().close()
        self.picking_parent = False
        self.choosing_commander = False

    def _person(self, person_id):
        sim = self.simulation()
        return sim.people_manager.get_person(person_id) if sim is not None and person_id else None

    def _name(self, person):
        if person is None:
            return "-"
        title = f"{person.title} " if getattr(person, "title", "") else ""
        return f"{title}{person.name} {person.familyName}".strip()

    def _province_name(self, province_id) -> str:
        province = self.game.map.get_province_by_id(province_id)
        return str(province.get("name")) if province and province.get("name") else f"Prov {province_id}"

    # --- Actions ------------------------------------------------------------

    def click_unit(self, unit_id) -> None:
        sim = self.simulation()
        if self.picking_parent and self.selected_id is not None:
            ok, text = sim.attach_unit(self.selected_id, unit_id)
            self.message = (ok, text)
            self.picking_parent = False
            return
        self.selected_id = unit_id
        self.choosing_commander = False
        self.message = None

    def start_move(self) -> None:
        self.picking_parent = not self.picking_parent
        self.choosing_commander = False
        self.message = None

    def detach(self) -> None:
        self.message = self.simulation().attach_unit(self.selected_id, None)

    def appoint(self, person_id) -> None:
        self.message = self.simulation().appoint_commander(self.selected_id, person_id, by=self.player())
        if self.message[0]:
            self.choosing_commander = False

    def promote(self, person_id) -> None:
        self.message = self.simulation().promote(person_id, by=self.player())

    def relieve(self) -> None:
        self.message = self.simulation().relieve_commander(self.selected_id, by=self.player())

    def toggle_commander_list(self) -> None:
        self.choosing_commander = not self.choosing_commander
        self.picking_parent = False
        self._scroll["candidates"] = 0

    # --- Sections -----------------------------------------------------------

    def _draw_tree(self, area, rows):
        sim = self.simulation()
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 57 - 14, font_w * 12, font_w * 7, font_w * 11, font_w * 17, font_w * 10]
        table = []
        for unit, depth in rows:
            leader = self._person(getattr(unit, "leader_id", 0))
            selected = unit.id == self.selected_id
            indent = "    " * depth + ("- " if depth else "")

            def hook(row_rect, cols, unit=unit, selected=selected):
                if selected:
                    pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                elif self.picking_parent and row_rect.collidepoint(pygame.mouse.get_pos()):
                    pygame.draw.rect(self.graphics.screen, TARGET_ROW, row_rect, 1)
                self._buttons.append((row_rect, lambda: self.click_unit(unit.id)))

            leader_text = self._name(leader) if leader is not None else "no commander"
            needed = sim.required_rank(unit)
            under = (leader is not None and leader.Personality != 0 and (leader.rank or 0) < needed)
            faction = sim.politics.faction(leader.faction) if leader is not None else None
            table.append(([indent + str(unit.name), UNIT_TYPE_NAMES.get(unit.type, f"Type {unit.type}"),
                           f"{int(unit.soldiers):,}", rank_short(needed), leader_text,
                           self._province_name(unit.location)],
                          [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT,
                           WARN if under else theme.PANEL_TEXT_DIM,
                           (faction.color if faction else theme.PANEL_TEXT) if leader is not None else WARN,
                           theme.PANEL_TEXT_DIM], hook))
        self._list(area, "oob_tree", ["Unit", "Type", "Men", "Needs", "Commander", "Location"], widths, table,
                   ["left", "left", "right", "left", "left", "left"])

    def _draw_unit(self, area, unit):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        if unit is None:
            self._text("Pick a unit in the tree.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        screen = self.graphics.screen
        title = self.title_font.render(str(unit.name), True, theme.PANEL_HEADER)
        screen.blit(title, (area.left, area.top))
        y = area.top + title.get_height() + 4
        parent = sim.oob_parent(unit.id)
        self._text(f"{UNIT_TYPE_NAMES.get(unit.type, 'Unit')}, {int(unit.soldiers):,} men, at "
                   f"{self._province_name(unit.location)}", (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h
        needed = sim.required_rank(unit)
        self._text(f"Command: {sim.command_men(unit):,} men in all, needs a {rank_name(needed)}", (area.left, y),
                   theme.PANEL_TEXT, width=area.width)
        y += line_h
        self._text(f"Answers to: {parent.name if parent is not None else 'nobody'}", (area.left, y),
                   theme.PANEL_TEXT, width=area.width)
        y += line_h
        children = sim.oob_children(unit)
        if children:
            self._text(f"Commands: {len(children)} unit{'s' if len(children) > 1 else ''}", (area.left, y),
                       theme.PANEL_TEXT, width=area.width)
            y += line_h
        y += 6

        # Commander card.
        leader = self._person(getattr(unit, "leader_id", 0))
        theme.draw_header_bar(screen, pygame.Rect(area.left, y, area.width, line_h + 2), "Commander", font)
        y += line_h + 8
        if leader is None:
            self._text("No commander: the unit is led by whoever is senior. Appoint someone.", (area.left, y),
                       WARN, width=area.width)
            y += line_h
        else:
            faction = politics.faction(leader.faction)
            known = politics.knows(player, leader) if player is not None else True
            self._text(self._name(leader), (area.left, y), theme.PANEL_HEADER, width=area.width)
            y += line_h
            party = politics.party(leader.party)
            self._text(f"{party.short if party else 'No party'} - {faction.name if faction else '-'}, "
                       f"{PERSONALITY_NAMES.get(leader.Personality, '?').lower()}, age {leader.age}",
                       (area.left, y), faction.color if faction else theme.PANEL_TEXT, width=area.width)
            y += line_h
            if leader.Personality != 0:
                opinion = politics.opinion(leader, player) if player is not None else 0
                loyalty = str(leader.loyalty) if known else "?"
                if (leader.rank or 0) < needed:
                    self._text(f"Under-ranked: a {rank_name(leader.rank)} leading a {rank_name(needed)}'s command.",
                               (area.left, y), WARN, width=area.width)
                    y += line_h
                self._text(f"Army skill {leader.skill_army}   Loyalty {loyalty}   Opinion of you {opinion:+d}",
                           (area.left, y), theme.PANEL_TEXT, width=area.width)
                y += line_h
                new_rank, cost, can, why = sim.promotion(leader, player)
                if new_rank is not None and new_rank < len(RANKS):
                    label = f"Promote to {rank_name(new_rank)} ({cost} IP)"
                    button = pygame.Rect(area.left, y + 2, font.size(label)[0] + 20, line_h + 2)
                    self._button(button, label, lambda: self.promote(leader.id), accent=ACTION_ACCENT, enabled=can)
                    if not can:
                        self._text(why, (button.right + 8, y + 4), theme.PANEL_TEXT_DIM,
                                   width=area.right - button.right - 8)
                    y += line_h + 6
        y += 6

        # Buttons.
        is_you = leader is not None and leader.Personality == 0
        bx = area.left
        dismiss_ip = sim.dismissal_cost(unit) if leader is not None and not is_you else 0
        cost = f" ({COMMAND_CHANGE_AP} AP" + (f", {dismiss_ip} IP)" if dismiss_ip else ")")
        affordable = player is None or player.influence_points >= dismiss_ip
        for label, action, accent, enabled in (
            ("Change commander" + cost, self.toggle_commander_list, ACTION_ACCENT, not is_you),
            ("Relieve" + cost, self.relieve, CANCEL_ACCENT, leader is not None and not is_you and affordable),
            ("Cancel move" if self.picking_parent else "Move under...", self.start_move, MOVE_ACCENT, True),
            ("Detach", self.detach, MOVE_ACCENT, parent is not None),
        ):
            w = font.size(label)[0] + 20
            if bx + w > area.right:
                bx = area.left
                y += line_h + 6
            self._button(pygame.Rect(bx, y, w, line_h + 2), label, action, accent=accent, enabled=enabled)
            bx += w + 6
        y += line_h + 10
        if self.picking_parent:
            self._text("Click the unit it should answer to in the tree.", (area.left, y), GOOD, width=area.width)
            y += line_h
        if self.message is not None:
            self._text(self.message[1], (area.left, y), GOOD if self.message[0] else BAD, width=area.width)
            y += line_h
        y += 4

        if self.choosing_commander:
            candidates_area = pygame.Rect(area.left, y, area.width, area.bottom - y)
            self._draw_candidates(candidates_area, unit)

    def _draw_candidates(self, area, unit):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font_w = self.graphics.ui_font.size("0")[0]
        line_h = self.graphics.ui_font.get_linesize()
        widths = [font_w * 11, area.width - font_w * 11 - font_w * 43 - 14, font_w * 12, font_w * 12, font_w * 6,
                  font_w * 6, font_w * 7]
        rows = []
        needed = sim.required_rank(unit)
        dismiss_ip = sim.dismissal_cost(unit) if getattr(unit, "leader_id", 0) else 0
        for person in sim.commander_candidates(unit)[:200]:
            ranked = (person.rank or 0) >= needed
            faction = politics.faction(person.faction)
            known = politics.knows(player, person)
            opinion = politics.opinion(person, player)

            def hook(row_rect, cols, person=person, ranked=ranked):
                x, w = cols[0]
                button = pygame.Rect(x, row_rect.top + 1, w - 6, row_rect.height - 2)
                if ranked:
                    self._button(button, "Appoint", lambda: self.appoint(person.id), accent=ACTION_ACCENT,
                                 enabled=player.action_points >= COMMAND_CHANGE_AP
                                 and player.influence_points >= dismiss_ip)
                else:
                    _, cost, can, _ = sim.promotion(person, player)
                    self._button(button, f"Promote {cost}", lambda: self.promote(person.id), accent=MOVE_ACCENT,
                                 enabled=can)

            officer = " (officer here)" if person.Unit == unit.id else ""
            rows.append(([None, f"{person.name} {person.familyName}{officer}", rank_short(person.rank),
                          faction.name if faction else "-",
                          str(person.skill_army), str(person.loyalty) if known else "?", f"{opinion:+d}"],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT if ranked else WARN,
                          faction.color if faction else theme.PANEL_TEXT_DIM, theme.PANEL_TEXT,
                          theme.PANEL_TEXT, GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        note = f"Needs a {rank_name(needed)}: promote lower ranks first."
        if dismiss_ip:
            note += f"  Replacing costs {dismiss_ip} IP."
        self._text(note, (area.left, area.top), theme.PANEL_HEADER, width=area.width)
        list_area = pygame.Rect(area.left, area.top + line_h + 4, area.width, area.height - line_h - 4)
        self._list(list_area, "candidates", ["", "Officer", "Rank", "Faction", "Army", "Loyal", "You"], widths, rows,
                   ["left", "left", "left", "left", "right", "right", "right"])

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """"OOB" button beside the "People" one."""
        previous = getattr(self.graphics, "people_window", None)
        anchor = previous.open_button_rect if previous is not None else None
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("OOB (O)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "OOB (O)", font,
                          accent=(126, 104, 52) if self.open else (70, 84, 104))

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        sim = self.simulation()
        tag = self.graphics.player_nation_tag
        player = self.player()
        if sim is None or not tag or player is None:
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

        title = self.title_font.render("Order of Battle", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        hint = f"Action points: {int(player.action_points)}.  Pick a unit, then change who leads it or whom it answers to."
        self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                   width=rect.width - title.get_width() - 140)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        rows = sim.oob_tree(tag)
        ids = {u.id for u, _ in rows}
        if self.selected_id not in ids:
            self.selected_id = rows[0][0].id if rows else None
        selected = sim._find_unit_by_id(self.selected_id) if self.selected_id else None

        tree_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.56), inner.height)
        unit_rect = pygame.Rect(tree_rect.right + pad, inner.top, inner.right - tree_rect.right - pad, inner.height)
        total = sum(int(u.soldiers) for u, _ in rows)
        self._draw_tree(self._box(tree_rect, f"Chain of command - {len(rows)} units, {total:,} men"), rows)
        self._draw_unit(self._box(unit_rect, "Unit"), selected)
