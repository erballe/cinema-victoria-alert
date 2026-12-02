/**
 * Alert eventi speciali Victoria Cinema (Modena) - Google Apps Script.
 *
 * Ogni 10 minuti (trigger a tempo) legge:
 *   1. il JSON pubblico della biglietteria Webtic (localId 5103): se un evento
 *      e' li', e' gia' prenotabile;
 *   2. la pagina Eventi di victoriacinema.it, come seconda fonte.
 * Quando compare un nuovo evento speciale (premiere, anteprima, riedizione,
 * anniversario, live, ospiti in sala, evento della pagina Eventi...) manda
 * un'email all'account Google che ha installato lo script. Un solo avviso per
 * film: tutte le versioni (Atmos, O.V., I.V...) finiscono nella stessa email.
 *
 * Nessun indirizzo o dato personale nel codice: il destinatario e' sempre
 * l'utente che esegue lo script.
 *
 * Funzioni da usare dall'editor:
 *   setup()       crea il trigger ogni 10 minuti e fa il primo controllo
 *   testEmail()   manda un'email di prova
 *   check()       un controllo (lo chiama il trigger)
 *   resetState()  dimentica gli eventi gia' visti
 *   uninstall()   rimuove il trigger
 */

var CONFIG = {
  LOCAL_ID: 5103,
  SITE: 'https://www.victoriacinema.it',
  INTERVAL_MINUTES: 10,
  // Dopo quanti errori consecutivi di una fonte mandare un'email di avviso.
  FAIL_AFTER: 3,
  // Un film uscito da almeno N anni in programmazione e' una riedizione.
  OLD_FILM_YEARS: 2,
  // Dopo quanti giorni dimenticare un evento (per non riempire lo stato).
  FORGET_AFTER_DAYS: 400,
  TIMEZONE: 'Europe/Rome',
};
CONFIG.WEBTIC_URL = 'https://secure.webtic.it/api/wtjsonservices.ashx?localid=' +
  CONFIG.LOCAL_ID + '&trackid=1&wtid=getFullScheduling';
CONFIG.EVENTS_URL = CONFIG.SITE + '/content/eventi';

// Parole nel titolo che rendono "speciale" un evento.
var SPECIAL_RE = new RegExp([
  'premi[eè]re', 'anteprim', 're-?release', 'riedizion', 'restaur',
  'anniversari', '\\d+\\s*°?\\s*ann\\b', '\\b4k\\b', '\\blive\\b', 'ospit',
  'evento', 'marat', 'rassegn', 'special', 'party', 'talk', 'incontro', 'concert',
].join('|'), 'i');

// Parole di "versione" da togliere per raggruppare lo stesso film.
var NOISE_RE = /\b(premiere|anteprima|atmos|infinity vision|i\.?v\.?|o\.?v\.?|re-?release|4k|dolby|imax|3d|2d|ospiti in sala|v\.?m\.?\s*\d+|vm\s*\d+|original version|versione originale)\b/gi;

// ------------------------------------------------------------------ util

function norm(text) {
  var t = String(text || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  t = t.replace(NOISE_RE, ' ').replace(/\(\s*\)/g, ' ').replace(/[^a-z0-9]+/g, ' ');
  return t.replace(/\s+/g, ' ').trim();
}

function sameFilm(a, b) {
  if (!a || !b) return false;
  if (a === b) return true;
  var s = a.length <= b.length ? a : b;
  var l = a.length <= b.length ? b : a;
  return s.length >= 5 && l.indexOf(s) !== -1;
}

function isSpecial(title, year, nowYear) {
  var m = SPECIAL_RE.exec(title || '');
  if (m) return m[0].toLowerCase();
  var y = parseInt(year, 10);
  if (y && y <= nowYear - CONFIG.OLD_FILM_YEARS) return 'film del ' + y;
  return '';
}

var GIORNI = ['dom', 'lun', 'mar', 'mer', 'gio', 'ven', 'sab'];

function fmtDt(iso) {
  // "2026-12-16T00:01:00" e' gia' ora locale del cinema: niente fusi orari.
  var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || '');
  if (!m) return iso || '';
  var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return GIORNI[d.getUTCDay()] + ' ' + m[3] + '/' + m[2] + ' ore ' + m[4] + ':' + m[5];
}

function escapeHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function decodeEntities(s) {
  return String(s).replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#0?39;/g, "'")
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&#(\d+);/g, function (_, n) { return String.fromCharCode(+n); });
}

// --------------------------------------------------------------- sorgenti

