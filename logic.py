"""Bot Builder rules: what a person may type, the conditions, and the extra actions of a block."""
import datetime, ipaddress, json, operator, re, socket
from urllib.parse import quote, urlsplit

import requests

NAME = re.compile(r"[a-z][a-z0-9_]{0,19}")
TESTS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "=": operator.eq, "!=": operator.ne}
TEXT_OPS = ("=", "!=", "has", "set", ">=", "<=", ">", "<")
CHAT = re.compile(r"@\w{4,32}|-?\d{5,20}")
INPUTS = ("text", "number", "email", "phone", "date", "choice", "multi", "location", "contact", "file")
ACTIONS = ("set", "http", "forward", "pin", "delete", "ban", "stop")
TRIGGERS = ("keyword", "any", "join", "leave", "schedule", "webhook")
# one block, one job
BLOCKS = ("send", "media", "ask", "menu", "if", "random", "wait", "change", "set", "http",
          "forward", "pin", "delete", "ban", "notify", "stop")
CANCEL, DONE = "❌ Cancel", "✅ Done"
HINTS = {"number": "Please send a number.", "email": "That does not look like an email address.",
         "phone": "Please send a phone number.", "date": "Send a date like 2027-03-21.",
         "choice": "Please choose one of the buttons.", "multi": "Choose with the buttons, then tap Done.",
         "location": "Please share your location.", "contact": "Please tap the button to share your number.",
         "file": "Please send a file or photo.", "text": "Please send text."}


def number(value):
    value = float(value)
    if value != value or abs(value) > 1e12:
        raise ValueError("Use a number up to 1,000,000,000,000")
    return int(value) if value == int(value) else round(value, 4)


# ---------- checking what the panel saves ----------

def clean_test(t, values, depth):
    if "tests" in t:
        if depth > 2 or not 0 < len(t["tests"]) <= 8:
            raise ValueError("A group needs 1 to 8 checks and can be nested twice")
        return {"any": bool(t.get("any")), "tests": [clean_test(x, values, depth + 1) for x in t["tests"]]}
    kind, op = t.get("value"), t.get("op")
    name, want = str(t.get("name", "")).strip()[:60], str(t.get("num", "")).strip()[:100]
    if kind in values or kind in ("invites", "random"):
        if op not in TESTS:
            raise ValueError("Choose how to compare")
        return {"value": kind, "op": op, "num": number(want or 0)}
    if kind in ("answer", "text", "var"):
        if op not in TEXT_OPS or (kind == "var" and not NAME.fullmatch(name.lower())):
            raise ValueError("A saved-answer check needs its English name")
        return {"value": kind, "op": op, "num": want, **({"name": name.lower()} if kind == "var" else {})}
    if kind == "id" and op in ("=", "!="):
        return {"value": kind, "op": op, "num": want}
    if kind in ("member", "admin") and op in ("yes", "no"):
        if (kind == "member" or name) and not CHAT.fullmatch(name):
            raise ValueError("Write the channel or group as @name or its -100… ID")
        return {"value": kind, "op": op, "name": name}
    if kind == "date" and op == "between":
        for day in (name, want):
            datetime.date.fromisoformat(day)
        return {"value": kind, "op": op, "name": name, "num": want}
    raise ValueError("Finish every condition")


def clean_rules(rules, values, keys, own, loose=False):
    clean = []
    for r in rules[:10]:
        go = r.get("go") or ""
        if (go or not loose) and (go not in keys or go == own):  # an “If” block may just stop
            raise ValueError("Every condition needs another block to go to")
        tests = r.get("tests") or [{k: r.get(k) for k in ("value", "op", "num", "name") if r.get(k) is not None}]
        group = clean_test({"any": r.get("any"), "tests": tests}, values, 0)
        clean.append({**group, "go": go})
    return clean


