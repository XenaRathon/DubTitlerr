import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildRequestBody,
  checkShowPick,
  crossesMidnight,
  describeError,
  describeRun,
  describeSchedule,
  formatEpoch,
  formatSeason,
  formatWhen,
  scheduleBody,
  shortId,
  statusClass,
  validateForm,
  validateSchedule,
} from '../src/lib/runs.js';

test('statusClass maps each request status to its token', () => {
  assert.equal(statusClass('pending'), 'info');
  assert.equal(statusClass('running'), 'info');
  assert.equal(statusClass('done'), 'ok');
  assert.equal(statusClass('failed'), 'bad');
  assert.equal(statusClass('removed'), 'muted');
  assert.equal(typeof statusClass('bogus'), 'string');
});

test('buildRequestBody trims and omits blanks', () => {
  assert.deepEqual(buildRequestBody({ show: '  One Pace ', season: '', episodeRe: '', requireEng: false }), {
    show: 'One Pace',
  });
  assert.deepEqual(
    buildRequestBody({ show: 'One Pace', season: ' 3 ', episodeRe: 'E05', requireEng: true }),
    { show: 'One Pace', season: 3, episode_re: 'E05', require_eng: 1 },
  );
});

test('validateForm accepts a full and a minimal form', () => {
  assert.equal(validateForm({ show: 'One Pace', season: '3', episodeRe: 'E05' }), null);
  assert.equal(validateForm({ show: 'One Pace', season: '', episodeRe: '' }), null);
});

test('validateForm rejects bad show names', () => {
  for (const show of ['', '   ', 'a/b', 'a\\b', '..', 'a..b', 'has\nnewline', 'a=b', null, 5]) {
    assert.ok(typeof validateForm({ show, season: '', episodeRe: '' }) === 'string', JSON.stringify(show));
  }
});

test('validateForm needs a positive integer season when given', () => {
  for (const season of ['0', '-1', '1.5', 'abc']) {
    assert.ok(validateForm({ show: 'One Pace', season, episodeRe: '' }), season);
  }
  assert.equal(validateForm({ show: 'One Pace', season: '31', episodeRe: '' }), null);
});

test('validateForm caps the regex at 200 chars and needs it to compile', () => {
  assert.ok(validateForm({ show: 'One Pace', season: '', episodeRe: 'x'.repeat(201) }));
  assert.ok(validateForm({ show: 'One Pace', season: '', episodeRe: '(unclosed' }));
  assert.equal(validateForm({ show: 'One Pace', season: '', episodeRe: 'E0*5' }), null);
});

test('describeError names the admin-only refusal and the 409 id', () => {
  assert.equal(describeError(403, { error: 'admin only' }), 'Only administrators can do this.');
  assert.equal(describeError(403, { error: 'cross-site request refused' }), 'Not allowed.');
  assert.match(describeError(409, { existing_id: 'abc123' }), /abc123/);
  assert.match(describeError(401, { error: 'login required' }), /sign in again/i);
  assert.match(describeError(400, { error: 'show must not be empty' }), /show must not be empty/);
  assert.equal(typeof describeError(500, {}), 'string');
});

test('shortId keeps the trailing hex and formatWhen reads ISO time', () => {
  assert.equal(shortId('20261012T140000Z-a1b2c3d4'), 'a1b2c3d4');
  assert.equal(shortId('abc'), 'abc');
  assert.equal(shortId(''), '');
  assert.ok(formatWhen('2026-10-12T14:00:00+00:00').includes('2026'));
  assert.equal(formatWhen(null), '—');
  assert.equal(formatWhen('not a date'), '—');
});

test('validateSchedule accepts a full window and rejects bad fields', () => {
  assert.equal(
    validateSchedule({ enabled: true, open: '00:00', close: '10:00', tz: 'America/New_York' }),
    null,
  );
  assert.equal(validateSchedule({ enabled: false, open: '00:00', close: '00:00', tz: 'UTC' }), null);
  for (const bad of ['9:00', '24:00', '00:60', 'ab', '']) {
    assert.ok(validateSchedule({ enabled: true, open: bad, close: '10:00', tz: 'UTC' }), bad);
    assert.ok(validateSchedule({ enabled: true, open: '09:00', close: bad, tz: 'UTC' }), bad);
  }
  assert.ok(validateSchedule({ enabled: true, open: '09:00', close: '17:00', tz: '' }));
  assert.ok(validateSchedule({ enabled: true, open: '09:00', close: '17:00', tz: 'Mars/Olympus' }));
  assert.ok(validateSchedule({ enabled: 'yes', open: '09:00', close: '17:00', tz: 'UTC' }));
});

test('crossesMidnight compares zero-padded times', () => {
  assert.equal(crossesMidnight('22:00', '06:00'), true);
  assert.equal(crossesMidnight('09:00', '17:00'), false);
  assert.equal(crossesMidnight('09:00', '09:00'), false);
});

test('describeSchedule previews the window in one sentence', () => {
  assert.match(
    describeSchedule({ enabled: true, open: '00:00', close: '10:00', tz: 'America/New_York' }),
    /Runs only between 00:00 and 10:00 America\/New_York; requests wait outside that window/,
  );
  assert.match(
    describeSchedule({ enabled: true, open: '22:00', close: '06:00', tz: 'UTC' }),
    /Window crosses midnight/,
  );
  assert.ok(
    !describeSchedule({ enabled: true, open: '09:00', close: '17:00', tz: 'UTC' }).includes('midnight'),
  );
  assert.match(describeSchedule({ enabled: false, open: '00:00', close: '00:00', tz: 'UTC' }), /off/i);
});

