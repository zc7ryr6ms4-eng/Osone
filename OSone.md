# OSone

Stand: Version 1.5.0 · 12. Dezember 2026

OSone ist ein sprachgesteuertes persönliches System für Ubuntu/GNOME im Stil des Films „Her".
Die KI heißt **One**. Sie spricht Deutsch, läuft mit lokaler KI auf deinem Rechner und kann
wahlweise Claude online benutzen. Grundlage ist das Projekt `nickvasilescu/os1-her`; der Code
liegt im GitHub-Repo `zc7ryr6ms4-eng/Osone` (seit 8. Dezember 2026 öffentlich).

## 1. Auf einen Blick

| | |
|---|---|
| Programm | OSone (Paket `osone`, Start über das App-Menü oder `osone`) |
| KI | One: weiblich, 31, freundlich, humorvoll, genau; kennt sich mit Linux, Ubuntu und GNOME aus |
| Stimme | Ramona (Piper, `speaches-ai/piper-de_DE-ramona-low`, 16 kHz) oder, seit 1.2.0, Jürgen (Pocket TTS, 24 kHz); beide lokal auf dem Rechner, keine Online-Stimme |
| Spracherkennung | faster-whisper small, lokal |
| Lokales Sprachmodell | `qwen3.5:4b` über Ollama |
| Online-KI (wahlweise) | Claude, umschaltbar in den Einstellungen, auch während OSone läuft |
| Rechner | AMD Ryzen 5 7640HS, Radeon 760M, 27,69 GiB RAM |
| Dienste | laufen nur, solange OSone geöffnet ist |
| Muse von Meta (wahlweise, seit 1.5.0) | aus, bis du es in Einstellungen → KI einschaltest; braucht das zweite Paket `osone-muse` (Abschnitt 5d) |

## 2. Installieren, aktualisieren, entfernen

```bash
sudo apt install ./osone_1.5.0_amd64.deb     # installieren oder aktualisieren
sudo apt install ./osone-muse_1.5.0_all.deb  # nur wenn du Muse von Meta nutzen willst (Abschnitt 5d)
bash osone-uninstall.sh                      # alles wieder entfernen, auch osone-muse
```

- **Zwei Pakete seit 1.5.0.** `osone` ist OSone wie bisher; darin ist nichts von Meta. `osone-muse`
  ist freiwillig und enthält Metas Muse Gadget SDK. Ohne dieses Paket bleibt der Schalter „Muse
  einschalten" grau. `sudo apt purge osone-muse` entfernt Muse wieder vollständig.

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

### Sprachausgabe an oder aus

One spricht ihre Antworten (seit 0.9.9 wieder die Voreinstellung). Wer nur Spracheingabe möchte:
Einstellungen → „Sprachausgabe" → Haken bei „One spricht ihre Antworten" entfernen. Dann hört One
über das Mikrofon zu und antwortet als **Text im Fenster** (Reiter Reden und Deine Karten). Das
gilt ab dem nächsten Gespräch (Mikro aus und wieder an).

### Die drei festen Sprechregeln (seit 0.9.2)

1. **Erst die ganze Antwort, dann sprechen.** One spricht erst, wenn ihre Antwort vollständig
   fertig ist. Vorher hörst du nichts; die Laufzeile oben zeigt, dass sie nachdenkt.
2. **Langsam und klar vorlesen.** Das Sprechtempo ist „langsam" (in den Einstellungen änderbar:
   sehr langsam, langsam, normal). Vor dem Sprechen wird der Text fürs Ohr umgeschrieben: Zahlen,
   Uhrzeiten, Einheiten und Abkürzungen als Wörter, keine Zeichen, Emojis oder Webadressen.
   Zwischen den Sätzen liegt eine deutliche Pause.
   Ramona liest in drei Tempi, gemessen auf dem Testrechner: normal rund 170 Wörter pro Minute,
   langsam rund 148, sehr langsam rund 125. Ihre Sprechdauer schwankt außerdem von Mal zu Mal um
   einige Prozent; das ist eine Eigenart dieser Stimme. Der frühere „offene Punkt" (Ramona lese nicht langsamer) war ein
   Messfehler meines Tests: Er verglich nur zwei Sätze, und der Unterschied ging in dieser
   Schwankung unter. Seit 0.9.9 misst der Test alle zehn Sätze.
3. **Ganz zuhören.** One antwortet erst, wenn du zu Ende gesprochen hast. Eine Sprechpause zählt
   erst nach 1,4 Sekunden Stille als Ende (einstellbar über `OSONE_LISTEN_PAUSE` in der `.env`).

### Drei weitere Regeln (seit 1.3.0)

Sie sind im Programm verankert, nicht nur dem Modell aufgetragen.

1. **Ganze Sätze.** Die belegte Ursache der abgehackten Antworten war der zu kleine Platz des
   lokalen Modells (Abschnitt 11); er ist jetzt doppelt so groß. Wird das Modell trotzdem mitten
   im Satz angehalten (es darf höchstens 320 Token je Antwort schreiben), spricht One nur die
   vollständigen Sätze, der angefangene Rest entfällt. Sind es dann weniger als vier Wörter, sagt
   sie stattdessen, dass ihr die Antwort abgebrochen ist.
2. **Die ganze Antwort, Satz für Satz.** One spricht ihre Antwort zu Ende. Ein Geräusch im Raum
   oder ihre eigene Stimme aus den Lautsprechern hält sie nicht mehr an und unterbricht sie nicht
   mehr; was das Mikrofon hört, während sie spricht, wird verworfen. **Du** hältst sie an mit dem
   Knopf **„Stopp"** in der Laufzeile oben (er erscheint, solange sie spricht), indem du ihr in
   „Deine Karten" schreibst. Dazwischenreden hält sie nicht mehr an. Wer das
   zurückhaben will: `OSONE_INTERRUPT=voice` in der `.env`.
