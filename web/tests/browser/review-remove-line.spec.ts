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
  await expect(page.getByTestId('evidence')).toContainText('No matching changes');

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
  await page.getByRole('button', { name: 'Review line 2', exact: true }).click();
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
