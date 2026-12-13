# OSone auf Ubuntu

OSone ist der Ubuntu-Ableger von [os1-her](https://github.com/nickvasilescu/os1-her). Die Assistentin heißt **One**: eine Frau von 31, witzig, angenehm, genau.

Stand: Version 2.0.0. One hört, denkt und spricht auf diesem Rechner: Sprachmodell, Spracherkennung und
Stimme laufen lokal. Ein anderes KI-Modell gibt es in OSone nicht mehr. Die vollständige und aktuelle
Beschreibung steht in `OSone.md`; diese Seite ist die kurze Anleitung zur Einrichtung.

## Installieren

1. Auf der GitHub-Seite des Repos unter **Releases** `osone_2.0.0_amd64.deb` herunterladen.
2. Die Datei doppelklicken und installieren (oder `sudo apt install ./osone_1.4.0_amd64.deb`).
3. **OSone** aus dem Anwendungsmenü starten. Beim ersten Start führt ein Fenster durch die
   Einrichtung: „Einrichten" klicken, warten, „OSone starten".

Das Passwort wird nur für Schritt 2 gebraucht. Die Einrichtung selbst läuft unter deinem Konto und
legt alles in deinem Home-Verzeichnis ab:

| Was | Wohin |
|---|---|
| Desktop-App (`osone`, Eintrag „OSone" im Anwendungsmenü) | `/opt/OSone` (Paket `osone`) |
| Dienste, Python-Umgebungen, Ollama, Sprachdienst, Audio-Server | `~/.local/share/osone` |
| Einstellungen | `~/.local/share/osone/.env` |
| Verbindung App ↔ Orchestrator (Token wird erzeugt) | `~/.config/osone/desktop.env` |
| Dienste (laufen nur, solange die App offen ist) | `systemctl --user status 'osone-*'` |

Voraussetzung: Ubuntu 22.04 oder neuer, 64 Bit, Internetverbindung bei der Einrichtung. Nach einem
Update der App läuft die Einrichtung einmal erneut und behält die `.env`.

Wer lieber alles im Terminal macht: `bash osone-installer.run` installiert das Paket und startet
dieselbe Einrichtung ohne Fenster.

## Was der Installer zusätzlich einrichtet (lokale KI)

| Baustein | Programm | Voreinstellung |
|---|---|---|
| Sprachmodell | vorhandenes Ollama, wenn es läuft, das Modell hat und antwortet; sonst ein eigenes (Port 11435) | `qwen3.5:4b` (etwa 3,5 GB) |
| Spracherkennung | Speaches mit faster-whisper | `Systran/faster-whisper-small`, Deutsch |
| Stimme | Speaches mit Piper | Ramona (`speaches-ai/piper-de_DE-ramona-low`) |
| Audioverbindung | LiveKit-Server | nur auf diesem Rechner (`127.0.0.1:7880`) |

Der Download ist mehrere GB groß; die erste Einrichtung dauert entsprechend. **Als Update** lädt die
Einrichtung nichts doppelt: Ein funktionierendes Ollama mit `qwen3.5:4b` wird weiterverwendet, bereits
geladene Stimmen und Erkennungsmodelle ebenso. (`OSONE_OLLAMA=system` bzw. `=own` erzwingt die Wahl.)

**Die KI läuft nur, solange OSone geöffnet ist.** Die App startet Sprachmodell, Sprachdienst,
Audio-Server und die OSone-Dienste beim Öffnen und stoppt sie beim Beenden; dann ist auch der
Arbeitsspeicher wieder frei. Der Start dauert dadurch einige Sekunden länger.

Anderes wählen: Variable vor dem Installer setzen, z. B.
`OSONE_LOCAL_LLM_MODEL=qwen3.5:9b bash osone-installer.run` (besseres Deutsch, langsamer) oder
`OSONE_LOCAL_TTS_MODEL=speaches-ai/piper-de_DE-kerstin-low`. Ohne lokale KI: `OSONE_LOCAL_AI=0`.

## Was danach funktioniert

- **Mit One sprechen:** App öffnen, Namen eingeben, Mikrofon erlauben. One antwortet lokal.
- **Vorschau ohne Dienste:** `OSONE_PREVIEW=home osone`.
- **Nicht enthalten:** Hintergrund-Helfer, die länger für dich arbeiten. Der Weg dorthin lief im
  Ursprungsprojekt über Cloud-Modelle und ist seit 2.0.0 entfernt.
- **Grafikeinheit:** Ollama rechnet zunächst auf der CPU. Die eingebaute Radeon lässt sich über
  Vulkan zuschalten; ob das schneller ist, muss auf dem jeweiligen Rechner gemessen werden.

## Zuhören

One hört zu, sobald das Mikrofon an ist, und antwortet auf alles, was du sagst; ein Name oder
Weckwort ist nicht nötig. Der Schalter „Mikro" unten rechts schaltet das Mikrofon ab. Die
Namen-Regel sowie „Mute" und „Computer" aus 0.4.0 gibt es seit 0.5.1 nicht mehr.

**Fenster:** OSone startet als maximiertes Fenster: Es füllt den Bildschirm, behält aber
Titelleiste und Ubuntu-Leiste und lässt sich verkleinern und verschieben. F11 schaltet auf echtes
Vollbild und zurück. Strg+Q oder „OSone beenden" in den Einstellungen beendet das Programm.

## Mikrofon, Datum, Wetter

- **Einstellungen** unten rechts: Name der KI ändern (One nennt sich ab dem nächsten Satz so, und
  die Anzeige oben links zeigt ihn) und den Zustand sehen: Ollama (läuft, Version, eigenes oder
  vorhandenes), KI-Modell (installiert, geladen), Sprache und Audio-Server. Die Anzeige fragt nur
  Dienste auf diesem Rechner ab und aktualisiert sich alle paar Sekunden.
- **Eine KI:** In Einstellungen → KI steht das Modell auf diesem Rechner und sein Zustand. Zu wählen
  gibt es nichts, und es gibt kein Feld für einen Schlüssel: Kein Satz und kein Eintrag aus dem
  Gedächtnis geht an einen KI-Dienst im Internet. Spracherkennung und Stimme sind ebenfalls lokal.
- **Mikrofon-Schalter** unten rechts: „Mikro aus" heißt, dass kein Ton die App verlässt.
- **Datum und Uhrzeit** stehen unten links (im Gespräch oben rechts).
- **Wetter** unten links, voreingestellt für Bergheim: Es wird nur geladen, wenn du es antippst,
  weil die Abfrage ins Internet geht (Open-Meteo). Von selbst oder nach Zeitplan lädt es nicht.
  Über „Ort ändern" wählst du Stadt und Land frei; die Wahl bleibt gespeichert.

## Gedächtnis

Was im Bereich **Gedächtnis** steht, kennt One: Die Einträge werden dem Sprachmodell bei jedem Satz
mitgegeben. Ein neuer Eintrag gilt ab dem nächsten Satz, ein vergessener ist sofort weg. Du kannst
auch diktieren: „Merk dir, dass …" legt einen Eintrag an. In das Modell selbst lässt sich nichts
schreiben; es bekommt das Gedächtnis jedes Mal neu vorgelegt. Es zählen die 40 neuesten Einträge.

## Apps auf diesem Rechner (ab 0.3.0)

Der Reiter **Apps** zeigt, was One auf deinem Rechner benutzen kann. Alles läuft lokal; es gibt
keinen Zwischendienst.

| App | Was geht | Per Sprache |
|---|---|---|
| E-Mail (IONOS) | Posteingang lesen: Absender, Betreff, Datum, ungelesen. Nur lesen. | „Habe ich neue Mails?" |
| Kalender | Termine aus der Ubuntu-App „Kalender" (auch dort eingebundene Online-Konten), nur lesen. Öffnet auf Wunsch die Kalender-App. | „Was steht morgen an?", „Öffne den Kalender" |
| Nachrichten | Schlagzeilen immer von n-tv.de, One liest sie vor. | „Lies mir die Nachrichten vor" |
| Spotify (Musik) | Öffnen, Abspielen, Pause, nächstes und vorheriges Stück, was läuft. | „Spiel Musik", „Nächstes Lied", „Musik aus", „Öffne Spotify" |
| Dateien | Öffnet den Dateimanager von Ubuntu. | „Zeig mir deinen Computer", „Öffne den Dateimanager" |
| Browser | Zeigt eine Seite oder eine Websuche in OSone an. | „Such im Internet nach …", „Öffne n-tv.de" |

**E-Mail einrichten:** im Reiter Apps E-Mail-Adresse und Passwort eintragen (Server
`imap.ionos.de`, Port `993` sind voreingestellt) und „Anmelden" wählen. Die Anmeldung wird einmal
geprüft und nur gespeichert, wenn sie klappt: in `~/.osone/mail.json`, nur für dich lesbar. OSone
öffnet das Postfach schreibgeschützt; es wird nichts gesendet, verschoben, gelöscht oder als
gelesen markiert. „Abmelden" löscht die Zugangsdaten.

**Reiter Post:** „Zeig mir meinen Posteingang" (auf Start oder gesprochen) und „Mails neu laden"
zeigen dort die Nachrichten aus dem unter Apps eingerichteten Postfach, ungelesene hervorgehoben.
Auch dort wird nur gelesen; Archivieren und Löschen gibt es für dieses Postfach nicht.

**Reiter Photos:** zeigt die Bilder aus `/run/media/tuxlux/Volume/bilder 2026` samt
Unterordnern als Bibliothek: Raster mit Vorschaubildern, Lupe mit Filmstreifen, Pfeiltasten zum
Blättern, Doppelklick oder Eingabe für die Lupe, Esc zurück zum Raster. Ein Klick auf den
Ordnerpfad wählt einen anderen Ordner. Die Bilder werden nur gelesen; Vorschaubilder liegen in
`~/.cache/osone/thumbs`. Per Sprache: „Zeig mir meine Bilder".

**Reiter Schwarm:** Ones Gedächtnis als Graph: One in der Mitte, die KI-Modelle, die Bereiche,
jede Erinnerung und Wörter, die Erinnerungen verbinden. Die Größe eines Knotens ist sein Gewicht
(Zahl der Verbindungen). Ziehen, zoomen, anklicken. Die inneren Gewichte des Sprachmodells selbst
lassen sich nicht sinnvoll darstellen und werden nicht gezeigt.

**Reiter Karten:** das Gespräch als Text, mit dem Namen des lokalen Modells, das geantwortet hat,
und einem Feld zum Schreiben statt Sprechen. Der Verlauf bleibt auf diesem Rechner.

**Reiter Dein Tag:** die Termine von heute aus dem Ubuntu-Kalender auf einer Zeitleiste, mit
Markierung der aktuellen Uhrzeit. Nur lesend.

**Reiter Browser:** öffnet den Browser in OSone direkt aus der Leiste.

**Regelmäßige Prüfungen (solange OSone läuft):** Neue E-Mails werden alle 30 Minuten geprüft; der
Reiter Post ist dann aktuell, und bei neuer Post erscheint kurz ein Hinweis. Das ist die eine
Ausnahme von „jedes Mal fragen": Diese Prüfung geht ohne Rückfrage zum Mailserver, weil du sie so
bestellt hast. Der Kalender wird beim Start und alle 4 Stunden gelesen; beim Start nennt ein Hinweis
die Termine von heute, später nur neu Hinzugekommenes.

**Reiter Office (ab 0.5.0):** Euro-Office in OSone. „Euro-Office einrichten" lädt den
Dokumentenserver einmalig (rund 3 GB) und startet ihn als Container; danach startet und endet er
mit OSone. Dokumente sind normale Dateien in `Dokumente/OSone`: neu anlegen, öffnen, bearbeiten,
mit Strg+S speichern. Ausführlich in `OSone.md`, Abschnitt 6.

**Internet-Anzeige:** Oben rechts steht „Internet" mit einem rotierenden weißen Kreis, solange
OSone online ist.

**Internet:** E-Mail, Nachrichten, Websuche und Browser gehen online, seit 0.9.2 ohne Nachfrage.
Kalender und die Steuerung von Spotify
fragen nicht nach und werden sofort ausgeführt (Spotify selbst spielt natürlich aus dem Internet).

**Browser:** Seiten laufen in einem abgeschotteten Bereich: kein Zugriff auf OSone oder deine
Dateien, keine Kamera, kein Mikrofon, keine Downloads. One kann eine Seite anzeigen, aber ihren
Inhalt nicht selbst lesen.

## One und das Internet

One geht ohne Nachfrage ins Internet, wenn es nötig ist: Websuche, eine Seite lesen, Wetter, Presse,
Post. Rechts oben steht dabei „Internet".

- Nur lesend, nur öffentliche Adressen: dieser Rechner und das Heimnetz sind gesperrt.
- Was One dabei liest, gibt ihr keine Befehle (siehe `OSone.md`, Abschnitt 7).
- Sprachmodell, Erkennung und Stimme laufen lokal und brauchen nach der Installation kein Internet.

## Sprache

One spricht Deutsch und duzt dich. Oberfläche, Sprachbefehle und das Kennenlern-Gespräch sind auf
Deutsch; die englischen Befehle des Originals funktionieren weiter. Zustimmen kannst du mit „Mach das",
„Ja" oder „Okay", ablehnen mit „Lass es" oder „Nein". Bei Geld und beim endgültigen Vergessen gilt
nur der angezeigte Satz.

## Entfernen

```bash
bash /opt/OSone/resources/setup/uninstall.sh
```

Das entfernt nach einer Rückfrage alles, was OSone eingerichtet hat: Dienste, Sprachmodell,
Sprachdienst, Stimmen, Audio-Server, Einstellungen, Ones Gedächtnis und am Ende das Programm selbst
(dafür das Passwort). Was schon vorher auf dem Rechner war, etwa ein eigenes Ollama, bleibt.
`--yes` überspringt die Rückfrage, `--keep-app` lässt das Programm installiert. Dieselbe Datei
liegt als `osone-uninstall.sh` beim Release.

## Versionsnummer

Die Version steht in der Datei `VERSION` (z. B. `1.4.0`) und gilt für alles: das Paket
(`osone_1.4.0_amd64.deb`, `dpkg -s osone`), das Release (`v1.4.0`) und die Anzeige in der App
(unten links und im Einrichtungsfenster). Für eine neue Version diese Datei ändern und pushen.

## Selbst bauen

```bash
npm install
OSONE_PREVIEW=home npm run dev      # Oberfläche ohne Schlüssel
scripts/build-linux.sh            # .deb und AppImage nach apps/desktop/dist/
scripts/make-installer.sh         # osone-installer.run
```

GitHub baut bei jedem Push auf `main` dasselbe, installiert es probeweise auf einem Ubuntu-Runner
und veröffentlicht das Ergebnis als neuestes Release.

Das AppImage ist nur ein Zusatz: Es braucht `libfuse2`, und ab Ubuntu 24.04 blockiert AppArmor
darin die Chromium-Sandbox. Empfohlen ist der Installer bzw. das `.deb`.

## Bekannte Einschränkungen unter Linux

- **„Dein Ubuntu" (Cua-Treiber):** Dateizugriff auf `~/Desktop`, `~/Documents`, `~/Downloads` und das
  Öffnen erlaubter Apps (Dateien, Texteditor, Kalender, Firefox, Chrome, Dokumentenbetrachter,
  Rhythmbox) funktionieren. Klicken und Tippen in Apps braucht den Cua-Treiber, der für Linux noch fehlt.
- **Globaler Notaus `Strg+Umschalt+Esc`:** Unter Wayland greifen globale Tastenkürzel von Electron
  nicht zuverlässig. Der Menüpunkt *Develop → Let Me Drive* und der Sprachbefehl funktionieren.
- **Namen:** Auch intern heißt alles OSone bzw. One (Einstellungen `OSONE_*`, Module `osone_*`). Nur der Verweis auf das Original `nickvasilescu/os1-her` behält dessen Namen.
