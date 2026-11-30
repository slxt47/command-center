# Entwicklung

| Teil | Wo |
|---|---|
| Server | `server.py`, `dashboard/*.py` (Python-Standardbibliothek, `http.server`; optional `psycopg2`) |
| Oberfläche | `static/index.html`, `static/app.js` + Module (`angriffe.js`, `benutzer.js`, `dateien.js`, `terminal-tabs.js`, `hilfe.js`, `bewegung.js`, `graph.js` …), `static/ui.css` |
| Rechte | `dashboard/rechte.py` – **neue Endpunkte in `recht_fuer()` eintragen**, sonst nur für Superadmins |
| Schutz-Paket | `schutz/` (Bash/Python, systemd, fail2ban) |
| Image | `Dockerfile` (Debian bookworm, KasmVNC für VM-Konsolen) |

`static/`, `dashboard/` und `server.py` werden in den Container gemountet – Änderungen wirken nach
`docker compose restart`. Prüfen: `python3 -m py_compile dashboard/*.py`, `node --check static/*.js`
(läuft auch in GitHub Actions).
Unit-Tests: `sh tests/alle.sh` – jede Testdatei in einem eigenen Prozess (die Testmodule setzen beim Import Pfade über
Umgebungsvariablen; `discover` in **einem** Prozess vermischt sie). Standardbibliothek + `cryptography`, ohne Netz –
externe APIs ersetzt ein lokaler Fake-Server.

Tests (ohne Host-Zugriff, im Image):

```bash
sh tests/alle.sh      # oder einzeln:
docker run --rm -v "$PWD":/w:ro -w /w --entrypoint python3 linux-dashboard:local -m unittest tests.test_speicher -v
```

`tests/test_dateien_rechte.py` startet den echten Handler auf einem freien Port, ersetzt aber die Dateisystem-Arbeit
durch Attrappen und beweist: jede Dateien-Aktion prüft Schalter und Recht, bevor etwas passiert.

Beiträge sind willkommen: Issue oder Pull Request. Sicherheitslücken bitte über
[Security Advisories](../SECURITY.md).
