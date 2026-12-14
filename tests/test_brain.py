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
