<div align="center">

# ⚡ 1TB-VP

### Your server, your bots, your channels. One panel.

**Build Telegram bots block by block, run your channels and watch your server, even from your phone.**

[![Release](https://img.shields.io/github/v/release/TuffVibeCoder1/1t-bvp?color=a78bfa&label=release)](https://github.com/TuffVibeCoder1/1t-bvp/releases/latest)
![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-panel-000000?logo=flask)
![Telegram](https://img.shields.io/badge/Telegram-Bot_API-26A5E4?logo=telegram&logoColor=white)

[🚀 Quick start](#-quick-start) · [🧩 Bot Builder](#-bot-builder) · [✨ Features](#-everything-inside) · [🔐 Security](#-security) · [⬆️ Updates](#️-updates-and-releases)

<img src="docs/dashboard.jpg" alt="The dashboard: CPU, memory, storage, network and bot health" width="100%">

</div>

---

## 🔥 New in 4.5.0

- **A workflow for every command and button**, built from blocks that each do one thing.
- **Ask anything:** text, email, phone, date, choices, location or a file, with checks, retries and time limits.
- **Real logic:** if / else-if / otherwise with AND, OR and groups.
- **Triggers:** keywords, joins, leaves, schedules and webhooks.
- **Test studio:** try your bot in a pretend chat and watch which blocks run.
- **Drafts:** changes save by themselves and go live only when you press **Publish**.
- **Grow and broadcast:** files, invite rewards, a join gate and messages to everyone.
- **New dashboards** for the server and your bots, and logins that last 30 days.
- **Telegram terminal** in the Admin-Bot, locked behind your panel password.

## 🧩 Bot Builder

No code. Pick a command, add blocks, publish.

<div align="center">
<img src="docs/bot-builder.jpg" alt="Three phone screens: the list of workflows, the blocks of /register, and the test chat" width="100%">
</div>

```mermaid
flowchart LR
    A([/register]) --> B[❓ Ask name] --> C[❓ Ask email] --> D[❓ Ask phone]
    D --> E[💾 Save data] --> F[✉️ Welcome] --> G[🔔 Notify me]
```

| Group | Blocks |
|---|---|
| **Messages** | Send message · Photo, video or file · Ask a question · Button menu |
| **Logic** | If / Else · Random split · Wait · Stop |
| **Data** | Save data · Coins and points · HTTP request |
| **Actions** | Notify me · Forward · Pin · Delete · Ban |

Also inside:

- **Block list** (default on phones) or a **draggable map** with minimap, zoom and search.
- **Select, duplicate, copy and paste** blocks, even between bots.
- **Menus and buttons** in blue, green or red: reply, open a link or mini app, copy text or show a popup.
- **Your own currencies**, invite rewards, "join my channel first" and broadcasts.

Tap **Load an example**, tick **Reply to people with this setup**, try it under **Test**, then **Publish**.

> The Test tab sends nothing to Telegram, but **HTTP requests are really made**. Join and leave triggers need the bot to be an admin.

<details>
<summary><b>Map keyboard shortcuts</b></summary>

`Ctrl+C` copy · `Ctrl+V` paste · `Ctrl+D` duplicate · `Ctrl+A` select all · `Delete` remove · arrows move · `+` `-` zoom · `0` fit · `/` search

</details>

> The **Workflow** tab is still being built and is locked for now; the Chat tab is open to everyone.

## 👥 Groups

Add a bot to your group as an admin with **Delete messages** and **Ban users**. Open **Groups** in the panel:

- **Features:** welcome and goodbye with photo, GIF or video, link buttons, a human check, "join our channel to talk", repeating announcements, rules, saved replies and admin tools.
- **Community:** thank-you points, ranks, away notices and dice.
- **Words you can use:** `{name}`, `{full_name}`, `{username}`, `{id}`, `{group}`, `{members_amount}`, `{joined_time}`, `{joined_date}`, `{time}`, `{date}`, `{warns}`.
- **Protection:** banned words, blocking links, forwards, media types, long messages, flood and repeat detection, and night mode.
- **Warnings:** mute, remove or ban after a set number, with a list of warned members and recent actions.

Everything starts off. Nothing happens in a group until you turn it on.

## ✨ Everything inside

| | |
|---|---|
| 📊 **Live server stats** | CPU, RAM, storage, network, uptime and the panel's own footprint |
| 🤖 **Multi-bot** | Up to 20 bots, each with its own page to pause, message or remove |
| 📢 **Channel control** | Rename, describe, post, manage admins, ban and unban |
| 🗓️ **Scheduling** | Posts, MP3, M4A and voice, now, later or repeating |
| ✨ **Automation** | Auto reactions, captions and replies under new songs and media |
| 📋 **Copy settings** | Make several bots or channels behave alike |
| 📊 **Polls and post feed** | Send polls and see new posts |
| 🛎️ **Admin-Bot** | Alerts, controls and a terminal in Telegram |
| 🖥️ **Terminal** | A shell on your server, or SSH to another, in the browser |
| 🌐 **Proxy Creator** | Run a Telegram proxy and share its link |
| 💾 **Backup and restore** | Move everything to another server |
| 🔐 **Login protection** | 2-step codes and lockout |
| 🎨 **Themes** | Several looks, one tap |

## 🚀 Quick start

One line. It asks for your username, password, port and web path, then gives you the link:

```bash
bash <(curl -Ls https://raw.githubusercontent.com/TuffVibeCoder1/1t-bvp/main/install.sh)
```

Afterwards, type `t-bvp` in the terminal for the menu: address, login, port, web path, start and stop, logs, updates and backup.

Already installed? Update, then run `.venv/bin/python manage.py link` inside the panel's folder to get `t-bvp`.

<details>
<summary><b>Install by hand</b></summary>

```bash
apt update && apt install -y git python3 python3-venv
git clone https://github.com/TuffVibeCoder1/1t-bvp.git
cd 1t-bvp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py setup   # choose username, password, port
python app.py
```

</details>

Open `http://YOUR_SERVER_IP:8080` (or your port). Use `sh run.sh` instead of the last line to restart the panel if it crashes.

> ⚠️ Plain HTTP exposes your password and bot tokens. Use HTTPS on a real server.

## 📡 Connect a channel

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Add the bot to your channel as an **admin** with **Post messages** and **Edit messages**, plus any other right you want to use.
3. In the panel, add the token, then connect `@yourchannel`.

<details>
<summary><b>⚙️ Automation and scheduling</b></summary>

Set these under **Channels → Automation**:

- **Text under songs and media**, for example `@yourchannel`.
- **Auto replies:** one for songs and voice, one for photos, videos, GIFs and files.
- **Reactions:** tap the emojis to use. Your channel must allow them.
- **Styles:** bold, italic, underline, strikethrough, quote, spoiler and code.
- **Copying:** **Copy these settings** for channels, **Bots → Make bots alike** for bots.

To schedule, write in the **Post** tab and pick a time in **Schedule**. The panel must be running then, or the post goes out when it next starts.

</details>

<details>
<summary><b>🛎️ Admin-Bot</b></summary>

Create a separate bot, press **Start** in its chat, then add its token and your numeric user ID under **Panel Settings → Telegram Bot**. Send `/menu`. For a terminal, send `/unlock your-panel-password`, then `/sh df -h`, and `/lock` when done. It gives full control of the server. Add your HTTPS panel address there to open the panel as a Telegram app.

</details>

<details>
<summary><b>🌐 Proxy</b></summary>

Open **Proxy Creator**, check the server address, choose a port (2053 by default) and press **Create and start**. Open that port in your firewall. The proxy needs a real public IP and does not work through a web preview URL. The first start downloads [mtg](https://github.com/9seconds/mtg) and checks its checksum. Some free hosts do not allow proxies.

</details>

## 🔐 Security

- You stay logged in for 30 days after your last visit. **Log out** and **Log out everywhere else** end it sooner.
- Turn on 2-step verification under **Settings**. Locked out? Run `python app.py 2fa-off` on the server.
- The **Terminal** asks for your panel password and gives full control of the server. Use HTTPS and 2-step verification. It uses [xterm.js](https://github.com/xtermjs/xterm.js) (MIT), included in `static/`.
- Backups, `proxy.json`, `config.json`, `bots.json` and `admin.json` hold your secrets and are in `.gitignore`. **Never commit them.** Leaked a token? Send `/revoke` to @BotFather.

## ⬆️ Updates and releases

**Settings → Updates** updates to the latest version, or installs a release from 3.0.0 on. Older releases can be downloaded as a zip. To publish a release, change `VERSION` and merge to `main`.

<details>
<summary><b>Update by hand</b></summary>

Stop the panel with `Ctrl+C`, then:

```bash
git checkout main
git pull
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

**`Address already in use`?** Stop the old copy with `pkill -f run.sh; pkill -f "python.*app.py"`, or pick another port with `python app.py setup`.

</details>

## ⚙️ Good to know

- Bots can list channel admins and the member count, not every subscriber.
- The list of people and the post feed start when the panel is running. The feed clears on restart.
- Run each bot token in one place only.
- Bots cannot add to a post's view count.
- On Daytona, check `curl https://api.telegram.org` first, and use a port from 3000 to 9999 through the preview URL.

## 🗺️ Roadmap

- [x] Server dashboard
- [x] Bot and channel control
- [x] Visual Bot Builder
- [ ] VIP accounts
- [ ] Upload your own Python bot code

---

<div align="center">

**Built for people who like their servers and channels under control.** 🚀

</div>
