"""Max — a person living on this PC. Terminal only, no fancy stuff.

Text mode (type, no mic):   python -m assistant.main --text
Voice mode (mic+speakers):  python -m assistant.main

Requirements: Ollama installed + `ollama pull llama3.2` once. That's the
whole brain — local, offline, no API keys, no scripted lines.
Memory syncs between PC and phone through a private GitHub Gist
(see ~/.mobileai/sync.json) whenever both are online.
"""
import os
import sys
import threading
import time

import requests

from .body import Body
from .mind import Mind
from .sync import configured, sync_once

SYNC_EVERY = 300


def beep():
    try:
        if sys.platform == "win32":
            import winsound
            winsound.Beep(880, 120)
        else:
            print("\a", end="", flush=True)
    except Exception:
        pass


def ollama_running(url):
    try:
        return requests.get(url.rstrip("/") + "/api/tags", timeout=4).status_code == 200
    except Exception:
        return False


def start_sync_loop(body):
    if not configured(body.data_dir):
        return

    def loop():
        while True:
            sync_once(body)
            time.sleep(SYNC_EVERY)

    t = threading.Thread(target=loop, daemon=True)
    t.start()


def main():
    text_only = "--text" in sys.argv
    body = Body(say=lambda s: print("Max: " + s) if not text_only else None)

    cfg_url = "http://localhost:11434"
    try:
        from .mind import load_config
        cfg_url = load_config(body.data_dir).get("url") or cfg_url
    except Exception:
        pass

    if not ollama_running(cfg_url):
        print("=" * 62)
        print("  Ollama is not running — that's Max's whole brain.")
        print("  One-time setup, no accounts, no API keys:")
        print("    1. Install from https://ollama.com/download")
        print("    2. In a terminal:  ollama pull llama3.2")
        print("       (about 2 GB, one time — it resumes if your internet cuts)")
        print("    3. Keep Ollama running, then start Max again.")
        print("=" * 62)
        sys.exit(1)

    mind = Mind(body, name_provider=lambda: body.memory().get("_name", "Max"))
    body.say("")

    start_sync_loop(body)

    if text_only:
        print("=== Max — text mode. Type anything, or 'quit' to exit. ===")
        while True:
            try:
                you = input("you> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not you:
                continue
            if you.lower() in ("quit", "exit"):
                break
            speech, actions = mind.think(you)
            if speech is None:
                err = mind.last_error or "unknown"
                print("Max: (mind hiccup: %s)" % err[:120])
                continue
            outcomes = []
            for kind, arg in actions:
                out = body.run(kind, arg)
                if out:
                    outcomes.append(out)
            reply = " ".join(x for x in ([speech] + outcomes) if x)
            print("Max: " + reply if reply else "Max: (done)")
    else:
        from .ear import Ear
        from .mouth import Mouth

        mouth = Mouth()
        body.say = lambda s: mouth.speak(s) if s else None
        ear = Ear()

        def handle(cmd):
            speech, actions = mind.think(cmd)
            if speech is None:
                mouth.speak("I couldn't reach my mind just now.")
                return
            outcomes = []
            for kind, arg in actions:
                out = body.run(kind, arg)
                if out:
                    outcomes.append(out)
            reply = " ".join(x for x in ([speech] + outcomes) if x)
            if reply:
                mouth.speak(reply)

        print("=== Max — voice mode. Ctrl+C to stop. ===")
        try:
            while True:
                heard = ear.listen_once()
                if heard:
                    beep()
                    handle(heard)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
