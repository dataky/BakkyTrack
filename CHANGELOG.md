# Changelog

All notable changes to BakkyTrack are documented in this file.

## Unreleased

- Added immediate English, German and French language switching with system-language detection and English fallback.
- Localized desktop and browser overlays and added Qt catalog tooling and multilingual Windows setup.
- The README translations preserve the original author's content and intended meaning without unrelated editorial or functional changes.

## [2.5.8] — 2026-10-13

- Départ d'un match sans gagnant confirmé par le jeu : le score au moment du départ décide. Mené = victoire, derrière = défaite, égalité = rien n'est compté.
- Un gagnant confirmé par le jeu (fin de match ou état final) reste prioritaire sur le score.
- Le journal indique clairement les départs qui ne donnent aucun résultat.

## [2.5.7] — 2026-10-06

- Le gagnant confirmé par la StatsAPI prime sur le score, y compris lors d'un forfait. Quitter ou détruire un match ne crée plus de victoire/défaite à partir du score seul.
- Rattrapage via l'état final du jeu et conservation des informations du match avant de quitter; déduplication des événements de fin.
- Sauvegarde du résultat et des rencontres sans attendre le MMR, dans une transaction SQLite exécutée hors du thread d'interface. La variation individuelle utilise uniquement un nouveau fetch du compte, pas les mises à jour des autres joueurs ou le delta de session.
- Écritures du journal hors du thread d'interface, avec file bornée. Historique et rencontres des joueurs chargés en arrière-plan; overlays joueurs masqués non reconstruits.
- Une fin sans gagnant confirmé reste non comptabilisée plutôt que de produire un résultat arbitraire.

## [2.5.6] — 2026-09-25

- Trois nouveaux overlays de session : Harmony (carte claire), Focus (bandeau compact) et Orbit (cadran circulaire).
- Les statistiques s'actualisent immédiatement lors d'un changement de style ou de mode MMR. La liste des styles lit les métadonnées sans créer de widgets supplémentaires.
- Coins arrondis de 16 px sur la fenêtre principale, avec bords droits en plein écran et retour automatique aux coins arrondis en taille normale.

## [2.5.5] — 2026-09-25

- Refonte de l'interface dans un style plus clair et aéré : cartes arrondies, navigation bleue, meilleure hiérarchie visuelle et thèmes clair/sombre harmonisés. Le thème clair devient le choix par défaut des nouvelles installations.
- Affichage des cinq derniers matchs dans le tableau de bord et export CSV de l'historique complet.
- Raccourcis des overlays et notification StatsAPI transmis au thread Qt pour fiabiliser leur affichage.
- Configuration de la StatsAPI avec le port choisi dans BakkyTrack, y compris les ports personnalisés.
- Requêtes d'historique et de rencontres indexées et regroupées pour limiter le travail de SQLite.
- Fermeture explicite de la base SQLite quand l'application se ferme.
- Redémarrage fiable après un changement de thème ou de langue, et affichage correct du « & » dans la navigation.

## [2.5.4] — 2026-09-24

- Correction du parsing de l'Epic ID `Epic|ID|0` pour le repli serveur de l'overlay TAB.
- Priorité au serveur BakkyTrack pour récupérer les statistiques de son propre joueur dans l'overlay.

## [2.5.3] — 2026-09-24

- Le serveur interroge aussi GetPlayerSkill via PsyNet pour compléter Casual et les playlists Extra manquantes.
- Suppression du fallback Tracker.gg automatique lorsque seule une playlist manque.

## [2.5.2] — 2026-09-24

- Ajout d'une récupération complémentaire via Tracker.gg quand RLAPI ne renvoie pas Casual ou les modes Extra.
- Utilisation du nom de joueur mémorisé pour que le fallback fonctionne après un redémarrage.
- Correction de l'affichage du MMR quand sa valeur est zéro, dans le tableau de bord et l'overlay.

## [2.5.1] — 2026-09-24

- Première correction du fallback Casual et des modes Extra.

## [2.5.0] — 2026-09-24

- Ajout du MMR Casual, des modes Extra (Hoops, Rumble, Dropshot, Snow Day) et du 4v4 classé dans le tableau de bord et l'overlay TAB.
- Récupération et mise en cache de ces playlists via le serveur MMR et tracker.gg.
- Sélection des playlists via des listes déroulantes dans les statistiques et les paramètres de l'overlay.

## [2.4.9] — 2026-09-24

- Reconstruction de l'application et de l'installateur Windows à partir du code actuel.

## [2.4.8] — 2026-09-10

### ⚡ Freeze prevention during Rocket League

- manette : accès XInput, HID DualSense et SDL regroupé dans un seul thread de lecture avec un snapshot partagé ; les threads de l'overlay ne touchent plus directement SDL en parallèle
- XInput est privilégié avant les scans HID/SDL, et les recherches de périphérique sont espacées lorsqu'aucune manette n'est connectée
- les overlays arrêtent leurs timers lorsqu'ils sont masqués, y compris les animations, le polling manette, le refresh du scoreboard et les contrôles de premier plan
- correction du style click-through Windows et des appels de mise au premier plan pour éviter de perturber la fenêtre active de Rocket League
- la boîte de configuration d'une touche manette s'interrompt proprement au lieu de terminer son thread brutalement
- fermeture propre du lecteur manette lors de la fermeture de BakkyTrack

