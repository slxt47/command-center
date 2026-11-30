"""Geräte, Storage Boxes und Cloud-Server (seit 3.17.0) – Liste für das Widget „Speicher & Traffic“.

Verwaltet in den Einstellungen (Recht „geraete.verwalten“, Standard nur Superadmins). Speicher: /data/geraete.json
(0600, atomar). Zugangs-Tokens liegen dort NUR verschlüsselt: AES-256-GCM, Schlüssel in /data/geraete.key (32 Byte,
0600, entsteht beim ersten Gebrauch), Eintrags-ID als zusätzliche Authentisierung (ein Token lässt sich nicht in einen
anderen Eintrag kopieren). Zurück an den Browser geht nur „••••1234“ (letzte vier Zeichen), nie der Token.

Typen:
    storagebox   Hetzner Storage Box – ziel = numerische ID, Token nötig (api.hetzner.com)
    cloudserver  Hetzner Cloud-Server – ziel = numerische ID, Token nötig (api.hetzner.cloud)
    geraet       sonstiges Gerät – ziel = Host[:Port] oder http(s)-Adresse; nur Erreichbarkeit, kein Token
"""
import base64
import ipaddress
import json
import os
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

DATEI = os.environ.get("DASH_GERAETE", "/data/geraete.json")
SCHLUESSEL_DATEI = os.environ.get("DASH_GERAETE_SCHLUESSEL", "/data/geraete.key")
TYPEN = {"storagebox": "Hetzner Storage Box", "cloudserver": "Hetzner Cloud-Server", "geraet": "Sonstiges Gerät"}
HETZNER = ("storagebox", "cloudserver")
MAX_EINTRAEGE = 50
_lock = threading.Lock()


class Fehler(Exception):
    """Eingabe- oder Speicherfehler mit deutschem Text für die Oberfläche."""


# ---------------------------------------------------------------- Verschlüsselung
def _schluessel():
    """32-Byte-Schlüssel lesen; fehlt er, einmalig anlegen (O_EXCL, 0600)."""
    try:
        with open(SCHLUESSEL_DATEI, "rb") as f:
            k = f.read()
    except FileNotFoundError:
        k = secrets.token_bytes(32)
        try:
            fd = os.open(SCHLUESSEL_DATEI, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(k)
        except FileExistsError:            # gleichzeitig von einem anderen Thread angelegt
            with open(SCHLUESSEL_DATEI, "rb") as f:
                k = f.read()
    if len(k) != 32:
        raise Fehler("Schlüsseldatei für Zugangsdaten ist beschädigt")
    return k


def _aesgcm():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:                    # Image ohne python3-cryptography
        raise Fehler("Verschlüsselung nicht verfügbar (Python-Paket „cryptography“ fehlt)")
    return AESGCM(_schluessel())


def verschluesseln(klartext, eid):
    nonce = secrets.token_bytes(12)
    ct = _aesgcm().encrypt(nonce, klartext.encode(), b"cc-geraete:" + eid.encode())
    return "v1:" + base64.b64encode(nonce + ct).decode()


def entschluesseln(wert, eid):
    """Klartext oder Fehler (falscher Schlüssel, manipuliert, falscher Eintrag)."""
    if not isinstance(wert, str) or not wert.startswith("v1:"):
        raise Fehler("Gespeicherter Token hat ein unbekanntes Format")
    try:
        roh = base64.b64decode(wert[3:], validate=True)
        return _aesgcm().decrypt(roh[:12], roh[12:], b"cc-geraete:" + eid.encode()).decode()
    except Fehler:
        raise
    except Exception:
        raise Fehler("Gespeicherter Token lässt sich nicht entschlüsseln (Schlüsseldatei geändert?) – bitte neu eintragen")


def maske(ende):
    return "••••" + ende if ende else ""


# ---------------------------------------------------------------- Prüfen
_NAME_RE = re.compile(r"^[^\x00-\x1f\x7f<>]{1,40}$")
_ID_RE = re.compile(r"^[0-9]{1,12}$")
_HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-.]{20,256}$")
_EID_RE = re.compile(r"^g[0-9a-f]{12}$")


