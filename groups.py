"""Groups: welcome, rules, captcha, saved replies, protection and warnings for the groups the bots are in."""
import html, re, threading, time, unicodedata
from collections import deque

from flask import jsonify, request, send_file

core = FILE = None
data = {}  # bot id -> chat id -> group
recent = {}  # (bot, chat, user) -> times and texts of the last messages, for flood and repeats
admins_cache, joined_now = {}, {}

SWITCHES = ("welcome_on", "goodbye_on", "clean_service", "captcha", "links", "forwards", "stickers", "gifs",
            "flood", "repeat", "caps", "night", "tidy", "notify")
NUMBERS = {"captcha_minutes": (5, 0, 1440), "flood_count": (6, 3, 30), "flood_secs": (8, 2, 120),
           "newbie_hours": (0, 0, 720), "warn_limit": (3, 1, 20), "mute_minutes": (60, 1, 43200),
           "warn_days": (30, 0, 365)}
TEXTS = {"welcome": ("Welcome {name} to {group} 👋", 1000), "goodbye": ("Goodbye {name} 👋", 500),
         "rules": ("", 3000), "words": ("", 5000), "replies": ("", 5000),
         "night_from": ("00:00", 5), "night_to": ("07:00", 5), "punishment": ("mute", 4)}
TALK = ("can_send_messages", "can_send_audios", "can_send_documents", "can_send_photos", "can_send_videos",
        "can_send_video_notes", "can_send_voice_notes", "can_send_polls", "can_send_other_messages",
        "can_add_web_page_previews", "can_invite_users")
LINK = re.compile(r"(https?://|www\.|t\.me/|telegram\.me/)", re.I)


def init(c):
    global core, data, FILE
    core = c
    FILE = c.BASE / "groups.json"
    data = c.load(FILE, {})
    c.app.add_url_rule("/api/groups", view_func=api, methods=["GET", "POST"], endpoint="groups_api")
    c.app.add_url_rule("/groups.js", view_func=lambda: send_file(c.BASE / "groups.js"), endpoint="groups_js")
    threading.Thread(target=clock, daemon=True).start()


def save():
    core.save(FILE, data)


def forget(bot_id):
    with core.lock:
        if data.pop(bot_id, None) is not None:
            save()


def defaults():
    return {**{k: False for k in SWITCHES}, **{k: v[0] for k, v in NUMBERS.items()},
            **{k: v[0] for k, v in TEXTS.items()}, "tidy": True}


def clean(settings):
    """Settings from the panel, limited to what makes sense."""
    out = {k: bool(settings.get(k)) for k in SWITCHES}
    for key, (start, low, high) in NUMBERS.items():
        try:
            out[key] = min(high, max(low, int(settings.get(key, start))))
        except (TypeError, ValueError):
            out[key] = start
    for key, (start, limit) in TEXTS.items():
        out[key] = str(settings.get(key, start))[:limit]
    if out["punishment"] not in ("mute", "kick", "ban"):
        out["punishment"] = "mute"
    for key in ("night_from", "night_to"):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", out[key]):
            out[key] = TEXTS[key][0]
    return out


def group(bot_id, chat):
    """The saved group, made with everything off the first time the bot sees it."""
    with core.lock:
        found = data.setdefault(bot_id, {}).get(str(chat["id"]))
        if not found:
            found = data[bot_id][str(chat["id"])] = {"title": "", "settings": defaults(), "warns": {},
                                                     "joined": {}, "pending": {}, "log": []}
            found["title"] = chat.get("title", "Group")
            save()
        elif chat.get("title") and chat["title"] != found["title"]:
            found["title"] = chat["title"]
            save()
        return found


def note(g, text):
    with core.lock:
        g["log"] = [{"at": int(time.time()), "text": text[:200]}, *g["log"]][:50]
        save()


def call(bot_id, method, **params):
    """Ask Telegram; a missing permission is written to the logs instead of stopping the bot."""
    try:
        return core.tg(core.bots[bot_id]["token"], method, **params)
    except (RuntimeError, KeyError) as e:
        core.log.error("Groups: %s failed: %s", method, e)


