const { test } = require('node:test');
const assert = require('node:assert/strict');
const startup = require('../startup.cjs');

function fixture({ packaged = true, platform = 'win32', saved } = {}) {
  const files = new Map(saved === undefined ? [] : [['/data/open-at-startup.json', JSON.stringify(saved)]]);
  const fs = {
    readFileSync: (file) => { if (!files.has(file)) throw new Error('absent'); return files.get(file); },
    writeFileSync: (file, text) => files.set(file, text),
  };
  const registered = [];
  const app = { isPackaged: packaged, setLoginItemSettings: (settings) => registered.push(settings), getLoginItemSettings: () => ({ wasOpenedAtLogin: false }) };
  const item = startup.create({ app, fs, file: '/data/open-at-startup.json', launcher: 'C:\\NexusAI\\NexusAI.exe', platform });
  return { item, registered, files };
}

test('it opens at startup by default, from the launcher, minimized', () => {
  const { item, registered, files } = fixture();
  item.ensure();
  assert.deepEqual(registered, [{ openAtLogin: true, path: 'C:\\NexusAI\\NexusAI.exe', args: [startup.ARG] }]);
  assert.deepEqual(JSON.parse(files.get('/data/open-at-startup.json')), { enabled: true });
  assert.deepEqual(item.status(), { supported: true, enabled: true });
});

test('turned off, it stays off on every later start', () => {
  const { item, registered } = fixture();
  item.ensure();
  assert.deepEqual(item.set(false), { supported: true, enabled: false });
  item.ensure();
  assert.equal(registered.at(-1).openAtLogin, false);
  assert.equal(registered.at(-2).openAtLogin, false);
  assert.deepEqual(item.set(true), { supported: true, enabled: true });
});

test('a choice saved before is kept, not turned back on', () => {
  const { item, registered } = fixture({ saved: { enabled: false } });
  item.ensure();
  assert.deepEqual(registered, [{ openAtLogin: false, path: 'C:\\NexusAI\\NexusAI.exe', args: [startup.ARG] }]);
});

test('a development run never registers itself', () => {
  const { item, registered } = fixture({ packaged: false });
  item.ensure();
  assert.deepEqual(item.set(true), { supported: false, enabled: false });
  assert.deepEqual(registered, []);
});

test('it knows when the computer opened it', () => {
  const app = { getLoginItemSettings: () => ({ wasOpenedAtLogin: true }) };
  assert.equal(startup.openedAtStartup(['NexusAI.exe', startup.ARG], app, 'win32'), true);
  assert.equal(startup.openedAtStartup(['NexusAI.exe'], app, 'win32'), false);
  assert.equal(startup.openedAtStartup(['NexusAI'], app, 'darwin'), true);
});
