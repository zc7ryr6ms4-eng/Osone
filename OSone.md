# OSone

Stand: Version 0.5.1 · 3. Dezember 2026

OSone ist ein sprachgesteuertes persönliches System für Ubuntu/GNOME im Stil des Films „Her".
Die KI heißt **One**. Sie spricht Deutsch, läuft mit lokaler KI auf deinem Rechner und kann
wahlweise Claude online benutzen. Grundlage ist das Projekt `nickvasilescu/os1-her`; der Code
liegt im privaten GitHub-Repo `zc7ryr6ms4-eng/Osone`.

## 1. Auf einen Blick

| | |
|---|---|
| Programm | OSone (Paket `osone`, Start über das App-Menü oder `osone`) |
| KI | One: weiblich, 31, freundlich, humorvoll, genau; kennt sich mit Linux, Ubuntu und GNOME aus |
| Stimme | Ramona (Piper, `speaches-ai/piper-de_DE-ramona-low`) |
| Spracherkennung | faster-whisper small, lokal |
| Lokales Sprachmodell | `qwen3.5:4b` über Ollama |
| Online-KI (wahlweise) | Claude, umschaltbar in den Einstellungen, auch während OSone läuft |
| Rechner | AMD Ryzen 5 7640HS, Radeon 760M, 27,69 GiB RAM |
| Dienste | laufen nur, solange OSone geöffnet ist |

## 2. Installieren, aktualisieren, entfernen

```bash
sudo apt install ./osone_0.5.1_amd64.deb     # installieren oder aktualisieren
bash osone-uninstall.sh                      # alles wieder entfernen
```

- Beim ersten Start richtet ein geführtes Fenster alles ein (Sprachmodell, Stimme, Erkennung,
  Audio-Server). Ist ein funktionierendes Ollama mit `qwen3.5:4b` schon da, wird es mitbenutzt;
  das Paket wirkt dann als reines Update.
- Der Deinstaller entfernt Programm, Dienste, heruntergeladene Modelle, Einstellungen und den
  Vorschaubild-Zwischenspeicher. `--yes` überspringt die Rückfrage, `--keep-app` lässt das
  Programm installiert.
- OSone startet als maximiertes Fenster. F11 schaltet auf echtes Vollbild und zurück, Strg+Q
  oder „OSone beenden" in den Einstellungen beendet das Programm und die KI-Dienste.
- Deine Dokumente in `Dokumente/OSone` bleiben beim Entfernen erhalten.

## 3. Mit One sprechen

| Regel | Verhalten |
|---|---|
| Nur mit Namen | One reagiert auf Gesprochenes nur, wenn ihr Name im Satz vorkommt: „One, wie spät ist es?" Ein Satz ohne Namen ist kein Befehl. Wird ein Satz ohne Namen gehört, zeigt das Fenster kurz einen Hinweis. |
| Ja/Nein | Hat One gerade selbst gefragt (zum Beispiel, ob sie online gehen darf), zählt ein einfaches Ja oder Nein auch ohne Namen. |
| Gute Nacht | One verabschiedet sich nur bei „One, gute Nacht". |
| Mute | Auf „Mute" sagt One „Mute" und reagiert danach auf nichts mehr. |
| Computer | Das Wort „Computer" weckt sie wieder (oder der Knopf „Computer" im Fenster). |
| Schreiben | Geschriebenes im Reiter Karten braucht keinen Namen. |
| Mikro-Schalter | Unten rechts; schaltet das Mikrofon ganz ab. |

Während Mute hört die lokale Spracherkennung weiter mit, nur um „Computer" zu erkennen. Es
verlässt dabei nichts den Rechner. Der Name ist in den Einstellungen änderbar; die Regeln gelten
dann für den neuen Namen. Kurze Namen verhört die Erkennung gelegentlich; ähnlich klingende
Schreibweisen von „One" werden deshalb mit erkannt.

## 4. Die Reiter