def clean_ask(ask, keys, reserved):
    save = str(ask.get("save", "")).strip().lower()
    if not NAME.fullmatch(save) or save in reserved:
        raise ValueError("Give each answer an English name like address")
    kind = ask.get("type") or "text"
    if kind not in INPUTS:
        raise ValueError("Unknown answer type")
    out = {"save": save, "type": kind, "cancel": bool(ask.get("cancel")),
           "error": str(ask.get("error", "")).strip()[:300],
           "retries": int(min(20, max(0, number(ask.get("retries") or 0)))),
           "timeout": min(10080, max(0, number(ask.get("timeout") or 0)))}
    for field in ("go", "fail", "late", "cancelgo"):
        target = ask.get(field) or ""
        if target and target not in keys:
            raise ValueError("A question points at a block that was deleted")
        out[field] = target
    if kind in ("choice", "multi"):
        choices = [c.strip()[:40] for c in str(ask.get("choices", "")).split(",") if c.strip()]
        if not 0 < len(choices) <= 20 or len(set(choices)) != len(choices):
            raise ValueError("Write 1 to 20 different choices, separated by commas")
        out["choices"] = ", ".join(choices)
    return out


def clean_actions(steps):
    clean = []
    for s in steps[:8]:
        kind = s.get("type")
        if kind not in ACTIONS:
            raise ValueError("Unknown action")
        out = {"type": kind}
        if kind == "set":
            out["name"], out["value"] = str(s.get("name", "")).strip().lower(), str(s.get("value", ""))[:300]
            if not NAME.fullmatch(out["name"]):
                raise ValueError("“Save data” needs an English name")
        elif kind == "http":
            url = str(s.get("url", "")).strip()[:500]
            parts = urlsplit(url)
            if parts.scheme not in ("http", "https") or not parts.netloc or "{" in parts.netloc:
                raise ValueError("An HTTP request needs a full address, with no {values} in the domain")
            save = str(s.get("save", "") or "response").strip().lower()
            if not NAME.fullmatch(save):
                raise ValueError("Give the HTTP answer an English name")
            out.update(url=url, method="POST" if s.get("method") == "POST" else "GET", save=save,
                       body=str(s.get("body", ""))[:1000], path=str(s.get("path", "")).strip()[:100])
        elif kind in ("forward", "ban"):
            out["chat"] = str(s.get("chat", "")).strip()
            if not CHAT.fullmatch(out["chat"]):
                raise ValueError("Write the chat as @name or its -100… ID")
        clean.append(out)
    return clean


def clean_triggers(triggers, keys):
    clean = []
    for t in triggers[:20]:
        kind = t.get("type")
        if kind not in TRIGGERS or t.get("go") not in keys or not re.fullmatch(r"[a-z0-9]{1,16}", str(t.get("id", ""))):
            raise ValueError("Every trigger needs a block to run")
        out = {"id": t["id"], "type": kind, "go": t["go"]}
        if kind == "keyword":
            out["word"] = str(t.get("word", "")).strip()[:60]
            if not out["word"]:
                raise ValueError("A keyword trigger needs a word")
        if kind == "schedule":
            out["at"] = str(t.get("at", "")).strip()
            if out["at"]:
                datetime.time.fromisoformat(out["at"])
            else:
                out["every"] = max(5, number(t.get("every") or 0))
        clean.append(out)
    return clean


# ---------- what the person sends back ----------

def ask_keyboard(ask):
    """The keyboard shown while waiting, or None to keep the menu."""
    kind, rows = ask.get("type", "text"), []
    if kind in ("choice", "multi"):
        choices = ask["choices"].split(", ")
        rows = [[{"text": c} for c in choices[i:i + 2]] for i in range(0, len(choices), 2)]
        if kind == "multi":
            rows.append([{"text": DONE, "style": "success"}])
    elif kind in ("phone", "contact"):
        rows = [[{"text": "📱 Share my number", "request_contact": True}]]
    elif kind == "location":
        rows = [[{"text": "📍 Share my location", "request_location": True}]]
    if ask.get("cancel"):
        rows.append([{"text": CANCEL, "style": "danger"}])
    return {"keyboard": rows, "resize_keyboard": True} if rows else None


