"""Schedule, post manager, media, audio, polls and Admin-Bot."""
import threading, time, uuid
from pathlib import Path
import psutil
from flask import jsonify, request, send_file

core = admin_thread = None
REPEATS = (3600, 86400, 604800)  # hourly, daily, weekly


def repeat(value):
    every = int(value or 0)
    if every and every not in REPEATS:
        raise RuntimeError("Choose how often to repeat")
    return {"every": every} if every else {}


# extension -> (Telegram type, content type)
AUDIO = {".mp3": ("audio", "audio/mpeg"), ".m4a": ("audio", "audio/mp4"), ".ogg": ("voice", "audio/ogg")}


def init(c):
    global core, SCHEDULE, ADMIN, UPLOADS, schedule, admin
    core = c
    SCHEDULE, ADMIN = c.BASE / "schedule.json", c.BASE / "admin.json"
    UPLOADS = c.BASE / "uploads"
    schedule, admin = c.load(SCHEDULE, {}), c.load(ADMIN, {})
    c.app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
    c.app.add_url_rule("/extras.js", view_func=lambda: send_file(c.BASE / "extras.js"), endpoint="js")
    c.app.add_url_rule("/api/extra", view_func=extra, methods=["GET", "POST"])
    c.app.add_url_rule("/api/media", view_func=media, methods=["POST"])


def target(bot_id, chat):
    bot = core.bots.get(bot_id)
    if not bot or chat not in bot["channels"]:
        raise RuntimeError("Choose a bot and channel")
    return bot["token"]


def remember(bot_id, chat, sent, text, media=False):
    core.feed(bot_id, chat).appendleft({"id": sent["message_id"], "text": text, "reactions": 0, "media": media})


def post(bot_id, chat, text):
    sent = core.tg(target(bot_id, chat), "sendMessage", chat_id=chat, text=text, parse_mode="HTML")
    remember(bot_id, chat, sent, sent["text"])
    core.on_post(bot_id, chat, sent)


def extra():
    if request.method == "GET":
        return jsonify(schedule=[{"id": k, **v} for k, v in schedule.items()], admin=bool(admin))
    d = request.json
    kind, bot_id, chat = d.get("kind"), d.get("bot"), d.get("chat")
    text = str(d.get("text", "")).strip()
    try:
        if kind == "cancel":
            with core.lock:
                job = schedule.pop(d.get("id"), None)
                core.save(SCHEDULE, schedule)
            discard(job)
        elif kind in ("admin-save", "admin-remove") and core.load(core.CONFIG, {}).get("twofa") == "telegram":
            raise RuntimeError("Your login codes use this bot. Turn off 2-step verification first.")
        elif kind == "admin-save":
            token, owner = d.get("token", "").strip(), int(d.get("owner"))
            if any(b["token"] == token for b in core.bots.values()):
                raise RuntimeError("Use a separate bot as the Admin-Bot")
            core.tg(token, "sendMessage", chat_id=owner, text="Admin-Bot connected. Send /help")
            admin.update(token=token, owner=owner)
            core.save(ADMIN, admin)
            start_admin()
        elif kind == "admin-remove":
            admin.clear()
            core.save(ADMIN, admin)
        else:
            token = target(bot_id, chat)
            if kind == "schedule":
                if not text or float(d["at"]) <= time.time():
                    raise RuntimeError("Write a message and pick a future time")
                with core.lock:
                    schedule[uuid.uuid4().hex[:8]] = {"bot": bot_id, "chat": chat, "text": text, "at": float(d["at"]),
                                                  **repeat(d.get("every"))}
                    core.save(SCHEDULE, schedule)
            elif kind == "poll":
                options = [{"text": x.strip()} for x in d.get("options", "").split("\n") if x.strip()]
                sent = core.tg(token, "sendPoll", chat_id=chat, question=text, options=options)
                remember(bot_id, chat, sent, "[poll] " + text, True)
                core.on_post(bot_id, chat, sent)
            elif kind in ("edit", "delete", "pin"):
                message_id = int(d["id"])
                items = core.feed(bot_id, chat)
                item = next((x for x in items if x["id"] == message_id), None)
                if kind == "pin":
                    core.tg(token, "pinChatMessage", chat_id=chat, message_id=message_id)
                elif kind == "delete":
                    core.tg(token, "deleteMessage", chat_id=chat, message_id=message_id)
                    if item:
                        items.remove(item)
                else:
                    caption = item and item.get("media")
                    core.tg(token, "editMessageCaption" if caption else "editMessageText", chat_id=chat,
                            message_id=message_id, **{"caption" if caption else "text": text})
                    if item:
                        item["text"] = text
    except (RuntimeError, ValueError, TypeError, KeyError) as e:
        return jsonify(error=str(e) or "Check what you entered"), 400
    core.log.info("Panel action: %s", kind)
    return jsonify(ok=True)


def classify(f):
    """The Telegram type and content type for an uploaded file."""
    if f and Path(f.filename or "").suffix.lower() in AUDIO:
        return AUDIO[Path(f.filename).suffix.lower()]
    if f and f.mimetype.startswith("image/"):
        return "photo", f.mimetype
    if f and f.mimetype.startswith("video/"):
        return "video", f.mimetype
    raise RuntimeError("Choose a photo, video or audio file (MP3, M4A or OGG)")


