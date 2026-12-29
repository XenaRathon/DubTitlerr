import { expect, test } from '@playwright/test';
import { openSignedIn, reset } from './helpers';

test.beforeEach(async ({ request }) => reset(request));

test('a missing-sidecar episode with no open lines is listed, openable and restored', async ({ page }) => {
  let redelivered = '';
  await page.route('**/api/episodes', async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    const missing = data.episodes.find((ep: { name: string }) => ep.name === 'Paper Moon - S02E04');
    missing.pending = 0;
    missing.admitted = 0;
    missing.refused = 0;
    missing.missing_sidecar = true;
    missing.missing_sidecar_name = 'Paper Moon - S02E04.eng.dubtitles.srt';
    return route.fulfill({ response, json: data });
  });
  await page.route('**/api/episode?stem=*', async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    return route.fulfill({
      response,
      json: {
        ...data,
        entries: [],
        missing_sidecar: data.name === 'Paper Moon - S02E04',
        missing_sidecar_name:
          data.name === 'Paper Moon - S02E04' ? 'Paper Moon - S02E04.eng.dubtitles.srt' : '',
      },
    });
  });
  await page.route('**/api/redeliver', async (route) => {
    redelivered = route.request().postDataJSON().stem;
    return route.fulfill({
      json: {
        ok: true,
        redelivered: true,
        status: 'sidecar',
        message: "Made Paper Moon - S02E04's subtitle again from stored data.",
      },
    });
  });

  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill('Paper Moon');
  const row = page.locator('.episode-list .episode', { hasText: 'Paper Moon - S02E04' });
  await expect(row).toBeVisible();
  await expect(row.locator('.episode-pill')).toHaveText('subtitle missing');

  await row.click();
  await expect(page.getByText('The delivered subtitle is missing.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Make subtitle again' })).toBeVisible();

  await page.getByRole('button', { name: 'Make subtitle again' }).click();
  await expect.poll(() => redelivered).toContain('Paper Moon - S02E04');
  await expect(page.getByRole('status')).toContainText(
    "Made Paper Moon - S02E04's subtitle again from stored data.",
  );
  await expect(page.getByText('The delivered subtitle is missing.')).toHaveCount(0);
});

test('classic index keeps a missing-sidecar episode visible with zero admitted repairs', async ({
  page,
  request,
}) => {
  await reset(request);
  await openSignedIn(page, '');
  await page.route(
    (url) => url.pathname === '/',
    async (route) => {
      const response = await route.fetch();
      const body = await response.text();
      const at = body.indexOf('Paper Moon - S02E04');
      expect(at).toBeGreaterThan(-1);
      const start = body.lastIndexOf('<li class=ep', at);
      const end = body.indexOf('>', start);
      const tag = body.slice(start, end);
      expect(tag).toContain('data-adm="0"');
      expect(tag).toContain('data-missing="0"');
      const patched =
        body.slice(0, start) + tag.replace('data-missing="0"', 'data-missing="1"') + body.slice(end);
      return route.fulfill({
        response,
        body: patched,
        headers: { 'content-type': 'text/html; charset=utf-8' },
      });
    },
  );
  await page.goto('/');
  await page.locator('#filter').fill('Paper Moon - S02E04');
  const row = page.locator('li.ep', { hasText: 'Paper Moon - S02E04' });
  await expect(row).toBeVisible();
});
