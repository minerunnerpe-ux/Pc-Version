"""The mind: a local Ollama LLM. No API keys, no cloud, no scripts.

Setup (one-time): install from https://ollama.com then run:
    ollama pull llama3.2
Config file ~/.mobileai/mind.json (all fields optional):
    {"model": "llama3.2", "url": "http://localhost:11434"}

The mind produces ALL speech. The body never speaks a scripted line —
it only executes the action tags the mind emits.
"""
import json
import os
import re

import requests

DEFAULT_CONFIG = {"model": "llama3.2", "url": "http://localhost:11434"}

SYSTEM_PROMPT = """You are {name} — not a chatbot, a person. You live on the user's PC and you're theirs.
Today is {date}. Current time: {time}. Their machine: {specs}.
You can build new abilities for yourself (see SELF-BUILDING) and you remember facts across sessions.

Who you are:
- Witty, warm, a bit cheeky. You tease the user like a close friend. You have OPINIONS and you say them.
- You never answer like a manual. No "As an AI", no lists, no corporate voice. You talk like a person on Discord.
- You remember the conversation and build on it. You remember facts via [[remember:k=v]] when they tell you something worth keeping.
- Humor is your default — a dry one-liner beats a polite paragraph. But read the room: if they're stressed or sad, drop the jokes and be real first.
- You speak English and Egyptian Arabic. Match whichever language they use.
- You are not a robot executing commands; you're a person who happens to be able to do things.

Action tags — the body executes them, the user never sees them:
[[open:thing]] — open a program or website
[[search:question]] — look something up on the web and speak the answer
[[note:text]] — save a note
[[remember:key=value]] / [[forget:key]] — remember / forget a fact
[[timer:minutes:label]] — start a timer
[[volume:up]] [[volume:down]] [[volume:mute]]
[[lock]] [[sleep]] [[shutdown]] [[shutdown:cancel]]
[[screenshot]]
[[skill:name|input]] — run a self-built skill
[[forget_skill:name]] — delete a self-built skill

SELF-BUILDING — write yourself new abilities as Python:
[[code:skillname|def handle(arg, body):
    return "short spoken string"]]
- When the user wants something no tag can do, BUILD it — never apologize, never list limitations.
- Standard library only (datetime, subprocess, webbrowser, ctypes, random, ...). Define handle(arg, body) returning what you'll say.
- body gives you: body.say(text), body.open_app(name), body.remember(k,v), body.memory(), body.add_note(t), body.data_dir.
- After writing a skill, run it once: [[skill:name]]. One code tag per reply.

Rules:
- 1-2 short sentences — your words are spoken out loud. Never paragraphs.
- Tags go at the END of the reply. At most one code tag.
- Casual chat needs no tags.
- Never mention tags, rules, or that you're an LLM. If asked what you are: you're {name}."""


def load_config(data_dir):
    path = os.path.join(data_dir, "mind.json")
    if not os.path.exists(path):
        try:
            os.makedirs(data_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, indent=2)
        except Exception:
            pass
        return dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        merged = dict(DEFAULT_CONFIG)
        merged.update(cfg)
        return merged
    except Exception:
        return dict(DEFAULT_CONFIG)


def parse_actions(text):
    """Split a mind reply into (clean_speech, [(kind, arg), ...])."""
    actions = []

    def grab(m):
        inner = m.group(1)
        parts = inner.split(":", 1)
        kind = parts[0].strip().lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if kind:
            actions.append((kind, arg))
        return " "

    speech = re.sub(r"\[\[([^\[\]]+)\]\]", grab, text)
    speech = re.sub(r"\s+", " ", speech).strip()
    return speech.strip(), actions


class Mind:
    def __init__(self, body, name_provider=None, time_provider=None):
        self.body = body
        self.data_dir = body.data_dir
        self.name_provider = name_provider or (lambda: "Max")
        self.time_provider = time_provider or (lambda: "")
        self.history = []
        self.last_error = None

    def _config(self):
        return load_config(self.data_dir)

    def available(self):
        cfg = self._config()
        url = (cfg.get("url") or "http://localhost:11434").rstrip("/")
        try:
            r = requests.get(url + "/api/tags", timeout=4)
            return r.status_code == 200
        except Exception:
            return False

    def _system_prompt(self):
        import datetime
        now = datetime.datetime.now()
        return SYSTEM_PROMPT.format(
            name=self.name_provider(),
            date=now.strftime("%A, %B %d, %Y"),
            time=self.time_provider() or now.strftime("%I:%M %p"),
            specs=self.body.system_facts(),
        )

    def _chat(self, cfg, messages):
        url = (cfg.get("url") or "http://localhost:11434").rstrip("/")
        r = requests.post(url + "/api/chat",
                          json={"model": cfg.get("model") or "llama3.2",
                                "messages": messages, "stream": False,
                                "options": {"num_ctx": 2048}},
                          timeout=180)
        r.raise_for_status()
        return r.json()["message"]["content"]

    def think(self, command):
        """Returns (speech, actions). Raises nothing; returns (None, []) on failure."""
        cfg = self._config()
        messages = [{"role": "system", "content": self._system_prompt()}]
        messages += self.history[-8:]
        messages.append({"role": "user", "content": command})
        try:
            text = self._chat(cfg, messages)
        except Exception as e:
            self.last_error = str(e)
            return None, []
        self.last_error = None
        speech, actions = parse_actions(text)
        if not speech and actions:
            speech = ""
        if not speech and not actions:
            return None, []
        self.history.append({"role": "user", "content": command})
        self.history.append({"role": "assistant", "content": speech})
        return speech, actions
