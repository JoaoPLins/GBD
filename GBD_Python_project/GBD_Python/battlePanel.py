"""Battle panel: on the left of the map while the selected unit is in a battle.

Shows both sides (stance, soldiers, morale, organization, ammo) and every step of the fight
as combat.py records it: the commanders' decisions, distance, time of day, sight rolls,
artillery rolls, rifle fire, losses, retreats and changes of control. The newest hour comes
first; the mouse wheel scrolls back through earlier hours.
"""
import pygame

import combat
import uiTheme as theme

WIDTH = 460
TOP = 40
MARGIN = 8
PHASE_COLORS = {
    "Decision": (214, 190, 126),
    "Distance": (170, 196, 222),
    "Time": (168, 162, 148),
    "Sight": (150, 200, 160),
    "Raid": (130, 190, 120),
    "Artillery": (236, 150, 90),
    "Fire": (236, 196, 72),
    "Losses": (226, 110, 96),
    "Retreat": (200, 160, 220),
    "Control": (120, 210, 230),
    "Surrender": (240, 240, 240),
}
OWN_ROW = (126, 104, 52)


class BattlePanel:
    def __init__(self, graphics):
        self.graphics = graphics
        self.rect = None
        self.scroll = 0
        self._battle_id = None

    @property
    def game(self):
        return self.graphics.game

    def battle(self):
        sim = getattr(self.game, "simulation", None)
        manager = getattr(sim, "combat", None) if sim is not None else None
        unit_id = getattr(self.game, "unit_selected", 0)
        if manager is None or not unit_id:
            return None, None
        return manager.battle_of(unit_id), unit_id

    def handle_wheel(self, sx, sy, rows):
        if self.rect is None or not self.rect.collidepoint(sx, sy):
            return False
        self.scroll = max(0, self.scroll + rows)
        return True

    def blocks(self, pos):
        return self.rect is not None and self.rect.collidepoint(pos)

    # --- Drawing -------------------------------------------------------------

    def draw(self):
        battle, unit_id = self.battle()
        if battle is None:
            self.rect = None
            return
        if battle.id != self._battle_id:
            self._battle_id, self.scroll = battle.id, 0
        screen = self.graphics.screen
        sim = self.game.simulation
        font = self.graphics._label_font(13)
        small = self.graphics._label_font(12)
        line_h = small.get_linesize()
        height = screen.get_height() - TOP - 60
        rect = pygame.Rect(MARGIN, TOP, WIDTH, height)
        self.rect = rect

        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        panel.fill((40, 42, 44, 232))
        screen.blit(panel, rect.topleft)
        theme.draw_bevel(screen, rect)
        header = pygame.Rect(rect.left, rect.top, rect.width, 24)
        theme.draw_header_bar(screen, header, f"{battle.name}  -  hour {battle.hours}", font)

        x = rect.left + 8
        width = rect.width - 16
        y = header.bottom + 6
        period = {1.0: "day", 0.7: "dawn/dusk"}.get(combat.light(sim.current_hour), "night")
        where = "close" if battle.close else "marching in"
        y = self._text(f"Distance {battle.distance} ({where})  |  {sim.current_hour:02d}:00 {period}  |  "
                       f"rifles under {combat.DIRECT_RANGE}, guns under {combat.ARTILLERY_RANGE}",
                       x, y, width, small, theme.PANEL_TEXT)

        own_side = battle.side_of(unit_id)
        for side in (own_side, battle.other(own_side)):
            y += 4
            label = "Our side" if side == own_side else "Enemy"
            held = sim.combat.prisoners_held(battle.tags[side])
            y = self._text(f"{label}: {battle.tags[side]}  (lost {battle.side_losses[side]}"
                           + (f", holds {held} prisoners" if held else "") + ")", x, y, width, font,
                           theme.PANEL_HEADER)
            for uid in battle.sides[side]:
                unit = sim._find_unit_by_id(uid)
                if unit is None:
                    continue
                stance = combat.STANCE_NAMES.get(battle.stance.get(uid), "deciding")
                if uid in battle.approaching:
                    stance += ", marching in"
                if uid in battle.cornered:
                    stance += ", cornered"
                if combat.CombatManager.at_home(battle, unit):
                    stance += ", home ground"
                row = (f"{unit.name}: {stance}, {unit.soldiers} men, morale {unit.morale}, "
                       f"org {unit.organization}, ammo {getattr(unit, 'ammo', 0)}")
                if uid == unit_id:
                    row_rect = pygame.Rect(x - 4, y, width + 8, line_h)
                    pygame.draw.rect(screen, OWN_ROW, row_rect)
                y = self._text(row, x + 6, y, width - 6, small, theme.PANEL_TEXT)

        y += 6
        pygame.draw.line(screen, theme.PANEL_EDGE_LIGHT, (x, y), (x + width, y))
        y += 4

        # Steps of the fight, newest hour first; the wheel scrolls back.
        lines = []
        hours = sorted({entry[0] for entry in battle.log}, reverse=True)
        order = list(PHASE_COLORS)
        for hour in hours:
            entries = [e for e in battle.log if e[0] == hour]
            clock = entries[0][1]
            lines.append((f"Hour {hour}  ({clock:02d}:00)", theme.PANEL_HEADER, font, False))
            entries.sort(key=lambda e: order.index(e[2]) if e[2] in order else len(order))
            for _, _, phase, text, ids in entries:
                mine = unit_id in ids
                lines.append((f"{phase}: {text}", PHASE_COLORS.get(phase, theme.PANEL_TEXT), small, mine))
        self.scroll = min(self.scroll, max(0, len(lines) - 1))
        clip = screen.get_clip()
        screen.set_clip(pygame.Rect(rect.left, y, rect.width, rect.bottom - y - 4))
        for text, color, line_font, mine in lines[self.scroll:]:
            if y > rect.bottom:
                break
            if mine:
                pygame.draw.rect(screen, (66, 60, 44), pygame.Rect(x - 4, y, width + 8, line_font.get_linesize()))
            y = self._text(text, x, y, width, line_font, color)
        screen.set_clip(clip)

    def _text(self, text, x, y, width, font, color):
        """Draw text wrapped to width; returns the y below it."""
        words = text.split(" ")
        line = ""
        for word in words:
            trial = f"{line} {word}".strip()
            if font.size(trial)[0] > width and line:
                self.graphics.screen.blit(font.render(line, True, color), (x, y))
                y += font.get_linesize()
                line = word
            else:
                line = trial
        if line:
            self.graphics.screen.blit(font.render(line, True, color), (x, y))
            y += font.get_linesize()
        return y
