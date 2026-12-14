"""The body: hands and memory. It never speaks on its own.

Everything the assistant says comes from the mind (Ollama, local, offline).
The body only executes action tags, keeps memory/notes on disk, opens
programs, and controls the PC. Zero canned personality lines anywhere.
"""
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time

import requests

from .launcher import load_or_scan, resolve_from_index, resolve_target
from . import forge

DATA_DIR = os.path.join(os.path.expanduser("~"), ".mobileai")


def trim_for_speech(text, limit=320):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if "." in cut:
        cut = cut[:cut.rfind(".") + 1]
    return cut.strip()


QUESTION_STOPS = re.compile(
    r"\b(who|what|when|where|why|how|is|are|was|were|the|a|an|in|of|on|did|do|does|"
    r"won|win|tell me|me|please|i want to know|can you)\b", re.I)


def clean_query(query):
    q = query.strip().rstrip("?.!")
    words = [w for w in q.split() if not QUESTION_STOPS.match(w)]
    return " ".join(words) if words else q


def wiki_answer(query):
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php",
                         params={"action": "query", "list": "search", "srsearch": query,
                                 "format": "json", "srlimit": 1}, timeout=15)
        hits = r.json().get("query", {}).get("search", [])
        if not hits:
            return None
        r2 = requests.get("https://en.wikipedia.org/api/rest_v1/page/summary/"
                          + requests.utils.quote(hits[0]["title"]), timeout=15)
        if r2.status_code == 200:
            extract = r2.json().get("extract")
            if extract:
                return trim_for_speech(extract)
    except Exception:
        pass
    return None


def web_answer(query):
    cleaned = clean_query(query)
    answer = wiki_answer(query) or wiki_answer(cleaned)
    if answer:
        return answer
    try:
        r = requests.get("https://api.duckduckgo.com/",
                         params={"q": cleaned or query, "format": "json", "no_html": 1}, timeout=15)
        data = r.json()
        if data.get("AbstractText"):
            return trim_for_speech(data["AbstractText"])
        for topic in data.get("RelatedTopics", []):
            if isinstance(topic, dict) and topic.get("Text"):
                return trim_for_speech(topic["Text"])
    except Exception:
        pass
    try:
        r = requests.get("https://en.wikipedia.org/api/rest_v1/page/summary/" + requests.utils.quote(query),
                         timeout=15)
        if r.status_code == 200:
            extract = r.json().get("extract")
            if extract:
                return extract
    except Exception:
        pass
    return None


