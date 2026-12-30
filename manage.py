#!/usr/bin/env python3
"""The panel's menu in the terminal (the t-bvp command), also used by install.sh."""
import getpass, json, os, re, secrets, shutil, socket, string, subprocess, sys, time, zipfile
from pathlib import Path

import psutil, requests
from werkzeug.security import generate_password_hash

import ops  # not app: importing it would start a second copy of the bots' timers

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "config.json"
UNIT = Path("/etc/systemd/system/t-bvp.service")
colour = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if colour else text


def title(text):
    return paint("1;36", text)


def good(text):
    print(paint("32", "  ✔ " + text))


def bad(text):
    print(paint("31", "  ✘ " + text))


def ask(question, default=""):
    hint = paint("2", f" [{default}]") if default else ""
    return input(f"  {paint('1', question)}{hint}: ").strip() or default


def yes(question):
    return ask(question + " (y/N)").lower().startswith("y")


def config():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def write(c):
    tmp = CONFIG.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_text(json.dumps(c, indent=2))
    tmp.replace(CONFIG)


def keep(**changes):
    c = {**config(), **changes}
    c.setdefault("secret", secrets.token_hex(32))
    write(c)


def random_text(length, letters=string.ascii_letters + string.digits):
    return "".join(secrets.choice(letters) for _ in range(length))


