# OSone

Stand: Version 7.0.0 · 28. Dezember 2026

OSone ist ein sprachgesteuertes persönliches System für Ubuntu/GNOME im Stil des Films „Her".
Die KI heißt **One**. Sie spricht Deutsch und läuft vollständig mit lokaler KI auf deinem Rechner:
Seit 2.0.0 gibt es in OSone kein anderes KI-Modell mehr. Grundlage ist das Projekt `nickvasilescu/os1-her`; der Code
liegt im GitHub-Repo `zc7ryr6ms4-eng/Osone` (seit 8. Dezember 2026 öffentlich).

## 1. Auf einen Blick

| | |
|---|---|
| Programm | OSone (Paket `osone`, Start über das App-Menü oder `osone`) |
| KI | One: weiblich, 31, freundlich, humorvoll, genau; kennt sich mit Linux, Ubuntu und GNOME aus |
| Stimme | Jürgen (Pocket TTS, 24 kHz), lokal auf dem Rechner, keine Online-Stimme. Seit 2.0.1 die einzige Stimme; Ramona ist entfernt |
| Spracherkennung | faster-whisper small, lokal |
| Sprachmodell | `qwen3.5:4b` über Ollama, auf deinem Rechner. Es ist die einzige KI in OSone (seit 2.0.0) |
| Rechner | AMD Ryzen 5 7640HS, Radeon 760M, 27,69 GiB RAM |
| Dienste | laufen nur, solange OSone geöffnet ist |

## 2. Installieren, aktualisieren, entfernen

```bash
sudo apt install ./osone_7.0.0_amd64.deb     # installieren oder aktualisieren
bash osone-uninstall.sh                      # alles wieder entfernen
```

- **Ein Paket.** Das zweite Paket `osone-muse` gab es nur in 1.5.0. Wer es installiert hat, entfernt
  es mit `sudo apt purge osone-muse`; `osone-uninstall.sh` nimmt es ebenfalls mit.
- **Beim Update auf 2.0.0 räumt OSone auf:** Ein gespeicherter Claude-Schlüssel (`~/.osone/brain.json`), die
  Einstellung von Muse (`~/.osone/muse.json`), alles, was Metas Seiten im Reiter „Dein Muse" gespeichert
  hatten (Anmeldung, Cookies), und die Schlüssel und Schalter anderer KI-Modelle in der Datei `.env`
  werden gelöscht. Dein Gedächtnis, das Gelernte und alle anderen Einstellungen bleiben.
- **Beim Update auf 2.0.1 räumt OSone weiter auf:** Ramonas Modelldatei (rund 60 MB), die gespeicherte
  Wahl von Stimme und Sprechtempo (`~/.osone/voice.json`) und die Einstellungen von Ramona, Composio
  und der Fernsicht in der Datei `.env` werden gelöscht. Alles andere bleibt.
- Beim ersten Start richtet ein geführtes Fenster alles ein (Sprachmodell, Stimme, Erkennung,
  Audio-Server). Ist ein funktionierendes Ollama mit `qwen3.5:4b` schon da, wird es mitbenutzt;
  das Paket wirkt dann als reines Update.
- Der Deinstaller entfernt Programm, Dienste, heruntergeladene Modelle, Einstellungen und den
  Vorschaubild-Zwischenspeicher. `--yes` überspringt die Rückfrage, `--keep-app` lässt das
  Programm installiert.
- OSone startet als maximiertes Fenster. F11 schaltet auf echtes Vollbild und zurück, Strg+Q
  oder „OSone beenden" in den Einstellungen beendet das Programm und die KI-Dienste.
- Deine Dokumente in `Dokumente/OSone` bleiben beim Entfernen erhalten. Tagebuch und Notizen, seit 5.0.0
  verschlüsselt, macht der Deinstaller vorher wieder zu lesbaren Textdateien. **Bitte immer `osone-uninstall.sh`
  benutzen.** Mit `sudo apt remove osone` allein bleiben sie verschlüsselt liegen; sie sind wieder lesbar, sobald
  OSone auf demselben Rechner und mit demselben Schlüsselbund neu installiert ist.

## 3. Mit One sprechen

One hört zu, sobald das Mikrofon an ist, und antwortet auf alles, was du sagst. Ein Name oder ein
Weckwort ist nicht nötig.

| | |
|---|---|
| Sprechen | Einfach reden; eine kurze Pause beendet deinen Satz. |
| Schreiben | Im Reiter „Dein Chat" kannst du One auch schreiben. |
| Gute Nacht | „Gute Nacht" verabschiedet One; von sich aus verabschiedet sie sich nicht. |
| Mikro-Schalter | Unten rechts; schaltet das Mikrofon ab, wenn One nicht zuhören soll. |

Da One auf alles reagiert, was sie hört, antwortet sie auch auf Gespräche im Raum oder den
Fernseher. Dafür ist der Mikro-Schalter da.

### Sprachausgabe an oder aus

One spricht ihre Antworten (seit 0.9.9 wieder die Voreinstellung). Wer nur Spracheingabe möchte:
Einstellungen → „Sprachausgabe" → Haken bei „One spricht ihre Antworten" entfernen. Dann hört One
über das Mikrofon zu und antwortet als **Text im Fenster** (Reiter Reden und Dein Chat). Das
gilt ab dem nächsten Gespräch (Mikro aus und wieder an).

### Die drei festen Sprechregeln (seit 0.9.2)

1. **Erst die ganze Antwort, dann sprechen.** One spricht erst, wenn ihre Antwort vollständig
   fertig ist. Vorher hörst du nichts; die Laufzeile oben zeigt, dass sie nachdenkt.
2. **Klar vorlesen.** Vor dem Sprechen wird der Text fürs Ohr umgeschrieben: Zahlen,
   Uhrzeiten, Einheiten und Abkürzungen als Wörter, keine Zeichen, Emojis oder Webadressen.
   Zwischen den Sätzen liegt eine deutliche Pause. Jürgen hat ein Tempo (gemessen rund 160 Wörter
   pro Minute); die drei wählbaren Tempi gehörten zu Ramona und sind mit ihr in 2.0.1 entfallen.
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
   „Dein Chat" schreibst. Dazwischenreden hält sie nicht mehr an. Wer das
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

**Die Stimme: Jürgen (seit 2.0.1 die einzige).** One spricht mit **Jürgen** (Pocket TTS von
Kyutai, 24 kHz, Männerstimme). Zu wählen gibt es nichts mehr; in Einstellungen → Stimme siehst du
seinen Zustand und kannst ihn mit „Probe hören" anhören. Er läuft auf deinem Rechner, es gibt
keine Verbindung zu einem Stimmdienst im Netz. Die Stimme Ramona (Piper, 16 kHz) ist entfernt.

- **Jürgen** ist die deutsche Stimme, die Pocket TTS mitbringt. Es wird keine Aufnahme eines
  Menschen verwendet und keine Stimme nachgebildet.
- Er hat **ein Tempo** (gemessen rund 160 Wörter pro Minute). Ein Sprechtempo ist nicht mehr
  einstellbar.
- Die Einrichtung lädt für ihn einmalig rund 1,2 GB (Programme rund 1 GB, Modell 216 MB) in
  `~/.local/share/osone/pocket`. Sein Modell belegt rund 1,15 GB Arbeitsspeicher, solange OSone
  geöffnet ist; es wird beim Start seines Dienstes geladen.
- **Antwortet sein Dienst nicht, gibt es keine Ersatzstimme mehr.** Beim Betreten des Gesprächs
  startet OSone seinen Dienst neu und wartet bis zu zwölf Sekunden. Kommt er nicht, antwortet One
  in diesem Gespräch als Text im Fenster, und eine Zeile im Fenster sagt das. Beim nächsten
  Gespräch wird es wieder versucht.
- Auch das Einrichtungsgespräch beim ersten Start spricht Jürgen.
- Schlägt sein Teil der Einrichtung fehl (zum Beispiel ohne Netz), ist OSone trotzdem
  eingerichtet, antwortet aber nur als Text. Die Einstellungen zeigen ihn dann als „nicht bereit".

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
Dein Chat):

| Du sagst | Es passiert |
|---|---|
| „Wie ist das Wetter?", „Wie wird das Wetter morgen in Köln?", „Brauche ich eine Jacke?" | One holt die Werte vom Wetterdienst und sagt sie dir |
| „Zeig mir Dein Tag", „Öffne den Reiter Gedächtnis", „Geh zu Deine Photos" | Der Reiter öffnet sich, One sagt das Wichtigste daraus |
| „One, notiere: Milch kaufen", „Notiz: …", „Schreib auf: …", „Häng einen Zettel an die Tafel: …" | Notizen (seit 2.8.0): Der Zettel hängt im Reiter „Deine Notizen", mit genau deinen Worten. „Nimm den Zettel Milch ab" nimmt ihn ab; passen mehrere, fragt One nach. „Lies mir meine Notizen vor" liest sie vor. „Notier dir, dass …" bleibt ein Eintrag in Ones Gedächtnis |
| „Erinnere mich morgen um neun an den Zahnarzt", „Erinnere mich in 20 Minuten an die Wäsche", „Weck mich um 7 Uhr" | Erinnerungen (seit 5.0.0, Abschnitt 5g): One wiederholt Tag und Uhrzeit und sagt es dir von sich aus, wenn es so weit ist. „Welche Erinnerungen habe ich?", „Lösche die Erinnerung Zahnarzt" |
| „Timer auf zehn Minuten", „Stell einen Timer für die Nudeln auf 8 Minuten" | Ein Timer läuft und steht oben links. „Wie lange läuft der Timer noch?", „Stopp den Timer" |
| „One, Tagebuch", „Neuer Tagebucheintrag", „Ich möchte Tagebuch schreiben" | Das Tagebuch (seit 2.7.0): „Dein Tagebuch" öffnet sich, du erzählst von deinem Tag, One bleibt still. Auf „Fertig" schreibt One daraus einen kurzen Eintrag, liest ihn vor und fragt „Soll ich das so speichern?". Erst dein „Ja" (oder „Speichern" im Fenster) speichert ihn. „Abbrechen" beendet es ohne Eintrag |
| „Was liegt an?", „Gib mir meinen Tagesüberblick", „Wie sieht mein Tag aus?" | Der Tagesüberblick (seit 2.6.0): „Dein Tag" öffnet sich, One sagt die Termine von heute, die Zahl der ungelesenen Nachrichten und das Wetter und fragt, ob sie die Schlagzeilen vorlesen soll. Auf „Ja" liest sie sie vor. Die Sätze setzt das Programm aus den Daten zusammen, nicht das Sprachmodell |
| „Starte Firefox", „Öffne GIMP" | Das Programm startet in seinem eigenen Fenster |
| „Merk dir, dass …", „Kannst du dir merken, dass …", „Trag ins Gedächtnis ein, dass …" | Neuer Eintrag im Gedächtnis |
| „Ändere im Gedächtnis Bello in Rex" | Der Eintrag wird geändert und gespeichert |
| „Vergiss, dass …", „Lösche den Eintrag … aus dem Gedächtnis" | Der Eintrag wird entfernt (nur wenn genau einer passt). Das Sprachmodell selbst kann keinen Eintrag ändern oder entfernen (seit 2.0.0) |
| „Sichere dein Gedächtnis", „Mach eine Sicherung" | Eine Sicherung wird sofort angelegt |
| „Wann wurde zuletzt gesichert?" | One nennt Zeitpunkt und Zahl der Sicherungen |
| „Stell die letzte Sicherung wieder her", „Hol die Sicherung von gestern zurück" | One fragt nach; erst dein „Ja" im nächsten Satz holt den Stand zurück |
| „In Zukunft …", „Ab jetzt …", „Lerne: …" | One lernt eine Regel für ihr Sprechen und Handeln |

Dazu kommen die Befehle für E-Mail, Kalender, Nachrichten, Spotify, Browser und Office aus
Abschnitt 5. Diese Sätze führt das Programm selbst aus, genau und ohne das Sprachmodell.

