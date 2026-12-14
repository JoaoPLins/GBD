"""Navy window (N, or "Ship designs" in a port window). Two tabs: Ship designs, the classes of
each navy and a drawing board to make new ones, after Rule the Waves; and Officers, our navy's
officers and who leads it (navyOfficers.py).

Left: the designs of the nation shown (ours to edit; another navy's to look at), with the
ships built to each. Right: the design on the board. Every number has - and + (Shift for
bigger steps): hull, speed, armour, coal, the three batteries (calibre, guns, mounting, rounds a
gun), torpedo tubes, holds and troop decks. Under them the weights, what is left over, what the
design gives (horsepower, crew, coal an hour, steaming range, gun ranges) and what is wrong with
it. "Save" keeps it (a design ships are built to can only be saved as a new one).
"""
import pygame

import uiTheme as theme
import shipDesign as design
from logisticsWindow import LogisticsWindow, CANCEL_ACCENT, GOOD, WARN, BAD
from navyOfficers import NavyOfficersMixin
from navyTaskForces import NavyTaskForcesMixin

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)

# field: (label, step, big step, low, high, format)
FIELDS = [
    ("displacement", "Displacement (t)", 25, 500, 100, 15000, "{:,.0f}"),
    ("length", "Length (m)", 1, 10, 15, 250, "{:g}"),
    ("draft", "Draft (m)", 0.1, 1.0, 1.0, 9.0, "{:.1f}"),
    ("speed", "Speed (kn)", 0.5, 2, 4, 26, "{:g}"),
    ("belt", "Belt armour (in.)", 0.5, 2, 0, 14, "{:g}"),
    ("deck", "Deck armour (in.)", 0.25, 1, 0, 4, "{:g}"),
    ("turret", "Turret armour (in.)", 0.5, 2, 0, 14, "{:g}"),
    ("fuel", "Coal (t)", 10, 100, 0, 3000, "{:,.0f}"),
    ("torpedoes", "Torpedo tubes", 1, 2, 0, 8, "{:.0f}"),
    ("cargo", "Holds (t)", 50, 500, 0, 10000, "{:,.0f}"),
    ("troops", "Troops", 25, 250, 0, 3000, "{:,.0f}"),
    ("spot", "Lookouts and optics (1-3)", 1, 1, 1, 3, "{:.0f}"),
    ("fire_control", "Fire control (0-3)", 1, 1, 0, 3, "{:.0f}"),
]


