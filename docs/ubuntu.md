# OSone auf Ubuntu

OSone ist der Ubuntu-Ableger von [os1-her](https://github.com/nickvasilescu/os1-her). Die Assistentin heißt **One**: eine Frau von 31, witzig, angenehm, genau.

Stand: Stufe 2. One hört, denkt und spricht auf diesem Rechner: Sprachmodell, Spracherkennung und
Stimme laufen lokal. Hintergrundarbeit über den Hermes-Agenten (Stufe 3) fehlt noch.

## Installieren

1. Auf der GitHub-Seite des Repos unter **Releases** die Datei `osone-installer.run` herunterladen.
2. Im Terminal starten:

```bash
bash ~/Downloads/osone-installer.run
```

Der Installer fragt einmal nach dem Passwort und erledigt dann alles:

| Was | Wohin |
|---|---|
| Desktop-App (`osone`, Eintrag „OSone" im Anwendungsmenü) | `/opt/OSone` (Paket `osone`) |
| Dienste (Orchestrator, Voice) samt Python-Umgebungen | `~/.local/share/osone` |
| Einstellungen und Schlüssel | `~/.local/share/osone/.env` |
| Verbindung App ↔ Orchestrator (Token wird erzeugt) | `~/.config/osone/desktop.env` |
| Autostart des Orchestrators | `systemctl --user status osone-orchestrator` |

Voraussetzung: Ubuntu 22.04 oder neuer, 64 Bit, Internetverbindung. Ein erneuter Lauf aktualisiert
alles und behält die `.env`.

## Was der Installer zusätzlich einrichtet (lokale KI)

| Baustein | Programm | Voreinstellung |
|---|---|---|
| Sprachmodell | Ollama | `qwen3.5:4b` (etwa 3,5 GB) |
| Spracherkennung | Speaches mit faster-whisper | `Systran/faster-whisper-small`, Deutsch |
| Stimme | Speaches mit Piper | Ramona (`speaches-ai/piper-de_DE-ramona-low`) |
| Audioverbindung | LiveKit-Server | nur auf diesem Rechner (`127.0.0.1:7880`) |

Der Download ist mehrere GB groß; die erste Installation dauert entsprechend. Danach starten alle
Dienste mit deiner Anmeldung: `systemctl --user status osone-speech osone-livekit osone-orchestrator osone-voice`.

Anderes wählen: Variable vor dem Installer setzen, z. B.
`OSONE_LOCAL_LLM_MODEL=qwen3.5:9b bash osone-installer.run` (besseres Deutsch, langsamer) oder
`OSONE_LOCAL_TTS_MODEL=speaches-ai/piper-de_DE-kerstin-low`. Ohne lokale KI: `OSONE_LOCAL_AI=0`.

## Was danach funktioniert

- **Mit One sprechen:** App öffnen, Namen eingeben, Mikrofon erlauben. One antwortet lokal.
- **Vorschau ohne Dienste:** `OSONE_PREVIEW=home osone`.
- **Noch nicht:** Hintergrundarbeit (E-Mails, Claude, Internet). Dafür braucht es den Hermes-Agenten;
  bis dahin führt One nur das Gespräch. Die Unterscheidung „plaudern oder Auftrag" ist ebenfalls
  noch abgeschaltet.
- **Grafikeinheit:** Ollama rechnet zunächst auf der CPU. Die eingebaute Radeon lässt sich über
  Vulkan zuschalten; ob das schneller ist, muss auf dem jeweiligen Rechner gemessen werden.

## One und dein Claude

One kann Aufgaben an dein eigenes Claude Code auf diesem Rechner weitergeben (Werkzeug `osone_claude`).

- **Jeder einzelne Lauf braucht dein OK.** One sagt, was Claude tun würde; du antwortest per Sprache
  („Mach das" / „Lass es") oder tippst dieselbe Schaltfläche an.
- Das OK gilt einmal, zwei Minuten lang und nur für genau die gezeigte Aufgabe im gezeigten Ordner.
- Claude Code läuft ohne Umgehung seiner eigenen Berechtigungen und nur in Ordnern unter deinem
  Home-Verzeichnis.
- Voraussetzung: Claude Code ist installiert und angemeldet (`claude` im Terminal), und der
  Hermes-Agent läuft. Beides richtet der Installer noch nicht ein.

## One und das Internet

One kommt nur über das Werkzeug `osone_web` ins Internet: eine Seite lesen oder eine Websuche.

- **Jede einzelne Anfrage braucht dein OK**, per Sprache oder Antippen, genau wie bei Claude.
- Das OK gilt einmal und nur für genau die gezeigte Adresse bzw. Suche.
- Nur lesend, nur öffentliche Adressen: dieser Rechner und das Heimnetz sind gesperrt.
- Grenze: Der Hermes-Agent bringt eigene Browser- und Web-Werkzeuge mit, die diese Sperre umgehen
  würden. Sie müssen in Hermes abgeschaltet werden, sobald er eingerichtet wird (Stufe 3). Bis
  dahin steht die Regel nur in Ones Anweisungen, erzwungen ist sie erst danach.
- Sprachmodell, Erkennung und Stimme laufen lokal und brauchen nach der Installation kein Internet.

## Sprache

One spricht Deutsch und duzt dich. Oberfläche, Sprachbefehle und das Kennenlern-Gespräch sind auf
Deutsch; die englischen Befehle des Originals funktionieren weiter. Zustimmen kannst du mit „Mach das",
„Ja" oder „Okay", ablehnen mit „Lass es" oder „Nein". Bei Geld und beim endgültigen Vergessen gilt
nur der angezeigte Satz.

## Entfernen

```bash
systemctl --user disable --now osone-orchestrator osone-voice osone-speech osone-livekit
rm ~/.config/systemd/user/osone-*.service
sudo apt remove osone
rm -rf ~/.local/share/osone ~/.config/osone     # löscht auch die .env mit den Schlüsseln
```

## Selbst bauen

```bash
npm install
OSONE_PREVIEW=home npm run dev      # Oberfläche ohne Schlüssel
scripts/build-linux.sh            # .deb und AppImage nach apps/desktop/dist/
scripts/make-installer.sh         # osone-installer.run
```

GitHub baut bei jedem Push auf `main` dasselbe, installiert es probeweise auf einem Ubuntu-Runner
und veröffentlicht das Ergebnis als Release `latest`.

Das AppImage ist nur ein Zusatz: Es braucht `libfuse2`, und ab Ubuntu 24.04 blockiert AppArmor
darin die Chromium-Sandbox. Empfohlen ist der Installer bzw. das `.deb`.

## Bekannte Einschränkungen unter Linux

- **„Dein Ubuntu" (Cua-Treiber):** Dateizugriff auf `~/Desktop`, `~/Documents`, `~/Downloads` und das
  Öffnen erlaubter Apps (Dateien, Texteditor, Kalender, Firefox, Chrome, Dokumentenbetrachter,
  Rhythmbox) funktionieren. Klicken und Tippen in Apps braucht den Cua-Treiber, der für Linux noch fehlt.
- **Globaler Notaus `Strg+Umschalt+Esc`:** Unter Wayland greifen globale Tastenkürzel von Electron
  nicht zuverlässig. Der Menüpunkt *Develop → Let Me Drive* und der Sprachbefehl funktionieren.
- **Namen:** Auch intern heißt alles OSone bzw. One (Einstellungen `OSONE_*`, Module `osone_*`,
  Hermes-Profil `one`). Nur der Verweis auf das Original `nickvasilescu/os1-her` behält dessen Namen.
