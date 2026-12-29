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

const saveButton = (page: Page) => page.getByRole('button', { name: /Save.*choices?/ });

test('Ctrl+C on selected text stages no verdict, and other held modifiers stage none either', async ({
  page,
}) => {
  await openNeonEpisode(page);
  await page.locator('h1').click();
  await page.evaluate(() => {
    const heading = document.querySelector('h1');
    if (!heading) return;
    const range = document.createRange();
    range.selectNodeContents(heading);
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
  });
  await page.keyboard.press('Control+c');
  await expect(page.locator('.save-count')).toHaveText('0');
  await expect(saveButton(page)).toBeDisabled();

  for (const chord of ['Control+a', 'Meta+d', 'Alt+r']) {
    await page.locator('h1').click();
    await page.keyboard.press(chord);
    await expect(page.locator('.save-count')).toHaveText('0');
    await expect(saveButton(page)).toBeDisabled();
  }
});

test('plain A, R, C and D still stage their choices', async ({ page }) => {
  await openNeonEpisode(page);
  for (const key of ['a', 'r', 'c', 'd']) {
    await page
      .getByRole('button', { name: /Review line 1/ })
      .first()
      .click();
    await page.locator('h1').click();
    await page.keyboard.press(key);
    await expect(page.locator('.save-count')).toHaveText('1');
    await expect(saveButton(page)).toBeEnabled();
    await page
      .getByRole('button', { name: /Review line 1/ })
      .first()
      .click();
    await page.locator('h1').click();
    await page.keyboard.press('Escape');
    await expect(page.locator('.save-count')).toHaveText('0');
  }
});
