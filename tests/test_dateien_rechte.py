"""Datei-Explorer: Schalter und Rechte serverseitig (seit 3.17.0).

Läuft ohne Host: echter DashboardHandler in einem Test-Server auf 127.0.0.1 (freier Port), aber
- Gruppen (/data/gruppen.json) und funktionen.json liegen in einem Wegwerf-Ordner,
- die Dateisystem-Arbeit von dashboard/dateien.py ist durch Attrappen ersetzt, die nur mitschreiben, ob sie lief,
- die Live-Rolle kommt aus der Sitzung (kein getent/nsenter), Drosseln sind aus.

Bewiesen wird: jede Dateien-Aktion (liste, groessen, vorschau, bild, laden, zip, ordner, umbenennen, loeschen,
hochladen) prüft den Schalter UND das passende Recht, bevor irgendetwas am Dateisystem passiert.

Aufruf (im Image, ohne Host-Zugriff):
  docker run --rm -v "$PWD":/w:ro -w /w --entrypoint python3 linux-dashboard:local -m unittest tests.test_dateien_rechte -v
"""
import http.client
import json
import os
import stat
import sys
import tempfile
import threading
import unittest

_TMP = tempfile.mkdtemp(prefix="cc-test-dateien-")
os.environ["DASH_GRUPPEN"] = os.path.join(_TMP, "gruppen.json")
os.environ["DASH_FUNKTIONEN"] = os.path.join(_TMP, "funktionen.json")
os.environ["DASHBOARD_AUTH_LOG"] = os.path.join(_TMP, "auth.log")
os.environ["DASH_SUPERADMINS"] = "chefin"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dashboard import dateien, funktionen, rechte  # noqa: E402
from dashboard import handler as H  # noqa: E402
from dashboard.auth import _session_mgr  # noqa: E402
from server import ThreadedServer  # noqa: E402

AUFRUFE = []


