import { expect, test } from '@playwright/test';
import { API_KEY, expectNoAxeViolations, openSignedIn, reset, signIn } from './helpers';

test.beforeEach(async ({ request }) => reset(request));

const queue = async (page: import('@playwright/test').Page, show = 'Neon Harbor', season = '') => {
  await page.getByLabel('Show', { exact: true }).fill(show);
  if (season) await page.getByLabel('Season (optional)').fill(season);
  await page.getByRole('button', { name: 'Queue run' }).click();
};

test('#/runs mounts the run-request page with an empty queue', async ({ page }) => {
  await openSignedIn(page, '#/runs');
  await expect(page.getByRole('heading', { name: 'Run requests', level: 1 })).toBeVisible();
  await expect(page.getByText('No requests yet.')).toBeVisible();
  await expect(
    page.getByRole('navigation', { name: 'Primary navigation' }).getByRole('button', { name: 'Runs' }),
  ).toHaveAttribute('aria-current', 'page');
});

test('a queued run is a POST that carries the CSRF header and no token header, and keeps nothing in storage', async ({
  page,
}) => {
  await openSignedIn(page, '#/runs');
  const seen: { headers: Record<string, string>; body: string }[] = [];
  await page.route('**/api/requests', (route) => {
    const req = route.request();
    if (req.method() === 'POST') seen.push({ headers: req.headers(), body: req.postData() ?? '' });
    return route.continue();
  });
  await queue(page, 'Neon Harbor', '1');
  await expect(page.getByText(/Queued as/)).toBeVisible();
  expect(seen).toHaveLength(1);
  expect(seen[0].headers['x-dubtitlerr-request']).toBe('1');
  expect(seen[0].headers['x-review-token']).toBeUndefined();
  expect(seen[0].headers['x-review-admin-token']).toBeUndefined();
  expect(JSON.parse(seen[0].body)).toEqual({ show: 'Neon Harbor', season: 1 });
  const stored = await page.evaluate(() => ({
    session: Object.keys(sessionStorage).length,
    local: Object.keys(localStorage).length,
    cookie: document.cookie,
  }));
  expect(stored).toEqual({ session: 0, local: 0, cookie: '' });
});

test('saving the schedule is a PUT with the CSRF header and no token in the body', async ({
  page,
  request,
}) => {
  await openSignedIn(page, '#/runs');
  const seen = seenOn(page, '**/api/schedule');
  await expect(page.locator('#runs-open')).toBeVisible();
  await page.getByLabel('Window enabled').check();
  await page.locator('#runs-open').fill('02:00');
  await page.locator('#runs-close').fill('09:00');
  await page.locator('#runs-tz').fill('UTC');
  await page.getByRole('button', { name: 'Save schedule' }).click();

  await expect(page.getByText('Schedule saved.')).toBeVisible();
  const put = seen.find((r) => r.method === 'PUT');
  expect(put, 'the save went out as a PUT, not a POST').toBeTruthy();
  expect(put!.headers['x-dubtitlerr-request']).toBe('1');
  expect(put!.headers['x-review-token']).toBeUndefined();
  expect(JSON.parse(put!.body)).toMatchObject({ enabled: true, open: '02:00', close: '09:00', tz: 'UTC' });
  expect(seen.filter((r) => r.method === 'POST')).toHaveLength(0);
  const stored = await (await request.get('/api/schedule', { headers: { 'X-Api-Key': API_KEY } })).json();
  expect(stored).toMatchObject({ enabled: true, open: '02:00', close: '09:00', tz: 'UTC' });
});

test('a queued run appears in the list; asking for the same run again names the existing request', async ({
  page,
}) => {
  await openSignedIn(page, '#/runs');
  await queue(page, 'Paper Moon', '2');
  await expect(page.getByText(/Queued as/)).toBeVisible();
  const table = page.locator('.runs-table tbody tr');
  await expect(table).toHaveCount(1);
  await expect(table.first()).toContainText('Paper Moon');
  await expect(table.first().locator('.badge')).toHaveText('pending');

  await queue(page, 'Paper Moon', '2');
  await expect(page.getByRole('alert')).toContainText(/Already queued as /);
  await expect(table).toHaveCount(1);
});

