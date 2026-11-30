"""Tests für Speicher & Traffic (3.17.0): dashboard/speicher.py, dashboard/geraete.py, Rechte.

Läuft ohne Netz und ohne /data:  sh tests/alle.sh  (bzw. python3 -m unittest tests.test_speicher -v)
Die Hetzner-API wird durch einen lokalen Fake-Server (http.server auf 127.0.0.1) ersetzt
(DASH_HETZNER_TEST_BASIS). Braucht das Python-Paket „cryptography“ (im Image vorhanden).
"""
import json
import os
import shutil
import socket
import stat
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = tempfile.mkdtemp(prefix="cc-speicher-test-")
os.environ["DASH_GERAETE"] = os.path.join(TMP, "geraete.json")
os.environ["DASH_GERAETE_SCHLUESSEL"] = os.path.join(TMP, "geraete.key")
os.environ["DASH_SCHNELLSPEICHER"] = os.path.join(TMP, "schnell.sqlite3")
os.environ["DASH_PG_ENV"] = os.path.join(TMP, "gibt-es-nicht.env")     # kein PostgreSQL → SQLite
os.environ["DASH_GRUPPEN"] = os.path.join(TMP, "gruppen.json")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dashboard import geraete, rechte, schnellspeicher, speicher  # noqa: E402

GUT = "a" * 60 + "WXYZ"
TB = 10 ** 12


class FakeHetzner(BaseHTTPRequestHandler):
    """/cloud/v1/servers/<id>, /storage/v1/storage_boxes/<id>; Token GUT gilt, sonst 401."""
    aufrufe = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        FakeHetzner.aufrufe.append(self.path)
        if self.headers.get("Authorization") != "Bearer " + GUT:
            return self._json(401, {"error": {"code": "unauthorized"}})
        teile = self.path.strip("/").split("/")
        if self.path.startswith("/storage/v1/storage_boxes/"):
            n = int(teile[-1])
            if n == 1:
                return self._json(200, {"storage_box": {"id": 1, "name": "box-45", "status": "active",
                                                        "storage_box_type": {"name": "bx11", "size": TB},
                                                        "stats": {"size": 450 * 10 ** 9, "size_data": 440 * 10 ** 9, "size_snapshots": 10 * 10 ** 9}}})
            if n == 2:
                return self._json(200, {"storage_box": {"id": 2, "name": "box-85", "storage_box_type": {"size": TB},
                                                        "stats": {"size": 850 * 10 ** 9}}})
            if n == 9:
                return self._json(500, {})
            if n == 8:                                  # Weiterleitung darf nicht verfolgt werden
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:1/geheim")
                self.end_headers()
                return
            if n == 7:
                time.sleep(2)
                return self._json(200, {})
        if self.path.startswith("/cloud/v1/servers/") and teile[-1] == "5":
            return self._json(200, {"server": {"id": 5, "name": "srv", "status": "running", "included_traffic": 20 * TB,
                                               "outgoing_traffic": 6 * TB, "ingoing_traffic": TB}})
        return self._json(404, {"error": {"code": "not_found"}})

    def _json(self, code, d):
        b = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


def setUpModule():
    global SERVER
    SERVER = ThreadingHTTPServer(("127.0.0.1", 0), FakeHetzner)
    threading.Thread(target=SERVER.serve_forever, daemon=True).start()
    os.environ["DASH_HETZNER_TEST_BASIS"] = f"http://127.0.0.1:{SERVER.server_address[1]}"


def tearDownModule():
    SERVER.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)


def leeren():
    for f in ("geraete.json",):
        try:
            os.remove(os.path.join(TMP, f))
        except FileNotFoundError:
            pass
    schnellspeicher.ungueltig("speicher:")


