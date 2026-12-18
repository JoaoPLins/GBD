"""Economy window (E): the nation's money, its ports and merchant ships, weapons bought abroad
and who is rich.

- Finances: the army's share of the revenue and the profit tax (-/+ while our faction holds the
  finance ministry), the treasury, the army's funds and last month's accounts (economy.py).
- Ports and ships: export goods waiting in each port, and every merchant ship with its owner and
  where its voyage stands (abroad: beyond the edge of the map).
- Buy abroad: weapons the foreign powers sell, at their price; -/+ set how many, Buy pays from
  the army's funds and the next ship of ours to that country brings them. The orders below.
- Richest: the wealthiest people of the nation and what they own (names open the People window).
"""

import pygame

import uiTheme as theme
from logisticsWindow import LogisticsWindow, PersonLink, CANCEL_ACCENT, ROW_ACCENT_UP, ROW_ACCENT_DOWN, GOOD, WARN

TAB_ACCENT = (70, 84, 104)
TAB_ON = (126, 104, 52)
BUY_STEPS = (10, 100, 1000)


def economy_step(key):
    from economy import BUDGET_STEP
    return BUDGET_STEP[key]


class EconomyWindow(LogisticsWindow):
    def __init__(self, graphics):
        super().__init__(graphics)
        self.amounts = {}            # equipment id -> pieces to buy
        self.last_text = ""

    # --- State --------------------------------------------------------------

    def simulation(self):
        return getattr(self.game, "simulation", None)

    def economy(self):
        sim = self.simulation()
        return getattr(sim, "economy", None) if sim is not None else None

    def tag(self):
        return self.graphics.player_nation_tag

    def change_amount(self, equipment_id, delta):
        self.amounts[equipment_id] = max(0, self.amounts.get(equipment_id, 0) + delta)

    def buy(self, equipment_id):
        economy, sim = self.economy(), self.simulation()
        count = self.amounts.get(equipment_id, 0)
        if economy is None or not count:
            return
        with sim.state_lock:
            ok, text = economy.place_order(self.tag(), equipment_id, count)
        self.last_text = text
        if ok:
            self.amounts[equipment_id] = 0
        menu = getattr(self.graphics, "save_menu", None)
        if menu is not None:
            menu.show_message(text, not ok)

    # --- Sections -----------------------------------------------------------

    def _draw_finances(self, area, economy, tag):
        line_h = self.graphics.ui_font.get_linesize() + 2
        money = lambda points: economy.money(tag, points)
        book = economy.last_month.get(tag)
        lines = [
            ("Treasury", money(economy.treasury.get(tag, 0)), theme.PANEL_HEADER),
            ("Army funds", money(economy.army_funds.get(tag, 0)), GOOD if economy.army_funds.get(tag, 0) > 0 else WARN),
        ]
        payroll, _ = economy.payroll(tag)
        lines.append(("Soldiers' pay a month", money(payroll), theme.PANEL_TEXT))
        if book is None:
            estimate = economy.estimate_month(tag)
            lines.append(("", "", None))
            lines.append(("Expected a month (no month closed yet)", "", theme.PANEL_TEXT_DIM))
            lines.append(("  Profit taxes", money(estimate["taxes"]), theme.PANEL_TEXT))
            lines.append(("  Customs", money(estimate["customs"]), theme.PANEL_TEXT))
            lines.append(("  State property", money(estimate["state_income"]), theme.PANEL_TEXT))
            lines.append(("  Upkeep", money(-estimate["upkeep"]), theme.PANEL_TEXT))
        else:
            lines += [("", "", None), ("Last month: government", "", theme.PANEL_TEXT_DIM),
                      ("  Profit taxes", money(book["taxes"]), theme.PANEL_TEXT),
                      ("  Duties (exports, imports)", money(book["duties"]), theme.PANEL_TEXT),
                      ("  Customs", money(book["customs"]), theme.PANEL_TEXT),
                      ("  State property", money(book["state_income"]), theme.PANEL_TEXT),
                      ("  Upkeep of state buildings", money(-book["upkeep"]), theme.PANEL_TEXT),
                      ("  Government spending", money(-book["government"]), theme.PANEL_TEXT),
                      ("  To the army", money(-book["army_grant"]), theme.PANEL_HEADER),
                      ("Last month: army", "", theme.PANEL_TEXT_DIM),
                      ("  Soldiers' pay", money(-book["payroll"]), theme.PANEL_TEXT),
                      ("  Pay owed", money(book["unpaid_pay"]), WARN if book["unpaid_pay"] else theme.PANEL_TEXT_DIM),
                      ("  Bought from owners", money(-book["procurement"]), theme.PANEL_TEXT),
                      ("  Requisitioned", money(book["requisitioned"]), WARN if book["requisitioned"] else theme.PANEL_TEXT_DIM),
                      ("  Bought abroad", money(-book["imports"]), theme.PANEL_TEXT),
                      ("Exports", f"{book['export_tons']:,} t to port", theme.PANEL_TEXT),
                      ("  Carried by foreign ships", f"{book['foreign_tons']:,} t", theme.PANEL_TEXT_DIM),
                      ("  No room in port", f"{book['unsold_tons']:,} t", WARN if book["unsold_tons"] else theme.PANEL_TEXT_DIM)]
        y = self._draw_budget(area, economy, tag, line_h)
        for label, value, color in lines:
            if y + line_h > area.bottom:
                break
            if color is not None:
                self._text(label, (area.left + 4, y), color, width=area.width * 3 // 5)
                self._text(value, (area.left + area.width * 3 // 5, y), color, width=area.width * 2 // 5 - 8, align="right")
            y += line_h

    def _draw_budget(self, area, economy, tag, line_h):
        """The army's share of the revenue and the profit tax: -/+ while our faction holds the
        finance ministry, else who sets them. Returns the y below."""
        sim = self.simulation()
        holds = sim.player_holds_ministry("economy")
        taxes = economy.taxes(tag)
        y = area.top
        step_w = self.graphics.ui_font.size("+")[0] + 14
        for key, label in (("army_share", "Army's share of revenue"), ("profit_tax", "Profit tax")):
            value = float(taxes.get(key, 0))
            self._text(label, (area.left + 4, y), theme.PANEL_TEXT, width=area.width * 3 // 5)
            right = area.right - 8
            if holds:
                for sign in (1, -1):
                    rect = pygame.Rect(right - step_w, y - 1, step_w, line_h)
                    self._button(rect, "+" if sign > 0 else "-",
                                 lambda k=key, v=value, d=sign: self.set_rate(k, v + d * economy_step(k)),
                                 accent=ROW_ACCENT_UP if sign > 0 else ROW_ACCENT_DOWN)
                    right = rect.left - 4
            self._text(f"{value * 100:.0f}%", (area.left + area.width * 3 // 5, y), theme.PANEL_HEADER,
                       width=right - area.left - area.width * 3 // 5 - 4, align="right")
            y += line_h
        if not holds:
            self._text(sim.ministry_refusal("economy"), (area.left + 4, y), theme.PANEL_TEXT_DIM, width=area.width - 8)
            y += line_h
        return y + line_h // 2

    def set_rate(self, key, value):
        economy, sim = self.economy(), self.simulation()
        if economy is None or not sim.player_holds_ministry("economy"):
            return
        with sim.state_lock:
            economy.set_rate(self.tag(), key, value)

    def _draw_ports(self, area, economy, tag):
        sim = self.simulation()
        navy = getattr(sim, "navy", None)
        root = sim._get_root_nation_tag(tag)
        font_w = self.graphics.ui_font.size("0")[0]
        rows = []
        for port in sorted(economy.port_stock):
            if sim._get_root_nation_tag(economy._port_controller(port)) != root:
                continue
            stock = economy.port_stock[port]
            tons = sum(stock.values())
            goods = ", ".join(f"{t:,.0f} t {economy.good_name(g).lower()}" for g, t in sorted(stock.items()) if t >= 1)
            rows.append(([economy._name(port), f"{tons:,.0f} / {economy.port_capacity(port):,} t", goods or "-"],
                         [theme.PANEL_HEADER, WARN if tons >= economy.port_capacity(port) else theme.PANEL_TEXT,
                          theme.PANEL_TEXT_DIM], None))
        ships = []
        if navy is not None:
            ships = [s for s in sorted(navy.ships.values(), key=lambda s: s.id)
                     if s.civilian and sim._get_root_nation_tag(s.nation) == root]
        for ship in ships:
            owner = economy._person(getattr(ship, "owner_id", 0))
            owner_cell = PersonLink(f"{owner.name} {owner.familyName}", owner.id) if owner is not None else "State"
            rows.append(([f"{ship.name} ({ship.cargocapacity:,} t)", owner_cell, economy.voyage_text(ship.id)],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT, GOOD if ship.id in economy.voyages else theme.PANEL_TEXT_DIM],
                         None))
        widths = [font_w * 24, font_w * 22]
        widths.append(area.width - sum(widths))
        self._list(area, "ports", ["Port / ship", "Stock / owner", "Goods / voyage"], widths, rows)

    def _draw_buy(self, area, economy, tag):
        font = self.graphics.ui_font
        line_h = font.get_linesize()
        row_h = line_h + 8
        font_w = font.size("0")[0]
        items = economy.foreign_equipment()
        funds = economy.army_funds.get(tag, 0)
        self._text(f"The army has {economy.money(tag, funds)}. Weapons are paid now; our next ship to that country "
                   f"brings them.", (area.left + 4, area.top), theme.PANEL_TEXT_DIM, width=area.width - 8)
        top = area.top + line_h + 6
        orders = list(reversed(economy.orders_of(tag)))
        order_h = min(len(orders), 4) * row_h + (line_h + 8 if orders else 0)
        buy_area = pygame.Rect(area.left, top, area.width, area.bottom - top - order_h)
        button = row_h - 2
        step_w = font.size("+100")[0] + 10
        widths = [area.width - font_w * 50 - step_w * 4 - 30, font_w * 14, font_w * 12, font_w * 8,
                  step_w * 4 + 16, font_w * 16]
        rows = []
        for item, market in items:
            price = economy.import_price(item)
            amount = self.amounts.get(item.id, 0)

            def hook(row_rect, cols, item=item, amount=amount, price=price):
                x, _ = cols[4]
                cursor = x
                cursor += 8
                for step in BUY_STEPS:
                    rect = pygame.Rect(cursor, row_rect.top + 1, step_w, button)
                    self._button(rect, f"+{step}" if step < 1000 else "+1k",
                                 lambda step=step: self.change_amount(item.id, step), accent=ROW_ACCENT_UP)
                    cursor = rect.right + 2
                rect = pygame.Rect(cursor, row_rect.top + 1, step_w, button)
                self._button(rect, "0", lambda: self.change_amount(item.id, -amount), accent=ROW_ACCENT_DOWN,
                             enabled=amount > 0)
                x5, w5 = cols[5]
                rect = pygame.Rect(x5, row_rect.top + 1, w5 - 4, button)
                self._button(rect, f"Buy {economy.money(tag, price * amount)}" if amount else "Buy",
                             lambda: self.buy(item.id), accent=TAB_ON, enabled=amount > 0 and funds >= price * amount)

            rows.append(([f"{item.name} ({item.type_name})", economy.market_name(market), economy.money(tag, price),
                          f"{amount:,}", None, None],
                         [theme.PANEL_TEXT, theme.PANEL_TEXT_DIM, theme.PANEL_TEXT, GOOD if amount else theme.PANEL_TEXT_DIM,
                          None, None], hook))
        self._list(buy_area, "buy", ["Weapon", "From", "Each", "Buy", "", ""], widths, rows,
                   ["left", "left", "right", "right", "left", "left"])
        if orders:
            y = buy_area.bottom + 4
            self._text("Orders", (area.left + 4, y), theme.PANEL_HEADER)
            y += line_h + 4
            types = getattr(self.simulation(), "equipment_types", {}) or {}
            navy = getattr(self.simulation(), "navy", None)
            for order in orders[:4]:
                item = types.get(order["equipment"])
                ship = navy.ships.get(order["ship"]) if navy is not None and order["ship"] else None
                status = {"waiting": f"waiting for a ship{' (the ' + ship.name + ')' if ship else ''}",
                          "shipping": f"aboard the {ship.name if ship else '?'}",
                          "delivered": f"delivered to {economy._name(order['delivered_to'])}",
                          "lost": "lost at sea with the ship",
                          "partly delivered": f"partly delivered (no storage at {economy._name(order['delivered_to'])})"}
                text = (f"{order['count']:,} {item.name if item else '?'} from {economy.market_name(order['market'])} "
                        f"({economy.money(tag, order['cost'])}): {status.get(order['status'], order['status'])}")
                self._text(text, (area.left + 4, y), GOOD if order["status"] == "delivered" else theme.PANEL_TEXT,
                           width=area.width - 8)
                y += row_h

    def _draw_rich(self, area, economy, tag):
        font_w = self.graphics.ui_font.size("0")[0]
        rows = []
        for person in economy.richest(tag, 30):
            holdings = economy.holdings(person.id)
            ships = economy.ships_owned(person.id)
            kinds = {}
            for _, item in holdings:
                name = economy.building_info(item.building_type).get("name", item.name).lower()
                kinds[name] = kinds.get(name, 0) + 1
            owns = ", ".join(f"{n} {k}s" if n > 1 else k for k, n in sorted(kinds.items()))
            if ships:
                owns = (owns + ", " if owns else "") + ", ".join(f"the {s.name}" for s in ships)
            rows.append(([PersonLink(f"{person.name} {person.familyName}", person.id),
                          economy.money(tag, getattr(person, "wealth", 0)), owns or "-"],
                         [theme.PANEL_TEXT, GOOD, theme.PANEL_TEXT_DIM], None))
        widths = [font_w * 24, font_w * 14]
        widths.append(area.width - sum(widths))
        self._list(area, "rich", ["Person", "Wealth", "Owns"], widths, rows, ["left", "right", "left"])

    # --- Entry points -------------------------------------------------------

    def draw_open_button(self) -> None:
        """"Economy (E)" button beside the "Navy" one."""
        previous = getattr(self.graphics, "ship_design_window", None) or getattr(self.graphics, "diplomacy_window", None)
        anchor = getattr(previous, "open_button_rect", None)
        font = self.graphics.ui_font
        h = font.get_linesize() + 14
        left = (anchor.right + 5) if anchor is not None else 0
        strip = pygame.Rect(left, 0, font.size("Economy (E)")[0] + 34, h)
        self._panel(strip)
        self.open_button_rect = strip.inflate(-10, -8)
        theme.draw_button(self.graphics.screen, self.open_button_rect, "Economy (E)", font,
                          accent=TAB_ON if self.open else TAB_ACCENT)

    def draw(self) -> None:
        self._buttons = []
        self._scroll_areas = []
        if not self.open:
            self.rect = None
            return
        economy = self.economy()
        tag = self.tag()
        if economy is None or not tag:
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

        title = self.title_font.render("Economy", True, theme.PANEL_HEADER)
        screen.blit(title, (rect.left + 14, rect.top + 10))
        currency = economy.currency(tag)
        hint = (f"Money in {currency.get('name', 'pesos')}. Owners keep their profit and pay taxes; the government "
                f"hands the army its share; merchant ships carry the exports beyond the map.")
        self._text(hint, (rect.left + 30 + title.get_width(), rect.top + 14), theme.PANEL_TEXT_DIM,
                   width=rect.width - title.get_width() - 140)
        quit_rect = pygame.Rect(rect.right - 74, rect.top + 8, 62, title.get_height() + 4)
        self._button(quit_rect, "Close", self.close, accent=CANCEL_ACCENT)

        pad = 12
        inner = pygame.Rect(rect.left + pad, quit_rect.bottom + 10, rect.width - 2 * pad,
                            rect.bottom - quit_rect.bottom - 10 - pad)
        left = pygame.Rect(inner.left, inner.top, int(inner.width * 0.34), inner.height)
        right = pygame.Rect(left.right + pad, inner.top, inner.right - left.right - pad, inner.height)
        finances = pygame.Rect(left.left, left.top, left.width, int(left.height * 0.58))
        rich = pygame.Rect(left.left, finances.bottom + pad, left.width, left.bottom - finances.bottom - pad)
        ports = pygame.Rect(right.left, right.top, right.width, int(right.height * 0.45))
        buy = pygame.Rect(right.left, ports.bottom + pad, right.width, right.bottom - ports.bottom - pad)

        sim = self.simulation()
        with sim.state_lock:
            self._draw_finances(self._box(finances, "Finances"), economy, tag)
            self._draw_rich(self._box(rich, "The richest"), economy, tag)
            self._draw_ports(self._box(ports, "Ports and merchant ships"), economy, tag)
            self._draw_buy(self._box(buy, "Buy abroad"), economy, tag)