| Reiter | Inhalt |
|---|---|
| Reden | Das Gespräch mit One. |
| Start | Übersicht und Vorschläge. „Zeig mir meinen Posteingang" öffnet die Post, „Zeig mir deinen Computer" den Dateimanager von Ubuntu. |
| Post | Posteingang des IONOS-Kontos, ungelesene hervorgehoben. Nur lesend. |
| Photos | Bildbibliothek für `/run/media/tuxlux/Volume/bilder 2026` samt Unterordnern: Raster, Lupe mit Filmstreifen, Pfeiltasten. Ein Klick auf den Pfad wählt einen anderen Ordner. |
| Mein Ubuntu | Zugriff auf erlaubte Programme und Ordner dieses Rechners. |
| Schwarm | Ones Gedächtnis als Graph: One, KI-Modelle, Bereiche, Erinnerungen und verbindende Wörter. Die Knotengröße ist das Gewicht (Zahl der Verbindungen). |
| Karten | Das Gespräch als Text, mit der KI, die geantwortet hat, und einem Feld zum Schreiben. |
| Gedächtnis | Was One sich merkt; Einträge hinzufügen und löschen. Das Modell bekommt sie bei jeder Antwort mit. |
| Apps | E-Mail, Kalender, Nachrichten, Spotify, Browser (siehe Abschnitt 5). |
| Stimme | Stimmeinstellungen. |
| Office | Euro-Office in OSone: Texte, Tabellen, Präsentationen und PDFs aus `Dokumente/OSone` (siehe Abschnitt 6). |
| Wetter | Aktuelles Wetter, die nächsten Stunden und sieben Tage für den gewählten Ort; Ort frei wählbar. |
| Dein Tag | Die Termine von heute auf einer Zeitleiste mit Markierung der aktuellen Uhrzeit. |
| Browser | Der Browser in OSone. |

Unten links stehen Version, Datum und Wetter (Vorgabe Bergheim, NRW; Ort und Land frei wählbar).
Unten rechts: Einstellungen und der Mikro-Schalter. Oben rechts erscheint das Wort „Internet" mit
einem kleinen rotierenden weißen Kreis, solange OSone online ist (Mail, Nachrichten, Claude,
Wetter, Browser, Download von Euro-Office).

## 5. Apps und Sprachbefehle

| App | Was geht | Beispiel |
|---|---|---|
| E-Mail (IONOS) | Posteingang lesen: Absender, Betreff, Datum, ungelesen | „One, habe ich neue Mails?" |
| Kalender | Termine aus der Ubuntu-App „Kalender", auch eingebundene Online-Konten | „One, was steht morgen an?" |
| Kalender-App | öffnen | „One, öffne den Kalender" |
| Spotify | öffnen, abspielen, Pause, weiter, zurück, was läuft | „One, spiel Musik" · „One, nächstes Lied" |
| Nachrichten | Schlagzeilen immer von n-tv.de, One liest vor | „One, lies mir die Nachrichten vor" |
| Browser | Seite oder Websuche in OSone anzeigen | „One, such im Internet nach …" · „One, öffne n-tv.de" |
| Dateien | Dateimanager von Ubuntu öffnen | „One, zeig mir deinen Computer" |
| Bilder | Reiter Photos zeigen | „One, zeig mir meine Bilder" |
| Office | Reiter Office öffnen | „One, öffne Office" |
| Merken | Eintrag ins Gedächtnis | „One, merk dir, dass …" |

**E-Mail einrichten:** Reiter Apps → E-Mail-Adresse und Passwort eintragen (`imap.ionos.de`,
Port 993 sind voreingestellt) → „Anmelden". Gespeichert wird nur bei erfolgreicher Anmeldung, in
`~/.osone/mail.json`, nur für dich lesbar. Das Postfach wird schreibgeschützt geöffnet: nichts
wird gesendet, verschoben, gelöscht oder als gelesen markiert.

**Spotify:** gesteuert wird die installierte, angemeldete Spotify-App. Einen bestimmten Titel
oder eine Playlist per Sprache auswählen geht damit nicht.

## 6. Office (Euro-Office)

Euro-Office ist die europäische, quelloffene Office-Suite (Text, Tabellen, Präsentationen, PDF).
In OSone läuft ihr Dokumentenserver als Container auf deinem Rechner.

- **Einrichten:** Reiter Office → „Euro-Office einrichten". Das lädt einmalig rund 3 GB. Nötig
  ist das Programm Podman; das Paket bringt es als Abhängigkeit mit.
- **Laufzeit:** Der Server startet mit OSone (etwa eine Minute) und endet mit OSone. Er ist nur
  von diesem Rechner aus erreichbar und belegt im Leerlauf knapp 1 GB RAM.
