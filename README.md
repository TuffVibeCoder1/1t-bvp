<div align="center">

# ⚡ 1TB-VP

### Your server, your bots, your channels, your groups. One panel.

**Install with one line. Run everything from your phone.**

[![Release](https://img.shields.io/github/v/release/TuffVibeCoder1/1t-bvp?color=a78bfa&label=release)](https://github.com/TuffVibeCoder1/1t-bvp/releases/latest)
![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-panel-000000?logo=flask)
![Telegram](https://img.shields.io/badge/Telegram-Bot_API-26A5E4?logo=telegram&logoColor=white)

```bash
bash <(curl -Ls https://raw.githubusercontent.com/TuffVibeCoder1/1t-bvp/main/install.sh)
```

[🚀 Install](#-quick-start) · [⚡ Automation](#-automation) · [👥 Groups](#-groups) · [🧩 Bot Builder](#-bot-builder) · [✨ Features](#-everything-inside) · [🔐 Security](#-security)

<img src="docs/dashboard.jpg" alt="The dashboard: CPU, memory, storage, network and bot health" width="100%">

<br><br>

<img src="docs/phones.jpg" alt="Three phone screens: reacting to a post, group protection, and a drop-down sheet" width="100%">

</div>

---

## 🔥 New in 4.7.0: the first complete release

| | |
|---|---|
| 📦 **One-line install** | Pick your username, password, port and secret web path, get your link |
| ⌨️ **`t-bvp` menu** | Manage the panel from the terminal, even when the website is down |
| ⚡ **Automation page** | Several bots on one channel, and **React now** on any post |
| 🎉 **73 reactions** | Every standard reaction Telegram offers bots |
| 🛡 **Stronger groups** | Disguised-word filter, a punishment per rule, switchable commands |
| 👇 **Better drop-downs** | Big, clear sheets that are easy to tap |
| 🎨 **New theme** | Black, gray and white |

## 🚀 Quick start

Run the line at the top on your server. It installs what is needed, asks four questions and prints your address:

<div align="center">
<img src="docs/terminal.jpg" alt="The installer with its progress bar, and the t-bvp menu" width="100%">
</div>

Then type **`t-bvp`** any time: see your address, change the login, port or web path, start, stop or restart, read logs, update, turn off 2-step codes, log out every browser, save a backup and set the proxy port.

**Secret web path:** with `my-panel`, the panel answers only at `http://SERVER:PORT/my-panel/`. Everything else says *Not found*.

**Already installed?** Update, then run `.venv/bin/python manage.py link` (or `python3 manage.py link`) in the panel's folder to get `t-bvp`.

> ⚠️ Plain HTTP exposes your password and bot tokens, secret path or not. Use HTTPS on a real server.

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
python app.py         # or: sh run.sh, which restarts it after a crash
```

Open `http://YOUR_SERVER_IP:8080` (or your port).

</details>

## ⚡ Automation

**Automation** page: pick a channel, tick your bots, and drive them together.

- **Connect** them all at once (each must already be a channel admin).
- **React now:** tap a recent post or paste its link, then tap an emoji. Remove the reactions just as fast.
- **Automatic reactions:** a random pick from your emojis on every new post.
- **Captions and replies:** text under songs and media, and auto replies. Each post is edited and answered once, however many bots you have.

Your channel decides which emojis are allowed. To get all of them, allow all reactions in its Telegram settings.

<details>
<summary><b>⚙️ One channel at a time, and scheduling</b></summary>

Under **Channels → Automation** you also get text styles (bold, italic, underline, strikethrough, quote, spoiler, code), copying settings between channels, and reactions on old posts. **Bots → Make bots alike** copies between bots.

To schedule, write in the **Post** tab and pick a time in **Schedule**. The panel must be running then, or the post goes out when it next starts.

</details>

## 🧱 Templates Bot

Ready-made bots, no building. Open **Templates Bot**, pick a bot, tap a template, then open the owner link.

| Template | What it does |
|---|---|
| 🎭 Anonymous chat | Pairs strangers, with next, stop and report |
| 💌 Anonymous messages | A personal link for messages without names |
| 📮 Contact / support | People write, you answer by replying |
| 🎵 Music library | You add songs, people search them |
| 🎧 Video to MP3 · ⭕ Round video | Sound out of a video, or a video message |
| 🎙️ Voice ↔ MP3 · 🖼️ Sticker | Convert voice and audio, photo to sticker |
| ⬇️ Downloader | Public Instagram and TikTok links |

Files up to 20 MB can be converted. Instagram and TikTok sometimes refuse server addresses.

## 👥 Groups

Add a bot to your group as an admin with **Delete messages** and **Ban users**, then open **Groups**.

| Tab | What you get |
|---|---|
| 🧰 **Features** | Welcome and goodbye with photo, GIF or video · link buttons · human check · join a channel to talk · announcements · rules · saved replies · thank-you points |
| 🛡 **Protection** | Banned words · block links, forwards, media and long messages · flood and repeat detection · night mode |
| ⌨️ **Commands** | Set each command to everyone, admins only or off |
| ⚠️ **Warnings** | Warn, delete, mute, kick or ban for each rule · ban length · your own messages · warned members |

- **Sneaky spellings are caught:** `f*ck`, `fxck`, `f u c k`, `fuuuck`, `$h1t`. No filter is perfect, and you can switch this off.
- **Admin shortcuts:** `/mute 2h`, `/ban 7d`, `/purge`, `/lock` and more.
- **Words you can use:** `{name}`, `{full_name}`, `{username}`, `{id}`, `{group}`, `{members_amount}`, `{joined_time}`, `{joined_date}`, `{time}`, `{date}`, `{warns}`.

Protection starts off. Nothing is deleted until you turn it on.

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

## ✨ Everything inside

| | |
|---|---|
| 📊 **Live server stats** | CPU, RAM, storage, network, uptime and the panel's own footprint |
| 🤖 **Multi-bot** | Up to 20 bots, each with its own page to pause, message or remove |
| 📢 **Channel control** | Rename, describe, post, manage admins, ban and unban |
| 🗓️ **Scheduling** | Posts, MP3, M4A and voice, now, later or repeating |
| ⚡ **Automation** | Many bots, instant and automatic reactions, captions and replies |
| 👥 **Groups** | Welcome, protection, warnings and commands |
| 🧩 **Bot Builder** | No-code commands, buttons, questions and logic |
| 📋 **Copy settings** | Make several bots or channels behave alike |
| 📊 **Polls and post feed** | Send polls and see new posts |
| ⌨️ **Terminal menu** | `t-bvp` for address, login, port, path and more |
| 🛎️ **Admin-Bot** | Alerts, controls and a terminal in Telegram |
| 🖥️ **Terminal** | A shell on your server, or SSH to another, in the browser |
| 🌐 **Proxy Creator** | Run a Telegram proxy and share its link |
| 💾 **Backup and restore** | Move everything to another server |
| 🔐 **Login protection** | Secret web path, 2-step codes and lockout |
| 🎨 **Themes** | Several looks, one tap |

## 📡 Connect a channel

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Add the bot to your channel as an **admin** with **Post messages** and **Edit messages**, plus any other right you want to use.
3. In the panel, add the token, then connect `@yourchannel`.

<details>
<summary><b>🛎️ Admin-Bot</b></summary>

Create a separate bot, press **Start** in its chat, then add its token and your numeric user ID under **Panel Settings → Telegram Bot**. Send `/menu`. For a terminal, send `/unlock your-panel-password`, then `/sh df -h`, and `/lock` when done. It gives full control of the server. Add your HTTPS panel address there to open the panel as a Telegram app.

</details>

<details>
<summary><b>🌐 Proxy</b></summary>

Open **Proxy Creator**, check the server address, choose a port (2053 by default) and press **Create and start**. Open that port in your firewall. The proxy needs a real public IP and does not work through a web preview URL. The first start downloads [mtg](https://github.com/9seconds/mtg) and checks its checksum. Some free hosts do not allow proxies.

</details>

## 🔐 Security

- A **secret web path** hides the panel from strangers who scan ports. It is not a replacement for HTTPS or a strong password.
- You stay logged in for 30 days after your last visit. **Log out** and **Log out everywhere else** end it sooner.
- Turn on 2-step verification under **Settings**. Locked out? Use option 10 in `t-bvp`.
- The **Terminal** asks for your panel password and gives full control of the server. Use HTTPS and 2-step verification. It uses [xterm.js](https://github.com/xtermjs/xterm.js) (MIT), included in `static/`.
- Backups, `proxy.json`, `config.json`, `bots.json` and `admin.json` hold your secrets and are in `.gitignore`. **Never commit them.** Leaked a token? Send `/revoke` to @BotFather.

## ⬆️ Updates and releases

**Settings → Updates** (or option 9 in `t-bvp`) updates to the latest version, or installs a release from 3.0.0 on. Older releases can be downloaded as a zip. To publish a release, change `VERSION` and merge to `main`.

<details>
<summary><b>Update by hand</b></summary>

Stop the panel (`t-bvp`, option 6, or `Ctrl+C`), then:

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
- Reactions from your bots are not real people. Using many to look popular can get bots or channels restricted by Telegram.
- On Daytona, check `curl https://api.telegram.org` first, and use a port from 3000 to 9999 through the preview URL.

## 🗺️ Roadmap

- [x] Server dashboard
- [x] Bot and channel control
- [x] Visual Bot Builder
- [x] Groups
- [x] Automation page
- [x] One-line installer and terminal menu
- [ ] Plugins you can download into your panel
- [ ] VIP accounts
- [ ] Upload your own Python bot code

---

<div align="center">

**Built for people who like their servers and channels under control.** 🚀

</div>
