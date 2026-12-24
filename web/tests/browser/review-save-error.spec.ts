import { expect, test, type Page } from '@playwright/test';
import { openSignedIn, reset } from './helpers';

test.beforeEach(async ({ request }) => {
  await reset(request);
});

async function openNeonEpisode(page: Page) {
  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill('Neon Harbor');
  await page.getByRole('button', { name: /Neon Harbor.*S01E01/ }).click();
  await expect(page.getByTestId('evidence')).toBeVisible();
}

test('a client-side refused save explains at the Save button, leads to the blocking line and keeps staged choices', async ({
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
  await page.getByLabel('Search review lines').fill('blue');
  await page.getByRole('button', { name: /Keep original/ }).click();
  await expect(page.locator('.save-count')).toHaveText('2');

  const saveButton = page.getByRole('button', { name: /Save 2 choices/ });
  await saveButton.scrollIntoViewIfNeeded();
  await saveButton.click();

  const saveAlert = page.locator('.save-bar [role="alert"]');
  await expect(saveAlert).toBeVisible();
  await expect(saveAlert).toContainText('A correction needs visible text');
  await expect(saveAlert).toBeInViewport();
  await expect(page.getByLabel('Search review lines')).toHaveValue('');
  await expect(page.getByTestId('evidence')).toContainText("We're looking for a factory.");
  const correction = page.getByLabel('Corrected subtitle');
  await expect(correction).toBeVisible();
  await expect(correction).toHaveValue('');
  await expect(correction).toBeFocused();
  await expect(correction).toBeInViewport();
  await expect(page.locator('.save-count')).toHaveText('2');
  await expect(page.locator('.line-strip button.decided')).toHaveCount(2);
  await expect(saveButton).toBeEnabled();
  expect(decidePosts).toBe(0);

  await correction.fill('We are looking for the factory.');
  await saveButton.click();
  await expect(page.getByRole('status')).toContainText('2 choices saved');
});

test('a server-side refused save explains at the Save button, leads to the blocked line and keeps staged choices', async ({
  page,
}) => {
  await openNeonEpisode(page);
  await page.getByLabel('Search review lines').fill('factory');
  await page.getByRole('button', { name: /Keep original/ }).click();
  await expect(page.locator('.save-count')).toHaveText('1');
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
            error: 'the verdict could not be stored; the entry stays pending',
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
  await expect(saveAlert).toContainText('the verdict could not be stored');
  await expect(saveAlert).toBeInViewport();
  await expect(page.getByLabel('Search review lines')).toHaveValue('');
  await expect(page.getByTestId('evidence')).toContainText("We're looking for a factory.");
  await expect(page.getByRole('button', { name: /Keep original/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.line-strip button.decided')).toHaveCount(1);
  await expect(page.locator('.save-count')).toHaveText('1');
  await expect(saveButton).toBeEnabled();
  await page.unroute('**/api/decide');
});
