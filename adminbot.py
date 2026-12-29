"""What the Admin-Bot can do in Telegram. Only its owner, in a private chat, is answered."""
import html, os, signal, subprocess, time

from werkzeug.security import check_password_hash

CONFIRM = 60  # seconds to press Yes
core = None
waiting = {}  # the one action waiting for a Yes
unlocked = 0  # until when /sh works
target = None  # the message to redraw instead of sending a new one

COMMANDS = [("menu", "🏠 Control centre"), ("stats", "📊 Server health"), ("bots", "🤖 Your bots"),
            ("channels", "📢 Your channels"), ("scheduled", "🗓 Scheduled posts"), ("post", "✏️ Post: /post 1 your text"),
            ("react", "🎲 Reactions: /react 1 on"), ("tools", "🧰 Proxy, IP, logs and terminal"),
            ("settings", "⚙️ Backup, update and restart"), ("panel", "🚀 Open the panel as an app"),
            ("proxy", "🌐 Proxy status"), ("ip", "📍 Server IP address"), ("logs", "📜 Latest events"),
            ("alerts", "🔔 Warnings: /alerts on"), ("backup", "💾 Send me a backup"), ("update", "⬆️ Update the panel"),
            ("restart", "🔄 Restart the panel"), ("stop", "⏹ Stop the panel"),
            ("unlock", "🔓 Terminal: /unlock your-panel-password"), ("sh", "🖥 Terminal: /sh ls -la"),
            ("lock", "🔒 Lock the terminal"), ("help", "❓ All commands")]
ASK = {"backup": "Send a backup here? It holds your bot tokens and stays in this chat until you delete it.",
       "update": "Update to the latest version and restart?",
       "restart": "Restart the panel?",
       "stop": "Stop the panel? You can start it again only from the server."}


def init(c):
    global core
    core = c


def send(text, buttons=None):
    """Show a screen: in place of the message whose button was pressed, or as a new one."""
    global target
    import extras
    token, owner = extras.admin["token"], extras.admin["owner"]
    extra = {"parse_mode": "HTML"}
    if buttons:
        extra["reply_markup"] = {"inline_keyboard": buttons}
    message_id, target = target, None
    if message_id:
        try:
            return core.tg(token, "editMessageText", chat_id=owner, message_id=message_id, text=text, **extra)
        except RuntimeError as e:
            if "not modified" in str(e):
                return
    core.tg(token, "sendMessage", chat_id=owner, text=text, **extra)


def key(text, data):
    return {"text": text, "callback_data": data}


def screen(title, body, *rows):
    """A titled card with a way back under it."""
    send(f"<b>{title}</b>\n━━━━━━━━━━━━━━\n{body}", [*rows, [key("‹ Back", "menu")]])


def esc(text, limit=3000):
    return html.escape(str(text)[:limit], quote=False)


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
    import extras, updates
    status = " · ".join(f"{k} {v:.0f}%" for k, v in extras.status().items())
    broken = sum(1 for i in core.bots if core.errors.get(i))
    health = f"⚠️ {broken} bot(s) need attention" if broken else "🟢 All systems normal"
    rows = [[key("📊 Server", "stats"), key("🤖 Bots", "bots")],
            [key("📢 Channels", "channels"), key("🗓 Scheduled", "scheduled")],
            [key("🧰 Tools", "tools"), key("⚙️ Settings", "settings")],
            [key("🔃 Refresh", "menu"), key("❓ Help", "help")]]
    if panel_button():
        rows.insert(0, panel_button())
    send(f"<b>⚡ 1TB-VP Control Centre</b>\n━━━━━━━━━━━━━━\n{health}\n\n{esc(status)}\n"
         f"🤖 {len(core.bots)} bots · 📢 {len(channels())} channels · 🗓 {len(extras.schedule)} scheduled\n"
         f"<i>Version {esc(updates.version())}</i>", rows)


def unlock(password):
    global unlocked
    import account
    if account.locked("telegram"):
        return send("⛔️ Too many wrong passwords. Wait 15 minutes.")
    if not check_password_hash(account.config()["password"], password):
        account.failed("telegram")
        return send("❌ Wrong password")
    account.failures.pop("telegram", None)
    unlocked = time.time() + 600
    core.log.info("Admin-Bot: terminal unlocked")
    send("🔓 <b>Terminal open for 10 minutes.</b>\nUse /sh, and /lock when you are done.")


def shell(command):
    if time.time() > unlocked:
        return send("🔒 Send /unlock followed by your panel password first")
    if not command:
        return send("Use it like: <code>/sh df -h</code>")
    process = subprocess.Popen(command, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, cwd=os.path.expanduser("~"), start_new_session=True)
    try:
        out = process.communicate(timeout=30)[0]
        note = f"exit {process.returncode}"
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        out = process.communicate()[0]
        note = "stopped after 30 seconds"
    send(f"<pre>{esc(out.decode(errors='replace')[-3500:] or '(no output)', 3500)}</pre>\n<i>{note}</i>")


