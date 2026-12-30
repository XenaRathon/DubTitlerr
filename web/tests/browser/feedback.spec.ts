import { expect, test } from '@playwright/test';
import { expectNoAxeViolations, openSignedIn, reset } from './helpers';

const URL_ = 'https://github.com/XenaRathon/DubTitlerr/issues/new?template=feedback.yml&version=0.6.0';

test.beforeEach(async ({ page, request }) => {
  await reset(request);
  await page.route('**/api/feedback', (route) =>
    route.fulfill({
      json: route.request().method() === 'GET' ? { show: true, version: '0.6.0', url: URL_ } : { ok: true },
    }),
  );
});

test('the card links to the issue form and asks nothing of GitHub before the click', async ({
  page,
  baseURL,
}) => {
  const outside: string[] = [];
  page.on('request', (req) => {
    if (!req.url().startsWith(baseURL!) && !req.url().startsWith('data:')) outside.push(req.url());
  });
  await openSignedIn(page);
  const link = page.getByRole('link', { name: 'Open the feedback form' });
  await expect(link).toHaveAttribute('href', URL_);
  await expect(link).toHaveAttribute('target', '_blank');
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  await expectNoAxeViolations(page);
  expect(outside).toEqual([]);
});

for (const [name, action] of [
  ['Not now', 'later'],
  ['Don’t ask again', 'never'],
]) {
  test(`"${name}" stores ${action} and removes the card`, async ({ page }) => {
    await openSignedIn(page);
    const sent = page.waitForRequest((r) => r.url().endsWith('/api/feedback') && r.method() === 'POST');
    await page.getByRole('button', { name }).click();
    expect((await sent).postDataJSON()).toEqual({ action });
    await expect(page.getByRole('region', { name: 'Feedback' })).toBeHidden();
  });
}

test('opening the form counts as "not now"', async ({ page, context }) => {
  await context.route('https://github.com/**', (route) => route.fulfill({ body: 'stub' }));
  await openSignedIn(page);
  const sent = page.waitForRequest((r) => r.url().endsWith('/api/feedback') && r.method() === 'POST');
  await page.getByRole('link', { name: 'Open the feedback form' }).click();
  expect((await sent).postDataJSON()).toEqual({ action: 'later' });
  await expect(page.getByRole('region', { name: 'Feedback' })).toBeHidden();
});
