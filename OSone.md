# OSone

Stand: Version 0.9.6 · 5. Dezember 2026

OSone ist ein sprachgesteuertes persönliches System für Ubuntu/GNOME im Stil des Films „Her".
Die KI heißt **One**. Sie spricht Deutsch, läuft mit lokaler KI auf deinem Rechner und kann
wahlweise Claude online benutzen. Grundlage ist das Projekt `nickvasilescu/os1-her`; der Code
liegt im privaten GitHub-Repo `zc7ryr6ms4-eng/Osone`.

## 1. Auf einen Blick

| | |
|---|---|
| Programm | OSone (Paket `osone`, Start über das App-Menü oder `osone`) |
| KI | One: weiblich, 31, freundlich, humorvoll, genau; kennt sich mit Linux, Ubuntu und GNOME aus |
| Stimme | Ramona (Piper, `speaches-ai/piper-de_DE-ramona-low`, 16 kHz); wahlweise High-Res-Stimmen mit 48 kHz (Silero) |
| Spracherkennung | faster-whisper small, lokal |
| Lokales Sprachmodell | `qwen3.5:4b` über Ollama |
| Online-KI (wahlweise) | Claude, umschaltbar in den Einstellungen, auch während OSone läuft |
| Rechner | AMD Ryzen 5 7640HS, Radeon 760M, 27,69 GiB RAM |
| Dienste | laufen nur, solange OSone geöffnet ist |

## 2. Installieren, aktualisieren, entfernen