- **Dateien:** liegen als ganz normale Dateien in `Dokumente/OSone`. Der Reiter zeigt sie, legt
  neue Texte, Tabellen und Präsentationen an und öffnet jedes Dokument in einem eigenen Fenster. Im Container wird nichts
  aufbewahrt.
- **Speichern:** Strg+S im Editor schreibt die Datei sofort in den Ordner; beim Schließen wird
  ebenfalls gespeichert. Ein kurzer Hinweis „Gespeichert: …" bestätigt es.
- **Formate:** docx, xlsx, pptx und pdf; ältere und offene Formate (doc, xls, ppt, odt, ods, odp,
  rtf, txt, csv) werden geöffnet und im modernen Format daneben gespeichert.
- **Sicherheit:** Server und OSone tauschen Dateien nur mit einer signierten Kennung aus, deren
  Schlüssel nur auf deinem Rechner liegt (`~/.osone/office.json`).

## 7. Regeln für Internet und Steuerung

- **Internet nur mit Erlaubnis.** Per Sprache fragt One vor jedem Gang ins Internet und wartet
  auf dein Ja (E-Mail, Nachrichten, Browser). Im Fenster ist dein Klick die Erlaubnis.
- **Eine Dauererlaubnis:** Neue E-Mails werden alle 30 Minuten ohne Rückfrage geprüft, weil du
  das so bestellt hast. Bei neuer Post erscheint kurz ein Hinweis.
- **Kalender:** wird beim Start und alle 4 Stunden gelesen (lokal, kein Internet). Beim Start
  nennt ein Hinweis die Termine von heute, später nur Neues.
- **Browser:** Seiten laufen abgeschottet: kein Zugriff auf OSone oder deine Dateien, keine
  Kamera, kein Mikrofon, keine Downloads. One kann eine Seite anzeigen, aber nicht selbst lesen.
- **Claude steuern:** Jede Steuerung deines Claude braucht dein gesprochenes OK. Diese Funktion
  ist vorbereitet, aber noch nicht aktiv (siehe Abschnitt 11).
- **Lokale KI:** Sprachmodell, Erkennung und Stimme laufen auf deinem Rechner und brauchen nach
  der Installation kein Internet.

## 8. Einstellungen

- **Name der KI** (Vorgabe One).
- **Welche KI antwortet:** „Lokal" (`qwen3.5:4b`) oder „Online mit Claude". Umschalten wirkt ab
  der nächsten Antwort.
- **Claude online:** API-Schlüssel und Modellname eintragen, „Speichern", „Verbindung testen".
  Modellnamen: `claude-sonnet-5-5` (Vorgabe), `claude-haiku-5-5` (schneller, günstiger),
  `claude-opus-5-5` (stärker). Der Schlüssel liegt nur in `~/.osone/brain.json` auf deinem
  Rechner und wird im Fenster nie angezeigt. Er gehört nicht in Chats oder ins Repo.
- **Status:** Ollama, KI-Modell, Sprache, Audio; aktualisiert sich alle paar Sekunden.
- **OSone beenden.**

## 9. Wo was liegt

| Ort | Inhalt |
|---|---|
| `/opt/OSone` | das Programm |
| `~/.local/share/osone` | Dienste, Sprachmodelle, Protokolle |
| `~/.config/osone` | Verbindungsdaten der App |
| `~/.osone` | Profil, Gedächtnis, Mail-Zugang (`mail.json`), KI-Wahl (`brain.json`), Bildordner (`photos.json`) |
| `~/.cache/osone/thumbs` | Vorschaubilder |
| `Dokumente/OSone` | deine Office-Dokumente |

Dienste (nur während OSone läuft): `osone-ollama`, `osone-speech`, `osone-livekit`,
`osone-orchestrator`, `osone-voice`, dazu der Container `osone-office`. Protokoll bei Problemen:

```bash
journalctl --user -u osone-voice -n 60 --no-pager
```

## 10. Aufbau (für Technik-Interessierte)

- **App:** Electron, React, Three.js.
- **Orchestrator:** FastAPI auf `127.0.0.1:8787`; verwaltet Zustand, Gedächtnis, Apps, Prüfungen.
- **Sprach-Arbeiter:** LiveKit Agents; Erkennung und Stimme über einen lokalen Speaches-Server,
  Audio über einen lokalen LiveKit-Server.
