"""Mobile AI's brain, ported to PC. Same person, same memory files, new body."""
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import datetime
import platform
import requests

from .launcher import load_or_scan, resolve_from_index, scan_shortcuts
from .mind import Mind, load_config as load_mind_config
from . import forge

DATA_DIR = os.path.join(os.path.expanduser("~"), ".mobileai")
MAX_DEPTH = 4

JOKES = [
    "Why don't scientists trust atoms? Because they make up everything!",
    "What do you call a fake noodle? An impasta!",
    "Why did the phone go to therapy? It lost all its contacts!",
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "What did the ocean say to the beach? Nothing, it just waved.",
    "What do you call cheese that isn't yours? Nacho cheese!",
]
FACTS = [
    "Honey never spoils. Archaeologists found 3000 year old honey that was still good to eat.",
    "An octopus has three hearts.",
    "A day on Venus is longer than its year.",
    "Your laptop has more computing power than the computers that sent humans to the Moon.",
    "Sharks existed on Earth before trees did.",
]
CLARIFICATIONS = [
    "Do you want a timer, a reminder, a note, or should I open something?",
    "Give me a bit more: should I remind you, note it, or open something?",
]

COMMAND_VERBS = [
    "open", "launch", "start", "run", "call", "dial", "send", "whatsapp",
    "message", "play", "pause", "stop", "skip", "next", "previous", "set",
    "turn", "make", "take", "remind", "wake", "cancel", "search", "google",
    "find", "look", "tell", "say", "give", "mute", "louder", "quieter",
    "brightness", "check", "show", "read", "remember", "learn", "forget",
    "answer", "decline", "hang", "again", "speak", "talk", "lock", "shut",
    "sleep", "screenshot", "type", "volume", "clear", "delete",
]
POLITENESS_WORDS = {
    "please", "hey", "hi", "ok", "okay", "could", "would", "can", "will",
    "just", "now", "the", "to", "me", "my", "you", "do", "does", "is",
    "and", "for", "let", "lets", "good", "nice", "well", "done",
    "cool", "food", "book", "mood", "wood", "hood", "so", "too", "very",
    "flip", "like", "love", "walk", "work", "cold", "best", "test",
    "rest", "light", "night", "right", "white", "wait", "want", "know",
    "high", "day", "way", "home", "song", "sing", "clock", "phone",
    "how", "thank", "than", "when", "then",
    "hello", "what", "that", "chat", "note", "notes",
}

WEBSITES = {
    "youtube": "https://www.youtube.com", "yt": "https://www.youtube.com",
    "whatsapp": "https://web.whatsapp.com", "whatsapp web": "https://web.whatsapp.com",
    "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com",
    "twitter": "https://x.com", "x": "https://x.com",
    "github": "https://www.github.com", "gmail": "https://mail.google.com",
    "google": "https://www.google.com", "maps": "https://www.google.com/maps",
    "netflix": "https://www.netflix.com", "reddit": "https://www.reddit.com",
    "chatgpt": "https://www.chatgpt.com", "telegram": "https://web.telegram.org",
}

WINDOWS_APPS = {
    "chrome": ["chrome"], "google chrome": ["chrome"],
    "edge": ["msedge"], "notepad": ["notepad"], "calculator": ["calc"],
    "calc": ["calc"], "explorer": ["explorer"], "files": ["explorer"],
    "file explorer": ["explorer"], "cmd": ["cmd"], "command prompt": ["cmd"],
    "powershell": ["powershell"], "paint": ["mspaint"], "word": ["winword"],
    "excel": ["excel"], "spotify": ["spotify"], "discord": ["discord"],
    "steam": ["steam"], "task manager": ["taskmgr"], "settings": ["ms-settings:"],
    "microsoft store": ["ms-windows-store:"], "store": ["ms-windows-store:"],
    "terminal": ["wt"], "vscode": ["code"], "code": ["code"],
}


