# Änderungen

## 3.17.1 – 2026-11-30 · Fix: mehrere Geräte nacheinander hinzufügen

- Einstellungen → Geräte & Speicher: Nach „Hinzufügen“ blieb das Formular im Bearbeiten-Modus des gerade angelegten
  Eintrags – ein zweites „Hinzufügen“ hätte ihn geändert statt einen neuen anzulegen, erst Neuladen half. Jetzt ist das
  Formular danach wieder leer (Fokus auf „Name“), das Testergebnis nennt den gespeicherten Eintrag. Bearbeiten bleibt
  wie bisher beim Eintrag.

## 3.17.0 – 2026-11-30 · Dateien-Schalter, Einfügen am iPhone, Speicher & Traffic, Geräte verwalten

- **Datei-Explorer in den Einstellungen an/aus** (nur Superadmins): „Dateien (Datei-Explorer)“. Aus heißt: Seite weg aus
  Navigation, Suche und Übersicht, und der Server lehnt **jede** `/api/dateien/*`-Anfrage mit 404 ab – auch für
  Superadmins, bevor etwas am Dateisystem passiert. Gespeichert als `"dateien": false` in `funktionen.json` (atomar,
  übrige Einträge bleiben); Änderungen stehen im Auth-Protokoll. Die Karte zeigt, wer gerade Zugriff hat.
- **Dateien nur für bestimmte Benutzer:** neue Gruppen-Vorlagen **Dateien** (ansehen + ändern) und **Dateien (nur
  ansehen)**, bestehende Installationen bekommen sie einmalig. Weg: „Alle Angemeldeten“ die Dateien-Rechte nehmen und
  einzelnen Benutzern eine der Gruppen geben – gilt sofort. „Wer darf was?“ weist darauf hin, wenn der Explorer aus ist.
  Siehe [docs/dateien.md](docs/dateien.md).
- **Einfügen im Terminal auf iPhone/iPad:** Safari bot dort nie „Einfügen“ an (die Eingabe läuft über ein unsichtbares
  Feld, die Ausgabe ist kein Eingabefeld). Neu: Knopf **Einfügen** in der Tastenleiste (nur Touch-Geräte) – liest die
  Zwischenablage, sonst öffnet sich ein Blatt zum Einfügen und Senden. Mehrzeiliger Text kommt mit Bracketed Paste als
  ein Block an; Start-/Endmarken im Text werden entfernt. Am PC unverändert. Siehe [docs/terminal.md](docs/terminal.md).
- Hilfe (de/en/es): neue Abschnitte „Dateien-Berechtigung“ und „Einfügen auf dem iPhone“.
- **Speicher & Traffic + Geräte verwalten:**
  - **Widget „Speicher & Traffic“ in der Übersicht:** für jede eingetragene Hetzner Storage Box belegt, frei, gesamt, Prozent
    und Balken (ab 80 % „Wird knapp“, ab 90 % „Fast voll“ – immer auch als Text); für Hetzner Cloud-Server der ausgehende Traffic
    des laufenden Monats gegen das Inklusiv-Volumen mit Datum der Zurücksetzung; für sonstige Geräte die Erreichbarkeit
    (TCP oder HTTP-Status). Storage Boxes: „Traffic: unbegrenzt / von Hetzner nicht gemeldet“ statt erfundener Zahlen.
    Fehler je Eintrag im Klartext („Hetzner-API: Token ungültig (401)“, „nicht erreichbar“ …), Leerzustand mit „Geräte hinzufügen“.
  - **Einstellungen → Geräte & Speicher:** Einträge hinzufügen, bearbeiten, entfernen; „Verbindung testen“ ohne Speichern,
    Speichern testet automatisch und warnt. Tokens nur maskiert (`••••1234`), leer lassen = unverändert.
  - **Neue Rechte:** „Speicher & Traffic ansehen“ (`speicher`, auch in der Vorlage „Beobachter“) und
    „Geräte verwalten“ (`geraete.verwalten`, ⚠ kritisch, Standard nur Superadmins).
  - Hilfe (de/en/es): „Speicher- und Traffic-Anzeige“, „Geräte hinzufügen“. Doku: `docs/speicher-traffic.md`.

  - `dashboard/geraete.py`: `/data/geraete.json` (0600, atomar); Tokens AES-256-GCM mit `/data/geraete.key` (0600, entsteht beim
    ersten Gebrauch), Eintrags-ID als AAD. Tokens nie an den Browser, nie ins Protokoll (Auth-Protokoll `GERAETE` ohne Token).
  - `dashboard/speicher.py`: Abfragen nur serverseitig an `api.hetzner.cloud`/`api.hetzner.com`, ohne Weiterleitungen/Proxy,
    8 s Zeitlimit, max. 2 MB; parallel je Eintrag; Schnellspeicher-Cache 5 min (Geräte 1 min, Fehler 1 min), bei Änderung sofort
    verworfen; Traffic aus einem früheren Monat wird neu geholt bzw. auf 0 gesetzt. Sonstige Geräte: link-local/Metadaten gesperrt.
  - Endpunkte `GET /api/speicher`, `GET /api/geraete`, `POST /api/geraete/speichern|loeschen|testen` – in `recht_fuer()`,
    JSON + Origin-Prüfung, Drossel 30/min.
  - Unit-Tests `tests/test_speicher.py` (25 Tests, Fake-Hetzner auf 127.0.0.1); `DASH_HETZNER_TEST_BASIS` nur für Tests.

  - Hetzner Console → Projekt → Sicherheit → API-Tokens → Token mit **Leserechten** erzeugen und in **Einstellungen → Geräte &
    Speicher** bei jedem Eintrag einfügen (gleicher Token für Cloud-Server und Storage Box).