test('with no show list, an unknown typed show is refused with the server reason', async ({ page }) => {
  // An empty list means free text; the server is then the one that refuses the name.
  await page.route('**/api/shows', (route) =>
    route.fulfill({ contentType: 'application/json', body: JSON.stringify({ shows: [] }) }),
  );
  await openSignedIn(page, '#/runs');
  await queue(page, 'No Such Show');
  await expect(page.getByRole('alert')).toContainText(/show directory not found/);
});

test('Refresh picks up a request queued from elsewhere', async ({ page, request }) => {
  await openSignedIn(page, '#/runs');
  await expect(page.getByText('No requests yet.')).toBeVisible();
  const made = await request.post('/api/requests', {
    headers: { 'X-Api-Key': API_KEY },
    data: { show: 'Neon Harbor' },
  });
  expect(made.ok()).toBe(true);
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect(page.locator('.runs-table tbody tr')).toHaveCount(1);
  await expect(page.getByRole('cell', { name: 'Neon Harbor' })).toBeVisible();
});

test('the run-requests page has no accessibility violations', async ({ page }) => {
  await openSignedIn(page, '#/runs');
  await expect(page.getByText('No requests yet.')).toBeVisible();
  await expectNoAxeViolations(page);
  await queue(page);
  await expect(page.getByText(/Queued as/)).toBeVisible();
  await expectNoAxeViolations(page);
});

// --- the schedule save is a PUT with the admin header (the options adapter must keep the method) -------------------

const seenOn = (page: import('@playwright/test').Page, pattern: string) => {
  const seen: { method: string; headers: Record<string, string>; body: string }[] = [];
  void page.route(pattern, (route) => {
    const req = route.request();
    seen.push({ method: req.method(), headers: req.headers(), body: req.postData() ?? '' });
    return route.continue();
  });
  return seen;
};

test('the show picker lists /api/shows, filters as you type, and refuses a show not on the list', async ({
  page,
}) => {
  await page.route('**/api/shows', (route) =>
    route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ shows: ['Alpha Show', 'Neon Harbor'] }),
    }),
  );
  let posts = 0;
  const seen: string[] = [];
  await page.route('**/api/requests', (route) => {
    if (route.request().method() === 'POST') {
      posts++;
      seen.push(route.request().postData() ?? '');
    }
    return route.continue();
  });
  await openSignedIn(page, '#/runs');
  const listId = await page.getByLabel('Show', { exact: true }).getAttribute('list');
  expect(listId).toBeTruthy();
  const options = page.locator(`datalist#${listId} option`);
  await expect(options).toHaveCount(2);
  expect(await options.evaluateAll((els) => els.map((el) => (el as HTMLOptionElement).value))).toEqual([
    'Alpha Show',
    'Neon Harbor',
  ]);
  await queue(page, 'Neon');
  await expect(page.getByRole('alert')).toContainText(/Pick a show from the list/);
  expect(posts).toBe(0);
  // A case-only match is refused too, never sent as typed.
  await queue(page, 'neon harbor');
  await expect(page.getByRole('alert')).toContainText(/Pick a show from the list/);
  expect(posts).toBe(0);
  // A listed show sends the same body as before.
  await queue(page, 'Neon Harbor', '1');
  await expect(page.getByRole('status')).toContainText(/Queued as/);
  expect(JSON.parse(seen[0])).toEqual({ show: 'Neon Harbor', season: 1 });
});

test('when the show list fails to load, the field takes free text', async ({ page }) => {
  await page.route('**/api/shows', (route) =>
    route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: 'boom' }) }),
  );
  await openSignedIn(page, '#/runs');
  await expect(page.getByText(/Show list unavailable/)).toBeVisible();
  await queue(page, 'Neon Harbor');
  await expect(page.getByRole('status')).toContainText(/Queued as/);
});

// --- "Now running": one row per loop, from /api/runs/current --------------------------------------------------------------

const nowRunning = (page: import('@playwright/test').Page) =>
  page.getByRole('table', { name: 'Now running' });

const answerWith = (page: import('@playwright/test').Page, body: unknown, status = 200) =>
  page.route('**/api/runs/current', (route) => route.fulfill({ status, json: body }));

test('Now running shows the fixture status files: generate mid-episode, merge idle, and has no accessibility violations', async ({
  page,
}) => {
  await openSignedIn(page, '#/runs');
  const rows = nowRunning(page).locator('tbody tr');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText('Generate');
  await expect(rows.nth(0)).toContainText('running');
  await expect(rows.nth(0)).toContainText('Ember Coast · Ember Coast - S01E01 · generate');
  await expect(rows.nth(1)).toContainText('Merge');
  await expect(rows.nth(1)).toContainText('idle');
  await expectNoAxeViolations(page);
});