class Body:
    def __init__(self, say=None, data_dir=None):
        self.say = say or (lambda text: None)
        self.data_dir = data_dir or DATA_DIR
        os.makedirs(self.data_dir, exist_ok=True)
        self.memory_file = os.path.join(self.data_dir, "memory.json")
        self.notes_file = os.path.join(self.data_dir, "notes.txt")
        self.timers = []

    def _load_json(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_json(self, path, obj):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def memory(self):
        return self._load_json(self.memory_file)

    def remember(self, key, value):
        mem = self.memory()
        mem[key.strip()] = value.strip()
        self._save_json(self.memory_file, mem)

    def forget(self, key):
        mem = self.memory()
        mem.pop(key.strip(), None)
        self._save_json(self.memory_file, mem)

    def read_notes(self):
        try:
            with open(self.notes_file, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            return ""

    def add_note(self, text):
        with open(self.notes_file, "a", encoding="utf-8") as f:
            f.write(text + "\n")

    def clear_notes(self):
        if os.path.exists(self.notes_file):
            os.remove(self.notes_file)

    def set_timer(self, amount, unit, label=""):
        seconds = amount * {"second": 1, "seconds": 1, "minute": 60, "minutes": 60,
                            "hour": 3600, "hours": 3600}.get(unit, 60)
        msg = ("%s — time is up!" % label) if label else "Time is up!"
        timer = threading.Timer(seconds, lambda: self.say(msg))
        timer.daemon = True
        timer.start()
        self.timers.append(timer)

    def take_screenshot(self):
        try:
            import pyautogui
            path = os.path.join(os.path.expanduser("~"), "Pictures")
            os.makedirs(path, exist_ok=True)
            fpath = os.path.join(path, "max-shot-%d.png" % int(time.time()))
            pyautogui.screenshot(fpath)
            return "Screenshot saved to Pictures."
        except Exception:
            return "Screenshots need: pip install pyautogui"

    def open_app(self, name):
        if sys.platform != "win32" and "/" not in name and "." not in name:
            target = None
        else:
            target = None
        try:
            resolved = resolve_target(name)
            if resolved is not None:
                kind, val = resolved
                if sys.platform == "win32":
                    os.startfile(val)
                else:
                    subprocess.Popen(["xdg-open", val])
                return ""
        except Exception:
            pass
        try:
            index = load_or_scan(self.data_dir)
            path = resolve_from_index(name, index)
            if path:
                if sys.platform == "win32":
                    os.startfile(path)
                else:
                    subprocess.Popen(["xdg-open", path])
                return ""
        except Exception:
            pass
        return "I couldn't find a program or site called %s on this PC. Say 'refresh apps' if you installed it recently." % name

    def set_volume(self, direction):
        try:
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vol = cast(interface, POINTER(IAudioEndpointVolume))
            current = vol.GetMasterVolumeLevelScalar() * 100
            if direction == "mute":
                vol.SetMute(1, None)
                return ""
            step = 10 if direction == "up" else -10
            vol.SetMasterVolumeLevelScalar(min(100, max(0, current + step)) / 100.0, None)
            return ""
        except Exception:
            return "Volume control needs the pycaw package — run: pip install pycaw"

    def lock_pc(self):
        if sys.platform == "win32":
            subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
            return ""
        return "Locking works on Windows."

    def sleep_pc(self):
        if sys.platform == "win32":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState 0,1,0"])
            return ""
        return "Sleeping works on Windows."

    def shutdown_pc(self, cancel=False):
        if sys.platform != "win32":
            return "Shutting down works on Windows."
        if cancel:
            subprocess.Popen(["shutdown", "/a"])
            return "Shutdown cancelled."
        subprocess.Popen(["shutdown", "/s", "/t", "30"])
        return "Shutting down in 30 seconds. Say 'cancel shutdown' to stop it."

    def system_facts(self):
        ram = "unknown"
        try:
            import psutil
            ram = "%d GB" % round(psutil.virtual_memory().total / (1024 ** 3))
        except Exception:
            try:
                ram = "%d GB" % round(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / (1024 ** 3))
            except Exception:
                pass
        return "OS %s, %s RAM, CPU %s" % (platform.system(), ram, platform.processor())

    def run(self, kind, arg):
        """Execute one action tag. Returns a short outcome string or ''. Never chats."""
        try:
            if kind == "open":
                return self.open_app(arg)
            if kind == "search":
                return web_answer(arg) or ""
            if kind == "note":
                self.add_note(arg)
                return ""
            if kind == "remember":
                if "=" in arg:
                    key, value = arg.split("=", 1)
                    self.remember(key, value)
                return ""
            if kind == "forget":
                self.forget(arg)
                return ""
            if kind == "timer":
                parts = arg.split(":", 1)
                amount = int(re.sub(r"[^0-9]", "", parts[0]) or 0)
                label = parts[1].strip() if len(parts) > 1 else ""
                unit = "minute"
                low = arg.lower()
                if "second" in low:
                    unit = "second"
                elif "hour" in low:
                    unit = "hour"
                if amount > 0:
                    self.set_timer(amount, unit, label)
                return ""
            if kind == "volume":
                return self.set_volume(arg if arg in ("up", "down", "mute") else "mute")
            if kind == "lock":
                return self.lock_pc()
            if kind == "sleep":
                return self.sleep_pc()
            if kind == "shutdown":
                return self.shutdown_pc(cancel=arg.strip().lower() == "cancel")
            if kind == "screenshot":
                return self.take_screenshot()
            if kind == "code":
                name, _, code = arg.partition("|")
                ok, message = forge.write_skill(self.data_dir, name, code)
                return message if not ok else ""
            if kind == "skill":
                name, _, sarg = arg.partition("|")
                out = forge.run_skill(self.data_dir, name, sarg, self)
                return out or ""
            if kind == "forget_skill":
                forge.delete_skill(self.data_dir, arg.strip())
                return ""
        except Exception:
            return ""
        return ""

    def built_skills(self):
        try:
            return forge.list_skills(self.data_dir)
        except Exception:
            return []