function parseWebtic(raw) {
  var data = JSON.parse(raw);
  var sched = data.DS.Scheduling;
  if (typeof sched === 'string') sched = JSON.parse(sched);
  return (sched.Events || []).map(function (e) {
    var shows = [];
    (e.Days || []).forEach(function (day) {
      (day.Performances || []).forEach(function (p) {
        shows.push({ id: p.PerformanceId, start: p.StartTime || '', screen: p.ScreenName || p.Screen || '' });
      });
    });
    shows.sort(function (a, b) { return a.start < b.start ? -1 : a.start > b.start ? 1 : 0; });
    return {
      eventId: e.EventId,
      title: String(e.Title || '').trim(),
      originalTitle: String(e.OriginalTitle || '').trim(),
      year: e.Year,
      shows: shows,
    };
  });
}

function parseSiteEvents(page) {
  var re = /<a href="(\/event\/[^"]+)"[^>]*>\s*([\s\S]*?)\s*<\/a>[\s\S]*?class="data_uscita">\s*([^<]*?)\s*</g;
  var out = [], m;
  while ((m = re.exec(page)) !== null) {
    var href = m[1].replace(/\/$/, '');
    out.push({
      slug: href.split('/').pop(),
      url: CONFIG.SITE + m[1],
      title: decodeEntities(m[2].replace(/\s+/g, ' ')).trim(),
      date: m[3].trim(),
    });
  }
  return out;
}

// ----------------------------------------------------------------- logica

function groupWebtic(events, nowYear) {
  var groups = {};
  events.forEach(function (e) {
    var why = isSpecial(e.title, e.year, nowYear);
    if (!why) return;
    var key = norm(e.originalTitle) || norm(e.title);
    var g = groups[key] || (groups[key] = { key: key, names: {}, versions: [], reasons: {} });
    g.names[norm(e.title)] = true;
    g.names[key] = true;
    g.versions.push(e);
    g.reasons[why] = true;
  });
  return groups;
}

function displayName(group) {
  var titles = group.versions.map(function (v) { return v.title; });
  titles.sort(function (a, b) {
    var pa = /premi|atmos|o\.v|i\.v/i.test(a) ? 1 : 0, pb = /premi|atmos|o\.v|i\.v/i.test(b) ? 1 : 0;
    return pa - pb || a.length - b.length;
  });
  return titles[0] || group.key;
}

/**
 * Logica pura (testabile fuori da Apps Script).
 * state = { films: {key: {n: [nomi], t: titolo, s: data}}, site: {slug: {n, t, s}} }
 * Ritorna { alerts: [...], state: stato aggiornato }.
 */
function computeAlerts(state, webticRaw, siteRaw, now) {
  now = now || new Date();
  var nowYear = now.getFullYear();
  var today = now.toISOString().slice(0, 10);
  state.films = state.films || {};
  state.site = state.site || {};
  var alerts = [];

  function knownMatch(names) {
    var k, i, j;
    for (k in state.films) {
      var known = state.films[k].n || [k];
      for (i = 0; i < names.length; i++) for (j = 0; j < known.length; j++) {
        if (sameFilm(names[i], known[j])) return k;
      }
    }
    for (k in state.site) {
      for (i = 0; i < names.length; i++) if (sameFilm(names[i], state.site[k].n)) return 'site:' + k;
    }
    return null;
  }

  if (webticRaw != null) {
    var groups = groupWebtic(parseWebtic(webticRaw), nowYear);
    Object.keys(groups).forEach(function (key) {
      var g = groups[key];
      var names = Object.keys(g.names);
      var match = knownMatch(names);
      if (match && match.indexOf('site:') !== 0) {
        var merged = {};
        (state.films[match].n || []).concat(names).forEach(function (n) { merged[n] = true; });
        state.films[match].n = Object.keys(merged);
        return;
      }
      state.films[key] = { n: names, t: displayName(g), s: today };
      if (!match) alerts.push({ kind: 'film', group: g, reasons: Object.keys(g.reasons).sort() });
    });
  }

  if (siteRaw != null) {
    parseSiteEvents(siteRaw).forEach(function (ev) {
      if (state.site[ev.slug]) return;
      var n = norm(ev.title);
      var match = knownMatch([n]);
      state.site[ev.slug] = { n: n, t: ev.title, s: today };
      var dup = alerts.some(function (a) {
        return a.kind === 'film' && Object.keys(a.group.names).some(function (m) { return sameFilm(n, m); });
      });
      if (!match && !dup) alerts.push({ kind: 'site', event: ev });
    });
  }

  // Dimentica gli eventi molto vecchi per tenere piccolo lo stato.
  var limit = new Date(now.getTime() - CONFIG.FORGET_AFTER_DAYS * 864e5).toISOString().slice(0, 10);
  ['films', 'site'].forEach(function (k) {
    Object.keys(state[k]).forEach(function (id) { if (state[k][id].s < limit) delete state[k][id]; });
  });

  return { alerts: alerts, state: state };
}

