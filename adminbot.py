"""What the Admin-Bot can do in Telegram. Only its owner, in a private chat, is answered."""
import html, os, signal, subprocess, time

from werkzeug.security import check_password_hash

CONFIRM = 60  # seconds to press Yes
core = None
waiting = {}  # the one action waiting for a Yes
unlocked = 0  # until when /sh works

COMMANDS = [("menu", "Main menu"), ("panel", "Open the panel as an app"), ("stats", "CPU, RAM and storage"),
            ("bots", "Your bots"), ("channels", "Your channels"), ("scheduled", "Scheduled posts"),
            ("post", "Post: /post 1 your text"), ("react", "Reactions: /react 1 on"), ("proxy", "Proxy status"),
            ("ip", "Server IP address"), ("logs", "Latest panel events"), ("alerts", "Warnings: /alerts on"),
            ("backup", "Send me a backup"), ("update", "Update the panel"), ("restart", "Restart the panel"),
            ("stop", "Stop the panel"), ("unlock", "Terminal: /unlock your-panel-password"),
            ("sh", "Terminal: /sh ls -la"), ("lock", "Lock the terminal")]
ASK = {"backup": "Send a backup here? It holds your bot tokens and stays in this chat until you delete it.",
       "update": "Update to the latest version and restart?",
       "restart": "Restart the panel?",
       "stop": "Stop the panel? You can start it again only from the server."}


def init(c):
    global core
    core = c


def send(text, buttons=None):
    import extras
    extra = {"reply_markup": {"inline_keyboard": buttons}} if buttons else {}
    core.tg(extras.admin["token"], "sendMessage", chat_id=extras.admin["owner"], text=text[:4000], **extra)


def panel_button():
    import extras
    url = extras.admin.get("url")
    return [{"text": "🚀 Open Panel", "web_app": {"url": url}}] if url else None


def connect():
    """Show the command list, and the panel button next to the message box."""
    import extras
    admin = extras.admin
    if not admin.get("token"):
        return
    owner = admin["owner"]
    core.tg(admin["token"], "setMyCommands", scope={"type": "chat", "chat_id": owner},
            commands=[{"command": c, "description": d} for c, d in COMMANDS])
    button = {"type": "web_app", "text": "Panel", "web_app": {"url": admin["url"]}} if admin.get("url") else {"type": "commands"}
    core.tg(admin["token"], "setChatMenuButton", chat_id=owner, menu_button=button)


def disconnect():
    import extras
    admin = extras.admin
    try:
        core.tg(admin["token"], "deleteMyCommands", scope={"type": "chat", "chat_id": admin["owner"]})
        core.tg(admin["token"], "setChatMenuButton", chat_id=admin["owner"], menu_button={"type": "default"})
    except (RuntimeError, KeyError):
        pass  # the bot may be gone already; removing it must still work


def channels():
    return [(i, c, b["name"], v) for i, b in core.bots.items() for c, v in b["channels"].items()]


def bar(value):
    filled = min(10, max(0, round(value / 10)))
    return "█" * filled + "░" * (10 - filled)


def menu():
    rows = [[("📊 Stats", "stats"), ("🤖 Bots", "bots")], [("📢 Channels", "channels"), ("🗓 Scheduled", "scheduled")],
            [("🌐 Proxy", "proxy"), ("📜 Logs", "logs")], [("💾 Backup", "backup"), ("⬆️ Update", "update")],
            [("🔄 Restart", "restart"), ("⏹ Stop", "stop")]]
    buttons = [[{"text": t, "callback_data": d} for t, d in row] for row in rows]
    if panel_button():
        buttons.insert(0, panel_button())
    send("⚡ 1TB-VP control centre", buttons)


def unlock(password):
    global unlocked
    import account
    if account.locked("telegram"):
        return send("Too many wrong passwords. Wait 15 minutes.")
    if not check_password_hash(account.config()["password"], password):
        account.failed("telegram")
        return send("Wrong password")
    account.failures.pop("telegram", None)
    unlocked = time.time() + 600
    core.log.info("Admin-Bot: terminal unlocked")
    send("🔓 Terminal open for 10 minutes. Use /sh, and /lock when you are done.")


def shell(command):
    if time.time() > unlocked:
        return send("🔒 Send /unlock followed by your panel password first")
    if not command:
        return send("Use it like: /sh df -h")
    process = subprocess.Popen(command, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, cwd=os.path.expanduser("~"), start_new_session=True)
    try:
        out = process.communicate(timeout=30)[0]
        note = f"exit {process.returncode}"
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        out = process.communicate()[0]
        note = "stopped after 30 seconds"
    send((out.decode(errors="replace")[-3500:] or "(no output)") + "\n\n" + note)


