import { expect, test } from '@playwright/test';
import { openSignedIn, reset } from './helpers';

test.beforeEach(async ({ request }) => {
  await reset(request);
});

async function openNeonEpisode(page: import('@playwright/test').Page) {
  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await expect(page.getByTestId('evidence')).toBeVisible();
}

test('a line can be marked Remove line with an optional reason, saved and applied', async ({ page }) => {
  await openNeonEpisode(page);
  await page.getByLabel('Search review lines').fill('factory');
  await page.getByRole('button', { name: /Remove line/ }).click();
  await expect(page.getByLabel('Reason for removing')).toBeVisible();
  await page.getByLabel('Reason for removing').selectOption('lyrics');
  await page.getByLabel('Review note').fill('Opening song lyric');
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  await expect(page.getByRole('status')).toContainText('1 choice saved');
  await expect(page.getByRole('heading', { name: 'No matching changes' })).toBeVisible();

  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Apply saved decisions' }).click();
  await expect(page.getByRole('status')).toContainText('1 matching card');
  await expect(page.getByRole('button', { name: /Save.*choices/ })).toBeDisabled();
});

test('a refused save explains at the Save button and brings the blocking line into view with staged choices kept', async ({
  page,
}) => {
  await openNeonEpisode(page);
  let decidePosts = 0;
  page.on('request', (req) => {
    if (req.url().endsWith('/api/decide')) decidePosts += 1;
  });
  await page.getByLabel('Search review lines').fill('factory');
  await page.getByRole('button', { name: /Write correction/ }).click();
  await page.getByLabel('Corrected subtitle').fill('');
  await page.getByLabel('Search review lines').fill('');
  await page.getByRole('button', { name: /Review line 1/ }).click();
  await page.getByRole('button', { name: /Keep original/ }).click();
  await expect(page.locator('.save-count')).toHaveText('2');

  const saveButton = page.getByRole('button', { name: /Save 2 choices/ });
  await saveButton.scrollIntoViewIfNeeded();
  await saveButton.click();

  const saveAlert = page.locator('.save-bar [role="alert"]');
  await expect(saveAlert).toBeVisible();
  await expect(saveAlert).toContainText('A correction needs visible text');
  await expect(page.getByTestId('evidence')).toContainText("We're looking for a factory.");
  const correction = page.getByLabel('Corrected subtitle');
  await expect(correction).toBeVisible();
  await expect(correction).toHaveValue('');
  await expect(correction).toBeFocused();
  await expect(correction).toBeInViewport();
  await expect(saveAlert).toBeInViewport();
  await expect(page.locator('.save-count')).toHaveText('2');
  await expect(saveButton).toBeEnabled();
  expect(decidePosts).toBe(0);

  await correction.fill('We are looking for the factory.');
  await saveButton.click();
  await expect(page.getByRole('status')).toContainText('2 choices saved');
});

test('a server refusal explains at the Save button and brings the blocked line into view', async ({
  page,
}) => {
  await openNeonEpisode(page);
  await page.getByLabel('Search review lines').fill('factory');
  await page.getByRole('button', { name: /Remove line/ }).click();
  await page.getByLabel('Reason for removing').selectOption('lyrics');
  await expect(page.locator('.save-count')).toHaveText('1');
  // Hide the blocked line behind a filter, then save: the refusal must take the reviewer back to it.
  await page.getByLabel('Search review lines').fill('blue');
  await page.route('**/api/decide', async (route) => {
    const body = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        saved: 0,
        errors: [
          {
            index: body.decisions[0].index,
            error: 'reason must be empty, lyrics, unintelligible, or not_speech; the entry stays pending',
          },
        ],
      }),
    });
  });

  const saveButton = page.getByRole('button', { name: /Save 1 choice/ });
  await saveButton.scrollIntoViewIfNeeded();
  await saveButton.click();

  const saveAlert = page.locator('.save-bar [role="alert"]');
  await expect(saveAlert).toBeVisible();
  await expect(saveAlert).toContainText('reason must be empty');
  await expect(page.getByLabel('Search review lines')).toHaveValue('');
  await expect(page.getByTestId('evidence')).toContainText("We're looking for a factory.");
  await expect(page.getByLabel('Reason for removing')).toHaveValue('lyrics');
  await expect(page.locator('.save-count')).toHaveText('1');
  await expect(saveButton).toBeEnabled();
  await page.unroute('**/api/decide');
});

test('a removed line is listed and can be restored with the keyboard at both widths', async ({ page }) => {
  await openNeonEpisode(page);
  await page.getByLabel('Search review lines').fill('factory');
  await page.getByRole('button', { name: /Remove line/ }).click();
  await page.getByLabel('Reason for removing').selectOption('lyrics');
  await page.getByRole('button', { name: /Save 1 choice/ }).click();
  await expect(page.getByRole('status')).toContainText('1 choice saved');

  await expect(page.getByRole('heading', { name: 'Removed lines' })).toBeVisible();
  const removed = page.locator('.removed-lines');
  await expect(removed).toContainText("We're looking for a factory.");
  await expect(removed).toContainText('Lyrics');
  const restore = page.getByRole('button', { name: /Restore line at .*factory/ });
  await expect(restore).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);

  await restore.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status')).toContainText('Removed line restored');
  await expect(page.getByRole('heading', { name: 'Removed lines' })).toHaveCount(0);
  const episodeButton = page.getByRole('button', { name: /Neon Harbor.*S01E01/ });
  await expect(episodeButton).toContainText('restore pending');
  await expect(page.locator('.episode-list')).toContainText('restore pending');

  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Apply saved decisions' }).click();
  await expect(page.getByRole('status')).toContainText(/matching card/);
  await expect(page.locator('.episode-list')).not.toContainText('restore pending');
});
