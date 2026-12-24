import { expect, test } from '@playwright/test';
import { expectNoAxeViolations, openSignedIn, reset } from './helpers';

test.beforeEach(async ({ request }) => {
  await reset(request);
});

async function openEpisode(page: import('@playwright/test').Page, episode: string, show = 'Neon Harbor') {
  await openSignedIn(page, '');
  await page.getByLabel('Search episodes').fill(show);
  await page.getByRole('button', { name: new RegExp(`${show}.*${episode}`) }).click();
  await expect(page.getByTestId('evidence')).toBeVisible();
}

test('an exact shared subtitle shows its source and review status and downloads beside the video', async ({
  page,
}) => {
  await openEpisode(page, 'S01E01');
  await page.getByRole('button', { name: 'Find shared subtitle' }).click();

  const match = page.getByTestId('subtitle-match');
  await expect(match).toBeVisible();
  await expect(match).toContainText('XenaRathon/DubTitlerr-subtitles');
  await expect(match).toContainText('unreviewed');
  await expect(match).toContainText('Neon Harbor - S01E01');
  await expect(match).toContainText('Season 01');
  const episodeBase = 'subtitles/Neon Harbor/Season 01/Neon Harbor - S01E01';
  await expect(match).toContainText(`${episodeBase}.ass.xz`);
  await expect(match).toContainText(`${episodeBase}.srt`);
  await expect(page.getByRole('button', { name: 'Download .ass (signs and songs)' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Download .srt (dialogue only)' })).toBeVisible();
  await expectNoAxeViolations(page);

  await page.getByRole('button', { name: 'Download .ass (signs and songs)' }).click();
  await expect(page.getByTestId('subtitle-status')).toContainText('Downloaded');
  await expect(page.getByTestId('subtitle-status')).toContainText('.eng.dubtitles.ass');
  await expect(page.getByRole('button', { name: /^Download \.ass/ })).toHaveCount(0);

  // Checking again reports the existing subtitle and refuses to overwrite it.
  await page.getByRole('button', { name: 'Find shared subtitle' }).click();
  await expect(match).toContainText('existing subtitle');
  await expect(page.getByRole('button', { name: /^Download \.ass/ })).toHaveCount(0);
});

test('a near match is not offered and says why', async ({ page }) => {
  await openEpisode(page, 'S01E02');
  await page.getByRole('button', { name: 'Find shared subtitle' }).click();

  const empty = page.getByTestId('subtitle-no-match');
  await expect(empty).toBeVisible();
  await expect(empty).toContainText('No exact shared subtitle');
  await expect(empty).toContainText('running time');
  await expect(page.getByTestId('subtitle-match')).toHaveCount(0);
  await expectNoAxeViolations(page);
});

test('an srt-only entry offers only the srt download', async ({ page }) => {
  await openEpisode(page, 'S02E03', 'Paper Moon');
  await page.getByRole('button', { name: 'Find shared subtitle' }).click();

  const match = page.getByTestId('subtitle-match');
  await expect(match).toContainText('Paper Moon - S02E03');
  await expect(match).toContainText('partially_reviewed');
  await expect(page.getByRole('button', { name: 'Download .srt (dialogue only)' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Download \.ass/ })).toHaveCount(0);
  await expectNoAxeViolations(page);

  await page.getByRole('button', { name: 'Download .srt (dialogue only)' }).click();
  await expect(page.getByTestId('subtitle-status')).toContainText('Downloaded');
  await expect(page.getByTestId('subtitle-status')).toContainText('.eng.dubtitles.srt');
});
