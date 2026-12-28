"""Bot Builder: who started each bot, and the menus, buttons, commands and values its owner sets up."""
import json, math, operator, random, re, threading, time, uuid
from pathlib import Path

import extras
from flask import jsonify, request

core = data = None
MAX_USERS = 10000
ID = re.compile(r"[a-z0-9]{1,16}")
NAME = re.compile(r"[a-z][a-z0-9_]{0,19}")  # value and command names
OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
       "/": lambda a, b: a / b, "=": lambda a, b: b}
FILENAME = re.compile(r"[0-9a-f]{8}\.(mp3|m4a|ogg|jpe?g|png|gif|webp|mp4|mov)")
KINDS = ("photo", "audio", "voice", "video", "animation")
EMPTY = {"on": False, "start": "", "values": [], "actions": {}, "menu": [], "menus": {}, "commands": [], "pos": {},
         "invite": {"value": "", "reward": 0}, "join": {"channel": "", "link": "", "text": ""}}
STYLES = ("primary", "success", "danger")  # Telegram's blue, green and red buttons
TESTS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "=": operator.eq, "!=": operator.ne}
EXTRA = ("url", "app", "copy", "alert")  # what a button under a message can do besides sending one
JOIN_TEXT = "Please join our channel first, then tap “I joined”."
sending = {}  # bot_id -> progress of its broadcast


def init(c):
    global core, data, FILE
    core = c
    FILE = c.BASE / "builder.json"
    data = c.load(FILE, {})
    c.app.add_url_rule("/api/builder", view_func=api, methods=["GET", "POST"])
    c.app.add_url_rule("/api/builder/media", view_func=upload, methods=["POST"])


def entry(bot_id):
    return data.setdefault(bot_id, {"config": dict(EMPTY), "users": {}})


def forget(bot_id):
    with core.lock:
        old = data.pop(bot_id, None)
        if old:
            discard(files_in(old["config"]))
            core.save(FILE, data)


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
        kind = "animation" if f and f.filename.lower().endswith(".gif") else extras.classify(f)[0]
        name = uuid.uuid4().hex[:8] + Path(f.filename).suffix.lower()
        if not FILENAME.fullmatch(name):
            raise RuntimeError("Choose a JPG, PNG, GIF, MP4, MOV, MP3, M4A or OGG file")
        folder = core.BASE / "uploads"
        folder.mkdir(mode=0o700, exist_ok=True)
        f.save(folder / name)
    except (RuntimeError, OSError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(file=name, kind=kind, name=f.filename[:100])


def files_in(config):
    return {a["media"]["file"] for a in config["actions"].values() if a.get("media")}


def discard(names):
    """Delete attachments that no bot uses any more."""
    used = set().union(*(files_in(e["config"]) for e in data.values())) if data else set()
    for name in set(names) - used:
        (core.BASE / "uploads" / name).unlink(missing_ok=True)


def deliver(bot_id, chat, text, entities, markup=None, media=None):
    token = core.bots[bot_id]["token"]
    extra = {"reply_markup": markup} if markup else {}
    if not media:
        return core.tg(token, "sendMessage", chat_id=chat, text=text[:4096], entities=entities, **extra)
    kind, method = media["kind"], "send" + media["kind"].title()
    extra.update(chat_id=chat, caption=text, caption_entities=entities)
    cache = entry(bot_id).setdefault("files", {})  # Telegram's own id, so a file is uploaded once
    if media["file"] in cache:
        return core.tg(token, method, **{kind: cache[media["file"]]}, **extra)
    form = {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in extra.items()}
    with open(core.BASE / "uploads" / media["file"], "rb") as stream:
        sent = core.tg(token, method, files={kind: (media["name"], stream)}, **form)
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
    values, names = [], {"name", "id", "link", "invites", "random", "answer"}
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
    if len(raw) > 50 or not all(ID.fullmatch(k) for k in raw):
        raise ValueError("Up to 50 messages")
    actions = {}
    for key, a in raw.items():
        name, text = str(a.get("name", "")).strip()[:40], str(a.get("text", "")).strip()
        media = media_of(a.get("media"))
        if not name or not (text or media) or len(text) > (900 if media else 3500):
            raise ValueError("Every message needs a name and a text: up to 3500 characters, or 900 with a file")
        action = {"name": name, "text": text, "buttons": rows_of(a.get("buttons", []), raw, True),
                  "wait": max(0, number(a.get("wait") or 0))}
        if media:
            action["media"] = media
        rules = []
        for r in a.get("rules", [])[:8]:
            text_test = r.get("value") == "answer"
            if (r.get("value") not in [v["name"] for v in values] + ["invites", "random", "answer"]
                    or r.get("op") not in (("=", "!=", "has") if text_test else TESTS)):
                raise ValueError(f"Finish the conditions of “{name}”")
            if r.get("go") not in raw or r["go"] == key:
                raise ValueError(f"Choose another message for each condition of “{name}”")
            rules.append({"value": r["value"], "op": r["op"], "go": r["go"],
                          "num": str(r.get("num", "")).strip()[:100] if text_test else number(r.get("num") or 0)})
        if rules:
            action["rules"] = rules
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
        ask = a.get("ask") or {}
        if ask.get("save") or ask.get("go"):
            save = str(ask.get("save", "")).strip().lower()
            if not NAME.fullmatch(save) or save in names:
                raise ValueError(f"“{name}”: give the answer an English name like address")
            if ask.get("go") and ask["go"] not in raw:
                raise ValueError(f"“{name}”: choose what comes after the answer")
            action["ask"] = {"save": save, "go": ask.get("go") or ""}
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
            "menu": menu, "menus": menus, "commands": commands, "pos": pos}


