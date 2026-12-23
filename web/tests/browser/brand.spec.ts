import { expect, test } from '@playwright/test';
import { openSignedIn, reset } from './helpers';

test.beforeEach(async ({ request }) => reset(request));

test('brand shell uses the Stitch palette, self-hosted fonts, lockup and no external requests', async ({
  page,
  baseURL,
}) => {
  const requests: string[] = [];
  page.on('request', (req) => {
    if (req.url().startsWith('http')) requests.push(req.url());
  });
  await openSignedIn(page, '#/inbox');
  const origin = new URL(baseURL!).origin;
  expect(requests.every((url) => new URL(url).origin === origin)).toBe(true);
  await page.evaluate(() => document.fonts.ready);
  const tokens = await page.evaluate(() => {
    const root = getComputedStyle(document.documentElement);
    return {
      bg: root.getPropertyValue('--bg').trim(),
      panel: root.getPropertyValue('--panel').trim(),
      surface: root.getPropertyValue('--surface').trim(),
      accent: root.getPropertyValue('--accent').trim(),
      ok: root.getPropertyValue('--ok').trim(),
      focus: root.getPropertyValue('--focus').trim(),
      radius: root.getPropertyValue('--radius').trim(),
    };
  });
  expect(tokens).toEqual({
    bg: '#131319',
    panel: '#1c1b22',
    surface: '#23212c',
    accent: '#9333ff',
    ok: '#2dd4bf',
    focus: '#a855f7',
    radius: '8px',
  });
  const lockup = page.locator('.brand-lockup-img');
  await expect(lockup).toHaveCount(1);
  await expect(lockup).toHaveAttribute('src', /^data:image\/png;base64,/);
  expect(await lockup.evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0)).toBe(true);
  await expect(page.locator('.brand-beta')).toHaveText('Beta');
  await expect(page.locator('.brand-ver')).toHaveCount(0);
  const topbar = await page.locator('.topbar').evaluate((el) => getComputedStyle(el).backdropFilter);
  expect(topbar).toContain('blur(8px)');
  const fonts = await page.evaluate(() => {
    const h1 = getComputedStyle(document.querySelector('h1')!);
    const kbd = document.querySelector('kbd');
    return {
      h1: h1.fontFamily,
      kbd: kbd ? getComputedStyle(kbd).fontFamily : '',
    };
  });
  expect(fonts.h1).toContain('Space Grotesk');
});

test('review inbox pills and episode review details come from real app data', async ({ page }) => {
  await openSignedIn(page, '#/inbox');
  const first = page.getByRole('button', { name: /Neon Harbor.*S01E01/ });
  await expect(first.locator('.episode-pill')).toHaveText('3 left');
  await expect(first.locator('.episode-copy small')).toContainText('Season 01 · 1 turned down');
  const second = page.getByRole('button', { name: /Neon Harbor.*S01E02/ });
  await expect(second.locator('.episode-pill')).toHaveText('2 left');
  await expect(second.locator('.episode-copy small')).toHaveText('Season 01');
  await first.click();
  await expect(page.locator('.page-eyebrow')).toHaveText('Human Review · Glossary + LLM');
  await expect(page.locator('.review-title')).toContainText('English dub track');
  await page.getByLabel('Search review lines').fill('blue');
  const original = page.locator('.diff-box.original');
  const proposed = page.locator('.diff-box.proposed');
  await expect(original.locator('.diff-sub-tag')).toHaveText('Raw Whisper');
  await expect(original.locator('.diff-hint')).toContainText('1 word');
  await expect(proposed.locator('.diff-sub-tag')).toHaveText('DubTitlerr');
  await expect(proposed.locator('.diff-hint')).toContainText('20 chars');
  await expect(page.locator('.audio-studio-bar')).toBeVisible();
  await expect(
    page.locator('.audio-studio-bar').getByRole('button', { name: /Listen to dub/ }),
  ).toBeVisible();
  // The Stitch mockup's waveform scrubber and 1x speed control have no app behaviour: not rendered.
  await expect(page.locator('.waveform-track')).toHaveCount(0);
  await expect(page.locator('.speed-chip')).toHaveCount(0);
  const kbdFont = await page
    .locator('.audio-studio-bar kbd')
    .evaluate((el) => getComputedStyle(el).fontFamily);
  expect(kbdFont).toContain('Space Mono');
});
