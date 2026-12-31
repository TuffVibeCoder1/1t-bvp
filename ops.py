"""Restart and stop, backup and restore, and the Telegram proxy."""
import atexit, hashlib, io, json, os, platform, re, secrets, socket, subprocess, sys, tarfile, threading, time, zipfile

import psutil, requests
from flask import jsonify, request, send_file

STOP_CODE = 42  # run.sh does not restart the panel after this exit code
FILES = ("bots.json", "schedule.json", "admin.json", "proxy.json", "builder.json", "groups.json", "kits.json")
UPLOAD = re.compile(r"uploads/[0-9a-f]{8}\.(mp3|m4a|ogg|jpe?g|png|gif|webp|mp4|mov|pdf|zip|txt|docx|xlsx|csv)")
# mtg is the proxy program: https://github.com/9seconds/mtg
RELEASE = "https://github.com/9seconds/mtg/releases/download/v2.3.0/"
SUMS, SUMS_SHA256 = "mtg-2.3.0-checksums.txt", "550917d12abd4771ff60adfa1aa6abb725023596d3ffa6c9531ee6284ed87247"

core = process = None
busy = threading.Lock()


def init(c):
    global core, PROXY, BIN, LOG
    core = c
    PROXY, BIN, LOG = c.BASE / "proxy.json", c.BASE / "bin" / "mtg", c.BASE / "proxy.log"
    add = c.app.add_url_rule
    add("/api/power", view_func=power, methods=["POST"])
    add("/api/backup", view_func=backup)
    add("/api/restore", view_func=restore, methods=["POST"])
    add("/api/proxy", view_func=proxy, methods=["GET", "POST"])


def start():
    atexit.register(stop_proxy)
    if core.load(PROXY, {}).get("enabled"):
        try:
            start_proxy()
        except (RuntimeError, OSError) as e:
            core.log.error("Proxy did not start: %s", e)


def leave(restart):
    time.sleep(1)  # let the answer reach the browser first
    import terminal
    terminal.close_all()
    stop_proxy()
    if restart:
        os.execv(sys.executable, [sys.executable, str(core.BASE / "app.py")])
    os._exit(STOP_CODE)


def later(restart):
    threading.Thread(target=leave, args=(restart,), daemon=True).start()


def power():
    kind = request.json.get("kind")
    if kind not in ("restart", "stop"):
        return jsonify(error="Unknown action"), 400
    core.log.info("Panel %s requested", kind)
    later(kind == "restart")
    return jsonify(ok=True)


def make_backup():
    data = io.BytesIO()
    with core.lock, zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            if (core.BASE / name).exists():
                z.write(core.BASE / name, name)
        for f in (core.BASE / "uploads").glob("*"):
            if UPLOAD.fullmatch("uploads/" + f.name):
                z.write(f, "uploads/" + f.name)
    data.seek(0)
    return data


def backup_name():
    return time.strftime("1tb-vp-backup-%Y-%m-%d.zip")


def backup():
    return send_file(make_backup(), mimetype="application/zip", as_attachment=True, download_name=backup_name())


def check_backup(z):
    names = z.namelist()
    if "bots.json" not in names or sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
        raise ValueError
    if any(n not in FILES and not UPLOAD.fullmatch(n) for n in names):
        raise ValueError
    for name in set(names) & set(FILES):
        if not isinstance(json.loads(z.read(name)), dict):
            raise ValueError
    for bot in json.loads(z.read("bots.json")).values():
        if not (isinstance(bot["name"], str) and isinstance(bot["token"], str) and isinstance(bot["channels"], dict)):
            raise ValueError
    return names