def say(bot_id, chat, text, seconds=0, **extra):
    sent = call(bot_id, "sendMessage", chat_id=chat, text=text[:4000], parse_mode="HTML", **extra)
    if sent and seconds:
        timer = threading.Timer(seconds, call, (bot_id, "deleteMessage"), {"chat_id": chat, "message_id": sent["message_id"]})
        timer.daemon = True
        timer.start()
    return sent


def mention(user):
    return f'<a href="tg://user?id={int(user["id"])}">{html.escape(user.get("first_name") or "someone", quote=False)}</a>'


def fill(text, user, g):
    """The owner's text as plain text, with {name} and {group}."""
    safe = html.escape(text, quote=False)
    return safe.replace("{name}", mention(user)).replace("{group}", html.escape(g["title"], quote=False))


def is_admin(bot_id, chat, user_id):
    key = (bot_id, chat)
    until, ids = admins_cache.get(key, (0, set()))
    if time.time() > until:
        found = call(bot_id, "getChatAdministrators", chat_id=chat)
        ids = {a["user"]["id"] for a in found or []}
        admins_cache[key] = (time.time() + (60 if found else 10), ids)
    return user_id in ids


# ---------- looking at a message ----------

def plain(text):
    """The same word typed in different ways looks the same: case, Persian and Arabic letters, accents."""
    text = unicodedata.normalize("NFKD", text).casefold().replace("ي", "ی").replace("ك", "ک")
    return "".join(c for c in text if not unicodedata.combining(c) and c not in "\u200c\u200d\u0640")


def banned_word(words, text):
    text = plain(text)
    for word in re.split(r"[\n,،]+", words):
        word = plain(word.strip())
        part = word.endswith("*")  # “spam*” also matches inside longer words
        word = word.rstrip("*")
        if word and re.search(re.escape(word) if part else rf"(?<!\w){re.escape(word)}(?!\w)", text):
            return word


def at_night(s, now):
    start, end = s["night_from"], s["night_to"]
    return start <= now < end if start <= end else now >= start or now < end


def offence(g, key, message, edited):
    """Why this message is not allowed, or None."""
    s = g["settings"]
    text = message.get("text") or message.get("caption") or ""
    entities = message.get("entities") or message.get("caption_entities") or []
    if s["night"] and not edited and at_night(s, time.strftime("%H:%M")):
        return "night"
    if s["words"] and banned_word(s["words"], text):
        return "a banned word"
    linked = any(e["type"] in ("url", "text_link") for e in entities) or bool(LINK.search(text))
    since = g["joined"].get(str(key[2]))
    if linked and s["links"]:
        return "links are not allowed"
    if linked and s["newbie_hours"] and since and time.time() - since < s["newbie_hours"] * 3600:
        return "new members cannot send links yet"
    if s["forwards"] and (message.get("forward_origin") or message.get("forward_date")):
        return "forwards are not allowed"
    if s["stickers"] and message.get("sticker"):
        return "stickers are not allowed"
    if s["gifs"] and message.get("animation"):
        return "GIFs are not allowed"
    letters = [c for c in text if c.lower() != c.upper()]
    if s["caps"] and len(letters) >= 15 and sum(c.isupper() for c in letters) > len(letters) * 0.8:
        return "too many capital letters"
    if edited:
        return None
    seen = recent.setdefault(key, deque(maxlen=40))
    now = time.time()
    seen.append((now, plain(text)))
    if s["flood"] and sum(now - t <= s["flood_secs"] for t, _ in seen) >= s["flood_count"]:
        seen.clear()
        return "flooding"
    if s["repeat"] and text and sum(x == plain(text) and now - t <= 120 for t, x in seen) >= 3:
        seen.clear()
        return "repeating the same message"


# ---------- warnings ----------

def live_warns(g, user_id):
    days = g["settings"]["warn_days"]
    entry = g["warns"].get(str(user_id), {})
    return [t for t in entry.get("times", []) if not days or time.time() - t < days * 86400]


