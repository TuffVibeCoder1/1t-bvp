"""Bot Builder: who started each bot, and the menus, buttons, commands and values its owner sets up."""
import datetime, hmac, json, math, random, re, secrets, threading, time, uuid
from pathlib import Path

import extras, logic
from flask import jsonify, request, session

core = data = None
MAX_USERS = 10000
ID = re.compile(r"[a-z0-9]{1,16}")
NAME = logic.NAME  # value and command names
OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
       "/": lambda a, b: a / b, "=": lambda a, b: b}
FILENAME = re.compile(r"[0-9a-f]{8}\.(mp3|m4a|ogg|jpe?g|png|gif|webp|mp4|mov|pdf|zip|txt|docx|xlsx|csv)")
KINDS = ("photo", "audio", "voice", "video", "animation", "document")
DOCUMENTS = (".pdf", ".zip", ".txt", ".docx", ".xlsx", ".csv")
EMPTY = {"on": False, "start": "", "values": [], "actions": {}, "menu": [], "menus": {}, "commands": [], "triggers": [], "pos": {},
         "invite": {"value": "", "reward": 0}, "join": {"channel": "", "link": "", "text": ""}}
STYLES = ("primary", "success", "danger")  # Telegram's blue, green and red buttons
EXTRA = ("url", "app", "copy", "alert")  # what a button under a message can do besides sending one
JOIN_TEXT = "Please join our channel first, then tap “I joined”."
sending = {}  # bot_id -> progress of its broadcast
sim = threading.local()  # set while the panel's test studio is running a pretend chat


def testing():
    return getattr(sim, "out", None) is not None


def save():
    if not testing():
        core.save(FILE, data)


def trace(key, note):
    if testing():
        sim.trace.append({"key": key, "note": note})


def tg(token, method, files=None, **params):
    if not testing():
        return core.tg(token, method, files=files, **params)
    if method == "getChatMember":  # the studio's switches decide
        status = "administrator" if sim.admin else "member" if sim.member else "left"
        return {"status": status}
    markup = params.get("reply_markup")
    if isinstance(markup, str):
        markup = json.loads(markup)
    if method.startswith("send"):
        sim.out.append({"text": params.get("text") or params.get("caption") or "", "markup": markup,
                        "media": method[4:].lower() if method != "sendMessage" else ""})
    elif method == "answerCallbackQuery" and params.get("text"):
        sim.out.append({"note": "💬 Popup: " + params["text"]})
    elif method != "answerCallbackQuery":
        sim.out.append({"note": {"pinChatMessage": "📌 Message pinned", "deleteMessage": "🗑 Their message is deleted",
                                 "forwardMessage": f"↪ Forwarded to {params.get('chat_id')}",
                                 "banChatMember": f"🚫 Banned from {params.get('chat_id')}"}.get(method, method)})
    return {"message_id": len(sim.out)}


# The Workflow tab is unfinished, so only the panel's makers open it. This keeps curious
# users out; it cannot stop someone who owns the server, who can change any of this code.
ADMINS = "scrypt:32768:8:1$dZiDaq5YOJmTFgI5$b2d69108ce1a318d6ff35e485f41b11c192146fd797b0d3c9c3676544d57420cf46422bd9bdf265871d7e1fdb44fd81e9a1330626ec998b47ff361486c6988f2"


def unlock():
    import account
    from werkzeug.security import check_password_hash
    d = request.get_json(silent=True) or {}
    if d.get("lock"):
        session.pop("dev", None)
    elif account.locked("workflow"):
        return jsonify(error="Too many wrong passwords. Wait 15 minutes."), 429
    elif not check_password_hash(ADMINS, str(d.get("password", ""))[:100]):
        account.failed("workflow")
        return jsonify(error="Wrong password"), 403
    else:
        account.failures.pop("workflow", None)
        session["dev"] = True
    return jsonify(ok=True)


def init(c):
    global core, data, FILE
    core = c
    FILE = c.BASE / "builder.json"
    data = c.load(FILE, {})
    c.app.add_url_rule("/api/builder", view_func=api, methods=["GET", "POST"])
    c.app.add_url_rule("/api/builder/unlock", view_func=unlock, methods=["POST"])
    c.app.add_url_rule("/api/builder/media", view_func=upload, methods=["POST"])
    c.app.add_url_rule("/hook/<bot_id>/<secret>", view_func=hook, methods=["POST"])
    threading.Thread(target=clock, daemon=True).start()


def entry(bot_id):
    if testing():
        return sim.entry
    return data.setdefault(bot_id, {"config": dict(EMPTY), "users": {}})


def forget(bot_id):
    with core.lock:
        old = data.pop(bot_id, None)
        if old:
            discard(files_in(old["config"]))
            save()


def summary(bot_id):
    """What the Bots page shows about a bot's users and builder."""
    with core.lock:
        saved = data.get(bot_id) or {"config": EMPTY, "users": {}}
        config, users = saved["config"], saved["users"].values()
        return {"people": len(users), "banned": sum(bool(u.get("banned")) for u in users),
                "left": sum(bool(u.get("blocked")) for u in users), "builder": config.get("on", False),
                "ready": bool(config.get("start")), "join": config.get("join", {}).get("channel", ""),
                "invite": bool(config.get("invite", {}).get("value")), "sending": sending.get(bot_id)}


def number(value):
    value = float(value)
    if not math.isfinite(value) or abs(value) > 1e12:
        raise ValueError("Use a number up to 1,000,000,000,000")
    return int(value) if value == int(value) else round(value, 4)


# ---------- photos, songs and videos ----------