# ---------------------------------------------------------------- Rechnen
class Berechnung(unittest.TestCase):
    def box(self, belegt, gesamt):
        return speicher.box_werte({"stats": {"size": belegt}, "storage_box_type": {"size": gesamt}})

    def test_schwellen(self):
        faelle = [(0, 0.0, "ok"), (799, 79.9, "ok"), (800, 80.0, "warn"), (899, 89.9, "warn"),
                  (900, 90.0, "kritisch"), (1000, 100.0, "kritisch")]
        for belegt, p, s in faelle:
            with self.subTest(belegt=belegt):
                w = self.box(belegt, 1000)
                self.assertEqual(w["prozent"], p)
                self.assertEqual(w["stufe"], s)
                self.assertEqual(w["frei"], 1000 - belegt)

    def test_groesse_null(self):
        w = self.box(5, 0)
        self.assertIsNone(w["prozent"])
        self.assertEqual(w["stufe"], "unbekannt")
        self.assertIsNone(w["frei"])

    def test_ueber_voll(self):
        w = self.box(1200, 1000)
        self.assertEqual(w["frei"], 0)
        self.assertEqual(w["stufe"], "kritisch")

    def test_traffic(self):
        jetzt = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
        t = speicher.traffic_werte({"included_traffic": 20 * TB, "outgoing_traffic": 6 * TB, "ingoing_traffic": TB}, jetzt)
        self.assertEqual(t["prozent"], 30.0)
        self.assertEqual(t["stufe"], "ok")
        self.assertEqual(t["zuruecksetzung"], "2026-12-01")
        self.assertEqual(t["ueber"], 0)
        t = speicher.traffic_werte({"included_traffic": 20 * TB, "outgoing_traffic": 21 * TB}, jetzt)
        self.assertEqual(t["ueber"], TB)
        self.assertEqual(t["stufe"], "kritisch")
        t = speicher.traffic_werte({"included_traffic": 0, "outgoing_traffic": 5}, jetzt)
        self.assertIsNone(t["prozent"])

    def test_monatswechsel(self):
        self.assertEqual(speicher.naechster_monat(datetime(2026, 12, 31, tzinfo=timezone.utc)), "2027-01-01")
        alt = speicher.traffic_werte({"included_traffic": 20 * TB, "outgoing_traffic": 19 * TB},
                                     datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc))
        neu = speicher.traffic_fuer_jetzt(alt, datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
        self.assertEqual(neu["verbraucht"], 0)
        self.assertEqual(neu["prozent"], 0.0)
        self.assertEqual(neu["stufe"], "ok")
        self.assertTrue(neu["zurueckgesetzt"])
        self.assertEqual(neu["zuruecksetzung"], "2027-01-01")
        gleich = speicher.traffic_fuer_jetzt(alt, datetime(2026, 11, 30, 23, 59, 59, tzinfo=timezone.utc))
        self.assertEqual(gleich["verbraucht"], 19 * TB)

    def test_groesse_text(self):
        self.assertEqual(speicher.groesse_text(TB), "1 TB")
        self.assertEqual(speicher.groesse_text(450 * 10 ** 9), "450 GB")
        self.assertEqual(speicher.groesse_text(1.5 * TB), "1,5 TB")


# ---------------------------------------------------------------- Verschlüsselung, Maske, Prüfen
class Geheim(unittest.TestCase):
    def test_rundlauf_und_rechte(self):
        c = geraete.verschluesseln("geheimer-token", "gabc123456789")  # gitleaks:allow (Testwert)
        self.assertTrue(c.startswith("v1:"))
        self.assertNotIn("geheimer", c)
        self.assertEqual(geraete.entschluesseln(c, "gabc123456789"), "geheimer-token")
        self.assertEqual(stat.S_IMODE(os.stat(os.environ["DASH_GERAETE_SCHLUESSEL"]).st_mode), 0o600)
        self.assertNotEqual(c, geraete.verschluesseln("geheimer-token", "gabc123456789"))   # zufällige Nonce  # gitleaks:allow (Testwert)

    def test_falscher_eintrag(self):
        c = geraete.verschluesseln("x" * 30, "gaaaaaaaaaaaa")
        with self.assertRaises(geraete.Fehler):
            geraete.entschluesseln(c, "gbbbbbbbbbbbb")

    def test_falscher_schluessel(self):
        c = geraete.verschluesseln("x" * 30, "gaaaaaaaaaaaa")
        pfad = os.environ["DASH_GERAETE_SCHLUESSEL"]
        with open(pfad, "rb") as f:
            alt = f.read()
        try:
            with open(pfad, "wb") as f:
                f.write(os.urandom(32))
            with self.assertRaises(geraete.Fehler):
                geraete.entschluesseln(c, "gaaaaaaaaaaaa")
            with open(pfad, "wb") as f:
                f.write(b"kaputt")
            with self.assertRaises(geraete.Fehler):
                geraete.verschluesseln("x", "gaaaaaaaaaaaa")
        finally:
            with open(pfad, "wb") as f:
                f.write(alt)

    def test_manipuliert(self):
        c = geraete.verschluesseln("x" * 30, "gaaaaaaaaaaaa")
        kaputt = c[:-4] + ("AAAA" if not c.endswith("AAAA") else "BBBB")
        with self.assertRaises(geraete.Fehler):
            geraete.entschluesseln(kaputt, "gaaaaaaaaaaaa")
        with self.assertRaises(geraete.Fehler):
            geraete.entschluesseln("klartext", "gaaaaaaaaaaaa")

    def test_maske(self):
        self.assertEqual(geraete.maske("1234"), "••••1234")
        self.assertEqual(geraete.maske(""), "")

    def test_validierung(self):
        ok = {"name": "Box", "typ": "storagebox", "ziel": "123", "token": GUT}
        felder, tok = geraete.eingabe_pruefen(ok)
        self.assertEqual((felder["ziel"], tok), ("123", GUT))
        self.assertEqual(geraete.eingabe_pruefen(dict(ok, token="Bearer " + GUT))[1], GUT)
        self.assertEqual(geraete.eingabe_pruefen(dict(ok, ziel="007"))[0]["ziel"], "7")
        schlecht = [dict(ok, name=""), dict(ok, name="x" * 41), dict(ok, name="<b>"), dict(ok, typ="ftp"),
                    dict(ok, ziel="12a"), dict(ok, ziel="0"), dict(ok, ziel="1" * 13), dict(ok, token=""),
                    dict(ok, token="kurz"), dict(ok, token=GUT + " x"), dict(ok, token="ä" * 30)]
        for d in schlecht:
            with self.subTest(d=d):
                with self.assertRaises(geraete.Fehler):
                    geraete.eingabe_pruefen(d)

    def test_hosts(self):
        g = {"name": "NAS", "typ": "geraet", "token": ""}
        for z in ("nas.local", "nas.local:443", "192.168.1.5", "192.168.1.5:22", "[2001:db8::1]:443", "2001:db8::1",
                  "https://router.local/status", "http://10.0.0.1:8080"):
            with self.subTest(z=z):
                self.assertEqual(geraete.eingabe_pruefen(dict(g, ziel=z))[0]["ziel"], z)
        for z in ("", "nas local", "nas.local:0", "nas.local:70000", "-x.de", "169.254.169.254", "http://169.254.169.254/latest",
                  "https://user:pw@host.de", "ftp://x.de", "a" * 301, "http://[fe80::1]/"):
            with self.subTest(z=z):
                with self.assertRaises(geraete.Fehler):
                    geraete.eingabe_pruefen(dict(g, ziel=z))


# ---------------------------------------------------------------- Speichern
class Speichern(unittest.TestCase):
    def setUp(self):
        leeren()

    def test_anlegen_bearbeiten_loeschen(self):
        e = geraete.speichern({"name": "Box", "typ": "storagebox", "ziel": "1", "token": GUT, "anzeigen": True})
        with open(os.environ["DASH_GERAETE"]) as f:
            roh = f.read()
        self.assertNotIn(GUT, roh)                         # Token nie im Klartext
        self.assertEqual(stat.S_IMODE(os.stat(os.environ["DASH_GERAETE"]).st_mode), 0o600)
        o = geraete.oeffentlich(e)
        self.assertNotIn("token", o)
        self.assertEqual(o["token_maske"], "••••WXYZ")
        self.assertNotIn(GUT, json.dumps(geraete.liste()))
        # leer lassen = unverändert
        e2 = geraete.speichern({"name": "Box neu", "typ": "storagebox", "ziel": "1", "token": ""}, e["id"])
        self.assertEqual(e2["token"], e["token"])
        self.assertEqual(geraete.token_von(e2), GUT)
        # auf „sonstiges Gerät“ → Token weg
        e3 = geraete.speichern({"name": "NAS", "typ": "geraet", "ziel": "nas.local"}, e["id"])
        self.assertNotIn("token", e3)
        with self.assertRaises(geraete.Fehler):            # zurück auf Hetzner ohne Token
            geraete.speichern({"name": "Box", "typ": "storagebox", "ziel": "1"}, e["id"])
        geraete.loeschen(e["id"])
        self.assertEqual(geraete.liste(), [])
        with self.assertRaises(geraete.Fehler):
            geraete.loeschen(e["id"])

    def test_unbekannte_id(self):
        with self.assertRaises(geraete.Fehler):
            geraete.speichern({"name": "x", "typ": "geraet", "ziel": "x.de"}, "gffffffffffff")
        with self.assertRaises(geraete.Fehler):
            geraete.speichern({"name": "x", "typ": "geraet", "ziel": "x.de"}, "../etc")


# ---------------------------------------------------------------- Hetzner-API (Fake) + Cache
class Api(unittest.TestCase):
    def setUp(self):
        leeren()
        FakeHetzner.aufrufe.clear()

    def test_basis_nur_lokal(self):
        alt = os.environ["DASH_HETZNER_TEST_BASIS"]
        try:
            os.environ["DASH_HETZNER_TEST_BASIS"] = "http://boese.example:80"
            self.assertEqual(speicher.basen(), (speicher.CLOUD, speicher.STORAGE))
            os.environ["DASH_HETZNER_TEST_BASIS"] = ""
            self.assertEqual(speicher.basen(), ("https://api.hetzner.cloud/v1", "https://api.hetzner.com/v1"))
        finally:
            os.environ["DASH_HETZNER_TEST_BASIS"] = alt

    def test_box_server_und_fehler(self):
        b45 = geraete.speichern({"name": "A", "typ": "storagebox", "ziel": "1", "token": GUT})
        b85 = geraete.speichern({"name": "B", "typ": "storagebox", "ziel": "2", "token": GUT})
        srv = geraete.speichern({"name": "S", "typ": "cloudserver", "ziel": "5", "token": GUT})
        f401 = geraete.speichern({"name": "F", "typ": "storagebox", "ziel": "1", "token": "b" * 64})
        f404 = geraete.speichern({"name": "G", "typ": "cloudserver", "ziel": "99", "token": GUT})
        f500 = geraete.speichern({"name": "H", "typ": "storagebox", "ziel": "9", "token": GUT})
        f302 = geraete.speichern({"name": "R", "typ": "storagebox", "ziel": "8", "token": GUT})
        aus = geraete.speichern({"name": "aus", "typ": "storagebox", "ziel": "1", "token": GUT, "anzeigen": False})
        u = {e["id"]: e for e in speicher.uebersicht()}
        self.assertNotIn(aus["id"], u)
        self.assertEqual(u[b45["id"]]["box"]["prozent"], 45.0)
        self.assertEqual(u[b45["id"]]["box"]["stufe"], "ok")
        self.assertEqual(u[b85["id"]]["box"]["stufe"], "warn")
        self.assertEqual(u[srv["id"]]["traffic"]["prozent"], 30.0)
        self.assertEqual(u[f401["id"]]["fehler"], "Hetzner-API: Token ungültig (401)")
        self.assertIn("404", u[f404["id"]]["fehler"])
        self.assertIn("Störung (500)", u[f500["id"]]["fehler"])
        self.assertIn("302", u[f302["id"]]["fehler"])
        self.assertFalse(any("geheim" in a for a in FakeHetzner.aufrufe))
        self.assertNotIn(GUT, json.dumps(list(u.values())))

    def test_cache_5_min_und_ungueltig(self):
        e = geraete.speichern({"name": "A", "typ": "storagebox", "ziel": "1", "token": GUT})
        speicher.uebersicht()
        speicher.uebersicht()
        self.assertEqual(len(FakeHetzner.aufrufe), 1)          # zweiter Aufruf aus dem Cache
        self.assertEqual(speicher.TTL["storagebox"], 300)
        speicher.ungueltig(e["id"])
        speicher.uebersicht()
        self.assertEqual(len(FakeHetzner.aufrufe), 2)
        # Bearbeiten ändert den Cache-Schlüssel (geaendert) → sofort neu
        time.sleep(1.1)
        geraete.speichern({"name": "A2", "typ": "storagebox", "ziel": "2", "token": ""}, e["id"])
        u = speicher.uebersicht()
        self.assertEqual(u[0]["box"]["name"], "box-85")
        speicher.uebersicht(neu=True)
        self.assertEqual(len(FakeHetzner.aufrufe), 4)

    def test_cache_alter(self):
        e = geraete.speichern({"name": "A", "typ": "storagebox", "ziel": "1", "token": GUT})
        speicher.uebersicht()
        k = speicher._schluessel(e)
        t, v = schnellspeicher._mem[k]
        schnellspeicher._mem[k] = (t - 301, v)               # älter als 5 min
        speicher.uebersicht()
        self.assertEqual(len(FakeHetzner.aufrufe), 2)

    def test_alter_monat_wird_neu_geholt(self):
        e = geraete.speichern({"name": "S", "typ": "cloudserver", "ziel": "5", "token": GUT})
        speicher.uebersicht()
        k = speicher._schluessel(e)
        t, v = schnellspeicher._mem[k]
        v = dict(v, traffic=dict(v["traffic"], monat="2000-01"))
        schnellspeicher._mem[k] = (t, v)
        u = speicher.uebersicht()
        self.assertEqual(len(FakeHetzner.aufrufe), 2)
        self.assertEqual(u[0]["traffic"]["monat"], datetime.now(timezone.utc).strftime("%Y-%m"))

    def test_zeitlimit(self):
        alt = speicher.ZEITLIMIT
        speicher.ZEITLIMIT = 0.5
        try:
            e = geraete.speichern({"name": "T", "typ": "storagebox", "ziel": "7", "token": GUT})
            r = speicher.testen(e)
            self.assertFalse(r["ok"])
            self.assertIn("Zeitüberschreitung", r["fehler"])
        finally:
            speicher.ZEITLIMIT = alt

    def test_testen(self):
        e = {"id": "test", "typ": "storagebox", "ziel": "1"}
        self.assertEqual(speicher.testen(e, GUT), {"ok": True, "text": "OK – Box box-45, 1 TB, 45 % belegt"})
        self.assertEqual(speicher.testen(e, "c" * 64)["fehler"], "Hetzner-API: Token ungültig (401)")
        r = speicher.testen({"id": "test", "typ": "cloudserver", "ziel": "5"}, GUT)
        self.assertTrue(r["ok"])
        self.assertIn("6 TB von 20 TB", r["text"])

    def test_geraet_erreichbar(self):
        port = SERVER.server_address[1]
        r = speicher.testen({"id": "x", "typ": "geraet", "ziel": f"127.0.0.1:{port}"})
        self.assertTrue(r["ok"], r)
        r = speicher.testen({"id": "x", "typ": "geraet", "ziel": f"http://127.0.0.1:{port}/"})
        self.assertTrue(r["ok"], r)                          # 401 vom Fake = erreichbar
        self.assertIn("HTTP 401", r["text"])
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        frei = s.getsockname()[1]
        s.close()
        r = speicher.testen({"id": "x", "typ": "geraet", "ziel": f"127.0.0.1:{frei}"})
        self.assertFalse(r["ok"])


# ---------------------------------------------------------------- Rechte
class Rechte(unittest.TestCase):
    def test_recht_fuer(self):
        self.assertEqual(rechte.recht_fuer("GET", "/api/speicher"), "speicher")
        self.assertEqual(rechte.recht_fuer("GET", "/api/geraete"), "geraete.verwalten")
        for p in ("/api/geraete/speichern", "/api/geraete/loeschen", "/api/geraete/testen"):
            self.assertEqual(rechte.recht_fuer("POST", p), "geraete.verwalten")
        self.assertIsNone(rechte.recht_fuer("POST", "/api/geraete/anderes"))

    def test_katalog(self):
        self.assertIn("speicher", rechte.SCHLUESSEL)
        self.assertIn("geraete.verwalten", rechte.KRITISCH)
        self.assertNotIn("speicher", rechte.KRITISCH)
        self.assertTrue({"speicher", "geraete.verwalten"} <= rechte.rechte_von("root", superadmin=True))
        # Standard: niemand außer Superadmins darf Geräte verwalten
        self.assertNotIn("geraete.verwalten", rechte.rechte_von("anna"))
        for _, (_, _, r) in rechte.VORLAGEN.items():
            self.assertNotIn("geraete.verwalten", r)


if __name__ == "__main__":
    unittest.main()
