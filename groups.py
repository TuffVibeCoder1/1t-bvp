"""Groups: welcome, rules, captcha, saved replies, protection and warnings for the groups the bots are in."""
import functools, html, json, math, random, re, threading, time, unicodedata
from collections import deque

from flask import jsonify, request, send_file

core = FILE = None
data = {}  # bot id -> chat id -> group
recent = {}  # (bot, chat, user) -> times and texts of the last messages, for flood and repeats
admins_cache, joined_now = {}, {}

SWITCHES = ("welcome_on", "goodbye_on", "clean_service", "captcha", "links", "forwards", "stickers", "gifs",
            "flood", "repeat", "caps", "night", "tidy", "notify", "join_on", "community", "auto_approve", "no_bots",
            "photos", "videos", "voices", "files", "contacts", "locations", "polls", "as_channel", "smart_words")
NUMBERS = {"captcha_minutes": (5, 0, 1440), "flood_count": (6, 3, 30), "flood_secs": (8, 2, 120),
           "newbie_hours": (0, 0, 720), "warn_limit": (3, 1, 20), "mute_minutes": (60, 1, 43200),
           "warn_days": (30, 0, 365), "ban_minutes": (0, 0, 525600), "max_length": (0, 0, 4096), "announce_hours": (0, 0, 720)}
TEXTS = {"welcome": ("Welcome {name} to {group} 👋", 1000), "goodbye": ("Goodbye {name} 👋", 500),
         "rules": ("", 3000), "words": ("", 5000), "replies": ("", 5000),
         "join_channels": ("", 600), "join_text": ("{name}, join our channel to write here.", 500),
         "buttons": ("", 1500), "announce": ("", 1000), "night_from": ("00:00", 5), "night_to": ("07:00", 5), "punishment": ("mute", 4),
         "warn_text": ("⚠️ {name}: {reason}. Warning {count} of {limit}.", 500),
         "punish_text": ("🚫 {name} is {action} ({reason}).", 500)}
RULES = ("words", "links", "forwards", "media", "flood", "other")  # each has its own “act_…” setting
ACTIONS = ("warn", "delete", "mute", "kick", "ban")
FUN = ("rank", "top", "afk", "dice", "coin", "roll")
MEMBER_COMMANDS = ("rules", "warns", "report", "id", "info", "admins", *FUN)
ADMIN_COMMANDS = ("warn", "unwarn", "mute", "unmute", "kick", "ban", "unban", "trust", "untrust",
                  "pin", "unpin", "del", "purge", "lock", "unlock", "link", "stats")
TALK = ("can_send_messages", "can_send_audios", "can_send_documents", "can_send_photos", "can_send_videos",
        "can_send_video_notes", "can_send_voice_notes", "can_send_polls", "can_send_other_messages",
        "can_add_web_page_previews", "can_invite_users")
MEDIA = ("welcome_media", "goodbye_media")
KINDS = ("photo", "video", "animation")
FILES = re.compile(r"[0-9a-f]{8}\.(jpe?g|png|webp|gif|mp4|mov)")
BLOCKED = {"photos": ("photo",), "videos": ("video",), "voices": ("voice", "video_note"), "files": ("document",),
           "contacts": ("contact",), "locations": ("location",), "polls": ("poll",)}
THANKS = {"+", "++", "thanks", "thank you", "thx", "مرسی", "ممنون", "👍"}
members_cache, notices = {}, {}
dirty = False  # message counts waiting to be saved
LINK = re.compile(r"(https?://|www\.|t\.me/|telegram\.me/)", re.I)


def init(c):
    global core, data, FILE
    core = c
    FILE = c.BASE / "groups.json"
    data = c.load(FILE, {})
    for chats in data.values():
        for g in chats.values():
            upgrade(g)
    c.app.add_url_rule("/api/groups", view_func=api, methods=["GET", "POST"], endpoint="groups_api")
    c.app.add_url_rule("/groups.js", view_func=lambda: send_file(c.BASE / "groups.js"), endpoint="groups_js")
    threading.Thread(target=clock, daemon=True).start()


def save():
    core.save(FILE, data)


def upgrade(g):
    """Give a group saved by an older version everything newer versions expect."""
    old = g["settings"]
    if old and "commands" not in old and old.get("community"):  # the fun commands used to come with Community
        old["commands"] = {**defaults()["commands"], **dict.fromkeys(FUN, "all")}
    g["settings"] = {**defaults(), **g["settings"]}
    for key in ("warns", "joined", "pending", "afk", "counts", "rep", "day"):
        g.setdefault(key, {})
    g.setdefault("trusted", [])
    g.setdefault("log", [])
    return g


def forget(bot_id):
    with core.lock:
        if data.pop(bot_id, None) is not None:
            save()