def gesperrte_adresse(ip):
    """Link-local (u. a. Cloud-Metadaten 169.254.169.254) und unspezifizierte Adressen – nie abfragen."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    return a.is_link_local or a.is_unspecified or a.is_multicast


def ziel_pruefen(typ, ziel):
    """Normalisiertes Ziel oder Fehler."""
    ziel = (ziel or "").strip()
    if typ in HETZNER:
        if not _ID_RE.match(ziel) or int(ziel) == 0:
            raise Fehler("Die Hetzner-ID besteht nur aus Ziffern (z. B. 123456) – zu finden in der Hetzner Console")
        return str(int(ziel))
    # sonstiges Gerät: http(s)://host[:port][/pfad] oder host[:port]
    if len(ziel) > 300:
        raise Fehler("Adresse zu lang")
    if re.match(r"^https?://", ziel, re.I):
        try:
            u = urlsplit(ziel)
            host, port = u.hostname or "", u.port
        except ValueError:
            raise Fehler("Ungültige Adresse")
        if u.username or u.password:
            raise Fehler("Zugangsdaten gehören nicht in die Adresse")
        if re.search(r"[\s\x00-\x1f]", ziel):
            raise Fehler("Ungültige Adresse")
    else:
        m = re.match(r"^\[([0-9a-fA-F:.]+)\](?::(\d{1,5}))?$", ziel) or re.match(r"^([^:\s]+)(?::(\d{1,5}))?$", ziel)
        if not m:
            try:
                ipaddress.IPv6Address(ziel)
                m = re.match(r"^(.*)()$", ziel)
            except ValueError:
                raise Fehler("Host als Name, IP oder Name:Port angeben (z. B. nas.local:443) – oder eine http(s)-Adresse")
        host, port = m.group(1), int(m.group(2)) if m.group(2) else None
    if port is not None and not 1 <= port <= 65535:
        raise Fehler("Port muss zwischen 1 und 65535 liegen")
    try:
        ipaddress.ip_address(host)
        ist_ip = True
    except ValueError:
        ist_ip = False
    if not ist_ip and not _HOST_RE.match(host):
        raise Fehler("Ungültiger Hostname")
    if gesperrte_adresse(host):
        raise Fehler("Diese Adresse ist gesperrt (link-local/Metadaten)")
    return ziel


def token_pruefen(token):
    t = (token or "").strip()
    t = re.sub(r"^(authorization:\s*)?bearer\s+", "", t, flags=re.I).strip()   # eingefügte Kopfzeile erlauben
    if not _TOKEN_RE.match(t):
        raise Fehler("Token sieht nicht gültig aus (20–256 Zeichen, nur Buchstaben, Ziffern, - _ .)")
    return t


def eingabe_pruefen(d, alt=None):
    """Formular → (felder, neuer_token oder None). alt = gespeicherter Eintrag beim Bearbeiten."""
    name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()
    if not _NAME_RE.match(name):
        raise Fehler("Name: 1–40 Zeichen, keine spitzen Klammern")
    typ = str(d.get("typ") or "")
    if typ not in TYPEN:
        raise Fehler("Unbekannter Typ")
    ziel = ziel_pruefen(typ, str(d.get("ziel") or ""))
    roh = str(d.get("token") or "")
    token = None
    if typ in HETZNER:
        if roh.strip():
            token = token_pruefen(roh)
        elif not (alt and alt.get("typ") in HETZNER and alt.get("token")):
            raise Fehler("Für Hetzner-Einträge ist ein API-Token nötig")
    return {"name": name, "typ": typ, "ziel": ziel, "anzeigen": bool(d.get("anzeigen", True))}, token


# ---------------------------------------------------------------- Speicher
def _laden():
    try:
        with open(DATEI) as f:
            d = json.load(f)
        liste = d.get("geraete") if isinstance(d, dict) else None
        return [e for e in (liste or []) if isinstance(e, dict) and _EID_RE.match(str(e.get("id", "")))]
    except (OSError, ValueError):
        return []


def _speichern(liste):
    tmp = DATEI + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"version": 1, "geraete": liste}, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, DATEI)


def oeffentlich(e):
    """Eintrag für den Browser – ohne Token."""
    return {"id": e["id"], "name": e.get("name", ""), "typ": e.get("typ", ""), "typ_name": TYPEN.get(e.get("typ"), ""),
            "ziel": e.get("ziel", ""), "anzeigen": bool(e.get("anzeigen", True)), "token_gesetzt": bool(e.get("token")),
            "token_maske": maske(e.get("token_ende", "")) if e.get("token") else "",
            "angelegt": e.get("angelegt"), "geaendert": e.get("geaendert")}


def alle():
    with _lock:
        return _laden()


def liste():
    return [oeffentlich(e) for e in alle()]


def finden(eid):
    return next((e for e in alle() if e["id"] == eid), None)


def token_von(e):
    """Klartext-Token eines gespeicherten Eintrags (nur serverseitig benutzen!) oder None."""
    if not e or not e.get("token"):
        return None
    return entschluesseln(e["token"], e["id"])


def neue_id():
    return "g" + secrets.token_hex(6)


def speichern(d, eid=None):
    """Anlegen (eid None) oder ändern. Rückgabe: gespeicherter Eintrag (intern, mit verschlüsseltem Token)."""
    with _lock:
        alle_ = _laden()
        alt = None
        if eid:
            if not _EID_RE.match(eid):
                raise Fehler("Ungültige Kennung")
            alt = next((e for e in alle_ if e["id"] == eid), None)
            if not alt:
                raise Fehler("Eintrag nicht gefunden")
        elif len(alle_) >= MAX_EINTRAEGE:
            raise Fehler(f"Höchstens {MAX_EINTRAEGE} Einträge")
        felder, token = eingabe_pruefen(d, alt)
        jetzt = int(time.time())
        e = dict(alt) if alt else {"id": neue_id(), "angelegt": jetzt}
        e.update(felder)
        e["geaendert"] = jetzt
        if felder["typ"] not in HETZNER:
            e.pop("token", None)
            e.pop("token_ende", None)
        elif token:
            e["token"] = verschluesseln(token, e["id"])
            e["token_ende"] = token[-4:]
        if alt:
            alle_ = [e if x["id"] == eid else x for x in alle_]
        else:
            alle_.append(e)
        _speichern(alle_)
        return e


def loeschen(eid):
    with _lock:
        alle_ = _laden()
        neu = [e for e in alle_ if e["id"] != eid]
        if len(neu) == len(alle_):
            raise Fehler("Eintrag nicht gefunden")
        _speichern(neu)
