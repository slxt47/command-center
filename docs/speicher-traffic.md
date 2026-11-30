# Speicher & Traffic (seit 3.17.0)

Die Übersicht zeigt in der Karte **Speicher & Traffic** auf einen Blick:

| Eintrag | Anzeige |
|---|---|
| **Hetzner Storage Box** | belegt, frei, gesamt, Prozent, Balken, davon Snapshots. Traffic: „unbegrenzt / von Hetzner nicht gemeldet“ – Storage Boxes haben bei Hetzner keinen Traffic-Zähler und kein Limit |
| **Hetzner Cloud-Server** | ausgehender Traffic des laufenden Abrechnungsmonats gegen das Inklusiv-Volumen (Prozent, Balken), eingehender Traffic (kostenlos), Datum der nächsten Zurücksetzung |
| **Sonstiges Gerät** | nur Erreichbarkeit: TCP-Verbindung (`host:port`, Standard 443) oder HTTP-Status (`http(s)://…`), Antwortzeit |

**Stufen** (Balkenfarbe *und* Text, nie nur Farbe): unter 80 % „Genug Platz“ / „Im Rahmen“, ab 80 % „Wird knapp“ (gelb),
ab 90 % „Fast voll“ / „Fast aufgebraucht“ (rot). Über dem Inklusiv-Traffic: „Über dem Inklusiv-Traffic“.

## Einträge verwalten

**Einstellungen → Geräte & Speicher** (Recht „Geräte verwalten“, Standard: nur Superadmins):

1. **Name** (1–40 Zeichen), **Typ**, **Hetzner-ID** (nur Ziffern; die Zahl in der Adresse der Box bzw. des Servers in der
   Hetzner Console) oder **Host** (`nas.local`, `nas.local:443`, `192.168.1.5:22`, `[2001:db8::1]:443`, `https://router.local/status`).
2. **API-Token** (nur Hetzner-Typen) einfügen – auch „Bearer …“ wird angenommen.
3. **Verbindung testen** fragt die API, ohne zu speichern, z. B. „OK – Box backup01, 1 TB, 45 % belegt“.
4. **Hinzufügen/Speichern** testet automatisch; schlägt der Test fehl, wird trotzdem gespeichert und gewarnt.
5. **Im Dashboard anzeigen** aus = Eintrag bleibt gespeichert, erscheint aber nicht in der Übersicht.

Beim **Bearbeiten** zeigt das Formular nur `gespeichert: ••••1234` – Token-Feld leer lassen = Token bleibt unverändert.
Neue und geänderte Einträge erscheinen sofort im Widget (ihr Zwischenspeicher wird verworfen).

## Hetzner-API-Token