def defaults():
    return {**{k: False for k in SWITCHES}, **{k: v[0] for k, v in NUMBERS.items()},
            **{k: v[0] for k, v in TEXTS.items()}, "tidy": True, "smart_words": True,
            **{"act_" + rule: "warn" for rule in RULES},
            "commands": {**dict.fromkeys(MEMBER_COMMANDS, "all"), **dict.fromkeys(FUN, "off"),
                         **dict.fromkeys(ADMIN_COMMANDS, "admins")},
            **{k: None for k in MEDIA}}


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
    for rule in RULES:
        how = settings.get("act_" + rule)
        out["act_" + rule] = how if how in ACTIONS else "warn"
    chosen = settings.get("commands") if isinstance(settings.get("commands"), dict) else {}
    out["commands"] = defaults()["commands"]
    for name, who in out["commands"].items():
        allowed = ("admins", "off") if name in ADMIN_COMMANDS else ("all", "admins", "off")
        if chosen.get(name) in allowed:
            out["commands"][name] = chosen[name]
    for key in ("night_from", "night_to"):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", out[key]):
            out[key] = TEXTS[key][0]
    for key in MEDIA:
        m = settings.get(key)
        out[key] = None
        if isinstance(m, dict) and m.get("kind") in KINDS and FILES.fullmatch(str(m.get("file"))) \
                and (core.BASE / "uploads" / m["file"]).exists():
            out[key] = {"file": m["file"], "kind": m["kind"], "name": str(m.get("name", ""))[:100]}
    return out


def group(bot_id, chat):
    """The saved group, made with everything off the first time the bot sees it."""
    with core.lock:
        found = data.setdefault(bot_id, {}).get(str(chat["id"]))
        if not found:
            found = data[bot_id][str(chat["id"])] = upgrade({"title": "", "settings": {}})
            found["title"], found["type"] = chat.get("title", "Group"), chat.get("type")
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


def member_count(bot_id, chat):
    until, count = members_cache.get((bot_id, chat), (0, "?"))
    if time.time() > until:
        count = call(bot_id, "getChatMemberCount", chat_id=chat) or "?"
        members_cache[(bot_id, chat)] = (time.time() + 30, count)
    return count


def fill(text, user, g, bot_id, chat):
    """The owner's text, safe for Telegram, with the {placeholders} filled in and simple styles kept."""
    safe = html.escape(text, quote=False)
    safe = re.sub(r"&lt;(b|i|u|s|code|tg-spoiler)&gt;(.*?)&lt;/\1&gt;", r"<\1>\2</\1>", safe, flags=re.S)
    now, since = time.localtime(), g["joined"].get(str(user["id"]))
    full = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x)
    values = {
        "name": lambda: mention(user),
        "full_name": lambda: html.escape(full or "someone", quote=False),
        "username": lambda: "@" + user["username"] if user.get("username") else mention(user),
        "id": lambda: str(user["id"]),
        "group": lambda: html.escape(g["title"], quote=False),
        "members_amount": lambda: str(member_count(bot_id, chat)),
        "joined_time": lambda: time.strftime("%H:%M", time.localtime(since)) if since else "—",
        "joined_date": lambda: time.strftime("%Y-%m-%d", time.localtime(since)) if since else "—",
        "time": lambda: time.strftime("%H:%M", now),
        "date": lambda: time.strftime("%Y-%m-%d", now),
        "warns": lambda: str(len(live_warns(g, user["id"]))),
    }
    values["members"] = values["members_amount"]
    return re.sub(r"\{(\w+)\}", lambda m: values[m[1].lower()]() if m[1].lower() in values else m[0], safe)


def link_buttons(text):
    """Lines like “Our site = https://…” become buttons."""
    rows = []
    for line in text.splitlines()[:8]:
        title, _, url = line.partition("=")
        if title.strip() and url.strip().startswith("https://"):
            rows.append([{"text": title.strip()[:60], "url": url.strip()}])
    return rows


def greet(bot_id, chat, g, user, which, seconds=0):
    """Send the welcome or goodbye: text, with a picture, GIF or video if one was chosen."""
    s = g["settings"]
    text, media = fill(s[which], user, g, bot_id, chat), s[which + "_media"]
    rows = link_buttons(s["buttons"]) if which == "welcome" else []
    markup = {"inline_keyboard": rows} if rows else None
    extra = {"reply_markup": markup} if markup else {}
    if not media:
        return text and say(bot_id, chat, text, seconds, **extra)
    kind, method = media["kind"], "send" + media["kind"].title()
    known = media.get("ids", {}).get(bot_id)  # Telegram's own id, so a file is uploaded once
    params = {"chat_id": chat, "caption": text[:1024], "parse_mode": "HTML", **extra}
    try:
        if known:
            sent = core.tg(core.bots[bot_id]["token"], method, **{kind: known}, **params)
        else:
            form = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in params.items()}
            with open(core.BASE / "uploads" / media["file"], "rb") as stream:
                sent = core.tg(core.bots[bot_id]["token"], method, files={kind: (media["file"], stream)}, **form)
    except (RuntimeError, OSError) as e:
        core.log.error("Groups: %s failed: %s", method, e)
        return text and say(bot_id, chat, text, seconds, **extra)
    got = sent.get(kind) or sent.get("document")
    if got and not known:
        media.setdefault("ids", {})[bot_id] = (got[-1] if isinstance(got, list) else got)["file_id"]
        save()
    later(seconds, bot_id, chat, sent)
    return sent


