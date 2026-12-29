import AxeBuilder from '@axe-core/playwright';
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

async function neutraliseStickyForCapture(page: Page) {
  // Scrolling viewport captures in steps so every screenshot stays readable; sticky chrome is
  // put in normal flow for the capture so it never covers a step. CSP forbids <style> injection,
  // so the loaded stylesheet is amended through CSSOM.
  await page.evaluate(() => {
    const rules = [
      '.topbar { position: static !important; }',
      '.save-bar { position: static !important; }',
      '@media (min-width: 769px) { .sidebar { position: static !important; inset: auto !important; height: auto !important; align-self: stretch; } .main-shell { margin-left: 0 !important; width: auto !important; flex: 1 1 0; min-width: 0; } }',
      '@media (max-width: 768px) { .sidebar { display: none !important; } .main-shell { margin-left: 0 !important; width: 100% !important; } }',
    ];
    for (const sheet of Array.from(document.styleSheets)) {
      try {
        for (const rule of rules) sheet.insertRule(rule, sheet.cssRules.length);
      } catch {
        // a cross-origin or read-only sheet is skipped
      }
    }
  });
}

async function setReviewViewport(page: Page) {
  const currentWidth = page.viewportSize()?.width ?? 1440;
  await page.setViewportSize(
    currentWidth >= 1000 ? { width: 1440, height: 900 } : { width: 390, height: 844 },
  );
}

async function captureViewportSteps(page: Page, name: string) {
  const width = page.viewportSize()!.width;
  await page.evaluate(() => window.scrollTo(0, 0));
  const { height, total } = await page.evaluate(() => ({
    height: window.innerHeight,
    total: document.documentElement.scrollHeight,
  }));
  const steps = Math.max(1, Math.ceil(total / height));
  for (let i = 0; i < steps; i++) {
    await page.evaluate((y) => window.scrollTo(0, y), i * height);
    await page.waitForTimeout(80);
    await page.screenshot({
      path: path.join(SHOTS, `${name}-${width}-${i + 1}.png`),
      fullPage: false,
      scale: 'css',
    });
  }
  await page.evaluate(() => window.scrollTo(0, 0));
}