def warn(bot_id, chat, g, user, reason):
    s = g["settings"]
    with core.lock:
        times = [*live_warns(g, user["id"]), int(time.time())]
        g["warns"][str(user["id"])] = {"name": user.get("first_name", "someone")[:60], "times": times}
        save()
    count, limit, seconds = len(times), s["warn_limit"], 30 if s["tidy"] else 0
    if count < limit:
        say(bot_id, chat, f"⚠️ {mention(user)}: {reason}. Warning {count} of {limit}.", seconds)
        note(g, f"⚠️ {user.get('first_name', '')}: {reason} ({count}/{limit})")
        return
    done = punish(bot_id, chat, user["id"], s["punishment"], s["mute_minutes"])
    if done:
        with core.lock:
            g["warns"].pop(str(user["id"]), None)
            save()
    what = {"mute": f"muted for {s['mute_minutes']} minutes", "kick": "removed", "ban": "banned"}[s["punishment"]]
    result = what if done else "at the warning limit, but I lack the right to act"
    say(bot_id, chat, f"🚫 {mention(user)} is {result} ({reason}).", seconds)
    note(g, f"🚫 {user.get('first_name', '')}: {result} ({reason})")
    if s["notify"]:
        extras_tell(f"🛡 {g['title']}: {user.get('first_name', '')} (ID {user['id']}) is {result}. Reason: {reason}")


def extras_tell(text):
    import extras
    extras.tell(text)


def punish(bot_id, chat, user_id, how, minutes=0):
    if how == "mute":
        return call(bot_id, "restrictChatMember", chat_id=chat, user_id=user_id,
                    permissions={"can_send_messages": False}, until_date=int(time.time()) + max(1, minutes) * 60)
    done = call(bot_id, "banChatMember", chat_id=chat, user_id=user_id)
    if done and how == "kick":
        call(bot_id, "unbanChatMember", chat_id=chat, user_id=user_id, only_if_banned=True)
    return done


def release(bot_id, chat, user_id):
    return call(bot_id, "restrictChatMember", chat_id=chat, user_id=user_id, permissions=dict.fromkeys(TALK, True))


# ---------- joining and leaving ----------

def arrived(bot_id, chat, g, user):
    if user.get("is_bot") or time.time() - joined_now.get((bot_id, chat, user["id"]), 0) < 30:
        return  # Telegram can report one join twice
    joined_now[(bot_id, chat, user["id"])] = time.time()
    s = g["settings"]
    with core.lock:
        g["joined"][str(user["id"])] = int(time.time())
        for old in list(g["joined"])[:-500]:
            del g["joined"][old]
        save()
    if s["captcha"] and punish_new(bot_id, chat, user["id"]):
        button = {"inline_keyboard": [[{"text": "✅ I am not a robot", "callback_data": f"g:ok:{user['id']}"}]]}
        sent = say(bot_id, chat, f"👋 {mention(user)}, tap the button to start chatting.", reply_markup=button)
        with core.lock:
            until = time.time() + s["captcha_minutes"] * 60 if s["captcha_minutes"] else 0
            g["pending"][str(user["id"])] = {"until": until, "message": sent and sent["message_id"]}
            save()
    elif s["welcome_on"] and s["welcome"]:
        say(bot_id, chat, fill(s["welcome"], user, g), 300 if s["tidy"] else 0)


def punish_new(bot_id, chat, user_id):
    return call(bot_id, "restrictChatMember", chat_id=chat, user_id=user_id, permissions={"can_send_messages": False})


def left(bot_id, chat, g, user):
    with core.lock:
        g["pending"].pop(str(user["id"]), None)
        save()
    s = g["settings"]
    key = (bot_id, chat, -user["id"])
    if s["goodbye_on"] and s["goodbye"] and not user.get("is_bot") and time.time() - joined_now.get(key, 0) > 30:
        joined_now[key] = time.time()
        say(bot_id, chat, fill(s["goodbye"], user, g), 120 if s["tidy"] else 0)


def clock():
    """Remove people who never pressed the captcha button."""
    while True:
        time.sleep(20)
        with core.lock:
            late = [(b, c, u) for b, chats in data.items() for c, g in chats.items()
                    for u, p in g["pending"].items() if p["until"] and time.time() > p["until"]]
        for bot_id, chat, user_id in late:
            bot = core.bots.get(bot_id)
            if not bot or bot.get("paused"):
                continue
            g = data[bot_id][chat]
            with core.lock:
                waiting = g["pending"].pop(user_id, None)
                save()
            if waiting:
                punish(bot_id, int(chat), int(user_id), "kick")
                if waiting.get("message"):
                    call(bot_id, "deleteMessage", chat_id=int(chat), message_id=waiting["message"])
                note(g, f"🤖 Removed {user_id}: did not pass the check")


