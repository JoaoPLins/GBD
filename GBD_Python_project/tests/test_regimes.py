"""Regime change: a war to put a faction in power and the garrison that keeps it (regimes.py)."""
import contextlib
import io

import regimes
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def ready(sim):
    sim.diplomacy.player_override = True
    p = sim.people_manager.get_player()
    p.influence_points, p.action_points = 500, 10
    return p


def modernistas(sim):
    return next(f for f in sim.politics.factions.values() if f.name.startswith("Modernista"))


def place(sim, nation, men, province):
    """Put nation's biggest units, up to men soldiers, on province."""
    placed = 0
    for unit in sorted((u for u in sim._all_units() if u.nation == nation and getattr(u, "soldiers", 0) > 0),
                       key=lambda u: -u.soldiers):
        if placed >= men:
            break
        unit.location = province
        placed += unit.soldiers
    return placed


def argentine_province(sim):
    return next(p.province_id for p in sim.game_map.provinceObjects
                if not p.iswater and sim.diplomacy._root(p.owner) == "ARG")


def win(sim, war):
    quiet(sim.diplomacy.make_peace, war, "URU", ["enemy_surrenders"])


def test_who_can_be_put_in_power(sim):
    d = sim.diplomacy
    ready(sim)
    names = {f.name for f in d.regime_factions("URU", "ARG")}
    assert "Roquistas" not in names                      # Roca's faction holds the presidency
    assert modernistas(sim).name in names
    assert not d.can_regime_change("URU", "BRA", modernistas(sim).id)[0]   # Brazil has no politics
    d.player_override = False
    assert not d.can_regime_change("URU", "ARG", modernistas(sim).id)[0]


def test_a_won_regime_war_installs_the_faction(sim):
    d, politics = sim.diplomacy, sim.politics
    p = ready(sim)
    faction = modernistas(sim)
    ip = p.influence_points
    ok, text = quiet(d.declare_regime_change, "URU", "ARG", faction.id)
    assert ok, text
    war = sim.wars[-1]
    assert war.kind == "regime" and war.side_a == ["URU"] and war.side_b == ["ARG"]
    assert p.influence_points == ip - regimes.REGIME_IP
    owners = {pr.province_id: pr.owner for pr in sim.game_map.provinceObjects}
    win(sim, war)
    state = politics.nation_politics("ARG")
    head = sim.people_manager.get_person(state.head_of_state)
    assert head.id == faction.leader_id and state.ruling_party == faction.party
    assert state.balance == regimes.INSTALLED_BALANCE
    assert {pr.province_id: pr.owner for pr in sim.game_map.provinceObjects} == owners   # no land changes
    regime = d.regime_of("ARG")
    assert regime["by"] == "URU" and regime["needed"] >= regimes.GARRISON_MIN
    assert d.has_access("URU", "ARG") and d.has_basing("URU", "ARG")
    assert any(r == "Put us in power" for r, _ in d.relation_breakdown("ARG", "URU"))
    minister = politics.minister("ARG", "war")
    assert minister is not None and minister.faction == faction.id


def test_without_a_garrison_the_regime_falls(sim):
    d, politics = sim.diplomacy, sim.politics
    ready(sim)
    faction = modernistas(sim)
    quiet(d.declare_regime_change, "URU", "ARG", faction.id)
    win(sim, sim.wars[-1])
    regime = d.regime_of("ARG")
    state = politics.nation_politics("ARG")
    tension = state.tension
    quiet(d.regimes_month)
    assert regime["stability"] == regimes.STABILITY_START - regimes.STABILITY_DOWN
    assert state.tension == tension + regimes.TENSION_UP
    for _ in range(3):
        quiet(d.regimes_month)
    assert d.regime_of("ARG") is None
    # The PAN took power from the PAN's own faction: the deposed party governs again.
    assert state.ruling_party == regime["deposed"]
    assert any(r == "Imposed a puppet on us" for r, _ in d.relation_breakdown("ARG", "URU"))


def test_a_garrison_holds_it_and_it_stands_alone_in_time(sim):
    d = sim.diplomacy
    ready(sim)
    quiet(d.declare_regime_change, "URU", "ARG", modernistas(sim).id)
    win(sim, sim.wars[-1])
    regime = d.regime_of("ARG")
    assert place(sim, "URU", regime["needed"], argentine_province(sim)) >= regime["needed"]
    assert d.garrison(regime) >= regime["needed"]
    quiet(d.regimes_month)
    assert regime["stability"] == regimes.STABILITY_START + regimes.STABILITY_UP
    for _ in range(regimes.SETTLE_MONTHS + 3):
        quiet(d.regimes_month)
    assert regime.get("settled")
    assert not d.pact("access", "URU", "ARG").get("regime")      # an ordinary pact now


def test_garrison_rights_are_not_withdrawn_while_the_regime_lasts(sim):
    d = sim.diplomacy
    ready(sim)
    quiet(d.declare_regime_change, "URU", "ARG", modernistas(sim).id)
    win(sim, sim.wars[-1])
    d.add_relation_mod("ARG", "URU", "Test", -150, 12)
    quiet(d.treaties_month)
    assert d.has_access("URU", "ARG")


def test_losing_a_regime_war_installs_nobody(sim):
    d, politics = sim.diplomacy, sim.politics
    ready(sim)
    head = politics.nation_politics("ARG").head_of_state
    quiet(d.declare_regime_change, "URU", "ARG", modernistas(sim).id)
    quiet(d.make_peace, sim.wars[-1], "URU", ["we_surrender"])
    assert d.regime_of("ARG") is None and politics.nation_politics("ARG").head_of_state == head