def run(word, rest=""):
    import extras, ops, updates
    if word in ("start", "menu"):
        return menu()
    global unlocked
    if word == "sh":
        return shell(rest)
    if word == "unlock":
        return unlock(rest)
    if word == "lock":
        unlocked = 0
        return send("🔒 Terminal locked")
    if word in ASK:
        waiting.clear()
        waiting.update(action=word, until=time.time() + CONFIRM)
        return send("⚠️ <b>Please confirm</b>\n\n" + esc(ASK[word]),
                    [[key("✅ Yes, do it", "yes:" + word), key("✖️ Cancel", "no")]])
    if word == "help":
        return screen("❓ Commands", "\n".join(f"/{c} · {esc(d)}" for c, d in COMMANDS))
    if word == "tools":
        alerts = extras.admin.get("alerts", True)
        return screen("🧰 Tools", "Terminal: send <code>/unlock your-panel-password</code>, then <code>/sh df -h</code>.",
                      [key("🌐 Proxy", "proxy"), key("📍 Server IP", "ip")],
                      [key("📜 Logs", "logs"), key(f"🔔 Warnings: {'on' if alerts else 'off'}", "alerts:flip")])
    if word == "settings":
        return screen("⚙️ Panel settings", "Each of these asks you to confirm first.",
                      [key("💾 Backup", "backup"), key("⬆️ Update", "update")],
                      [key("🔄 Restart", "restart"), key("⏹ Stop", "stop")])
    if word == "panel":
        if not panel_button():
            return send("Set the panel's HTTPS address first: Panel Settings → Telegram Bot.")
        return send("Your panel is one tap away.", [panel_button()])
    if word == "stats":
        uptime = (time.time() - core.psutil.boot_time()) / 3600
        lines = [f"<b>{esc(k)}</b>\n<code>{bar(v)}</code> {v:.0f}%" for k, v in extras.status().items()]
        return screen("📊 Server health", "\n\n".join(lines) + f"\n\n⏱ Up {uptime:.1f} hours · version {esc(updates.version())}",
                      [key("🔃 Refresh", "stats")])
    if word == "bots":
        lines = [f"{'⚠️' if core.errors.get(i) else '🟢'} <b>{esc(b['name'], 60)}</b> · {len(b['channels'])} channels"
                 for i, b in list(core.bots.items())[:20]]
        return screen("🤖 Bots", "\n".join(lines) or "No bots yet. Add one in the panel.")
    if word == "channels":
        found = channels()[:20]
        lines = [f"<b>{n}.</b> {esc(v['title'], 60)}\n     <i>{esc(name, 60)} · reactions {'on' if v.get('react') else 'off'}</i>"
                 for n, (_, _, name, v) in enumerate(found, 1)]
        rows = [[key(f"🎲 {n}. Turn reactions {'off' if v.get('react') else 'on'}", f"react:{i}:{c}")]
                for n, (i, c, _, v) in enumerate(found, 1)]
        hint = "\n\nPost with <code>/post 1 your text</code>" if found else ""
        return screen("📢 Channels", ("\n".join(lines) or "No channels yet.") + hint, *rows)
    if word == "scheduled":
        jobs = sorted(extras.schedule.items(), key=lambda x: x[1]["at"])[:10]
        lines, rows = [], []
        for n, (job_id, job) in enumerate(jobs, 1):
            left = max(0, int(job["at"] - time.time()) // 60)
            what = job.get("name") or job["text"]
            lines.append(f"<b>{n}.</b> in {left // 60}h {left % 60}m{' · repeats' if job.get('every') else ''}\n{esc(what, 150)}")
            rows.append([key(f"✖️ Cancel post {n}", "cancel:" + job_id)])
        return screen("🗓 Scheduled posts", "\n\n".join(lines) or "Nothing is scheduled.", *rows)
    back = [[key("‹ Tools", "tools")]]
    if word == "proxy":
        cfg = core.load(ops.PROXY, {})
        if not (ops.process and ops.process.poll() is None):
            return send("🌐 The proxy is not running. Start it in the panel under Proxy Creator.", back)
        link = f"https://t.me/proxy?server={cfg['host']}&port={cfg['port']}&secret={cfg['secret']}"
        return send("🌐 <b>Proxy is running</b>\n\n" + esc(link), back)
    if word == "ip":
        return send(f"📍 <b>Server IP</b>\n\n<code>{esc(ops.public_ip())}</code>", back)
    if word == "logs":
        return send("📜 <b>Latest events</b>\n\n" + (esc("\n".join(list(core.events)[-15:])[-3000:]) or "No events"), back)
    if word == "alerts":
        if rest in ("on", "off", "flip"):
            extras.admin["alerts"] = not extras.admin.get("alerts", True) if rest == "flip" else rest == "on"
            core.save(extras.ADMIN, extras.admin)
        if rest == "flip":
            return run("tools")
        return send(f"🔔 Warnings are <b>{'on' if extras.admin.get('alerts', True) else 'off'}</b>. Use /alerts on or /alerts off")
    if word in ("post", "react"):
        number, _, value = rest.partition(" ")
        found = channels()
        if not number.isdigit() or not 1 <= int(number) <= len(found) or not value or (word == "react" and value not in ("on", "off")):
            return send("Use a number from /channels, then your text, or on/off")
        bot_id, chat = found[int(number) - 1][:2]
        if word == "post":
            extras.post(bot_id, chat, html.escape(value, quote=False))
        else:
            set_react(bot_id, chat, value == "on")
        return send("✅ Done")
    return menu()


def set_react(bot_id, chat, on):
    with core.lock:
        channel = core.bots.get(bot_id, {}).get("channels", {}).get(chat)
        if channel is None:
            return
        channel["react"] = not channel.get("react") if on is None else on
        core.save(core.BOTS, core.bots)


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
    global target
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
        target = message.get("message_id")
        if action == "react":
            set_react(*value.partition(":")[::2], None)
            run("channels")
        elif action == "alerts":
            run("alerts", value)
        elif action == "yes":
            confirmed(value)
        elif action == "no":
            waiting.clear()
            menu()
        elif action == "cancel":
            with core.lock:
                job = extras.schedule.pop(value, None)
                core.save(extras.SCHEDULE, extras.schedule)
            extras.discard(job)
            run("scheduled")
        else:
            run(action)
    except (RuntimeError, OSError) as e:
        send(f"⚠️ {esc(e)}")
