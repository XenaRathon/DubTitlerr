import { expect, test, type Page } from '@playwright/test';
import { API_KEY, openSignedIn, reset } from './helpers';

// #381: one queued line that is on three cards (0:02, 0:05 and 0:08).
test.beforeEach(async ({ page, request }) => {
  await reset(request);
  const headers = { 'X-Api-Key': API_KEY };
  const list = await (await request.get('/api/episodes', { headers })).json();
  const stem = list.episodes.find((e: { name: string }) => e.name.endsWith('Neon Harbor - S01E01')).stem;
  for (const index of [1, 2]) {
    const changed = await request.post('/__test/change-card', {
      headers,
      data: { stem, index, text: "We're looking for a factory." },
    });
    expect(changed.ok()).toBe(true);
  }
  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await expect(page.getByTestId('evidence')).toContainText("We're looking for a factory.");
});

const selector = (page: Page) => page.getByLabel('Audio occurrence');
const timecode = (page: Page) => page.locator('.audio-meta .timecode');

async function stageRemovalOfThird(page: Page) {
  await selector(page).selectOption('2');
  await page.getByRole('button', { name: /Remove line/ }).click();
  await expect(page.locator('.save-count')).toHaveText('1');
}

test('the occurrence shown and played stays the one a staged Remove will remove', async ({ page }) => {
  await stageRemovalOfThird(page);
  await page.getByRole('button', { name: /Review line 2/ }).click();
  await expect(selector(page)).toHaveCount(0);
  await page.getByRole('button', { name: /Review line 1/ }).click();

  await expect(selector(page)).toHaveValue('2');
  await expect(timecode(page)).toContainText('0:08');
  const clip = page.waitForRequest((req) => req.url().includes('/api/audio'));
  await page.getByRole('button', { name: /Listen to dub/ }).click();
  expect(new URL((await clip).url()).searchParams.get('line_start')).toBe('8');
});

test('a saved removal of one occurrence leaves nothing staged and Apply available', async ({ page }) => {
  await stageRemovalOfThird(page);
  const decided = page.waitForRequest((req) => req.url().endsWith('/api/decide'));
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  expect((await decided).postDataJSON().decisions[0].line_start).toBe(8);

  await expect(page.getByRole('status')).toContainText('1 choice saved');
  await expect(selector(page).locator('option')).toHaveCount(2);
  await expect(page.getByRole('button', { name: /Save.*choices/ })).toBeDisabled();
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Apply saved decisions' }).click();
  await expect(page.getByRole('status')).toContainText('1 matching card');
});

test('after the first occurrence is removed, Listen plays the card the page shows', async ({ page }) => {
  await page.getByRole('button', { name: /Remove line/ }).click();
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  await expect(selector(page).locator('option')).toHaveCount(2);
  await expect(timecode(page)).toContainText('0:05');

  const clip = page.waitForRequest((req) => req.url().includes('/api/audio'));
  await page.getByRole('button', { name: /Listen to dub/ }).click();
  expect(new URL((await clip).url()).searchParams.get('line_start')).toBe('5');
});

// A clip belongs to one card: once the page shows another one, Listen has to ask for that card's audio.

async function playShown(page: Page) {
  const clip = page.waitForRequest((req) => req.url().includes('/api/audio'));
  await page.keyboard.press('Space');
  const start = new URL((await clip).url()).searchParams.get('line_start');
  await expect(page.locator('audio')).toHaveCount(1);
  return start;
}

async function blur(page: Page) {
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
}

async function stageThirdThenReturn(page: Page) {
  await stageRemovalOfThird(page);
  await page.getByRole('button', { name: /Review line 2/ }).click();
  await page.getByRole('button', { name: /Review line 1/ }).click();
  await expect(timecode(page)).toContainText('0:08');
  await blur(page);
  expect(await playShown(page)).toBe('8');
}

async function expectFirstCardAndItsOwnClip(page: Page) {
  await expect(selector(page)).toHaveValue('0');
  await expect(page.locator('audio')).toHaveCount(0);
  await blur(page);
  expect(await playShown(page)).toBe('2');
}

test('clearing a staged Remove never leaves the removed card clip under another card', async ({ page }) => {
  await stageThirdThenReturn(page);
  await page.keyboard.press('Escape');
  await expect(page.locator('.save-count')).toHaveText('0');
  await expectFirstCardAndItsOwnClip(page);
});

test('replacing a staged Remove on the last open line drops the removed card clip', async ({ page }) => {
  await stageRemovalOfThird(page);
  const others = page.getByRole('button', { name: /Review line (?!1\b)\d+/ });
  const count = await others.count();
  for (let i = 0; i < count; i++) {
    await others.nth(i).click();
    await page
      .getByRole('button', { name: /Keep original|Reject/ })
      .first()
      .click();
  }
  await page.getByRole('button', { name: /Review line 1/ }).click();
  await expect(timecode(page)).toContainText('0:08');
  await blur(page);
  expect(await playShown(page)).toBe('8');
  await page.keyboard.press('r');
  await expectFirstCardAndItsOwnClip(page);
});

test('a failed reload after saving a removal drops the removed card clip', async ({ page }) => {
  await stageRemovalOfThird(page);
  await page.getByRole('button', { name: /Review line 2/ }).click();
  await page.getByRole('button', { name: /Review line 1/ }).click();
  await blur(page);
  expect(await playShown(page)).toBe('8');
  await page.route('**/api/episode?*', (route) => route.abort());
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  await expectFirstCardAndItsOwnClip(page);
});