# ---------- talking to the bot's users ----------

def rows_for(config, menu_id):
    return (config.get("menus", {}).get(menu_id) or {}).get("rows") or config["menu"]


def keyboard(config, menu_id="main"):
    rows = rows_for(config, menu_id)
    if not rows:
        return {"remove_keyboard": True}
    return {"keyboard": [[{k: b[k] for k in ("text", "style") if k in b} for b in row] for row in rows],
            "resize_keyboard": True, "is_persistent": True}


def fill(text, user_id, user, bot_id):
    words = {**user.get("answers", {}), "answer": user.get("answer", ""),
             "name": user["name"], "id": user_id, "invites": user.get("invites", 0),
             "link": f"https://t.me/{core.bots[bot_id]['name'].lstrip('@')}?start=ref{user_id}", **user["values"]}
    return re.sub(r"\{(\w+)\}", lambda m: str(words.get(m[1], m[0])), text)


def decide(config, user, key):
    """Follow the if / else-if rules to the message that should really be sent."""
    roll = random.randint(1, 100)
    for _ in range(6):  # two messages that point at each other must not loop for ever
        for r in config["actions"].get(key, {}).get("rules", []):
            name = r["value"]
            have = 0 if name == "answer" else roll if name == "random" else user.get("invites", 0) if name == "invites" else user["values"].get(name, 0)
            if name == "answer":
                got, want = user.get("answer", "").strip().casefold(), r["num"].casefold()
                passed = want in got if r["op"] == "has" else (got == want) == (r["op"] == "=")
            else:
                passed = TESTS[r["op"]](have, r["num"])
            if passed:
                key = r["go"]
                break
        else:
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


def run(bot_id, config, user_id, user, key, start=False, depth=0):
    key = decide(config, user, key)
    token = core.bots[bot_id]["token"]
    action = config["actions"].get(key)
    if not action:
        return
    send = lambda text, **extra: core.tg(token, "sendMessage", chat_id=int(user_id), text=text, **extra)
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
            except ValueError:
                problem = f"Your {name} cannot go any higher"
        if not problem and action["wait"]:
            user["used"][key] = time.time()
        core.save(FILE, data)
    if problem:
        return send(problem)
    text, entities = core.styled(fill(action["text"], user_id, user, bot_id))
    media = action.get("media")
    inline = markup_of(action)
    for row in inline:
        for out in row:
            if out.get("callback_data", "").startswith("pop:"):
                out["callback_data"] += key  # which message the popup button belongs to
    switch = action.get("menu") or ("main" if start else "")
    with core.lock:
        if switch:
            user["menu"] = switch
        user.pop("asking", None)
        if action.get("ask"):
            user["asking"] = action["ask"]
        core.save(FILE, data)
    menu_id = user.get("menu", "main")
    if inline:
        if switch and rows_for(config, menu_id):  # one message cannot carry both kinds of keyboard
            send("👋" if start else "⌨️", reply_markup=keyboard(config, menu_id))
        deliver(bot_id, int(user_id), text, entities, {"inline_keyboard": inline}, media)
    else:
        deliver(bot_id, int(user_id), text, entities, keyboard(config, menu_id), media)
    if action.get("notify"):
        who = f"{user['name']} (@{user['username']})" if user.get("username") else f"{user['name']} (ID {user_id})"
        extras.tell(f"🔔 {core.bots[bot_id]['name']} · {who}\n{fill(action['notify'], user_id, user, bot_id)}")
    step = action.get("next")
    if step and not action.get("ask") and depth < 8:  # the limit stops steps that go round in circles
        then = (bot_id, config, user_id, user, step["go"], False, depth + 1)
        if step["delay"]:
            timer = threading.Timer(step["delay"], later, then)
            timer.daemon = True
            timer.start()
        else:
            run(*then)


def later(bot_id, *rest):
    bot = core.bots.get(bot_id)
    if bot and not bot.get("paused"):
        try:
            run(bot_id, *rest)
        except (RuntimeError, OSError) as e:
            core.log.error("%s: delayed step failed: %s", bot["name"], e)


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
        member = core.tg(core.bots[bot_id]["token"], "getChatMember", chat_id=channel, user_id=int(user_id))
    except RuntimeError as e:  # a broken setting must not lock everybody out
        core.log.error("%s: cannot check %s: %s", core.bots[bot_id]["name"], channel, e)
        return True
    return member["status"] in ("creator", "administrator", "member") or bool(member.get("is_member"))