def resolve_target(name):
    """Find an app or website by loose name. Returns ('web'|'exe', target) or None."""
    key = name.lower().strip().rstrip("?.!")
    table = {}
    for k, v in WEBSITES.items():
        table[k] = ("web", v)
    for k, v in WINDOWS_APPS.items():
        table.setdefault(k, ("exe", v[0]))
    if key in table:
        return table[key]
    contained = [(k, v) for k, v in table.items() if k in key]
    if contained:
        contained.sort(key=lambda kv: (key.index(kv[0]), -len(kv[0])))
        return contained[0][1]
    best, best_d = None, 10
    for k, v in table.items():
        d = levenshtein(key, k)
        if d < best_d:
            best_d, best = d, (k, v)
    if best is None:
        return None
    matched_key, matched = best
    if best_d <= (2 if len(key) >= 6 else 1):
        return matched
    if matched_key in key or key in matched_key:
        return matched
    return None


FILLERS = ["can you please ", "can you ", "could you ", "would you ", "please ",
           "kindly ", "i want to ", "i would like to ", "i need to ", "you can "]


LEADS = ["ok so ", "okay so ", "ok then ", "okay then ", "so ", "ok ", "okay ",
         "well ", "um ", "uh ", "listen ", "by the way "]


def strip_leads(t, assistant_name):
    changed = True
    while changed:
        changed = False
        name = assistant_name.lower().strip()
        if name and t.startswith(name + " ") and len(t) > len(name) + 1:
            t = t[len(name) + 1:].strip()
            changed = True
        for lead in LEADS:
            if t.startswith(lead) and len(t) > len(lead):
                t = t[len(lead):].strip()
                changed = True
    return t


def strip_fillers(t):
    changed = True
    while changed:
        changed = False
        for f in FILLERS:
            if t.startswith(f):
                t = t[len(f):].strip()
                changed = True
    t = re.sub(r"\s*for me\s*$", "", t).strip()
    return t


def levenshtein(a, b):
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]


def fix_command(t):
    s = (t.replace("what's app", "whatsapp").replace("whats app", "whatsapp")
          .replace("you tube", "youtube").replace("you tupe", "youtube")
          .replace("face book", "facebook"))
    words = [w for w in s.split(" ") if w]
    if not words:
        return s
    first = words[0]
    if len(first) < 3 or first in COMMAND_VERBS or first in POLITENESS_WORDS:
        return s
    best, best_score = None, 10 ** 9
    for v in COMMAND_VERBS:
        d = levenshtein(first, v)
        allowed = 1 if len(first) <= 3 else 2 if len(first) <= 5 else 3
        if 1 <= d <= allowed and d < best_score:
            best_score, best = d, v
    if best:
        return " ".join([best] + words[1:])
    return s


