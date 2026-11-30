"""Speicher & Traffic (seit 3.17.0): Widget der Übersicht für Hetzner Storage Boxes, Cloud-Server und sonstige Geräte.

Abgefragt wird nur hier am Server (Tokens kommen nie in den Browser) und nur an zwei feste Hosts:
    Cloud-Server   GET https://api.hetzner.cloud/v1/servers/<id>        included_traffic, outgoing_traffic, ingoing_traffic
    Storage Box    GET https://api.hetzner.com/v1/storage_boxes/<id>    stats.size(_data/_snapshots), storage_box_type.size
Weiterleitungen werden nicht verfolgt, Proxys nicht benutzt, Zeitlimit 8 s, Antwort höchstens 2 MB.
Storage Boxes haben bei Hetzner keinen Traffic-Zähler und kein Limit → Widget sagt das, statt Zahlen zu erfinden.

Cache: Schnellspeicher (dashboard/schnellspeicher.py), Schlüssel „speicher:<id>:<geändert>“, 5 Minuten für Hetzner,
1 Minute für sonstige Geräte; Fehler nur 1 Minute. Ändern/Löschen eines Eintrags verwirft seinen Cache sofort.
Traffic: Hetzner setzt ihn je Abrechnungsmonat zurück; ein Wert aus einem früheren Monat wird zusätzlich selbst auf 0
gesetzt und neu geholt.

Nur für Tests: DASH_HETZNER_TEST_BASIS=http://127.0.0.1:<port> leitet beide APIs auf einen lokalen Fake-Server um
(<basis>/cloud/v1, <basis>/storage/v1). Andere Hosts als 127.0.0.1/localhost werden dabei ignoriert.
"""
import http.client
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlsplit

from dashboard import geraete
from dashboard import schnellspeicher as _sp

CLOUD = "https://api.hetzner.cloud/v1"
STORAGE = "https://api.hetzner.com/v1"
ZEITLIMIT = 8
MAX_ANTWORT = 2 * 1024 * 1024
TTL = {"storagebox": 300, "cloudserver": 300, "geraet": 60}
TTL_FEHLER = 60
WARN, KRITISCH = 80.0, 90.0


def basen():
    t = os.environ.get("DASH_HETZNER_TEST_BASIS", "").rstrip("/")
    if t:
        try:
            u = urlsplit(t)
            if u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost") and not u.path:
                return t + "/cloud/v1", t + "/storage/v1"
        except ValueError:
            pass
    return CLOUD, STORAGE


# ---------------------------------------------------------------- Rechnen (rein, getestet)
def stufe(prozent):
    """ok < 80 % ≤ warn < 90 % ≤ kritisch; None → unbekannt."""
    if prozent is None:
        return "unbekannt"
    if prozent >= KRITISCH:
        return "kritisch"
    if prozent >= WARN:
        return "warn"
    return "ok"


def anteil(teil, ganzes):
    if not ganzes or ganzes <= 0:
        return None
    return round(100.0 * max(0, teil or 0) / ganzes, 1)


def box_werte(sb):
    """Storage-Box-Antwort → belegt/frei/gesamt/Prozent."""
    st = sb.get("stats") or {}
    gesamt = int((sb.get("storage_box_type") or {}).get("size") or 0)
    belegt = int(st.get("size") or 0)
    p = anteil(belegt, gesamt)
    return {"gesamt": gesamt, "belegt": belegt, "frei": max(0, gesamt - belegt) if gesamt else None,
            "daten": int(st.get("size_data") or 0), "snapshots": int(st.get("size_snapshots") or 0),
            "prozent": p, "stufe": stufe(p), "name": sb.get("name") or "",
            "typ": (sb.get("storage_box_type") or {}).get("name") or "", "status": sb.get("status") or ""}


def naechster_monat(jetzt):
    """Erster Tag des Folgemonats (UTC) als ISO-Datum – Hetzner setzt den Traffic je Abrechnungsmonat zurück."""
    j, m = (jetzt.year + 1, 1) if jetzt.month == 12 else (jetzt.year, jetzt.month + 1)
    return f"{j:04d}-{m:02d}-01"