def later(seconds, bot_id, chat, sent):
    if sent and seconds:
        timer = threading.Timer(seconds, call, (bot_id, "deleteMessage"), {"chat_id": chat, "message_id": sent["message_id"]})
        timer.daemon = True
        timer.start()


# ---------- “join our channel first” ----------

def channels_of(text):
    """(chat to check, link to show) for each line: @name, a t.me link, or “-100… https://t.me/+invite”."""
    out = []
    for line in text.splitlines():
        words = line.replace("|", " ").split()
        if not words:
            continue
        first = words[0]
        public = re.fullmatch(r"(?:@|(?:https?://)?t\.me/)(\w{4,32})", first)
        if public:
            out.append(("@" + public[1], "https://t.me/" + public[1]))
        elif re.fullmatch(r"-100\d{5,}", first) and len(words) > 1 and words[1].startswith("https://"):
            out.append((first, words[1]))
    return out[:3]


def missing_channels(bot_id, g, user_id):
    missing = []
    for chat, url in channels_of(g["settings"]["join_channels"]):
        key = (bot_id, chat, user_id)
        if time.time() < members_cache.get(key, 0):
            continue
        found = call(bot_id, "getChatMember", chat_id=chat, user_id=user_id)
        # if the bot cannot look (it is not the channel's admin), nobody is locked out
        if found and (found["status"] in ("left", "kicked") or (found["status"] == "restricted" and not found.get("is_member"))):
            missing.append((chat, url))
        elif found:
            members_cache[key] = time.time() + 120
    return missing


def ask_to_join(bot_id, chat, g, user, missing):
    if time.time() - notices.get((bot_id, chat, user["id"]), 0) < 30:
        return  # one reminder is enough
    notices[(bot_id, chat, user["id"])] = time.time()
    rows = [[{"text": f"📢 Join {c if c.startswith('@') else 'our channel'}", "url": url}] for c, url in missing]
    rows.append([{"text": "✅ I joined", "callback_data": f"g:join:{user['id']}"}])
    say(bot_id, chat, fill(g["settings"]["join_text"], user, g, bot_id, chat), 60, reply_markup={"inline_keyboard": rows})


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


# characters people type instead of a letter
ALIKE = {"a": "@4а", "b": "8", "c": "(с", "e": "3е€", "g": "9", "i": "1!|і", "l": "1|", "o": "0о", "p": "р",
         "s": "$5ѕ", "t": "7+", "u": "vμ", "x": "х", "y": "у"}
HIDDEN = "*#•×@$%&^~?._-"  # f*ck, f##k, f-ck


@functools.lru_cache(maxsize=2000)
def disguised(word, part):
    """A pattern for one banned word that also catches the usual ways of hiding it."""
    words = []
    for one in word.split():
        positions = []
        for n, letter in enumerate(one):
            found = "[" + re.escape(letter + ALIKE.get(letter, "")) + "]{1,3}"  # fuuuck, $h1t
            if 0 < n < len(one) - 1 and len(one) >= 3:  # the first and last letter must be there
                hidden = HIDDEN + ("x" if len(one) >= 4 else "")  # fxck
                found = f"(?:{found}|[{re.escape(hidden)}]{{1,3}})"
                if len(one) >= 4 and letter in "aeiou":
                    found += "?"  # fck
            positions.append(found)
        tight = r"(?:[^\w\s]|_){0,3}".join(positions)
        spaced = r"\s+".join(p.rstrip("?") for p in positions)  # f u c k
        words.append(f"(?:{tight}|{spaced})")
    pattern = r"[\W_]+".join(words)
    return re.compile(pattern if part else rf"(?<![^\W_]){pattern}(?![^\W_])")


