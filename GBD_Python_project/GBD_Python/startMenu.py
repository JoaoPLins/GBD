"""Start screen: which country (or state) to play. `python __main__.py --nation RGS` skips it."""

import pygame

import uiTheme as theme

STARTS = [
    ("URU", "Uruguay", "A Colorado general of the army in the 1904 civil war against Saravia's Blancos."),
    ("ARG", "Argentina", "An officer of the Argentine army, under Roca's government in its last year."),
    ("BRA", "Brazil", "The federal general in Rio Grande do Sul: the whole army and navy are yours."),
    ("RGS", "Rio Grande do Sul", "A family of coronéis: your fief's militia and deputy, your liege and vassals."),
]
ACCENT = (96, 74, 40)


def choose_nation(width=1180, height=640):
    """Show the start screen and return the chosen tag, or None if the window was closed."""
    pygame.init()
    screen = pygame.display.set_mode((width, height))
    pygame.display.set_caption("Gunboat Diplomacy")
    title_font = pygame.font.Font(None, 54)
    font = pygame.font.Font(None, 28)
    small = pygame.font.Font(None, 22)
    panel = theme.make_steel_panel((width, height))
    clock = pygame.time.Clock()
    buttons = []
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for rect, tag in buttons:
                    if rect.collidepoint(event.pos):
                        return tag
        screen.blit(panel, (0, 0))
        title = title_font.render("Gunboat Diplomacy", True, theme.PANEL_HEADER)
        screen.blit(title, title.get_rect(midtop=(width // 2, 40)))
        hint = small.render("January 1904. Whom do you play?", True, theme.PANEL_TEXT_DIM)
        screen.blit(hint, hint.get_rect(midtop=(width // 2, 100)))
        buttons = []
        y = 150
        for tag, name, text in STARTS:
            rect = pygame.Rect(width // 2 - 500, y, 1000, 90)
            theme.draw_section(screen, rect)
            button = pygame.Rect(rect.left + 16, rect.top + 22, 230, 46)
            theme.draw_button(screen, button, name, font, accent=ACCENT)
            label = small.render(text, True, theme.PANEL_TEXT)
            screen.blit(label, label.get_rect(midleft=(button.right + 20, rect.centery)))
            buttons.append((button, tag))
            y += 110
        pygame.display.flip()
        clock.tick(30)