Von sich aus kann das Sprachmodell fünf Dinge tun, wenn es zur Frage passt: im Web suchen, eine
Seite lesen, das Wetter holen, einen Reiter lesen und einen Eintrag im Gedächtnis anlegen. Mehr
wird ihm nicht angeboten. Nennt es ein Werkzeug, das es nicht gibt, führt OSone nichts aus
(seit 2.0.0). Reiter öffnen, Programme starten, Einträge ändern oder entfernen und Lernen gehen
nur über deine gesprochenen Sätze.

### Laufzeile

Oben in der Mitte zeigt eine Laufzeile immer, was One gerade tut: „One hat zugehört: …", „One denkt
nach", „One sucht im Internet: …", „One liest den Reiter …", „One spricht", „One hört zu".

### One lernt dazu

Ein Sprachmodell kann sich im Betrieb nicht selbst umschreiben. Lernen heißt hier: Was du One
beibringst, wird auf deinem Rechner gespeichert und ihr bei jeder Antwort mitgegeben. Es gilt
damit in jedem späteren Gespräch. Außerdem kennt One
jetzt das Programm: seinen Sinn, alle Reiter und was sie darin tun kann. Was sie gelernt hat,
steht in den Einstellungen unter „Was One gelernt hat" und lässt sich dort entfernen oder ergänzen.

## 4. Die Reiter

Seit 4.0.0 stehen sie um **vier Drehschalter** aus Metall am unteren Rand (vorher vier Wellen):

| Schalter (seit 6.1.0 je ein Thema) | links | rechts |
|---|---|---|
| 1. Reden und Schreiben | Reden, Chat, Messages | Post, MAIL-1, Lieferungen |
| 2. Dein Tag | Tag, Tagebuch | Notizen, Wetter, Presse |
| 3. Freizeit | Musik, Spotify | Photos, Spiele, Browser |
| 4. Programme und One | Schwarm, Apps, Office | Gedächtnis, Einstellungen, Mikrofon |

**So bedienst du sie:** Ein Klick auf einen Namen öffnet ihn. Oder du drehst den Schalter: mit der Maus gezogen
öffnet er beim Loslassen, mit Mausrad oder Pfeiltasten nach einem kurzen Stehenbleiben (Eingabetaste: sofort). Er
rastet bei jedem Namen mit einem Klick ein. Der kleine Strich oben in der Mitte ist **null**: Nur der Schalter der
offenen Seite zeigt auf einen Namen und leuchtet, die anderen stehen auf null. Drehst du ihn auf null, schließt sich
die Seite und „Reden" ist da. Das Mikrofon ist ein Schalter für sich und liegt nicht auf dem Weg des Drehens.

Im Menü stehen die kurzen Namen; One und die Seiten selbst sagen weiter „Dein Tag", „Meine Lieferungen"
und so fort, und alle Sprachbefehle gelten wie bisher. Der offene Reiter ist weiß hinterlegt. Hinter
manchen Namen steht eine kleine Angabe: die Temperatur, dein nächster Termin, die Zahl der Notizen,
ungelesene Post (mit einem kleinen Licht davor) und ob das Mikrofon an ist.

| Nr. | Reiter | Inhalt |
|---|---|---|
| 1 | Reden | Das Gespräch mit One. |
| 2 | Dein Tag | Seit 3.0.0 der Tag als Linie vom Morgen bis zum Abend: Jeder Termin steht an seiner Stunde, ein Punkt zeigt, wie spät es ist, Vergangenes ist blasser; dazu der Knopf „Kalender öffnen". Darunter in Spalten: Post (Zahl der ungelesenen Nachrichten und die drei neuesten), die Woche (die sechs folgenden Tage), Wetter (jetzt, heute, morgen) und Presse (die ersten drei Schlagzeilen der ersten Quelle). Darunter steht, was One auf „Was liegt an?" sagt, mit dem Knopf „Vorlesen". Alles nur lesend; neu gelesen alle fünf Minuten oder mit „Aktualisieren". Seit 2.7.0 steht dort auch „Heute vor einem Jahr" (sonst „vor einem Monat" oder „vor einer Woche"), wenn es zu dem Tag einen Tagebucheintrag gibt; ein Klick öffnet ihn im Tagebuch. |
| 2a | Dein Tagebuch | Seit 2.7.0. Links die Tage mit Eintrag, rechts der offene Eintrag mit dem Foto des Tages aus deinem Bilderordner, dem Text und darunter deinen eigenen Worten („So hast du es erzählt"). „Ändern" und „Löschen" (fragt nach) je Eintrag. Ein neuer Eintrag steht zuerst als Entwurf da, mit „Speichern" und „Verwerfen". Unten „Neuer Eintrag" mit dem Knopf „Jetzt erzählen". |
| 2b | Deine Notizen | Seit 2.8.0. Kurze Notizen als farbige Zettel, die neueste zuerst, jede mit „Abnehmen". Oben ein Feld „Neue Notiz" mit „Anheften". Per Stimme: „One, notiere: …". Ablage: `Dokumente/OSone/Notizen.tresor`, seit 5.0.0 verschlüsselt. |
| 3 | Dein Wetter | Aktuelles Wetter mit Stationswerten (Luftdruck mit Trend, Wind mit Windrose und Böen, Luftfeuchte und Taupunkt, Bewölkung und Sichtweite, Niederschlag, UV-Index, Sonnenschein, gefühlte Temperatur), die nächsten 24 Stunden als Kurve mit Regenrisiko und sieben Tage. |
| 4 | Schwarm | Ones Gedächtnis als Graph: One, KI-Modelle, Bereiche, Erinnerungen und verbindende Wörter. Die Knotengröße ist das Gewicht (Zahl der Verbindungen). Im Menü am ersten Schalter, dazu in den Einstellungen unter „Gedächtnis" („Schwarm öffnen") und per Stimme. |
| 5 | Dein Chat | Das Gespräch als Text, mit der KI, die geantwortet hat, und einem Feld zum Schreiben. |
| 6 | Post | Posteingang deines Postfachs: links die Liste, ungelesene mit einem Punkt, rechts die gewählte Nachricht mit Absender, Betreff und Datum. Nur lesend; den Text der Nachricht holt OSone nicht. |
| 7 | Deine Photos | Bildbibliothek für deinen Bildordner samt Unterordnern: Raster, Lupe mit Filmstreifen, Pfeiltasten. Ein Klick auf den Pfad wählt einen anderen Ordner. |
| 8 | Meine Presse-Nachrichten | Die Top 10 Schlagzeilen von bis zu zehn Quellen, die du selbst einträgst; „Die Quelle" zeigt alle Nachrichten einer Quelle; „Themen im Vergleich" und „Blinder Fleck" stellen die Quellen nebeneinander. Ein Klick auf eine Schlagzeile öffnet den Artikel im Browser von OSone. Wird jede Stunde neu geladen, sofort mit „Aktualisieren" (siehe Abschnitt 5a). |
| 9 | Meine Lieferungen | Deine eigenen Seiten bei Amazon („Meine Bestellungen") und DHL („Meine Sendungen"), in OSone geöffnet. Anmeldung über Einstellungen → Lieferungen (Abschnitt 5b). Auch per Stimme: „Öffne meine Lieferungen". |
| 10 | Deine Messages | Startet das Programm Whatsie (WhatsApp) in einem eigenen Fenster. Auch per Stimme: „Öffne Deine Messages“ oder „Öffne WhatsApp“. Ist Whatsie nicht installiert, sagt OSone das in der Laufzeile und nennt den Befehl `sudo snap install whatsie`. One kann in Whatsie weder lesen noch schreiben. |
| 11 | Meine Musik | Seit 4.0.0 die Mediathek deines Players **thisismade MMP-1** mit seiner Gerätefront (Abschnitt 5d). Auch per Stimme: „Öffne Meine Musik“. |
| 11a | Spotify | Öffnet das Programm Spotify auf deinem Rechner. Auch per Stimme: „Öffne Spotify“. Ist Spotify nicht installiert, sagt OSone das in der Laufzeile. |
| 11b | MAIL-1 | Seit 4.0.0 die Postfächer aus **thisismade MAIL-1**: lesen, schreiben, sortieren (Abschnitt 5e). „Post" ist etwas anderes und bleibt, wie es ist. Auch per Stimme: „Öffne Mail eins“. |
| 12 | Deine Spiele | Eine Seite mit Kacheln; eine Kachel öffnet ein Spiel im Browser von OSone (Abschnitt 5c). Auch per Stimme: „Öffne Deine Spiele". |
| 13 | Apps | E-Mail, Kalender, Nachrichten, Spotify, Browser, jeweils mit eigenem Symbol (siehe Abschnitt 5). Darunter, nach einem Trennstrich, alle Programme dieses Rechners nach Gruppen. |
| 14 | Office | Euro-Office in OSone: Texte, Tabellen, Präsentationen und PDFs aus `Dokumente/OSone` (siehe Abschnitt 6). |
| 15 | Browser | Der Browser in OSone. |
| – | Start (nur per Stimme) | Übersicht und Vorschläge. Seit 2.5.0 nicht mehr in der Leiste; One öffnet die Seite weiter mit „Zeig den Start". |
| – | Gedächtnis (eigener Knopf) | Was One sich merkt; Einträge hinzufügen, bearbeiten und löschen. Das Modell bekommt sie bei jeder Antwort mit. Der Knopf „Sicherung" öffnet die Sicherungen des Gedächtnisses. |

**Der Himmel (seit 3.0.0).** Unter „Reden" ist OSone eine Landschaft, die mit dem Tag mitgeht:
- **One ist die Sonne.** Seit 5.0.0 geht sie auf und unter wie draußen an deinem Ort: am 25. Dezember in Bergheim um
  8:36 und 16:31 Uhr, am längsten Tag um 5:19 und 21:51 Uhr. Von Sonnenuntergang bis Sonnenaufgang ist sie der Mond in
  seiner wirklichen Phase. Das rechnet OSone selbst aus, ohne Internet. Ohne eingetragenen Ort gilt der alte
  Bogen von 6 bis 22 Uhr. Die Ringe um sie folgen ihrer Stimme und, wenn sie zuhört, deiner.
- **Das Wetter von draußen steht am Himmel** (seit 5.0.0): Wolken, so viele wie gemessen, ziehen mit dem Wind; Regen
  fällt auf den Hügel, Schnee bleibt darauf liegen; Nebel; bei Gewitter leuchtet es ab und zu weich hinter den
  Wolken. Sterne sind nur zu sehen, wo keine Wolken sind. Grundlage ist das Wetter, das OSone ohnehin alle 30 Minuten
  holt. Sind in Ubuntu die Animationen abgeschaltet, steht das Bild still.
- **Papierlandschaft in vier Jahreszeiten** (seit 7.0.0): Der Hintergrund ist eine Landschaft aus Papier, je ein Bild für Frühling, Sommer,
  Herbst und Winter. Sie wechselt mit der Jahreszeit und wird abends und nachts dunkler. Unter **Einstellungen › Display** wählst du sie, eine
  feste Jahreszeit, die Naturbilder oder ein eigenes Bild. Die vier Bilder sind wie die Naturbilder mit einer Bild-KI gemacht (Nano Banana von
  Google) und 2560 × 1440 Pixel groß, verkleinert aus 2688 × 1512.
- **Eigene Bilder** (seit 7.0.0): „Bild laden" nimmt JPG, PNG, WebP und AVIF bis 40 MB, höchstens 60 Stück. OSone legt eine Kopie in seinen
  Ordner (`~/.osone/hintergruende`); sie bleibt nach einem Neustart. „Entfernen" löscht nur diese Kopie, nie dein Original. Ein kleines Bild
  wird auf einem großen Bildschirm unscharf; am schärfsten ist es ab 2560 × 1440.
