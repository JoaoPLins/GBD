"""Visual theme: classic grand-strategy wargame look.

Muted paper-map colours, dark steel panels and unit counters with
military (NATO-style) symbols. Pure pygame, no extra dependencies.
"""
import random
from typing import Optional, Tuple

import pygame

Color = Tuple[int, int, int]

# --- Palette ------------------------------------------------------------
PAPER = (196, 186, 160)          # what nation colours are mixed toward
SEA = (72, 96, 118)              # sea provinces in the playable area
SEA_BORDER = (94, 118, 140)
OUT_OF_PLAY = (150, 148, 140)    # tint for the rest of the continent
OUT_OF_PLAY_BG = (104, 108, 106) # behind everything
NATION_BORDER = (38, 32, 28)
SELECT_GOLD = (236, 200, 96)

PANEL_TOP = (74, 77, 78)
PANEL_BOTTOM = (46, 48, 50)
PANEL_EDGE_LIGHT = (112, 114, 110)
PANEL_EDGE_DARK = (14, 15, 16)
PANEL_TEXT = (226, 220, 204)
PANEL_TEXT_DIM = (168, 162, 148)
PANEL_HEADER = (214, 190, 126)
PANEL_SECTION = (46, 49, 51)

COUNTER_SYMBOL_BG = (236, 230, 212)
COUNTER_INK = (22, 20, 18)


def mix(a: Color, b: Color, t: float) -> Color:
    """Blend a toward b by t (0..1)."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(color: Color, factor: float) -> Color:
    return tuple(max(0, min(255, int(c * factor))) for c in color)


def map_land_color(nation_color: Color) -> Color:
    """Muted, paper-like version of a nation's colour for the map."""
    return shade(mix(nation_color, PAPER, 0.38), 0.98)


def fogged(color: Color) -> Color:
    """Land outside your sight: greyer and darker, but keeps a hint of its colour."""
    return shade(mix(color, (150, 148, 140), 0.35), 0.84)


# --- Map modes ------------------------------------------------------------
TERRAIN_COLORS = {
    0: SEA,                 # ocean / water
    1: (176, 182, 120),     # flatlands
    2: (166, 140, 96),      # hills
    3: (150, 132, 122),     # mountains
}
TERRAIN_NAMES = {1: "Flatlands", 2: "Hills", 3: "Mountains"}
NO_DATA = (128, 128, 124)


def supply_color(stock: int, capacity: int) -> Color:
    """Empty red, filling to green at storage capacity, amber when over capacity (spoiling)."""
    if stock <= 0:
        return (168, 72, 58)
    if capacity > 0 and stock > capacity:
        return (214, 150, 58)
    fraction = stock / capacity if capacity > 0 else 1.0
    return mix((196, 160, 82), (104, 164, 88), min(1.0, fraction))


def ramp_color(fraction: float) -> Color:
    """Light parchment to deep brown, for amounts like population."""
    return mix((226, 216, 186), (120, 70, 44), max(0.0, min(1.0, fraction)))


def counter_body_color(nation_color: Color) -> Color:
    return shade(mix(nation_color, PAPER, 0.25), 0.78)


