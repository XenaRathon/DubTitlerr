import { expect, test, type Page } from '@playwright/test';
import { fileURLToPath } from 'node:url';
import fs from 'node:fs';
import path from 'node:path';
import { API_KEY, openSignedIn, reset } from './helpers';

const SHOTS = fileURLToPath(new URL('../../../../.team/review/20261228-review-all-lines/', import.meta.url));
const headers = { 'X-Api-Key': API_KEY };

interface QueueEntry {
  index: number;
  id: string;
  offered: string[];
  starts?: number[];
}

interface EpisodeRow {
  stem: string;
  name: string;
}

test.beforeEach(async ({ request }) => {
  await reset(request);
});

async function resolveQueue(page: Page, stem: string) {
  const response = await page.request.get('/api/episode?stem=' + encodeURIComponent(stem), { headers });
  const data = (await response.json()) as { entries: QueueEntry[] };
  const decisions = data.entries.map((entry) => ({
    index: entry.index,
    id: entry.id,
    verdict: entry.offered.includes('accept') ? 'accept' : 'reject',
    ...(entry.starts?.length ? { line_start: entry.starts[0] } : {}),
  }));
  if (!decisions.length) return;
  const saved = await page.request.post('/api/decide', { headers, data: { stem, decisions } });
  expect(saved.ok()).toBe(true);
}

test('show all lines, judge a non-queued line, declare reviewed and see a card change drop it', async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  const width = page.viewportSize()!.width;
  fs.mkdirSync(SHOTS, { recursive: true });
  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await expect(page.getByTestId('evidence')).toBeVisible();

  const episodes = (await (await page.request.get('/api/episodes', { headers })).json()) as {
    episodes: EpisodeRow[];
  };
  const stem = episodes.episodes.find((ep) => ep.name.includes('S01E01'))!.stem;

  const status = page.getByTestId('review-status');
  await expect(status).toContainText('Not reviewed');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();
  await expect(status).toContainText('queued lines still open');

  await resolveQueue(page, stem);
  await page.getByRole('button', { name: 'Refresh queue' }).click();
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeEnabled();

  await page.getByRole('button', { name: 'Show all lines' }).click();
  const allLines = page.getByTestId('all-lines');
  await expect(allLines).toBeVisible();
  await expect(allLines.locator('.all-line')).toHaveCount(4);

  // A correction that cannot fit its card blocks the declaration with a reason.
  const waitRow = allLines.locator('.all-line', { hasText: 'Wait for me!' });
  await waitRow.getByRole('button', { name: 'Write correction' }).click();
  await waitRow.getByLabel(/Correct line at/).fill('X'.repeat(260));
  await waitRow.getByRole('button', { name: 'Save correction' }).click();
  await expect(status).toContainText('does not fit its card and is not on screen');
  await expect(allLines.locator('.all-line', { hasText: 'Wait for me!' })).toContainText('Not on screen');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();
  await page.screenshot({ path: path.join(SHOTS, `review-all-lines-blocked-${width}.png`), fullPage: true });

  // Typing the original back clears the unusable correction.
  await allLines
    .locator('.all-line', { hasText: 'Wait for me!' })
    .getByRole('button', { name: 'Write correction' })
    .click();
  await page.getByLabel(/Correct line at/).fill('Wait for me!');
  await allLines
    .locator('.all-line', { hasText: 'Wait for me!' })
    .getByRole('button', { name: 'Save correction' })
    .click();
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeEnabled();

  // Remove and restore a line from the all-lines list.
  const harborRow = allLines.locator('.all-line', { hasText: 'Meet me at the harbor.' });
  await harborRow.getByRole('button', { name: 'Remove line' }).click();
  await harborRow.getByLabel(/Reason for removing line/).selectOption('lyrics');
  await harborRow.getByRole('button', { name: 'Remove this line' }).click();
  await expect(allLines.locator('.all-line')).toHaveCount(3);
  await expect(page.getByRole('heading', { name: 'Removed lines' })).toBeVisible();
  await expect(page.locator('.removed-lines')).toContainText('meet me at the harbor');
  await page.getByRole('button', { name: /Restore line at .*meet me at the harbor/i }).click();
  await expect(page.getByRole('heading', { name: 'Removed lines' })).toHaveCount(0);
  await expect(allLines.locator('.all-line')).toHaveCount(4);

  // Correct a non-queued line.
  const compassRow = allLines.locator('.all-line', { hasText: 'The compass is ours.' });
  await compassRow.getByRole('button', { name: 'Write correction' }).click();
  await compassRow.getByLabel(/Correct line at/).fill('The compass belongs to us.');
  await compassRow.getByRole('button', { name: 'Save correction' }).click();
  await expect(allLines.locator('.all-line', { hasText: 'The compass belongs to us.' })).toContainText(
    'Checked',
  );
  await page.screenshot({ path: path.join(SHOTS, `review-all-lines-${width}.png`), fullPage: true });

  // Declare with confirmation; every line becomes checked in one write.
  expect(status).toBeTruthy();
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Declare fully reviewed' }).click();
  await expect(page.getByTestId('review-status')).toContainText('Fully reviewed');
  await expect(page.getByTestId('review-status')).toContainText('4 of 4 lines checked');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();
  await page.screenshot({ path: path.join(SHOTS, `review-declared-${width}.png`), fullPage: true });

  // A later edit drops the declaration and says so on the page.
  await allLines
    .locator('.all-line', { hasText: 'The compass belongs to us.' })
    .getByRole('button', { name: 'Write correction' })
    .click();
  await page.getByLabel(/Correct line at/).fill('The compass is ours again.');
  await page.getByRole('button', { name: 'Save correction' }).click();
  await expect(page.getByTestId('review-status')).toContainText('Declaration dropped');
  await expect(page.getByTestId('review-status')).toContainText('edited');
  await expect(page.getByTestId('review-status')).not.toContainText('Fully reviewed');
  await page.screenshot({ path: path.join(SHOTS, `review-dropped-${width}.png`), fullPage: true });

  // Redeclare, then a pipeline card change (new transcription / glossary pass) drops it too.
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Declare fully reviewed' }).click();
  await expect(page.getByTestId('review-status')).toContainText('Fully reviewed');
  const changed = await page.request.post('/__test/change-card', {
    headers,
    data: { stem, index: 0, text: 'We are looking for the factory.' },
  });
  expect(changed.ok()).toBe(true);
  await page.getByRole('button', { name: 'Refresh queue' }).click();
  await expect(page.getByTestId('review-status')).toContainText('Declaration dropped');
  await expect(page.getByTestId('review-status')).toContainText('card changed');
  await expect(page.getByTestId('review-status')).not.toContainText('Fully reviewed');
  await expect(page.getByTestId('all-lines')).toContainText('We are looking for the factory.');
  await page.screenshot({ path: path.join(SHOTS, `review-pipeline-change-${width}.png`), fullPage: true });

  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(testInfo.project.name).toBeTruthy();
});