## 3.16.1 – 2026-11-30 · Ordnergrößen im Datei-Explorer

- **Ordner zeigen ihre echte Größe** (belegter Platz mit allen Unterordnern, gezählt wie `du -s`: harte Links nur
  einmal, Verknüpfungen nicht verfolgt). Die Liste erscheint sofort, die Größen kommen danach (Spalte zeigt „…“);
  Sortieren nach Größe berücksichtigt sie. Details: „Größe gesamt“ für den aktuellen Ordner, „Dateien direkt hier“
  für die Dateien ohne Unterordner (vorher hieß das missverständlich „Dateien zusammen“).
- Zeitlimit 25 s je Ordner – bei sehr großen Bäumen steht „mindestens“ bzw. ein „+“ hinter der Zahl. Ordner ohne
  Leserecht werden übersprungen und gezählt angezeigt. Neuer Endpunkt `GET /api/dateien/groessen` (Recht `dateien`,
  30/min), läuft wie alles im Explorer als der jeweilige Linux-Benutzer.

## 3.16.0 – 2026-11-30 · Datei-Explorer

- **Neue Seite „Dateien“** (System): Ordner durchblättern mit Brotkrumen, Sortieren nach Name/Größe/Datum, versteckte
  Dateien ein/aus, Suche im Ordner, Details (Größe, Besitzer, Rechte, Datum, Verknüpfungsziel). Vorschau für Text/Code
  (erste 512 KB, Binärerkennung) und Bilder; Herunterladen von Dateien und Ordnern als Zip; Hochladen (Knopf oder
  Ziehen, mit Fortschritt, nie überschreibend), neuer Ordner, Umbenennen, Löschen mit Bestätigung. Tastatur, Handy
  (Details als Blatt), hell/dunkel, Deutsch/Englisch/Spanisch.
- **Jeder Benutzer sieht nur sein Home-Verzeichnis** – der Server greift dabei als sein Linux-Benutzer zu
  (`setpriv --no-new-privs`, wie die Terminal-Tabs), Verknüpfungen aus dem Home hinaus werden abgelehnt.
  **Superadmins** sehen den ganzen Server; Schreiben erst nach „Schreiben erlauben“, Systemordner bleiben nur lesbar,
  Geheimnis-Dateien (Schlüssel, `.env`, shadow …) werden nicht gezeigt.
- Neue Rechte **Dateien ansehen** und **Dateien ändern** (26 statt 24); bestehende Installationen bekommen beide
  einmalig für „Alle Angemeldeten“. Abschaltbar mit `"dateien": false` in `funktionen.json`; Grenzen über
  `DASH_DATEIEN_UPLOAD_MB` (100) und `DASH_DATEIEN_ZIP_MB` (1024). Siehe [docs/dateien.md](docs/dateien.md).

