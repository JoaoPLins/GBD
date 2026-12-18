"""HQ window (H). Two tabs:

* Order of Battle: the chain of command as a tree, who leads each unit and its officers,
  and controls to move a unit under another and to change its commander or officers.
  "Move under..." waits for a click on the new parent in the tree.
* Officers: every officer of the army by rank (and the cadets at the academy), a pie of
  officers against soldiers, and a card to act on the one clicked.
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, WARN, BAD
from politics import CHARACTER_ACTIONS, PERSONALITY_NAMES
import ranks
from simulation import COMMAND_CHANGE_AP, COMMISSION_IP, COMMISSION_OPINION, OFFICER_MEN, RANKS_RISE_IP
from unitCreationWindow import UNIT_TYPES
from combat import preferred_weapon, weapon_kind, weapons_needed
from ranks import RANK_FOR_MEN, RANKS, rank_name, rank_short

UNIT_TYPE_NAMES = dict(UNIT_TYPES)
UNIT_TYPE_NAMES.update({5: "Headquarters"})
SELECTED_ROW = (126, 104, 52)
TARGET_ROW = (96, 150, 96)
ACTION_ACCENT = (74, 98, 70)
MOVE_ACCENT = (70, 84, 104)
TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
TABS = (("oob", "Order of Battle"), ("officers", "Officers"), ("buildings", "Buildings"), ("coup", "Coup"))
SOLDIER_COLOR = (51, 140, 237)     # validated categorical pair (same as the faction pie)
OFFICER_COLOR = (231, 102, 36)
EQUIPMENT_ROWS = 5               # weapons listed on a unit card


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
        self.commissioning = False       # the officer list shows civilians to commission instead
        self.building_key = None         # (province id, building id) picked in the Buildings tab
        self.building_message = None
        self.coup_pick = None            # commander picked in the Coup tab
        self.coup_message = None
        self.coup_filter = "all"         # Coup tab list: all, army or navy
        self.coup_unit_pick = None       # during the strike: our unit in the capital picked

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def player(self):
        sim = self.simulation()
        return sim.people_manager.get_player() if sim is not None else None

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

    # --- What the player knows of someone (politics.knowledge) --------------

    def _fac(self, person):
        """(label, color) for the faction column: the faction if known, else the party if known."""
        politics, player = self.simulation().politics, self.player()
        faction, label = politics.view_faction(player, person)
        if faction is not None:
            return faction.name, faction.color
        party, party_label = politics.view_party(player, person)
        if label == "Unaligned":
            return (f"{party.short}, unaligned" if party is not None else "Unaligned"), theme.PANEL_TEXT_DIM
        if party is not None:
            return party.short, party.color
        return "?", theme.PANEL_TEXT_DIM

    def _army(self, person):
        return self.simulation().politics.view(self.player(), person, person.skill_army, "skills", army=True)

    def _army_key(self, person):
        return self.simulation().politics.sort_value(self.player(), person, person.skill_army, "skills", army=True)

    def _view(self, person, value, what):
        return self.simulation().politics.view(self.player(), person, value, what)

    def _op(self, person):
        """(text, value for coloring; 0 when unknown)."""
        politics, player = self.simulation().politics, self.player()
        text = politics.view_opinion(player, person)
        return text, (politics.opinion(person, player) if text != "?" else 0)

    def _personality(self, person):
        if self.simulation().politics.reveals(self.player(), person, "personality"):
            return PERSONALITY_NAMES.get(person.Personality, "?").lower()
        return "temper unknown"

    # --- Actions ------------------------------------------------------------

    def click_unit(self, unit_id) -> None:
        sim = self.simulation()
        if self.picking_parent and self.selected_id is not None:
            ok, text = sim.attach_unit(self.selected_id, unit_id, by=self.player())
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
        self.message = self.simulation().attach_unit(self.selected_id, None, by=self.player())

    def appoint(self, person_id) -> None:
        self.message = self.simulation().appoint_commander(self.selected_id, person_id, by=self.player())
        if self.message[0]:
            self.choosing_commander = False

    def promote(self, person_id) -> None:
        self.message = self.simulation().promote(person_id, by=self.player())

    def relieve(self) -> None:
        self.message = self.simulation().relieve_commander(self.selected_id, by=self.player())

    def demobilize(self, hq_id) -> None:
        self.message = self.simulation().demobilize(hq_id)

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

            leader_text = PersonLink(self._name(leader), leader.id, keep_color=True) if leader is not None else "no commander"
            needed = sim.required_rank(unit)
            under = (leader is not None and leader.Personality != 0 and (leader.rank or 0) < needed)
            fac_color = self._fac(leader)[1] if leader is not None else WARN
            table.append(([indent + str(unit.name), UNIT_TYPE_NAMES.get(unit.type, f"Type {unit.type}"),
                           f"{int(unit.soldiers):,}", rank_short(needed), leader_text,
                           self._province_name(unit.location)],
                          [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT,
                           WARN if under else theme.PANEL_TEXT_DIM,
                           fac_color,
                           theme.PANEL_TEXT_DIM], hook))
        self._list(area, "oob_tree", ["Unit", "Type", "Men", "Needs", "Commander", "Location"], widths, table,
                   ["left", "left", "right", "left", "left", "left"])

    def _planner(self, unit):
        """The logistics manager that plans for the unit's nation (a state's parent's)."""
        sim = self.simulation()
        managers = sim._get_logistics_managers_for_nation(unit.nation)
        for manager in managers:
            if not manager.defers_to_root():
                return manager
        return managers[0] if managers else None

    def equipment_rows(self, unit):
        """The weapons of the unit's equipment section: what it carries, and the weapons of the
        kinds it uses that our stores hold. [(EquipmentType, kind, carried, here, stores, chosen)]."""
        sim = self.simulation()
        types = getattr(sim, "equipment_types", None) or {}
        manager = self._planner(unit)
        needed = weapons_needed(unit)
        province = sim.game_map.get_province_object_by_id(unit.location)
        own = (province is not None and sim._get_root_nation_tag(getattr(province, "controller", None))
               == sim._get_root_nation_tag(unit.nation))
        here_stock = province.equipment if own and hasattr(province, "equipment") else {}
        ids = {e for e, n in (unit.equipment or {}).items() if n > 0}
        if manager is not None:
            for eq_id, eq in types.items():
                if weapon_kind(eq) in needed and manager._our_stock(str(eq_id)) > 0:
                    ids.add(eq_id)
        rows = []
        for eq_id in ids:
            eq = types.get(eq_id)
            if eq is None:
                continue
            kind = weapon_kind(eq)
            stores = manager._our_stock(str(eq_id)) if manager is not None else 0
            rows.append((eq, kind, int(unit.equipment.get(eq_id, 0) or 0), int(here_stock.get(eq_id, 0) or 0),
                         stores, preferred_weapon(unit, kind) == eq_id))
        rows.sort(key=lambda r: (not r[5], -r[2], -(r[0].dd + r[0].ad), r[0].id))
        return rows

    def equipment_summary(self, unit):
        """[(text, colour)]: how armed the unit is, by kind, and what is on the way."""
        sim = self.simulation()
        combat_manager = getattr(sim, "combat", None)
        types = getattr(sim, "equipment_types", None) or {}
        lines = []
        if combat_manager is None:
            return lines
        manager = self._planner(unit)
        coming = manager.equipment_coming_by_kind(unit.id) if manager is not None else {}
        for kind, need in sorted(weapons_needed(unit).items()):
            have = sum(n for e, n in unit.equipment.items() if n > 0 and weapon_kind(types.get(e)) == kind)
            label = "Rifles" if kind == "arms" else "Guns"
            text = f"{label}: {min(have, need):,} of {need:,}" + (" men armed" if kind == "arms" else " needed")
            short = need - have
            if short > 0:
                text += f" ({short:,} {'unarmed' if kind == 'arms' else 'short'})"
            if coming.get(kind):
                text += f", {coming[kind]:,} on the way"
            elif short > 0:
                text += ", waiting for a column"
            chosen = preferred_weapon(unit, kind)
            if chosen is not None and chosen in types:
                text += f"; chosen: {types[chosen].name}"
            lines.append((text, WARN if short > 0 else theme.PANEL_TEXT))
        load = combat_manager.ammo_load(unit) if hasattr(combat_manager, "ammo_load") else 0
        if load:
            ammo = int(getattr(unit, "ammo", 0) or 0)
            lines.append((f"Ammo: {ammo:,} of {load:,}", WARN if ammo < load // 2 else theme.PANEL_TEXT))
        return lines

    def choose_weapon(self, unit_id, equipment_id) -> None:
        sim = self.simulation()
        unit = sim._find_unit_by_id(unit_id)
        if unit is not None:
            with sim._state_lock:
                self.message = sim.combat.choose_weapon(unit, equipment_id)

    def new_hq(self, parent_id) -> None:
        ok, text, hq = self.simulation().create_hq(parent_id, by=self.player())
        self.message = (ok, text)
        if hq is not None:
            self.selected_id = hq.id

    def split(self, unit_id, share) -> None:
        ok, text, new_unit = self.simulation().split_unit(unit_id, share)
        self.message = (ok, text)

    def merge(self, unit_id, other_id) -> None:
        self.message = self.simulation().merge_units(unit_id, other_id)

    def send_weapons(self, unit_id, key) -> None:
        sim = self.simulation()
        unit = sim._find_unit_by_id(unit_id)
        manager = self._planner(unit) if unit is not None else None
        if manager is not None:
            with sim._state_lock:
                self.message = manager.order_weapons(unit.id, key)

    def _draw_equipment(self, area, y, unit):
        """The Equipment section of the unit card. Returns the y below it."""
        screen = self.graphics.screen
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        theme.draw_header_bar(screen, pygame.Rect(area.left, y, area.width, line_h + 2), "Equipment", font)
        y += line_h + 8
        commands = self.simulation().player_commands(unit)
        for text, color in self.equipment_summary(unit):
            self._text(text, (area.left, y), color, width=area.width)
            y += line_h
        rows = self.equipment_rows(unit)
        if not rows:
            self._text("Carries no weapons, and our stores hold none it could use.", (area.left, y),
                       theme.PANEL_TEXT_DIM, width=area.width)
            return y + line_h + 4
        w = area.width
        widths = [int(w * 0.29), int(w * 0.10), int(w * 0.08), int(w * 0.10), int(w * 0.08), int(w * 0.10)]
        widths.append(w - sum(widths))
        cols = []
        x = area.left
        for width in widths:
            cols.append((x, width))
            x += width
        headers = ["Weapon", "Type", "Dmg", "Has", "Here", "Stores", ""]
        aligns = ["left", "left", "right", "right", "right", "right", "left"]
        for (cx, cw), label, align in zip(cols, headers, aligns):
            self._text(label, (cx + 2, y), theme.PANEL_HEADER, width=cw - 4, align=align)
        y += line_h
        uses = weapons_needed(unit)
        for eq, kind, carried, here, stores, chosen in rows[:EQUIPMENT_ROWS]:
            damage = f"{eq.dd}" + (f"/{eq.ad}" if eq.ad else "")
            color = GOOD if chosen else theme.PANEL_TEXT
            cells = [eq.name + (" (chosen)" if chosen else ""), eq.type_name, damage, f"{carried:,}",
                     f"{here:,}" if here else "-", f"{stores:,}" if stores else "-"]
            for (cx, cw), cell, align in zip(cols, cells, aligns):
                self._text(cell, (cx + 2, y), color, width=cw - 4, align=align)
            bx, bw = cols[-1]
            usable = kind in uses and commands
            half = (bw - 6) // 2
            self._button(pygame.Rect(bx + 2, y - 1, half, line_h), "Default" if chosen else "Use",
                         lambda e=eq.id: self.choose_weapon(unit.id, e), accent=ACTION_ACCENT, enabled=usable)
            self._button(pygame.Rect(bx + 4 + half, y - 1, half, line_h), "Send",
                         lambda e=eq.id: self.send_weapons(unit.id, str(e)), accent=MOVE_ACCENT,
                         enabled=usable and stores > 0)
            y += line_h + 2
        if len(rows) > EQUIPMENT_ROWS:
            self._text(f"... and {len(rows) - EQUIPMENT_ROWS} more", (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
            y += line_h
        bx = area.left
        for kind in sorted(uses):
            label = f"Send the best {'rifles' if kind == 'arms' else 'guns'} we have"
            bw = font.size(label)[0] + 20
            self._button(pygame.Rect(bx, y + 2, bw, line_h + 2), label, lambda k=kind: self.send_weapons(unit.id, k),
                         accent=MOVE_ACCENT, enabled=commands)
            bx += bw + 6
        if uses:
            y += line_h + 8
        self._text("Use: carry it, leaving the old ones in the store.  Send: a column brings it.",
                   (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        return y + line_h + 6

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
        above = sim.hq_commanders_over(unit)
        boss = above[0] if above else None
        boss_text = ""
        if boss is not None and player is not None:
            boss_text = f"  ({self._name(boss)}, opinion of you {self._op(boss)[0]})"
        self._text(f"Answers to: {parent.name if parent is not None else 'nobody'}{boss_text}", (area.left, y),
                   theme.PANEL_TEXT, width=area.width)
        y += line_h
        if boss is not None:
            self._text("Changing people here meddles with their command.", (area.left, y), theme.PANEL_TEXT_DIM,
                       width=area.width)
            y += line_h
        if getattr(unit, "type", None) == 4:
            served = (f"{parent.name}" if parent is not None and getattr(parent, "type", None) != 5
                      else f"{parent.name}'s units" if parent is not None else "anyone")
            self._text(f"Supply column: works for {served} first. Move it under a unit to change that.",
                       (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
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
            fac_label, fac_color = self._fac(leader)
            self._text(PersonLink(self._name(leader), leader.id), (area.left, y), theme.PANEL_HEADER, width=area.width)
            y += line_h
            party_label = politics.view_party(player, leader)[1]
            self._text(f"{party_label} - {fac_label}, "
                       f"{self._personality(leader)}, age {leader.age}",
                       (area.left, y), fac_color, width=area.width)
            y += line_h
            if leader.Personality != 0:
                opinion_text, opinion = self._op(leader)
                loyalty = self._view(leader, leader.loyalty, "loyalty")
                if (leader.rank or 0) < needed:
                    self._text(f"Under-ranked: a {rank_name(leader.rank)} leading a {rank_name(needed)}'s command.",
                               (area.left, y), WARN, width=area.width)
                    y += line_h
                self._text(f"Army skill {self._army(leader)}   Loyalty {loyalty}   Opinion of you {opinion_text}",
                           (area.left, y), theme.PANEL_TEXT, width=area.width)
                y += line_h
                appointer = self._person(getattr(unit, "appointed_by", 0))
                if appointer is not None:
                    self._text("Appointed by you: their HQ commander won't replace them unless disloyal."
                               if appointer.Personality == 0 else f"Appointed by {self._name(appointer)}",
                               (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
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
        rights = getattr(sim, "command_refusal", None)
        may = (lambda action: not rights(unit, action)) if rights is not None else (lambda action: True)
        movable = sim.holds_war_ministry() or sim.under_player_command(unit) if hasattr(sim, "holds_war_ministry") else True
        for label, action, accent, enabled in (
            ("Change commander" + cost, self.toggle_commander_list, ACTION_ACCENT, not is_you and may("appoint")),
            ("Relieve" + cost, self.relieve, CANCEL_ACCENT,
             leader is not None and not is_you and affordable and may("relieve")),
            ("Cancel move" if self.picking_parent else "Move under...", self.start_move, MOVE_ACCENT, movable),
            ("Detach", self.detach, MOVE_ACCENT, parent is not None and (rights is None or not rights(unit, "reorganize", None))),
        ):
            w = font.size(label)[0] + 20
            if bx + w > area.right:
                bx = area.left
                y += line_h + 6
            self._button(pygame.Rect(bx, y, w, line_h + 2), label, action, accent=accent, enabled=enabled)
            bx += w + 6
        y += line_h + 10
        if getattr(unit, "type", None) == 5 and hasattr(sim, "create_hq") and unit.nation == sim.player_nation:
            refusal = sim.command_refusal(unit, "create_hq")
            label = "New HQ under this one (1 AP)"
            button = pygame.Rect(area.left, y, font.size(label)[0] + 20, line_h + 2)
            self._button(button, label, lambda: self.new_hq(unit.id), accent=ACTION_ACCENT, enabled=not refusal)
            self._text(refusal or "50 men from the province's recruits; then appoint its commander and move units under it.",
                       (button.right + 8, y + 2), theme.PANEL_TEXT_DIM, width=area.right - button.right - 8)
            y += line_h + 10
        if getattr(unit, "type", None) == 5:
            can, why = sim.can_demobilize(unit)
            main = sim.main_hq_for(unit.nation)
            label = ("Demobilize (the whole army goes home)" if main is not None and main.id == unit.id
                     else "Demobilize (all units under it go home)")
            button = pygame.Rect(area.left, y, font.size(label)[0] + 20, line_h + 2)
            self._button(button, label, lambda: self.demobilize(unit.id), accent=CANCEL_ACCENT, enabled=can)
            self._text(why or "Militia secure their province; guns quartered first, then the rest; reserve if no room.",
                       (button.right + 8, y + 2), theme.PANEL_TEXT_DIM, width=area.right - button.right - 8)
            y += line_h + 10
        if getattr(unit, "type", None) != 5 and hasattr(sim, "split_unit") and sim.player_commands(unit):
            bx = area.left
            why = ""
            for label, share in (("Split in half", 0.5), ("Split off a third", 1 / 3)):
                can, why_not = sim.can_split(unit, share)
                why = why or why_not
                w = font.size(label)[0] + 20
                self._button(pygame.Rect(bx, y, w, line_h + 2), label,
                             lambda sh=share: self.split(unit.id, sh), accent=MOVE_ACCENT, enabled=can)
                bx += w + 6
            self._text(why or "The new unit takes its share of men, supply, ammo, weapons and officers.",
                       (bx + 2, y + 2), theme.PANEL_TEXT_DIM, width=area.right - bx - 2)
            y += line_h + 10
            others = [c for c in sim.merge_candidates(unit) if sim.player_commands(c[0])]
            if others:
                self._text("Merge in (same type, same province):", (area.left, y + 2), theme.PANEL_TEXT_DIM,
                           width=area.width)
                y += line_h + 2
                bx = area.left
                for other, can, why_not in others[:6]:
                    label = f"{other.name} ({int(other.soldiers):,})"
                    w = min(font.size(label)[0] + 20, area.width)
                    if bx + w > area.right:
                        bx = area.left
                        y += line_h + 6
                    self._button(pygame.Rect(bx, y, w, line_h + 2), label,
                                 lambda o=other.id: self.merge(unit.id, o), accent=MOVE_ACCENT, enabled=can)
                    bx += w + 6
                y += line_h + 10
        if self.picking_parent:
            self._text("Click the unit it should answer to in the tree.", (area.left, y), GOOD, width=area.width)
            y += line_h
        if self.message is not None:
            self._text(self.message[1], (area.left, y), GOOD if self.message[0] else BAD, width=area.width)
            y += line_h
        y += 4

        y = self._draw_equipment(area, y, unit)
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
        candidates = sorted([p for p in sim.commander_candidates(unit, include_player=True)
                             if sim.outranked_by(player, p, unit)],      # only officers below the player's rank
                            key=lambda p: (p.Personality != 0, (p.rank or 0) < needed, -self._army_key(p), p.familyName))
        for person in candidates[:200]:
            ranked = (person.rank or 0) >= needed
            fac_label, fac_color = self._fac(person)
            opinion_text, opinion = self._op(person)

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

            officer = " (you)" if person.Personality == 0 else " (officer here)" if person.Unit == unit.id else ""
            rows.append(([None, f"{person.name} {person.familyName}{officer}", rank_short(person.rank),
                          fac_label,
                          self._army(person), self._view(person, person.loyalty, "loyalty"), opinion_text],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT if ranked else WARN,
                          fac_color, theme.PANEL_TEXT,
                          theme.PANEL_TEXT, GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        note = f"Needs a {rank_name(needed)}: promote lower ranks first."
        limit = sim.appoint_rank_limit(player, unit)
        if limit is not None:
            note += f"  Only officers below your rank ({rank_name(limit)})."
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
            if (person is None or not person.alive or person.type != 1 or person.nation not in tags
                    or getattr(person, "job", 0) == 6):     # naval officers: the Navy window
                continue
            if party and person.party != party:
                continue
            groups.setdefault(person.rank, []).append(person)
        order = [r for r in range(len(RANKS) - 1, -1, -1) if r in groups] + ([None] if None in groups else [])
        return [(rank, sorted(groups[rank], key=lambda p: (p.Personality != 0, -self._army_key(p)))) for rank in order]

    def posting(self, person):
        sim = self.simulation()
        if person.rank is None:
            return "Academy"
        unit = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
        if unit is None:
            if getattr(person, "building", None):
                province, item = sim.find_building(*person.building)
                if item is not None:
                    return f"Commands {item.name.lower()}, {province.name}"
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
                fac_label, fac_color = self._fac(person)
                selected = person.id == self.officer_id
                opinion_text, opinion = self._op(person)

                def hook(row_rect, cols, person=person, selected=selected):
                    if selected:
                        pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                    self._buttons.append((row_rect, lambda: self.select_officer(person.id)))

                rows.append(([f"   {person.name} {person.familyName}", self.posting(person),
                              fac_label, str(person.age), self._army(person),
                              opinion_text if person.Personality != 0 else "you"],
                             [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM,
                              fac_color, theme.PANEL_TEXT, theme.PANEL_TEXT,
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
        self._text(PersonLink(self._name(person), person.id), (area.left, area.top), font=self.title_font)
        y = area.top + self.title_font.get_linesize() + 4
        fac_label, fac_color = self._fac(person)
        party_label = politics.view_party(player, person)[1]
        self._text(f"{party_label} - {fac_label}, "
                   f"{self._personality(person)}, age {person.age}",
                   (area.left, y), fac_color, width=area.width)
        y += line_h
        self._text(self.posting(person), (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        self._text(f"Army skill {self._army(person)}   Work ethic {self._view(person, person.workethic, 'work_ethic')}   "
                   f"Loyalty {self._view(person, person.loyalty, 'loyalty')}", (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        if person.Personality != 0:
            self._text(f"Opinion of you {self._op(person)[0]}", (area.left, y), theme.PANEL_TEXT,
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
        line_h = self.graphics.ui_font.get_linesize()
        summary_rect = pygame.Rect(right.left, right.top, right.width, 150)
        ranks_rect = pygame.Rect(right.left, summary_rect.bottom + pad, right.width, (line_h + 8) * 9 + line_h + 30)
        card_rect = pygame.Rect(right.left, ranks_rect.bottom + pad, right.width, right.bottom - ranks_rect.bottom - pad)
        ranked = sum(len(p) for r, p in groups if r is not None)
        list_box = self._box(list_rect, "Commission civilians" if self.commissioning
                             else f"Officers by rank - {ranked} officers")
        toggle = pygame.Rect(list_rect.right - 190, list_rect.top + 2, 186, line_h + 4)
        self._button(toggle, "Back to officers" if self.commissioning else "Commission a civilian...",
                     self.toggle_commissioning, accent=MOVE_ACCENT)
        if self.commissioning:
            self._draw_commission_list(list_box)
        else:
            self._draw_officer_list(list_box, groups)
        self._draw_officer_summary(self._box(summary_rect, "Officers and soldiers"), groups)
        self._draw_ranks(self._box(ranks_rect, "Ranks, highest first"), groups)
        self._draw_officer_card(self._box(card_rect, "Officer"), self._person(self.officer_id))

    # --- Buildings tab ----------------------------------------------------------

    def select_building(self, province_id, building_id) -> None:
        self.building_key = (province_id, building_id)
        self.building_message = None

    def appoint_to_building(self, person_id) -> None:
        self.building_message = self.simulation().appoint_building_commander(*self.building_key, person_id,
                                                                            by=self.player())

    def relieve_building(self) -> None:
        self.building_message = self.simulation().relieve_building_commander(*self.building_key, by=self.player())

    def promote_for_building(self, person_id) -> None:
        self.building_message = self.simulation().promote(person_id, by=self.player())

    def _draw_buildings_tab(self, inner):
        sim = self.simulation()
        pad = 12
        found = sim.military_buildings(self.graphics.player_nation_tag)
        keys = [(p.province_id, b.building_id) for p, b in found]
        if self.building_key not in keys:
            self.building_key = keys[0] if keys else None
        list_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.56), inner.height)
        card_rect = pygame.Rect(list_rect.right + pad, inner.top, inner.right - list_rect.right - pad, inner.height)
        commanded = sum(1 for _, b in found if b.charcter_id)
        self._draw_building_list(self._box(list_rect, f"Military buildings - {len(found)}, {commanded} with a commander"),
                                 found)
        self._draw_building_card(self._box(card_rect, "Building"))

    def _draw_building_list(self, area, found):
        sim = self.simulation()
        font_w = self.graphics.ui_font.size("0")[0]
        widths = [font_w * 16, font_w * 11, font_w * 5, font_w * 7, font_w * 11, area.width - font_w * 50 - 14]
        rows = []
        for province, item in found:
            key = (province.province_id, item.building_id)
            selected = key == self.building_key
            leader = self._person(item.charcter_id)
            needed = sim.building_rank(item)

            def hook(row_rect, cols, key=key, selected=selected):
                if selected:
                    pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                self._buttons.append((row_rect, lambda: self.select_building(*key)))

            under = leader is not None and (leader.rank or 0) < needed
            rows.append(([province.name, item.name, str(item.building_level), f"{item.soldier_capacity:,}",
                          rank_short(needed), PersonLink(self._name(leader), leader.id) if leader is not None else "no commander"],
                         [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT,
                          theme.PANEL_TEXT, WARN if under else theme.PANEL_TEXT_DIM,
                          theme.PANEL_TEXT if leader is not None else WARN], hook))
        self._list(area, "buildings", ["Province", "Building", "Lvl", "Holds", "Needs", "Commander"], widths, rows,
                   ["left", "left", "right", "right", "left", "left"])

    def _draw_building_card(self, area):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        font_w = font.size("0")[0]
        line_h = font.get_linesize() + 4
        if self.building_key is None:
            self._text("Your provinces have no military buildings.", (area.left + 4, area.top + 4), theme.PANEL_TEXT_DIM)
            return
        province, item = sim.find_building(*self.building_key)
        screen = self.graphics.screen
        title = self.title_font.render(f"{item.name}, {province.name}", True, theme.PANEL_HEADER)
        screen.blit(title, (area.left, area.top))
        y = area.top + title.get_height() + 4
        needed = sim.building_rank(item)
        self._text(f"Level {item.building_level}, holds {item.soldier_capacity:,} soldiers and "
                   f"{item.storage_capacity:,} supply.  Needs a {rank_name(needed)} in command.",
                   (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h + 4
        leader = self._person(item.charcter_id)
        theme.draw_header_bar(screen, pygame.Rect(area.left, y, area.width, line_h + 2), "Commander", font)
        y += line_h + 8
        if leader is None:
            self._text("Nobody commands it. Appoint an officer from the list below.", (area.left, y), WARN,
                       width=area.width)
            y += line_h
        else:
            fac_label, fac_color = self._fac(leader)
            self._text(PersonLink(self._name(leader), leader.id), (area.left, y), theme.PANEL_HEADER, width=area.width)
            y += line_h
            self._text(f"{fac_label}, army skill {self._army(leader)}, opinion of you "
                       f"{self._op(leader)[0]}", (area.left, y),
                       fac_color, width=area.width)
            y += line_h
            cost = ranks.dismiss_cost(needed)
            label = f"Relieve ({COMMAND_CHANGE_AP} AP, {cost} IP)"
            self._button(pygame.Rect(area.left, y + 2, font.size(label)[0] + 20, line_h + 2), label,
                         self.relieve_building, accent=CANCEL_ACCENT,
                         enabled=player.action_points >= COMMAND_CHANGE_AP and player.influence_points >= cost)
            y += line_h + 8
        if self.building_message is not None:
            self._text(self.building_message[1], (area.left, y), GOOD if self.building_message[0] else BAD,
                       width=area.width)
            y += line_h
        y += 4
        replace_ip = ranks.dismiss_cost(needed) if leader is not None else 0
        rows = []
        candidates = sorted(sim.building_candidates(province, item), key=lambda p: ((p.rank or 0) < needed, -self._army_key(p), p.familyName))
        for person in candidates[:200]:
            ranked = (person.rank or 0) >= needed
            fac_label, fac_color = self._fac(person)
            opinion_text, opinion = self._op(person)

            def hook(row_rect, cols, person=person, ranked=ranked):
                x, w = cols[0]
                button = pygame.Rect(x, row_rect.top + 1, w - 6, row_rect.height - 2)
                if ranked:
                    self._button(button, "Appoint", lambda: self.appoint_to_building(person.id), accent=ACTION_ACCENT,
                                 enabled=player.action_points >= COMMAND_CHANGE_AP
                                 and player.influence_points >= replace_ip)
                else:
                    _, cost, can, _ = sim.promotion(person, player)
                    self._button(button, f"Promote {cost}", lambda: self.promote_for_building(person.id),
                                 accent=MOVE_ACCENT, enabled=can)

            rows.append(([None, f"{person.name} {person.familyName}", rank_short(person.rank),
                          fac_label, self._army(person), opinion_text],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT if ranked else WARN,
                          fac_color, theme.PANEL_TEXT,
                          GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        note = f"Officers free to post (Main HQ staff).  {COMMAND_CHANGE_AP} AP" + (
            f", replacing costs {replace_ip} IP." if replace_ip else ".")
        self._text(note, (area.left, y), theme.PANEL_HEADER, width=area.width)
        widths = [font_w * 11, area.width - font_w * 11 - font_w * 37 - 14, font_w * 12, font_w * 12, font_w * 6,
                  font_w * 7]
        list_area = pygame.Rect(area.left, y + line_h + 2, area.width, area.bottom - y - line_h - 2)
        self._list(list_area, "building_candidates", ["", "Officer", "Rank", "Faction", "Army", "You"], widths, rows,
                   ["left", "left", "left", "left", "right", "right"])

    # --- Ranks and commissions (Officers tab) ---------------------------------------

    def _draw_ranks(self, area, groups):
        """Every rank, highest first: what it may command and how many hold it."""
        font_w = self.graphics.ui_font.size("0")[0]
        counts = {rank: len(people) for rank, people in groups}
        limits = dict((rank, limit) for limit, rank in RANK_FOR_MEN)
        rows = []
        previous = None
        for rank in range(len(RANKS) - 1, -1, -1):
            limit = limits.get(rank)
            commands = f"up to {limit:,} men" if limit is not None else f"over {RANK_FOR_MEN[-1][0]:,} men"
            mine = rank == getattr(self.player(), "rank", None)
            rows.append(([RANKS[rank] + ("  (you)" if mine else ""), commands, str(counts.get(rank, 0))],
                         [theme.PANEL_HEADER if mine else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT],
                         None))
        rows.append((["Cadet (academy)", "no command", str(counts.get(None, 0))],
                     [theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT], None))
        widths = [area.width - font_w * 26 - 14, font_w * 18, font_w * 8]
        self._list(area, "ranks", ["Rank", "Commands", "Officers"], widths, rows, ["left", "left", "right"])

    def toggle_commissioning(self) -> None:
        self.commissioning = not self.commissioning
        self._scroll["commission"] = 0

    def commission(self, person_id) -> None:
        self.officer_message = self.simulation().commission(person_id, by=self.player())
        if self.officer_message[0]:
            self.officer_id = person_id
            self.commissioning = False

    def _draw_commission_list(self, area):
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font_w = self.graphics.ui_font.size("0")[0]
        people = [p for p in sim.people_manager.people_list[2:]
                  if p is not None and p.nation == player.nation and sim.can_commission(p, None)[0]]
        people.sort(key=lambda p: -self._army_key(p))
        widths = [font_w * 11, area.width - font_w * 11 - font_w * 37 - 14, font_w * 11, font_w * 13, font_w * 6,
                  font_w * 7]
        types = {2: "Engineer", 3: "Politician", 4: "Agitator", 5: "Notable", 0: "Spy"}
        rows = []
        for person in people:
            fac_label, fac_color = self._fac(person)
            opinion_text, opinion = self._op(person)

            def hook(row_rect, cols, person=person):
                x, w = cols[0]
                self._button(pygame.Rect(x, row_rect.top + 1, w - 6, row_rect.height - 2), f"Hire {COMMISSION_IP}",
                             lambda: self.commission(person.id), accent=ACTION_ACCENT,
                             enabled=player.influence_points >= COMMISSION_IP)

            rows.append(([None, f"{person.name} {person.familyName}", types.get(person.type, "-"),
                          fac_label, self._army(person), opinion_text],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, fac_color,
                          theme.PANEL_TEXT, GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT], hook))
        line_h = self.graphics.ui_font.get_linesize()
        self._text(f"People with no job you can commission as Lieutenants ({COMMISSION_IP} IP each). The officer corps "
                   f"will resent them ({COMMISSION_OPINION}).", (area.left, area.top), WARN, width=area.width)
        list_area = pygame.Rect(area.left, area.top + line_h + 6, area.width, area.height - line_h - 6)
        self._list(list_area, "commission", ["", "Person", "Now", "Faction", "Army", "You"], widths, rows,
                   ["left", "left", "left", "left", "right", "right"])

    # --- Unit officers (OOB tab) ----------------------------------------------

    def toggle_add_officer(self) -> None:
        self.adding_officer = not self.adding_officer
        self.choosing_commander = False
        self._scroll["unit_officers"] = 0

    def add_officer(self, person_id) -> None:
        self.message = self.simulation().add_officer(self.selected_id, person_id, by=self.player())

    def raise_from_ranks(self) -> None:
        ok, text, _person = self.simulation().raise_from_ranks(self.selected_id, by=self.player())
        self.message = (ok, text)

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
                            key=lambda p: -self._army_key(p))
            header = f"Main HQ staff free to post to {unit.name}"
            button_label, button_action = "Add", self.add_officer
        else:
            people = officers
            header = (f"Staff officers: {len(officers)}" if is_main
                      else f"Officers: {len(officers)} / {cap}")
            button_label, button_action = ("Remove", self.remove_officer) if not is_main else (None, None)
        self._text(header, (area.left, area.top), theme.PANEL_HEADER, width=area.width - 300)
        can_raise, why = sim.can_raise_from_ranks(unit, player)
        rise = pygame.Rect(area.right - 300, area.top - 2, 170, line_h + 4)
        self._button(rise, f"From the ranks ({RANKS_RISE_IP} IP)", self.raise_from_ranks,
                     accent=ACTION_ACCENT, enabled=can_raise)
        if rise.collidepoint(pygame.mouse.get_pos()):
            self._text(why or f"A veteran sergeant becomes a Lieutenant (1 officer per {OFFICER_MEN} men): "
                       "costs a soldier, and academy officers sneer.",
                       (area.left, area.bottom - line_h), theme.PANEL_TEXT_DIM, width=area.width)
        if not is_main:
            full = cap is not None and len(officers) >= cap
            toggle = pygame.Rect(area.right - 124, area.top - 2, 120, line_h + 4)
            self._button(toggle, "Back" if self.adding_officer else "Add officer", self.toggle_add_officer,
                         accent=MOVE_ACCENT, enabled=self.adding_officer or not full)
        widths = [font_w * 9, area.width - font_w * 9 - font_w * 33 - 14, font_w * 12, font_w * 14, font_w * 7]
        rows = []
        for person in people:
            fac_label, fac_color = self._fac(person)

            def hook(row_rect, cols, person=person):
                x, w = cols[0]
                if button_label:
                    self._button(pygame.Rect(x, row_rect.top + 1, w - 6, row_rect.height - 2), button_label,
                                 lambda: button_action(person.id), accent=ACTION_ACCENT)
                name_x, name_w = cols[1]
                self._buttons.append((pygame.Rect(name_x, row_rect.top, name_w, row_rect.height),
                                      lambda: self.select_officer(person.id)))

            rows.append(([None, f"{person.name} {person.familyName}", rank_short(person.rank),
                          fac_label, self._army(person)],
                         [None, theme.PANEL_TEXT, theme.PANEL_TEXT_DIM,
                          fac_color, theme.PANEL_TEXT], hook))
        list_area = pygame.Rect(area.left, area.top + line_h + 8, area.width, area.height - line_h - 8)
        self._list(list_area, "unit_officers", ["", "Officer (click for details)", "Rank", "Faction", "Army"],
                   widths, rows, ["left", "left", "left", "left", "right"])

    # --- Entry points -------------------------------------------------------

    # --- Coup tab ------------------------------------------------------------------

    def coup_open(self):
        """The Coup tab opens only for a player without the War ministry (or with a coup on)."""
        sim = self.simulation()
        if sim is None or not hasattr(sim, "coup_refusal"):
            return False
        state = sim.coup_state()
        return bool(state) or not sim.holds_war_ministry()

    def coup_approach(self, person_id, promise) -> None:
        sim = self.simulation()
        with sim.state_lock:
            self.coup_message = sim.approach_conspirator(person_id, promise)

    def coup_goal(self, goal) -> None:
        sim = self.simulation()
        with sim.state_lock:
            self.coup_message = sim.set_coup_goal(goal)

    def coup_fire(self) -> None:
        self.coup_message = self.simulation().fire_coup()

    def coup_objective(self, key) -> None:
        sim = self.simulation()
        with sim.state_lock:
            self.coup_message = sim.toggle_coup_objective(key)

    def coup_give_up(self) -> None:
        sim = self.simulation()
        with sim.state_lock:
            self.coup_message = sim.give_up_plot()

    def coup_send(self, unit_id, site_name) -> None:
        sim = self.simulation()
        with sim.state_lock:
            self.coup_message = sim.assign_coup_unit(unit_id, site_name)

    def _draw_coup_street_list(self, list_rect):
        """During the strike: our units in the capital and the place each goes for."""
        sim = self.simulation()
        font = self.graphics.ui_font
        units = sim.coup_street_units()
        held = sim.coup_capital_held()
        plan = sim.coup_street_plan() if held else {}
        if self.coup_unit_pick not in {u.id for u in units}:
            self.coup_unit_pick = units[0].id if units else None
        font_w = font.size("0")[0]
        widths = [0, font_w * 8, font_w * 30]
        box = self._box(list_rect, f"Our units in the capital - {sum(int(u.soldiers) for u in units):,} men")
        widths[0] = box.width - widths[1] - widths[2] - 14
        rows = []
        for unit in units:
            selected = unit.id == self.coup_unit_pick
            target, by_player = plan.get(unit.id, (None, False))
            if not held:
                order, color = "fighting for the capital", WARN
            elif target is None:
                order, color = "nothing left to take", theme.PANEL_TEXT_DIM
            else:
                order = f"{target}" + ("" if by_player else " (own choice)")
                color = theme.PANEL_HEADER if by_player else theme.PANEL_TEXT

            def hook(row_rect, cols, unit=unit, selected=selected):
                if selected:
                    pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                self._buttons.append((row_rect, lambda: setattr(self, "coup_unit_pick", unit.id)))

            rows.append(([unit.name, f"{int(unit.soldiers):,}", order],
                         [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT, color], hook))
        self._list(box, "coup_street", ["Unit", "Men", "Goes for"], widths, rows, ["left", "right", "left"])

    def _draw_coup_street_card(self, card_rect, plan, held):
        sim = self.simulation()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        area = self._box(card_rect, "Unit")
        unit = next((u for u in sim.coup_street_units() if u.id == self.coup_unit_pick), None)
        if unit is None:
            self._text("None of our units is in the capital.", (area.left, area.top), theme.PANEL_TEXT_DIM)
            return
        self._text(unit.name, (area.left, area.top), font=self.title_font)
        y = area.top + self.title_font.get_linesize() + 4
        leader = self._person(getattr(unit, "leader_id", 0) or 0)
        if leader is not None:
            self._text(PersonLink(self._name(leader), leader.id), (area.left, y))
            y += line_h
        self._text(f"{int(unit.soldiers):,} men", (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h
        if not held:
            self._text("The garrison still holds the capital: this unit fights in the battle there.",
                       (area.left, y), WARN, width=area.width)
            return
        target, by_player = plan.get(unit.id, (None, False))
        text = (f"Goes for the {target}" + (" (your order)." if by_player else " (its commander's choice).")
                if target else "Nothing left to take.")
        self._text(text, (area.left, y), theme.PANEL_TEXT, width=area.width)
        y += line_h + 6
        label = "Let the commander choose"
        w = font.size(label)[0] + 24
        self._button(pygame.Rect(area.left, y, w, line_h + 2), label, lambda: self.coup_send(unit.id, None),
                     accent=TAB_ACCENT, enabled=by_player)

    def _draw_coup_tab(self, inner):
        from coups import COUP_AP, COUP_HOURS, COUP_WIN, GOALS, OBJECTIVE_ORDER, OBJECTIVES, PROMISES
        sim = self.simulation()
        politics = sim.politics
        player = self.player()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 4
        pad = 12
        state = sim.coup_state() or {}
        striking = state.get("phase") in ("striking", "revolt")
        members = {int(k): v for k, v in state.get("members", {}).items()}
        refused = {pid for pid in state.get("refused", [])
                   if sim._refused_terms(state, pid) == sim._coup_terms(state)}   # new terms: ask again
        why = sim.coup_refusal()

        list_rect = pygame.Rect(inner.left, inner.top, int(inner.width * 0.56), inner.height)
        right = pygame.Rect(list_rect.right + pad, inner.top, inner.right - list_rect.right - pad, inner.height)
        plot_rect = pygame.Rect(right.left, right.top, right.width, line_h * 21 + 48)
        card_rect = pygame.Rect(right.left, plot_rect.bottom + pad, right.width, right.bottom - plot_rect.bottom - pad)

        if striking:
            self._draw_coup_street_list(list_rect)
        else:
            everyone = sim.coup_candidates()
            is_navy = lambda post: not hasattr(post, "soldiers") or bool(getattr(post, "naval_hq", None))
            candidates = [(p, post) for p, post in everyone
                          if self.coup_filter == "all" or (self.coup_filter == "navy") == is_navy(post)]
            x = list_rect.left
            for key, label in (("all", "All"), ("army", "Army"), ("navy", "Navy")):
                count = sum(1 for _, post in everyone if key == "all" or (key == "navy") == is_navy(post))
                text = f"{label} ({count})"
                w = font.size(text)[0] + 20
                self._button(pygame.Rect(x, list_rect.top, w, line_h), text, lambda k=key: setattr(self, "coup_filter", k),
                             accent=TAB_ON if self.coup_filter == key else TAB_ACCENT)
                x += w + 6
            list_rect = pygame.Rect(list_rect.left, list_rect.top + line_h + 6, list_rect.width, list_rect.height - line_h - 6)
            if self.coup_pick not in {p.id for p, _ in candidates}:
                self.coup_pick = candidates[0][0].id if candidates else None
            font_w = font.size("0")[0]
            widths = [font_w * 22, 0, font_w * 8, font_w * 6, font_w * 6, font_w * 6, font_w * 8]
            list_box = self._box(list_rect, f"Commanders - {len(members)} with you")
            widths[1] = list_box.width - sum(w for i, w in enumerate(widths) if i != 1) - 14
            rows = []
            for person, unit in candidates:
                selected = person.id == self.coup_pick
                opinion_text, opinion = self._op(person)
                if person.id in members:
                    status, color = "With us", GOOD
                elif person.id in refused:
                    status, color = "Refused", BAD
                else:
                    chance, _ = sim.coup_join_chance(person)
                    status, color = f"{chance:.0%}", WARN

                def hook(row_rect, cols, person=person, selected=selected):
                    if selected:
                        pygame.draw.rect(self.graphics.screen, SELECTED_ROW, row_rect, 1)
                    self._buttons.append((row_rect, lambda: setattr(self, "coup_pick", person.id)))

                post_name = unit.name if hasattr(unit, "soldiers") else f"Ship: {unit.name}"
                rows.append(([self._name(person), post_name, f"{sim.coup_candidate_men(unit):,}",
                              self._view(person, person.loyalty, "loyalty"),
                              self._view(person, person.workethic, "work_ethic"), opinion_text, status],
                             [theme.PANEL_HEADER if selected else theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT,
                              theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD if opinion > 0 else BAD if opinion < 0 else theme.PANEL_TEXT,
                              color], hook))
            self._list(list_box, "coup", ["Commander", "Unit", "Men", "Loyal", "Work", "You", "Joins"], widths, rows,
                       ["left", "left", "right", "right", "right", "right", "right"])

        # The plot.
        area = self._box(plot_rect, "The plot")
        y = area.top
        if why:
            self._text(why, (area.left, y), BAD, width=area.width)
            y += line_h
        goal = state.get("goal", "short")
        x = area.left
        for key in ("short", "long"):
            label = "Short coup" if key == "short" else "Long coup"
            w = font.size(label)[0] + 24
            self._button(pygame.Rect(x, y, w, line_h), label, lambda k=key: self.coup_goal(k),
                         accent=TAB_ON if goal == key else TAB_ACCENT, enabled=not why and not striking)
            x += w + 6
        y += line_h + 4
        self._text(GOALS[goal] + ".", (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h
        self._text("Loyal, hard-working officers want a short coup; disloyal or idle ones a long one.",
                   (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h + 4
        chosen = set(state.get("objectives", []))
        self._text("Objectives (each wins some over and puts others off):", (area.left, y), theme.PANEL_TEXT_DIM,
                   width=area.width)
        y += line_h
        x = area.left
        for key in OBJECTIVE_ORDER:
            label = OBJECTIVES[key][0]
            w = font.size(label)[0] + 20
            if x + w > area.right:
                x = area.left
                y += line_h + 4
            self._button(pygame.Rect(x, y, w, line_h), label, lambda k=key: self.coup_objective(k),
                         accent=TAB_ON if key in chosen else TAB_ACCENT, enabled=not why and not striking)
            x += w + 6
        y += line_h + 8
        ours, total, share = sim.coup_forces()
        points = sim.coup_points()
        win_color = GOOD if points["total"] >= COUP_WIN else WARN
        navy_text = f", navy {points['navy']:.0f}" if points["coastal"] else ""
        if striking:
            self._text(f"Coup points {points['total']:.0f} of {COUP_WIN}: army {points['army']:.0f} "
                       f"({ours:,} of {total:,} men){navy_text}, capital {points['capital']:.0f}, "
                       f"places {points['sites']:.0f}", (area.left, y), win_color, width=area.width)
        else:
            sure, expected, _ = sim.coup_odds_summary()
            ours_cap, loyal_cap = sim.coup_capital_odds()
            self._text(f"Expected coup points {points['total']:.0f} of {COUP_WIN}: army {points['army']:.0f}"
                       f"{navy_text}, capital {points['capital']:.0f}, places {points['sites']:.0f}",
                       (area.left, y), win_color, width=area.width)
            y += line_h
            self._text(f"In the capital about {ours_cap:,.0f} of our men against {loyal_cap:,.0f} loyal: "
                       + ("we should take it, then its places." if ours_cap > loyal_cap
                          else "its garrison would hold it, and the places with it."),
                       (area.left, y), GOOD if ours_cap > loyal_cap else BAD, width=area.width)
            y += line_h
            self._text(f"Men: {sure:,} sure, about {expected:,} expected of {total:,} ({share:.0%}). "
                       f"Units under a unit that goes over follow it by chance"
                       + ("; ships follow their admiral." if points["coastal"] else "."),
                       (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h
        tag = state.get("nation") or politics.country_of(sim.player_nation)
        held_sites = set(state.get("sites_held", [])) if striking else set()
        sites = sim.coup_sites(tag)
        self._text("Places in the capital (points):", (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h
        col_w = area.width // 2
        held_capital = striking and sim.coup_capital_held()
        plan = sim.coup_street_plan() if held_capital else {}
        sent = {}
        for unit in sim.coup_street_units() if held_capital else []:
            if unit.id in plan:
                sent[plan[unit.id][0]] = sent.get(plan[unit.id][0], 0) + int(unit.soldiers)
        picked = self.coup_unit_pick if held_capital else None
        for i, site in enumerate(sites):
            ours_site = site["name"] in held_sites
            color = GOOD if ours_site else theme.PANEL_TEXT if striking else theme.PANEL_TEXT_DIM
            text = f"{site['name']} {site['value']:.0f}" + (" - ours" if ours_site else f", guard {site['guard']}")
            if sent.get(site["name"]):
                text = f"{site['name']} {site['value']:.0f}: {sent[site['name']]:,} vs {site['guard']}" + (
                    " - ours" if ours_site else "")
            pos = pygame.Rect(area.left + (i % 2) * col_w, y + (i // 2) * line_h, col_w - 6, line_h - 2)
            if picked is not None:
                text = self.graphics._fit_text_with_font(font, text, pos.width - 14)
                self._button(pos, text, lambda n=site["name"], u=picked: self.coup_send(u, n),
                             accent=ACTION_ACCENT if ours_site else TAB_ACCENT)
            else:
                self._text(text, (pos.left, pos.top), color, width=pos.width)
        y += ((len(sites) + 1) // 2) * line_h + 4
        if striking and not held_capital and state.get("phase") == "striking":
            self._text("Take the capital first: once its garrison is beaten, send our units against the places.",
                       (area.left, y), WARN, width=area.width)
            y += line_h
        elif picked is not None:
            self._text("Click a place to send the unit picked on the left against it (or to hold it).",
                       (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
            y += line_h
        exposure = float(state.get("exposure", 0))
        self._text(f"Exposure {exposure:.0f}/100" + (" - the government is watching" if exposure >= 50 else ""),
                   (area.left, y), BAD if exposure >= 50 else theme.PANEL_TEXT, width=area.width)
        y += line_h
        capital = sim.capital_id(state.get("nation") or politics.country_of(sim.player_nation))
        if striking:
            hours = max(0, COUP_HOURS - (sim.tick_count - (state.get("fired_tick") or 0)))
            ours_here, loyal_here = sim._men_in_capital(tag, state.get("rebel"), capital) if capital is not None else (0, 0)
            text = ("A revolt: the civil war decides." if state["phase"] == "revolt"
                    else f"Striking: {hours} hours left. In the capital {ours_here:,} of our men, "
                         f"{loyal_here:,} loyal.")
            self._text(text, (area.left, y), WARN, width=area.width)
        else:
            fire_why = sim.coup_fire_refusal()
            label = "Strike!"
            w = font.size(label)[0] + 30
            self._button(pygame.Rect(area.left, y, w, line_h + 2), label, self.coup_fire, accent=CANCEL_ACCENT,
                         enabled=not fire_why)
            quit_label = "Give up the plot"
            quit_w = font.size(quit_label)[0] + 24
            self._button(pygame.Rect(area.right - quit_w, y, quit_w, line_h + 2), quit_label, self.coup_give_up,
                         accent=ACTION_ACCENT, enabled=bool(state) and state.get("phase") == "plotting")
            self._text(fire_why or f"{COUP_WIN} points in {COUP_HOURS} hours, or a revolt.", (area.left + w + 8, y + 2),
                       theme.PANEL_TEXT_DIM, width=area.width - w - quit_w - 16)
        y += line_h + 8
        if self.coup_message is not None:
            self._text(self.coup_message[1], (area.left, y), GOOD if self.coup_message[0] else BAD, width=area.width)

        if striking:
            self._draw_coup_street_card(card_rect, plan, held_capital)
            return

        # The commander picked.
        area = self._box(card_rect, "Commander")
        person = self._person(self.coup_pick)
        if person is None:
            self._text("No commanders to approach.", (area.left, area.top), theme.PANEL_TEXT_DIM)
            return
        self._text(PersonLink(self._name(person), person.id), (area.left, area.top), font=self.title_font)
        y = area.top + self.title_font.get_linesize() + 4
        fac_label, fac_color = self._fac(person)
        self._text(f"{fac_label}, {self._personality(person)}", (area.left, y), fac_color, width=area.width)
        y += line_h
        unit = sim._find_unit_by_id(person.Unit) if getattr(person, "Unit", 0) else None
        navy = getattr(sim, "navy", None)
        ship = navy.ship_of_person(person.id) if navy is not None and unit is None else None
        if ship is not None and person.id not in members and not striking:
            odds = sim.coup_ship_odds().get(ship.id, 0.0)
            self._text(f"Captain of the {ship.name} ({ship.displacement:,} t): it goes over with {odds:.0%} odds; "
                       f"in the plot, for sure.", (area.left, y), theme.PANEL_TEXT, width=area.width)
            y += line_h
        if unit is not None and person.id not in members and not striking:
            odds = sim.coup_follow_odds()
            follow, _ = sim.follow_chance(unit)
            if unit.id in odds:
                text = f"{unit.name} goes over with {odds[unit.id]:.0%} odds (follows its HQ at {follow:.0%})"
            else:
                text = f"{unit.name} would follow an HQ that goes over at {follow:.0%}"
            self._text(text, (area.left, y), theme.PANEL_TEXT, width=area.width)
            y += line_h
        if person.id in members:
            promise = PROMISES.get(members[person.id], PROMISES["none"])[0]
            self._text(f"With us. Promised: {promise.lower()}.", (area.left, y), GOOD, width=area.width)
            return
        if person.id in refused:
            self._text("Refused to join. Change the goal or the objectives to ask again.", (area.left, y), BAD,
                       width=area.width)
            return
        chance, reasons = sim.coup_join_chance(person)
        self._text(f"Would join: {chance:.0%}", (area.left, y), theme.PANEL_HEADER, width=area.width)
        y += line_h
        for label, value in reasons:
            if y > area.bottom - 2 * line_h - 10:
                break
            self._text(label, (area.left + 10, y), theme.PANEL_TEXT_DIM, width=area.width - 80)
            self._text(f"{value:+d}", (area.right - 60, y), GOOD if value > 0 else BAD if value < 0 else theme.PANEL_TEXT,
                       width=56, align="right")
            y += line_h
        y = max(y + 4, area.bottom - line_h - 6)
        x = area.left
        for key in ("none", "promotion", "ministry"):
            if key == "ministry" and goal != "long":
                continue
            label = "Approach" if key == "none" else f"Promise {PROMISES[key][0].lower()}"
            label += f" ({COUP_AP} AP)"
            w = font.size(label)[0] + 20
            self._button(pygame.Rect(x, y, w, line_h + 2), label, lambda k=key: self.coup_approach(person.id, k),
                         accent=ACTION_ACCENT, enabled=not why and not striking and player.action_points >= COUP_AP)
            x += w + 6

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
        coup_open = self.coup_open()
        if self.tab == "coup" and not coup_open:
            self.tab = "oob"
        for key, label in TABS:
            w = font.size(label)[0] + 24
            self._button(pygame.Rect(x, rect.top + 10, w, title.get_height()), label,
                         lambda k=key: self.set_tab(k), accent=TAB_ON if self.tab == key else TAB_ACCENT,
                         enabled=key != "coup" or coup_open)
            x += w + 6
        hint = (f"Action points {int(player.action_points)}, influence {int(player.influence_points)}.  "
                + {"oob": "Pick a unit, then change who leads it, its officers or whom it answers to.",
                   "officers": "Click an officer to act on them.",
                   "buildings": "Pick a quarters, fort or airbase and put an officer in command.",
                   "coup": "Win commanders over, then strike from the capital."}[self.tab])
        self._text(hint, (x + 10, rect.top + 14), theme.PANEL_TEXT_DIM, width=rect.right - 90 - x)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        if self.tab == "officers":
            self._draw_officers_tab(inner)
            return
        if self.tab == "buildings":
            self._draw_buildings_tab(inner)
            return
        if self.tab == "coup":
            self._draw_coup_tab(inner)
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