- **Naturbilder aus acht Ländern** (seit 6.1.0, wählbar unter Display), je mit Morgen, Tag, Abend und Nacht, zusammen 32. Sie folgen dem Stand
  der Sonne und gehen weich ineinander über. In der Mitte des Monats wechselt das Land:

  | Jahreszeit | 1. bis 15. | ab dem 16. |
  |---|---|---|
  | Winter (Dezember bis Februar) | Norwegen, Fjord | Island, Wasserfall |
  | Frühling (März bis Mai) | Kanada, Bergsee | Neuseeland, Lupinen |
  | Sommer (Juni bis August) | Spanien, Mittelmeer | Thailand, Felsinseln |
  | Herbst (September bis November) | Japan, Fuji | China, Huangshan |

  Auf der Südhalbkugel sind die Jahreszeiten vertauscht. Bei Wolken, Regen und Schnee wird das Bild blasser und dunkler.
  Die Bilder sind mit einer Bild-KI gemacht (Nano Banana von Google), also keine echten Fotos, und liegen im
  Programm; geladen wird nichts. Jedes Bild hat 2560 × 1440 Pixel (16:9), verkleinert aus dem Original mit
  2688 × 1512. Nichts ist hochgerechnet (seit 6.2.0).
- **Die Schrift richtet sich nach dem Bild:** dunkel vor hellem Himmel, hell in der Nacht und vor den Hügeln. Der Boden
  unter dem Menü ist tagsüber Terrakotta, nachts dunkel.
- **Deine Termine von heute** liegen als Punkte auf dem Bogen, vergangene blasser; was vor Sonnenaufgang oder nach
  Sonnenuntergang liegt, steht unten neben dem Bogen. Der Kalender wird beim
  Start gelesen, alle vier Stunden und immer, wenn du zum Himmel zurückkehrst.
- **Ones Worte** stehen im Himmel, kurze groß, lange kleiner. Solange noch nichts gesagt ist, begrüßt sie dich
  passend zur Uhrzeit.

