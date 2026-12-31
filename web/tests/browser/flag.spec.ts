import { expect, test, type Page } from '@playwright/test';
import { expectNoAxeViolations, openSignedIn, reset } from './helpers';

// Flagging a wrong shared-glossary entry (#231). The fixture server has no intake address, so hiding and restoring are
// the real server's; the contribute routes are answered here. Set FLAG_SHOTS to a folder to save each state.
const PREVIEW = {
  state: 'ready',
  token: 'flag-token',
  address: 'https://intake.example',
  rights: 'I think this shared glossary entry is wrong.',
  files: [{ name: 'Neon Harbor.json', use: 'the one entry you flagged' }],
  fields: [
    { name: 'kind', value: '"flag"' },
    { name: 'payload.entry', value: '"Quorra"' },
  ],
  body: '{"kind":"flag"}',
};

async function shot(page: Page, name: string) {
  const folder = process.env.FLAG_SHOTS;
  if (!folder) return;
  const width = page.viewportSize()?.width;
  await page.evaluate(() => window.scrollTo(0, 0)); // the sticky header belongs at the top of a full-page shot
  await page.screenshot({ path: `${folder}/${name}-${width}.png`, fullPage: true, scale: 'css' });
}

async function addName(page: Page, name: string) {
  await page.getByLabel('New term').fill(name);
  await page.getByRole('button', { name: 'Add term' }).click();
  await expect(page.getByRole('cell', { name, exact: true })).toBeVisible();
}

test.beforeEach(async ({ request }) => reset(request));

test('a flagged entry leaves the list and can be restored, with nothing to send', async ({ page }) => {
  await openSignedIn(page, '#/glossary');
  await addName(page, 'Quorra');
  await shot(page, '1-entry');

  await page.getByRole('button', { name: 'Flag Quorra' }).click();

  const flagged = page.getByRole('region', { name: 'Flagged as wrong' });
  await expect(flagged.getByText('Quorra')).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Quorra', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Send flag' })).toHaveCount(0);
  await shot(page, '2-flagged-no-address');
  await expectNoAxeViolations(page);

  await flagged.getByRole('button', { name: 'Restore Quorra' }).click();
  await expect(page.getByRole('cell', { name: 'Quorra', exact: true })).toBeVisible();
  await expect(flagged).toHaveCount(0);
  await shot(page, '3-restored');
});

test('a flagged hard fix is previewed and sent through the Contribute dialog', async ({ page }) => {
  const asked: object[] = [];
  await page.route('**/api/contribute', (route) => route.fulfill({ json: { enabled: true } }));
  await page.route('**/api/contribute/preview', async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({ json: PREVIEW });
  });
  await page.route('**/api/contribute/send', (route) =>
    route.fulfill({
      json: { state: 'sent', id: 'a'.repeat(48), status_url: 'https://intake.example/v1/submissions/a' },
    }),
  );
  await openSignedIn(page, '#/glossary');
  await page.getByRole('button', { name: 'Hard fixes' }).click();
  await page.getByLabel('New term').fill('Kwora');
  await page.getByLabel('Replacement').fill('Quorra');
  await page.getByRole('button', { name: 'Add term' }).click();
  await page.getByRole('button', { name: 'Flag Kwora' }).click();

  await page.getByRole('button', { name: 'Send flag' }).click();
  const dialog = page.getByRole('dialog', { name: 'Send flag' });
  await expect(dialog.getByText('payload.entry')).toBeVisible();
  const send = dialog.getByRole('button', { name: 'Send' });
  await expect(send).toBeDisabled();
  expect(asked).toEqual([
    { kind: 'flag', show: 'Neon Harbor', field: 'hard_fixes', entry: 'Kwora', value: 'Quorra' },
  ]);
  await shot(page, '4-flag-preview');
  await expectNoAxeViolations(page);
  await dialog.getByRole('checkbox').check();
  await send.click();
  await expect(dialog.getByRole('link')).toBeVisible();
  await shot(page, '5-flag-sent');
  await dialog.getByRole('button', { name: 'Close' }).click();
  await shot(page, '6-flagged-with-send');
});
