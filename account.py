"""Login protection, 2-step verification, account changes, port and domain."""
import hashlib, hmac, re, secrets, smtplib, socket, ssl, time
from email.message import EmailMessage

import requests
from flask import jsonify, redirect, request, session
from werkzeug.security import check_password_hash, generate_password_hash

HTTPS_PORTS = (443, 2053, 2083, 2087, 2096, 8443)  # the HTTPS ports Cloudflare forwards
LIFE, TRIES, FAILS, LOCKED = 300, 5, 5, 900
core = None
failures, pending = {}, {}  # kept in memory only
INSTANCE = secrets.token_hex(8)


def init(c):
    global core
    core = c
    add = c.app.add_url_rule
    add("/login/code", view_func=code_page, methods=["GET", "POST"])
    add("/api/auth", view_func=auth, methods=["GET", "POST"])
    add("/api/network", view_func=network, methods=["GET", "POST"])
    add("/api/ping", view_func=lambda: jsonify(panel=INSTANCE), endpoint="ping")


def config():
    return core.load(core.CONFIG, {})


def stamp(c):
    """A session stays valid until the password changes or "log out everywhere" is used."""
    return c.get("password", "")[-24:] + str(c.get("epoch", ""))


def locked(ip):
    count, until = failures.get(ip, (0, 0))
    return count >= FAILS and until > time.time()


def failed(ip):
    count, until = failures.get(ip, (0, 0))
    count = 1 if until < time.time() else count + 1
    failures[ip] = (count, time.time() + LOCKED)
    core.log.warning("Failed login from %s (%s)", ip, count)


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def send_code(method, smtp):
    code = f"{secrets.randbelow(10 ** 6):06d}"
    text = f"Your 1TB-VP panel code is {code}. It works for 5 minutes. If you did not ask for it, change your password."
    if method == "telegram":
        admin = core.load(core.BASE / "admin.json", {})
        if not admin.get("token"):
            raise RuntimeError("Connect the Admin-Bot first")
        core.tg(admin["token"], "sendMessage", chat_id=admin["owner"], text=text)
        return code
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "Panel login code", smtp["user"], smtp["to"]
    message.set_content(text)
    try:
        context = ssl.create_default_context()
        if smtp["port"] == 465:
            server = smtplib.SMTP_SSL(smtp["host"], 465, timeout=20, context=context)
        else:
            server = smtplib.SMTP(smtp["host"], smtp["port"], timeout=20)
        with server:
            if smtp["port"] != 465:
                server.starttls(context=context)
            server.login(smtp["user"], smtp["password"])
            server.send_message(message)
    except (OSError, smtplib.SMTPException, UnicodeError):
        raise RuntimeError("Could not send the email. Check the server, port, address and app password.")
    return code


def check(entry, code):
    """True if the code is right, not too old and not guessed too often."""
    if not entry or entry["until"] < time.time() or entry["tries"] >= TRIES:
        return False
    entry["tries"] += 1
    return hmac.compare_digest(entry["code"], digest(code.strip()))


def new_entry(code, **extra):
    return {"code": digest(code), "until": time.time() + LIFE, "tries": 0, **extra}


def finish_login(c):
    """Called after a correct password."""
    if not c.get("twofa"):
        session.clear()
        session.permanent = True  # stay logged in after the browser or Telegram is closed
        session["v"] = stamp(c)
        return redirect("/")
    now = time.time()
    for key in [k for k, v in pending.items() if v["until"] < now]:
        del pending[key]
    try:
        code = send_code(c["twofa"], c.get("smtp"))
    except RuntimeError as e:
        core.log.error("2-step code not sent: %s", e)
        return page("<p>The code could not be sent. On your server, run <code>python app.py 2fa-off</code>.</p>")
    session.clear()
    session["pending"] = secrets.token_hex(16)
    pending[session["pending"]] = new_entry(code, stamp=stamp(c))
    return redirect("/login/code")


def page(body):
    head = core.LOGIN.split("<form")[0]
    return head + f'<form method="post"><h1>1TB-VP</h1>{body}<a href="{request.script_root}/login" style="color:inherit">Back</a></form>'


def code_page():
    entry = pending.get(session.get("pending"))
    if not entry:
        return redirect("/login")
    error = ""
    if request.method == "POST":
        if check(entry, request.form.get("code", "")) and entry["stamp"] == stamp(config()):
            pending.pop(session["pending"])
            session.clear()
            session.permanent = True  # stay logged in after the browser or Telegram is closed
            session["v"] = entry["stamp"]
            return redirect("/")
        time.sleep(1)
        error = "<p>Wrong or expired code.</p>"
    return page(error + '<p>Enter the 6-digit code we sent you.</p><input name="code" inputmode="numeric" '
                'autocomplete="one-time-code" maxlength="6" required autofocus><button>Confirm</button>')