def free(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
        except OSError:
            return False
    return True


# ---------- the questions ----------

def ask_user():
    while True:
        user = ask("Username", config().get("user") or "admin")
        if len(user) <= 64:
            return user
        bad("Keep it under 64 characters.")


def ask_password():
    """(password, whether it was made up for the owner)"""
    print(paint("2", "  At least 8 characters. Nothing shows while you type. Press Enter for a random one."))
    while True:
        first = getpass.getpass(f"  {paint('1', 'Password')}: ")
        if not first:
            return random_text(14), True
        if len(first) < 8:
            bad("Too short.")
        elif getpass.getpass(f"  {paint('1', 'Type it again')}: ") != first:
            bad("The two do not match.")
        else:
            return first, False


def ask_port():
    current = config().get("port")
    while True:
        text = ask("Port", str(current or 8080))
        if not text.isdecimal() or not 1 <= int(text) <= 65535:
            bad("Type a number from 1 to 65535.")
        elif int(text) != current and not free(int(text)):
            bad(f"Port {text} is busy or not allowed. Try another, above 1024.")
        else:
            return int(text)


def ask_path():
    current = config().get("path", "")
    print(paint("2", "  The secret end of your address, like /my-panel/. Enter = "
                     + ("keep it" if current else "a random one") + ", - = no path."))
    while True:
        text = ask("Web path", current or random_text(10)).strip("/")
        if text == "-":
            return ""
        if re.fullmatch(r"[A-Za-z0-9_-]{4,40}", text) and text.lower() != "hook":
            return text
        bad("Use 4 to 40 letters, numbers, - or _.")


# ---------- showing the address ----------

def public_ip():
    for url in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            text = requests.get(url, timeout=5).text.strip()
            if re.fullmatch(r"[0-9a-fA-F.:]{7,45}", text):
                return f"[{text}]" if ":" in text else text
        except requests.RequestException:
            pass
    return "YOUR-SERVER-IP"


def show(password=None):
    c = config()
    tail = f"/{c['path']}/" if c.get("path") else "/"
    rows = [("Panel address", f"http://{public_ip()}:{c['port']}{tail}")]
    if c.get("domain"):
        rows.append(("Your domain", f"https://{c['domain']}{tail}"))
    rows += [("Username", c["user"]), ("Password", password or "hidden (option 2 sets a new one)"),
             ("Port", str(c["port"])), ("Web path", tail), ("2-step codes", c.get("twofa") or "off"),
             ("Status", "running" if running() else "stopped")]
    line = paint("36", "─" * 58)
    print("\n" + line)
    for name, value in rows:
        print(f"  {paint('2', name.ljust(14))} {paint('1', value)}")
    print(line)
    print(paint("2", f"  If your host gives you its own web address, open that address + {tail}"))
    if not c.get("domain"):
        print(paint("33", "  This address is plain http: put HTTPS in front before using it on public Wi-Fi."))


# ---------- running the panel ----------

def mine(script):
    """Processes running this folder's panel."""
    found = []
    for p in psutil.process_iter(["cmdline", "pid"]):
        try:
            words = p.info["cmdline"] or []
            if p.pid != os.getpid() and any(Path(w).name == script for w in words[1:3]) \
                    and len(words) <= 3 and Path(p.cwd()).resolve() == BASE:
                found.append(p)
        except (psutil.Error, OSError):
            pass
    return found


def running():
    return bool(mine("app.py"))


def service():
    return UNIT.exists() and str(BASE) in UNIT.read_text() and shutil.which("systemctl")


def start():
    if running():
        return good("The panel is already running.")
    if service():
        subprocess.run(["systemctl", "start", "t-bvp"])
    else:
        with open(BASE / "panel.log", "a") as log:
            subprocess.Popen(["sh", str(BASE / "run.sh")], cwd=BASE, stdin=subprocess.DEVNULL,
                             stdout=log, stderr=log, start_new_session=True)
    for _ in range(20):
        time.sleep(0.5)
        with socket.socket() as s:
            s.settimeout(1)
            if not s.connect_ex(("127.0.0.1", config()["port"])) and running():
                return good("The panel is running.")
    bad("The panel did not start. Choose “Show logs” to see why.")


def stop(quiet=False):
    if service():
        subprocess.run(["systemctl", "stop", "t-bvp"])
    found = mine("run.sh") + mine("app.py")  # the loop first, or it starts the panel again
    for p in found:
        try:
            p.terminate()
        except psutil.Error:
            pass
    for p in psutil.wait_procs(found, timeout=8)[1]:
        p.kill()
    stop_proxy()
    if not quiet:
        good("The panel is stopped.")


def proxies():
    """The proxy programs this panel started."""
    found = []
    for p in psutil.process_iter(["cmdline"]):
        if str(BASE / "bin" / "mtg") in (p.info["cmdline"] or [])[:2]:
            found.append(p)
    return found


def stop_proxy():
    for p in proxies():  # it would otherwise outlive the panel and keep its port
        try:
            p.kill()
            p.wait(5)
        except (psutil.Error, OSError):
            pass


def restart():
    stop(quiet=True)
    start()


def apply():
    """Port and path are read at start."""
    if running():
        if yes("Restart now to use it?"):
            restart()
    else:
        print("  It is used the next time the panel starts.")


# ---------- the menu ----------

def change_login():
    user = ask_user()
    password, made = ask_password()
    keep(user=user, password=generate_password_hash(password))
    good("Saved. Every browser has to log in again.")
    if made:
        print(f"  Your new password: {title(password)}")


def change_port():
    keep(port=ask_port())
    good("Port saved.")
    apply()


def change_path():
    keep(path=ask_path())
    good("Web path saved.")
    print(paint("33", "  Update your bookmark, and the Mini App address if the Admin-Bot opens the panel."))
    apply()


def logs():
    path = BASE / "panel.log"
    if service():
        subprocess.run(["journalctl", "-u", "t-bvp", "-n", "30", "--no-pager"])
    elif path.exists():
        with open(path, "rb") as f:
            f.seek(max(0, path.stat().st_size - 20000))
            print("\n".join(f.read().decode(errors="replace").splitlines()[-30:]) or "  The log is empty.")
    else:
        print("  No log yet. It is written when the panel is started from this menu.")


def update():
    if not (BASE / ".git").exists():
        return bad("Updating works only when the panel was installed with git.")
    for command in (["git", "checkout", "-q", "main"], ["git", "pull", "--ff-only", "origin", "main"],
                    [sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"]):
        if subprocess.run(command, cwd=BASE).returncode:
            return bad("The update failed. Nothing was restarted.")
    good("Updated.")
    if running():
        restart()
    print("  Close this menu and open it again to use the new one.")


def no_2fa():
    c = config()
    c.pop("twofa", None)
    c.pop("smtp", None)
    write(c)
    good("2-step verification is off.")


def logout_all():
    keep(epoch=int(config().get("epoch") or 0) + 1)
    good("Every browser is logged out.")


def backup():
    path = Path.home() / time.strftime("t-bvp-backup-%Y%m%d-%H%M%S.zip")
    path.touch(mode=0o600)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ops.FILES:
            if (BASE / name).exists():
                z.write(BASE / name, name)
        for file in sorted((BASE / "uploads").glob("*")):
            z.write(file, f"uploads/{file.name}")
    good(f"Saved {path}")
    print(paint("33", "  It holds your bot tokens. Keep it private."))


def link():
    """Make the t-bvp command."""
    text = f'#!/bin/sh\ncd "{BASE}" && exec "{sys.executable}" manage.py "$@"\n'
    for folder in (Path("/usr/local/bin"), Path.home() / ".local/bin"):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "t-bvp").write_text(text)
            (folder / "t-bvp").chmod(0o755)
        except OSError:
            continue
        good(f"Command made: {folder / 't-bvp'}")
        if str(folder) not in os.environ.get("PATH", "").split(os.pathsep):
            print(f"  Add it to your PATH: export PATH=\"{folder}:$PATH\"")
        return
    bad("Could not make the t-bvp command.")


def first_setup():
    """The questions install.sh asks."""
    print(title("\n  Set up your login\n"))
    user = ask_user()
    password, made = ask_password()
    port = ask_port()
    keep(user=user, password=generate_password_hash(password), port=port, path=ask_path())
    link()
    return password if made else None


# ---------- the Telegram proxy ----------

def proxy_settings():
    path = BASE / "proxy.json"
    cfg = json.loads(path.read_text()) if path.exists() else {}
    cfg.setdefault("port", 2053)
    cfg.setdefault("domain", "www.cloudflare.com")
    return cfg


def proxy_save(cfg):
    path = BASE / "proxy.json"
    path.touch(mode=0o600)
    path.write_text(json.dumps(cfg, indent=2))


def proxy_port(cfg):
    while True:
        text = ask("Proxy port", str(cfg["port"]))
        if not text.isdecimal() or not 1 <= int(text) <= 65535 or int(text) == config().get("port"):
            bad("Type a number from 1 to 65535 that the panel is not using.")
        elif int(text) != cfg["port"] and not free(int(text)):
            bad(f"Port {text} is busy or not allowed.")
        else:
            return int(text)


def proxy_start(cfg):
    """The panel runs the proxy, so save the choice and restart the panel."""
    if not cfg.get("host"):
        cfg["host"] = ask("Server address for the link", public_ip())
    if not cfg.get("secret"):
        cfg["secret"] = "ee" + secrets.token_hex(16) + cfg["domain"].encode().hex()
    proxy_save({**cfg, "enabled": True})
    print("  Restarting the panel. The first time also downloads the proxy.")
    restart()
    for _ in range(60):
        if proxies():
            time.sleep(2)  # one that cannot open its port stops at once
            break
        time.sleep(0.5)
    if not proxies():
        return bad("The proxy did not start. Choose “Show logs” to see why.")
    good("The proxy is running.")
    print(f"\n  {title(proxy_link(cfg))}")


def proxy_link(cfg):
    return f"https://t.me/proxy?server={cfg['host']}&port={cfg['port']}&secret={cfg['secret']}"


def proxy_menu():
    while True:
        cfg = proxy_settings()
        print(title("\n  🌐 Telegram proxy"))
        print("  " + (paint("32", "● running") if proxies() else paint("31", "● off")) + f"   port {cfg['port']}")
        if cfg.get("host") and cfg.get("secret"):
            print(f"  Link: {proxy_link(cfg)}")
        print(paint("2", "  Needs a public IP with this port open. Web preview addresses (Daytona) will not work."))
        print(f"\n  {title('1')}  Change the proxy port\n  {title('2')}  Start the proxy\n"
              f"  {title('3')}  Stop the proxy\n  {title('4')}  Change the server address\n  {title('0')}  Back\n")
        choice = ask("Choose 0-4")
        if choice == "0":
            return
        if choice == "1":
            cfg["port"] = proxy_port(cfg)
            if cfg.get("enabled"):
                proxy_start(cfg)
            else:
                proxy_save(cfg)
                good("Proxy port saved.")
        elif choice == "2":
            proxy_start(cfg)
        elif choice == "3":
            proxy_save({**cfg, "enabled": False})
            stop_proxy()
            if running():
                restart()  # the panel forgets the old proxy
            good("The proxy is off.")
        elif choice == "4":
            host = ask("Server address for the link", cfg.get("host") or public_ip())
            if re.fullmatch(r"[A-Za-z0-9.-]+", host):
                proxy_save({**cfg, "host": host})
                good("Saved.")
            else:
                bad("Type an IP address or a domain.")
        else:
            bad("Type one of the numbers.")


MENU = [("Show the panel address and settings", show), ("Change username and password", change_login),
        ("Change port", change_port), ("Change web path", change_path), ("Start the panel", start),
        ("Stop the panel", stop), ("Restart the panel", restart), ("Show logs", logs),
        ("Update to the latest version", update), ("Turn off 2-step verification", no_2fa),
        ("Log out every browser", logout_all), ("Save a backup", backup), ("Proxy port and link", proxy_menu)]


def menu():
    while True:
        state = paint("32", "● running") if running() else paint("31", "● stopped")
        print("\n" + paint("36", "╭" + "─" * 46 + "╮"))
        print(paint("36", "│") + title("  ⚡ 1TB-VP".ljust(45)) + paint("36", "│"))
        print(paint("36", "╰" + "─" * 46 + "╯"))
        print(f"  {state}\n")
        for number, (name, _) in enumerate(MENU, 1):
            print(f"  {title(str(number).rjust(2))}  {name}")
        print(f"  {title(' 0')}  Exit\n")
        choice = ask(f"Choose 0-{len(MENU)}")
        if choice == "0":
            return
        if not choice.isdecimal() or not 1 <= int(choice) <= len(MENU):
            bad("Type one of the numbers.")
            continue
        print()
        MENU[int(choice) - 1][1]()
        input(paint("2", "\n  Press Enter to go back"))


def main(args):
    if args == ["link"]:
        return link()
    if args == ["install"]:
        password = first_setup()
        print(title("\n  Starting the panel"))
        restart()
        show(password)
        print(f"\n  Type {title('t-bvp')} any time to open the menu.\n")
        return
    if not config():
        first_setup()
    menu()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        print()