def _lies(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class _Kontext:
    def __init__(self, benutzer, superadmin):
        self.benutzer, self.superadmin = benutzer, bool(superadmin)
        self.start = self.grenze = "/home/" + benutzer


def _merke(name):
    def f(*a, **k):
        AUFRUFE.append(name)
        return {"success": True, "pfad": "/x", "op": name}
    return f


def _sende(name):
    def f(h, ktx, pfad, **k):
        AUFRUFE.append(name)
        h.send_json({"op": name})
    return f


def _hochladen(ktx, pfad, name, groesse, rfile):
    rfile.read(groesse)
    AUFRUFE.append("hochladen")
    return {"success": True, "pfad": pfad + "/" + name}


dateien.Kontext = _Kontext
for _n in ("start", "liste", "groessen", "vorschau", "ordner_anlegen", "umbenennen", "loeschen"):
    setattr(dateien, _n, _merke(_n))
dateien.bild = _sende("bild")
dateien.herunterladen = _sende("herunterladen")
dateien.hochladen = _hochladen
H.live_role = lambda benutzer, fallback=None: fallback
H._action_rate_limited = lambda *a, **k: False

LESEN = ["/api/dateien/start", "/api/dateien/liste?pfad=/home/x", "/api/dateien/groessen?pfad=/home/x",
         "/api/dateien/vorschau?pfad=/home/x/a.txt", "/api/dateien/bild?pfad=/home/x/a.png",
         "/api/dateien/laden?pfad=/home/x/a.txt", "/api/dateien/laden?pfad=/home/x&zip=1"]
SCHREIBEN = ["/api/dateien/ordner", "/api/dateien/umbenennen", "/api/dateien/loeschen"]
HOCHLADEN = "/api/dateien/hochladen?pfad=/home/x&name=neu.txt"


class DateienRechte(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadedServer(("127.0.0.1", 0), H.DashboardHandler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.tok = {"chefin": _session_mgr.create("chefin", "superadmin")}
        for u in ("anna", "bert", "carl", "dora"):
            cls.tok[u] = _session_mgr.create(u, "user")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        for p in (os.environ["DASH_GRUPPEN"], os.environ["DASH_FUNKTIONEN"]):
            if os.path.exists(p):
                os.unlink(p)
        rechte._cache.update(t=0.0, d=None)
        funktionen._cache.update(t=0.0, d=None, mtime=None)
        # Wie eine frische Installation, aber Dateien pro Benutzer: „Alle“ ohne Dateien-Rechte
        d = rechte.daten()
        d["gruppen"]["alle"]["rechte"] = ["browser", "verbindungen"]
        d["mitglieder"] = {"anna": ["dateien"], "bert": ["dateien-lesen"], "dora": ["system-admin", "docker-admin"]}
        rechte._schreiben(d)
        AUFRUFE.clear()

    # ------------------------------------------------------------ Hilfen
    def req(self, wer, methode, pfad, body=None, kopf=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        k = {"Cookie": f"session={self.tok[wer]}"} if wer else {}
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            k["Content-Type"] = "application/json"
        k.update(kopf or {})
        c.request(methode, pfad, body=body, headers=k)
        r = c.getresponse()
        roh = r.read()
        c.close()
        try:
            return r.status, json.loads(roh)
        except ValueError:
            return r.status, roh

    def alle_aktionen(self, wer):
        """{aktion: status} für jede Dateien-Route."""
        out = {}
        for p in LESEN:
            out["GET " + p] = self.req(wer, "GET", p)[0]
        for p in SCHREIBEN:
            out["POST " + p] = self.req(wer, "POST", p, {"pfad": "/home/x/a", "name": "b"})[0]
        out["POST " + HOCHLADEN] = self.req(wer, "POST", HOCHLADEN, b"hallo",
                                            {"X-CC-Datei": "1", "Content-Type": "application/octet-stream"})[0]
        return out

    # ------------------------------------------------------------ Rechte
    def test_ohne_recht_alles_gesperrt_und_nichts_ausgefuehrt(self):
        for wer in ("carl", "dora"):        # carl: nur „alle“; dora: viele Gruppen, aber keine mit Dateien-Rechten
            st = self.alle_aktionen(wer)
            self.assertEqual(set(st.values()), {403}, (wer, st))
        self.assertEqual(AUFRUFE, [])

    def test_nur_ansehen(self):
        st = self.alle_aktionen("bert")
        for k, v in st.items():
            self.assertEqual(v, 200 if k.startswith("GET") else 403, k)
        self.assertNotIn("ordner_anlegen", AUFRUFE)
        self.assertNotIn("hochladen", AUFRUFE)
        self.assertEqual(AUFRUFE.count("herunterladen"), 2)        # Datei + Zip

    def test_ansehen_und_aendern(self):
        st = self.alle_aktionen("anna")
        self.assertEqual(set(st.values()), {200}, st)
        for n in ("start", "liste", "groessen", "vorschau", "bild", "herunterladen", "ordner_anlegen", "umbenennen",
                  "loeschen", "hochladen"):
            self.assertIn(n, AUFRUFE)

    def test_recht_pro_benutzer_ueber_gruppe_wirkt_sofort(self):
        self.assertEqual(self.req("carl", "GET", LESEN[1])[0], 403)
        r = rechte.mitglied_setzen("carl", ["dateien-lesen"])
        self.assertTrue(r.get("success"))
        self.assertEqual(self.req("carl", "GET", LESEN[1])[0], 200)
        rechte.mitglied_setzen("carl", [])
        self.assertEqual(self.req("carl", "GET", LESEN[1])[0], 403)

    def test_recht_fuer_alle_dateien_routen(self):
        for p in LESEN:
            self.assertEqual(rechte.recht_fuer("GET", p.split("?")[0]), "dateien", p)
        for p in SCHREIBEN + [HOCHLADEN.split("?")[0]]:
            self.assertEqual(rechte.recht_fuer("POST", p), "dateien.schreiben", p)
        self.assertIsNone(rechte.recht_fuer("POST", "/api/funktionen/dateien"))
        self.assertIn("dateien", rechte.SEITEN.values())

    def test_ohne_anmeldung(self):
        self.assertEqual(self.req(None, "GET", LESEN[1])[0], 401)
        self.assertEqual(self.req(None, "POST", SCHREIBEN[0], {"pfad": "/", "name": "x"})[0], 401)
        self.assertEqual(AUFRUFE, [])

    # ------------------------------------------------------------ Schalter
    def test_schalter_aus_sperrt_alles_auch_fuer_superadmins(self):
        funktionen.setzen("dateien", False)
        for wer in ("chefin", "anna"):
            st = self.alle_aktionen(wer)
            self.assertEqual(set(st.values()), {404}, (wer, st))
        s, d = self.req("anna", "GET", LESEN[1])
        self.assertIn("abgeschaltet", d["error"])
        self.assertEqual(AUFRUFE, [])
        funktionen.setzen("dateien", True)
        self.assertEqual(self.req("anna", "GET", LESEN[1])[0], 200)

    def test_schalter_endpunkt_nur_superadmin(self):
        # dora hat viele (auch kritische) Rechte, ist aber kein Superadmin
        for wer in ("anna", "dora"):
            s, d = self.req(wer, "POST", "/api/funktionen/dateien", {"aktiv": False})
            self.assertEqual(s, 403, (wer, d))
        self.assertTrue(funktionen.oeffentlich()["dateien"])

    def test_schalter_endpunkt_csrf_und_eingaben(self):
        s, _ = self.req("chefin", "POST", "/api/funktionen/dateien", {"aktiv": False}, {"Origin": "https://boese.example"})
        self.assertEqual(s, 403)
        s, _ = self.req("chefin", "POST", "/api/funktionen/dateien", b'{"aktiv": false}', {"Content-Type": "text/plain"})
        self.assertEqual(s, 415)
        for body in ({"aktiv": "nein"}, {}, [False]):
            s, _ = self.req("chefin", "POST", "/api/funktionen/dateien", body)
            self.assertEqual(s, 400, body)
        self.assertTrue(funktionen.oeffentlich()["dateien"])

    def test_schalter_speichert_atomar_und_behaelt_rest(self):
        p = os.environ["DASH_FUNKTIONEN"]
        with open(p, "w") as f:
            json.dump({"startseite": {"url": "https://dash.example.org"}, "einbettungen": {}}, f)
        os.chmod(p, 0o640)
        s, d = self.req("chefin", "POST", "/api/funktionen/dateien", {"aktiv": False},
                        {"Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(s, 200, d)
        self.assertIs(d["funktionen"]["dateien"], False)
        inhalt = json.loads(_lies(p))
        self.assertEqual(inhalt["dateien"], False)
        self.assertEqual(inhalt["startseite"], {"url": "https://dash.example.org"})
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o640)
        self.assertFalse(os.path.exists(p + ".tmp"))
        self.assertEqual(self.req("anna", "GET", LESEN[1])[0], 404)
        s, d = self.req("chefin", "POST", "/api/funktionen/dateien", {"aktiv": True})
        self.assertTrue(d["funktionen"]["dateien"])
        self.assertNotIn("dateien", json.loads(_lies(p)))      # Standard „an“ steht nicht in der Datei
        with open(os.environ["DASHBOARD_AUTH_LOG"]) as f:
            log = f.read()
        self.assertIn("EINSTELLUNG", log)
        self.assertIn("dateien aus", log)

    def test_kaputte_funktionen_json_wird_nicht_ueberschrieben(self):
        p = os.environ["DASH_FUNKTIONEN"]
        with open(p, "w") as f:
            f.write("{kaputt")
        s, _ = self.req("chefin", "POST", "/api/funktionen/dateien", {"aktiv": False})
        self.assertEqual(s, 500)
        self.assertEqual(_lies(p), "{kaputt")

    def test_setzen_nur_bekannte_schalter(self):
        with self.assertRaises(ValueError):
            funktionen.setzen("startseite", False)
        with self.assertRaises(ValueError):
            funktionen.setzen("dateien", "aus")


class Nachruesten(unittest.TestCase):
    def setUp(self):
        rechte._cache.update(t=0.0, d=None)

    def test_vorlagen_gruppen_kommen_einmal_dazu(self):
        alt = {"gruppen": {"alle": {"name": "Alle", "beschreibung": "", "rechte": ["browser"]}},
               "mitglieder": {}, "nachgeruestet": ["dateien-3.16"]}
        with open(os.environ["DASH_GRUPPEN"], "w") as f:
            json.dump(alt, f)
        d = rechte.daten()
        self.assertEqual(d["gruppen"]["dateien"]["rechte"], ["dateien", "dateien.schreiben"])
        self.assertEqual(d["gruppen"]["dateien-lesen"]["rechte"], ["dateien"])
        self.assertEqual(d["gruppen"]["alle"]["rechte"], ["browser"])      # „alle“ bleibt, wie der Admin sie wollte
        rechte.gruppe_loeschen("dateien-lesen")
        rechte._cache.update(t=0.0, d=None)
        self.assertNotIn("dateien-lesen", rechte.daten()["gruppen"])     # gelöscht bleibt gelöscht


if __name__ == "__main__":
    unittest.main()
