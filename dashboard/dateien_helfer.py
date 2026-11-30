"""Helfer des Datei-Explorers (seit 3.16.0) – läuft NICHT im Command Center, sondern auf dem Host.

dashboard/dateien.py startet ihn mit `python3 -I -S -c <dieser Quelltext> <json>` im Mount-Namensraum des Hosts:
  * Nicht-Superadmins: über `setpriv --reuid/--regid --init-groups --no-new-privs` als DEREN Linux-Benutzer. Damit
    setzt der Kernel die Dateirechte durch – der Helfer kann nur, was der Benutzer auch in seiner eigenen Shell könnte.
  * Superadmins: als root (wie ihr Terminal), aber mit Sperrlisten für Schreiben und Geheimnisse (siehe dateien.py).
Zusätzlich prüft der Helfer jeden Pfad nach `realpath` gegen die Grenze (Home bzw. „/“): Symlinks aus dem Home heraus
werden verweigert, auch wenn der Benutzer das Ziel lesen dürfte.

Ausgabe: erste Zeile JSON (Metadaten oder {"fehler": code}), danach ggf. Rohdaten (Datei-Inhalt, Zip).
Nur Standardbibliothek; läuft mit jedem python3 ab 3.6.
"""
import fnmatch
import json
import os
import shutil
import stat
import sys
import time

P = json.loads(sys.argv[1])
OUT = sys.stdout.buffer
GRENZE = os.path.realpath(P.get("grenze") or "/")
ROOT = os.geteuid() == 0


class Fehler(Exception):
    pass


def kopf(d):
    OUT.write(json.dumps(d, ensure_ascii=False).encode() + b"\n")
    OUT.flush()


def innen(rp):
    return GRENZE == "/" or rp == GRENZE or rp.startswith(GRENZE + "/")


def unter(rp, praefixe):
    return any(rp == p or rp.startswith(p.rstrip("/") + "/") for p in praefixe)


def geheim(rp):
    """Geheimnis-Dateien (nur für root relevant, Liste kommt aus dateien.py)."""
    g = P.get("geheim") or {}
    if unter(rp, g.get("pfade", [])):
        return True
    name = os.path.basename(rp)
    return any(fnmatch.fnmatchcase(name, m) for m in g.get("namen", [])) and not any(
        fnmatch.fnmatchcase(name, m) for m in g.get("ausnahmen", []))


def echt(pfad, muss_geben=True):
    """realpath + Grenzprüfung. Existiert der Pfad nicht: Fehler (muss_geben) bzw. realpath des Elternordners + Name."""
    rp = os.path.realpath(pfad)
    if not innen(rp):
        raise Fehler("ausserhalb")
    if muss_geben and not os.path.lexists(rp):
        raise Fehler("nicht_gefunden")
    return rp


def schreib_pruefen(rp):
    """Superadmin-Schutz auch NACH realpath (Symlink /root/x → /etc)."""
    if P.get("schutz") and (unter(rp, P["schutz"]) or rp.count("/") <= 1 or rp in P.get("homes", [])):
        raise Fehler("geschuetzt")
    if P.get("geheim") and geheim(rp):
        raise Fehler("geheim")


def name_ok(n):
    if not isinstance(n, str) or n in ("", ".", "..") or "/" in n or "\0" in n or len(n.encode()) > 255:
        raise Fehler("ungueltig")
    if any(ord(c) < 32 or ord(c) == 127 for c in n):
        raise Fehler("ungueltig")
    return n


def besitz(uid, gid, cache={}):
    """uid/gid → Namen (pwd/grp sind Standardbibliothek; ohne Treffer die Zahl)."""
    import grp
    import pwd
    k = (uid, gid)
    if k not in cache:
        try:
            u = pwd.getpwuid(uid).pw_name
        except KeyError:
            u = str(uid)
        try:
            g = grp.getgrgid(gid).gr_name
        except KeyError:
            g = str(gid)
        cache[k] = (u, g)
    return cache[k]