# ---------- commands ----------

def command(bot_id, chat, g, message, admin):
    """True when the message was one of the group commands."""
    words = message.get("text", "").split()
    if not words or not words[0].startswith("/"):
        return False
    name, _, target = words[0][1:].lower().partition("@")
    if target and target != core.bots[bot_id]["name"].lstrip("@").lower():
        return False
    user, other = message["from"], message.get("reply_to_message", {}).get("from")
    if name == "rules" and g["settings"]["rules"]:
        say(bot_id, chat, "📜 <b>Rules</b>\n" + fill(g["settings"]["rules"], user, g))
    elif name == "warns":
        who = other or user
        say(bot_id, chat, f"⚠️ {mention(who)} has {len(live_warns(g, who['id']))} of {g['settings']['warn_limit']} warnings.", 30)
    elif name == "report" and other:
        extras_tell(f"🚨 Report in {g['title']} by {user.get('first_name', '')}: {other.get('first_name', '')} "
                    f"(ID {other['id']}) wrote: {message['reply_to_message'].get('text', '(media)')[:500]}")
        say(bot_id, chat, "Reported to the owner.", 20)
    elif name in ("warn", "unwarn", "mute", "unmute", "kick", "ban", "unban"):
        if not admin:
            return True
        if not other or other.get("is_bot") or is_admin(bot_id, chat, other["id"]):
            say(bot_id, chat, "Reply to a member’s message with this command.", 20)
            return True
        done, text = True, ""
        if name == "warn":
            warn(bot_id, chat, g, other, " ".join(words[1:])[:100] or "warned by an admin")
            return True
        if name == "unwarn":
            with core.lock:
                g["warns"].pop(str(other["id"]), None)
                save()
            text = "has no warnings now"
        elif name == "mute":
            minutes = min(43200, int(words[1])) if len(words) > 1 and words[1].isdecimal() else g["settings"]["mute_minutes"]
            done, text = punish(bot_id, chat, other["id"], "mute", minutes), f"is muted for {minutes} minutes"
        elif name == "unmute":
            done, text = release(bot_id, chat, other["id"]), "can talk again"
        elif name == "unban":
            done, text = call(bot_id, "unbanChatMember", chat_id=chat, user_id=other["id"], only_if_banned=True), "is unbanned"
        else:
            done, text = punish(bot_id, chat, other["id"], name), "was removed" if name == "kick" else "is banned"
        say(bot_id, chat, f"{mention(other)} {text}." if done else "I do not have the right to do that.", 30)
        if done:
            note(g, f"👮 {user.get('first_name', '')}: {name} {other.get('first_name', '')}")
    else:
        return False
    return True


def saved_reply(bot_id, chat, g, message):
    text = plain(message.get("text", ""))
    for line in g["settings"]["replies"].splitlines():
        word, sep, reply = line.partition("=")
        word = plain(word.strip())
        if sep and word and reply.strip() and re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text):
            say(bot_id, chat, fill(reply.strip(), message["from"], g),
                reply_parameters={"message_id": message["message_id"]})
            return


