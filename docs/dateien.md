# Dateien (Datei-Explorer)

Seit 3.16.0. Seite **Dateien** in der Gruppe **System**: Dateien am Server ansehen, herunterladen und – mit Recht –
hochladen, Ordner anlegen, umbenennen und löschen.

## Wer sieht was?

| Wer | Bereich | Zugriff als |
|---|---|---|
| Benutzer ohne Superadmin-Rolle | **nur das eigene Home-Verzeichnis** (aus `/etc/passwd`) | der eigene Linux-Benutzer |
| Superadmins | der ganze Server (`/`), Start im eigenen Home | root |

Konten ohne echtes Home (`/`, `/nonexistent`, Systemordner) und `root` ohne Superadmin-Rolle bekommen keinen Zugriff.

## Rechte

| Recht | Erlaubt |
|---|---|
| `dateien` – Dateien ansehen | Liste, Details, Vorschau, Herunterladen (Datei oder Ordner als Zip) |
| `dateien.schreiben` – Dateien ändern | Hochladen, neuer Ordner, Umbenennen, Löschen |

Beide stehen standardmäßig in der Gruppe **Alle Angemeldeten** (bestehende Installationen bekommen sie beim Update
einmalig dazu, danach frei änderbar).

### Nur für bestimmte Benutzer (3.17.0)

Rechte hängen im Command Center immer an **Gruppen** – ein eigenes Rechte-Modell pro Benutzer gibt es bewusst nicht.
Für „nur Anna darf Dateien“:

1. **Benutzer → Gruppen → „Alle Angemeldeten“ bearbeiten** und „Dateien ansehen“ und „Dateien ändern“ abwählen.
2. Den gewünschten Benutzern unter **Benutzer → Gruppen & Passwort** eine der Vorlagen geben:
   - **Dateien** – ansehen und ändern (`dateien`, `dateien.schreiben`)
   - **Dateien (nur ansehen)** – nur `dateien`

Das gilt sofort (auch für offene Sitzungen). Die Ansicht **„Übersicht“ („Wer darf was?“)** zeigt je Benutzer, ob er
die Rechte hat. Bestehende Installationen bekommen die beiden Vorlagen-Gruppen beim Update einmalig dazu; wer sie
löscht, bekommt sie nicht wieder. Benutzerpflege (Recht „Benutzer verwalten“) darf die Gruppen nur vergeben, wenn sie
die Dateien-Rechte selbst hat.

## Ganz abschalten (Schalter)

**Einstellungen → „Dateien (Datei-Explorer)“** (nur Superadmins). Aus heißt:

- Die Seite **Dateien** verschwindet für alle aus Navigation, Suche (`⌘K`) und Übersicht.
- **Jede** `/api/dateien/*`-Route antwortet `404` mit `{"error": "Der Datei-Explorer ist auf diesem Server abgeschaltet."}`
  – auch für Superadmins, auch für Download-Links, die schon im Browser liegen. Geprüft wird nach Anmeldung und Recht,
  aber **bevor** irgendetwas auf dem Dateisystem passiert.
- Die Gruppenrechte bleiben gespeichert; „Wer darf was?“ weist darauf hin, dass sie gerade nicht wirken.

Gespeichert wird in `/var/lib/linux-dashboard/funktionen.json` als `"dateien": false` (atomar geschrieben, übrige
Einträge und die Dateirechte bleiben). Wer die Datei lieber von Hand pflegt, kann den Eintrag weiter selbst setzen;
„an“ entfernt ihn wieder. Jede Änderung steht als `EINSTELLUNG`-Zeile im Auth-Protokoll.

## Funktionen

- Brotkrumen, Liste mit Name/Größe/Datum/Rechten/Besitzer, Sortieren (Ordner immer zuerst), versteckte Dateien
  ein/aus, Suche im aktuellen Ordner, Details mit Besitzer, Gruppe, Rechten, Verknüpfungsziel.
- **Vorschau:** Text und Code (erste 512 KB, Binärdateien werden erkannt), Bilder (PNG, JPEG, GIF, WebP, AVIF, BMP, ICO –
  bis 15 MB). HTML und SVG werden nie angezeigt, nur heruntergeladen.
- **Herunterladen:** Dateien direkt, Ordner als Zip (ohne Verknüpfungen, Geräte und – bei Superadmins – Geheimnisse;
  höchstens `DASH_DATEIEN_ZIP_MB`, Standard 1024 MB, und 20 000 Dateien).
- **Hochladen:** Knopf oder Ziehen auf die Liste, mehrere Dateien, mit Fortschritt; höchstens `DASH_DATEIEN_UPLOAD_MB`
  (Standard 100 MB – hinter Cloudflare ist das auch deren Grenze). Vorhandene Dateien werden **nie überschrieben**.
- **Löschen** fragt immer nach (Standard-Knopf: Abbrechen). Ordner werden mit Inhalt gelöscht; Verknüpfungen werden
  selbst gelöscht, nie ihr Ziel.
- Tastatur: ↑ ↓ wählen, Enter öffnen, Rücktaste/← Ordner hoch, → Ordner öffnen, F2 umbenennen, Entf löschen, `/` suchen.
  Am Handy öffnen sich Details als Blatt.

## Superadmins: Schreiben nur mit Absicht

Superadmins arbeiten als root. Schreibende Knöpfe erscheinen erst nach **„Schreiben erlauben“** (Warnung, gilt nur für
den Browser-Tab, roter Hinweis solange aktiv). Auch dann gilt:

- **Nur lesbar:** `/etc`, `/boot`, `/efi`, `/usr`, `/bin`, `/sbin`, `/lib*`, `/proc`, `/sys`, `/dev`, `/run`, `/snap`,
  `/var/lib`, `/var/log`, `/var/spool`, `/var/cache`, `/var/backups`, `/root/.ssh`.
