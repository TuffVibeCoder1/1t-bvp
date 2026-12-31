import getpass, html, json, logging, re, subprocess, os, random, secrets, socket, sys, threading, time, uuid
from collections import deque
from pathlib import Path

import psutil, requests
from flask import Flask, jsonify, redirect, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE = Path(__file__).parent
CONFIG, BOTS = BASE / "config.json", BASE / "bots.json"
MAX_BOTS = 20
EMOJIS = ["👍", "❤", "🔥", "🎉", "👏", "😁", "🤩"]
lock = threading.RLock()
posts, errors = {}, {}
me = psutil.Process()
# every standard reaction Telegram lets a bot use
ALLOWED = EMOJIS + "👎 🥰 🤔 🤯 😱 🤬 😢 🤮 💩 🙏 👌 🕊 🤡 🥱 🥴 😍 🐳 ❤‍🔥 🌚 🌭 💯 🤣 ⚡ 🍌 🏆 💔 🤨 😐 🍓 🍾 💋 🖕 😈 😴 😭 🤓 👻 👨‍💻 👀 🎃 🙈 😇 😨 🤝 ✍ 🤗 🫡 🎅 🎄 ☃ 💅 🤪 🗿 🆒 💘 🙉 🦄 😘 💊 🙊 😎 👾 🤷‍♂ 🤷 🤷‍♀ 😡".split()
events = deque(maxlen=200)
log = logging.getLogger("panel")


class Memory(logging.Handler):
    def emit(self, record):
        events.append(self.format(record))


handler = Memory()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(handler)
log.setLevel(logging.INFO)


def feed(bot_id, chat):
    return posts.setdefault((bot_id, chat), deque(maxlen=30))


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def setup():
    old = load(CONFIG, {})
    user = input("Panel username: ").strip()
    password = getpass.getpass("Panel password (8+ characters): ")
    port = int(input("Port [8080]: ") or 8080)
    if not user or len(password) < 8 or not 1 <= port <= 65535:
        sys.exit("Not saved: check the username, password length and port.")
    save(CONFIG, {**old, "user": user, "password": generate_password_hash(password),
                  "port": port, "secret": old.get("secret") or secrets.token_hex(32)})
    print("Saved. Restart the panel if you changed the port.")


bots = load(BOTS, {})


def tg(token, method, files=None, **params):
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}",
                          **({"data": params, "files": files} if files else {"json": params}),
                          timeout=120 if files else 40).json()
    except (requests.RequestException, ValueError):
        # never pass the exception on: it contains the token
        raise RuntimeError("Cannot reach api.telegram.org from this server")
    if not r.get("ok"):
        raise RuntimeError(r.get("description", "Telegram error"))
    return r["result"]


def usable(token, chat, channel):
    """The saved emojis, limited to what the chat allows."""
    wanted = channel.get("emojis") or EMOJIS
    allowed = tg(token, "getChat", chat_id=chat).get("available_reactions")
    if allowed is None:  # every standard emoji is allowed
        return wanted
    ok = [x["emoji"] for x in allowed if x["type"] == "emoji"]
    if not ok:
        raise RuntimeError("Emoji reactions are turned off in this chat")
    return [x for x in wanted if x in ok] or ok


ignored = set()
handled = deque(maxlen=200)
SETTINGS = ("react", "emojis", "signature", "reply_audio", "reply_media")


def settings_of(channel):
    return {k: channel[k] for k in SETTINGS if k in channel}


def apply_settings(channel, settings):
    for k in SETTINGS:
        channel.pop(k, None)
    channel.update(settings)
    channel.setdefault("react", False)


def claim(*key):
    """True only for the first caller, so bots sharing a channel don't repeat each other."""
    with lock:
        if key in handled:
            return False
        handled.append(key)
        return True


STYLES = {"b": "bold", "i": "italic", "u": "underline", "s": "strikethrough",
          "blockquote": "blockquote", "tg-spoiler": "spoiler", "code": "code"}


def utf16(text):
    return len(text.encode("utf-16-le")) // 2  # how Telegram counts length