def safe_math(expr):
    if not re.fullmatch(r"[0-9+\-*/(). ]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
        return float(val)
    except Exception:
        return None


def fmt(n):
    if abs(n - round(n)) < 1e-9:
        return str(int(round(n)))
    return ("%.4f" % n).rstrip("0").rstrip(".")


class Brain:
    def __init__(self, say=None, data_dir=None, mind=None):
        self.say = say or (lambda text: None)
        self.data_dir = data_dir or DATA_DIR
        self.mind = mind
        os.makedirs(self.data_dir, exist_ok=True)
        self.skills_file = os.path.join(self.data_dir, "skills.json")
        self.memory_file = os.path.join(self.data_dir, "memory.json")
        self.notes_file = os.path.join(self.data_dir, "notes.txt")
        self.pending_learn = None
        self.last_action_command = None
        self.timers = []

    def _load_json(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_json(self, path, obj):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)

    def skills(self):
        return self._load_json(self.skills_file)

    def memory(self):
        return self._load_json(self.memory_file)

    def name(self):
        mem = self.memory()
        return mem.get("_assistant_name", "Mobile AI")

    def set_name(self, name):
        mem = self.memory()
        mem["_assistant_name"] = name
        self._save_json(self.memory_file, mem)

    def handle(self, raw, depth=0):
        if depth >= MAX_DEPTH:
            return ""
        try:
            return self._handle(raw, depth)
        except Exception as e:
            return "I hit a small snag: %s" % e

    def _handle(self, raw, depth):
        t = raw.strip().lower()
        if not t:
            return ""
        t = fix_command(t)
        if not re.search(r"[\u0600-\u06FF]", t):
            t = re.sub(r"\s+", " ", t).strip()
            t = strip_fillers(t)
            t = strip_leads(t, self.name())

        if re.search(r"where (are|r) (your|you) files|where do you live|your (file )?location", t):
            return "My files live in " + self.data_dir + " — skills in the skills folder."
        if re.search(r"(list|what|show).{0,12}(built|self.?built|forge)", t):
            names = forge.list_skills(self.data_dir)
            if not names:
                return "No self-built skills yet. Ask me to learn one and I'll write it myself."
            return "I built these skills myself: %s." % ", ".join(names)
        if t.startswith("run skill "):
            out = forge.run_skill(self.data_dir, t[10:].strip(), "", self)
            return out or "That skill doesn't exist or returned nothing."
        if t.startswith("delete skill "):
            name = t[13:].strip()
            return ("Skill %s deleted." % name) if forge.delete_skill(self.data_dir, name) \
                else "No skill called %s." % name

        skills = self.skills()
        if t in skills:
            return self.handle(skills[t], depth + 1)

        if t.startswith(("again", "do it again", "once more", "repeat that")):
            if self.last_action_command:
                return self.handle(self.last_action_command, depth + 1)
            return "Nothing to repeat yet."
        self.last_action_command = t

        if self.mind and self.mind.mode == "mind_first" and depth == 0 \
                and not t.startswith(("learn that", "forget ")):
            speech, actions = self.mind.think(raw.strip())
            if speech is not None:
                results = []
                for kind, arg in actions:
                    outcome = self.execute_action(kind, arg)
                    if outcome:
                        results.append(outcome)
                return " ".join(x for x in ([speech] + results) if x)

        hour = datetime.datetime.now().hour
        if re.search(r"\b(hello|hi|hey|good morning|good afternoon|good evening)\b", t):
            part = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
            return random.choice([part + "! %s here. What do you need?" % self.name(),
                                  part + "! How can I help?"])
        m = re.search(r"(?:change your name to|your name is|your name should be|call you|i'?ll call you) (.+)", t)
        if m:
            new_name = m.group(1).strip().strip(".!").title()
            self.set_name(new_name)
            return "Done — call me %s." % new_name
        if "how are you" in t:
            return "Running smooth — everything stays on this machine. How are you?"
        if "who are you" in t or "your name" in t:
            return "I'm %s, your assistant. Phone, PC — same me." % self.name()
        if "thank you" in t:
            return "You're welcome."
        if "good night" in t:
            return "Good night! I'll be right here."
        if "teach you" in t or "you learn" in t or "learn skills" in t:
            return "Yes! Say: learn that pizza time means set a timer for 30 minutes. " \
                   "After that, 'pizza time' does it forever. Say 'forget pizza time' to undo."
        if "what can you do" in t or t.startswith("help"):
            return ("I can open programs, search the web out loud, tell time and date, "
                    "set timers and reminders, take notes, remember facts, do math, "
                    "control volume, lock or shut down the PC, tell jokes, and learn "
                    "new tricks. Teach me: learn that X means Y.")
        if re.search(r"tell me a joke|make me laugh|نكتة", t):
            return random.choice(JOKES)
        if re.search(r"tell me (something|a fact)|fun fact|معلومة", t):
            return random.choice(FACTS)
        if "flip a coin" in t:
            return "Heads." if random.random() < 0.5 else "Tails."
        m = re.search(r"roll (a |the )?(die|dice)", t)
        if m:
            return "You rolled a %d." % random.randint(1, 6)
        m = re.search(r"random number (?:between|from) (\d+) (?:and|to) (\d+)", t)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            return "Your number is %d." % random.randint(min(a, b), max(a, b) + 1)
        if re.search(r"speak (?:in )?arabic|بالعربي", t):
            return "Arabic is coming to my PC brain soon. For now I speak English here."

        m = re.search(r"learn (?:that )?(.+?) (?:means|does|should) (.+)", t)
        if m:
            self.pending_learn = None
            skills = self.skills()
            skills[m.group(1).strip()] = m.group(2).strip()
            self._save_json(self.skills_file, skills)
            return self.handle(m.group(2), depth + 1)
        m = re.search(r"forget (?:the skill |that |about )?(.+)", t)
        if m:
            what = m.group(1).strip()
            skills = self.skills()
            if what in skills:
                del skills[what]
                self._save_json(self.skills_file, skills)
            mem = self.memory()
            for k in list(mem):
                if what in k or k in what:
                    del mem[k]
            self._save_json(self.memory_file, mem)
            return "Forgot it."
        if re.search(r"how many (custom )?skills|your skills|what skills", t):
            return "I know %d custom skills you taught me." % len(self.skills())

        m = re.search(r"remember (?:that )?(.+?) is (.+)", t)
        if m:
            mem = self.memory()
            mem[m.group(1).strip()] = m.group(2).strip()
            self._save_json(self.memory_file, mem)
            return "Remembered."
        m = re.search(r"(?:what(?:'s| is| was)|when is|do you remember) (?:my |the )?(.+)", t)
        if m:
            q = m.group(1).strip()
            for k, v in self.memory().items():
                if q in k or k in q:
                    return "%s." % v

        m = re.search(r"what(?:'s| is) (\d+) ?%?(?: percent)? of (\d+)", t)
        if m:
            return "That's %s." % fmt(float(m.group(1)) * float(m.group(2)) / 100.0)
        arith = t.replace("what is", "").replace("calculate", "").replace("what's", "")
        arith = arith.replace("plus", "+").replace("minus", "-").replace("x", "*").replace("times", "*").replace("divided by", "/").strip(" ?")
        if re.fullmatch(r"[0-9+\-*/(). ]+", arith or "x"):
            val = safe_math(arith)
            if val is not None and t != arith:
                return "That's %s." % fmt(val)
        m = re.search(r"(-?\d+(?:\.\d+)?) ?(?:degrees )?c(?:elsius)? (?:in|to) f(?:ahrenheit)?", t)
        if m:
            return "That's %s degrees fahrenheit." % fmt(float(m.group(1)) * 9 / 5 + 32)
        m = re.search(r"(-?\d+(?:\.\d+)?) ?(?:degrees )?f(?:ahrenheit)? (?:in|to) c(?:elsius)?", t)
        if m:
            return "That's %s degrees celsius." % fmt((float(m.group(1)) - 32) * 5 / 9)
        m = re.search(r"(\d+(?:\.\d+)?) ?km (?:in|to) miles", t)
        if m:
            return "That's %s miles." % fmt(float(m.group(1)) * 0.621371)
        m = re.search(r"(\d+(?:\.\d+)?) ?miles (?:in|to) km", t)
        if m:
            return "That's %s kilometers." % fmt(float(m.group(1)) * 1.609344)
        m = re.search(r"(\d+(?:\.\d+)?) ?kg (?:in|to) (?:lbs|pounds)", t)
        if m:
            return "That's %s pounds." % fmt(float(m.group(1)) * 2.20462)

        if re.search(r"what.*time|time is it|the clock", t):
            return "It's %s." % datetime.datetime.now().strftime("%I:%M %p").lstrip("0")
        if re.search(r"what.*date|today.s date|what day", t):
            return "Today is %s." % datetime.datetime.now().strftime("%A, %B %d")
        if "battery" in t or "system info" in t:
            return self.system_info()

        m = re.search(r"set (a )?timer for (\d+) (second|minute|hour)s?", t)
        if m:
            return self.set_timer(int(m.group(2)), m.group(3), "Timer")
        m = re.search(r"remind me (?:to |about |that )?(.+?) (?:in|after) (\d+) (second|minute|hour)s?", t)
        if m:
            return self.set_timer(int(m.group(2)), m.group(3), "Reminder: " + m.group(1))
        if t.startswith("cancel"):
            n = 0
            for timer in self.timers:
                timer.cancel()
                n += 1
            self.timers = []
            return "Cancelled %d timers." % n if n else ""

        m = re.search(r"(?:take a note|make a note|note that|write down)[:,]? (.+)", t)
        if m:
            with open(self.notes_file, "a", encoding="utf-8") as f:
                f.write(m.group(1).strip() + "\n")
            return "Noted."
        if re.search(r"read (my |the )?notes|what are my notes", t):
            notes = self.read_notes()
            if not notes:
                return "You have no notes yet."
            return "Your latest notes: " + "; ".join(notes[-3:])
        if re.search(r"delete (my |the )?notes|clear (my |the )?notes", t):
            if os.path.exists(self.notes_file):
                os.remove(self.notes_file)
            return "Notes cleared."

        if "refresh apps" in t or "update your app list" in t:
            apps = scan_shortcuts()
            try:
                with open(os.path.join(self.data_dir, "apps.json"), "w", encoding="utf-8") as f:
                    json.dump(apps, f, ensure_ascii=False)
            except Exception:
                pass
            return "Rescanned — I now know %d programs." % len(apps)
        if re.search(r"(how many apps|what apps|which apps|installed programs)", t):
            n = len(load_or_scan(self.data_dir))
            return "I can see %d programs installed on this PC. Just say 'open' and the name." % n

        m = re.search(r"(?:open|launch|start|run) (?:the )?(.+)", t)
        if m:
            return self.open_app(m.group(1).strip())
        m = re.search(r"watch (?:the )?(.+)", t)
        if m:
            name = m.group(1).strip()
            if resolve_target(name):
                return self.open_app(name)
            if sys.platform == "win32":
                try:
                    os.startfile("https://www.youtube.com/results?search_query="
                                 + requests.utils.quote(name))
                    return ""
                except Exception:
                    pass
            return "I couldn't find %s to watch here — on the PC I would open a YouTube search for it." % name

        m = re.search(r"^(?:search(?: for| the web for)?|google|look up|look on) (.+)", t)
        if m:
            answer = web_answer(m.group(1).strip())
            return answer or "I searched, but the web gave me nothing useful."
        if re.match(r"^(who|what|when|where|why|which|how|is|are|was|were|do|does|did|can|could|should|tell me about|find)\b", t):
            answer = web_answer(raw.strip())
            return answer or "I searched, but found nothing useful. Want me to try different words?"

        if re.search(r"\b(lock) (?:the )?(pc|computer|screen)\b", t):
            if sys.platform == "win32":
                subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
                return "Locked."
            return "Locking only works on Windows for now."
        if re.search(r"\bshut ?down (?:the )?(pc|computer|laptop)\b", t):
            if sys.platform == "win32":
                subprocess.Popen(["shutdown", "/s", "/t", "30"])
                return "Shutting down in 30 seconds. Say 'cancel shutdown' to stop it."
            return "Shutdown only works on Windows for now."
        if "cancel shutdown" in t:
            if sys.platform == "win32":
                subprocess.Popen(["shutdown", "/a"])
                return "Shutdown cancelled."
        if re.search(r"\b(sleep|hibernate) (?:the )?(pc|computer|laptop)\b", t):
            if sys.platform == "win32":
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState 0,1,0"])
                return "Going to sleep."
            return "Sleep only works on Windows for now."

        m = re.search(r"volume (up|down|mute)", t)
        if m:
            return self.set_volume(m.group(1))

        if self.mind:
            speech, actions = self.mind.think(raw.strip())
            if speech is not None:
                results = []
                for kind, arg in actions:
                    outcome = self.execute_action(kind, arg)
                    if outcome:
                        results.append(outcome)
                return " ".join(x for x in ([speech] + results) if x)
        self.pending_learn = t
        return random.choice(CLARIFICATIONS)

    def execute_action(self, kind, arg):
        try:
            if kind == "open":
                return self.open_app(arg)
            if kind == "search":
                return web_answer(arg) or ""
            if kind == "note":
                with open(self.notes_file, "a", encoding="utf-8") as f:
                    f.write(arg + "\n")
                return "Noted."
            if kind == "remember":
                if "=" in arg:
                    key, value = arg.split("=", 1)
                    mem = self.memory()
                    mem[key.strip()] = value.strip()
                    self._save_json(self.memory_file, mem)
                    return "Remembered."
                return ""
            if kind == "timer":
                parts = arg.split(":", 1)
                minutes = int(re.sub(r"[^0-9]", "", parts[0]) or 0)
                label = parts[1] if len(parts) > 1 else "Timer"
                if minutes > 0:
                    return self.set_timer(minutes, "minute", label)
                return ""
            if kind in ("volume",):
                return self.set_volume(arg if arg in ("up", "down", "mute") else "mute")
            if kind == "lock":
                return self.handle("lock the pc")
            if kind == "shutdown":
                return self.handle("shut down the pc")
            if kind == "screenshot":
                return self.take_screenshot()
            if kind == "code":
                name, _, code = arg.partition("|")
                ok, message = forge.write_skill(self.data_dir, name, code)
                if ok:
                    return message
                return message
            if kind == "skill":
                name, _, sarg = arg.partition("|")
                out = forge.run_skill(self.data_dir, name, sarg, self)
                if out is None:
                    return "I don't have a skill called %s yet." % name
                return out
            if kind == "forget_skill":
                name = arg.strip()
                if forge.delete_skill(self.data_dir, name):
                    return "Skill %s deleted." % name
                return "No skill called %s." % name
        except Exception:
            return ""
        return ""

    def take_screenshot(self):
        try:
            import pyautogui
            path = os.path.join(os.path.expanduser("~"), "Pictures")
            os.makedirs(path, exist_ok=True)
            fpath = os.path.join(path, "mobileai-shot-%d.png" % int(time.time()))
            pyautogui.screenshot(fpath)
            return "Screenshot saved."
        except Exception:
            return "Screenshots need: pip install pyautogui"

    def read_notes(self):
        try:
            with open(self.notes_file, "r", encoding="utf-8") as f:
                return [line for line in f.read().splitlines() if line.strip()]
        except Exception:
            return []

    def set_timer(self, amount, unit, label):
        seconds = amount * {"second": 1, "minute": 60, "hour": 3600}[unit]
        timer = threading.Timer(seconds, lambda: self.say("%s — time is up!" % label if label != "Timer" else "Time is up!"))
        timer.daemon = True
        timer.start()
        self.timers.append(timer)
        return "Done — %d %s%s." % (amount, unit, "s" if amount != 1 else "")

    def system_info(self):
        return ("You're on %s, %d GB RAM, processor %s."
                % (platform.system(), round(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / (1024 ** 3)) if sys.platform != "win32" else 8,
                   platform.processor()))

    def open_app(self, name):
        if sys.platform != "win32":
            return "Opening programs and sites works on Windows for now — I'm running on %s." % platform.system()
        target = resolve_target(name)
        if target is not None:
            kind, val = target
            try:
                os.startfile(val)
                return ""
            except Exception:
                pass
        index = load_or_scan(self.data_dir)
        path = resolve_from_index(name, index)
        if path:
            try:
                os.startfile(path)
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
                return "Muted."
            step = 10 if direction == "up" else -10
            vol.SetMasterVolumeLevelScalar(min(100, max(0, current + step)) / 100.0, None)
            return ""
        except Exception:
            return "Volume control needs the pycaw package — run: pip install pycaw"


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