function render(alerts) {
  var titles = [], html = [], text = [];
  alerts.forEach(function (a) {
    if (a.kind === 'film') {
      var g = a.group, name = displayName(g);
      titles.push(name);
      var versions = g.versions.slice().sort(function (x, y) {
        var sx = x.shows[0] ? x.shows[0].start : '', sy = y.shows[0] ? y.shows[0].start : '';
        return sx < sy ? -1 : sx > sy ? 1 : 0;
      });
      var li = [], tl = [];
      versions.forEach(function (v) {
        var s = v.shows;
        var first = s.length ? fmtDt(s[0].start) : 'orari non ancora pubblicati';
        var extra = s.length > 1 ? ' (+' + (s.length - 1) + ' altri spettacoli)' : '';
        var link = s.length
          ? CONFIG.SITE + '/acquista/x/' + CONFIG.LOCAL_ID + '/' + v.eventId + '/' + s[0].id + '/'
          : CONFIG.SITE + '/victoria-cinema';
        li.push('<li><b>' + escapeHtml(v.title) + '</b>: ' + escapeHtml(first + extra) +
          ' &middot; <a href="' + link + '">prenota</a></li>');
        tl.push('- ' + v.title + ': ' + first + extra + '\n  Prenota: ' + link);
      });
      var why = a.reasons.join(', ');
      html.push('<h3>' + escapeHtml(name) + '</h3><p style="color:#666">' + escapeHtml(why) + '</p><ul>' + li.join('') + '</ul>');
      text.push(name + '  [' + why + ']\n' + tl.join('\n'));
    } else {
      var ev = a.event;
      titles.push(ev.title);
      html.push('<h3>' + escapeHtml(ev.title) + '</h3><p>Pagina Eventi, ' + escapeHtml(ev.date) +
        ' &middot; <a href="' + ev.url + '">dettagli</a></p>');
      text.push(ev.title + '  [pagina Eventi, ' + ev.date + ']\n' + ev.url);
    }
  });
  var subject = titles.length === 1 ? 'Victoria: ' + titles[0]
    : 'Victoria: ' + titles.length + ' nuovi eventi (' + titles.slice(0, 3).join(', ') + (titles.length > 3 ? '...' : '') + ')';
  var footerH = '<p><a href="' + CONFIG.EVENTS_URL + '">Tutti gli eventi</a> &middot; <a href="' +
    CONFIG.SITE + '/victoria-cinema">Orari</a></p>';
  var footerT = '\n\nTutti gli eventi: ' + CONFIG.EVENTS_URL;
  return { subject: subject, html: html.join('') + footerH, text: text.join('\n\n') + footerT };
}

// ------------------------------------------------------ Apps Script (I/O)

var STATE_PREFIX = 'state_';
var CHUNK = 8000; // limite di 9 KB per singola proprieta'

function loadState_() {
  var props = PropertiesService.getScriptProperties();
  var n = parseInt(props.getProperty(STATE_PREFIX + 'count') || '0', 10);
  if (!n) return {};
  var s = '';
  for (var i = 0; i < n; i++) s += props.getProperty(STATE_PREFIX + i) || '';
  return JSON.parse(s);
}

function saveState_(state) {
  var props = PropertiesService.getScriptProperties();
  var s = JSON.stringify(state);
  var old = parseInt(props.getProperty(STATE_PREFIX + 'count') || '0', 10);
  var values = {}, n = Math.ceil(s.length / CHUNK) || 1;
  for (var i = 0; i < n; i++) values[STATE_PREFIX + i] = s.slice(i * CHUNK, (i + 1) * CHUNK);
  values[STATE_PREFIX + 'count'] = String(n);
  props.setProperties(values);
  for (var j = n; j < old; j++) props.deleteProperty(STATE_PREFIX + j);
}

function fetch_(name, url, state) {
  state.errors = state.errors || {};
  for (var attempt = 0; attempt < 2; attempt++) {
    try {
      var resp = UrlFetchApp.fetch(url, { muteHttpExceptions: true, followRedirects: true });
      if (resp.getResponseCode() === 200) {
        state.errors[name] = 0;
        return resp.getContentText('UTF-8');
      }
      console.warn(name + ': HTTP ' + resp.getResponseCode());
    } catch (e) {
      console.warn(name + ': ' + e);
    }
    Utilities.sleep(3000);
  }
  state.errors[name] = (state.errors[name] || 0) + 1;
  return null;
}

