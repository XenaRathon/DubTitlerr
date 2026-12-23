import { expect, test } from '@playwright/test';
import { navTo, openSignedIn, reset, signIn } from './helpers';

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
  expect(requests.some((url) => /\.woff2(\?|$)/.test(url))).toBe(true);
  expect(requests.some((url) => /\.woff(\?|$)/.test(url))).toBe(false);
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
  const bodyFont = await page.evaluate(() => {
    const body = getComputedStyle(document.body).fontFamily;
    return { body, loaded: document.fonts.check('400 14px Inter') };
  });
  expect(bodyFont.body).toContain('Inter');
  expect(bodyFont.loaded).toBe(true);
  await expect(page.getByText('Review workspace v0.1')).toHaveCount(0);
  await expect(page.locator('.version-line')).toHaveCount(0);
});

test('review inbox pills and episode review details come from real app data', async ({ page }) => {
  await openSignedIn(page, '#/inbox');
  const first = page.getByRole('button', { name: /Neon Harbor.*S01E01/ });
  await expect(first.locator('.episode-pill')).toHaveText('4 left');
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
  await expect(original.locator('.diff-sub-tag')).toHaveText('Raw transcript');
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

test('episode pill counts every undecided line, including refused, and drops after a decision', async ({
  page,
}) => {
  await openSignedIn(page, '#/inbox');
  const first = page.getByRole('button', { name: /Neon Harbor.*S01E01/ });
  // Fixture S01E01 has 3 applied repairs and 1 guard refusal: 4 lines still need a decision.
  await expect(first.locator('.episode-pill')).toHaveText('4 left');
  await first.click();
  await expect(page.getByTestId('evidence')).toBeVisible();
  await page.getByRole('button', { name: /Keep original/ }).click();
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  await expect(page.getByRole('status')).toContainText('1 choice saved');
  await navTo(page, /Review inbox/);
  const after = page.getByRole('button', { name: /Neon Harbor.*S01E01/ });
  // 2 applied + 1 refused left; the decided line is gone from the episode panel and the pill.
  await expect(after.locator('.episode-pill')).toHaveText('3 left');
});

test('health state colours, disabled audio contrast, real diff counts and mobile runs pills hold', async ({
  page,
}) => {
  // F1: signed-out is a warning state, not teal Healthy chrome.
  await page.goto('/review');
  const health = page.locator('.health');
  await expect(health).toContainText('Sign in required');
  await expect(health).toHaveClass(/\bwarning\b/);
  expect(await health.evaluate((el) => getComputedStyle(el).color)).toBe('rgb(245, 158, 11)');
  await signIn(page);
  await expect(page.getByRole('button', { name: 'Account menu' })).toBeVisible();
  await expect(health).toContainText('Healthy');
  await expect(health).not.toHaveClass(/\bwarning\b/);
  expect(await health.evaluate((el) => getComputedStyle(el).color)).toBe('rgb(45, 212, 191)');

  // F2: the disabled Listen to dub button keeps >= 4.5:1 text contrast while the clip loads.
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await expect(page.getByTestId('evidence')).toBeVisible();
  await page.route(/\/api\/audio/, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 800));
    await route.abort();
  });
  const play = page.locator('.play-dub-btn');
  await play.click();
  await expect(play).toBeDisabled();
  const playStyle = await play.evaluate((el) => {
    const parse = (value: string) => value.match(/[\d.]+/g)!.map(Number);
    const lum = (rgb: number[]) => {
      const channels = rgb.slice(0, 3).map((v) => {
        const c = v / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
    };
    const style = getComputedStyle(el);
    const fg = lum(parse(style.color));
    const bg = lum(parse(style.backgroundColor));
    return {
      background: style.backgroundColor,
      contrast: (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05),
    };
  });
  expect(playStyle.background).toBe('rgb(35, 33, 44)');
  expect(playStyle.contrast).toBeGreaterThanOrEqual(4.5);
  await expect(play).toBeEnabled();
  await expect(play).toContainText('Listen to dub');
  await page.unroute(/\/api\/audio/);

  // F3: the original diff hint states only the real removed-word count.
  await page.getByLabel('Search review lines').fill('blue');
  const hint = page.locator('.diff-box.original .diff-hint');
  await expect(hint).toHaveText('1 word removed from original');
  await expect(hint).not.toContainText('unverified');

  // F4: on a phone the running pill and the loop name stay on one line without sideways scroll.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/review#/runs');
  await expect(page.getByRole('heading', { name: 'Run requests', level: 1 })).toBeVisible();
  const table = page.getByRole('table', { name: 'Now running' });
  const firstRow = table.locator('tbody tr').first();
  const badge = firstRow.locator('.badge');
  await expect(badge).toHaveText('running');
  expect(await badge.evaluate((el) => getComputedStyle(el).whiteSpace)).toBe('nowrap');
  const badgeBox = await badge.boundingBox();
  expect(badgeBox?.height ?? 0).toBeLessThan(30);
  const loop = firstRow.locator('th[scope="row"]');
  await expect(loop).toHaveText('Generate');
  expect(await loop.evaluate((el) => getComputedStyle(el).whiteSpace)).toBe('nowrap');
  const loopLines = await loop.evaluate((el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    return range.getClientRects().length;
  });
  expect(loopLines).toBe(1);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
  ).toBeLessThanOrEqual(0);
});
