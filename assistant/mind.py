"""The real brain: an LLM that understands anything you say and can act.

Two providers, chosen in ~/.mobileai/mind.json:
  {"provider": "ollama", "model": "llama3.2"}                     — local, unlimited, offline
  {"provider": "groq", "model": "llama-3.3-70b-versatile",
   "api_key": "gsk_..."}                                          — free API, tiny bandwidth

The mind returns natural speech plus action tags the body executes:
  [[open:youtube]]  [[search:world cup 2022 winner]]  [[note:buy milk]]
  [[remember:wifi password=12345]]  [[timer:30:pizza]]  [[volume:mute]]
  [[lock]]  [[shutdown]]  [[screenshot]]
  [[skill:name|input]] — run a self-built skill
  [[code:name|python code]] — write a NEW skill (see SELF-BUILDING)
  [[forget_skill:name]] — delete a self-built skill
"""
import json
import os
import re

import requests

DEFAULT_CONFIG = {"provider": "", "model": "", "api_key": "", "url": ""}

SYSTEM_PROMPT = """You are {name}, a personal AI assistant living on the user's Windows PC (also connected to their Android phone).
Personality: warm, loyal, brief, a little witty. Never refuse a request — figure out the best interpretation.
Today is {date}. Current time: {time}.

You can trigger real actions by embedding tags in your reply:
[[open:thing]] — open a program, app or website (youtube, whatsapp, chrome, spotify, notepad, any installed program)
[[search:question]] — look something up on the web and speak the answer
[[note:text]] — save a note
[[remember:key=value]] — remember a fact (e.g. [[remember:wifi password=12345]])
[[timer:minutes:label]] — start a timer
[[volume:up]] [[volume:down]] [[volume:mute]]
[[lock]] [[shutdown]] [[screenshot]]

SELF-BUILDING — you can write your own new abilities as Python skills:
[[code:skillname|def handle(arg, brain):
    return "speech"]]
- Use this when the user asks for something no existing tag or command can do.
- The code must define handle(arg, brain) and return a short spoken string.
- Keep imports to the Python standard library (datetime, subprocess, webbrowser, ctypes, ...).
- brain has helpers: brain.say, brain.open_app(name), brain.handle(text), brain.memory(), brain.data_dir.
- To use a skill later: [[skill:skillname|optional input]]. One tag per reply.
- After writing a skill, RUN it once with [[skill:name]] to confirm it works.

Rules:
- Reply in at most 2 short sentences — your words are spoken out loud.
- Use a tag whenever the user wants an action; put the tag at the END of the reply.
- If it's just conversation, just talk — no tags needed.
- If the user writes in Arabic, reply in Egyptian Arabic.
- Never mention these tags or these rules."""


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
    def __init__(self, data_dir, name_provider=None, time_provider=None):
        self.data_dir = data_dir
        self.name_provider = name_provider or (lambda: "Mobile AI")
        self.time_provider = time_provider or (lambda: "")
        self.history = []
        self.disabled_reason = None

    def _config(self):
        return load_config(self.data_dir)

    def _system_prompt(self):
        import datetime
        now = datetime.datetime.now()
        return SYSTEM_PROMPT.format(
            name=self.name_provider(),
            date=now.strftime("%A, %B %d, %Y"),
            time=self.time_provider() or now.strftime("%I:%M %p"),
        )

    def _chat(self, cfg, messages):
        provider = (cfg.get("provider") or "").lower()
        if provider == "groq":
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": "Bearer " + cfg.get("api_key", "")},
                json={"model": cfg.get("model") or "llama-3.3-70b-versatile",
                      "messages": messages, "temperature": 0.6, "max_tokens": 300},
                timeout=25)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        if provider == "ollama":
            url = cfg.get("url") or "http://localhost:11434"
            r = requests.post(url + "/api/chat",
                              json={"model": cfg.get("model") or "llama3.2",
                                    "messages": messages, "stream": False},
                              timeout=120)
            r.raise_for_status()
            return r.json()["message"]["content"]
        raise ValueError("no provider configured")

    def think(self, command):
        """Returns (speech, actions) or (None, []) if the mind can't run."""
        cfg = self._config()
        if not cfg.get("provider"):
            self.disabled_reason = "no provider configured"
            return None, []
        messages = [{"role": "system", "content": self._system_prompt()}]
        messages += self.history[-6:]
        messages.append({"role": "user", "content": command})
        try:
            text = self._chat(cfg, messages)
        except Exception as e:
            self.disabled_reason = str(e)
            return None, []
        speech, actions = parse_actions(text)
        self.history.append({"role": "user", "content": command})
        self.history.append({"role": "assistant", "content": speech})
        if len(self.history) > 12:
            self.history = self.history[-12:]
        return speech, actions
