"""A terminal on this server, in the browser. It asks for the password every time it is opened."""
import atexit, base64, fcntl, os, re, secrets, shlex, shutil, signal, struct, subprocess, sys, termios, threading, time

from flask import jsonify, request, send_from_directory

MAX, IDLE, KEEP = 2, 900, 200_000  # sessions, seconds without typing, bytes of output kept
# makes the new terminal the controlling one (so Ctrl+C works), then becomes the program
START = "import fcntl,os,sys,termios; fcntl.ioctl(0,termios.TIOCSCTTY,0); os.execvp(sys.argv[1],sys.argv[1:])"
core = None
sessions = {}
lock = threading.Lock()


class Session:
    def __init__(self, command, stamp):
        self.stamp, self.used = stamp, time.time()
        self.data, self.start, self.done = bytearray(), 0, False
        self.changed = threading.Condition()
        self.fd, other = os.openpty()
        try:
            self.process = subprocess.Popen([sys.executable, "-c", START, *command], stdin=other, stdout=other,
                                            stderr=other, start_new_session=True, cwd=os.path.expanduser("~"),
                                            env={**os.environ, "TERM": "xterm-256color"})
        finally:
            os.close(other)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while True:
            try:
                chunk = os.read(self.fd, 4096)
            except OSError:
                chunk = b""
            with self.changed:
                if not chunk:
                    self.done = True
                else:
                    self.data += chunk
                    extra = len(self.data) - KEEP
                    if extra > 0:
                        del self.data[:extra]
                        self.start += extra
                self.changed.notify_all()
            if not chunk:
                break
        self.process.wait()
        os.close(self.fd)

    def close(self):
        if self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGHUP)
                self.process.wait(2)
            except ProcessLookupError:
                pass
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)


def init(c):
    global core
    core = c
    add = c.app.add_url_rule
    add("/api/term", view_func=term, methods=["GET", "POST"])
    add("/static-term/<name>", view_func=asset)
    atexit.register(close_all)


def asset(name):
    return send_from_directory(core.BASE / "static", name)


def close_all():
    with lock:
        for key in list(sessions):
            sessions.pop(key).close()


def reap():
    while True:
        time.sleep(30)
        with lock:
            for key, s in list(sessions.items()):
                if time.time() - s.used > IDLE:
                    sessions.pop(key).close()
                    core.log.info("Terminal closed after 15 minutes without typing")


def start():
    threading.Thread(target=reap, daemon=True).start()


def find(key):
    """The session, if this login is still the one that opened it."""
    import account
    s = sessions.get(key)
    return s if s and s.stamp == account.stamp(account.config()) else None


def parse(line):
    """Read "ssh [-p port] [-l user] user@host". Other options are refused: some can run programs."""
    words = shlex.split(line)
    found = {"port": 22}
    if not words or words.pop(0) != "ssh":
        raise RuntimeError("Start the command with ssh, like: ssh -p 2222 user@host")
    while words:
        word = words.pop(0)
        if word[:2] in ("-p", "-l"):
            value = word[2:] or (words.pop(0) if words else "")
            found["port" if word[1] == "p" else "user"] = value
        elif word.startswith("-") or "host" in found:
            raise RuntimeError("Only -p and -l are supported. Run other commands in a terminal on this server.")
        else:
            user, at, found["host"] = word.rpartition("@")
            if at:
                found["user"] = user
    return found


def command_for(d):
    if d.get("mode") == "command":
        d = {**parse(str(d.get("command", ""))[:500]), "mode": "ssh"}
    if d.get("mode") != "ssh":
        shell = os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"
        return [shell, "-l"]
    host, user = str(d.get("host", "")).strip(), str(d.get("user", "")).strip()
    port = int(d.get("port") or 22)
    name = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
    if not re.fullmatch(name, user) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]*", host) or not 1 <= port <= 65535:
        raise RuntimeError("Check the server address, username and port")
    if not shutil.which("ssh"):
        raise RuntimeError("SSH is not installed here. Run: apt install openssh-client")
    return ["ssh", "-p", str(port), f"{user}@{host}"]


def term():
    import account
    if request.method == "GET":
        s = find(request.args.get("id"))
        if not s:
            return jsonify(error="The terminal is closed"), 404
        offset = request.args.get("offset", 0, int)
        with s.changed:
            if offset >= s.start + len(s.data) and not s.done:
                s.changed.wait(10)  # answer as soon as there is something to show
            data = bytes(s.data[max(0, offset - s.start):])
            return jsonify(data=base64.b64encode(data).decode(), offset=s.start + len(s.data), done=s.done)
    d = request.json
    kind = d.get("kind")
    try:
        if kind == "open":
            c = account.config()
            account.password_ok(c, d)
            with lock:
                for key, old in list(sessions.items()):
                    if old.done:
                        sessions.pop(key)
                if len(sessions) >= MAX:
                    raise RuntimeError(f"{MAX} terminals are already open. Close one, or restart the panel.")
                key = secrets.token_urlsafe(24)
                sessions[key] = Session(command_for(d), account.stamp(c))
            core.log.info("Terminal opened by %s (%s)", request.remote_addr, "shell" if d.get("mode") == "shell" else "SSH")
            return jsonify(id=key)
        s = find(d.get("id"))
        if not s:
            raise RuntimeError("The terminal is closed")
        if kind == "close":
            with lock:
                sessions.pop(d["id"], None)
            s.close()
        elif kind == "size":
            rows, cols = (min(max(int(d.get(k)), 2), 500) for k in ("rows", "cols"))
            fcntl.ioctl(s.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        elif kind == "input":
            s.used = time.time()
            data = str(d.get("data", ""))[:4096].encode()
            while data:
                data = data[os.write(s.fd, data):]
        else:
            raise RuntimeError("Unknown action")
    except (RuntimeError, ValueError, TypeError, OSError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True)