test('Now running reads unknown for a missing status and for a failed request', async ({ page }) => {
  await answerWith(page, { generate: { state: 'unknown' }, merge: { state: 'unknown' } });
  await openSignedIn(page, '#/runs');
  const rows = nowRunning(page).locator('tbody tr');
  await expect(rows.nth(0)).toContainText('unknown');
  await expect(rows.nth(1)).toContainText('unknown');
  await expectNoAxeViolations(page);
  await page.unroute('**/api/runs/current');
  await answerWith(page, { error: 'boom' }, 500);
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect(rows.nth(0)).toContainText('unknown');
  await expect(rows.nth(1)).toContainText('unknown');
});

test('Now running shows the merge loop mid-stage, and a stale row says since when', async ({ page }) => {
  const when = 1700000000;
  await answerWith(page, {
    generate: {
      state: 'running',
      show: 'Neon Harbor',
      episode: null,
      stage: 'verify',
      updated_at: when,
      stale: true,
    },
    merge: { state: 'running', episode: 'ep01', stage: 'mux', updated_at: Date.now() / 1000 },
  });
  await openSignedIn(page, '#/runs');
  const rows = nowRunning(page).locator('tbody tr');
  await expect(rows.nth(0)).toContainText(`stale since ${new Date(when * 1000).toLocaleString()}`);
  await expect(rows.nth(0)).toContainText('Neon Harbor · verify');
  await expect(rows.nth(1)).toContainText('running');
  await expect(rows.nth(1)).toContainText('ep01 · mux');
  await expectNoAxeViolations(page);
});

test('Now running: Refresh picks up a loop that changed', async ({ page }) => {
  await answerWith(page, {
    generate: { state: 'idle', updated_at: 1 },
    merge: { state: 'idle', updated_at: 1 },
  });
  await openSignedIn(page, '#/runs');
  const rows = nowRunning(page).locator('tbody tr');
  await expect(rows.nth(0)).toContainText('idle');
  await page.unroute('**/api/runs/current');
  await answerWith(page, {
    generate: {
      state: 'running',
      show: 'Paper Moon',
      episode: 'S02E01',
      stage: 'generate',
      updated_at: Date.now() / 1000,
    },
    merge: { state: 'idle', updated_at: 1 },
  });
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect(rows.nth(0)).toContainText('Paper Moon · S02E01 · generate');
});

test('a long show and episode name in Now running wrap instead of scrolling the page sideways on a phone', async ({
  page,
}) => {
  const show = 'The Unbelievably Long Title of a Show That Never Fits on a Small Screen at All';
  const episode = `${show} - S12E345 - An Equally Long Episode Title With Nothing To Break It`;
  await answerWith(page, {
    generate: { state: 'running', show, episode, stage: 'generate', updated_at: Date.now() / 1000 },
    merge: {
      state: 'running',
      episode: episode.replace(/ /g, '_'),
      stage: 'mux',
      updated_at: Date.now() / 1000,
    }, // no break points
  });
  await page.setViewportSize({ width: 320, height: 800 });
  await openSignedIn(page, '#/runs');
  await expect(nowRunning(page).locator('tbody tr')).toHaveCount(2);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, `#/runs overflows by ${overflow}px`).toBeLessThanOrEqual(0);
  await expectNoAxeViolations(page);
});

test('a long stale-since badge wraps on a phone instead of scrolling the page sideways', async ({ page }) => {
  const when = 1700000000;
  await answerWith(page, {
    generate: {
      state: 'running',
      show: 'The Unbelievably Long Title of a Show That Never Fits on a Small Screen at All',
      episode: null,
      stage: 'verify',
      updated_at: when,
      stale: true,
    },
    merge: { state: 'idle', updated_at: 1 },
  });
  await page.setViewportSize({ width: 320, height: 800 });
  await openSignedIn(page, '#/runs');
  for (const width of [320, 390, 650]) {
    await page.setViewportSize({ width, height: 800 });
    const badge = nowRunning(page).locator('tbody tr').first().locator('.badge');
    await expect(badge).toContainText('stale since');
    expect(await badge.evaluate((el) => getComputedStyle(el).whiteSpace)).toBe('normal');
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `width ${width}: #/runs overflows by ${overflow}px`).toBeLessThanOrEqual(0);
    await expectNoAxeViolations(page);
  }
});