def password_ok(c, d):
    ip = request.remote_addr
    if locked(ip):
        raise RuntimeError("Too many wrong passwords. Wait 15 minutes.")
    if not check_password_hash(c["password"], str(d.get("current", ""))):
        failed(ip)
        raise RuntimeError("Your current password is wrong")
    failures.pop(ip, None)


def auth():
    c = config()
    if request.method == "GET":
        return jsonify(user=c["user"], twofa=c.get("twofa"), email=c.get("smtp", {}).get("to"))
    d = request.json
    kind = d.get("kind")
    try:
        if kind == "logout":
            session.clear()
            return jsonify(ok=True)
        if kind == "confirm":
            entry = pending.get("setup")
            if not check(entry, str(d.get("code", ""))):
                raise RuntimeError("Wrong or expired code")
            pending.pop("setup")
            c["twofa"] = entry["method"]
            if entry["method"] == "email":
                c["smtp"] = entry["smtp"]
            core.save(core.CONFIG, c)
            core.log.info("2-step verification turned on (%s)", c["twofa"])
            return jsonify(ok=True)
        password_ok(c, d)
        if kind == "account":
            user, new = str(d.get("user", "")).strip(), str(d.get("new", ""))
            if not user or (new and len(new) < 8):
                raise RuntimeError("Enter a username, and at least 8 characters for a new password")
            c["user"] = user
            if new:
                c["password"] = generate_password_hash(new)
        elif kind == "logout-all":
            c["epoch"] = int(c.get("epoch") or 0) + 1
        elif kind == "off":
            c.pop("twofa", None)
            c.pop("smtp", None)
        elif kind == "send":
            method, smtp = d.get("method"), None
            if method == "email":
                smtp = {k: str(d.get(k, "")).strip() for k in ("host", "user", "password", "to")}
                if not all(smtp.values()):
                    raise RuntimeError("Fill in every email box")
                smtp["port"] = int(d.get("port") or 465)
            elif method != "telegram":
                raise RuntimeError("Choose Telegram or email")
            pending["setup"] = new_entry(send_code(method, smtp), method=method, smtp=smtp)
            return jsonify(ok=True)
        else:
            raise RuntimeError("Unknown action")
    except (RuntimeError, ValueError) as e:
        return jsonify(error=str(e)), 400
    core.save(core.CONFIG, c)
    session.permanent = True  # stay logged in after the browser or Telegram is closed
    session["v"] = stamp(c)  # this browser stays logged in
    core.log.info("Account: %s", kind)
    return jsonify(ok=True)


def reaches_us(url):
    try:
        r = requests.get(url + "/api/ping", timeout=8, allow_redirects=False)
        return r.json().get("panel") == INSTANCE
    except (requests.RequestException, ValueError, AttributeError):
        return False


def network():
    c = config()
    if request.method == "GET":
        return jsonify(port=c["port"], domain=c.get("domain", ""))
    d = request.json
    try:
        if d.get("kind") == "port":
            password_ok(c, d)
            port = int(d.get("port"))
            if not 1 <= port <= 65535 or port == c["port"]:
                raise RuntimeError("Enter a new port from 1 to 65535")
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.bind(("0.0.0.0", port))
                except OSError:
                    raise RuntimeError(f"Port {port} is already in use")
            core.save(core.CONFIG, {**c, "port": port})
            core.log.info("Panel port changed to %s", port)
            import ops
            ops.later(True)
            return jsonify(ok=True)
        domain = str(d.get("domain", "")).strip().lower()
        if domain and not re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", domain):
            raise RuntimeError("Enter a domain like panel.example.com")
        core.save(core.CONFIG, {**c, "domain": domain})
        if not domain:
            return jsonify(ok=True, result="Domain removed")
        urls = [f"https://{domain}", f"http://{domain}:{c['port']}"]
        if c["port"] in HTTPS_PORTS:
            urls.insert(1, f"https://{domain}:{c['port']}")
        for url in urls:
            if c.get("path"):
                url += "/" + c["path"]
            if reaches_us(url):
                return jsonify(ok=True, result=f"Working: {url}")
        return jsonify(ok=True, result="Saved, but the domain does not reach this panel yet. Follow the steps below, "
                                       "wait a minute and check again.")
    except (RuntimeError, ValueError, TypeError) as e:
        return jsonify(error=str(e) or "Check what you entered"), 400