async function applySaved(page: Page) {
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Apply saved decisions' }).click();
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeEnabled();
}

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
  fs.mkdirSync(SHOTS, { recursive: true });
  await setReviewViewport(page);
  await openSignedIn(page, '');
  await neutraliseStickyForCapture(page);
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
  // Accepted queue proposals are not human corrections, so no Correction row is shown.
  await expect(allLines.locator('.all-line-correction')).toHaveCount(0);

  // A correction that cannot fit its card blocks the declaration with a reason; it differs
  // from the line on screen, so the attempted wording is shown beside the warning.
  const waitRow = allLines.locator('.all-line', { hasText: 'Wait for me!' });
  await waitRow.getByRole('button', { name: 'Write correction' }).click();
  await waitRow.getByLabel(/Correct line at/).fill('X'.repeat(260));
  await waitRow.getByRole('button', { name: 'Save correction' }).click();
  await expect(status).toContainText('does not fit its card and is not on screen');
  await expect(allLines.locator('.all-line', { hasText: 'Wait for me!' })).toContainText('Not on screen');
  await expect(
    allLines.locator('.all-line', { hasText: 'Wait for me!' }).locator('.all-line-correction'),
  ).toContainText('Correction: X');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();
  await captureViewportSteps(page, 'review-all-lines-blocked');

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
  await expect(allLines.locator('.all-line-correction')).toHaveCount(0);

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
  // The line already shows the corrected wording, so no duplicate Correction row is shown.
  await expect(allLines.locator('.all-line-correction')).toHaveCount(0);
  // Saving is not enough: declaring waits until Apply writes the correction into the .srt.
  await expect(status).toContainText('not in the last Apply');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();
  await applySaved(page);
  await expect(status).not.toContainText('not in the last Apply');
  await captureViewportSteps(page, 'review-all-lines');

  // Declare with confirmation; every line becomes checked in one write.
  expect(status).toBeTruthy();
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Declare fully reviewed' }).click();
  await expect(page.getByTestId('review-status')).toContainText('Fully reviewed');
  await expect(page.getByTestId('review-status')).toContainText('4 of 4 lines checked');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();
  // Declaring must not drop the still-open episode from the left list.
  const declaredButton = page.locator('.episode', { hasText: 'Neon Harbor - S01E01' });
  await expect(declaredButton).toBeVisible();
  await expect(declaredButton.locator('.episode-pill')).toHaveText('fully reviewed');
  await captureViewportSteps(page, 'review-declared');

  // A later edit drops the declaration and says so on the page.
  await allLines
    .locator('.all-line', { hasText: 'The compass belongs to us.' })
    .getByRole('button', { name: 'Write correction' })
    .click();
  await page.getByLabel(/Correct line at/).fill('The compass is ours again.');
  await page.getByRole('button', { name: 'Save correction' }).click();
  await expect(page.getByTestId('review-status')).toContainText('Declaration dropped');
  await expect(page.getByTestId('review-status')).toContainText('edited');
  await expect(page.getByTestId('review-status')).toContainText('not in the last Apply');
  await expect(page.getByTestId('review-status')).not.toContainText('Fully reviewed');
  await captureViewportSteps(page, 'review-dropped');

  // Apply the edit, redeclare, then a pipeline card change (new transcription / glossary pass) drops it too.
  await applySaved(page);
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
  await captureViewportSteps(page, 'review-pipeline-change');

  const chrome = await page.evaluate(() => {
    const top = document.querySelector('.topbar');
    const side = document.querySelector('.sidebar');
    return {
      top: top ? getComputedStyle(top).position : '',
      sidePosition: side ? getComputedStyle(side).position : '',
      sideDisplay: side ? getComputedStyle(side).display : '',
    };
  });
  expect(chrome.top).toBe('static');
  expect(chrome.sidePosition === 'static' || chrome.sideDisplay === 'none').toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(testInfo.project.name).toBeTruthy();
});

