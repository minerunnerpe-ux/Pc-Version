"""The Jarvis link: your phone can send commands to this PC through GitHub.

Protocol:
  link/inbox.json  — commands waiting: {"id": "...", "text": "open notepad"}
  link/outbox.json — PC replies:      {"id": "...", "reply": "..."}

The PC pulls the inbox (public file, no token needed) and pushes the outbox
(needs a GitHub token in the GITHUB_TOKEN environment variable).
Run:  python -m assistant.link
"""
import json
import os
import time

import requests

REPO = "minerunnerpe-ux/Pc-Version"
RAW = "https://raw.githubusercontent.com/%s/main/link/inbox.json" % REPO
API = "https://api.github.com/repos/%s/contents/link/outbox.json" % REPO


def fetch_inbox():
    try:
        r = requests.get(RAW + "?t=%d" % int(time.time()), timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def push_outbox(payload, token):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Authorization": "token " + token}
    sha = None
    try:
        r = requests.get(API, headers=headers, timeout=10)
        if r.status_code == 200:
            sha = r.json().get("sha")
    except Exception:
        pass
    data = {"message": "link: PC reply", "content": __import__("base64").b64encode(body).decode()}
    if sha:
        data["sha"] = sha
    r = requests.put(API, headers=headers, json=data, timeout=15)
    return r.status_code in (200, 201)


def seen_key(cmd_id):
    path = os.path.join(os.path.dirname(__file__), "..", "link", ".seen")
    try:
        with open(path) as f:
            done = set(f.read().split())
    except Exception:
        done = set()
    return done, path


def mark_seen(path, cmd_id):
    with open(path, "a") as f:
        f.write(cmd_id + "\n")


def run(brain, mouth, interval=10):
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("link: set GITHUB_TOKEN to enable replies (listening read-only for now)")
    print("link: watching for commands from your phone every %ds..." % interval)
    done, seen_path = seen_key(None)
    while True:
        inbox = fetch_inbox()
        if isinstance(inbox, dict):
            cmd = inbox.get("id"), inbox.get("text")
            if cmd[0] and cmd[1] and cmd[0] not in done:
                print("link: command from phone:", cmd[1])
                reply = brain.handle(cmd[1])
                if reply:
                    mouth.speak(reply)
                if token:
                    push_outbox({"id": cmd[0], "reply": reply or "Done."}, token)
                mark_seen(seen_path, cmd[0])
                done.add(cmd[0])
        time.sleep(interval)
