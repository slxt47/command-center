// Speicher & Traffic (seit 3.17.0) – Widget der Übersicht + Karte „Geräte & Speicher“ in den Einstellungen.
// Server: dashboard/speicher.py (Hetzner-Abfragen, 5 min Cache) und dashboard/geraete.py (Einträge, Tokens AES-GCM).
// Tokens kommen nie in den Browser zurück – nur „••••1234“. Alles als Text/Attribut gesetzt (esc), nie fremdes HTML.
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const darf = (r) => (typeof hatRecht === 'function' ? hatRecht(r) : false);
  const T = (x) => (window.CC_I18N ? window.CC_I18N.t(x) : x);
  const ALLE_5_MIN = 5 * 60 * 1000;
  const st = { geladen: 0, laeuft: false, timer: null, geraete: [], bearbeiten: null, verdrahtet: false };

  // Dezimal wie Hetzner (1 TB = 10^12 Byte)
  function groesse(b) {
    b = Number(b || 0);
    for (const [e, f] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
      if (b >= f) {
        const w = b / f;
        return (w >= 100 || Math.abs(w - Math.round(w)) < 0.05 ? Math.round(w).toString() : w.toFixed(1)).replace('.', ',') + ' ' + e;
      }
    }
    return Math.round(b) + ' B';
  }
  const prozentText = (p) => (p == null ? '–' : (p >= 10 || Number.isInteger(p) ? Math.round(p) : p.toFixed(1)).toString().replace('.', ','));
  const datum = (iso) => { const [j, m, t] = String(iso || '').split('-'); return t ? `${t}.${m}.${j}` : '–'; };
  const uhr = (t) => new Date(t * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  const BALKEN = { ok: '', warn: 'warn', kritisch: 'danger', unbekannt: '' };
  const PILLE = { ok: 'gut', warn: 'warn', kritisch: 'schlecht', unbekannt: 'neutral' };
  const PLATZ = { ok: 'Genug Platz', warn: 'Wird knapp', kritisch: 'Fast voll', unbekannt: 'Größe unbekannt' };
  const VERKEHR = { ok: 'Im Rahmen', warn: 'Wird knapp', kritisch: 'Fast aufgebraucht', unbekannt: 'Kein Limit' };

  const SYMBOL = {
    storagebox: '<path d="M3 7h18v4H3zM3 13h18v4H3z"/><circle cx="7" cy="9" r=".6"/><circle cx="7" cy="15" r=".6"/>',
    cloudserver: '<path d="M7 18a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 10a4 4 0 0 1 0 8z"/><path d="M12 11v5M9.5 13.5 12 16l2.5-2.5"/>',
    geraet: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  };
  const symbol = (typ) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${SYMBOL[typ] || SYMBOL.geraet}</svg>`;

  function balken(name, p, stufe, text) {
    const w = Math.max(0, Math.min(100, p || 0));
    return `<div class="progress-track sp-balken" role="progressbar" aria-label="${esc(name)}" aria-valuemin="0" aria-valuemax="100"
      aria-valuenow="${Math.round(w)}" aria-valuetext="${esc(text)}"><div class="progress-fill ${BALKEN[stufe] || ''}" style="width:${w}%"></div></div>`;
  }

  // ---------------------------------------------------------------- Widget (Übersicht)
  function kachel(e) {
    const kopf = `<div class="sp-kopf">${symbol(e.typ)}<b class="sp-name">${esc(e.name)}</b><span class="sp-typ">${esc(T(e.typ_name))}</span></div>`;
    const fuss = e.stand ? `<div class="sp-fuss">${esc(T('Stand'))} ${esc(uhr(e.stand))}</div>` : '';
    if (e.fehler) {
      const link = darf('geraete.verwalten') ? `<button type="button" class="sp-link" data-sp-bearbeiten="${esc(e.id)}">${esc(T('Eintrag prüfen'))}</button>` : '';
      return `<article class="sp-eintrag" data-stufe="fehler">${kopf}
        <div class="sp-zeile"><span class="pille schlecht">${esc(T('Fehler'))}</span></div>
        <p class="sp-fehler" role="status">${esc(T(e.fehler))}</p>${link}${fuss}</article>`;
    }
    if (e.box) {
      const b = e.box, s = b.stufe;
      const text = b.prozent == null ? T('Größe unbekannt')
        : T(`${prozentText(b.prozent)} % belegt, ${groesse(b.belegt)} von ${groesse(b.gesamt)}`);
      return `<article class="sp-eintrag" data-stufe="${esc(s)}">${kopf}
        <div class="sp-zeile"><span class="sp-wert">${prozentText(b.prozent)}<small>%</small></span><span class="pille ${PILLE[s]}">${esc(T(PLATZ[s]))}</span></div>
        ${balken(e.name + ': ' + T('Speicher belegt'), b.prozent, s, text)}
        <div class="sp-unter"><b>${groesse(b.belegt)}</b> ${esc(T('belegt'))} · <b>${b.frei == null ? '–' : groesse(b.frei)}</b> ${esc(T('frei'))} · ${groesse(b.gesamt)} ${esc(T('gesamt'))}</div>
        ${b.snapshots ? `<div class="sp-unter leise">${esc(T('davon Snapshots'))} ${groesse(b.snapshots)}</div>` : ''}
        <div class="sp-unter leise">${esc(T('Traffic: unbegrenzt / von Hetzner nicht gemeldet'))}</div>${fuss}</article>`;
    }
    if (e.traffic) {
      const t = e.traffic, s = t.limit ? t.stufe : 'unbekannt';
      const text = T(t.limit ? `${prozentText(t.prozent)} % des Inklusiv-Traffics, ${groesse(t.verbraucht)} von ${groesse(t.limit)}`
        : `${groesse(t.verbraucht)} ausgehend, kein Limit`);
      return `<article class="sp-eintrag" data-stufe="${esc(s)}">${kopf}
        <div class="sp-zeile"><span class="sp-wert">${t.limit ? prozentText(t.prozent) + '<small>%</small>' : esc(groesse(t.verbraucht))}</span><span class="pille ${PILLE[s]}">${esc(T(t.ueber ? 'Über dem Inklusiv-Traffic' : VERKEHR[s]))}</span></div>
        ${t.limit ? balken(e.name + ': ' + T('Traffic diesen Monat'), t.prozent, s, text) : ''}
        <div class="sp-unter"><b>${groesse(t.verbraucht)}</b> ${esc(T('von'))} ${t.limit ? groesse(t.limit) : esc(T('unbegrenzt'))} ${esc(T('ausgehend diesen Monat'))}</div>
        <div class="sp-unter leise">↓ ${groesse(t.eingehend)} ${esc(T('eingehend (kostenlos)'))} · ${esc(T('wird zurückgesetzt am'))} ${datum(t.zuruecksetzung)}</div>
        ${t.zurueckgesetzt ? `<div class="sp-unter leise">${esc(T('Neuer Abrechnungsmonat – Wert wird aktualisiert'))}</div>` : ''}${fuss}</article>`;
    }
    const g = e.geraet || {};
    const wie = g.erreichbar ? (g.art === 'http' ? `HTTP ${g.status}` : `Port ${g.port}`) + ` · ${g.ms} ms` : (g.fehler || (g.status ? `HTTP ${g.status}` : ''));
    return `<article class="sp-eintrag" data-stufe="${g.erreichbar ? 'ok' : 'fehler'}">${kopf}
      <div class="sp-zeile"><span class="pille ${g.erreichbar ? 'gut' : 'schlecht'}">${esc(T(g.erreichbar ? 'erreichbar' : 'nicht erreichbar'))}</span></div>
      <div class="sp-unter">${esc(T(wie))}</div>${g.hinweis ? `<div class="sp-unter leise">${esc(T(g.hinweis))}</div>` : ''}
      <div class="sp-unter leise">${esc(T('Speicher und Traffic: nicht abfragbar (nur Erreichbarkeit)'))}</div>${fuss}</article>`;
  }

  function leer(d) {
    const knopf = d.verwalten ? `<button type="button" class="btn btn-primary btn-sm" data-sp-hinzu>${esc(T('Geräte hinzufügen'))}</button>` : '';
    return `<div class="sp-leer">${symbol('storagebox')}<div><b>${esc(T('Noch keine Storage Boxes oder Server eingetragen.'))}</b>
      <p>${esc(T(d.verwalten ? 'Trage Hetzner Storage Boxes, Cloud-Server oder eigene Geräte ein – dann siehst du hier Belegung und Traffic.'
        : 'Ein Administrator kann hier Storage Boxes und Server eintragen.'))}</p>${knopf}</div></div>`;
  }

  async function laden(neu) {
    if (!window._userName) return;            // Rechte noch nicht bekannt (/api/me) – speicherStart() kommt danach
    const karte = $('sp-karte');
    if (!karte || !darf('speicher')) { if (karte) karte.hidden = true; return; }
    karte.hidden = false;
    if (st.laeuft) return;
    st.laeuft = true;
    const knopf = $('sp-neu');
    if (knopf) knopf.setAttribute('aria-busy', 'true');
    try {
      const d = await api('/api/speicher' + (neu ? '?neu=1' : ''));
      const liste = $('sp-liste');
      if (!d || d.error) {
        liste.innerHTML = `<p class="sp-fehler" role="status">${esc(T((d && d.error) || 'Speicher & Traffic nicht abrufbar'))}</p>`;
        return;
      }
      st.geladen = Date.now();
      const e = d.eintraege || [];
      liste.classList.toggle('sp-raster', e.length > 0);
      liste.innerHTML = e.length ? e.map(kachel).join('') : leer(d);
      const n = e.filter((x) => x.fehler || (x.box && x.box.stufe === 'kritisch') || (x.traffic && x.traffic.stufe === 'kritisch')).length;
      $('sp-stand').textContent = e.length ? (n ? `${n} ${T(n === 1 ? 'braucht Aufmerksamkeit' : 'brauchen Aufmerksamkeit')}` : `${e.length} ${T(e.length === 1 ? 'Eintrag' : 'Einträge')}`) : '';
      if (knopf) knopf.hidden = !e.length;
    } finally {
      st.laeuft = false;
      if (knopf) knopf.removeAttribute('aria-busy');
    }
  }

  function zuGeraeten(eid) {
    if (typeof showPage === 'function') showPage('settings');
    setTimeout(async () => {
      await geraeteLaden();
      const karte = $('set-geraete-karte');
      if (!karte) return;
      karte.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
      const x = eid && st.geraete.find((g) => g.id === eid);
      if (x) formFuellen(x);
      $('gr-name').focus({ preventScroll: true });
    }, 60);
  }

  function verdrahten() {
    if (st.verdrahtet) return;
    st.verdrahtet = true;
    $('sp-neu')?.addEventListener('click', () => laden(true));
    $('sp-liste')?.addEventListener('click', (ev) => {
      if (ev.target.closest('[data-sp-hinzu]')) zuGeraeten();
      const b = ev.target.closest('[data-sp-bearbeiten]');
      if (b) zuGeraeten(b.dataset.spBearbeiten);
    });
    // alle 5 Minuten, solange die Übersicht offen und sichtbar ist (Server-Cache: ebenfalls 5 min)
    st.timer = setInterval(() => {
      if (document.hidden || (typeof currentPage !== 'undefined' && currentPage !== 'dashboard')) return;
      if (Date.now() - st.geladen >= ALLE_5_MIN - 1000) laden();
    }, 30000);
    const f = $('gr-form');
    if (f) {
      f.addEventListener('submit', (ev) => { ev.preventDefault(); speichern(); });
      $('gr-typ').addEventListener('change', typAnpassen);
      $('gr-testen').addEventListener('click', testen);
      $('gr-abbrechen').addEventListener('click', () => formLeeren());
      $('gr-liste').addEventListener('click', (ev) => {
        const k = ev.target.closest('button[data-aktion]'); if (!k) return;
        const g = st.geraete.find((x) => x.id === k.dataset.id); if (!g) return;
        if (k.dataset.aktion === 'bearbeiten') { formFuellen(g); $('gr-name').focus(); }
        else entfernen(g);
      });
    }
  }

  // ---------------------------------------------------------------- Einstellungen: Geräte & Speicher
  const ZIEL = {
    storagebox: ['Storage-Box-ID', 'z. B. 123456', 'Hetzner Console → Storage Boxes → Box öffnen: die Zahl in der Adresse bzw. „ID“.'],
    cloudserver: ['Server-ID', 'z. B. 51234567', 'Hetzner Console → Projekt → Server: die Zahl in der Adresse.'],
    geraet: ['Host oder Adresse', 'z. B. nas.local:443 oder https://router.local', 'Name/IP mit optionalem Port (Standard 443) prüft eine TCP-Verbindung, eine http(s)-Adresse den HTTP-Status.'],
  };

  function typAnpassen() {
    const typ = $('gr-typ').value, z = ZIEL[typ] || ZIEL.geraet;
    $('gr-ziel-label').textContent = T(z[0]);
    $('gr-ziel').placeholder = T(z[1]);
    $('gr-ziel').inputMode = typ === 'geraet' ? 'url' : 'numeric';
    $('gr-ziel-hilfe').textContent = T(z[2]);
    $('gr-token-feld').hidden = typ === 'geraet';
    tokenZustand();
  }

  function tokenZustand() {
    const g = st.bearbeiten && st.geraete.find((x) => x.id === st.bearbeiten);
    const hat = g && g.token_gesetzt && g.typ !== 'geraet';
    $('gr-token-zustand').textContent = hat ? `${T('gespeichert:')} ${g.token_maske}` : '';
    $('gr-token').placeholder = T(hat ? 'leer lassen = unverändert' : 'Hetzner-API-Token einfügen');
  }

  function formLeeren() {
    st.bearbeiten = null;
    $('gr-form').reset();
    $('gr-anzeigen').checked = true;
    $('gr-titel').textContent = T('Neuen Eintrag hinzufügen');
    $('gr-speichern').textContent = T('Hinzufügen');
    $('gr-abbrechen').hidden = true;
    $('gr-err').textContent = '';
    $('gr-test').textContent = ''; $('gr-test').className = 'gr-test';
    typAnpassen();
  }

  function formFuellen(g) {
    st.bearbeiten = g.id;
    $('gr-name').value = g.name;
    $('gr-typ').value = g.typ;
    $('gr-ziel').value = g.ziel;
    $('gr-token').value = '';
    $('gr-anzeigen').checked = !!g.anzeigen;
    $('gr-titel').textContent = `${T('Bearbeiten:')} ${g.name}`;
    $('gr-speichern').textContent = T('Speichern');
    $('gr-abbrechen').hidden = false;
    $('gr-err').textContent = '';
    $('gr-test').textContent = ''; $('gr-test').className = 'gr-test';
    typAnpassen();
  }

  function formDaten() {
    return { id: st.bearbeiten || undefined, name: $('gr-name').value.trim(), typ: $('gr-typ').value,
      ziel: $('gr-ziel').value.trim(), token: $('gr-typ').value === 'geraet' ? '' : $('gr-token').value, anzeigen: $('gr-anzeigen').checked };
  }

  // Vorab im Browser (der Server prüft trotzdem alles selbst)
  function vorpruefen(d) {
    if (!d.name || d.name.length > 40) return 'Name: 1–40 Zeichen';
    if (d.typ !== 'geraet' && !/^[0-9]{1,12}$/.test(d.ziel)) return 'Die Hetzner-ID besteht nur aus Ziffern (z. B. 123456) – zu finden in der Hetzner Console';
    if (d.typ === 'geraet' && !d.ziel) return 'Host oder Adresse fehlt';
    if (d.typ !== 'geraet' && !d.token && !(st.bearbeiten && st.geraete.find((x) => x.id === st.bearbeiten && x.token_gesetzt))) return 'Für Hetzner-Einträge ist ein API-Token nötig';
    return '';
  }

  function testAnzeigen(t, name = '') {
    const el = $('gr-test');
    el.className = 'gr-test ' + (t.ok ? 'ok' : 'fehler');
    el.textContent = (t.ok ? '✓ ' : '✕ ') + (name ? `„${name}“: ` : '') + T(t.ok ? t.text : t.fehler);
  }

  async function testen() {
    const d = formDaten(), err = $('gr-err');
    err.textContent = T(vorpruefen(d));
    if (err.textContent) return;
    const k = $('gr-testen');
    k.disabled = true; k.setAttribute('aria-busy', 'true');
    $('gr-test').className = 'gr-test'; $('gr-test').textContent = T('Teste Verbindung …');
    try {
      const r = await api('/api/geraete/testen', { method: 'POST', body: JSON.stringify(d) });
      if (r && r.error) { $('gr-test').textContent = ''; err.textContent = T(r.error); return; }
      testAnzeigen(r || { ok: false, fehler: 'Keine Antwort' });
    } finally { k.disabled = false; k.removeAttribute('aria-busy'); }
  }

  async function speichern() {
    const d = formDaten(), err = $('gr-err');
    err.textContent = T(vorpruefen(d));
    if (err.textContent) return;
    const k = $('gr-speichern');
    k.disabled = true; k.setAttribute('aria-busy', 'true');
    $('gr-test').className = 'gr-test'; $('gr-test').textContent = T('Speichere und teste …');
    try {
      const r = await api('/api/geraete/speichern', { method: 'POST', body: JSON.stringify(d) });
      if (!r || !r.success) { $('gr-test').textContent = ''; err.textContent = T((r && r.error) || 'Speichern fehlgeschlagen'); return; }
      $('gr-token').value = '';
      if (r.test && !r.test.ok) {
        toast(`${T('Gespeichert – aber der Test schlug fehl:')} ${T(r.test.fehler)}`, 'warn', 7000);
      } else toast(T('Gespeichert'), 'success');
      await geraeteLaden();
      // Neuer Eintrag → Formular wieder leer für den nächsten (vorher blieb es im Bearbeiten-Modus dieses Eintrags,
      // ein zweites „Hinzufügen“ hätte ihn überschrieben). Bearbeiten → bleibt beim Eintrag.
      if (d.id) formFuellen(r.eintrag); else { formLeeren(); $('gr-name').focus({ preventScroll: true }); }
      if (r.test) testAnzeigen(r.test, d.id ? '' : r.eintrag.name);
      laden();
    } finally { k.disabled = false; k.removeAttribute('aria-busy'); }
  }

  async function entfernen(g) {
    const ok = await uiConfirm(`„${g.name}“ entfernen? Der gespeicherte Token wird gelöscht.`, { okLabel: 'Entfernen', danger: true });
    if (!ok) return;
    const r = await api('/api/geraete/loeschen', { method: 'POST', body: JSON.stringify({ id: g.id }) });
    if (!r || !r.success) { toast(T((r && r.error) || 'Entfernen fehlgeschlagen'), 'error'); return; }
    toast(T('Entfernt'), 'success');
    if (st.bearbeiten === g.id) formLeeren();
    await geraeteLaden();
    laden();
  }

  function zeile(g) {
    const ziel = g.typ === 'geraet' ? g.ziel : `ID ${g.ziel}`;
    return `<li class="gr-zeile">${symbol(g.typ)}
      <div class="gr-text"><b>${esc(g.name)}</b><span>${esc(T(g.typ_name))} · <span translate="no">${esc(ziel)}</span>${g.token_gesetzt ? ` · ${esc(T('Token'))} <span class="gr-maske" translate="no">${esc(g.token_maske)}</span>` : ''}</span></div>
      <span class="pille ${g.anzeigen ? 'gut' : 'neutral'}">${esc(T(g.anzeigen ? 'im Dashboard' : 'ausgeblendet'))}</span>
      <span class="gr-knoepfe"><button type="button" class="btn btn-sm" data-aktion="bearbeiten" data-id="${esc(g.id)}" aria-label="${esc(g.name)} ${esc(T('bearbeiten'))}">${esc(T('Bearbeiten'))}</button>
      <button type="button" class="btn btn-sm btn-danger" data-aktion="entfernen" data-id="${esc(g.id)}" aria-label="${esc(g.name)} ${esc(T('entfernen'))}">${esc(T('Entfernen'))}</button></span></li>`;
  }

  async function geraeteLaden() {
    const karte = $('set-geraete-karte');
    if (!karte) return;
    if (!darf('geraete.verwalten')) { karte.hidden = true; return; }
    karte.hidden = false;
    verdrahten();
    const d = await api('/api/geraete');
    const l = $('gr-liste');
    if (!d || d.error) { l.innerHTML = `<li class="gr-leer">${esc(T((d && d.error) || 'Liste nicht abrufbar'))}</li>`; return; }
    st.geraete = d.geraete || [];
    l.innerHTML = st.geraete.length ? st.geraete.map(zeile).join('') : `<li class="gr-leer">${esc(T('Noch nichts eingetragen.'))}</li>`;
    if (st.bearbeiten && !st.geraete.some((x) => x.id === st.bearbeiten)) formLeeren();
    if (!st.bearbeiten && !$('gr-titel').textContent) formLeeren();
  }

  window.speicherStart = function () { verdrahten(); laden(); };
  window.speicherLaden = laden;
  window.geraeteLaden = geraeteLaden;
  window.addEventListener('pageshow', () => { if (st.geladen && Date.now() - st.geladen > ALLE_5_MIN) laden(); });
})();