def styled(raw, start=0):
    """Turn <b>…</b> style tags into plain text and Telegram entities. Other "<" stay as typed."""
    parts = re.split(f"(</?(?:{'|'.join(STYLES)})>)", raw)
    opened, pairs = [], {}
    for n in range(1, len(parts), 2):
        name = parts[n].strip("</>")
        if not parts[n].startswith("</"):
            opened.append((name, n))
            continue
        for k in range(len(opened) - 1, -1, -1):
            if opened[k][0] == name:
                pairs[opened[k][1]] = n
                del opened[k:]
                break
    text, begun, entities = "", {}, []
    for n, part in enumerate(parts):
        if n in pairs:
            begun[pairs[n]] = (STYLES[part.strip("<>")], start + utf16(text))
        elif n in begun:
            kind, offset = begun[n]
            if start + utf16(text) > offset:
                entities.append({"type": kind, "offset": offset, "length": start + utf16(text) - offset})
        else:
            text += part
    return text, entities


def sign(bot_id, chat, message, signature):
    """Add the channel's own line under the caption of a song or media post."""
    bot = bots[bot_id]
    old = message.get("caption", "")
    before = f"{old}\n\n" if old else ""
    text, entities = styled(signature, utf16(before))
    new = before + text
    if utf16(new) > 1024:
        log.warning("%s: caption of post %s is too long to add your text", bot["name"], message["message_id"])
        return
    extra = {k: message[k] for k in ("reply_markup", "show_caption_above_media") if k in message}
    extra["caption_entities"] = message.get("caption_entities", []) + entities
    try:
        tg(bot["token"], "editMessageCaption", chat_id=chat, message_id=message["message_id"], caption=new, **extra)
    except RuntimeError as e:
        errors[bot_id] = str(e)
        log.error("%s: could not edit post %s: %s", bot["name"], message["message_id"], e)
        return
    for item in feed(bot_id, chat):
        if item["id"] == message["message_id"]:
            item["text"], item["media"] = new, True


def on_post(bot_id, chat, message):
    """Edit, react and reply to a new post, as the channel's settings say."""
    bot = bots[bot_id]
    if bot.get("paused"):
        return
    channel = bot["channels"][chat]
    token, message_id = bot["token"], message["message_id"]
    if channel.get("react"):
        try:
            tg(token, "setMessageReaction", chat_id=chat, message_id=message_id,
               reaction=[{"type": "emoji", "emoji": random.choice(usable(token, chat, channel))}])
        except RuntimeError as e:
            errors[bot_id] = str(e)
            log.error("%s: reaction failed: %s", bot["name"], e)
    document = message.get("document", {}).get("mime_type", "")
    if "audio" in message or "voice" in message or document.startswith("audio/"):
        text = channel.get("reply_audio")
    elif any(k in message for k in ("photo", "video", "animation", "document")):
        text = channel.get("reply_media")
    else:
        return
    group = message.get("media_group_id")  # an album arrives as several messages
    post_key = group or message_id  # one edit and one reply per post or album
    # only channel posts can be edited, not members' messages in a group
    if channel.get("signature") and message.get("chat", {}).get("type") == "channel" and claim("edit", chat, post_key):
        sign(bot_id, chat, message, channel["signature"])
    if not text or not claim("reply", chat, post_key):
        return
    try:
        text, entities = styled(text)
        sent = tg(token, "sendMessage", chat_id=chat, text=text, entities=entities,
                  reply_parameters={"message_id": message_id})
        feed(bot_id, chat).appendleft({"id": sent["message_id"], "text": text, "reactions": 0, "media": False})
    except RuntimeError as e:
        errors[bot_id] = str(e)
        log.error("%s: auto reply failed: %s", bot["name"], e)


