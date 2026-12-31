import { expect, test, type Page } from '@playwright/test';
import { expectNoAxeViolations, openSignedIn, reset } from './helpers';

// The Contribute action (#223). The fixture server has no intake address, so the hidden state is the real server's; the
// other states answer the three contribute routes here. Set CONTRIBUTE_SHOTS to a folder to save each state.
const BODY = JSON.stringify(
  {
    schema: 1,
    kind: 'glossary',
    app_version: '0.6.0',
    rights_text_version: 1,
    payload: {
      rights_confirmed: true,
      show_file: 'Neon Harbor.json',
      glossary: { names: ['Kaede Morisato'] },
    },
  },
  null,
  1,
);
const PREVIEW = {
  state: 'ready',
  token: 'preview-token',
  address: 'https://intake.example',
  rights: 'I may share these terms, and I dedicate them to the public domain under CC0 1.0.',
  files: [{ name: 'Neon Harbor.json', use: 'its shareable terms' }],
  fields: [
    { name: 'schema', value: '1' },
    { name: 'kind', value: '"glossary"' },
    { name: 'app_version', value: '"0.6.0"' },
    { name: 'rights_text_version', value: '1' },
    { name: 'payload.rights_confirmed', value: 'true' },
    { name: 'payload.show_file', value: '"Neon Harbor.json"' },
    { name: 'payload.glossary.names[]', value: '"Kaede Morisato"' },
  ],
  body: BODY,
};
const LINES = {
  schema: 1,
  kind: 'lines',
  app_version: '0.6.0',
  rights_text_version: 1,
  payload: {
    episode_key: 'Neon Harbor/Season 01/Neon Harbor - S01E01',
    rights_confirmed: true,
    duration_seconds: 18,
    base_sha256: null,
    lines: [{ start_ms: 2000, end_ms: 4000, text: 'Meet me at the harbor.' }],
  },
};
const LINES_PREVIEW = {
  ...PREVIEW,
  rights: 'I may share these lines.',
  files: [{ name: 'Neon Harbor - S01E01.mkv', use: 'its spoken lines and their times' }],
  fields: [
    { name: 'schema', value: '1' },
    { name: 'kind', value: '"lines"' },
    { name: 'app_version', value: '"0.6.0"' },
    { name: 'rights_text_version', value: '1' },
    ...Object.entries(LINES.payload)
      .filter(([name]) => name !== 'lines')
      .map(([name, value]) => ({ name: `payload.${name}`, value: JSON.stringify(value) })),
    { name: 'payload.lines[].start_ms', value: '2000' },
    { name: 'payload.lines[].end_ms', value: '4000' },
    { name: 'payload.lines[].text', value: '"Meet me at the harbor."' },
  ],
  body: JSON.stringify(LINES, null, 1),
};
const LINK = `https://intake.example/v1/submissions/${'a'.repeat(48)}`;

async function shot(page: Page, name: string) {
  const folder = process.env.CONTRIBUTE_SHOTS;
  if (!folder) return;
  const width = page.viewportSize()?.width;
  await page.screenshot({ path: `${folder}/${name}-${width}.png` });
}

async function mock(page: Page, preview: object, send: () => Promise<object> | object) {
  const sent: object[] = [];
  await page.route('**/api/contribute', (route) => route.fulfill({ json: { enabled: true } }));
  await page.route('**/api/contribute/preview', (route) => route.fulfill({ json: preview }));
  await page.route('**/api/contribute/send', async (route) => {
    sent.push(route.request().postDataJSON());
    await route.fulfill({ json: await send() });
  });
  return sent;
}

async function openPreview(page: Page) {
  await openSignedIn(page, '#/glossary');
  await page.getByRole('button', { name: 'Contribute glossary' }).click();
  return page.getByRole('dialog', { name: 'Contribute glossary' });
}

test.beforeEach(async ({ request }) => reset(request));

test('with no intake address there is no Contribute action', async ({ page }) => {
  const asked = page.waitForResponse('**/api/contribute');
  await openSignedIn(page, '#/glossary');
  expect(await (await asked).json()).toEqual({ enabled: false });
  await expect(page.getByLabel('New term')).toBeVisible();
  await expect(page.getByRole('button', { name: /Contribute/ })).toHaveCount(0);
  await shot(page, '1-hidden');
});

