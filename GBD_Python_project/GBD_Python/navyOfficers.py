"""The Navy window's Officers tab: our navy's officers by naval rank, who leads the navy and
whether that gives us its ships, and a card to act on the officer clicked (the character actions,
naval promotion, and appointing them captain of a ship in port or admiral of a naval HQ).

Mixed into shipDesigner.ShipDesignWindow. While the navy isn't ours (its chief is of another
faction) the list is the same, but appointments and promotions cost far more influence and
anger the navy faction (navyCommand.py).
"""
import pygame

import uiTheme as theme
from logisticsWindow import GOOD, BAD
from politics import CHARACTER_ACTIONS, PERSONALITY_NAMES

SELECTED_ROW = (126, 104, 52)
ACTION_ACCENT = (74, 98, 70)
MOVE_ACCENT = (70, 84, 104)
COSTLY_ACCENT = (128, 76, 44)
MAX_POSTS_SHOWN = 8


class NavyOfficersMixin:

    def player(self):
        sim = self.simulation()
        return sim.people_manager.get_player() if sim is not None else None

    def _person(self, person_id):
        sim = self.simulation()
        return sim.people_manager.get_person(person_id) if sim is not None and person_id else None

    # --- What the player knows of someone ------------------------------------------------

    def _fac(self, person):
        politics, player = self.simulation().politics, self.player()
        faction, label = politics.view_faction(player, person)
        if faction is not None:
            return faction.name, faction.color
        party, _ = politics.view_party(player, person)
        if label == "Unaligned":
            return (f"{party.short}, unaligned" if party is not None else "Unaligned"), theme.PANEL_TEXT_DIM
        if party is not None:
            return party.short, party.color
        return "?", theme.PANEL_TEXT_DIM

    def _skill(self, person, value):
        return self.simulation().politics.view(self.player(), person, value, "skills", army=True)

    def _view(self, person, value, what):
        return self.simulation().politics.view(self.player(), person, value, what)

    def _op(self, person):
        politics, player = self.simulation().politics, self.player()
        text = politics.view_opinion(player, person)
        return text, (politics.opinion(person, player) if text != "?" else 0)

    def _temper(self, person):
        if self.simulation().politics.reveals(self.player(), person, "personality"):
            return PERSONALITY_NAMES.get(person.Personality, "?").lower()
        return "temper unknown"

    # --- Actions ---------------------------------------------------------------------------

    def select_naval_officer(self, person_id):
        self.officer_id = person_id
        self.officer_message = None

    def naval_action(self, action, person):
        sim = self.simulation()
        with sim.state_lock:
            result = sim.politics.do_action(action, self.player(), person)
        self.officer_message = (result.success, result.message)

    def naval_promote(self, person_id):
        self.officer_message = self.navy().promote_naval(person_id, by=self.player())

    def naval_appoint(self, kind, place_id, person_id):
        navy = self.navy()
        if kind == "captain":
            self.officer_message = navy.appoint_captain(place_id, person_id, by=self.player())
        else:
            self.officer_message = navy.appoint_admiral(place_id, person_id, by=self.player())

    def show_in_people(self, person_id):
        people = self.graphics.people_window
        people.set_filter("all")
        people.select(person_id)
        if not people.open:
            people.toggle()

    # --- Drawing ----------------------------------------------------------------------------

    def _draw_officers_tab(self, inner):
        navy = self.navy()
        tag = self._ours()
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        ours, text = navy.navy_control_text(tag)
        self._text(text, (inner.left, inner.top), GOOD if ours else BAD, width=inner.width)
        top = inner.top + line_h + 10
        groups = navy.naval_officers(tag)
        everyone = [p for _, people in groups for p in people]
        if getattr(self, "officer_id", None) not in {p.id for p in everyone}:
            self.officer_id = everyone[0].id if everyone else None
        list_rect = pygame.Rect(inner.left, top, int(inner.width * 0.58), inner.bottom - top)
        card_rect = pygame.Rect(list_rect.right + 12, top, inner.right - list_rect.right - 12, inner.bottom - top)
        self._draw_naval_list(self._box(list_rect, f"Officers of the navy - {len(everyone)}"), groups)
        self._draw_naval_card(self._box(card_rect, "Officer"), self._person(self.officer_id))

    def _draw_naval_list(self, area, groups):
        navy = self.navy()
        chief = navy.navy_chief(self._ours())
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 50 - 14, font_w * 24, font_w * 12, font_w * 5, font_w * 5, font_w * 4]
        rows = []
        for rank, people in groups:
            rows.append(([f"{navy.rank_label(rank)}s  ({len(people)})", "", "", "", "", ""], [theme.PANEL_HEADER] * 6, None))
            for person in people:
                fac_label, fac_color = self._fac(person)
                selected = person.id == self.officer_id
                opinion_text, opinion = self._op(person)
                post = navy.person_post(person) or "Ashore"
                if chief is not None and person.id == chief.id:
                    post = "Chief of the navy"

                def hook(row_rect, cols, person=person, selected=selected):
                    if selected:
                        pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                    self._buttons.append((row_rect, lambda: self.select_naval_officer(person.id)))

                rows.append(([f"   {person.name} {person.familyName}", post, fac_label, str(person.age),
                              self._skill(person, person.skill_navy),
                              opinion_text if person.Personality != 0 else "you"],
                             [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, fac_color,
                              theme.PANEL_TEXT, theme.PANEL_TEXT,
                              GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        self._list(area, "naval_officers", ["Officer", "Posting", "Faction", "Age", "Navy", "You"], widths, rows,
                   ["left", "left", "left", "right", "right", "right"])

    def _draw_naval_card(self, area, person):
        sim = self.simulation()
        navy = self.navy()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        if person is None:
            self._text("Click an officer in the list.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        title = self.title_font.render(navy.person_name(person.id), True, theme.PANEL_HEADER)
        self.graphics.screen.blit(title, (area.left, area.top))
        y = area.top + title.get_height() + 4
        fac_label, fac_color = self._fac(person)
        self._text(f"{politics.view_party(player, person)[1]} - {fac_label}, {self._temper(person)}, age {person.age}",
                   (area.left, y), fac_color, width=area.width)
        y += line_h
        self._text(navy.person_post(person) or "Ashore, awaiting a post", (area.left, y), theme.PANEL_TEXT,
                   width=area.width)
        y += line_h
        self._text(f"Navy skill {self._skill(person, person.skill_navy)}   Army {self._skill(person, person.skill_army)}   "
                   f"Loyalty {self._view(person, person.loyalty, 'loyalty')}", (area.left, y), theme.PANEL_TEXT,
                   width=area.width)
        y += line_h
        if person.Personality != 0:
            self._text(f"Opinion of you {self._op(person)[0]}", (area.left, y), theme.PANEL_TEXT, width=area.width)
            y += line_h
        y += 6
        ours = navy.player_controls_navy()
        buttons = []
        if person.Personality != 0:
            for action in ("talk", "approach", "convert", "recruit"):
                ok, _ = politics.action_available(action, player, person)
                buttons.append((CHARACTER_ACTIONS[action]["label"], lambda a=action: self.naval_action(a, person),
                                ACTION_ACCENT, ok))
            new, cost, can, _ = navy.naval_promotion(person, player)
            if new is not None and new < len(navy.rank_ladder()):
                buttons.append((f"Promote to {navy.rank_label(new, short=True)} ({cost} IP)",
                                lambda: self.naval_promote(person.id), ACTION_ACCENT if ours else COSTLY_ACCENT, can))
        buttons.append(("Show in People", lambda: self.show_in_people(person.id), MOVE_ACCENT, True))
        y = self._button_rows(area, y, buttons, line_h)

        if person.Personality != 0:
            ap, ip = navy.appoint_cost(player)
            cost = f"{ap} AP" + (f" + {ip} IP" if ip else "")
            posts = [("admiral", hq) for hq in sorted(navy.hqs.values(), key=lambda h: h.id)
                     if person in navy.admiral_candidates(hq)]
            posts += [("captain", ship) for ship in sorted(navy.ships_of(self._ours()), key=lambda s: s.id)
                      if person in navy.captain_candidates(ship) and ship.status in (0, 5)]
            if posts:
                y += 4
                head = f"Appoint ({cost} each" + ("" if ours else "; the navy faction will resent it") + "):"
                self._text(head, (area.left, y), theme.PANEL_TEXT_DIM if ours else BAD, width=area.width)
                y += line_h
                post_buttons = []
                for kind, place in posts[:MAX_POSTS_SHOWN]:
                    label = (f"Lead the {place.name}" if kind == "admiral" else f"Captain the {place.name}")
                    enabled = (player.action_points >= ap and player.influence_points >= ip)
                    post_buttons.append((label, lambda k=kind, i=place.id: self.naval_appoint(k, i, person.id),
                                         ACTION_ACCENT if ours else COSTLY_ACCENT, enabled))
                y = self._button_rows(area, y, post_buttons, line_h)
        if getattr(self, "officer_message", None) is not None:
            self._text(self.officer_message[1], (area.left, y + 4), GOOD if self.officer_message[0] else BAD,
                       width=area.width)

    def _button_rows(self, area, y, buttons, line_h):
        font = self.graphics.ui_font
        bx = area.left
        for label, action, accent, enabled in buttons:
            w = min(area.width, font.size(label)[0] + 20)
            if bx + w > area.right:
                bx = area.left
                y += line_h + 6
            self._button(pygame.Rect(bx, y, w, line_h + 2), label, action, accent=accent, enabled=enabled)
            bx += w + 6
        return y + line_h + 10
