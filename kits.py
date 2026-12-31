"""Templates Bot: ready-made bots the owner switches on, no building needed."""
import re, secrets, shutil, subprocess, sys, tempfile, threading, time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import requests
from flask import jsonify, request, send_file

core = None
data = {}
lock = threading.RLock()
pool = ThreadPoolExecutor(2)  # converting is heavy: two at a time
busy, recent = set(), {}

# key: (icon, name, what the panel says, what the bot says on /start)
KITS = {
    "anonchat": ("🎭", "Anonymous chat", "Strangers are paired and chat without seeing who the other is.",
                 "Chat with a stranger. Nobody sees your name.\nBe kind, share nothing private, 18+ only."),
    "anonmsg": ("💌", "Anonymous messages", "Everyone gets a link; messages sent through it arrive without a name.",
                "Get your own link and receive messages without names."),
    "support": ("📮", "Contact / support", "People write to the bot, you answer by replying in your own chat.",
                "Send your message here and you will get an answer."),
    "music": ("🎵", "Music library", "You send songs to the bot; people search and get them.",
              "Type a song or artist name, or send /list."),
    "video2mp3": ("🎧", "Video to MP3", "Takes the sound out of a video.", "Send me a video and I send back the MP3."),
    "videonote": ("⭕", "Video to video message", "Turns a video into a round video message.",
                  "Send me a video. I make it a round video message (first 60 seconds)."),
    "voice": ("🎙️", "Voice ↔ MP3", "Voice messages become MP3, and audio files become voice messages.",
              "Send a voice message to get an MP3, or an audio file to get a voice message."),
    "sticker": ("🖼️", "Photo to sticker", "Turns a photo into a sticker.", "Send me a photo and I make it a sticker."),
    "downloader": ("⬇️", "Instagram / TikTok downloader", "Saves public videos from a link.",
                   "Send a public Instagram or TikTok link. Only download what you may use."),
}
ANON = [["🔎 Find a partner"], ["⏭ Next", "⛔ Stop"], ["🚩 Report"]]
SITES = ("instagram.com", "tiktok.com")
# only real media files: a playlist file could make ffmpeg read other files on the server
FORMATS = "mov,mp4,matroska,webm,mp3,ogg,wav,aac,flac,avi,mpeg,mpegts,amr,gif,image2,png_pipe,jpeg_pipe,webp_pipe"


def init(c):
    global core
    core = c
    data.update(c.load(c.BASE / "kits.json", {}))
    c.app.add_url_rule("/api/kits", view_func=api, methods=["GET", "POST"], endpoint="kits_api")
    c.app.add_url_rule("/kits.js", view_func=lambda: send_file(c.BASE / "kits.js"), endpoint="kits_js")


def save():
    with lock:
        core.save(core.BASE / "kits.json", data)


def forget(bot_id):
    with lock:
        if data.pop(bot_id, None):
            save()


def fresh(kit, old=None):
    old = old or {}
    return {"kit": kit, "on": True, "claim": old.get("claim") or secrets.token_hex(8), "owner": old.get("owner"),
            "welcome": old.get("welcome", "") if old.get("kit") == kit else "",
            "users": old.get("users", []), "banned": old.get("banned", []), "songs": old.get("songs", []),
            "done": 0, "waiting": [], "pairs": {}, "links": old.get("links", {}), "writing": {},
            "refs": {}, "muted": old.get("muted", {})}


# ---------- talking ----------

def call(bot_id, method, files=None, **params):
    """A Telegram request that answers None instead of failing (someone may have blocked the bot)."""
    try:
        return core.tg(core.bots[bot_id]["token"], method, files=files, **params)
    except (RuntimeError, KeyError) as e:
        core.log.info("Template %s: %s", method, e)