def banned_word(words, text, smart=False):
    text = plain(text)
    for word in re.split(r"[\n,،]+", words):
        word = plain(word.strip())
        part = word.endswith("*")  # “spam*” also matches inside longer words
        word = word.rstrip("*").strip()
        if not word:
            continue
        if re.search(re.escape(word) if part else rf"(?<!\w){re.escape(word)}(?!\w)", text):
            return word
        if smart and len(word) >= 3 and any(c.isalpha() for c in word):
            short = re.sub(r"(.)\1{2,}", r"\1\1\1", text)  # fuuuuuuck → fuuuck; keeps this fast
            # digits alone (“455”) are a number, not a disguised word
            if any(any(c.isalpha() for c in m[0]) for m in disguised(word, part).finditer(short)):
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
    if s["words"] and banned_word(s["words"], text, s["smart_words"]):
        return "a banned word"
    linked = any(e["type"] in ("url", "text_link") for e in entities) or bool(LINK.search(text))
    since = g["joined"].get(str(key[2]))
    for switch, kinds in BLOCKED.items():
        if s[switch] and any(message.get(k) for k in kinds) and not (switch == "files" and message.get("animation")):
            return f"{switch} are not allowed"
    if s["as_channel"] and message.get("sender_chat"):
        return "writing as a channel is not allowed"
    if s["max_length"] and len(text) > s["max_length"]:
        return "the message is too long"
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


def rule_of(reason):
    """Which “act_…” setting covers this reason."""
    if reason == "a banned word":
        return "words"
    if "link" in reason:
        return "links"
    if reason.startswith("forwards"):
        return "forwards"
    if reason.startswith(("GIFs", *BLOCKED, "stickers")):
        return "media"
    if reason in ("flooding", "repeating the same message"):
        return "flood"
    return "other"


def span(minutes):
    for size, word in ((1440, "day"), (60, "hour"), (1, "minute")):
        if minutes % size == 0:
            return f"{minutes // size} {word}{'s' if minutes // size != 1 else ''}"


def announce_action(bot_id, chat, g, user, template, reason, **more):
    """The owner's warning or punishment message; an empty one says nothing."""
    if not template:
        return
    text = fill(template, user, g, bot_id, chat)
    for key, value in {"reason": reason, **more}.items():
        text = text.replace("{%s}" % key, html.escape(str(value), quote=False))
    say(bot_id, chat, text, 30 if g["settings"]["tidy"] else 0)


def warn(bot_id, chat, g, user, reason):
    s = g["settings"]
    with core.lock:
        times = [*live_warns(g, user["id"]), int(time.time())]
        g["warns"][str(user["id"])] = {"name": user.get("first_name", "someone")[:60], "times": times}
        save()
    count, limit = len(times), s["warn_limit"]
    if count < limit:
        announce_action(bot_id, chat, g, user, s["warn_text"], reason, count=count, limit=limit)
        note(g, f"⚠️ {user.get('first_name', '')}: {reason} ({count}/{limit})")
    elif strike(bot_id, chat, g, user, s["punishment"], reason):
        with core.lock:
            g["warns"].pop(str(user["id"]), None)
            save()


def strike(bot_id, chat, g, user, how, reason):
    """Mute, remove or ban, and say so."""
    s = g["settings"]
    minutes = s["mute_minutes"] if how == "mute" else s["ban_minutes"] if how == "ban" else 0
    done = punish(bot_id, chat, user["id"], how, minutes)
    what = {"mute": f"muted for {span(minutes)}" if minutes else "muted", "kick": "removed",
            "ban": f"banned for {span(minutes)}" if minutes else "banned"}[how]
    result = what if done else "breaking the rules, but I lack the right to act"
    announce_action(bot_id, chat, g, user, s["punish_text"], reason, action=result,
                    count=len(live_warns(g, user["id"])), limit=s["warn_limit"])
    note(g, f"🚫 {user.get('first_name', '')}: {result} ({reason})")
    if s["notify"]:
        extras_tell(f"🛡 {g['title']}: {user.get('first_name', '')} (ID {user['id']}) is {result}. Reason: {reason}")
    return done


def extras_tell(text):
    import extras
    extras.tell(text)


def punish(bot_id, chat, user_id, how, minutes=0):
    if how == "mute":
        return call(bot_id, "restrictChatMember", chat_id=chat, user_id=user_id,
                    permissions={"can_send_messages": False}, until_date=int(time.time()) + max(1, minutes) * 60)
    extra = {"until_date": int(time.time()) + minutes * 60} if how == "ban" and minutes else {}
    done = call(bot_id, "banChatMember", chat_id=chat, user_id=user_id, **extra)
    if done and how == "kick":
        call(bot_id, "unbanChatMember", chat_id=chat, user_id=user_id, only_if_banned=True)
    return done


def release(bot_id, chat, user_id):
    return call(bot_id, "restrictChatMember", chat_id=chat, user_id=user_id, permissions=dict.fromkeys(TALK, True))


# ---------- joining and leaving ----------

