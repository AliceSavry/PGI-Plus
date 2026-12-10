const assert = require('node:assert/strict');
const test = require('node:test');
const { createUpdateCheck, latestProjectVersion } = require('./updates.cjs');

function release(version, attrs = {}) {
  return {
    tag_name: `projet-plus-v${version}`,
    prerelease: true,
    draft: false,
    assets: [
      'ProjetPlus-Windows-Setup.exe',
      'ProjetPlus-macOS.dmg',
      'ProjetPlus-Chromebook-Autonome.deb',
    ].map((name) => ({ name, state: 'uploaded', size: 1024 })),
    ...attrs,
  };
}

test('chooses the newest complete public Projet Plus release by version', () => {
  const releases = [
    release('99.9.9', { tag_name: 'v99.9.9' }),
    release('99.9.8', { tag_name: 'risk-plus-v99.9.8' }),
    release('3.0.0', { draft: true }),
    release('2.0.0', { assets: [] }),
    release('1.9.0'),
    release('1.10.0'),
  ];
  assert.equal(latestProjectVersion(releases, '1.1.3'), '1.10.0');
  assert.equal(latestProjectVersion(releases, '1.10.0'), null);
});

test('opens the official downloads only by choice and remembers an offer for this session', async () => {
  const dialogs = [];
  const links = [];
  const window = { isDestroyed: () => false };
  const check = createUpdateCheck({
    app: { getVersion: () => '1.1.3' },
    net: { fetch: async () => new Response(JSON.stringify([release('1.1.4')])) },
    dialog: { showMessageBox: async (_window, options) => {
      dialogs.push(options);
      return { response: dialogs.length === 1 ? 1 : 0 };
    } },
    shell: { openExternal: async (url) => links.push(url) },
  });
  await check(window);
  await check(window);
  assert.equal(dialogs.length, 1);
  assert.match(dialogs[0].message, /1\.1\.4 est disponible/);
  assert.deepEqual(links, []);
  await check(window, true);
  assert.equal(dialogs.length, 2);
  assert.deepEqual(links, ['https://alicesavry.github.io/PGI-Plus/#projet-plus']);
});

test('a failed automatic check stays silent, and a manual check explains the failure', async () => {
  const dialogs = [];
  const check = createUpdateCheck({
    app: { getVersion: () => '1.1.3' },
    net: { fetch: async () => { throw new Error('offline'); } },
    dialog: { showMessageBox: async (_window, options) => dialogs.push(options) },
    shell: {},
  });
  const window = { isDestroyed: () => false };
  await check(window);
  assert.equal(dialogs.length, 0);
  await check(window, true);
  assert.equal(dialogs.length, 1);
  assert.match(dialogs[0].message, /indisponible/);
});