- **Gehirn:** Ollama (lokal) oder die Anthropic-API (online), pro Antwort umschaltbar.
- **Office:** Euro-Office-Dokumentenserver in einem Podman-Container, nur auf 127.0.0.1.
- **Bau:** GitHub Actions baut das .deb, installiert es zur Probe auf einem Ubuntu-Rechner,
  prüft die Dienste, das echte Fenster (Gespräch beitreten, jeden Reiter öffnen, One im Reiter
  Karten anschreiben), Office (öffnen, tippen, speichern) und den Deinstaller und veröffentlicht
  das Release `v<Version>`. Die
  Versionsnummer steht in der Datei `VERSION` und gilt für Paket, Release und Anzeige.

## 11. Bekannte Grenzen

- Die Spracherkennung (kleines Modell) verhört sich gelegentlich, besonders bei kurzen Wörtern.
- Spricht One gerade und es wird im Raum geredet, kann sie unterbrochen werden, auch wenn der
  Satz ohne Namen danach übergangen wird.
- Nicht an deinem Rechner geprüft, weil das nur dort geht: IONOS-Anmeldung, dein echter
  Kalender (Serientermine mit ungewöhnlichen Regeln können fehlen), Spotify-Steuerung,
  Dateimanager und Kalender öffnen, deine echten Bilder, der Browser, die Sprachbefehle über das
  Mikrofon, Claude online mit deinem Schlüssel.
- Office ist auf einem Ubuntu-Rechner bei GitHub geprüft (anlegen, öffnen, tippen, speichern),
  aber noch nicht auf deinem Rechner. Der erste Start nach dem Einrichten dauert etwa eine Minute.
- Photos zeigt JPG, PNG, WebP, GIF und AVIF, keine RAW-Dateien. Angezeigt wird nur, nicht
  bearbeitet.
- Schwarm zeigt das Gedächtnis und seine Verknüpfungen. Die inneren Gewichte des Sprachmodells
  lassen sich nicht sinnvoll darstellen.
- Hintergrund-Helfer (Hermes), die Steuerung deines Claude und Ones eigenes Lesen von
  Internetseiten sind vorbereitet, aber noch nicht eingerichtet.
- Die integrierte Grafik wird für das Sprachmodell nicht genutzt; es rechnet auf der CPU.

## 12. Versionen

| Version | Inhalt |
|---|---|
| 0.2.0 | Erste Fassung als .deb: geführte Einrichtung, lokale KI, Stimme Ramona, Mikro-Schalter, Datum, Wetter, Gedächtnis, Einstellungen, lokale KI oder Claude, Deinstaller, Versionsnummer |
| 0.2.1 | Korrektur für Claude online (Notfallsatz „ich hatte dich kurz verloren") |
| 0.3.0 | Reiter Apps: IONOS-Mail (nur lesen), Kalender, Musik, n-tv, Spotify; Browser in OSone |
| 0.3.1 | Post zeigt das IONOS-Postfach, Dateimanager, Bildbibliothek, Gedächtnis-Graph, Gespräch als Text, Reiter Browser, Kalender-App öffnen |
| 0.4.1 | Start als maximiertes Fenster statt Vollbild |
| 0.5.1 | Reiter Wetter, Euro-Office in eigenem Fenster, Hinweis bei Sätzen ohne Namen, verhörte Schreibweisen von „One" am Satzanfang, Funktionsprüfung aller Reiter im Bau |
| 0.5.0 | Reiter Office mit Euro-Office, Internet-Anzeige oben rechts, One tritt dem Gespräch immer bei (auch bei hoher Prozessorlast), Korrektur im Reiter Karten, Test des echten Fensters im Bau |
| 0.4.0 | Nur mit Namen, Mute/Computer, Gute Nacht nur mit Namen, Vollbild, Reiter Photos und Dein Tag, Spotify als Player, Mail-Prüfung alle 30 Minuten, Kalender-Prüfung beim Start und alle 4 Stunden |

## 13. Geplant

- **Rust-Version:** als eigene Schiene neben dem bisherigen Paket. Erster Stand: die App selbst
  (Fenster und Audio) in Rust, die Oberfläche bleibt. Steuerdienst und Sprach-Arbeiter folgen.
- **Später:** Hintergrund-Helfer einrichten, damit One Claude mit gesprochenem OK steuern und
  Internetseiten selbst lesen kann.