def monat(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")


def traffic_werte(srv, jetzt=None):
    jetzt = jetzt or datetime.now(timezone.utc)
    limit = int(srv.get("included_traffic") or 0)
    raus = int(srv.get("outgoing_traffic") or 0)
    p = anteil(raus, limit)
    return {"verbraucht": raus, "eingehend": int(srv.get("ingoing_traffic") or 0), "limit": limit,
            "prozent": p, "stufe": stufe(p), "ueber": max(0, raus - limit) if limit else 0,
            "zuruecksetzung": naechster_monat(jetzt), "monat": jetzt.strftime("%Y-%m"),
            "name": srv.get("name") or "", "status": srv.get("status") or ""}


def traffic_fuer_jetzt(t, jetzt=None):
    """Wert aus einem früheren Monat → selbst zurücksetzen (Hetzner zählt ab Monatsbeginn neu)."""
    jetzt = jetzt or datetime.now(timezone.utc)
    if not t or t.get("monat") == jetzt.strftime("%Y-%m"):
        return t
    t = dict(t, verbraucht=0, eingehend=0, ueber=0, zurueckgesetzt=True, monat=jetzt.strftime("%Y-%m"),
             zuruecksetzung=naechster_monat(jetzt))
    t["prozent"] = 0.0 if t.get("limit") else None
    t["stufe"] = stufe(t["prozent"])
    return t


# ---------------------------------------------------------------- Hetzner-API
class ApiFehler(Exception):
    def __init__(self, text, code=None):
        super().__init__(text)
        self.text, self.code = text, code


def fehlertext(code):
    return {401: "Hetzner-API: Token ungültig (401)",
            403: "Hetzner-API: Token hat dafür keine Rechte (403)",
            404: "Hetzner-API: nicht gefunden (404) – ID und Typ prüfen",
            429: "Hetzner-API: zu viele Anfragen (429) – später erneut"}.get(
        code, f"Hetzner-API: Störung ({code})" if code and code >= 500 else f"Hetzner-API: unerwartete Antwort ({code})")


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}), _KeineWeiterleitung)


def _holen(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                                               "User-Agent": "command-center"})
    try:
        with _oeffner.open(req, timeout=ZEITLIMIT) as r:
            roh = r.read(MAX_ANTWORT + 1)
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        raise ApiFehler(fehlertext(code), code)
    except (socket.timeout, TimeoutError):
        raise ApiFehler("Hetzner-API: Zeitüberschreitung (keine Antwort in 8 s)")
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
            raise ApiFehler("Hetzner-API: Zeitüberschreitung (keine Antwort in 8 s)")
        raise ApiFehler("Hetzner-API: nicht erreichbar")
    except (OSError, http.client.HTTPException):
        raise ApiFehler("Hetzner-API: nicht erreichbar")
    if len(roh) > MAX_ANTWORT:
        raise ApiFehler("Hetzner-API: Antwort zu groß")
    try:
        return json.loads(roh)
    except ValueError:
        raise ApiFehler("Hetzner-API: ungültige Antwort")


def abfragen(typ, ziel, token, jetzt=None):
    """Eine Abfrage ohne Cache. Rückgabe: dict mit „box“ oder „traffic“; Fehler als ApiFehler."""
    cloud, storage = basen()
    if typ == "storagebox":
        d = _holen(f"{storage}/storage_boxes/{int(ziel)}", token)
        sb = d.get("storage_box") if isinstance(d, dict) else None
        if not isinstance(sb, dict):
            raise ApiFehler("Hetzner-API: ungültige Antwort")
        return {"box": box_werte(sb)}
    if typ == "cloudserver":
        d = _holen(f"{cloud}/servers/{int(ziel)}", token)
        srv = d.get("server") if isinstance(d, dict) else None
        if not isinstance(srv, dict):
            raise ApiFehler("Hetzner-API: ungültige Antwort")
        return {"traffic": traffic_werte(srv, jetzt)}
    raise ApiFehler("Unbekannter Typ")


# ---------------------------------------------------------------- Sonstige Geräte: nur Erreichbarkeit
def erreichbarkeit(ziel, zeitlimit=5):
    """http(s)://… → Statuscode (ohne Weiterleitung, ohne Inhalt); host[:port] → TCP-Verbindung (Standard 443)."""
    start = time.monotonic()
    if ziel.lower().startswith(("http://", "https://")):
        u = urlsplit(ziel)
        host, port = u.hostname, u.port
        _pruefe_aufloesung(host, port or (443 if u.scheme == "https" else 80))
        pfad = (u.path or "/") + ("?" + u.query if u.query else "")
        hinweis = ""
        if u.scheme == "https":
            try:
                c = http.client.HTTPSConnection(host, port, timeout=zeitlimit, context=ssl.create_default_context())
                c.request("GET", pfad, headers={"User-Agent": "command-center", "Connection": "close"})
            except ssl.SSLCertVerificationError:
                c = http.client.HTTPSConnection(host, port, timeout=zeitlimit, context=ssl._create_unverified_context())
                c.request("GET", pfad, headers={"User-Agent": "command-center", "Connection": "close"})
                hinweis = "Zertifikat nicht vertrauenswürdig"
        else:
            c = http.client.HTTPConnection(host, port, timeout=zeitlimit)
            c.request("GET", pfad, headers={"User-Agent": "command-center", "Connection": "close"})
        try:
            status = c.getresponse().status
        finally:
            c.close()
        return {"erreichbar": status < 500, "art": "http", "status": status,
                "ms": round((time.monotonic() - start) * 1000), "hinweis": hinweis}
    if ziel.startswith("["):
        host, _, port = ziel[1:].partition("]")
        port = port.lstrip(":")
    elif ziel.count(":") == 1:
        host, port = ziel.split(":")
    else:
        host, port = ziel, ""
    port = int(port) if port else 443
    _pruefe_aufloesung(host, port)
    with socket.create_connection((host, port), timeout=zeitlimit):
        pass
    return {"erreichbar": True, "art": "tcp", "port": port, "ms": round((time.monotonic() - start) * 1000)}


