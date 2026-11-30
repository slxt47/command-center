# Benutzer, Gruppen & Rechte

Anmelden kann sich jeder **Linux-Benutzer** des Servers. Was er sieht und darf, bestimmen:

- **Superadmins** (`DASH_SUPERADMINS`): alles.
- **Gruppen**: Rechte = Gruppe „Alle Angemeldeten“ + alle Gruppen, in denen der Benutzer ist.

## Rechte

| Bereich | Rechte (⚠ = kritisch) |
|---|---|
| Zugriff | Browser-Sitzungen, Verbindungen, Eigene virtuelle Maschinen, Dateien ansehen, Dateien ändern |
| System | Speicher & Traffic ansehen, ⚠ Geräte verwalten, Prozesse ansehen, ⚠ Prozesse beenden, Dienste ansehen, ⚠ Dienste steuern, Updates ansehen, ⚠ Updates installieren, ⚠ Server-Terminal |
| Container | Docker ansehen, Container starten/stoppen, ⚠ Docker verwalten |
| Sicherheit | Sicherheit ansehen, IPs sperren/entsperren, Benachrichtigungen, Benutzer ansehen, ⚠ Benutzer verwalten |
| Werkzeuge | Mein Dashboard bearbeiten, Automationen, IT-Tools, ⚠ Backups, ⚠ Konten, ⚠ 2FA-Codes |

Kritisch heißt: damit kann man den Server praktisch übernehmen oder an Geheimnisse kommen.

„Speicher & Traffic ansehen“ zeigt das Widget der Übersicht; „Geräte verwalten“ (Hetzner-Tokens!) hat standardmäßig keine
Vorlage – nur Superadmins. Siehe [Speicher & Traffic](speicher-traffic.md).

## Gruppen-Vorlagen

Alle Angemeldeten · Beobachter · Docker-Betreuer · Docker-Admin · System-Admin · Sicherheit · VM-Nutzer ·
Benutzerpflege · Werkzeuge · Tresor · Dateien · Dateien (nur ansehen) – änderbar, eigene anlegbar (nur Superadmins).
Speicher: `/var/lib/linux-dashboard/gruppen.json`. Neue Vorlagen kommen bei bestehenden Installationen einmalig dazu.

## Rechte für einzelne Benutzer

Es gibt keine Rechte direkt am Benutzer – nur Gruppen. Soll etwas nur für einzelne Benutzer gelten, nimm das Recht aus
„Alle Angemeldeten“ und gib diesen Benutzern eine Gruppe, die es enthält (Vorlage oder eigene, notfalls eine Gruppe mit
nur einem Mitglied). Beispiel Datei-Explorer: „Alle Angemeldeten“ ohne „Dateien ansehen“/„Dateien ändern“, ausgewählte
Benutzer in **Dateien** bzw. **Dateien (nur ansehen)** – siehe [Dateien](dateien.md#nur-für-bestimmte-benutzer-3170).

## Regeln, die immer gelten

- Der **Server** prüft jedes Recht bei jeder Anfrage; das Menü blendet nur aus.
- **Passwörter anderer** setzt nur der **Inhaber** (`DASH_INHABER`) – auch kein anderer Superadmin.
- **Benutzerpflege** vergibt nur Gruppen, deren Rechte sie selbst hat, ändert keine eigenen Gruppen, löscht keine
  Superadmins, legt neue Konten ohne SSH-Zugang an.
- **Dienstkonten** (UID ≥ 60000) sind geschützt.
- **Terminal ohne Root:** Nicht-Superadmins bekommen die Shell als eigener Benutzer mit `no_new_privs` – `sudo`/`su`
  wirken nicht. Zusätzlich empfehlenswert: `su` nur für die sudo-Gruppe (`auth required pam_wheel.so group=sudo` in `/etc/pam.d/su`).
- **Dateien nur im eigenen Home:** Der Datei-Explorer greift für Nicht-Superadmins als deren Linux-Benutzer zu (ebenfalls
  `no_new_privs`) und lässt keine Pfade außerhalb des Home zu – auch nicht über Verknüpfungen. Superadmins können ihn
  in den Einstellungen ganz abschalten; dann sperrt der Server jede Datei-Aktion. Siehe [Dateien](dateien.md).
