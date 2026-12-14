import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from assistant.body import Body, trim_for_speech, clean_query
from assistant.mind import parse_actions
from assistant import forge
from assistant import sync


def make_body():
    return Body(say=lambda s: None, data_dir=tempfile.mkdtemp())


def test_trim_for_speech():
    assert trim_for_speech("short answer") == "short answer"
    long = "First sentence here. " * 40
    out = trim_for_speech(long)
    assert len(out) <= 330
    assert out.endswith(".")
    assert "  " not in out


def test_clean_query_stops():
    assert clean_query("who won the world cup in 2022?") == "world cup 2022"
    assert clean_query("what is python") == "python"
    assert clean_query("hello") == "hello"


def test_parse_actions():
    speech, actions = parse_actions(
        "Opening it now. [[open:chrome]] [[note:buy milk]] [[timer:5:tea]]")
    assert "Opening it now" in speech
    assert "[[" not in speech
    assert ("open", "chrome") in actions
    assert ("note", "buy milk") in actions
    assert ("timer", "5:tea") in actions


def test_parse_actions_multiline_code():
    speech, actions = parse_actions(
        'Built it. [[code:hype|def handle(arg, body):\n    return "LETS GO"]]')
    assert ("code", "hype|def handle(arg, body):\n    return \"LETS GO\"") == actions[0]
    assert "[[" not in speech


def test_parse_actions_none():
    speech, actions = parse_actions("Just talking, no actions.")
    assert speech == "Just talking, no actions."
    assert actions == []


def test_body_memory_and_notes():
    b = make_body()
    b.remember("birthday", "may 5")
    assert b.memory()["birthday"] == "may 5"
    b.forget("birthday")
    assert "birthday" not in b.memory()
    b.add_note("buy milk")
    assert "buy milk" in b.read_notes()
    b.clear_notes()
    assert b.read_notes() == ""


def test_body_run_actions():
    b = make_body()
    b.run("remember", "wifi=password123")
    assert b.memory()["wifi"] == "password123"
    b.run("note", "call mama")
    assert "call mama" in b.read_notes()


def test_body_run_timer_sets_daemon():
    b = make_body()
    b.run("timer", "1:tea")
    assert len(b.timers) == 1
    b.timers[0].cancel()


def test_forge_write_load_run():
    d = tempfile.mkdtemp()
    code = 'def handle(arg, body):\n    return "Dice says " + (arg or "nothing")'
    ok, msg = forge.write_skill(d, "dice!", code)
    assert ok, msg
    out = forge.run_skill(d, "dice", "six", body=None)
    assert out == "Dice says six"


def test_forge_rejects_bad_code():
    d = tempfile.mkdtemp()
    ok, _ = forge.write_skill(d, "broken", "def handle(arg  return 1")
    assert not ok
    ok2, _ = forge.write_skill(d, "shady", "import shutil\nshutil.rmtree('C:/')")
    assert not ok2


def test_forge_hot_reload():
    d = tempfile.mkdtemp()
    forge.write_skill(d, "echo", "def handle(arg, body):\n    return 'v1'")
    assert forge.run_skill(d, "echo", "", None) == "v1"
    forge.write_skill(d, "echo", "def handle(arg, body):\n    return 'v2'")
    assert forge.run_skill(d, "echo", "", None) == "v2"


def test_body_code_and_skill_actions():
    b = make_body()
    out = b.run("code", "coin|def handle(arg, body):\n    return 'flipped ' + (arg or 'it')")
    assert out == ""
    out2 = b.run("skill", "coin|now")
    assert out2 == "flipped now"
    assert "coin" in b.built_skills()


def test_sync_merge_newest_wins():
    local = {"a": "local", "b": "local-b", "c": "only-local"}
    remote = {"a": {"value": "remote-newer", "ts": 9999999999},
              "b": {"value": "remote-older", "ts": 1}}
    merged_mem, blob = sync._merge(local, remote)
    assert merged_mem["a"] == "remote-newer"
    assert merged_mem["b"] == "local-b"
    assert merged_mem["c"] == "only-local"
    assert set(blob.keys()) == {"a", "b", "c"}


def test_sync_not_configured_is_off():
    b = make_body()
    assert sync.sync_once(b) == "off"


def test_sync_config_roundtrip():
    d = tempfile.mkdtemp()
    assert not sync.configured(d)
    sync._save_config(d, {"token": "x", "gist_id": ""})
    assert sync.configured(d)
    assert sync._config(d)["token"] == "x"