def _pruefe_aufloesung(host, port):
    """Auch per DNS keine link-local-/Metadaten-Adressen."""
    try:
        for info in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP):
            if geraete.gesperrte_adresse(info[4][0]):
                raise ApiFehler("Adresse gesperrt (link-local/Metadaten)")
    except socket.gaierror:
        raise ApiFehler("Name nicht auflösbar")


# ---------------------------------------------------------------- Ergebnis je Eintrag (mit Cache)
def _rechnen(e, token=None):
    """Ein Eintrag → Anzeige-Daten (Fehler als Text). token: Klartext zum Testen ohne Speichern."""
    out = {"stand": int(time.time())}
    try:
        if e["typ"] == "geraet":
            try:
                out["geraet"] = erreichbarkeit(e["ziel"])
            except ApiFehler as f:
                out["geraet"] = {"erreichbar": False, "fehler": f.text}
            except (OSError, http.client.HTTPException) as f:
                grund = "Zeitüberschreitung" if isinstance(f, (socket.timeout, TimeoutError)) else "keine Verbindung"
                out["geraet"] = {"erreichbar": False, "fehler": grund}
            return out
        tok = token if token is not None else geraete.token_von(e)
        if not tok:
            raise ApiFehler("Kein Token gespeichert")
        out.update(abfragen(e["typ"], e["ziel"], tok))
    except ApiFehler as f:
        out["fehler"] = f.text
        out["code"] = f.code
    except geraete.Fehler as f:
        out["fehler"] = str(f)
    return out


def _schluessel(e):
    return f"speicher:{e['id']}:{e.get('geaendert', 0)}"


def eintrag_daten(e):
    k = _schluessel(e)
    ttl = TTL.get(e.get("typ"), 300)
    w = _sp.holen(k, lambda: _rechnen(e), ttl=ttl, max_alter=ttl)
    # Fehler kürzer merken; Traffic aus einem früheren Monat sofort neu holen
    alt_fehler = (w.get("fehler") or (w.get("geraet") or {}).get("fehler")) and time.time() - w.get("stand", 0) > TTL_FEHLER
    alter_monat = w.get("traffic") and w["traffic"].get("monat") != datetime.now(timezone.utc).strftime("%Y-%m")
    if alt_fehler or alter_monat:
        _sp.ungueltig(f"speicher:{e['id']}:")
        w = _sp.holen(k, lambda: _rechnen(e), ttl=ttl, max_alter=ttl)
    if w.get("traffic"):
        w = dict(w, traffic=traffic_fuer_jetzt(w["traffic"]))
    return w


def ungueltig(eid=None):
    _sp.ungueltig(f"speicher:{eid}:" if eid else "speicher:")


def uebersicht(neu=False):
    """Alle angezeigten Einträge, parallel abgefragt."""
    if neu:
        ungueltig()
    sichtbar = [e for e in geraete.alle() if e.get("anzeigen", True)]

    def eins(e):
        try:
            w = eintrag_daten(e)
        except Exception:
            w = {"fehler": "Abfrage fehlgeschlagen", "stand": int(time.time())}
        return dict(w, id=e["id"], name=e.get("name", ""), typ=e.get("typ", ""), typ_name=geraete.TYPEN.get(e.get("typ"), ""))

    if not sichtbar:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(sichtbar))) as pool:
        return list(pool.map(eins, sichtbar))


def testen(e, token=None):
    """„Verbindung testen“: ohne Cache, ohne Speichern. Rückgabe {ok, text} bzw. {ok: False, fehler}."""
    w = _rechnen(e, token)
    if w.get("fehler"):
        return {"ok": False, "fehler": w["fehler"]}
    if "box" in w:
        b = w["box"]
        groesse = groesse_text(b["gesamt"])
        return {"ok": True, "text": f"OK – Box {b['name'] or e['ziel']}, {groesse}"
                                     + (f", {b['prozent']:.0f} % belegt" if b["prozent"] is not None else "")}
    if "traffic" in w:
        t = w["traffic"]
        return {"ok": True, "text": f"OK – Server {t['name'] or e['ziel']}, Traffic {groesse_text(t['verbraucht'])} von "
                                     f"{groesse_text(t['limit']) if t['limit'] else 'unbegrenzt'}"}
    g = w.get("geraet") or {}
    if g.get("erreichbar"):
        wie = f"HTTP {g['status']}" if g.get("art") == "http" else f"Port {g.get('port')} offen"
        return {"ok": True, "text": f"OK – erreichbar ({wie}, {g.get('ms')} ms)" + (f" – {g['hinweis']}" if g.get("hinweis") else "")}
    return {"ok": False, "fehler": "Nicht erreichbar: " + (g.get("fehler") or (f"HTTP {g.get('status')}" if g.get("status") else "keine Antwort"))}


def groesse_text(b):
    """Dezimal wie Hetzner (1 TB = 10^12 Byte)."""
    b = float(b or 0)
    for einheit, f in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if b >= f:
            w = b / f
            return (f"{w:.0f}" if w >= 100 or abs(w - round(w)) < 0.05 else f"{w:.1f}").replace(".", ",") + " " + einheit
    return f"{b:.0f} B"