def poll(bot_id):
    offset = 0
    while bot_id in bots:
        bot = bots[bot_id]
        try:
            updates = tg(bot["token"], "getUpdates", offset=offset, timeout=25,
                         allowed_updates=["channel_post", "edited_channel_post", "message", "edited_message",
                                          "message_reaction_count", "callback_query", "my_chat_member", "chat_member",
                                         "chat_join_request"])
            errors.pop(bot_id, None)
        except RuntimeError as e:
            errors[bot_id] = str(e)
            log.error("%s: %s", bot["name"], e)
            time.sleep(5)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            if bot.get("paused"):  # read and drop, so nothing floods out on resume
                continue
            try:
                if groups.handle(bot_id, u):
                    continue
            except Exception as e:
                log.error("%s: Groups: %s", bot["name"], e)
            try:
                if kits.handle(bot_id, u):
                    continue
            except Exception as e:
                log.error("%s: Templates: %s", bot["name"], e)
                continue
            try:
                if builder.handle(bot_id, u):
                    continue
            except Exception as e:  # one bad message must not stop the bot
                log.error("%s: Bot Builder: %s", bot["name"], e)
                continue
            count = u.get("message_reaction_count")
            if count:
                for item in feed(bot_id, str(count["chat"]["id"])):
                    if item["id"] == count["message_id"]:
                        item["reactions"] = sum(r["total_count"] for r in count["reactions"])
            edit = u.get("edited_channel_post") or u.get("edited_message")
            if edit:
                for item in feed(bot_id, str(edit["chat"]["id"])):
                    if item["id"] == edit["message_id"]:
                        item["text"] = edit.get("text") or edit.get("caption") or "[media]"
            p = u.get("channel_post") or u.get("message")
            if not p:
                continue
            chat = str(p["chat"]["id"])
            channel = bot["channels"].get(chat)
            if not channel:
                if p["chat"]["type"] != "private" and (bot_id, chat) not in ignored:
                    ignored.add((bot_id, chat))
                    log.info("%s saw a message in %s (%s), which is not connected",
                             bot["name"], p["chat"].get("title"), chat)
                continue
            feed(bot_id, chat).appendleft(
                {"id": p["message_id"], "text": p.get("text") or p.get("caption") or "[media]", "reactions": 0, "media": "text" not in p})
            on_post(bot_id, chat, p)


jobs = {}


def backfill(bot_id, chat, first, last):
    bot, key = bots[bot_id], (bot_id, chat)
    done = skipped = 0
    try:
        choices = usable(bot["token"], chat, bot["channels"][chat])
    except RuntimeError as e:
        jobs.pop(key, None)
        log.error("%s: %s", bot["name"], e)
        return
    for message_id in range(last, first - 1, -1):
        if key not in jobs or bot_id not in bots:
            break
        while True:
            try:
                tg(bot["token"], "setMessageReaction", chat_id=chat, message_id=message_id,
                   reaction=[{"type": "emoji", "emoji": random.choice(choices)}])
                done += 1
            except RuntimeError as e:
                wait = re.search(r"retry after (\d+)", str(e))
                if wait:
                    time.sleep(int(wait.group(1)) + 1)
                    continue
                skipped += 1
                log.warning("Post %s skipped: %s", message_id, e)
            break
        time.sleep(1)
    jobs.pop(key, None)
    log.info("%s: old posts finished, %s reacted, %s skipped", bot["name"], done, skipped)


app = Flask(__name__)
# Lax, so the login also survives opening the panel from a link. Changes need a JSON or X-Panel request.
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True, PERMANENT_SESSION_LIFETIME=30 * 86400)


def logged_in():
    return session.get("v") == account.stamp(load(CONFIG, {}))


class WebPath:
    """Serve the panel only under a secret path such as /k3j9x/, so strangers find nothing."""
    def __init__(self, inner, path):
        self.inner, self.base = inner, "/" + path

    def __call__(self, environ, start_response):
        url = environ.get("PATH_INFO", "")
        if url.startswith("/hook/"):  # webhooks carry their own secret
            return self.inner(environ, start_response)
        if url == self.base:  # the pages use relative links, which need the final slash
            query = environ.get("QUERY_STRING")
            there = self.base[1:] + "/" + ("?" + query if query else "")
            start_response("308 Permanent Redirect", [("Location", there), ("Content-Length", "0")])
            return [b""]
        if not url.startswith(self.base + "/"):
            start_response("404 Not Found", [("Content-Type", "text/plain"), ("Content-Length", "9")])
            return [b"Not found"]
        environ["SCRIPT_NAME"] = environ.get("SCRIPT_NAME", "") + self.base
        environ["PATH_INFO"] = url[len(self.base):]
        return self.inner(environ, start_response)