def eintrag(name, pfad, st):
    u, g = besitz(st.st_uid, st.st_gid)
    e = {"name": name, "groesse": st.st_size, "zeit": int(st.st_mtime), "rechte": stat.filemode(st.st_mode),
         "besitzer": u, "gruppe": g}
    if stat.S_ISDIR(st.st_mode):
        e["typ"] = "ordner"
    elif stat.S_ISREG(st.st_mode):
        e["typ"] = "datei"
    elif stat.S_ISLNK(st.st_mode):
        e["typ"] = "link"
        try:
            e["ziel"] = os.readlink(pfad)[:1024]
            ziel = os.path.realpath(pfad)
            e["ziel_innen"] = innen(ziel)
            zs = os.stat(pfad)
            e["ziel_typ"] = "ordner" if stat.S_ISDIR(zs.st_mode) else "datei" if stat.S_ISREG(zs.st_mode) else "andere"
        except OSError:
            e["ziel_typ"] = "kaputt"
    else:
        e["typ"] = "andere"
    return e


# ---------------------------------------------------------------- Operationen
def liste():
    rp = echt(P["pfad"])
    if not os.path.isdir(rp):
        raise Fehler("kein_ordner")
    max_n = int(P.get("max", 5000))
    out, gekuerzt = [], False
    with os.scandir(rp) as it:
        for d in it:
            if len(out) >= max_n:
                gekuerzt = True
                break
            try:
                out.append(eintrag(d.name, d.path, d.stat(follow_symlinks=False)))
            except OSError:
                out.append({"name": d.name, "typ": "andere", "groesse": 0, "zeit": 0, "rechte": "?", "besitzer": "?", "gruppe": "?"})
    st = os.stat(rp)
    u, g = besitz(st.st_uid, st.st_gid)
    kopf({"pfad": rp, "eintraege": out, "gekuerzt": gekuerzt, "schreibbar": os.access(rp, os.W_OK),
          "ordner": {"besitzer": u, "gruppe": g, "rechte": stat.filemode(st.st_mode), "zeit": int(st.st_mtime)}})


