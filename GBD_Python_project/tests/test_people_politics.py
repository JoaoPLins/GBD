"""Names, factions and the player's character actions."""
import contextlib
import io

from test_simulation_logistics import sim  # noqa: F401  (pytest fixture)


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


def blanco(sim, **wanted):
    politics = sim.politics
    for person in sim.people_manager.people_list[2:]:
        if person.nation == "URU" and person.party == 2 and person.age >= 18 and not politics.leaders_of(person) \
                and all(getattr(person, k) == v for k, v in wanted.items()):
            return person
    raise AssertionError("no such Blanco")


def test_people_have_names_in_their_language(sim):
    people = sim.people_manager.people_list[1:]
    assert all(isinstance(p.name, str) and isinstance(p.familyName, str) for p in people)
    names = sim.people_manager.names
    for person in people:
        language = "pt" if person.nation in ("BRA", "RGS") else "es"
        if person.id in sim.people_manager.important_people:
            continue
        assert person.name in names[language]["first"]
        assert person.familyName in names[language]["family"]


def test_factions_inside_parties(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    assert politics.faction_name(player.faction) == "Army faction"
    assert politics.faction(player.faction).party == player.party == 1
    for person in sim.people_manager.people_list[1:]:
        if person.nation == "URU":
            assert politics.faction(person.faction).party == person.party
        else:
            assert person.faction == 0
    batlle = sim.people_manager.get_person(sim.politics.nation_politics("URU").head_of_state)
    assert politics.faction_name(batlle.faction) == "Batllistas"
    assert politics.faction(batlle.faction).leader_id == batlle.id
    assert all(f.leader_id for f in politics.factions.values())


def test_faction_mates_like_each_other(sim):
    politics = sim.politics
    a = blanco(sim)
    b = next(p for p in sim.people_manager.people_list[2:] if p.party == 2 and p.id != a.id)
    b.faction = a.faction
    assert ("Same faction", 15) in politics.opinion_breakdown(a, b)
    b.faction = next(f.id for f in politics.party_factions(2) if f.id != a.faction)
    assert all(reason != "Same faction" for reason, _ in politics.opinion_breakdown(a, b))


def test_militancy_pushes_toward_the_rising(sim):
    politics = sim.politics
    pm = sim.people_manager
    batlle = pm.get_person(politics.nation_politics("URU").head_of_state)
    saravia = pm.get_person(politics.party(2).leader_id)
    person = blanco(sim)

    def joins(faction, loyalty):
        person.faction, person.loyalty = faction, loyalty
        return politics.joins_rising(person, saravia, batlle)

    # Doctores (-15) hold back at loyalties where Saravistas (+25) already ride.
    assert any(joins(4, loyalty) and not joins(5, loyalty) for loyalty in range(0, 101))
    assert all(joins(4, loyalty) for loyalty in range(0, 101) if joins(5, loyalty))


def test_talk_reveals_and_has_a_cooldown(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    target = blanco(sim)
    target.playerInfo = 0
    assert not politics.knows(player, target)
    result = quiet(politics.do_action, "talk", player, target)
    assert result.success and "talk with" in result.message
    assert target.playerInfo >= 20
    ok, why = politics.action_available("talk", player, target)
    assert not ok and "days" in why
    sim.tick_count += 24 * 7
    assert politics.action_available("talk", player, target)[0]


def test_approach_success_and_failure(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    target = blanco(sim)
    before = politics.opinion(target, player)
    assert quiet(politics.do_action, "approach", player, target, roll=1).success
    assert politics.opinion(target, player) == before + 20
    other = blanco(sim, Personality=target.Personality) if False else next(
        p for p in sim.people_manager.people_list[2:] if p.party == 2 and p.id != target.id and p.age >= 18
        and not politics.leaders_of(p))
    before = politics.opinion(other, player)
    assert not quiet(politics.do_action, "approach", player, other, roll=100).success
    assert politics.opinion(other, player) == before - 5


def test_convert_depends_on_party_loyalty_and_personality(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    target = blanco(sim)
    target.Personality = 4
    target.party_loyalty = 20
    easy = politics.action_chance("convert", player, target)
    target.Personality = 1
    target.party_loyalty = 95
    hard = politics.action_chance("convert", player, target)
    assert easy > hard
    old_faction = target.faction
    mate = next(p for p in sim.people_manager.people_list[2:] if p.faction == old_faction and p.id != target.id)
    result = quiet(politics.do_action, "convert", player, target, roll=1)
    assert result.success
    assert target.party == 1 and target.faction == player.faction
    assert ("Turncoat", -30) in politics.opinion_breakdown(mate, target)
    # Leaders can't be converted.
    saravia = sim.people_manager.get_person(politics.party(2).leader_id)
    assert not politics.action_available("convert", player, saravia)[0]


def test_recruit_into_faction(sim):
    politics = sim.politics
    player = sim.people_manager.get_person(1)
    colorado = next(p for p in sim.people_manager.people_list[2:] if p.party == 1 and p.faction != player.faction
                    and p.age >= 18 and not politics.leaders_of(p))
    assert not politics.action_available("recruit", player, blanco(sim))[0]   # other party
    assert quiet(politics.do_action, "recruit", player, colorado, roll=1).success
    assert colorado.faction == player.faction