test('include episodes with nothing to review lists an untouched episode and its lines', async ({ page }) => {
  test.setTimeout(90_000);
  fs.mkdirSync(SHOTS, { recursive: true });
  await setReviewViewport(page);
  const emptyFixture = await page.request.post('/__test/empty-episode', { headers });
  expect(emptyFixture.ok()).toBe(true);
  await openSignedIn(page, '');
  await neutraliseStickyForCapture(page);
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await expect(page.locator('.episode', { hasText: 'Neon Harbor - S01E03' })).toHaveCount(0);
  const toggle = page.getByLabel('Include episodes with nothing to review');
  await expect(toggle).toBeVisible();
  await expect(toggle).not.toBeChecked();
  await captureViewportSteps(page, 'review-empty-toggle-off');

  await toggle.check();
  const emptyEpisode = page.locator('.episode', { hasText: 'Neon Harbor - S01E03' });
  await expect(emptyEpisode).toBeVisible();
  await expect(emptyEpisode.locator('.episode-pill')).toHaveText('nothing to review');
  await captureViewportSteps(page, 'review-empty-toggle-on');

  await emptyEpisode.click();
  await expect(page.getByRole('heading', { name: 'Neon Harbor - S01E03' })).toBeVisible();
  await page.getByRole('button', { name: 'Show all lines' }).click();
  const allLines = page.getByTestId('all-lines');
  await expect(allLines.locator('.all-line')).toHaveCount(2);
  await expect(allLines).toContainText('Nothing is queued for this episode.');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('correcting one of two identical lines changes only that card', async ({ page }) => {
  test.setTimeout(90_000);
  fs.mkdirSync(SHOTS, { recursive: true });
  await setReviewViewport(page);
  await openSignedIn(page, '');
  await neutraliseStickyForCapture(page);
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E02/ }).click();
  await expect(page.getByRole('heading', { name: 'Neon Harbor - S01E02' })).toBeVisible();
  await page.getByRole('button', { name: 'Show all lines' }).click();
  const allLines = page.getByTestId('all-lines');
  await expect(allLines.locator('.all-line')).toHaveCount(4);
  const repeated = allLines.locator('.all-line', { hasText: 'Yes.' });
  await expect(repeated).toHaveCount(2);
  await expect(repeated.locator('.all-line-actions')).toHaveCount(2);
  await repeated.first().getByRole('button', { name: 'Write correction' }).click();
  await page.getByLabel(/Correct line at/).fill('Yes, sir.');
  await page.getByRole('button', { name: 'Save correction' }).click();
  await expect(allLines.locator('.all-lines-notice')).toHaveCount(0);
  await expect(allLines.locator('.all-line-text', { hasText: /^Yes, sir\.$/ })).toHaveCount(1);
  await expect(allLines.locator('.all-line-text', { hasText: /^Yes\.$/ })).toHaveCount(1);
  await expect(allLines.locator('.all-line', { hasText: 'Yes, sir.' })).toContainText('Checked');
  await captureViewportSteps(page, 'review-repeated-lines');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('a stale saved change is listed with its old text, time and saved change, and Discard unblocks declaring', async ({
  page,
}) => {
  test.setTimeout(120_000);
  fs.mkdirSync(SHOTS, { recursive: true });
  await setReviewViewport(page);
  await openSignedIn(page, '');
  await neutraliseStickyForCapture(page);
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await expect(page.getByTestId('evidence')).toBeVisible();

  const episodes = (await (await page.request.get('/api/episodes', { headers })).json()) as {
    episodes: EpisodeRow[];
  };
  const stem = episodes.episodes.find((ep) => ep.name.includes('S01E01'))!.stem;
  await resolveQueue(page, stem);
  await page.getByRole('button', { name: 'Refresh queue' }).click();

  await page.getByRole('button', { name: 'Show all lines' }).click();
  const allLines = page.getByTestId('all-lines');
  await expect(allLines).toBeVisible();
  const compassRow = allLines.locator('.all-line', { hasText: 'The compass is ours.' });
  await compassRow.getByRole('button', { name: 'Write correction' }).click();
  await compassRow.getByLabel(/Correct line at/).fill('The compass belongs to us.');
  await compassRow.getByRole('button', { name: 'Save correction' }).click();
  await expect(allLines.locator('.all-line', { hasText: 'The compass belongs to us.' })).toContainText(
    'Checked',
  );
  await applySaved(page);

  // The pipeline changes the card the correction was saved against, so the saved change is stale.
  const changed = await page.request.post('/__test/change-card', {
    headers,
    data: { stem, index: 2, text: 'The compass now shines.' },
  });
  expect(changed.ok()).toBe(true);
  await page.getByRole('button', { name: 'Refresh queue' }).click();

  const status = page.getByTestId('review-status');
  const stale = page.getByTestId('stale-changes');
  await expect(stale).toBeVisible();
  await expect(stale).toContainText('Stale saved changes');
  await expect(stale).toContainText('The blue compass is ours.');
  await expect(stale).toContainText('0:08');
  await expect(stale).toContainText('Saved correction: The compass belongs to us.');
  await expect(stale).toContainText('discard each one to unblock declaring');
  await expect(status).toContainText('discard before declaring');
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeDisabled();

  const width = page.viewportSize()!.width;
  await stale.scrollIntoViewIfNeeded();
  await page.waitForTimeout(100);
  await page.screenshot({
    path: path.join(SHOTS, `review-stale-${width}.png`),
    fullPage: false,
    scale: 'css',
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  const staleAccessibility = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
    .analyze();
  expect(staleAccessibility.violations).toEqual([]);

  await stale.getByRole('button', { name: /Discard stale change/ }).click();
  await expect(page.getByTestId('stale-changes')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Declare fully reviewed' })).toBeEnabled();
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Declare fully reviewed' }).click();
  await expect(status).toContainText('Fully reviewed');
});
