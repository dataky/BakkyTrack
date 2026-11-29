# 📊 BakkyTrack - Ultimate Rocket League Companion Suite

[English](../README.md) · **Deutsch** · [Français](README.fr.md) · [Übersetzungsleitfaden](TRANSLATIONS.md)

**BakkyTrack** ist eine umfassende Sammlung von Tools und Automatisierungen für Rocket League unter Windows, entwickelt in Python (PyQt6). Sie richtet sich gleichermaßen an ambitionierte Wettkampfspieler und Streamer und bietet fortgeschrittene Funktionen auf BakkesMod-Niveau, ohne die Leistung deines PCs zu beeinträchtigen.

Über die Titelleiste kannst du zwischen einem hellen und einem dunklen Design wählen. Bei einer Neuinstallation ist das helle Design voreingestellt.

Im Sprachmenü der Titelleiste kannst du sofort zwischen Englisch, Deutsch, Französisch und der Systemsprache wechseln. Bei einer Neuinstallation übernimmt BakkyTrack die Systemsprache, sofern sie unterstützt wird. Ansonsten erscheint die Oberfläche auf Englisch.

---

## ✨ Hauptfunktionen

### Entwicklerkonten in einem Match erkennen

Trage unter **Einstellungen → Entwicklererkennung** pro Zeile eine verifizierte Entwicklerkonto-ID ein, zum Beispiel `Epic|ID|0 ; Name`.
Im Spieler-Overlay (**F7**) kannst du per Rechtsklick auf einen Spieler dessen `PrimaryId` kopieren. Prüfe die Identität des Kontos, bevor du es hinzufügst. Ein Benutzername allein reicht dazu nicht aus. Tritt ein eingetragenes Konto deinem Match bei, zeigt BakkyTrack neben dem Namen `BEKANNTER ENTWICKLER` an und spielt einmal einen Hinweiston ab. Den Ton kannst du unter **Einstellungen → Töne** einstellen. Ohne ausgewählte Datei ertönt der Windows-Hinweiston.

Die lokale StatsAPI liefert weder den Titel „Developer“ noch den allgemeinen Onlinestatus der Konten. „Onlinestatus unbekannt“ bedeutet, dass das Konto gerade nicht in deinem Match ist. Es kann trotzdem online sein.

### 🎮 1. Scoreboard-Overlay im Spiel (TAB-Taste)
* **Live-MMR** — Zeigt die aktuelle MMR jedes Spielers direkt neben dessen Namen auf dem Scoreboard des Spiels an, solange du `TAB` gedrückt hältst.
* **MMR-Bestwert** — Zeigt zusätzlich die höchste MMR jedes Spielers an, zum Beispiel `Bestwert [1520]`. So kannst du das tatsächliche Niveau deiner Gegner sofort einschätzen.
* **Intelligente, dynamische Positionierung** — Der Text passt sich automatisch an deine Bildschirmauflösung an (1080p, 1440p, 4K, 21:9) und sitzt genau auf den blauen und orangefarbenen Zeilen der Rocket-League-Oberfläche.
* **Rang- und Playlist-Symbole** — Ansprechende Abzeichen zeigen Rang und Playlist auf einen Blick.

### 🕵️ 2. Smurf-Erkennung & Lobby-Overlay
* **Rangabhängige Smurf-Warnung** — Unser Algorithmus analysiert Spielerprofile in Echtzeit und berücksichtigt dabei den Rang:
  - **Champion und höher** — Weniger als **250 Siege** ODER TRN Score **< 150.000**.
  - **Diamant und Platin** — Weniger als **120 Siege** ODER TRN Score **< 80.000**.
  Treffen die Kriterien für einen Smurf-Verdacht zu, erscheint neben dem Namen die Warnung **`⚠️ Smurf?`**.
* **Spieler-Overlay (F7-Taste)** — Ein schwebendes Overlay in Milchglasoptik listet alle Spieler deines aktuellen Matches nach Team auf.
* **Schnellzugriff aufs Profil** — Klicke auf einen Namen in der Liste, um das vollständige Statistikprofil auf `tracker.network` direkt in deinem Standardbrowser zu öffnen.

### 🖥️ 3. Schwebende, anpassbare Desktop-Overlays
* **Mehrere Designs** — Wähle den gewünschten Stil per Doppelklick auf das Overlay:
  - **Scoreboard** — Zweifarbiges Blau-gegen-Orange-Design im Rocket-League-Stil mit mittiger Leiste.
  - **Glassmorphism** — Moderne Milchglasoptik mit 3D-Reflexionen und einer dynamischen Siegesquotenleiste.
  - **HUD** — Militärtaktischer Stil mit grünen CRT-Scanlines.
  - **Vivid** — Moderne Farbblöcke mit besonders kräftigen Farben.
  - **Compact** — Eine schlichte, flüssig scrollende Zeile.
  - **Harmony** — Helle Karte mit Rang, MMR, Siegen, Niederlagen und Siegesquote.
  - **Focus** — Kompakte dunkle Leiste für eine Ecke deines Bildschirms.
  - **Orbit** — Rundes Zifferblatt mit einem Ring für die Siegesquote.
