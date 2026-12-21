"""Regime change: a war to put a faction in power in another country, and the garrison that
keeps it there. Mixed into DiplomacyManager (diplomacy.py); shown in the Diplomacy window's
Relations panel.

* Declaring it (the player while holding diplomacy, 1 AP and 75 IP): at peace with a country
  that has politics, not an ally, for a faction of one of its parties that doesn't hold the
  presidency now (its leader alive). It is a war of kind "regime", fought as any war; the
  defender's allies are called in.
* Won (the defender surrenders): the faction's party governs, its leader is president, its
  people take the ministries they can fill, the bar goes to rule by decree (-50) and tension to
  40. The new government regards the installer well; the deposed president doesn't forget. The
  installer gets military access and basing rights there (kept while the regime lasts) and backs
  the faction (an influence entry, so it may intervene for it in a rising). No land changes hands.
* The garrison: the regime needs the installer's men on the country's land, a third of the
  country's own army when it was installed (at least 500). Every month with enough men stability
  rises 10 and tension falls 3; short of them stability falls up to 20 and tension rises up to 8
  (by the shortfall). At 0 the regime falls: the deposed party rises against it (or simply takes
  the government back if it has no rising), and the country turns on the installer. After 24
  months at 75 stability or more the regime stands on its own and the troops may go home.
* A regime also ends when someone else takes the government (a rising, an election of a
  president, a pact) or the installer goes to war with it.
"""
REGIME_AP = 1
REGIME_IP = 75
GARRISON_SHARE = 0.33          # of the country's own men when installed
GARRISON_MIN = 500
STABILITY_START = 50
STABILITY_UP = 10              # a month with the garrison in place
STABILITY_DOWN = 20            # a month with no garrison at all (less by the share present)
TENSION_DOWN = 3
TENSION_UP = 8
SETTLE_STABILITY = 75
SETTLE_MONTHS = 24
INSTALLED_TENSION = 40.0
INSTALLED_BALANCE = -50.0
GRATITUDE = (30, 120)          # the new government's regard for the installer (value, months)
DEPOSED_GRUDGE = (-40, 60)
FALLEN_GRUDGE = (-40, 60)      # the country, once the regime falls
BACKED_INFLUENCE = 50.0