- Nichts direkt in `/` anlegen; Einträge der ersten Ebene (`/home`, `/tmp` …) und Home-Ordner selbst nicht löschen
  oder umbenennen.
- **Geheimnisse** werden weder gezeigt, geladen, gezippt noch geändert: `/etc/shadow`, `/etc/gshadow`,
  `/etc/ssl/private`, `/etc/linux-dashboard`, `/var/lib/linux-dashboard`, `/root/.ssh`, Inhalte von `/proc`, `/sys`,
  `/dev` sowie Namen wie `.env`, `*.env`, `id_rsa`/`id_ed25519` …, `*.key`, `ssh_host_*_key`, `privkey*.pem`, `*.p12`,
  `*.pfx`, `*.kdbx`, `.netrc`, `.pgpass`, `.git-credentials`, `credentials.json`, `.htpasswd` (`*.pub`, `.env.example`
  bleiben sichtbar).
- Neu angelegte Dateien und Ordner bekommen den Besitzer des Ordners (nicht root).

## Sicherheitsmodell

1. **Der Kernel entscheidet.** Jeder Zugriff läuft über `dashboard/dateien_helfer.py`, das im Mount-Namensraum des
   Hosts startet – bei Nicht-Superadmins über `setpriv --reuid/--regid --init-groups --no-new-privs --inh-caps=-all`
   **als deren Linux-Benutzer** (wie die Terminal-Tabs). Was die Dateirechte nicht erlauben, geht nicht – egal was im
   Pfad steht.
2. **Grenze dreifach:** Pfad absolut, ohne `..`, NUL oder Steuerzeichen, normalisiert und Präfix = Home (Server);
   danach `realpath` im Helfer muss im Home liegen – Verknüpfungen aus dem Home hinaus (auch auf Dateien, die der
   Benutzer lesen dürfte) werden abgelehnt. Dateien werden mit `O_NOFOLLOW | O_NONBLOCK` geöffnet und müssen reguläre
   Dateien sein (FIFOs/Geräte blockieren nicht).
3. **Server prüft Schalter und Rechte** bei jeder Anfrage, bevor er das Dateisystem anfasst: Schalter aus → 404,
   sonst `rechte.recht_fuer` (GET → `dateien`, POST inkl. Hochladen → `dateien.schreiben`) → 403. Beweis:
   `tests/test_dateien_rechte.py` (jede Route, mit und ohne Recht, Schalter an/aus).
4. **CSRF:** Sitzungs-Cookie `SameSite=Strict`; Schreib-Anfragen nur als JSON (Formular-POSTs → 415), Hochladen nur mit
   Kopfzeile `X-CC-Datei: 1` (fremde Seiten bräuchten eine CORS-Vorabfrage, die nicht erlaubt ist); fremder
   `Origin` → 403. Drossel: 120 Schreib-Aktionen bzw. Downloads je Minute und IP.
5. **Keine Inhalte in der Seite außer Text:** Vorschau kommt als JSON und wird mit `textContent` gesetzt; Bilder nur
   mit am Inhalt erkanntem Bildtyp. Downloads immer `Content-Disposition: attachment`, `application/octet-stream`,
   `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, `Cache-Control: no-store`.
6. **Protokoll:** Downloads und Änderungen als `DATEIEN`-Zeile im Auth-Protokoll (Aktion + Pfad, nie Inhalte).
7. **Hochladen** wird gestreamt (nicht im Speicher), erst in eine Temp-Datei im Zielordner, dann per `link()` atomar
   ohne Überschreiben an den Namen.

Voraussetzung: `python3` auf dem Host (bei allen unterstützten Systemen vorhanden; fehlt es, meldet die Seite das).

## Schnittstelle

| Methode | Pfad | Daten |
|---|---|---|
| GET | `/api/dateien/start` | Start, Grenze, Grenzwerte |
| GET | `/api/dateien/liste?pfad=` | Einträge (max. 5000), `schreibbar`, `geschuetzt`, `eltern` |
| GET | `/api/dateien/vorschau?pfad=` | `{art: text\|bild\|binaer, text?, groesse, abgeschnitten?}` |
| GET | `/api/dateien/bild?pfad=` | Bild inline (nur erkannte Typen) |
| GET | `/api/dateien/laden?pfad=[&zip=1]` | Anhang (Datei oder Zip) |
| POST | `/api/dateien/ordner` | JSON `{pfad, name}` |
| POST | `/api/dateien/umbenennen` | JSON `{pfad, name}` |
| POST | `/api/dateien/loeschen` | JSON `{pfad}` |
| POST | `/api/dateien/hochladen?pfad=&name=` | Rohdaten, Kopfzeile `X-CC-Datei: 1` |
| POST | `/api/funktionen/dateien` | JSON `{aktiv: true\|false}` – Schalter, nur Superadmins (3.17.0) |

Fehler kommen als `{error, code}` (`ausserhalb`, `verweigert`, `nicht_gefunden`, `existiert`, `geschuetzt`, `geheim`,
`zu_gross`, `ungueltig` …).

## Ordnergrößen (3.16.1)

Nach dem Laden der Liste berechnet der Server den belegten Platz jedes Unterordners und des aktuellen Ordners – wie
`du -s` (Blöcke, harte Links einmal, Verknüpfungen nicht verfolgt) und als der jeweilige Benutzer. Die Spalte zeigt
„…“, bis die Werte da sind. Zeitlimit 25 s: bei riesigen Bäumen steht „mindestens“ bzw. ein „+“. Ordner ohne
Leserecht werden übersprungen und gezählt. Endpunkt: `GET /api/dateien/groessen?pfad=…` (Recht `dateien`, 30/min).

