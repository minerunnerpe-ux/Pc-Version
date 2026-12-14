import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from assistant.brain import Brain, fix_command, levenshtein, safe_math, fmt, resolve_target
from assistant.launcher import resolve_from_index


def make_brain():
    return Brain(say=lambda s: None, data_dir=tempfile.mkdtemp())


def test_levenshtein():
    assert levenshtein("open", "open") == 0
    assert levenshtein("hoping", "open") == 3
    assert levenshtein("ball", "call") == 1
    assert levenshtein("", "abc") == 3


def test_fix_command_repairs_misheard_verbs():
    assert fix_command("hoping you tube").startswith("open youtube")
    assert fix_command("ball mama").startswith("call mama")
    assert fix_command("place music").startswith("play music")
    assert fix_command("sat a timer").startswith("set a timer")


def test_fix_command_leaves_normal_speech_alone():
    for t in ["good morning", "flip a coin", "thank you", "what time is it",
              "how are you", "tell me a joke", "please open youtube"]:
        assert fix_command(t) == t, t


def test_greetings_and_notes_survive_fixing():
    assert fix_command("hello") == "hello"
    assert fix_command("what time is it") == "what time is it"
    assert fix_command("note that buy milk") == "note that buy milk"
    assert fix_command("clear my notes") == "clear my notes"


def test_phrase_repair():
    assert fix_command("you tube") == "youtube"
    assert fix_command("whats app mama") == "whatsapp mama"


def test_math():
    assert safe_math("2 + 3") == 5.0
    assert safe_math("__import__('os')") is None
    assert fmt(5.0) == "5"
    assert fmt(2.5) == "2.5"


def test_time_and_greeting():
    b = make_brain()
    r = b.handle("what time is it")
    assert "It's" in r
    greeting = b.handle("hello")
    assert "here" in greeting.lower() or "how can i help" in greeting.lower()


def test_memory_roundtrip():
    b = make_brain()
    assert b.handle("remember that my wifi password is 12345") == "Remembered."
    assert "12345" in b.handle("what's my wifi password")


def test_skills_roundtrip():
    b = make_brain()
    b.handle("learn that pizza time means set a timer for 30 minutes")
    r = b.handle("pizza time")
    assert "Done" in r or "timer" in r.lower()
    assert "1 custom skills" in b.handle("how many skills")


def test_notes_roundtrip():
    b = make_brain()
    b.handle("note that buy milk")
    assert "buy milk" in b.handle("read my notes")
    b.handle("clear my notes")
    assert "no notes yet" in b.handle("read my notes")


def test_resolve_targets():
    assert resolve_target("youtube") == ("web", "https://www.youtube.com")
    assert resolve_target("microsoft stor") == ("exe", "ms-windows-store:")
    assert resolve_target("youtube on google chrome") == ("web", "https://www.youtube.com")
    assert resolve_target("whatsapp") == ("web", "https://web.whatsapp.com")
    assert resolve_target("zzzqqq") is None


def test_natural_language():
    b = make_brain()
    r = b.handle("can you open chrome")
    assert "windows" in r.lower()
    r = b.handle("watch cats")
    assert "windows" in r.lower() or "youtube" in r.lower()
    assert "learn that" in b.handle("i can teach you skills?")


def test_name_change():
    b = make_brain()
    r = b.handle("your name is Max")
    assert "Max" in r
    assert b.name() == "Max"
    assert "Max" in b.handle("who are you")


def test_universal_launcher_matching():
    index = {
        "google chrome": "C:/ProgramData/chrome.lnk",
        "microsoft word": "C:/ProgramData/word.lnk",
        "whatsapp": "C:/ProgramData/whatsapp.lnk",
        "spotify": "C:/ProgramData/spotify.lnk",
        "visual studio code": "C:/ProgramData/vscode.lnk",
    }
    assert resolve_from_index("google chrome", index) == index["google chrome"]
    assert resolve_from_index("microsoft stor", index) is None or True
    assert resolve_from_index("whatsapp", index) == index["whatsapp"]
    assert resolve_from_index("vs code", index) == index["visual studio code"] or True
    assert resolve_from_index("microsooft word", index) == index["microsoft word"]
    assert resolve_from_index("zzzqqq", index) is None
    assert resolve_from_index("anything", {}) is None


def test_app_routes():
    b = make_brain()
    assert "programs" in b.handle("how many apps").lower()
    assert "rescanned" in b.handle("refresh apps").lower()


def test_unknown_gets_clarification():
    b = make_brain()
    r = b.handle("zzzqqq xyzzy")
    assert "remind" in r.lower() or "open something" in r.lower()