test('the preview shows everything, and sending needs the statement ticked', async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  const sent = await mock(page, PREVIEW, async () => {
    await held;
    return { state: 'sent', id: 'a'.repeat(48), status_url: LINK };
  });
  const dialog = await openPreview(page);

  await expect(dialog.getByText('payload.glossary.names[]')).toBeVisible();
  await expect(dialog.getByText('Neon Harbor.json', { exact: true })).toBeVisible();
  const send = dialog.getByRole('button', { name: 'Send' });
  await expect(send).toBeDisabled();
  await shot(page, '2-preview-unconfirmed');
  await expectNoAxeViolations(page);

  await dialog.getByText('The exact request body').click();
  await expect(dialog.getByLabel('Request body')).toHaveText(BODY, { useInnerText: true });
  await shot(page, '3-preview-body');
  await dialog.getByRole('checkbox').check();
  await expect(send).toBeEnabled();
  await send.scrollIntoViewIfNeeded();
  await shot(page, '4-preview-confirmed');
  expect(sent).toEqual([]);

  await send.click();
  await expect(dialog.getByRole('button', { name: 'Sending…' })).toBeDisabled();
  await shot(page, '5-sending');
  release();
  await expect(dialog.getByRole('link', { name: LINK })).toHaveAttribute('href', LINK);
  await shot(page, '6-sent');
  await expectNoAxeViolations(page);
  // Only the preview's name and the confirmation go back: no content from the browser.
  expect(sent).toEqual([{ token: 'preview-token', confirmed: true }]);
});

test('a refusal gives the reasons and offers no Send', async ({ page }) => {
  await mock(page, { state: 'refused', reasons: ['local_path: something in it looks private'] }, () => ({}));
  const dialog = await openPreview(page);

  await expect(dialog.getByRole('alert')).toContainText('local_path');
  await expect(dialog.getByRole('button', { name: /Send/ })).toHaveCount(0);
  await shot(page, '7-refused');
});

test('no answer is said to be uncertain and can be sent again', async ({ page }) => {
  await mock(page, PREVIEW, () => ({
    state: 'uncertain',
    message: 'No readable answer came back, so it may have arrived.',
  }));
  const dialog = await openPreview(page);
  await dialog.getByRole('checkbox').check();
  await dialog.getByRole('button', { name: 'Send' }).click();

  await expect(dialog.getByRole('alert')).toContainText('may have arrived');
  await expect(dialog.getByRole('button', { name: 'Send again' })).toBeEnabled();
  await dialog.getByRole('alert').scrollIntoViewIfNeeded();
  await shot(page, '8-uncertain');
});

test('an open episode offers its subtitles, and says when it is being prepared', async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await mock(page, LINES_PREVIEW, () => ({}));
  await page.route('**/api/contribute/preview', async (route) => {
    await held;
    await route.fulfill({ json: LINES_PREVIEW });
  });
  await openSignedIn(page);
  await page.getByRole('button', { name: /Neon Harbor - S01E01/ }).click();

  const action = page.getByRole('button', { name: 'Contribute subtitles' });
  await action.scrollIntoViewIfNeeded();
  await shot(page, '9-episode-action');
  await action.click();
  const dialog = page.getByRole('dialog', { name: 'Contribute subtitles' });
  await expect(dialog).toContainText('public shared repository on GitHub');
  await shot(page, '10-episode-preparing');
  release();
  await expect(dialog.getByText('payload.lines[].text')).toBeVisible();
  await shot(page, '11-episode-preview');
});

test('a send the intake turns away says why and can be tried again', async ({ page }) => {
  await mock(page, PREVIEW, () => ({
    state: 'failed',
    message: 'Too many submissions for now. Try again later.',
  }));
  const dialog = await openPreview(page);
  await dialog.getByRole('checkbox').check();
  await dialog.getByRole('button', { name: 'Send' }).click();

  await expect(dialog.getByRole('alert')).toContainText('Too many');
  await expect(dialog.getByRole('button', { name: 'Send again' })).toBeEnabled();
  await dialog.getByRole('alert').scrollIntoViewIfNeeded();
  await shot(page, '12-failed');
});