def run(word, rest=""):
    import extras, ops, updates
    if word in ("start", "menu", "help"):
        return menu()
    global unlocked
    if word == "sh":
        return shell(rest)
    if word == "unlock":
        return unlock(rest)
    if word == "lock":
        unlocked = 0
        return send("🔒 Locked")
    if word in ASK:
        waiting.clear()
        waiting.update(action=word, until=time.time() + CONFIRM)
        return send("⚠️ " + ASK[word], [[{"text": "✅ Yes", "callback_data": "yes:" + word},
                                         {"text": "✖️ No", "callback_data": "no"}]])
    if word == "panel":
        if not panel_button():
            return send("Set the panel's HTTPS address first: Panel Settings, Telegram Bot.")
        return send("Your panel", [panel_button()])
    if word == "stats":
        uptime = (time.time() - core.psutil.boot_time()) / 3600
        lines = [f"{k}\n{bar(v)} {v:.0f}%" for k, v in extras.status().items()]
        return send("📊 Server\n\n" + "\n\n".join(lines) + f"\n\nUp {uptime:.1f} hours · version {updates.version()}")
    if word == "bots":
        lines = [f"{'⚠️' if core.errors.get(i) else '🟢'} {b['name']} · {len(b['channels'])} channels" for i, b in core.bots.items()]
        return send("\n".join(lines) or "No bots yet")
    if word == "channels":
        lines = [f"{n}. {v['title']} ({name}) · reactions {'on' if v.get('react') else 'off'}"
                 for n, (_, _, name, v) in enumerate(channels(), 1)]
        return send("\n".join(lines) or "No channels")
    if word == "scheduled":
        jobs = sorted(extras.schedule.items(), key=lambda x: x[1]["at"])[:10]
        if not jobs:
            return send("Nothing is scheduled")
        for key, job in jobs:
            left = max(0, int(job["at"] - time.time()) // 60)
            what = job.get("name") or job["text"]
            send(f"In {left // 60}h {left % 60}m{' · repeats' if job.get('every') else ''}\n{what[:200]}",
                 [[{"text": "Cancel this post", "callback_data": "cancel:" + key}]])
        return
    if word == "proxy":
        cfg = core.load(ops.PROXY, {})
        if not (ops.process and ops.process.poll() is None):
            return send("The proxy is not running")
        return send(f"Proxy is running\nhttps://t.me/proxy?server={cfg['host']}&port={cfg['port']}&secret={cfg['secret']}")
    if word == "ip":
        return send(ops.public_ip())
    if word == "logs":
        return send("\n".join(list(core.events)[-15:]) or "No events")
    if word == "alerts":
        if rest in ("on", "off"):
            extras.admin["alerts"] = rest == "on"
            core.save(extras.ADMIN, extras.admin)
        return send(f"Warnings are {'on' if extras.admin.get('alerts', True) else 'off'}. Use /alerts on or /alerts off")
    if word in ("post", "react"):
        number, _, value = rest.partition(" ")
        found = channels()
        if not number.isdigit() or not 1 <= int(number) <= len(found) or not value or (word == "react" and value not in ("on", "off")):
            return send("Use a number from /channels, then your text, or on/off")
        bot_id, chat = found[int(number) - 1][:2]
        if word == "post":
            extras.post(bot_id, chat, html.escape(value, quote=False))
        else:
            with core.lock:
                core.bots[bot_id]["channels"][chat]["react"] = value == "on"
                core.save(core.BOTS, core.bots)
        return send("✅ Done")
    return menu()


def confirmed(action):
    import extras, ops, updates
    if waiting.get("action") != action or waiting.get("until", 0) < time.time():
        return send("That question expired. Send the command again.")
    waiting.clear()
    core.log.info("Admin-Bot: %s", action)
    if action == "backup":
        core.tg(extras.admin["token"], "sendDocument", files={"document": (ops.backup_name(), ops.make_backup())},
                chat_id=extras.admin["owner"], caption="Keep this private: it holds your bot tokens.")
    elif action == "update":
        send("Updating…")
        if not updates.switch("latest"):
            return send("You already have the latest version")
        send("Updated. Restarting…")
        ops.later(True)
    else:
        send("Restarting…" if action == "restart" else "Stopping. Bye 👋")
        ops.later(action == "restart")


def handle(update):
    import extras
    owner = extras.admin.get("owner")
    press = update.get("callback_query")
    message = press["message"] if press else update.get("message", {})
    sender = (press or message).get("from", {}).get("id")
    if sender != owner or message.get("chat", {}).get("id") != owner:
        return
    try:
        if not press:
            word, _, rest = message.get("text", "").partition(" ")
            if word.lower().startswith("/unlock"):  # do not leave the password in the chat
                core.tg(extras.admin["token"], "deleteMessage", chat_id=owner, message_id=message["message_id"])
            return run(word.lstrip("/").split("@")[0].lower(), rest.strip())
        core.tg(extras.admin["token"], "answerCallbackQuery", callback_query_id=press["id"])
        action, _, value = press.get("data", "").partition(":")
        if action == "yes":
            confirmed(value)
        elif action == "no":
            waiting.clear()
            send("Cancelled")
        elif action == "cancel":
            with core.lock:
                job = extras.schedule.pop(value, None)
                core.save(extras.SCHEDULE, extras.schedule)
            extras.discard(job)
            send("Cancelled that post" if job else "That post is already gone")
        else:
            run(action)
    except (RuntimeError, OSError) as e:
        send(f"⚠️ {e}")
