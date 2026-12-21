"""The debug console (' key): DEBUG on, then TAG, FOG, REV, LOG, EYE and ACT."""
from types import SimpleNamespace

import pygame

import debugConsole
from debugConsole import DebugConsole

from test_simulation_logistics import sim  # noqa: F401  (fixture)


class FakeGame:
    def __init__(self, simulation):
        self.simulation = simulation
        self.graphics = SimpleNamespace(fog_of_war=1)
        self.nation = simulation.player_nation

    def _on_player_nation_changed(self, tag):
        self.nation = tag


def console(sim, enabled=True, tmp_path=None, monkeypatch=None):
    if tmp_path is not None:
        monkeypatch.setattr(debugConsole, "LOG_FILE", tmp_path / "debug_log.txt")
    con = DebugConsole(FakeGame(sim))
    if enabled:
        con.execute("DEBUG on")
    return con


def last(con):
    return con.lines[-1][0]


def key(k, unicode=""):
    return SimpleNamespace(key=k, unicode=unicode)


def test_the_quote_key_opens_and_closes_the_bar():
    con = DebugConsole(SimpleNamespace(simulation=None))
    assert con.handle_key(key(pygame.K_QUOTE, "'")) and con.open
    assert con.handle_key(key(pygame.K_a, "a")) and con.text == "a"      # typing goes to the bar
    assert con.handle_key(key(pygame.K_QUOTE, "'")) and not con.open
    assert not con.handle_key(key(pygame.K_a, "a"))                      # closed: the game gets keys


def test_commands_need_debug_mode(sim):
    con = console(sim, enabled=False)
    con.execute("FOG")
    assert "DEBUG on" in last(con)
    assert con.game.graphics.fog_of_war == 1
    con.execute("debug on")
    assert con.enabled


def test_fog_turns_the_fog_of_war_off_and_on(sim):
    con = console(sim)
    con.execute("FOG")
    assert con.game.graphics.fog_of_war == 0
    con.execute("FOG on")
    assert con.game.graphics.fog_of_war == 1


def test_tag_plays_another_nation(sim):
    con = console(sim)
    old = sim.people_manager.get_player()
    con.execute("TAG ARG")
    player = sim.people_manager.get_player()
    assert sim.player_nation == "ARG" and con.game.nation == "ARG"
    assert player.nation == "ARG" and player.Personality == 0
    assert old.Personality != 0                       # the old player is a character again


def test_tag_plays_a_person(sim):
    con = console(sim)
    person = next(p for p in sim.people_manager.people_list[1:]
                  if p is not None and p.alive and p.nation == "COR" and p.age >= 18)
    personality = person.Personality
    con.execute(f"TAG {person.id}")
    assert sim.people_manager.get_player() is person and sim.player_nation == "COR"
    con.execute("TAG 1")
    assert person.Personality == personality          # given back when left


def test_tag_rejects_unknown_nations(sim):
    con = console(sim)
    con.execute("TAG XYZ")
    assert "No nation" in last(con) and sim.player_nation == "URU"


def test_rev_fires_the_revolt(sim):
    con = console(sim)
    con.execute("REV")
    assert sim.politics.nation_politics("URU").civil_war is not None
    con.execute("REV")
    assert "already" in last(con)


def test_eye_reveals_everything(sim):
    con = console(sim)
    player = sim.people_manager.get_player()
    stranger = next(p for p in sim.people_manager.people_list[1:]
                    if p is not None and p.nation == "ARG" and not sim.politics.reveals(player, p, "loyalty"))
    con.execute("EYE")
    assert sim.politics.reveals(player, stranger, "loyalty") and sim.politics.knowledge(player, stranger) == 100
    con.execute("EYE off")
    assert not sim.politics.reveals(player, stranger, "loyalty")