def today(g, what):
    date = time.strftime("%Y-%m-%d")
    if g["day"].get("date") != date:
        g["day"] = {"date": date}
    g["day"][what] = g["day"].get(what, 0) + 1


def arrived(bot_id, chat, g, user, by=None):
    if user.get("is_bot"):
        if g["settings"]["no_bots"] and by and by != user["id"] and str(user["id"]) != bot_id.split(":")[0] \
                and not is_admin(bot_id, chat, by) and punish(bot_id, chat, user["id"], "ban"):
            note(g, f"🤖 Removed the bot {user.get('first_name', '')}, added by a member")
        return
    if time.time() - joined_now.get((bot_id, chat, user["id"]), 0) < 30:
        return  # Telegram can report one join twice
    joined_now[(bot_id, chat, user["id"])] = time.time()
    s = g["settings"]
    members_cache.pop((bot_id, chat), None)
    with core.lock:
        today(g, "joins")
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
    elif s["welcome_on"]:
        greet(bot_id, chat, g, user, "welcome", 300 if s["tidy"] else 0)


def punish_new(bot_id, chat, user_id):
    return call(bot_id, "restrictChatMember", chat_id=chat, user_id=user_id, permissions={"can_send_messages": False})


def left(bot_id, chat, g, user):
    with core.lock:
        g["pending"].pop(str(user["id"]), None)
        save()
    s = g["settings"]
    key = (bot_id, chat, -user["id"])
    members_cache.pop((bot_id, chat), None)
    if s["goodbye_on"] and not user.get("is_bot") and time.time() - joined_now.get(key, 0) > 30:
        joined_now[key] = time.time()
        greet(bot_id, chat, g, user, "goodbye", 120 if s["tidy"] else 0)


def announce():
    for bot_id, chats in list(data.items()):
        bot = core.bots.get(bot_id)
        if not bot or bot.get("paused"):
            continue
        for chat, g in list(chats.items()):
            s = g["settings"]
            if not (s["announce_hours"] and s["announce"]) or time.time() - g.get("announced", 0) < s["announce_hours"] * 3600:
                continue
            g["announced"] = int(time.time())
            if g.get("announcement"):  # keep only the newest one in the chat
                call(bot_id, "deleteMessage", chat_id=int(chat), message_id=g["announcement"])
            owner = {"id": int(bot_id.split(":")[0]) if bot_id.split(":")[0].isdigit() else 0, "first_name": g["title"]}
            rows = link_buttons(s["buttons"])
            sent = say(bot_id, int(chat), fill(s["announce"], owner, g, bot_id, int(chat)),
                       **({"reply_markup": {"inline_keyboard": rows}} if rows else {}))
            g["announcement"] = sent and sent["message_id"]
            with core.lock:
                save()


def clock():
    """Remove people who never pressed the captcha button, post announcements and save message counts."""
    global dirty
    while True:
        time.sleep(20)
        try:
            announce()
        except Exception as e:
            core.log.error("Groups: announcement: %s", e)
        if dirty:
            with core.lock:
                dirty = False
                save()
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

def board(title, table):
    best = sorted(table.values(), key=lambda x: -x["n"])[:10]
    lines = [f"{n}. {html.escape(x['name'], quote=False)} · {x['n']}" for n, x in enumerate(best, 1)]
    return f"<b>{title}</b>\n" + ("\n".join(lines) or "Nobody yet")


def community(bot_id, chat, g, name, words, message):
    """The fun commands."""
    if name not in FUN:
        return False
    user = message["from"]
    if name == "rank":
        n = g["counts"].get(str(user["id"]), {}).get("n", 0)
        level = int(math.sqrt(n / 10))
        say(bot_id, chat, f"🏅 {mention(user)}: level {level}, {n} messages. Next level at {(level + 1) ** 2 * 10}.", 60)
    elif name == "top":
        say(bot_id, chat, board("💬 Most active", g["counts"]) + "\n\n" + board("🙏 Most thanked", g["rep"]), 120)
    elif name == "afk":
        g["afk"][str(user["id"])] = {"reason": " ".join(words[1:])[:100], "at": int(time.time())}
        save()
        say(bot_id, chat, f"💤 {mention(user)} is away.", 30)
    elif name == "dice":
        call(bot_id, "sendDice", chat_id=chat)
    elif name == "coin":
        say(bot_id, chat, "🪙 " + random.choice(("Heads", "Tails")))
    else:
        top = int(words[1]) if len(words) > 1 and words[1].isdecimal() and 1 < int(words[1]) <= 1_000_000 else 100
        say(bot_id, chat, f"🎲 {mention(user)} rolled <b>{random.randint(1, top)}</b> (1–{top})")
    return True