### Vérification

- import et compilation Python vérifiés
- lecteur manette testé sans périphérique connecté
- compteur de polls contrôlé : aucune énumération continue sans manette

## [2.4.7] — 2026-08-03

### 🎨 Redesigned interface

The app moves from a row of tabs to a proper dashboard layout.

- **new sidebar**: logo, navigation with an accent bar on the active entry, version at
  the bottom
- **new top bar**: current page title, StatsAPI status and detected player — visible
  from every page, including Settings, instead of only on the Stats tab
- **new stat tiles**: wins, win rate, losses, total, streak and session time now use
  solid colour tiles with an icon
- the window is no longer locked to 580 px wide and can be resized freely
- flat dark theme: pure-black background, dark grey cards, square corners, no gradients
- new palette — orange `#F5A623`, blue `#29ABE2`, green `#6DBE45`, red `#E8544F`
- the window background theme still used the old orange and blue, and clashed with the rest
- fix: hover colours were built by appending an alpha to a hex value, which Qt reads as
  `#AARRGGBB` — the shades were essentially random
- fix: white text on orange buttons was barely readable, now black

## [2.4.6] — 2026-08-03

### 🚀 Chromium is gone

The controller overlay was the only thing still needing a web engine: it rendered
`gamepad/overlay.html` inside a `QWebEngineView`. It is now drawn directly by Qt
(`QPainter` + `QSvgRenderer`) from the exact same SVG files.

- **Installer: 137.8 MB → 46.4 MB. Installed size: 417 MB → 125 MB.**
- no more `QtWebEngineProcess` when the controller overlay is on — **17 fewer threads
  and ~78 MB less RAM**
- the overlay now draws in-process instead of going through asynchronous JavaScript
- fix: the Xbox `Y` button and D-pad `up` arrow never lit up when pressed — the old
  stylesheet pointed them outside the sprite sheet. Same for the PS4 D-pad and `△`

Everything else is unchanged: same artwork, same layouts, same body colouring, and the
"minimalist" mode still uses its own canvas.

## [2.4.5] — 2026-08-03

### 🎯 Quieter StatsAPI handling

Rocket League streams a lot of events BakkyTrack has no use for. Measured over ~12
minutes of real play: **397 ball touches** and **512 clock ticks**, all fully decoded
and printed to the log panel before being dropped. Each log line costs ~0.4 ms on the
UI thread.

- added: unhandled events are now skipped straight from the raw bytes, before decoding
  and before logging — **2× fewer log lines during play**
- added: repeated events are logged once per second, with a `(+N ignored)` counter so
  nothing is hidden
- fix: the log file is flushed periodically instead of on every single line
- fix: a log line containing an arrow or an accent could raise on a non-UTF-8 console

## [2.4.4] — 2026-08-03

### ⚡ Lighter startup

- fix: the controller overlay started a Chromium process at launch even when it was
  turned off — **300 MB → 160 MB of RAM, 74 → 24 threads**

### 🔁 Server fallback extended

- added: `403` (Cloudflare) and `429` (rate limit) now fall back to the BakkyTrack
  server too, not just `404`
- note: still no peak MMR and no smurf detection for those players — Epic accounts only

### 🧭 New: tutorial page, title bar and account memory

- **new Tutorial page**: getting started, feature tour and FAQ
- **new title bar**: version badge, handle, theme toggle, language, settings and window
  buttons
- **remembered account**: the account detected in-game is saved, so your MMR shows up on
  the next launch without waiting for a match — with a "Change account" button to clear it
- **light theme** and a **launch-at-startup** option
- **Rocket League folder**: browse to it manually, or let BakkyTrack find it
- fix: scrolling a page over a slider or dropdown changed its value instead of scrolling
- fix: the tutorial and status messages mentioned an "SOS plugin" that does not exist —
  Rocket League exports these stats natively and BakkyTrack configures it for you

### 🔧 Fixes

- fix: Rocket League's folder is now auto-detected — Steam libraries on any drive, Epic
  manifests, the running game, then a drive scan — instead of only two hardcoded paths
- fix: a `config.json` re-saved by Notepad or PowerShell silently reset every setting
- fix: an unexpected error during a player lookup left that player without MMR for the
  rest of the session

## [2.4.3] — 2026-07-23

### 🧊 Fixes

- fix: the app progressively froze after 3–4 games — in-game MMR lookups piled up and
  flooded the UI thread
- fix: failed player lookups now back off instead of retrying in a loop
- fix: overlays refreshed far more often than needed
- fix: the in-app log panel grew endlessly during a session

### 📦 Smaller download

- Installer: **178.5 MB → 137.8 MB** — dropped unused OpenCV, QtWebEngine debug files
  and 51 unused languages

### 🔁 New: server fallback

- added: players tracker.gg doesn't know (`404`) now get their MMR from the BakkyTrack
  server instead of showing `[?]`

### 📋 New: logs

- added: app events are now saved to `%LOCALAPPDATA%\BakkyTrack\logs\` with timestamps —
  the `.exe` had no usable log before
