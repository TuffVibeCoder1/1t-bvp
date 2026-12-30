"""Automation: several of your bots working on one channel, and reacting to a post right now."""
import re, time

from flask import jsonify, request, send_file

core = None


def init(c):
    global core
    core = c
    c.app.add_url_rule("/api/automation", view_func=api, methods=["GET", "POST"], endpoint="automation_api")
    c.app.add_url_rule("/automation.js", view_func=lambda: send_file(c.BASE / "automation.js"), endpoint="automation_js")


def channels():
    """Every connected channel, with the bots that have it."""
    out = {}
    for bot_id, bot in core.bots.items():
        for chat, c in bot["channels"].items():
            entry = out.setdefault(chat, {"chat": chat, "title": c.get("title", chat), "bots": []})
            entry["bots"].append(bot_id)
    return list(out.values())


def post_number(text, chat, username):
    """The post's number from “123” or its link; the link must belong to the chosen channel."""
    text = text.strip().split("?")[0].rstrip("/")
    if text.isdecimal():
        return int(text)
    found = re.fullmatch(r"(?:https?://)?t\.me/(?:c/(\d+)|(\w+))/(?:\d+/)?(\d+)", text)
    if not found:
        raise ValueError("Paste the post’s link or its number")
    if (found[1] and "-100" + found[1] != chat) or (found[2] and found[2].lower() != (username or "").lower()):
        raise ValueError("That link is from another channel")
    return int(found[3])


def overview(chat):
    """Recent posts and the reactions this channel allows."""
    posts, allowed = {}, None
    for bot_id, bot in list(core.bots.items()):
        if chat in bot["channels"]:
            for item in list(core.posts.get((bot_id, chat), [])):
                posts.setdefault(item["id"], {"id": item["id"], "text": item["text"][:80]})
    for bot in list(core.bots.values()):
        if chat in bot["channels"]:
            try:
                found = core.tg(bot["token"], "getChat", chat_id=chat).get("available_reactions")
            except RuntimeError:
                continue
            if found is not None:
                allowed = [x["emoji"].replace("\ufe0f", "") for x in found if x["type"] == "emoji"]
            break
    return {"posts": sorted(posts.values(), key=lambda p: -p["id"])[:8], "allowed": allowed}


def emojis_from(value):
    return [e for e in core.ALLOWED if e in str(value).replace("\ufe0f", "").split()]


def one(bot, chat, d):
    """Do the chosen thing with one bot; raises with the reason when it cannot."""
    kind, token = d["kind"], bot["token"]
    if kind == "connect":
        found = core.tg(token, "getChat", chat_id=chat)
        if found.get("type") != "channel":
            raise ValueError("That is not a channel")
        me = core.tg(token, "getMe")
        member = core.tg(token, "getChatMember", chat_id=found["id"], user_id=me["id"])
        if member["status"] not in ("administrator", "creator"):
            raise ValueError("Add this bot to the channel as an admin first")
        with core.lock:
            new = bot["channels"].setdefault(str(found["id"]), {})
            core.apply_settings(new, core.settings_of(new) or bot.get("defaults", {}))
            new["title"] = found.get("title", chat)
            core.save(core.BOTS, core.bots)
        return str(found["id"])
    if chat not in bot["channels"]:
        raise ValueError("Not connected to this channel yet")
    if kind == "react":
        reaction = [{"type": "emoji", "emoji": e} for e in emojis_from(d.get("emoji", ""))[:1]]
        core.tg(token, "setMessageReaction", chat_id=chat, message_id=d["number"], reaction=reaction)
    else:
        with core.lock:
            channel = bot["channels"][chat]
            if kind == "auto":
                channel["react"] = bool(d.get("on"))
                if d.get("on"):
                    channel["emojis"] = d["chosen"]
            else:  # texts: the bots share posts out, so each post is answered once
                channel.update({k: str(d.get(k, "")).strip() for k in ("signature", "reply_audio", "reply_media")})
            core.save(core.BOTS, core.bots)


def api():
    if request.method == "GET":
        chat = request.args.get("chat", "")
        with core.lock:
            found = channels()
            bots = [{"id": i, "name": b["name"], "paused": bool(b.get("paused")),
                     "settings": b["channels"].get(chat)} for i, b in core.bots.items()]
        return jsonify(channels=found, bots=bots, **overview(chat))
    d = request.get_json(silent=True) or {}
    kind, chat = d.get("kind"), str(d.get("chat", "")).strip()
    chosen = [core.bots[i] for i in d.get("bots", []) if i in core.bots]
    if kind not in ("connect", "react", "auto", "texts"):
        return jsonify(error="Unknown action"), 400
    if not chosen:
        return jsonify(error="Choose at least one bot"), 400
    if not chat:
        return jsonify(error="Choose a channel"), 400
    if kind == "auto":
        d["chosen"] = emojis_from(d.get("emojis", ""))
        if d.get("on") and not d["chosen"]:
            return jsonify(error="Choose at least one emoji"), 400
    if kind == "texts" and (len(str(d.get("signature", ""))) > 1024
                            or max(len(str(d.get(k, ""))) for k in ("reply_audio", "reply_media")) > 4096):
        return jsonify(error="That text is too long"), 400
    if kind == "react":
        try:
            username = None
            if "t.me/" in str(d.get("post", "")):
                holder = next((b for b in chosen if chat in b["channels"]), chosen[0])
                username = core.tg(holder["token"], "getChat", chat_id=chat).get("username")
            d["number"] = post_number(str(d.get("post", "")), chat, username)
        except (ValueError, RuntimeError) as e:
            return jsonify(error=str(e)), 400
    done, failed, found = 0, [], ""
    for bot in chosen:
        try:
            if bot.get("paused") and kind == "react":
                raise ValueError("This bot is paused")
            found = one(bot, chat, d) or found
            done += 1
        except (ValueError, RuntimeError) as e:
            failed.append(f"{bot['name']}: {e}")
        if kind == "react":
            time.sleep(0.2)  # Telegram dislikes a burst
    core.log.info("Automation: %s on %s by %s bots, %s failed", kind, chat, done, len(failed))
    return jsonify(ok=True, done=done, failed=failed, chat=found)