def _oeffnen(rp):
    """Reguläre Datei öffnen, ohne Symlink am Ende zu folgen und ohne an FIFOs/Geräten zu hängen."""
    try:
        fd = os.open(rp, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except PermissionError:
        raise Fehler("verweigert")
    except OSError:
        raise Fehler("nicht_gefunden")
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise Fehler("keine_datei")
    return fd, st


def lesen():
    rp = echt(P["pfad"])
    if P.get("geheim") and geheim(rp):
        raise Fehler("geheim")
    if P.get("gesperrt_lesen") and unter(rp, P["gesperrt_lesen"]):
        raise Fehler("geheim")
    fd, st = _oeffnen(rp)
    grenze = P.get("max")
    if P.get("nur_bis") and st.st_size > P["nur_bis"]:
        os.close(fd)
        raise Fehler("zu_gross")
    rest = st.st_size if grenze is None else min(st.st_size, int(grenze))
    kopf({"name": os.path.basename(rp), "groesse": st.st_size, "liefert": rest, "zeit": int(st.st_mtime)})
    with os.fdopen(fd, "rb") as f:
        while rest > 0:
            b = f.read(min(1 << 16, rest))
            if not b:
                break
            OUT.write(b)
            rest -= len(b)
    OUT.flush()


def zip_():
    import time
    import zipfile
    rp = echt(P["pfad"])
    if not os.path.isdir(rp):
        raise Fehler("kein_ordner")
    max_b, max_n = int(P["max_bytes"]), int(P["max_dateien"])
    dateien, summe, ausgelassen = [], 0, 0
    for wurzel, ordner, namen in os.walk(rp, followlinks=False):
        if P.get("gesperrt_lesen") and unter(wurzel, P["gesperrt_lesen"]):
            ordner[:] = []
            continue
        for n in namen:
            p = os.path.join(wurzel, n)
            try:
                st = os.lstat(p)
            except OSError:
                ausgelassen += 1
                continue
            if not stat.S_ISREG(st.st_mode) or (P.get("geheim") and geheim(p)):
                ausgelassen += 1          # Symlinks, Geräte, FIFOs, Geheimnisse
                continue
            dateien.append((p, st.st_size))
            summe += st.st_size
            if summe > max_b or len(dateien) > max_n:
                raise Fehler("zu_gross")
    kopf({"name": os.path.basename(rp) or "root", "dateien": len(dateien), "groesse": summe, "ausgelassen": ausgelassen})

    class Strom:          # zipfile braucht write/flush/tell – ohne seek (Datenbeschreiber-Modus)
        def __init__(self):
            self.n = 0

        def write(self, b):
            OUT.write(b)
            self.n += len(b)
            return len(b)

        def tell(self):
            return self.n

        def flush(self):
            OUT.flush()

    with zipfile.ZipFile(Strom(), "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for p, _ in dateien:
            try:
                fd, st = _oeffnen(p)
            except Fehler:
                continue
            arc = os.path.relpath(p, rp)
            info = zipfile.ZipInfo(arc, time.localtime(max(st.st_mtime, 315532800))[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (st.st_mode & 0o777) << 16
            with os.fdopen(fd, "rb") as f, z.open(info, "w", force_zip64=st.st_size > 2 ** 31) as ziel:
                shutil.copyfileobj(f, ziel, 1 << 16)
    OUT.flush()


def _eltern_besitz(neu, eltern):
    """root legt an → gleicher Besitzer wie der Ordner (sonst gehören Dateien in fremden Homes root)."""
    if ROOT:
        st = os.stat(eltern)
        try:
            os.chown(neu, st.st_uid, st.st_gid, follow_symlinks=False)
        except OSError:
            pass


def ordner():
    eltern = echt(P["pfad"])
    if not os.path.isdir(eltern):
        raise Fehler("kein_ordner")
    neu = os.path.join(eltern, name_ok(P["name"]))
    schreib_pruefen(neu)
    try:
        os.mkdir(neu, 0o755)
    except FileExistsError:
        raise Fehler("existiert")
    except PermissionError:
        raise Fehler("verweigert")
    _eltern_besitz(neu, eltern)
    kopf({"ok": True, "pfad": neu})


def umbenennen():
    alt = os.path.join(echt(os.path.dirname(P["pfad"])), os.path.basename(P["pfad"]))   # Link selbst, nicht sein Ziel
    if not os.path.lexists(alt):
        raise Fehler("nicht_gefunden")
    if alt == GRENZE:
        raise Fehler("geschuetzt")
    schreib_pruefen(alt)
    neu = os.path.join(os.path.dirname(alt), name_ok(P["name"]))
    schreib_pruefen(neu)
    if os.path.lexists(neu):
        raise Fehler("existiert")
    try:
        os.rename(alt, neu)
    except PermissionError:
        raise Fehler("verweigert")
    kopf({"ok": True, "pfad": neu})


def loeschen():
    ziel = os.path.join(echt(os.path.dirname(P["pfad"])), os.path.basename(P["pfad"]))
    if not os.path.lexists(ziel):
        raise Fehler("nicht_gefunden")
    if ziel == GRENZE or os.path.basename(ziel) in ("", ".", ".."):
        raise Fehler("geschuetzt")
    schreib_pruefen(ziel)
    st = os.lstat(ziel)
    try:
        if stat.S_ISDIR(st.st_mode):
            fehler = []
            merk = {"onexc" if sys.version_info >= (3, 12) else "onerror": lambda f, p, e: fehler.append(p)}
            shutil.rmtree(ziel, **merk)          # folgt keinen Symlinks (fd-basiert)
            if fehler:
                kopf({"ok": False, "fehler": "teilweise", "anzahl": len(fehler)})
                return
        else:
            os.unlink(ziel)
    except PermissionError:
        raise Fehler("verweigert")
    kopf({"ok": True})


def hochladen():
    import secrets
    eltern = echt(P["pfad"])
    if not os.path.isdir(eltern):
        raise Fehler("kein_ordner")
    neu = os.path.join(eltern, name_ok(P["name"]))
    schreib_pruefen(neu)
    if os.path.lexists(neu):
        raise Fehler("existiert")
    tmp = os.path.join(eltern, ".cc-hochladen-" + secrets.token_hex(6))
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except PermissionError:
        raise Fehler("verweigert")
    rest, ein = int(P["groesse"]), sys.stdin.buffer
    try:
        with os.fdopen(fd, "wb") as f:
            while rest > 0:
                b = ein.read(min(1 << 16, rest))
                if not b:
                    break
                f.write(b)
                rest -= len(b)
        if rest:
            raise Fehler("abgebrochen")
        _eltern_besitz(tmp, eltern)
        try:
            os.link(tmp, neu)              # atomar und ohne Überschreiben
        except FileExistsError:
            raise Fehler("existiert")
        except OSError:
            if os.path.lexists(neu):
                raise Fehler("existiert")
            os.rename(tmp, neu)            # Dateisysteme ohne harte Links
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
    kopf({"ok": True, "pfad": neu})


def groessen():
    """Belegter Platz (wie `du`: Blöcke × 512, harte Links nur einmal, Symlinks nicht folgen) für den Ordner und jeden
    direkten Unterordner. Zeitlimit `frist` Sekunden – danach Teilergebnis mit fertig=False."""
    rp = echt(P["pfad"])
    if not os.path.isdir(rp):
        raise Fehler("kein_ordner")
    ende = time.monotonic() + min(float(P.get("frist", 25)), 60)
    gesehen, n, unlesbar = set(), [0], [0]

    def belegt(st):
        if st.st_nlink > 1 and not stat.S_ISDIR(st.st_mode):
            k = (st.st_dev, st.st_ino)
            if k in gesehen:
                return 0
            gesehen.add(k)
        return getattr(st, "st_blocks", 0) * 512 if hasattr(st, "st_blocks") else st.st_size

    def baum(start):
        summe, stapel = 0, [start]
        while stapel:
            d = stapel.pop()
            try:
                it = os.scandir(d)
            except OSError:
                unlesbar[0] += 1
                continue
            with it:
                for e in it:
                    n[0] += 1
                    if n[0] % 2000 == 0 and time.monotonic() > ende:
                        raise TimeoutError
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    summe += belegt(st)
                    if stat.S_ISDIR(st.st_mode):
                        stapel.append(e.path)
        return summe

    ergebnis, gesamt, fertig = {}, belegt(os.stat(rp)), True
    try:
        with os.scandir(rp) as it:
            eintraege = list(it)
        for e in eintraege:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            g = belegt(st)
            if stat.S_ISDIR(st.st_mode):
                g += baum(e.path)
                ergebnis[e.name] = g
            gesamt += g
    except TimeoutError:
        fertig = False
    kopf({"pfad": rp, "groessen": ergebnis, "gesamt": gesamt, "fertig": fertig, "unlesbar": unlesbar[0]})


OPS = {"liste": liste, "lesen": lesen, "zip": zip_, "ordner": ordner, "umbenennen": umbenennen, "loeschen": loeschen,
       "hochladen": hochladen, "groessen": groessen}

try:
    os.umask(0o022)
    OPS[P["op"]]()
except Fehler as e:
    kopf({"fehler": str(e)})
    sys.exit(2)
except PermissionError:
    kopf({"fehler": "verweigert"})
    sys.exit(2)
except FileNotFoundError:
    kopf({"fehler": "nicht_gefunden"})
    sys.exit(2)
except BrokenPipeError:
    sys.exit(3)
except OSError as e:
    kopf({"fehler": "os", "errno": e.errno})
    sys.exit(2)