## 3.15.4 – 2026-11-20 · Fehler aus dem Komplett-Test

- **Zugriff aus dem Netz ging nicht:** `docker-compose.yml` band das Command Center fest an `127.0.0.1`, auch bei `--lan`/`--erlaubte-netze`. Die Lauschadresse steht jetzt als `DASH_HOST` in `.env`; der Installer setzt sie passend zu `DASHBOARD_ALLOWED_NETS` (nur lokal → `127.0.0.1`, sonst `0.0.0.0`), ohne Eintrag bleibt es sicher bei `127.0.0.1`.
- **Ohne fail2ban:** Die Liste „Gesperrte IPs“ zeigt jetzt die Sperren des IDS direkt aus der Firewall (statt eines Fehlers), „IP sperren“ von Hand funktioniert (3 Wochen), und unter Meldungen stehen nur Anwendungen, die es ohne fail2ban gibt. `waechter status` meldet fail2ban als „nicht installiert“ statt als Fehler.
- **„IP sperren“ von Hand ging nicht** (auch mit fail2ban): Das Schutz-Paket bringt jetzt die Jail `manuell` mit (4 Wochen, Firewall und – falls eingerichtet – Cloudflare-Rand); sie heißt in der Liste „Von Hand“.
- **Terminal-Tabs:** Der Installer richtet `tmux` ein, damit Tabs weiterlaufen, wenn die Seite zu ist; der Hinweis ohne tmux ist übersetzt.
- **Schutz-Paket auf Englisch und Spanisch:** Alle Meldungen des Schutz-Installers folgen der gewählten Sprache (vorher nur Deutsch).
- **Modul IDS abwählen** hält jetzt auch Suricata an (vorher lief es weiter und belegte 1–2 GB RAM).
- Backup-Befehl und Schutz-Paket melden sich in der gewählten Sprache; fehlende englische/spanische Texte ergänzt (Sperrliste, Konsole, Terminal-Tabs).
- **Lizenz:** Die Server-Kennung wird jetzt bei jeder Prüfung aus der machine-id des Servers berechnet (vorher aus `lizenz.json` übernommen – ein geklonter Server zählte dann nicht als eigener).
- **Deinstallieren:** `--alles` entfernt jetzt auch das Schutz-Paket, den Backup-Timer und die Datenbank-Container; ohne Terminal mit `--ja`. Vorher blieben Timer zurück und der Hinweis zum Schutz-Paket zeigte auf einen gerade gelöschten Pfad.
- `install.sh` direkt aus einem Git-Klon installiert python3 bei Bedarf selbst.
- `sudo command-center neustart` übernimmt jetzt auch geänderte Einstellungen; `status` zeigt bei „nur lokal“ die richtige Adresse.
- „Mein Konto“ lud drei nicht vorhandene Bilder (Ebenen-Profilbild ohne Einrichtung); PostgreSQL-Modul installiert ohne seitenlange Download-Ausgabe; Image-Kennzeichnung nennt die richtige Lizenz (Elastic-2.0).

## 3.15.3 – 2026-11-19

- Spanisch und Englisch: letzte fehlende Texte (Rechte mit ⚠, „Stand vor …“, „frei“, Handy-Menü „Mehr“).

## 3.15.2 – 2026-11-19

- Browser-Sitzungen zeigen die Uhrzeit des Servers statt UTC (einstellbar mit `CC_ZEITZONE` in dashboard.env).

## 3.15.1 – 2026-11-19 · neue Lizenz

- Das Repository steht ab jetzt unter der **Elastic License 2.0**: Nutzung auf eigenen Servern, Code lesen und ändern bleibt erlaubt; nicht erlaubt sind das Anbieten als gehosteter Dienst und das Entfernen oder Umgehen der Lizenzprüfung. Frühere Versionen (bis 3.15.0) bleiben MIT.

## 3.15.0 – 2026-11-19 · Module, Lizenz, Spanisch, Hilfe mit Bildern