def test_log_mirrors_messages_to_the_console_and_a_file(sim, tmp_path, monkeypatch):
    con = console(sim, tmp_path=tmp_path, monkeypatch=monkeypatch)
    con.execute("LOG")
    sim.politics.add_log("ARG", "Something happens in Buenos Aires.")
    assert "Something happens in Buenos Aires." in last(con)
    assert "Something happens in Buenos Aires." in (tmp_path / "debug_log.txt").read_text(encoding="utf-8")
    con.execute("LOG off")
    sim.politics.add_log("ARG", "Nobody hears this.")
    assert all("Nobody hears this." not in line for line, _ in con.lines)
    assert sim.debug_sink is None


def test_act_shows_what_characters_do(sim):
    con = console(sim)
    con.execute("ACT")
    for _ in range(6):
        sim.politics.npc_actions("URU")
    acts = [line for line, color in con.lines if color == debugConsole.ACT_COLOR]
    assert acts and all("[URU]" in line for line in acts)


def test_a_failing_command_reports_instead_of_crashing(sim, monkeypatch):
    con = console(sim)
    monkeypatch.setattr(sim, "start_civil_war", lambda *a: 1 / 0)
    con.execute("REV")
    assert "failed" in last(con)


def test_inf_sets_a_majors_influence(sim):
    con = console(sim)
    con.execute("INF ARG 66")
    assert sim.diplomacy.entry("URU", "ARG")["influence"] == 66
    con.execute("INF XYZ 10")
    assert "no influence" in last(con)


def test_peace_ends_the_war_on_the_given_terms(sim):
    con = console(sim)
    con.execute("REV")
    war = sim.politics.nation_politics("URU").civil_war
    con.execute("PEACE enemy_surrenders amnesty")
    assert not war.active and sim.politics.nation_politics("URU").civil_war is None
    con.execute("PEACE")
    assert "at peace" in last(con)


def test_dip_sets_who_holds_diplomacy(sim):
    con = console(sim)
    con.execute("DIP on")
    assert sim.diplomacy.player_override is True and sim.diplomacy.player_controls()[0]
    con.execute("DIP off")
    assert not sim.diplomacy.player_controls()[0]
    con.execute("DIP auto")
    assert sim.diplomacy.player_override is None


def test_morale_sets_a_nations_units(sim):
    con = console(sim)
    con.execute("MORALE URU 40")
    assert all(u.morale == 40 for u in sim.morale.units_of("URU"))
    assert "URU morale" in last(con)


def test_diplolog_shows_the_attempts(sim):
    con = console(sim)
    con.execute("DIPLOLOG")
    assert "No diplomacy" in last(con)
    con.execute("REV")
    con.execute("AID BLA")
    con.execute("DIPLOLOG")
    assert "[aid]" in last(con)


def test_arrest_asks_for_an_order(sim):
    con = console(sim)
    con.execute("ARREST")
    assert sim.events.current() is not None and sim.events.current().event.id.startswith("arrest_")


def test_aiarmy_and_plan(sim):
    con = console(sim)
    con.execute("AIARMY on")
    assert sim.ai_commands_player_army
    con.execute("PLAN")
    assert "at peace" in last(con)
    con.execute("REV")
    con.execute("PLAN BLA")
    assert "objective" in last(con)
    con.execute("AIARMY off")
    assert not sim.ai_commands_player_army


def test_the_logistics_log_prints_only_once_logi_turns_it_on(sim, capsys, monkeypatch):
    import logisticsLog
    monkeypatch.setattr(logisticsLog, "ENABLED", False)
    con = console(sim)
    manager = sim.logistic_man[0]
    capsys.readouterr()
    manager.add_logistics_hub(999001)
    manager._debug("planner note")
    assert "999001" not in capsys.readouterr().out
    con.execute("LOGI on")
    assert logisticsLog.enabled() and "Logistics log on" in last(con)
    manager.add_logistics_hub(999002)
    manager._debug("planner note")
    out = capsys.readouterr().out
    assert "999002" in out and "[LOGI]" in out
    con.execute("LOGI")
    assert not logisticsLog.enabled()
