"""Treaties: regard between governments, military access, naval basing rights, alliances and
claims (treaties.py)."""
import contextlib
import io

import treaties
from politics import War
from test_simulation_logistics import sim  # noqa: F401  (fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def player(sim):
    return sim.people_manager.get_player()


def hold_diplomacy(sim, value=True):
    sim.diplomacy.player_override = value


def rich(sim):
    p = player(sim)
    p.influence_points, p.action_points = 500, 10
    return p


def start_war(sim, a, b, kind="war"):
    war = War(id=len(sim.wars) + 1, name=f"{a}-{b}", side_a=[a], side_b=[b], kind=kind,
              started=(sim.current_year, sim.current_month, sim.current_day))
    sim.wars.append(war)
    sim.diplomacy.note_start(war)
    return war


# --- Regard ------------------------------------------------------------------------------------

def test_regard_has_visible_reasons(sim):
    d = sim.diplomacy
    reasons = dict(d.relation_breakdown("URU", "BRA"))
    assert reasons["Old ties"] == 15
    # Brazil backs the Batllistas, of the governing Colorados.
    assert any(r.startswith("Backs the") and v == treaties.BACKS_GOVERNMENT for r, v in reasons.items())
    # Uruguay claims Rincon de Artigas from Rio Grande do Sul, so Brazil holds it against Uruguay.
    assert d.claims_by("URU", on="BRA") == [32]
    assert dict(d.relation_breakdown("BRA", "URU"))["Claims 1 of our provinces"] == treaties.CLAIM_REGARD
    # Argentina backs the opposition Blancos.
    assert d.relation("URU", "ARG") < 0
    start_war(sim, "URU", "ARG")
    assert d.relation("URU", "ARG") == -100


def test_regard_fades(sim):
    d = sim.diplomacy
    before = d.relation("BRA", "URU")
    d.add_relation_mod("BRA", "URU", "Sent a gift", 10, 2)
    assert d.relation("BRA", "URU") == before + 10
    d.treaties_month()
    assert d.relation("BRA", "URU") == before + 10
    d.treaties_month()
    assert d.relation("BRA", "URU") == before


# --- Requests ----------------------------------------------------------------------------------

def test_requests_need_diplomacy_and_weigh_regard_and_strength(sim):
    d = sim.diplomacy
    hold_diplomacy(sim, False)
    ok, why = d.can_request("access", "URU", "BRA")
    assert not ok and "government" in why
    hold_diplomacy(sim)
    score, need, parts = d.request_score("access", "URU", "BRA")
    assert need == treaties.NEEDS["access"] and dict(parts)["Their regard for us"] == d.relation("BRA", "URU")
    assert dict(parts)["We are at peace"] == treaties.AT_PEACE
    # Brazil's federal army and Rio Grande do Sul's outnumber Uruguay's: the strength term hurts.
    assert -treaties.STRENGTH_CAP <= dict(parts)["Our strength against theirs"] < 0
    assert score == sum(v for _, v in parts)
    d.add_relation_mod("BRA", "URU", "Test", 20, 12)              # a friendlier Brazil grants it
    ok, text = d.request("access", "URU", "BRA")
    assert ok, text
    assert d.has_access("URU", "BRA") and not d.has_access("BRA", "URU")
    assert d.pact("access", "URU", "RGS") is not None            # a state counts with its nation
    ok, why = d.can_request("access", "URU", "BRA")
    assert not ok and "already" in why