1. [Hetzner Console](https://console.hetzner.com) → Projekt → **Sicherheit → API-Tokens** → „API-Token erstellen“.
2. Berechtigung **Lesen** reicht (das Command Center fragt nur ab).
3. Der **gleiche Token** gilt für Cloud-Server (`api.hetzner.cloud`) und Storage Boxes (`api.hetzner.com`). Die Storage-Box-API
   braucht einen Token aus der Hetzner Console (nicht aus der alten Robot-Oberfläche); die Box muss im selben Projekt liegen.
4. Token in **Einstellungen → Geräte & Speicher** beim Eintrag einfügen und „Verbindung testen“.

## Berechtigungen

| Recht | Darf | Standard |
|---|---|---|
| `speicher` – Speicher & Traffic ansehen | Widget in der Übersicht | Superadmins; Vorlage „Beobachter“ (neue Installationen) |
| `geraete.verwalten` – Geräte verwalten ⚠ | Einträge anlegen/ändern/entfernen, Verbindung testen | nur Superadmins (in keiner Vorlage) |

Endpunkte: `GET /api/speicher` (`speicher`), `GET /api/geraete`, `POST /api/geraete/speichern|loeschen|testen`
(`geraete.verwalten`). Schreibende Aufrufe nur als JSON von der eigenen Seite (Origin-Prüfung, SameSite-Cookie),
höchstens 30 je Minute und IP. Jede Änderung landet im Auth-Protokoll (`GERAETE … anlegen|aendern|loeschen <id> <typ>`) – ohne Token.

## Speicherung & Sicherheit

- Einträge: `/var/lib/linux-dashboard/geraete.json` (im Container `/data/geraete.json`, 0600, atomar geschrieben).
- Tokens **nur verschlüsselt**: AES-256-GCM, Schlüssel `/data/geraete.key` (32 Byte, 0600, entsteht beim ersten Speichern),
  Eintrags-ID als zusätzliche Authentisierung. Geht die Schlüsseldatei verloren, lassen sich die Tokens nicht mehr lesen – dann
  neu eintragen („Gespeicherter Token lässt sich nicht entschlüsseln“). Backups sichern beide Dateien mit.
- Tokens gehen **nie zurück an den Browser** (nur die letzten vier Zeichen) und nie ins Protokoll.
- Abgefragt wird nur serverseitig und nur `api.hetzner.cloud` bzw. `api.hetzner.com` (feste Adressen, keine Weiterleitungen,
  kein Proxy, Zeitlimit 8 s, Antwort höchstens 2 MB). Sonstige Geräte: nur Verbindung/Statuscode mit 5 s Zeitlimit, kein Inhalt;
  link-local-Adressen (u. a. Cloud-Metadaten `169.254.169.254`) sind gesperrt.
- Braucht das Python-Paket `cryptography` (im Image enthalten).

## Zwischenspeicher

Je Eintrag im [Schnellspeicher](datenbank.md): Hetzner **5 Minuten**, sonstige Geräte 1 Minute, Fehler 1 Minute. Die Übersicht
lädt alle 5 Minuten nach, solange sie offen ist; „Aktualisieren“ holt sofort neu (höchstens 6× je Minute, sonst Cache).

**Monatswechsel:** Hetzner setzt den Traffic je Abrechnungsmonat zurück. Stammt ein gemerkter Wert aus einem früheren
Monat, holt das Command Center sofort neu; bis dahin zeigt es 0 und „Neuer Abrechnungsmonat – Wert wird aktualisiert“.

## Fehlermeldungen

| Meldung | Bedeutung |
|---|---|
| Hetzner-API: Token ungültig (401) | Token falsch, abgelaufen oder gelöscht → neuen Token eintragen |
| Hetzner-API: Token hat dafür keine Rechte (403) | Token aus einem anderen Projekt bzw. ohne Zugriff auf diese Ressource |
| Hetzner-API: nicht gefunden (404) – ID und Typ prüfen | ID falsch oder Typ vertauscht (Box ↔ Server) |
| Hetzner-API: zu viele Anfragen (429) | Hetzner-Ratenlimit – wartet von selbst |
| Hetzner-API: Störung (5xx) | Problem bei Hetzner |
| Hetzner-API: nicht erreichbar / Zeitüberschreitung | Netz/DNS des Servers oder Hetzner nicht erreichbar |
| Gespeicherter Token lässt sich nicht entschlüsseln | `geraete.key` fehlt/geändert → Token neu eintragen |
| nicht erreichbar: keine Verbindung / Zeitüberschreitung / Name nicht auflösbar | sonstiges Gerät antwortet nicht |

## Entwicklung & Tests

`dashboard/geraete.py` (Einträge, Prüfung, Verschlüsselung), `dashboard/speicher.py` (Abfragen, Rechnen, Cache),
`static/speicher.js` (Widget + Einstellungen). Tests: `python3 -m unittest discover -s tests` – die Hetzner-API ersetzt dort ein
lokaler Fake-Server; `DASH_HETZNER_TEST_BASIS=http://127.0.0.1:<port>` leitet beide APIs um (nur 127.0.0.1/localhost, nur für Tests).
