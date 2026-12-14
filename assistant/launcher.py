"""Universal program launcher: indexes every installed program on the PC
(Windows Start Menu shortcuts) so 'open anything' just works."""
import json
import os
import time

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


START_MENU_DIRS = [
    "C:\\ProgramData\\Microsoft\\Windows\\Start Menu\\Programs",
    os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
]


def scan_shortcuts():
    apps = {}
    if os.name != "nt":
        return apps
    for base in START_MENU_DIRS:
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for f in files:
                if f.lower().endswith(".lnk"):
                    name = os.path.splitext(f)[0].lower().strip()
                    path = os.path.join(root, f)
                    apps.setdefault(name, path)
    return apps


def load_or_scan(data_dir, max_age=3600 * 24):
    path = os.path.join(data_dir, "apps.json")
    try:
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    apps = scan_shortcuts()
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(apps, f, ensure_ascii=False)
    except Exception:
        pass
    return apps


def resolve_from_index(name, index):
    """Loose-match a name against indexed programs. Returns path or None."""
    key = name.lower().strip().rstrip("?.!")
    if not key or not index:
        return None
    if key in index:
        return index[key]
    contained = [(k, v) for k, v in index.items() if k in key or key in k]
    if contained:
        contained.sort(key=lambda kv: (key.index(kv[0]) if kv[0] in key else 10 ** 6, -len(kv[0])))
        best = contained[0]
        if len(best[0]) >= 4 or key in best[0]:
            return best[1]
    best, best_d = None, 10
    for k, v in index.items():
        d = levenshtein(key, k)
        if d < best_d:
            best_d, best = d, (k, v)
    if best and best_d <= (2 if len(key) >= 6 else 1):
        return best[1]
    return None