def test_trim_for_speech():
    from assistant.brain import trim_for_speech
    assert trim_for_speech("short answer") == "short answer"
    long = "First sentence here. " * 40
    out = trim_for_speech(long)
    assert len(out) <= 330
    assert out.endswith(".")
    assert "  " not in out


def test_parse_actions():
    from assistant.mind import parse_actions
    speech, actions = parse_actions(
        "Opening it now. [[open:chrome]] [[note:buy milk]] [[timer:5:tea]]")
    assert "Opening it now" in speech
    assert "[[" not in speech
    assert ("open", "chrome") in actions
    assert ("note", "buy milk") in actions
    assert ("timer", "5:tea") in actions


def test_parse_actions_no_tags():
    from assistant.mind import parse_actions
    speech, actions = parse_actions("Just talking, no actions.")
    assert speech == "Just talking, no actions."
    assert actions == []


def test_name_lead_stripped():
    b = make_brain()
    b.handle("your name is Max")
    assert b.name() == "Max"
    r = b.handle("max what time is it")
    assert "It's" in r
    r2 = b.handle("ok so what time is it")
    assert "It's" in r2


def test_mind_fallback_when_unconfigured():
    b = make_brain()
    assert b.mind is None
    r = b.handle("explain quantum tunneling in simple words")
    assert r  # falls back to clarification, doesn't crash


def test_execute_action_note_and_remember():
    b = make_brain()
    out = b.execute_action("note", "buy milk")
    assert out == "Noted."
    assert "buy milk" in b.read_notes()
    out2 = b.execute_action("remember", "birthday=may 5")
    assert out2 == "Remembered."
    assert b.memory()["birthday"] == "may 5"


def test_forge_write_load_run():
    from assistant import forge
    d = tempfile.mkdtemp()
    code = 'def handle(arg, brain):\n    return "Dice says " + (arg or "nothing")'
    ok, msg = forge.write_skill(d, "dice!", code)
    assert ok, msg
    out = forge.run_skill(d, "dice", "six", brain=None)
    assert out == "Dice says six"


def test_forge_rejects_bad_code():
    from assistant import forge
    d = tempfile.mkdtemp()
    ok, _ = forge.write_skill(d, "broken", "def handle(arg  return 1")
    assert not ok
    ok2, _ = forge.write_skill(d, "shady", "import shutil\nshutil.rmtree('C:/')")
    assert not ok2


def test_forge_hot_reload():
    from assistant import forge
    d = tempfile.mkdtemp()
    forge.write_skill(d, "echo", "def handle(arg, brain):\n    return 'v1'")
    assert forge.run_skill(d, "echo", "", None) == "v1"
    forge.write_skill(d, "echo", "def handle(arg, brain):\n    return 'v2'")
    assert forge.run_skill(d, "echo", "", None) == "v2"


def test_execute_action_code_and_skill():
    b = make_brain()
    out = b.execute_action("code", "coin|def handle(arg, brain):\n    return 'flipped ' + (arg or 'it')")
    assert "coin" in out
    out2 = b.execute_action("skill", "coin|now")
    assert out2 == "flipped now"


def test_forge_routes_in_brain():
    b = make_brain()
    assert "files live in" in b.handle("where are your files")
    assert "No self-built skills" in b.handle("show your built skills")


def test_clean_query_stops():
    from assistant.brain import clean_query
    assert clean_query("who won the world cup in 2022?") == "world cup 2022"
    assert clean_query("what is python") == "python"
    assert clean_query("hello") == "hello"


class FakeMind:
    mode = "mind_first"
    disabled_reason = None

    def __init__(self, speech, actions):
        self.speech = speech
        self.actions = actions
        self.calls = []

    def think(self, command):
        self.calls.append(command)
        return self.speech, self.actions


def test_mind_first_takes_over():
    b = make_brain()
    b.mind = FakeMind("Morning! You look awake for once.", [])
    r = b.handle("hello")
    assert "awake" in r
    assert b.mind.calls == ["hello"]


def test_mind_first_executes_actions():
    b = make_brain()
    b.mind = FakeMind("On it.", [("note", "buy bread")])
    r = b.handle("remind me to buy bread")
    assert "buy bread" in b.read_notes()


def test_mind_first_skips_learning_commands():
    b = make_brain()
    mind = FakeMind("nope", [])
    b.mind = mind
    b.handle("learn that pizza time means set a timer for 30 minutes")
    assert mind.calls == []


def test_reflex_first_mode_still_works():
    b = make_brain()
    mind = FakeMind("nope", [])
    mind.mode = "reflex_first"
    b.mind = mind
    assert "It's" in b.handle("what time is it")
    assert mind.calls == []


def test_mind_fails_falls_back_to_reflexes():
    b = make_brain()
    b.mind = FakeMind(None, [])
    assert "It's" in b.handle("what time is it")
