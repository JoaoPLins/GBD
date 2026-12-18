"""War window (W): the wars the player's nation is in.

For the war picked at the top: both sides side by side (nations, units and soldiers under
arms, provinces held, men killed and taken prisoner, prisoners held, units wiped out or
surrendered, battles won), a bar of the soldiers each side has, and every battle of the war
with its date, length, losses and result. Ongoing battles come last, marked as such.
"Give a speech" raises your nation's morale (action points and influence).

The Prisoners tab lists the officers we hold (taken in battle or arrested) and ours that the
enemy holds. Pick one of ours to court-martial: release, pardon and enlist, demote, discharge
or execute. Each verdict costs an action point and colours how the prisoner's faction sees you.
"""
import pygame

import morale
import prisoners
import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, GOOD, BAD

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
SIDE_COLORS = ((51, 140, 237), (231, 102, 36))   # same validated pair as the HQ pie


class WarWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.war_id = None
        self.message = ""
        self.view = "war"            # "war" or "prisoners"
        self.prisoner_id = None
        self.court_message = ""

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

    def show_prisoners(self):
        self.view = "prisoners"
        self.court_message = ""

    def pick_prisoner(self, person_id):
        self.prisoner_id = person_id
        self.court_message = ""

    def judge(self, verdict):
        sim = self.simulation()
        person = sim.people_manager.get_person(self.prisoner_id or 0)
        if person is None:
            return
        with sim.state_lock:
            done, self.court_message = sim.prisons.judge(person, verdict)
        if done:
            self.prisoner_id = None

    def select(self, war_id):
        self.view = "war"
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
        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        held = len(sim.prisons.held_by(self.graphics.player_nation_tag)) if getattr(sim, "prisons", None) else 0
        label = f"Prisoners ({held})"
        w = font.size(label)[0] + 24
        self._button(pygame.Rect(x, rect.top + 10, w, title.get_height()), label, self.show_prisoners,
                     accent=TAB_ON if self.view == "prisoners" else TAB_ACCENT)
        x += w + 6
        if not wars and self.view != "prisoners":
            self._text("Your nation is at peace.", (x, rect.top + 14), theme.PANEL_TEXT_DIM)
            return
        if wars and self.war_id not in {w.id for w in wars}:
            self.war_id = wars[0].id
        for war in wars:
            label = war.name + ("" if war.active else " (over)")
            w = min(260, font.size(label)[0] + 24)
            if x + w > speech_rect.left - 260:
                break
            self._button(pygame.Rect(x, rect.top + 10, w, title.get_height()), label, lambda i=war.id: self.select(i),
                         accent=TAB_ON if war.id == self.war_id and self.view == "war" else TAB_ACCENT)
            x += w + 6
        if self.view == "prisoners":
            self._draw_prisoners(inner)
            return
        war = next(w for w in wars if w.id == self.war_id)
        root = sim._get_root_nation_tag(self.graphics.player_nation_tag)
        ours, theirs = war.sides_of(root)
        a = self.side_stats(war, ours, theirs)
        b = self.side_stats(war, theirs, ours)

        top_h = int(inner.height * 0.46)
        goals_w = int(inner.width * 0.38)
        self._draw_goals(pygame.Rect(inner.right - goals_w, inner.top, goals_w, top_h), war)
        summary = self._box(pygame.Rect(inner.left, inner.top, inner.width - goals_w - pad, top_h),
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

    # --- The government's goals and confidence (warGoals) ----------------------------------

    def _draw_goals(self, rect, war):
        sim = self.simulation()
        font = self.graphics.ui_font
        line_h = font.get_linesize() + 3
        issuer = sim.goal_issuer(war) if hasattr(sim, "goal_issuer") else None
        area = self._box(rect, "Government's goals")
        x, y, w = area.left + 4, area.top + 2, area.width - 8
        root = sim._get_root_nation_tag(self.graphics.player_nation_tag)
        morale_value = sim.morale.national(root) if getattr(sim, "morale", None) else 0
        if issuer is None:
            self._text(f"National morale {morale_value:.0f}", (x, y), self.graphics._score_color(morale_value))
            self._text("No government above you sets goals.", (x, y + line_h), theme.PANEL_TEXT_DIM, width=w)
            return
        if war.id != getattr(sim.goal_war(), "id", None):
            self._text("The goals are about another war.", (x, y), theme.PANEL_TEXT_DIM, width=w)
            return
        confidence = sim.confidence()
        trend = sim.confidence_trend()
        self._text(f"Confidence {confidence:.0f}", (x, y), self.graphics._score_color(confidence))
        self._text(f"National morale {morale_value:.0f}", (x + w // 2, y), self.graphics._score_color(morale_value))
        y += line_h
        self._text(f"Set by {sim.goal_issuer_title(issuer, war)}. Morale moves it {trend:+.1f} a month.",
                   (x, y), theme.PANEL_TEXT_DIM, width=w)
        y += line_h
        progress = sim.promotion_progress() if hasattr(sim, "promotion_progress") else None
        if progress is not None:
            self._text(f"Toward promotion: {progress[0]:.0f}/{progress[1]:.0f} (earned while confidence is over 70)",
                       (x, y), GOOD if progress[0] > 0 else theme.PANEL_TEXT_DIM, width=w)
            y += line_h
        y += 4
        rows = sim.war_goal_rows()
        if not rows:
            self._text("No goals yet.", (x, y), theme.PANEL_TEXT_DIM)
            y += line_h
        for goal, text, progress in rows:
            if goal["status"] == "met":
                color = GOOD
            elif goal["status"] == "failed":
                color = BAD
            else:
                color = theme.PANEL_HEADER if not progress.startswith("LOST") else BAD
            self._text(text[0].upper() + text[1:], (x, y), theme.PANEL_TEXT if goal["status"] == "open"
                       else theme.PANEL_TEXT_DIM, width=w)
            y += line_h
            self._text(progress, (x + 14, y), color, width=w - 14)
            y += line_h + 2
        log = list(reversed(sim.war_goal_state()["log"]))
        if log and y + line_h * 2 < area.bottom:
            y += 4
            self._text("Recent changes", (x, y), theme.PANEL_HEADER)
            y += line_h
            for date, reason, change in log:
                if y + line_h > area.bottom:
                    break
                self._text(f"{change:+.0f}", (x, y), GOOD if change > 0 else BAD)
                self._text(f"{date}: {reason}", (x + 40, y), theme.PANEL_TEXT_DIM, width=w - 40)
                y += line_h

    # --- Prisoners and the court-martial ------------------------------------------

    def _draw_prisoners(self, inner):
        sim = self.simulation()
        prisons = sim.prisons
        tag = self.graphics.player_nation_tag
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        pad = 12
        left_w = int(inner.width * 0.56)
        held = prisons.held_by(tag)
        if self.prisoner_id not in {p.id for p in held}:
            self.prisoner_id = held[0].id if held else None

        top_h = int(inner.height * 0.62)
        area = self._box(pygame.Rect(inner.left, inner.top, left_w, top_h), f"Prisoners we hold ({len(held)})")
        widths = [int(area.width * s) for s in (0.30, 0.17, 0.13, 0.20, 0.20)]
        rows = []
        for person in held:
            served = getattr(person, "captured_from", None) or "?"
            reason = getattr(person, "arrest_reason", None) or "taken in battle"
            colors = [theme.PANEL_HEADER if person.id == self.prisoner_id else theme.PANEL_TEXT] + [theme.PANEL_TEXT_DIM] * 4

            def hook(row_rect, cols, pid=person.id):
                self._buttons.append((row_rect, lambda: self.pick_prisoner(pid)))
            rows.append(([sim._person_name(person), person.title or "-", served,
                          sim.politics.faction_name(person.faction), reason], colors, hook))
        self._list(area, "prisoners", ["Name", "Rank", "Served", "Faction", "Held for"], widths, rows)

        theirs = prisons.ours_held(tag)
        bottom = pygame.Rect(inner.left, inner.top + top_h + pad, left_w, inner.height - top_h - pad)
        area = self._box(bottom, f"Our people held by the enemy ({len(theirs)})")
        men = sum(prisons.soldiers_held(tag).values())
        rows = [([PersonLink(sim._person_name(p), p.id), p.title or "-", p.prisoner_of or "?"], [theme.PANEL_TEXT] * 3, None)
                for p in theirs]
        self._text(f"We hold {men:,} enemy soldiers.", (area.left, area.top), theme.PANEL_TEXT_DIM)
        listing = pygame.Rect(area.left, area.top + line_h + 6, area.width, area.height - line_h - 6)
        self._list(listing, "ours_held", ["Name", "Rank", "Held by"],
                   [int(listing.width * s) for s in (0.5, 0.25, 0.25)], rows)

        court = self._box(pygame.Rect(inner.left + left_w + pad, inner.top, inner.width - left_w - pad, inner.height),
                          "Court-martial")
        person = sim.people_manager.get_person(self.prisoner_id or 0)
        y = court.top
        if person is None:
            self._text("No prisoner to judge.", (court.left, y), theme.PANEL_TEXT_DIM)
            if self.court_message:
                self._text(self.court_message, (court.left, y + line_h + 8), theme.PANEL_TEXT, width=court.width)
            return
        player = sim.people_manager.get_player()
        politics = sim.politics
        party = politics.party(person.party)
        faction = politics.faction_name(person.faction)
        lines = [
            (PersonLink(f"{person.title + ' ' if person.title else ''}{sim._person_name(person)}, {person.age}", person.id),
             theme.PANEL_HEADER),
            (f"{getattr(party, 'name', '?')}, {faction}", theme.PANEL_TEXT),
            (f"Served {getattr(person, 'captured_from', None) or '?'}; "
             f"{getattr(person, 'arrest_reason', None) or 'taken in battle'}", theme.PANEL_TEXT_DIM),
        ]
        if politics.knows(player, person):
            lines.append((f"Loyalty {person.loyalty:.0f}   Opinion of you {politics.opinion(person, player):+.0f}   "
                          f"Army skill {person.skill_army}", theme.PANEL_TEXT_DIM))
        for text, color in lines:
            self._text(text, (court.left, y), color, width=court.width)
            y += line_h + 4
        y += 8
        self._text(f"Each verdict costs {prisoners.COURT_AP} action point. You have {player.action_points:.1f}.",
                   (court.left, y), theme.PANEL_TEXT_DIM, width=court.width)
        y += line_h + 10
        for key, (label, text, own, fac) in prisoners.VERDICTS.items():
            ok, why = prisons.can_judge(person, key)
            self._button(pygame.Rect(court.left, y, 170, line_h + 8), label, lambda k=key: self.judge(k),
                         accent=CANCEL_ACCENT if key == "execute" else TAB_ON, enabled=ok)
            effect = ", ".join(part for part in (f"them {own:+d}" if own and key != "execute" else "",
                                                 f"{faction} {fac:+d}" if fac else "") if part)
            self._text(why or text, (court.left + 180, y + 1), theme.PANEL_TEXT if ok else theme.PANEL_TEXT_DIM,
                       width=court.width - 180)
            self._text(effect, (court.left + 180, y + line_h + 1), GOOD if fac > 0 else BAD, width=court.width - 180)
            y += 2 * line_h + 12
        if self.court_message:
            self._text(self.court_message, (court.left, y + 4), theme.PANEL_TEXT, width=court.width)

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