@app.after_request
def keep_path(response):
    """Redirects stay under the secret path."""
    there = response.headers.get("Location", "")
    if request.script_root and there.startswith("/"):
        response.headers["Location"] = request.script_root + there
    return response


@app.before_request
def guard():
    if request.path in ("/login", "/login/code", "/api/ping") or request.path.startswith("/hook/"):
        return
    if not logged_in():
        return redirect("/login") if request.path == "/" else (jsonify(error="Log in again"), 401)
    if request.method == "POST" and not request.is_json and request.headers.get("X-Panel") != "1":
        return jsonify(error="JSON only"), 400


LOGIN = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>1TB-VP</title>
<style>:root{--bg:#080b12;--card:#111622;--soft:#171d2c;--ink:#eef1f8;--a:#34d399;--a2:#22d3ee;--on:#04130d}:root[data-theme=aurora]{--bg:#0c0a1a;--card:#15122a;--soft:#1d1938;--a:#a78bfa;--a2:#f472b6;--on:#140b2c}:root[data-theme=blue]{--bg:#f4f6fb;--card:#fff;--soft:#f0f3fa;--ink:#111a2e;--a:#2563eb;--a2:#06b6d4;--on:#fff}
:root[data-theme=ocean]{--bg:#04131f;--card:#0a2033;--soft:#102b42;--a:#38bdf8;--a2:#2dd4bf;--on:#031520}:root[data-theme=sunset]{--bg:#170b12;--card:#24121c;--soft:#301a26;--a:#fb923c;--a2:#f43f5e;--on:#220a05}:root[data-theme=crimson]{--bg:#10060a;--card:#1c0b12;--soft:#28111a;--a:#f43f5e;--a2:#be123c;--on:#fff}:root[data-theme=gold]{--bg:#0a0907;--card:#14120d;--soft:#1e1b13;--a:#fbbf24;--a2:#d97706;--on:#1c1302}:root[data-theme=mono]{--bg:#0b0b0c;--card:#151517;--soft:#202023;--a:#f4f4f5;--a2:#a1a1aa;--on:#111113}:root[data-theme=candy]{--bg:#fff4fa;--card:#fff;--soft:#fdeaf4;--ink:#341226;--a:#db2777;--a2:#9333ea;--on:#fff}:root[data-theme=rgb]{--a:#ff4d6d;--a2:#ffb020;--on:#0a0a0f;animation:rgb 9s linear infinite}:root[data-theme=steel]{--bg:#d9d9de;--card:#fff;--soft:#ececef;--ink:#111113;--a:#111113;--a2:#54545c;--on:#fff}@property --a{syntax:'<color>';inherits:true;initial-value:#34d399}@property --a2{syntax:'<color>';inherits:true;initial-value:#22d3ee}@keyframes rgb{0%,100%{--a:#ff4d6d;--a2:#ffb020}33%{--a:#2ee6a6;--a2:#38bdf8}66%{--a:#5b8cff;--a2:#d65cff}}
body{margin:0;min-height:100vh;display:grid;place-items:center;font:15px/1.5 Inter,system-ui,sans-serif;background:radial-gradient(40rem 26rem at 50% 0,color-mix(in srgb,var(--a) 22%,transparent),transparent),var(--bg);color:var(--ink)}
form{background:var(--card);padding:2.2rem;border-radius:1.3rem;border:1px solid color-mix(in srgb,var(--ink) 10%,transparent);width:min(19rem,80vw);display:grid;gap:.85rem;box-shadow:0 30px 60px -35px #000}
h1{margin:0 0 .6rem;text-align:center;letter-spacing:-.03em}input,button{font:inherit;padding:.75rem .95rem;border-radius:.7rem;border:1px solid color-mix(in srgb,var(--ink) 10%,transparent);background:var(--soft);color:inherit}input:focus{outline:2px solid var(--a)}button{background:linear-gradient(135deg,var(--a),var(--a2));color:var(--on);border:0;font-weight:700;cursor:pointer}</style>
<script>try{document.documentElement.dataset.theme=localStorage.theme}catch(e){}</script>
<form method="post"><h1>1TB-VP</h1>{error}<input name="user" placeholder="Username" autocapitalize="none" required><input name="password" type="password" placeholder="Password" required><button>Log in</button></form>"""


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        c, ip = load(CONFIG, {}), request.remote_addr
        if account.locked(ip):
            error = "<p>Too many wrong passwords. Wait 15 minutes.</p>"
        elif request.form.get("user", "").strip().casefold() == c["user"].casefold() and check_password_hash(c["password"], request.form.get("password", "")):
            account.failures.pop(ip, None)
            return account.finish_login(c)
        else:
            account.failed(ip)
            time.sleep(2)
            error = "<p>Wrong username or password.</p>"
    return LOGIN.replace("{error}", error)


@app.get("/")
def home():
    return send_file(BASE / "panel.html")


@app.get("/bots.js")
def bots_js():
    return send_file(BASE / "bots.js")


@app.get("/builder.js")
def builder_js():
    return send_file(BASE / "builder.js")


@app.get("/api/stats")
def stats():
    ram, disk, swap = psutil.virtual_memory(), psutil.disk_usage("/"), psutil.swap_memory()
    net, freq = psutil.net_io_counters(), None
    try:
        freq = psutil.cpu_freq()
    except (OSError, NotImplementedError):
        pass
    try:  # some containers do not allow this
        kinds = [c.type for c in psutil.net_connections("inet")]
        sockets = [kinds.count(socket.SOCK_STREAM), kinds.count(socket.SOCK_DGRAM)]
    except (psutil.Error, OSError):
        sockets = None
    return jsonify(swap=[swap.used, swap.total], net=[net.bytes_sent, net.bytes_recv], sockets=sockets,
                   cores=psutil.cpu_count(), ghz=round(freq.current / 1000, 2) if freq and freq.current else None,
                   threads=me.num_threads(), panel_uptime=time.time() - me.create_time(), now=time.time(),
                   cpu=psutil.cpu_percent(0.3), ram=[ram.used, ram.total], disk=[disk.used, disk.total],
                   panel_ram=me.memory_info().rss, panel_cpu=me.cpu_percent() / psutil.cpu_count(),
                   uptime=time.time() - psutil.boot_time())


@app.get("/api/logs")
def logs():
    try:
        out = subprocess.run(["journalctl", "-n", "80", "--no-pager"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    if not out.strip():
        try:
            with open("/var/log/syslog", errors="replace") as f:
                out = "".join(deque(f, 80))
        except OSError:
            out = "No system log is readable here (common in containers)."
    return jsonify(system=out, panel="\n".join(events) or "No panel events yet.")


@app.get("/api/bots")
def list_bots():
    with lock:
        return jsonify([{"id": i, "name": b["name"], "error": errors.get(i),
                         "channels": b["channels"], "defaults": bool(b.get("defaults")),
                         "paused": bool(b.get("paused")), **builder.summary(i)} for i, b in bots.items()])


@app.post("/api/bots")
def add_bot():
    token = request.json.get("token", "").strip()
    try:
        info = tg(token, "getMe")
    except RuntimeError as e:
        return jsonify(error=str(e)), 400
    with lock:
        if len(bots) >= MAX_BOTS:
            return jsonify(error="Limit of 20 bots reached"), 400
        if any(b["token"] == token for b in bots.values()):
            return jsonify(error="This bot is already added"), 400
        bot_id = uuid.uuid4().hex[:8]
        bots[bot_id] = {"name": "@" + info["username"], "token": token, "channels": {}}
        save(BOTS, bots)
    threading.Thread(target=poll, args=(bot_id,), daemon=True).start()
    return jsonify(ok=True)


@app.post("/api/bots/pause")
def pause_bot():
    d = request.json
    with lock:
        bot = bots.get(d.get("bot"))
        if not bot:
            return jsonify(error="Choose a bot"), 400
        bot["paused"] = bool(d.get("paused"))
        save(BOTS, bots)
    log.info("%s: %s", bot["name"], "paused" if bot["paused"] else "resumed")
    return jsonify(ok=True)


@app.post("/api/bots/copy")
def copy_bot():
    d = request.json
    with lock:
        source = bots.get(d.get("from"))
        targets = [bots[i] for i in d.get("to", []) if i in bots and i != d.get("from")]
        if not source or not targets:
            return jsonify(error="Choose a bot to copy from and at least one other bot"), 400
        channel = source["channels"].get(d.get("chat"))
        settings = settings_of(channel) if channel else dict(source.get("defaults", {}))
        if not settings:
            return jsonify(error="That bot has no channel settings to copy yet"), 400
        for bot in targets + [source]:
            bot["defaults"] = settings  # channels connected later start with these
        for bot in targets:
            for c in bot["channels"].values():
                apply_settings(c, settings)
        save(BOTS, bots)
    log.info("%s: settings copied to %s bots", source["name"], len(targets))
    return jsonify(ok=True)


@app.post("/api/action")
def action():
    d = request.json
    bot = bots.get(d.get("bot"))
    if not bot:
        return jsonify(error="Choose a bot"), 400
    kind, chat, value = d.get("kind"), str(d.get("chat", "")).strip(), str(d.get("value", "")).strip()
    token = bot["token"]
    if kind not in ("posts", "stats"):
        log.info("%s: %s %s", bot["name"], kind, chat)
    try:
        if kind == "remove":
            with lock:
                bots.pop(d["bot"], None)
                save(BOTS, bots)
            builder.forget(d["bot"])
            groups.forget(d["bot"])
            kits.forget(d["bot"])
        elif kind == "connect":
            c = tg(token, "getChat", chat_id=chat)
            with lock:
                new = bot["channels"].setdefault(str(c["id"]), {})
                apply_settings(new, settings_of(new) or bot.get("defaults", {}))
                new["title"] = c.get("title", chat)
                save(BOTS, bots)
        elif chat not in bot["channels"]:
            return jsonify(error="Choose a channel"), 400
        elif kind == "info":
            admins = tg(token, "getChatAdministrators", chat_id=chat)
            return jsonify(result={
                "members": tg(token, "getChatMemberCount", chat_id=chat),
                "admins": [{"id": a["user"]["id"], "name": a["user"].get("first_name"), "status": a["status"],
                            "rights": [k for k, v in a.items() if k.startswith("can_") and v]} for a in admins]})
        elif kind == "posts":
            return jsonify(result=list(posts.get((d["bot"], chat), [])))
        elif kind == "react":
            with lock:
                bot["channels"][chat]["react"] = value == "on"
                save(BOTS, bots)
        elif kind == "title":
            tg(token, "setChatTitle", chat_id=chat, title=value)
            with lock:
                bot["channels"][chat]["title"] = value
                save(BOTS, bots)
        elif kind == "description":
            tg(token, "setChatDescription", chat_id=chat, description=value)
        elif kind == "post":
            extra = {}
            link, label = d.get("url", "").strip(), d.get("label", "").strip()
            if link.startswith("https://") and label:
                extra["reply_markup"] = {"inline_keyboard": [[{"text": label, "url": link}]]}
            sent = tg(token, "sendMessage", chat_id=chat, text=value, parse_mode="HTML", **extra)
            # bots get no update for their own posts, so add it to the feed here
            feed(d["bot"], chat).appendleft({"id": sent["message_id"], "text": sent["text"], "reactions": 0})
            on_post(d["bot"], chat, sent)
        elif kind == "copy":
            to = d.get("to")
            with lock:
                source = settings_of(bot["channels"][chat])
                # never onto the same channel under another bot, or it would answer every post twice
                chosen = [c for i, b in bots.items() for cid, c in b["channels"].items()
                          if cid != chat and to in ("all", f"{i}:{cid}")]
                if not chosen:
                    return jsonify(error="Choose another channel"), 400
                for c in chosen:
                    apply_settings(c, source)
                save(BOTS, bots)
        elif kind == "replies":
            audio = str(d.get("audio", "")).strip()
            media = str(d.get("media", "")).strip()
            if max(len(audio), len(media)) > 4096:
                return jsonify(error="A reply can be up to 4096 characters"), 400
            with lock:
                bot["channels"][chat].update(reply_audio=audio, reply_media=media)
                save(BOTS, bots)
        elif kind == "signature":
            if len(value) > 1024:
                return jsonify(error="The text can be up to 1024 characters"), 400
            with lock:
                bot["channels"][chat]["signature"] = value
                save(BOTS, bots)
        elif kind == "emojis":
            with lock:
                clean = value.replace("\ufe0f", "")  # phones send a heart with this extra mark
                found = set(re.findall("|".join(sorted(ALLOWED, key=len, reverse=True)), clean))
                chosen = [x for x in ALLOWED if x in found]
                if not chosen:
                    return jsonify(error="None of those emojis are on the list"), 400
                bot["channels"][chat].update(emojis=chosen, react=True)
                save(BOTS, bots)
        elif kind == "backfill":
            key = (d["bot"], chat)
            if value == "stop":
                jobs.pop(key, None)
            else:
                found = re.fullmatch(r"(\d+)\s*-\s*(\d+)", value)
                if not found or not 1 <= int(found[1]) <= int(found[2]) < int(found[1]) + 5000:
                    return jsonify(error="Enter a range like 1-200 (up to 5000 posts)"), 400
                if key in jobs:
                    return jsonify(error="Already running. Stop it first."), 400
                jobs[key] = True
                threading.Thread(target=backfill, args=(*key, int(found[1]), int(found[2])), daemon=True).start()
        elif kind == "stats":
            c = tg(token, "getChat", chat_id=chat)
            seen = posts.get((d["bot"], chat), [])
            return jsonify(result={
                "title": c.get("title"), "username": c.get("username"), "id": c["id"],
                "description": c.get("description", ""),
                "members": tg(token, "getChatMemberCount", chat_id=chat),
                "admins": len(tg(token, "getChatAdministrators", chat_id=chat)),
                "posts": len(seen), "reactions": sum(x["reactions"] for x in seen)})
        elif kind in ("ban", "unban"):
            extra = {"only_if_banned": True} if kind == "unban" else {}
            tg(token, kind + "ChatMember", chat_id=chat, user_id=int(value), **extra)
        elif kind in ("promote", "demote"):
            on = kind == "promote"
            tg(token, "promoteChatMember", chat_id=chat, user_id=int(value), can_post_messages=on,
               can_edit_messages=on, can_delete_messages=on)
        else:
            return jsonify(error="Unknown action"), 400
    except RuntimeError as e:
        return jsonify(error=str(e)), 400
    except ValueError:
        return jsonify(error="Enter a numeric user ID"), 400
    return jsonify(ok=True)


import extras
extras.init(sys.modules[__name__])
import ops
ops.init(sys.modules[__name__])
import account, updates
account.init(sys.modules[__name__])
updates.init(sys.modules[__name__])
import terminal
terminal.init(sys.modules[__name__])
import builder
builder.init(sys.modules[__name__])
import groups
groups.init(sys.modules[__name__])
import kits
kits.init(sys.modules[__name__])
import automation
automation.init(sys.modules[__name__])

if __name__ == "__main__":
    if "setup" in sys.argv:
        setup()
    elif "2fa-off" in sys.argv:
        cfg = load(CONFIG, {})
        cfg.pop("twofa", None)
        cfg.pop("smtp", None)
        save(CONFIG, cfg)
        print("2-step verification is off.")
    else:
        if not CONFIG.exists():
            sys.exit("Run first: python app.py setup")
        cfg = load(CONFIG, {})
        app.secret_key = cfg["secret"]
        if cfg.get("path"):
            app.wsgi_app = WebPath(app.wsgi_app, cfg["path"])
        for i in list(bots):
            threading.Thread(target=poll, args=(i,), daemon=True).start()
        extras.start()
        ops.start()
        terminal.start()
        from waitress import serve
        print(f"Panel on port {cfg['port']}" + (f", path /{cfg['path']}/" if cfg.get("path") else ""))
        serve(app, host="0.0.0.0", port=cfg["port"], threads=16)
