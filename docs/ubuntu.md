# OSone auf Ubuntu

OSone ist der Ubuntu-Ableger von [os1-her](https://github.com/nickvasilescu/os1-her). Die Assistentin heißt **One**: eine Frau von 31, witzig, angenehm, genau.

Stand: Stufe 1. App, Installer und Dienste laufen auf Ubuntu; die KI dahinter sind noch die
Cloud-Dienste des Originals. Stufe 2 und 3 ersetzen sie durch lokale Modelle.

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

## Was danach funktioniert

- **Sofort:** die App, alle Oberflächen im Vorschau-Modus (`OSONE_PREVIEW=home osone`), der Orchestrator.
- **Erst mit Schlüsseln in der `.env`:** Sprache (LiveKit, Fish Audio, Anthropic) und Hintergrundarbeit
  (Hermes). Danach: `systemctl --user enable --now osone-voice`.
- **Nicht vom Installer eingerichtet:** der Hermes-Agent. Er ist ein eigenes Programm; Profil und
  Plugins liegen unter `~/.local/share/osone/hermes` (`install-profile.sh`).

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
- Die KI-Dienste selbst (Sprachmodell, Stimme) gehen in Stufe 1 noch ohne Nachfrage in die Cloud;
  das endet mit den lokalen Modellen in Stufe 2.

## Sprache

One spricht Deutsch und duzt dich. Oberfläche, Sprachbefehle und das Kennenlern-Gespräch sind auf
Deutsch; die englischen Befehle des Originals funktionieren weiter. Zustimmen kannst du mit „Mach das",
„Ja" oder „Okay", ablehnen mit „Lass es" oder „Nein". Bei Geld und beim endgültigen Vergessen gilt
nur der angezeigte Satz.

## Entfernen

```bash
systemctl --user disable --now osone-orchestrator osone-voice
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
