<div align="center">

# ⚡ 1TB-VP

### TelegramBotVpsPanel

**Watch your server. Run your bots. Control your channels. One panel.**

![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-panel-000000?logo=flask)
![Telegram](https://img.shields.io/badge/Telegram-Bot_API-26A5E4?logo=telegram&logoColor=white)
![Status](https://img.shields.io/badge/status-early_build-orange)

</div>

---

## ✨ Features

| | |
|---|---|
| 📊 **Live server stats** | CPU, RAM, storage, uptime, and the panel’s own footprint |
| 🔐 **Private login** | Username, password and port, all set over SSH |
| 🤖 **Multi-bot** | Connect up to 20 bots |
| 📢 **Channel control** | Rename, edit the description, post, manage admins, ban and unban |
| 🎲 **Auto reactions** | A random emoji on every new channel post |
| 🎵 **Audio and scheduling** | Send MP3, M4A or voice (OGG) now or at a set time |
| ✍️ **Auto caption** | Adds your own text under each new song or media post |
| 💬 **Auto replies** | Your own message after each new song or media post |
| 📋 **Copy settings** | Make several bots behave alike, or copy one channel’s automation to another |
| 📊 **Polls** | Send a poll to a channel |
| 🛎️ **Admin-Bot** | Control the panel and get alerts from Telegram |
| 🔁 **Repeating posts** | Hourly, daily or weekly |
| 🌐 **Proxy Creator** | Run a Telegram proxy on your server and share its link |
| 💾 **Backup and restore** | Move your bots and settings to another server |
| ⏻ **Restart and stop** | From the Settings page |
| 🔐 **Security** | 2-step codes by Telegram or email, login lockout |
| ⬆️ **Updates** | Update or switch versions from the panel |
| 🖥️ **Terminal** | A shell on your server, or SSH to another, in the browser |
| 👀 **Post feed** | See new posts from connected channels |

## 🚀 Quick start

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

To restart the panel automatically if it crashes, run `sh run.sh` instead of the last line.

Then open `http://YOUR_SERVER_IP:8080` (or the port you chose).

> ⚠️ Plain HTTP exposes your password and bot tokens. Use HTTPS on a real server.

## 🔄 Update

Stop the panel with `Ctrl+C`, then:

```bash
git checkout main
git pull
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

**`Address already in use`?** An old copy is still running. Stop it with `pkill -f run.sh; pkill -f "python.*app.py"`, or pick another port with `python app.py setup`.

## 📡 Connect a channel

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Add the bot to your channel as an **admin**. Allow **Post messages** and **Edit messages**, plus any other right you want to use from the panel.
3. In the panel, add the token, then connect `@yourchannel`.

## ⚙️ Automation

Set these once under **Channels → Automation**. They are saved on your server.

- **Text under songs and media:** added to the caption of each new post, for example `@yourchannel`.
- **Auto replies:** one for songs and voice messages, one for photos, videos, GIFs and files.
- **Reactions:** tap the emojis to use. Your channel must allow them.
- **Styles:** bold, italic, underline, strikethrough, quote, spoiler and code.
- **Copying:** use **Copy these settings** for channels, or **Bots → Make bots alike** for bots.

## 🗓️ Scheduling

Write the message in the **Post** tab, then pick a time in **Schedule**. Attach audio there if you like. The panel must be running at that time, or the post goes out when it next starts.

## 🛎️ Admin-Bot

Create a separate bot, press **Start** in its chat, then add its token and your numeric user ID under **Panel Settings → Telegram Bot**. Send `/menu` for the buttons. Add your HTTPS panel address there to open the panel as a Telegram app.

## 🤖 Bots dashboard

The Bots page shows totals, a card for each bot and a colored tile for each of its parts. Tap **Manage** to open one bot: pause it, turn Builder replies on or off, switch channel reactions, message or block people, or remove it.

## 🧩 Bot Builder

Set up what your bot says, from the panel. Add the bot on the Bots page, then open **Bot Builder**.

- **Workflows:** every command, button and trigger has its own workflow, built from blocks that each do one thing (send a message, ask, if/else, wait, save data and so on). Edit it as a block list (default on phones) or a map you can drag, with a minimap, zoom and search. Blocks from older setups can be split with one tap.
- **Editing many blocks:** select several and move them together, duplicate, or copy a whole section and paste it, even into another bot. Each block can have a description.
- **Keyboard (on the map):** Ctrl+C / V / D / A, Delete, arrows, `+` `-` `0` to zoom and fit, `/` to search.
- **Triggers:** /start, commands, buttons, a keyword, any new message, someone joining or leaving (the bot must be an admin there), a schedule, or a webhook.
- **Questions:** ask for text, a number, email, phone, contact, date, one or many choices, a location or a file. Wrong answers, retries, a time limit and Cancel can each lead somewhere.
- **Actions:** save data, HTTP request (public addresses only), forward, pin, delete, ban, stop.
- **Test:** a pretend chat that runs your unpublished setup. It shows which blocks ran and why, step by step, and lets you change the person’s values. Nothing is sent to Telegram, but **HTTP requests are really made**.
- **Draft and publish:** changes save by themselves as a draft. People only get them after **Publish**.
- **Menus:** make as many button menus as you like, and pick which one a button opens.
- **Chat:** a screen that looks like Telegram. Type inside the message bubble, and tap **+** to add a button. A new button gets its own reply. Tap a button to rename, move or delete it.
- **Math and timer:** under each message: add, take, multiply, divide or set a value, and set a waiting time.
- **Buttons:** blue, green or red, with quick emojis and copy. A button under a message can send a reply, open a link or mini app, copy a text or show a popup.
- **Conditions:** if / else-if / otherwise with AND, OR and groups: saved answers, keyword, user ID, administrator, channel or group member, completed registration, date range, HTTP response, values, invites or luck.
- **Files:** attach a photo, song, video or document to any message.
- **Grow:** invite links with a reward for each new friend, and “join my channel first”.
- **Broadcast:** send one message to everyone who started the bot.
- **Values:** your own currencies, such as coins or points. Each person has their own amount.
- **People:** everyone who messaged the bot, with their values. Telegram does not let a bot list earlier users, so the list starts from when the panel is running.

Tap **Load an example** to try it, tick **Reply to people with this setup**, try it under **Test**, then press **Publish**.

## ⬆️ Updates and releases

**Settings → Updates** updates to the latest version, or installs a release from 3.0.0 on. Older releases can be downloaded as a zip. To publish a new release, change the number in `VERSION` and merge to `main`.

## 🔐 Security

You stay logged in for 30 days after your last visit, including after restarts and updates. **Log out** and **Log out everywhere else** end it sooner.

Turn on 2-step verification under **Settings**. Locked out? Run `python app.py 2fa-off` on the server.

## 🖥️ Terminal

Open **Terminal** and enter your panel password. It gives full control of the server, so use the panel over HTTPS and turn on 2-step verification. It uses [xterm.js](https://github.com/xtermjs/xterm.js) (MIT), included in `static/`.

## 🌐 Proxy

Open **Proxy Creator**, check the server address, choose a port (2053 by default) and press **Create and start**. Open that port in your firewall. The proxy needs a real public IP and does not work through a web preview URL. The first start downloads [mtg](https://github.com/9seconds/mtg) and checks its checksum.

## 🧪 Testing on Daytona

- Check Telegram access first: `curl https://api.telegram.org`. Some account tiers block it.
- Use a port from 3000 to 9999 and open it through the sandbox’s preview URL.

## 🗺️ Roadmap

- [x] Server dashboard
- [x] Bot and channel control
- [ ] VIP accounts (reactions and post feed as VIP perks)
- [ ] Upload your own Python bot code

## 🛡️ Security

Backups, `proxy.json`, `config.json`, `bots.json` and `admin.json` hold your secrets and are listed in `.gitignore`. **Never commit them.** Leaked a token? Send `/revoke` to @BotFather.

## ⚙️ Good to know

- Bots can list channel admins and the member count, not every subscriber.
- The post feed starts when the panel starts and clears on restart.
- Run each bot token in one place only.
- Bots cannot add to a post’s view count.

---

<div align="center">

**Built for people who like their servers and channels under control.** 🚀

</div>
