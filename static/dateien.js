// Datei-Explorer (seit 3.16.0) – Seite „Dateien“. Server: dashboard/dateien.py (+ dateien_helfer.py auf dem Host).
// Nicht-Superadmins sehen nur ihr Home (der Server greift als ihr Linux-Benutzer zu), Superadmins den ganzen Server.
// Schreiben: Recht „dateien.schreiben“; Superadmins erst nach „Schreiben erlauben“ (gilt für diesen Tab).
// Inhalte kommen nur als Text (textContent) oder Bild mit geprüftem Typ in die Seite – nie als HTML.
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const lesen = (k) => { try { return sessionStorage.getItem(k); } catch { return null; } };
  const merken = (k, v) => { try { if (v == null) sessionStorage.removeItem(k); else sessionStorage.setItem(k, v); } catch { /* privat */ } };
  const st = {
    info: null, pfad: '', daten: null, auswahl: null, suche: '', sort: 'name', ab: false, gr: null,
    versteckt: false, schreibmodus: false, verdrahtet: false, laedt: 0,
  };
  try { st.versteckt = localStorage.getItem('cc-da-versteckt') === '1'; } catch { /* privat */ }

  const istSuper = () => typeof isSuperadmin === 'function' && isSuperadmin();
  const darf = (r) => (typeof hatRecht === 'function' ? hatRecht(r) : istSuper());
  const handy = () => matchMedia('(max-width: 900px)').matches;
  const groesse = (b) => (typeof formatBytes === 'function' ? formatBytes(b) : `${b} B`);
  const zeit = (t) => (t ? new Date(t * 1000).toLocaleString('de-DE', { dateStyle: 'medium', timeStyle: 'short' }) : '–');
  const verbinden = (a, b) => (a === '/' ? '/' + b : a + '/' + b);
  const url = (weg, pfad, extra = '') => `/api/dateien/${weg}?pfad=${encodeURIComponent(pfad)}${extra}`;
  // Ordnergrößen (wie du -s) kommen nach der Liste extra – große Bäume dauern, die Liste soll nicht warten.
  const grHier = () => (st.gr && st.gr.pfad === st.pfad ? st.gr : null);
  const ordnerGroesse = (e) => { const g = grHier(); return g && g.groessen && g.groessen[e.name] != null ? g.groessen[e.name] : null; };
  function groesseZelle(e) {
    if (e.typ === 'link') return '–';
    if (!istOrdner(e)) return esc(groesse(e.groesse));
    const v = ordnerGroesse(e), g = grHier();
    if (v != null) return esc(groesse(v)) + (g.fertig ? '' : '<span class="leise" title="Zeitlimit – mindestens so groß">+</span>');
    return g && g.laeuft ? '<span class="leise" aria-label="wird berechnet">…</span>' : '–';
  }
  async function groessenLaden(pfad) {
    st.gr = { pfad, laeuft: true };
    const d = await api(url('groessen', pfad));
    if (!st.gr || st.gr.pfad !== pfad) return;            // inzwischen woanders
    st.gr = d && !d.error ? { pfad, laeuft: false, groessen: d.groessen, gesamt: d.gesamt, fertig: d.fertig, unlesbar: d.unlesbar }
      : { pfad, laeuft: false, fehler: (d && d.error) || 'Fehler' };
    if (st.pfad !== pfad) return;
    document.querySelectorAll('#da-zeilen tr').forEach((tr) => {
      const e = eintrag(tr.dataset.k), td = tr.querySelector('.da-sp-groesse');
      if (e && td && istOrdner(e)) td.innerHTML = groesseZelle(e);
    });
    if (st.sort === 'groesse') zeichnen();
    details();
  }

  const SYM = {
    ordner: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
    datei: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/></svg>',
    bild: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>',
    link: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/></svg>',
    geheim: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>',
    andere: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>',
    home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/></svg>',
    laden: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/></svg>',
    stift: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
    muell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/></svg>',
    auf: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
  };
  const BILD_ENDUNG = /\.(png|jpe?g|gif|webp|avif|bmp|ico)$/i;
  const symbol = (e) => (e.geheim ? SYM.geheim : e.typ === 'ordner' || (e.typ === 'link' && e.ziel_typ === 'ordner' && e.ziel_innen !== false) ? SYM.ordner
    : e.typ === 'link' ? SYM.link : e.typ === 'datei' ? (BILD_ENDUNG.test(e.name) ? SYM.bild : SYM.datei) : SYM.andere);
  const istOrdner = (e) => e.typ === 'ordner' || (e.typ === 'link' && e.ziel_typ === 'ordner' && e.ziel_innen !== false);
  const istDatei = (e) => e.typ === 'datei' || (e.typ === 'link' && e.ziel_typ === 'datei' && e.ziel_innen !== false);

  // Darf ich in diesem Ordner schreiben?
  function schreibenHier() {
    const d = st.daten;
    if (!d || !darf('dateien.schreiben')) return false;
    if (istSuper()) return st.schreibmodus && !d.geschuetzt;
    return !!d.schreibbar;
  }
  function schreibenEintrag(e) {
    if (!e || !darf('dateien.schreiben')) return false;
    if (istSuper()) return st.schreibmodus && !e.geschuetzt && !e.geheim;
    return !!(st.daten && st.daten.schreibbar);
  }

  // ---------------------------------------------------------------- Laden
  async function laden() {
    verdrahten();
    if (!st.info) {
      const i = await api('/api/dateien/start');
      if (!i || i.error) { fehlerZeigen(i ? i.error : 'Nicht erreichbar'); return; }
      st.info = i;
      st.schreibmodus = istSuper() && lesen('cc-da-schreibmodus') === '1';
      kopfZeigen();
    }
    await oeffnen(st.pfad || lesen('cc-da-pfad') || st.info.start, { fokus: false });
  }
  window.dateienLaden = laden;
  // Ordner direkt öffnen (z. B. aus anderen Seiten): showPage('dateien') + dateienOeffnen('/pfad')
  window.dateienOeffnen = async (pfad) => { if (!st.info) await laden(); return oeffnen(pfad); };

  function kopfZeigen() {
    const i = st.info;
    $('da-bereich').innerHTML = i.superadmin
      ? '<span class="status-dot"></span><b>Ganzer Server</b>'
      : '<span class="status-dot"></span><b>Nur dein Home-Verzeichnis</b>';
    $('da-als').textContent = i.superadmin ? 'Zugriff als root' : `Zugriff als ${i.benutzer}`;
    $('da-schreibmodus').hidden = !(i.superadmin && darf('dateien.schreiben'));
    schreibmodusZeigen();
  }

  function schreibmodusZeigen() {
    const b = $('da-schreibmodus');
    b.setAttribute('aria-pressed', String(st.schreibmodus));
    b.querySelector('span').textContent = st.schreibmodus ? 'Schreibmodus an' : 'Schreiben erlauben';
    b.classList.toggle('btn-danger', st.schreibmodus);
    $('da-warnung').hidden = !st.schreibmodus;
    knoepfe();
  }

  function knoepfe() {
    const s = schreibenHier();
    $('da-hochladen').hidden = !s;
    $('da-neu-ordner').hidden = !s;
  }

  async function oeffnen(pfad, { fokus = true, auswahl = null } = {}) {
    const nr = ++st.laedt;
    $('da-liste').setAttribute('aria-busy', 'true');
    const d = await api(url('liste', pfad));
    if (nr !== st.laedt) return;          // überholt
    $('da-liste').removeAttribute('aria-busy');
    if (!d || d.error) {
      if (pfad !== st.info.start && (!st.daten || d.code === 'nicht_gefunden' || d.code === 'ausserhalb')) {
        merken('cc-da-pfad', null);
        if (st.daten) { toast(d.error || 'Fehler', 'error'); return; }
        return oeffnen(st.info.start, { fokus });
      }
      if (st.daten) { toast((d && d.error) || 'Fehler', 'error'); return; }
      fehlerZeigen((d && d.error) || 'Fehler');
      return;
    }
    const neuerOrdner = d.pfad !== st.pfad;
    st.daten = d; st.pfad = d.pfad;
    merken('cc-da-pfad', d.pfad);
    if (neuerOrdner) { st.suche = ''; $('da-suche').value = ''; }
    st.auswahl = auswahl && d.eintraege.some((e) => e.name === auswahl) ? auswahl : null;
    if (neuerOrdner || !grHier() || !st.gr.laeuft) groessenLaden(d.pfad);
    krumen(); zeichnen(); details(); knoepfe();
    if (fokus) {
      const ziel = (st.auswahl && zeileKnopf(st.auswahl)) || document.querySelector('#da-zeilen .da-name');
      (ziel || $('da-suche')).focus({ preventScroll: false });
    }
  }
  const neu = (auswahl) => oeffnen(st.pfad, { fokus: false, auswahl: auswahl ?? st.auswahl });

  function fehlerZeigen(text) {
    $('da-zeilen').innerHTML = '';
    $('da-leer').hidden = false;
    $('da-leer').textContent = text;
    $('da-detail').innerHTML = '';
  }

  // ---------------------------------------------------------------- Brotkrumen
  function krumen() {
    const g = st.info.grenze, p = st.pfad;
    const teile = [];
    if (g === '/') teile.push({ name: '/', pfad: '/', wurzel: true });
    else teile.push({ name: 'Home', pfad: g, wurzel: true });
    const rest = p === g ? '' : p.slice(g === '/' ? 1 : g.length + 1);
    let lauf = g;
    for (const t of rest.split('/').filter(Boolean)) { lauf = verbinden(lauf, t); teile.push({ name: t, pfad: lauf }); }
    $('da-krumen').innerHTML = teile.map((t, i) => {
      const letzt = i === teile.length - 1;
      const inhalt = t.wurzel ? `${g === '/' ? SYM.ordner : SYM.home}<span>${esc(t.name === '/' ? 'Server' : t.name)}</span>` : `<span>${esc(t.name)}</span>`;
      return `<li>${letzt ? `<span class="da-krume aktuell" aria-current="location" title="${esc(t.pfad)}">${inhalt}</span>`
        : `<button type="button" class="da-krume" data-pfad="${esc(t.pfad)}" title="${esc(t.pfad)}">${inhalt}</button>`}</li>`;
    }).join('');
    const nav = $('da-krumen').parentElement;
    nav.scrollLeft = nav.scrollWidth;
  }

  // ---------------------------------------------------------------- Liste
  function sichtbare() {
    const q = st.suche.trim().toLowerCase();
    const l = st.daten.eintraege.filter((e) => (st.versteckt || !e.name.startsWith('.')) && (!q || e.name.toLowerCase().includes(q)));
    const f = st.ab ? -1 : 1;
    const gr = (e) => (istOrdner(e) ? (ordnerGroesse(e) ?? -1) : e.groesse);
    const vgl = { name: (a, b) => a.name.localeCompare(b.name, 'de', { numeric: true, sensitivity: 'base' }),
      groesse: (a, b) => (gr(a) - gr(b)) || vgl.name(a, b), zeit: (a, b) => (a.zeit - b.zeit) || vgl.name(a, b) };
    return l.sort((a, b) => (istOrdner(b) - istOrdner(a)) || f * vgl[st.sort](a, b));
  }

  function zeichnen() {
    const l = sichtbare(), d = st.daten;
    document.querySelectorAll('#page-dateien th[aria-sort], #page-dateien th[data-sp]').forEach((th) => th.removeAttribute('aria-sort'));
    const th = document.querySelector(`#page-dateien [data-sort="${st.sort}"]`).closest('th');
    th.setAttribute('aria-sort', st.ab ? 'descending' : 'ascending');
    const bauen = () => {
      $('da-zeilen').innerHTML = l.map((e) => {
        const gewaehlt = e.name === st.auswahl;
        const art = istOrdner(e) ? 'Ordner' : e.typ === 'link' ? 'Verknüpfung' : e.typ === 'datei' ? 'Datei' : 'Sonderdatei';
        return `<tr data-k="${esc(e.name)}" class="${gewaehlt ? 'gewaehlt' : ''}${e.name.startsWith('.') ? ' versteckt' : ''}">
          <td class="da-sp-name"><button type="button" class="da-name" data-name="${esc(e.name)}" aria-describedby="da-tastatur"
            ${gewaehlt ? 'aria-current="true"' : ''}><span class="da-sym">${symbol(e)}</span><span class="da-text">${esc(e.name)}</span>
            <span class="sr-only">${art}</span>${e.geheim ? '<span class="sr-only">Geheimnis</span>' : ''}</button>
            ${e.typ === 'link' ? `<span class="da-ziel">→ ${esc(e.ziel || '?')}</span>` : ''}</td>
          <td class="da-sp-groesse zahl">${groesseZelle(e)}</td>
          <td class="da-sp-zeit">${esc(zeit(e.zeit))}</td>
          <td class="da-sp-rechte"><code>${esc(e.rechte)}</code></td>
          <td class="da-sp-besitzer">${esc(e.besitzer)}</td></tr>`;
      }).join('');
    };
    if (window.Bewegung && $('da-zeilen').dataset.pfad === st.pfad) Bewegung.flip($('da-zeilen'), 'tr', 'data-k', bauen);
    else { bauen(); if (window.Bewegung) Bewegung.staffeln([...$('da-zeilen').querySelectorAll('tr')].slice(0, 30)); }
    $('da-zeilen').dataset.pfad = st.pfad;
    const leer = $('da-leer');
    const versteckte = d.eintraege.filter((e) => e.name.startsWith('.')).length;
    if (!l.length) {
      leer.hidden = false;
      leer.textContent = st.suche ? 'Nichts gefunden.' : d.eintraege.length ? 'Nur versteckte Einträge – „Versteckte“ zeigt sie.' : 'Dieser Ordner ist leer.';
    } else leer.hidden = true;
    if (d.gekuerzt) { leer.hidden = false; leer.textContent = 'Sehr großer Ordner: nur die ersten 5000 Einträge.'; }
    $('da-versteckt').setAttribute('aria-pressed', String(st.versteckt));
    $('da-versteckt').title = versteckte ? `${versteckte} versteckte Einträge` : 'Keine versteckten Einträge';
  }

  const zeileKnopf = (name) => [...document.querySelectorAll('#da-zeilen .da-name')].find((b) => b.dataset.name === name);
  const eintrag = (name) => st.daten && st.daten.eintraege.find((e) => e.name === name);

  function waehlen(name, { zeigen = true } = {}) {
    st.auswahl = name;
    document.querySelectorAll('#da-zeilen tr').forEach((tr) => {
      const an = tr.dataset.k === name;
      tr.classList.toggle('gewaehlt', an);
      const b = tr.querySelector('.da-name');
      if (an) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
    });
    details();
    if (zeigen && handy() && name) detailDialog();
  }

  function aktivieren(name) {
    const e = eintrag(name);
    if (!e) return;
    if (istOrdner(e)) { oeffnen(verbinden(st.pfad, e.name)); return; }
    if (e.typ === 'link' && e.ziel_innen === false) { toast('Diese Verknüpfung zeigt aus deinem Bereich hinaus.', 'warn'); }
    waehlen(name);
  }

  // ---------------------------------------------------------------- Details + Vorschau
  let vorschauNr = 0;
  function details(ziel = $('da-detail')) {
    const d = st.daten, e = eintrag(st.auswahl);
    if (!e) {
      const dateien = d.eintraege.filter((x) => x.typ === 'datei');
      const summe = dateien.reduce((s, x) => s + x.groesse, 0);
      ziel.innerHTML = `<div class="da-d-kopf">${SYM.ordner}<div><h3>${esc(d.pfad === '/' ? '/' : d.pfad.split('/').pop())}</h3>
        <p class="da-pfadtext"><code>${esc(d.pfad)}</code></p></div></div>
        <dl class="da-werte">
          <dt>Einträge</dt><dd>${d.eintraege.length.toLocaleString('de-DE')}</dd>
          <dt>Größe gesamt</dt><dd>${(() => { const g = grHier();
            if (!g || g.laeuft) return '<span class="leise">wird berechnet …</span>';
            if (g.fehler) return `<span class="leise">${esc(g.fehler)}</span>`;
            return `${esc(groesse(g.gesamt))}${g.fertig ? '' : ' <span class="leise">(mindestens – Zeitlimit erreicht)</span>'}${g.unlesbar ? ` <span class="leise" title="Ordner ohne Leserecht sind nicht mitgezählt">(${g.unlesbar} Ordner ohne Leserecht)</span>` : ''}`; })()}</dd>
          <dt>Dateien direkt hier</dt><dd>${esc(groesse(summe))}</dd>
          <dt>Besitzer</dt><dd>${esc(d.ordner.besitzer)} : ${esc(d.ordner.gruppe)}</dd>
          <dt>Rechte</dt><dd><code>${esc(d.ordner.rechte)}</code></dd>
          <dt>Schreiben</dt><dd>${schreibenHier() ? '<span class="pille gut">erlaubt</span>'
            : d.geschuetzt ? '<span class="pille neutral">geschützter Systempfad</span>'
              : istSuper() && d.schreibbar && darf('dateien.schreiben') ? '<span class="pille neutral">erst „Schreiben erlauben“</span>'
                : '<span class="pille neutral">nur lesen</span>'}</dd>
        </dl>
        <div class="da-aktionen">${d.eltern ? `<button type="button" class="btn btn-sm" data-da="hoch">${SYM.auf}Ordner hoch</button>` : ''}
          <button type="button" class="btn btn-sm" data-da="zip" data-name="">${SYM.laden}<span>Als Zip herunterladen</span></button></div>
        <p class="da-hinweis">Datei antippen zeigt Details und Vorschau.</p>`;
      return;
    }
    const voll = verbinden(st.pfad, e.name);
    const ordner = istOrdner(e), datei = istDatei(e);
    const darfS = schreibenEintrag(e);
    const art = ordner ? 'Ordner' : e.typ === 'link' ? 'Verknüpfung' : e.typ === 'datei' ? 'Datei' : 'Sonderdatei (Gerät, Socket, FIFO)';
    ziel.innerHTML = `<div class="da-d-kopf">${symbol(e)}<div><h3>${esc(e.name)}</h3><p class="da-pfadtext"><code>${esc(voll)}</code></p></div></div>
      <dl class="da-werte">
        <dt>Art</dt><dd>${esc(art)}${e.geheim ? ' · <span class="pille warn">Geheimnis</span>' : ''}</dd>
        ${e.typ === 'link' ? `<dt>Ziel</dt><dd><code>${esc(e.ziel || '?')}</code>${e.ziel_innen === false ? ' <span class="pille warn">außerhalb</span>' : ''}</dd>` : ''}
        ${ordner ? `<dt>Größe</dt><dd>${groesseZelle(e)}${ordnerGroesse(e) != null ? ' <span class="leise">(mit Unterordnern)</span>' : ''}</dd>` : `<dt>Größe</dt><dd>${esc(groesse(e.groesse))}${e.groesse >= 1024 ? ` <span class="leise">(${e.groesse.toLocaleString('de-DE')} Byte)</span>` : ''}</dd>`}
        <dt>Geändert</dt><dd>${esc(zeit(e.zeit))}</dd>
        <dt>Besitzer</dt><dd>${esc(e.besitzer)} : ${esc(e.gruppe)}</dd>
        <dt>Rechte</dt><dd><code>${esc(e.rechte)}</code></dd>
      </dl>
      <div class="da-aktionen">
        ${ordner ? `<button type="button" class="btn btn-sm btn-primary" data-da="oeffnen" data-name="${esc(e.name)}">${SYM.ordner}Öffnen</button>
          ${e.typ === 'ordner' && !e.geheim ? `<button type="button" class="btn btn-sm" data-da="zip" data-name="${esc(e.name)}">${SYM.laden}<span>Als Zip</span></button>` : ''}` : ''}
        ${datei && !e.geheim ? `<button type="button" class="btn btn-sm${ordner ? '' : ' btn-primary'}" data-da="laden" data-name="${esc(e.name)}">${SYM.laden}Herunterladen</button>` : ''}
        ${darfS ? `<button type="button" class="btn btn-sm" data-da="umbenennen" data-name="${esc(e.name)}">${SYM.stift}Umbenennen</button>
          <button type="button" class="btn btn-sm btn-danger" data-da="loeschen" data-name="${esc(e.name)}">${SYM.muell}Löschen</button>` : ''}
      </div>
      <div class="da-vorschau" aria-live="polite"></div>`;
    const box = ziel.querySelector('.da-vorschau');
    if (e.geheim) { box.innerHTML = '<p class="da-hinweis">Geheimnis-Datei – der Inhalt wird hier nicht gezeigt.</p>'; return; }
    if (!datei) return;
    if (e.groesse === 0) { box.innerHTML = '<p class="da-hinweis">Leere Datei.</p>'; return; }
    vorschauLaden(voll, e, box);
  }

  async function vorschauLaden(voll, e, box) {
    const nr = ++vorschauNr;
    box.innerHTML = '<p class="da-hinweis"><span class="spinner"></span> Lade Vorschau …</p>';
    const v = await api(url('vorschau', voll));
    if (nr !== vorschauNr || !box.isConnected) return;
    if (!v || v.error) { box.innerHTML = `<p class="da-hinweis">${esc((v && v.error) || 'Keine Vorschau')}</p>`; return; }
    if (v.art === 'bild') {
      if (v.zu_gross) { box.innerHTML = '<p class="da-hinweis">Bild zu groß für die Vorschau – herunterladen.</p>'; return; }
      const img = document.createElement('img');
      img.alt = `Vorschau: ${e.name}`;
      img.decoding = 'async';
      img.src = url('bild', voll, `&t=${e.zeit}`);
      img.onerror = () => { box.innerHTML = '<p class="da-hinweis">Bild lässt sich nicht anzeigen.</p>'; };
      box.innerHTML = '';
      box.appendChild(img);
      return;
    }
    if (v.art === 'binaer') { box.innerHTML = '<p class="da-hinweis">Keine Vorschau – Binärdatei.</p>'; return; }
    const zeilen = v.text.split('\n').length;
    box.innerHTML = `<div class="da-v-kopf"><span>${v.abgeschnitten ? 'Anfang der Datei' : 'Inhalt'}</span><span class="leise">${zeilen.toLocaleString('de-DE')} Zeilen</span></div>`;
    const pre = document.createElement('pre');
    pre.className = 'da-text-vorschau';
    pre.tabIndex = 0;
    pre.setAttribute('role', 'region');
    pre.setAttribute('aria-label', `Inhalt von ${e.name}`);
    pre.setAttribute('translate', 'no');
    pre.textContent = v.text;                         // nie innerHTML: Inhalte bleiben Text
    box.appendChild(pre);
    if (v.abgeschnitten) {
      const p = document.createElement('p');
      p.className = 'da-hinweis';
      p.textContent = 'Nur die ersten 512 KB – für alles herunterladen.';
      box.appendChild(p);
    }
  }

  function detailDialog() {
    const dlg = $('da-dialog-detail');
    $('da-dd-titel').textContent = st.auswahl || 'Details';
    details($('da-dd-inhalt'));
    if (!dlg.open) dlg.showModal();
  }

  // ---------------------------------------------------------------- Aktionen
  function herunterladen(name, zip) {
    const voll = name ? verbinden(st.pfad, name) : st.pfad;
    // Unsichtbarer Rahmen: Anhänge laden herunter; kommt stattdessen eine Fehlermeldung (JSON), zeigen wir sie an
    const f = $('da-laden');
    f.onload = () => {
      try {
        const t = f.contentDocument && f.contentDocument.body ? f.contentDocument.body.textContent : '';
        if (t) { const j = JSON.parse(t); if (j.error) toast(j.error, 'error', 6000); }
      } catch { /* Download – kein Dokument */ }
    };
    f.src = url('laden', voll, zip ? '&zip=1' : '') + `&_=${Date.now()}`;
    toast(zip ? 'Zip wird erstellt …' : 'Download startet …', 'info', 2500);
  }

  async function senden(weg, daten) {
    return api(`/api/dateien/${weg}`, { method: 'POST', body: JSON.stringify(daten) });
  }

  function nameDialog(art, alt = '') {
    const dlg = $('da-dialog-name'), feld = $('da-dn-name'), fehler = $('da-dn-fehler');
    $('da-dn-titel').textContent = art === 'ordner' ? 'Neuer Ordner' : 'Umbenennen';
    $('da-dn-ok').textContent = art === 'ordner' ? 'Anlegen' : 'Umbenennen';
    feld.value = alt;
    fehler.hidden = true;
    dlg.dataset.art = art; dlg.dataset.alt = alt;
    if ($('da-dialog-detail').open) $('da-dialog-detail').close();
    dlg.showModal();
    feld.focus();
    const punkt = alt.lastIndexOf('.');
    feld.setSelectionRange(0, art === 'umbenennen' && punkt > 0 ? punkt : alt.length);
  }

  function namePruefen(n) {
    if (!n || n === '.' || n === '..') return 'Bitte einen Namen eingeben.';
    if (n.includes('/')) return 'Der Name darf keinen Schrägstrich enthalten.';
    if (/[\u0000-\u001f\u007f]/.test(n)) return 'Der Name enthält Steuerzeichen.';
    if (new TextEncoder().encode(n).length > 255) return 'Der Name ist zu lang (höchstens 255 Byte).';
    return '';
  }

  async function nameAbschicken() {
    const dlg = $('da-dialog-name'), n = $('da-dn-name').value.trim(), fehler = $('da-dn-fehler');
    const f = namePruefen(n);
    if (f) { fehler.textContent = f; fehler.hidden = false; return; }
    const art = dlg.dataset.art;
    if (art === 'umbenennen' && n === dlg.dataset.alt) { dlg.close(); return; }
    $('da-dn-ok').disabled = true;
    const r = art === 'ordner' ? await senden('ordner', { pfad: st.pfad, name: n })
      : await senden('umbenennen', { pfad: verbinden(st.pfad, dlg.dataset.alt), name: n });
    $('da-dn-ok').disabled = false;
    if (!r || r.error) { fehler.textContent = (r && r.error) || 'Fehler'; fehler.hidden = false; return; }
    dlg.close();
    toast(art === 'ordner' ? 'Ordner angelegt' : 'Umbenannt', 'success');
    await neu(n);
    const k = zeileKnopf(n); if (k) k.focus();
  }

  function loeschenDialog(name) {
    const e = eintrag(name); if (!e) return;
    const dlg = $('da-dialog-loeschen');
    $('da-dl-text').innerHTML = `<p class="da-dl-name">${symbol(e)}<b>${esc(name)}</b></p><p>${e.typ === 'ordner'
      ? 'Dieser Ordner wird mit allem Inhalt gelöscht. Das lässt sich nicht rückgängig machen.'
      : 'Dieser Eintrag wird gelöscht. Das lässt sich nicht rückgängig machen.'}</p>`;
    $('da-dl-fehler').hidden = true;
    dlg.dataset.name = name;
    if ($('da-dialog-detail').open) $('da-dialog-detail').close();
    dlg.showModal();
    dlg.querySelector('[data-schliessen].btn').focus();         // sicherer Standard: Abbrechen
  }

  async function loeschenAbschicken() {
    const dlg = $('da-dialog-loeschen'), name = dlg.dataset.name;
    $('da-dl-ok').disabled = true;
    const r = await senden('loeschen', { pfad: verbinden(st.pfad, name) });
    $('da-dl-ok').disabled = false;
    if (!r || r.error) { $('da-dl-fehler').textContent = (r && r.error) || 'Fehler'; $('da-dl-fehler').hidden = false; return; }
    dlg.close();
    toast('Gelöscht', 'success');
    const liste = sichtbare().map((x) => x.name), i = liste.indexOf(name);
    const naechst = liste[i + 1] || liste[i - 1] || null;
    await neu(null);
    const k = naechst && zeileKnopf(naechst); (k || $('da-suche')).focus();
  }

  // Hochladen: XHR wegen Fortschritt; Body roh, Ziel + Name in der Adresse, eigener Kopf gegen fremde Seiten
  async function hochladen(dateien) {
    if (!schreibenHier()) { toast('Hier darfst du nichts hochladen.', 'warn'); return; }
    const grenze = st.info.grenzen.upload;
    const ziel = st.pfad;
    let ok = 0, zuletzt = null;
    for (const f of dateien) {
      if (f.size > grenze) { toast(`${f.name}: zu groß (höchstens ${groesse(grenze)})`, 'error', 6000); continue; }
      if (st.daten.eintraege.some((e) => e.name === f.name)) { toast(`${f.name}: gibt es hier schon – erst umbenennen oder löschen.`, 'warn', 6000); continue; }
      const r = await new Promise((fertig) => {
        const x = new XMLHttpRequest();
        x.open('POST', `/api/dateien/hochladen?pfad=${encodeURIComponent(ziel)}&name=${encodeURIComponent(f.name)}`);
        x.setRequestHeader('X-CC-Datei', '1');
        x.setRequestHeader('Content-Type', 'application/octet-stream');
        x.upload.onprogress = (ev) => fortschritt(f.name, ev.lengthComputable ? ev.loaded / ev.total : 0);
        x.onload = () => { try { fertig(JSON.parse(x.responseText)); } catch { fertig({ error: `Fehler ${x.status}` }); } };
        x.onerror = () => fertig({ error: 'Verbindung unterbrochen' });
        fortschritt(f.name, 0);
        x.send(f);
      });
      if (r.error) toast(`${f.name}: ${r.error}`, 'error', 6000); else { ok++; zuletzt = f.name; }
    }
    $('da-fortschritt').hidden = true;
    if (ok) toast(ok === 1 ? 'Hochgeladen' : `${ok} Dateien hochgeladen`, 'success');
    if (st.pfad === ziel) await neu(zuletzt);
  }
  function fortschritt(name, anteil) {
    $('da-fortschritt').hidden = false;
    $('da-fortschritt-text').textContent = `Lade hoch: ${name} – ${Math.round(anteil * 100)} %`;
    $('da-fortschritt-balken').style.width = `${Math.round(anteil * 100)}%`;
  }

  function aktion(was, name) {
    if (was === 'oeffnen') aktivieren(name);
    else if (was === 'hoch') { if (st.daten.eltern) oeffnen(st.daten.eltern, { auswahl: st.pfad.split('/').pop() }); }
    else if (was === 'laden') herunterladen(name, false);
    else if (was === 'zip') herunterladen(name, true);
    else if (was === 'umbenennen') nameDialog('umbenennen', name);
    else if (was === 'loeschen') loeschenDialog(name);
    if ($('da-dialog-detail').open && (was === 'oeffnen' || was === 'hoch')) $('da-dialog-detail').close();
  }

  // ---------------------------------------------------------------- Verdrahten
  function verdrahten() {
    if (st.verdrahtet) return;
    st.verdrahtet = true;
    $('da-krumen').addEventListener('click', (e) => { const b = e.target.closest('[data-pfad]'); if (b) oeffnen(b.dataset.pfad); });
    $('da-zeilen').addEventListener('click', (e) => {
      const b = e.target.closest('.da-name');
      if (b) { aktivieren(b.dataset.name); return; }
      const tr = e.target.closest('tr');
      if (tr) { const k = zeileKnopf(tr.dataset.k); if (k) { k.focus(); aktivieren(tr.dataset.k); } }
    });
    $('da-zeilen').addEventListener('keydown', tastatur);
    for (const box of ['da-detail', 'da-dd-inhalt']) {
      $(box).addEventListener('click', (e) => { const b = e.target.closest('[data-da]'); if (b) aktion(b.dataset.da, b.dataset.name); });
    }
    document.querySelectorAll('#page-dateien [data-sort]').forEach((b) => b.addEventListener('click', () => {
      if (st.sort === b.dataset.sort) st.ab = !st.ab; else { st.sort = b.dataset.sort; st.ab = b.dataset.sort !== 'name'; }
      zeichnen();
    }));
    $('da-suche').addEventListener('input', () => { st.suche = $('da-suche').value; zeichnen(); });
    $('da-suche').addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { e.preventDefault(); const k = document.querySelector('#da-zeilen .da-name'); if (k) k.focus(); }
      if (e.key === 'Escape' && $('da-suche').value) { e.preventDefault(); $('da-suche').value = ''; st.suche = ''; zeichnen(); }
    });
    $('da-versteckt').addEventListener('click', () => {
      st.versteckt = !st.versteckt;
      try { localStorage.setItem('cc-da-versteckt', st.versteckt ? '1' : '0'); } catch { /* privat */ }
      zeichnen();
    });
    $('da-neu-laden').addEventListener('click', () => neu());
    $('da-neu-ordner').addEventListener('click', () => nameDialog('ordner'));
    $('da-hochladen').addEventListener('click', () => $('da-datei').click());
    $('da-datei').addEventListener('change', () => { const f = [...$('da-datei').files]; $('da-datei').value = ''; if (f.length) hochladen(f); });
    // Ziehen & Ablegen auf die Liste
    const liste = $('da-liste');
    liste.addEventListener('dragover', (e) => { if (schreibenHier() && e.dataTransfer && [...e.dataTransfer.types].includes('Files')) { e.preventDefault(); liste.classList.add('ziel'); } });
    liste.addEventListener('dragleave', (e) => { if (!liste.contains(e.relatedTarget)) liste.classList.remove('ziel'); });
    liste.addEventListener('drop', (e) => {
      liste.classList.remove('ziel');
      if (!schreibenHier() || !e.dataTransfer) return;
      e.preventDefault();
      const f = [...e.dataTransfer.files]; if (f.length) hochladen(f);
    });
    // Superadmin: Schreibmodus
    $('da-schreibmodus').addEventListener('click', () => {
      if (st.schreibmodus) { schreibmodusSetzen(false); return; }
      $('da-dialog-schreiben').showModal();
      $('da-dialog-schreiben').querySelector('[data-schliessen].btn').focus();
    });
    $('da-schreibmodus-aus').addEventListener('click', () => schreibmodusSetzen(false));
    $('da-form-schreiben').addEventListener('submit', (e) => { e.preventDefault(); $('da-dialog-schreiben').close(); schreibmodusSetzen(true); });
    $('da-form-name').addEventListener('submit', (e) => { e.preventDefault(); nameAbschicken(); });
    $('da-form-loeschen').addEventListener('submit', (e) => { e.preventDefault(); loeschenAbschicken(); });
    for (const id of ['da-dialog-name', 'da-dialog-loeschen', 'da-dialog-schreiben', 'da-dialog-detail']) {
      $(id).addEventListener('click', (e) => { if (e.target.closest('[data-schliessen]') || e.target === $(id)) $(id).close(); });
    }
    $('da-dialog-detail').addEventListener('close', () => { const k = st.auswahl && zeileKnopf(st.auswahl); if (k) k.focus(); });
    // „/“ springt in die Suche (nur auf dieser Seite, nicht in Feldern)
    document.addEventListener('keydown', (e) => {
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || typeof currentPage === 'undefined' || currentPage !== 'dateien') return;
      const t = e.target;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) || document.querySelector('dialog[open]')) return;
      e.preventDefault(); $('da-suche').focus();
    });
  }

  function schreibmodusSetzen(an) {
    st.schreibmodus = !!an;
    merken('cc-da-schreibmodus', an ? '1' : null);
    schreibmodusZeigen();
    details();
  }

  function tastatur(e) {
    const b = e.target.closest('.da-name');
    if (!b) return;
    const alle = [...document.querySelectorAll('#da-zeilen .da-name')];
    const i = alle.indexOf(b);
    const geh = (j) => { const z = alle[Math.max(0, Math.min(alle.length - 1, j))]; if (z) { z.focus(); z.closest('tr').scrollIntoView({ block: 'nearest' }); if (!handy()) waehlen(z.dataset.name, { zeigen: false }); } };
    const e2 = eintrag(b.dataset.name);
    switch (e.key) {
      case 'ArrowDown': e.preventDefault(); geh(i + 1); break;
      case 'ArrowUp': e.preventDefault(); if (i === 0) $('da-suche').focus(); else geh(i - 1); break;
      case 'Home': e.preventDefault(); geh(0); break;
      case 'End': e.preventDefault(); geh(alle.length - 1); break;
      case 'PageDown': e.preventDefault(); geh(i + 10); break;
      case 'PageUp': e.preventDefault(); geh(i - 10); break;
      case 'ArrowRight': if (e2 && istOrdner(e2)) { e.preventDefault(); aktivieren(b.dataset.name); } break;
      case 'Backspace': case 'ArrowLeft':
        if (st.daten.eltern) { e.preventDefault(); aktion('hoch'); }
        break;
      case 'F2': if (schreibenEintrag(e2)) { e.preventDefault(); nameDialog('umbenennen', b.dataset.name); } break;
      case 'Delete': if (schreibenEintrag(e2)) { e.preventDefault(); loeschenDialog(b.dataset.name); } break;
      default:
    }
  }
})();
