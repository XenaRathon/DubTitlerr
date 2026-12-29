import { diffWordsWithSpace } from 'diff';

export const riskLabels = {
  words: 'Words added / dropped',
  substitution: 'Word substitution',
  punctuation: 'Punctuation / case',
};
export const verdictLabels = {
  accept: 'Keep repair',
  reject: 'Keep original',
  correct: 'Write correction',
  force: 'Override guard',
  remove: 'Remove line',
};
export const removeReasons = [
  { value: '', label: 'No reason' },
  { value: 'lyrics', label: 'Lyrics' },
  { value: 'unintelligible', label: 'Unintelligible' },
  { value: 'not_speech', label: 'Not speech' },
];
export function removeReasonLabel(value: string) {
  return removeReasons.find((option) => option.value === value)?.label ?? value;
}
export function staleChangeLabel(change: { kind: string; saved_change: string }) {
  if (change.kind === 'correction') {
    return change.saved_change ? `Saved correction: ${change.saved_change}` : 'Saved correction';
  }
  return `Saved change: ${change.saved_change}`;
}
export function timecode(seconds: number) {
  const s = Number.isFinite(seconds) ? Math.max(0, Math.floor(seconds)) : 0;
  const mm = Math.floor(s / 60) % 60;
  const ss = String(s % 60).padStart(2, '0');
  return s >= 3600
    ? `${Math.floor(s / 3600)}:${String(mm).padStart(2, '0')}:${ss}`
    : `${Math.floor(s / 60)}:${ss}`;
}
/** Index of the next row after `from` that has no staged verdict; `from` itself when none follows (no wrap). */
export function nextOpenIndex(ids: string[], isStaged: (id: string) => boolean, from: number) {
  for (let i = from + 1; i < ids.length; i++) if (!isStaged(ids[i])) return i;
  return from;
}
export function diffParts(original: string, proposed: string, side: 'original' | 'proposed') {
  return diffWordsWithSpace(original, proposed).filter((p) => (side === 'original' ? !p.added : !p.removed));
}
export function reviewStatusLabel(status: string) {
  if (status === 'reviewed') return 'Fully reviewed';
  if (status === 'partially_reviewed') return 'Partially reviewed';
  return 'Not reviewed';
}
export function reviewStatusTone(status: string) {
  if (status === 'reviewed') return 'ok';
  if (status === 'partially_reviewed') return 'info';
  return 'muted';
}
export function blank(text: string) {
  return !/[^\s\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/u.test(text);
}

/** Count the words the repair removes from the original transcript (real diff data, no estimate). */
export function changedWordCount(original: string, proposed: string) {
  return diffParts(original, proposed, 'original')
    .filter((p) => p.removed)
    .reduce((n, p) => n + (p.value.match(/[\p{L}\p{N}]+/gu)?.length ?? 0), 0);
}

/** The message after Apply. Says queued only when the server queued a rebuild request. */
export function applySummary(result: { changed: number; queued?: boolean; queue_error?: string }) {
  if (!result.changed) return 'No matching saved decisions to apply.';
  if (result.queued) return `${result.changed} matching card(s); subtitles rebuilt and remux queued.`;
  return `${result.changed} matching card(s); subtitles rebuilt, but the rebuild was not queued${result.queue_error ? `: ${result.queue_error}` : ''}.`;
}

/** The first staged correction with no visible text, i.e. the row that blocks a save. */
export function blockingCorrection<T extends { id: string }>(
  rows: T[],
  drafts: Record<string, { verdict: string; text: string }>,
): T | undefined {
  return rows.find((row) => drafts[row.id]?.verdict === 'correct' && blank(drafts[row.id].text));
}

/** The occurrence the page shows and plays: a staged Remove names one card, and that card wins over the selector. */
export function shownOccurrence(
  starts: number[],
  draft: { verdict: string; line_start?: number } | undefined,
  selected: number,
): number {
  const staged = draft?.verdict === 'remove' ? starts.indexOf(draft.line_start ?? NaN) : -1;
  return staged >= 0 ? staged : selected;
}

/** The rows whose staged choice a save accepted: everything sent, minus the rows the server refused. A refusal that names
 * no row could be any of them, so then none is reported. */
export function savedDraftIds(
  sent: { id: string; index?: number }[],
  errors: { id?: string | null; index?: number | null }[],
): string[] {
  if (errors.some((e) => typeof e.id !== 'string' && typeof e.index !== 'number')) return [];
  return sent
    .filter(
      (row) => !errors.some((e) => e.id === row.id || (row.index !== undefined && e.index === row.index)),
    )
    .map((row) => row.id);
}
