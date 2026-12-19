# Astroneth Hosting Bot - Setup (Bangla)

## Agei security
- Purono file-e Bot Token ar Firebase private key hardcode chilo. BotFather theke token REVOKE kore notun token nao, Firebase Console theke purono service-account key delete kore notun key banao. Purono gula ar use koro na.
- Ei cleaned bot.py-te secret nai. Secret shudhu environment variable-e rakho, chat/GitHub-e dio na.
- Ei bot user-er upload kora Python code run kore. Tai nijer personal PC/main server-e chalio na. Alada VPS/container use koro, regular backup rakho.

## VPS (Ubuntu) - recommended
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip
mkdir -p ~/hosting-bot && cd ~/hosting-bot
# bot.py, requirements.txt upload koro
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env   # notun BOT_TOKEN, OWNER_ID, ADMIN_ID boshao
set -a; source .env; set +a
python bot.py
```
Telegram-e bot khule /start dao. Log-e "Logged in as @..." ashle setup thik ache.

## 24/7 systemd
`/etc/systemd/system/hosting-bot.service` banao (path/user nijer moto bodlao):
```ini
[Unit]
Description=Astroneth Hosting Bot
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/hosting-bot
EnvironmentFile=/home/ubuntu/hosting-bot/.env
ExecStart=/home/ubuntu/hosting-bot/.venv/bin/python bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now hosting-bot
sudo systemctl status hosting-bot
journalctl -u hosting-bot -f
```

## Render/Railway
- Start command: `python bot.py`
- Environment variables-e BOT_TOKEN, OWNER_ID, ADMIN_ID, YOUR_USERNAME, UPDATES_CHANNEL boshao.
- SQLite ar uploaded bot file thakbe `inf/` folder-e. Persistent disk/volume na thakle restart-e data hariye jete pare, tai VPS ba persistent volume use koro.
- FIREBASE_KEY_JSON optional; use korle notun service-account JSON puro ta ek line/env value hishebe boshao.

## Check list
1. Notun token diye bot /start hocche ki?
2. OWNER_ID/ADMIN_ID tomar nijer Telegram ID ki?
3. Test ZIP upload kore start/stop/log kaj kore ki?
4. Server restart diye bot auto-start hocche ki?