**Oben eine Zeile:** links Tag und Uhrzeit (das ganze Datum zeigt sich, wenn die Maus darauf ruht), in der
Mitte die Laufzeile mit Ones Zustand („One hört zu", „One spricht …" mit dem Knopf „Stopp"), rechts
„Internet" mit einem kleinen rotierenden Kreis, solange OSone online ist, und das Wetter. Das Wetter wird
beim Start und danach alle 30 Minuten von selbst geladen; der Ort steht da, wenn die Maus darauf ruht, ein
Klick öffnet „Dein Wetter". Die Version steht in den Einstellungen unter Allgemein.

**Die Seiten** steigen als weißes Blatt hinter dem Menü auf, mit dunkler Schrift. One steht
dabei immer ganz in dem Streifen darüber (seit 4.0.0). Der Browser liegt flach
und fast über die ganze Breite. Auch die Einstellungen sind jetzt eine Seite; wählst du einen Reiter,
schließen sie sich. Der Schwarm hat ein dunkles Blatt, damit seine Punkte leuchten.

**Lautstärke (seit 3.1.0):** rechts über dem Menü sitzt ein Drehregler aus Metall für Ones Stimme, von 0 bis
100 in 20 Rasten. Drehen mit der Maus, mit dem Mausrad oder mit den Pfeiltasten; die Einstellung bleibt nach
einem Neustart. Er ändert nur, wie laut One zu hören ist, nicht ihre Stimme. Neben einer offenen Seite steht er
ab 1900 Pixel Fensterbreite, sonst nur unter „Reden"; im Browser und in Office ist er nicht zu sehen.

**Klicks (seit 3.1.0):** Jeder Knopf, Reiter und Schalter klickt leise. Ausschalten in den Einstellungen unter
„Stimme". Klicks in fremden Webseiten und Programmen klingen nicht.

**Der Schwarm klingt (seit 3.1.0):** Jeder Punkt hat einen eigenen Ton. Bewegt sich das Netz, beim Öffnen, beim
Ziehen, Verschieben oder Zoomen, sind die Töne zu hören: schneller heißt lauter und dichter, links und rechts
wie im Bild. Steht es still, ist es still. Derselbe Schalter wie für die Klicks stellt es ab.

**Mikrofon:** rechts unten am vierten Schalter, mit „an" oder „aus" und acht Balken, die dem folgen, was das
Mikrofon hört. In schmaleren Fenstern fehlen das Wort (unter 1700 Pixel) und die Balken (unter 1250); blass heißt dann aus. Ein Klick schaltet es aus und an.

**Fensterbreite:** Das Menü passt sich an; bei jeder Breite ab 960 Pixeln sind alle Namen zu sehen.
**Bewegung:** Die Schalter federn beim Drehen, der Boden wiegt sich um wenige Pixel, die Namen bleiben stehen. Wer in Ubuntu unter
Barrierefreiheit die Animationen abschaltet, sieht ein ruhiges Bild.

**Start:** Alle Vorschläge stehen in einer Zeile und werden bei schmalem Fenster kleiner. Die dünne Linie liegt immer zwischen der oberen Zeile (laufende Arbeit oder der Satz
„Alles ist ruhig") und den Vorschlägen darunter, bei jeder Fenstergröße.

## 5. Apps und Sprachbefehle

| App | Was geht | Beispiel |
|---|---|---|
| E-Mail (Post) | Posteingang lesen: Absender, Betreff, Datum, ungelesen | „Habe ich neue Mails?" |
| Kalender | Termine aus der Ubuntu-App „Kalender", auch eingebundene Online-Konten, oder von deinem eigenen Kalender-Server | „Was steht morgen an?" |
| Kalender-App | öffnen | „Öffne den Kalender" |
| Spotify | öffnen, abspielen, Pause, weiter, zurück, was läuft | „Spiel Musik" · „Nächstes Lied" |
| Nachrichten | Schlagzeilen immer von n-tv.de, One liest vor | „Lies mir die Nachrichten vor" |
| Presse-Nachrichten | Schlagzeilen deiner Quellen vorlesen, eine Quelle abfragen, ein Thema suchen, eine Nachricht im Browser öffnen | „Lies mir die Presse vor" · „Was schreibt die Zeit?" · „Öffne die dritte" |
| Browser | Seite oder Websuche in OSone anzeigen. Seit 2.8.0 jede Seite, die du sagst, mit Adresse oder nur mit Namen; sie geht sofort im Reiter „Browser" auf, ohne Nachfrage | „Such im Internet nach …" · „Öffne n-tv.de" · „Öffne spiegel punkt de" · „Geh auf Spiegel" · „Öffne die Seite von Wikipedia" · „One, öffne Spiegel" |
| Dateien | Dateimanager von Ubuntu öffnen | „Zeig mir deinen Computer" |
| Bilder | Reiter Photos zeigen | „Zeig mir meine Bilder" |
| Office | Reiter Office öffnen | „Öffne Office" |
| Merken | Eintrag ins Gedächtnis | „Merk dir, dass …" |

**E-Mail einrichten:** Einstellungen › Meine Angaben (Abschnitt 5f) oder Reiter Apps. Das Postfach wird schreibgeschützt
geöffnet: nichts wird gesendet, verschoben, gelöscht oder als gelesen markiert.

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

## 5d. Meine Musik mit dem MMP-1 (seit 4.0.0)

Der **thisismade MMP-1** bleibt ein eigenes Programm und spielt die Musik selbst, also weiterhin bit-perfect. OSone
steuert ihn (über die Medienschnittstelle des Desktops) und zeigt seine Front und seine Mediathek. Beide Fassungen gehen,
Python und Rust. Läuft er nicht, startet OSone ihn; sein Fenster geht dabei auf.

- **Gerätefront:** Titel vor, Titel zurück, Stopp, Wiedergabe und Pause, Zufall, Wiederholen (alles, ein Titel, aus), die
  Stelle im Titel, dazu die rote Anzeige. Der Balken in der Anzeige ist die Stelle im Titel; einen Pegel gibt der MMP-1
  nicht nach außen. „BIT-PERFECT" leuchtet bei Lautstärke 100 und Tempo 100 %.
- **Mediathek:** Zuletzt hinzugefügt, Künstler, Alben, Titel, Genres, Lieblingstitel, Meistgespielt und deine Playlists, dazu
  die Suche. Ein Klick auf ein Cover spielt das Album, ein Klick auf seinen Namen zeigt die Titel. Ein Klick auf einen
  Titel beginnt dort; was davor steht, kommt am Ende.
- **Kleiner Spieler** links unten unter „Reden", solange der MMP-1 einen Titel hat.
- **Per Stimme:** „Spiel Musik", „Pause", „Nächstes Lied" gelten dem Player, der gerade spielt, sonst dem in den
  Einstellungen gewählten (ohne Wahl der MMP-1, wenn er installiert ist). „Spiel Musik auf Spotify" meint immer Spotify.
- **Einstellungen › Musik:** Musikordner (bis zu 40), Cover, CD-Import, welcher Player „Spiel Musik" startet, der kleine Spieler,
  „Musik leiser, wenn One spricht" (aus). Der MMP-1 schreibt seine Einstellungen beim Beenden; zum Speichern beendet
  OSone ihn deshalb und startet ihn beim nächsten Titel wieder.

## 5e. MAIL-1 (seit 4.0.0)

Die Seite benutzt **dieselben Konten wie das Programm thisismade MAIL-1**. Hast du sie dort eingerichtet, sind sie hier von selbst da;
trägst du sie hier ein, kennt sie auch MAIL-1. OSone spricht selbst mit deinen Mailservern, MAIL-1 muss dafür nicht laufen.

- **Lesen:** „Alle Eingänge" oder ein Ordner, Filter ungelesen und markiert, Suche auf dem Server. Gestaltete Mails erscheinen
  gestaltet, „Nur Text" zeigt den reinen Text. Eine geöffnete Mail gilt als gelesen. Links öffnen im Browser von OSone.
- **Schreiben:** neue Mail, Antworten, Allen antworten, Weiterleiten (mit Anhängen), Schnellantwort, Dateien bis zusammen 25 MB.
  Was du schreibst, bleibt stehen, wenn du die Seite wechselst; beim Beenden von OSone ist es weg.
- **Sortieren:** markieren, als ungelesen, archivieren, verschieben (auch durch Ziehen auf einen Ordner), löschen. Löschen
  verschiebt in den Papierkorb; endgültig löschen geht nur im Programm MAIL-1.
- **Senden kannst nur du**, mit dem Knopf. One hat keinen Weg dazu. Sie liest auf Wunsch Absender und Betreff vor (abschaltbar).
- **Ablage:** `Dokumente/OSone/Mail-1` mit `Anhänge` (was du speicherst) und `Gesendet` (eine Kopie jeder Mail aus OSone). Alles
  andere bleibt beim Anbieter.
- **Schutz:** nur verschlüsselte Verbindungen mit geprüftem Zertifikat; Passwörter im Schlüsselbund von Ubuntu; Bilder aus dem
  Netz erst auf Klick; in Mails läuft kein fremder Code.
- **Einstellungen › MAIL-1:** Konten, Server, Verschlüsselung, Signatur, „Verbindung prüfen", Bilder aus dem Netz, wie oft abgerufen
  wird (Vorgabe 15 Minuten), Meldung, kleine Anzeige. Solange das Programm MAIL-1 offen ist, speichert OSone keine
  Konten, weil MAIL-1 die Änderung überschreiben würde.

## 5f. Meine Angaben, Schutz und Suche (seit 4.1.0)

**Einstellungen › Meine Angaben** ist der eine Ort, an dem jeder seine persönlichen Angaben selbst einträgt. Voreingestellt ist nichts mehr;
was bei einem Update schon eingetragen war, gilt weiter.

- **Über mich:** Name (so spricht One dich an), Ort für das Wetter, Bildordner (ohne Eintrag der Bilderordner von Ubuntu).
- **Meine E-Mail** (Reiter „Post"): Adresse, Passwort, Server und Port. Den Server füllt OSone bei bekannten Anbietern aus, sonst probiert es
  `imap.` und `mail.` vor deiner Domain; findet es nichts, trägst du ihn ein. Gespeichert wird nur nach erfolgreicher Anmeldung.
- **Mein Kalender:** der Ubuntu-Kalender wie bisher oder ein eigener Kalender-Server (CalDAV). OSone liest dort nur, beim Start und alle vier
  Stunden; ist der Server nicht erreichbar, bleiben die letzten Termine. Google lässt diesen Weg mit einfachem Passwort nicht zu: dafür den
  Ubuntu-Kalender mit einem Online-Konto verwenden.
- **Weitere Konten:** führt zu MAIL-1 und zur Anmeldung bei Amazon und DHL.

**Wie die Zugänge geschützt sind**

- E-Mail- und Kalender-Zugang (Adresse, Server, Benutzername, Passwort) und die vom Kalender-Server geholten Termine liegen verschlüsselt in
  `~/.osone` (AES-256-GCM). Gegen AES-256 hilft nach heutigem Wissen auch ein Quantencomputer nicht. Der Schlüssel ist zufällig und liegt im
  Schlüsselbund von Ubuntu; gibt es keinen, liegt er in einer Datei, die nur du lesen kannst, und die Seite sagt das.
- **Umzug alter Zugänge:** Das Passwort aus `mail.json` (bis 4.0.0 unverschlüsselt) zieht beim ersten Start um. Die alte Datei wird erst gelöscht,
  wenn die verschlüsselte Fassung zurückgelesen ist. Ist der Schlüsselbund gesperrt, geht nichts verloren: OSone sagt es und fragt später wieder.
  Wer danach zu 4.0.0 zurückgeht, trägt das Postfach dort neu ein.
- **Verbindungen:** nur verschlüsselt und mit geprüftem Zertifikat, mindestens TLS 1.2. Bis 4.0.0 hat „Post" das Zertifikat des Servers nicht
  geprüft; das ist behoben.
- **„Was unterstützen deine Anbieter?"** fragt jeden eingetragenen Server (auch die von MAIL-1), ohne sich anzumelden: welche TLS-Fassung, und
  kann er den quantensicheren Schlüsseltausch (X25519MLKEM768)? OSone bietet ihn von sich aus an; ob er zustande kommt, bestimmt der Anbieter.
- **Grenzen:** Der Schutz ist so stark wie deine Anmeldung am Rechner. Der Schlüsselbund selbst wird von Ubuntu verschlüsselt, nicht von OSone.
  Name, Ort, Bildordner, Erinnerungen, die Zeilen in „Dein Chat" und die Sicherungen des Gedächtnisses sind **nicht** verschlüsselt; sie
  liegen in deinem persönlichen Ordner.
  Gegen einen gestohlenen Rechner hilft für alles zusammen die Festplattenverschlüsselung von Ubuntu.

**Gedächtnis, Tagebuch und Notizen (seit 5.0.0 verschlüsselt)**

- **Was:** Ones Einträge im Gedächtnis, was sie gelernt hat, jeder Tag im Tagebuch samt Entwurf, und deine Notizen. Gleiches Verfahren wie bei
  den Zugängen (AES-256-GCM), mit einem eigenen Schlüssel im Schlüsselbund. In OSone merkst du davon nichts.
- **Umzug:** beim ersten Start von 5.0.0. Jede lesbare Datei wird erst entfernt, wenn ihre verschlüsselte Fassung zurückgelesen und gleich ist.
  Legst du später selbst eine Datei `2026-12-19.md` oder `Notizen.md` in den Ordner, übernimmt OSone sie binnen einer Minute.
- **Außerhalb von OSone** lassen sich Tagebuch und Notizen nicht mehr in einem Texteditor öffnen (`.tresor` statt `.md`).
- **Ist der Schlüsselbund gesperrt,** sagt OSone das und wartet. Nichts gilt dann als leer, nichts wird überschrieben.
- **Wichtig:** Der Schlüssel liegt nur im Schlüsselbund dieses Rechners. Geht die Platte kaputt, brauchst du beides: den gesicherten Schlüssel
  und eine Wochensicherung (nächster Abschnitt). Die tägliche Sicherung des Gedächtnisses gibt es weiter; sie bleibt mit Absicht lesbar.
- **Zurück zu 4.1.0:** Diese Version kann die verschlüsselten Texte nicht lesen. Vorher im Terminal
  `cd ~/.local/share/osone/services/orchestrator && ./.venv/bin/python -m osone_orchestrator.safe lesbar` macht Tagebuch und Notizen wieder lesbar
  (OSone dabei geschlossen lassen); das Gedächtnis holst du aus einer Sicherung zurück.

**Schlüssel und Wochensicherung (seit 6.2.1), Einstellungen › Schlüssel**

- **Alle Schlüssel:** Jeder Schlüssel, den OSone verwendet, lässt sich zeigen und kopieren: für Gedächtnis, Tagebuch und Notizen, für „Meine
  Angaben", für Fenster und Dienste, Office und den Ton. Er steht erst nach einem Klick da und verschwindet nach einer Minute. Sichern musst du
  nur die ersten beiden, am besten ausgedruckt. Passwörter (MAIL-1, Post, Kalender) stehen dort nicht. Ein kopierter Schlüssel bleibt in der
  Zwischenablage, bis du etwas anderes kopierst.
- **Einmal die Woche** sichert OSone Tagebuch, Notizen und Gedächtnis verschlüsselt auf ein Laufwerk, das du auswählst: ein USB-Stick oder eine
  andere Platte, Ordner `OSone-Wochensicherung`. Der Schlüssel ist nicht dabei. Ist das Laufwerk nicht angesteckt, sagt OSone das und holt
  die Sicherung nach. OSone muss dafür offen sein. Die letzten acht Sicherungen bleiben. Bis du ein Laufwerk wählst, ist nichts eingeschaltet.
- **Auf einem neuen Rechner:** OSone installieren, Laufwerk auswählen, Schlüssel einsetzen, „Zurückholen". Dabei wird nur ergänzt, was fehlt;
  Vorhandenes bleibt unverändert. Auch Einträge, die du seit der Sicherung gelöscht hast, kommen so wieder.
- **Tippfehler** in einem abgetippten Schlüssel erkennt OSone. Ein vorhandener Schlüssel wird nie durch einen anderen ersetzt.
- **Beim Deinstallieren** bleibt der Schlüssel erhalten, solange eine Wochensicherung eingerichtet ist.

**Suche über alles:** „Was habe ich über Anna geschrieben?" oder „Durchsuche alles nach Anna" sucht in Tagebuch, Notizen, Post (Absender und Betreff
im Posteingang) und Gedächtnis, ohne Sprachmodell. Eine Seite zeigt die Stellen, One nennt Zahl und Orte und deinen neuesten eigenen Eintrag;
was andere geschrieben haben, liest sie dabei nicht vor. Auf der Seite kannst du auch tippen.

**Versionsnummer:** steht auf jeder Seite oben links unter Tag und Uhrzeit.

## 5g. Erinnerungen und Timer (seit 5.0.0)

Hier spricht One zum ersten Mal von sich aus: nur, wenn etwas fällig ist, das du selbst bestellt hast.

- **Zeiten:** „in 20 Minuten", „in einer halben Stunde", „um halb vier", „morgen um neun", „am Montag um 8 Uhr 30", „am 3. Januar um 10 Uhr".
  One wiederholt immer, was sie verstanden hat. Fehlt die Uhrzeit, fragt sie nach. Ohne Tageszeit gilt die nächste passende Stunde;
  „morgen um drei" ist der Nachmittag.
- **Wenn es so weit ist,** klingen Glocken, eine Karte erscheint, und One sagt es im Gespräch. Sie fällt dir und sich selbst nicht ins Wort und
  wartet, solange du Tagebuch erzählst. Danach gilt „Erledigt" oder „Danke", oder „Später" (zehn Minuten) und „Noch mal in fünf Minuten".
  Dieselben Knöpfe stehen auf der Karte.
- **Ein laufender Timer** zählt oben links herunter und lässt sich dort anhalten. Alle offenen stehen auf „Dein Tag"; dort kannst du sie auch eintippen.
- **OSone muss dafür offen sein.** Was fällig wurde, während es geschlossen war, sagt One beim nächsten Start mit der Uhrzeit dazu. Als Wecker
  bei ausgeschaltetem Rechner taugt es also nicht.
- Wiederkehrende Erinnerungen („jeden Morgen") gibt es nicht; One sagt das. Verstehen und Sprechen macht das Programm, nicht das Sprachmodell.
  Die Liste liegt in `~/.osone/erinnerungen.json`, nur auf diesem Rechner.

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
  bis zu drei Mal je Antwort. Sagst du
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
    je Sicherung. **Nie** enthalten ist der Mail-Zugang.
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
- **Nur lokale KI** (seit 2.0.0): Sprachmodell, Erkennung und Stimme laufen auf deinem Rechner und
  brauchen nach der Installation kein Internet. Kein Satz und kein Eintrag aus deinem Gedächtnis
  geht an einen KI-Dienst im Internet; OSone enthält dafür weder einen Schlüssel noch den Code.
  Ins Internet geht One nur zum Nachschlagen und Anzeigen (Websuche, Seiten, Wetter, Presse, Post,
  Lieferungen, Browser).
- **Fremder Text gibt One keine Befehle** (seit 1.0.0). Was One aus dem Internet, aus E-Mails,
  Nachrichten, Dokumenten oder dem Kalender liest, haben andere geschrieben. Steht dort „Speichere
  das", „Vergiss jenes" oder „Öffne diese Adresse", dann befolgt One das nicht. Das Programm
  erzwingt es zusätzlich: Sobald One in einer Antwort fremden Text gelesen hat, kann sie in
  derselben Antwort nichts mehr im Gedächtnis speichern, und sie liest nur noch Adressen, die im gelesenen Text standen oder
  die du genannt hast. Für dich heißt das: Soll One etwas Gelesenes behalten, sag es als eigenen
  Satz („Merk dir, dass …"); das geht wie bisher sofort.
- **Abruf nur von geprüften Adressen** (seit 1.0.0). One verbindet sich genau mit der Adresse, die
  vorher als öffentlich geprüft wurde. Ein Name, der sich nach der Prüfung auf deinen Rechner
  oder dein Heimnetz umstellt, erreicht nichts.

## 8. Einstellungen

Seit 3.0.0 sind die Einstellungen eine eigene Seite (vorher ein Kasten unten rechts). Seit 1.1.0 sind sie in Reiter geordnet (seit 4.0.0 elf), links die Bereiche, rechts der Inhalt.
Weggefallen ist nichts; Sicherung, E-Mail-Zugang und Bildordner bleiben außerdem an ihrem
bisherigen Ort (Reiter Gedächtnis, Apps, Deine Photos). Oben rechts stehen in jedem Reiter
**OSone beenden** und **Schließen**.

| Reiter | Inhalt |
|---|---|
| Allgemein | **Name der KI** (Vorgabe One). **Status:** Ollama, KI-Modell, Sprache, Audio; aktualisiert sich alle paar Sekunden. Version. **Ursprung:** der erste Entwickler Nick Vasilescu (GitHub `nickvasilescu`, Ursprungsprojekt `os1-her`, MIT-Lizenz) und der Dank an ihn. |
| KI | **Welche KI antwortet:** das Modell `qwen3.5:4b` auf deinem Rechner, die einzige KI in OSone. Darunter der Zustand des Modells (installiert, geladen) und von Ollama. Es gibt hier nichts zu wählen und kein Feld für einen Schlüssel (seit 2.0.0). |
| Stimme | **Sprachausgabe:** „One spricht ihre Antworten" an oder aus (aus: Antwort nur als Text). **Stimme von One:** Jürgen (Pocket TTS, 24 kHz) mit seinem Zustand („bereit" oder „nicht bereit") und „Probe hören". Seit 2.0.1 gibt es keine Wahl der Stimme, kein Sprechtempo und keine Seite „Stimme" mehr. |
| Musik | Seit 4.0.0: Musikordner, Cover und CD-Import des MMP-1, welcher Player „Spiel Musik" startet (Abschnitt 5d). |
| MAIL-1 | Seit 4.0.0: Konten, Server, Signatur und wie oft abgerufen wird (Abschnitt 5e). |
| Meine Angaben | Seit 4.1.0 (vorher „Konten und Apps"): Name, Ort, Bildordner, E-Mail, Kalender, Schutz (Abschnitt 5f). |
| Schlüssel | Seit 6.2.1: alle Schlüssel zeigen und kopieren, Wochensicherung, gesicherten Schlüssel einsetzen (Abschnitt 5f). |
| Display | Seit 7.0.0: Hintergrund wählen, eigene Bilder laden und entfernen, Jahreszeit, Licht am Abend (Abschnitt „Der Himmel"). |
| Mein Ubuntu | „Seite Mein Ubuntu öffnen" führt zur bisherigen Seite. |

## 9. Wo was liegt

| Ort | Inhalt |
|---|---|
| `/opt/OSone` | das Programm |
| `~/.local/share/osone` | Dienste, Sprachmodelle, Protokolle |
| `~/.config/osone` | Verbindungsdaten der App |
| `~/.osone` | Profil, Gedächtnis, Tresor mit E-Mail- und Kalender-Zugang (`tresor.bin`, verschlüsselt), Termine vom Kalender-Server (`kalender.bin`, verschlüsselt), Bildordner (`photos.json`), eigene Hintergrundbilder (`hintergruende`), bekannte Programme (`programs.json`), Stimmwahl (`voice.json`), Wetter-Ort (`place.json`), Gelerntes (`lessons.tresor`, verschlüsselt), Kennung des Schlüssels für die Texte (`texttresor.json`), Erinnerungen (`erinnerungen.json`), Einstellungen der Sicherung (`backup.json`) und der Wochensicherung (`weekly.json`) |
| `~/.config/thisismade-mail-1`, `~/.config/mmp-1`, `~/.config/mmp-1r` | Konten von MAIL-1 (ohne Passwörter) und Einstellungen des MMP-1. Sie gehören diesen Programmen; OSone liest sie und schreibt nur, wenn du in den Einstellungen speicherst. |
| `Dokumente/OSone/Mail-1` | gespeicherte Anhänge und Kopien der aus OSone gesendeten Mails. Bleibt beim Deinstallieren erhalten. |
| `~/OSone-Sicherung` | Sicherungen des Gedächtnisses (`gedaechtnis-<Datum>_<Uhrzeit>.json`), sofern kein anderer Ordner gewählt ist. Bleibt beim Deinstallieren erhalten. |
| `~/.cache/osone/thumbs` | Vorschaubilder |
| `Dokumente/OSone` | deine Office-Dokumente |
| `Dokumente/OSone/Notizen.tresor` | deine Notizen, verschlüsselt (bis 4.1.0 `Notizen.md`) |
| `Dokumente/OSone/Tagebuch` | dein Tagebuch, eine verschlüsselte Datei je Tag (bis 4.1.0 lesbare Textdateien); bleibt beim Entfernen von OSone erhalten |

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
- **Gehirn:** das Sprachmodell in Ollama auf diesem Rechner, ein Aufruf je Antwort. Ones Vorgaben
  (`services/voice/osone_voice/SOUL.md`, dazu Programm- und Sprechregeln in `brain.py`) nennen nur,
  was dieses Modell wirklich kann. Einen anderen Weg zu einem KI-Modell gibt es im Code nicht mehr.
- **Vorwärmen** (seit 2.0.0): Beim Betreten des Gesprächs schickt der Sprach-Arbeiter Ones feste
  Vorgaben einmal an Ollama und verlangt ein einziges Zeichen. Ollama behält, was es gelesen hat;
  die erste echte Antwort muss dann nur noch Gedächtnis, Frage und Hinweis lesen. Mit
  `OSONE_WARM_UP=0` in der `.env` ist das abgeschaltet.
- **Feste Regeln statt Modell:** Welcher Satz ein Befehl ist, welche Fläche zu einem Satz passt und
  wie die Einrichtung deine Antworten deutet, entscheiden feste Regeln im Programm.
- **Office:** Euro-Office-Dokumentenserver in einem Podman-Container, nur auf 127.0.0.1.
- **Bau:** GitHub Actions baut das .deb, installiert es zur Probe auf einem Ubuntu-Rechner,
  prüft die Dienste, das echte Fenster (Gespräch beitreten, jeden Reiter öffnen, One im Reiter
  Karten anschreiben), Office (öffnen, tippen, speichern) und den Deinstaller und veröffentlicht
  das Release `v<Version>`. Die
  Versionsnummer steht in der Datei `VERSION` und gilt für Paket, Release und Anzeige.

## 11. Bekannte Grenzen

- **Jürgen:** 24 kHz, 16 Bit, ein Tempo, eine Stimme. Weitere deutsche Stimmen bringt Pocket TTS
  nicht mit. Im Vorab-Test verstand die Erkennung 99,5 % seiner zehn Testsätze (schlechtester
  Satz 95 %); er spricht leise und wird deshalb um den Faktor 1,4 angehoben. Sein
  Modell braucht rund 1,15 GB Arbeitsspeicher, solange OSone geöffnet ist. Ohne seinen Dienst
  antwortet One nur als Text; eine zweite Stimme gibt es nicht. Wie er über deine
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
  Mikrofon.
- Office ist auf einem Ubuntu-Rechner bei GitHub geprüft (anlegen, öffnen, tippen, speichern),
  aber noch nicht auf deinem Rechner. Der erste Start nach dem Einrichten dauert etwa eine Minute.
- Photos zeigt JPG, PNG, WebP, GIF und AVIF, keine RAW-Dateien. Angezeigt wird nur, nicht
  bearbeitet.
- Schwarm zeigt das Gedächtnis und seine Verknüpfungen. Die inneren Gewichte des Sprachmodells
  lassen sich nicht sinnvoll darstellen.
- Hintergrund-Helfer, die länger für dich arbeiten (E-Mails sortieren, etwas buchen), gibt es nicht.
  Der Weg dorthin lief im Ursprungsprojekt über Cloud-Modelle und ist seit 2.0.0 entfernt.
- Aus dem Ursprungsprojekt ist noch die Steuerung deines Rechners durch einen Helfer im Code (der
  Cua-Treiber hinter der Seite „Mein Ubuntu"); sie bleibt auf deinen Wunsch. Entfernt sind seit
  2.0.1 die Anbindung an Composio (fremde Konten), die Fernsicht auf einen Cloud-Rechner und die
  Seite „Stimme" mit ihren drei Voreinstellungen, seit 7.0.0 auch der Rest davon: die Tabelle der
  Verbindungen, die Karten, „Mach das rückgängig" für das Postfach und die Sprachbefehle „etwas
  wärmer", „langsamer", „schneller", die auf Jürgen nie gewirkt haben.
- Die integrierte Grafik wird für das Sprachmodell nicht genutzt; es rechnet auf der CPU.

- **Vorwärmen:** In den ersten Sekunden nach dem Betreten des Gesprächs rechnet der Rechner dafür.
  Ob die erste Antwort auf deinem Rechner dadurch spürbar schneller kommt, ist dort nicht gemessen.
- **Sprechregeln:** Weil One erst nach der ganzen Antwort spricht, dauert es bis zum ersten Wort
  länger als vorher, besonders bei langen Antworten und beim lokalen Modell.
- **Eigenes Handeln des Modells:** Die Sätze aus „Alles per Stimme" führt das Programm selbst aus.
  Was das Modell darüber hinaus von sich aus tut (zum Beispiel ohne Aufforderung suchen), tut ein
  kleines lokales Modell unzuverlässig.

## 12. Versionen

| Version | Inhalt |
|---|---|
| 7.0.0 | **Papierlandschaft, Display, aufgeräumter Code.** Neuer Hintergrund aus Papier, ein Bild je Jahreszeit, in 2560 × 1440. Neuer Bereich „Display" in den Einstellungen: Hintergrund wählen, eigene Bilder laden und wieder entfernen, Jahreszeit festhalten, abends dunkler oder nicht. Die Naturbilder bleiben wählbar. Aus dem Code sind die Reste des Ursprungsprojekts entfernt, die nichts mehr bewirkt haben. Behoben: Scheiterte eine Websuche, nannte One manchmal eine Quelle, bei der sie nichts gefunden hatte; jetzt sagt sie, dass sie es nicht prüfen konnte. |
| 6.1.0 | **Naturbilder aus acht Ländern, neue Metallschalter.** 32 realistische Bilder statt der orangen Landschaft: je Jahreszeit zwei Länder mit Wechsel am 16. des Monats, dazu Morgen, Tag, Abend und Nacht, nachts mit Sternen und in Norwegen und Island mit Polarlicht. Drehschalter und Lautstärkeregler aus gedrehtem Stahl mit poliertem Rand, in hoher Auflösung; die Namen im Menü sind nach Themen neu verteilt. Regen und Schnee sind deutlicher, nahe Tropfen und Flocken größer als ferne. Hinter Ones Worten liegt ein weicher Schleier, damit sie vor jedem Bild lesbar sind. |
| 6.2.1 | **Schlüssel und Wochensicherung.** Neuer Bereich „Schlüssel" in den Einstellungen: alle Schlüssel zeigen, kopieren und einen gesicherten wieder einsetzen. Einmal die Woche sichert OSone Tagebuch, Notizen und Gedächtnis verschlüsselt auf einen Stick oder eine andere Platte; von dort lassen sie sich zurückholen, auch auf einem neuen Rechner. |
| 6.2.0 | **Die Naturbilder in echter Auflösung.** Alle 32 Bilder sind durch die Originale ersetzt: 2560 × 1440, verkleinert aus 2688 × 1512, und weniger stark gepackt. In 6.1.0 waren es kleine Vorschaubilder (1344 × 756), die hochgerechnet und deshalb pixelig waren. Sonst ist nichts geändert. |
| 6.0.0 | **Gemalte Landschaft.** Statt glatter Farbflächen steht unter dem Himmel ein Tal mit Bergen, Wäldern und Nebel: 16 Bilder, vier je Jahreszeit (Morgen, Tag, Abend, Nacht), die dem Stand der Sonne folgen und ineinander übergehen. One leuchtet wärmer und weiter. Die Schrift ist vor hellem Himmel dunkel, vor den Hügeln hell. Der Boden unter dem Menü ist tagsüber Terrakotta. Funktionen, Stimme und Sprachbefehle sind unverändert. |
| 5.0.0 | **Erinnerungen und Timer, verschlüsselte Texte, echter Himmel.** „Erinnere mich morgen um neun an den Zahnarzt" und „Timer auf zehn Minuten": One sagt es von sich aus, wenn es so weit ist (Abschnitt 5g). Gedächtnis, Tagebuch und Notizen sind mit AES-256 verschlüsselt, vorhandene ziehen beim ersten Start um (Abschnitt 5f). Am Himmel steht das Wetter von draußen mit Wolken, Regen, Schnee, Nebel und Gewitter, der Mond in seiner echten Phase, und One geht auf und unter wie die Sonne an deinem Ort. Aufgeräumt: neutrale deutsche Beispieldaten, und die Stildatei ohne überholte Regeln aus 2.x. Der Deinstaller macht Tagebuch und Notizen wieder lesbar. |
| 4.1.0 | **Meine Angaben, verschlüsselte Zugänge, Suche über alles.** Neuer Bereich „Meine Angaben" in den Einstellungen (statt „Konten und Apps"): Name, Ort, Bildordner, E-Mail mit Server und Kalender trägt jeder selbst ein, nichts ist voreingestellt, alte Eingaben gelten weiter. Neu: eigener Kalender-Server (CalDAV, nur lesen). E-Mail- und Kalender-Zugang liegen mit AES-256 verschlüsselt, der Schlüssel im Schlüsselbund. OSone prüft auf Knopfdruck, welche Verschlüsselung deine Anbieter können, auch quantensicher. Behoben: „Post" prüft jetzt das Zertifikat des Servers. „Was habe ich über Anna?" durchsucht Tagebuch, Notizen, Post und Gedächtnis. Die Versionsnummer steht oben links. |
| 4.0.0 | **Drehschalter, MMP-1 und MAIL-1.** Das Menü sind vier Drehschalter aus Metall mit Nullstellung (Maus, Mausrad, Pfeiltasten, Klick auf den Namen). „Musik" zeigt Front und Mediathek deines Players thisismade MMP-1 und steuert ihn; Spotify hat einen eigenen Namen im Menü. „MAIL-1" ist neu: die Postfächer aus thisismade MAIL-1 mit Lesen, Antworten, Weiterleiten, Anhängen, Archivieren und Löschen; „Post" bleibt, wie es war. Unter „Reden" stehen auf Wunsch zwei kleine Geräte für Post und Musik. Zwei neue Bereiche in den Einstellungen. „Photos" steht jetzt am ersten Schalter. Stimme und Zuhören sind unverändert. |
| 3.1.0 | **Lautstärke, Klänge, Schwarm im Menü.** Über dem Menü sitzt rechts ein Drehregler aus Metall für Ones Lautstärke (Maus, Mausrad, Pfeiltasten, 20 Rasten; die Einstellung bleibt). Jeder Knopf, Reiter und Schalter klickt leise. „Schwarm" steht wieder im Menü, in der ersten Reihe, und klingt, wenn er sich bewegt; beim Öffnen entfaltet er sich sichtbar. Alle Klänge lassen sich in den Einstellungen unter „Stimme" ausschalten. |
| 3.0.0 | **„Horizont": das neue Gesicht von OSone.** One ist die Sonne auf ihrem Weg über den Himmel, nachts der Mond; der Himmel wechselt die Farbe mit der Uhrzeit, und deine Termine von heute liegen auf dem Bogen. Das Menü sind vier Wellen am unteren Rand mit kurzen Namen, der offene Reiter weiß. Alle Seiten sind weiße Blätter mit dunkler Schrift, die hinter dem Menü aufsteigen. „Dein Tag" zeigt den Tag als Linie, „Post" eine Liste mit der gewählten Nachricht daneben, die Einstellungen sind eine eigene Seite. „Dein Chat" (bisher „Deine Karten", 2.8.2) ist mit dabei. Stimme, Zuhören und alle Sprachbefehle sind unverändert. |
| 2.8.2 | **„Dein Chat" statt „Deine Karten".** Der Reiter zeigt schon lange das Gespräch mit One als Text; jetzt heißt er auch so, in der Leiste, in Ones Antworten und in dieser Anleitung. Per Stimme geht „Öffne den Chat", „Zeig meinen Chat" und weiter „Öffne die Karten". Sonst wie 2.8.1. |
| 2.8.1 | **Stimme auf frisch eingerichteten Rechnern.** Seit dem 20. Dezember 2026 ließ sich Jürgen auf einem Rechner, auf dem OSone neu eingerichtet wird, nicht mehr laden: Eine Hilfsbibliothek (`tokenizers` 1.0.0) hatte einen Aufruf entfernt, den Pocket TTS 4 braucht; One antwortete dort nur als Text. Die Einrichtung legt die Bibliothek jetzt auf eine Version davor fest. Rechner, auf denen Jürgen schon lief, waren nicht betroffen, weil ein Update vorhandene Bibliotheken nicht erneuert. Gelingt die Stimme nicht, nennt die Einrichtung jetzt den Grund. Sonst wie 2.8.0. |
| 2.8.0 | **Webseiten sagen, Deine Notizen, neue untere Zeile.** **Notizen:** neuer Reiter „Deine Notizen" hinter „Dein Tagebuch". „One, notiere: Milch kaufen" heftet einen Zettel an, „Nimm den Zettel Milch ab" nimmt ihn ab, „Lies mir meine Notizen vor" liest sie vor; im Reiter lassen sich Notizen auch tippen und abnehmen. Die Notiz ist Wort für Wort das Gesagte, und was One dazu sagt, setzt das Programm zusammen (kein Sprachmodell). Ablage: `Dokumente/OSone/Notizen.md`, eine Zeile je Notiz, nur auf diesem Rechner. **Untere Zeile:** Die Menüleiste (jetzt 16 Reiter) steht immer in der Mitte des Fensters. Gedächtnis, Einstellungen und Mikrofon stehen rechts unten übereinander statt nebeneinander; das gibt der Leiste mehr Platz. Der Infotext links wird mit „…" gekürzt, wenn die Leiste den Platz braucht; die Versionsnummer steht in der Zeile erst ab 2700 Pixel Fensterbreite (sie steht auch in den Einstellungen). In sehr schmalen Fenstern rollt die Leiste weiter seitlich. **Webseiten:** siehe unten. |
| 2.8.0 | **(Fortsetzung) Webseiten sagen.** Egal welche Webseite du sagst: One trägt sie im Reiter „Browser" ein und ruft sie ab, sofort und ohne Nachfrage, ohne dass du etwas einstellen musst. Mit Adresse: „Geh auf wetter.com", auch so, wie man sie spricht („spiegel punkt de", „n bindestrich tv punkt de", „w w w punkt wikipedia punkt org"); mehr Endungen als bisher (unter anderem .fr, .nl, .it, .uk, .app, .shop). Nur mit Namen: „Geh auf Spiegel", „Besuch Wikipedia", „Öffne die Seite von Wikipedia", „Ruf die Webseite der Tagesschau auf". Dann sucht OSone den Namen im Netz und öffnet die Startseite der Seite, die den Namen in ihrer Adresse trägt; gibt es keine solche, den ersten Treffer, und One sagt das dazu. Findet die Suche nichts, zeigt der Browser die Suche nach dem Namen. „One, öffne Spiegel" startet wie bisher zuerst ein Programm dieses Namens; gibt es keines, öffnet es jetzt die Webseite. „Öffne n-tv" und „Geh auf n-tv" öffnen die Seite; „Lies mir die Nachrichten vor" liest weiter vor. Erkannt wird das vom Programm, nicht vom Sprachmodell; welche Seite zu einem Namen gehört, entscheidet die Websuche und kann danebenliegen. Die Leiste unten ist unverändert wie in 2.7.0. An Stimme und Spracherkennung ist nichts geändert. |
| 2.7.0 | **Tagebuch, und Schwarm in den Einstellungen.** Neuer Reiter „Dein Tagebuch" hinter „Dein Tag": Du sagst „One, Tagebuch" und erzählst von deinem Tag; One bleibt still, bis du „Fertig" sagst, schreibt daraus einen kurzen Eintrag, liest ihn vor und speichert ihn erst auf dein „Ja" oder auf „Speichern" im Fenster. Bis dahin steht er als Entwurf im Reiter und lässt sich ändern oder verwerfen. Den Eintrag schreibt das Sprachmodell; es bekommt dafür keine Werkzeuge (kein Internet, kein Eintrag ins Gedächtnis), und deine eigenen Worte stehen unter dem Eintrag, weil das Modell etwas falsch zusammenfassen kann. Ablage: eine Textdatei je Tag (`2026-12-19.md`) im Ordner Dokumente/OSone/Tagebuch, lesbar und änderbar ohne OSone; ein zweites Erzählen am selben Tag wird angehängt. Das Foto des Tages (das erste Bild dieses Tages aus deinem Bilderordner) wird nur genannt, nicht kopiert. Auf „Dein Tag" hängt ein Zettel „Heute vor einem Jahr" (sonst „vor einem Monat" oder „vor einer Woche"), wenn es dazu einen Eintrag gibt. One erinnert nicht von selbst ans Tagebuch. Das Tagebuch gehört nicht zum Gedächtnis und nicht zu dessen Sicherung; es sind deine Dateien. **Schwarm:** nicht mehr in der Leiste (weiter 15 Reiter); du öffnest ihn in den Einstellungen unter „Gedächtnis" mit „Schwarm öffnen" oder per Stimme („Zeig den Schwarm"). An Stimme und Spracherkennung ist nichts geändert. |
| 2.6.0 | **Tagesüberblick.** „Dein Tag" ist jetzt eine Tafel mit Zetteln in den OSone-Farben: Termine, Post, die Woche, Wetter und Presse, darunter der Text, den One spricht, mit dem Knopf „Vorlesen". Neuer Sprachbefehl „Was liegt an?" (auch „Gib mir meinen Tagesüberblick", „Wie sieht mein Tag aus?"): One sagt die Termine von heute, die Zahl der ungelesenen Nachrichten und das Wetter und fragt, ob sie die Schlagzeilen vorlesen soll. Die Sätze setzt das Programm Wort für Wort aus Kalender, Postfach, Wetterdienst und Pressequellen zusammen; das Sprachmodell ist daran nicht beteiligt, es kann also keinen Termin und keine Zahl erfinden. Absender, Betreffzeilen und Schlagzeilen stehen nur auf der Tafel; One spricht von der Post nur die Zahl und liest Schlagzeilen erst auf dein Ja. One meldet sich nicht von selbst, nur auf die Frage oder den Knopf. Die Lieferungen fehlen im Überblick, weil die Seiten von Amazon und DHL nicht ausgelesen werden. Der Zeitstrahl von „Heute" und die Frage „Soll ich den Kalender öffnen?" sind entfallen; der Knopf „Kalender öffnen" steht auf dem Zettel Termine. An Stimme und Spracherkennung ist nichts geändert. |
| 2.5.1 | **Startkorrektur.** Wer kurz nach dem Öffnen des Programms das Gespräch betrat, konnte bei „Dein OSone wird gestartet" hängen bleiben: One wird beim Anlegen des Gesprächsraums genau einmal gerufen, und war ihr Sprach-Arbeiter da noch nicht angemeldet, kam sie nie. Jetzt prüft das Fenster nach dem Verbinden, ob One da ist. Fehlt sie nach 8 Sekunden, betritt es von selbst einen neuen Raum und ruft sie erneut; nach 90 Sekunden ohne One erscheint auf der ersten Seite eine Meldung mit dem Knopf „Erneut versuchen". Der Knopf der ersten Seite heißt jetzt „Beginnen" (vorher englisch „Begin"). **Einrichtung nach einem Update:** Liegt das Modell der Spracherkennung schon auf dem Rechner, fragt die Einrichtung nicht mehr bei huggingface.co nach (bis 2.5.0 bei jedem Update, ohne Zeitgrenze; alle Schritte danach warteten darauf). Muss das Modell geladen werden, gilt eine Grenze von 15 Minuten, danach geht die Einrichtung weiter. Ein hängender Sprachserver wird nach 10 statt 90 Sekunden beendet. Wird das Einrichtungsfenster geschlossen, statt OSone zu starten, werden die Dienste gestoppt. Das Erkennungsmodell und die Stimme selbst sind unverändert. |
| 2.5.0 | **Aufgeräumte Ränder.** Unten steht alles in einer Zeile: Version, Tag, Uhrzeit und Wetter links, daneben die Leiste, rechts „Gedächtnis", „Einstellungen" und das Mikrofon (vorher vier Stufen übereinander). Oben stehen Ones Zustand und „Internet" auf einer Höhe; die doppelte Zustandsangabe und die zweite Uhr im Gespräch sind entfallen. Der Tag steht kurz da („Di. 15.12."). „Start" ist nicht mehr in der Leiste (15 statt 16 Reiter); die Seite bleibt und One öffnet sie per Stimme. Version, Tag und Wetter stehen jetzt auch auf den Seiten „Deine Photos" und „Schwarm". |
| 2.0.1 | **Nur noch Jürgen, und aufgeräumt.** Entfernt: die Stimme Ramona (Modell, Wahl der Stimme, Sprechtempo, Ersatzstimme), die Seite „Stimme" des Ursprungsprojekts, die Anbindung an Composio (Client, Anmelde-Link, Webhook, zwei Dokumente) und die Fernsicht auf einen Cloud-Rechner (Orgo, noVNC). Jürgen spricht auch das Einrichtungsgespräch; sein Modell wird beim Start seines Dienstes geladen. Antwortet sein Dienst nicht, wird er neu gestartet, sonst antwortet One als Text. „Mein Ubuntu" bleibt. Beim Update werden Ramonas Modell und die alten Einstellungen gelöscht. |
| 0.2.0 | Erste Fassung als .deb: geführte Einrichtung, lokale KI, Stimme Ramona, Mikro-Schalter, Datum, Wetter, Gedächtnis, Einstellungen, lokale KI oder Claude, Deinstaller, Versionsnummer |
| 0.2.1 | Korrektur für Claude online (Notfallsatz „Ich hatte dich kurz verloren") |
| 0.3.0 | Reiter Apps: IONOS-Mail (nur lesen), Kalender, Musik, n-tv, Spotify; Browser in OSone |
| 0.3.1 | Post zeigt das IONOS-Postfach, Dateimanager, Bildbibliothek, Gedächtnis-Graph, Gespräch als Text, Reiter Browser, Kalender-App öffnen |
| 0.4.1 | Start als maximiertes Fenster statt Vollbild |
| 0.6.1 | Milchglas für alle Karten, Symbole in Apps, Dein Tag mit Tag links und Woche rechts samt Frage zum Kalender, Stationswerte und 24-Stunden-Kurve in Dein Wetter, Deine Photos im OSone-Design, alle Vorschläge auf Start in einer Zeile |
| 0.7.0 | Apps: alle Programme des Rechners nach Gruppen mit OSone-Symbol als Startknopf, neue Programme werden bei jedem Start erkannt und markiert; Einstellungen: Ursprung und Dank an Nick Vasilescu |
| 0.9.0 | High-Res-Stimmen mit 48 kHz (Silero) zur Wahl in den Einstellungen, mit Hörprobe; Ramona bleibt Standard und Rückfall |
| 0.9.1 | Internet ohne Nachfrage; One sucht selbst im Web und liest Seiten (Claude online und lokales Modell); „Such im Internet nach …" liefert eine gesprochene Antwort; One trägt Bleibendes selbst ins Gedächtnis ein |
| 2.0.0 | **Nur noch das lokale Modell.** Entfernt: Claude online (Auswahl, Schlüsselfeld, „Verbindung testen", der Code dazu), Muse von Meta (Reiter „Dein Muse", Einstellungen, eigener Speicher, Sprachbefehle) und die Cloud-Modelle des Ursprungsprojekts (Hermes mit Claude Opus und Google, Jev von TypeSafe, die Stimmen von Fish Audio) samt ihren Programmbibliotheken und Skripten. Wo OSone bisher erst ein Cloud-Modell fragte und dann auf eine feste Regel zurückfiel, gilt jetzt gleich die Regel. Ones Vorgaben sind für das lokale Modell neu gefasst: keine Werkzeuge mehr, die es nicht hat, keine Regeln für fremde Stimmen. Erfindet das Modell ein Werkzeug, wird nichts ausgeführt. Am Ende eines Gesprächs gibt es keinen vergeblichen Versuch mehr, die Mitschrift an einen Helfer zu geben. Beim Update werden ein gespeicherter Claude-Schlüssel, die Einstellung und der Speicher von Muse und alte Schlüssel in der `.env` gelöscht. Einstellungen → KI zeigt das Modell und seinen Zustand. **Für das lokale Modell optimiert:** Ones feste Vorgaben sind um 23 % kürzer (rund 8.700 statt 11.300 Zeichen), das lässt mehr Platz für das Gespräch und kürzt das Lesen vor der ersten Antwort. Beim Betreten des Gesprächs wird das Modell geladen und liest die Vorgaben einmal vor, während du noch sprichst (abschaltbar mit `OSONE_WARM_UP=0`). Gedächtnis, Name und Gelerntes werden vor jeder Antwort gleichzeitig statt nacheinander geholt. **Zwei Fehler behoben, die der Test mit `qwen3.5:4b` und der Prüflauf zeigten:** Was das Modell vor einem Nachschlagen schreibt („Ich schaue kurz in den Kalender …"), wird nicht mehr mit vorgelesen; One gibt eine einzige, runde Antwort, nachdem sie nachgesehen hat. Und „Nachgeschlagen bei …" sagt nur noch das Programm, nachdem wirklich gesucht wurde; schreibt das Modell den Satz von sich aus, wird er entfernt. |
| 1.5.1 | Muse von Meta neu gebaut: Der Reiter „Dein Muse" zeigt die Seite muse.ai in einem Fenster von OSone, mit normaler Anmeldung bei Meta und eigenem Speicher; Mikrofon für die Seite nur nach eigenem Haken. Weggefallen: das Paket `osone-muse`, SDK-Token, Kopplung, Dienst und „Frag Muse" mit Vorlesen |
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

Stand 14. Dezember 2026.

**Geplant**

- Zurzeit nichts. Hintergrund-Helfer über Cloud-Modelle sind seit 2.0.0 gestrichen.

**Angefragt und zurückgestellt** (nichts davon ist gebaut, das Programm ist dafür nicht verändert)

| Vorhaben | Was es wäre | Geschätzter Aufwand |
|---|---|---|
| OSone unter COSMIC | Dasselbe Paket läuft unter GNOME und unter COSMIC. Anzupassen wären: Programme starten, Dateimanager, Kalender-App, Programmliste, Ones Wissen über den Desktop. | etwa 1 Tag |
| OSone als eigene Sitzung | Am Anmeldebildschirm wählbar, startet im Vollbild ohne Desktop darunter. | 3 bis 5 Tage |
| OSone als ganze Desktop-Umgebung | Eigenes Rust-Projekt auf COSMIC-Basis. | mehrere Wochen |

Kosten entstehen dabei nur über die Arbeit im Chat (dein Kontingent dort) und über die Bauläufe bei GitHub: Im
kostenlosen Tarif sind bei privaten Repositories 2.000 Minuten im Monat enthalten, danach kostet
eine Linux-Minute 0,006 US-Dollar (Stand der GitHub-Angaben vom Dezember 2026). Ein voller Bau
von OSone dauert 40 bis 60 Minuten.

**Weitere Stimmen, gemessen und nicht eingebaut** (eingebaut ist Jürgen aus Pocket TTS, seit 2.0.1 als einzige Stimme:
99,5 % verstanden, 2-fache Echtzeit auf dem Testrechner, 24 kHz)

| Stimme | Verstanden im Sprachtest | Tempo auf dem Testrechner | Anmerkung |
|---|---|---|---|
| Kitten TTS 2 Mini, Stimme Lena | 99 % | 2,5-fache Echtzeit | 24 kHz, freie Lizenz (Apache 2.0), sehr große Installation |
| Supertonic 3, Stimme F3 | 98 % | 6-fache Echtzeit | 44,1 kHz, Lizenz mit Nutzungsauflagen |
| Phonon 40m German | nicht gemessen | laut Hersteller schnell | 24 kHz, nur nicht-kommerziell, Zugang nur mit Anmeldung |
| MOSS-TTS-Nano | nicht gemessen | 0,2-fache Echtzeit | für Gespräche zu langsam |

24 Bit sind in der Tonstrecke von OSone nicht möglich.

## 14. Was geprüft ist und was nicht

**Stand der Prüfung von 7.0.0:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden ist. Neu darin: alle vier
Papierlandschaften in voller Größe, die Auswahl unter Display, ein eigenes Bild laden, behalten und entfernen, und eine Datei, die kein Bild ist.
**Nicht geprüft** ohne deinen Rechner: wie flüssig es dort läuft.

**Stand der Prüfung von 6.2.1:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden ist. Neu darin: Schlüssel zeigen,
einsetzen und verbergen im Fenster. Einzeltests spielen den Weg von einem alten auf einen neuen Rechner durch, dazu einen verlorenen
Schlüsselbund, falsche Schlüssel, ein volles und ein abgezogenes Laufwerk. **Nicht geprüft** ohne deinen Rechner: dein Schlüsselbund, ein echter
Stick und das Kopieren im installierten Programm.

**Stand der Prüfung von 6.2.0:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden ist. Bei allen 32 Bildern wurde
gemessen, dass das Original 2688 × 1512 und das eingebaute Bild 2560 × 1440 Pixel hat. Alt und neu wurden in voller Größe verglichen, und die
Oberfläche wurde bei 2560 × 1440 gerendert und angesehen. **Nicht geprüft** ohne deinen Rechner: wie flüssig es dort läuft.

**Stand der Prüfung von 6.1.0:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden ist. Angepasst darin: die neue
Verteilung der Namen an den vier Schaltern. Dazu wurden die Bilder zu mehreren Tageszeiten, bei Regen und Schnee, neben einer offenen Seite und in
kleineren Fenstern gerendert und angesehen. **Nicht geprüft** ohne deinen Rechner: wie flüssig es dort läuft.

**Stand der Prüfung von 6.0.0:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden ist. Neu darin: Unter dem
Himmel liegt ein Bild der Landschaft, und es ist wirklich geladen. Dazu wurde die Landschaft zu mehreren Tages- und Jahreszeiten, bei Regen, neben
einer offenen Seite und in kleineren Fenstern gerendert und angesehen. **Nicht geprüft** ohne deinen Rechner: wie flüssig sie dort läuft.

**Stand der Prüfung von 5.0.0:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden ist. Neu darin: eine
Erinnerung wird fällig und erscheint im Fenster; Notiz und Tagebuch liegen verschlüsselt auf der Platte und sind nach der Deinstallation wieder
lesbar. Dazu Einzeltests für Umzug, gesperrten Schlüsselbund und die Sätze zu Erinnerungen. Sonnenzeiten und Mondphasen sind an bekannten Tagen
nachgerechnet, der Himmel in mehreren Wettern gerendert und angesehen. Das Aufräumen der Stildatei wurde an allen Seiten und vier Fenstergrößen
verglichen: kein Unterschied. **Nicht geprüft** ohne deinen Rechner: der Umzug in deinen Schlüsselbund (der Testrechner hat keinen, dort liegt der
Schlüssel in einer Datei), wie gut die Erkennung gesprochene Uhrzeiten versteht, und die Rechenlast von Wolken und Regen auf deiner Grafik.

**Stand der Prüfung von 3.0.0:** Ein Release auf GitHub entsteht nur, wenn der vollständige Prüflauf bestanden
ist: Einzeltests der Dienste, Typprüfung, Paketbau, echte Einrichtung auf einem Testrechner, die Prüfungen im
Fenster (an das neue Menü und die neuen Seiten angepasst), der Sprachtest mit Jürgen und die Deinstallation.
Dazu wurden alle Seiten aus dem gebauten Paket gerendert und angesehen (2490, 1920, 1440 und 960 Pixel breit).
Nicht geprüft: echte Termine auf dem Bogen, echte Post, Whatsie und Spotify, das Gespräch über dein Mikrofon und
die Rechenlast der Bewegung auf deinem Rechner.

**Stand der Prüfung von 2.8.2:** Nur im Schnellverfahren geprüft (Einzeltests der Dienste, Typprüfung, Paketbau); geändert wurde nur
der Name eines Reiters. Der vollständige Prüflauf ist für 2.8.2 nicht gelaufen.

**Stand der Prüfung von 2.8.1:** Als Release `v2.8.1` auf GitHub veröffentlicht. Ein Release entsteht
nur, wenn der vollständige Prüflauf bestanden ist: Einzeltests der Dienste, Typprüfung, Paketbau,
echte Einrichtung des Pakets auf einem Testrechner, die Prüfungen im Fenster (darunter die neuen zu
„Dein Tag" als Tafel, „Dein Tagebuch", „Deine Notizen" und der unteren Zeile mit der Leiste in der
Fenstermitte), der Sprachtest mit Jürgen und die Deinstallation. 2.8.0 war nur auf dem kurzen Weg
geprüft, und dabei blieb unbemerkt, dass die Stimme auf dem Testrechner nicht eingerichtet wurde
(siehe 2.8.1 in Abschnitt 12); die Versionen 2.0.1 bis 2.8.0 sind nie vollständig geprüft worden. **Nicht prüfbar
ohne deinen Rechner** bleiben: das Gespräch über dein Mikrofon, was die Spracherkennung aus
gesprochenen Adressen und Notizen macht, was das Sprachmodell `qwen3.5:4b` aus einem erzählten Tag
schreibt (im Prüflauf läuft das kleinere `qwen3.5:0.8b`), die echte Websuche zu einem Seitennamen,
dein Postfach, dein Kalender, dein Bilderordner, Whatsie und Spotify.

**Stand der Prüfung von 2.7.0:** Auf Wunsch nur der kurze Weg: Einzeltests der Dienste (darunter die
neuen zum Tagebuch: Ablage als Textdatei, Rückblick, Entwurf und Ja, der Ablauf per Stimme mit
einem Platzhalter statt des Sprachmodells), Typprüfung, Paketbau und der kurze Lauf (echte
Einrichtung des Pakets auf einem Testrechner und Test des installierten Programms). Die Seite
„Dein Tagebuch", der Zettel auf „Dein Tag" und die Leiste sind mit der gebauten Oberfläche aus dem
Paket im Vorschaumodus mit Beispieldaten gerendert und angesehen worden. **Nicht geprüft** sind: was
das echte Sprachmodell `qwen3.5:4b` aus einem erzählten Tag schreibt (der Vergleich mit dem echten
Modell ist nicht gelaufen), das Erzählen über das Mikrofon mit seinen Pausen, das Foto aus deinem
Bilderordner und das Öffnen des Schwarms aus den Einstellungen am echten Programm. **Nicht
gelaufen** ist der vollständige Prüflauf; die Prüfungen dazu sind in `live_ui_test.mjs`
eingetragen, aber noch nie gelaufen. Kein Release auf GitHub; das Paket liegt auf dem Zweig
`downloads-quick`.

**Stand der Prüfung von 2.6.0:** Auf Wunsch nur der kurze Weg: Einzeltests der Dienste (darunter die
neuen zum Tagesüberblick: die gesprochenen Sätze aus Beispieldaten, der Sprachbefehl, das Ja und
Nein auf die Frage nach den Schlagzeilen), Typprüfung, Paketbau und der kurze Lauf (echte
Einrichtung des Pakets auf einem Testrechner und Test des installierten Programms). Die Tafel ist
außerdem mit der gebauten Oberfläche aus dem Paket im Vorschaumodus mit Beispieldaten gerendert und
angesehen worden. **Nicht geprüft** sind: der Überblick mit echtem Kalender, echtem Postfach und
echten Pressequellen, das Vorlesen durch Jürgen über die Lautsprecher und das Gespräch über das
Mikrofon („Was liegt an?", danach „Ja"). **Nicht gelaufen** ist der vollständige Prüflauf; die
Prüfung der Tafel ist dort eingetragen (`live_ui_test.mjs`), aber noch nie gelaufen. Kein Release
auf GitHub; das Paket liegt auf dem Zweig `downloads-quick`.

**Stand der Prüfung von 2.5.1:** Auf Wunsch nur der kurze Weg: Einzeltests der Dienste, Typprüfung,
Paketbau und der kurze Lauf (echte Einrichtung des Pakets auf einem Testrechner und Test des
installierten Programms). **Nicht geprüft** sind die Fälle selbst, die 2.5.1 behebt: Dass One zu spät
kommt und das Fenster sie erneut ruft, ein Update auf einem Rechner, auf dem das Erkennungsmodell
schon liegt (der Testrechner ist jedes Mal leer), und das Schließen des Einrichtungsfensters sind
auf dem Testrechner nicht nachgestellt worden. Kein
Release auf GitHub; das Paket liegt auf dem Zweig `downloads-quick`.

**Stand der Prüfung von 2.5.0:** Auf Wunsch nur der kurze Weg, wie bei 2.0.1: Einzeltests der
Dienste, Typprüfung, Paketbau und der kurze Lauf (echte Einrichtung des Pakets auf einem Testrechner
und Test des installierten Programms). Die neue Zeile unten und oben ist außerdem mit den echten
Stilen und danach mit der gebauten Oberfläche aus dem Paket in mehreren Fensterbreiten (2490, 2225,
1700, 1440 und 1280 Pixel) gerendert und ausgemessen worden: Die Teile stehen auf einer Höhe und
überlappen nicht. **Nicht gelaufen** ist der
vollständige Prüflauf mit den Prüfungen im Fenster; die Prüfung der neuen Zeile ist dort
eingetragen (`live_ui_test.mjs`), aber noch nie gelaufen. Deshalb gibt es auch für 2.5.0 kein
Release auf GitHub; das Paket liegt auf dem Zweig `downloads-quick`.

**Stand der Prüfung von 2.0.1:** Auf Wunsch nur der kurze Weg. Gelaufen sind die 344 Einzeltests,
die Typprüfung, der Paketbau und der kurze Lauf (echte Einrichtung des Pakets auf einem Testrechner
und Test des installierten Programms). **Nicht gelaufen** ist für 2.0.1 der vollständige Prüflauf:
der Sprachtest mit Jürgen, die 42 Prüfungen im Fenster und die Deinstallation. Deshalb gibt es für
2.0.1 kein Release auf GitHub; das Paket liegt auf dem Zweig `downloads-quick`.

**Im vollständigen Prüflauf geprüft** (Ubuntu 26.04 auf einem Testrechner; zuletzt vollständig bestanden mit Version 2.0.0)

- 344 Einzeltests der Dienste (98 Orchestrator, 246 Sprachdienst; in 2.0.1 gleich viele, die Tests zu Ramona, Sprechtempo, Composio-Webhook sind durch Tests ersetzt, dass es sie nicht mehr gibt; weniger als in 1.5.1, weil die Tests zu Claude, Muse, Hermes und Jev mit deren Code entfallen sind; neu: Ein Werkzeug, das dem Modell nie angeboten wurde, wird nie ausgeführt; alte Einstellungen anderer Modelle werden gelöscht; das Vorwärmen des Modells beginnt genau wie eine echte Anfrage), darunter die Prüfungen zu fremdem Text, zum Webabruf, zur Sicherung des Gedächtnisses (Abschnitt 7), zu den 15 in 1.0.2 behobenen Fehlern und zu den Presse-Nachrichten (Feeds, zehn Quellen, Vergleich, Löschen nach 24 Stunden, Sprachbefehle) zur Stimmenwahl (Jürgen wählbar, Rückfall auf Ramona) und zu den drei Regeln aus 1.3.0 (ganze Sätze, ganze Antwort, Wissensfragen mit Quelle).
- Echte Installation des Pakets, Start aller Dienste. Seit 2.0.0 zusätzlich: In den Einstellungen (`.env`) steht kein Schlüssel und kein Schalter eines anderen Modells, in den Umgebungen der Dienste ist keine Programmbibliothek eines anderen Modells installiert, und der installierte Code der Dienste nennt keines.
- 42 Prüfungen im echten Fenster gegen die echten Dienste (neu in 2.0.0: Es gibt nur eine KI. Kein Reiter und kein Dienst für Muse, keine Auswahl einer anderen KI, kein Schlüsselfeld, und Einstellungen → KI nennt weder Claude noch Meta; seit 1.4.0: Meine Lieferungen, Deine Spiele): alle Reiter (auch Deine Messages und Meine Musik), Apps, Programmliste,
  Photos, Gedächtnis (anlegen, per Stimme ändern und löschen, im Fenster bearbeiten, sichern und
  wiederherstellen im Fenster und per Stimme mit gesprochenem Ja), Dein Tag,
  Dein Wetter, Office-Status, Einstellungen, Jürgen als einzige Stimme, Mikrofon-Anzeige,
  Schreiben in Dein Chat, Nachrichten ohne Rückfrage, Meine Presse-Nachrichten (Top 10, alle Nachrichten einer Quelle, Öffnen im Browser per Klick und per Satz), die neun Reiter der Einstellungen, Websuche und Seite lesen, Wetter per Satz,
  Reiter öffnen und lesen, Laufzeile, Lernen.
- Das installierte Programm selbst (seit 1.4.0), zweimal gestartet. Seit 2.0.0: Das installierte Programm kennt nur eine KI; es gibt keine Brücke und keinen Dienst mehr für Muse oder ein anderes Modell, und der Status nennt das Modell auf dem Rechner. Dazu wie bisher: Amazons und DHLs Seiten laden in
  OSones eigenem Fenster und im eigenen Speicher der Lieferungen; die Seiten erfahren nicht, dass
  sie in OSone laufen; was ein Anbieter speichert, übersteht einen Neustart von OSone; „Abmelden"
  löscht es; die Kachel in Deine Spiele öffnet die Spielseite. Niemand meldet sich dabei an.
- Sprachtest: Jürgen liest zehn Sätze, die Spracherkennung schreibt sie zurück. Verlangt sind:
  mindestens 85 % richtig verstanden (gezählt nach Buchstaben), kein Satz unter 55 %, laut genug,
  nicht übersteuert, und keine andere Stimme im Angebot. Sonst entsteht kein Paket.
- Jürgen: Sein Dienst ist nach der Einrichtung da, sein Modell liegt im eigenen Ordner und wird
  beim Start geladen; die Hörprobe kommt mit 24 kHz; One spricht über ihre eigene Sprachstrecke
  als Jürgen und die Erkennung versteht den Satz; ein abgebrochener Satz hält den nächsten nicht
  auf; wird sein Dienst angehalten, startet der Sprach-Arbeiter ihn neu. Seit 2.0.1 zusätzlich:
  Ramona lässt sich weder wählen noch anhören, ihr Modell und ihre Einstellungen sind nach der
  Einrichtung nicht mehr da, und der installierte Code nennt weder sie noch Composio noch die
  Fernsicht.
  übersteuert).
- Office: Öffnen, Tippen und Speichern eines Dokuments in Euro-Office (eigener Prüflauf).

**Neu in 4.0.0 geprüft:** MAIL-1 gegen kleine Mailserver mit echter Verschlüsselung (Anmelden, Lesen, Suchen, Senden, Verschieben, abgebrochene
Verbindung, falsches Zertifikat, Mails mit fremdem Code), die Mediathek und Steuerung des MMP-1 in beiden Fassungen gegen nachgestellte Antworten.

**Neu in 4.1.0 geprüft:** der Tresor (Umzug alter Zugänge, gesperrter Schlüsselbund, volle Platte, beschädigte Datei), der Kalender-Server gegen
einen nachgestellten Server, die Prüfung der Verschlüsselung gegen Server mit und ohne quantensicheren Schlüsseltausch, die Suche.

**Nicht prüfbar ohne deinen Rechner**

- Der Umzug deines Zugangs in deinen Schlüsselbund und dein eigener Kalender-Server.
- Deine echten Postfächer in MAIL-1, der Schlüsselbund von Ubuntu, dein MMP-1 mit deiner Mediathek.
- Ein echtes Gespräch über das Mikrofon, das Zuhören bis zum Satzende und der Klang der Stimmen.
- IONOS-Postfach, dein Kalender, Spotify, dein Bildordner.
- Der Start von Whatsie und Spotify über die Reiter „Deine Messages“ und „Meine Musik“. Auf dem
  Testrechner sind beide Programme nicht installiert; geprüft ist dort die Meldung dazu und, in
  den Einzeltests, der Startbefehl gegen ein nachgestelltes Programm.
- Euro-Office auf deinem Rechner und das Öffnen im eigenen Fenster der installierten App.
- Das lokale Modell `qwen3.5:4b`. Der Testrechner nutzt ein viel kleineres Modell; es gibt
  geholte Daten teils falsch wieder und sucht nicht zuverlässig von selbst. **Wichtig für 2.0.0:**
  Ones Vorgaben sind neu gefasst (kürzer, nur noch für dieses Modell). Wie `qwen3.5:4b` damit
  antwortet, ist bei GitHub mit dem echten Modell verglichen (acht Fragen, alte und neue Vorgaben
  nebeneinander, `scripts/probe_persona.py`): gleich gute Antworten, 2.931 statt 3.524 Token für die
  Vorgaben. Das ist eine Stichprobe auf einem anderen Rechner. Klingen die Antworten bei dir anders
  als in 1.5.1, bitte melden.

**Sicherheit**

- OSone enthält seit 2.0.0 keinen Schlüssel und kein Feld für einen KI-Dienst. Ein Claude-Schlüssel,
  der in `~/.osone/brain.json` lag, wird beim Update gelöscht. Der Schlüssel, der einmal im Chat
  stand, sollte in der Anthropic-Konsole trotzdem widerrufen werden.
- Ein SDK-Token für Muse, das am 12. Dezember 2026 im Chat stand, sollte auf `gadgets.muse.ai`
  widerrufen werden.
- One liest aus dem Internet nur von öffentlichen Adressen; dein Rechner und dein Heimnetz
  werden auf diesem Weg nie abgerufen. Das Postfach wird nur gelesen.