class ShipDesignWindow(NavyTaskForcesMixin, NavyOfficersMixin, LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.nation = None           # the navy shown
        self.draft = None            # the design on the board (a copy until saved)
        self.message = ""
        self.message_ok = True
        self.tab = "taskforces"      # "taskforces", "designs" or "officers"
        self.tf_message = None       # (ok, text) after the last task force action
        self.officer_id = None
        self.officer_message = None
        self.hq_id = None
        self.commissioning = False

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def navy(self):
        sim = self.simulation()
        return getattr(sim, "navy", None) if sim is not None else None

    def _ours(self):
        sim = self.simulation()
        return sim._get_root_nation_tag(sim.player_nation) if sim is not None else None

    def open_for(self, nation=None):
        self.tab = "designs"
        self.nation = nation or self.nation or self._ours()
        if not self.open:
            self.toggle()

    def editable(self):
        return self.draft is not None and self.draft.nation == self._ours()

    # --- Actions -------------------------------------------------------------

    def _step(self):
        return bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)

    def pick(self, design_id):
        plan = self.navy().designs.get(design_id)
        if plan is not None:
            self.draft = plan.copy(plan.id)
            self.message = ""

    def new(self):
        navy = self.navy()
        nation = self._ours()
        n = len(navy.designs_of(nation)) + 1
        self.draft = design.ShipDesign(navy.new_design_id(nation), f"New design {n}", nation,
                                       batteries=[design.battery("main", 4.7, 2)],
                                       year=self._year())
        self.message, self.message_ok = "A new design on the board.", True

    def copy(self):
        if self.draft is None:
            return
        navy = self.navy()
        nation = self._ours()
        base = self.draft.name.split(" mod. ")[0]
        n = 1
        names = {d.name for d in navy.designs.values()}
        while f"{base} mod. {n}" in names:
            n += 1
        self.draft = self.draft.copy(navy.new_design_id(nation), f"{base} mod. {n}", nation)
        self.draft.year = self._year()
        self.message, self.message_ok = f"Copied as {self.draft.name}: change it and save.", True

    def save(self):
        if not self.editable():
            return
        sim = self.simulation()
        with sim.state_lock:
            saved, text = self.navy().save_design(self.draft.copy(self.draft.id))
        self.message, self.message_ok = text, saved is not None

    def delete(self):
        if self.draft is None:
            return
        sim = self.simulation()
        with sim.state_lock:
            ok, text = self.navy().delete_design(self.draft.id)
        self.message, self.message_ok = text, ok
        if ok:
            self.draft = None

    def _year(self):
        date = getattr(self.simulation(), "current_date", None)
        return int(getattr(date, "year", 1904) or 1904)

    def change(self, field, sign):
        spec = next(f for f in FIELDS if f[0] == field)
        _, _, step, big, low, high, _ = spec
        value = getattr(self.draft, field) + sign * (big if self._step() else step)
        value = max(low, min(high, round(value, 2)))
        setattr(self.draft, field, int(value) if isinstance(getattr(self.draft, field), int) else float(value))

    def cycle(self, field, options):
        current = getattr(self.draft, field)
        index = options.index(current) if current in options else -1
        setattr(self.draft, field, options[(index + 1) % len(options)])

    def _battery(self, role):
        for b in self.draft.batteries:
            if b["role"] == role:
                return b
        b = design.battery(role, 0, 0)
        b["calibre"] = 0.0
        self.draft.batteries.append(b)
        self.draft.batteries.sort(key=lambda x: design.ROLES.index(x["role"]))
        return b

    def calibre(self, role, sign):
        b = self._battery(role)
        options = [0.0] + design.CALIBRES
        index = options.index(b["calibre"]) if b["calibre"] in options else 0
        b["calibre"] = options[max(0, min(len(options) - 1, index + sign))]
        if b["calibre"] == 0:
            b["count"] = 0
        elif b["count"] == 0:
            b["count"] = 2
        spec = design.gun(b["calibre"])
        if spec is not None:
            mount = design.MOUNTS[b["mount"]]
            if not mount["min"] <= b["calibre"] <= mount["max"]:
                b["mount"] = next(m for m in design.MOUNT_ORDER
                                  if design.MOUNTS[m]["min"] <= b["calibre"] <= design.MOUNTS[m]["max"])
        self._tidy()

    def count(self, role, sign):
        b = self._battery(role)
        if not b["calibre"]:
            return
        b["count"] = max(0, min(design.LIMITS["count"][1], b["count"] + sign * (4 if self._step() else 1)))
        self._tidy()

    def mount(self, role):
        b = self._battery(role)
        fits = [m for m in design.MOUNT_ORDER if design.MOUNTS[m]["min"] <= b["calibre"] <= design.MOUNTS[m]["max"]]
        if fits:
            b["mount"] = fits[(fits.index(b["mount"]) + 1) % len(fits)] if b["mount"] in fits else fits[0]

    def rounds(self, role, sign):
        b = self._battery(role)
        low, high = design.LIMITS["rounds"]
        b["rounds"] = max(low, min(high, b["rounds"] + sign * (50 if self._step() else 10)))

    def _tidy(self):
        self.draft.batteries = [b for b in self.draft.batteries if b["count"] > 0 and b["calibre"]]

    # --- Drawing -------------------------------------------------------------

    def draw_open_button(self) -> None:
        """"Navy (N)" button beside the "Diplomacy" one."""
        previous = getattr(self.graphics, "diplomacy_window", None)
        anchor = previous.open_button_rect if previous is not None else None
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("Navy (N)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Navy (N)", font,
                          accent=TAB_ON if self.open else TAB_ACCENT)

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        navy = self.navy()
        if not self.open or navy is None:
            self.rect = None
            return
        if self.nation is None:
            self.nation = self._ours()
        screen = self.graphics.screen
        screen_w, screen_h = screen.get_size()
        map_w = screen_w - self.graphics.panel_width
        bar_h = self.graphics.ui_font.get_linesize() + 14
        line_h = self.graphics.ui_font.get_linesize()
        rect = pygame.Rect(16, bar_h + 8, map_w - 32, screen_h - bar_h - 24)  # the size of the other windows
        self.rect = rect
        self._panel(rect)
        title = self.title_font.render("Navy", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)
        x = rect.left + 30 + title.get_width()
        for key, label in (("taskforces", "Task forces"), ("designs", "Ship designs"), ("officers", "Officers")):
            w = self.graphics.ui_font.size(label)[0] + 22
            self._button(pygame.Rect(x, rect.top + 10, w, line_h + 6), label, lambda k=key: setattr(self, "tab", k),
                         accent=TAB_ON if self.tab == key else TAB_ACCENT)
            x += w + 6
        x += 18
        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        if self.tab == "officers":
            self._draw_officers_tab(inner)
            return
        if self.tab == "taskforces":
            self._draw_task_forces_tab(inner)
            return
        nations = sorted({d.nation for d in navy.designs.values()} | {self._ours()})
        for tag in nations:
            w = self.graphics.ui_font.size(tag)[0] + 22
            self._button(pygame.Rect(x, rect.top + 10, w, line_h + 6), tag,
                         lambda t=tag: setattr(self, "nation", t), accent=TAB_ON if tag == self.nation else TAB_ACCENT)
            x += w + 6

        left_w = int(inner.width * 0.30)
        self._draw_list(pygame.Rect(inner.left, inner.top, left_w, inner.height), navy)
        board = pygame.Rect(inner.left + left_w + pad, inner.top, inner.width - left_w - pad, inner.height)
        self._draw_board(board, navy)

    def _draw_list(self, rect, navy):
        designs = navy.designs_of(self.nation)
        area = self._box(pygame.Rect(rect.left, rect.top, rect.width, rect.height - 40), f"{self.nation} classes ({len(designs)})")
        widths = [int(area.width * f) for f in (0.46, 0.18, 0.18)]
        widths.append(area.width - sum(widths))
        rows = []
        for plan in designs:
            built = len(navy.ships_of_design(plan.id))
            chosen = self.draft is not None and self.draft.id == plan.id

            def hook(row_rect, cols, plan=plan, chosen=chosen):
                x, w = cols[0]
                self._button(pygame.Rect(x, row_rect.top + 1, w - 4, row_rect.height - 2), plan.name,
                             lambda i=plan.id: self.pick(i), accent=TAB_ON if chosen else TAB_ACCENT)

            rows.append(([None, design_short(plan.kind), f"{plan.displacement:,}", str(built)],
                         [None, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT], hook))
        self._list(area, f"designs_{self.nation}", ["Class", "Type", "Tons", "Built"], widths, rows)
        y = rect.bottom - 32
        ours = self.nation == self._ours()
        self._button(pygame.Rect(rect.left, y, 70, line_h(self) + 8), "New", self.new, accent=TAB_ON, enabled=ours)
        self._button(pygame.Rect(rect.left + 76, y, 80, line_h(self) + 8), "Copy", self.copy, accent=TAB_ACCENT,
                     enabled=self.draft is not None)
        self._button(pygame.Rect(rect.left + 162, y, 80, line_h(self) + 8), "Delete", self.delete,
                     accent=CANCEL_ACCENT, enabled=self.editable() and not navy.ships_of_design(self.draft.id)
                     and self.draft.id in navy.designs)

    def _draw_board(self, rect, navy):
        d = self.draft
        if d is None:
            area = self._box(rect, "Drawing board")
            self._text("Pick a class to look at it, or start a new design (New) or a copy of one (Copy).",
                       (area.left, area.top), theme.PANEL_TEXT_DIM, width=area.width)
            return
        edit = self.editable()
        saved = navy.designs.get(d.id)
        built = len(navy.ships_of_design(d.id)) if saved else 0
        title = f"{d.name}  ({d.nation}, {d.year})" + ("" if saved else "  - not saved")
        area = self._box(rect, title)
        font = self.graphics.ui_font
        lh = font.get_linesize()
        row_h = lh + 6
        col_w = (area.width - 12) // 2
        x0, y = area.left, area.top
        # Kind and hull
        self._text("Type", (x0, y + 2), theme.PANEL_TEXT_DIM)
        self._button(pygame.Rect(x0 + 120, y, col_w - 124, lh + 4), design_label(d.kind),
                     lambda: self.cycle("kind", list(design.KINDS)), accent=TAB_ACCENT, enabled=edit)
        y += row_h
        self._text("Hull", (x0, y + 2), theme.PANEL_TEXT_DIM)
        self._button(pygame.Rect(x0 + 120, y, col_w - 124, lh + 4), design.HULLS[d.hull]["label"],
                     lambda: self.cycle("hull", list(design.HULLS)), accent=TAB_ACCENT, enabled=edit)
        y += row_h
        for field, label, *_rest in FIELDS:
            fmt = _rest[-1]
            self._number_row(x0, y, col_w, label, fmt.format(getattr(d, field)), field, edit)
            y += row_h
        # Batteries
        y += 4
        self._text("Guns: calibre, number, mounting, rounds a gun", (x0, y), theme.PANEL_HEADER)
        y += row_h
        for role in design.ROLES:
            b = next((b for b in d.batteries if b["role"] == role), None)
            self._battery_row(x0, y, col_w, role, b, edit)
            y += row_h
        # Right column: weights, results, problems
        rx = x0 + col_w + 12
        ry = area.top
        weights = d.weights()
        self._text("Weights", (rx, ry), theme.PANEL_HEADER)
        ry += lh + 2
        for part, tons in weights.items():
            if tons < 0.5:
                continue
            self._text(part, (rx, ry), theme.PANEL_TEXT_DIM)
            self._text(f"{tons:,.0f} t", (rx + col_w - 70, ry), theme.PANEL_TEXT)
            self._text(f"{tons / max(1, d.displacement) * 100:.0f}%", (rx + col_w - 20, ry), theme.PANEL_TEXT_DIM)
            ry += lh
        spare = d.spare()
        self._text("Spare" if spare >= 0 else "Overweight", (rx, ry), GOOD if spare >= 0 else BAD)
        self._text(f"{abs(spare):,.0f} t", (rx + col_w - 70, ry), GOOD if spare >= 0 else BAD)
        ry += lh + 6
        hours = d.fuel / d.fuel_use() if d.fuel_use() else None
        facts = [
            f"{d.horsepower():,} hp, {d.fuel_use():g} t of coal an hour at {d.speed:g} kn",
            ("Range: sails" if hours is None else f"Range {hours * d.speed:,.0f} nm at top speed ({hours:.0f} h)"),
            f"Crew {d.crew()} (sails with {d.min_crew()})" + (f", {d.troops} troops" if d.troops else ""),
            f"Seen at {min(50, ship_size_of(d))} (size); length/beam {d.length / max(1, d.beam()):.1f}",
            f"Armour: {d.armour_text()}",
            f"Fire control: {design.FIRE_CONTROL.get(d.fire_control, design.FIRE_CONTROL[1])['label']} "
            f"(aim x{design.fire_control_accuracy(d.fire_control):g})",
        ]
        for b in sorted(d.batteries, key=lambda b: -b["calibre"]):
            spec = design.gun(b["calibre"])
            if spec:
                facts.append(f"{b['count']}x {spec['label']} {design.MOUNTS[b['mount']]['label'].lower()}: "
                             f"{spec['range']:,} yd, pierces {spec['pen']:g} in. close, {spec['shell']:g} lb")
        if built:
            facts.append(f"{built} {'ship' if built == 1 else 'ships'} built to it: save changes as a new design (Copy).")
        for fact in facts:
            self._text(fact, (rx, ry), theme.PANEL_TEXT, width=col_w)
            ry += lh
        ry += 4
        problems = d.problems()
        for problem in problems[:5]:
            self._text(problem, (rx, ry), BAD, width=col_w)
            ry += lh
        if not problems:
            self._text("The design is sound.", (rx, ry), GOOD)
            ry += lh
        by = area.bottom - lh - 8
        if self.message:
            self._text(self.message, (rx, by - lh - 4), GOOD if self.message_ok else BAD, width=col_w)
        self._button(pygame.Rect(rx + col_w - 120, by, 120, lh + 8), "Save design", self.save, accent=TAB_ON,
                     enabled=edit and not problems and not (saved and built))

    def _number_row(self, x, y, w, label, value, field, edit):
        lh = self.graphics.ui_font.get_linesize()
        self._text(label, (x, y + 2), theme.PANEL_TEXT_DIM)
        bx = x + w - 120
        self._button(pygame.Rect(bx, y, 28, lh + 4), "-", lambda: self.change(field, -1), accent=TAB_ACCENT, enabled=edit)
        self._text(value, (bx + 34, y + 2), theme.PANEL_TEXT)
        self._button(pygame.Rect(bx + 92, y, 28, lh + 4), "+", lambda: self.change(field, 1), accent=TAB_ACCENT, enabled=edit)

    def _battery_row(self, x, y, w, role, b, edit):
        lh = self.graphics.ui_font.get_linesize()
        self._text(design.ROLE_LABELS[role], (x, y + 2), theme.PANEL_TEXT_DIM)
        cx = x + 80
        calibre = f"{b['calibre']:g} in." if b else "none"
        self._button(pygame.Rect(cx, y, 22, lh + 4), "<", lambda: self.calibre(role, -1), accent=TAB_ACCENT, enabled=edit)
        self._text(calibre, (cx + 26, y + 2), theme.PANEL_TEXT)
        self._button(pygame.Rect(cx + 74, y, 22, lh + 4), ">", lambda: self.calibre(role, 1), accent=TAB_ACCENT, enabled=edit)
        nx = cx + 104
        self._button(pygame.Rect(nx, y, 22, lh + 4), "-", lambda: self.count(role, -1), accent=TAB_ACCENT,
                     enabled=edit and b is not None)
        self._text(f"x{b['count']}" if b else "-", (nx + 26, y + 2), theme.PANEL_TEXT)
        self._button(pygame.Rect(nx + 58, y, 22, lh + 4), "+", lambda: self.count(role, 1), accent=TAB_ACCENT,
                     enabled=edit and b is not None)
        mx = nx + 86
        mw = max(60, w - (mx - x) - 92)
        self._button(pygame.Rect(mx, y, mw, lh + 4), design.MOUNTS[b["mount"]]["label"] if b else "-",
                     lambda: self.mount(role), accent=TAB_ACCENT, enabled=edit and b is not None)
        rx = mx + mw + 4
        self._button(pygame.Rect(rx, y, 20, lh + 4), "-", lambda: self.rounds(role, -1), accent=TAB_ACCENT,
                     enabled=edit and b is not None)
        self._text(str(b["rounds"]) if b else "", (rx + 24, y + 2), theme.PANEL_TEXT_DIM)
        self._button(pygame.Rect(rx + 64, y, 20, lh + 4), "+", lambda: self.rounds(role, 1), accent=TAB_ACCENT,
                     enabled=edit and b is not None)


def line_h(window):
    return window.graphics.ui_font.get_linesize()


def design_label(kind):
    import navy as naval
    return naval.KIND_LABELS.get(kind, kind)


def design_short(kind):
    import navy as naval
    return naval.KIND_SHORT.get(kind, "")


def ship_size_of(plan):
    import navy as naval
    return naval.ship_size(plan.displacement, plan.length)