function me_() {
  return Session.getEffectiveUser().getEmail();
}

function send_(subject, html, text) {
  MailApp.sendEmail({ to: me_(), subject: subject, htmlBody: html, body: text, name: 'Alert Victoria' });
}

/** Un controllo. Lo chiama il trigger ogni 10 minuti. */
function check() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    var state = loadState_();
    var firstRun = !state.initialized;

    var webtic = fetch_('webtic', CONFIG.WEBTIC_URL, state);
    if (webtic != null) {
      try { parseWebtic(webtic); } catch (e) {
        console.warn('webtic: formato inatteso: ' + e);
        state.errors.webtic = (state.errors.webtic || 0) + 1;
        webtic = null;
      }
    }
    var site = fetch_('site', CONFIG.EVENTS_URL, state);
    if (site != null && !parseSiteEvents(site).length && site.indexOf('Eventi') === -1) {
      state.errors.site = (state.errors.site || 0) + 1;
      site = null;
    }

    if (firstRun && webtic == null) {
      saveState_(state);
      throw new Error('Primo avvio senza dati Webtic: riprovo al prossimo giro.');
    }

    var result = computeAlerts(state, webtic, site, new Date());
    state = result.state;

    if (firstRun) {
      state.initialized = new Date().toISOString();
      var titles = {};
      Object.keys(state.films).forEach(function (k) { titles[state.films[k].t] = true; });
      Object.keys(state.site).forEach(function (k) { titles[state.site[k].t] = true; });
      var list = Object.keys(titles).sort();
      send_('Victoria: monitoraggio attivo',
        '<p>Il monitoraggio è attivo: da ora ricevi un\'email per ogni nuovo evento speciale ' +
        'al Victoria Cinema, controllando ogni ' + CONFIG.INTERVAL_MINUTES + ' minuti.</p>' +
        '<p>Eventi speciali già in programma (non verranno riannunciati):</p><ul>' +
        list.map(function (t) { return '<li>' + escapeHtml(t) + '</li>'; }).join('') + '</ul>',
        'Monitoraggio attivo.\n\nEventi già in programma:\n' + list.map(function (t) { return '- ' + t; }).join('\n'));
    } else if (result.alerts.length) {
      var m = render(result.alerts);
      send_(m.subject, m.html, m.text);
      console.log('Inviato: ' + m.subject);
    } else {
      console.log('Nessun nuovo evento speciale.');
    }

    var broken = Object.keys(state.errors).filter(function (k) { return state.errors[k] === CONFIG.FAIL_AFTER; });
    if (broken.length) {
      send_('Victoria: monitoraggio in errore',
        '<p>La fonte <b>' + broken.join(', ') + '</b> non risponde da ' + CONFIG.FAIL_AFTER +
        ' controlli di fila. Il formato potrebbe essere cambiato: controlla le esecuzioni in Apps Script.</p>',
        'La fonte ' + broken.join(', ') + ' non risponde da ' + CONFIG.FAIL_AFTER + ' controlli di fila.');
    }
    saveState_(state);
  } finally {
    lock.releaseLock();
  }
}

/** Da lanciare una volta: crea il trigger e fa il primo controllo. */
function setup() {
  uninstall();
  ScriptApp.newTrigger('check').timeBased().everyMinutes(CONFIG.INTERVAL_MINUTES).create();
  check();
}

/** Rimuove il trigger (il monitoraggio si ferma). */
function uninstall() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'check') ScriptApp.deleteTrigger(t);
  });
}

/** Manda un'email di prova all'utente che esegue lo script. */
function testEmail() {
  send_('Victoria: email di prova',
    '<p>Se leggi questa email, gli alert del Victoria Cinema sono configurati correttamente.</p>',
    'Se leggi questa email, gli alert del Victoria Cinema sono configurati correttamente.');
}

/** Dimentica gli eventi gia' visti: al prossimo controllo riparte da zero. */
function resetState() {
  var props = PropertiesService.getScriptProperties();
  Object.keys(props.getProperties()).forEach(function (k) {
    if (k.indexOf(STATE_PREFIX) === 0) props.deleteProperty(k);
  });
}

// Esporta la logica pura per i test in Node (ignorato da Apps Script).
if (typeof module !== 'undefined') {
  module.exports = { norm: norm, sameFilm: sameFilm, isSpecial: isSpecial, fmtDt: fmtDt, parseWebtic: parseWebtic,
    parseSiteEvents: parseSiteEvents, computeAlerts: computeAlerts, render: render, displayName: displayName };
}