class RegimeMixin:
    """Regime change wars and the regimes they install (see the module docstring)."""

    def _regime_state(self):
        if not hasattr(self, "regimes"):
            self.regimes = []          # {by, nation, party, faction, deposed, since, needed, stability, months, settled_months}
            self.regime_aims = {}      # war id (str) -> {by, nation, faction}
        return self

    # --- Choices -------------------------------------------------------------------------

    def regime_factions(self, by, nation):
        """Factions of the country's parties that could be put in power: not the president's."""
        politics = getattr(self.sim, "politics", None)
        state = politics.nation_politics(self._root(nation)) if politics is not None else None
        if state is None:
            return []
        head = self.sim.people_manager.get_person(state.head_of_state)
        found = []
        for party_id in state.parties:
            for faction in politics.party_factions(party_id):
                leader = self.sim.people_manager.get_person(faction.leader_id)
                if leader is None or not leader.alive or (head is not None and head.faction == faction.id):
                    continue
                if getattr(faction, "navy", False):
                    continue
                found.append(faction)
        return sorted(found, key=lambda f: f.id)

    def regime_of(self, nation):
        """The regime standing in the country (installed by someone), or None."""
        self._regime_state()
        root = self._root(nation)
        return next((r for r in self.regimes if r["nation"] == root), None)

    def can_regime_change(self, by, nation, faction_id, by_player=True):
        self._regime_state()
        by, nation = self._root(by), self._root(nation)
        politics = getattr(self.sim, "politics", None)
        if politics is None or politics.nation_politics(nation) is None:
            return False, "They have no politics to change."
        if by == nation or not self.can_deal_with(nation) or not self.can_deal_with(by):
            return False, "Not a government we can make war on."
        if self.sim.at_war(by, nation):
            return False, "We are at war with them already."
        if self.allied(by, nation):
            return False, "They are our ally."
        regime = self.regime_of(nation)
        if regime is not None and regime["by"] == by:
            return False, "Our regime governs there already."
        if faction_id not in {f.id for f in self.regime_factions(by, nation)}:
            return False, "That faction holds power already (or has no leader)."
        if by_player:
            if not self.player_controls()[0]:
                return False, "The government handles diplomacy."
            player = self.sim.people_manager.get_player()
            if player is not None and (player.action_points < REGIME_AP or player.influence_points < REGIME_IP):
                return False, f"Needs {REGIME_AP} AP and {REGIME_IP} IP."
        return True, ""

    def declare_regime_change(self, by, nation, faction_id, by_player=True):
        """War to put the faction in power. Returns (ok, text)."""
        ok, why = self.can_regime_change(by, nation, faction_id, by_player)
        if not ok:
            return False, why
        from politics import War
        sim = self.sim
        by, nation = self._root(by), self._root(nation)
        faction = sim.politics.faction(faction_id)
        if by_player:
            player = sim.people_manager.get_player()
            if player is not None:
                player.action_points -= REGIME_AP
                player.influence_points -= REGIME_IP
        war = War(id=len(sim.wars) + 1, name=f"{self._name(by)} war for the {faction.name}", side_a=[by],
                  side_b=[nation], kind="regime", started=(sim.current_year, sim.current_month, sim.current_day))
        sim.wars.append(war)
        self.note_start(war)
        self.regime_aims[str(war.id)] = {"by": by, "nation": nation, "faction": int(faction_id)}
        leader = sim.people_manager.get_person(getattr(faction, "leader_id", 0) or 0)
        sim.announce_war(war, f"{self._name(by)} declares war on {self._name(nation)} to put the {faction.name}"
                              f"{' of ' + sim._person_name(leader) if leader is not None else ''} in power there.")
        for pact in [p for p in self.pacts if p["kind"] != "alliance" and {p["a"], p["b"]} == {by, nation}]:
            self.pacts.remove(pact)
        self._bump()
        text = f"{self._name(by)} declares war on {self._name(nation)} to put the {faction.name} in power!"
        for tag in (by, nation):
            self._log(tag, text)
        self.record("war", by, nation, text, war)
        self.check_calls()
        return True, text

    # --- Installing ----------------------------------------------------------------------

    def regime_peace(self, war, winners):
        """make_peace for a regime war the attacker won: install the faction. Text, or None
        when this isn't such a peace."""
        self._regime_state()
        aim = self.regime_aims.get(str(war.id))
        if aim is None or winners is None or aim["by"] not in {self._root(t) for t in winners}:
            return None
        return self.install_regime(aim["by"], aim["nation"], aim["faction"])

    def install_regime(self, by, nation, faction_id):
        self._regime_state()
        sim = self.sim
        politics = sim.politics
        by, nation = self._root(by), self._root(nation)
        state = politics.nation_politics(nation)
        faction = politics.faction(faction_id)
        if state is None or faction is None:
            return "Nobody could be put in power."
        people = sim.people_manager
        old_head = people.get_person(state.head_of_state)
        deposed = state.ruling_party
        leader = people.get_person(faction.leader_id)
        state.ruling_party = faction.party
        state.coalition = []
        if leader is not None:
            state.head_of_state = leader.id
        state.balance = INSTALLED_BALANCE
        state.tension = INSTALLED_TENSION
        if hasattr(politics, "new_government"):
            politics.new_government(nation)
            for spec in politics.ministry_specs(nation):
                person = politics.best_minister(nation, spec["key"], faction=faction.id)
                if person is not None:
                    politics.appoint_minister(nation, spec["key"], person, "the new regime")
        if old_head is not None and leader is not None and old_head.id != leader.id:
            politics.add_opinion_modifier(old_head, leader.id, "Took power with foreign bayonets", *DEPOSED_GRUDGE)
            old_head.influence = max(0, old_head.influence - 30)
        if hasattr(politics, "_factions_changed"):
            politics._factions_changed()
        self.regimes = [r for r in self.regimes if r["nation"] != nation]
        needed = max(GARRISON_MIN, int(round(self.strength([nation]) * GARRISON_SHARE)))
        self.regimes.append({"by": by, "nation": nation, "party": int(faction.party), "faction": int(faction.id),
                             "deposed": int(deposed), "since": self._date(), "needed": needed,
                             "stability": float(STABILITY_START), "months": 0, "settled_months": 0})
        self.add_relation_mod(nation, by, "Put us in power", *GRATITUDE)
        for kind in ("access", "basing"):
            if kind == "basing" and not self._ports_of(nation):
                continue
            self._add_pact(kind, by, nation)
            pact = self.pact(kind, by, nation)
            if pact is not None:
                pact["regime"] = True
        entry = self.entry(nation, by)
        if entry is None:
            self.influence.append({"nation": nation, "major": by, "backs": [int(faction.id)],
                                   "influence": BACKED_INFLUENCE, "base": BACKED_INFLUENCE / 2,
                                   "threshold": 75.0, "intervened": None})
        elif faction.id not in entry["backs"]:
            entry["backs"] = list(entry["backs"]) + [int(faction.id)]
        text = (f"The {faction.name} take power in {self._name(nation)}"
                + (f": {leader.name} {leader.familyName} is president" if leader is not None else "")
                + f". {self._name(by)} must keep {needed} men there to hold the regime up.")
        for tag in (by, nation):
            self._log(tag, text)
        self.record("regime", by, nation, text)
        return text

    # --- The garrison ----------------------------------------------------------------------

    def garrison(self, regime):
        """The installer's men on the country's land."""
        root = self._root
        game_map = self.sim.game_map
        total = 0
        for unit in self.sim._all_units():
            if root(getattr(unit, "nation", None)) != regime["by"] or getattr(unit, "soldiers", 0) <= 0:
                continue
            province = game_map.get_province_object_by_id(getattr(unit, "location", None))
            if province is not None and not province.iswater and root(getattr(province, "owner", None)) == regime["nation"]:
                total += int(unit.soldiers)
        return total

    def regime_text(self, regime):
        politics = self.sim.politics
        faction = politics.faction(regime["faction"])
        men = self.garrison(regime)
        if regime.get("settled"):
            return f"The {getattr(faction, 'name', '?')} stand on their own."
        return (f"{self._name(regime['by'])}'s regime: the {getattr(faction, 'name', '?')}, stability "
                f"{regime['stability']:.0f}; {men} of {regime['needed']} men garrison it")

    def regimes_month(self):
        """Stability and tension follow the garrison; a regime falls, stands, or is gone."""
        self._regime_state()
        politics = getattr(self.sim, "politics", None)
        if politics is None:
            return
        for regime in list(self.regimes):
            state = politics.nation_politics(regime["nation"])
            if state is None:
                self.regimes.remove(regime)
                continue
            if state.ruling_party != regime["party"] or self.sim.at_war(regime["by"], regime["nation"]):
                self._end_regime(regime, "is gone")
                continue
            if regime.get("settled"):
                continue
            regime["months"] += 1
            share = min(1.0, self.garrison(regime) / max(1, regime["needed"]))
            if share >= 1.0:
                regime["stability"] = min(100.0, regime["stability"] + STABILITY_UP)
                state.tension = max(0.0, state.tension - TENSION_DOWN)
            else:
                short = 1.0 - share
                regime["stability"] = max(0.0, regime["stability"] - STABILITY_DOWN * short)
                state.tension = min(100.0, state.tension + TENSION_UP * short)
            if regime["stability"] >= SETTLE_STABILITY:
                regime["settled_months"] += 1
            else:
                regime["settled_months"] = 0
            if regime["stability"] <= 0:
                self._fall(regime, state)
            elif regime["settled_months"] >= SETTLE_MONTHS:
                regime["settled"] = True
                for pact in self.pacts:
                    if pact.get("regime") and pact["a"] == regime["by"] and pact["b"] == regime["nation"]:
                        pact.pop("regime", None)
                text = f"The regime in {self._name(regime['nation'])} stands on its own: the garrison may go home."
                for tag in (regime["by"], regime["nation"]):
                    self._log(tag, text)
                self.record("regime", regime["by"], regime["nation"], text)

    def _end_regime(self, regime, how):
        if regime in self.regimes:
            self.regimes.remove(regime)
        for pact in self.pacts:
            if pact.get("regime") and pact["a"] == regime["by"] and pact["b"] == regime["nation"]:
                pact.pop("regime", None)
        text = f"{self._name(regime['by'])}'s regime in {self._name(regime['nation'])} {how}."
        for tag in (regime["by"], regime["nation"]):
            self._log(tag, text)
        self.record("regime", regime["by"], regime["nation"], text)

    def _fall(self, regime, state):
        """No garrison, no regime: the deposed party takes the country back."""
        sim, politics = self.sim, self.sim.politics
        deposed = politics.party(regime["deposed"])
        self._end_regime(regime, "falls")
        self.add_relation_mod(regime["nation"], regime["by"], "Imposed a puppet on us", *FALLEN_GRUDGE)
        war = None
        if deposed is not None and deposed.rebel_tag and state.civil_war is None and regime["deposed"] in state.parties:
            war = sim.start_civil_war(regime["nation"], regime["deposed"])
        if war is None and deposed is not None:
            state.ruling_party = regime["deposed"]
            if deposed.leader_id:
                state.head_of_state = deposed.leader_id
            if hasattr(politics, "new_government"):
                politics.new_government(regime["nation"])
            for kind in ("access", "basing"):
                if self.pact(kind, regime["by"], regime["nation"]) is not None:
                    self.end_pact(kind, regime["by"], regime["nation"], by=regime["nation"], why="the regime fell")