def send_file_to(bot_id, chat, kind, name, stream, mimetype, caption):
    sent = core.tg(target(bot_id, chat), "send" + kind.title(), files={kind: (name, stream, mimetype)},
                   chat_id=chat, caption=caption, parse_mode="HTML")
    remember(bot_id, chat, sent, f"[{kind}] {sent.get('caption', '')}", True)
    core.on_post(bot_id, chat, sent)


def media():
    f, form = request.files.get("file"), request.form
    bot_id, chat, caption = form.get("bot"), form.get("chat"), form.get("caption", "")
    try:
        target(bot_id, chat)
        kind, mimetype = classify(f)
        if "at" not in form:
            send_file_to(bot_id, chat, kind, f.filename, f.stream, mimetype, caption)
        else:
            at = float(form["at"])
            if not at > time.time():
                raise RuntimeError("Pick a future time")
            every = repeat(form.get("every"))
            job_id = uuid.uuid4().hex[:8]
            stored = job_id + Path(f.filename).suffix.lower()
            UPLOADS.mkdir(mode=0o700, exist_ok=True)
            f.save(UPLOADS / stored)
            with core.lock:
                schedule[job_id] = {"bot": bot_id, "chat": chat, "text": caption, "at": at, "file": stored,
                                    "name": f.filename, "kind": kind, "mime": mimetype, **every}
                core.save(SCHEDULE, schedule)
    except (RuntimeError, ValueError, OSError) as e:
        return jsonify(error=str(e)), 400
    core.log.info("Panel action: %s %s", "schedule" if "at" in form else "send", kind)
    return jsonify(ok=True)


def discard(job):
    if job and job.get("file"):
        (UPLOADS / job["file"]).unlink(missing_ok=True)


def run_job(job):
    if not job.get("file"):
        return post(job["bot"], job["chat"], job["text"])
    with open(UPLOADS / job["file"], "rb") as stream:
        send_file_to(job["bot"], job["chat"], job["kind"], job["name"], stream, job["mime"], job["text"])


def status():
    ram, disk = psutil.virtual_memory().percent, psutil.disk_usage("/").percent
    return {"CPU": psutil.cpu_percent(0.5), "RAM": ram, "Storage": disk}


def tell(text):
    if admin:
        try:
            core.tg(admin["token"], "sendMessage", chat_id=admin["owner"], text=text[:4000])
        except RuntimeError as e:
            core.log.error("Admin-Bot: %s", e)


def command(text):
    word, _, rest = text.partition(" ")
    channels = [(i, c, b["name"], v["title"]) for i, b in core.bots.items() for c, v in b["channels"].items()]
    if word == "/stats":
        return "\n".join(f"{k}: {v:.0f}%" for k, v in status().items())
    if word == "/channels":
        return "\n".join(f"{n}. {t} ({name})" for n, (_, _, name, t) in enumerate(channels, 1)) or "No channels"
    if word == "/logs":
        return "\n".join(list(core.events)[-15:]) or "No events"
    if word in ("/post", "/react"):
        number, _, value = rest.partition(" ")
        if not number.isdigit() or not 1 <= int(number) <= len(channels) or not value:
            return "Use a number from /channels, then your text or on/off"
        bot_id, chat = channels[int(number) - 1][:2]
        if word == "/post":
            post(bot_id, chat, value.replace("&", "&amp;").replace("<", "&lt;"))
        else:
            with core.lock:
                core.bots[bot_id]["channels"][chat]["react"] = value == "on"
                core.save(core.BOTS, core.bots)
        return "Done"
    return "/stats\n/channels\n/logs\n/post 1 your text\n/react 1 on"


def admin_loop():
    offset = 0
    while True:
        token = admin.get("token")
        if not token:
            time.sleep(5)
            continue
        try:
            for u in core.tg(token, "getUpdates", offset=offset, timeout=25, allowed_updates=["message"]):
                offset = u["update_id"] + 1
                m = u.get("message", {})
                # only the owner, in a private chat, may control the panel
                if m.get("chat", {}).get("id") == admin.get("owner"):
                    try:
                        tell(command(m.get("text", "")))
                    except RuntimeError as e:
                        tell(str(e))
        except RuntimeError as e:
            core.log.error("Admin-Bot: %s", e)
            time.sleep(10)


def timer_loop():
    active = set()
    while True:
        for key, job in list(schedule.items()):
            if job["at"] <= time.time():
                every = job.get("every")
                with core.lock:
                    if key not in schedule:
                        continue
                    if every:
                        while job["at"] <= time.time():  # times missed while off are sent once
                            job["at"] += every
                    else:
                        schedule.pop(key)
                    core.save(SCHEDULE, schedule)
                try:
                    run_job(job)
                except (RuntimeError, OSError) as e:
                    core.log.error("Scheduled post failed: %s", e)
                    tell(f"Scheduled post failed: {e}")
                if not every:
                    discard(job)
        problems = {f"{k} is above 90%" for k, v in status().items() if v > 90}
        problems |= {f"{core.bots[i]['name']}: {e}" for i, e in list(core.errors.items()) if i in core.bots}
        for p in problems - active:
            tell("⚠️ " + p)
        active = problems
        time.sleep(15)


def start_admin():
    global admin_thread
    if not admin_thread:
        admin_thread = threading.Thread(target=admin_loop, daemon=True)
        admin_thread.start()


def start():
    threading.Thread(target=timer_loop, daemon=True).start()
    start_admin()
    tell("Panel started")