def read(ask, message, picked):
    """(answer, None) when the message fits the question, else (None, what to tell them)."""
    kind, text = ask.get("type", "text"), message.get("text", "").strip()
    wrong = None, ask.get("error") or HINTS[kind]
    contact, place = message.get("contact"), message.get("location")
    if kind in ("phone", "contact") and contact:
        own = contact.get("user_id") == message["from"]["id"]  # not somebody else's card
        return (contact["phone_number"], None) if own else wrong
    if kind == "location":
        return (f"{place['latitude']}, {place['longitude']}", None) if place else wrong
    if kind == "file":
        for key in ("document", "photo", "video", "audio", "voice"):
            got = message.get(key)
            if got:
                return f"{key}:{(got[-1] if isinstance(got, list) else got)['file_id']}", None
        return wrong
    if kind == "contact" or not text:
        return wrong
    if kind == "number":
        try:
            return str(number(text.replace(",", ""))), None
        except ValueError:
            return wrong
    if kind == "email":
        return (text, None) if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", text) else wrong
    if kind == "phone":
        return (text, None) if re.fullmatch(r"\+?[\d\s()-]{7,20}", text) else wrong
    if kind == "date":
        for form in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d.%m.%Y"):
            try:
                return datetime.datetime.strptime(text, form).date().isoformat(), None
            except ValueError:
                pass
        return wrong
    choices = ask.get("choices", "").split(", ")
    if kind == "choice":
        return (text, None) if text in choices else wrong
    if kind == "multi":
        if text == DONE and picked:
            return ", ".join(picked), None
        if text in choices:
            if text in picked:
                picked.remove(text)
            else:
                picked.append(text)
            return None, "Chosen: " + (", ".join(picked) or "nothing yet")
        return wrong
    return text[:500], None


# ---------- conditions and requests ----------

def passes(test, facts, member):
    if "tests" in test:
        results = (passes(t, facts, member) for t in test["tests"])
        return any(results) if test.get("any") else all(results)
    kind, op = test["value"], test["op"]
    if kind == "member":
        return member(test["name"], False) == (op == "yes")
    if kind == "admin":
        return member(test["name"], True) == (op == "yes")
    if kind == "date":
        return test["name"] <= datetime.date.today().isoformat() <= test["num"]
    if kind == "id":
        return (str(facts["id"]) == test["num"]) == (op == "=")
    if kind in ("answer", "text", "var"):
        have = str(facts["vars"].get(test["name"], "") if kind == "var" else facts[kind])
        if op == "set":
            return bool(have)
        got, want = have.strip().casefold(), str(test["num"]).casefold()
        if op in ("=", "!="):
            return (got == want) == (op == "=")
        if op == "has":
            return want in got
        try:
            return TESTS[op](float(got), float(want))
        except ValueError:
            return False
    have = facts["random"] if kind == "random" else facts["invites"] if kind == "invites" else facts["values"].get(kind, 0)
    return TESTS[op](have, test["num"])


def fetch(step, words):
    """One HTTP request to a public server. Returns a short piece of its answer."""
    def put(text, encode):
        return re.sub(r"\{\{?(\w+)\}?\}", lambda m: encode(str(words.get(m[1], ""))), text)
    url = put(step["url"], lambda v: quote(v, safe=""))
    host = urlsplit(url).hostname or ""
    for found in socket.getaddrinfo(host, None):
        if not ipaddress.ip_address(found[4][0]).is_global:
            raise OSError("Requests to private addresses are not allowed")
    body = put(step["body"], lambda v: json.dumps(v)[1:-1])
    with requests.request(step["method"], url, data=body.encode() if step["method"] == "POST" else None,
                          headers={"Content-Type": "application/json"}, timeout=8,
                          allow_redirects=False, stream=True) as r:
        r.raise_for_status()
        text = r.raw.read(50000, decode_content=True).decode(errors="replace")
    if step["path"]:  # for example data.price or items.0.name
        found = json.loads(text)
        for part in step["path"].split("."):
            found = found[int(part)] if isinstance(found, list) else found[part]
        text = found if isinstance(found, str) else json.dumps(found)
    return text.strip()[:500]
