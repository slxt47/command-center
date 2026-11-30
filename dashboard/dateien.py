"""Datei-Explorer (seit 3.16.0): Dateien am Server ansehen, herunterladen, hochladen, umbenennen, löschen.

Sicherheitsmodell (siehe docs/dateien.md):
  * Nicht-Superadmins sehen NUR ihr Home-Verzeichnis. Jeder Zugriff läuft über dashboard/dateien_helfer.py auf dem Host
    als IHR Linux-Benutzer (setpriv --no-new-privs, wie Terminal-Tabs) → der Kernel setzt die Dateirechte durch.
    Dazu dreifache Grenzprüfung: Pfad normalisiert ohne „..“ (hier), Präfix = Home (hier), realpath im Home (Helfer,
    erfasst Symlinks).
  * Superadmins sehen den ganzen Server (als root). Schreiben nur außerhalb geschützter Systemordner, nie die erste
    Ebene („/x“) oder Home-Ordner selbst; Geheimnis-Dateien (Schlüssel, .env, shadow …) werden weder gezeigt noch
    geändert.
  * Rechte: „dateien“ (ansehen/herunterladen) und „dateien.schreiben“ (hochladen, Ordner, umbenennen, löschen) –
    rechte.recht_fuer(). Abschaltbar mit "dateien": false in funktionen.json.
  * Downloads immer als Anhang mit nosniff + Sandbox-CSP; Vorschau nur Text (als JSON) und Bilder mit erkanntem Typ
    (kein SVG/HTML). Pfade erscheinen nie mit Inhalten im Protokoll.
"""
import fnmatch
import json
import os
import posixpath
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote

from dashboard.base import _ns

_HELFER = (Path(__file__).resolve().parent / "dateien_helfer.py").read_text(encoding="utf-8")
_BENUTZER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")

TEXT_MAX = 512 * 1024                                                       # Vorschau Text
BILD_MAX = 15 * 1024 * 1024                                                 # Vorschau Bild
LISTE_MAX = 5000                                                            # Einträge je Ordner
UPLOAD_MAX = int(os.environ.get("DASH_DATEIEN_UPLOAD_MB", "100") or 100) * 1024 * 1024
ZIP_MAX = int(os.environ.get("DASH_DATEIEN_ZIP_MB", "1024") or 1024) * 1024 * 1024
ZIP_DATEIEN = 20000

# Superadmin: nur lesbar (Systemordner). Die erste Ebene („/x“) und Home-Ordner selbst sind zusätzlich geschützt.
SCHUTZ = ["/etc", "/boot", "/efi", "/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/proc", "/sys", "/dev",
          "/run", "/snap", "/var/lib", "/var/log", "/var/spool", "/var/cache", "/var/backups", "/root/.ssh"]
# Superadmin: Inhalt wird nicht gezeigt/geliefert/geändert (Geheimnisse; Pseudo-Dateisysteme)
GEHEIM = {
    "pfade": ["/etc/shadow", "/etc/shadow-", "/etc/gshadow", "/etc/gshadow-", "/etc/ssl/private", "/etc/linux-dashboard",
              "/var/lib/linux-dashboard", "/root/.ssh", "/proc", "/sys", "/dev"],
    "namen": [".env", ".env.*", "*.env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "id_ecdsa_sk", "id_ed25519_sk",
              "*.key", "ssh_host_*_key", "privkey*.pem", "*.p12", "*.pfx", "*.kdbx", "*.keytab", ".netrc", ".pgpass",
              ".git-credentials", "credentials.json", ".htpasswd", "shadow", "gshadow"],
    "ausnahmen": ["*.pub", ".env.example", ".env.sample", ".env.beispiel", ".env.dist"],
}

