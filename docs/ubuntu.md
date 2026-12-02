# OS1 auf Ubuntu

Stand: Stufe 1 des Ubuntu-Forks. Die Desktop-App baut und startet auf Ubuntu; die KI-Dienste
dahinter sind noch die Cloud-Dienste des Originals (Stufe 2 und 3 ersetzen sie durch lokale Modelle).

## Voraussetzungen

- Ubuntu 22.04 oder neuer (64 Bit)
- Node.js 22 oder neuer, `git`
- Für die Python-Dienste später: [uv](https://docs.astral.sh/uv/) (Python 3.12+)

## Oberflächen ansehen (ohne API-Schlüssel)

```bash
git clone <dein-fork> os1-her && cd os1-her
npm install
OS1_PREVIEW="startup&motion" npm run dev   # Startanimation
OS1_PREVIEW=home npm run dev               # Desktop Home
OS1_PREVIEW=inbox_cascade npm run dev      # Inbox
OS1_PREVIEW=memory npm run dev             # Gedächtnis
```

Alle Vorschau-Namen stehen im [README](../README.md#quickstart).

## Pakete bauen

```bash
scripts/build-linux.sh            # .deb und AppImage
scripts/build-linux.sh deb        # nur .deb
```

Die Pakete liegen danach in `apps/desktop/dist/`.

```bash
sudo apt install ./apps/desktop/dist/*.deb
os1                               # oder über das Anwendungsmenü: „OS1"
OS1_PREVIEW=home os1              # Vorschau auch in der installierten App
```

Ohne eigenen Build: Der GitHub-Workflow *Build Linux packages* baut beide Pakete bei jedem Push
und legt sie im jeweiligen Lauf unter *Artifacts* als `os1-linux` ab.

**Empfohlen ist das .deb.** Das AppImage braucht `libfuse2`, und ab Ubuntu 24.04 blockiert AppArmor
die Chromium-Sandbox in AppImages; es startet dort nur mit `--no-sandbox`, was die Sicherheit senkt.

## Konfiguration der installierten App

Aus dem Anwendungsmenü gestartet hat die App keine Shell-Umgebung. Sie liest ihre Einstellungen
deshalb aus `~/.config/os1/desktop.env` (oder der Datei in `$OS1_DESKTOP_ENV`):

```bash
mkdir -p ~/.config/os1
cat > ~/.config/os1/desktop.env <<'ENV'
OS1_ORCHESTRATOR_URL=http://127.0.0.1:8787
OS1_CLIENT_TOKEN=<gleicher Wert wie OS1_CLIENT_TOKEN in der .env des Orchestrators>
ENV
chmod 600 ~/.config/os1/desktop.env
```

Es werden nur `OS1_*`-Variablen gelesen; echte Umgebungsvariablen haben Vorrang.

## Bekannte Einschränkungen unter Linux

- **„Dein Computer" (Cua-Treiber):** Der Dateizugriff auf `~/Desktop`, `~/Documents`, `~/Downloads`
  funktioniert, Apps öffnen und GUI-Steuerung sind im Original nur für macOS umgesetzt. Die
  Beschriftungen in der Oberfläche sagen noch „Mac".
- **Globaler Notaus `Strg+Umschalt+Esc`:** Unter Wayland greifen globale Tastenkürzel von Electron
  nicht zuverlässig. Der Menüpunkt *Develop → Let Me Drive* und der Sprachbefehl funktionieren.
- **Sprache und Hintergrundarbeit** brauchen bis Stufe 2/3 die Cloud-Schlüssel aus `.env.example`.