* **Controller-Overlay** — Zeigt Xbox- oder PlayStation-Controllereingaben in Echtzeit an, wahlweise transparent oder mit Hintergrund. Ideal für Streams oder Training.
* **Overlay für die Ballgeschwindigkeit** — Zeigt beim Training oder im Match die genaue Ballgeschwindigkeit in km/h in Echtzeit an.
* **Positionen speichern** — Alle Overlays merken sich beim Neustart der App ihre genaue Bildschirmposition!

### 🔊 4. Ereignisgesteuertes Soundpad & Streamer-Modus
Die App wertet die Spieldaten aus, um bei den Höhepunkten eines Matches eigene Sounds im `.wav`- oder `.mp3`-Format abzuspielen:
- Eigene Tore / Gegentore
- Paraden / epische Paraden
- Erlittene / verursachte Demolitions
- Lattentreffer (*Crossbar*)
- **Intelligenter Streamer-Modus** — Bei einem Tor wird der System- oder Musikton automatisch leiser gestellt oder stummgeschaltet, um Urheberrechtsprobleme im Stream zu vermeiden.

### ⚡ 5. Automatisierungen & Makros
* **Auto-GG** — Tippt und sendet deine eigene Nachricht, etwa `gg`, genau in dem Moment, in dem das Match endet.
* **Auto-Queue** — Startet automatisch die Suche nach einem neuen Match, um die Wartezeit möglichst kurz zu halten.
* **Auto-Skip Replays** — Drückt automatisch die Taste zum Überspringen einer Torwiederholung, sobald diese beginnt.
* **Auto-Freeplay** — Schickt dich nach Matchende automatisch ins Freie Spiel.

### 🌐 6. Lokaler HTTP- und SSE-API-Server (Browserquelle)
BakkyTrack enthält einen kleinen HTTP-Server auf Port **8000**, der im Hintergrund läuft:
- **SSE-Stream (`/events`)** — Sendet Statistik-Updates in Echtzeit (Server-Sent Events) an externe Webseiten oder OBS-Browserquellen.
- **REST-API (`/stats`)** — Liefert die vollständigen Daten deiner Session als JSON.

### 💾 7. Lokaler SQLite-Verlauf
* Speichert jedes Match in einer sicheren lokalen `SQLite`-Datenbank, damit du alle deine Spielsessions zuverlässig nachvollziehen kannst.
* Die fünf letzten Matches erscheinen unter **Statistik → Letzte Matches** mit Spielstand und MMR-Änderung. **CSV exportieren** speichert den gesamten Verlauf in einem Format, das Excel oder LibreOffice lesen kann.

---

## 🚀 Installation & Start

### 1. Voraussetzungen
Du brauchst **Python 3.11+**. Installiere die benötigten Abhängigkeiten im Terminal:
```bash
pip install PyQt6 pygame pyautogui requests obsws-python pyyaml
```

### 2. Start
```bash
python main.py
```

---

## ⚙️ Schnelle Einrichtung

1. **Benutzername** — Gib unter `Optionen` deine Plattform (Epic, Steam usw.) und deinen exakten Benutzernamen ein.
2. **Spiel starten** — Starte Rocket League. BakkyTrack erkennt das Spiel automatisch und beginnt mit der Aufzeichnung.
3. **Discord-Webhook** — Aktiviere unter `Optionen` „Matchergebnisse an Discord senden“ und füge deinen Discord-Webhook-Link ein, um automatische Matchzusammenfassungen zu erhalten.
4. **OBS-Szenenwechsel** — Richte OBS WebSocket (Host, Port und Passwort) ein, damit die App zwischen der Szene im Spiel (`In-Game`) und der Lobby (`Lobby`) wechselt.

## Hinweis zur Übersetzung

Die englische Übersetzung wurde mit Unterstützung von ChatGPT auf Grundlage des französischen Originals erstellt. Die deutsche Fassung ist ein KI-unterstützter Entwurf auf Basis der englischen Version und wartet auf eine menschliche Prüfung. Beide Übersetzungen können Ungenauigkeiten oder unbeabsichtigte Bedeutungsunterschiede enthalten. Korrekturen von Muttersprachlern sind willkommen.
