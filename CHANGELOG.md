# Änderungen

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