def ask_to_join(bot_id, config, user_id):
    join = config["join"]
    link = join["link"] or "https://t.me/" + join["channel"].lstrip("@")
    buttons = [[{"text": "📢 Join the channel", "url": link}], [{"text": "✅ I joined", "callback_data": "joined"}]]
    core.tg(core.bots[bot_id]["token"], "sendMessage", chat_id=int(user_id), text=join["text"] or JOIN_TEXT,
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
        core.save(FILE, data)
        friend_id = next(k for k, v in entry(bot_id)["users"].items() if v is friend)
    try:
        core.tg(core.bots[bot_id]["token"], "sendMessage", chat_id=int(friend_id),
                text="🎉 Someone joined with your link." + (f" +{amount} {name}" if name and amount else ""))
    except RuntimeError:
        pass  # they may have blocked the bot


def handle(bot_id, update):
    """True when the update belongs to a private chat, so the channel tools can skip it."""
    query = update.get("callback_query")
    message = query["message"] if query else update.get("message")
    member = update.get("my_chat_member")
    chat = (message or member or {}).get("chat", {})
    if chat.get("type") != "private":
        return bool(query or member)
    token = core.bots[bot_id]["token"]
    if member:
        with core.lock:
            user = entry(bot_id)["users"].get(str(chat["id"]))
            if user:
                user["blocked"] = member["new_chat_member"]["status"] == "kicked"
                core.save(FILE, data)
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
        core.save(FILE, data)
    config = entry(bot_id)["config"]
    if user and user.get("banned"):  # blocked from the panel: stay silent
        if query:
            core.tg(token, "answerCallbackQuery", callback_query_id=query["id"])
        return True
    if query and query.get("data") == "joined" and user and config["on"]:
        ok = joined(bot_id, config, sender["id"])
        core.tg(token, "answerCallbackQuery", callback_query_id=query["id"],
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
        core.tg(token, "answerCallbackQuery", callback_query_id=query["id"], **popup)
        if found:
            return True
    if not user or not config["on"]:
        return True
    key, start = None, False
    if query:
        key = query.get("data", "").removeprefix("go:")
    else:
        text = message.get("text", "")
        word = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if word == "/start":
            key, start = config["start"], True
        elif word:
            key = next((c["go"] for c in config["commands"] if "/" + c["command"] == word), None)
        else:  # the menu the person is looking at first, then any other
            every = [rows_for(config, user.get("menu", "main")), config["menu"],
                     *(m["rows"] for m in config.get("menus", {}).values())]
            key = next((b["go"] for rows in every for row in rows for b in row if b["text"] == text), None)
    asking = user.get("asking")
    if asking and not query:
        with core.lock:
            user.pop("asking")
            if key is None and text and not word:  # this message is the answer
                answers = user.setdefault("answers", {})
                if asking["save"] in answers or len(answers) < 20:
                    answers[asking["save"]] = text[:500]
                user["answer"] = text[:500]
                key = asking["go"]
            core.save(FILE, data)
    if not joined(bot_id, config, sender["id"]):
        ask_to_join(bot_id, config, sender["id"])
        return True
    reward(bot_id, config, user)
    run(bot_id, config, str(sender["id"]), user, key, start)
    return True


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
        core.save(FILE, data)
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
            return jsonify(config={**EMPTY, **saved["config"]}, total=len(users), sending=sending.get(bot_id),
                           users=[{"id": k, **{f: v[f] for f in ("name", "username", "first", "last", "blocked", "values")}, "invites": v.get("invites", 0), "banned": v.get("banned", False), "answers": v.get("answers", {})}
                                  for k, v in users[:200]])
    try:
        if d.get("kind") == "value":
            with core.lock:
                saved["users"][d["user"]]["values"][d["name"]] = number(d["amount"])
                core.save(FILE, data)
        elif d.get("kind") == "ban":
            with core.lock:
                saved["users"][d["user"]]["banned"] = bool(d.get("on"))
                core.save(FILE, data)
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
                me = core.tg(token, "getChatMember", chat_id=channel, user_id=int(token.split(":")[0]))
                if me["status"] not in ("administrator", "creator"):
                    raise RuntimeError(f"Make the bot an admin of {channel} first")
            if config["on"]:
                commands = [{"command": "start", "description": "Start"}] + [
                    {"command": c["command"], "description": c["desc"]} for c in config["commands"]]
                core.tg(token, "setMyCommands", commands=commands)
            elif saved["config"]["on"]:
                core.tg(token, "deleteMyCommands")
            with core.lock:
                old = files_in(saved["config"])
                saved["config"] = config
                discard(old)
                for user in saved["users"].values():
                    for v in config["values"]:
                        user["values"].setdefault(v["name"], v["start"])
                core.save(FILE, data)
    except ValueError as e:
        return jsonify(error=str(e) or "Check what you entered"), 400
    except (RuntimeError, KeyError, TypeError, AttributeError) as e:
        return jsonify(error=str(e) if isinstance(e, RuntimeError) else "Check what you entered"), 400
    core.log.info("Panel action: builder %s", d.get("kind", "save"))
    return jsonify(ok=True)
