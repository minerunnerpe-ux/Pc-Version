"""Mobile AI on PC — same person as the phone app.

Text mode (no microphone needed):   python -m assistant.main --text
Voice mode (mic + speakers):        python -m assistant.main
"""
import os
import sys
import time

from .brain import Brain
from .mind import Mind
from .mouth import Mouth


def beep():
    try:
        if sys.platform == "win32":
            import winsound
            winsound.Beep(880, 120)
        else:
            print("\a")
    except Exception:
        print("\a")


def run_text(brain, mouth):
    print("=== %s — text mode. Type a command, or 'quit' to exit. ===" % brain.name())
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        if line.lower() in ("quit", "exit"):
            break
        reply = brain.handle(line)
        if reply:
            mouth.speak(reply)


def run_voice(brain, mouth):
    from .ear import Ear
    ear = Ear(progress=mouth.speak)
    wake = "hey " + brain.name().lower().strip()
    wake_words = {w for w in wake.replace("hey mobile ai", "hey phone").split() if len(w) > 2}
    print("=== Listening for '%s' — Ctrl+C to stop. ===" % wake)
    while True:
        text = ear.listen_once(seconds=5.0)
        if not text:
            continue
        lowered = text.lower()
        if any(w in lowered for w in wake_words):
            beep()
            mouth.speak("Yes?")
            command = ear.listen_once(seconds=7.0)
            if command:
                reply = brain.handle(command)
                if reply:
                    mouth.speak(reply)
        time.sleep(0.2)


def main():
    mouth = Mouth()
    brain = Brain(say=mouth.speak)
    mind = Mind(brain.data_dir, name_provider=brain.name)
    brain.mind = mind
    if mind.disabled_reason:
        print()
        print("=" * 62)
        print("  MIND IS OFF — Max is running on reflexes only right now.")
        print("  No personality, no skill-building, no real answers.")
        print("  Fix: get a FREE key at https://console.groq.com")
        print("  Then put it in this file:")
        if os.name == "nt":
            print("    C:\\Users\\<you>\\.mobileai\\mind.json")
        else:
            print("    ~/.mobileai/mind.json")
        print('  Content: {"provider": "groq", "model": "llama-3.3-70b-versatile",')
        print('            "api_key": "gsk_..."}')
        print("  Then restart Max. It takes 2 minutes.")
        print("=" * 62)
        print()

    if "--text" in sys.argv:
        run_text(brain, mouth)
    else:
        run_voice(brain, mouth)


if __name__ == "__main__":
    main()
