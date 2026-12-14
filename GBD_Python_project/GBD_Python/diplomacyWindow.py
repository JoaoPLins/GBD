"""Diplomacy window (D).

Left: every nation and its class (major power, small nation, state of a major, rebels).
Right, top: the influence index of the small nation picked on the left (your own by default):
which major backs which faction, and for each major a bar of its pressure to intervene
(influence, then the crisis on top) against the threshold where it goes in.
Right, bottom: your wars, with each side's morale and strength and who holds diplomacy
(the government, unless your faction leads your party). Sue for peace; if they agree to
talk, pick the terms and see what the deal is worth against what they'd give before you
propose it. A counter-offer to an AI's peace offer opens the talks with their terms ticked.
"Ask ... for arms" requests rifles and ammo from the major backing your side.
"""
import pygame

import uiTheme as theme
import diplomacy
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, BAD, WARN

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
INFLUENCE_COLOR = (51, 140, 237)
CRISIS_COLOR = (231, 102, 36)
THRESHOLD_COLOR = (236, 200, 96)
CLASS_NAMES = {diplomacy.MAJOR: "Major power", diplomacy.MINOR: "Small nation"}


def _color(text, default=(160, 160, 160)):
    try:
        return tuple(int(c) for c in str(text).strip("() ").split(","))[:3]
    except (TypeError, ValueError):
        return default


class DiplomacyWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.nation_tag = None       # the nation picked on the left
        self.war_id = None
        self.terms = []              # terms ticked in the talks
        self.message = ""
        self._counter_loaded = None  # the counter-offer whose terms are already ticked
        self.aid_message = ""

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def manager(self):
        sim = self.simulation()
        return getattr(sim, "diplomacy", None) if sim is not None else None

    def player_root(self):
        sim = self.simulation()
        return sim._get_root_nation_tag(self.graphics.player_nation_tag) if sim is not None else None

    def wars(self):
        sim = self.simulation()
        root = self.player_root()
        if sim is None or not root:
            return []
        return sorted((w for w in sim.wars if w.active and w.sides_of(root) is not None), key=lambda w: -w.id)

    def nations(self):
        sim = self.simulation()
        nations = sim.nation_manager.get_all_nations() if sim is not None else []
        return [n for n in nations if n.type != "rebel" or any(w.active and w.sides_of(n.tag) for w in sim.wars)]

    def class_label(self, nation):
        if nation.type == "rebel":
            return f"Rebels in {nation.extra.get('rebel_of', '?')}"
        if nation.parent:
            return f"State of {nation.parent}"
        if getattr(nation, "offmap", False):
            return "Foreign power (off the map)"
        return CLASS_NAMES.get(self.manager().nation_class(nation.tag), "Small nation")

    # --- Actions -------------------------------------------------------------

    def pick_nation(self, tag):
        self.nation_tag = tag

    def pick_war(self, war_id):
        self.war_id = war_id
        self.terms = []
        self.message = ""

    def sue(self, war):
        ok, text = self.manager().sue_for_peace(war, self.player_root())
        self.message = text
        self.terms = []

    def toggle_term(self, war, key):
        if key in self.terms:
            self.terms.remove(key)
        elif self.manager().term_allowed(war, key, self.terms):
            self.terms.append(key)
        self.terms = [t for t in self.terms if self.manager().term_allowed(war, t, [o for o in self.terms if o != t])]

    def propose(self, war):
        ok, text = self.manager().propose(war, self.player_root(), list(self.terms))
        self.message = text
        self.terms = []

    def leave_talks(self, war):
        self.manager().leave_talks(war)
        self.message = "You leave the talks."
        self.terms = []

    def ask_aid(self, war):
        sim = self.simulation()
        with sim.state_lock:
            _, self.aid_message = self.manager().request_aid(war, self.player_root())

    def open_for_war(self, war_id):
        """Open on a war (the counter-offer path from the event popup)."""
        if not self.open:
            self.toggle()
        self.war_id = war_id
        self.message = ""

    # --- Drawing -------------------------------------------------------------

    def draw_open_button(self) -> None:
        """"Diplomacy" button beside the "War" one."""
        previous = getattr(self.graphics, "war_window", None)
        anchor = previous.open_button_rect if previous is not None else None
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("Diplomacy (D)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Diplomacy (D)", font,
                          accent=TAB_ON if self.open else TAB_ACCENT)

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        sim = self.simulation()
        manager = self.manager()
        if sim is None or manager is None:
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

        title = self.title_font.render("Diplomacy", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)
        if self.message:
            self._text(self.message, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                       width=quit_rect.left - rect.left - 50 - title.get_width())

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        left_w = int(inner.width * 0.30)
        if self.nation_tag is None or manager._nation(self.nation_tag) is None:
            self.nation_tag = manager.home_of(self.graphics.player_nation_tag)
        self._draw_nations(pygame.Rect(inner.left, inner.top, left_w, inner.height), manager)
        right = pygame.Rect(inner.left + left_w + pad, inner.top, inner.width - left_w - pad, inner.height)
        top_h = int(right.height * 0.48)
        self._draw_influence(pygame.Rect(right.left, right.top, right.width, top_h), manager)
        self._draw_wars(pygame.Rect(right.left, right.top + top_h + pad, right.width, right.height - top_h - pad),
                        manager)

    def _draw_nations(self, rect, manager):
        area = self._box(rect, "Nations")
        widths = [int(area.width * 0.18), int(area.width * 0.42)]
        widths.append(area.width - sum(widths))
        mine = self.player_root()
        rows = []
        for nation in sorted(self.nations(), key=lambda n: (manager.nation_class(n.tag) != diplomacy.MAJOR,
                                                              n.type == "rebel", bool(n.parent), n.tag)):
            picked = nation.tag == self.nation_tag
            color = THRESHOLD_COLOR if picked else (GOOD if nation.tag == mine else theme.PANEL_TEXT)

            def hook(row_rect, cols, tag=nation.tag):
                self._buttons.append((row_rect, lambda: self.pick_nation(tag)))

            rows.append(([nation.tag, nation.name, self.class_label(nation)],
                         [color, color, theme.PANEL_TEXT_DIM], hook))
        self._list(area, "nations", ["Tag", "Nation", "Class"], widths, rows)

    def _draw_influence(self, rect, manager):
        sim = self.simulation()
        tag = self.nation_tag
        nation = manager._nation(tag)
        area = self._box(rect, f"Influence index: {getattr(nation, 'name', tag)}")
        line_h = self.graphics.ui_font.get_linesize()
        if manager.is_major(tag):
            backs = [(e["nation"], e) for e in manager.influence if e["major"] == tag]
            self._text(f"{nation.name} is a major power.", (area.left, area.top), theme.PANEL_TEXT)
            y = area.top + line_h + 6
            for minor, entry in backs:
                factions = ", ".join(sim.politics.faction(f).name for f in entry["backs"] if sim.politics.faction(f))
                value, _ = manager.pressure(entry)
                self._text(f"In {minor}: backs {factions or 'nobody'}; influence {entry['influence']:.0f}, "
                           f"pressure {value:.0f} of {entry['threshold']:.0f}", (area.left, y), theme.PANEL_TEXT_DIM,
                           width=area.width)
                y += line_h + 4
            if not backs:
                self._text("It backs nobody in the small nations yet.", (area.left, y), theme.PANEL_TEXT_DIM)
            return
        entries = manager.entries(tag)
        if not entries:
            text = (f"Part of {nation.parent}: its foreign policy is {nation.parent}'s." if getattr(nation, "parent", None)
                    else "No major power has a stake here.")
            self._text(text, (area.left, area.top), theme.PANEL_TEXT_DIM)
            return

        # Factions and who backs them.
        politics = sim.politics
        state = politics.nation_politics(tag)
        factions = [f for f in politics.factions.values() if state is not None and f.party in state.parties]
        y = area.top
        self._text("Faction", (area.left, y), theme.PANEL_HEADER)
        col2, col3 = area.left + int(area.width * 0.32), area.left + int(area.width * 0.62)
        self._text("Party", (col2, y), theme.PANEL_HEADER)
        self._text("Power / backed by", (col3, y), theme.PANEL_HEADER)
        y += line_h + 4
        for faction in factions:
            pygame.draw.rect(self.graphics.screen, tuple(faction.color[:3]), (area.left, y + 3, 10, line_h - 6))
            self._text(faction.name, (area.left + 16, y), theme.PANEL_TEXT, width=col2 - area.left - 20)
            party = politics.party(faction.party)
            self._text(getattr(party, "short", ""), (col2, y), theme.PANEL_TEXT_DIM, width=col3 - col2 - 6)
            backer = manager.backer_of(faction.id)
            share = politics.faction_share(faction.id) * 100
            self._text(f"{share:.0f}%  " + (f"backed by {backer}" if backer else "-"), (col3, y),
                       WARN if backer else theme.PANEL_TEXT_DIM, width=area.right - col3)
            y += line_h + 2

        # Pressure to intervene, one bar per major.
        y += 8
        war = manager.war_in(tag)
        for entry in entries:
            value, parts = manager.pressure(entry)
            major = manager._nation(entry["major"])
            backs = ", ".join(politics.faction(f).name for f in entry["backs"] if politics.faction(f))
            if entry["intervened"] is not None:
                status, color = "has intervened", BAD
            elif war is None:
                status, color = "intervenes only in a war", theme.PANEL_TEXT_DIM
            else:
                status, color = f"intervenes at {entry['threshold']:.0f}", WARN
            self._text(f"{getattr(major, 'name', entry['major'])} (backs {backs})", (area.left, y), theme.PANEL_TEXT)
            self._text(f"pressure {value:.0f}: {status}", (area.left, y), color, width=area.width, align="right")
            y += line_h + 2
            self._pressure_bar(pygame.Rect(area.left, y, area.width, 14), entry, parts)
            y += 18
            why = "  ".join(f"{name} {amount:+.0f}" for name, amount in parts)
            self._text(why, (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
            y += line_h + 8
            if y > area.bottom - line_h:
                break

    def _pressure_bar(self, bar, entry, parts):
        screen = self.graphics.screen
        pygame.draw.rect(screen, theme.PANEL_EDGE_DARK, bar)
        influence = parts[0][1]
        crisis = sum(v for _, v in parts[1:])
        w_inf = int(bar.width * min(100, influence) / 100)
        pygame.draw.rect(screen, INFLUENCE_COLOR, (bar.left, bar.top, w_inf, bar.height))
        w_crisis = int(bar.width * min(100 - min(100, influence), crisis) / 100)
        if w_crisis > 0:
            pygame.draw.rect(screen, CRISIS_COLOR, (bar.left + w_inf, bar.top, w_crisis, bar.height))
        x = bar.left + int(bar.width * entry["threshold"] / 100)
        pygame.draw.line(screen, THRESHOLD_COLOR, (x, bar.top - 3), (x, bar.bottom + 2), 3)

    def _draw_wars(self, rect, manager):
        wars = self.wars()
        area = self._box(rect, "Wars and peace")
        line_h = self.graphics.ui_font.get_linesize()
        if not wars:
            self._text("Your nation is at peace.", (area.left, area.top), theme.PANEL_TEXT_DIM)
            treaties = manager.treaties[-3:]
            y = area.top + line_h + 8
            for date, name, terms, text in reversed(treaties):
                self._text(f"{date}: {text}", (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
                y += line_h + 4
            return
        if self.war_id not in {w.id for w in wars}:
            self.war_id = wars[0].id         # first look: keep what the talks already say
        x = area.left
        font = self.graphics.ui_font
        for war in wars:
            w = min(220, font.size(war.name)[0] + 24)
            self._button(pygame.Rect(x, area.top, w, line_h + 6), war.name, lambda i=war.id: self.pick_war(i),
                         accent=TAB_ON if war.id == self.war_id else TAB_ACCENT)
            x += w + 6
        war = next(w for w in wars if w.id == self.war_id)
        root = self.player_root()
        ours, theirs = war.sides_of(root)
        score, parts = manager.war_score(war, ours)
        y = area.top + line_h + 14
        self._text(f"{', '.join(ours)} against {', '.join(theirs)}  -  {manager.months_at_war(war)} months",
                   (area.left, y), theme.PANEL_TEXT)
        self._text(f"War score {score:+d}", (area.left, y), GOOD if score > 0 else BAD if score < 0 else theme.PANEL_TEXT,
                   width=area.width, align="right")
        y += line_h + 2
        self._text("  ".join(f"{name} {v:+d}" for name, v in parts), (area.left, y), theme.PANEL_TEXT_DIM,
                   width=area.width)
        y += line_h + 2
        morale_ours, ratio = manager.position(war, root)
        morale_theirs = manager.side_morale(theirs)
        self._text(f"Morale {morale_ours:.0f} against {morale_theirs:.0f}  -  {ratio:.2f} of our men for each of theirs",
                   (area.left, y), theme.PANEL_TEXT_DIM, width=area.width)
        y += line_h + 2
        controls, why_control = manager.player_controls()
        self._text(why_control, (area.left, y), theme.PANEL_TEXT if controls else theme.PANEL_HEADER, width=area.width)
        y += line_h + 10

        talking = manager.talks.get(war.id) == root
        if not talking:
            ok, why = manager.can_sue(war, root)
            self._button(pygame.Rect(area.left, y, 160, line_h + 8), "Sue for peace", lambda: self.sue(war),
                         accent=TAB_ON, enabled=ok)
            if why:
                self._text(why, (area.left + 172, y + 4), theme.PANEL_TEXT_DIM)
            y += line_h + 14
            aid_ok, aid_why, entry = manager.can_request_aid(war, root)
            if entry is not None:
                major = getattr(manager._nation(entry["major"]), "name", entry["major"])
                label = f"Ask {major} for arms"
                self._button(pygame.Rect(area.left, y, font.size(label)[0] + 28, line_h + 8), label,
                             lambda: self.ask_aid(war), accent=TAB_ON, enabled=aid_ok)
                note = self.aid_message or aid_why
                self._text(note, (area.left + font.size(label)[0] + 40, y + 4), theme.PANEL_TEXT_DIM,
                           width=area.width - font.size(label)[0] - 40)
            elif aid_why and aid_why != "A major power arms itself.":
                self._text(aid_why, (area.left, y + 4), theme.PANEL_TEXT_DIM)
            return

        counter = manager.counters.get(war.id)
        if counter is not None and self._counter_loaded != (war.id, id(counter)):
            self._counter_loaded = (war.id, id(counter))
            self.terms = list(counter["terms"])
        if counter is not None:
            sender = getattr(manager._nation(counter["from"]), "name", counter["from"])
            self._text(f"Counter-offer to {sender}: they offered {manager.terms_label(counter['terms'])} "
                       f"(worth {counter['value']:+d} to us).", (area.left, y), theme.PANEL_HEADER, width=area.width)
            y += line_h + 4

        self._text("Terms", (area.left, y), theme.PANEL_HEADER)
        y += line_h + 4
        for key in manager.available_terms(war):
            ticked = key in self.terms
            allowed = ticked or manager.term_allowed(war, key, self.terms)
            box = pygame.Rect(area.left, y, line_h + 2, line_h + 2)
            self._button(box, "x" if ticked else "", lambda k=key: self.toggle_term(war, k),
                         accent=TAB_ON if ticked else TAB_ACCENT, enabled=allowed)
            value = manager.term_value(war, root, key, self.terms if ticked else self.terms + [key])
            label = diplomacy.TERMS[key]["label"]
            self._text(f"{label}  ({value:+d})", (box.right + 8, y + 1),
                       theme.PANEL_TEXT if allowed else theme.PANEL_TEXT_DIM)
            self._text(diplomacy.TERMS[key]["text"], (area.left + int(area.width * 0.38), y + 1),
                       theme.PANEL_TEXT_DIM, width=int(area.width * 0.62))
            y += line_h + 6

        accept, value, limit = manager.deal(war, root, self.terms)
        y += 4
        verdict = "They would accept." if accept else "They would refuse."
        self._text(f"Deal worth {value:+d} to us; they'd give up to {limit:+d}. {verdict}", (area.left, y),
                   GOOD if accept else BAD, width=area.width)
        y += line_h + 8
        self._button(pygame.Rect(area.left, y, 140, line_h + 8), "Propose peace", lambda: self.propose(war),
                     accent=TAB_ON)
        self._button(pygame.Rect(area.left + 150, y, 120, line_h + 8), "Leave talks", lambda: self.leave_talks(war),
                     accent=CANCEL_ACCENT)