def handle(bot_id, update):
    """True when nothing else should look at this update."""
    query = update.get("callback_query")
    if query:
        if not query.get("data", "").startswith("g:ok:"):
            return False
        chat, user = query["message"]["chat"], query["from"]
        g = group(bot_id, chat)
        mine = query["data"] == f"g:ok:{user['id']}" and str(user["id"]) in g["pending"]
        if mine and release(bot_id, chat["id"], user["id"]):
            with core.lock:
                g["pending"].pop(str(user["id"]), None)
                save()
            call(bot_id, "deleteMessage", chat_id=chat["id"], message_id=query["message"]["message_id"])
            if g["settings"]["welcome_on"]:
                say(bot_id, chat["id"], fill(g["settings"]["welcome"], user, g), 300)
        call(bot_id, "answerCallbackQuery", callback_query_id=query["id"],
             text="Welcome!" if mine else "This button is not for you")
        return True
    member = update.get("chat_member") or update.get("my_chat_member")
    message = update.get("message") or update.get("edited_message")
    chat = (member or message or {}).get("chat", {})
    if chat.get("type") not in ("group", "supergroup"):
        return False
    if member:
        status = member["new_chat_member"]["status"]
        if "my_chat_member" in update:
            if status in ("left", "kicked"):
                with core.lock:
                    if data.get(bot_id, {}).pop(str(chat["id"]), None):
                        save()
            else:
                group(bot_id, chat)
            return False
        admins_cache.pop((bot_id, chat["id"]), None)
        g, user = group(bot_id, chat), member["new_chat_member"]["user"]
        before = member["old_chat_member"]["status"]
        if before in ("left", "kicked") and status in ("member", "restricted"):
            arrived(bot_id, chat["id"], g, user)
        elif status in ("left", "kicked") and before in ("member", "restricted", "administrator"):
            left(bot_id, chat["id"], g, user)
        return False  # Bot Builder's join and leave triggers still need it
    g = group(bot_id, chat)
    service = message.get("new_chat_members") or message.get("left_chat_member")
    if service:
        for user in message.get("new_chat_members", []):
            arrived(bot_id, chat["id"], g, user)
        if message.get("left_chat_member"):
            left(bot_id, chat["id"], g, message["left_chat_member"])
        if g["settings"]["clean_service"]:
            call(bot_id, "deleteMessage", chat_id=chat["id"], message_id=message["message_id"])
        return False
    sender = message.get("sender_chat")
    user = message.get("from")
    if not user or message.get("is_automatic_forward") or (sender and sender["id"] == chat["id"]):
        return False  # channel posts and anonymous admins
    admin = not sender and is_admin(bot_id, chat["id"], user["id"])
    edited = "edited_message" in update
    if not admin:
        who = sender["id"] if sender else user["id"]
        reason = offence(g, (bot_id, chat["id"], who), message, edited)
        if reason:
            call(bot_id, "deleteMessage", chat_id=chat["id"], message_id=message["message_id"])
            if reason != "night" and not sender and not user.get("is_bot"):
                warn(bot_id, chat["id"], g, user, reason)
            return True
    if edited or sender:
        return False
    if command(bot_id, chat["id"], g, message, admin):
        return True
    saved_reply(bot_id, chat["id"], g, message)
    return False


# ---------- the panel ----------

def listing():
    out = []
    for bot_id, chats in data.items():
        if bot_id not in core.bots:
            continue
        for chat, g in chats.items():
            warns = [{"id": u, "name": w["name"], "count": len(live_warns(g, u))} for u, w in g["warns"].items()]
            out.append({"bot": bot_id, "botname": core.bots[bot_id]["name"], "chat": chat, "title": g["title"],
                        "settings": {**defaults(), **g["settings"]}, "warns": [w for w in warns if w["count"]],
                        "log": g["log"]})
    return out


def api():
    if request.method == "GET":
        with core.lock:
            return jsonify(groups=listing(), bots=[{"id": i, "name": b["name"]} for i, b in core.bots.items()])
    d = request.get_json(silent=True) or {}
    bot_id, chat, kind = str(d.get("bot", "")), str(d.get("chat", "")).strip(), d.get("kind")
    if bot_id not in core.bots:
        return jsonify(error="Choose a bot"), 400
    if kind == "connect":
        try:
            found = core.tg(core.bots[bot_id]["token"], "getChat", chat_id=chat)
        except RuntimeError as e:
            return jsonify(error=str(e)), 400
        if found.get("type") not in ("group", "supergroup"):
            return jsonify(error="That is not a group"), 400
        group(bot_id, found)
        return jsonify(ok=True, chat=str(found["id"]))
    with core.lock:
        g = data.get(bot_id, {}).get(chat)
        if not g:
            return jsonify(error="Group not found"), 404
        if kind == "save":
            g["settings"] = clean(d.get("settings") or {})
        elif kind == "remove":
            del data[bot_id][chat]
        elif kind == "reset":
            g["warns"].pop(str(d.get("user")), None)
        else:
            return jsonify(error="Unknown action"), 400
        save()
    return jsonify(ok=True)