def say(bot_id, chat, text, rows=None, inline=None):
    extra = {}
    if rows:
        extra["reply_markup"] = {"keyboard": [[{"text": t} for t in row] for row in rows], "resize_keyboard": True}
    if inline:
        extra["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in inline]}
    return call(bot_id, "sendMessage", chat_id=chat, text=text, **extra)


def copy(bot_id, to, message, **extra):
    """The same message without saying who it came from."""
    return call(bot_id, "copyMessage", chat_id=to, from_chat_id=message["chat"]["id"],
                message_id=message["message_id"], **extra)


def too_fast(bot_id, uid):
    times = recent.setdefault((bot_id, uid), deque(maxlen=20))
    now = time.time()
    times.append(now)
    return len(times) == 20 and now - times[0] < 10


def remember(k, target):
    """A short code standing for a person, for reply buttons."""
    code = secrets.token_hex(6)
    k["refs"][code] = target
    while len(k["refs"]) > 3000:
        del k["refs"][next(iter(k["refs"]))]
    return code


# ---------- anonymous chat ----------

def leave(bot_id, k, uid, tell_me=True):
    partner = k["pairs"].pop(str(uid), None)
    if uid in k["waiting"]:
        k["waiting"].remove(uid)
    if partner:
        k["pairs"].pop(str(partner), None)
        say(bot_id, partner, "The other person left the chat.", ANON)
    if tell_me:
        say(bot_id, uid, "Chat ended." if partner else "You are not in a chat.", ANON)


def anonchat(bot_id, k, uid, message, text):
    partner = k["pairs"].get(str(uid))
    if text in ("⛔ Stop", "/stop"):
        leave(bot_id, k, uid)
    elif text in ("🔎 Find a partner", "⏭ Next", "/next"):
        if partner and text == "🔎 Find a partner":
            return say(bot_id, uid, "You are already chatting. Press Next or Stop.", ANON)
        leave(bot_id, k, uid, tell_me=False)
        other = next((w for w in k["waiting"] if w != uid and w not in k["banned"] and w != partner), None)
        if other:
            k["waiting"].remove(other)
            k["pairs"][str(uid)], k["pairs"][str(other)] = other, uid
            for who in (uid, other):
                say(bot_id, who, "✅ Partner found. Say hi!", ANON)
        else:
            k["waiting"].append(uid)
            say(bot_id, uid, "⏳ Looking for someone…", ANON)
    elif text == "🚩 Report":
        if not partner:
            return say(bot_id, uid, "You can report only during a chat.", ANON)
        if k["owner"]:
            say(bot_id, k["owner"], f"🚩 User {partner} was reported by {uid}.\n/ban {partner}")
        leave(bot_id, k, uid)
    elif not partner:
        say(bot_id, uid, "Press “Find a partner” first.", ANON)
    elif "contact" in message or "location" in message:
        say(bot_id, uid, "Contacts and locations are not passed on, to keep you anonymous.")
    elif not copy(bot_id, partner, message):
        leave(bot_id, k, uid)


# ---------- anonymous messages ----------

def my_link(bot_id, k, uid):
    token = next((t for t, who in k["links"].items() if who == uid), None) or secrets.token_urlsafe(8)
    k["links"][token] = uid
    name = core.bots[bot_id]["name"].lstrip("@")
    say(bot_id, uid, f"Your link:\nhttps://t.me/{name}?start=m{token}\n\nShare it. Messages arrive without names.")


def anonmsg(bot_id, k, uid, message, text):
    if text.startswith("/start m"):
        target = k["links"].get(text[8:])
        if not target or target == uid:
            return my_link(bot_id, k, uid)
        k["writing"][str(uid)] = target
        return say(bot_id, uid, "✍️ Write your message. Your name will not be shown.")
    if text in ("/link", "/start", "🔗 My link"):
        return my_link(bot_id, k, uid)
    target = k["writing"].pop(str(uid), None)
    if not target:
        return say(bot_id, uid, "Send /link to get your link, or open someone’s link to write to them.", [["🔗 My link"]])
    if uid in k["muted"].get(str(target), []):
        return say(bot_id, uid, "✅ Sent.")  # blocked people are not told
    code = remember(k, uid)
    say(bot_id, target, "📩 New anonymous message:")
    buttons = [[{"text": "↩️ Reply", "callback_data": f"k:r:{code}"}, {"text": "⛔ Block", "callback_data": f"k:b:{code}"},
                {"text": "🚩 Report", "callback_data": f"k:x:{code}"}]]
    sent = copy(bot_id, target, message, reply_markup={"inline_keyboard": buttons})
    say(bot_id, uid, "✅ Sent." if sent else "That could not be delivered.")


# ---------- contact / support ----------

def support(bot_id, k, uid, message, text):
    owner = k["owner"]
    if uid == owner:
        replied = str(message.get("reply_to_message", {}).get("message_id"))
        if replied not in k["refs"]:
            return say(bot_id, uid, "Reply to a person’s message to answer them.")
        done = copy(bot_id, k["refs"][replied], message)
        return say(bot_id, uid, "✅ Sent." if done else "They cannot be reached.")
    if not owner:
        return say(bot_id, uid, "This bot is not set up yet. Please try later.")
    who = message["from"]
    head = say(bot_id, owner, f"📮 {who.get('first_name', '')} (ID {uid})")
    body = copy(bot_id, owner, message)
    for sent in (head, body):
        if sent:
            k["refs"][str(sent["message_id"])] = uid
    while len(k["refs"]) > 3000:
        del k["refs"][next(iter(k["refs"]))]
    say(bot_id, uid, "✅ Sent. You will get the answer here." if body else "That could not be sent.")


# ---------- music library ----------

def music(bot_id, k, uid, message, text):
    audio = message.get("audio")
    if audio:
        if uid != k["owner"]:
            return say(bot_id, uid, "Only the owner of this bot can add songs.")
        name = " - ".join(filter(None, (audio.get("performer"), audio.get("title")))) or audio.get("file_name") or "Untitled"
        number = 1 + max((s["n"] for s in k["songs"]), default=0)
        k["songs"] = (k["songs"] + [{"n": number, "file": audio["file_id"], "title": name[:60]}])[-2000:]
        return say(bot_id, uid, f"✅ Added #{number}: {name}\nRemove it with /del {number}")
    if uid == k["owner"] and re.fullmatch(r"/del \d+", text):
        k["songs"] = [s for s in k["songs"] if s["n"] != int(text.split()[1])]
        return say(bot_id, uid, "Removed.")
    if not text:
        return say(bot_id, uid, "Type a song or artist name.")
    words = [] if text == "/list" else text.casefold().split()
    found = [s for s in reversed(k["songs"]) if all(w in s["title"].casefold() for w in words)][:10]
    if not found:
        return say(bot_id, uid, "Nothing found." if k["songs"] else "No songs yet.")
    say(bot_id, uid, "Tap a song:", inline=[[(f"🎵 {s['title']}", f"k:s:{s['n']}")] for s in found])


# ---------- converting and downloading ----------

def ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise RuntimeError("The converter is not installed on the server yet")


def run(command, wait=180):
    try:
        done = subprocess.run(command, capture_output=True, timeout=wait)
    except subprocess.TimeoutExpired:
        raise RuntimeError("That took too long")
    return done.returncode == 0


def fetch(token, file_id, folder):
    info = core.tg(token, "getFile", file_id=file_id)
    path = folder / ("in" + re.sub(r"[^.A-Za-z0-9]", "", Path(info["file_path"]).suffix)[:6])
    try:
        with requests.get(f"https://api.telegram.org/file/bot{token}/{info['file_path']}", stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(path, "wb") as out:
                for chunk in r.iter_content(1 << 16):
                    out.write(chunk)
    except requests.RequestException:  # never pass it on: the address holds the token
        raise RuntimeError("Could not fetch the file from Telegram")
    return path


def convert(source, folder, job):
    """Returns (Telegram method, field, finished file)."""
    name, method, field, options = {
        "mp3": ("sound.mp3", "sendAudio", "audio", ["-vn", "-c:a", "libmp3lame", "-q:a", "4"]),
        "voice": ("voice.ogg", "sendVoice", "voice", ["-vn", "-c:a", "libopus", "-b:a", "48k"]),
        "note": ("note.mp4", "sendVideoNote", "video_note", [
            "-t", "60", "-vf", "crop='min(iw,ih)':'min(iw,ih)',scale=480:480", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k"]),
        "sticker": ("sticker.webp", "sendSticker", "sticker",
                    ["-frames:v", "1", "-vf", "scale=512:512:force_original_aspect_ratio=decrease"]),
    }[job]
    out = folder / name
    command = [ffmpeg(), "-nostdin", "-y", "-v", "error", "-protocol_whitelist", "file",
               "-format_whitelist", FORMATS, "-i", str(source), *options, "-fs", "49M", str(out)]
    if not run(command) or not out.exists() or not out.stat().st_size:
        raise RuntimeError("I could not convert that file. Is it the right kind, with sound if I need it?")
    return method, field, out


def video_link(text):
    """An https link to one of the two sites, or None. Nothing else is ever opened."""
    for word in text.split():
        url = urlparse(word)
        host = (url.hostname or "").lower()
        if url.scheme == "https" and not url.username and any(host == s or host.endswith("." + s) for s in SITES):
            return word


def download(url, folder):
    command = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist", "--no-warnings",
               "--use-extractors", r"Instagram,TikTok,vm\.tiktok", "--max-filesize", "49M",
               "-f", "best[ext=mp4]/best", "-o", str(folder / "video.%(ext)s"), "--", url]
    ok = run(command, 150)
    found = [p for p in folder.glob("video.*") if p.suffix != ".part" and 0 < p.stat().st_size <= 50 << 20]
    if not ok or not found:
        raise RuntimeError("I could not download that. It may be private, too big (50 MB), or the site refused this server.")
    return "sendVideo", "video", found[0]


def work(bot_id, uid, job, source):
    try:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            if job == "download":
                method, field, out = download(source, folder)
            else:
                method, field, out = convert(fetch(core.bots[bot_id]["token"], source, folder), folder, job)
            with open(out, "rb") as f:
                if not call(bot_id, method, files={field: (out.name, f)}, chat_id=uid):
                    raise RuntimeError("Telegram did not accept the result")
        with lock:
            if bot_id in data:
                data[bot_id]["done"] += 1
                save()
    except (RuntimeError, OSError, KeyError) as e:
        say(bot_id, uid, f"⚠️ {e}" if isinstance(e, RuntimeError) else "⚠️ Something went wrong.")
    finally:
        busy.discard((bot_id, uid))


def queue(bot_id, uid, job, source):
    if (bot_id, uid) in busy:
        return say(bot_id, uid, "One at a time, please. Your last one is still working.")
    if len(busy) >= 12:
        return say(bot_id, uid, "I am very busy. Try again in a minute.")
    busy.add((bot_id, uid))
    say(bot_id, uid, "⏳ Working on it…")
    pool.submit(work, bot_id, uid, job, source)


def media(bot_id, k, uid, message, text):
    kit, doc = k["kit"], message.get("document") or {}
    kind = (doc.get("mime_type") or "").split("/")[0]
    if kit == "downloader":
        url = video_link(text)
        return queue(bot_id, uid, "download", url) if url else say(bot_id, uid, KITS[kit][3])
    found = job = None
    if kit in ("video2mp3", "videonote"):
        found = message.get("video") or message.get("video_note") or message.get("animation") or (doc if kind == "video" else None)
        job = "mp3" if kit == "video2mp3" else "note"
    elif kit == "voice":
        if message.get("voice"):
            found, job = message["voice"], "mp3"
        else:
            found, job = message.get("audio") or (doc if kind == "audio" else None), "voice"
    elif kit == "sticker":
        photos = message.get("photo")
        found, job = photos[-1] if photos else (doc if kind == "image" else None), "sticker"
    if not found:
        return say(bot_id, uid, KITS[kit][3])
    if found.get("file_size", 0) > 20 << 20:
        return say(bot_id, uid, "That file is too big. Telegram lets bots take up to 20 MB.")
    queue(bot_id, uid, job, found["file_id"])


# ---------- receiving ----------

def button(bot_id, k, query):
    uid = query["from"]["id"]
    call(bot_id, "answerCallbackQuery", callback_query_id=query["id"])
    _, what, code = (query["data"].split(":", 2) + ["", ""])[:3]
    if uid in k["banned"]:
        return
    if what == "s":
        song = next((s for s in k["songs"] if str(s["n"]) == code), None)
        if song:
            call(bot_id, "sendAudio", chat_id=uid, audio=song["file"])
        return
    person = k["refs"].get(code)
    if not person or k["kit"] != "anonmsg":
        return say(bot_id, uid, "That message is too old.")
    if what == "r":
        k["writing"][str(uid)] = person
        say(bot_id, uid, "✍️ Write your reply. Your name will not be shown.")
    elif what == "b":
        k["muted"].setdefault(str(uid), []).append(person)
        say(bot_id, uid, "⛔ Blocked. You will get nothing more from them.")
    elif what == "x":
        if k["owner"]:
            say(bot_id, k["owner"], f"🚩 A message from user {person} was reported.\n/ban {person}")
        say(bot_id, uid, "Reported to the owner of this bot.")


def private(bot_id, k, message):
    uid, text = message["chat"]["id"], message.get("text", "").strip()
    if uid in k["banned"] or too_fast(bot_id, uid):
        return
    if uid not in k["users"]:
        k["users"] = (k["users"] + [uid])[-20000:]
    if text == f"/start claim_{k['claim']}":
        k["owner"], k["claim"] = uid, secrets.token_hex(8)  # the link works once
        return say(bot_id, uid, "👑 You are the owner of this bot.\n/stats shows numbers, /ban ID and /unban ID manage people.")
    if uid == k["owner"]:
        if text == "/stats":
            return say(bot_id, uid, f"People: {len(k['users'])}\nBanned: {len(k['banned'])}\n"
                                    f"Songs: {len(k['songs'])}\nFiles made: {k['done']}")
        order = re.fullmatch(r"/(ban|unban) (\d+)", text)
        if order:
            who = int(order[2])
            if order[1] == "ban" and who != uid:
                leave(bot_id, k, who, tell_me=False)
                k["banned"] = [*set(k["banned"]), who]
            else:
                k["banned"] = [b for b in k["banned"] if b != who]
            return say(bot_id, uid, "Done.")
    kit = k["kit"]
    if text in ("/start", "/help"):
        rows = ANON if kit == "anonchat" else None
        say(bot_id, uid, k["welcome"] or KITS[kit][3], rows)
        if kit == "anonmsg":
            my_link(bot_id, k, uid)
        return
    handler = {"anonchat": anonchat, "anonmsg": anonmsg, "support": support, "music": music}.get(kit, media)
    handler(bot_id, k, uid, message, text)


def handle(bot_id, update):
    """True when a template took care of the update. Groups and channels are never touched."""
    with lock:
        k = data.get(bot_id)
        if not k or not k["on"]:
            return False
        query = update.get("callback_query")
        if query:
            if not str(query.get("data", "")).startswith("k:"):
                return False
            button(bot_id, k, query)
        else:
            message = update.get("message") or update.get("edited_message")
            if not message or message["chat"]["type"] != "private":
                return False
            if "edited_message" in update:
                return True
            private(bot_id, k, message)
        save()
        return True


# ---------- the panel ----------

def state():
    with lock:
        bots = []
        for bot_id, bot in core.bots.items():
            k = data.get(bot_id)
            bots.append({"id": bot_id, "name": bot["name"], "paused": bool(bot.get("paused")),
                         "kit": k["kit"] if k else None, "on": bool(k and k["on"]), "owner": bool(k and k["owner"]),
                         "claim": f"https://t.me/{bot['name'].lstrip('@')}?start=claim_{k['claim']}" if k else "",
                         "welcome": k["welcome"] if k else "", "people": len(k["users"]) if k else 0,
                         "songs": len(k["songs"]) if k else 0, "done": k["done"] if k else 0})
    return {"bots": bots, "kits": [{"key": key, "icon": v[0], "name": v[1], "about": v[2], "welcome": v[3]}
                                   for key, v in KITS.items()]}


def api():
    if request.method == "GET":
        return jsonify(state())
    d = request.get_json(silent=True) or {}
    bot_id, kind = d.get("bot"), d.get("kind")
    if bot_id not in core.bots:
        return jsonify(error="Choose a bot"), 400
    with lock:
        k = data.get(bot_id)
        if kind == "use" and d.get("kit") in KITS:
            data[bot_id] = fresh(d["kit"], k)
        elif not k:
            return jsonify(error="Choose a template first"), 400
        elif kind == "power":
            k["on"] = bool(d.get("on"))
        elif kind == "welcome":
            k["welcome"] = str(d.get("text", "")).strip()[:2000]
        elif kind == "owner":
            k["owner"], k["claim"] = None, secrets.token_hex(8)
        else:
            return jsonify(error="Unknown action"), 400
        save()
    core.log.info("%s: template %s", core.bots[bot_id]["name"], kind)
    return jsonify(ok=True)