def media_of(m):
    """A saved attachment, or None. Only files inside uploads/ are accepted."""
    if not m:
        return None
    name = str(m.get("file", ""))
    if not FILENAME.fullmatch(name) or m.get("kind") not in KINDS or not (core.BASE / "uploads" / name).exists():
        raise ValueError("Attach the file again")
    return {"file": name, "kind": m["kind"], "name": str(m.get("name", name))[:100]}


def upload():
    f = request.files.get("file")
    try:
        ending = Path(f.filename).suffix.lower() if f else ""
        kind = "animation" if ending == ".gif" else "document" if ending in DOCUMENTS else extras.classify(f)[0]
        name = uuid.uuid4().hex[:8] + Path(f.filename).suffix.lower()
        if not FILENAME.fullmatch(name):
            raise RuntimeError("Choose a photo, video, song, PDF, ZIP, TXT, DOCX, XLSX or CSV file")
        folder = core.BASE / "uploads"
        folder.mkdir(mode=0o700, exist_ok=True)
        f.save(folder / name)
    except (RuntimeError, OSError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(file=name, kind=kind, name=f.filename[:100])


def files_in(config):
    return {a["media"]["file"] for a in (config or {}).get("actions", {}).values() if (a.get("media") or {}).get("file")}


def discard(names):
    """Delete attachments that no bot uses any more."""
    used = {f for e in data.values() for f in files_in(e["config"]) | files_in(e.get("draft"))}
    for name in set(names) - used:
        (core.BASE / "uploads" / name).unlink(missing_ok=True)


def deliver(bot_id, chat, text, entities, markup=None, media=None):
    token = core.bots[bot_id]["token"]
    extra = {"reply_markup": markup} if markup else {}
    if not media:
        return tg(token, "sendMessage", chat_id=chat, text=text[:4096], entities=entities, **extra)
    kind, method = media["kind"], "send" + media["kind"].title()
    extra.update(chat_id=chat, caption=text, caption_entities=entities)
    cache = entry(bot_id).setdefault("files", {})  # Telegram's own id, so a file is uploaded once
    if media["file"] in cache:
        return tg(token, method, **{kind: cache[media["file"]]}, **extra)
    form = {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in extra.items()}
    with open(core.BASE / "uploads" / media["file"], "rb") as stream:
        sent = tg(token, method, files={kind: (media["name"], stream)}, **form)
    got = sent.get(kind)
    if got:
        cache[media["file"]] = (got[-1] if isinstance(got, list) else got)["file_id"]
    return sent


# ---------- checking what the panel saves ----------

def rows_of(rows, actions, links):
    """Keyboard rows, keeping only complete buttons."""
    clean = []
    for row in rows[:12]:
        buttons = []
        for b in row[:8]:
            text, go = str(b.get("text", "")).strip()[:64], str(b.get("go", ""))
            kind = next((k for k in EXTRA if str(b.get(k, "")).strip()), None) if links else None
            if not text:
                raise ValueError("Every button needs a name")
            button = {"text": text}
            if b.get("style") in STYLES:
                button["style"] = b["style"]
            if kind:
                value = str(b[kind]).strip()
                if kind in ("url", "app") and not value.startswith("https://"):
                    raise ValueError(f"The link of “{text}” must start with https://")
                if len(value) > {"url": 500, "app": 500, "copy": 256, "alert": 200}[kind]:
                    raise ValueError(f"The text of “{text}” is too long")
                button[kind] = value
            elif go in actions:
                button["go"] = go
            else:
                raise ValueError(f"Choose what the button “{text}” does")
            buttons.append(button)
        if buttons:
            clean.append(buttons)
    return clean


def clean_config(d):
    values, names = [], {"name", "id", "link", "invites", "random", "answer", "var", "member", "admin", "text", "date",
                         "user_name", "user_id", "username", "time"}
    for v in d.get("values", [])[:10]:
        name = str(v.get("name", "")).strip().lower()
        if not NAME.fullmatch(name) or name in names:
            raise ValueError("Value names are different English words, like coins or points")
        names.add(name)
        values.append({"name": name, "start": number(v.get("start") or 0)})
    raw = d.get("actions", {})
    raw_menus = d.get("menus") or {}
    if len(raw_menus) > 15 or "main" in raw_menus or not all(ID.fullmatch(k) for k in raw_menus):
        raise ValueError("Up to 15 extra menus")
    if len(raw) > 100 or not all(ID.fullmatch(k) for k in raw):
        raise ValueError("Up to 100 blocks")
    actions = {}
    for key, a in raw.items():
        name, text = str(a.get("name", "")).strip()[:40], str(a.get("text", "")).strip()
        media = media_of(a.get("media"))
        logical = any(a.get(k) for k in ("rules", "do", "next", "else", "notify", "change"))
        kind = a.get("type") if a.get("type") in logic.BLOCKS else ""
        if kind in ("send", "ask") and not (text or media):
            raise ValueError(f"“{name or key}” needs some text")
        if kind == "media" and not media:
            raise ValueError(f"“{name or key}” needs a photo, video or file")
        if not name or not (text or media or logical or kind) or len(text) > (900 if media else 3500):
            raise ValueError(f"“{name or key}” needs a name, and text or something to do")
        action = {"name": name, "text": text, "buttons": rows_of(a.get("buttons", []), raw, True),
                  "wait": max(0, number(a.get("wait") or 0))}
        if media:
            action["media"] = media
        if kind:
            action["type"] = kind
        if kind == "wait":
            action["delay"] = min(60, max(0, number(a.get("delay") or 0)))
        owned = [v["name"] for v in values]
        try:
            rules = logic.clean_rules(a.get("rules", []), owned, raw, key, kind in ("if", "random"))
            steps = logic.clean_actions(a.get("do", []))
            ask = a.get("ask") or {}
            if ask.get("save") or ask.get("go"):
                action["ask"] = logic.clean_ask(ask, raw, names)
        except ValueError as e:
            raise ValueError(f"“{name}”: {e}")
        if rules:
            action["rules"] = rules
        if steps:
            action["do"] = steps
        if a.get("else"):
            if a["else"] not in raw or a["else"] == key:
                raise ValueError(f"“{name}”: choose another block for “otherwise”")
            action["else"] = a["else"]
        if str(a.get("note", "")).strip():
            action["note"] = str(a["note"]).strip()[:200]
        menu = a.get("menu") or ""
        if menu and menu != "main" and menu not in raw_menus:
            raise ValueError(f"“{name}” opens a menu that does not exist")
        if menu:
            action["menu"] = menu
        step = a.get("next") or {}
        if step.get("go"):
            if step["go"] not in raw or step["go"] == key:
                raise ValueError(f"Choose another message for the next step of “{name}”")
            action["next"] = {"go": step["go"], "delay": min(60, max(0, number(step.get("delay") or 0)))}
        if str(a.get("notify", "")).strip():
            action["notify"] = str(a["notify"]).strip()[:500]
        change = a.get("change") or {}
        if change.get("value"):
            op, amount = change.get("op"), number(change.get("num") or 0)
            if change["value"] not in [v["name"] for v in values] or op not in OPS:
                raise ValueError(f"“{name}” changes a value that does not exist")
            if op == "/" and not amount:
                raise ValueError("Cannot divide by zero")
            action["change"] = {"value": change["value"], "op": op, "num": amount}
        actions[key] = action
    commands, seen = [], set()
    for c in d.get("commands", [])[:30]:
        word = str(c.get("command", "")).strip().lstrip("/").lower()
        if not NAME.fullmatch(word) or word == "start" or word in seen or c.get("go") not in actions:
            raise ValueError("Each command needs its own English name and a message. /start is set above.")
        seen.add(word)
        commands.append({"command": word, "desc": str(c.get("desc", "")).strip()[:100] or word, "go": c["go"]})
    start = d.get("start") if d.get("start") in actions else ""
    if d.get("on") and not start:
        raise ValueError("Choose the message that /start sends")
    triggers = logic.clean_triggers(d.get("triggers", []), actions)
    def keyboard_rows(rows):
        rows = rows_of(rows, actions, False)
        labels = [b["text"] for row in rows for b in row]
        if len(set(labels)) != len(labels):  # Telegram only tells the bot the name that was tapped
            raise ValueError("Two buttons in one menu have the same name")
        return rows

    menu = keyboard_rows(d.get("menu", []))
    menus = {k: {"name": str(m.get("name", "")).strip()[:30] or "Menu", "rows": keyboard_rows(m.get("rows", []))}
             for k, m in raw_menus.items()}
    pos = {str(k)[:40]: [int(min(8000, max(0, number(v)))) for v in xy[:2]]
           for k, xy in list((d.get("pos") or {}).items())[:200]}
    invite, join = d.get("invite") or {}, d.get("join") or {}
    value = invite.get("value") or ""
    if value and value not in [v["name"] for v in values]:
        raise ValueError("The invite reward uses a value that does not exist")
    channel, link = str(join.get("channel", "")).strip(), str(join.get("link", "")).strip()
    if channel:
        if not re.fullmatch(r"@\w{4,32}|-100\d{5,}", channel):
            raise ValueError("Write the channel as @name, or its -100… ID")
        if not channel.startswith("@") and not link.startswith("https://"):
            raise ValueError("A private channel also needs its https:// invite link")
    return {"invite": {"value": value, "reward": max(0, number(invite.get("reward") or 0))},
            "join": {"channel": channel, "link": link[:200], "text": str(join.get("text", "")).strip()[:1000]},
            "on": bool(d.get("on")), "start": start, "values": values, "actions": actions,
            "menu": menu, "menus": menus, "commands": commands, "triggers": triggers, "pos": pos}


# ---------- talking to the bot's users ----------

def rows_for(config, menu_id):
    return (config.get("menus", {}).get(menu_id) or {}).get("rows") or config["menu"]


def keyboard(config, menu_id="main"):
    rows = rows_for(config, menu_id)
    if not rows:
        return {"remove_keyboard": True}
    return {"keyboard": [[{k: b[k] for k in ("text", "style") if k in b} for b in row] for row in rows],
            "resize_keyboard": True, "is_persistent": True}


def words_of(user_id, user, bot_id):
    now = datetime.datetime.now()
    words = {**user.get("answers", {}), "answer": user.get("answer", ""),
             "name": user["name"], "id": user_id, "invites": user.get("invites", 0),
             "username": user.get("username", ""), "date": now.date().isoformat(), "time": now.strftime("%H:%M"),
             "link": f"https://t.me/{core.bots[bot_id]['name'].lstrip('@')}?start=ref{user_id}", **user["values"]}
    words.update(user_name=words["name"], user_id=user_id)
    return words


def fill(text, user_id, user, bot_id):
    words = words_of(user_id, user, bot_id)
    return re.sub(r"\{\{(\w+)\}\}|\{(\w+)\}", lambda m: str(words.get(m[1] or m[2], m[0])), text)


def decide(bot_id, config, user_id, user, key):
    """Follow the conditions to the block that should really run."""
    facts = {"id": user_id, "values": user["values"], "vars": user.get("answers", {}), "invites": user.get("invites", 0),
             "answer": user.get("answer", ""), "text": user.get("text", ""), "random": random.randint(1, 100)}

    def member(chat, admins_only):
        if not chat:  # "is admin" with no chat means the owner of this panel
            return sim.admin if testing() else str(extras.admin.get("owner")) == str(user_id)
        try:
            found = tg(core.bots[bot_id]["token"], "getChatMember", chat_id=chat, user_id=int(user_id))
        except RuntimeError as e:
            core.log.error("%s: cannot check %s: %s", core.bots[bot_id]["name"], chat, e)
            return False
        allowed = ("creator", "administrator") if admins_only else ("creator", "administrator", "member")
        return found["status"] in allowed or (not admins_only and bool(found.get("is_member")))

    for _ in range(8):  # two blocks that point at each other must not loop for ever
        action = config["actions"].get(key, {})
        rules = action.get("rules", [])
        for i, r in enumerate(rules):
            if logic.passes(r if "tests" in r else {"tests": [r]}, facts, member):
                trace(key, f"condition {i + 1} is true")
                key = r["go"]
                break
        else:
            if action.get("else"):
                trace(key, "no condition is true, took “otherwise”")
                key = action["else"]
                continue
            if rules:
                trace(key, "no condition is true, staying here")
            break
    return key


def markup_of(action):
    """The buttons under a message, as Telegram wants them."""
    rows, n = [], 0
    for row in action["buttons"]:
        line = []
        for b in row:
            out = {k: b[k] for k in ("text", "style", "url") if k in b}
            if "app" in b:
                out["web_app"] = {"url": b["app"]}
            elif "copy" in b:
                out["copy_text"] = {"text": b["copy"]}
            elif "alert" in b:
                out["callback_data"] = f"pop:{n}:"
            elif "go" in b:
                out["callback_data"] = "go:" + b["go"]
            line.append(out)
            n += 1
        rows.append(line)
    return rows


def perform(bot_id, config, user_id, user, key, steps):
    """The extra actions of a block that happen before its message."""
    token = core.bots[bot_id]["token"]
    owned = {v["name"] for v in config["values"]}
    for step in steps:
        kind = step["type"]
        try:
            if kind == "set":
                value = fill(step["value"], user_id, user, bot_id)
                if step["name"] in owned:
                    user["values"][step["name"]] = number(value or 0)
                else:
                    answers = user.setdefault("answers", {})
                    if step["name"] in answers or len(answers) < 30:
                        answers[step["name"]] = value[:500]
                trace(key, f"saved {step['name']} = {value[:60]}")
            elif kind == "http":
                user.setdefault("answers", {})[step["save"]] = logic.fetch(step, words_of(user_id, user, bot_id))
                trace(key, f"HTTP request worked: {step['save']} = {user['answers'][step['save']][:60]}")
            elif kind == "ban":
                tg(token, "banChatMember", chat_id=step["chat"], user_id=int(user_id))
            elif kind in ("forward", "delete") and user.get("message"):
                if kind == "forward":
                    tg(token, "forwardMessage", chat_id=step["chat"], from_chat_id=int(user_id), message_id=user["message"])
                else:
                    tg(token, "deleteMessage", chat_id=int(user_id), message_id=user["message"])
        except Exception as e:  # one failed action must not lose the message
            if kind == "http":
                user.setdefault("answers", {})[step["save"]] = ""
            core.log.error("%s: %s action failed: %s", core.bots[bot_id]["name"], kind, type(e).__name__)
            trace(key, f"⚠ {kind} failed: {e}")


def run(bot_id, config, user_id, user, key, start=False, depth=0):
    key = decide(bot_id, config, user_id, user, key)
    token = core.bots[bot_id]["token"]
    action = config["actions"].get(key)
    if not action:
        return
    trace(key, "ran")
    send = lambda text, **extra: tg(token, "sendMessage", chat_id=int(user_id), text=text, **extra)
    with core.lock:
        problem = None
        left = user["used"].get(key, 0) + action["wait"] * 3600 - time.time()
        change = action.get("change")
        if action["wait"] and left > 0:
            problem = "⏳ Try again in {}h {}m".format(*divmod(math.ceil(left / 60), 60))
        elif change:
            name = change["value"]
            try:
                new = OPS[change["op"]](user["values"].get(name, 0), change["num"])
                if new < 0 and change["op"] == "-":
                    problem = f"You do not have enough {name}"
                else:
                    user["values"][name] = number(new)
                    trace(key, f"{name} is now {user['values'][name]}")
            except ValueError:
                problem = f"Your {name} cannot go any higher"
        if not problem and action["wait"]:
            user["used"][key] = time.time()
        save()
    if problem:
        trace(key, problem)
        return send(problem)
    steps = action.get("do", [])
    perform(bot_id, config, user_id, user, key, steps)
    switch = action.get("menu") or ("main" if start else "")
    stopped = any(s["type"] == "stop" for s in steps)
    ask = None if stopped else action.get("ask")
    with core.lock:
        if switch:
            user["menu"] = switch
        user.pop("asking", None)
        if ask:
            user["asking"] = {**ask, "n": secrets.token_hex(4), "tries": 0, "picked": [],
                              "until": time.time() + ask["timeout"] * 60 if ask.get("timeout") else 0}
        save()
    menu_id = user.get("menu", "main")
    waiting = logic.ask_keyboard(ask) if ask else None
    media = action.get("media")
    sent = None
    if action["text"] or media:
        text, entities = core.styled(fill(action["text"], user_id, user, bot_id))
        inline = markup_of(action)
        for row in inline:
            for out in row:
                if out.get("callback_data", "").startswith("pop:"):
                    out["callback_data"] += key  # which message the popup button belongs to
        if inline:
            extra = waiting or (keyboard(config, menu_id) if switch and rows_for(config, menu_id) else None)
            if extra:  # one message cannot carry both kinds of keyboard
                send("👋" if start else "⌨️", reply_markup=extra)
            sent = deliver(bot_id, int(user_id), text, entities, {"inline_keyboard": inline}, media)
        else:
            sent = deliver(bot_id, int(user_id), text, entities, waiting or keyboard(config, menu_id), media)
    elif waiting:
        send("👇", reply_markup=waiting)
    elif action.get("type") == "menu" and switch:  # Telegram only changes a keyboard along with a message
        send("⌨️", reply_markup=keyboard(config, menu_id))
        sent = True
    if isinstance(sent, dict) and sent.get("message_id"):
        user["last_sent"] = sent["message_id"]
    # a “Pin” block of its own pins the message an earlier block sent
    pinned = user.get("last_sent") if action.get("type") == "pin" else isinstance(sent, dict) and sent.get("message_id")
    if pinned and any(s["type"] == "pin" for s in steps):
        try:
            tg(token, "pinChatMessage", chat_id=int(user_id), message_id=pinned)
        except RuntimeError as e:
            trace(key, f"⚠ pin failed: {e}")
    if action.get("notify"):
        who = f"{user['name']} (@{user['username']})" if user.get("username") else f"{user['name']} (ID {user_id})"
        note = f"🔔 {core.bots[bot_id]['name']} · {who}\n{fill(action['notify'], user_id, user, bot_id)}"
        if testing():
            sim.out.append({"note": "To you, on the Admin-Bot: " + note})
        else:
            extras.tell(note)
    if ask and ask.get("timeout") and not testing():
        timer = threading.Timer(ask["timeout"] * 60, expire, (bot_id, config, user_id, user, user["asking"]["n"]))
        timer.daemon = True
        timer.start()
    step = action.get("next")
    if step and not ask and not stopped:
        if depth >= 60:  # the limit stops loops that never end
            return trace(key, "⚠ stopped after 60 steps in a row")
        # until something has been said, the next block still counts as the answer to /start
        then = (bot_id, config, user_id, user, step["go"], start and not sent, depth + 1)
        delay = action.get("delay", step["delay"])
        if delay and not testing():
            timer = threading.Timer(delay, later, (run, *then))
            timer.daemon = True
            timer.start()
        else:
            if delay:
                trace(key, f"waited {delay:g}s (skipped in the test)")
            run(*then)


def later(function, bot_id, *rest):
    bot = core.bots.get(bot_id)
    if bot and not bot.get("paused"):
        try:
            function(bot_id, *rest)
        except (RuntimeError, OSError) as e:
            core.log.error("%s: delayed step failed: %s", bot["name"], e)


def answer_over(bot_id, config, user_id, user, key, note):
    """A question ended without an answer: go where its owner said, or just say so."""
    if key:
        return run(bot_id, config, user_id, user, key)
    tg(core.bots[bot_id]["token"], "sendMessage", chat_id=int(user_id), text=note,
       reply_markup=keyboard(config, user.get("menu", "main")))


def expire(bot_id, config, user_id, user, n):
    with core.lock:
        asking = user.get("asking")
        if not asking or asking.get("n") != n:
            return
        user.pop("asking")
        save()
    later(answer_over, bot_id, config, user_id, user, asking.get("late"), "⌛ Time is up.")


def answered(bot_id, config, user_id, user, message):
    """Handle the reply to a question."""
    with core.lock:
        asking = user["asking"]
        text = message.get("text", "")
        over = note = None
        if asking.get("until") and time.time() > asking["until"]:
            over, note = asking.get("late"), "⌛ Time is up."
        elif asking.get("cancel") and text in (logic.CANCEL, "/cancel"):
            over, note = asking.get("cancelgo"), "Cancelled."
        else:
            value, problem = logic.read(asking, message, asking.setdefault("picked", []))
            if value is None:
                picking = problem.startswith("Chosen:")
                asking["tries"] = asking.get("tries", 0) + (not picking)
                if asking.get("retries") and asking["tries"] > asking["retries"]:
                    over, note = asking.get("fail"), "Too many wrong answers."
                else:
                    save()
                    return tg(core.bots[bot_id]["token"], "sendMessage", chat_id=int(user_id), text=problem)
            else:
                answers = user.setdefault("answers", {})
                if asking["save"] in answers or len(answers) < 30:
                    answers[asking["save"]] = value
                user["answer"] = value
                over, note = asking.get("go"), "✅ Saved."
        user.pop("asking")
        save()
    answer_over(bot_id, config, user_id, user, over, note)


def seen(bot_id, sender):
    """Remember who talks to the bot. Returns their record."""
    users = entry(bot_id)["users"]
    key = str(sender["id"])
    if key not in users:
        if len(users) >= MAX_USERS:
            return None
        users[key] = {"first": time.time(), "values": {}, "used": {}}
    user = users[key]
    user.update(name=" ".join(filter(None, [sender.get("first_name"), sender.get("last_name")])),
                username=sender.get("username", ""), last=time.time(), blocked=False)
    for v in entry(bot_id)["config"]["values"]:
        user["values"].setdefault(v["name"], v["start"])
    return user


def joined(bot_id, config, user_id):
    channel = config.get("join", {}).get("channel")
    if not channel:
        return True
    try:
        member = tg(core.bots[bot_id]["token"], "getChatMember", chat_id=channel, user_id=int(user_id))
    except RuntimeError as e:  # a broken setting must not lock everybody out
        core.log.error("%s: cannot check %s: %s", core.bots[bot_id]["name"], channel, e)
        return True
    return member["status"] in ("creator", "administrator", "member") or bool(member.get("is_member"))


def ask_to_join(bot_id, config, user_id):
    join = config["join"]
    link = join["link"] or "https://t.me/" + join["channel"].lstrip("@")
    buttons = [[{"text": "📢 Join the channel", "url": link}], [{"text": "✅ I joined", "callback_data": "joined"}]]
    tg(core.bots[bot_id]["token"], "sendMessage", chat_id=int(user_id), text=join["text"] or JOIN_TEXT,
            reply_markup={"inline_keyboard": buttons})


def reward(bot_id, config, user):
    """Pay whoever invited this new person, once."""
    with core.lock:
        friend = entry(bot_id)["users"].get(user.pop("ref", None))
        if not friend or friend.get("banned"):
            return
        friend["invites"] = friend.get("invites", 0) + 1
        invite = config.get("invite") or EMPTY["invite"]
        name, amount = invite["value"], invite["reward"]
        if name:
            try:
                friend["values"][name] = number(friend["values"].get(name, 0) + amount)
            except ValueError:
                pass
        save()
        friend_id = next(k for k, v in entry(bot_id)["users"].items() if v is friend)
    try:
        tg(core.bots[bot_id]["token"], "sendMessage", chat_id=int(friend_id),
                text="🎉 Someone joined with your link." + (f" +{amount} {name}" if name and amount else ""))
    except RuntimeError:
        pass  # they may have blocked the bot


def handle(bot_id, update):
    """True when the update belongs to a private chat, so the channel tools can skip it."""
    query = update.get("callback_query")
    message = query["message"] if query else update.get("message")
    member = update.get("my_chat_member")
    chat = (message or member or {}).get("chat", {})
    if update.get("chat_member"):
        group_event(bot_id, update["chat_member"])
        return True
    if chat.get("type") != "private":
        return bool(query or member)
    token = core.bots[bot_id]["token"]
    if member:
        with core.lock:
            user = entry(bot_id)["users"].get(str(chat["id"]))
            if user:
                user["blocked"] = member["new_chat_member"]["status"] == "kicked"
                save()
        return True
    sender = query["from"] if query else message["from"]
    with core.lock:
        new = str(sender["id"]) not in entry(bot_id)["users"]
        user = seen(bot_id, sender)
        words = (message.get("text") or "").split() if not query else []
        if user and new and len(words) == 2 and words[0] == "/start" and words[1].startswith("ref"):
            friend = words[1][3:]
            if friend != str(sender["id"]) and friend in entry(bot_id)["users"]:
                user["ref"] = friend
        save()
    config = entry(bot_id)["config"]
    if user and user.get("banned"):  # blocked from the panel: stay silent
        if query:
            tg(token, "answerCallbackQuery", callback_query_id=query["id"])
        return True
    if query and query.get("data") == "joined" and user and config["on"]:
        ok = joined(bot_id, config, sender["id"])
        tg(token, "answerCallbackQuery", callback_query_id=query["id"],
                **({} if ok else {"text": "You have not joined yet", "show_alert": True}))
        if ok:
            reward(bot_id, config, user)
            run(bot_id, config, str(sender["id"]), user, config["start"], True)
        return True
    if query:
        popup = {}
        found = re.fullmatch(r"pop:(\d+):(\w+)", query.get("data", ""))
        if found:
            buttons = [b for row in config["actions"].get(found[2], {}).get("buttons", []) for b in row]
            if int(found[1]) < len(buttons) and "alert" in buttons[int(found[1])]:
                popup = {"text": buttons[int(found[1])]["alert"], "show_alert": True}
        tg(token, "answerCallbackQuery", callback_query_id=query["id"], **popup)
        if found:
            return True
    if not user or not config["on"]:
        return True
    key, start = None, False
    if query:
        key = query.get("data", "").removeprefix("go:")
        user["message"] = None
    else:
        text = message.get("text", "")
        user["message"], user["text"] = message.get("message_id"), text[:500]
        word = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if word == "/start":
            key, start = config["start"], True
        elif word:
            key = next((c["go"] for c in config["commands"] if "/" + c["command"] == word), None)
        else:  # the menu the person is looking at first, then any other
            every = [rows_for(config, user.get("menu", "main")), config["menu"],
                     *(m["rows"] for m in config.get("menus", {}).values())]
            key = next((b["go"] for rows in every for row in rows for b in row if b["text"] == text), None)
    if user.get("asking") and not query:
        if key is None or user["asking"].get("type") in ("choice", "multi"):
            if not start:
                return answered(bot_id, config, str(sender["id"]), user, message) or True
        with core.lock:  # they pressed something else instead of answering
            user.pop("asking", None)
            save()
    if key is None and not query and not message.get("text", "").startswith("/"):
        said, triggers = message.get("text", "").casefold(), config.get("triggers", [])
        key = next((t["go"] for t in triggers if t["type"] == "keyword" and t["word"].casefold() in said), None) \
            or next((t["go"] for t in triggers if t["type"] == "any"), None)
    if not joined(bot_id, config, sender["id"]):
        ask_to_join(bot_id, config, sender["id"])
        return True
    reward(bot_id, config, user)
    run(bot_id, config, str(sender["id"]), user, key, start)
    return True


def group_event(bot_id, change):
    """Somebody joined or left a group or channel where the bot is an admin."""
    config = entry(bot_id)["config"]
    before, after = (change[k]["status"] in ("member", "administrator", "creator") for k in ("old_chat_member", "new_chat_member"))
    if not config["on"] or before == after:
        return
    who, chat = change["new_chat_member"]["user"], change["chat"]
    for t in config.get("triggers", []):
        if t["type"] != ("join" if after else "leave"):
            continue
        action = config["actions"][t["go"]]
        known = entry(bot_id)["users"].get(str(who["id"]))
        if chat["type"] == "channel" and not known:
            continue  # in a channel the message goes to the person, who must have started the bot
        user = known or {"name": who.get("first_name", ""), "username": who.get("username", ""), "values": {}}
        text, entities = core.styled(fill(action["text"], str(who["id"]), user, bot_id))
        links = [[b for b in row if "url" in b] for row in markup_of(action)]
        markup = {"inline_keyboard": [row for row in links if row]} if any(links) else None
        if text or action.get("media"):
            deliver(bot_id, who["id"] if chat["type"] == "channel" else chat["id"], text, entities, markup, action.get("media"))


def send_to(bot_id, config, ids, key, extra=None):
    """Run a block for several people, as a timer or webhook asks."""
    for user_id in ids:
        user = entry(bot_id)["users"].get(user_id)
        if not user or user.get("banned") or user.get("blocked"):
            continue
        user.setdefault("answers", {}).update(extra or {})
        user["message"] = None
        try:
            run(bot_id, config, user_id, user, key)
        except (RuntimeError, OSError) as e:
            if "blocked" in str(e) or "deactivated" in str(e):
                user["blocked"] = True
        time.sleep(0.05)


def clock():
    """Fire the timed triggers."""
    while True:
        time.sleep(20)
        try:
            tick(time.time())
        except Exception:
            core.log.exception("Bot Builder clock")


def tick(now):
    for bot_id in list(data):
        saved, bot = data.get(bot_id), core.bots.get(bot_id)
        if not saved or not bot or bot.get("paused") or not saved["config"].get("on"):
            continue
        for t in saved["config"].get("triggers", []):
            if t["type"] != "schedule":
                continue
            ran = saved.setdefault("ran", {})
            last = ran.setdefault(t["id"], now)
            if t.get("at"):
                hour, minute = map(int, t["at"].split(":")[:2])
                due = datetime.datetime.fromtimestamp(now).replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()
                if not last < due <= now:
                    continue
            elif now - last < t["every"] * 60:
                continue
            ran[t["id"]] = now
            save()
            threading.Thread(target=send_to, args=(bot_id, saved["config"], list(saved["users"]), t["go"]), daemon=True).start()


def hook(bot_id, secret):
    """POST /hook/<bot>/<secret> runs the webhook blocks. The secret is the password."""
    saved, bot = data.get(bot_id), core.bots.get(bot_id)
    if not saved or not bot or not hmac.compare_digest(saved.get("secret", "").encode(), secret.encode()):
        return jsonify(error="Not found"), 404
    if bot.get("paused") or not saved["config"].get("on"):
        return jsonify(error="This bot is off"), 409
    if time.time() - saved.get("hooked", 0) < 2:
        return jsonify(error="Too many calls"), 429
    saved["hooked"] = time.time()
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    ids = [str(body["user_id"])] if "user_id" in body else list(saved["users"])
    extra = {"hook": str(body.get("text", ""))[:500]}
    for t in saved["config"].get("triggers", []):
        if t["type"] == "webhook":
            threading.Thread(target=send_to, args=(bot_id, saved["config"], ids, t["go"], extra), daemon=True).start()
    return jsonify(ok=True)


# ---------- the test studio ----------

def simulate(bot_id, d):
    """Play one message through the unpublished setup, without touching Telegram or saved people."""
    config = clean_config({**d["config"], "on": True, "join": d["config"].get("join") or {}})
    state = d.get("state") or {}
    user = state.get("user")
    who = {"id": 1000, "first_name": "Test", "last_name": "user", "username": "tester"}
    sim.entry = {"config": config, "users": {"1000": user} if user else {}}
    sim.out, sim.trace = [], []
    sim.member, sim.admin = bool(state.get("member", True)), bool(state.get("admin"))
    try:
        event = d.get("event") or {}
        kind, chat = event.get("type"), {"id": 1000, "type": "private"}
        if kind == "run":
            record = seen(bot_id, who)
            run(bot_id, config, "1000", record, event.get("key"))
        elif kind == "tap":
            handle(bot_id, {"callback_query": {"id": "t", "data": str(event.get("data", "")), "from": who,
                                               "message": {"chat": chat}}})
        else:
            message = {"message_id": 1, "from": who, "chat": chat}
            if kind == "contact":
                message["contact"] = {"phone_number": "+989120000000", "user_id": 1000}
            elif kind == "location":
                message["location"] = {"latitude": 35.7, "longitude": 51.4}
            elif kind == "file":
                message["document"] = {"file_id": "test-file"}
            else:
                message["text"] = str(event.get("text", ""))[:500]
            handle(bot_id, {"message": message})
        return {"out": sim.out, "trace": sim.trace, "state": {"user": sim.entry["users"].get("1000")}}
    finally:
        sim.out = None


# ---------- broadcast ----------

def broadcast(bot_id, ids, text, entities, media):
    progress = sending[bot_id]
    for n, user_id in enumerate(ids):
        if bot_id not in core.bots:
            break
        for attempt in (1, 2):
            try:
                deliver(bot_id, int(user_id), text, entities, media=media)
                progress["sent"] += 1
            except (RuntimeError, OSError) as e:
                wait = re.search(r"retry after (\d+)", str(e))
                if wait and attempt == 1:
                    time.sleep(int(wait[1]) + 1)
                    continue
                progress["failed"] += 1
                if "blocked" in str(e) or "deactivated" in str(e):
                    with core.lock:
                        entry(bot_id)["users"][user_id]["blocked"] = True
            break
        time.sleep(0.05)  # Telegram allows about 30 messages a second
    with core.lock:
        progress["running"] = False
        save()
        if media:
            discard([media["file"]])
    core.log.info("Broadcast finished: %s sent, %s failed", progress["sent"], progress["failed"])


# ---------- the panel ----------

def api():
    d = request.args if request.method == "GET" else request.json
    bot_id = d.get("bot")
    if bot_id not in core.bots:
        return jsonify(error="Choose a bot"), 400
    with core.lock:
        saved = entry(bot_id)
        if request.method == "GET":
            users = sorted(saved["users"].items(), key=lambda kv: -kv[1]["last"])
            if not saved.get("secret"):
                saved["secret"] = secrets.token_hex(16)
                save()
            return jsonify(config={**EMPTY, **(saved.get("draft") or saved["config"])}, total=len(users),
                           draft=bool(saved.get("draft")), hook=f"/hook/{bot_id}/{saved['secret']}",
                           sending=sending.get(bot_id), dev=bool(session.get("dev")),
                           users=[{"id": k, **{f: v[f] for f in ("name", "username", "first", "last", "blocked", "values")}, "invites": v.get("invites", 0), "banned": v.get("banned", False), "answers": v.get("answers", {})}
                                  for k, v in users[:200]])
    try:
        if d.get("kind") == "test":
            return jsonify(simulate(bot_id, d))
        if d.get("kind") in ("draft", "discard"):  # autosave: kept, but not live until published
            draft = d.get("config") if d["kind"] == "draft" else None
            if draft is not None and (not isinstance(draft, dict) or not isinstance(draft.get("actions"), dict)
                                      or len(json.dumps(draft)) > 300000):
                raise ValueError("This setup is too big to save")
            with core.lock:
                old = files_in(saved.get("draft"))
                saved["draft"] = draft
                discard(old)
                save()
            return jsonify(ok=True)
        if d.get("kind") == "value":
            with core.lock:
                saved["users"][d["user"]]["values"][d["name"]] = number(d["amount"])
                save()
        elif d.get("kind") == "ban":
            with core.lock:
                saved["users"][d["user"]]["banned"] = bool(d.get("on"))
                save()
        elif d.get("kind") == "send":
            text, entities = core.styled(str(d.get("text", "")).strip())
            if d.get("user") not in saved["users"] or not text or core.utf16(text) > 4096:
                raise ValueError("Write a message of up to 4096 characters")
            deliver(bot_id, int(d["user"]), text, entities)
        elif d.get("kind") == "broadcast":
            media = media_of(d.get("media"))
            text, entities = core.styled(str(d.get("text", "")).strip())
            if not (text or media) or core.utf16(text) > (1024 if media else 4096):
                raise ValueError("Write the message: up to 4096 characters, or 1024 with a file")
            with core.lock:
                if sending.get(bot_id, {}).get("running"):
                    raise ValueError("A broadcast is already being sent")
                ids = [k for k, v in saved["users"].items() if not v["blocked"] and not v.get("banned")]
                if not ids:
                    raise ValueError("Nobody has started this bot yet")
                sending[bot_id] = {"sent": 0, "failed": 0, "total": len(ids), "running": True}
            threading.Thread(target=broadcast, args=(bot_id, ids, text, entities, media), daemon=True).start()
        else:
            raw = {**EMPTY, **saved["config"], "on": bool(d.get("on"))} if d.get("kind") == "toggle" else d["config"]
            config = clean_config(raw)
            token = core.bots[bot_id]["token"]
            channel = config["join"]["channel"]
            if channel:
                me = tg(token, "getChatMember", chat_id=channel, user_id=int(token.split(":")[0]))
                if me["status"] not in ("administrator", "creator"):
                    raise RuntimeError(f"Make the bot an admin of {channel} first")
            if config["on"]:
                commands = [{"command": "start", "description": "Start"}] + [
                    {"command": c["command"], "description": c["desc"]} for c in config["commands"]]
                tg(token, "setMyCommands", commands=commands)
            elif saved["config"]["on"]:
                tg(token, "deleteMyCommands")
            with core.lock:
                old = files_in(saved["config"]) | files_in(saved.get("draft"))
                if d.get("kind") != "toggle":
                    saved.pop("draft", None)
                elif saved.get("draft"):
                    saved["draft"]["on"] = config["on"]
                known = {t["id"] for t in saved["config"].get("triggers", [])}
                for t in config["triggers"]:  # a new timer starts counting now
                    if t["id"] not in known:
                        saved.setdefault("ran", {}).pop(t["id"], None)
                saved["config"] = config
                discard(old)
                for user in saved["users"].values():
                    for v in config["values"]:
                        user["values"].setdefault(v["name"], v["start"])
                save()
    except ValueError as e:
        return jsonify(error=str(e) or "Check what you entered"), 400
    except (RuntimeError, KeyError, TypeError, AttributeError) as e:
        return jsonify(error=str(e) if isinstance(e, RuntimeError) else "Check what you entered"), 400
    core.log.info("Panel action: builder %s", d.get("kind", "save"))
    return jsonify(ok=True)
