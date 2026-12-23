import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const WEB = new URL('..', import.meta.url).pathname;

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

test('Inter is a pinned self-hosted Latin woff2 font with its OFL licence beside it', () => {
  const pkg = JSON.parse(readFileSync(join(WEB, 'package.json'), 'utf8'));
  assert.match(pkg.dependencies['@fontsource/inter'] ?? '', /^\d+\.\d+\.\d+$/);
  const license = readFileSync(join(WEB, 'src/assets/fonts/OFL-Inter.txt'), 'utf8');
  assert.match(license, /SIL Open Font License, Version 1\.1/);
  const fonts = files(join(WEB, 'src/assets/fonts'));
  for (const weight of [400, 500, 600, 700]) {
    assert.ok(
      fonts.some((f) => f.endsWith(`inter-latin-${weight}-normal.woff2`)),
      `missing Latin Inter woff2 for weight ${weight}`,
    );
  }
  assert.deepEqual(
    fonts.filter((f) => /\.(woff|ttf|otf)$/i.test(f)),
    [],
    'Inter is served as woff2 only',
  );
});

test('the built bundle ships Inter as woff2 only and never a woff fallback', (t) => {
  const dist = join(WEB, 'dist');
  if (!existsSync(dist)) return t.skip('web/dist is not built; npm run test:bundle builds it first');
  const all = files(dist);
  const fontAssets = all.filter((f) => /\.(woff2?|ttf|otf)$/i.test(f));
  assert.ok(
    fontAssets.some((f) => /inter-latin-(400|500|600|700)-normal.*\.woff2$/.test(f)),
    'the bundle has the Latin Inter woff2 faces',
  );
  assert.deepEqual(
    fontAssets.filter((f) => /inter.*\.woff$/i.test(f)),
    [],
    'the bundle must not ship an Inter woff fallback',
  );
  const css = all
    .filter((f) => f.endsWith('.css'))
    .map((f) => readFileSync(f, 'utf8'))
    .join('\n');
  assert.match(css, /font-family:\s*['"]?Inter['"]?/);
  assert.doesNotMatch(css, /url\([^)]*inter[^)]*\.woff\)/i);
});