def tool(bot_id, chat, g, name, message, other):
    """Admin helpers. “other” is who wrote the message that was replied to."""
    replied = message.get("reply_to_message", {}).get("message_id")
    failed = "I do not have the right to do that."
    done = None
    if name == "stats":
        day = g["day"] if g["day"].get("date") == time.strftime("%Y-%m-%d") else {}
        return say(bot_id, chat, f"📊 <b>Today</b>\nMembers: {member_count(bot_id, chat)}\nMessages: {day.get('messages', 0)}\n"
                                 f"Joined: {day.get('joins', 0)}\nPeople with warnings: {len(g['warns'])}", 60)
    if name == "link":
        made = call(bot_id, "createChatInviteLink", chat_id=chat)
        return say(bot_id, chat, f"🔗 {made['invite_link']}" if made else failed, 120)
    if name in ("lock", "unlock"):
        if name == "lock":
            current = (call(bot_id, "getChat", chat_id=chat) or {}).get("permissions")
            if current and current.get("can_send_messages"):
                g["before_lock"] = current
            done = call(bot_id, "setChatPermissions", chat_id=chat, permissions=dict.fromkeys(TALK, False))
        else:
            done = call(bot_id, "setChatPermissions", chat_id=chat, permissions=g.get("before_lock") or dict.fromkeys(TALK, True))
        text = "🔒 The group is closed." if name == "lock" else "🔓 The group is open."
    elif name in ("trust", "untrust"):
        if not other:
            return say(bot_id, chat, "Reply to a member’s message with this command.", 20)
        g["trusted"] = [x for x in g["trusted"] if x != other["id"]] + ([other["id"]] if name == "trust" else [])
        done, text = True, f"{mention(other)} " + ("is trusted and skips protection." if name == "trust" else "is no longer trusted.")
    elif not replied:
        return say(bot_id, chat, "Reply to a message with this command.", 20)
    elif name == "pin":
        done, text = call(bot_id, "pinChatMessage", chat_id=chat, message_id=replied), ""
    elif name == "unpin":
        done, text = call(bot_id, "unpinChatMessage", chat_id=chat, message_id=replied), ""
    else:  # del removes one message, purge everything from it down to the command
        ids = [replied, message["message_id"]] if name == "del" else list(range(replied, message["message_id"] + 1))[-100:]
        done, text = call(bot_id, "deleteMessages", chat_id=chat, message_ids=ids), ""
    save()
    if not done:
        say(bot_id, chat, failed, 20)
    elif text:
        say(bot_id, chat, text, 30)
    if done and name != "del":
        note(g, f"👮 {message['from'].get('first_name', '')}: {name}")


def social(bot_id, chat, g, message):
    """Message counts, thank-you points and away notices."""
    global dirty
    user, uid = message["from"], str(message["from"]["id"])
    name = user.get("first_name", "someone")[:40]
    with core.lock:
        today(g, "messages")
        if uid in g["counts"] or len(g["counts"]) < 2000:
            g["counts"][uid] = {"name": name, "n": g["counts"].get(uid, {}).get("n", 0) + 1}
        dirty = True
    s = g["settings"]
    afk = s["commands"]["afk"] != "off"
    text = message.get("text", "")
    if afk and g["afk"].get(uid) and not text.startswith("/afk"):
        del g["afk"][uid]
        say(bot_id, chat, f"👋 Welcome back, {mention(user)}.", 20)
    other = message.get("reply_to_message", {}).get("from")
    if not other or other.get("is_bot") or other["id"] == user["id"]:
        return
    away = afk and g["afk"].get(str(other["id"]))
    if away:
        why = f": {html.escape(away['reason'], quote=False)}" if away["reason"] else "."
        say(bot_id, chat, f"💤 {mention(other)} is away{why}", 30)
    key = (bot_id, chat, user["id"], other["id"])
    if s["community"] and plain(text).strip(" !.") in {plain(t) for t in THANKS} and time.time() - notices.get(key, 0) > 60:
        notices[key] = time.time()
        points = g["rep"].get(str(other["id"]), {}).get("n", 0) + 1
        g["rep"][str(other["id"])] = {"name": other.get("first_name", "someone")[:40], "n": points}
        say(bot_id, chat, f"🙏 {mention(other)} now has {points} thanks.", 30)


def duration(words):
    """Minutes from “/mute 30”, “/ban 2h” or “/ban 7d”; 0 when none was given."""
    found = len(words) > 1 and re.fullmatch(r"(\d{1,6})([mhd]?)", words[1].lower())
    return min(525600, int(found[1]) * {"h": 60, "d": 1440}.get(found[2], 1)) if found else 0


