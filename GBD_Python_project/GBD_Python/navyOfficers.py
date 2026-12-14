"""The Navy window's Officers tab: a navy's officers by naval rank (the naval academy's cadets
last), who leads the navy and whether that gives us its ships, its naval HQs (also opened by
clicking an HQ counter on the map), and a card to act on the officer clicked (the character
actions, naval promotion, and appointing them captain of a ship in port or admiral of a naval
HQ, picked from a drop-down). "Commission a civilian..." lists people who could be commissioned
straight into the navy. Only our own navy's officers are listed.

Mixed into shipDesigner.ShipDesignWindow. While the navy isn't ours (its chief is of another
faction) the list is the same, but appointments and promotions cost far more influence and
anger the navy faction (navyCommand.py).
"""
import pygame

import uiTheme as theme
from logisticsWindow import PersonLink, GOOD, BAD, WARN
from politics import CHARACTER_ACTIONS, PERSONALITY_NAMES

SELECTED_ROW = (126, 104, 52)
ACTION_ACCENT = (74, 98, 70)
MOVE_ACCENT = (70, 84, 104)
COSTLY_ACCENT = (128, 76, 44)
FIELD_BG = (30, 33, 35)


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

    def officer_tag(self):
        """Only our own navy's officers are listed (as the People window lists only our nation)."""
        return self._ours()

    def open_hq(self, hq_id):
        """From an HQ counter on the map: our navy's officers, its admiral picked (if it is ours)."""
        navy = self.navy()
        hq = navy.hqs.get(str(hq_id)) if navy is not None else None
        if hq is None:
            return
        self.tab = "officers"
        self.hq_id = hq.id
        self.officer_id = hq.admiral_id or None
        self.officer_message = None
        self.commissioning = False
        if not self.open:
            self.toggle()

    def pick_hq(self, hq_id):
        hq = self.navy().hqs.get(hq_id)
        self.hq_id = hq_id
        if hq is not None and hq.admiral_id:
            self.select_naval_officer(hq.admiral_id)

    def toggle_naval_commissioning(self):
        self.commissioning = not getattr(self, "commissioning", False)
        self.officer_message = None

    def naval_commission(self, person_id):
        self.officer_message = self.navy().commission_naval(person_id, by=self.player())
        if self.officer_message[0]:
            self.commissioning = False
            self.officer_id = person_id

    def select_naval_officer(self, person_id):
        self.officer_id = person_id
        self.officer_message = None
        self.appoint_choice = None
        self.appoint_open = False

    def toggle_appoint_list(self):
        self.appoint_open = not getattr(self, "appoint_open", False)

    def choose_post(self, kind, place_id):
        self.appoint_choice = (kind, place_id)
        self.appoint_open = False

    def appoint_chosen(self, person_id):
        choice = getattr(self, "appoint_choice", None)
        if choice is not None:
            self.naval_appoint(choice[0], choice[1], person_id)
            self.appoint_choice = None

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
        tag = self.officer_tag()
        mine = tag == self._ours()
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        x = inner.left
        if mine:
            ours, text = navy.navy_control_text(tag)
            color = GOOD if ours else BAD
        else:
            chief = navy.navy_chief(tag)
            text, color = (f"{navy.person_name(chief.id)} leads the navy." if chief else "No chief."), theme.PANEL_TEXT_DIM
        self._text(text, (x + 10, inner.top + 3), color, width=inner.right - x - 10)
        top = inner.top + line_h + 14
        groups = navy.naval_officers(tag)
        everyone = [p for _, people in groups for p in people]
        if getattr(self, "officer_id", None) not in {p.id for p in everyone}:
            self.officer_id = everyone[0].id if everyone else None
        list_rect = pygame.Rect(inner.left, top, int(inner.width * 0.58), inner.bottom - top)
        right = pygame.Rect(list_rect.right + 12, top, inner.right - list_rect.right - 12, inner.bottom - top)
        hqs = sorted((h for h in navy.hqs.values() if navy._root(h.nation) == tag), key=lambda h: h.id)
        hq_h = (line_h + 8) * (len(hqs) + 2) + line_h * 2 + 40
        hq_rect = pygame.Rect(right.left, right.top, right.width, hq_h)
        card_rect = pygame.Rect(right.left, hq_rect.bottom + 12, right.width, right.bottom - hq_rect.bottom - 12)
        commissioning = mine and getattr(self, "commissioning", False)
        cadets = sum(len(p) for r, p in groups if r is None)
        list_box = self._box(list_rect, "Commission a civilian into the navy" if commissioning
                             else f"Officers of the navy - {len(everyone) - cadets}, cadets {cadets}")
        if mine:
            toggle = pygame.Rect(list_rect.right - 200, list_rect.top + 2, 196, line_h + 4)
            self._button(toggle, "Back to officers" if commissioning else "Commission a civilian...",
                         self.toggle_naval_commissioning, accent=MOVE_ACCENT)
        if commissioning:
            self._draw_naval_commission_list(list_box)
        else:
            self._draw_naval_list(list_box, groups)
        self._draw_naval_hqs(self._box(hq_rect, "Naval HQs"), hqs)
        self._draw_naval_card(self._box(card_rect, "Officer"), self._person(self.officer_id), mine)

    def _draw_naval_hqs(self, area, hqs):
        navy = self.navy()
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 34 - 8, font_w * 14, font_w * 20]
        widths = [max(40, widths[0]), widths[1], area.width - max(40, widths[0]) - widths[1]]
        chief = navy.chief_hq(self.officer_tag())
        rows = []
        for hq in hqs:
            chosen = hq.id == getattr(self, "hq_id", None)

            def hook(row_rect, cols, hq=hq, chosen=chosen):
                if chosen:
                    pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                self._buttons.append((row_rect, lambda: self.pick_hq(hq.id)))

            rows.append(([hq.name + ("  (chief)" if hq is chief else ""), navy.province_name(hq.location),
                          PersonLink(navy.person_name(hq.admiral_id), hq.admiral_id)],
                         [theme.PANEL_HEADER if chosen else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT], hook))
        lh = self.graphics.ui_font.get_linesize()
        self._list(pygame.Rect(area.left, area.top, area.width, area.height - lh * 2 - 14),
                   f"naval_hqs_{self.officer_tag()}", ["HQ", "At", "Admiral"], widths, rows)
        hq = navy.hqs.get(getattr(self, "hq_id", None) or "")
        if hq is not None and hq in hqs:
            names = ", ".join(s.name for s in sorted(navy.ships_of_hq(hq.id), key=lambda s: s.id)) or "no ships"
            staff = ", ".join(navy.person_name(i) for i in hq.staff) or "none"
            self._text(f"Ships: {names}.  Staff: {staff}.", (area.left, area.bottom - lh * 2 - 4),
                       theme.PANEL_TEXT_DIM, width=area.width)

    def _draw_naval_commission_list(self, area):
        navy = self.navy()
        player = self.player()
        font_w = self.graphics.ui_font.size("0")[0]
        cost = navy.commission_cost(player)
        people = navy.commission_candidates(self._ours())[:120]
        widths = [font_w * 11, area.width - font_w * 11 - font_w * 33 - 14, font_w * 11, font_w * 12, font_w * 5,
                  font_w * 5]
        types = {2: "Engineer", 3: "Politician", 4: "Agitator", 5: "Notable", 0: "Spy"}
        rows = []
        for person in people:
            fac_label, fac_color = self._fac(person)
            opinion_text, opinion = self._op(person)

            def hook(row_rect, cols, person=person):
                x, w = cols[0]
                self._button(pygame.Rect(x, row_rect.top + 1, w - 6, row_rect.height - 2), f"Hire {cost}",
                             lambda: self.naval_commission(person.id),
                             accent=ACTION_ACCENT if navy.player_controls_navy() else COSTLY_ACCENT,
                             enabled=player.influence_points >= cost)

            rows.append(([None, f"{person.name} {person.familyName}", types.get(person.type, "-"), fac_label,
                          self._skill(person, person.skill_navy), opinion_text],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, fac_color, theme.PANEL_TEXT,
                          GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        line_h = self.graphics.ui_font.get_linesize()
        self._text(f"People with no job you can commission as naval Lieutenants ({cost} IP each). The naval officers "
                   f"will resent them.", (area.left, area.top), WARN, width=area.width)
        list_area = pygame.Rect(area.left, area.top + line_h + 6, area.width, area.height - line_h - 6)
        self._list(list_area, "naval_commission", ["", "Person", "Now", "Faction", "Navy", "You"], widths, rows,
                   ["left", "left", "left", "left", "right", "right"])

    def _draw_naval_list(self, area, groups):
        navy = self.navy()
        chief = navy.navy_chief(self.officer_tag())
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [area.width - font_w * 50 - 14, font_w * 24, font_w * 12, font_w * 5, font_w * 5, font_w * 4]
        rows = []
        for rank, people in groups:
            head = f"{navy.rank_label(rank)}s" if rank is not None else "Naval academy (under 18)"
            rows.append(([f"{head}  ({len(people)})", "", "", "", "", ""], [theme.PANEL_HEADER] * 6, None))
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

    def _draw_naval_card(self, area, person, mine=True):
        sim = self.simulation()
        navy = self.navy()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        if person is None:
            self._text("Click an officer in the list.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        self._text(PersonLink(navy.person_name(person.id), person.id), (area.left, area.top), font=self.title_font)
        y = area.top + self.title_font.get_linesize() + 4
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
        if person.Personality != 0 and mine:
            for action in ("talk", "approach", "convert", "recruit"):
                ok, _ = politics.action_available(action, player, person)
                buttons.append((CHARACTER_ACTIONS[action]["label"], lambda a=action: self.naval_action(a, person),
                                ACTION_ACCENT, ok))
            new, cost, can, _ = navy.naval_promotion(person, player)
            if new is not None and new < len(navy.rank_ladder()) and not navy.is_naval_cadet(person):
                buttons.append((f"Promote to {navy.rank_label(new, short=True)} ({cost} IP)",
                                lambda: self.naval_promote(person.id), ACTION_ACCENT if ours else COSTLY_ACCENT, can))
        buttons.append(("Show in People", lambda: self.show_in_people(person.id), MOVE_ACCENT, True))
        y = self._button_rows(area, y, buttons, line_h)

        if person.Personality != 0 and mine and not navy.is_naval_cadet(person):
            ap, ip = navy.appoint_cost(player)
            cost = f"{ap} AP" + (f" + {ip} IP" if ip else "")
            posts = [("admiral", hq) for hq in sorted(navy.hqs.values(), key=lambda h: h.id)
                     if person in navy.admiral_candidates(hq)]
            posts += [("captain", ship) for ship in sorted(navy.ships_of(self._ours()), key=lambda s: s.id)
                      if person in navy.captain_candidates(ship) and ship.status in (0, 5)]
            if posts:
                y = self._draw_appoint_box(area, y, line_h, person, posts, cost, ours, ap, ip)
        if getattr(self, "officer_message", None) is not None:
            self._text(self.officer_message[1], (area.left, y + 4), GOOD if self.officer_message[0] else BAD,
                       width=area.width)

    def _post_label(self, kind, place):
        """"Captain of the Saturno (now Lt. Pérez)" or "Admiral of the ... (vacant)"."""
        navy = self.navy()
        holder = place.admiral_id if kind == "admiral" else place.captain_id
        now = f"now {navy.person_name(holder)}" if holder else "vacant"
        role = "Admiral of the" if kind == "admiral" else "Captain of the"
        return f"{role} {place.name} ({now})"

    def _draw_appoint_box(self, area, y, line_h, person, posts, cost, ours, ap, ip):
        """Appoint to: [post drop-down] [Appoint]. The list opens over what lies below."""
        screen = self.graphics.screen
        font = self.graphics.ui_font
        player = self.player()
        y += 4
        head = f"Appoint ({cost}" + (")" if ours else "; the navy faction will resent it)")
        self._text(head, (area.left, y), theme.PANEL_TEXT_DIM if ours else BAD, width=area.width)
        y += line_h

        choice = getattr(self, "appoint_choice", None)
        by_key = {(kind, place.id): place for kind, place in posts}
        if choice not in by_key:
            choice = self.appoint_choice = None
        btn_w = font.size("Appoint")[0] + 30
        box = pygame.Rect(area.left, y, area.width - btn_w - 8, line_h + 4)
        pygame.draw.rect(screen, FIELD_BG, box)
        theme.draw_bevel(screen, box, inset=True)
        text = self._post_label(choice[0], by_key[choice]) if choice else f"Choose a post... ({len(posts)})"
        label = font.render(self.graphics._fit_text_with_font(font, text, box.width - 30), True,
                            theme.PANEL_TEXT if choice else theme.PANEL_TEXT_DIM)
        screen.blit(label, label.get_rect(midleft=(box.left + 8, box.centery)))
        ax, ay = box.right - 14, box.centery
        pygame.draw.polygon(screen, theme.PANEL_HEADER, [(ax - 5, ay - 3), (ax + 5, ay - 3), (ax, ay + 4)])
        self._buttons.append((box, self.toggle_appoint_list))
        can_pay = player.action_points >= ap and player.influence_points >= ip
        go = pygame.Rect(box.right + 8, y, btn_w, line_h + 4)
        self._button(go, "Appoint", lambda: self.appoint_chosen(person.id),
                     accent=ACTION_ACCENT if ours else COSTLY_ACCENT, enabled=choice is not None and can_pay)
        y = box.bottom + 6
        if not can_pay:
            self._text(f"Not enough points ({cost}).", (area.left, y), BAD, width=area.width)
            y += line_h

        if getattr(self, "appoint_open", False):
            # Drawn last in the card and put first in the click list, so it covers what is under it.
            item_h = line_h + 2
            room = max(1, (area.bottom - box.bottom) // item_h)
            items = []
            for i, (kind, place) in enumerate(posts[:room]):
                item = pygame.Rect(box.left, box.bottom + i * item_h, box.width, item_h)
                picked = (kind, place.id) == choice
                pygame.draw.rect(screen, SELECTED_ROW if picked else (58, 61, 62), item)
                pygame.draw.rect(screen, theme.PANEL_EDGE_DARK, item, 1)
                text = font.render(self.graphics._fit_text_with_font(font, self._post_label(kind, place),
                                                                     item.width - 16), True, theme.PANEL_TEXT)
                screen.blit(text, text.get_rect(midleft=(item.left + 8, item.centery)))
                items.append((item, lambda k=kind, i=place.id: self.choose_post(k, i)))
            self._buttons[:0] = items
            y = max(y, box.bottom + len(items) * item_h + 6)
        return y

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
