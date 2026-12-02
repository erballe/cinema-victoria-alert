// Test della logica pura di src/Code.js: `node --test tests/`
const test = require('node:test');
const assert = require('node:assert/strict');
const C = require('../src/Code.js');

const NOW = new Date('2026-12-02T12:00:00Z');

function ev(id, title, orig, year = '2026', shows = [['2026-12-16T00:01:00', 1]]) {
  return { EventId: id, Title: title, OriginalTitle: orig, Year: year,
    Days: shows.map(([s, pid]) => ({ Day: s.slice(0, 10) + 'T00:00:00',
      Performances: [{ PerformanceId: pid, StartTime: s, ScreenName: 'SALA 1' }] })) };
}
const webtic = (events) => JSON.stringify({ DS: { Scheduling: JSON.stringify({ LocalId: 5103, Events: events }) } });
const site = (items) => '<main><h1>Eventi</h1>' + items.map(([slug, title, date]) =>
  `<div class="inprogrammazione" data-month="12"><div class="titolo"><a href="/event/${slug}" title="${slug}">\n\t\t${title}\t\t</a></div>` +
  `<div class="data_uscita">\n\t\t${date}\t\t</div></div>`).join('') + '</main>';

const BASE = [
  ev(7401, 'Avengers: Doomsday', 'Avengers: Doomsday'),
  ev(7386, 'Premiere - Avengers: Doomsday', 'Avengers: Doomsday', '2026', [['2026-12-16T00:02:00', 10]]),
  ev(7383, 'Premiere - Avengers: Doomsday I.V.', 'Avengers: Doomsday', '2026', [['2026-12-16T00:01:00', 11]]),
  ev(7384, 'Premiere - (O.V.) Avengers: Doomsday', 'Avengers: Doomsday'),
  ev(7519, 'Buddy', 'Buddy'),
  ev(7529, 'Premiere - Shrek - 25° Anniversario', 'Shrek', '2001'),
  ev(7512, 'Shrek - 25° Anniversario', 'Shrek', '2001'),
  ev(7528, 'La Notte Delle Fragole - Ospiti In Sala', 'La notte delle fragole'),
  ev(7517, 'La Notte Delle Fragole', 'La notte delle fragole'),
  ev(7408, 'Die Hard', 'Die Hard', '1988'),
  ev(7522, 'Dune (Re-Release)', 'Dune re-release', '2021'),
  ev(7472, 'Dune - Parte Tre', 'Dune: Part Three'),
];
const SITE = [
  ['premiere-shrek-25-anniversario', 'Premiere Shrek - 25mo anniversario', '03.12.2026'],
  ['ospiti-in-sala-la-notte-delle-fragole', 'Ospiti in sala - La notte delle fragole', '05.12.2026'],
  ['pijiama-party', 'Pijiama Party', '07.12.2026'],
  ['premiere-avengers-doomsday', 'Premiere Avengers: Doomsday', '15.12.2026'],
];
const baseline = () => C.computeAlerts({}, webtic(BASE), site(SITE), NOW);
const clone = (o) => JSON.parse(JSON.stringify(o));

test('primo giro: un avviso per film, solo eventi speciali', () => {
  const { alerts } = baseline();
  const films = alerts.filter((a) => a.kind === 'film').map((a) => C.displayName(a.group)).sort();
  assert.equal(films.length, 5, films.join(' | '));
  assert.ok(!films.includes('Buddy'));
  assert.deepEqual(alerts.filter((a) => a.kind === 'site').map((a) => a.event.title), ['Pijiama Party']);
  const av = alerts.find((a) => a.kind === 'film' && a.group.key === 'avengers doomsday');
  assert.equal(av.group.versions.length, 3);
});

test('secondo giro uguale: nessun avviso (anche dopo serializzazione)', () => {
  const { state } = baseline();
  assert.deepEqual(C.computeAlerts(clone(state), webtic(BASE), site(SITE), NOW).alerts, []);
});

test('nuova versione di un film gia\' noto: nessun avviso', () => {
  const { state } = baseline();
  const more = BASE.concat([ev(7382, 'Premiere - Atmos Avengers: Doomsday I.V.', 'Avengers: Doomsday')]);
  assert.deepEqual(C.computeAlerts(clone(state), webtic(more), site(SITE), NOW).alerts, []);
});

test('nuova premiere: un solo avviso, con link di acquisto', () => {
  let { state } = baseline();
  const more = BASE.concat([
    ev(7600, 'Premiere - Avatar: Fire and Ash', 'Avatar: Fire and Ash', '2026', [['2026-12-18T20:00:00', 50]]),
    ev(7601, 'Premiere - Atmos Avatar: Fire and Ash', 'Avatar: Fire and Ash'),
  ]);
  const s2 = SITE.concat([['premiere-avatar', 'Premiere Avatar: Fire and Ash', '18.12.2026']]);
  const r = C.computeAlerts(clone(state), webtic(more), site(s2), NOW);
  assert.equal(r.alerts.length, 1);
  const m = C.render(r.alerts);
  assert.match(m.subject, /Avatar/);
  assert.ok(m.html.includes('/acquista/x/5103/7600/50/'));
  assert.ok(m.text.includes('ven 18/12 ore 20:00'));
  assert.deepEqual(C.computeAlerts(clone(r.state), webtic(more), site(s2), NOW).alerts, []);
});

test('prima sul sito, poi su Webtic: nessun doppione', () => {
  let { state } = baseline();
  const s2 = SITE.concat([['premiere-zootropolis-2', 'Premiere Zootropolis 2', '20.12.2026']]);
  let r = C.computeAlerts(clone(state), webtic(BASE), site(s2), NOW);
  assert.deepEqual(r.alerts.map((a) => a.kind), ['site']);
  r = C.computeAlerts(clone(r.state), webtic(BASE.concat([ev(7700, 'Premiere - Zootropolis 2', 'Zootropolis 2')])), site(s2), NOW);
  assert.deepEqual(r.alerts, []);
});

test('film normale nuovo: ignorato', () => {
  const { state } = baseline();
  const more = BASE.concat([ev(7800, 'Un Film Qualunque', 'Any Film')]);
  assert.deepEqual(C.computeAlerts(clone(state), webtic(more), site(SITE), NOW).alerts, []);
});

test('fonte giu\': lo stato resta', () => {
  const { state } = baseline();
  const r = C.computeAlerts(clone(state), null, site(SITE), NOW);
  assert.deepEqual(r.alerts, []);
  assert.ok(r.state.films['avengers doomsday']);
});

test('eventi vecchi vengono dimenticati', () => {
  const { state } = baseline();
  const later = new Date('2028-06-01T00:00:00Z');
  const r = C.computeAlerts(clone(state), null, null, later);
  assert.deepEqual(Object.keys(r.state.films), []);
  assert.deepEqual(Object.keys(r.state.site), []);
});

test('stato compatto per PropertiesService', () => {
  const { state } = baseline();
  assert.ok(JSON.stringify(state).length < 8000);
});