def command(bot_id, chat, g, message, admin):
    """True when the message was one of the group commands."""
    words = message.get("text", "").split()
    if not words or not words[0].startswith("/"):
        return False
    name, _, target = words[0][1:].lower().partition("@")
    if target and target != core.bots[bot_id]["name"].lstrip("@").lower():
        return False
    user, other = message["from"], message.get("reply_to_message", {}).get("from")
    who_may = g["settings"]["commands"].get(name)
    if who_may == "off":
        return False  # Bot Builder may have its own command with this name
    if who_may == "admins" and not admin:
        return True
    if name == "rules" and g["settings"]["rules"]:
        rows = link_buttons(g["settings"]["buttons"])
        say(bot_id, chat, "📜 <b>Rules</b>\n" + fill(g["settings"]["rules"], user, g, bot_id, chat),
            **({"reply_markup": {"inline_keyboard": rows}} if rows else {}))
    elif community(bot_id, chat, g, name, words, message):
        pass
    elif name in ("id", "info"):
        who = other or user
        since = g["joined"].get(str(who["id"]))
        more = "" if name == "id" else (
            f"\nUsername: {'@' + who['username'] if who.get('username') else '—'}"
            f"\nJoined: {time.strftime('%Y-%m-%d %H:%M', time.localtime(since)) if since else 'before the bot'}"
            f"\nMessages: {g['counts'].get(str(who['id']), {}).get('n', 0)} · Thanks: {g['rep'].get(str(who['id']), {}).get('n', 0)}"
            f"\nWarnings: {len(live_warns(g, who['id']))}")
        say(bot_id, chat, f"👤 {mention(who)}\nID: <code>{int(who['id'])}</code>{more}\nGroup ID: <code>{chat}</code>", 60)
    elif name == "admins":
        found = call(bot_id, "getChatAdministrators", chat_id=chat) or []
        names = [html.escape(a["user"].get("first_name", ""), quote=False) for a in found if not a["user"].get("is_bot")]
        say(bot_id, chat, "👮 <b>Admins</b>\n" + "\n".join(f"• {n}" for n in names), 60)
    elif name in ("pin", "unpin", "del", "purge", "lock", "unlock", "link", "stats", "trust", "untrust"):
        if admin:
            tool(bot_id, chat, g, name, message, other)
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
            minutes = duration(words) or g["settings"]["mute_minutes"]
            done, text = punish(bot_id, chat, other["id"], "mute", minutes), f"is muted for {span(minutes)}"
        elif name == "unmute":
            done, text = release(bot_id, chat, other["id"]), "can talk again"
        elif name == "unban":
            done, text = call(bot_id, "unbanChatMember", chat_id=chat, user_id=other["id"], only_if_banned=True), "is unbanned"
        elif name == "kick":
            done, text = punish(bot_id, chat, other["id"], "kick"), "was removed"
        else:
            minutes = duration(words) or g["settings"]["ban_minutes"]
            done = punish(bot_id, chat, other["id"], "ban", minutes)
            text = f"is banned for {span(minutes)}" if minutes else "is banned"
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
            say(bot_id, chat, fill(reply.strip(), message["from"], g, bot_id, chat),
                reply_parameters={"message_id": message["message_id"]})
            return


def removed(bot_id, chat):
    """The owner removed this group from the panel; the bot leaves it alone."""
    return data.get(bot_id, {}).get(str(chat), {}).get("removed", False)