def test_a_refusal_waits_and_is_remembered(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    d.add_relation_mod("ARG", "URU", "Test", -60, 12)
    before = d.relation("URU", "ARG")
    ok, text = d.request("alliance", "URU", "ARG")
    assert not ok and "refuses" in text
    assert d.relation("URU", "ARG") == before + treaties.REFUSED_MEMORY[0]
    ok, why = d.can_request("alliance", "URU", "ARG")
    assert not ok and "recently" in why
    sim.tick_count += 24 * (treaties.REQUEST_COOLDOWN_DAYS + 1)
    assert d.can_request("alliance", "URU", "ARG")[0]


def test_basing_needs_ports_and_makes_them_allied(sim):
    d, navy = sim.diplomacy, sim.navy
    hold_diplomacy(sim)
    port = next(p for p in d._ports_of("BRA"))
    start_war(sim, "URU", "ARG")
    from navy import ALLIED, NEUTRAL
    assert navy.port_standing("URU", port) == NEUTRAL
    d.add_relation_mod("BRA", "URU", "Test", 80, 12)
    ok, text = quiet(d.request, "basing", "URU", "BRA")
    assert ok, text
    assert navy.port_standing("URU", port) == ALLIED
    # Opening its ports to Uruguay angers Argentina.
    assert any(m[0] == "ARG" and m[1] == "BRA" for m in d.relation_mods)


def test_access_opens_neutral_land_at_war(sim):
    d, inc = sim.diplomacy, sim.incursions
    hold_diplomacy(sim)
    start_war(sim, "URU", "ARG")
    assert 32 in inc.neutral_land("URU")
    d.add_relation_mod("BRA", "URU", "Test", 80, 12)
    assert quiet(d.request, "access", "URU", "BRA")[0]
    assert 32 not in inc.neutral_land("URU")
    unit = next(u for u in sim._all_units() if u.nation == "URU" and getattr(u, "soldiers", 0) > 0)
    unit.location = 32
    assert inc.host_of(unit) is None


def test_a_grantor_that_turns_against_us_withdraws(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    d.add_relation_mod("BRA", "URU", "Test", 80, 1)
    assert d.request("access", "URU", "BRA")[0]
    d.treaties_month()                 # the boost fades; the claim and the rest leave Brazil cool
    d.add_relation_mod("BRA", "URU", "Insult", -80, 6)
    d.treaties_month()
    assert not d.has_access("URU", "BRA")


# --- Alliances ---------------------------------------------------------------------------------

def test_an_ai_ally_answers_the_call(sim):
    d = sim.diplomacy
    hold_diplomacy(sim, False)
    d._add_pact("alliance", "BRA", "URU")
    d.add_relation_mod("BRA", "URU", "Test", 50, 12)
    war = start_war(sim, "ARG", "URU")              # Argentina attacks Uruguay
    d.check_calls()
    assert "BRA" in war.side_b and d.calls[f"{war.id}|BRA"] == "joined"


def test_an_ai_ally_that_dislikes_us_breaks_the_alliance(sim):
    d = sim.diplomacy
    hold_diplomacy(sim, False)
    d._add_pact("alliance", "BRA", "URU")
    d.add_relation_mod("BRA", "URU", "Test", -80, 12)
    war = start_war(sim, "ARG", "URU")
    d.check_calls()
    assert "BRA" not in war.side_b and not d.allied("BRA", "URU")
    assert any(m[2] == "Betrayed our alliance" for m in d.relation_mods)


def test_the_player_is_asked_to_honour_an_alliance(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    d._add_pact("alliance", "URU", "BRA")
    war = start_war(sim, "ARG", "BRA")
    quiet(d.check_calls)
    fired = next(f for f in sim.events.pending if f.event.id.startswith("call_"))
    sim.events.apply(fired, 0)                       # honour it
    assert "URU" in war.side_b


def test_alliance_needs_more_than_access(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    d.add_relation_mod("BRA", "URU", "Test", 40, 12)
    score, need, _ = d.request_score("alliance", "URU", "BRA")
    assert need > treaties.NEEDS["access"]
    assert d.request_score("access", "URU", "BRA")[0] >= treaties.NEEDS["access"]


# --- Claims ------------------------------------------------------------------------------------

def test_claims_only_on_neighbouring_land_and_cost_influence(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    p = rich(sim)
    border = d.claimable("URU", "BRA")
    assert border and all(prov.province_id != 32 for prov in border)
    far = next(prov for prov in sim.game_map.provinceObjects
               if not prov.iswater and d._root(prov.owner) == "BRA" and prov not in border and prov.province_id != 32)
    assert not d.can_claim("URU", far.province_id)[0]
    ip = p.influence_points
    ok, text = d.make_claim("URU", border[0].province_id)
    assert ok, text
    assert p.influence_points == ip - treaties.CLAIM_IP
    assert d.drop_claim("URU", border[0].province_id)[0]


def test_pressing_claims_starts_a_war_and_peace_cedes_only_the_claims(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    rich(sim)
    ok, text = quiet(d.press_claims, "URU", "BRA")
    assert ok, text
    war = sim.wars[-1]
    assert war.kind == "war" and war.side_a == ["URU"] and war.side_b == ["BRA"]
    assert sim.at_war("URU", "RGS")
    # Uruguay holds the claim and one other Brazilian province.
    other = next(prov for prov in d.claimable("URU", "BRA"))
    for pid in (32, other.province_id):
        sim.game_map.set_province_controller(pid, "URU")
    quiet(d.make_peace, war, "URU", ["enemy_surrenders"])
    assert sim.game_map.get_province_object_by_id(32).owner == "URU"
    assert d._root(sim.game_map.get_province_object_by_id(other.province_id).owner) == "BRA"
    assert d.claims_by("URU") == []


def test_cannot_press_claims_on_an_ally_or_without_a_claim(sim):
    d = sim.diplomacy
    hold_diplomacy(sim)
    rich(sim)
    assert not d.can_press_claims("URU", "ARG")[0]
    d._add_pact("alliance", "URU", "BRA")
    assert not d.can_press_claims("URU", "BRA")[0]


def test_treaties_survive_a_save(sim):
    import copy
    import json
    import savegame
    d = sim.diplomacy
    d._add_pact("access", "URU", "BRA")
    d.add_relation_mod("BRA", "URU", "Test", 7, 5)
    data = json.loads(json.dumps(savegame.build_save(sim)))
    d.pacts.clear()
    d.relation_mods.clear()
    quiet(savegame.load_into, sim, copy.deepcopy(data))
    d = sim.diplomacy
    assert d.has_access("URU", "BRA") and ["BRA", "URU", "Test", 7, 5] in d.relation_mods
    assert d.claims_by("URU") == [32] and d.base_relations
