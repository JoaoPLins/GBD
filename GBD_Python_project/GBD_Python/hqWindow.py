"""HQ window (H). Two tabs:

* Order of Battle: the chain of command as a tree, who leads each unit and its officers,
  and controls to move a unit under another and to change its commander or officers.
  "Move under..." waits for a click on the new parent in the tree.
* Officers: every officer of the army by rank (and the cadets at the academy), a pie of
  officers against soldiers, and a card to act on the one clicked.
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, WARN, BAD
from politics import CHARACTER_ACTIONS, PERSONALITY_NAMES
from simulation import COMMAND_CHANGE_AP, OFFICER_MEN
from unitCreationWindow import UNIT_TYPES
from ranks import RANKS, rank_name, rank_short

UNIT_TYPE_NAMES = dict(UNIT_TYPES)
UNIT_TYPE_NAMES.update({5: "Headquarters"})
SELECTED_ROW = (126, 104, 52)
TARGET_ROW = (96, 150, 96)
ACTION_ACCENT = (74, 98, 70)
MOVE_ACCENT = (70, 84, 104)
TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
TABS = (("oob", "Order of Battle"), ("officers", "Officers"))
SOLDIER_COLOR = (51, 140, 237)     # validated categorical pair (same as the faction pie)
OFFICER_COLOR = (231, 102, 36)


class HQWindow(LogisticsWindow):
    """Reuses the logistics window's panel, list and button drawing."""

    def __init__(self, graphics):
        super().__init__(graphics)
        self.selected_id = None
        self.picking_parent = False      # "Move under...": the next tree click picks the parent
        self.choosing_commander = False
        self.message = None              # (ok, text) of the last change
        self.tab = "oob"
        self.adding_officer = False      # the unit's officer list shows the staff to post instead
        self.officer_id = None           # officer picked in the Officers tab
        self.officer_message = None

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
        self.adding_officer = False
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
        self.adding_officer = False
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
        self._text(f"Leadership {unit.leadership}   Officers {len(unit.officers)}"
                   + (f" / {sim.officer_cap(unit)}" if sim.officer_cap(unit) is not None else " (staff)"),
                   (area.left, y), theme.PANEL_TEXT, width=area.width)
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
            name_rect = pygame.Rect(area.left, y, font.size(self._name(leader))[0], line_h)
            self._buttons.append((name_rect, lambda: self.select_officer(leader.id)))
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

        bottom = pygame.Rect(area.left, y, area.width, area.bottom - y)
        if self.choosing_commander:
            self._draw_candidates(bottom, unit)
        else:
            self._draw_unit_officers(bottom, unit)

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

    # --- Officers tab -------------------------------------------------------

    def officer_rows(self):
        """(rank index or None for the academy, [people]) for the player's army, senior first."""
        sim = self.simulation()
        tags, _ = sim._nation_people_tags(self.graphics.player_nation_tag)
        player = self.player()
        party = None
        nation = self.game.nation_manager.get_nation(self.graphics.player_nation_tag)
        if nation is not None and nation.extra.get("party_id"):
            party = nation.extra["party_id"]
        groups = {}
        for person in sim.people_manager.people_list[1:]:
            if person is None or not person.alive or person.type != 1 or person.nation not in tags:
                continue
            if party and person.party != party:
                continue
            groups.setdefault(person.rank, []).append(person)
        order = [r for r in range(len(RANKS) - 1, -1, -1) if r in groups] + ([None] if None in groups else [])
        return [(rank, sorted(groups[rank], key=lambda p: (p.Personality != 0, -p.skill_army))) for rank in order]

    def posting(self, person):
        sim = self.simulation()
        if person.rank is None:
            return "Academy"
        unit = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
        if unit is None:
            return "No posting"
        if getattr(unit, "leader_id", 0) == person.id:
            return f"Commands {unit.name}"
        main = sim.main_hq_for(unit.nation)
        if main is not None and main.id == unit.id:
            return "Main HQ staff"
        return f"Officer, {unit.name}"

    def select_officer(self, person_id) -> None:
        self.officer_id = person_id
        self.tab = "officers"
        self.officer_message = None

    def show_in_people(self, person_id) -> None:
        people = self.graphics.people_window
        people.set_filter("all")
        people.select(person_id)
        if not people.open:
            people.toggle()

    def go_to_unit(self, unit_id) -> None:
        self.tab = "oob"
        self.click_unit(unit_id)

    def officer_action(self, action, person) -> None:
        sim = self.simulation()
        with sim.state_lock:
            result = sim.politics.do_action(action, self.player(), person)
        self.officer_message = (result.success, result.message)

    def promote_officer(self, person_id) -> None:
        self.officer_message = self.simulation().promote(person_id, by=self.player())

    def _draw_officer_list(self, area, groups):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 52 - 14, font_w * 22, font_w * 14, font_w * 6, font_w * 6, font_w * 6]
        rows = []
        for rank, people in groups:
            label = (rank_name(rank) + "s") if rank is not None else "Military academy (under 18)"
            rows.append(([f"{label}  ({len(people)})", "", "", "", "", ""],
                         [theme.PANEL_HEADER] * 6, None))
            for person in people:
                faction = politics.faction(person.faction)
                selected = person.id == self.officer_id
                opinion = politics.opinion(person, player) if person.Personality != 0 else 0

                def hook(row_rect, cols, person=person, selected=selected):
                    if selected:
                        pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                    self._buttons.append((row_rect, lambda: self.select_officer(person.id)))

                rows.append(([f"   {person.name} {person.familyName}", self.posting(person),
                              faction.name if faction else "-", str(person.age), str(person.skill_army),
                              f"{opinion:+d}" if person.Personality != 0 else "you"],
                             [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM,
                              faction.color if faction else theme.PANEL_TEXT_DIM, theme.PANEL_TEXT, theme.PANEL_TEXT,
                              GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        self._list(area, "officers", ["Officer", "Posting", "Faction", "Age", "Army", "You"], widths, rows,
                   ["left", "left", "left", "right", "right", "right"])

    def _draw_officer_summary(self, area, groups):
        """Pie of officers against soldiers, and how many hold each rank."""
        sim = self.simulation()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        officers = sum(len(people) for rank, people in groups if rank is not None)
        cadets = sum(len(people) for rank, people in groups if rank is None)
        soldiers = sum(int(u.soldiers) for u in sim._all_units() if u.nation == self.graphics.player_nation_tag)
        radius = max(24, min(area.height // 2 - 8, area.width // 6))
        center = (area.left + radius + 6, area.top + radius + 4)
        self._draw_pie(center, radius, [(soldiers, SOLDIER_COLOR), (officers, OFFICER_COLOR)])
        x = center[0] + radius + 20
        y = area.top
        for color, label, value in ((SOLDIER_COLOR, "Soldiers", soldiers), (OFFICER_COLOR, "Officers", officers)):
            pygame.draw.rect(self.graphics.screen, color, (x, y + 4, 10, 10))
            self._text(f"{label}  {value:,}", (x + 16, y), theme.PANEL_TEXT)
            y += line_h
        ratio = f"1 officer to {soldiers // officers:,} men" if officers else "No officers"
        self._text(f"{ratio}.  Cadets at the academy: {cadets}", (x, y), theme.PANEL_TEXT_DIM, width=area.right - x)
        y += line_h + 4
        counts = "   ".join(f"{rank_short(rank)} {len(people)}" for rank, people in groups if rank is not None)
        self._text(counts, (x, y), theme.PANEL_TEXT, width=area.right - x)

    def _draw_officer_card(self, area, person):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        if person is None:
            self._text("Click an officer in the list.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        screen = self.graphics.screen
        title = self.title_font.render(self._name(person), True, theme.PANEL_HEADER)
        screen.blit(title, (area.left, area.top))
        y = area.top + title.get_height() + 4
        faction = politics.faction(person.faction)
        party = politics.party(person.party)
        self._text(f"{party.short if party else 'No party'} - {faction.name if faction else '-'}, "
                   f"{PERSONALITY_NAMES.get(person.Personality, '?').lower()}, age {person.age}",
                   (area.left, y), faction.color if faction else theme.PANEL_TEXT, width=area.width)
        y += line_h
        self._text(self.posting(person), (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        known = politics.knows(player, person) or person.Personality == 0
        self._text(f"Army skill {person.skill_army}   Work ethic {person.workethic if known else '?'}   "
                   f"Loyalty {person.loyalty if known else '?'}", (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        if person.Personality != 0:
            self._text(f"Opinion of you {politics.opinion(person, player):+d}", (area.left, y), theme.PANEL_TEXT,
                       width=area.width)
            y += line_h
        y += 6

        bx = area.left
        buttons = []
        if person.Personality != 0:
            for action in ("talk", "approach", "convert", "recruit"):
                ok, _ = politics.action_available(action, player, person)
                buttons.append((CHARACTER_ACTIONS[action]["label"], lambda a=action: self.officer_action(a, person),
                                ACTION_ACCENT, ok))
            new_rank, cost, can, _ = sim.promotion(person, player)
            if new_rank is not None and new_rank < len(RANKS):
                buttons.append((f"Promote to {rank_short(new_rank)} ({cost} IP)",
                                lambda: self.promote_officer(person.id), ACTION_ACCENT, can))
        unit = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
        if unit is not None:
            buttons.append(("Go to unit", lambda: self.go_to_unit(unit.id), MOVE_ACCENT, True))
        buttons.append(("Show in People", lambda: self.show_in_people(person.id), MOVE_ACCENT, True))
        for label, action, accent, enabled in buttons:
            w = font.size(label)[0] + 20
            if bx + w > area.right:
                bx = area.left
                y += line_h + 6
            self._button(pygame.Rect(bx, y, w, line_h + 2), label, action, accent=accent, enabled=enabled)
            bx += w + 6
        y += line_h + 10
        if self.officer_message is not None:
            self._text(self.officer_message[1], (area.left, y), GOOD if self.officer_message[0] else BAD,
                       width=area.width)

    def _draw_officers_tab(self, inner):
        pad = 12
        groups = self.officer_rows()
        everyone = [p for _, people in groups for p in people]
        if self.officer_id not in {p.id for p in everyone}:
            self.officer_id = everyone[0].id if everyone else None
        list_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.56), inner.height)
        right = pygame.Rect(list_rect.right + pad, inner.top, inner.right - list_rect.right - pad, inner.height)
        summary_rect = pygame.Rect(right.left, right.top, right.width, min(190, right.height // 3))
        card_rect = pygame.Rect(right.left, summary_rect.bottom + pad, right.width, right.bottom - summary_rect.bottom - pad)
        ranked = sum(len(p) for r, p in groups if r is not None)
        self._draw_officer_list(self._box(list_rect, f"Officers by rank - {ranked} officers"), groups)
        self._draw_officer_summary(self._box(summary_rect, "Officers and soldiers"), groups)
        self._draw_officer_card(self._box(card_rect, "Officer"), self._person(self.officer_id))

    # --- Unit officers (OOB tab) ----------------------------------------------

    def toggle_add_officer(self) -> None:
        self.adding_officer = not self.adding_officer
        self.choosing_commander = False
        self._scroll["unit_officers"] = 0

    def add_officer(self, person_id) -> None:
        self.message = self.simulation().add_officer(self.selected_id, person_id, by=self.player())

    def remove_officer(self, person_id) -> None:
        self.message = self.simulation().remove_officer(self.selected_id, person_id, by=self.player())

    def _draw_unit_officers(self, area, unit):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        font_w = font.size("0")[0]
        line_h = font.get_linesize()
        main = sim.main_hq_for(unit.nation)
        is_main = main is not None and main.id == unit.id
        cap = sim.officer_cap(unit)
        officers = sim.officers_of(unit)
        if self.adding_officer and not is_main:
            people = sorted((p for p in sim.officer_pool(unit.nation) if sim.can_be_officer(p, unit)[0]),
                            key=lambda p: -p.skill_army)
            header = f"Main HQ staff free to post to {unit.name}"
            button_label, button_action = "Add", self.add_officer
        else:
            people = officers
            header = (f"Staff officers: {len(officers)} (no cap)" if is_main
                      else f"Officers: {len(officers)} / {cap}  (1 per {OFFICER_MEN} men)")
            button_label, button_action = ("Remove", self.remove_officer) if not is_main else (None, None)
        self._text(f"{header}    Leadership {unit.leadership}", (area.left, area.top), theme.PANEL_HEADER,
                   width=area.width - 130)
        if not is_main:
            full = cap is not None and len(officers) >= cap
            toggle = pygame.Rect(area.right - 124, area.top - 2, 120, line_h + 4)
            self._button(toggle, "Back" if self.adding_officer else "Add officer", self.toggle_add_officer,
                         accent=MOVE_ACCENT, enabled=self.adding_officer or not full)
        widths = [font_w * 9, area.width - font_w * 9 - font_w * 33 - 14, font_w * 12, font_w * 14, font_w * 7]
        rows = []
        for person in people:
            faction = politics.faction(person.faction)

            def hook(row_rect, cols, person=person):
                x, w = cols[0]
                if button_label:
                    self._button(pygame.Rect(x, row_rect.top + 1, w - 6, row_rect.height - 2), button_label,
                                 lambda: button_action(person.id), accent=ACTION_ACCENT)
                name_x, name_w = cols[1]
                self._buttons.append((pygame.Rect(name_x, row_rect.top, name_w, row_rect.height),
                                      lambda: self.select_officer(person.id)))

            rows.append(([None, f"{person.name} {person.familyName}", rank_short(person.rank),
                          faction.name if faction else "-", str(person.skill_army)],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM,
                          faction.color if faction else theme.PANEL_TEXT_DIM, theme.PANEL_TEXT], hook))
        list_area = pygame.Rect(area.left, area.top + line_h + 8, area.width, area.height - line_h - 8)
        self._list(list_area, "unit_officers", ["", "Officer (click for details)", "Rank", "Faction", "Army"],
                   widths, rows, ["left", "left", "left", "left", "right"])

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """"HQ" button beside the "People" one."""
        previous = getattr(self.graphics, "people_window", None)
        anchor = previous.open_button_rect if previous is not None else None
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("HQ (H)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "HQ (H)", font,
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

        title = self.title_font.render("Headquarters", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        font = self.graphics.ui_font
        x = rect.left + 30 + title.get_width()
        for key, label in TABS:
            w = font.size(label)[0] + 24
            self._button(pygame.Rect(x, rect.top + 10, w, title.get_height()), label,
                         lambda k=key: self.set_tab(k), accent=TAB_ON if self.tab == key else TAB_ACCENT)
            x += w + 6
        hint = (f"Action points {int(player.action_points)}, influence {int(player.influence_points)}.  "
                + ("Pick a unit, then change who leads it, its officers or whom it answers to." if self.tab == "oob"
                   else "Click an officer to act on them."))
        self._text(hint, (x + 10, rect.top + 14), theme.PANEL_TEXT_DIM, width=rect.right - 90 - x)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        if self.tab == "officers":
            self._draw_officers_tab(inner)
            return
        rows = sim.oob_tree(tag)
        ids = {u.id for u, _ in rows}
        if self.selected_id not in ids:
            self.selected_id = rows[0][0].id if rows else None
        selected = sim._find_unit_by_id(self.selected_id) if self.selected_id else None

        tree_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.56), inner.height)
        unit_rect = pygame.Rect(tree_rect.right + pad, inner.top, inner.right - tree_rect.right - pad, inner.height)
        total = sum(int(u.soldiers) for u, _ in rows)
        self._draw_tree(self._box(tree_rect, f"Order of battle - {len(rows)} units, {total:,} men"), rows)
        self._draw_unit(self._box(unit_rect, "Unit"), selected)

    def set_tab(self, key) -> None:
        self.tab = key
        self.picking_parent = False