def handle(bot_id, update):
    """True when nothing else should look at this update."""
    asking = update.get("chat_join_request")
    if asking:
        if asking["chat"].get("type") not in ("group", "supergroup"):
            return False  # a channel's join request: channels are not groups
        if group(bot_id, asking["chat"])["settings"]["auto_approve"]:
            call(bot_id, "approveChatJoinRequest", chat_id=asking["chat"]["id"], user_id=asking["from"]["id"])
        return True
    query = update.get("callback_query")
    if query:
        if query.get("data", "").startswith("g:join:"):
            chat, user = query["message"]["chat"], query["from"]
            g = group(bot_id, chat)
            mine = query["data"] == f"g:join:{user['id']}"
            ok = mine and not missing_channels(bot_id, g, user["id"])
            if ok:
                call(bot_id, "deleteMessage", chat_id=chat["id"], message_id=query["message"]["message_id"])
            call(bot_id, "answerCallbackQuery", callback_query_id=query["id"],
                 text="Thanks, you can write now" if ok else "Join first, then tap again" if mine else "This button is not for you")
            return True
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
                greet(bot_id, chat["id"], g, user, "welcome", 300 if g["settings"]["tidy"] else 0)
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
                if member["old_chat_member"]["status"] in ("left", "kicked") and removed(bot_id, chat["id"]):
                    data[bot_id].pop(str(chat["id"]))  # added again: start fresh
                group(bot_id, chat)
            return False
        admins_cache.pop((bot_id, chat["id"]), None)
        if removed(bot_id, chat["id"]):
            return False
        g, user = group(bot_id, chat), member["new_chat_member"]["user"]
        before = member["old_chat_member"]["status"]
        if before in ("left", "kicked") and status in ("member", "restricted"):
            arrived(bot_id, chat["id"], g, user, member.get("from", {}).get("id"))
        elif status in ("left", "kicked") and before in ("member", "restricted", "administrator"):
            left(bot_id, chat["id"], g, user)
        return False  # Bot Builder's join and leave triggers still need it
    if removed(bot_id, chat["id"]):
        return False
    g = group(bot_id, chat)
    service = message.get("new_chat_members") or message.get("left_chat_member")
    if service:
        for user in message.get("new_chat_members", []):
            arrived(bot_id, chat["id"], g, user, message.get("from", {}).get("id"))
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
    if not admin and not (not sender and user["id"] in g["trusted"]):
        if g["settings"]["join_on"] and not sender and not user.get("is_bot"):
            missing = missing_channels(bot_id, g, user["id"])
            if missing:
                call(bot_id, "deleteMessage", chat_id=chat["id"], message_id=message["message_id"])
                ask_to_join(bot_id, chat["id"], g, user, missing)
                return True
        who = sender["id"] if sender else user["id"]
        reason = offence(g, (bot_id, chat["id"], who), message, edited)
        if reason:
            call(bot_id, "deleteMessage", chat_id=chat["id"], message_id=message["message_id"])
            if reason != "night" and not sender and not user.get("is_bot"):
                how = g["settings"]["act_" + rule_of(reason)]
                if how == "warn":
                    warn(bot_id, chat["id"], g, user, reason)
                elif how != "delete":
                    strike(bot_id, chat["id"], g, user, how, reason)
            return True
    if edited or sender:
        return False
    social(bot_id, chat["id"], g, message)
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
            if g.get("removed"):
                continue
            warns = [{"id": u, "name": w["name"], "count": len(live_warns(g, u))} for u, w in g["warns"].items()]
            out.append({"bot": bot_id, "botname": core.bots[bot_id]["name"], "chat": chat, "title": g["title"],
                        "settings": {**defaults(), **g["settings"]}, "warns": [w for w in warns if w["count"]],
                        "log": g["log"]})
    return out


def api():
    if request.method == "GET":
        drop_channels()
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
        if removed(bot_id, found["id"]):
            data[bot_id].pop(str(found["id"]))
        group(bot_id, found)
        return jsonify(ok=True, chat=str(found["id"]))
    with core.lock:
        g = data.get(bot_id, {}).get(chat)
        if not g:
            return jsonify(error="Group not found"), 404
        warning = ""
        if kind == "save":
            before = g["settings"]
            g["settings"] = clean(d.get("settings") or {})
            for key in MEDIA:
                new, old = g["settings"][key], before.get(key)
                if new and old and new["file"] == old["file"] and old.get("ids"):
                    new["ids"] = old["ids"]
            tidy_uploads([before[k]["file"] for k in MEDIA if before.get(k)])
        elif kind == "remove":
            data[bot_id][chat] = upgrade({"title": g["title"], "settings": {}, "removed": True})
            tidy_uploads([g["settings"][k]["file"] for k in MEDIA if g["settings"].get(k)])
        elif kind == "reset":
            g["warns"].pop(str(d.get("user")), None)
        else:
            return jsonify(error="Unknown action"), 400
        save()
    if kind == "save" and g["settings"]["join_on"]:
        warning = check_channels(bot_id, g)
    return jsonify(ok=True, warning=warning)


def drop_channels():
    """Older versions could save a channel as a group; ask Telegram once about each and drop those."""
    with core.lock:
        unknown = [(b, c, g) for b, chats in data.items() if b in core.bots for c, g in chats.items() if not g.get("type")]
    for bot_id, chat, g in unknown:
        found = call(bot_id, "getChat", chat_id=int(chat))
        if found:
            with core.lock:
                g["type"] = found.get("type")
                if g["type"] == "channel":
                    data.get(bot_id, {}).pop(chat, None)
                save()


def check_channels(bot_id, g):
    """Tell the owner now if the channel check cannot work."""
    found = channels_of(g["settings"]["join_channels"])
    if not found:
        return "Saved, but no channel was understood. Write it as @channelname."
    me = call(bot_id, "getMe")
    for chat, _ in found:
        member = me and call(bot_id, "getChatMember", chat_id=chat, user_id=me["id"])
        if not member or member["status"] not in ("administrator", "creator"):
            return f"Saved, but the bot must be an admin of {chat} to check who joined."
    return ""


def tidy_uploads(names):
    used = {g["settings"][k]["file"] for chats in data.values() for g in chats.values() for k in MEDIA if g["settings"].get(k)}
    for name in set(names) - used:
        (core.BASE / "uploads" / name).unlink(missing_ok=True)