- **Module frei wählbar:** Beim Installieren eine Liste zum An-/Abhaken – fail2ban, IDS, Firewall, Angriffs-Radar, Cloudflare, ntfy, PostgreSQL, Backup. **IDS geht jetzt auch ohne fail2ban** (sperrt dann selbst). Später: `sudo command-center module +postgres -ids`.
- **Neues Modul Backup:** jede Nacht Einstellungen und Daten (SQLite konsistent, PostgreSQL-Dump) nach `/var/backups/command-center`, 14 Tage; `sudo command-center backup [--liste | --zurueck DATEI]`.
- **Lizenz:** Schlüssel beim Installieren und bei Updates (anfragen: [lizenz.slxt.dev](https://lizenz.slxt.dev)), Karte unter Einstellungen, Hinweis 30 Tage vor Ablauf; danach läuft alles weiter, nur Updates sind gesperrt. Siehe docs/lizenz.md.
- **Spanisch** als dritte Sprache (Oberfläche, Hilfe, Installer).
- **Hilfe mit Bildern** je Bereich und **häufigen Fragen** (aufklappbar, durchsuchbar), Bild antippen = groß.
- Installer: zweisprachige Fehler behoben (Update brach nach „Docker vorhanden“ ab, wenn keine Sprache angegeben war; abgebrochener Erstversuch galt als alte Installation).

## 3.14.0 – 2026-11-19 · Deutsch & Englisch

- **Englische Oberfläche:** alle Seiten, Meldungen, Dialoge, Fehlermeldungen des Servers, Anmeldeseite, Hilfe sowie Datums- und Zahlenformate. Sprachwahl unter Einstellungen → Sprache und auf der Anmeldeseite; das Konto merkt sie sich auf allen Geräten.
- **Installer:** fragt zuerst nach der Sprache (auch bei `curl … | sudo bash`), Option `--sprache de|en`, Ausgaben zweisprachig; `sudo command-center sprache de|en` ändert die Voreinstellung (`CC_SPRACHE`).
- Weitere Sprachen: je eine Wörterbuch-Datei (`intern/i18n/`, siehe docs/konfiguration.md).

## 3.13.0 – 2026-11-19 · erste öffentliche Version

**Neu für alle Installationen**
- Ein-Zeilen-Installation (`get.sh`) für Debian, Ubuntu, Fedora, RHEL/Alma/Rocky, Arch, openSUSE; x86_64 und arm64; fertiges Image auf GHCR; Befehl `command-center` (status, update, logs, deinstallieren).
- Eingebaute **Hilfe** (Seite „Hilfe“, Taste `?`, Suche).
- Optionale Funktionen über `funktionen.json` statt fester Werte (eingebettete Apps, eigene Startseite, n8n).
- Installer ersetzt ein laufendes Command Center aus einem anderen Ordner nicht mehr ungefragt (nur mit `--ersetzen`).
- Terminal auch ohne systemd (tmux direkt) und ohne tmux (einfache Shell mit Hinweis); kein `env --chdir` mehr (BusyBox). Getestet: frische Installation per `get.sh` von GitHub, Anmeldung, alle Schnittstellen, Terminal.

**Was drin ist (Entwicklung bis 3.12)**
- **Terminal:** mehrere Tabs je Benutzer, laufen weiter bis zum Schließen (tmux über systemd, überlebt Neustarts); Einstellungen je Tab (Name, Anheften, Position), Ziehen, seitliche Tabs; Nicht-Superadmins ohne Root (`no_new_privs`).
- **Benutzer & Rechte:** 24 Rechte, Gruppen-Vorlagen, Übersicht „Wer darf was?“, Passwort-Reset nur durch den Inhaber, geschützte Dienstkonten.
- **Sicherheit:** Angriffs-Radar (Web-Scans, Logins, IDS) mit automatischer Sperre (`web-scan`, `web-exploit`); Seite „Sicherheit & Sperren“ mit Live-Graphen.
- **Docker:** Live-Messwerte jede Sekunde mit 5-Minuten-Graphen, Messung vorgewärmt (Seite in < 0,5 s gefüllt).
- **Schnellspeicher:** SQLite, optional PostgreSQL mit Streaming-Kopie (`extras/postgres`), Rückfall automatisch.
- **Oberfläche:** Bewegung überall (FLIP), reduzierbar; keine Verzeichnislisten; saubere Fehlerseiten.
