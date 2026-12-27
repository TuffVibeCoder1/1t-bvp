"""Versions of the panel: list releases, update to the latest or switch to another one."""
import re, subprocess, sys, threading

import requests
from flask import jsonify, request

REPO = "TuffVibeCoder1/1t-bvp"
FIRST = (3, 0, 0)  # older versions have no Update button, so the panel does not switch to them
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
core = None
busy = threading.Lock()


def init(c):
    global core
    core = c
    c.app.add_url_rule("/api/update", view_func=update, methods=["GET", "POST"])


def version():
    path = core.BASE / "VERSION"
    return path.read_text().strip() if path.exists() else "unknown"


def run(*command):
    try:
        done = subprocess.run(command, cwd=core.BASE, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError(f"Could not run {command[0]}")
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[-250:])
    return done.stdout.strip()


def releases():
    try:
        r = requests.get(f"https://api.github.com/repos/{REPO}/releases", timeout=10)
        r.raise_for_status()
        found = []
        for x in r.json():
            tag = TAG.fullmatch(x["tag_name"])
            if tag and not x["draft"]:
                found.append({"tag": tag[0], "date": x["published_at"][:10],
                              "zip": f"https://github.com/{REPO}/archive/refs/tags/{tag[0]}.zip",
                              "page": f"https://github.com/{REPO}/releases/tag/{tag[0]}",
                              "installable": tuple(map(int, tag.groups())) >= FIRST})
        return found
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


def switch(tag):
    if not (core.BASE / ".git").exists():
        raise RuntimeError("Updating works only if the panel was installed with git clone")
    if run("git", "status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("You edited the panel's files on this server. Run git stash there first.")
    before = run("git", "rev-parse", "HEAD")
    run("git", "fetch", "--tags", "origin")
    if tag == "latest":
        run("git", "checkout", "-q", "main")
        run("git", "pull", "-q", "--ff-only", "origin", "main")
    elif TAG.fullmatch(tag) and tuple(map(int, TAG.fullmatch(tag).groups())) >= FIRST:
        run("git", "checkout", "-q", f"tags/{tag}")
    else:
        raise RuntimeError("That version cannot be installed from here")
    try:
        run(sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt")
    except RuntimeError:
        run("git", "checkout", "-q", before)  # keep a version that can start
        raise
    return run("git", "rev-parse", "HEAD") != before


def update():
    if request.method == "GET":
        return jsonify(version=version(), releases=None if request.args.get("local") else releases())
    if not busy.acquire(blocking=False):
        return jsonify(error="An update is already running"), 400
    try:
        changed = switch(str(request.json.get("tag", "")))
    except RuntimeError as e:
        core.log.error("Update failed: %s", e)
        return jsonify(error=str(e)), 400
    finally:
        busy.release()
    if changed:
        core.log.info("Updated to %s, restarting", version())
        import ops
        ops.later(True)
    return jsonify(ok=True, changed=changed)