def restore():
    f = request.files.get("file")
    try:
        with zipfile.ZipFile(f.stream) as z:
            names = check_backup(z)
            content = {n: z.read(n) for n in names}
    except (AttributeError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
        return jsonify(error="That is not a backup from this panel"), 400
    core.lock.acquire()  # never released: nothing may overwrite the files before the restart
    for name in FILES:
        if name not in content:
            (core.BASE / name).unlink(missing_ok=True)
    (core.BASE / "uploads").mkdir(mode=0o700, exist_ok=True)
    for name, body in content.items():
        path = core.BASE / name
        path.touch(mode=0o600)
        path.write_bytes(body)
    later(True)
    return jsonify(ok=True)


def install():
    if BIN.exists():
        return
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower())
    if not arch:
        raise RuntimeError("The proxy supports only 64-bit Intel and ARM servers")

    def get(name, expected):
        try:
            r = requests.get(RELEASE + name, timeout=120)
            r.raise_for_status()
        except requests.RequestException:
            raise RuntimeError("Cannot download the proxy program from GitHub")
        if hashlib.sha256(r.content).hexdigest() != expected:
            raise RuntimeError("The download failed its checksum, so it was not installed")
        return r.content

    for line in get(SUMS, SUMS_SHA256).decode().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*").endswith(f"linux-{arch}.tar.gz"):
            archive = get(parts[1].lstrip("*"), parts[0])
            break
    else:
        raise RuntimeError("No proxy download for this server")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        member = next(m for m in tar.getmembers() if m.isfile() and m.name.split("/")[-1] == "mtg")
        BIN.parent.mkdir(exist_ok=True)
        tmp = BIN.with_suffix(".tmp")
        tmp.write_bytes(tar.extractfile(member).read())
        tmp.chmod(0o700)
        tmp.replace(BIN)


def stop_proxy():
    global process
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
    process = None
    # a copy left behind by a crash would keep the port
    for p in psutil.process_iter(["cmdline"]):
        if str(BIN) in (p.info["cmdline"] or [])[:2]:
            try:
                p.kill()
                p.wait(5)
            except (psutil.Error, OSError):
                pass


def start_proxy():
    global process
    cfg = core.load(PROXY, {})
    install()
    stop_proxy()
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", cfg["port"]))
        except OSError:
            raise RuntimeError(f"Port {cfg['port']} is already in use on this server")
    with open(LOG, "wb") as out:
        process = subprocess.Popen([str(BIN), "simple-run", f"0.0.0.0:{cfg['port']}", cfg["secret"]],
                                   stdout=out, stderr=subprocess.STDOUT)
    time.sleep(1.5)
    if process.poll() is not None:
        said = LOG.read_text(errors="replace").strip().splitlines()[-2:]
        raise RuntimeError("The proxy stopped at once. " + " ".join(said)[-300:])


def public_ip():
    try:
        ip = requests.get("https://api.ipify.org", timeout=8).text.strip()
        socket.inet_aton(ip)
        return ip
    except (requests.RequestException, OSError):
        raise RuntimeError("Could not find the server's IP address")


def proxy():
    cfg = core.load(PROXY, {})
    if request.method == "GET":
        return jsonify(port=cfg.get("port", 2053), domain=cfg.get("domain", "www.cloudflare.com"),
                       host=cfg.get("host", ""), secret=cfg.get("secret"),
                       running=bool(process and process.poll() is None))
    d = request.json
    if not busy.acquire(blocking=False):
        return jsonify(error="The proxy is busy. Try again in a moment."), 400
    try:
        if d.get("kind") == "ip":
            return jsonify(ip=public_ip())
        if d.get("kind") == "stop":
            stop_proxy()
            core.save(PROXY, {**cfg, "enabled": False})
            return jsonify(ok=True)
        port, domain = int(d.get("port")), str(d.get("domain", "")).strip().lower()
        host = str(d.get("host", "")).strip()
        if not 1 <= port <= 65535 or port == core.load(core.CONFIG, {}).get("port"):
            raise RuntimeError("Pick a port from 1 to 65535 that the panel is not using")
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", domain) or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise RuntimeError("Check the server address and the disguise domain")
        secret = cfg.get("secret") if cfg.get("domain") == domain and not d.get("new") else None
        secret = secret or "ee" + secrets.token_hex(16) + domain.encode().hex()
        cfg = {"port": port, "domain": domain, "host": host, "secret": secret, "enabled": False}
        core.save(PROXY, cfg)
        start_proxy()
        core.save(PROXY, {**cfg, "enabled": True})
        core.log.info("Proxy started on port %s", port)
        return jsonify(ok=True)
    except (RuntimeError, ValueError, TypeError, OSError, StopIteration, tarfile.TarError) as e:
        return jsonify(error=str(e) or "Check what you entered"), 400
    finally:
        busy.release()
