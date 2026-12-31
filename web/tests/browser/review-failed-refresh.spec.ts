import { expect, test, type Page } from '@playwright/test';
import { openSignedIn, reset } from './helpers';

// #337: a write that succeeds and then cannot be re-read says both.
const EPISODE_READS = /\/api\/episodes?(\?|$)/;
const STALE = 'The page could not be refreshed';

test.beforeEach(async ({ request, page }) => {
  await reset(request);
  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await page.getByLabel('Search review lines').fill('factory');
  await page.getByRole('button', { name: /Remove line/ }).click();
  await page.getByLabel('Reason for removing').selectOption('lyrics');
});

const failReads = (page: Page) => page.route(EPISODE_READS, (route) => route.abort('failed'));

async function save(page: Page) {
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  await expect(page.getByRole('status')).toContainText('1 choice saved');
}

test('a save that cannot be re-read says it was saved and that the page is out of date', async ({ page }) => {
  await failReads(page);
  await save(page);
  await expect(page.getByRole('alert')).toContainText(STALE);
  // The accepted choice is no longer staged, so it cannot be sent again.
  await expect(page.getByRole('button', { name: /Save 1 choice/ })).toHaveCount(0);
});

test('an apply that cannot be re-read says both', async ({ page }) => {
  await save(page);
  await failReads(page);
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Apply saved decisions' }).click();
  await expect(page.getByRole('status')).toContainText('1 matching card');
  await expect(page.getByRole('alert')).toContainText(STALE);
});

test('a restore that cannot be re-read says both', async ({ page }) => {
  await save(page);
  await failReads(page);
  await page.getByRole('button', { name: /Restore line at .*factory/ }).click();
  await expect(page.getByRole('status')).toContainText('Removed line restored');
  await expect(page.getByRole('alert')).toContainText(STALE);
});