FEHLER = {
    "ausserhalb": ("Dieser Pfad liegt außerhalb deines Bereichs.", 403),
    "nicht_gefunden": ("Nicht gefunden – vielleicht gelöscht oder umbenannt.", 404),
    "verweigert": ("Keine Berechtigung für diesen Pfad.", 403),
    "kein_ordner": ("Das ist kein Ordner.", 400),
    "keine_datei": ("Das ist keine normale Datei.", 400),
    "existiert": ("Dort gibt es schon etwas mit diesem Namen.", 409),
    "zu_gross": ("Zu groß für diese Aktion.", 413),
    "geschuetzt": ("Geschützter Systempfad – hier ist nur Lesen erlaubt.", 403),
    "geheim": ("Geheimnis-Datei – der Inhalt wird im Datei-Explorer nicht gezeigt.", 403),
    "ungueltig": ("Ungültiger Name oder Pfad.", 400),
    "abgebrochen": ("Hochladen abgebrochen.", 400),
    "teilweise": ("Nicht alles ließ sich löschen (fehlende Berechtigung).", 207),
    "os": ("Dateisystem-Fehler.", 500),
    "python": ("Auf dem Server fehlt python3 – der Datei-Explorer braucht es.", 500),
    "intern": ("Datei-Explorer: interner Fehler.", 500),
    "home": ("Für dein Konto gibt es kein Home-Verzeichnis.", 403),
}


