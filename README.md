# 📊 BakkyTrack - Ultimate Rocket League Companion Suite

**English** · [Deutsch](docs/README.de.md) · [Français](docs/README.fr.md) · [Translation guide](docs/TRANSLATIONS.md)

**BakkyTrack** is a comprehensive toolkit and automation suite built in Python (PyQt6) for Rocket League on Windows. Designed for both dedicated competitive players and streamers, it offers advanced features worthy of BakkesMod without compromising your PC's performance.

The interface offers light and dark themes, selectable from the title bar. New installations start with the light theme.

The title-bar language menu lets you switch immediately between English, German, French, and the system default. New installations follow the system language when supported and fall back to English otherwise.

---

## ✨ Major Features

### Detecting developer accounts in a match

Under **Settings → Developer Detection**, add one verified developer account ID per line, for example `Epic|id|0 ; name`.
In the player overlay (**F7**), right-click a player to copy their `PrimaryId`. Verify the account's identity before adding it. A username alone is insufficient. When a registered account joins your match, BakkyTrack displays `KNOWN DEV` next to their name and plays an alert once. You can customize the sound under **Settings → Sounds**. If you select no file, BakkyTrack uses the Windows alert sound.

The local StatsAPI provides neither the “Developer” title nor the accounts' global presence. “Online status unknown” means the account is absent from your current match. It could still be online.

### 🎮 1. In-Game Scoreboard Overlay (TAB Key)
* **Live MMR** — Displays each player's current MMR directly next to their name on the game's native scoreboard when you hold down `TAB`.
* **Peak Tracking** — Also displays each player's highest MMR, such as `Peak [1520]`, so you can quickly assess your opponents' actual level.
* **Smart, Dynamic Positioning** — Text position automatically adapts to your screen resolution (1080p, 1440p, 4K, 21:9) and lines up precisely with the blue and orange rows in the Rocket League interface.
* **Rank and Playlist Icons** — Displays attractive rank and playlist badges so you can identify each player's status at a glance.

### 🕵️ 2. Anti-Smurf Detection & Lobby Overlay
* **Multi-tier smurf alerts** — Our algorithm analyzes player profiles in real time and adapts to their rank:
  - **Champion and above** — Fewer than **250 wins** OR TRN Score **< 150,000**.
  - **Diamond and Platinum** — Fewer than **120 wins** OR TRN Score **< 80,000**.
  When these criteria indicate a possible smurf, the app displays a **`⚠️ Smurf?`** warning next to the player's name.
* **Player Overlay (F7 Key)** — A floating frosted-glass overlay lists everyone currently in your match, grouped by team.
* **Quick Profile Link** — Click a player's name to open their full stats profile on `tracker.network` in your default browser.

### 🖥️ 3. Customizable Floating Desktop Overlays
* **Multiple Themes** — Double-click the overlay to choose a visual style:
  - **Scoreboard** — A two-tone blue-versus-orange Rocket League design with a center bar.
  - **Glassmorphism** — Modern frosted glass with 3D reflections and a dynamic win rate bar.
  - **HUD** — Military tactical style with green CRT scanlines.
  - **Vivid** — Modern, highly saturated color blocks.
  - **Compact** — A clean, smoothly scrolling line.
  - **Harmony** — A light card with rank, MMR, wins, losses, and win rate.
  - **Focus** — A compact dark strip for a corner of your screen.
  - **Orbit** — A circular dial with a win rate ring.
* **Controller Overlay** — Shows your Xbox or PlayStation controller inputs in real time with a transparent or solid background. Ideal for streaming or training.
* **Ball Speed Overlay** — Displays the ball's exact speed in km/h in real time during training or matches.
* **Position Saving** — All overlays remember their exact on-screen positions when the application restarts!

### 🔊 4. Event Soundpad & Streamer Mode
The application analyzes game data traffic to trigger custom sounds (in `.wav` or `.mp3` format) at match highlights:
- Goals you score / goals you concede
- Saves / epic saves
- Demolitions received / demolitions dealt
- Shots off the crossbar (*Crossbar*)
- **Smart Streamer Mode** — Automatically lowers or mutes system or music audio when a goal is scored to help avoid copyright issues on your streams.

### ⚡ 5. Automation & Macros
* **Auto-GG** — Instantly types and sends your custom message, such as `gg`, the moment the match ends.
* **Auto-Queue** — Automatically starts another match search to keep waiting time to a minimum.
* **Auto-Skip Replays** — Automatically presses the key to skip goal replays as soon as they start.
* **Auto-Freeplay** — Automatically sends you into Free Play at the end of a match.

### 🌐 6. Local HTTP & SSE API Server (Web Source)
BakkyTrack includes a small HTTP server on port **8000** that runs in the background:
- **SSE Stream (`/events`)** — Sends live statistics updates (Server-Sent Events) to third-party web pages or OBS browser sources.
- **REST API (`/stats`)** — Returns a complete JSON payload of your session data.

### 💾 7. Local SQLite History
* Records each match in a secure local `SQLite` database to keep a reliable record of all your gaming sessions.
* The five most recent matches appear under **Statistics → Recent Matches** with the score and MMR change. **Export CSV** saves the entire history in a format Excel or LibreOffice can read.

---

## 🚀 Installation & Startup

### 1. Prerequisites
You need **Python 3.11+**. Install the required dependencies in your terminal:
```bash
pip install PyQt6 pygame pyautogui requests obsws-python pyyaml
```

### 2. Startup
```bash
python main.py
```

---

## ⚙️ Quick Configuration

1. **Username** — Under `Options`, enter your platform (Epic, Steam, etc.) and exact username.
2. **Start the game** — Launch Rocket League. BakkyTrack detects the game automatically and starts tracking.
3. **Discord Webhook** — Under `Options`, check “Send match results to Discord” and paste your Discord webhook link to receive automatic match summaries.
4. **OBS Scene Switching** — Configure OBS WebSocket (host, port, and password) to switch scenes between in-game (`In-Game`) and lobby (`Lobby`) phases.

## Translation note

The English translation was created with the assistance of ChatGPT based on the original French content. The German translation is an AI-assisted draft derived from the English version and is pending human review. Both translations may contain inaccuracies or unintended differences in meaning. Corrections from native speakers are welcome.
