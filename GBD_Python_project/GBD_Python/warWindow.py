"""War window (W): the wars the player's nation is in.

For the war picked at the top: both sides side by side (nations, units and soldiers under
arms, provinces held, men killed and taken prisoner, prisoners held, units wiped out or
surrendered, battles won), a bar of the soldiers each side has, and every battle of the war
with its date, length, losses and result. Ongoing battles come last, marked as such.
"Give a speech" raises your nation's morale for a while (action points and influence).
"""
import pygame

import morale
import uiTheme as theme
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, BAD

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
SIDE_COLORS = ((51, 140, 237), (231, 102, 36))   # same validated pair as the HQ pie


class WarWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.war_id = None
        self.message = ""

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def wars(self):
        """Wars the player's nation is in: active ones first."""
        sim = self.simulation()
        tag = self.graphics.player_nation_tag
        if sim is None or not tag:
            return []
        root = sim._get_root_nation_tag(tag)
        mine = [w for w in sim.wars if w.sides_of(root) is not None]
        return sorted(mine, key=lambda w: (not w.active, -w.id))

    def speech(self):
        sim = self.simulation()
        player = sim.people_manager.get_player() if sim is not None else None
        if player is None or getattr(sim, "morale", None) is None:
            return
        with sim.state_lock:
            _, self.message = sim.morale.speech(player)

    def select(self, war_id):
        self.war_id = war_id
        self._scroll["battles"] = 0

    # --- Numbers --------------------------------------------------------------

    def side_stats(self, war, side_tags, enemy_tags):
        sim = self.simulation()
        combat = sim.combat
        root = sim._get_root_nation_tag
        side_tags, enemy_tags = set(side_tags), set(enemy_tags)
        units = [u for u in sim._all_units() if root(u.nation) in side_tags and getattr(u, "soldiers", 0) > 0]
        stats = combat.war_stats[war.id]
        battles = combat.battles_of_war(war.id)
        won = sum(1 for b in battles if not b.active and b.winner is not None and b.tags[b.winner] in side_tags)
        provinces = sum(1 for p in sim.game_map.provinceObjects
                        if not p.iswater and root(getattr(p, "controller", None)) in side_tags)
        held = sum(n for captor in side_tags for origin, n in combat.prisoners.get(captor, {}).items()
                   if origin in enemy_tags)
        return {
            "nations": ", ".join(sorted(side_tags)),
            "units": len(units),
            "soldiers": sum(int(u.soldiers) for u in units),
            "provinces": provinces,
            "killed": sum(stats["killed"].get(t, 0) for t in side_tags),
            "captured": sum(stats["captured"].get(t, 0) for t in side_tags),
            "held": held,
            "destroyed": sum(stats["destroyed"].get(t, 0) for t in side_tags),
            "surrendered": sum(stats["surrendered"].get(t, 0) for t in side_tags),
            "trains": sum(stats.get("trains", {}).get(t, 0) for t in side_tags),
            "won": won,
            "morale": round(sim.morale.national(next(iter(side_tags)))) if getattr(sim, "morale", None) and side_tags else 0,
        }

    # --- Drawing --------------------------------------------------------------

    def draw_open_button(self) -> None:
        """"War" button beside the "HQ" one."""
        previous = getattr(self.graphics, "hq_window", None)
        anchor = previous.open_button_rect if previous is not None else None
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("War (W)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "War (W)", font,
                          accent=(126, 104, 52) if self.open else (70, 84, 104))

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        sim = self.simulation()
        if sim is None or getattr(sim, "combat", None) is None:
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

        title = self.title_font.render("War", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)
        speech_rect = quit_rect.move(-150, 0)
        speech_rect.width = 140
        player = sim.people_manager.get_player()
        if getattr(sim, "morale", None) is not None and player is not None:
            ok, why = sim.morale.can_speak(player)
            self._button(speech_rect, "Give a speech", self.speech, accent=TAB_ON, enabled=ok)
            note = self.message or why or (f"{morale.SPEECH_AP} AP, {morale.SPEECH_IP} influence: "
                                           f"morale +{sim.morale.speech_value(player):.0f}")
            note_w = self.graphics.ui_font.size(note)[0]
            self._text(note, (speech_rect.left - note_w - 10, speech_rect.top + 4), theme.PANEL_TEXT_DIM)

        wars = self.wars()
        font = self.graphics.ui_font
        x = rect.left + 30 + title.get_width()
        if not wars:
            self._text("Your nation is at peace.", (x, rect.top + 14), theme.PANEL_TEXT_DIM)
            return
        if self.war_id not in {w.id for w in wars}:
            self.war_id = wars[0].id
        for war in wars:
            label = war.name + ("" if war.active else " (over)")
            w = min(260, font.size(label)[0] + 24)
            if x + w > speech_rect.left - 260:
                break
            self._button(pygame.Rect(x, rect.top + 10, w, title.get_height()), label,
                         lambda i=war.id: self.select(i), accent=TAB_ON if war.id == self.war_id else TAB_ACCENT)
            x += w + 6
        war = next(w for w in wars if w.id == self.war_id)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        root = sim._get_root_nation_tag(self.graphics.player_nation_tag)
        ours, theirs = war.sides_of(root)
        a = self.side_stats(war, ours, theirs)
        b = self.side_stats(war, theirs, ours)

        top_h = int(inner.height * 0.46)
        summary = self._box(pygame.Rect(inner.left, inner.top, inner.width, top_h),
                            f"{war.name}  -  {'civil war' if war.kind == 'civil' else 'war'} since "
                            f"{war.started[2]} {war.started[1]}/{war.started[0]}" if war.started and war.started[0]
                            else war.name)
        self._draw_bar(summary, a, b)
        table = pygame.Rect(summary.left, summary.top + 40, summary.width, summary.height - 40)
        metric_w = int(table.width * 0.40)
        side_w = (table.width - metric_w) // 2
        rows = []
        for label, key, good_low in (
            ("Nations", "nations", None),
            ("Units in the field", "units", False),
            ("Soldiers under arms", "soldiers", False),
            ("Provinces held", "provinces", False),
            ("Battles won", "won", False),
            ("National morale", "morale", False),
            ("Men killed", "killed", True),
            ("Men taken prisoner", "captured", True),
            ("Prisoners held", "held", False),
            ("Units wiped out", "destroyed", True),
            ("Units surrendered", "surrendered", True),
            ("Trains captured", "trains", False),
        ):
            va, vb = a[key], b[key]
            colors = [theme.PANEL_TEXT, theme.PANEL_TEXT, theme.PANEL_TEXT]
            if good_low is not None and va != vb:
                better_a = (va < vb) if good_low else (va > vb)
                colors[1] = GOOD if better_a else BAD
            cells = [label, f"{va:,}" if isinstance(va, int) else va, f"{vb:,}" if isinstance(vb, int) else vb]
            rows.append((cells, colors, None))
        self._list(table, "summary", ["", f"Our side", f"Enemy"], [metric_w, side_w, side_w], rows,
                   ["left", "right", "right"])

        battles_rect = pygame.Rect(inner.left, inner.top + top_h + pad, inner.width, inner.height - top_h - pad)
        area = self._box(battles_rect, "Battles")
        widths_share = (0.26, 0.12, 0.08, 0.2, 0.2, 0.14)
        widths = [int(area.width * s) for s in widths_share]
        rows = []
        for battle in sorted(sim.combat.battles_of_war(war.id), key=lambda bt: (bt.active, -bt.id)):
            mine = "a" if battle.tags["a"] in ours else "b"
            other = "b" if mine == "a" else "a"
            if battle.active:
                result, color = "ongoing", theme.PANEL_HEADER
            elif battle.winner is None:
                result, color = "broken off", theme.PANEL_TEXT_DIM
            elif battle.winner == mine:
                result, color = "victory", GOOD
            else:
                result, color = "defeat", BAD
            cells = [battle.name, battle.started, f"{battle.hours} h",
                     f"{battle.killed[mine]:,} / {battle.side_losses[mine]:,}",
                     f"{battle.killed[other]:,} / {battle.side_losses[other]:,}", result]
            colors = [theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT,
                      theme.PANEL_TEXT, color]
            rows.append((cells, colors, None))
        self._list(area, "battles", ["Battle", "Began", "Length", "Ours: killed / lost", "Theirs: killed / lost",
                                     "Result"], widths, rows, ["left", "left", "right", "right", "right", "left"])

    def _draw_bar(self, area, a, b):
        """Soldiers under arms on each side, as one bar split in two."""
        screen = self.graphics.screen
        total = a["soldiers"] + b["soldiers"]
        bar = pygame.Rect(area.left, area.top + 4, area.width, 18)
        pygame.draw.rect(screen, theme.PANEL_EDGE_DARK, bar)
        if total > 0:
            left = pygame.Rect(bar.left, bar.top, int(bar.width * a["soldiers"] / total), bar.height)
            pygame.draw.rect(screen, SIDE_COLORS[0], left)
            right = pygame.Rect(left.right + 2, bar.top, bar.right - left.right - 2, bar.height)
            if right.width > 0:
                pygame.draw.rect(screen, SIDE_COLORS[1], right)
        self._text(f"Our side {a['soldiers']:,}", (bar.left + 6, bar.bottom + 2), SIDE_COLORS[0])
        label = f"Enemy {b['soldiers']:,}"
        self._text(label, (bar.left, bar.bottom + 2), SIDE_COLORS[1], width=bar.width - 6, align="right")