class DateiFehler(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def antwort_fehler(code):
    text, status = FEHLER.get(code, FEHLER["intern"])
    return {"error": text, "code": code}, status


def aktiv():
    from dashboard import funktionen
    return funktionen.wert("dateien", True) is not False


# ---------------------------------------------------------------- Wer bin ich?
_konten = {}
_lock = threading.Lock()


def _konto(benutzer):
    """(uid, gid, home) vom Host – 60 s zwischengespeichert."""
    with _lock:
        k = _konten.get(benutzer)
        if k and k[1] > time.time():
            return k[0]
    r = subprocess.run(_ns(["getent", "passwd", benutzer]), capture_output=True, text=True, timeout=6)
    p = r.stdout.strip().split(":")
    if r.returncode != 0 or len(p) < 7:
        raise DateiFehler("home")
    wert = (int(p[2]), int(p[3]), p[5])
    with _lock:
        _konten[benutzer] = (wert, time.time() + 60)
    return wert


def _homes():
    """Alle Home-Ordner (für den Superadmin-Schutz: Home-Ordner selbst nie löschen/umbenennen)."""
    try:
        r = subprocess.run(_ns(["getent", "passwd"]), capture_output=True, text=True, timeout=6)
        return sorted({z.split(":")[5] for z in r.stdout.splitlines() if z.count(":") >= 6 and z.split(":")[5].count("/") >= 1}
                      - {"/", ""})
    except Exception:
        return ["/root", "/home"]


class Kontext:
    """Für wen läuft der Zugriff, und wo ist die Grenze?"""

    def __init__(self, benutzer, superadmin):
        self.benutzer, self.superadmin = benutzer, bool(superadmin)
        if self.superadmin:
            self.grenze, self.start, self.uid, self.gid = "/", "/", 0, 0
            try:                                     # Start im eigenen Home (root: /root), Grenze bleibt „/“
                home = posixpath.normpath(_konto(benutzer)[2] or "/")
                if home not in ("/nonexistent",):
                    self.start = home
            except Exception:
                pass
            return
        if not _BENUTZER_RE.match(benutzer or ""):
            raise DateiFehler("home")
        uid, gid, home = _konto(benutzer)
        home = posixpath.normpath(home or "/")
        # root ohne Superadmin-Rolle und Konten ohne echtes Home (/, /nonexistent, Systemordner) bekommen nichts
        if uid == 0 or home in ("/", "/nonexistent") or home.count("/") < 1 or any(
                home == s or home.startswith(s + "/") for s in SCHUTZ if s != "/var/lib"):
            raise DateiFehler("home")
        self.grenze = self.start = home
        self.uid, self.gid = uid, gid

    def befehl(self, params):
        params = {**params, "grenze": self.grenze}
        if self.superadmin:
            params.setdefault("geheim", GEHEIM)
            arg = json.dumps(params, ensure_ascii=False)
            return _ns(["env", "-i", "PATH=/usr/bin:/bin:/usr/sbin:/sbin", "LANG=C.UTF-8", "HOME=/root",
                        "python3", "-I", "-S", "-c", _HELFER, arg])
        arg = json.dumps(params, ensure_ascii=False)
        return _ns(["setpriv", "--reuid", str(self.uid), "--regid", str(self.gid), "--init-groups", "--no-new-privs",
                    "--inh-caps=-all", "env", "-i", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", f"HOME={self.grenze}",
                    "python3", "-I", "-S", "-c", _HELFER, arg])


# ---------------------------------------------------------------- Pfade
def normalisieren(pfad, ktx):
    """Absoluter, normalisierter Pfad innerhalb der Grenze – sonst DateiFehler. Kein „..“, kein NUL, keine Steuerzeichen."""
    if not isinstance(pfad, str) or not pfad:
        pfad = ktx.start
    if len(pfad) > 4096 or "\0" in pfad or any(ord(c) < 32 for c in pfad) or not pfad.startswith("/"):
        raise DateiFehler("ungueltig")
    if ".." in pfad.split("/"):
        raise DateiFehler("ungueltig")
    n = posixpath.normpath(pfad)
    if n.startswith("//"):
        n = "/" + n.lstrip("/")
    g = ktx.grenze
    if not (g == "/" or n == g or n.startswith(g.rstrip("/") + "/")):
        raise DateiFehler("ausserhalb")
    return n


def _unter(p, liste):
    return any(p == x or p.startswith(x + "/") for x in liste)


def ist_geheim(p):
    if _unter(p, GEHEIM["pfade"]):
        return True
    n = posixpath.basename(p)
    return any(fnmatch.fnmatchcase(n, m) for m in GEHEIM["namen"]) and not any(fnmatch.fnmatchcase(n, m) for m in GEHEIM["ausnahmen"])


def schreibschutz(p, ktx, homes=None):
    """Grund, warum ein Superadmin hier nicht schreiben darf – oder None."""
    if not ktx.superadmin:
        return "geschuetzt" if p == ktx.grenze else None
    if _unter(p, SCHUTZ) or p.count("/") <= 1 or p in (homes if homes is not None else _homes()):
        return "geschuetzt"
    if ist_geheim(p):
        return "geheim"
    return None


def ordner_schreibschutz(p, ktx):
    """Darf in diesem ORDNER angelegt werden? (Superadmin: nicht in „/“ und nicht in Systemordnern)"""
    if not ktx.superadmin:
        return None
    if p == "/" or _unter(p, SCHUTZ) or ist_geheim(p):
        return "geschuetzt"
    return None


# ---------------------------------------------------------------- Ausführen
def _starten(ktx, params, stdin=None):
    try:
        return subprocess.Popen(ktx.befehl(params), stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise DateiFehler("intern")


def _meta(proc):
    zeile = proc.stdout.readline(16 * 1024 * 1024)
    try:
        m = json.loads(zeile)
    except ValueError:
        err = (proc.stderr.read(400) or b"").decode(errors="replace") if proc.poll() is not None else ""
        if "python3" in err and ("not found" in err or "No such file" in err):
            raise DateiFehler("python")
        print("[dateien] Helfer ohne Antwort:", err.strip().splitlines()[-1:] if err else "-", flush=True)
        raise DateiFehler("intern")
    if isinstance(m, dict) and m.get("fehler"):
        raise DateiFehler(m["fehler"] if m["fehler"] in FEHLER else "os")
    return m


def einmal(ktx, params, timeout=30):
    """Kleine Operation: Metadaten (+ ggf. Inhalt bis zum Ende)."""
    proc = _starten(ktx, params)
    try:
        m = _meta(proc)
        rest = proc.stdout.read()
        proc.wait(timeout=timeout)
        return m, rest
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close(); proc.stderr.close()


# ---------------------------------------------------------------- Öffentliche Funktionen
def start(ktx):
    return {"start": ktx.start, "grenze": ktx.grenze, "superadmin": ktx.superadmin, "benutzer": ktx.benutzer,
            "grenzen": {"upload": UPLOAD_MAX, "text": TEXT_MAX, "bild": BILD_MAX, "zip": ZIP_MAX, "zip_dateien": ZIP_DATEIEN},
            "schutz": SCHUTZ if ktx.superadmin else []}


def liste(ktx, pfad):
    p = normalisieren(pfad, ktx)
    m, _ = einmal(ktx, {"op": "liste", "pfad": p, "max": LISTE_MAX}, timeout=30)
    echt_pfad = m["pfad"]
    homes = _homes() if ktx.superadmin else None
    for e in m["eintraege"]:
        voll = posixpath.join(echt_pfad, e["name"])
        if ktx.superadmin:
            e["geheim"] = ist_geheim(voll)
            e["geschuetzt"] = schreibschutz(voll, ktx, homes) is not None
    m["geschuetzt"] = ordner_schreibschutz(echt_pfad, ktx) is not None
    m["eltern"] = None if echt_pfad == ktx.grenze else posixpath.dirname(echt_pfad)
    return m


GROESSEN_FRIST = 25


def groessen(ktx, pfad):
    """Belegter Platz des Ordners + je Unterordner (wie du -s), höchstens GROESSEN_FRIST Sekunden."""
    p = normalisieren(pfad, ktx)
    m, _ = einmal(ktx, {"op": "groessen", "pfad": p, "frist": GROESSEN_FRIST}, timeout=GROESSEN_FRIST + 15)
    return {"pfad": m["pfad"], "groessen": m.get("groessen", {}), "gesamt": m.get("gesamt", 0),
            "fertig": bool(m.get("fertig")), "unlesbar": int(m.get("unlesbar", 0))}


def _bild_typ(kopf):
    if kopf.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if kopf.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if kopf[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if kopf[:4] == b"RIFF" and kopf[8:12] == b"WEBP":
        return "image/webp"
    if kopf[4:12] in (b"ftypavif", b"ftypavis"):
        return "image/avif"
    if kopf[:2] == b"BM":
        return "image/bmp"
    if kopf[:4] == b"\x00\x00\x01\x00":
        return "image/x-icon"
    return None


def _ist_text(b):
    if b"\x00" in b[:8192]:
        return None
    t = b.decode("utf-8", errors="replace")
    probe = t[:20000]
    if probe and probe.count("�") / len(probe) > 0.02:
        return None
    steuer = sum(1 for c in probe if ord(c) < 32 and c not in "\n\r\t\f\b\x1b")
    if probe and steuer / len(probe) > 0.02:
        return None
    return t


def vorschau(ktx, pfad):
    """Text (als JSON, nie HTML) oder Hinweis auf Bild/Binär."""
    p = normalisieren(pfad, ktx)
    if ktx.superadmin and ist_geheim(p):
        raise DateiFehler("geheim")
    m, daten = einmal(ktx, {"op": "lesen", "pfad": p, "max": TEXT_MAX}, timeout=30)
    bild = _bild_typ(daten[:16])
    if bild:
        return {"art": "bild", "typ": bild, "groesse": m["groesse"], "zu_gross": m["groesse"] > BILD_MAX}
    t = _ist_text(daten)
    if t is None:
        return {"art": "binaer", "groesse": m["groesse"]}
    if m["groesse"] > TEXT_MAX and t.endswith("�"):
        t = t.rstrip("�")
    return {"art": "text", "text": t, "groesse": m["groesse"], "abgeschnitten": m["groesse"] > TEXT_MAX}


def _sicherer_name(n):
    n = re.sub(r"[\x00-\x1f\x7f\"\\/]", "_", n or "datei")[:200] or "datei"
    ascii_name = re.sub(r"[^A-Za-z0-9._ -]", "_", n) or "datei"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(n, safe='')}"


def _schutz_kopf(h):
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
    h.send_header("Cache-Control", "no-store")
    h.send_header("Cross-Origin-Resource-Policy", "same-origin")


def _durchreichen(h, proc):
    try:
        while True:
            b = proc.stdout.read(1 << 16)
            if not b:
                break
            h.wfile.write(b)
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdout.close(); proc.stderr.close()


def herunterladen(h, ktx, pfad, zip_ordner=False):
    """Datei bzw. Ordner (Zip) als Anhang streamen. Fehler vor dem ersten Byte → JSON."""
    p = normalisieren(pfad, ktx)
    if ktx.superadmin and ist_geheim(p):
        raise DateiFehler("geheim")
    if zip_ordner:
        params = {"op": "zip", "pfad": p, "max_bytes": ZIP_MAX, "max_dateien": ZIP_DATEIEN}
        if ktx.superadmin:
            params["gesperrt_lesen"] = GEHEIM["pfade"]
    else:
        params = {"op": "lesen", "pfad": p}
    proc = _starten(ktx, params)
    try:
        m = _meta(proc)
    except Exception:
        proc.kill(); proc.wait(); proc.stdout.close(); proc.stderr.close()
        raise
    h.send_response(200)
    h.send_header("Content-Type", "application/zip" if zip_ordner else "application/octet-stream")
    h.send_header("Content-Disposition", _sicherer_name(m["name"] + (".zip" if zip_ordner else "")))
    if not zip_ordner:
        h.send_header("Content-Length", str(m["liefert"]))
    _schutz_kopf(h)
    h.end_headers()
    _durchreichen(h, proc)
    return m


def bild(h, ktx, pfad):
    """Bild inline – nur mit erkanntem Bildtyp (kein SVG/HTML), Sandbox-CSP."""
    p = normalisieren(pfad, ktx)
    if ktx.superadmin and ist_geheim(p):
        raise DateiFehler("geheim")
    m, daten = einmal(ktx, {"op": "lesen", "pfad": p, "nur_bis": BILD_MAX}, timeout=60)
    typ = _bild_typ(daten[:16])
    if not typ:
        raise DateiFehler("keine_datei")
    h.send_response(200)
    h.send_header("Content-Type", typ)
    h.send_header("Content-Length", str(len(daten)))
    h.send_header("Content-Disposition", "inline; filename=\"bild\"")
    _schutz_kopf(h)
    h.end_headers()
    h.wfile.write(daten)


def _schreib_vorab(ktx, p, ordner=False):
    grund = ordner_schreibschutz(p, ktx) if ordner else schreibschutz(p, ktx)
    if grund:
        raise DateiFehler(grund)


def _schreib_params(ktx):
    return {"schutz": SCHUTZ, "homes": _homes()} if ktx.superadmin else {}


def ordner_anlegen(ktx, pfad, name):
    p = normalisieren(pfad, ktx)
    _schreib_vorab(ktx, p, ordner=True)
    m, _ = einmal(ktx, {"op": "ordner", "pfad": p, "name": name, **_schreib_params(ktx)})
    return {"success": True, "pfad": m["pfad"]}


def umbenennen(ktx, pfad, name):
    p = normalisieren(pfad, ktx)
    _schreib_vorab(ktx, p)
    m, _ = einmal(ktx, {"op": "umbenennen", "pfad": p, "name": name, **_schreib_params(ktx)})
    return {"success": True, "pfad": m["pfad"]}


def loeschen(ktx, pfad):
    p = normalisieren(pfad, ktx)
    _schreib_vorab(ktx, p)
    m, _ = einmal(ktx, {"op": "loeschen", "pfad": p, **_schreib_params(ktx)}, timeout=300)
    if not m.get("ok"):
        raise DateiFehler(m.get("fehler") or "os")
    return {"success": True}


def hochladen(ktx, pfad, name, groesse, rfile):
    """Body (genau `groesse` Bytes) als Strom an den Helfer – nie komplett im Speicher."""
    p = normalisieren(pfad, ktx)
    _schreib_vorab(ktx, p, ordner=True)
    if groesse > UPLOAD_MAX:
        raise DateiFehler("zu_gross")
    proc = _starten(ktx, {"op": "hochladen", "pfad": p, "name": name, "groesse": groesse, **_schreib_params(ktx)},
                    stdin=subprocess.PIPE)
    rest = groesse
    try:
        try:
            while rest > 0:
                b = rfile.read(min(1 << 16, rest))
                if not b:
                    break
                proc.stdin.write(b)
                rest -= len(b)
        except (BrokenPipeError, ConnectionResetError):
            pass                     # Helfer hat früh abgelehnt → Meldung kommt über stdout
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        m = _meta(proc)
        proc.wait(timeout=60)
        if rest:
            raise DateiFehler("abgebrochen")
        return {"success": True, "pfad": m["pfad"]}
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close(); proc.stderr.close()
        # Rest des Bodys verwerfen, damit die Verbindung sauber bleibt (nur bei frühem Abbruch)
        while rest > 0:
            b = rfile.read(min(1 << 16, rest))
            if not b:
                break
            rest -= len(b)
