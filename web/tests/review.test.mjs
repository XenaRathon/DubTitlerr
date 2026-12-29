import test from 'node:test';
import assert from 'node:assert/strict';
import {
  applySummary,
  blank,
  blockingCorrection,
  changedWordCount,
  diffParts,
  nextOpenIndex,
  removeReasons,
  savedDraftIds,
  shownOccurrence,
  reviewStatusLabel,
  reviewStatusTone,
  staleChangeLabel,
  timecode,
  verdictLabels,
} from '../src/review.ts';

test('diff preserves the exact original and proposed words including untrusted HTML', () => {
  const original = 'A <script>factory</script> is here.';
  const proposed = 'A needle is here.';
  assert.equal(
    diffParts(original, proposed, 'original')
      .map((p) => p.value)
      .join(''),
    original,
  );
  assert.equal(
    diffParts(original, proposed, 'proposed')
      .map((p) => p.value)
      .join(''),
    proposed,
  );
  assert.ok(diffParts(original, proposed, 'original').some((p) => p.removed));
  assert.ok(diffParts(original, proposed, 'proposed').some((p) => p.added));
});
test('invisible-only corrections are not usable', () => {
  for (const value of ['', '  \n\t', '\u200b\u2060\ufeff']) assert.equal(blank(value), true);
  assert.equal(blank('We need a factory.'), false);
});
test('timestamps are useful seek targets', () => {
  assert.equal(timecode(125.9), '2:05');
  assert.equal(timecode(0), '0:00');
});
test('timecode shows hours from 3600 s and survives bad input', () => {
  assert.equal(timecode(3600), '1:00:00');
  assert.equal(timecode(4500), '1:15:00');
  assert.equal(timecode(3599.9), '59:59');
  assert.equal(timecode(59.9), '0:59');
  assert.equal(timecode(-5), '0:00');
  assert.equal(timecode(NaN), '0:00');
  assert.equal(timecode(Infinity), '0:00');
});
test('nextOpenIndex moves to the next unstaged row and stays put at the end', () => {
  const ids = ['a', 'b', 'c', 'd'];
  const staged = (set) => (id) => set.has(id);
  assert.equal(nextOpenIndex(ids, staged(new Set(['a'])), 0), 1);
  assert.equal(nextOpenIndex(ids, staged(new Set(['a', 'b'])), 0), 2);
  assert.equal(nextOpenIndex(ids, staged(new Set(['a', 'c'])), 0), 1);
  assert.equal(nextOpenIndex(ids, staged(new Set(['c'])), 1), 3, 'skips a later staged row');
  assert.equal(nextOpenIndex(ids, staged(new Set(['c', 'd'])), 2), 2, 'nothing open after: stay');
  assert.equal(nextOpenIndex(ids, staged(new Set(['a'])), 3), 3, 'no wrap to an open row before');
  assert.equal(nextOpenIndex([], staged(new Set()), -1), -1);
});

test('changedWordCount counts only words removed from the original, not inserted ones', () => {
  assert.equal(changedWordCount('The blue compass is ours.', 'The compass is ours.'), 1);
  assert.equal(changedWordCount('Wait me', 'Wait for me'), 0, 'a pure insertion removes no original words');
  assert.equal(changedWordCount('Meet me at the harbor', 'Meet me at the harbor.'), 0);
});

test('a blank correction identifies the row that blocks saving', () => {
  const rows = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
  const drafts = {
    a: { verdict: 'reject', text: '' },
    b: { verdict: 'correct', text: ' \u200b' },
    c: { verdict: 'accept', text: '' },
  };
  assert.equal(blockingCorrection(rows, drafts), rows[1]);
  assert.equal(
    blockingCorrection(rows, { a: { verdict: 'correct', text: 'We need a factory.' } }),
    undefined,
  );
  assert.equal(blockingCorrection([], {}), undefined);
});

test('remove line has a verdict label and the optional reason choices', () => {
  assert.equal(verdictLabels.remove, 'Remove line');
  assert.deepEqual(
    removeReasons.map((r) => r.value),
    ['', 'lyrics', 'unintelligible', 'not_speech'],
  );
  assert.deepEqual(
    removeReasons.map((r) => r.label),
    ['No reason', 'Lyrics', 'Unintelligible', 'Not speech'],
  );
});

test('the apply message says queued only when the server queued a rebuild', () => {
  const queued = applySummary({ changed: 2, queued: true });
  assert.match(queued, /2 matching card/);
  assert.match(queued, /remux queued/);
  const notQueued = applySummary({ changed: 2, queued: false, queue_error: 'no SxxEyy' });
  assert.match(notQueued, /2 matching card/);
  assert.match(notQueued, /not queued/);
  assert.match(notQueued, /no SxxEyy/);
  assert.doesNotMatch(notQueued, /remux queued/);
  assert.equal(applySummary({ changed: 0 }), 'No matching saved decisions to apply.');
  assert.doesNotMatch(applySummary({ changed: 0, queued: true }), /queued/);
});

test('review status labels and tones cover the three derived states', () => {
  assert.equal(reviewStatusLabel('reviewed'), 'Fully reviewed');
  assert.equal(reviewStatusLabel('partially_reviewed'), 'Partially reviewed');
  assert.equal(reviewStatusLabel('unreviewed'), 'Not reviewed');
  assert.equal(reviewStatusLabel('anything else'), 'Not reviewed');
  assert.equal(reviewStatusTone('reviewed'), 'ok');
  assert.equal(reviewStatusTone('partially_reviewed'), 'info');
  assert.equal(reviewStatusTone('unreviewed'), 'muted');
});

test('stale saved changes label their saved change by kind', () => {
  assert.equal(
    staleChangeLabel({ kind: 'correction', saved_change: 'Yes, sir.' }),
    'Saved correction: Yes, sir.',
  );
  assert.equal(
    staleChangeLabel({ kind: 'removal', saved_change: 'removed (lyrics)' }),
    'Saved change: removed (lyrics)',
  );
  assert.equal(
    staleChangeLabel({ kind: 'restore', saved_change: 'restore requested' }),
    'Saved change: restore requested',
  );
});

test('#381: a staged removal decides which occurrence is shown', () => {
  const starts = [2, 5, 8];
  assert.equal(shownOccurrence(starts, { verdict: 'remove', line_start: 8 }, 0), 2);
  assert.equal(shownOccurrence(starts, { verdict: 'accept' }, 1), 1);
  assert.equal(shownOccurrence(starts, undefined, 1), 1);
  assert.equal(shownOccurrence(starts, { verdict: 'remove', line_start: 99 }, 1), 1);
});

test('#381: after a save only the choices the server accepted stop being staged', () => {
  const sent = [{ id: 'a', index: 0 }, { id: 'b', index: 1 }, { id: 'c' }];
  assert.deepEqual(savedDraftIds(sent, []), ['a', 'b', 'c']);
  assert.deepEqual(savedDraftIds(sent, [{ index: 1 }, { id: 'c' }]), ['a']);
  // A failure that names no line could be any of them: drop nothing.
  assert.deepEqual(savedDraftIds(sent, [{ id: null }]), []);
  assert.deepEqual(savedDraftIds(sent, [{ index: null }]), []);
});