test('an admin can remove a pending request after confirming, and the removed status is shown', async ({
  page,
  request,
}) => {
  await openSignedIn(page, '#/runs');
  await queue(page, 'Neon Harbor', '1');
  const row = page.locator('.runs-table tbody tr').first();
  await expect(row).toContainText('pending');
  const removeButton = row.getByRole('button', { name: /Remove/ });
  await expect(removeButton).toBeVisible();

  const deletes: { url: string; headers: Record<string, string> }[] = [];
  page.on('request', (r) => {
    if (r.method() === 'DELETE' && r.url().includes('/api/requests/')) {
      deletes.push({ url: r.url(), headers: r.headers() });
    }
  });

  page.once('dialog', (d) => {
    expect(d.message()).toMatch(/Remove/);
    void d.dismiss();
  });
  await removeButton.click();
  await expect(row).toContainText('pending');
  expect(deletes).toHaveLength(0);

  page.once('dialog', (d) => void d.accept());
  await removeButton.click();
  await expect(page.getByText(/Removed /)).toBeVisible();
  const removedRow = page.locator('.runs-table tbody tr').first();
  await expect(removedRow.locator('.badge')).toHaveText('removed');
  await expect(page.getByRole('button', { name: /Remove/ })).toHaveCount(0);
  expect(deletes).toHaveLength(1);
  expect(deletes[0].headers['x-dubtitlerr-request']).toBe('1');
  expect(deletes[0].headers['x-review-token']).toBeUndefined();
  const stored = await (await request.get('/api/requests', { headers: { 'X-Api-Key': API_KEY } })).json();
  expect(stored[0].status).toBe('removed');
  expect(stored[0].removed_by).toBe('reviewer');
  await expectNoAxeViolations(page);
});

test('removing one pending request disables every Remove button until the delete finishes', async ({
  page,
  request,
}) => {
  await openSignedIn(page, '#/runs');
  await queue(page, 'Neon Harbor', '1');
  await expect(page.locator('.runs-table tbody tr')).toHaveCount(1);
  const second = await request.post('/api/requests', {
    headers: { 'X-Api-Key': API_KEY },
    data: { show: 'Neon Harbor', season: 2 },
  });
  expect(second.ok()).toBe(true);
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect(page.locator('.runs-table tbody tr')).toHaveCount(2);
  let releaseDelete!: () => void;
  const deleteGate = new Promise<void>((resolve) => {
    releaseDelete = resolve;
  });
  let signalStarted!: () => void;
  const deleteStarted = new Promise<void>((resolve) => {
    signalStarted = resolve;
  });
  await page.route('**/api/requests/*', async (route) => {
    if (route.request().method() !== 'DELETE') return route.continue();
    signalStarted();
    await deleteGate;
    await route.continue();
  });
  const buttons = page.getByRole('button', { name: /^Remove request / });
  await expect(buttons).toHaveCount(2);
  page.once('dialog', (d) => void d.accept());
  await buttons.first().click();
  await deleteStarted;
  await expect(buttons.first()).toBeDisabled();
  await expect(buttons.nth(1)).toBeDisabled();
  releaseDelete();
  await expect(page.getByText(/Removed /)).toBeVisible();
  await expect(page.getByRole('button', { name: /^Remove request / })).toHaveCount(1);
});

test('a user sees no Remove button on pending requests', async ({ page, request }) => {
  const made = await request.post('/api/requests', {
    headers: { 'X-Api-Key': API_KEY },
    data: { show: 'Neon Harbor' },
  });
  expect(made.ok()).toBe(true);
  const user = await request.post('/api/users', {
    headers: { 'X-Api-Key': API_KEY },
    data: { username: 'runsviewer', password: 'viewer password!', role: 'user' },
  });
  expect([201, 409]).toContain(user.status());
  await page.goto('/review#/runs');
  await signIn(page, 'runsviewer', 'viewer password!');
  await expect(page.locator('.runs-table tbody tr')).toHaveCount(1);
  await expect(page.locator('.runs-table tbody tr').first()).toContainText('pending');
  await expect(page.getByRole('button', { name: /Remove/ })).toHaveCount(0);
  await expectNoAxeViolations(page);
});
