"""Bot Builder: who started each bot, and the menus, buttons, commands and values its owner sets up."""
import math, re, time

from flask import jsonify, request

core = data = None
MAX_USERS = 10000
ID = re.compile(r"[a-z0-9]{1,16}")
NAME = re.compile(r"[a-z][a-z0-9_]{0,19}")  # value and command names
OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
       "/": lambda a, b: a / b, "=": lambda a, b: b}
EMPTY = {"on": False, "start": "", "values": [], "actions": {}, "menu": [], "commands": []}


def init(c):
    global core, data, FILE
    core = c
    FILE = c.BASE / "builder.json"
    data = c.load(FILE, {})
    c.app.add_url_rule("/api/builder", view_func=api, methods=["GET", "POST"])


def entry(bot_id):
    return data.setdefault(bot_id, {"config": dict(EMPTY), "users": {}})


def forget(bot_id):
    with core.lock:
        if data.pop(bot_id, None):
            core.save(FILE, data)


def number(value):
    value = float(value)
    if not math.isfinite(value) or abs(value) > 1e12:
        raise ValueError("Use a number up to 1,000,000,000,000")
    return int(value) if value == int(value) else round(value, 4)


# ---------- checking what the panel saves ----------

def rows_of(rows, actions, links):
    """Keyboard rows, keeping only complete buttons."""
    clean = []
    for row in rows[:12]:
        buttons = []
        for b in row[:8]:
            text, go, url = str(b.get("text", "")).strip()[:64], str(b.get("go", "")), str(b.get("url", "")).strip()
            if not text:
                raise ValueError("Every button needs a name")
            if links and url:
                if not url.startswith("https://"):
                    raise ValueError(f"The link of “{text}” must start with https://")
                buttons.append({"text": text, "url": url[:500]})
            elif go in actions:
                buttons.append({"text": text, "go": go})
            else:
                raise ValueError(f"Choose what the button “{text}” does")
        if buttons:
            clean.append(buttons)
    return clean


def clean_config(d):
    values, names = [], {"name", "id"}
    for v in d.get("values", [])[:10]:
        name = str(v.get("name", "")).strip().lower()
        if not NAME.fullmatch(name) or name in names:
            raise ValueError("Value names are different English words, like coins or points")
        names.add(name)
        values.append({"name": name, "start": number(v.get("start") or 0)})
    raw = d.get("actions", {})
    if len(raw) > 50 or not all(ID.fullmatch(k) for k in raw):
        raise ValueError("Up to 50 messages")
    actions = {}
    for key, a in raw.items():
        name, text = str(a.get("name", "")).strip()[:40], str(a.get("text", "")).strip()
        if not name or not text or len(text) > 3500:
            raise ValueError("Every message needs a name and a text of up to 3500 characters")
        action = {"name": name, "text": text, "buttons": rows_of(a.get("buttons", []), raw, True),
                  "wait": max(0, number(a.get("wait") or 0))}
        change = a.get("change") or {}
        if change.get("value"):
            op, amount = change.get("op"), number(change.get("num") or 0)
            if change["value"] not in names - {"name", "id"} or op not in OPS:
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
    menu = rows_of(d.get("menu", []), actions, False)
    labels = [b["text"] for row in menu for b in row]
    if len(set(labels)) != len(labels):  # Telegram only tells the bot the name that was tapped
        raise ValueError("Two menu buttons have the same name")
    return {"on": bool(d.get("on")), "start": start, "values": values, "actions": actions,
            "menu": menu, "commands": commands}


# ---------- talking to the bot's users ----------

def keyboard(config):
    if not config["menu"]:
        return {"remove_keyboard": True}
    return {"keyboard": [[{"text": b["text"]} for b in row] for row in config["menu"]],
            "resize_keyboard": True, "is_persistent": True}


def fill(text, user_id, user):
    words = {"name": user["name"], "id": user_id, **user["values"]}
    return re.sub(r"\{(\w+)\}", lambda m: str(words.get(m[1], m[0])), text)


def run(token, config, user_id, user, key, start=False):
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
    text, entities = core.styled(fill(action["text"], user_id, user))
    inline = [[{"text": b["text"], **({"url": b["url"]} if "url" in b else {"callback_data": "go:" + b["go"]})}
               for b in row] for row in action["buttons"]]
    if inline:
        if start and config["menu"]:  # one message cannot carry both kinds of keyboard
            send("👋", reply_markup=keyboard(config))
        send(text[:4096], entities=entities, reply_markup={"inline_keyboard": inline})
    else:
        send(text[:4096], entities=entities, reply_markup=keyboard(config))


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
        user = seen(bot_id, sender)
        core.save(FILE, data)
    config = entry(bot_id)["config"]
    if query:
        core.tg(token, "answerCallbackQuery", callback_query_id=query["id"])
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
        else:
            key = next((b["go"] for row in config["menu"] for b in row if b["text"] == text), None)
    run(token, config, str(sender["id"]), user, key, start)
    return True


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
            return jsonify(config=saved["config"], total=len(users),
                           users=[{"id": k, **{f: v[f] for f in ("name", "username", "first", "last", "blocked", "values")}}
                                  for k, v in users[:200]])
    try:
        if d.get("kind") == "value":
            with core.lock:
                saved["users"][d["user"]]["values"][d["name"]] = number(d["amount"])
                core.save(FILE, data)
        else:
            config = clean_config(d["config"])
            token = core.bots[bot_id]["token"]
            if config["on"]:
                commands = [{"command": "start", "description": "Start"}] + [
                    {"command": c["command"], "description": c["desc"]} for c in config["commands"]]
                core.tg(token, "setMyCommands", commands=commands)
            elif saved["config"]["on"]:
                core.tg(token, "deleteMyCommands")
            with core.lock:
                saved["config"] = config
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
