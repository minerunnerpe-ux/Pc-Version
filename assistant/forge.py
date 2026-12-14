"""The skill forge: where the AI writes and hot-loads its own Python.

Skills live in <data_dir>/skills/<name>.py. Each skill defines:

    def handle(arg, brain):
        return "text to speak"

New or edited skills load instantly — no restart. The body never trusts
a skill blindly: the file must parse as valid Python or it is rejected.
"""
import ast
import importlib.util
import os
import re


def skills_dir(data_dir):
    path = os.path.join(data_dir, "skills")
    os.makedirs(path, exist_ok=True)
    return path


def safe_name(name):
    name = re.sub(r"[^a-zA-Z0-9_]", "_", (name or "").strip().lower()).strip("_")
    return name[:40]


def skill_path(data_dir, name):
    return os.path.join(skills_dir(data_dir), safe_name(name) + ".py")


def write_skill(data_dir, name, code):
    """Write a skill file after checking it parses. Returns (ok, message)."""
    name = safe_name(name)
    if not name:
        return False, "That skill name doesn't work."
    if name.startswith("_"):
        return False, "Skill names can't start with an underscore."
    if not code or not code.strip():
        return False, "The skill was empty."
    try:
        ast.parse(code)
    except SyntaxError as e:
        return False, "The skill had a syntax error: line %d." % (e.lineno or 0)
    banned = ("import os.system", "shutil.rmtree", "__import__")
    low = code.lower()
    for b in banned:
        if b in low:
            return False, "That skill uses something blocked."
    path = skill_path(data_dir, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    _loaded.pop(path, None)
    return True, "Skill %s is ready." % name


_loaded = {}


def load_skill(data_dir, name):
    """Hot-load (or hot-reload) a skill module. Returns the module or None."""
    path = skill_path(data_dir, name)
    if not os.path.exists(path):
        return None
    try:
        st = os.stat(path)
        key = path
        cached = _loaded.get(key)
        if cached and cached[0] == (st.st_mtime_ns, st.st_size):
            return cached[1]
        mod_name = "mobileai_skill_" + safe_name(name)
        spec = importlib.util.spec_from_loader(mod_name, loader=None)
        if spec is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        with open(path, "r", encoding="utf-8") as f:
            code = compile(f.read(), path, "exec")
        exec(code, mod.__dict__)
        _loaded[key] = ((st.st_mtime_ns, st.st_size), mod)
        return mod
    except Exception:
        return None


def run_skill(data_dir, name, arg, brain):
    """Run a skill's handle(arg, brain). Returns the speech or None."""
    mod = load_skill(data_dir, name)
    if mod is None or not hasattr(mod, "handle"):
        return None
    try:
        out = mod.handle(arg, brain)
        return str(out) if out is not None else None
    except Exception as e:
        return "Skill %s failed: %s" % (safe_name(name), e)


def list_skills(data_dir):
    d = skills_dir(data_dir)
    return sorted(f[:-3] for f in os.listdir(d) if f.endswith(".py"))


def delete_skill(data_dir, name):
    path = skill_path(data_dir, name)
    if os.path.exists(path):
        os.remove(path)
        _loaded.pop(path, None)
        return True
    return False