test('scheduleBody trims strings and keeps the boolean', () => {
  assert.deepEqual(scheduleBody({ enabled: true, open: ' 09:00 ', close: '17:00 ', tz: ' UTC ' }), {
    enabled: true,
    open: '09:00',
    close: '17:00',
    tz: 'UTC',
  });
});

test('checkShowPick requires a listed show when the list is known, and allows free text when it is not', () => {
  assert.equal(checkShowPick('Neon Harbor', ['Alpha', 'Neon Harbor']), null);
  assert.equal(checkShowPick('  Neon Harbor ', ['Neon Harbor']), null);
  assert.match(checkShowPick('Neon', ['Neon Harbor']), /Pick a show from the list/);
  assert.equal(checkShowPick('Anything', []), null);
  // Show directories are case-sensitive on the server: a case-only match is refused, never sent as typed.
  assert.match(checkShowPick('one piece', ['One Piece']), /Pick a show from the list/);
});

test('buildRequestBody sends a {from, to} range only for a to season beyond the season', () => {
  const body = (season, seasonTo) => buildRequestBody({ show: 'One Pace', season, seasonTo, episodeRe: '' });
  assert.deepEqual(body('1', '3'), { show: 'One Pace', season: { from: 1, to: 3 } });
  assert.deepEqual(body(' 2 ', ' 4 '), { show: 'One Pace', season: { from: 2, to: 4 } });
  assert.deepEqual(body('3', ''), { show: 'One Pace', season: 3 });
  assert.deepEqual(body('3', '3'), { show: 'One Pace', season: 3 });
  assert.deepEqual(body('', '3'), { show: 'One Pace' });
});

test('validateForm mirrors the server on the to season', () => {
  const form = (season, seasonTo) => validateForm({ show: 'One Pace', season, seasonTo, episodeRe: '' });
  assert.equal(form('1', ''), null);
  assert.equal(form('1', '3'), null);
  assert.equal(form('2', '2'), null);
  assert.equal(form('1', '50'), null);
  assert.ok(form('1', '51'), 'span of 51');
  assert.ok(form('5', '55'), 'span of 51 from 5');
  assert.equal(form('5', '54'), null);
  assert.ok(form('3', '1'), 'to below from');
  for (const bad of ['0', '-1', '1.5', 'abc']) assert.ok(form('1', bad), bad);
  assert.ok(form('', '3'), 'to season without a season');
});

test('formatSeason shows S1\u2013S3 for a range, S3 for one season, a dash for the whole show', () => {
  assert.equal(formatSeason({ season: null, season_from: 1, season_to: 3 }), 'S1\u2013S3');
  assert.equal(formatSeason({ season: 3, season_from: 3, season_to: 3 }), 'S3');
  assert.equal(formatSeason({ season: 2 }), 'S2');
  assert.equal(formatSeason({ season: null }), '\u2014');
  assert.equal(formatSeason({ season: null, season_from: null, season_to: null }), '\u2014');
});

test('formatEpoch reads epoch seconds as local time and anything else as a dash', () => {
  assert.equal(formatEpoch(1700000000), new Date(1700000000 * 1000).toLocaleString());
  for (const bad of [undefined, null, '1700000000', Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.equal(formatEpoch(bad), '—', String(bad));
  }
});

test('describeRun: a running generate row shows show, episode and stage', () => {
  const row = { state: 'running', show: 'Frieren', episode: 'S01E03', stage: 'generate', updated_at: 1 };
  assert.deepEqual(describeRun(row), {
    kind: 'running',
    label: 'running',
    detail: 'Frieren · S01E03 · generate',
  });
});

test('describeRun: a generate row between episodes (no episode yet) shows show and stage', () => {
  const row = { state: 'running', show: 'Frieren', episode: null, stage: 'mine' };
  assert.deepEqual(describeRun(row), { kind: 'running', label: 'running', detail: 'Frieren · mine' });
});

test('describeRun: a running merge row has no show and shows episode and stage', () => {
  for (const stage of ['repair', 'signs', 'mux']) {
    const row = { state: 'running', episode: 'ep01', stage };
    assert.deepEqual(describeRun(row), { kind: 'running', label: 'running', detail: `ep01 · ${stage}` });
  }
});

test('describeRun: idle', () => {
  assert.deepEqual(describeRun({ state: 'idle', updated_at: 5 }), {
    kind: 'idle',
    label: 'idle',
    detail: '',
  });
});

test('describeRun: unknown for a missing, failed or odd row', () => {
  const unknown = { kind: 'unknown', label: 'unknown', detail: '' };
  for (const row of [
    { state: 'unknown' },
    null,
    undefined,
    'x',
    {},
    { state: 'running' },
    { state: 'busy', stage: 'mux' },
  ]) {
    assert.deepEqual(describeRun(row), unknown, JSON.stringify(row));
  }
});

test('describeRun: a stale row says since when and keeps what it was doing', () => {
  const row = {
    state: 'running',
    show: 'Frieren',
    episode: 'S01E03',
    stage: 'generate',
    updated_at: 1700000000,
    stale: true,
  };
  assert.deepEqual(describeRun(row), {
    kind: 'stale',
    label: `stale since ${new Date(1700000000 * 1000).toLocaleString()}`,
    detail: 'Frieren · S01E03 · generate',
  });
  assert.equal(
    describeRun({ state: 'running', episode: 'ep01', stage: 'mux', stale: true }).label,
    'stale since —',
  );
});

test('describeRun: only a boolean true makes a row stale', () => {
  const row = { state: 'running', episode: 'ep01', stage: 'mux' };
  for (const stale of [false, 'true', 1, undefined])
    assert.equal(describeRun({ ...row, stale }).kind, 'running');
});
