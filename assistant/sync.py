"""Memory sync: both devices share ONE memory through a private GitHub Gist.

Zero third-party apps — GitHub is already the system this project lives on.
Setup once, on one device, in ~/.mobileai/sync.json:
    {"token": "github_pat_...", "gist_id": ""}
The first sync creates the private gist automatically and writes gist_id
into sync.json — then copy the same token + gist_id to the other device.

Merge rule: per-key, newest timestamp wins. Offline changes are never lost;
each device keeps its own file and merges on the next sync.
"""
import json
import os
import time

import requests

API = "https://api.github.com"
FILENAME = "shared-memory.json"


def _config(data_dir):
    path = os.path.join(data_dir, "sync.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_config(data_dir, cfg):
    path = os.path.join(data_dir, "sync.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def configured(data_dir):
    cfg = _config(data_dir)
    return bool(cfg.get("token"))


def _headers(cfg):
    return {"Authorization": "Bearer " + cfg["token"],
            "Accept": "application/vnd.github+json"}


def _ensure_gist(data_dir, cfg):
    if cfg.get("gist_id"):
        return cfg["gist_id"]
    r = requests.post(API + "/gists", headers=_headers(cfg),
                      json={"description": "Mobile-AI shared memory",
                            "public": False,
                            "files": {FILENAME: {"content": "{}"}}},
                      timeout=20)
    r.raise_for_status()
    cfg["gist_id"] = r.json()["id"]
    _save_config(data_dir, cfg)
    return cfg["gist_id"]


def _download(data_dir, cfg):
    gist_id = _ensure_gist(data_dir, cfg)
    r = requests.get(API + "/gists/" + gist_id, headers=_headers(cfg), timeout=20)
    r.raise_for_status()
    files = r.json().get("files", {})
    raw = files.get(FILENAME, {}).get("content", "{}")
    try:
        return json.loads(raw or "{}")
    except Exception:
        return {}


def _upload(cfg, gist_id, blob):
    r = requests.patch(API + "/gists/" + gist_id, headers=_headers(cfg),
                       json={"files": {FILENAME: {"content": json.dumps(blob, ensure_ascii=False, indent=1)}}},
                       timeout=20)
    r.raise_for_status()


def _stamp(mem):
    """Wrap a plain memory dict into {key: {value, ts}} blob."""
    now = int(time.time())
    return {k: {"value": v, "ts": now} for k, v in mem.items()}


def _merge(local_mem, remote_blob):
    """Newest ts wins per key. Returns merged memory dict + blob."""
    now = int(time.time())
    blob = {}
    for k, v in local_mem.items():
        blob[k] = {"value": v, "ts": now}
    for k, entry in (remote_blob or {}).items():
        if not isinstance(entry, dict) or "value" not in entry:
            continue
        if k not in blob or entry.get("ts", 0) > blob[k]["ts"]:
            blob[k] = entry
    return {k: e["value"] for k, e in blob.items()}, blob


def sync_once(body):
    """Push+merge+pull shared memory. Returns 'ok', 'off' or an error string."""
    cfg = _config(body.data_dir)
    if not cfg.get("token"):
        return "off"
    try:
        gist_id = _ensure_gist(body.data_dir, cfg)
        remote_blob = _download(body.data_dir, cfg)
        merged_mem, merged_blob = _merge(body.memory(), remote_blob)
        body._save_json(body.memory_file, merged_mem)
        _upload(cfg, gist_id, merged_blob)
        return "ok"
    except Exception as e:
        return str(e)