```bash
sudo apt install ./osone_0.9.6_amd64.deb     # installieren oder aktualisieren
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

One hört zu, sobald das Mikrofon an ist, und antwortet auf alles, was du sagst. Ein Name oder ein
Weckwort ist nicht nötig.

| | |
|---|---|
| Sprechen | Einfach reden; eine kurze Pause beendet deinen Satz. |
| Schreiben | Im Reiter Karten kannst du One auch schreiben. |
| Gute Nacht | „Gute Nacht" verabschiedet One; von sich aus verabschiedet sie sich nicht. |
| Mikro-Schalter | Unten rechts; schaltet das Mikrofon ab, wenn One nicht zuhören soll. |

Da One auf alles reagiert, was sie hört, antwortet sie auch auf Gespräche im Raum oder den
Fernseher. Dafür ist der Mikro-Schalter da.

### Die drei festen Sprechregeln (seit 0.9.2)

Diese Regeln setzt das Programm selbst durch. Sie gelten deshalb immer, mit Claude online und mit
dem lokalen Modell, und stehen zusätzlich in Ones Anweisungen:

1. **Erst die ganze Antwort, dann sprechen.** One spricht erst, wenn ihre Antwort vollständig
   fertig ist. Vorher hörst du nichts; die Laufzeile oben zeigt, dass sie nachdenkt.
2. **Langsam und klar vorlesen.** Das Sprechtempo ist „langsam" (in den Einstellungen änderbar:
   sehr langsam, langsam, normal). Vor dem Sprechen wird der Text fürs Ohr umgeschrieben: Zahlen,
   Uhrzeiten, Einheiten und Abkürzungen als Wörter, keine Zeichen, Emojis oder Webadressen.
   Zwischen den Sätzen liegt eine deutliche Pause.
   **Offener Punkt:** Auf dem Testrechner liest die Standardstimme Ramona seit dem 4. Dezember im
   langsamen Tempo nicht mehr langsamer als im normalen (in 0.9.2 war sie es noch). Die Ursache ist
   noch nicht gefunden. Die 48-kHz-Stimmen sind nicht betroffen.
3. **Ganz zuhören.** One antwortet erst, wenn du zu Ende gesprochen hast. Eine Sprechpause zählt
   erst nach 1,4 Sekunden Stille als Ende (einstellbar über `OSONE_LISTEN_PAUSE` in der `.env`).

**Standardstimme seit 0.9.2: Eva (48 kHz).** Im Sprachtest liest jede Stimme zehn Sätze langsam
vor, die Spracherkennung schreibt sie zurück, und die Wörter werden verglichen. Auf dem
Testrechner wurden bei Eva 95 % der Wörter exakt verstanden (98,9 % der Buchstaben), bei der
Standardstimme Ramona je nach Lauf 77 bis 88 % der Wörter. Deshalb spricht One mit Eva, solange du in den
Einstellungen nichts anderes gewählt hast; Ramona bleibt wählbar und springt ein, wenn der
Dienst der 48-kHz-Stimmen nicht läuft. Der Test läuft bei jedem Bau; versteht die Erkennung die
48-kHz-Eva schlechter als 95 % (gezählt nach Buchstaben), gibt es kein Paket.

In 0.9.3 und 0.9.4 war vorübergehend die Piper-Stimme Eva (16 kHz) die Standardstimme, und 0.9.4
hatte eine „eigene Stimme“ aus einer Aufnahme. Beides ist seit 0.9.5 wieder entfernt; es gilt die
alte Stimmenliste.

### Alles per Stimme

Der Sinn von OSone ist, dass du alles im Programm mit der Stimme steuerst. Diese Sätze führt das
Programm selbst aus, unabhängig vom Sprachmodell (sie funktionieren genauso getippt im Reiter
Deine Karten):

| Du sagst | Es passiert |
|---|---|
| „Wie ist das Wetter?", „Wie wird das Wetter morgen in Köln?", „Brauche ich eine Jacke?" | One holt die Werte vom Wetterdienst und sagt sie dir |
| „Zeig mir Dein Tag", „Öffne den Reiter Gedächtnis", „Geh zu Deine Photos" | Der Reiter öffnet sich, One sagt das Wichtigste daraus |
| „Starte Firefox", „Öffne GIMP" | Das Programm startet in seinem eigenen Fenster |
| „Merk dir, dass …", „Kannst du dir merken, dass …", „Trag ins Gedächtnis ein, dass …" | Neuer Eintrag im Gedächtnis |
| „Ändere im Gedächtnis Bello in Rex" | Der Eintrag wird geändert und gespeichert |
| „Vergiss, dass …", „Lösche den Eintrag … aus dem Gedächtnis" | Der Eintrag wird entfernt (nur wenn genau einer passt) |
| „In Zukunft …", „Ab jetzt …", „Lerne: …" | One lernt eine Regel für ihr Sprechen und Handeln |

Dazu kommen die Befehle für E-Mail, Kalender, Nachrichten, Spotify, Browser und Office aus
Abschnitt 5. Claude online und das lokale Modell können dieselben Dinge außerdem von sich aus
tun, wenn es zur Frage passt: jeden Reiter öffnen und lesen, Wetter holen, im Web suchen,
Programme starten, Gedächtnis-Einträge anlegen, ändern und entfernen.

### Laufzeile

Oben in der Mitte zeigt eine Laufzeile immer, was One gerade tut: „One hat zugehört: …", „One denkt
nach", „One sucht im Internet: …", „One liest den Reiter …", „One spricht", „One hört zu".

### One lernt dazu

Ein Sprachmodell kann sich im Betrieb nicht selbst umschreiben. Lernen heißt hier: Was du One
beibringst, wird auf deinem Rechner gespeichert und ihr bei jeder Antwort mitgegeben. Es gilt
damit in jedem späteren Gespräch, für Claude online und für das lokale Modell. Außerdem kennt One
jetzt das Programm: seinen Sinn, alle Reiter und was sie darin tun kann. Was sie gelernt hat,
steht in den Einstellungen unter „Was One gelernt hat" und lässt sich dort entfernen oder ergänzen.

## 4. Die Reiter

In dieser Reihenfolge stehen sie in der Leiste unten:

| Nr. | Reiter | Inhalt |
|---|---|---|
| 1 | Reden | Das Gespräch mit One. |
| 2 | Start | Übersicht und Vorschläge. „Zeig mir meinen Posteingang" öffnet die Post, „Zeig mir deinen Computer" den Dateimanager von Ubuntu. |
| 3 | Dein Tag | Links der heutige Tag von 08:00 bis 24:00 Uhr mit Markierung der aktuellen Uhrzeit, rechts die Woche (die sechs folgenden Tage), darunter die Frage „Soll ich den Kalender öffnen?". |
| 4 | Dein Wetter | Aktuelles Wetter mit Stationswerten (Luftdruck mit Trend, Wind mit Windrose und Böen, Luftfeuchte und Taupunkt, Bewölkung und Sichtweite, Niederschlag, UV-Index, Sonnenschein, gefühlte Temperatur), die nächsten 24 Stunden als Kurve mit Regenrisiko und sieben Tage. |
| 5 | Schwarm | Ones Gedächtnis als Graph: One, KI-Modelle, Bereiche, Erinnerungen und verbindende Wörter. Die Knotengröße ist das Gewicht (Zahl der Verbindungen). |
| 6 | Deine Karten | Das Gespräch als Text, mit der KI, die geantwortet hat, und einem Feld zum Schreiben. |
| 7 | Post | Posteingang des IONOS-Kontos, ungelesene hervorgehoben. Nur lesend. |
| 8 | Deine Messages | Startet das Programm Whatsie (WhatsApp) in einem eigenen Fenster. Auch per Stimme: „Öffne Deine Messages“ oder „Öffne WhatsApp“. Ist Whatsie nicht installiert, sagt OSone das in der Laufzeile und nennt den Befehl `sudo snap install whatsie`. One kann in Whatsie weder lesen noch schreiben. |
| 9 | Meine Musik | Öffnet das Programm Spotify auf deinem Rechner. Auch per Stimme: „Öffne Meine Musik“. Abspielen, Pause und nächster Titel gehen wie bisher per Stimme oder im Reiter Apps. Ist Spotify nicht installiert, sagt OSone das in der Laufzeile. |
| 10 | Gedächtnis | Was One sich merkt; Einträge hinzufügen und löschen. Das Modell bekommt sie bei jeder Antwort mit. |
| 11 | Deine Photos | Bildbibliothek für `/run/media/tuxlux/Volume/bilder 2026` samt Unterordnern: Raster, Lupe mit Filmstreifen, Pfeiltasten. Ein Klick auf den Pfad wählt einen anderen Ordner. |
| 12 | Apps | E-Mail, Kalender, Nachrichten, Spotify, Browser, jeweils mit eigenem Symbol (siehe Abschnitt 5). Darunter, nach einem Trennstrich, alle Programme dieses Rechners nach Gruppen. |
| 13 | Office | Euro-Office in OSone: Texte, Tabellen, Präsentationen und PDFs aus `Dokumente/OSone` (siehe Abschnitt 6). |
| 14 | Browser | Der Browser in OSone. |

„Mein Ubuntu" und „Stimme" erreichst du über die Einstellungen.

**Unten links** stehen Version, Tag, Uhrzeit und daneben das Wetter für deinen Ort. Das Wetter wird
beim Start und danach alle 30 Minuten von selbst geladen; ein Klick darauf öffnet „Dein Wetter".

**Unten rechts:**
- **Einstellungen**, mit einem kleinen Zahnrad, das sich dreht.
- **Mikrofon:** ein Symbol eines Studio-Sprechermikrofons, dahinter die Signalstärke als acht
  Balken, die dem folgen, was das Mikrofon hört. Ein Klick schaltet das Mikrofon aus und an.

**Oben rechts** erscheint „Internet" mit einem kleinen rotierenden weißen Kreis, solange OSone
online ist (Mail, Nachrichten, Claude, Wetter, Browser, Download von Euro-Office).

**Gestaltung:** Alle Karten sind Milchglas, zu 20 % durchscheinend. „Deine Photos" und der Schwarm
sind in den OSone-Farben gehalten. Die Symbole in Apps sind eigene Zeichnungen, keine Markenlogos.

**Start:** Alle Vorschläge stehen in einer Zeile und werden bei schmalem Fenster kleiner. Die dünne Linie liegt immer zwischen der oberen Zeile (laufende Arbeit oder der Satz
„Alles ist ruhig") und den Vorschlägen darunter, bei jeder Fenstergröße.

## 5. Apps und Sprachbefehle

| App | Was geht | Beispiel |
|---|---|---|
| E-Mail (IONOS) | Posteingang lesen: Absender, Betreff, Datum, ungelesen | „Habe ich neue Mails?" |
| Kalender | Termine aus der Ubuntu-App „Kalender", auch eingebundene Online-Konten | „Was steht morgen an?" |
| Kalender-App | öffnen | „Öffne den Kalender" |
| Spotify | öffnen, abspielen, Pause, weiter, zurück, was läuft | „Spiel Musik" · „Nächstes Lied" |
| Nachrichten | Schlagzeilen immer von n-tv.de, One liest vor | „Lies mir die Nachrichten vor" |
| Browser | Seite oder Websuche in OSone anzeigen | „Such im Internet nach …" · „Öffne n-tv.de" |
| Dateien | Dateimanager von Ubuntu öffnen | „Zeig mir deinen Computer" |
| Bilder | Reiter Photos zeigen | „Zeig mir meine Bilder" |
| Office | Reiter Office öffnen | „Öffne Office" |
| Merken | Eintrag ins Gedächtnis | „Merk dir, dass …" |

**E-Mail einrichten:** Reiter Apps → E-Mail-Adresse und Passwort eintragen (`imap.ionos.de`,
Port 993 sind voreingestellt) → „Anmelden". Gespeichert wird nur bei erfolgreicher Anmeldung, in
`~/.osone/mail.json`, nur für dich lesbar. Das Postfach wird schreibgeschützt geöffnet: nichts
wird gesendet, verschoben, gelöscht oder als gelesen markiert.

**Programme auf diesem Rechner:** Im Reiter Apps steht unter einem Trennstrich jedes Programm,
das auch das Ubuntu-Menü zeigt, sortiert nach Gruppen: E-Mail, Browser, Office, Musik & Video,
Grafik & Photos, Entwicklung, System, Zubehör, Spiele. Jedes Programm hat ein rundes
Milchglas-Symbol mit der OSone-Zeichnung seiner Gruppe und den Namen darunter. Ein Klick auf das
Symbol startet das Programm in seinem eigenen Fenster. Die Liste wird bei jedem Start von OSone
und bei jedem Öffnen des Reiters neu eingelesen; was seit dem letzten Start dazugekommen ist,
trägt die Marke „neu". Gelesen werden nur die Menüeinträge (`.desktop`-Dateien); gestartet werden
kann nur, was in der Liste steht.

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

- **Internet ohne Nachfrage** (seit 0.9.1, so von dir bestellt). OSone und One gehen ins Internet,
  wann immer es nötig ist: E-Mail, Nachrichten, Websuche, Webseiten, Wetter. Rechts oben steht
  dabei „Internet". Gelesen wird nur von öffentlichen Adressen; dein eigener Rechner und dein
  Heimnetz werden auf diesem Weg nie abgerufen.
- **Von selbst geprüft:** Neue E-Mails alle 30 Minuten (bei neuer Post erscheint kurz ein Hinweis),
  das Wetter beim Start und alle 30 Minuten.
- **One sucht selbst.** Braucht One für eine Antwort etwas Aktuelles oder ist sie unsicher, sucht
  sie von sich aus im Web (DuckDuckGo, ersatzweise Wikipedia) und kann eine gefundene Seite lesen,
  bis zu drei Mal je Antwort. Das gilt für Claude online und für das lokale Modell. Sagst du
  „Such im Internet nach …", sucht sie, zeigt die Suche im Browser-Reiter und sagt dir das Ergebnis.
- **Gedächtnis:** Einträge entstehen per Stimme („Merk dir, dass …" und ähnliche Sätze), durch One
  selbst, wenn du etwas Bleibendes erzählst, oder im Reiter Gedächtnis. Dort hat jeder Eintrag
  „Bearbeiten" (Text ändern, „Speichern") und „Vergessen…". Per Stimme geändert oder gelöscht
  wird nur, wenn genau ein Eintrag passt; sonst fragt One nach.
- **Wetter:** One kennt den Ort aus den Einstellungen und fragt den Wetterdienst (Open-Meteo)
  direkt, statt im Web zu suchen. Mit Ortsnamen im Satz gilt der genannte Ort.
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
- **Ort für das Wetter:** Stadt und Land suchen und auswählen (Vorgabe Bergheim, NRW).
- **ElevenLabs (online, seit 0.9.6):** One kann mit einer Stimme aus deinem eigenen
  ElevenLabs-Konto sprechen. So gehst du vor:
  1. Einstellungen → „ElevenLabs (online)": API-Schlüssel eintragen, „Schlüssel speichern". OSone
     prüft ihn sofort bei ElevenLabs und speichert ihn nur, wenn er angenommen wird.
  2. „Stimme aus deinem Konto" wählen (deine eigenen stehen oben) und, wenn du willst, das
     Sprachmodell von ElevenLabs.
  3. Oben unter „Stimme von One" die Zeile „… · ElevenLabs (online)" wählen; dort gibt es auch
     die Hörprobe. Gilt ab dem nächsten Gespräch.
  Was du wissen musst: Der Text jeder Antwort von One geht dafür an ElevenLabs und zählt dort
  gegen dein Kontingent (auch jede Hörprobe). Der Schlüssel liegt nur auf deinem Rechner in
  `~/.osone/eleven.json`, nur für dich lesbar; das Fenster bekommt ihn nie zurück, und er ist
  nicht Teil des Pakets oder des Repositorys. Kann ElevenLabs nicht sprechen (kein Internet,
  Kontingent leer, Schlüssel widerrufen), spricht One denselben Satz mit einer lokalen Stimme,
  und die Einstellungen zeigen den Grund. „Schlüssel entfernen" löscht ihn von deinem Rechner.
  Das Sprechtempo von OSone wirkt bei dieser Stimme nicht; Tempo und Klang stellst du bei
  ElevenLabs an der Stimme ein.
- **Sprechtempo:** sehr langsam, langsam (Regel) oder normal; gilt ab dem nächsten Gespräch.
- **Was One gelernt hat:** die Regeln, die du ihr beigebracht hast, zum Entfernen und Ergänzen.
- **Stimme von One:** die Standardstimme Ramona (16 kHz) oder eine High-Res-Stimme mit 48 kHz:
  Eva, Hokuspokus, Karlsson, Friedrich, Bernd. Neben jeder Stimme steht „Probe hören". Die Wahl
  gilt ab dem nächsten Gespräch (Mikro aus und wieder an). Läuft der High-Res-Dienst nicht,
  spricht One von selbst wieder mit Ramona.
- **Weitere Bereiche:** „Mein Ubuntu" und „Stimme".
- **Welche KI antwortet:** „Lokal" (`qwen3.5:4b`) oder „Online mit Claude". Umschalten wirkt ab
  der nächsten Antwort.
- **Claude online:** API-Schlüssel und Modellname eintragen, „Speichern", „Verbindung testen".
  Modellnamen: `claude-sonnet-5-5` (Vorgabe), `claude-haiku-5-5` (schneller, günstiger),
  `claude-opus-5-5` (stärker). Der Schlüssel liegt nur in `~/.osone/brain.json` auf deinem
  Rechner und wird im Fenster nie angezeigt. Er gehört nicht in Chats oder ins Repo.
- **Status:** Ollama, KI-Modell, Sprache, Audio; aktualisiert sich alle paar Sekunden.
- **OSone beenden.**
- **Ursprung:** ganz unten stehen der erste Entwickler Nick Vasilescu (GitHub `nickvasilescu`,
  Ursprungsprojekt `os1-her`, MIT-Lizenz) und der Dank an ihn.

## 9. Wo was liegt

| Ort | Inhalt |
|---|---|
| `/opt/OSone` | das Programm |
| `~/.local/share/osone` | Dienste, Sprachmodelle, Protokolle |
| `~/.config/osone` | Verbindungsdaten der App |
| `~/.osone` | Profil, Gedächtnis, Mail-Zugang (`mail.json`), KI-Wahl (`brain.json`), Bildordner (`photos.json`), bekannte Programme (`programs.json`), Stimmwahl (`voice.json`), Wetter-Ort (`place.json`), Gelerntes (`lessons.json`), High-Res-Stimmmodell (`hires/`) |
| `~/.cache/osone/thumbs` | Vorschaubilder |
| `Dokumente/OSone` | deine Office-Dokumente |

Dienste (nur während OSone läuft): `osone-ollama`, `osone-speech`, `osone-hires`, `osone-livekit`,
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

- **High-Res-Stimmen:** Sie kommen vom Modell Silero `v3_de` und laufen lokal (Dienst `osone-hires`,
  `127.0.0.1:8001`, rund 0,9 GB zusätzlich). Ramona selbst gibt es nicht in 48 kHz; die
  High-Res-Stimmen sind andere Sprecher. Ausgegeben wird 48 kHz mit 16 Bit: Die Tonstrecke von
  OSone arbeitet mit 16 Bit, 24 Bit sind dort nicht möglich. Die Silero-Stimmen stehen unter
  CC BY-NC 4.0 (nur nicht-kommerzielle Nutzung). Zahlen, Uhrzeiten und Zeichen wie % oder °C
  werden vor dem Sprechen in Wörter umgesetzt. Das Sprechtempo kennt bei diesen Stimmen nur die
  Stufen des Modells (normal, langsam, sehr langsam).

- Die Spracherkennung (kleines Modell) verhört sich gelegentlich, besonders bei kurzen Wörtern.
- Spricht One gerade und es wird im Raum geredet, wird sie unterbrochen und antwortet darauf.
- Nicht an deinem Rechner geprüft, weil das nur dort geht: IONOS-Anmeldung, dein echter
  Kalender (Serientermine mit ungewöhnlichen Regeln können fehlen), Spotify-Steuerung,
  Dateimanager und Kalender öffnen, deine echten Bilder, der Browser, das Gespräch über das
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

- **Sprechregeln:** Weil One erst nach der ganzen Antwort spricht, dauert es bis zum ersten Wort
  länger als vorher, besonders bei langen Antworten und beim lokalen Modell.
- **Eigenes Handeln der Modelle:** Die Sätze aus „Alles per Stimme" führt das Programm selbst aus.
  Was ein Modell darüber hinaus von sich aus tut (zum Beispiel ohne Aufforderung suchen), hängt
  vom Modell ab; kleine lokale Modelle tun das unzuverlässig.

## 12. Versionen

| Version | Inhalt |
|---|---|
| 0.2.0 | Erste Fassung als .deb: geführte Einrichtung, lokale KI, Stimme Ramona, Mikro-Schalter, Datum, Wetter, Gedächtnis, Einstellungen, lokale KI oder Claude, Deinstaller, Versionsnummer |
| 0.2.1 | Korrektur für Claude online (Notfallsatz „Ich hatte dich kurz verloren") |
| 0.3.0 | Reiter Apps: IONOS-Mail (nur lesen), Kalender, Musik, n-tv, Spotify; Browser in OSone |
| 0.3.1 | Post zeigt das IONOS-Postfach, Dateimanager, Bildbibliothek, Gedächtnis-Graph, Gespräch als Text, Reiter Browser, Kalender-App öffnen |
| 0.4.1 | Start als maximiertes Fenster statt Vollbild |
| 0.6.1 | Milchglas für alle Karten, Symbole in Apps, Dein Tag mit Tag links und Woche rechts samt Frage zum Kalender, Stationswerte und 24-Stunden-Kurve in Dein Wetter, Deine Photos im OSone-Design, alle Vorschläge auf Start in einer Zeile |
| 0.7.0 | Apps: alle Programme des Rechners nach Gruppen mit OSone-Symbol als Startknopf, neue Programme werden bei jedem Start erkannt und markiert; Einstellungen: Ursprung und Dank an Nick Vasilescu |
| 0.9.0 | High-Res-Stimmen mit 48 kHz (Silero) zur Wahl in den Einstellungen, mit Hörprobe; Ramona bleibt Standard und Rückfall |
| 0.9.1 | Internet ohne Nachfrage; One sucht selbst im Web und liest Seiten (Claude online und lokales Modell); „Such im Internet nach …" liefert eine gesprochene Antwort; One trägt Bleibendes selbst ins Gedächtnis ein |
| 0.9.6 | ElevenLabs als Online-Stimme: Schlüssel und Stimme aus dem eigenen Konto in den Einstellungen, Hörprobe, lokale Stimme als Rückfall |
| 0.9.5 | (nicht einzeln veröffentlicht, in 0.9.6 enthalten) Zurück zur alten Stimmenliste: Ramona (16 kHz) als Standardstimme und Rückfall, Eva (48 kHz) voreingestellt, dazu Hokuspokus, Karlsson, Friedrich und Bernd; die eigene Stimme aus 0.9.4 und alles dazu (Dienst, Programmteile, erzeugte Stimme) wird beim Update entfernt |
| 0.9.4 | Eigene Stimme aus einer Aufnahme (in 0.9.5 wieder entfernt) |
| 0.9.3 | Neue Reiter „Deine Messages“ (startet Whatsie für WhatsApp) und „Meine Musik“ (öffnet Spotify); Piper-Stimme Eva als Standardstimme (in 0.9.5 zurückgenommen) |
| 0.9.2 | Drei feste Sprechregeln (erst ganze Antwort, langsam vorlesen, ganz zuhören); alles per Stimme: Wetter, jeder Reiter, Programme, Gedächtnis anlegen/ändern/löschen; Bearbeiten im Reiter Gedächtnis; Laufzeile oben; One lernt Regeln und kennt das Programm; Text wird fürs Ohr umgeschrieben; strenger Sprachtest im Bau |
| 0.6.0 | Wetter automatisch neben Tag und Uhrzeit, Ort in den Einstellungen, neue Reihenfolge und Namen der Reiter, „Mein Ubuntu" und „Stimme" in den Einstellungen, Dein Tag von 08:00 bis 24:00 Uhr, Zahnrad bei Einstellungen, Mikrofon-Symbol mit Signalstärke, Linie auf Start immer zwischen den beiden Zeilen, Schwarm in den OSone-Farben |
| 0.5.1 | Reiter Wetter, Euro-Office in eigenem Fenster, One antwortet wieder auf alles ohne Namen (Namen-Regel, Mute und Computer entfernt), Funktionsprüfung aller Reiter im Bau |
| 0.5.0 | Reiter Office mit Euro-Office, Internet-Anzeige oben rechts, One tritt dem Gespräch immer bei (auch bei hoher Prozessorlast), Korrektur im Reiter Karten, Test des echten Fensters im Bau |
| 0.4.0 | Nur mit Namen, Mute/Computer, Gute Nacht nur mit Namen, Vollbild, Reiter Photos und Dein Tag, Spotify als Player, Mail-Prüfung alle 30 Minuten, Kalender-Prüfung beim Start und alle 4 Stunden |

## 13. Geplant, zurückgestellt, offen

Stand 4. Dezember 2026.

**Geplant**

- Hintergrund-Helfer einrichten, damit One dein Claude mit gesprochenem OK steuern kann. Diese
  Regel gilt weiter: Jedes Steuern von Claude braucht dein gesprochenes OK.

**Angefragt und zurückgestellt** (nichts davon ist gebaut, das Programm ist dafür nicht verändert)

| Vorhaben | Was es wäre | Geschätzter Aufwand |
|---|---|---|
| Rust-Hülle | Das Fenster läuft mit Tauri (Rust) statt Electron; Oberfläche und Dienste bleiben. Ein Anfang liegt im Zweig `rust`, der Bau scheitert dort bisher an der Tauri-Bibliothek. Ungeklärt ist, ob Mikrofon und Sprachverbindung im Tauri-Fenster unter Linux gehen. | 1 bis 2 Tage, bei Problemen mit dem Mikrofon 2 bis 4 Tage mehr |
| Alles in Rust | Auch Steuerdienst und Sprach-Arbeiter neu in Rust. Die Sprachbibliothek, auf der One aufbaut, gibt es so nicht für Rust. | 3 bis 6 Wochen |
| OSone unter COSMIC | Dasselbe Paket läuft unter GNOME und unter COSMIC. Anzupassen wären: Programme starten, Dateimanager, Kalender-App, Programmliste, Ones Wissen über den Desktop. | etwa 1 Tag |
| OSone als eigene Sitzung | Am Anmeldebildschirm wählbar, startet im Vollbild ohne Desktop darunter. | 3 bis 5 Tage |
| OSone als ganze Desktop-Umgebung | Eigenes Rust-Projekt auf COSMIC-Basis. | mehrere Wochen |

Kosten entstehen dabei nur über dein Claude-Kontingent und über die Bauläufe bei GitHub: Im
kostenlosen Tarif sind bei privaten Repositories 2.000 Minuten im Monat enthalten, danach kostet
eine Linux-Minute 0,006 US-Dollar (Stand der GitHub-Angaben vom Dezember 2026). Ein voller Bau
von OSone dauert 40 bis 60 Minuten.

**Weitere Stimmen, gemessen und nicht eingebaut**

| Stimme | Verstanden im Sprachtest | Tempo auf dem Testrechner | Anmerkung |
|---|---|---|---|
| Kitten TTS 2 Mini, Stimme Lena | 99 % | 2,5-fache Echtzeit | 24 kHz, freie Lizenz (Apache 2.0), sehr große Installation |
| Supertonic 3, Stimme F3 | 98 % | 6-fache Echtzeit | 44,1 kHz, Lizenz mit Nutzungsauflagen |
| Phonon 40m German | nicht gemessen | laut Hersteller schnell | 24 kHz, nur nicht-kommerziell, Zugang nur mit Anmeldung |
| MOSS-TTS-Nano | nicht gemessen | 0,2-fache Echtzeit | für Gespräche zu langsam |

Eine Ramona in 48 kHz gibt es nicht. 24 Bit sind in der Tonstrecke von OSone nicht möglich.

## 14. Was geprüft ist und was nicht

**Bei jedem Bau geprüft** (Ubuntu 26.04 auf einem Testrechner, Version 0.9.6: alles bestanden)

- 177 Einzeltests der Dienste.
- Echte Installation des Pakets, Start aller Dienste.
- 32 Prüfungen im echten Fenster gegen die echten Dienste: alle Reiter (auch Deine Messages und Meine Musik), Apps, Programmliste,
  Photos, Gedächtnis (anlegen, per Stimme ändern und löschen, im Fenster bearbeiten), Dein Tag,
  Dein Wetter, Office-Status, Einstellungen, Stimmenwahl, Sprechtempo, Mikrofon-Anzeige,
  Chat in Deine Karten, Nachrichten ohne Rückfrage, Websuche und Seite lesen, Wetter per Satz,
  Reiter öffnen und lesen, Laufzeile, Lernen.
- Sprachtest: Jede Stimme liest zehn Sätze langsam, die Spracherkennung schreibt sie zurück.
  Exakt verstandene Wörter: Eva 95 %, Hokuspokus und Karlsson knapp 99 %, Friedrich und Bernd
  knapp 96 %, Ramona je nach Lauf 77 bis 88 %. Fällt die Standardstimme unter 95 % (gezählt nach
  Buchstaben), entsteht kein Paket.
- Office: Öffnen, Tippen und Speichern eines Dokuments in Euro-Office (eigener Prüflauf).

**Nicht prüfbar ohne deinen Rechner**

- Claude online mit deinem Schlüssel. Geprüft ist nur der Ablauf gegen eine nachgebaute
  Claude-Antwort. Ob Claude von selbst sucht, Reiter liest oder Einträge anlegt, zeigt erst dein
  Test. Die festen Sätze aus Abschnitt 3 brauchen Claudes eigenes Zutun nicht.
- Ein echtes Gespräch über das Mikrofon, das Zuhören bis zum Satzende und der Klang der Stimmen.
- IONOS-Postfach, dein Kalender, Spotify, dein Bildordner.
- ElevenLabs mit deinem Schlüssel. Deinen Schlüssel benutze ich nicht. Geprüft ist der ganze
  Ablauf gegen eine nachgestellte ElevenLabs-Antwort (Schlüssel prüfen und speichern, Stimmen
  und Modelle listen, sprechen, Hörprobe, Rückfall auf die lokale Stimme) und im echten Fenster,
  dass der echte Dienst einen erfundenen Schlüssel ablehnt. Ob deine Stimme spricht und wie sie
  klingt, zeigt dein erster Satz.
- Der Start von Whatsie und Spotify über die Reiter „Deine Messages“ und „Meine Musik“. Auf dem
  Testrechner sind beide Programme nicht installiert; geprüft ist dort die Meldung dazu und, in
  den Einzeltests, der Startbefehl gegen ein nachgestelltes Programm.
- Euro-Office auf deinem Rechner und das Öffnen im eigenen Fenster der installierten App.
- Das lokale Modell `qwen3.5:4b`. Der Testrechner nutzt ein viel kleineres Modell; es gibt
  geholte Daten teils falsch wieder und sucht nicht zuverlässig von selbst.

**Sicherheit**

- Ein Claude-Schlüssel wird nie ins Paket, ins Repository oder in Dateien dieses Projekts
  geschrieben. Er steht nur auf deinem Rechner in `~/.osone/brain.json`. Der Schlüssel, der
  einmal im Chat stand, sollte in der Anthropic-Konsole ersetzt werden.
- One liest aus dem Internet nur von öffentlichen Adressen; dein Rechner und dein Heimnetz
  werden auf diesem Weg nie abgerufen. Das Postfach wird nur gelesen.
