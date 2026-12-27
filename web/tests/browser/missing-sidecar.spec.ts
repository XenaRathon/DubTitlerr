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