# --- Paper texture -------------------------------------------------------
def make_paper_texture(size: Tuple[int, int], seed: int = 1909) -> pygame.Surface:
    """Grey-scale grain + soft blotches, meant to be blitted with BLEND_MULT."""
    rng = random.Random(seed)
    w, h = size

    def noise_layer(cells_w: int, cells_h: int, low: int, high: int) -> pygame.Surface:
        small = pygame.Surface((cells_w, cells_h))
        for y in range(cells_h):
            for x in range(cells_w):
                v = rng.randint(low, high)
                small.set_at((x, y), (v, v, v))
        return pygame.transform.smoothscale(small, (w, h))

    blotches = noise_layer(max(2, w // 90), max(2, h // 90), 232, 255)
    grain = noise_layer(max(2, w // 3), max(2, h // 3), 240, 255)
    texture = blotches.copy()
    texture.blit(grain, (0, 0), special_flags=pygame.BLEND_MULT)
    return texture


# --- Panels ---------------------------------------------------------------
def make_steel_panel(size: Tuple[int, int]) -> pygame.Surface:
    """Vertical gradient panel with a bevelled edge."""
    w, h = size
    panel = pygame.Surface((w, h))
    for y in range(h):
        t = y / max(1, h - 1)
        pygame.draw.line(panel, mix(PANEL_TOP, PANEL_BOTTOM, t), (0, y), (w, y))
    # Fine horizontal brushing.
    rng = random.Random(7)
    for y in range(0, h, 2):
        v = rng.randint(-4, 4)
        line_color = tuple(max(0, min(255, c + v)) for c in mix(PANEL_TOP, PANEL_BOTTOM, y / max(1, h - 1)))
        pygame.draw.line(panel, line_color, (0, y), (w, y))
    draw_bevel(panel, panel.get_rect())
    return panel


def draw_bevel(surface: pygame.Surface, rect: pygame.Rect, inset: bool = False) -> None:
    light, dark = (PANEL_EDGE_DARK, PANEL_EDGE_LIGHT) if inset else (PANEL_EDGE_LIGHT, PANEL_EDGE_DARK)
    pygame.draw.line(surface, light, rect.topleft, (rect.right - 1, rect.top))
    pygame.draw.line(surface, light, rect.topleft, (rect.left, rect.bottom - 1))
    pygame.draw.line(surface, dark, (rect.left, rect.bottom - 1), (rect.right - 1, rect.bottom - 1))
    pygame.draw.line(surface, dark, (rect.right - 1, rect.top), (rect.right - 1, rect.bottom - 1))


def draw_section(surface: pygame.Surface, rect: pygame.Rect) -> None:
    """A recessed box inside a panel."""
    pygame.draw.rect(surface, PANEL_SECTION, rect)
    draw_bevel(surface, rect, inset=True)


def draw_header_bar(surface: pygame.Surface, rect: pygame.Rect, text: str, font: pygame.font.Font) -> None:
    """Title strip with gold text."""
    for y in range(rect.top, rect.bottom):
        t = (y - rect.top) / max(1, rect.height - 1)
        pygame.draw.line(surface, mix((78, 72, 58), (44, 40, 32), t), (rect.left, y), (rect.right - 1, y))
    draw_bevel(surface, rect)
    label = font.render(text, True, PANEL_HEADER)
    surface.blit(label, label.get_rect(midleft=(rect.left + 8, rect.centery)))


def draw_button(surface: pygame.Surface, rect: pygame.Rect, text: str, font: pygame.font.Font,
                enabled: bool = True, accent: Optional[Color] = None) -> None:
    base = accent if (accent and enabled) else ((86, 88, 86) if enabled else (62, 63, 62))
    for y in range(rect.top, rect.bottom):
        t = (y - rect.top) / max(1, rect.height - 1)
        pygame.draw.line(surface, mix(shade(base, 1.18), shade(base, 0.78), t), (rect.left, y), (rect.right - 1, y))
    draw_bevel(surface, rect)
    label = font.render(text, True, PANEL_TEXT if enabled else PANEL_TEXT_DIM)
    surface.blit(label, label.get_rect(center=rect.center))


def draw_text_with_halo(surface: pygame.Surface, font: pygame.font.Font, text: str, center: Tuple[int, int],
                        color: Color = (40, 34, 28), halo: Color = (222, 214, 190)) -> pygame.Rect:
    """Map label: dark text with a soft light outline so it reads on any colour."""
    base = font.render(text, True, halo)
    rect = base.get_rect(center=center)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        surface.blit(base, rect.move(dx, dy))
    surface.blit(font.render(text, True, color), rect)
    return rect


# --- Unit symbols -------------------------------------------------------
def draw_unit_symbol(surface: pygame.Surface, rect: pygame.Rect, type_key: str, font: pygame.font.Font) -> None:
    """Draw a military map symbol for the unit type inside rect."""
    ink = COUNTER_INK
    pygame.draw.rect(surface, COUNTER_SYMBOL_BG, rect)
    pygame.draw.rect(surface, ink, rect, 1)
    inner = rect.inflate(-2, -2)
    w = max(1, rect.height // 9)

    if type_key in ("infantry", "militia", "mountaineer"):
        pygame.draw.line(surface, ink, inner.topleft, inner.bottomright, w)
        pygame.draw.line(surface, ink, inner.bottomleft, inner.topright, w)
        if type_key == "mountaineer":
            peak = [(inner.centerx, inner.bottom - inner.height // 3), (inner.centerx - inner.height // 4, inner.bottom), (inner.centerx + inner.height // 4, inner.bottom)]
            pygame.draw.polygon(surface, ink, peak)
        if type_key == "militia":
            label = font.render("M", True, ink)
            surface.blit(label, label.get_rect(midtop=(inner.centerx, inner.top)))
    elif type_key == "cav":
        pygame.draw.line(surface, ink, inner.bottomleft, inner.topright, w)
    elif type_key == "arty":
        r = max(2, rect.height // 5)
        pygame.draw.circle(surface, ink, rect.center, r)
    elif type_key == "hq":
        label = font.render("HQ", True, ink)
        surface.blit(label, label.get_rect(center=rect.center))
    elif type_key == "logi":
        y = inner.bottom - inner.height // 3
        pygame.draw.line(surface, ink, (inner.left, y), (inner.right, y), w)
    elif type_key == "engineer":
        # Bridge-like "E" symbol.
        top = rect.centery - rect.height // 6
        bottom = rect.centery + rect.height // 6
        left = rect.centerx - rect.width // 4
        right = rect.centerx + rect.width // 4
        pygame.draw.lines(surface, ink, False, [(left, bottom), (left, top), (right, top), (right, bottom)], w)
        pygame.draw.line(surface, ink, (rect.centerx, top), (rect.centerx, bottom), w)
    else:
        label = font.render("?", True, ink)
        surface.blit(label, label.get_rect(center=rect.center))


def strength_color(fraction: float) -> Color:
    """Green when full, through yellow, to red when empty."""
    fraction = max(0.0, min(1.0, fraction))
    if fraction > 0.5:
        return mix((214, 190, 60), (92, 170, 70), (fraction - 0.5) * 2)
    return mix((190, 54, 40), (214, 190, 60), fraction * 2)
