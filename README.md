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
| 👀 **Post feed** | See new posts from connected channels |

## 🚀 Quick start

```bash
git clone https://github.com/YOUR_NAME/1tb-vp.git
cd 1tb-vp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py setup   # choose username, password, port
python app.py
```

Then open `http://YOUR_SERVER_IP:8080` (or the port you chose).

> ⚠️ Plain HTTP exposes your password and bot tokens. Use HTTPS on a real server.

## 📡 Connect a channel

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Add the bot to your channel as an **admin**.
3. In the panel, add the token, then connect `@yourchannel`.

## 🧪 Testing on Daytona

- Check Telegram access first: `curl https://api.telegram.org`. Some account tiers block it.
- Use a port from 3000 to 9999 and open it through the sandbox’s preview URL.

## 🗺️ Roadmap

- [x] Server dashboard
- [x] Bot and channel control
- [ ] VIP accounts (reactions and post feed as VIP perks)
- [ ] Upload your own Python bot code

## 🛡️ Security

`config.json` and `bots.json` hold your secrets and are listed in `.gitignore`. **Never commit them.** Leaked a token? Send `/revoke` to @BotFather.

## ⚙️ Good to know

- Bots can list channel admins and the member count, not every subscriber.
- The post feed starts when the panel starts and clears on restart.
- Run each bot token in one place only.

---

<div align="center">

**Built for people who like their servers and channels under control.** 🚀

</div>