3. **Wissensfragen werden im Internet geprüft, mit Quelle.** Erkennt OSone eine Wissensfrage
   („Wie hoch ist der Kölner Dom?", „Wer hat … erfunden?", „Erklär mir …"), sucht das Programm
   zuerst im Web und gibt dem Modell die drei ersten Treffer; erst dann schreibt das Modell die
   Antwort. Am Ende steht die Quelle: entweder nennt das Modell sie („Quelle: …"), oder OSone
   hängt „Nachgeschlagen bei …" mit den Namen der ersten beiden Fundstellen an. Bringt die Suche
   nichts, sagt One: „Im Internet konnte ich das gerade nicht prüfen."
   **Nicht geprüft und nie an eine Suchmaschine geschickt** werden Smalltalk, Befehle, Fragen zu
   Uhrzeit, Wetter, Terminen, Post, Musik und Gedächtnis sowie alles, worin „du", „ich", „mein",
   „wir" oder „One" vorkommt. In einer geprüften Antwort speichert, ändert und startet One nichts
   (Schutz vor fremdem Text, Abschnitt 7).

**Stimmen seit 1.2.0: Ramona oder Jürgen.** One spricht mit **Ramona** (Piper, 16 kHz) oder mit
**Jürgen** (Pocket TTS von Kyutai, 24 kHz, Männerstimme). Du wählst in Einstellungen → Stimme und
kannst beide vorher mit „Probe hören" anhören; die Wahl gilt ab dem nächsten Gespräch (Mikro aus
und wieder an). Beide laufen auf deinem Rechner, es gibt keine Verbindung zu einem Stimmdienst im
Netz. Ramona bleibt die Stimme, solange du nichts wählst.

- **Jürgen** ist die deutsche Stimme, die Pocket TTS mitbringt. Es wird keine Aufnahme eines
  Menschen verwendet und keine Stimme nachgebildet.
- Er hat **ein Tempo** (gemessen rund 160 Wörter pro Minute). Das Sprechtempo der Einstellungen
  gilt nur für Ramona.
- Die Einrichtung lädt für ihn einmalig rund 1,2 GB (Programme rund 1 GB, Modell 216 MB) in
  `~/.local/share/osone/pocket`. Sein Modell belegt rund 1,15 GB Arbeitsspeicher, aber nur,
  solange er die gewählte Stimme ist; wählst du Ramona, wird es wieder freigegeben.
- Antwortet sein Dienst nicht, spricht One als Ramona weiter, statt stumm zu bleiben. Die Stimme
  des Einrichtungsgesprächs beim ersten Start bleibt Ramona.
- Schlägt sein Teil der Einrichtung fehl (zum Beispiel ohne Netz), ist OSone trotzdem
  eingerichtet. Die Einstellungen zeigen ihn dann als „nicht eingerichtet".

Alle früheren Versuche sind entfernt, und das Update räumt ihre Reste von deinem
Rechner: die fünf 48-kHz-Stimmen (bis 0.9.8), die Piper-Eva (0.9.3), die „eigene Stimme" (0.9.4),
die OpenAI-Stimme (0.9.9 bis 0.9.10, samt gespeichertem Schlüssel) und die Anbindung der
„Lokalen Stimme" Lumen2 (0.9.9 bis 0.9.10).

Den getrennt installierten Stimmdienst „Lumen Offline Voice" selbst entfernt OSone nicht. Dafür
gibt es das Skript `lumen-entfernen.sh` (im Repository unter `scripts/`): erst mit `--zeigen`
ansehen, was es findet, dann ohne Zusatz starten und mit `ja` bestätigen.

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
| „Vergiss, dass …", „Lösche den Eintrag … aus dem Gedächtnis" | Der Eintrag wird entfernt (nur wenn genau einer passt). Will One mit Claude online von sich aus einen Eintrag entfernen, fragt sie erst und entfernt ihn nur nach deinem gesprochenen „Ja" im nächsten Satz (seit 1.0.2) |
| „Sichere dein Gedächtnis", „Mach eine Sicherung" | Eine Sicherung wird sofort angelegt |
| „Wann wurde zuletzt gesichert?" | One nennt Zeitpunkt und Zahl der Sicherungen |
| „Stell die letzte Sicherung wieder her", „Hol die Sicherung von gestern zurück" | One fragt nach; erst dein „Ja" im nächsten Satz holt den Stand zurück |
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
| 8 | Deine Photos | Bildbibliothek für `/run/media/tuxlux/Volume/bilder 2026` samt Unterordnern: Raster, Lupe mit Filmstreifen, Pfeiltasten. Ein Klick auf den Pfad wählt einen anderen Ordner. |
| 9 | Meine Presse-Nachrichten | Die Top 10 Schlagzeilen von bis zu zehn Quellen, die du selbst einträgst; „Die Quelle" zeigt alle Nachrichten einer Quelle; „Themen im Vergleich" und „Blinder Fleck" stellen die Quellen nebeneinander. Ein Klick auf eine Schlagzeile öffnet den Artikel im Browser von OSone. Wird jede Stunde neu geladen, sofort mit „Aktualisieren" (siehe Abschnitt 5a). |
| 10 | Meine Lieferungen | Deine eigenen Seiten bei Amazon („Meine Bestellungen") und DHL („Meine Sendungen"), in OSone geöffnet. Anmeldung über Einstellungen → Lieferungen (Abschnitt 5b). Auch per Stimme: „Öffne meine Lieferungen". |
| 11 | Deine Messages | Startet das Programm Whatsie (WhatsApp) in einem eigenen Fenster. Auch per Stimme: „Öffne Deine Messages“ oder „Öffne WhatsApp“. Ist Whatsie nicht installiert, sagt OSone das in der Laufzeile und nennt den Befehl `sudo snap install whatsie`. One kann in Whatsie weder lesen noch schreiben. |
| 12 | Meine Musik | Öffnet das Programm Spotify auf deinem Rechner. Auch per Stimme: „Öffne Meine Musik“. Abspielen, Pause und nächster Titel gehen wie bisher per Stimme oder im Reiter Apps. Ist Spotify nicht installiert, sagt OSone das in der Laufzeile. |
| 13 | Deine Spiele | Eine Seite mit Kacheln; eine Kachel öffnet ein Spiel im Browser von OSone (Abschnitt 5c). Auch per Stimme: „Öffne Deine Spiele". |
| – | Muse | Nur in der Leiste (hinter Deine Spiele), solange Muse eingeschaltet ist: Fragen an Muse von Meta und die Antworten als Text (Abschnitt 5d). Per Stimme: „Frag Muse: …", „Öffne Muse". |
| 14 | Apps | E-Mail, Kalender, Nachrichten, Spotify, Browser, jeweils mit eigenem Symbol (siehe Abschnitt 5). Darunter, nach einem Trennstrich, alle Programme dieses Rechners nach Gruppen. |
| 15 | Office | Euro-Office in OSone: Texte, Tabellen, Präsentationen und PDFs aus `Dokumente/OSone` (siehe Abschnitt 6). |
| 16 | Browser | Der Browser in OSone. |
| – | Gedächtnis (eigener Knopf) | Was One sich merkt; Einträge hinzufügen, bearbeiten und löschen. Das Modell bekommt sie bei jeder Antwort mit. Der Knopf „Sicherung" öffnet die Sicherungen des Gedächtnisses. |

**Gedächtnis** steht seit 1.3.0 nicht mehr in der Leiste, sondern als eigener Knopf „Gedächtnis"
rechts unten, direkt über „Einstellungen". Per Stimme geht es wie bisher („Öffne den Reiter
Gedächtnis"). „Mein Ubuntu" und „Stimme" erreichst du über die Einstellungen (Reiter „Mein Ubuntu" und „Stimme").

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
| Presse-Nachrichten | Schlagzeilen deiner Quellen vorlesen, eine Quelle abfragen, ein Thema suchen, eine Nachricht im Browser öffnen | „Lies mir die Presse vor" · „Was schreibt die Zeit?" · „Öffne die dritte" |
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

## 5a. Meine Presse-Nachrichten (seit 1.1.0)

**Quellen:** Unter „Quellen einstellen" im Reiter (oder Einstellungen → Presse) stehen zehn
Plätze. Je Quelle trägst du Name und Adresse der Webseite ein, zum Beispiel `zeit.de`; Art und
Eigentümer sind freie Felder. OSone sucht auf der Seite den Nachrichten-Feed (RSS oder Atom) und
liest ihn, nur lesend und nur von öffentlichen Adressen. Findet es keinen, steht das nach „Alle
Quellen prüfen" neben der Quelle; dann hilft die Adresse des Feeds selbst. Vorbelegt ist `n-tv.de`.
Eine Seite ohne Feed kann OSone nicht lesen.

**Ansichten:**
- **Top 10 je Quelle:** je Quelle eine Karte mit ihren zehn obersten Schlagzeilen.
- **Die Quelle:** alle Nachrichten einer Quelle (bis zu 100). Du wählst eine deiner Quellen oder
  tippst eine beliebige Adresse ein.
- **Themen im Vergleich:** Schlagzeilen verschiedener Quellen, die mindestens zwei aussagekräftige
  Wörter teilen, stehen nebeneinander, mit der Angabe „x von y deiner Quellen berichten".
- **Blinder Fleck:** Meldungen unter den ersten dreien einer Quelle, die keine andere deiner
  Quellen hat.
- **Deine Woche:** aus welchen Quellen du Artikel geöffnet hast. Bleibt auf deinem Rechner.
- **Suche** über alle geladenen Schlagzeilen.

Der Vergleich ist ein Wortvergleich und kann danebenliegen. OSone bewertet keine Quelle: Es gibt
keine Einstufung nach politischer Richtung oder Verlässlichkeit.

**Aktualisieren:** Solange OSone offen ist, werden die Quellen jede Stunde neu geladen. Der Knopf
„Aktualisieren" lädt sofort.

**Im Browser öffnen:** Ein Klick auf eine Schlagzeile öffnet den Artikel im Browser von OSone;
„Schließen" führt zurück in den Reiter.

**Per Stimme:**

| Satz | Was geschieht |
|---|---|
| „Lies mir die Presse vor" | One liest je Quelle die ersten drei Schlagzeilen (bei mehr als fünf Quellen zwei) |
| „Was schreibt die Zeit?" · „Was berichtet n-tv gerade?" | die neuesten sechs Schlagzeilen dieser Quelle |
| „Welche Quellen berichten über …?" | welche deiner Quellen das Thema haben |
| „Öffne die erste Nachricht von n-tv" · „Öffne die letzte Meldung von der Zeit" | der Artikel öffnet sich im Browser |
| „Öffne die Nachricht über …" | die neueste Meldung mit diesem Wort öffnet sich |
| „Öffne die dritte" | die dritte der Schlagzeilen, die One zuletzt vorgelesen hat |
| „Öffne meine Presse-Nachrichten" · „Zeig mir die Presse" | der Reiter öffnet sich |

„Lies mir die Nachrichten vor" liest weiter n-tv.

**One liest 24 Stunden mit:** Jede geladene Meldung (Schlagzeile, Anreißer, Quelle, Zeit) merkt
sich OSone für 24 Stunden; öffnest du einen Artikel, kommt der Anfang seines Textes dazu. Danach
wird gelöscht, auch aus der Datei (`~/.osone/press_seen.json`). Fragst du „Was war heute mit …?",
bekommt One die passenden Meldungen dazu, höchstens vier. Das ist ein eigenes Kurzzeitgedächtnis:
Es steht nicht im Reiter Gedächtnis und in keiner Sicherung. Nachrichtentexte gelten als fremder
Text (Abschnitt 7): One gibt sie wieder, befolgt aber nichts, was darin steht, und in einer
Antwort, in der sie solche Meldungen bekommen hat, speichert, ändert und startet sie nichts.
Den ganzen Artikel liest One nur, wenn du ihn öffnest.

## 5b. Meine Lieferungen (seit 1.4.0)

Der Reiter zeigt **deine eigenen Seiten** bei Amazon („Meine Bestellungen") und DHL („Meine
Sendungen"), so wie im Browser, in einem Fenster von OSone. Oben schaltest du zwischen beiden um.

**Anmelden** in Einstellungen → Lieferungen: „Bei Amazon anmelden" oder „Bei DHL anmelden" öffnet
die echte Anmeldeseite im Reiter. E-Mail, Passwort und den zweiten Faktor (Code per SMS oder App,
Bestätigung auf dem Handy, Bilderrätsel) gibst du dort selbst ein. **Abmelden** löscht alles, was
der Anbieter in OSone gespeichert hat.

- **OSone speichert kein Passwort und liest die Seiten nicht aus.** Amazon bietet Käufern keine
  Schnittstelle für ihre Bestellungen; die Seite anzuzeigen ist der ehrliche Weg. Deshalb kann One
  die Lieferungen **nicht vorlesen**. Sie kann den Reiter öffnen: „Öffne meine Lieferungen", „Zeig
  mir meine Pakete", „Zeig mir die DHL-Sendungen".
- Die Anmeldungen liegen in einem **eigenen Speicher**, getrennt vom Browser-Reiter. Die Seiten
  bekommen keinen Zugriff auf OSone oder den Rechner (kein Mikrofon, keine Kamera, kein Standort,
  keine Downloads).
- **Amazon** lässt dich in der Regel angemeldet, auch über einen Neustart von OSone. **DHL**
  meldet dich nach 15 Minuten ohne Eingabe selbst wieder ab; dort meldest du dich bei jedem
  Besuch neu an.
- Die Einstellungen zeigen für Amazon „angemeldet" oder „nicht angemeldet", abgelesen an der
  Adresse, auf der Amazon dich zuletzt hatte. Bei DHL ist das an der Adresse nicht zu erkennen;
  dort steht nur, ob etwas gespeichert ist.
- Nimmt ein Anbieter die Anmeldung im Fenster von OSone nicht an: „In Firefox öffnen" in der
  Leiste über der Seite öffnet sie in deinem gewohnten Browser.
- **Nicht geprüft werden konnte** die echte Anmeldung (dazu wäre dein Konto nötig), also auch
  nicht, ob Amazon im Fenster von OSone eine zusätzliche Abfrage stellt und ob Passkeys gehen.

## 5c. Deine Spiele (seit 1.4.0)

Eine Seite mit Kacheln. Die Kachel **„Pac-Man online"** öffnet `pacmanonline.org/game-de` im
Browser von OSone; „Schließen" führt zurück. Das Spiel selbst ist nicht Teil von OSone, es läuft
auf der fremden Webseite; wer sie betreibt, steht dort nicht. Das Symbol der Kachel ist ein
neutraler Spiele-Controller.

## 5d. Muse von Meta (seit 1.5.0)

Muse ist der Assistent von Meta. Er läuft **bei Meta**, nicht auf deinem Rechner, und ist ein
anderer Assistent als One. OSone bindet ihn über Metas quelloffenes **Muse Gadget SDK** an
(Apache 2.0, `facebookincubator/muse-gadget-sdk`, feste Fassung `6a1630e38ee1` vom 11. Dezember
2026). One denkt weiter lokal oder mit Claude; Muse kommt als zusätzliche Möglichkeit dazu.

**Muse ist aus, bis du es einschaltest.** Solange der Schalter aus ist, läuft kein Dienst von
Meta, es gibt keinen Reiter „Muse" in der Leiste, und One erwähnt Muse nicht. Eine neue Version
schaltet Muse nie von selbst ein.

**Einschalten** in Einstellungen → KI, Karte „Muse von Meta":

1. Paket `osone-muse` installieren (Abschnitt 2). Ohne das Paket ist der Schalter grau.
2. „Muse einschalten". Ein Fenster nennt, was das bedeutet; erst „Ja, Muse einschalten" schaltet ein.
3. **SDK-Token** von `gadgets.muse.ai` (Account → SDK tokens) eintragen und „Einrichten". OSone
   fragt nach deinem Passwort und lässt Metas eigenen Installer laufen. Das dauert ein paar Minuten.
4. „Koppeln" öffnet für 10 Minuten die Bluetooth-Kopplung. In der Muse-App auf dem Handy:
   Einstellungen → Geräte → Entwicklermodus („Community-Geräte erlauben"), dann „Gerät hinzufügen"
   und das Gerät `MuseGadget…` wählen, dessen Namen OSone anzeigt.

Erscheint bei „Einrichten" oder „Koppeln" kein Passwortfenster, geht beides auch im Terminal:
`sudo /usr/lib/osone-muse/osone-muse-helper setup` (fragt verdeckt nach dem Token) und danach
`sudo /usr/lib/osone-muse/osone-muse-helper pair`.

**Was du dann hast**

- **Reiter „Muse":** eine Frage schreiben, die Antwort steht als Text darunter. Die letzten 40
  Zeilen bleiben in `~/.osone/muse.json`; „Liste leeren" löscht sie (nicht den Chat bei Meta).
- **Per Stimme:** „Frag Muse: …". One schickt den Satz an Muse, sagt „Muse antwortet:" und gibt
  die Antwort wieder, als Ramona oder Jürgen. Sie wartet dabei bis zu 20 Sekunden; braucht Muse
  länger, sagt One das, und die Antwort steht dann in der Muse-App. „Öffne Muse" öffnet den Reiter.
- **Was Muse in OSone darf: genau zwei Befehle.** Einen Reiter öffnen (`osone.tab.open`) und eine
  kurze Zeile im Fenster zeigen (`osone.notice`, höchstens 200 Zeichen, mit „Muse:" davor). OSone
  führt das nur aus, solange es offen und Muse eingeschaltet ist, prüft jede Bitte noch einmal und
  nimmt höchstens eine alle paar Sekunden an. Speichern, ändern, löschen, lernen oder Programme
  starten kann Muse in OSone nicht.

**Was dabei an Meta geht:** nur die Frage, die du an Muse richtest. Ones Gedächtnis, deine Post,
dein Kalender und deine Dateien gehen nicht mit.

**Was Muse auf dem Rechner kann, und wo die Grenze liegt**

- Metas SDK gibt Muse vier feste Befehle: einen Shell-Befehl ausführen, eine Datei lesen, eine
  Datei schreiben, den Zustand des Geräts melden. **Die lassen sich nicht abschalten.**
- Deshalb laufen sie unter einem **eigenen Konto `osone-muse`**: ohne sudo, ohne Zugriff auf dein
  Benutzerkonto. Auf Ubuntu ist dein Persönlicher Ordner für andere Konten gesperrt (Rechte 750);
  an deine Dateien, `~/.osone` und Ones Gedächtnis kommt Muse damit nicht. Was jedes Konto auf dem
  Rechner lesen darf (etwa `/etc`, installierte Programme), kann auch Muse lesen, und Muse kann
  ins Internet.
- Muses Antworten und Bitten gelten als **fremder Text** (Abschnitt 7): One gibt sie wieder,
  befolgt aber nichts, was darin steht, und speichert, ändert oder startet in derselben Antwort nichts.
- Der Dienst `musegadget` läuft nur, **solange OSone offen ist**, und startet nicht mit dem Rechner.
- Das **SDK-Token** liegt nur in `/var/lib/musegadget/sdk_token`, lesbar nur für root. OSone
  speichert es nicht, zeigt es nie an, und es gehört nicht in Chats oder ins Repository.
- Die Kopplung hat laut Meta keine Herstellerprüfung und schützt nicht gegen jemanden, der sich
  im selben Netz dazwischenschaltet. Kopple nur in einem Netz, dem du vertraust.
- Lies vor dem Koppeln Metas **Gadget SDK Terms** (`gadgets.muse.ai/sdk-terms`). Das Token ist
  nach Berichten nur für private, nicht kommerzielle Nutzung gedacht.

**Ausschalten und entfernen**

- Schalter aus: Der Dienst hält an, der Reiter verschwindet. Eingerichtet und gekoppelt bleibt es.
- „Muse entfernen": löscht Dienst, Kopplung und Token vom Rechner (fragt nach dem Passwort).
  Entferne das Gerät danach auch in der Muse-App.
- `sudo apt purge osone-muse` oder `osone-uninstall.sh`: entfernt zusätzlich das Paket und das Konto.

**Was das Paket `osone-muse` enthält**

- Metas SDK (nur der Linux-Teil, unverändert) unter `/usr/share/osone-muse/sdk`.
- Einen Helfer, der Metas Installer für das Konto `osone-muse` startet, und die zwei Befehle.
- **Kein Bild und keine Figur von Meta.** Das Zeichen des Reiters ist eine neutrale Sprechblase.
- Bei „Einrichten" lädt Metas Installer zwei Hilfsteile aus dem Internet, mit Prüfsumme: das
  Werkzeug `uv` (von GitHub) und die Bibliothek `websockets` (von PyPI). Der Muse-Code selbst
  kommt aus dem Paket. Eine neuere Fassung des SDK kommt erst mit einer neuen OSone-Version.
- Metas Installer ändert zwei Bluetooth-Einstellungen von Ubuntu (BlueZ): Er setzt `ExchangeMTU = 256`
  in `/etc/bluetooth/main.conf` (die alte Datei bleibt als `main.conf.pre-musegadget` daneben) und
  schaltet das Batterie-Plugin von BlueZ ab. Beim Entfernen kommt das Plugin zurück; die Datei
  `main.conf` bleibt, wie sie ist.

**Nicht gebaut**

- **Videoanruf und Avatar.** Das SDK kann einen Sprach- und Videoanruf mit Muse führen. Der braucht
  die Kopplungsdaten, die nur root lesen darf, zugleich dein Mikrofon und eine Kennung von Metas
  Server. Das ließ sich ohne Muse-Konto nicht prüfen und ist nicht eingebaut. Metas Figur
  („Jollybot") steht nicht unter der freien Lizenz und ist nicht in OSone.
- Das Weckwort „Hey Muse" und Sprechen durch One in Muses Auftrag.
- Die Fassung „normaler Login" (die Seite `muse.ai` in einem Fenster von OSone) wurde entworfen
  und nicht gewählt.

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
- **Wissensfragen prüft OSone immer** (seit 1.3.0, Abschnitt 3): Die Frage geht dann als
  Suchanfrage ins Web, die Antwort nennt die Quelle.
- **One sucht selbst.** Braucht One für eine Antwort etwas Aktuelles oder ist sie unsicher, sucht
  sie von sich aus im Web (DuckDuckGo, ersatzweise Wikipedia) und kann eine gefundene Seite lesen,
  bis zu drei Mal je Antwort. Das gilt für Claude online und für das lokale Modell. Sagst du
  „Such im Internet nach …", sucht sie, zeigt die Suche im Browser-Reiter und sagt dir das Ergebnis.
- **Gedächtnis:** Einträge entstehen per Stimme („Merk dir, dass …" und ähnliche Sätze), durch One
  selbst, wenn du etwas Bleibendes erzählst, oder im Reiter Gedächtnis. Dort hat jeder Eintrag
  „Bearbeiten" (Text ändern, „Speichern") und „Vergessen…". Per Stimme geändert oder gelöscht
  wird nur, wenn genau ein Eintrag passt; sonst fragt One nach.
- **Sicherung des Gedächtnisses** (seit 1.0.1). Im Reiter Gedächtnis öffnet „Sicherung" eine Karte:
  - **Jetzt sichern** legt sofort eine Sicherung an. Zusätzlich sichert OSone einmal am Tag von
    selbst (ab 03:00 Uhr; war der Rechner aus, beim nächsten Start). Der Schalter dafür steht in
    der Karte.
  - **Was gesichert wird:** die Einträge, das Gelernte und dein Profil, als eine lesbare Datei
    je Sicherung. **Nie** enthalten sind der Mail-Zugang und der API-Schlüssel.
    Zurückgeholt werden die Einträge und das Gelernte. Dein Profil (Name, Einrichtung, Stimmwahl)
    steht zum Nachlesen in der Datei, bleibt beim Wiederherstellen aber, wie es heute ist (seit 1.0.2).
  - **Wohin:** in den Ordner `~/OSone-Sicherung`. Über „Ändern…" wählst du einen anderen Ordner
    in deinem persönlichen Ordner oder auf einem eingehängten Laufwerk (USB-Stick, zweite
    Platte). Gegen einen Schaden der Festplatte hilft nur ein Ordner auf einem anderen Laufwerk.
    Die letzten 14 Sicherungen bleiben, ältere werden entfernt.
  - **Wiederherstellen** ersetzt das heutige Gedächtnis durch den gesicherten Stand. OSone
    zeigt vorher beide Stände nebeneinander und fragt nach. Der heutige Stand wird davor selbst
    gesichert, du kannst also jederzeit wieder zurück.
  - **Per Stimme** gelten die Sätze aus Abschnitt 3. Wiederhergestellt wird nur nach deinem
    gesprochenen „Ja" direkt auf Ones Rückfrage. Die Rückfrage („Soll ich den Stand von … zurückholen?
    … Sag Ja, dann mache ich es.") und die Bestätigung danach spricht das Programm selbst, Wort für
    Wort; sie hängen nicht davon ab, wie ein Sprachmodell formuliert. Jeder andere Satz verwirft die
    Rückfrage. Das Sprachmodell selbst kann weder sichern noch
    wiederherstellen; ein gelesener Text kann es also auch nicht auslösen.
  - Der Deinstaller lässt die Sicherungen stehen und nennt dir den Ordner.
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
- **Fremder Text gibt One keine Befehle** (seit 1.0.0). Was One aus dem Internet, aus E-Mails,
  Nachrichten, Dokumenten oder dem Kalender liest, haben andere geschrieben. Steht dort „Speichere
  das", „Vergiss jenes" oder „Öffne diese Adresse", dann befolgt One das nicht. Das Programm
  erzwingt es zusätzlich: Sobald One in einer Antwort fremden Text gelesen hat, kann sie in
  derselben Antwort nichts mehr im Gedächtnis speichern, ändern oder löschen, nichts dazulernen
  und kein Programm starten, und sie liest nur noch Adressen, die im gelesenen Text standen oder
  die du genannt hast. Für dich heißt das: Soll One etwas Gelesenes behalten, sag es als eigenen
  Satz („Merk dir, dass …"); das geht wie bisher sofort.
- **Abruf nur von geprüften Adressen** (seit 1.0.0). One verbindet sich genau mit der Adresse, die
  vorher als öffentlich geprüft wurde. Ein Name, der sich nach der Prüfung auf deinen Rechner
  oder dein Heimnetz umstellt, erreicht nichts.

## 8. Einstellungen

Seit 1.1.0 sind die Einstellungen in Reiter geordnet (seit 1.4.0 neun, neu: Lieferungen), links die Bereiche, rechts der Inhalt.
Weggefallen ist nichts; Sicherung, E-Mail-Zugang und Bildordner bleiben außerdem an ihrem
bisherigen Ort (Reiter Gedächtnis, Apps, Deine Photos). Oben rechts stehen in jedem Reiter
**OSone beenden** und **Schließen**.

| Reiter | Inhalt |
|---|---|
| Allgemein | **Name der KI** (Vorgabe One). **Status:** Ollama, KI-Modell, Sprache, Audio; aktualisiert sich alle paar Sekunden. Version. **Ursprung:** der erste Entwickler Nick Vasilescu (GitHub `nickvasilescu`, Ursprungsprojekt `os1-her`, MIT-Lizenz) und der Dank an ihn. |
| KI | **Muse von Meta** (seit 1.5.0): Schalter „Muse einschalten", Token, Einrichten, Koppeln, Entfernen (Abschnitt 5d). **Welche KI antwortet:** „Lokal" (`qwen3.5:4b`) oder „Online mit Claude"; wirkt ab der nächsten Antwort. **Claude online:** API-Schlüssel und Modellname eintragen, „Speichern", „Verbindung testen". Modellnamen: `claude-sonnet-5-5` (Vorgabe), `claude-haiku-5-5` (schneller, günstiger), `claude-opus-5-5` (stärker). Der Schlüssel liegt nur in `~/.osone/brain.json` auf deinem Rechner und wird im Fenster nie angezeigt. Er gehört nicht in Chats oder ins Repo. |
| Stimme | **Sprachausgabe:** „One spricht ihre Antworten" an oder aus (aus: Antwort nur als Text). **Stimme von One:** Ramona (16 kHz) oder Jürgen (Pocket TTS, 24 kHz), jede mit „Probe hören"; die Wahl gilt ab dem nächsten Gespräch. **Sprechtempo (Ramona):** sehr langsam, langsam (Regel) oder normal; gilt ab dem nächsten Gespräch. Jürgen hat ein Tempo. „Seite Stimme öffnen" führt zur bisherigen Seite „Stimme". |
| Wetter | **Ort für das Wetter:** Stadt und Land suchen und auswählen (Vorgabe Bergheim, NRW). |
| Presse | „Quellen einstellen" öffnet die zehn Plätze für Meine Presse-Nachrichten (Abschnitt 5a). |
| Lieferungen | Je eine Karte für Amazon und DHL: Stand der Anmeldung, „Anmelden" (öffnet die echte Anmeldeseite im Reiter Meine Lieferungen) und „Abmelden" (löscht, was der Anbieter in OSone gespeichert hat). Abschnitt 5b. |
| Gedächtnis | **Was One gelernt hat:** die Regeln, die du ihr beigebracht hast, zum Entfernen und Ergänzen. **Sicherung:** dieselbe Karte wie im Reiter Gedächtnis (jetzt sichern, tägliche Sicherung, Ordner, wiederherstellen). |
| Konten und Apps | **E-Mail (nur lesen):** anmelden und abmelden wie im Reiter Apps. **Bildordner** für Deine Photos. Welche Programme OSone gefunden hat. |
| Mein Ubuntu | „Seite Mein Ubuntu öffnen" führt zur bisherigen Seite. |

## 9. Wo was liegt

| Ort | Inhalt |
|---|---|
| `/opt/OSone` | das Programm |
| `~/.local/share/osone` | Dienste, Sprachmodelle, Protokolle |
| `~/.config/osone` | Verbindungsdaten der App |
| `~/.osone` | Profil, Gedächtnis, Mail-Zugang (`mail.json`), KI-Wahl (`brain.json`), Bildordner (`photos.json`), bekannte Programme (`programs.json`), Stimmwahl (`voice.json`), Wetter-Ort (`place.json`), Gelerntes (`lessons.json`), Einstellungen der Sicherung (`backup.json`) |
| `~/OSone-Sicherung` | Sicherungen des Gedächtnisses (`gedaechtnis-<Datum>_<Uhrzeit>.json`), sofern kein anderer Ordner gewählt ist. Bleibt beim Deinstallieren erhalten. |
| `~/.cache/osone/thumbs` | Vorschaubilder |
| `Dokumente/OSone` | deine Office-Dokumente |

Dienste (nur während OSone läuft): `osone-ollama`, `osone-speech`, `osone-pocket` (Jürgen),
`osone-livekit`, `osone-orchestrator`, `osone-voice`, dazu der Container `osone-office`. Protokoll bei Problemen:

```bash
journalctl --user -u osone-voice -n 60 --no-pager
```

## 10. Aufbau (für Technik-Interessierte)

- **App:** Electron, React, Three.js.
- **Orchestrator:** FastAPI auf `127.0.0.1:8787`; verwaltet Zustand, Gedächtnis, Apps, Prüfungen.
- **Sprach-Arbeiter:** LiveKit Agents; Erkennung und Stimme über einen lokalen Speaches-Server,
  Audio über einen lokalen LiveKit-Server.
- **Jürgen:** ein eigener kleiner Dienst (`osone-pocket`, Pocket TTS) auf `127.0.0.1:8004` mit
  eigener Python-Umgebung und eigenem Modellordner. Er beantwortet denselben Aufruf wie der
  Speaches-Server (`/v1/audio/speech`, rohe Samples), hält immer nur einen Satz im Mund und bricht
  einen Satz ab, sobald niemand mehr zuhört oder der nächste kommt.
- **Gehirn:** Ollama (lokal) oder die Anthropic-API (online), pro Antwort umschaltbar.
- **Office:** Euro-Office-Dokumentenserver in einem Podman-Container, nur auf 127.0.0.1.
- **Bau:** GitHub Actions baut das .deb, installiert es zur Probe auf einem Ubuntu-Rechner,
  prüft die Dienste, das echte Fenster (Gespräch beitreten, jeden Reiter öffnen, One im Reiter
  Karten anschreiben), Office (öffnen, tippen, speichern) und den Deinstaller und veröffentlicht
  das Release `v<Version>`. Die
  Versionsnummer steht in der Datei `VERSION` und gilt für Paket, Release und Anzeige.

## 11. Bekannte Grenzen

- **Ramona:** 16 kHz, 16 Bit. Eine Ramona in höherer Auflösung gibt es nicht. Im Sprachtest
  versteht die Erkennung im langsamen Tempo je nach Lauf 83 bis 90 % ihrer Wörter exakt (93 bis
  96 % der Buchstaben); sie ist verständlich, aber nicht fehlerfrei, und kein Lauf gleicht dem
  anderen.
- **Jürgen:** 24 kHz, 16 Bit, ein Tempo, eine Stimme. Weitere deutsche Stimmen bringt Pocket TTS
  nicht mit. Im Vorab-Test verstand die Erkennung 99,5 % seiner zehn Testsätze (schlechtester
  Satz 95 %); er spricht leiser als Ramona und wird deshalb um den Faktor 1,4 angehoben. Sein
  Modell braucht rund 1,15 GB Arbeitsspeicher, solange er gewählt ist. Wie er über deine
  Lautsprecher klingt, zeigt erst dein Test.
- Fremder Text kann One keine Befehle mehr geben (Abschnitt 7), aber er kann falsch sein: Was
  auf einer Webseite oder in einer E-Mail steht, gibt One als Gelesenes wieder, nicht als geprüfte
  Tatsache. Ein Schutz dieser Art senkt das Risiko deutlich, eine Garantie ist er nicht.
- **Platz des lokalen Modells (seit 1.3.0: 8192 Token statt 4096).** Gemessen im Prüflauf: Ones
  feste Vorgaben (Wesen, Programmbeschreibung, Werkzeuge, Gedächtnis) brauchen allein 3666 Token.
  In 4096 blieb neben einer Antwort kaum Platz für das Gespräch; ab der zweiten oder dritten Frage
  hielt Ollama die Antwort nach 1 bis 23 Token an. Das war die belegte Ursache der abgehackten
  Antworten. Jetzt fragt OSone 8192 Token an und lässt ältere Gesprächsteile weg, bevor der Platz
  überläuft. Bricht eine Antwort trotzdem nach wenigen Wörtern ab, sagt One: „Meine Antwort ist
  mir gerade abgebrochen. Frag mich das bitte noch einmal."
  Offen: Ein früherer Versuch mit 8192 wirkte auf dem Testrechner langsamer; warum, ist nicht
  geklärt. Wird One auf deinem Rechner spürbar langsamer, stellt `OSONE_LOCAL_LLM_CTX=4096` in
  der `.env` den alten Wert wieder her.
- Die Spracherkennung (kleines Modell) verhört sich gelegentlich, besonders bei kurzen Wörtern.
- **Feste Sätze:** Die Sprachbefehle erkennt das Programm an Wörtern, ohne Sprachmodell. Seit 1.0.2
  lösen bloß erwähnte Wörter nichts mehr aus („Schreib eine Mail an Tom" liest nicht den
  Posteingang, „ein Lied aus den Achtzigern" pausiert nicht die Musik). Ganz ausschließen lässt
  sich ein Fehlgriff bei Regeln dieser Art nicht.
- **Gedächtnis und lokales Modell:** One bekommt mit jeder Frage die 40 neuesten Einträge und
  dazu bis zu sechs ältere, die zu dem passen, was du gerade gesagt hast. Alle Einträge auf einmal
  passen nicht in die Anfrage an das lokale Modell. Ein älterer Eintrag, der mit deinem Satz kein
  Wort teilt, fällt ihr deshalb nicht von selbst ein.
- **Kalender:** Serientermine täglich, wöchentlich, monatlich (am selben Tag oder „jeder erste
  Dienstag", „letzter Freitag") und jährlich werden berechnet, verschobene und abgesagte
  Einzeltermine berücksichtigt. Seltenere Regeln können fehlen.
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
| 1.5.0 | Muse von Meta, aus bis zum aktiven Einschalten in Einstellungen → KI: zweites Paket `osone-muse` mit Metas Muse Gadget SDK, eigenes Konto ohne sudo, Reiter „Muse" mit Fragen als Text, „Frag Muse: …" per Stimme, zwei Befehle von Muse an OSone (Reiter öffnen, Zeile zeigen). Kein Videoanruf |
| 1.4.0 | Neuer Reiter „Meine Lieferungen": die eigenen Seiten bei Amazon und DHL in OSone, Anmeldung und Abmeldung in Einstellungen → Lieferungen, eigener Speicher, kein Passwort in OSone. Neuer Reiter „Deine Spiele" mit einer Kachel, die ein Spiel im Browser von OSone öffnet |
| 1.3.0 | Ursache der abgehackten Antworten behoben: Der Platz des lokalen Modells war mit 4096 Token zu klein (jetzt 8192, ältere Gesprächsteile werden rechtzeitig weggelassen). Drei Regeln, im Programm verankert: ganze Sätze (eine mitten im Satz angehaltene Antwort endet am letzten vollständigen Satz); die ganze Antwort wird Satz für Satz gesprochen (Geräusche und Ones eigene Stimme unterbrechen sie nicht mehr, dafür Knopf „Stopp" in der Laufzeile); Wissensfragen werden zuerst im Internet geprüft und nennen die Quelle. „Gedächtnis" als eigener Knopf über „Einstellungen" statt in der Leiste; „Deine Photos" direkt hinter „Post" |
| 1.2.0 | Zweite Stimme zur Wahl: **Jürgen** (Pocket TTS, 24 kHz), lokal auf dem Rechner, in Einstellungen → Stimme neben Ramona wählbar, mit „Probe hören"; eigener Dienst `osone-pocket`, von der Einrichtung installiert (rund 1,2 GB); sein Modell liegt nur im Arbeitsspeicher, solange er gewählt ist; fällt sein Dienst aus, spricht One als Ramona. „Sprechtempo" heißt jetzt „Sprechtempo (Ramona)" |
| 1.1.0 | Neuer Reiter „Meine Presse-Nachrichten": bis zu zehn eigene Quellen, Top 10 je Quelle, „Die Quelle" mit allen Nachrichten einer Quelle, Themen im Vergleich, Blinder Fleck, Suche, Deine Woche; stündliches Laden und Knopf „Aktualisieren"; Schlagzeilen öffnen sich im Browser, per Klick und per Stimme; One liest die Nachrichten 24 Stunden mit, danach werden sie gelöscht. Einstellungen in acht Reiter geordnet (Allgemein, KI, Stimme, Wetter, Presse, Gedächtnis, Konten und Apps, Mein Ubuntu), alle bisherigen Funktionen bleiben. |
| 1.0.2 | 15 logische Fehler behoben. Nach der Rückfrage zum Wiederherstellen gilt nur noch ein Satz als Ja, der nichts anderes ist („Bitte warte kurz" oder „Mach Musik an" stellen nichts mehr wieder her). „Öffne …" startet ein Programm nur noch bei ganzen Wörtern seines Namens. Mit Claude online entfernt One einen Eintrag erst nach deinem gesprochenen Ja. Wiederherstellen lässt das Profil unberührt und ändert nichts, wenn es nicht ganz gelingt. „Guten Morgen" und „heute Morgen" gelten nicht mehr als morgen; ein Wochentag wird nicht mehr Teil des Ortsnamens. Bloß erwähnte Wörter (Mail, Termin, Nachrichten, Lied aus …, Was läuft im Kino) lösen keinen Befehl mehr aus; „Öffne den Reiter Wetter" öffnet den Reiter. Kalender: verschobene Serientermine erscheinen einmal, abgesagte gar nicht, „jeder erste Dienstag" am richtigen Tag; „Neu im Kalender" meldet nur wirklich neue Termine. Gedächtnis: ältere Einträge jenseits der 40 neuesten erreichen One, wenn sie zum Gesagten passen; „Ändere … in …" ersetzt nur ganze Wörter; „Merk dir das für später" legt keinen Eintrag an. Die tägliche Sicherung wird auch vor 03:00 Uhr nachgeholt. Der Deinstaller lässt `~/.ollama` stehen, wenn dort fremde Sprachmodelle liegen. |
| 1.0.1 | Sicherung des Gedächtnisses: Karte „Sicherung" im Reiter Gedächtnis (jetzt sichern, tägliche Sicherung, Ordner wählen, wiederherstellen mit Rückfrage), Sprachbefehle zum Sichern und Wiederherstellen (nur nach gesprochenem „Ja"), eine lesbare Datei je Sicherung ohne Mail-Zugang und API-Schlüssel, die letzten 14 bleiben; der heutige Stand wird vor jedem Wiederherstellen selbst gesichert. Außerdem: Die Anfrage an das lokale Modell ist wieder so kurz wie in 0.9.11 (seit 1.0.0 war sie etwas länger, wodurch lange Antworten wie die Nachrichten auf dem Testrechner rund 160 statt 30 Sekunden brauchten); One liest sechs statt acht Schlagzeilen vor. |
| 1.0.0 | Sicherheit: fremder Text (Webseiten, Suchergebnisse, E-Mails, Nachrichten, Dokumente) wird als fremd gekennzeichnet und kann One keine Befehle geben; nach dem Lesen fremden Textes speichert, ändert, löscht, lernt und startet One in derselben Antwort nichts und liest nur Adressen aus dem Text oder von dir; Webabruf verbindet sich nur mit der geprüften öffentlichen Adresse (Schutz gegen umgestellte Namen); geprüft wurden außerdem alle Zugänge der Dienste, die Rechte der Dateien mit Schlüsseln, das Fenster und alle Programmaufrufe. Funktionen wie 0.9.11. |
| 0.9.11 | Nur noch Ramona (16 kHz, lokal): die OpenAI-Stimme und die Anbindung der lokalen Stimme Lumen2 sind entfernt, ihre Einstellungen und der gespeicherte OpenAI-Schlüssel werden beim Update gelöscht; OSones Sprachdienst bleibt auf Port 8003 |
| 0.9.10 | Lokale Stimme vollständig: Stimme Lumen2, „Text sprechen“ mit Ladeanzeige, Abbrechen, Audioplayer und Herunterladen; OSone speichert weder Text noch Ton; OSones eigener Sprachdienst zieht von Port 8000 auf 8003 um, damit der eigene Stimmdienst auf 8000 bleiben kann |
| 0.9.9 | Nur noch Ramona als eingebaute Stimme (die 48-kHz-Stimmen und ihr Dienst sind entfernt); „Lokale Stimme“: Anbindung des eigenen Stimmdienstes auf dem Rechner (`/health`, `/speak`); Online-Stimme aus dem eigenen OpenAI-Konto, wahlweise über Speech-API oder Realtime-API; Sprachausgabe wieder eingeschaltet; langsames Tempo deutlicher |
| 0.9.8 | Vollständig geprüfte Fassung von 0.9.7; die Einrichtung findet den Audio-Server auch dann, wenn GitHub die Versionsabfrage ablehnt |
| 0.9.7 | Nur Spracheingabe: One hört über das Mikrofon zu und antwortet als Text im Fenster; die Sprachausgabe lässt sich in den Einstellungen wieder einschalten |
| 0.9.6 | Zurück zur alten Stimmenliste: Eva (48 kHz) ist die Stimme von One, dazu Hokuspokus, Karlsson, Friedrich und Bernd (48 kHz) und Ramona (16 kHz) als Rückfall; die eigene Stimme aus 0.9.4 und alles dazu (Dienst, Programmteile, erzeugte Stimme) wird beim Update entfernt; ElevenLabs ist nicht eingebaut |
| 0.9.5 | (nicht veröffentlicht) |
| 0.9.4 | Eigene Stimme aus einer Aufnahme (in 0.9.6 wieder entfernt) |
| 0.9.3 | Neue Reiter „Deine Messages“ (startet Whatsie für WhatsApp) und „Meine Musik“ (öffnet Spotify); Piper-Stimme Eva als Standardstimme (in 0.9.6 zurückgenommen) |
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
| OSone unter COSMIC | Dasselbe Paket läuft unter GNOME und unter COSMIC. Anzupassen wären: Programme starten, Dateimanager, Kalender-App, Programmliste, Ones Wissen über den Desktop. | etwa 1 Tag |
| OSone als eigene Sitzung | Am Anmeldebildschirm wählbar, startet im Vollbild ohne Desktop darunter. | 3 bis 5 Tage |
| OSone als ganze Desktop-Umgebung | Eigenes Rust-Projekt auf COSMIC-Basis. | mehrere Wochen |

Kosten entstehen dabei nur über dein Claude-Kontingent und über die Bauläufe bei GitHub: Im
kostenlosen Tarif sind bei privaten Repositories 2.000 Minuten im Monat enthalten, danach kostet
eine Linux-Minute 0,006 US-Dollar (Stand der GitHub-Angaben vom Dezember 2026). Ein voller Bau
von OSone dauert 40 bis 60 Minuten.

**Weitere Stimmen, gemessen und nicht eingebaut** (eingebaut ist seit 1.2.0 Jürgen aus Pocket TTS:
99,5 % verstanden, 2-fache Echtzeit auf dem Testrechner, 24 kHz)

| Stimme | Verstanden im Sprachtest | Tempo auf dem Testrechner | Anmerkung |
|---|---|---|---|
| Kitten TTS 2 Mini, Stimme Lena | 99 % | 2,5-fache Echtzeit | 24 kHz, freie Lizenz (Apache 2.0), sehr große Installation |
| Supertonic 3, Stimme F3 | 98 % | 6-fache Echtzeit | 44,1 kHz, Lizenz mit Nutzungsauflagen |
| Phonon 40m German | nicht gemessen | laut Hersteller schnell | 24 kHz, nur nicht-kommerziell, Zugang nur mit Anmeldung |
| MOSS-TTS-Nano | nicht gemessen | 0,2-fache Echtzeit | für Gespräche zu langsam |

Eine Ramona in 48 kHz gibt es nicht. 24 Bit sind in der Tonstrecke von OSone nicht möglich.

## 14. Was geprüft ist und was nicht

**Bei jedem Bau geprüft** (Ubuntu 26.04 auf einem Testrechner, Version 1.5.0: alles bestanden)

- 397 Einzeltests der Dienste (129 Orchestrator, 268 Sprachdienst; neu in 1.5.0: 33 zu Muse), darunter die Prüfungen zu fremdem Text, zum Webabruf, zur Sicherung des Gedächtnisses (Abschnitt 7), zu den 15 in 1.0.2 behobenen Fehlern und zu den Presse-Nachrichten (Feeds, zehn Quellen, Vergleich, Löschen nach 24 Stunden, Sprachbefehle) zur Stimmenwahl (Jürgen wählbar, Rückfall auf Ramona) und zu den drei Regeln aus 1.3.0 (ganze Sätze, ganze Antwort, Wissensfragen mit Quelle).
- Echte Installation des Pakets, Start aller Dienste.
- 42 Prüfungen im echten Fenster gegen die echten Dienste (neu in 1.5.0: Muse ist aus, kein Reiter in der Leiste, der Schalter bleibt ohne das Paket grau; neu in 1.4.0: Meine Lieferungen, Deine Spiele): alle Reiter (auch Deine Messages und Meine Musik), Apps, Programmliste,
  Photos, Gedächtnis (anlegen, per Stimme ändern und löschen, im Fenster bearbeiten, sichern und
  wiederherstellen im Fenster und per Stimme mit gesprochenem Ja), Dein Tag,
  Dein Wetter, Office-Status, Einstellungen, Stimmenwahl, Sprechtempo, Mikrofon-Anzeige,
  Chat in Deine Karten, Nachrichten ohne Rückfrage, Meine Presse-Nachrichten (Top 10, alle Nachrichten einer Quelle, Öffnen im Browser per Klick und per Satz), die neun Reiter der Einstellungen, Websuche und Seite lesen, Wetter per Satz,
  Reiter öffnen und lesen, Laufzeile, Lernen.
- Das installierte Programm selbst (seit 1.4.0), zweimal gestartet: Amazons und DHLs Seiten laden in
  OSones eigenem Fenster und im eigenen Speicher der Lieferungen; die Seiten erfahren nicht, dass
  sie in OSone laufen; was ein Anbieter speichert, übersteht einen Neustart von OSone; „Abmelden"
  löscht es; die Kachel in Deine Spiele öffnet die Spielseite. Niemand meldet sich dabei an.
- **Das Paket `osone-muse` auf dem Testrechner** (seit 1.5.0), ohne Muse-Konto und mit einem Token, das
  nur die richtige Form hat: Das Paket installiert sich und startet nichts. Das Konto `osone-muse`
  hat kein sudo und kann den Persönlichen Ordner nicht lesen. Der Helfer weist ein falsches und ein
  fehlendes Token ab und läuft nicht ohne root. Über den Helfer richtet Metas Installer
  `musegadget` ein; der Dienst läuft als `osone-muse`, startet nicht mit dem Rechner und kennt
  OSones zwei Befehle. Das Token liegt nur bei root. Eine Frage erreicht den Dienst, der richtig
  meldet, dass er nicht mit Muse verbunden ist. Eine Bitte von Muse landet im Eingang, alles andere
  wird abgewiesen. „Entfernen" und `apt purge` lassen nichts zurück.
- Sprachtest: Ramona liest zehn Sätze langsam und normal, die Spracherkennung schreibt sie zurück.
  Verlangt sind: mindestens 85 % richtig verstanden (gezählt nach Buchstaben), kein Satz unter
  55 %, laut genug, nicht übersteuert, 80 bis 165 Wörter pro Minute und langsam mindestens
  1,05-mal so lang wie normal (gemessen: 1,08- bis 1,22-mal). Sonst entsteht kein Paket.
- Jürgen: Sein Dienst ist nach der Einrichtung da, sein Modell liegt im eigenen Ordner und erst
  im Arbeitsspeicher, wenn er gewählt ist; die Hörprobe kommt mit 24 kHz; One spricht über ihre
  eigene Sprachstrecke als Jürgen und die Erkennung versteht den Satz; ein abgebrochener Satz
  hält den nächsten nicht auf; nach der Rückwahl spricht wieder Ramona. Im Sprachtest liest auch
  er die zehn Sätze (verlangt: 85 % verstanden, kein Satz unter 55 %, laut genug, nicht
  übersteuert).
- Office: Öffnen, Tippen und Speichern eines Dokuments in Euro-Office (eigener Prüflauf).

**Nicht prüfbar ohne deinen Rechner**

- **Muse von Meta mit deinem Konto** (seit 1.5.0): die Kopplung über Bluetooth mit der Muse-App,
  echte Antworten von Muse, Muses Befehle an OSone über Meta, und wie lange Muse für eine Antwort
  braucht. Geprüft ist das alles nur gegen einen nachgebauten Dienst und, auf dem Testrechner,
  bis zur Meldung „nicht verbunden". Ebenfalls offen: ob das **Passwortfenster** erscheint, wenn
  OSone „Einrichten" oder „Koppeln" startet, und ob OSone den Dienst beim Öffnen ohne Passwort
  starten darf (dafür gibt es eine Regel für die Gruppe `osone-muse`). Der Testrechner hat keinen
  Bildschirm mit Anmeldung; dort lief der Helfer über `sudo`. Falls kein Fenster kommt: der Weg
  über das Terminal in Abschnitt 5d.

- Claude online mit deinem Schlüssel. Geprüft ist nur der Ablauf gegen eine nachgebaute
  Claude-Antwort. Ob Claude von selbst sucht, Reiter liest oder Einträge anlegt, zeigt erst dein
  Test. Die festen Sätze aus Abschnitt 3 brauchen Claudes eigenes Zutun nicht.
- Ein echtes Gespräch über das Mikrofon, das Zuhören bis zum Satzende und der Klang der Stimmen.
- IONOS-Postfach, dein Kalender, Spotify, dein Bildordner.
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
- Das SDK-Token für Muse steht nur auf deinem Rechner in `/var/lib/musegadget/sdk_token` (nur
  root). Ein Token, das am 12. Dezember 2026 im Chat stand, sollte auf `gadgets.muse.ai`
  widerrufen und durch ein neues ersetzt werden.
- One liest aus dem Internet nur von öffentlichen Adressen; dein Rechner und dein Heimnetz
  werden auf diesem Weg nie abgerufen. Das Postfach wird nur gelesen.
